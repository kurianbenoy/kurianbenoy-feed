import json
from pathlib import Path

from conftest import registry_dict, source
from kfeed.registry import validate

ROOT = Path(__file__).resolve().parent.parent


def test_real_registry_is_valid():
    assert validate(json.loads((ROOT / "data" / "sources.json").read_text())) == []


def test_every_followed_creator_is_present():
    raw = json.loads((ROOT / "data" / "sources.json").read_text())
    followed = {s["site_url"].split("/")[2].removeprefix("www.") for s in raw["sources"] if s.get("follow")}
    for host in ["nehasharma.dev", "alexstrick.com", "janusworx.com", "thottingal.in", "kavyamanohar.com",
                 "mrmoneymustache.com", "svp19.github.io", "hdidwania.github.io",
                 "fast.ai", "rachel.fast.ai", "jeremy.fast.ai", "hamel.dev"]:
        assert host in followed


def test_problems_are_listed():
    bad = registry_dict([
        source(),
        source(),  # duplicate id
        source(id="Bad Id", kind="email", speed="warp", feed_url="ftp://x", topics=["nope"], weight=7),
        source(id="map", kind="sitemap"),  # no include pattern
    ])
    problems = "\n".join(validate(bad))
    for expected in ["duplicate id", "lowercase slug", "kind must be", "speed must be", "feed_url must be",
                     "unknown topic 'nope'", "weight must be", "needs an include pattern"]:
        assert expected in problems
