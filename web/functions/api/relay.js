// Cloudflare Pages Function: fetches a feed for the pipeline, for sites that answer GitHub's runners
// with 403 but let Cloudflare's network through. See DECISIONS.md 16.
//
//   GET /api/relay?url=<feed url>   -> the feed's own status, body, ETag and Last-Modified
//
// Only the exact URLs in ALLOW are fetched, so this is not an open proxy. Keep ALLOW in step with
// the sources marked "via": "relay" in data/sources.json; tests/test_relay.py checks that it is.
// Conditional GET headers are passed on, so an unchanged feed costs a 304.

const ALLOW = new Set([
  "https://filtercoffee.substack.com/feed",
  "https://marketbites.substack.com/feed",
  "https://indianexpress.com/section/books-and-literature/feed/",
  "https://indianbookclub.substack.com/feed",
  "https://svara.substack.com/feed",
  "https://thefilteredfeed.substack.com/feed",
  "https://behindthefeature.substack.com/feed",
  "https://hamsikaa.substack.com/feed",
  "https://bojan.substack.com/feed",
  "https://vinodganesan.substack.com/feed",
  "https://invertedpassion.substack.com/feed",
  "https://shaadisalarystability.substack.com/feed",
  "https://danielpink.substack.com/feed",
  "https://jeevanjyoti4.substack.com/feed",
  "https://amandalmia.substack.com/feed",
]);

const MAX_BYTES = 8 * 1024 * 1024;
const USER_AGENT = "Mozilla/5.0 (compatible; kurianbenoy-feed/0.1; personal feed reader)";
const PASS_ON = ["if-none-match", "if-modified-since"];
const PASS_BACK = ["content-type", "etag", "last-modified"];

const json = (body, status) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "cache-control": "no-store" },
  });

export async function onRequest({ request }) {
  if (request.method !== "GET") return json({ error: "method not allowed" }, 405);
  const url = new URL(request.url).searchParams.get("url");
  // 400, not 403, so a refused relay request is not mistaken for the site refusing it
  if (!url || !ALLOW.has(url)) return json({ error: "url not allowed" }, 400);

  const headers = { "user-agent": USER_AGENT, accept: "*/*" };
  for (const h of PASS_ON) {
    const v = request.headers.get(h);
    if (v) headers[h] = v;
  }

  let upstream;
  try {
    upstream = await fetch(url, { headers, redirect: "follow" });
  } catch (e) {
    return json({ error: `fetch failed: ${e}` }, 502);
  }
  const body = upstream.status === 304 ? null : await upstream.arrayBuffer();
  if (body && body.byteLength > MAX_BYTES) return json({ error: "feed too large" }, 502);

  const out = new Headers({ "cache-control": "no-store", "x-relay-upstream-status": String(upstream.status) });
  for (const h of PASS_BACK) {
    const v = upstream.headers.get(h);
    if (v) out.set(h, v);
  }
  return new Response(body, { status: upstream.status, headers: out });
}
