from conftest import source
from kfeed import ingest
from kfeed.store import Store, canonical_url

SEEN = "2026-12-15T10:00:00+00:00"


def test_feed_items_are_parsed_and_canonical(make_registry, fixture_bytes):
    reg = make_registry(source())
    items = ingest.parse_feed(reg.sources[0], fixture_bytes("blog.xml"), SEEN, {})
    assert [i.title for i in items] == ["A long essay", "A note"]  # untitled entry skipped
    assert canonical_url(items[0].url) == "https://blog.example.com/essay"
    assert items[0].published_at == "2026-12-14T08:00:00+00:00"


def test_arxiv_keeps_only_matching_new_papers(make_registry, fixture_bytes):
    reg = make_registry(source(id="arxiv", speed="papers", topics=["ai-ml"]))
    items = ingest.parse_feed(reg.sources[0], fixture_bytes("arxiv.xml"), SEEN, reg.paper_keywords)
    assert [i.title for i in items] == ["Malayalam Speech Recognition at Scale"]
    paper = items[0]
    assert paper.is_paper and set(paper.topics) == {"ai-ml", "speech-audio", "indic-malayalam"}
    assert paper.opening_line == "We train an ASR model for Malayalam. It works well."


def test_arxiv_versions_are_one_item():
    assert canonical_url("https://arxiv.org/abs/2612.00003v2") == "https://arxiv.org/abs/2612.00003"
    assert canonical_url("https://arxiv.org/pdf/2612.00003v1.pdf") == "https://arxiv.org/abs/2612.00003"


def test_page_links_first_run_is_baseline(make_registry):
    reg = make_registry(source(id="page", kind="page_links", feed_url="https://me.example.com/",
                               exclude=r"(twitter\.com|\.css)"))
    page = b'<a href="/post-1">Post one</a><a href="https://twitter.com/me">tw</a><a href="x.css">c</a><a href="/">home</a>'
    first = ingest.parse_watch(reg.sources[0], page, SEEN, first_run=True)
    assert [(i.url, i.title, i.baseline) for i in first] == [("https://me.example.com/post-1", "Post one", True)]
    later = ingest.parse_watch(reg.sources[0], page, SEEN, first_run=False)
    assert later[0].baseline is False


def test_sitemap_include(make_registry):
    reg = make_registry(source(id="map", kind="sitemap", include=r"/posts/"))
    xml = b"""<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://n.dev/posts/2-years-at-amazon</loc></url>
    <url><loc>https://n.dev/about</loc></url></urlset>"""
    items = ingest.parse_watch(reg.sources[0], xml, SEEN, first_run=False)
    assert [(i.url, i.title) for i in items] == [("https://n.dev/posts/2-years-at-amazon", "2 years at amazon")]


def test_ingest_records_failures_and_new_items(make_registry, fixture_bytes, tmp_path, monkeypatch):
    from kfeed import net

    reg = make_registry(source(), source(id="down", feed_url="https://down.example.com/feed"))

    def fake_fetch(url, etag=None, last_modified=None, via=None):
        if "down" in url:
            raise TimeoutError("timed out")
        return net.Response(200, fixture_bytes("blog.xml"), url, '"v1"', None)

    monkeypatch.setattr(net, "fetch", fake_fetch)
    store = Store(tmp_path / "t.db")
    r = ingest.ingest(reg, store, log=lambda *_: None)
    assert (r.ok, r.failed, r.new_items) == (1, 1, 2)
    assert store.state("down")["fail_streak"] == 1
    assert store.state("blog")["etag"] == '"v1"'
    r = ingest.ingest(reg, store, log=lambda *_: None)
    assert r.new_items == 0 and store.state("down")["fail_streak"] == 2
