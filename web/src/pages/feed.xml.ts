import type { APIRoute } from "astro";
import { getDays } from "../data/load.ts";
import { longDate } from "../data/format.ts";
import type { Card } from "../data/schema.ts";

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

function list(title: string, cards: Card[]): string {
  if (!cards.length) return "";
  const items = cards
    .map((c) => `<li><a href="${esc(c.url)}">${esc(c.title)}</a> (${esc(c.source_name)})${c.opening_line ? `<br/><em>${esc(c.opening_line)}</em>` : ""}</li>`)
    .join("");
  return `<h2>${esc(title)}</h2><ul>${items}</ul>`;
}

/** One entry per day: the day's selection as a list of links. */
export const GET: APIRoute = ({ site }) => {
  const base = (site ?? new URL("https://feed.kurianbenoy.org")).toString().replace(/\/$/, "");
  const days = getDays().slice(0, 30);
  const entries = days
    .map((d) => {
      const html =
        list("From people you follow", d.following) + list("Long reads", d.long_reads) + list("Books and publishing", d.books) + list("Papers", d.papers) + list("What's new", d.new);
      return `<entry><title>${esc(longDate(d.date))}</title><id>${base}/days/${d.date}/</id><link href="${base}/days/${d.date}/"/><updated>${d.generated_at}</updated><content type="html">${esc(html)}</content></entry>`;
    })
    .join("\n");
  const updated = days[0]?.generated_at ?? new Date(0).toISOString();
  const xml = `<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>kurianbenoy-feed</title><id>${base}/</id><link href="${base}/"/><link rel="self" href="${base}/feed.xml"/><updated>${updated}</updated><author><name>kurianbenoy-feed</name></author>
${entries}
</feed>
`;
  return new Response(xml, { headers: { "Content-Type": "application/atom+xml; charset=utf-8" } });
};
