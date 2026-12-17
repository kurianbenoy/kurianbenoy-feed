"""Choose the day's reading and write it as JSON for the site.

Rules only, no model calls:
- From people you follow: every post from a followed source in the last 60 days. Leads the page;
  the site hides a post once Kurian crosses it off (kept in his browser, not here).
- What's new: fast sources, last 72 hours (7 days if fewer than 10 items), up to 30.
- Long reads: slow sources, 3,000+ characters, last 14 days, up to 8, each with its opening line.
- Books and publishing: book sources, last 7 days, up to 12, at most 2 a source, with the opening
  line when there is one. Weight leads, so Indian-language and trade sources come before reviews.
- Papers: arXiv papers matching the paper keywords, last 3 days, up to 10.
No source fills more than 3 places in a section, an item appears in one section only, and
two headlines sharing most of their words count as one story (the first, best-ranked, is kept).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .registry import Registry
from .store import Store

IST = ZoneInfo("Asia/Kolkata")

FOLLOW_DAYS = 60  # long enough that a post waits to be crossed off on the site
FOLLOW_MAX = 100
NEW_HOURS = 72
NEW_WIDE_DAYS = 7
NEW_MIN = 10
NEW_MAX = 30
LONG_DAYS = 14
LONG_MIN_CHARS = 3000
LONG_MAX = 8
BOOKS_DAYS = 7
BOOKS_MAX = 12
BOOKS_PER_SOURCE = 2
PAPER_DAYS = 3
PAPER_MAX = 10
PER_SOURCE = 3
FAILING_AFTER = 3  # failed runs in a row before a source is shown as failing


def _when(row) -> str:
    return row["published_at"] or row["first_seen_at"]


def _age_hours(row, now: datetime) -> float:
    return max(0.0, (now - datetime.fromisoformat(_when(row))).total_seconds() / 3600)


_WORD = re.compile(r"[a-z0-9₹$]+")
SAME_STORY = 0.6  # share of shared words above which two headlines are one story


def _words(title: str) -> set[str]:
    return {w for w in _WORD.findall(title.lower()) if len(w) > 2 or w.isdigit()}


def same_story(a: str, b: str) -> bool:
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return False
    return len(wa & wb) / len(wa | wb) >= SAME_STORY


def _cap(rows, limit: int, per_source: int = PER_SOURCE):
    """Keep the order; at most per_source items a source; one headline per story."""
    out, count = [], Counter()
    for r in rows:
        if count[r["source_id"]] >= per_source:
            continue
        if any(same_story(r["title"], o["title"]) for o in out):
            continue
        count[r["source_id"]] += 1
        out.append(r)
        if len(out) >= limit:
            break
    return out


def _card(row, registry: Registry) -> dict:
    s = registry.by_id()[row["source_id"]]
    card = {
        "id": row["id"],
        "url": row["url"],
        "title": row["title"],
        "source_id": s.id,
        "source_name": s.name,
        "author": row["author"] or s.author,
        "published_at": _when(row),
        "topics": json.loads(row["topics"]),
    }
    if row["opening_line"]:
        card["opening_line"] = row["opening_line"]
    if row["read_minutes"]:
        card["read_minutes"] = row["read_minutes"]
    if s.paywall != "open":
        card["paywall"] = s.paywall
    if row["is_paper"]:
        card["preprint"] = True
    return card


def select(registry: Registry, store: Store, now: datetime) -> dict:
    by_id = registry.by_id()
    rows = [r for r in store.recent((now - timedelta(days=max(LONG_DAYS, FOLLOW_DAYS))).isoformat()) if r["source_id"] in by_id]
    rows.sort(key=_when, reverse=True)
    used: set[str] = set()

    def fresh(r, hours: float) -> bool:
        return r["id"] not in used and _age_hours(r, now) <= hours

    follow = _cap(
        [r for r in rows if by_id[r["source_id"]].follow and fresh(r, FOLLOW_DAYS * 24)],
        limit=FOLLOW_MAX,
        per_source=FOLLOW_MAX,
    )  # every post, but a post cross-posted on two followed sites shows once
    used.update(r["id"] for r in follow)

    def new_pool(hours: float):
        pool = [r for r in rows if by_id[r["source_id"]].speed == "fast" and fresh(r, hours)]
        # recency, weighted by how much the source matters
        pool.sort(key=lambda r: by_id[r["source_id"]].weight / (1 + _age_hours(r, now) / 24), reverse=True)
        return _cap(pool, NEW_MAX)

    new = new_pool(NEW_HOURS)
    if len(new) < NEW_MIN:
        new = new_pool(NEW_WIDE_DAYS * 24)
    used.update(r["id"] for r in new)

    long_pool = [
        r
        for r in rows
        if by_id[r["source_id"]].speed == "slow" and (r["char_len"] or 0) >= LONG_MIN_CHARS and fresh(r, LONG_DAYS * 24)
    ]
    long_pool.sort(key=lambda r: by_id[r["source_id"]].weight / (1 + _age_hours(r, now) / 72), reverse=True)
    long_reads = _cap(long_pool, LONG_MAX)
    used.update(r["id"] for r in long_reads)

    books_pool = [r for r in rows if by_id[r["source_id"]].speed == "books" and fresh(r, BOOKS_DAYS * 24)]
    books_pool.sort(key=lambda r: by_id[r["source_id"]].weight / (1 + _age_hours(r, now) / 48), reverse=True)
    books = _cap(books_pool, BOOKS_MAX, BOOKS_PER_SOURCE)
    used.update(r["id"] for r in books)

    paper_pool = [r for r in rows if r["is_paper"] and fresh(r, PAPER_DAYS * 24)]
    # papers matching more of the subjects first, then the newest
    paper_pool.sort(key=lambda r: (len(json.loads(r["topics"])), _when(r)), reverse=True)
    papers = paper_pool[:PAPER_MAX]

    return {
        "following": [_card(r, registry) for r in follow],
        "new": [_card(r, registry) for r in new],
        "long_reads": [_card(r, registry) for r in long_reads],
        "books": [_card(r, registry) for r in books],
        "papers": [_card(r, registry) for r in papers],
    }


def source_health(registry: Registry, store: Store) -> list[dict]:
    states = store.all_states()
    out = []
    for s in registry.sources:
        st = states.get(s.id)
        out.append(
            {
                "id": s.id,
                "name": s.name,
                "site_url": s.site_url,
                "kind": s.kind,
                "speed": s.speed,
                "topics": list(s.topics),
                "follow": s.follow,
                "paywall": s.paywall,
                "status": s.status,
                "last_ok_at": st["last_ok_at"] if st else None,
                "failing": bool(st and st["fail_streak"] >= FAILING_AFTER),
                "last_error": st["last_error"] if st and st["fail_streak"] else None,
            }
        )
    return out


def compose(registry: Registry, store: Store, out_dir: Path, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    day = now.astimezone(IST).date().isoformat()
    chosen = select(registry, store, now)
    health = source_health(registry, store)
    edition = {
        "schema_version": 1,
        "date": day,
        "generated_at": now.replace(microsecond=0).isoformat(),
        **chosen,
        "source_count": sum(1 for h in health if h["status"] == "active"),
        "failing_sources": [h["id"] for h in health if h["failing"]],
    }
    out_dir = Path(out_dir)
    (out_dir / "days").mkdir(parents=True, exist_ok=True)
    text = json.dumps(edition, indent=2, ensure_ascii=False) + "\n"
    # a second run the same day replaces that day's file: one page per day
    (out_dir / "days" / f"{day}.json").write_text(text, encoding="utf-8")
    (out_dir / "latest.json").write_text(text, encoding="utf-8")
    meta = {"schema_version": 1, "generated_at": edition["generated_at"], "topics": registry.topics, "sources": health}
    (out_dir / "sources.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return edition
