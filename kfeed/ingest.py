"""Fetch every active source and store what is new.

Three ways to read a source:
- feed: RSS or Atom.
- sitemap: a sitemap.xml; each new URL matching `include` is a new post.
- page_links: a page; each new link on it (after `include`/`exclude`) is a new post.

For sitemap and page_links there are no dates, so the first run only records what is already
there (marked baseline, never shown); from then on, a URL not seen before is a new post.
"""

from __future__ import annotations

import calendar
import concurrent.futures as cf
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import feedparser

from . import net
from .registry import Registry, Source
from .store import Item, Store, canonical_url
from .text import extract, first_sentence

PARALLEL = 4


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _iso(struct: time.struct_time | None) -> str | None:
    if not struct:
        return None
    return datetime.fromtimestamp(calendar.timegm(struct), timezone.utc).isoformat()


@dataclass
class Fetched:
    source: Source
    response: net.Response | None = None
    error: str | None = None


def _fetch(source: Source, etag: str | None, last_modified: str | None) -> Fetched:
    try:
        return Fetched(source, net.fetch(source.feed_url, etag, last_modified, via=source.via))
    except Exception as e:  # one failing source never stops a run
        return Fetched(source, error=f"{type(e).__name__}: {e}")


# feeds -----------------------------------------------------------------------------------------

def _entry_html(entry) -> str | None:
    content = entry.get("content")
    if content:
        return max((c.get("value", "") for c in content), key=len) or None
    return entry.get("summary") or None


def paper_topics(text: str, keywords: dict[str, list[str]]) -> list[str]:
    low = text.lower()
    found = []
    for topic, words in keywords.items():
        for w in words:
            if re.search(r"(?<![a-z])" + re.escape(w.lower()) + r"(?![a-z])", low):
                found.append(topic)
                break
    return found


def parse_feed(source: Source, body: bytes, seen_at: str, keywords: dict[str, list[str]]) -> list[Item]:
    parsed = feedparser.parse(body)
    if parsed.bozo and not parsed.entries:
        raise ValueError(f"not a feed: {parsed.bozo_exception}")
    items = []
    for e in parsed.entries:
        link = e.get("link")
        title = (e.get("title") or "").strip()
        if not link or not title:
            continue
        topics = list(source.topics)
        is_paper = source.speed == "papers"
        if is_paper:
            # arXiv: keep new and cross-listed papers that match the paper keywords; skip revisions
            if e.get("arxiv_announce_type", "new") not in ("new", "cross"):
                continue
            matched = paper_topics(f"{title} {e.get('summary', '')}", keywords)
            if not matched:
                continue
            topics = sorted(set(topics) | set(matched))
        opening = None
        if is_paper:
            abstract = re.sub(r"^.*?Abstract:\s*", "", e.get("summary", ""), flags=re.S)
            opening = first_sentence(re.sub(r"\s+", " ", abstract)) if abstract.strip() else None
        published = _iso(e.get("published_parsed") or e.get("updated_parsed"))
        if published and published > seen_at:  # dates in the future are not trusted
            published = seen_at
        authors = e.get("author") or source.author
        items.append(
            Item(
                source_id=source.id,
                url=urljoin(source.site_url, link),
                title=re.sub(r"\s+", " ", title),
                first_seen_at=seen_at,
                published_at=published,
                author=authors if not is_paper else (authors or "")[:200] or None,
                content_html=None if is_paper else _entry_html(e),
                topics=tuple(topics),
                is_paper=is_paper,
                opening_line=opening,
            )
        )
    return items


# sitemaps and pages ----------------------------------------------------------------------------

def sitemap_urls(body: bytes) -> list[str]:
    root = ET.fromstring(body)
    return [el.text.strip() for el in root.iter() if el.tag.endswith("loc") and el.text]


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            self.links.append((self._href, re.sub(r"\s+", " ", "".join(self._text)).strip()))
            self._href = None


def page_links(body: bytes, base: str) -> list[tuple[str, str]]:
    p = _Links()
    p.feed(body.decode("utf-8", "replace"))
    out, seen = [], set()
    for href, text in p.links:
        url = urljoin(base, href)
        if urlparse(url).scheme not in ("http", "https"):
            continue
        key = canonical_url(url)
        if key in seen or key == canonical_url(base):
            continue
        seen.add(key)
        out.append((url, text))
    return out


def _keep(source: Source, url: str) -> bool:
    if source.include and not re.search(source.include, url):
        return False
    if source.exclude and re.search(source.exclude, url):
        return False
    return True


