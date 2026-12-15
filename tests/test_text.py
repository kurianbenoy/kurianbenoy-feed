from kfeed.text import extract, first_sentence


def test_first_sentence_is_verbatim():
    assert first_sentence("The river rose. We walked to the bridge anyway.", limit=280).startswith("The river rose.")


def test_short_first_sentence_takes_the_next():
    p = "This is part 2. The first part asked why happiness surveys broke down after 2020, and this one answers."
    assert first_sentence(p) == p


def test_long_sentence_is_cut_at_a_word():
    s = first_sentence("word " * 100)
    assert len(s) <= 280 and s.endswith("…") and not s.endswith(" …")


def test_extract_prefers_article_and_skips_chrome():
    page = """<html><head><title>Ignored</title><meta property="og:title" content="Real title"></head>
    <body><nav><p>Home About Subscribe to the newsletter today please</p></nav>
    <article><p>By me</p><p>It was the deepest point of winter, and the batteries were running low. Then more.</p>
    """ + "<p>" + "Body text goes here. " * 40 + "</p></article><footer><p>Copyright notice for the whole site here</p></footer></body></html>"
    got = extract(page)
    assert got["title"] == "Real title"
    assert got["opening_line"] == "It was the deepest point of winter, and the batteries were running low."
    assert got["char_len"] > 800


def test_extract_survives_garbage():
    assert extract("<p>unclosed <b>tags")["char_len"] == 0
