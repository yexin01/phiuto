"""Command line.

    uv run python -m phiuto                 # serve the UI (local: http://127.0.0.1:8000)
    uv run python -m phiuto run <website>   # one run in the terminal, report written to var/ (local mode only)
    PHIUTO_OFFLINE=1 uv run python -m phiuto run nordlys.example   # no key, synthetic web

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
import json
import logging
import os
import re
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from .config import Settings, get_settings
from .hosting import Hosting, HostingConfigError, load_hosting
from .models import RunOptions


def _hosting_or_exit() -> Hosting | None:
    """``None`` after printing why: a misconfigured hosted mode must not start anything."""
    try:
        return load_hosting()
    except HostingConfigError as exc:
        print(f"\n{exc}\n", file=sys.stderr)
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

    settings = get_settings()
    host, port = args.host or settings.host, args.port or settings.port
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


async def _run_once(website: str, options: RunOptions) -> int:
    from .deliver import to_csv, to_html
    from .engine import Engine
    from .models import RunResult
    from .store import Store

    settings = get_settings()
    if not settings.has_key:
        print("OPENAI_API_KEY is not set (backend/.env). Or use PHIUTO_OFFLINE=1.", file=sys.stderr)
        return 2
    from .tenancy import claim_run, release_run

    store = Store(settings.db_path)
    engine = Engine(settings, store)
    run_id = engine.start(website, options)
    # claimed before the task takes a step: a server started beside this terminal must not close
    # the run as "interrupted" while it is still going (tenancy.claim_run)
    claim = claim_run(settings.data_dir, run_id)
    seen = 0
    handle = engine.handles[run_id]
    try:
        while handle.task and not handle.task.done():
            await asyncio.sleep(0.4)
            for ev in store.events_after(run_id, seen):
                seen = ev["seq"]
                print(f"  [{ev['kind']:<8}] {ev['message']}")
    finally:
        if handle.task and not handle.task.done():
            handle.task.cancel()                    # Ctrl-C: the engine closes the row as cancelled…
            await asyncio.gather(handle.task, return_exceptions=True)
        release_run(settings.data_dir, run_id, claim)   # …and only then is the claim given up
    for ev in store.events_after(run_id, seen):
        print(f"  [{ev['kind']:<8}] {ev['message']}")
    run = store.get_run(run_id)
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
    print(f"  Report: {out / 'report.html'}\n")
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
    options = RunOptions(n_leads=args.leads, geographies=args.geo, budget_eur=args.budget)
    return asyncio.run(_run_once(args.website, options))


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


def _versions_rewritten(store) -> int:
    """How many stored Product Model and playbook versions the erasure just made in ``store`` rewrote.
    ``erase_person_report`` returns the counts the API has always carried; this one it writes into the
    workspace ledger's ``erasure_applied`` entry, the last one of which is that erasure's."""
    from .store import WORKSPACE_LEDGER

    entries = [e for e in store.events_after(WORKSPACE_LEDGER, 0) if e["kind"] == "erasure_applied"]
    count = (entries[-1]["data"] or {}).get("versions_rewritten", 0) if entries else 0
    return count if isinstance(count, int) and not isinstance(count, bool) else 0


def _admin_erase(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    """Erase a person from every workspace and file them in the global index.

    The fingerprint store is checked, not believed, exactly as ``Workspaces.erase_person`` checks it
    for a client's own request: ``Store._forget_adaptive`` swallows every ``sqlite3.Error``, so a
    read-only, locked or damaged ``adaptive.sqlite3`` leaves the company's layout fingerprints in
    place while the rest of the erasure goes through. The rows are counted before and after
    (``tenancy._fingerprints_for``); a workspace that kept any is named and the command exits
    non-zero, because an operator handling a data subject request — or a script reading the exit
    code — must never be told an erasure finished when part of it did not."""
    from .store import Store
    from .tenancy import _fingerprint_note, _fingerprints_for

    name, domain = args.name.strip(), args.domain.strip()
    if not name or not domain:
        raise _AdminFailed("Both --name and --domain are required: a person is identified by their name and their "
                           "company's domain.")
    if control is not None:
        # The global index first, so the person is blocked everywhere even if no workspace exists yet.
        # The hash is computed by the one implementation (Store), on the control plane's pepper.
        with tempfile.TemporaryDirectory() as scratch:
            hasher = Store(Path(scratch) / "hash.sqlite3", pepper=control.erasure_pepper())
            try:
                control.add_erasure_hash(hasher.person_hash(name, domain))
            finally:
                hasher.close()
    total = {"workspaces": 0, "runs_rewritten": 0, "people_removed": 0, "payloads_purged": 0, "versions_rewritten": 0}
    failures: list[tuple[str, str]] = []
    incomplete: list[tuple[str, int]] = []      # workspaces whose fingerprint rows are still there
    for ws_id, store in workspaces.each_store(failures):
        try:
            ws_dir = store.path.parent
            before = _fingerprints_for(ws_dir, domain)
            report = store.erase_person_report(name, domain)
            report.update(_fingerprint_note(ws_id, ws_dir, domain, before))
        except Exception as exc:  # noqa: BLE001 — one damaged file must not leave the person in every other workspace
            failures.append((ws_id, type(exc).__name__))
            continue
        total["workspaces"] += 1
        for key in ("runs_rewritten", "people_removed", "payloads_purged"):
            total[key] += report[key]
        total["versions_rewritten"] += _versions_rewritten(store)
        if report.get("fingerprints_failed"):
            incomplete.append((ws_id, report["fingerprints_failed"]))
    left = sum(count for _ws_id, count in incomplete)
    if control is not None:                                  # counts only — never the name
        detail = {**total, "failed": len(failures)}
        if left:        # the key grows only when something went wrong, as the API's report does
            detail["fingerprints_failed"] = left
        control.audit("", "operator", "person.erased", detail)
    _say(f"Erased across {total['workspaces']} workspace(s): {total['runs_rewritten']} stored run(s) rewritten, "
         f"{total['people_removed']} person record(s) removed, {total['payloads_purged']} cached page(s) purged, "
         f"{total['versions_rewritten']} stored Product Model or playbook version(s) rewritten.")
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
    _left_out(failures, "searched for the person")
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
    _left_out(failures, "swept")


def _admin_backup(args: argparse.Namespace, settings: Settings, hosting: Hosting, control, workspaces) -> None:
    dest = Path(args.dir).expanduser()
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    written: list[Path] = []
    failures: list[tuple[str, str]] = []
    if control is not None:
        written.append(control.backup(dest / "control.sqlite3"))
    for ws_id, store in workspaces.each_store(failures):
        target = dest / "phiuto.sqlite3" if ws_id == "local" else dest / "ws" / ws_id / "phiuto.sqlite3"
        try:
            written.append(store.backup(target))
        except Exception as exc:  # noqa: BLE001 — the other workspaces are still backed up, and this one is named
            failures.append((ws_id, type(exc).__name__))
    if not written and not failures:
        raise _AdminFailed(f"There is nothing to back up under {settings.data_dir}.")
    _say(f"Backed up {len(written)} database(s) to {dest} through SQLite's online backup; each copy passed its "
         "integrity check and is readable by its owner only:")
    for path in written:
        _say(f"  {path}")
    _say("Not included: PDF originals still waiting to be read (ws/<id>/uploads) and the scraping fingerprints. "
         "A backup holds everything that was erased AFTER it was made as still present: re-apply erasures after "
         "a restore.")
    _left_out(failures, "backed up")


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
            deletions = public_deletions_in(Path(args.from_).expanduser(), args.since) + deletions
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

    settings = get_settings()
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

    test_jev = sub.add_parser("test-jev", help="benchmark and test Jev System One decision engine")
    test_jev.add_argument("--key", default="", help="TypeSafe or OpenRouter API key (defaults to PHIUTO_JEV_API_KEY)")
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
    asub.add_parser("backup", help="consistent copies of every database").add_argument("dir")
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


def _test_jev(args: argparse.Namespace) -> int:
    from .jev import run_diagnostics

    settings = get_settings()
    key = args.key or settings.jev_api_key or os.environ.get("PHIUTO_JEV_API_KEY", "")
    print(f"\n--- Jev System One Decision Engine Diagnostics ---")
    print(f"Target URL:    {settings.jev_api_url}")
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
    if args.cmd == "test-jev":
        return _test_jev(args)
    if args.cmd == "admin":
        return _admin(args)
    if args.cmd is None:
        args.host, args.port = "", 0
    return _serve(args)


if __name__ == "__main__":
    raise SystemExit(main())
