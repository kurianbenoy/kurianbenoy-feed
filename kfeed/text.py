"""Read an article's own words out of HTML: its title, its length, and its first sentence.

No summary is ever written. The opening line is the writer's first sentence, verbatim.
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser

OPENING_MAX = 280
MIN_PARAGRAPH = 40  # characters; shorter paragraphs are bylines, captions, "Subscribe" and the like

_SKIP = {"script", "style", "noscript", "nav", "footer", "header", "aside", "form", "figure", "figcaption", "button", "svg"}
_BLOCK = {"p", "li", "blockquote", "h1", "h2", "h3", "h4", "pre", "td"}


class _Extractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self._in_title = False
        self._skip = 0
        self._container = 0  # depth inside <article> or <main>
        self._buf: list[str] | None = None
        self._buf_tag = ""
        self.paras_all: list[str] = []
        self.paras_main: list[str] = []
        self.og_title = ""

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            a = dict(attrs)
            if a.get("property") == "og:title" and a.get("content"):
                self.og_title = a["content"].strip()
        if tag == "title":
            self._in_title = True
        if tag in _SKIP:
            self._skip += 1
        if tag in ("article", "main"):
            self._container += 1
        if tag in ("p",) and self._skip == 0:
            self._buf = []
            self._buf_tag = tag
        if tag == "br" and self._buf is not None:
            self._buf.append(" ")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in _SKIP and self._skip:
            self._skip -= 1
        if tag == self._buf_tag and self._buf is not None:
            text = _squash("".join(self._buf))
            if text:
                self.paras_all.append(text)
                if self._container:
                    self.paras_main.append(text)
            self._buf = None
        if tag in ("article", "main") and self._container:
            self._container -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._buf is not None and self._skip == 0:
            self._buf.append(data)


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


_SENTENCE_END = re.compile(r"(?<=[.!?…])[\"'”’)\]]*\s+(?=[\"'“‘(\[]?[A-Z0-9ഀ-ൿऀ-ॿ])")


SHORT_SENTENCE = 60


def first_sentence(paragraph: str, limit: int = OPENING_MAX) -> str:
    """The paragraph's first sentence, verbatim; a very short one takes the next sentence too.

    Over the limit, it is cut at a word and ends with …
    """
    end = 0
    for m in _SENTENCE_END.finditer(paragraph):
        # m.end() keeps closing quotes or brackets that belong to the sentence
        end = m.end()
        if len(paragraph[:end].strip()) >= SHORT_SENTENCE:
            break
    else:
        end = len(paragraph)
    sentence = paragraph[:end].strip()
    if len(sentence) <= limit:
        return sentence
    cut = sentence[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:—– ")
    return cut + "…"


def extract(html_text: str) -> dict:
    """Return {'title', 'char_len', 'opening_line'} for a page or a feed's content HTML."""
    p = _Extractor()
    try:
        p.feed(html_text)
        p.close()
    except Exception:  # malformed HTML: keep whatever was read
        pass
    paras = p.paras_main if sum(map(len, p.paras_main)) >= 500 else p.paras_all
    body = [x for x in paras if len(x) >= MIN_PARAGRAPH]
    char_len = sum(len(x) for x in body)
    opening = first_sentence(body[0]) if body else None
    title = _squash(html.unescape(p.og_title or p.title)) or None
    return {"title": title, "char_len": char_len, "opening_line": opening}
