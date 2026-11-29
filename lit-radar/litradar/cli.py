from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .config import STREAMS, Config
from .http import HttpError
from .digest import render_markdown, to_json
from .pipeline import run
from .store import Store

HERE = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = HERE / "lit_radar_config.yaml"
DEFAULT_STATE = HERE / "state" / "lit_radar.db"
DEFAULT_OUT = HERE / "digests"


def _date(s: str) -> date:
    return date.fromisoformat(s)


def cmd_queries(args) -> int:
    cfg = Config.load(args.config)
    start, end = cfg.window(args.date)
    for s in STREAMS:
        for name, q in cfg.pubmed_queries(s, start, end).items():
            print(f"## {s}:{name}\n{q}\n")
    return 0


def cmd_run(args) -> int:
    cfg = Config.load(args.config)
    args.state.parent.mkdir(parents=True, exist_ok=True)
    store = Store(args.state)
    try:
        res = run(cfg, store, args.date, record=not args.no_record,
                  do_recheck=not args.no_recheck)
    except HttpError as e:
        print(f"Network error, no digest written and nothing marked as shown: {e}",
              file=sys.stderr)
        return 2
    finally:
        store.close()
    args.out.mkdir(parents=True, exist_ok=True)
    md = args.out / f"{args.date.isoformat()}.md"
    md.write_text(render_markdown(cfg, args.date, res.window, res.sections,
                                  res.newly_flagged, res.counts), encoding="utf-8")
    (args.out / f"{args.date.isoformat()}.json").write_text(
        to_json(cfg, args.date, res.sections, res.newly_flagged), encoding="utf-8")
    print(f"Digest written to {md}")
    return 0


def cmd_rate(args) -> int:
    store = Store(args.state)
    try:
        row = store.lookup(args.id.strip().strip("`").strip())
        if row is None:
            print(f"No shown paper matches {args.id!r}", file=sys.stderr)
            return 1
        store.rate(row["key"], 1 if args.verdict == "up" else -1, row["stream"],
                   row["text"] or row["title"], args.note or "")
        print(f"{'👍' if args.verdict == 'up' else '👎'} {row['title']}")
        n = len(store.ratings())
        print(f"{n} rating(s) so far")
    finally:
        store.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    common.add_argument("--state", type=Path, default=DEFAULT_STATE,
                        help="SQLite file: shown papers + ratings (keep it between runs)")
    ap = argparse.ArgumentParser(prog="litradar", description="Weekly literature radar")
    sub = ap.add_subparsers(dest="cmd", required=True)

    q = sub.add_parser("queries", parents=[common], help="print the expanded PubMed queries (paste into PubMed to check)")
    q.add_argument("--date", type=_date, default=date.today())
    q.set_defaults(fn=cmd_queries)

    r = sub.add_parser("run", parents=[common], help="fetch, rank and write this week's digest")
    r.add_argument("--date", type=_date, default=date.today(), help="end of window (default today)")
    r.add_argument("--out", type=Path, default=DEFAULT_OUT)
    r.add_argument("--no-record", action="store_true",
                   help="don't mark papers as shown (for trial runs)")
    r.add_argument("--no-recheck", action="store_true", help="skip retraction re-check")
    r.set_defaults(fn=cmd_run)

    t = sub.add_parser("rate", parents=[common], help="👍/👎 a paper from a digest")
    t.add_argument("id", help="key from the card (pmid:…/doi:…), or a bare PMID / DOI")
    t.add_argument("verdict", choices=["up", "down"])
    t.add_argument("--note", default="")
    t.set_defaults(fn=cmd_rate)

    args = ap.parse_args(argv)
    return args.fn(args)
