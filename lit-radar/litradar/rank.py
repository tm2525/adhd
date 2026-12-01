"""Scoring: similarity to the interest profile, a 👍/👎 classifier that takes over as ratings
accumulate, then publication-type boosts.

    model  = (1 - w) * profile_similarity + w * P(👍)
    score  = model + study-type boosts + phd_stream boost (if the paper is in the PhD stream)

profile_similarity is cosine(paper, profile) min-max scaled across this week's candidates
in that stream, so it is on a 0–1 scale whichever embedder is used and the boosts in the
config mean roughly the same thing either way.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Sequence

from .config import Config
from .models import Paper
from .themes import has_phrase

Vec = dict[int, float]

_STOP = set("""a an and are as at be been but by can for from had has have in into is it its
of on or our than that the their there these this to was we were which while with within
without not no all also both each more most other such only after before between during
among using used use study patients patient results conclusions methods background
objective objectives aim aims""".split())
_TOKEN = re.compile(r"[a-z0-9][a-z0-9\-]+")


def tokenize(text: str) -> list[str]:
    toks = [t for t in _TOKEN.findall(text.lower()) if t not in _STOP and not t.isdigit()]
    return toks + [f"{a} {b}" for a, b in zip(toks, toks[1:])]


class TfidfEmbedder:
    def fit_transform(self, texts: Sequence[str]) -> list[Vec]:
        docs = [Counter(tokenize(t)) for t in texts]
        df: Counter = Counter()
        for d in docs:
            df.update(d.keys())
        n = len(docs)
        vocab = {term: i for i, term in enumerate(df)}
        out = []
        for d in docs:
            v = {vocab[t]: (1 + math.log(c)) * (math.log((1 + n) / (1 + df[t])) + 1)
                 for t, c in d.items()}
            out.append(_normalize(v))
        return out


class SentenceTransformerEmbedder:
    def __init__(self, model: str):
        from sentence_transformers import SentenceTransformer   # optional dependency
        self.model = SentenceTransformer(model)

    def fit_transform(self, texts: Sequence[str]) -> list[Vec]:
        embs = self.model.encode(list(texts), normalize_embeddings=True)
        return [{i: float(x) for i, x in enumerate(e)} for e in embs]


def make_embedder(cfg: Config):
    r = cfg.raw.get("ranking", {}) or {}
    if r.get("embedder") == "sentence-transformers":
        try:
            return SentenceTransformerEmbedder(r.get("embedding_model", "all-MiniLM-L6-v2"))
        except ImportError:
            print("  ! sentence-transformers not installed; falling back to tfidf")
    return TfidfEmbedder()


def _normalize(v: Vec) -> Vec:
    norm = math.sqrt(sum(x * x for x in v.values()))
    return {k: x / norm for k, x in v.items()} if norm else v


def dot(a: Vec, b: Vec) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(k, 0.0) for k, x in a.items())


def minmax(xs: list[float]) -> list[float]:
    """Scale to 0–1 across this week's candidates, keeping gaps proportional.

    (Percentile ranks were tried first: they turn a 0.03 vs 0.035 cosine difference into a
    0.33 gap, which swamps the study-type boosts.)
    """
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    if hi - lo < 1e-12:
        return [1.0] * len(xs)
    return [(x - lo) / (hi - lo) for x in xs]


class LogReg:
    """L2 logistic regression on sparse vectors, class-balanced, plain gradient descent."""

    def __init__(self, epochs: int = 300, lr: float = 0.5, l2: float = 1e-3):
        self.epochs, self.lr, self.l2 = epochs, lr, l2
        self.w: dict[int, float] = {}
        self.b = 0.0

    def fit(self, X: list[Vec], y: list[int]) -> "LogReg":
        pos = sum(y) or 1
        neg = (len(y) - sum(y)) or 1
        cw = {1: len(y) / (2 * pos), 0: len(y) / (2 * neg)}
        for _ in range(self.epochs):
            grad: dict[int, float] = {}
            gb = 0.0
            for x, t in zip(X, y):
                err = (self.prob(x) - t) * cw[t]
                gb += err
                for k, v in x.items():
                    grad[k] = grad.get(k, 0.0) + err * v
            n = len(X)
            for k in set(grad) | set(self.w):
                self.w[k] = self.w.get(k, 0.0) - self.lr * (grad.get(k, 0.0) / n
                                                            + self.l2 * self.w.get(k, 0.0))
            self.b -= self.lr * gb / n
        return self

    def prob(self, x: Vec) -> float:
        z = self.b + sum(v * self.w.get(k, 0.0) for k, v in x.items())
        return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


def feedback_weight(n: int, has_both: bool, min_n: int, full_n: int) -> float:
    if not has_both or n < min_n:
        return 0.0
    return min(1.0, (n - min_n + 1) / max(1, full_n - min_n + 1))


def study_boost(p: Paper, cfg: Config) -> tuple[float, list[str]]:
    b = cfg.raw.get("boosts", {}) or {}
    table = b.get("study_type", {}) or {}
    have = {pt.lower() for pt in p.pub_types}
    total, why = 0.0, []
    for pt, val in table.items():
        if pt.lower() in have:
            total += float(val)
            why.append(pt)
    # text fallbacks for types PubMed hasn't assigned yet: best single one
    best, best_pt = 0.0, None
    for pt, phrases in (b.get("study_type_text", {}) or {}).items():
        if pt.lower() in have:
            continue
        if has_phrase(p.text, phrases) and float(table.get(pt, 0)) > best:
            best, best_pt = float(table.get(pt, 0)), pt
    if best_pt:
        total += best
        why.append(f"{best_pt} (text)")
    return total, why


def score(streams: dict[str, list[Paper]], cfg: Config,
          ratings: list[tuple[str, int, str]]) -> None:
    """Fill p.scores[stream] and p.score_parts[stream] for every candidate in each stream."""
    r = cfg.raw.get("ranking", {}) or {}
    min_n = int(r.get("feedback_min_ratings", 10))
    full_n = int(r.get("feedback_full_weight_at", 50))
    phd_boost = float((cfg.raw.get("boosts", {}) or {}).get("phd_stream", 0.0))

    all_papers = list({id(p): p for ps in streams.values() for p in ps}.values())
    profiles = {s: cfg.profile(s) for s in streams}
    texts = ([p.text for p in all_papers] + list(profiles.values())
             + [t for t, _, _ in ratings])
    vecs = make_embedder(cfg).fit_transform(texts)
    pvec = {id(p): v for p, v in zip(all_papers, vecs)}
    off = len(all_papers)
    prof_vec = {s: vecs[off + i] for i, s in enumerate(profiles)}
    rated = vecs[off + len(profiles):]

    labels = [1 if rt > 0 else 0 for _, rt, _ in ratings]
    w = feedback_weight(len(labels), 0 < sum(labels) < len(labels), min_n, full_n)
    clf = LogReg().fit(rated, labels) if w > 0 else None

    for s, papers in streams.items():
        sims = [dot(pvec[id(p)], prof_vec[s]) for p in papers]
        pct = minmax(sims)
        for p, sim, pc in zip(papers, sims, pct):
            fb = clf.prob(pvec[id(p)]) if clf else 0.0
            model = (1 - w) * pc + w * fb
            boost, why = study_boost(p, cfg)
            sb = phd_boost if "phd" in p.streams else 0.0
            p.scores[s] = round(model + boost + sb, 4)
            p.score_parts[s] = {"profile": round(pc, 3), "cosine": round(sim, 4),
                                "feedback": round(fb, 3), "feedback_weight": round(w, 3),
                                "study_boost": round(boost, 3), "phd_boost": sb}
            if why:
                p.score_parts[s]["boosted_for"] = why   # type: ignore[assignment]
