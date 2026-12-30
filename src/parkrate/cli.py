"""Forecast paid parking and pick the rate step San Francisco's own rule would call for."""

import argparse
import datetime as dt
import json
import sys
import time

from . import __version__


def main(argv=None):
    parser = argparse.ArgumentParser(prog="parkrate", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("demo", help="show the recorded test results and write a page, offline")
    p.add_argument("--out", default="demo/index.html")
    for name, text in (("fetch", "download the public inputs, slowly"), ("plan", "one week's forecast and rate steps, as CSV"),
                       ("train", "tune, test and fit")):  # fmt: skip
        p = sub.add_parser(name, help=text)
        p.add_argument("--data", default="data/raw", help="folder of downloads (default: data/raw)")
        if name == "plan":
            p.add_argument("--week", required=True, type=dt.date.fromisoformat, help="a Monday, as YYYY-MM-DD")
            p.add_argument("--block", help='one block, for example "VALENCIA ST 500"')
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            from . import demo

            start = time.time()
            print(demo.run(args.out))
            print(f"wrote {args.out} in {time.time() - start:.1f}s")
        elif args.command == "fetch":
            from .fetch import run

            run(args.data)
        elif args.command == "train":
            from .train import run

            run(args.data)
        else:
            from . import plan
            from .train import DATA, FIRST, load

            names, panel, quarters = load(args.data)
            rows = plan.plan(names, panel, quarters, json.loads((DATA / "model.json").read_text()), FIRST, args.week)
            if args.block:
                rows = [r for r in rows if r["block"] == args.block.upper()]
                if not rows:
                    raise ValueError(f"block {args.block!r} is not in the sample")
            plan.write(rows, sys.stdout)
    except (ValueError, OSError) as e:
        print(f"parkrate: {e}", file=sys.stderr)
        return 2
    return 0
