"""register-sync — builds Sweden's company-register index once, then keeps it fresh every week.

Why (docs/adr/0012, backend/searxng/README.md "Tier 0"): the Swedish tier of the discovery
ladder is a local SQLite index built from the free SCB / Bolagsverket bulk file by
`python -m phiuto.registers_se`. Until it exists the tier reports itself unavailable. Once it
exists it goes stale: a stale index misses new companies and — worse — new ADVERTISING OPT-OUTS,
which that command never writes to disk. So the command has to run once at first deploy and then
weekly, for as long as the service runs. This file is that schedule.

How it runs: as the `register-sync` service of deploy/docker-compose.yml — the app image, uid
10001, the same /data volume, a read-only root filesystem, no capabilities, its own network from
which the host firewall lets only tcp/443 and DNS out. It is baked into the image at
/app/deploy/register-sync.py, so nothing is mounted from the checkout. No cron, no systemd timer,
no new dependency: standard library only, and the sync itself is the app's own module.

    python /app/deploy/register-sync.py            the loop (the service's command)
    python /app/deploy/register-sync.py --once     one sync now; exits with its result
    python /app/deploy/register-sync.py --once-filings   one sync of the annual-report directory now (see below)
    python /app/deploy/register-sync.py --check    exit 0 if the index is fresh enough (HEALTHCHECK)

What it decides, and from what:
  * due     the index file is missing, or its modification time is PHIUTO_REGISTER_SYNC_DAYS
            (default 7, never less than 1) or more in the past. The file is swapped in whole at
            the end of a successful build, so its mtime IS the time of the last good sync. A
            restarted container therefore does not download again.
  * failed  wait 1 h, then 2, 4, 8, 16, at most 24 h between attempts — a public dataset host is
            never hammered. The old index stays in use meanwhile (a failed build never replaces it).
  * off     PHIUTO_REGISTERS=0 (the operator switched tier 0 off) or PHIUTO_OFFLINE=1 (fixtures,
            no network): it idles and says so.

The annual-report directory (phiuto/filings_se.py, `python -m phiuto.filings_se`) is kept by the same loop, as a second,
independent step: Bolagsverket's digitally filed annual reports are what tells a run a Swedish company's head-count, which the
register file does not hold. The sync reads only each weekly part's table of contents (~100 KB a part) into
`filings_se.sqlite3` beside the register's; it never downloads a report, and the app reads one company's own report by
byte range at run time. It is due on the same schedule, judged by the date the index itself records: that of the last sync
which read every week. One cut short by the time limit, a restart or the host leaves the date as it was, and the next attempt
goes on where it stopped. It has its own back-off, and a failure of it never touches the register's. PHIUTO_FILINGS_SE=0 switches it off. Its health is
not part of `--check`: a directory that is missing or old only costs the app the figure, never a run.

What it cleans up: the raw download (`scb_bulkfil.zip`) holds every sole trader in Sweden —
people, with personal identity numbers. phiuto/registers_se.py deletes it in a `finally`, which a
SIGKILL, an out-of-memory kill or a power cut skips. So this loop removes that file and a
half-built index at start and after every attempt, under the same lock as the sync.

Where the index lives: PHIUTO_REGISTER_DIR, else PHIUTO_DATA_DIR, else /data — the rule of
phiuto/config.py (`registers_path`). It is shared, non-tenant data: limited companies' names,
towns and industry codes. `admin backup` does not copy it; after a restore this loop rebuilds it.

NOT RUN AGAINST THE LIVE DATASET from this file (2026-09-21): the loop, the back-off, the clean-up
and the health check were exercised with the network switched off. See DEPLOY.md.
"""

from __future__ import annotations

import fcntl
import os
import signal
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import date
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent      # /app in the image, backend/ in a checkout
INDEX_NAME = "register_se.sqlite3"                    # phiuto/registers_se.py: DB_NAME
FILINGS_NAME = "filings_se.sqlite3"                   # phiuto/filings_se.py: DB_NAME
REGISTER_MODULE, FILINGS_MODULE = "phiuto.registers_se", "phiuto.filings_se"
LEFTOVERS = ("scb_bulkfil.zip", "register_se.building", "register_se.building-journal")
LOCK_NAME = "register-sync.lock"
# The words a flag says yes with — config.FLAG_YES and config.OFFLINE_YES, repeated because this script is stdlib-only and
# cannot import the package (tests/test_config.py pins both equal). PHIUTO_OFFLINE takes the narrower one, exactly as the
# server reads it: "on" is not "offline".
FLAG_YES = frozenset({"1", "true", "yes", "on"})
OFFLINE_YES = frozenset({"1", "true", "yes"})
DAY = 86_400.0
WAKE_EVERY_S = 900.0                                  # re-evaluate every 15 min: survives clock jumps
SYNC_TIMEOUT_S = 1_800.0                              # the real thing takes under a minute plus the download
HEALTH_GRACE_DAYS = 2.0                               # unhealthy once the index is older than interval + this
BACKOFF_HOURS = (1, 2, 4, 8, 16, 24)

