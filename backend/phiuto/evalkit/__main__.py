"""``python -m phiuto.evalkit`` — operator commands. They read stored runs and never change one."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..config import get_settings
from ..store import Store
from .economics import summarise
from .stats import clopper_pearson, wilson
from .versions import manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m phiuto.evalkit", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    eco = sub.add_parser("economics", help="cost per qualified lead over the stored runs (estimates)")
    eco.add_argument("--data-dir", type=Path, default=None, help="defaults to the configured data dir")
    ivl = sub.add_parser("interval", help="the 95%% interval for k correct out of n")
    ivl.add_argument("k", type=int)
    ivl.add_argument("n", type=int)
    cal = sub.add_parser("calibration", help="are the confidence dials right as often as they claim? (marks vs scores)")
    cal.add_argument("--data-dir", type=Path, default=None, help="defaults to the configured data dir")
    sub.add_parser("versions", help="the code, formula, prompts and models behind a result")
    args = parser.parse_args(argv)

    if args.command == "economics":
        settings = get_settings()
        db = (args.data_dir / settings.db_path.name) if args.data_dir else settings.db_path
        if not db.exists():
            parser.error(f"no store at {db}")
        print(json.dumps(summarise(Store(db)), indent=2, ensure_ascii=False))
    elif args.command == "calibration":
        settings = get_settings()
        db = (args.data_dir / settings.db_path.name) if args.data_dir else settings.db_path
        if not db.exists():
            parser.error(f"no store at {db}")
        from dataclasses import asdict

        from ..calibration import report
        store = Store(db)
        print(json.dumps({dial: asdict(report(store.calibration_pairs(dial), dial))
                          for dial in ("company_fit", "person_identification")}, indent=2, ensure_ascii=False))
    elif args.command == "interval":
        lo, hi = wilson(args.k, args.n)
        clo, chi = clopper_pearson(args.k, args.n)
        print(json.dumps({"k": args.k, "n": args.n, "observed": round(args.k / args.n, 4),
                          "wilson_95": [round(lo, 4), round(hi, 4)],
                          "clopper_pearson_95": [round(clo, 4), round(chi, 4)]}, indent=2))
    elif args.command == "versions":
        print(json.dumps(manifest(get_settings()), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