def parse_watch(source: Source, body: bytes, seen_at: str, first_run: bool) -> list[Item]:
    if source.kind == "sitemap":
        pairs = [(u, "") for u in sitemap_urls(body)]
    else:
        pairs = page_links(body, source.feed_url)
    items = []
    for url, text in pairs:
        if not _keep(source, url):
            continue
        title = text or url.rstrip("/").rsplit("/", 1)[-1].replace("-", " ").strip() or url
        items.append(
            Item(
                source_id=source.id,
                url=url,
                title=title,
                first_seen_at=seen_at,
                author=source.author,
                topics=source.topics,
                baseline=first_run,
            )
        )
    return items


# the run ---------------------------------------------------------------------------------------

@dataclass
class IngestReport:
    ok: int = 0
    unchanged: int = 0
    failed: int = 0
    new_items: int = 0


def ingest(registry: Registry, store: Store, only: set[str] | None = None, log=print) -> IngestReport:
    sources = [s for s in registry.active() if not only or s.id in only]
    states = store.all_states()
    report = IngestReport()
    seen_at = now_iso()

    def job(s: Source) -> Fetched:
        st = states.get(s.id)
        # watched pages have no reliable validators; fetch them whole every time
        use_cache = s.kind == "feed"
        return _fetch(s, st["etag"] if st and use_cache else None, st["last_modified"] if st and use_cache else None)

    # relayed feeds go one at a time (net.fetch spaces them out), on a thread of their own, so
    # their waits do not hold up the other sources
    relayed = [s for s in sources if s.via]
    direct = [s for s in sources if not s.via]
    with cf.ThreadPoolExecutor(1) as slow, cf.ThreadPoolExecutor(PARALLEL) as pool:
        relayed_results = slow.map(job, relayed)
        results = list(pool.map(job, direct)) + list(relayed_results)

    for f in results:
        s = f.source
        if f.error:
            store.record_error(s.id, f.error)
            report.failed += 1
            log(f"  fail  {s.id}: {f.error}")
            continue
        r = f.response
        if r.status == 304:
            store.record_ok(s.id, seen_at, r.etag, r.last_modified, None)
            report.unchanged += 1
            continue
        st = states.get(s.id)
        first_run = not (st and st["last_ok_at"])
        try:
            if s.kind == "feed":
                items = parse_feed(s, r.body, seen_at, registry.paper_keywords)
                if first_run:
                    # undated entries on a first read would all look new today; record them only
                    for i in items:
                        i.baseline = i.published_at is None
            else:
                items = parse_watch(s, r.body, seen_at, first_run)
        except Exception as e:
            store.record_error(s.id, f"parse: {type(e).__name__}: {e}")
            report.failed += 1
            log(f"  fail  {s.id}: parse: {e}")
            continue
        new = sum(store.add(i) for i in items)
        store.record_ok(s.id, seen_at, r.etag, r.last_modified, len(items))
        report.ok += 1
        report.new_items += new
        if new:
            log(f"  new   {s.id}: {new}")
    store.commit()
    return report


# enrich ----------------------------------------------------------------------------------------

def enrich(registry: Registry, store: Store, limit: int = 80, days: int = 14, log=print) -> int:
    """Measure new posts from slow, book and followed sources: title, length, verbatim opening line.

    The feed's own content is used when it holds the full post; otherwise the page is fetched,
    except for paywalled sources, whose pages are never read.
    """
    by_id = registry.by_id()
    wanted = [s.id for s in registry.active() if s.speed in ("slow", "books") or s.follow]
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    rows = store.to_enrich(wanted, since, limit)

    def job(row):
        s = by_id.get(row["source_id"])
        html_text = row["content_html"] or ""
        got = extract(html_text) if html_text else {"title": None, "char_len": 0, "opening_line": None}
        if got["char_len"] < 1500 and s and s.paywall == "open":
            try:
                page = net.fetch(row["url"]).body.decode("utf-8", "replace")
                fetched = extract(page)
                if fetched["char_len"] > got["char_len"] or s.kind != "feed":
                    got = fetched
            except Exception as e:
                log(f"  skip  {row['source_id']}: {row['url']}: {type(e).__name__}")
        # a feed names its posts; only watched pages need the title read from the page
        if not s or s.kind == "feed":
            got["title"] = None
        return row["id"], got

    with cf.ThreadPoolExecutor(PARALLEL) as pool:
        for iid, got in pool.map(job, rows):
            store.set_enriched(iid, got["title"], got["opening_line"], got["char_len"] or None)
    store.commit()
    return len(rows)