stop = threading.Event()


def log(message: str) -> None:
    print(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} register-sync: {message}", flush=True)


def register_dir() -> Path:
    raw = os.environ.get("PHIUTO_REGISTER_DIR") or os.environ.get("PHIUTO_DATA_DIR") or "/data"
    return Path(raw).expanduser()


def interval_days() -> float:
    try:
        return max(1.0, float(os.environ.get("PHIUTO_REGISTER_SYNC_DAYS", "") or 7))
    except ValueError:
        return 7.0


def switched_off() -> str:
    """The reason this loop has nothing to do, or ''."""
    if os.environ.get("PHIUTO_OFFLINE", "").strip().lower() in OFFLINE_YES:
        return "PHIUTO_OFFLINE is set — fixtures only, no network, no register"
    if os.environ.get("PHIUTO_REGISTERS", "1").strip().lower() not in FLAG_YES:
        return "PHIUTO_REGISTERS=0 — the operator switched the register tier off"
    return ""


def filings_switched_off() -> bool:
    return os.environ.get("PHIUTO_FILINGS_SE", "1").strip().lower() not in FLAG_YES


def filings_age_days(directory: Path) -> float | None:
    """Days since the annual-report directory last finished a sync, as the index itself records it (``meta.synced_at``, a
    date); None when there is no directory or it does not say."""
    try:
        con = sqlite3.connect(f"file:{directory / FILINGS_NAME}?mode=ro", uri=True)
        try:
            row = con.execute("SELECT value FROM meta WHERE key='synced_at'").fetchone()
        finally:
            con.close()
        return float(max(0, (date.today() - date.fromisoformat(str(row[0]))).days)) if row else None
    except (sqlite3.Error, ValueError):
        return None


def index_age_days(directory: Path) -> float | None:
    try:
        return max(0.0, time.time() - (directory / INDEX_NAME).stat().st_mtime) / DAY
    except OSError:
        return None


def remove_leftovers(directory: Path) -> None:
    for name in LEFTOVERS:
        path = directory / name
        try:
            path.unlink()
        except FileNotFoundError:
            continue
        except OSError as exc:
            log(f"could not remove {path}: {type(exc).__name__} — remove it by hand, it may hold the raw register")
        else:
            log(f"removed a leftover of an interrupted sync: {path.name}")


