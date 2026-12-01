"""Theme tagging with word-boundary matching.

Rules (documented in the config too):
  * keywords match whole words/phrases, so "AKI" does not match "making";
  * a trailing * means "word starts with": "oesophag*" matches oesophagectomy;
  * ALL-CAPS keywords (AKI, ELSO, VATS, RATS...) are case-sensitive, so RATS does not
    match "rats"; everything else is case-insensitive;
  * spaces and hyphens are interchangeable: "off-pump" matches "off pump".
"""
from __future__ import annotations

import re
from functools import lru_cache


def _is_acronym(kw: str) -> bool:
    letters = [c for c in kw if c.isalpha()]
    return len(letters) >= 2 and all(c.isupper() for c in letters)


@lru_cache(maxsize=None)
def compile_keyword(kw: str) -> re.Pattern:
    prefix = kw.endswith("*")
    core = kw.rstrip("*").strip()
    tokens = re.split(r"[\s\-]+", core)
    body = r"[\s\-]+".join(re.escape(t) for t in tokens if t)
    pattern = r"(?<![\w])" + body + (r"\w*" if prefix else r"(?![\w])")
    flags = 0 if _is_acronym(core) else re.IGNORECASE
    return re.compile(pattern, flags)


def match_themes(text: str, themes: dict[str, list[str]]) -> list[str]:
    hits = []
    for name, kws in themes.items():
        if any(compile_keyword(str(k)).search(text) for k in kws):
            hits.append(name)
    return hits


def has_phrase(text: str, phrases: list[str]) -> bool:
    return any(compile_keyword(p).search(text) for p in phrases)
