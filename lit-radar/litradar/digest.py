from __future__ import annotations

import json
from datetime import date

from .config import Config
from .models import Paper
from .themes import match_themes

ABSTRACT_CHARS = 600
RATE_HELP = ("<sub>👍/👎 a paper with the key on its card: in GitHub, Actions → "
             "<b>Lit Radar rate paper</b> → Run workflow; or locally, "
             "<code>python -m litradar rate KEY up|down</code>. "
             "Ranking starts learning from ratings after 10 (with both kinds).</sub>")
SHORT_TYPES = {
    "Randomized Controlled Trial": "RCT", "Meta-Analysis": "Meta-analysis",
    "Systematic Review": "Systematic review", "Practice Guideline": "Guideline",
    "Guideline": "Guideline", "Multicenter Study": "Multicentre", "Letter": "Letter",
    "Case Reports": "Case report", "Review": "Review", "Observational Study": "Observational",
    "Clinical Trial": "Clinical trial",
}


def _types(p: Paper) -> list[str]:
    return list(dict.fromkeys(SHORT_TYPES[t] for t in p.pub_types if t in SHORT_TYPES))


def _short(text: str, n: int = ABSTRACT_CHARS) -> str:
    t = " ".join(text.split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " …"


def card_md(i: int, p: Paper, stream: str, cfg: Config) -> str:
    themes = match_themes(p.text, cfg.themes(stream))
    meta = [f"*{p.journal}*" if p.journal else "", p.pub_date, " · ".join(_types(p))]
    meta = [m for m in meta if m]
    line2 = " · ".join(meta)
    tags = " ".join(f"`{t}`" for t in themes)
    lines = [f"### {i}. [{p.title or '(no title)'}]({p.url})" if p.url else f"### {i}. {p.title}"]
    if line2:
        lines.append(line2)
    if p.flags:
        lines.append("**⚠️ " + " · ".join(p.flags) + "**")
    if tags:
        lines.append(tags)
    if p.abstract:
        lines.append(f"> {_short(p.abstract)}")
    lines.append(f"<sub>score {p.scores.get(stream, 0):.2f} · key `{p.key}`</sub>")
    return "\n\n".join(lines)


def render_markdown(cfg: Config, today: date, window: tuple[date, date],
                    sections: dict[str, list[Paper]], newly_flagged: list[dict],
                    counts: dict[str, int]) -> str:
    out = [f"# Lit Radar — {today:%d %b %Y}",
           f"Window {window[0]:%d %b} – {window[1]:%d %b %Y} · "
           + " · ".join(f"{cfg.label(s)}: {len(ps)} shown of {counts.get(s, len(ps))} new"
                        for s, ps in sections.items()),
           RATE_HELP]
    if newly_flagged:
        out.append("## ⚠️ Previously shown papers newly flagged")
        for f in newly_flagged:
            out.append(f"- **{' · '.join(f['flags'])}** — [{f['title']}]"
                       f"(https://pubmed.ncbi.nlm.nih.gov/{f['pmid']}/) "
                       f"(shown {f['first_shown']})")
    for s, papers in sections.items():
        out.append(f"## {cfg.label(s)}")
        if s != "phd" and "phd" in sections:
            out.append("<sub>Papers already in the PhD section are not repeated here.</sub>")
        if not papers:
            out.append("_Nothing new this week._")
        for i, p in enumerate(papers, 1):
            out.append(card_md(i, p, s, cfg))
    return "\n\n".join(out) + "\n"


def to_json(cfg: Config, today: date, sections: dict[str, list[Paper]],
            newly_flagged: list[dict]) -> str:
    def card(p: Paper, s: str) -> dict:
        return {"key": p.key, "pmid": p.pmid, "doi": p.doi, "title": p.title,
                "journal": p.journal, "pub_date": p.pub_date, "pub_types": p.pub_types,
                "abstract": p.abstract, "url": p.url, "flags": p.flags,
                "themes": match_themes(p.text, cfg.themes(s)),
                "score": p.scores.get(s), "score_parts": p.score_parts.get(s),
                "sources": sorted(p.sources), "queries": sorted(p.queries),
                "streams": sorted(p.streams)}
    return json.dumps({"date": today.isoformat(),
                       "sections": {s: [card(p, s) for p in ps] for s, ps in sections.items()},
                       "newly_flagged": newly_flagged}, indent=1, ensure_ascii=False)
