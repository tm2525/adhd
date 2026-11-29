"""Europe PMC REST search. Adds full-text matches and journals outside MEDLINE."""
from __future__ import annotations

from datetime import date

from .http import Client
from .models import Paper

URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
PAGE = 1000
MAX_PER_QUERY = 3000
PREPRINT_TYPES = {"preprint"}


def build_query(q: str, start: date, end: date) -> str:
    # FIRST_IDATE = first date Europe PMC indexed the record.
    return f"({q}) AND FIRST_IDATE:[{start:%Y-%m-%d} TO {end:%Y-%m-%d}] AND NOT SRC:PPR"


def parse_result(r: dict) -> Paper | None:
    if r.get("source") == "PPR":
        return None
    pts = [t for t in (r.get("pubTypeList") or {}).get("pubType", []) if t]
    if any(t.lower() in PREPRINT_TYPES for t in pts):
        return None
    j = ((r.get("journalInfo") or {}).get("journal") or {})
    return Paper(
        title=" ".join((r.get("title") or "").split()).rstrip("."),
        abstract=" ".join((r.get("abstractText") or "").replace("<h4>", "\n").split()),
        pmid=r.get("pmid"), doi=r.get("doi"),
        journal=j.get("medlineAbbreviation") or j.get("isoabbreviation") or j.get("title") or "",
        pub_date=r.get("firstPublicationDate") or "",
        pub_types=[t.title() for t in pts], sources={"europepmc"},
    )


def search(client: Client, queries: list[str], stream: str, start: date, end: date) -> list[Paper]:
    out: list[Paper] = []
    for i, q in enumerate(queries):
        cursor, n = "*", 0
        while n < MAX_PER_QUERY:
            data = client.get_json(URL, {"query": build_query(q, start, end), "format": "json",
                                         "resultType": "core", "pageSize": PAGE,
                                         "cursorMark": cursor})
            results = (data.get("resultList") or {}).get("result", [])
            for r in results:
                p = parse_result(r)
                if p:
                    p.queries.add(f"{stream}:europepmc[{i}]")
                    p.streams.add(stream)
                    out.append(p)
            n += len(results)
            nxt = data.get("nextCursorMark")
            if not results or not nxt or nxt == cursor:
                break
            cursor = nxt
        print(f"  europepmc {stream}[{i}]: {n}")
    return out
