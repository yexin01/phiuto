"""Command line.

    uv run python -m phiuto                 # serve the UI (local: http://127.0.0.1:8000)
    uv run python -m phiuto run <website>   # one run in the terminal, report written to var/ (local mode only)
    uv run python -m phiuto history [workspace]   # what runs cost per seam and which sources paid, as counts
    PHIUTO_OFFLINE=1 uv run python -m phiuto run nordlys.example   # no key, synthetic web
    uv run python -m phiuto run <website> --plan-only     # the plan and its estimated cost, nothing searched

    uv run python -m phiuto watch add <run id> --every 7  # standing scouts (local mode, docs/adr/0025)
    uv run python -m phiuto watch list | pause <id> | resume <id> | approve <id> | set <id> … | rm <id>
    uv run python -m phiuto watch run-due                 # run what is due, then exit: for cron or a timer

    uv run python -m phiuto admin invite --name "Nordlys AB"       # prints a one-use sign-up link
    uv run python -m phiuto admin reset-link karin@nordlys.example # prints a one-use password-reset link
    uv run python -m phiuto admin workspaces | disable <id> | enable <id> | delete <id>
    uv run python -m phiuto admin erase --name "…" --domain …      # EVERY workspace + the global index
    uv run python -m phiuto admin erasures [--workspace <id>]      # what the global index suppresses, and who asked
    uv run python -m phiuto admin unerase <hash>                   # lift one suppression
    uv run python -m phiuto admin sweep | backup <dir>
    uv run python -m phiuto admin status                           # hosted and public: the service at a glance
    uv run python -m phiuto admin delete-scout <link|token|run id> # public: a takedown
    uv run python -m phiuto admin reapply-deletions --since <iso> --from <pre-restore control.sqlite3>

The ``admin`` group is the operator's side of the hosted product (``docs/adr/0011``, spec §9). It works
on the data dir directly, with the server stopped or running: every database is SQLite in WAL mode
with a busy timeout, so a second connection is safe. It needs the same environment the server runs
with — ``PHIUTO_MODE``, ``PHIUTO_SECRET``, ``PHIUTO_PUBLIC_URL``, ``PHIUTO_DATA_DIR`` — because
invite, reset and session tokens are stored as HMACs under that secret. **No e-mail is ever sent**: a
link printed here is handed to the client by the operator, and it is the only secret this prints.
"""

from __future__ import annotations

import argparse
import asyncio
import errno
import functools
import json
import logging
import os
import re
import secrets
import shutil
import signal
import sqlite3
import stat
import sys
import tempfile
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Sequence

from .config import Settings, SettingsError, get_settings
from .hosting import Hosting, HostingConfigError, load_hosting
from .models import RunOptions

try:
    import fcntl
except ImportError:          # not POSIX: old dated backups are then pruned without the lock (see _prune_backups)
    fcntl = None             # type: ignore[assignment]


def _hosting_or_exit() -> Hosting | None:
    """``None`` after printing why: a misconfigured hosted mode must not start anything."""
    try:
        return load_hosting()
    except HostingConfigError as exc:
        print(f"\n{exc}\n", file=sys.stderr)
        return None


def _settings_or_exit() -> Settings | None:
    """``None`` after printing why. ``get_settings`` creates the data directory, and one it cannot create (a path under a
    regular file) or a ``~name/`` for a user this machine does not have (``Path.expanduser`` raises RuntimeError) was a
    traceback out of every command but the doctor. One that can only be read let the server start and every request fail;
    a full disk is not refused, because some commands free room."""
    try:
        settings = get_settings()
        try:
            tempfile.TemporaryFile(dir=settings.data_dir).close()
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
                raise
        return settings
    except SettingsError as exc:
        print(f"\n{exc}\n", file=sys.stderr)
        return None
    except (OSError, RuntimeError, ValueError) as exc:
        from .config import load_env       # read as get_settings read it, backend/.env included

        where = load_env().get("PHIUTO_DATA_DIR") or str(Settings().data_dir)
        print(f"\nThe data directory {where} cannot be used ({type(exc).__name__}): the server and every command keep "
              "their data there. Point PHIUTO_DATA_DIR at a directory this user can create and write to; a ~name/ prefix must name "
              "a user on this machine.\n", file=sys.stderr)
        return None


def _one_process() -> None:
    """Both ``uvicorn.run`` calls pass ``workers=1`` (ledger Ruling 18 REVISED (4); HANDOFF §2): uvicorn takes
    ``WEB_CONCURRENCY`` as its default worker count, and the daily € gate, the run slots, the per-address buckets,
    the visitors' shares and the live runs' handles are all in ONE process's memory — two workers would each keep a
    ceiling and a set of buckets of their own. A platform that injects the variable gets one line, not a refusal."""
    if os.environ.get("WEB_CONCURRENCY", "").strip() not in {"", "1"}:
        print("  WEB_CONCURRENCY is set, and ignored: Phiuto serves from one process, because its spend ceiling, run "
              "slots and rate limits are kept in that process's memory.", file=sys.stderr)


def _public_numbers(settings: Settings, hosting: Hosting) -> list[str]:
    """Every number a public server spends and admits by, as the server will use it — the boot banner's and ``admin
    status``'s (B1d, audit boot-06): each is refused at boot unless it is a number above 0, and what remains to catch
    is a number the operator did not mean (4000 for 40), which only an echo shows. With the crawler's User-Agent, the
    one identity every scout sends (boot-04)."""
    from .booking import VERIFY_AT_ONCE
    from .publicplane import LIVE_STREAMS_MAX
    from .tenancy import _run_budget, _run_minutes, run_settings

    share_eur = hosting.max_visitor_share * hosting.max_daily_spend_eur
    # K1g M3: the service's share of Calendly — owners' booking checks, all together
    bookings = (f"  Bookings        checked with Calendly: {hosting.booking_verify_calls_per_min} calls a minute, "
                f"{VERIFY_AT_ONCE} checks at once (PHIUTO_BOOKING_VERIFY_CALLS_PER_MIN)" if hosting.booking_verify
                else "  Bookings        not checked with Calendly (PHIUTO_BOOKING_VERIFY=off)")
    return [f"  Daily ceiling   €{hosting.max_daily_spend_eur:.2f} a UTC day (PHIUTO_MAX_DAILY_SPEND_EUR)",
            f"  Per scout       €{_run_budget(settings, hosting):.2f} budget, "
            f"{_run_minutes(settings, hosting):g} minutes at most",
            f"  Per visitor     €{share_eur:.2f} of the day (a {hosting.max_visitor_share:g} share), "
            f"{hosting.runs_per_visitor_live} scout at a time, {hosting.runs_per_ip_hour} starts an hour, "
            f"{hosting.runs_per_ip_day} a day",
            f"  Run slots       {hosting.max_runs_global} scouts at once",
            f"  Requests        {hosting.limit_concurrency} inside the app at once, up to {LIVE_STREAMS_MAX} of them "
            "event streams (PHIUTO_LIMIT_CONCURRENCY)",
            f"  Reads           {hosting.public_reads_per_minute} a minute of one scout, whoever reads it; "
            "repeat reads of a finished scout are not counted (PHIUTO_PUBLIC_READS_PER_MINUTE)",
            bookings,
            f"  Retention       scouts {hosting.anon_retention_days} days, cached pages "
            f"{hosting.payload_retention_days} days",
            f"  Storage         new scouts refused past {hosting.max_stored_scouts} stored or under "
            f"{hosting.min_free_disk_mb} MB free",
            f"  Crawler         {run_settings(settings, hosting, settings.data_dir).user_agent}"]


def _serve(args: argparse.Namespace) -> int:
    hosting = _hosting_or_exit()     # FIRST: a half-configured internet-facing service does not start
    if hosting is None:
        return 2
    import uvicorn

    settings = _settings_or_exit()
    if settings is None:
        return 2
    host, port = args.host or settings.host, args.port or settings.port
    if not 1 <= port <= 65535:
        print(f"\n{port} is not a port: PHIUTO_PORT or --port must be 1 to 65535.\n", file=sys.stderr)
        return 2
    _one_process()
    if hosting.internet_facing:
        if hosting.hosted:
            signup = "open" if hosting.signup == "open" else "by invitation (python -m phiuto admin invite)"
            who = f"  Sign-up         {signup}\n"
        else:       # public: no accounts, and the one site origin that may call it cross-origin
            who = (f"  Site origin     {hosting.client_origin}\n"
                   "  Accounts        none: anyone may start a scout, under the daily ceiling\n"
                   + "".join(f"{line}\n" for line in _public_numbers(settings, hosting)))
            # one line per scout at its start and its end (ledger Ruling 66(b); tenancy.scout_log): the operator's
            # record of what ran, by run id and numbers, above the WARNING level the rest of the log keeps
            logging.getLogger("phiuto.scouts").setLevel(logging.INFO)
        print(f"\n  Phiuto lead engine — {hosting.mode}{' · OFFLINE fixtures' if settings.offline else ''}\n"
              f"  Public address  {hosting.public_url}\n  Listening on    {host}:{port}\n{who}")
        # --proxy-headers only rewrites the peer for proxies in FORWARDED_ALLOW_IPS, which is where the
        # trust decision about client addresses is made (spec §5.2) — and every per-address limit is keyed
        # by that peer: without it, every visitor behind the reverse proxy would share one bucket. The value is
        # Hosting's, the one reading of it that the boot gates checked (hosting._proxy_trust): uvicorn's own
        # would be os.environ only, while the gate reads backend/.env too. No access log: a request line can carry
        # a reset or invite token's page, or a scout's share token, and the ledger is the record that matters.
        # timeout_keep_alive closes a connection 5 s after its last exchange FINISHED, and only then: it bounds an
        # idle kept-alive socket, never a request still arriving. A slow request BODY is Guards' clock
        # (server.JSON_BODY_IDLE_S), and how many requests may be inside the app at once is Guards' too
        # (server.IN_FLIGHT_PER_ADDRESS, Hosting.limit_concurrency): uvicorn's limit_concurrency refused before any
        # code of ours ran — the health probe with the rest — so it is not passed (audit, B1c review G1).
        uvicorn.run("phiuto.server:app", host=host, port=port, log_level="warning", proxy_headers=True,
                    forwarded_allow_ips=hosting.forwarded_allow_ips, access_log=False,
                    timeout_graceful_shutdown=25, workers=1, timeout_keep_alive=5)
        return 0
    if not settings.has_key:
        print("\n  OPENAI_API_KEY is not set.\n  Put it in backend/.env (see backend/.env.example) and start again —\n"
              "  or run with PHIUTO_OFFLINE=1 to try the synthetic demo without a key.\n", file=sys.stderr)
    mode = "OFFLINE (synthetic fixtures)" if settings.offline else "live"
    print(f"\n  Phiuto lead engine — {mode}\n  Open  http://{host}:{port}\n")
    uvicorn.run("phiuto.server:app", host=host, port=port, log_level="warning", workers=1)
    return 0


