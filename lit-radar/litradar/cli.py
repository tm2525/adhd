from __future__ import annotations

import argparse
import json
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


def write_index(out: Path) -> None:
    """digests/index.json: what the phone app lists. Rebuilt from the digest files."""
    entries = []
    for f in sorted(out.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json"), reverse=True):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        entries.append({"date": d.get("date", f.stem), "file": f.name,
                        "counts": {s: len(v) for s, v in (d.get("sections") or {}).items()},
                        "flagged": len(d.get("newly_flagged") or [])})
    (out / "index.json").write_text(json.dumps({"digests": entries}, indent=1),
                                    encoding="utf-8")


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
    write_index(args.out)
    print(f"Digest written to {md}")
    return 0


def parse_ratings(items: list[str]) -> list[tuple[str, str]]:
    """'pmid:1 up, pmid:2 down' or ['pmid:1', 'up', 'pmid:2', 'down'] → [(key, verdict)]."""
    toks = [t.strip("`,;") for t in " ".join(items).split()]
    toks = [t for t in toks if t]
    if len(toks) % 2:
        raise ValueError("ratings must come in pairs: KEY up|down")
    pairs = list(zip(toks[::2], toks[1::2]))
    bad = [v for _, v in pairs if v.lower() not in ("up", "down")]
    if bad:
        raise ValueError(f"verdict must be up or down, got {bad}")
    return [(k, v.lower()) for k, v in pairs]


def cmd_rate(args) -> int:
    try:
        pairs = parse_ratings(args.items)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    store = Store(args.state)
    done = 0
    try:
        for key, verdict in pairs:
            row = store.lookup(key)
            if row is None:
                print(f"  ! no shown paper matches {key!r}; skipped", file=sys.stderr)
                continue
            store.rate(row["key"], 1 if verdict == "up" else -1, row["stream"],
                       row["text"] or row["title"], args.note or "")
            print(f"{'👍' if verdict == 'up' else '👎'} {row['title']}")
            done += 1
        print(f"{done}/{len(pairs)} recorded · {len(store.ratings())} rating(s) in total")
    finally:
        store.close()
    return 0 if done else 1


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
    t.add_argument("items", nargs="+", metavar="KEY up|down",
                   help="one or more pairs, e.g. pmid:1 up pmid:2 down, or "
                        "\"pmid:1 up, pmid:2 down\". Bare PMIDs/DOIs work too")
    t.add_argument("--note", default="")
    t.set_defaults(fn=cmd_rate)

    args = ap.parse_args(argv)
    return args.fn(args)
