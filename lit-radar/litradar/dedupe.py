from __future__ import annotations

from .models import Paper


def dedupe(papers: list[Paper], on: tuple[str, ...] = ("doi", "pmid")) -> list[Paper]:
    """Merge records that share any identifier in `on`.

    Union-find over identifiers, so a PubMed record (pmid+doi), a Europe PMC record
    (pmid only) and an OpenAlex record (doi only) all collapse into one paper.
    """
    parent = list(range(len(papers)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen: dict[tuple[str, str], int] = {}
    for i, p in enumerate(papers):
        for field in on:
            v = getattr(p, field, None)
            if not v:
                continue
            k = (field, v)
            if k in seen:
                a, b = find(i), find(seen[k])
                if a != b:
                    parent[a] = b
            else:
                seen[k] = i
        if not any(getattr(p, f, None) for f in on):
            k = ("title", p.key)
            if k in seen:
                parent[find(i)] = find(seen[k])
            else:
                seen[k] = i

    groups: dict[int, Paper] = {}
    order: list[int] = []
    for i, p in enumerate(papers):
        r = find(i)
        if r not in groups:
            # Prefer the PubMed record as the base: richest metadata.
            groups[r] = p
            order.append(r)
        else:
            base = groups[r]
            if "pubmed" in p.sources and "pubmed" not in base.sources:
                p.merge(base)
                groups[r] = p
            else:
                base.merge(p)
    return [groups[r] for r in order]
