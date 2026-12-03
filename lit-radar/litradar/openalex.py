"""OpenAlex works search (relevance-ranked full-text search over title/abstract)."""
from __future__ import annotations

import os
from datetime import date

from .http import Client
from .models import Paper, clean_html

URL = "https://api.openalex.org/works"
PAGE = 200
MAX_PER_QUERY = 400
TYPES = "article|review|letter"   # excludes preprint, editorial, erratum, paratext


def abstract_from_index(inv: dict | None) -> str:
    if not inv:
        return ""
    pos: dict[int, str] = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[i] for i in sorted(pos))


def parse_work(w: dict) -> Paper | None:
    if w.get("type") not in TYPES.split("|"):
        return None
    ids = w.get("ids") or {}
    pmid = ids.get("pmid")
    if pmid:
        pmid = pmid.rstrip("/").rsplit("/", 1)[-1]
    src = ((w.get("primary_location") or {}).get("source") or {})
    return Paper(
        title=clean_html(w.get("title") or w.get("display_name")),
        abstract=clean_html(abstract_from_index(w.get("abstract_inverted_index"))),
        pmid=pmid, doi=w.get("doi"), journal=src.get("display_name") or "",
        pub_date=w.get("publication_date") or "",
        pub_types=[(w.get("type") or "").title()] if w.get("type") else [],
        sources={"openalex"},
    )


def search(client: Client, queries: list[str], stream: str, start: date, end: date) -> list[Paper]:
    base = {"filter": f"from_publication_date:{start:%Y-%m-%d},"
                      f"to_publication_date:{end:%Y-%m-%d},type:{TYPES}",
            "per-page": PAGE}
    # Optional, from the environment so nothing personal lives in the repo.
    if os.environ.get("OPENALEX_API_KEY"):
        base["api_key"] = os.environ["OPENALEX_API_KEY"]
    if os.environ.get("OPENALEX_MAILTO"):
        base["mailto"] = os.environ["OPENALEX_MAILTO"]
    out: list[Paper] = []
    for i, q in enumerate(queries):
        cursor, n = "*", 0
        while n < MAX_PER_QUERY and cursor:
            data = client.get_json(URL, {**base, "search": q, "cursor": cursor})
            results = data.get("results", [])
            for w in results:
                p = parse_work(w)
                if p:
                    p.queries.add(f"{stream}:openalex[{i}]")
                    p.streams.add(stream)
                    out.append(p)
            n += len(results)
            cursor = (data.get("meta") or {}).get("next_cursor")
            if not results:
                break
        print(f"  openalex {stream}[{i}]: {n}")
    return out
