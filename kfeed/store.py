"""SQLite state: what each source last returned, and every item ever seen (once per URL)."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

SCHEMA = """
CREATE TABLE IF NOT EXISTS source_state (
  source_id TEXT PRIMARY KEY,
  etag TEXT,
  last_modified TEXT,
  last_ok_at TEXT,
  last_error TEXT,
  fail_streak INTEGER NOT NULL DEFAULT 0,
  last_item_count INTEGER,
  runs INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS items (
  id TEXT PRIMARY KEY,
  source_id TEXT NOT NULL,
  url TEXT NOT NULL,
  title TEXT NOT NULL,
  author TEXT,
  published_at TEXT,
  first_seen_at TEXT NOT NULL,
  content_html TEXT,
  opening_line TEXT,
  char_len INTEGER,
  read_minutes INTEGER,
  topics TEXT NOT NULL DEFAULT '[]',
  is_paper INTEGER NOT NULL DEFAULT 0,
  baseline INTEGER NOT NULL DEFAULT 0,
  enriched INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS items_source ON items(source_id);
CREATE INDEX IF NOT EXISTS items_seen ON items(first_seen_at);
"""

TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "ref", "fbclid", "gclid"}


def canonical_url(url: str) -> str:
    """Drop fragments and tracking parameters so one article is one item."""
    p = urlsplit(url.strip())
    query = urlencode([(k, v) for k, v in parse_qsl(p.query) if k.lower() not in TRACKING_PARAMS])
    netloc = p.netloc.lower()
    path = p.path or "/"
    # arXiv: one item per paper, whatever version or listing it came from
    if netloc.endswith("arxiv.org") and path.startswith(("/abs/", "/pdf/")):
        paper = re.sub(r"v\d+$", "", path.split("/", 2)[2].removesuffix(".pdf"))
        return f"https://arxiv.org/abs/{paper}"
    return urlunsplit((p.scheme.lower(), netloc, path, query, ""))


def item_id(url: str) -> str:
    return hashlib.sha256(canonical_url(url).encode()).hexdigest()[:16]


@dataclass
class Item:
    source_id: str
    url: str
    title: str
    first_seen_at: str
    published_at: str | None = None
    author: str | None = None
    content_html: str | None = None
    topics: tuple[str, ...] = ()
    is_paper: bool = False
    baseline: bool = False
    opening_line: str | None = None

    @property
    def id(self) -> str:
        return item_id(self.url)


class Store:
    def __init__(self, path: Path | str):
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.commit()
        self.db.close()

    # source state
    def state(self, source_id: str) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM source_state WHERE source_id=?", (source_id,)).fetchone()

    def record_ok(self, source_id: str, at: str, etag: str | None, last_modified: str | None, count: int | None) -> None:
        self.db.execute(
            """INSERT INTO source_state(source_id, etag, last_modified, last_ok_at, last_error, fail_streak, last_item_count, runs)
               VALUES(?,?,?,?,NULL,0,?,1)
               ON CONFLICT(source_id) DO UPDATE SET etag=excluded.etag, last_modified=excluded.last_modified,
                 last_ok_at=excluded.last_ok_at, last_error=NULL, fail_streak=0,
                 last_item_count=COALESCE(excluded.last_item_count, source_state.last_item_count),
                 runs=source_state.runs+1""",
            (source_id, etag, last_modified, at, count),
        )

    def record_error(self, source_id: str, error: str) -> None:
        self.db.execute(
            """INSERT INTO source_state(source_id, last_error, fail_streak, runs) VALUES(?,?,1,1)
               ON CONFLICT(source_id) DO UPDATE SET last_error=excluded.last_error,
                 fail_streak=source_state.fail_streak+1, runs=source_state.runs+1""",
            (source_id, error[:300]),
        )

    def all_states(self) -> dict[str, sqlite3.Row]:
        return {r["source_id"]: r for r in self.db.execute("SELECT * FROM source_state")}

    # items
    def has(self, url: str) -> bool:
        return self.db.execute("SELECT 1 FROM items WHERE id=?", (item_id(url),)).fetchone() is not None

    def add(self, item: Item) -> bool:
        """Insert an item the first time its URL is seen. Returns True if it was new."""
        cur = self.db.execute(
            """INSERT OR IGNORE INTO items(id, source_id, url, title, author, published_at, first_seen_at,
                 content_html, topics, is_paper, baseline, opening_line)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                item.id,
                item.source_id,
                canonical_url(item.url),
                item.title,
                item.author,
                item.published_at,
                item.first_seen_at,
                item.content_html,
                json.dumps(list(item.topics)),
                int(item.is_paper),
                int(item.baseline),
                item.opening_line,
            ),
        )
        return cur.rowcount == 1

    def to_enrich(self, source_ids: list[str], since_iso: str, limit: int) -> list[sqlite3.Row]:
        """Unmeasured posts from these sources published since a date, newest first."""
        if not source_ids:
            return []
        marks = ",".join("?" * len(source_ids))
        return list(
            self.db.execute(
                f"""SELECT * FROM items WHERE enriched=0 AND baseline=0 AND source_id IN ({marks})
                      AND COALESCE(published_at, first_seen_at) >= ?
                    ORDER BY COALESCE(published_at, first_seen_at) DESC LIMIT ?""",
                (*source_ids, since_iso, limit),
            )
        )

    def set_enriched(self, iid: str, title: str | None, opening_line: str | None, char_len: int | None) -> None:
        read_minutes = max(1, round(char_len / 1200)) if char_len else None
        self.db.execute(
            """UPDATE items SET enriched=1, opening_line=?, char_len=?, read_minutes=?,
                 title=COALESCE(?, title), content_html=NULL WHERE id=?""",
            (opening_line, char_len, read_minutes, title, iid),
        )

    def recent(self, since_iso: str) -> list[sqlite3.Row]:
        return list(
            self.db.execute(
                "SELECT * FROM items WHERE baseline=0 AND COALESCE(published_at, first_seen_at) >= ?",
                (since_iso,),
            )
        )

    def commit(self) -> None:
        self.db.commit()
