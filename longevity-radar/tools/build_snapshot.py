#!/usr/bin/env python3
"""Build data/snapshot.json: the offline / first-paint copy of the Latest feed.

The app queries Europe PMC live in the browser. This snapshot is what it shows when
that request cannot be made (offline, or a host that blocks outside requests).
Standard library only:  python3 tools/build_snapshot.py
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
TRIAL_TYPES = ["Randomized Controlled Trial", "Clinical Trial", "Meta-Analysis", "Systematic Review"]


def field_or(terms: list[str], fields=("TITLE", "KW")) -> str:
    """Topic terms must be in the title or author keywords: abstract matches drift off topic."""
    quoted = " OR ".join(f'"{t}"' for t in terms)
    return "(" + " OR ".join(f"{f}:({quoted})" for f in fields) + ")"


def build_query(cfg: dict, topic: dict, kind: str, start: date, end: date) -> str:
    """Keep in step with buildQuery() in index.html."""
    parts = [field_or(topic["terms"])]
    if topic.get("context"):
        parts.append(field_or(cfg["context"], ("TITLE", "ABSTRACT", "KW")))
    parts.append("SRC:MED")  # PubMed-indexed journal records only: no preprints
    parts.append("NOT PUB_TYPE:(" + " OR ".join(f'"{t}"' for t in cfg["exclude_types"]) + ")")
    if kind == "trials":
        parts.append("PUB_TYPE:(" + " OR ".join(f'"{t}"' for t in TRIAL_TYPES) + ")")
    parts.append(f"FIRST_PDATE:[{start:%Y-%m-%d} TO {end:%Y-%m-%d}]")
    return " AND ".join(parts)


def strip_tags(s: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", html.unescape(s or "")).split())


def slim(r: dict, abstract_max: int = 700) -> dict:
    j = (r.get("journalInfo") or {}).get("journal") or {}
    ab = strip_tags(r.get("abstractText"))
    if len(ab) > abstract_max:
        ab = ab[:abstract_max].rsplit(" ", 1)[0] + " …"
    return {
        "id": r.get("id"), "pmid": r.get("pmid"), "doi": r.get("doi"),
        "t": strip_tags(r.get("title")).rstrip("."),
        "au": r.get("authorString") or "",
        "j": j.get("medlineAbbreviation") or j.get("isoabbreviation") or j.get("title") or "",
        "d": r.get("firstPublicationDate") or "",
        "pt": [t for t in (r.get("pubTypeList") or {}).get("pubType", []) if t],
        "ab": ab, "c": r.get("citedByCount") or 0, "oa": r.get("isOpenAccess") == "Y",
    }


def fetch(query: str, size: int) -> list[dict]:
    url = API + "?" + urllib.parse.urlencode({
        "query": query, "format": "json", "resultType": "core",
        "pageSize": size, "sort": "P_PDATE_D desc"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=60) as res:
                data = json.load(res)
            return [slim(r) for r in (data.get("resultList") or {}).get("result", [])]
        except Exception as e:  # network hiccup: back off and retry
            if attempt == 3:
                raise
            print(f"  retry after error: {e}", file=sys.stderr)
            time.sleep(2 ** (attempt + 1))
    return []


def main() -> None:
    cfg = json.loads((ROOT / "data" / "topics.json").read_text())
    end = date.today()
    out = {"built": end.isoformat(), "topics": {}}
    for topic in cfg["topics"]:
        recent = fetch(build_query(cfg, topic, "all", end - timedelta(days=90), end), 25)
        trials = fetch(build_query(cfg, topic, "trials", end - timedelta(days=365), end), 15)
        seen, merged = set(), []
        for p in recent + trials:
            if p["id"] not in seen:
                seen.add(p["id"])
                merged.append(p)
        merged.sort(key=lambda p: p["d"], reverse=True)
        out["topics"][topic["id"]] = merged
        print(f"{topic['id']:12} {len(recent):3} recent, {len(trials):3} trials/reviews -> {len(merged)}")
        time.sleep(0.4)
    (ROOT / "data" / "snapshot.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
