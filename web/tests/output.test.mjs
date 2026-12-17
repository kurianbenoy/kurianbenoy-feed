// Checks on the built site in dist/: the promises the About page makes.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

const dist = new URL("../dist/", import.meta.url).pathname;

function files(dir, out = []) {
  for (const f of readdirSync(dir)) {
    const p = join(dir, f);
    statSync(p).isDirectory() ? files(p, out) : out.push(p);
  }
  return out;
}
const all = files(dist);
const pages = all.filter((f) => f.endsWith(".html"));

test("every planned page is built", () => {
  for (const p of ["index.html", "days/index.html", "topics/index.html", "sources/index.html", "about/index.html", "404.html", "feed.xml"]) {
    assert.ok(all.includes(join(dist, p)), `missing ${p}`);
  }
});

test("only our own script, no inline styles, nothing loaded from another site", () => {
  for (const f of pages) {
    const html = readFileSync(f, "utf8");
    for (const s of html.match(/<script[^>]*>[\s\S]*?<\/script>/gi) || []) {
      assert.equal(s, '<script src="/done.js" defer></script>', `${f} has another script: ${s}`);
    }
    assert.doesNotMatch(html, /\sstyle=/i, `${f} has an inline style`);
    assert.doesNotMatch(html, /<style/i, `${f} has a <style> block`);
    assert.doesNotMatch(html, /<(link|img|iframe)[^>]+(href|src)="(https?:)?\/\//i, `${f} loads from another site`);
  }
});

test("pages are not indexed", () => {
  for (const f of pages) assert.match(readFileSync(f, "utf8"), /<meta name="robots" content="noindex, nofollow"/);
  assert.match(readFileSync(join(dist, "robots.txt"), "utf8"), /Disallow: \//);
});

test("strict CSP header is shipped", () => {
  const headers = readFileSync(join(dist, "_headers"), "utf8");
  assert.match(headers, /default-src 'none'/);
  assert.doesNotMatch(headers, /unsafe-inline|unsafe-eval/);
  assert.match(headers, /script-src 'self';/);
  assert.match(headers, /connect-src 'self';/);
});

test("the home page leads with the people you follow", () => {
  const html = readFileSync(join(dist, "index.html"), "utf8");
  const order = ["From people you follow", "What&#39;s new", "Long reads", "Books and publishing", "Papers"].map((h) => html.indexOf(h));
  assert.ok(order.every((i) => i > 0), `section missing: ${order}`);
  assert.deepEqual([...order].sort((a, b) => a - b), order);
});

test("every page says when the site was last updated", () => {
  for (const f of pages) {
    assert.match(readFileSync(f, "utf8"), /<p class="updated">[\s\S]*Updated <time datetime="[^"]+">[^<]+ IST<\/time>/, `${f} has no updated line`);
  }
});

test("home page stays small", () => {
  const size = statSync(join(dist, "index.html")).size;
  assert.ok(size < 100_000, `index.html is ${size} bytes`);
});

test("Atom feed is well formed enough", () => {
  const xml = readFileSync(join(dist, "feed.xml"), "utf8");
  assert.match(xml, /^<\?xml/);
  assert.match(xml, /<feed xmlns="http:\/\/www.w3.org\/2005\/Atom">/);
  assert.match(xml, /<entry>/);
});
