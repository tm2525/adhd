from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field


_H4 = re.compile(r"<h4>\s*(.*?)\s*</h4>", re.I | re.S)
_BREAK = re.compile(r"<br\s*/?>|</p>", re.I)
_TAG = re.compile(r"</?[A-Za-z][^>]*>")


def clean_html(s: str | None, keep_lines: bool = False) -> str:
    """Plain text from source HTML: <h4>Label</h4> → "Label: ", tags dropped, entities decoded."""
    t = _H4.sub(lambda m: f"\n{m.group(1)}: ", s or "")
    t = _BREAK.sub("\n", t)
    t = html.unescape(_TAG.sub("", t))
    if keep_lines:
        return "\n".join(" ".join(l.split()) for l in t.splitlines() if l.strip())
    return " ".join(t.split())


def norm_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    d = doi.strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "doi:"):
        if d.startswith(prefix):
            d = d[len(prefix):]
    return d or None


@dataclass
class Paper:
    title: str
    abstract: str = ""
    pmid: str | None = None
    doi: str | None = None
    journal: str = ""
    pub_date: str = ""                       # free-form, as given by the source
    pub_types: list[str] = field(default_factory=list)
    sources: set[str] = field(default_factory=set)     # pubmed / europepmc / openalex
    queries: set[str] = field(default_factory=set)     # "phd:core", "cardiothoracic:adjacent_ct"
    flags: list[str] = field(default_factory=list)     # "Retracted", "Expression of concern"
    # filled later
    streams: set[str] = field(default_factory=set)
    themes: list[str] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)              # per stream
    score_parts: dict[str, dict[str, float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.doi = norm_doi(self.doi)
        if self.pmid is not None:
            self.pmid = str(self.pmid).strip() or None

    @property
    def key(self) -> str:
        """Stable id: PMID when known, else DOI."""
        if self.pmid:
            return f"pmid:{self.pmid}"
        if self.doi:
            return f"doi:{self.doi}"
        # no spaces, so keys can be batched as "KEY up, KEY down"
        norm = " ".join(self.title.lower().split())
        return "title:" + hashlib.sha1(norm.encode("utf-8")).hexdigest()[:16]

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.abstract}".strip()

    @property
    def url(self) -> str:
        if self.pmid:
            return f"https://pubmed.ncbi.nlm.nih.gov/{self.pmid}/"
        if self.doi:
            return f"https://doi.org/{self.doi}"
        return ""

    def merge(self, other: "Paper") -> None:
        """Fold another record of the same paper into this one."""
        self.pmid = self.pmid or other.pmid
        self.doi = self.doi or other.doi
        if len(other.abstract) > len(self.abstract):
            self.abstract = other.abstract
        if not self.title and other.title:
            self.title = other.title
        self.journal = self.journal or other.journal
        self.pub_date = self.pub_date or other.pub_date
        for pt in other.pub_types:
            if pt not in self.pub_types:
                self.pub_types.append(pt)
        for fl in other.flags:
            if fl not in self.flags:
                self.flags.append(fl)
        self.sources |= other.sources
        self.queries |= other.queries
        self.streams |= other.streams
