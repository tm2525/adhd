"""PubMed via NCBI E-utilities: esearch for PMIDs, efetch XML for records."""
from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET
from typing import Iterable

from .http import Client
from .models import Paper

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
BATCH = 200
MAX_RESULTS = 9999   # esearch hard limit without history paging; a weekly window is far below


def _common_params() -> dict:
    # Optional, from the environment so nothing personal lives in the repo.
    p = {"tool": os.environ.get("NCBI_TOOL", "lit-radar")}
    if os.environ.get("NCBI_EMAIL"):
        p["email"] = os.environ["NCBI_EMAIL"]
    if os.environ.get("NCBI_API_KEY"):
        p["api_key"] = os.environ["NCBI_API_KEY"]
    return p


def min_interval() -> float:
    return 0.11 if os.environ.get("NCBI_API_KEY") else 0.34   # 10/s vs 3/s


def esearch(client: Client, term: str) -> list[str]:
    params = {**_common_params(), "db": "pubmed", "term": term, "retmax": MAX_RESULTS,
              "retmode": "json"}
    # POST: weekly queries with journal lists are long
    raw = client.request(f"{EUTILS}/esearch.fcgi", data=params)
    res = json.loads(raw)["esearchresult"]
    if "ERROR" in res:
        raise RuntimeError(f"PubMed esearch error: {res['ERROR']}")
    warn = res.get("warninglist") or {}
    if warn.get("phrasesnotfound") or warn.get("quotedphrasesnotfound"):
        print(f"  ! PubMed did not recognise: "
              f"{warn.get('phrasesnotfound', []) + warn.get('quotedphrasesnotfound', [])}")
    return list(res.get("idlist", []))


def efetch(client: Client, pmids: Iterable[str], flag_reftypes: dict[str, str]) -> list[Paper]:
    ids = list(dict.fromkeys(pmids))
    out: list[Paper] = []
    for i in range(0, len(ids), BATCH):
        chunk = ids[i:i + BATCH]
        params = {**_common_params(), "db": "pubmed", "id": ",".join(chunk), "retmode": "xml"}
        xml = client.request(f"{EUTILS}/efetch.fcgi", data=params)
        out.extend(parse_xml(xml, flag_reftypes))
    return out


def _text(el: ET.Element | None) -> str:
    return " ".join("".join(el.itertext()).split()) if el is not None else ""


def _pub_date(art: ET.Element) -> str:
    # Prefer the electronic date (what you see first), else the issue date.
    ad = art.find("Article/ArticleDate")
    if ad is not None and ad.findtext("Year"):
        return "-".join(x for x in (ad.findtext("Year"), ad.findtext("Month"), ad.findtext("Day")) if x)
    pd = art.find("Article/Journal/JournalIssue/PubDate")
    if pd is None:
        return ""
    if pd.findtext("MedlineDate"):
        return pd.findtext("MedlineDate")
    return " ".join(x for x in (pd.findtext("Year"), pd.findtext("Month"), pd.findtext("Day")) if x)


def parse_xml(xml: bytes | str, flag_reftypes: dict[str, str]) -> list[Paper]:
    root = ET.fromstring(xml)
    papers = []
    for pa in root.iter("PubmedArticle"):
        mc = pa.find("MedlineCitation")
        if mc is None:
            continue
        pmid = mc.findtext("PMID")
        art = mc.find("Article")
        title = _text(art.find("ArticleTitle")) if art is not None else ""
        parts = []
        if art is not None:
            for ab in art.findall("Abstract/AbstractText"):
                label = ab.get("Label")
                t = _text(ab)
                if t:
                    parts.append(f"{label}: {t}" if label else t)
        journal = (mc.findtext("MedlineJournalInfo/MedlineTA")
                   or (art.findtext("Journal/ISOAbbreviation") if art is not None else "") or "")
        pub_types = [_text(pt) for pt in mc.findall("Article/PublicationTypeList/PublicationType")]
        doi = None
        for aid in pa.findall("PubmedData/ArticleIdList/ArticleId"):
            if aid.get("IdType") == "doi":
                doi = (aid.text or "").strip()
        if not doi and art is not None:
            for eid in art.findall("ELocationID"):
                if eid.get("EIdType") == "doi":
                    doi = (eid.text or "").strip()
        flags = []
        for cc in mc.findall("CommentsCorrectionsList/CommentsCorrections"):
            label = flag_reftypes.get(cc.get("RefType", ""))
            if label and label not in flags:
                flags.append(label)
        if "Retracted Publication" in pub_types and "Retracted" not in flags:
            flags.append("Retracted")
        papers.append(Paper(
            title=title, abstract="\n".join(parts), pmid=pmid, doi=doi, journal=journal,
            pub_date=_pub_date(mc) if art is not None else "", pub_types=pub_types,
            sources={"pubmed"}, flags=flags,
        ))
    return papers


def search(client: Client, queries: dict[str, str], stream: str,
           flag_reftypes: dict[str, str]) -> list[Paper]:
    """Run each named query, fetch every hit once, tag papers with the queries that found them."""
    hits: dict[str, set[str]] = {}
    for qname, term in queries.items():
        ids = esearch(client, term)
        print(f"  pubmed {stream}:{qname}: {len(ids)}")
        for pmid in ids:
            hits.setdefault(pmid, set()).add(f"{stream}:{qname}")
    papers = efetch(client, hits, flag_reftypes)
    for p in papers:
        p.queries |= hits.get(p.pmid or "", set())
        p.streams.add(stream)
    return papers


def recheck_flags(client: Client, pmids: list[str], flag_reftypes: dict[str, str]) -> dict[str, list[str]]:
    """Return {pmid: flags} for previously shown papers that now carry a flag."""
    out = {}
    for p in efetch(client, pmids, flag_reftypes):
        if p.flags and p.pmid:
            out[p.pmid] = p.flags
    return out
