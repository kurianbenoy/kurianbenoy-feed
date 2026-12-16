// Cloudflare Pages Function: what has been crossed off, kept on the server so it follows you to
// every browser. One KV value, "done", holds {url: ISO time crossed off}. Entries older than
// 90 days are dropped (followed posts leave the page after 60). See DECISIONS.md 14.
//
//   GET  /api/done                        -> {urls: [...]}
//   POST /api/done  {url, done: boolean}  -> {urls: [...]}
//
// No key: the site has one reader and is not indexed, and the worst a stranger can do is hide a
// post, which "Show them" brings back. The list is capped at 2,000. Needs the KV binding DONE;
// without it the API answers 503 and /done.js keeps to this browser's localStorage.

const KEEP_MS = 90 * 24 * 3600 * 1000;
const MAX = 2000;
const json = (body, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "cache-control": "no-store" },
  });

async function load(kv) {
  const all = (await kv.get("done", "json")) || {};
  const cutoff = Date.now() - KEEP_MS;
  for (const [u, t] of Object.entries(all)) if (Date.parse(t) < cutoff) delete all[u];
  return all;
}

export async function onRequest({ request, env }) {
  if (!env.DONE) return json({ error: "not configured" }, 503);

  if (request.method === "GET") return json({ urls: Object.keys(await load(env.DONE)) });

  if (request.method === "POST") {
    let body;
    try {
      body = await request.json();
    } catch {
      return json({ error: "bad json" }, 400);
    }
    const { url, done } = body || {};
    if (typeof url !== "string" || url.length > 2048 || !/^https?:\/\//.test(url) || typeof done !== "boolean") {
      return json({ error: "want {url, done}" }, 400);
    }
    const all = await load(env.DONE);
    if (done && !(url in all) && Object.keys(all).length >= MAX) return json({ error: "list full" }, 507);
    if (done) all[url] = new Date().toISOString();
    else delete all[url];
    await env.DONE.put("done", JSON.stringify(all));
    return json({ urls: Object.keys(all) });
  }

  return json({ error: "method not allowed" }, 405);
}