def locked(directory: Path):  # type: ignore[no-untyped-def]
    """The open lock file with an exclusive lock held, or an exit code. Closing it releases the lock."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        lock = open(directory / LOCK_NAME, "a+")            # noqa: SIM115 — the caller holds it
    except OSError as exc:
        log(f"cannot write to {directory}: {type(exc).__name__}. Is the volume mounted and owned by this user?")
        return 74
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        log("another sync holds the lock — leaving its files alone")
        return 75
    return lock


def clean_at_start(directory: Path) -> None:
    """A sync killed before this container started may have left the raw download behind."""
    lock = locked(directory)
    if not isinstance(lock, int):
        with lock:
            remove_leftovers(directory)


def sync_once(directory: Path, module: str = REGISTER_MODULE) -> int:
    """One `python -m <module>` (the register sync, or ``FILINGS_MODULE``) under the lock. 0 = a fresh index is in place."""
    lock = locked(directory)
    if isinstance(lock, int):
        return lock
    with lock:
        remove_leftovers(directory)
        # The child gets this process's environment unchanged, and needs no secret from it. What it
        # reads: PHIUTO_REGISTER_DIR / PHIUTO_DATA_DIR (where the index goes), PHIUTO_MODE and the
        # contact variables (PHIUTO_CONTACT_URL, PHIUTO_CONTACT, PHIUTO_USER_AGENT: its User-Agent).
        # `sync_user_agent()` calls `load_hosting()`, which is refused in the sidecar whatever the
        # secrets hold (PHIUTO_PUBLIC_URL is set for `app` alone), and it CATCHES that refusal: a
        # hosted one falls back to the Settings User-Agent, a public one to the product's name with
        # the checked contact. So the compose file blanks PHIUTO_SECRET, OPENAI_API_KEY and every
        # other secret for this service, and a sync still builds its index. (This comment used to
        # say the child needed PHIUTO_SECRET; that was before sync_user_agent caught the refusal.)
        env = dict(os.environ)
        started = time.monotonic()
        try:
            child = subprocess.Popen([sys.executable, "-m", module], cwd=APP_DIR, env=env)
        except OSError as exc:
            log(f"could not start the sync: {type(exc).__name__}")
            return 71
        code: int | None = None
        while code is None:
            try:
                code = child.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                overdue = time.monotonic() - started > SYNC_TIMEOUT_S
                if stop.is_set() or overdue:
                    log("stopping the sync: " + ("it ran past its time limit" if overdue else "shutdown requested"))
                    child.terminate()
                    try:
                        code = child.wait(timeout=10.0)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        code = child.wait()
        remove_leftovers(directory)
        return code


def check() -> int:
    reason = switched_off()
    if reason:
        print(f"ok: {reason}")
        return 0
    age, limit = index_age_days(register_dir()), interval_days() + HEALTH_GRACE_DAYS
    if age is None:
        print(f"unhealthy: {register_dir() / INDEX_NAME} does not exist — the Swedish register tier is unavailable")
        return 1
    if age > limit:
        print(f"unhealthy: the index is {age:.1f} days old (limit {limit:.0f}) — new advertising opt-outs are being missed")
        return 1
    print(f"ok: the index is {age:.1f} days old")
    return 0


def loop() -> int:
    directory, every = register_dir(), interval_days()
    log(f"index {directory / INDEX_NAME}, refreshed every {every:g} days")
    reason = switched_off()
    if reason:
        log(f"{reason}. Nothing to sync; idling.")
        stop.wait()
        return 0
    clean_at_start(directory)
    failures, not_before = 0, 0.0
    filings_on, filings_failures, filings_not_before = not filings_switched_off(), 0, 0.0
    if not filings_on:
        log("PHIUTO_FILINGS_SE=0 — the annual-report directory is not kept.")
    while not stop.is_set():
        age = index_age_days(directory)
        if (age is None or age >= every) and time.monotonic() >= not_before:
            log("the index does not exist yet — first sync" if age is None else f"the index is {age:.1f} days old — syncing")
            code = sync_once(directory)
            if stop.is_set():
                break
            if code == 0 and index_age_days(directory) is not None:
                failures, not_before = 0, 0.0
                log(f"done. Next sync in {every:g} days.")
            else:
                hours = BACKOFF_HOURS[min(failures, len(BACKOFF_HOURS) - 1)]
                failures += 1
                not_before = time.monotonic() + hours * 3600.0
                what = f"the sync exited {code}" if code else "the sync reported success but left no index file"
                log(f"{what} (failure {failures} in a row). The previous index, if any, stays in use. "
                    f"Next attempt in {hours} h.")
        if filings_on and not stop.is_set() and time.monotonic() >= filings_not_before:
            filings_age = filings_age_days(directory)
            if filings_failures or filings_age is None or filings_age >= every:
                log("the annual-report directory does not exist yet — first sync" if filings_age is None
                    else f"the annual-report directory is {filings_age:.0f} days old — syncing")
                code = sync_once(directory, FILINGS_MODULE)
                if stop.is_set():
                    break
                if code == 0 and filings_age_days(directory) is not None:
                    filings_failures, filings_not_before = 0, 0.0
                    log(f"annual-report directory done. Next sync in {every:g} days.")
                else:
                    hours = BACKOFF_HOURS[min(filings_failures, len(BACKOFF_HOURS) - 1)]
                    filings_failures += 1
                    filings_not_before = time.monotonic() + hours * 3600.0
                    log(f"the annual-report sync exited {code} (failure {filings_failures} in a row). Reports are simply "
                        f"not looked up meanwhile. Next attempt in {hours} h.")
        stop.wait(WAKE_EVERY_S)
    log("stopped")
    return 0


def main(argv: list[str]) -> int:
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    if argv == ["--check"]:
        return check()
    if argv == ["--once"]:
        return sync_once(register_dir())
    if argv == ["--once-filings"]:
        return sync_once(register_dir(), FILINGS_MODULE)
    if argv:
        print(__doc__, file=sys.stderr)
        return 64
    return loop()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
