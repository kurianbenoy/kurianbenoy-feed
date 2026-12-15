import json
from pathlib import Path

import pytest

from kfeed.registry import load

FIXTURES = Path(__file__).parent / "fixtures"


def source(**kw):
    base = {
        "id": "blog",
        "name": "A Blog",
        "kind": "feed",
        "feed_url": "https://blog.example.com/feed.xml",
        "site_url": "https://blog.example.com/",
        "speed": "slow",
        "topics": ["ai-ml"],
        "weight": 2,
    }
    base.update(kw)
    return base


def registry_dict(sources):
    return {
        "schema_version": 1,
        "topics": [{"slug": "ai-ml", "name": "AI"}, {"slug": "speech-audio", "name": "Speech"},
                   {"slug": "indic-malayalam", "name": "Indic"}],
        "paper_keywords": {"speech-audio": ["speech", "asr"], "indic-malayalam": ["malayalam", "indic"]},
        "sources": sources,
    }


@pytest.fixture
def make_registry(tmp_path):
    def make(*sources):
        p = tmp_path / "sources.json"
        p.write_text(json.dumps(registry_dict(list(sources))))
        return load(p)

    return make


@pytest.fixture
def fixture_bytes():
    def read(name, **replace):
        text = (FIXTURES / name).read_text()
        for k, v in replace.items():
            text = text.replace(k, v)
        return text.encode()

    return read
