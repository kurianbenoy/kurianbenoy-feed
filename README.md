# kurianbenoy-feed

Kurian's daily reading page. Twice a day a small Python pipeline reads a curated list of sources,
keeps what is new, and an Astro site shows it sorted by how long it takes to read. Shaped after
[Pry](https://pry.bebhuvan.com). Spec: [the design doc](https://claude.ai/artifact/N9z5n8qzEEQcoRgkNLGyeK).
Decisions: [DECISIONS.md](DECISIONS.md).

The home page, in order:

| Section | What it holds |
| --- | --- |
| From people you follow | Every post in the last 60 days from the people in `data/sources.json` with `"follow": true`, until you cross it off with its **Done** button (synced across browsers, see below) |
| What's new (1′) | Fast sources, last 72 hours, one line each, at most 3 per source, one headline per story |
| Long reads (10′) | Slow sources, 3,000+ characters, last 14 days, opened by the writer's own first sentence |
| Books and publishing (5′) | Book sources, last 7 days, at most 12 and 2 per source; Indian-language publishing, translation and the book trade rank first |
| Papers (10′) | New arXiv papers in cs.CL, eess.AS, cs.SD, cs.LG that mention speech, audio or Indic languages |

No language model is called anywhere. Nothing is summarised.

## Run it

```bash
# pipeline (Python 3.11+)
uv venv .venv && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/kfeed sources validate     # check data/sources.json, no network
.venv/bin/kfeed sources check        # fetch every source and count its items
.venv/bin/kfeed run                  # ingest -> enrich -> compose into data/site_cache/
.venv/bin/pytest                     # offline tests

# site (Node 22.23.4+, see .nvmrc)
cd web && npm ci
npm run dev                          # http://localhost:4321
npm run verify                       # astro check, build, output tests
```

## Add a source or a person

Edit `data/sources.json`, then run `kfeed sources validate` and `kfeed sources check`.

- `kind`: `feed` (RSS/Atom), `sitemap` (new URLs matching `include` are new posts), or `page_links`
  (new links on a page, filtered by `include`/`exclude`). Use the last two for sites with no feed.
  Their first read only records what is there; later reads show what is new.
- `speed`: `fast` (What's new), `slow` (Long reads), `books` (Books and publishing), `papers` (arXiv, filtered by `paper_keywords`).
- `follow: true` puts every new post at the top of the page.
- `paywall`: `open`, `metered` or `paid`. Pages of non-open sources are never fetched.
- `weight`: 1 to 3, how much a source counts in ranking.
- `via: "relay"` fetches the feed through `/api/relay` on the site, for sites that refuse GitHub's runners. Add its `feed_url` to `ALLOW` in `web/functions/api/relay.js` too; a test checks the two agree.

## How it runs

`.github/workflows/daily.yml` runs at 06:00 and 18:00 IST: tests, `kfeed run`, commits
`data/site_cache/`, builds and checks the site, and deploys `web/dist` to the Cloudflare Pages
project `kurianbenoy-feed` when the `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` secrets exist.
The site is served at <https://feed.kurianbenoy.org>: DNS stays at Namecheap, where `feed` is a
CNAME to `kurianbenoy-feed.pages.dev`. Pipeline state (`data/feed.db`)
is kept in the Actions cache.

## Crossed-off posts across browsers

`web/functions/api/done.js` is a Cloudflare Pages Function that keeps what you cross off in one
value of the KV namespace `DONE` (bound in `web/wrangler.jsonc`), so every browser sees the same
list. There is no login. If the function cannot be reached, a browser keeps to its own localStorage.

## Layout

- `data/sources.json`: every source, the topics, the paper keywords
- `kfeed/`: `registry.py` (load and check sources), `net.py` (fetch with conditional GET and a
  private-address guard), `ingest.py` (feeds, sitemaps, pages, enrich), `text.py` (title, length,
  opening line), `store.py` (SQLite), `compose.py` (the day's selection), `cli.py`
- `data/site_cache/`: the pipeline's output and the site's only input: `latest.json`,
  `days/YYYY-MM-DD.json`, `sources.json`
- `web/`: the Astro site; `src/data/schema.ts` checks every JSON file before a page is built
