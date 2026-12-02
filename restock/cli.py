"""Command line interface for restock-forge."""

from __future__ import annotations

import argparse
import os
import sys

from . import exporters, samples, store
from .engine import analyze

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read_brief(args: argparse.Namespace) -> str:
    if args.file:
        with open(args.file, "r", encoding="utf-8") as fh:
            return fh.read()
    if args.sample:
        text = samples.get_sample(args.sample)
        if not text:
            raise SystemExit("unknown sample: %s" % args.sample)
        return text
    if args.brief:
        return args.brief
    if not sys.stdin.isatty():
        return sys.stdin.read()
    raise SystemExit("provide --file, --sample, --brief or pipe a brief on stdin")


def _write(path: str, text: str) -> None:
    folder = os.path.dirname(os.path.abspath(path))
    if folder and not os.path.isdir(folder):
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    print("wrote %s" % path)


def cmd_analyze(args: argparse.Namespace) -> int:
    brief = _read_brief(args)
    overrides = {}
    if args.budget is not None:
        overrides["budget"] = args.budget
    result = analyze(brief, args.profile, overrides)
    sc = result["scorecard"]
    print("restock-forge - %s" % result["settings"].get("business_name"))
    print("score %s/100 (%s) | %d lines analysed | %d order lines" % (
        sc["overall"], sc["verdict_label"], result["item_count"],
        result["order_line_count"]))
    print("spend %s of %s" % (
        result["budget"].get("allocated_cost"), result["budget"].get("budget")))
    for axis, ax in sc["axes"].items():
        print("  %-22s %5s  (weight %d%%)" % (ax["label"], ax["score"],
                                              round(ax["weight"] * 100)))
    print("")
    print("top findings:")
    for f in result["findings"][:8]:
        print("  [%s] %s - %s" % (f["severity"].upper(), f["title"], f["evidence"]))
    if args.markdown:
        _write(args.markdown, exporters.to_markdown(result))
    if args.json_path:
        _write(args.json_path, exporters.to_json(result))
    if args.po:
        _write(args.po, exporters.to_po_csv(result))
    if args.forecast:
        _write(args.forecast, exporters.to_forecast_csv(result))
    if args.ics:
        _write(args.ics, exporters.to_ics(result))
    if args.save:
        run_id = store.save_run(result)
        print("saved run %d" % run_id)
    return 0


def cmd_samples(args: argparse.Namespace) -> int:
    for meta in samples.SAMPLE_META:
        print("%-20s %s" % (meta["id"], meta["title"]))
        print("%-20s %s" % ("", meta["blurb"]))
    return 0


def cmd_runs(args: argparse.Namespace) -> int:
    rows = store.list_runs(args.limit)
    if not rows:
        print("no saved runs yet")
        return 0
    for row in rows:
        print("#%-3s %s  %-28s %5s  %-16s items=%s lines=%s rating=%s" % (
            row["id"], row["created_at"], row["business"], row["score"],
            row["verdict"], row["item_count"], row["order_lines"],
            row["rating"] if row["rating"] else "-"))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from .app import create_app
    app = create_app()
    print("restock-forge on http://%s:%d" % (args.host, args.port))
    app.run(host=args.host, port=args.port, debug=False)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="restock-forge",
                                     description="Inventory reorder and purchase order planner")
    sub = parser.add_subparsers(dest="command")

    p_an = sub.add_parser("analyze", help="analyze a brief")
    p_an.add_argument("--file", help="path to a brief file")
    p_an.add_argument("--sample", help="built-in sample id")
    p_an.add_argument("--brief", help="inline brief text")
    p_an.add_argument("--profile", default="general", help="review profile")
    p_an.add_argument("--budget", type=float, help="override the purchase budget")
    p_an.add_argument("--markdown", help="write a Markdown report here")
    p_an.add_argument("--json", dest="json_path", help="write a JSON result here")
    p_an.add_argument("--po", help="write a purchase order CSV here")
    p_an.add_argument("--forecast", help="write a forecast CSV here")
    p_an.add_argument("--ics", help="write an iCalendar file here")
    p_an.add_argument("--save", action="store_true", help="save the run to the log")
    p_an.set_defaults(func=cmd_analyze)

    p_sa = sub.add_parser("samples", help="list built-in samples")
    p_sa.set_defaults(func=cmd_samples)

    p_ru = sub.add_parser("runs", help="list saved runs")
    p_ru.add_argument("--limit", type=int, default=25)
    p_ru.set_defaults(func=cmd_runs)

    p_se = sub.add_parser("serve", help="run the web app")
    p_se.add_argument("--host", default="127.0.0.1")
    p_se.add_argument("--port", type=int, default=5057)
    p_se.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 1
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