def _yes(question: str) -> bool:
    """A question at the terminal; anything but yes, Ctrl-C and the end of input included, is no. Asked inside the event
    loop, whose own Ctrl-C only cancels the task: ``input`` went on waiting."""
    loops_handler = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        return input(f"  {question} [y/N] ").strip().lower() in {"y", "yes"}
    except (EOFError, KeyboardInterrupt):
        return False
    finally:
        signal.signal(signal.SIGINT, loops_handler)


def _answer_review(store, engine, run_id: str, *, plan_only: bool) -> bool:
    """Answer the pause a terminal run is waiting at, if it is at one. False once the answer was to stop."""
    handle = engine.handles[run_id]
    for stage, waiting in list(handle.approvals.items()):
        if waiting.done():
            continue
        if stage != "plan":
            engine.approve(run_id, stage, {})       # what was read is in the lines above; the question is the spend
            return True
        run = store.get_run(run_id)
        preview, options = (run.get("plan") or {}).get("preview") or {}, run.get("options") or {}
        ceiling = options.get("budget_eur")
        print(f"\n  Plan: {preview.get('narrative', '')}\n  Estimated cost €{preview.get('est_cost_eur', 0.0):.2f}, about "
              f"{preview.get('est_minutes', 0.0):g} minutes"
              + (f"; hard ceiling €{ceiling:.2f}." if ceiling is not None else "."))
        if not plan_only and _yes("Search now?"):
            engine.approve(run_id, stage, {})
            return True
        engine.cancel(run_id)
        return False
    return True


async def _run_once(website: str, options: RunOptions, *, plan_only: bool = False) -> int:
    from .deliver import to_csv, to_html
    from .engine import Engine
    from .models import RunResult
    from .store import Store

    settings = _settings_or_exit()
    if settings is None:
        return 2
    if not settings.has_key:
        print("OPENAI_API_KEY is not set (backend/.env). Or use PHIUTO_OFFLINE=1.", file=sys.stderr)
        return 2
    from .tenancy import claim_run, release_run

    store = Store(settings.db_path, keeps_memory=settings.memory)
    engine = Engine(settings, store)
    run_id = engine.start(website, options)
    # claimed before the task takes a step: a server started beside this terminal must not close
    # the run as "interrupted" while it is still going (tenancy.claim_run)
    claim = claim_run(settings.data_dir, run_id)
    seen = 0
    stopped_at_plan = False
    handle = engine.handles[run_id]
    try:
        while handle.task and not handle.task.done():
            await asyncio.sleep(0.4)
            for ev in store.events_after(run_id, seen):
                seen = ev["seq"]
                print(f"  [{ev['kind']:<8}] {ev['message']}")
            if options.review and not stopped_at_plan:
                stopped_at_plan = not _answer_review(store, engine, run_id, plan_only=plan_only)
    finally:
        if handle.task and not handle.task.done():
            handle.task.cancel()                    # Ctrl-C: the engine closes the row as cancelled…
            await asyncio.gather(handle.task, return_exceptions=True)
        release_run(settings.data_dir, run_id, claim)   # …and only then is the claim given up
    for ev in store.events_after(run_id, seen):
        print(f"  [{ev['kind']:<8}] {ev['message']}")
    run = store.get_run(run_id)
    if stopped_at_plan and run and run["status"] == "cancelled":
        print("\n  Nothing was searched.")
        return 0
    if not run or run["status"] != "done":
        print(f"\nRun ended: {run['status'] if run else 'unknown'} — {run.get('error') if run else ''}", file=sys.stderr)
        return 1
    result = RunResult.model_validate(run["result"])
    out = settings.data_dir / f"run-{run_id}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "leads.json").write_text(json.dumps(run["result"], indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "leads.csv").write_text(to_csv(result), encoding="utf-8")
    (out / "report.html").write_text(to_html(website, run["model"], run["goal"], result), encoding="utf-8")
    print("\n" + "─" * 78)
    for lead in result.leads:
        who = f"{lead.person.name}, {lead.person.title}" if lead.person else "— nobody publicly identifiable"
        print(f"  {lead.rank:>2}. {lead.company.name:<28} {lead.status:<13} {int(lead.confidence.headline * 100):>3}%  {who}")
    print("─" * 78)
    if result.gap_report:
        print(f"  {result.gap_report.narrative}")
    print(f"  ≈€{result.total_cost_eur:.2f} · {result.elapsed_seconds:.0f}s · {len(result.rejected)} rejected (all listed in the report)")
    print(f"  Report: {out / 'report.html'}")
    print(f"  Keep it scouting: python -m phiuto watch add {run_id}\n")
    return 0


def _run(args: argparse.Namespace) -> int:
    hosting = _hosting_or_exit()
    if hosting is None:
        return 2
    if hosting.internet_facing:
        # a terminal run writes into the data dir itself, the local demo's workspace — an internet-facing
        # server has none: every run is started through the API, in a workspace of its own
        print(f"The run command belongs to the local demo. In {hosting.mode} mode every run is started through the "
              "API, in a workspace of its own. Unset PHIUTO_MODE to run locally.", file=sys.stderr)
        return 2
    from .policy import recruiting_refusal

    refusal = recruiting_refusal(args.brief)
    if refusal:
        print(refusal, file=sys.stderr)
        return 2
    # the plan is shown and asked about where there is somebody to ask; a script's run goes on as it always did
    options = RunOptions(n_leads=args.leads, geographies=args.geo, budget_eur=args.budget, max_minutes=args.minutes,
                         brief=args.brief, exclusions=args.exclude,
                         review=args.plan_only or (not args.yes and sys.stdin.isatty()))
    return asyncio.run(_run_once(args.website, options, plan_only=args.plan_only))


def _watch(args: argparse.Namespace) -> int:
    from . import watch
    from .store import Store

    hosting = _hosting_or_exit()
    if hosting is None:
        return 2
    if hosting.internet_facing:
        print(f"Standing scouts belong to the local demo: in {hosting.mode} mode nothing runs unattended "
              "(docs/adr/0025). Unset PHIUTO_MODE to run locally.", file=sys.stderr)
        return 2
    settings = _settings_or_exit()
    if settings is None:
        return 2
    if args.watch_cmd == "run-due":
        if not settings.has_key:
            print("OPENAI_API_KEY is not set (backend/.env). Or use PHIUTO_OFFLINE=1.", file=sys.stderr)
            return 2
        return asyncio.run(_watch_run_due(settings, hosting))
    store = Store(settings.db_path, keeps_memory=settings.memory)
    try:
        return _watch_command(args, settings, store)
    except watch.WatchRefused as exc:
        print(exc, file=sys.stderr)
        return 1
    finally:
        store.close()


