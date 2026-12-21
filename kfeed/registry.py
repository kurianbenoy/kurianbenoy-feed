"""Load and check data/sources.json, the one list of everything the pipeline reads."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from kfeed.net import VIAS

KINDS = {"feed", "sitemap", "page_links"}
SPEEDS = {"fast", "slow", "papers", "books"}
PAYWALLS = {"open", "metered", "paid"}
STATUSES = {"active", "paused"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    kind: str
    feed_url: str
    site_url: str
    speed: str
    topics: tuple[str, ...]
    weight: int = 2
    follow: bool = False
    paywall: str = "open"
    status: str = "active"
    verified_at: str = ""
    author: str | None = None
    include: str | None = None
    exclude: str | None = None
    via: str | None = None

    @property
    def active(self) -> bool:
        return self.status == "active"


@dataclass
class Registry:
    sources: list[Source]
    topics: dict[str, str]  # slug -> reader name
    paper_keywords: dict[str, list[str]] = field(default_factory=dict)

    def by_id(self) -> dict[str, Source]:
        return {s.id: s for s in self.sources}

    def active(self) -> list[Source]:
        return [s for s in self.sources if s.active]


class RegistryError(ValueError):
    """The registry file is wrong; the message lists every problem found."""


def _http_url(value: object) -> bool:
    if not isinstance(value, str):
        return False
    p = urlparse(value)
    return p.scheme in ("http", "https") and bool(p.netloc)


def validate(raw: dict) -> list[str]:
    """Return a list of problems; empty means the registry is good."""
    problems: list[str] = []
    if raw.get("schema_version") != 1:
        problems.append("schema_version must be 1")
    topics = raw.get("topics") or []
    topic_slugs = {t.get("slug") for t in topics if isinstance(t, dict)}
    if not topic_slugs:
        problems.append("topics must list at least one topic")
    for key in (raw.get("paper_keywords") or {}):
        if key not in topic_slugs:
            problems.append(f"paper_keywords: unknown topic {key!r}")
    seen: set[str] = set()
    for i, s in enumerate(raw.get("sources") or []):
        where = f"sources[{i}] ({s.get('id', '?')})"
        sid = s.get("id")
        if not isinstance(sid, str) or not ID_RE.match(sid):
            problems.append(f"{where}: id must be a lowercase slug")
        elif sid in seen:
            problems.append(f"{where}: duplicate id")
        else:
            seen.add(sid)
        if not s.get("name"):
            problems.append(f"{where}: name is missing")
        if s.get("kind") not in KINDS:
            problems.append(f"{where}: kind must be one of {sorted(KINDS)}")
        if s.get("speed") not in SPEEDS:
            problems.append(f"{where}: speed must be one of {sorted(SPEEDS)}")
        if s.get("paywall", "open") not in PAYWALLS:
            problems.append(f"{where}: paywall must be one of {sorted(PAYWALLS)}")
        if s.get("status", "active") not in STATUSES:
            problems.append(f"{where}: status must be one of {sorted(STATUSES)}")
        for key in ("feed_url", "site_url"):
            if not _http_url(s.get(key)):
                problems.append(f"{where}: {key} must be an http(s) URL")
        w = s.get("weight", 2)
        if not isinstance(w, int) or not 1 <= w <= 3:
            problems.append(f"{where}: weight must be 1, 2 or 3")
        for t in s.get("topics") or []:
            if t not in topic_slugs:
                problems.append(f"{where}: unknown topic {t!r}")
        for key in ("include", "exclude"):
            if s.get(key):
                try:
                    re.compile(s[key])
                except re.error as e:
                    problems.append(f"{where}: {key} is not a valid regex ({e})")
        if s.get("via") is not None and s.get("via") not in VIAS:
            problems.append(f"{where}: via must be one of {sorted(VIAS)}")
        if s.get("kind") in ("sitemap",) and not s.get("include"):
            problems.append(f"{where}: a sitemap source needs an include pattern")
    if not seen:
        problems.append("sources must list at least one source")
    return problems


def load(path: Path) -> Registry:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    problems = validate(raw)
    if problems:
        raise RegistryError("\n".join(problems))
    sources = [
        Source(
            id=s["id"],
            name=s["name"],
            kind=s["kind"],
            feed_url=s["feed_url"],
            site_url=s["site_url"],
            speed=s["speed"],
            topics=tuple(s.get("topics") or ()),
            weight=s.get("weight", 2),
            follow=bool(s.get("follow", False)),
            paywall=s.get("paywall", "open"),
            status=s.get("status", "active"),
            verified_at=s.get("verified_at", ""),
            author=s.get("author"),
            include=s.get("include"),
            exclude=s.get("exclude"),
            via=s.get("via"),
        )
        for s in raw["sources"]
    ]
    return Registry(
        sources=sources,
        topics={t["slug"]: t["name"] for t in raw["topics"]},
        paper_keywords=raw.get("paper_keywords") or {},
    )
