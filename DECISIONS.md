# Decisions

Numbered and append-only. Each says what was decided, why, and what was rejected. If you reverse
one, add a new entry that says so.

## 1. Pipeline in Python, site in Astro, joined by JSON files (15 Dec 2026)

The pipeline writes `data/site_cache/*.json`; the static site reads only those, checked by Zod at
build. Either half can change without the other. Same shape as Pry (its decisions 1 and 3).
Rejected: one Python program rendering HTML (harder to keep a strict CSP and good templates).

## 2. No language model calls (15 Dec 2026)

The spec asks for near-zero cost and no LLM calls. Ranking is rules: recency, a 1–3 source weight,
at most 3 items per source per section. Papers are filtered by keywords.
Rejected for now: LLM topic tagging and ranking.

## 3. People you follow lead the page (15 Dec 2026)

Any new post in the last 7 days from a source with `follow: true` sits above everything else,
whatever its length or topic. The spec names eight people; all eight are in the registry.

## 4. Sites without a feed are watched (15 Dec 2026)

Neha Sharma's site has no feed but a sitemap: new `/posts/` URLs are new posts. SV Praveen's site has
no feed or blog page: new links on his home page are shown, minus social and asset links. Himansu
Didwania's `rss.xml` exists but is empty, so it is read as a feed and will show posts when they
appear. A watched site's first read records what is already there and shows nothing.

## 5. Only reader is Kurian: no indexing (15 Dec 2026)

Every page has `noindex, nofollow`, `robots.txt` disallows all, and `_headers` sends
`X-Robots-Tag`. No sitemap.xml.

## 6. No scripts, no outside files (15 Dec 2026)

The site has no JavaScript at all and uses system fonts, so nothing is fetched from another site and
the CSP can be `default-src 'none'; style-src 'self'; img-src 'self'`. Light and dark follow the
system setting. Astro telemetry is turned off in every npm script.

## 7. Opening lines are verbatim (15 Dec 2026)

A long read shows the writer's first sentence as written (a sentence under 60 characters takes the
next one too), at most 280 characters, cut at a word with … when longer. Papers show the first
sentence of the abstract. Pages of metered or paid sources are never fetched; their feed's own
text is used if it has any.

## 8. Same story, one headline (15 Dec 2026)

In What's new, two headlines sharing 60% or more of their words count as one story and only the
better-ranked one is shown. Headlines worded differently still both appear; real clustering waits.

## 9. Undated items on a first read are not news (15 Dec 2026)

RBI and SEBI feeds have no dates. On a source's first read, items without a date are recorded but
not shown, so a new source does not flood the page with its whole back catalogue.

## 10. State in the Actions cache, output in git (15 Dec 2026)

`data/feed.db` (what was seen, ETags, failure counts) is kept in the GitHub Actions cache; the day
files in `data/site_cache/` are committed, so the history of every day is in git. If the cache is
lost, the next run is a first read again: watched sites and undated feeds show nothing new once.
Rejected for now: Cloudflare R2 for state (Pry uses it; not needed at this size).

## 11. Node 22.23.4 or later (15 Dec 2026)

Astro 7.4.5 and later require it. `.nvmrc` pins 22.24.0, used by CI and by `nvm use`.

## 12. fast.ai, Rachel Thomas, Jeremy Howard and Hamel Husain are followed (15 Dec 2026)

The whole fast.ai blog is followed, as are rachel.fast.ai and Hamel Husain's blog. Jeremy Howard's
own site has an empty feed (`feed.xml`); it is followed so his posts show if he writes there, but
today his writing appears on fast.ai and Answer.AI. A post that appears on two followed sites with
the same headline is shown once.

## 13. Posts from people you follow stay until crossed off (16 Dec 2026)

Followed posts are kept for 60 days (was 7, decision 3), up to 100, and each has a **Done** button.
A crossed-off post is hidden; the section says how many and can show them again or undo. What is
crossed off is kept in the browser's `localStorage`, keyed by the post's URL, so it does not follow
you to another browser or device. The home page forgets crossed-off URLs once they leave the list.
This reverses part of decision 6: the site now ships one script of its own, `/done.js`, and the CSP
adds `script-src 'self'`. There is still no inline script and nothing from another site; the page
reads the same without it, only without the buttons.
Rejected for now: syncing across devices (needs a server and a login).