def _watch_command(args: argparse.Namespace, settings: Settings, store) -> int:
    from . import watch

    now = datetime.now(timezone.utc)
    ceiling = settings.unattended_month_eur
    if args.watch_cmd == "add":
        terms = watch.default_terms(store, settings, store.get_run(args.run_id), args.every, args.budget, args.minutes,
                                    args.month_cap)
        try:
            watch_id = watch.create(store, settings, args.run_id, terms, confirm=False, now=now)
        except watch.WatchRefused as exc:
            if exc.code != "confirm_needed":
                raise
            print(f"  {exc}")
            if not (args.yes or _yes("Keep this search scouting?")):
                print("  Nothing was saved.")
                return 1
            watch_id = watch.create(store, settings, args.run_id, terms, confirm=True, now=now)
        print(f"  Standing scout {watch_id}. Run `python -m phiuto watch run-due` on a timer (see the README), or start "
              "the server with PHIUTO_SCHEDULER=1.")
    elif args.watch_cmd == "approve":
        try:
            watch.approve(store, settings, args.id, confirm=False, now=now)
        except watch.WatchRefused as exc:
            if exc.code != "confirm_needed":
                raise
            print(f"  {exc}")
            if not (args.yes or _yes("Approve these terms?")):
                print("  Nothing was changed.")
                return 1
            watch.approve(store, settings, args.id, confirm=True, now=now)
        print("  Approved.")
    elif args.watch_cmd == "set":
        watch.change(store, settings, args.id, cadence_days=args.every, budget_eur=args.budget,
                     max_minutes=args.minutes, month_cap_eur=args.month_cap)
        print("  Changed. A raised ceiling waits for `python -m phiuto watch approve`.")
    elif args.watch_cmd == "pause":
        watch.pause(store, args.id)
    elif args.watch_cmd == "resume":
        watch.resume(store, args.id, now)
    elif args.watch_cmd == "rm":
        if watch.remove(store, args.id):
            print("  A run it started is still going; it ends under its own ceilings.")
    else:
        view = watch.listing(store, settings, now)
        for w in view["watches"]:
            new = "" if w["last_new_count"] is None else f", {w['last_new_count']} new last time"
            if w["last_outcome"] not in {"", "done", "nothing_new"}:
                new += f", last: {w['last_outcome'].replace('_', ' ')}"
            due = f", next {w['next_due_at']}" if w["next_due_at"] else ""
            print(f"  {w['id']}  {w['state']:<14} every {w['cadence_days']}d  €{w['budget_eur']:.2f} a run  "
                  f"€{w['month_spent_eur']:.2f} of €{w['month_cap_eur']:.2f} this month  {w['website']}{new}{due}"
                  + (f"\n      {w['reason']}" if w["reason"] else ""))
        print(f"  {len(view['watches'])} standing scout(s); unattended spend this month €{view['month_spent_eur']:.2f} "
              f"of €{ceiling:.2f}.")
    return 0


async def _watch_run_due(settings: Settings, hosting: Hosting) -> int:
    """Start what is due through the same admission a server's run takes, one at a time, and wait for each."""
    from . import watch
    from .tenancy import LOCAL, Runs, open_tenancy

    _control, workspaces = open_tenancy(settings, hosting)
    runs = Runs(workspaces, settings, hosting)
    store = workspaces.store_for(LOCAL)
    code, said = 0, False
    try:
        while True:
            ticks = watch.run_due(store, settings, watch.starter(runs), now=datetime.now(timezone.utc))
            for tick in ticks:
                said = True
                print(f"  {tick.watch_id}  {tick.outcome}" + (f"  run {tick.run_id}" if tick.run_id else "")
                      + (f"\n      {watch.REASONS[tick.outcome]}" if tick.outcome in watch.REASONS else ""))
                code = 1 if tick.outcome == "failed" else code
            started = [tick.run_id for tick in ticks if tick.outcome == "started"]
            if not started:
                break
            for run_id in started:
                await runs.wait(run_id)
                run = store.get_run(run_id) or {}
                result = run.get("result") or {}
                print(f"  run {run_id}  {run.get('status')}  {len(result.get('leads') or [])} new  "
                      f"≈€{result.get('total_cost_eur') or 0.0:.2f}")
                code = 1 if run.get("status") != "done" else code
        # on a timer no server is up to clear the page cache, and every run adds to it
        runs.sweep_all(results=False)
    finally:
        await runs.shutdown()
        workspaces.close_all()
    if not said:
        print("  Nothing is due.")
    return code


# ── admin: the operator's commands (spec §9) ─────────────────────────────────

_HOSTED_ONLY = {"invite", "workspaces", "disable", "enable", "delete", "reset-link"}
_NEEDS_HOSTED = ("This command manages accounts, which exist in hosted mode only. Run it with the environment the "
                 "server runs with: PHIUTO_MODE=hosted, PHIUTO_SECRET, PHIUTO_PUBLIC_URL and PHIUTO_DATA_DIR. "
                 "Links and sessions are stored as HMACs under PHIUTO_SECRET, so a link minted under another "
                 "secret would not work.")


class _AdminFailed(Exception):
    """The command did not do what was asked; the message says why, in a sentence."""


def _say(text: str = "") -> None:
    print(text)


def _left_out(failures: list[tuple[str, str]], what: str) -> None:
    """A walk over every workspace goes on past one it cannot read — the others still get erased,
    swept or backed up — and then says which ones it could not, with a non-zero exit."""
    if failures:
        listed = ", ".join(f"{ws_id} ({error})" for ws_id, error in failures)
        raise _AdminFailed(f"{len(failures)} workspace database(s) could not be {what}: {listed}. Every other "
                           "workspace was done. Check or restore those files, then run the command again.")


