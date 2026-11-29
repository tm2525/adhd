from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from . import europepmc, openalex, pubmed
from .config import STREAMS, Config
from .dedupe import dedupe
from .http import Client
from .models import Paper
from .rank import score
from .store import Store
from .themes import compile_keyword

NON_PUBMED_TAGS = ("europepmc[", "openalex[")


@dataclass
class RunResult:
    window: tuple[date, date]
    sections: dict[str, list[Paper]]
    counts: dict[str, int]                # new candidates per stream before the cap
    newly_flagged: list[dict] = field(default_factory=list)


def make_client() -> Client:
    return Client(min_interval={"eutils.ncbi.nlm.nih.gov": pubmed.min_interval(),
                                "www.ebi.ac.uk": 0.2, "api.openalex.org": 0.15})


def fetch(cfg: Config, client: Client, today: date) -> list[Paper]:
    start, end = cfg.window(today)
    lb_start, _ = cfg.window(today, int(cfg.settings.get("lookback_days", 30)))
    flags = cfg.raw.get("flag_reftypes", {}) or {}
    papers: list[Paper] = []
    for s in STREAMS:
        srcs = cfg.sources(s)
        sec = cfg.stream(s)
        if "pubmed" in srcs:
            papers += pubmed.search(client, cfg.pubmed_queries(s, start, end), s, flags)
        if "europepmc" in srcs and sec.get("europepmc_search"):
            papers += europepmc.search(client, sec["europepmc_search"], s, lb_start, end)
        if "openalex" in srcs and sec.get("openalex_search"):
            papers += openalex.search(client, sec["openalex_search"], s, lb_start, end)
    return papers


def found_by_pubmed(p: Paper, stream: str) -> bool:
    return any(q.startswith(stream + ":") and not any(t in q for t in NON_PUBMED_TAGS)
               for q in p.queries)


def passes_text_filter(p: Paper, groups: list[list[str]]) -> bool:
    return all(any(compile_keyword(str(k)).search(p.text) for k in g) for g in groups)


def apply_text_filters(papers: list[Paper], cfg: Config) -> list[Paper]:
    """Drop stream membership that came only from relevance-ranked sources and fails the check."""
    out = []
    for p in papers:
        for s in list(p.streams):
            groups = cfg.stream(s).get("text_filter") or []
            if groups and not found_by_pubmed(p, s) and not passes_text_filter(p, groups):
                p.streams.discard(s)
        if p.streams:
            out.append(p)
    return out


def select(papers: list[Paper], cfg: Config) -> dict[str, list[Paper]]:
    sections: dict[str, list[Paper]] = {}
    shown: set[str] = set()
    for s in STREAMS:   # phd first, so CT does not repeat PhD cards
        ps = [p for p in papers if s in p.streams and p.key not in shown]
        ps.sort(key=lambda p: (-p.scores.get(s, 0.0), p.title))
        cap = cfg.max_cards(s)
        ps = ps if cap is None else ps[:cap]
        shown |= {p.key for p in ps}
        sections[s] = ps
    return sections


def recheck(cfg: Config, client: Client, store: Store, today: date) -> list[dict]:
    rows = store.pmids_to_recheck(int(cfg.settings.get("recheck_days", 365)), today)
    if not rows:
        return []
    old = {pmid: set(filter(None, (fl or "").split(";"))) for pmid, fl in rows}
    now = pubmed.recheck_flags(client, list(old), cfg.raw.get("flag_reftypes", {}) or {})
    out = []
    for pmid, flags in now.items():
        if set(flags) - old.get(pmid, set()):
            store.set_flags(pmid, flags)
            title, first = store.title_for(pmid) or ("", "")
            out.append({"pmid": pmid, "title": title, "first_shown": first, "flags": flags})
    return out


def run(cfg: Config, store: Store, today: date, client: Client | None = None,
        record: bool = True, do_recheck: bool = True) -> RunResult:
    client = client or make_client()
    window = cfg.window(today)
    print(f"Fetching {window[0]} → {window[1]}")
    raw = fetch(cfg, client, today)
    papers = dedupe(raw, tuple(cfg.settings.get("dedupe_on", ["doi", "pmid"])))
    papers = apply_text_filters(papers, cfg)
    papers = [p for p in papers if not store.is_seen(p)]
    by_stream = {s: [p for p in papers if s in p.streams] for s in STREAMS}
    counts = {s: len(ps) for s, ps in by_stream.items()}
    print(f"{len(raw)} records → {len(papers)} new papers "
          + ", ".join(f"{s}: {n}" for s, n in counts.items()))
    score(by_stream, cfg, store.ratings())
    sections = select(papers, cfg)
    flagged = recheck(cfg, client, store, today) if do_recheck else []
    if record:
        store.record_shown([(p, s) for s, ps in sections.items() for p in ps], today)
    return RunResult(window=window, sections=sections, counts=counts, newly_flagged=flagged)
