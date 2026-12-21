import json
import re
from pathlib import Path

import pytest

from conftest import registry_dict, source
from kfeed import net
from kfeed.registry import validate

ROOT = Path(__file__).resolve().parent.parent


def test_relay_allowlist_matches_the_registry():
    raw = json.loads((ROOT / "data" / "sources.json").read_text())
    relayed = {s["feed_url"] for s in raw["sources"] if s.get("via") == "relay"}
    js = (ROOT / "web" / "functions" / "api" / "relay.js").read_text()
    allow = set(re.findall(r'"(https?://[^"]+)"', js.split("new Set([", 1)[1].split("])", 1)[0]))
    assert relayed == allow


def test_relay_request_url_carries_the_feed_url():
    got = net.request_url("https://a.substack.com/feed?x=1&y=2", "relay")
    assert got == net.RELAY_URL + "?url=https%3A%2F%2Fa.substack.com%2Ffeed%3Fx%3D1%26y%3D2"
    assert net.request_url("https://a.example/feed") == "https://a.example/feed"
    with pytest.raises(ValueError):
        net.request_url("https://a.example/feed", "carrier-pigeon")


def test_unknown_via_is_a_problem():
    problems = "\n".join(validate(registry_dict([source(via="carrier-pigeon")])))
    assert "via must be one of" in problems
    assert validate(registry_dict([source(via="relay")])) == []


def _http_error(code):
    import urllib.error
    return urllib.error.HTTPError("https://relay/", code, "x", {}, None)


def test_relay_retries_429_then_succeeds(monkeypatch):
    calls, sleeps = [], []
    ok = net.Response(200, b"<rss/>", "https://a.substack.com/feed", None, None)

    def fake_get(url, target, etag, last_modified, via):
        calls.append(target)
        if len(calls) < 3:
            raise _http_error(429)
        return ok

    monkeypatch.setattr(net, "check_url", lambda u: None)
    monkeypatch.setattr(net, "_get", fake_get)
    monkeypatch.setattr(net.time, "sleep", sleeps.append)
    assert net.fetch("https://a.substack.com/feed", via="relay") is ok
    assert len(calls) == 3
    assert 5.0 in sleeps and 15.0 in sleeps


def test_relay_gives_up_and_other_errors_are_not_retried(monkeypatch):
    calls = []

    def fake_get(url, target, etag, last_modified, via):
        calls.append(1)
        raise _http_error(429 if len(calls) < 99 else 500)

    monkeypatch.setattr(net, "check_url", lambda u: None)
    monkeypatch.setattr(net, "_get", fake_get)
    monkeypatch.setattr(net.time, "sleep", lambda s: None)
    with pytest.raises(Exception, match="429"):
        net.fetch("https://a.substack.com/feed", via="relay")
    assert len(calls) == 1 + len(net.RELAY_RETRY_WAITS_S)

    calls.clear()
    monkeypatch.setattr(net, "_get", lambda *a: calls.append(1) or (_ for _ in ()).throw(_http_error(403)))
    with pytest.raises(Exception, match="403"):
        net.fetch("https://a.substack.com/feed", via="relay")
    assert len(calls) == 1