def _admin_invite(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    from .control import UnknownWorkspace

    try:
        token = control.create_invite(args.workspace or None, workspace_name=args.name or "", ttl_hours=args.ttl_hours)
    except UnknownWorkspace as exc:
        raise _AdminFailed(f"{exc} List them with: python -m phiuto admin workspaces") from None
    control.audit(args.workspace or "", "operator", "invite.created",
                  {"ttl_hours": args.ttl_hours, "joins_existing_workspace": bool(args.workspace)})
    into = f"joins workspace {args.workspace}" if args.workspace else f"creates the workspace \"{args.name or 'Workspace'}\""
    _say(f"Invitation created. It works once, for {args.ttl_hours:g} hours, and {into}.")
    _say("Send this link to the client yourself — Phiuto sends no e-mail:")
    _say(f"{hosting.public_url}/#/join/{token}")


def _admin_reset_link(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    user = control.get_user_by_email(args.email)
    if user is None:
        raise _AdminFailed("There is no account with that e-mail address.")
    token = control.create_reset(user.id)
    control.audit(user.workspace_id, "operator", "reset.issued", {"user_id": user.id})
    _say("Password-reset link created. It works once, for 24 hours, and replaces any earlier link for this "
         "account. Using it signs the account out everywhere.")
    _say("Send this link to the client yourself — Phiuto sends no e-mail:")
    _say(f"{hosting.public_url}/#/reset/{token}")


def _admin_workspaces(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    listed = control.list_workspaces()
    if not listed:
        _say("There are no workspaces yet. Create an invitation with: python -m phiuto admin invite --name \"…\"")
        return
    _say(f"{len(listed)} workspace{'s' if len(listed) != 1 else ''}:")
    for ws in listed:
        users = control.list_users(ws.id)
        _say(f"  {ws.id}  {ws.status:<8}  created {ws.created_at[:10]}  {len(users)} user{'s' if len(users) != 1 else ''}"
             f"  terms {ws.terms_version or 'not accepted'}  {ws.name}")
        if args.users:
            for user in users:
                _say(f"      {user.email}  last sign-in {user.last_login_at[:10] or 'never'}")


def _admin_status(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    status = "disabled" if args.admin_cmd == "disable" else "active"
    if not control.set_workspace_status(args.id, status):
        raise _AdminFailed(f"There is no workspace {args.id}. List them with: python -m phiuto admin workspaces")
    control.audit(args.id, "operator", f"workspace.{args.admin_cmd}d", {})
    if status == "disabled":
        _say(f"Workspace {args.id} is disabled. Its members are signed out and cannot sign in. A run that is in "
             "progress on a running server keeps going until it ends; its data is untouched.")
    else:
        _say(f"Workspace {args.id} is enabled. Its members can sign in again; earlier sessions stay ended.")


def _admin_delete(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    workspace = control.get_workspace(args.id)
    if workspace is None:
        raise _AdminFailed(f"There is no workspace {args.id}. List them with: python -m phiuto admin workspaces")
    if not args.yes:
        _say(f"This deletes workspace {workspace.id} ({workspace.name}): its accounts, runs, documents and playbooks. "
             "It cannot be undone. Type the workspace id to confirm:")
        if input().strip() != workspace.id:
            raise _AdminFailed("That is not the workspace id. Nothing was deleted.")
    # Disabled first: the members are signed out, so a running server admits nothing new into a
    # directory that is about to go.
    control.set_workspace_status(workspace.id, "disabled")
    store = workspaces.store_for(workspace.id)
    live = store.active_run_ids()
    if live and not args.force:
        raise _AdminFailed(f"Workspace {workspace.id} has {len(live)} run(s) marked in progress, and is now disabled. "
                           "If the server is running, wait for them to end or restart it, then delete again. If the "
                           "server is stopped they are leftovers: repeat the command with --force. Nothing was deleted.")
    workspaces.delete(workspace.id)
    control.delete_workspace(workspace.id)
    control.audit(workspace.id, "operator", "workspace.deleted", {"forced": bool(live)})
    _say(f"Workspace {workspace.id} is deleted: its directory, its accounts, sessions, invitations and reset links. "
         "The audit rows stay (identifiers and counts only). Backups made earlier still contain it.")


# what an erasure's report counts beside the four figures always said, each said only when it is not zero
_ALSO_ERASED = {"events_rewritten": "ledger line(s) rewritten", "sources_blanked": "search record(s) blanked",
                "feature_rows": "remembered, marked or watched row(s) changed",
                "assessments_purged": "kept site assessment(s) removed", "profiles_rewritten": "saved profile(s) rewritten"}


def _say_unfinished(found: list[tuple[str, str]]) -> None:
    """Erasures that were started and never finished (``Store.unfinished_erasures``). No name is kept, so only whoever
    has it can file one again."""
    for ws_id, domain in found:
        _say(f"An erasure at {domain} in workspace {ws_id} is not finished; file it again: "
             f"python -m phiuto admin erase --name <their name> --domain {domain}")


def _admin_erase(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    """Erase a person from every workspace and file them in the global index.

    The fingerprint store is checked, not believed, exactly as ``Workspaces.erase_person`` checks it
    for a client's own request: ``Store._forget_adaptive`` swallows every ``sqlite3.Error``, so a
    read-only, locked or damaged ``adaptive.sqlite3`` leaves the company's layout fingerprints in
    place while the rest of the erasure goes through. The rows are counted before and after
    (``tenancy._fingerprints_for``); a workspace that kept any is named and the command exits
    non-zero, because an operator handling a data subject request — or a script reading the exit
    code — must never be told an erasure finished when part of it did not."""
    from .store import NAME_TOO_SHORT, Store, can_erase
    from .tenancy import _fingerprint_note, _fingerprints_for, searched_elsewhere

    name, domain = args.name.strip(), args.domain.strip()
    if not name or not domain:
        raise _AdminFailed("Both --name and --domain are required: a person is identified by their name and their "
                           "company's domain.")
    if not can_erase(name):
        raise _AdminFailed(NAME_TOO_SHORT)
    if control is not None:
        # The global index first, so the person is blocked everywhere even if no workspace exists yet.
        # The hash is computed by the one implementation (Store), on the control plane's pepper.
        with tempfile.TemporaryDirectory() as scratch:
            hasher = Store(Path(scratch) / "hash.sqlite3", pepper=control.erasure_pepper())
            try:
                control.add_erasure_hash(hasher.person_hash(name, domain))
                for entry in hasher.company_entries(domain):    # so that a workspace opened later looks for it too
                    control.add_erasure_hash(entry)
            except sqlite3.Error as exc:
                raise _AdminFailed(f"The global erasure index could not be written ({type(exc).__name__}). Nothing was "
                                   "erased: run the same command again.") from None
            finally:
                hasher.close()
    total = {"workspaces": 0, "runs_rewritten": 0, "people_removed": 0, "payloads_purged": 0, "versions_rewritten": 0}
    failures: list[tuple[str, str]] = []
    incomplete: list[tuple[str, int]] = []      # workspaces whose fingerprint rows are still there
    searching: list[tuple[str, int]] = []       # workspaces where a search is still going, in the server or a terminal
    unfinished: list[tuple[str, str]] = []      # earlier erasures that never finished, by the company's domain
    seen: set[str] = set()
    for ws_id, store in workspaces.each_store(failures):
        seen.add(ws_id)
        try:
            ws_dir = store.path.parent
            before = _fingerprints_for(ws_dir, domain)
            # asked before and after: one that started meanwhile may have read what was not yet rewritten
            elsewhere = searched_elsewhere(store)
            report = store.erase_person_report(name, domain,
                                               functools.partial(workspaces.erase_saved_profile, ws_id, name))
            report.update(_fingerprint_note(ws_id, ws_dir, domain, before))
            elsewhere |= searched_elsewhere(store)
        except Exception as exc:  # noqa: BLE001 — one damaged file must not leave the person in every other workspace
            failures.append((ws_id, type(exc).__name__))
            continue
        total["workspaces"] += 1
        for key, count in report.items():
            if not key.startswith("fingerprints_"):
                total[key] = total.get(key, 0) + count
        unfinished += [(ws_id, noted) for noted in store.unfinished_erasures()]
        if report.get("fingerprints_failed"):
            incomplete.append((ws_id, report["fingerprints_failed"]))
        if elsewhere:
            searching.append((ws_id, len(elsewhere)))
    if control is not None:
        for workspace in control.list_workspaces():     # one with no database yet may still have saved its options
            if workspace.id in seen:
                continue
            try:
                rewritten = workspaces.erase_saved_profile(workspace.id, name)
            except sqlite3.Error as exc:
                failures.append((workspace.id, type(exc).__name__))
                continue
            if rewritten:
                total["profiles_rewritten"] = total.get("profiles_rewritten", 0) + rewritten
    left = sum(count for _ws_id, count in incomplete)
    if control is not None:                                  # counts only — never the name
        detail = {**total, "failed": len(failures)}
        if left:        # the key grows only when something went wrong, as the API's report does
            detail["fingerprints_failed"] = left
        if searching:
            detail["searches_going"] = sum(count for _ws_id, count in searching)
        control.audit("", "operator", "person.erased", detail)
    _say(f"Erased across {total['workspaces']} workspace(s): {total['runs_rewritten']} stored run(s) rewritten, "
         f"{total['people_removed']} person record(s) removed, {total['payloads_purged']} cached page(s) purged, "
         f"{total['versions_rewritten']} stored Product Model or playbook version(s) rewritten"
         + "".join(f", {total[key]} {said}" for key, said in _ALSO_ERASED.items() if total.get(key)) + ".")
    _say("The person is in the global erasure index: no workspace will collect them again."
         if control is not None else "The person is in this machine's erasure index and will not be collected again.")
    # what Store.erase_person_report reaches, said as it is: the stored models and playbooks ARE searched
    _say("Not searched: the sellers' own uploaded documents. Stored Product Models and playbooks were searched and "
         "rewritten as well.")
    listed = ", ".join(f"{ws_id} ({count} row(s) left)" for ws_id, count in incomplete)
    if incomplete:
        # said on stdout beside the counts, in the API's words, so the operator reads the shortfall
        # in the same place as the result — and again on stderr below, with a non-zero exit
        _say(f"NOT finished in {len(incomplete)} workspace(s): {listed}. An erasure request did not remove every "
             "layout fingerprint stored for the person's company. Everything else the erasure reached was removed.")
    still = ", ".join(f"{ws_id} ({count} search(es))" for ws_id, count in searching)
    if searching:
        # such a search works from copies read before this, in a process of its own that this one cannot reach
        _say(f"NOT finished in {len(searching)} workspace(s): {still}. A search that was going during this erasure may "
             "write the person back. Run the same command again when it has ended; one waiting for the seller's review "
             "ends when it is approved or cancelled, when its wait runs out, or when the server restarts.")
    _say_unfinished(unfinished)
    _left_out(failures, "searched for the person")
    if searching and not incomplete:
        raise _AdminFailed(f"The erasure is not finished in {len(searching)} workspace(s): {still}. Do not report it as "
                           "finished: run the command again when those searches have ended.")
    if incomplete:
        raise _AdminFailed(f"The erasure is incomplete in {len(incomplete)} workspace(s): {listed}. Scrapling's "
                           "adaptive.sqlite3 there is read-only, locked by a crawl that is still running, or "
                           "damaged. Do not report this erasure as finished: free or repair those files, then run "
                           "the command again.")


_NO_GLOBAL_INDEX = ("The global erasure index belongs to the control plane, which exists in hosted mode only. Local "
                    "mode keeps its erasures in var/phiuto.sqlite3 itself, with no second tenant to suppress them "
                    "for and nothing to attribute or lift. Run this with PHIUTO_MODE=hosted and the server's "
                    "PHIUTO_SECRET and PHIUTO_DATA_DIR.")


def _admin_erasures(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    """What the shared index suppresses and who filed it. The reason the index records a workspace
    at all (``ControlPlane.add_erasure_hash``): an entry blanks a person in every OTHER workspace,
    so it may not be anonymous. This is the operator seeing it; ``unerase`` is lifting it."""
    if control is None:
        raise _AdminFailed(_NO_GLOBAL_INDEX)
    rows = control.list_erasures(args.workspace, limit=args.limit)
    if not rows:
        where = "" if args.workspace is None else (" for the operator" if args.workspace == ""
                                                   else f" for workspace {args.workspace}")
        _say(f"There is nothing in the global erasure index{where}.")
        return
    _say(f"{len(rows)} suppression(s) in the global erasure index, newest first — hash, date, who asked:")
    for row in rows:
        _say(f"  {row['hash']}  {row['created_at'][:10]}  {row['workspace_id'] or 'operator'}")
    _say("A hash names nobody: it is peppered and the pepper is derived from PHIUTO_SECRET, never stored here — so "
         "this listing cannot be read back into a person. Lift one with: python -m phiuto admin unerase <hash>")


def _admin_unerase(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    """Lift one suppression. The reversal the index had no path for: an entry filed by one workspace
    keeps every other workspace from collecting the person, and only the operator can undo that."""
    if control is None:
        raise _AdminFailed(_NO_GLOBAL_INDEX)
    # ``remove_erasure_hash`` matches ``hash=?`` exactly, and a hash is stored as SQLite's lower-case
    # hexdigest. A hash retyped in upper case, or with a stray character, would otherwise be answered
    # "is not in the global erasure index" — which reads as "this suppression does not exist". That
    # sentence has to keep meaning only what it says, so the shape is checked before the lookup.
    digest = args.hash.strip().casefold()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise _AdminFailed("That is not an erasure hash: an entry's hash is 64 hexadecimal characters, and upper "
                           "case is fine. Copy one from: python -m phiuto admin erasures")
    source = control.erasure_source(digest)
    if not control.remove_erasure_hash(digest):
        raise _AdminFailed(f"{digest} is not in the global erasure index. Nothing was changed. List what is there "
                           "with: python -m phiuto admin erasures")
    _say(f"Suppression {digest} is lifted; it was filed by {source or 'the operator'}. The audit row records that, "
         "against the workspace that asked, so the client's own audit shows what happened to their request.")
    _say("Only the index entry went. What was already erased in a workspace stays erased, and a workspace that "
         "filed this erasure still holds the person in its own index. What this undoes is the block on COLLECTING "
         "the person again in the workspaces that never asked.")


def _admin_sweep(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    """The retention sweep a server runs at boot and daily, now. In public mode that includes the anonymous half — the
    scouts past ``anon_retention_days`` deleted whole, as ``Runs.sweep_public`` deletes them (B1d, audit R6: this
    printed a success summary and never removed one). No scout of that age can still be running."""
    from .tenancy import Runs

    failures: list[tuple[str, str]] = []
    runs = Runs(workspaces, settings, hosting, control=control)
    swept = runs.sweep_all(failures=failures)
    expired = control.purge_expired() if control is not None else 0
    _say(f"Retention sweep over {swept['workspaces']} workspace(s): {swept['payloads']} cached page(s) older than "
         f"{hosting.payload_retention_days} days removed; {swept['runs']} run(s) older than {hosting.retention_days} "
         f"days emptied ({swept['events']} ledger event(s)); {expired} expired session, invitation or reset row(s) "
         "removed.")
    if hosting.public:
        deleted = asyncio.run(runs.sweep_public(failures=failures))
        _say(f"{deleted} anonymous scout(s) older than {hosting.anon_retention_days} days deleted, each recorded as "
             "public_run.deleted (retention).")
    _say_unfinished([(ws_id, noted) for ws_id, store in workspaces.each_store() for noted in store.unfinished_erasures()])
    _left_out(failures, "swept")


_BACKUP_STAMP = re.compile(r"^\d{8}T\d{6}Z$")
_STAMP_FORMAT = "%Y%m%dT%H%M%SZ"
# What a run killed mid-way leaves (kill -9, the OOM killer, a timeout's or systemd's SIGTERM: Python runs no `finally`
# for any of them): its dated work directory and, beside a target, a copy under its .partial name — often COMPLETE and
# owner-only, named like nothing the prune or a restore reads, so nothing removed it and the people erased since stayed in
# it with no time limit (review 2026-10-07). One is taken for left over once it is a day old: a run copying now is younger.
_PARTIAL_DIR = re.compile(r"^(\d{8}T\d{6}Z)\.[0-9a-f]{8}\.partial$")
_PARTIAL_COPY = re.compile(r"^(?:control|phiuto)\.sqlite3\.[0-9a-f]{8}\.partial$")
_ABANDONED_AFTER_S = 86400
# Held (an exclusive flock) by the one run that prunes a backup directory: two prunes of one directory each removed what
# the other was removing, and two of three overlapping runs exited 1 after their backups were written (review
# 2026-10-06). The file stays: it is not named like a stamp, so no prune takes it.
_PRUNE_LOCK = ".phiuto-backup.lock"
_MAX_KEEP_DAYS = 36500


def _positive_days(raw: str) -> int:
    """--keep-days: at least one, at most a century. 0 or a negative number would delete every dated backup but the one
    being written; past a century is no retention anyone promises, and a 310-digit number could not be made into a
    cutoff date at all (an OverflowError, after the copy was written)."""
    try:
        days = int(raw)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{raw!r} is not a whole number of days") from None
    if days < 1:
        raise argparse.ArgumentTypeError("--keep-days must be at least 1")
    if days > _MAX_KEEP_DAYS:
        raise argparse.ArgumentTypeError(f"--keep-days must be at most {_MAX_KEEP_DAYS} (a hundred years)")
    return days


def _prune_backups(root: Path, keep_days: int) -> tuple[int, list[str], int] | None:
    """Delete the dated backup directories under ``root`` older than ``keep_days`` days, and the work directories of runs
    stopped mid-way (``<stamp>.<8 hex>.partial``) whose stamp is more than a day old; anything not named like either is
    left alone. Returns how many dated backups went, the directories that would not go, each with its error (one that will
    not go does not keep the others), and how many leftover work directories went — or ``None`` when another run holds
    :data:`_PRUNE_LOCK`: it is pruning ``root`` now. A directory already gone when it is reached counts as none of them."""
    if not root.is_dir():
        return 0, [], 0
    lock = os.open(root / _PRUNE_LOCK, os.O_CREAT | os.O_RDWR, 0o600) if fcntl is not None else None
    try:
        if lock is not None:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return None
            except OSError:               # a share with no lock daemon (ENOLCK, EOPNOTSUPP): prune unlocked, as off POSIX
                logging.getLogger(__name__).warning("backup root %s does not support locks: pruning without one", root)
        now = datetime.now(timezone.utc).timestamp()
        cutoff, abandoned = now - keep_days * 86400, now - _ABANDONED_AFTER_S
        removed, stuck, left_over = 0, [], 0
        for child in sorted(root.iterdir()):
            if not child.is_dir() or child.is_symlink():
                continue
            partial = _PARTIAL_DIR.match(child.name)
            if not (partial or _BACKUP_STAMP.match(child.name)):
                continue
            try:
                made = datetime.strptime(partial.group(1) if partial else child.name,
                                         _STAMP_FORMAT).replace(tzinfo=timezone.utc).timestamp()
            except ValueError:                    # shaped like a stamp, not a date (20261399T000000Z): not ours to judge
                continue
            if made >= (abandoned if partial else cutoff):
                continue                          # a younger work directory may be a run that is copying now
            try:
                shutil.rmtree(child)
            except FileNotFoundError:             # removed meanwhile, by hand or by a run from before the lock
                continue
            except OSError as exc:
                stuck.append(f"{child.name} ({type(exc).__name__})")
                continue
            if partial:
                left_over += 1
            else:
                removed += 1
        return removed, stuck, left_over
    finally:
        if lock is not None:
            os.close(lock)                         # and the lock with it


def _within(path: Path, directory: Path) -> bool:
    """Whether ``path`` is ``directory`` or lies under it: by name once both are resolved, and as the same directory on
    disk for every part of ``path`` that exists — on a case-insensitive disk ``VAR`` is ``var``, and a bind mount is the
    same directory under another name."""
    home, target = directory.expanduser().resolve(), path.expanduser().resolve()
    if target == home or home in target.parents:
        return True
    try:
        return any(os.path.samefile(part, home) for part in (target, *target.parents) if part.exists())
    except OSError:
        return False


def _checked_copy(backup: Callable[[Path], Path], target: Path) -> Path:
    """One database copied to ``target`` by ``backup`` — a Store's or the control plane's, which writes a copy at the path
    it is given and runs SQLite's integrity check on it — through ``<name>.<random>.partial`` beside ``target``, renamed
    onto it only once that check passed. A copy that failed half-way (a full disk) stayed at ``target``: an empty file,
    which the integrity check calls "ok" (review 2026-10-06). Now whatever fails, the partial goes, and a good copy
    already at ``target`` stays until a checked one replaces it. The random part keeps two runs into one directory off
    each other's file."""
    partial = target.with_name(f"{target.name}.{secrets.token_hex(4)}.partial")
    try:
        backup(partial)
        os.replace(partial, target)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return target


def _sweep_partial_copies(dest: Path) -> tuple[int, list[str]]:
    """Remove the ``<name>.<8 hex>.partial`` copies that runs killed mid-way left beside the targets in ``dest`` — its top
    and each ``ws/<id>/``, where :func:`_admin_backup` writes — once last written more than a day ago: a younger one may be
    a run copying now. Only regular files: a symlink, or anything named otherwise, is never touched. Returns how many went
    and the ones that would not go, each with its error."""
    def listed(folder: Path) -> list[Path]:
        try:
            return sorted(folder.iterdir())
        except OSError:            # not there yet (a first run), or unreadable: the copy into it says so for itself
            return []

    cutoff = datetime.now(timezone.utc).timestamp() - _ABANDONED_AFTER_S
    ws = dest / "ws"
    folders = [dest, *(folder for folder in ([] if ws.is_symlink() else listed(ws))
                       if folder.is_dir() and not folder.is_symlink())]
    removed, stuck = 0, []
    for folder in folders:
        for entry in listed(folder):
            if not _PARTIAL_COPY.match(entry.name):
                continue
            try:
                info = entry.lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_mtime >= cutoff:
                    continue
                entry.unlink()
            except FileNotFoundError:
                continue
            except OSError as exc:
                stuck.append(f"{entry.relative_to(dest)} ({type(exc).__name__})")
                continue
            removed += 1
    return removed, stuck


def _put_in_place(work: Path, root: Path, moment: datetime) -> Path:
    """A finished run's directory renamed to its dated name. Two runs started in the same second want the same name: the
    later one takes the next free second (the name only dates the backup for the prune)."""
    for second in range(60):
        final = root / (moment + timedelta(seconds=second)).strftime(_STAMP_FORMAT)
        if final.exists() or final.is_symlink():
            continue
        try:
            work.rename(final)
        except OSError:
            if final.exists() or final.is_symlink():
                continue                           # taken in between
            raise
        return final
    raise FileExistsError(f"every dated name for the minute after {moment:%H:%M:%S} is taken in {root}")


def _admin_backup(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    """The backup, with SIGTERM turned into an exit: Python has no handler of its own, so a `timeout`, systemd or an
    orchestrator's stop killed the process where it stood, mid-copy, and the cleanup below never ran. SystemExit lets it."""
    def _terminated(signum, frame):
        raise SystemExit(128 + signum)
    try:
        previous = signal.signal(signal.SIGTERM, _terminated)
    except ValueError:                  # not the main thread (a test, an embedding): nothing to install
        previous = None
    try:
        _backup_copies(args, settings, hosting, control, workspaces)
    finally:
        if previous is not None:
            signal.signal(signal.SIGTERM, previous)


def _backup_copies(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    try:
        dest = Path(args.dir).expanduser()
    except RuntimeError:       # ~name/ for a user this machine does not have: it was "The command failed: RuntimeError"
        raise _AdminFailed(f"{args.dir} starts with ~ and a user name this machine does not have. Give the directory's "
                           "full path. Nothing was written.") from None
    # Refused in every mode. On an internet-facing server a backup in the volume it protects is lost with the volume, and
    # outlives the 30-day promise there (security plan data-05); in local mode the data dir holds the live database itself,
    # and `backup <data dir>` copied it onto itself and reported a backup (review 2026-10-06).
    if _within(dest, settings.data_dir):
        why = ("is lost with the volume it protects and keeps erased scouts past their retention" if hosting.internet_facing
               else "is lost with the directory it protects, and in the data directory itself it is the live database")
        raise _AdminFailed(f"{dest} is inside the data directory {settings.data_dir}: a backup there {why}. Back up to "
                           "another volume or host. Nothing was written.")
    keep_days = getattr(args, "keep_days", None)
    # before anything is copied: what runs killed mid-way left beside these targets (their work directories, in the dated
    # mode, go under the prune lock: _prune_backups)
    given = dest
    swept, unswept = _sweep_partial_copies(given)
    if swept:
        _say(f"Removed {swept} unfinished copy(ies) that backup runs stopped more than a day ago left in {given}.")
    root = work = moment = None
    if keep_days is not None:
        # dated subdirectories, and whatever is older than --keep-days is removed: a backup holds scouts the visitor
        # deleted or the sweep removed, so its life is bound to the retention it would otherwise outlive. The copies go
        # into a directory of this run's own, which no prune and no restore takes for a backup (it is not named like a
        # stamp), and it gets its dated name only once every copy in it passed its check: a run that fails half-way leaves
        # nothing, where it left an empty "newest backup" (review 2026-10-06)
        root, moment = dest, datetime.now(timezone.utc)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)     # a root made here is owner-only, as without --keep-days
        work = dest = root / f"{moment.strftime(_STAMP_FORMAT)}.{secrets.token_hex(4)}.partial"
        dest.mkdir(mode=0o700)
    else:
        dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    written: list[Path] = []
    failures: list[tuple[str, str]] = []
    try:
        if control is not None:
            written.append(_checked_copy(control.backup, dest / "control.sqlite3"))
        # anonymous scouts' workspaces are not backed up (decision 2026-10-07, FOUNDER-ACTIONS A7): disposable, kept 30
        # days, and a copy would hold what a visitor deleted — or retention removed — long after the promise ended
        skipped = control.public_workspace_ids() if control is not None else frozenset()
        for ws_id, store in workspaces.each_store(failures, skip=skipped):
            target = dest / "phiuto.sqlite3" if ws_id == "local" else dest / "ws" / ws_id / "phiuto.sqlite3"
            try:
                written.append(_checked_copy(store.backup, target))
            except Exception as exc:  # noqa: BLE001 — the other workspaces are still backed up, and this one is named
                failures.append((ws_id, type(exc).__name__))
        if work is not None and written:
            final = _put_in_place(work, root, moment)
            written, dest = [final / path.relative_to(work) for path in written], final
    except BaseException as exc:
        if work is not None:
            shutil.rmtree(work, ignore_errors=True)       # checked copies too: a run that failed leaves nothing
        if not isinstance(exc, Exception):
            raise
        # said as it is — "Nothing further was changed" was the generic sentence, and it was not true here
        if root is not None:
            said = f"nothing of it was kept, and the dated backups in {root} are as they were"
        elif written:
            said = (f"the {len(written)} copy(ies) that had passed their check replaced the earlier ones in {dest}, and "
                    "every other file there is as it was")
        else:
            said = f"no file in {dest} was changed"
        raise _AdminFailed(f"The backup failed ({type(exc).__name__}) and left no half-written copy: {said}. Check the "
                           "destination's free space and permissions, then run the command again.") from None
    if work is not None and not written:
        shutil.rmtree(work, ignore_errors=True)            # nothing was copied into it
    if not written and not failures:
        raise _AdminFailed(f"There is nothing to back up under {settings.data_dir}.")
    if written:
        _say(f"Backed up {len(written)} database(s) to {dest} through SQLite's online backup; each copy passed its "
             "integrity check and is readable by its owner only:")
        for path in written:
            _say(f"  {path}")
        _say("Not included: PDF originals still waiting to be read (ws/<id>/uploads), the scraping fingerprints"
             + (f" and the {len(skipped)} anonymous scout(s) kept now" if skipped else "") + ". "
             "A backup holds everything that was erased AFTER it was made as still present: re-apply erasures after "
             "a restore.")
    _left_out(failures, "backed up")
    if root is not None:                           # pruned only AFTER a whole backup: a failed one must not eat the old ones
        _prune_after_backup(root, keep_days)
    if unswept:
        raise _AdminFailed(f"The backup above succeeded; only {len(unswept)} unfinished copy(ies) that stopped runs left in "
                           f"{given} could not be removed: {', '.join(unswept)}. They hold data past its retention: remove "
                           "them by hand.")


def _prune_after_backup(root: Path, keep_days: int) -> None:
    """The prune that follows a good backup, said apart from it: a prune that fails exits non-zero, and says the backup
    above it succeeded — the generic "The command failed … Nothing further was changed" was printed instead, after a
    backup had been written and old ones deleted (review 2026-10-06)."""
    try:
        pruned = _prune_backups(root, keep_days)
    except OSError as exc:
        raise _AdminFailed(f"The backup above succeeded; only removing the dated backups older than {keep_days} days "
                           f"from {root} failed ({type(exc).__name__}). Remove them by hand, or run the command "
                           "again.") from None
    if pruned is None:
        _say(f"Dated backups older than {keep_days} days were left to the other backup run that is pruning {root} now.")
        return
    removed, stuck, left_over = pruned
    _say(f"Removed {removed} dated backup(s) older than {keep_days} days from {root}.")
    if left_over:
        _say(f"Removed {left_over} unfinished backup director(ies) that runs stopped more than a day ago left in {root}.")
    if stuck:
        raise _AdminFailed(f"The backup above succeeded; only the pruning failed: {len(stuck)} dated backup(s) older than "
                           f"{keep_days} days could not be removed from {root}: {', '.join(stuck)}. They hold data past its "
                           "retention: remove them by hand, then run the command again.")


# ── public mode: takedown, reapplying deletions after a restore, status (B1c; ledger Rulings 39, 66) ──

_CONTROL_PLANE_ONLY = {"delete-scout", "reapply-deletions", "status"}
_NEEDS_CONTROL_PLANE = ("This command reads the control plane, which exists in hosted and public mode only. Run it "
                        "with the environment the server runs with: PHIUTO_MODE, PHIUTO_SECRET, PHIUTO_PUBLIC_URL and "
                        "PHIUTO_DATA_DIR.")
# the two that remove anonymous scouts (B1d, audit R5): a hosted server has none, and a workspace id read from an audit
# row there would be a client's
_PUBLIC_ONLY = {"delete-scout", "reapply-deletions"}
_NEEDS_PUBLIC = ("This command removes anonymous scouts, which exist in public mode only. Run it with the environment "
                 "the public server runs with: PHIUTO_MODE=public, PHIUTO_SECRET, PHIUTO_PUBLIC_URL and "
                 "PHIUTO_DATA_DIR.")
_SHARE_TOKEN = re.compile(r"[a-f0-9]{32}")
_RUN_ID = re.compile(r"[a-f0-9]{12}")
_NOT_A_SCOUT_ID = ("That is neither a scout's share token — the 32 hexadecimal characters after the # of its link, "
                   "or the whole link — nor its run id (12 hexadecimal characters). Nothing was changed.")
_AFTER_A_RESTORE = ("Backups made earlier still contain it: after restoring one, run python -m phiuto admin "
                    "reapply-deletions.")


def _scout_named(given: str, control) -> tuple[str, str | None]:
    """``(run_id, workspace_id)`` of the scout ``given`` names — its link, its share token or its run id — with the
    workspace ``None`` when the control plane has no row for it. A token is looked up by its hash and nothing else;
    the token itself is never printed back, since it still opens the scout."""
    text = given.strip().rsplit("#", 1)[-1].strip().lower()
    if _SHARE_TOKEN.fullmatch(text):
        found = control.public_run(text)
        if found is None:
            raise _AdminFailed("There is no scout with that link: it was never issued, or its scout is already "
                               "deleted (a deleted scout's link opens nothing). Nothing was changed.")
        return found
    if _RUN_ID.fullmatch(text):
        return text, control.public_workspace_of(text)
    raise _AdminFailed(_NOT_A_SCOUT_ID)


def _in_progress(workspaces, ws_id: str) -> bool:
    """Whether the scout's own database marks a run in progress — the same check ``admin delete`` makes. This process
    cannot see a running server's memory; the row is what both processes can read."""
    try:
        with workspaces.reading(ws_id) as store:
            return bool(store.active_run_ids())
    except ValueError:
        return False                   # no directory (or no workspace id): nothing of it can be running


def _admin_delete_scout(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    """Take an anonymous scout down: its workspace directory, its handle row and — as its owner's delete does — an
    audit row, ``public_run.deleted`` with the reason ``takedown`` (``tenancy.finish_scout_removal``). The command
    runs BESIDE the server, which alone can stop a live run: a scout whose row says it is running is left to the
    server (its watchdog ends it within its time limit) unless the server is stopped and ``--force`` says the row is
    a leftover. Idempotent: a scout recorded as deleted is said to be so, and what a restore brought back of it goes."""
    from .tenancy import finish_scout_removal

    run_id, ws_id = _scout_named(args.scout, control)
    if ws_id is None:
        recorded = [d for d in control.public_deletions_since("1970-01-01") if d["run_id"] == run_id]
        on_disk = recorded and recorded[-1]["workspace_id"] in workspaces.all_ids()
        if not recorded:
            raise _AdminFailed(f"There is no scout {run_id}: no link was issued for that run id. Nothing was changed.")
        if not on_disk:
            _say(f"Scout {run_id} was already deleted ({recorded[-1]['reason']}, {recorded[-1]['ts']}). Nothing was "
                 "changed.")
            return
        ws_id = recorded[-1]["workspace_id"]        # its directory came back without its row: take that down too
    if _in_progress(workspaces, ws_id) and not args.force:
        raise _AdminFailed(f"Scout {run_id} is marked in progress. If the server is running, the server is running "
                           "it: wait for it to end (its time limit stops it), or delete it with its delete key "
                           "through the API. If the server is stopped, the mark is a leftover: repeat the command "
                           "with --force. Nothing was deleted.")
    try:
        workspaces.retire(ws_id)       # this process's own: nothing here reopens it while its directory goes
    except ValueError:
        pass                           # the row names no workspace id: no directory of ours holds it
    finish_scout_removal(workspaces, control, ws_id, run_id, reason="takedown")
    _say(f"Scout {run_id} is taken down: its workspace directory is deleted, its link opens nothing, and the deletion "
         f"is recorded (public_run.deleted, takedown). {_AFTER_A_RESTORE}")


def _admin_reapply_deletions(args: argparse.Namespace, settings: Settings, hosting: Hosting, control,
                             workspaces) -> None:
    """Delete again every anonymous scout that was deleted at or after ``--since`` and that a restored backup brought
    back — its directory, or its handle row with a link that works — each audited ``public_run.deleted`` with the
    reason ``reapplied`` (ledger Ruling 39). A restore overwrites the live ``control.sqlite3``, whose audit table then
    holds only what the backup held; ``--from`` reads the copy moved aside before the restore, which still holds the
    deletions. Nothing a deleted scout recorded can still be running — it was stopped before it was deleted — so no
    run is checked for. Idempotent: a scout already gone is counted, not touched.

    One scout that cannot be removed does not stop the others (B1d, audit R3): every other scout is still done, the
    ones that failed are named by run id with the error's type, and the exit is 1 — its row is kept, so the next run
    of the command finds it again."""
    from .control import ControlError, public_deletions_in
    from .tenancy import finish_scout_removal

    try:
        deletions = control.public_deletions_since(args.since)
    except ValueError:
        raise _AdminFailed("--since must be an ISO date or time, such as 2026-09-01 or 2026-09-01T12:00:00+00:00 "
                           "(UTC when it has no offset).") from None
    source = "the live audit table"
    if args.from_:
        try:
            before = Path(args.from_).expanduser()
        except RuntimeError:           # ~name/ for a user this machine does not have: it was "The command failed"
            raise _AdminFailed(f"{args.from_} starts with ~ and a user name this machine does not have. Give the file's "
                               "full path. Nothing was changed.") from None
        try:
            deletions = public_deletions_in(before, args.since) + deletions
        except sqlite3.Error:
            raise _AdminFailed(f"{args.from_} could not be read as a control database. Pass the control.sqlite3 "
                               "moved aside before the restore. Nothing was changed.") from None
        source = f"{args.from_} and the live audit table"
    scouts: dict[str, str] = {}
    for deletion in deletions:                  # one per scout: a takedown and its later reapplication are one scout
        scouts.setdefault(deletion["run_id"], deletion["workspace_id"])
    on_disk = set(workspaces.all_ids())
    redone = gone = 0
    failed: list[str] = []
    for run_id, ws_id in scouts.items():
        if ws_id not in on_disk and control.public_workspace_of(run_id) is None:
            gone += 1
            continue
        try:
            workspaces.retire(ws_id)
        except ValueError:
            pass                       # the row names no workspace id: no directory of ours holds it
        try:
            finish_scout_removal(workspaces, control, ws_id, run_id, reason="reapplied")
        except (OSError, sqlite3.Error, ControlError) as exc:
            failed.append(f"{run_id} ({type(exc).__name__})")
            continue
        redone += 1
    _say(f"Checked {len(scouts)} deleted scout(s) since {args.since}, from {source}: {redone} deleted again, {gone} "
         f"already gone" + (f", {len(failed)} could not be deleted again." if failed else "."))
    if not args.from_:
        _say("Only the live audit table was read. After a restore it holds only what the backup held: pass --from "
             "with the control.sqlite3 moved aside before the restore (DEPLOY.md, Restore).")
    if failed:
        raise _AdminFailed(f"{len(failed)} scout(s) could not be deleted again: {', '.join(failed)}. Every other scout "
                           "was done, and each of these keeps what the restore brought back of it: fix the cause (a "
                           "file the service cannot remove, a locked control database), then run the command again.")


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _admin_service_status(args: argparse.Namespace, settings: Settings, hosting: Hosting, control,
                          workspaces) -> None:
    """``admin status`` (ledger Ruling 66(b)): the service at a glance, from the control plane and the data dir, beside
    a running server or without one — numbers only. The refusals a running server has counted since it booted are in
    ITS memory, which this process cannot read: they are said to be missing, never printed as none."""
    failures: list[tuple[str, str]] = []
    in_progress = sum(len(store.active_run_ids()) for _ws_id, store in workspaces.each_store(failures))
    today = control.spend_rows_today()
    reserved = [row["cost_eur"] for row in today if not row["settled"]]
    settled = [row["cost_eur"] for row in today if row["settled"]]
    day = datetime.now(timezone.utc).date().isoformat()
    _say(f"Phiuto, {hosting.mode} mode — from the control plane and the data dir (UTC day {day}):")
    if hosting.public:
        stored, oldest = control.public_runs_stored()
        _say(f"  Spend today     €{sum(reserved) + sum(settled):.2f} of the €{hosting.max_daily_spend_eur:.2f} "
             f"ceiling: €{sum(reserved):.2f} reserved by {_count(len(reserved), 'unsettled scout')}, "
             f"€{sum(settled):.2f} settled by {_count(len(settled), 'scout')}")
        _say(f"  In progress     {_count(in_progress, 'run')} marked in progress")
        since = f"; the oldest started {oldest[:10]}" if oldest else ""
        _say(f"  Scouts          {stored} stored{since}; each is deleted {hosting.anon_retention_days} days after it "
             "started")
        for line in _public_numbers(settings, hosting):
            _say(line)
    else:
        _say(f"  Workspaces      {len(control.list_workspaces())}")
        _say(f"  In progress     {_count(in_progress, 'run')} marked in progress")
        _say(f"  Retention       results {hosting.retention_days} days, cached pages {hosting.payload_retention_days} "
             "days")
    _say("  Refusals        not shown: a running server counts them in its own memory, which this command cannot read")
    _left_out(failures, "read")


_ADMIN = {"invite": _admin_invite, "reset-link": _admin_reset_link, "workspaces": _admin_workspaces,
          "disable": _admin_status, "enable": _admin_status, "delete": _admin_delete, "erase": _admin_erase,
          "erasures": _admin_erasures, "unerase": _admin_unerase, "sweep": _admin_sweep, "backup": _admin_backup,
          "delete-scout": _admin_delete_scout, "reapply-deletions": _admin_reapply_deletions,
          "status": _admin_service_status}


def _admin(args: argparse.Namespace) -> int:
    hosting = _hosting_or_exit()
    if hosting is None:
        return 2
    if args.admin_cmd in _HOSTED_ONLY and not hosting.hosted:
        print(_NEEDS_HOSTED, file=sys.stderr)
        return 2
    if args.admin_cmd in _PUBLIC_ONLY and not hosting.public:
        print(_NEEDS_PUBLIC, file=sys.stderr)
        return 2
    if args.admin_cmd in _CONTROL_PLANE_ONLY and not hosting.internet_facing:
        print(_NEEDS_CONTROL_PLANE, file=sys.stderr)
        return 2
    if hosting.public:
        # the scouts log at INFO, as `serve` has it (B1d review M-1): a takedown's, a reapplication's or a sweep's
        # `scout_deleted` lines (tenancy.finish_scout_removal) go to THIS command's output — the operator's terminal
        # under `docker compose exec`, not the container log — beside the audit rows in control.sqlite3
        logging.getLogger("phiuto.scouts").setLevel(logging.INFO)
    from .control import ControlError
    from .tenancy import open_tenancy

    settings = _settings_or_exit()
    if settings is None:
        return 2
    control = workspaces = None
    try:
        control, workspaces = open_tenancy(settings, hosting)
        _ADMIN[args.admin_cmd](args, settings, hosting, control, workspaces)
        return 0
    except (_AdminFailed, ControlError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 — a sentence and a non-zero exit, never a traceback that may hold a value
        print(f"The command failed: {type(exc).__name__}. Nothing further was changed.", file=sys.stderr)
        logging.getLogger("phiuto.admin").debug("admin command failed", exc_info=True)
        return 1
    finally:
        if workspaces is not None:
            workspaces.close_all()
        if control is not None:
            control.close()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="phiuto", description="Goal-driven lead engine — local demo and hosted product.")
    sub = parser.add_subparsers(dest="cmd")
    serve = sub.add_parser("serve", help="serve the UI and the API (default)")
    serve.add_argument("--host", default="")
    serve.add_argument("--port", type=int, default=0)
    run = sub.add_parser("run", help="run once from the terminal (local mode)")
    run.add_argument("website")
    run.add_argument("-n", "--leads", type=int, default=None)
    run.add_argument("--geo", action="append", default=[])
    run.add_argument("--budget", type=float, default=None, help="hard ceiling in EUR")
    run.add_argument("--minutes", type=float, default=None, help="hard wall-clock ceiling in minutes")
    run.add_argument("--brief", default="", help="anything else the search should know, in your words")
    run.add_argument("--exclude", action="append", default=[], help="a company never to return (name or domain; repeatable)")
    run.add_argument("--plan-only", action="store_true", help="show the plan and its estimated cost, and search nothing")
    run.add_argument("--yes", action="store_true", help="search without being asked first")

    watching = sub.add_parser("watch", help="standing scouts: an approved search that runs again on a schedule (local mode)")
    wsub = watching.add_subparsers(dest="watch_cmd", required=True)
    add = wsub.add_parser("add", help="keep a finished run scouting")
    add.add_argument("run_id")
    approve = wsub.add_parser("approve", help="approve a scout that waits for it")
    approve.add_argument("id")
    for command in (add, approve):
        command.add_argument("--yes", action="store_true", help="say yes to the printed terms without being asked")
    change = wsub.add_parser("set", help="change a scout's terms; spending more waits for approve")
    change.add_argument("id")
    for command, every in ((add, 7), (change, None)):
        command.add_argument("--every", type=int, choices=(1, 7, 14, 30), default=every, help="days between two runs")
        command.add_argument("--budget", type=float, default=None, help="ceiling in EUR for one run")
        command.add_argument("--minutes", type=float, default=None, help="wall-clock ceiling for one run")
        command.add_argument("--month-cap", type=float, default=None, help="ceiling in EUR for a calendar month")
    wsub.add_parser("list", help="every scout, what it did last and what it spent this month")
    for name, text in (("pause", "stop a scout being due"), ("resume", "make a paused scout due again"),
                       ("rm", "delete a scout")):
        wsub.add_parser(name, help=text).add_argument("id")
    wsub.add_parser("run-due", help="run what is due now, then exit (for cron or a systemd timer)")

    doctor = sub.add_parser("doctor", help="check this machine and its settings before the first run; --online also tries the key")
    doctor.add_argument("--online", action="store_true", help="one tiny call on your own key: does it work, may it use moderation")

    history = sub.add_parser("history", help="what a workspace's runs cost per seam and which sources paid, as counts")
    history.add_argument("workspace", nargs="?", default="local", help="a hosted workspace's id (default: local)")

    jev_help = ("benchmark and test the Jev System One decision engine at TypeSafe's own address, with the key in "
                "TYPESAFE_API_KEY, the one a scout uses: never on the command line, where every process list shows it")
    test_jev = sub.add_parser("test-jev", help=jev_help, description=jev_help)
    test_jev.add_argument("--iterations", type=int, default=5, help="number of benchmark iterations (default: 5)")

    admin = sub.add_parser("admin", help="operator commands for the hosted product")
    asub = admin.add_subparsers(dest="admin_cmd", required=True)
    invite = asub.add_parser("invite", help="print a one-use sign-up link")
    invite.add_argument("--name", default="", help="the name of the workspace the invitation creates")
    invite.add_argument("--workspace", default="", help="join this existing workspace instead of creating one")
    invite.add_argument("--ttl-hours", type=float, default=168.0)
    listing = asub.add_parser("workspaces", help="list workspaces")
    listing.add_argument("--users", action="store_true", help="also list each workspace's sign-in addresses")
    for name, text in (("disable", "sign a workspace's members out and refuse their sign-in"),
                       ("enable", "let a disabled workspace sign in again")):
        asub.add_parser(name, help=text).add_argument("id")
    delete = asub.add_parser("delete", help="delete a workspace and everything it holds")
    delete.add_argument("id")
    delete.add_argument("--yes", action="store_true", help="do not ask for the id to be typed again")
    delete.add_argument("--force", action="store_true", help="delete although runs are marked in progress")
    asub.add_parser("reset-link", help="print a one-use password-reset link").add_argument("email")
    erase = asub.add_parser("erase", help="erase a person from EVERY workspace and block re-collection")
    erase.add_argument("--name", required=True)
    erase.add_argument("--domain", required=True)
    erasures = asub.add_parser("erasures", help="what the global erasure index suppresses, and which client asked")
    # default None, not "": None reads across workspaces, "" is the operator's own erasures
    erasures.add_argument("--workspace", default=None, help='only this workspace\'s; "" for the operator\'s own')
    erasures.add_argument("--limit", type=int, default=100)
    asub.add_parser("unerase", help="lift one suppression so the person can be collected again").add_argument("hash")
    asub.add_parser("sweep", help="run the retention sweep now")
    backup = asub.add_parser("backup", help="consistent copies of every database")
    backup.add_argument("dir")
    backup.add_argument("--keep-days", type=_positive_days, default=None, dest="keep_days",
                        help="write into a dated subdirectory of dir and delete dated backups there older than this")
    takedown = asub.add_parser("delete-scout",
                               help="take an anonymous scout down (public mode), recorded as a takedown")
    takedown.add_argument("scout",
                          help="its link, its share token (the 32 characters after #) or its 12-character run id")
    takedown.add_argument("--force", action="store_true",
                          help="delete although its row says it is running (only with the server stopped)")
    reapply = asub.add_parser("reapply-deletions",
                              help="after restoring a backup, delete again the scouts deleted since")
    reapply.add_argument("--since", required=True, help="an ISO date or time (UTC without an offset): the backup's")
    reapply.add_argument("--from", dest="from_", default="",
                         help="the control.sqlite3 moved aside BEFORE the restore; without it only the live audit "
                              "table is read, which the restore has overwritten with the backup's")
    asub.add_parser("status", help="spend today, runs in progress, what is stored (hosted and public mode)")
    return parser


def _history(args: argparse.Namespace) -> int:
    """Read-only: the database is opened with ``mode=ro`` and nothing is created or migrated."""
    from .history import workspace_report

    settings = _settings_or_exit()
    if settings is None:
        return 2
    try:
        print(json.dumps(workspace_report(settings.data_dir, args.workspace), indent=2, ensure_ascii=False))
    except ValueError as exc:
        print(f"\n{exc}\n", file=sys.stderr)
        return 2
    return 0


def _test_jev(args: argparse.Namespace) -> int:
    from .jev import TYPESAFE_API_URL, run_diagnostics

    settings = _settings_or_exit()
    if settings is None:
        return 2
    # From the environment only: a --key argument sat in every process list for as long as the run lasted, and its help
    # invited an OpenRouter key, which run_diagnostics would have sent to TypeSafe (review 2026-10-06).
    key = settings.typesafe_api_key
    # run_diagnostics builds its client on TYPESAFE_API_URL whatever TYPESAFE_BASE_URL says, and printed the latter as the
    # target: the address printed is now the one posted to, and a key set for another address is not sent to this one
    if key.startswith("sk-or-"):
        print("That is an OpenRouter key: test-jev calls TypeSafe's own address and nothing else, so it is not sent. "
              "Nothing was sent.", file=sys.stderr)
        return 2
    if key and settings.typesafe_base_url != TYPESAFE_API_URL:
        print(f"test-jev calls TypeSafe's own address ({TYPESAFE_API_URL}) and nothing else, and TYPESAFE_BASE_URL names "
              f"another ({settings.typesafe_base_url}): the key meant for that one is not sent to TypeSafe. Unset "
              "TYPESAFE_BASE_URL to test TypeSafe. Nothing was sent.", file=sys.stderr)
        return 2
    print(f"\n--- Jev System One Decision Engine Diagnostics ---")
    print(f"Target URL:    {TYPESAFE_API_URL}")
    print(f"API Key:       {'[CONFIGURED]' if key else '[MOCK/OFFLINE MODE]'}")
    print(f"Iterations:    {args.iterations}\n")

    res = asyncio.run(run_diagnostics(key, iterations=args.iterations))
    print(f"Status:        {res['status']}")
    print(f"Noul Test:     p={res['noul_prob']:.3f} (Passed: {res['noul_passed']})")
    print(f"Choice Test:   choice={res['choice']} conf={res['choice_conf']:.2f}")
    print(f"Score Test:    score={res['score']:.2f}/2.0 conf={res['score_conf']:.2f}")
    print(f"Latency p50:   {res['latency_p50_ms']:.1f}ms")
    print(f"Latency p95:   {res['latency_p95_ms']:.1f}ms")
    print(f"Est Cost:      €{res['est_cost_eur']:.6f} per 1,000 decisions")
    print(f"All Invariants Satisfied: {res['all_passed']}\n")
    return 0 if res["all_passed"] else 1


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    args = _parser().parse_args(argv)
    if args.cmd == "run":
        return _run(args)
    if args.cmd == "watch":
        return _watch(args)
    if args.cmd == "test-jev":
        return _test_jev(args)
    if args.cmd == "history":
        return _history(args)
    if args.cmd == "doctor":
        from . import doctor
        return doctor.main(check_online=args.online)      # it reads the settings itself: a data dir it cannot create is a FAIL
    if args.cmd == "admin":
        return _admin(args)
    if args.cmd is None:
        args.host, args.port = "", 0
    return _serve(args)


if __name__ == "__main__":
    raise SystemExit(main())