## 14. Crossed-off posts are kept on the server too (16 Dec 2026)

Takes up what decision 13 rejected, with as little as will do: one Cloudflare Pages Function,
`/api/done`, and one KV value holding `{url: time crossed off}`. No login and no key: the site
has one reader and is not indexed, and the worst a stranger can do is hide posts, which "Show them"
brings back; the list is capped at 2,000. Each Done or Undo sends that one change, so two devices
do not overwrite each other's list; on load the server's list replaces the browser's. The server
forgets entries after 90 days. If the server cannot be reached, the page works as in decision 13.
The CSP adds `connect-src 'self'`.

## 15. Books and publishing get their own section (17 Dec 2026)

Twelve sources on Indian books, under the topic `books-publishing` and a new speed, `books`. Kurian
is most interested in publishing in Indian languages, then in English books. Put in What's new, they
would have filled most of its 30 places (Indian Express alone posts about 44 a month), so they have
their own section after Long reads: last 7 days, up to 12, at most 2 per source, each with its
opening line when there is one. Ranking is by weight, so the Hindi literary sites (Jankipul,
Samalochan) and the trade press (Publishing Perspectives' India coverage, PrintWeek) come before
English reviews. PrintWeek and Scroll have no usable feed and are read as `page_links`.
Not added: Sadaneera, Jeyamohan (Tamil, about 20 posts a month), Pratham Books, Bound, Words Without
Borders. No working Malayalam books feed was found. The Book People, the closest fit, stopped in
August 2024.

## 16. Feeds that refuse GitHub's runners are read through the site (21 Dec 2026)

Four Substack feeds (Filter Coffee, Market Bites, The Indian Book Club, Svara) and Indian Express's
books feed answer 403 to the daily run on GitHub Actions but 200 to the same request from a home
connection, whatever the User-Agent: they block cloud IP ranges. Sources marked `"via": "relay"`
are fetched through `/api/relay`, a Pages Function on the site that fetches only the exact URLs in
its allowlist and passes conditional GET headers both ways. No key, as in 14: the worst a stranger
can do is make it fetch those five feeds. Only feeds are relayed: article pages of these sources
are still fetched directly, and Substack feeds carry the whole post anyway.
The first run after this change reads them before the deploy step publishes the function, so they
fail once more. Rejected: a self-hosted runner (the feed would depend on one machine being on);
pausing the sources.

## 17. Ten more Substack feeds go through the relay (21 Dec 2026)

The first run with the relay showed ten more Substack sources answering 403 to GitHub's runners:
Sneha (The Filtered Feed), GTM Files, Hamsikaa, Bojan Tunguz, Vinod Ganesan, Inverted Passion,
Shaadi Salary Stability, Daniel Pink, IIT Prof Musings and Chasing Curiosity. They are now read
through `/api/relay` like the five in 16. Watch for 429s: Svara answered one through the relay
after repeated test fetches, and fifteen Substack feeds now share Cloudflare's addresses.

## 18. Relayed feeds are fetched one at a time and retried on 429 (21 Dec 2026)

With fifteen Substack feeds going through the relay at once, Substack answered some with 429
(Shaadi Salary Stability, IIT Prof Musings, Svara), and one still got 429 when fetched alone.
`kfeed` now sends relayed requests one at a time, at least 2 seconds apart, and tries a 429 again
after 5 and then 15 seconds; a retry often leaves Cloudflare from another address. Any other error
is not retried. Worst case, every relayed feed refused every time, adds about 7 minutes to a run,
inside its 20-minute limit; the usual cost is about 30 seconds.
Not done: a cache or retry inside the relay itself, which would hold a Worker open for the waits.

## 19. Designers are followed by watching their portfolios (28 Dec 2026)

Eight designers, including the four listed for Sarvam AI on wallofportfolios.in, are followed. None
of their sites has a feed, so each is read as `page_links` (Kamini Choudhary's as a `sitemap` of
`/work/` pages): a new link counts as a new project. A project added without a link, or an edit to
an existing one, is not seen. The Sarvam list is the directory's on this day and is not re-read.
