from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

STREAMS = ("phd", "cardiothoracic")
_TEMPLATE = re.compile(r"\{([A-Za-z0-9_]+)\}")


class ConfigError(ValueError):
    pass


def _clean(s: str) -> str:
    return " ".join(str(s).split())


def journals_clause(names: list[str]) -> str:
    return " OR ".join(f'"{n}"[ta]' for n in names)


def exclude_clause(pts: list[str]) -> str:
    if not pts:
        return ""
    return "NOT (" + " OR ".join(f'"{p}"[pt]' for p in pts) + ")"


def date_clause(start: date, end: date) -> str:
    rng = f"{start:%Y/%m/%d}:{end:%Y/%m/%d}"
    return f"({rng}[edat] OR {rng}[mhda])"


@dataclass
class Config:
    raw: dict[str, Any]
    path: Path | None = None

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        p = Path(path)
        with p.open(encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)
        cfg = cls(raw=raw, path=p)
        cfg.validate()
        return cfg

    # ---- accessors -------------------------------------------------------
    @property
    def settings(self) -> dict[str, Any]:
        return self.raw.get("settings", {})

    def stream(self, name: str) -> dict[str, Any]:
        return self.raw[name]

    def label(self, name: str) -> str:
        return self.stream(name).get("label", name)

    def sources(self, name: str) -> list[str]:
        return list(self.stream(name).get("sources", ["pubmed"]))

    def max_cards(self, name: str) -> int | None:
        v = self.settings.get("max_cards", {}).get(name, "all")
        return None if v in (None, "all") else int(v)

    def themes(self, name: str) -> dict[str, list[str]]:
        return self.stream(name).get("themes", {}) or {}

    def profile(self, name: str) -> str:
        return _clean(self.raw.get("interest_profile", {}).get(name, ""))

    # ---- template namespace ---------------------------------------------
    def namespace(self) -> dict[str, str]:
        """Every {name} a query may use, across both streams."""
        ns: dict[str, str] = {}
        for s in STREAMS:
            sec = self.raw.get(s, {}) or {}
            for k, v in (sec.get("blocks") or {}).items():
                ns[k] = _clean(v)
            for k, v in sec.items():
                if k in ("label", "queries", "themes", "sources", "blocks",
                         "openalex_search", "europepmc_search", "also_exclude_pt",
                         "text_filter"):
                    continue
                if isinstance(v, str):
                    ns[k] = _clean(v)
                elif isinstance(v, list) and k.endswith("journals"):
                    ns[f"{k}_ta"] = journals_clause(v)
        return ns

    def expand(self, template: str, ns: dict[str, str] | None = None) -> str:
        ns = ns if ns is not None else self.namespace()
        out = template
        for _ in range(5):   # blocks may reference blocks
            missing = [m for m in _TEMPLATE.findall(out) if m not in ns]
            if missing:
                raise ConfigError(f"unknown template name(s) {missing} in: {template}")
            new = _TEMPLATE.sub(lambda m: ns[m.group(1)], out)
            if new == out:
                break
            out = new
        return _clean(out)

    def pubmed_queries(self, name: str, start: date, end: date) -> dict[str, str]:
        """Full PubMed query strings for a stream, keyed by query name."""
        ns = self.namespace()
        excl = exclude_clause(list(self.raw.get("exclude_pt", []))
                              + list(self.stream(name).get("also_exclude_pt", []) or []))
        dc = date_clause(start, end)
        out = {}
        for qname, tmpl in (self.stream(name).get("queries") or {}).items():
            body = self.expand(tmpl, ns)
            q = f"({body}) AND {dc}"
            if excl:
                q = f"{q} {excl}"
            out[qname] = q
        return out

    def window(self, today: date | None = None, days: int | None = None) -> tuple[date, date]:
        today = today or date.today()
        n = days if days is not None else int(self.settings.get("window_days", 7))
        return today - timedelta(days=n), today

    # ---- validation ------------------------------------------------------
    def validate(self) -> None:
        for s in STREAMS:
            if s not in self.raw:
                raise ConfigError(f"missing stream section '{s}'")
            if not self.stream(s).get("queries"):
                raise ConfigError(f"stream '{s}' has no queries")
        ns = self.namespace()
        for s in STREAMS:
            for qname, tmpl in self.stream(s)["queries"].items():
                expanded = self.expand(tmpl, ns)
                if expanded.count("(") != expanded.count(")"):
                    raise ConfigError(f"{s}.{qname}: unbalanced parentheses")
            for k, v in (self.stream(s).get("blocks") or {}).items():
                if "#" in str(v):
                    raise ConfigError(
                        f"{s}.blocks.{k} contains '#': a YAML comment inside a >- block "
                        "becomes part of the query. Move it above the key.")
