import json
from datetime import datetime, timedelta, timezone

from conftest import source
from kfeed.compose import compose
from kfeed.store import Item, Store

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


def ago(hours):
    return (NOW - timedelta(hours=hours)).isoformat()


def add(store, sid, n, hours, **kw):
    store.add(Item(source_id=sid, url=f"https://{sid}.example.com/{n}", title=f"{sid} {n}",
                   first_seen_at=ago(hours), published_at=ago(hours), **kw))


def test_sections(make_registry, tmp_path):
    reg = make_registry(
        source(id="friend", follow=True),
        source(id="wire", speed="fast"),
        source(id="essays"),
        source(id="arxiv", speed="papers"),
    )
    store = Store(tmp_path / "t.db")
    add(store, "friend", 1, 100)  # 4 days old: leads
    add(store, "friend", 2, 24 * 30)  # a month old: waits to be crossed off
    add(store, "friend", 3, 24 * 61)  # too old
    for n in range(6):
        add(store, "wire", n, n)  # 6 fast items, max 3 per source
    add(store, "essays", 1, 30)
    add(store, "essays", 2, 30)
    store.add(Item(source_id="arxiv", url="https://arxiv.org/abs/2612.1", title="p", first_seen_at=ago(5),
                   published_at=ago(5), is_paper=True, topics=("speech-audio",)))
    rows = {r["url"]: r["id"] for r in store.db.execute("SELECT url, id FROM items")}
    store.set_enriched(rows["https://essays.example.com/1"], None, "It began.", 6000)
    store.set_enriched(rows["https://essays.example.com/2"], None, "Short.", 900)

    day = compose(reg, store, tmp_path / "out", now=NOW)

    assert [c["title"] for c in day["following"]] == ["friend 1", "friend 2"]
    assert len(day["new"]) == 3 and all(c["source_id"] == "wire" for c in day["new"])
    assert [(c["title"], c["read_minutes"], c["opening_line"]) for c in day["long_reads"]] == [("essays 1", 5, "It began.")]
    assert day["papers"][0]["preprint"] is True
    assert day["date"] == "2026-12-15"
    written = json.loads((tmp_path / "out" / "days" / "2026-12-15.json").read_text())
    assert written == json.loads((tmp_path / "out" / "latest.json").read_text())
    meta = json.loads((tmp_path / "out" / "sources.json").read_text())
    assert {s["id"] for s in meta["sources"]} == {"friend", "wire", "essays", "arxiv"}


def test_failing_source_is_flagged(make_registry, tmp_path):
    reg = make_registry(source())
    store = Store(tmp_path / "t.db")
    for _ in range(3):
        store.record_error("blog", "TimeoutError")
    day = compose(reg, store, tmp_path / "out", now=NOW)
    assert day["failing_sources"] == ["blog"]


def test_same_story_headlines():
    from kfeed.compose import same_story

    assert same_story("Sebi proposes uniform dormancy rules for demat and trading accounts",
                      "Sebi proposes uniform dormancy rules for demat, trading accounts")
    assert not same_story("Sebi proposes uniform dormancy rules for demat accounts",
                          "Sebi seeks Rs 10.3 crore from Avadhut Sathe")


def test_books_section(make_registry, tmp_path):
    reg = make_registry(
        source(id="hindi", speed="books", weight=3),
        source(id="reviews", speed="books", weight=1),
        source(id="wire", speed="fast"),
    )
    store = Store(tmp_path / "t.db")
    for n in range(4):
        add(store, "hindi", n, 30 + n)  # at most 2 a source
        add(store, "reviews", n, 2 + n)  # newer, but weighs less
    add(store, "hindi", 9, 24 * 8)  # older than a week
    add(store, "wire", 1, 1)
    day = compose(reg, store, tmp_path / "out", now=NOW)
    assert [c["title"] for c in day["books"]] == ["hindi 0", "hindi 1", "reviews 0", "reviews 1"]
    assert [c["source_id"] for c in day["new"]] == ["wire"]
