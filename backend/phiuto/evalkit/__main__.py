"""``python -m phiuto.evalkit`` — operator commands. They read stored runs and never change one."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..config import Settings, get_settings
from ..store import Store
from .economics import summarise
from .stats import clopper_pearson, wilson
from .versions import manifest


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
    args = parser.parse_args(argv)

    if args.command == "economics":
        settings = _settings(parser)
        db = (args.data_dir / settings.db_path.name) if args.data_dir else settings.db_path
        if not db.exists():
            parser.error(f"no store at {db}")
        print(json.dumps(summarise(Store(db)), indent=2, ensure_ascii=False))
    elif args.command == "calibration":
        settings = _settings(parser)
        db = (args.data_dir / settings.db_path.name) if args.data_dir else settings.db_path
        if not db.exists():
            parser.error(f"no store at {db}")
        from dataclasses import asdict

        from ..calibration import report
        store = Store(db)
        print(json.dumps({dial: asdict(report(store.calibration_pairs(dial), dial))
                          for dial in ("company_fit", "person_identification")}, indent=2, ensure_ascii=False))
    elif args.command in ("labels", "liverun"):
        from . import liverun
        settings = _settings(parser)
        db = (args.data_dir / settings.db_path.name) if args.data_dir else settings.db_path
        if not db.exists():
            parser.error(f"no store at {db}")
        store = Store(db)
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
