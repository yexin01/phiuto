"""``python -m phiuto.evalkit`` — operator commands. They read stored runs and never change one.

``compare`` exits 0 when the change passes the ratchet, 1 when something regressed, 3 when nothing regressed but
it did not pass (nothing improved, too few cases to tell, or two cards built with different marks), and 2 when nothing
was judged (a usage error, or a file that could not be read). A gate accepts 0 only; a check that nothing was seen to
get worse accepts 0 and 3 (docs/adr/0028)."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..config import Settings, get_settings
from ..store import Store
from . import criteria, dbread, jevreport, scorecard
from .economics import summarise
from .ratchet import DEFAULT_GATES, EXIT_CODES, STAGES, parse_gate, ratchet
from .stats import clopper_pearson, wilson
from .versions import difference, manifest


def _path(raw: str) -> Path:
    """A path argument with ``~`` expanded, as the sheets always were. ``~name/`` for a user this machine does not have makes
    ``Path.expanduser`` raise RuntimeError, which was a traceback: it is a usage error now."""
    try:
        return Path(raw).expanduser()
    except RuntimeError:
        raise argparse.ArgumentTypeError(f"{raw} starts with ~ and a user name this machine does not have") from None


def _settings(parser: argparse.ArgumentParser) -> Settings:
    """The server's settings, or a usage error: ``get_settings`` creates the data directory, and a PHIUTO_DATA_DIR it cannot
    create — or one with a ``~name/`` for a user this machine does not have — was a traceback."""
    try:
        return get_settings()
    except (OSError, RuntimeError, ValueError) as exc:
        parser.error(f"the data directory (PHIUTO_DATA_DIR) cannot be used ({type(exc).__name__}): point it at a directory "
                     "this user can create; a ~name/ prefix must name a user on this machine")


def _from_database(parser: argparse.ArgumentParser, path: Path, read: Callable[[sqlite3.Connection], Any]) -> Any:
    """``read`` over a workspace database opened read-only; what is wrong with the path or the file is a usage error."""
    if not path.is_file():
        parser.error(f"no store at {path}")
    try:
        with closing(dbread.open_readonly(path)) as conn:
            return read(conn)
    except sqlite3.Error as exc:
        parser.error(f"{path} could not be read ({type(exc).__name__})")
    except ValueError as exc:       # not a workspace database, or a --run-id it does not hold
        parser.error(str(exc))


def _workspace(parser: argparse.ArgumentParser, data_dir: Path | None) -> Store:
    """The configured (or ``--data-dir``) workspace, opened read-only; what is wrong with it is a usage error."""
    settings = _settings(parser)
    db = (data_dir / settings.db_path.name) if data_dir else settings.db_path
    if not db.is_file():
        parser.error(f"no store at {db}")
    try:
        return dbread.ReadOnlyStore(db)
    except sqlite3.Error as exc:
        parser.error(f"{db} could not be read ({type(exc).__name__})")
    except ValueError as exc:
        parser.error(str(exc))


def _labels(conn: sqlite3.Connection) -> scorecard.Labels:
    rows = dbread.marks(conn)
    return scorecard.labels_of(rows, dbread.runs_by_id(conn, {run_id for run_id, _lead, _mark in rows}))


def _json_file(parser: argparse.ArgumentParser, path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError) as exc:    # the last: nested deeper than it can be read
        parser.error(f"{path} could not be read as JSON ({type(exc).__name__})")


def _create(parser: argparse.ArgumentParser, path: Path, text: str) -> None:
    """A new owner-only file: a scorecard somebody compares against is never silently replaced."""
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError as exc:
        parser.error(f"{path} could not be created ({type(exc).__name__}): choose a new file in an existing folder")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)


def _printed(card: dict[str, Any]) -> dict[str, Any]:
    """A card for the screen: its cases and its marks as counts."""
    families = {name: {"cases": len(found), "right": sum(found.values())}
                for name, found in (card.get("cases") or {}).items()}
    return {**card, "cases": families, "unjudged": len(card.get("unjudged") or []),
            "labels": {kind: len(found) for kind, found in card["labels"].items()}}


def _compare(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    try:
        before, after = (scorecard.load(_json_file(parser, path)) for path in (args.before, args.after))
        gates = DEFAULT_GATES
        if args.gates:
            given = _json_file(parser, args.gates)
            if not isinstance(given, dict):
                raise ValueError("a gates file holds one object: gate name -> gate")
            gates = {name: parse_gate(name, gate) for name, gate in given.items()}
        verdict = ratchet(before, after, gates, stage=args.stage)
        printed = {"before": _printed(before), "after": _printed(after),
                   "manifest_difference": difference(before.get("manifest"), after.get("manifest")),
                   "gates": {name: asdict(gate) for name, gate in gates.items()}, "verdict": verdict.as_dict()}
        text = json.dumps(printed, indent=2, ensure_ascii=False)
    except (ValueError, TypeError, AttributeError) as exc:      # the last two: a card of the right kind, wrong inside
        parser.error(str(exc))
    except Exception as exc:    # noqa: BLE001 — whatever else a file holds: an uncaught error exits 1, "regressed"
        parser.error(f"the scorecards could not be compared ({type(exc).__name__})")
    print(text)
    return EXIT_CODES[verdict.outcome]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m phiuto.evalkit", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    eco = sub.add_parser("economics", help="cost per qualified lead over the stored runs (estimates)")
    eco.add_argument("--data-dir", type=_path, default=None, help="defaults to the configured data dir")
    ivl = sub.add_parser("interval", help="the 95%% interval for k correct out of n")
    ivl.add_argument("k", type=int)
    ivl.add_argument("n", type=int)
    cal = sub.add_parser("calibration", help="are the confidence dials right as often as they claim? (marks vs scores)")
    cal.add_argument("--data-dir", type=_path, default=None, help="defaults to the configured data dir")
    sub.add_parser("versions", help="the code, formula, prompts and models behind a result")
    lab = sub.add_parser("labels", help="write the sheet a human labels: every delivered lead, plus a sample of the rejected set")
    lab.add_argument("out", type=_path, help="CSV to create (owner-only; refuses to overwrite)")
    lab.add_argument("--run-id", action="append", default=None, help="only this run (repeatable); default every finished run")
    lab.add_argument("--rejected", type=int, default=0, help="how many rejected companies to add, for the false-reject audit")
    lab.add_argument("--data-dir", type=_path, default=None, help="defaults to the configured data dir")
    liv = sub.add_parser("liverun", help="cost, wall time and yield over finished runs: median, p90, max with n")
    liv.add_argument("--run-id", action="append", default=None)
    liv.add_argument("--dashboard-usd", type=float, default=None, help="what the provider's usage page shows for these runs")
    liv.add_argument("--data-dir", type=_path, default=None, help="defaults to the configured data dir")
    sco = sub.add_parser("score", help="precision per dial with intervals, kappa between labellers, the plan's gates")
    sco.add_argument("sheets", type=_path, nargs="+", help="one labelled CSV per labeller")
    card = sub.add_parser("scorecard", help="what a set of finished runs delivered, as the file compare reads")
    card.add_argument("db", type=_path, help="a workspace database; opened read-only")
    card.add_argument("--run-id", action="append", default=None, help="only this run (repeatable); default every finished run")
    card.add_argument("--k", type=int, default=scorecard.DEFAULT_K, help="precision at k (default %(default)s, the one the default gates read)")
    card.add_argument("--manifest", type=_path, default=None,
                      help="what `versions` printed when these runs were made; default: what the database recorded with "
                           "them, else the code building the card")
    card.add_argument("--out", type=_path, default=None, help="file to create (owner-only; refuses to overwrite)")
    cmp_ = sub.add_parser("compare", help="did a change make the scout better or worse? two scorecards through the ratchet")
    cmp_.add_argument("before", type=_path, help="a scorecard, a liverun report or a run result, as JSON")
    cmp_.add_argument("after", type=_path, help="the same, under the changed behaviour")
    cmp_.add_argument("--gates", type=_path, default=None, help="a JSON object of gates that replaces the default ones")
    cmp_.add_argument("--stage", choices=STAGES[:-1], default="off", help="where the change stands now (default off)")
    cri = sub.add_parser("criteria", help="which criteria reject, which cannot be decided, and whether confidence holds")
    cri.add_argument("db", type=_path, help="a workspace database; opened read-only")
    jev = sub.add_parser("jev", help="Jev's verdicts per seam and model version, from the event ledger")
    jev.add_argument("db", type=_path, help="a workspace database; opened read-only")
    args = parser.parse_args(argv)

    if args.command == "economics":
        print(json.dumps(summarise(_workspace(parser, args.data_dir)), indent=2, ensure_ascii=False))
    elif args.command == "calibration":
        store = _workspace(parser, args.data_dir)
        from ..calibration import report
        print(json.dumps({dial: asdict(report(store.calibration_pairs(dial), dial))
                          for dial in ("company_fit", "person_identification")}, indent=2, ensure_ascii=False))
    elif args.command in ("labels", "liverun"):
        from . import liverun
        store = _workspace(parser, args.data_dir)
        if args.command == "labels":
            try:
                count = liverun.write_sheet(liverun.label_rows(store, args.run_id, args.rejected), args.out)
            except FileExistsError:
                parser.error(f"{args.out} already exists: a sheet holds somebody's labels and is never overwritten")
            except liverun.UnknownRuns as exc:          # before the sheet is created: nothing is written
                parser.error(str(exc))
            print(f"wrote {count} row(s) to {args.out} (owner-only). Fill company_fit, person_correct, route_on_page, "
                  "evidence_supports with y / n / na; for a rejected row company_fit = y means it should NOT have been rejected.")
        else:
            try:
                print(json.dumps(liverun.report(store, args.run_id, args.dashboard_usd), indent=2, ensure_ascii=False))
            except liverun.UnknownRuns as exc:
                parser.error(str(exc))
    elif args.command == "score":
        from . import liverun
        try:
            print(json.dumps(liverun.score([liverun.read_sheet(path) for path in args.sheets]), indent=2, ensure_ascii=False))
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    elif args.command == "interval":
        try:
            lo, hi = wilson(args.k, args.n)
            clo, chi = clopper_pearson(args.k, args.n)
        except ValueError as exc:               # n < 1, or k outside 0..n: a usage error, not a traceback
            parser.error(str(exc))
        print(json.dumps({"k": args.k, "n": args.n, "observed": round(args.k / args.n, 4),
                          "wilson_95": [round(lo, 4), round(hi, 4)],
                          "clopper_pearson_95": [round(clo, 4), round(chi, 4)]}, indent=2))
    elif args.command == "versions":
        print(json.dumps(manifest(_settings(parser)), indent=2))
    elif args.command == "scorecard":
        if args.k < 1:
            parser.error("--k is 1 or more")
        # what made the runs: what the operator recorded then and hands over, else what the database recorded with them
        given = _json_file(parser, args.manifest) if args.manifest else None
        if args.manifest and not (isinstance(given, dict) and isinstance(given.get("prompts"), dict)):
            parser.error(f"{args.manifest} is not what `versions` prints")
        kept = None if args.manifest else _from_database(
            parser, args.db, lambda conn: dbread.recorded_manifest(conn, args.run_id))
        made_by = given or kept or manifest(_settings(parser))
        built = _from_database(parser, args.db, lambda conn: scorecard.build(
            dbread.finished_runs(conn, args.run_id), _labels(conn), k=args.k, manifest=made_by))
        built["source"]["manifest"] = ("recorded" if args.manifest else "recorded with the runs" if kept
                                       else "of the code that built the card")
        text = json.dumps(built, indent=2, ensure_ascii=False)
        if args.out:
            _create(parser, args.out, text + "\n")
            print(f"wrote the scorecard of {built['source']['runs']} run(s) to {args.out} (owner-only)")
        else:
            print(text)
    elif args.command == "compare":
        return _compare(parser, args)
    elif args.command == "criteria":
        print(json.dumps(_from_database(parser, args.db, lambda conn: criteria.report(
            dbread.finished_runs(conn), _labels(conn))), indent=2, ensure_ascii=False))
    elif args.command == "jev":
        print(json.dumps(_from_database(parser, args.db, lambda conn: jevreport.report(dbread.jev_decisions(conn))),
                         indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
