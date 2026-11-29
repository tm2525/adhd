"""Local state: what has been shown (so overlapping windows never repeat a card) and ratings."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path

from .models import Paper

SCHEMA = """
CREATE TABLE IF NOT EXISTS shown (
    key         TEXT PRIMARY KEY,
    pmid        TEXT,
    doi         TEXT,
    title       TEXT,
    text        TEXT,
    journal     TEXT,
    stream      TEXT,
    score       REAL,
    first_shown TEXT,
    flags       TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS shown_pmid ON shown(pmid);
CREATE INDEX IF NOT EXISTS shown_doi  ON shown(doi);
CREATE TABLE IF NOT EXISTS ratings (
    key      TEXT PRIMARY KEY,
    rating   INTEGER NOT NULL,      -- +1 thumbs up, -1 thumbs down
    stream   TEXT,
    text     TEXT,
    note     TEXT,
    rated_at TEXT
);
"""


class Store:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(str(path))
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.commit()
        self.db.close()

    # ---- seen ------------------------------------------------------------
    def is_seen(self, p: Paper) -> bool:
        q = "SELECT 1 FROM shown WHERE key = ?"
        args: list = [p.key]
        if p.pmid:
            q += " OR pmid = ?"
            args.append(p.pmid)
        if p.doi:
            q += " OR doi = ?"
            args.append(p.doi)
        return self.db.execute(q + " LIMIT 1", args).fetchone() is not None

    def record_shown(self, papers: list[tuple[Paper, str]], on: date) -> None:
        self.db.executemany(
            "INSERT OR IGNORE INTO shown (key, pmid, doi, title, text, journal, stream, score,"
            " first_shown, flags) VALUES (?,?,?,?,?,?,?,?,?,?)",
            [(p.key, p.pmid, p.doi, p.title, p.text, p.journal, s, p.scores.get(s, 0.0),
              on.isoformat(), ";".join(p.flags)) for p, s in papers])
        self.db.commit()

    def lookup(self, key_or_id: str) -> sqlite3.Row | None:
        self.db.row_factory = sqlite3.Row
        try:
            k = key_or_id.strip()
            row = self.db.execute(
                "SELECT * FROM shown WHERE key = ? OR pmid = ? OR doi = ? OR key = ? OR key = ?",
                (k, k, k.lower(), f"pmid:{k}", f"doi:{k.lower()}")).fetchone()
            return row
        finally:
            self.db.row_factory = None

    # ---- flags -----------------------------------------------------------
    def pmids_to_recheck(self, since_days: int, today: date) -> list[tuple[str, str]]:
        cutoff = (today - timedelta(days=since_days)).isoformat()
        return self.db.execute(
            "SELECT pmid, flags FROM shown WHERE pmid IS NOT NULL AND first_shown >= ?",
            (cutoff,)).fetchall()

    def set_flags(self, pmid: str, flags: list[str]) -> None:
        self.db.execute("UPDATE shown SET flags = ? WHERE pmid = ?", (";".join(flags), pmid))
        self.db.commit()

    def title_for(self, pmid: str) -> tuple[str, str] | None:
        return self.db.execute("SELECT title, first_shown FROM shown WHERE pmid = ?",
                               (pmid,)).fetchone()

    # ---- ratings ---------------------------------------------------------
    def rate(self, key: str, rating: int, stream: str, text: str, note: str = "",
             on: date | None = None) -> None:
        self.db.execute(
            "INSERT INTO ratings (key, rating, stream, text, note, rated_at) VALUES (?,?,?,?,?,?)"
            " ON CONFLICT(key) DO UPDATE SET rating=excluded.rating, note=excluded.note,"
            " rated_at=excluded.rated_at",
            (key, rating, stream, text, note, (on or date.today()).isoformat()))
        self.db.commit()

    def ratings(self) -> list[tuple[str, int, str]]:
        """[(text, rating, stream)]"""
        return self.db.execute("SELECT text, rating, stream FROM ratings").fetchall()
