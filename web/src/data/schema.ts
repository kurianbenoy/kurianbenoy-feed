// The shape of the pipeline's output in ../data/site_cache, checked once where it enters the site.
// If a file changes shape, the build stops with the path of the field that broke.
import { z } from "astro/zod";

/** Links we render must be plain web links; anything else (javascript:, data:) stops the build. */
const webUrl = z
  .string()
  .refine((value) => URL.canParse(value) && ["http:", "https:"].includes(new URL(value).protocol), {
    message: "expected an http(s) URL",
  });

const isoDateTime = z.string().refine((value) => !Number.isNaN(Date.parse(value)), {
  message: "expected an ISO date",
});

export const card = z.object({
  id: z.string().min(1),
  url: webUrl,
  title: z.string().min(1),
  source_id: z.string().min(1),
  source_name: z.string().min(1),
  author: z.string().nullable(),
  published_at: isoDateTime,
  topics: z.array(z.string()),
  opening_line: z.string().max(400).optional(),
  read_minutes: z.number().int().positive().optional(),
  paywall: z.enum(["metered", "paid"]).optional(),
  preprint: z.literal(true).optional(),
});
export type Card = z.infer<typeof card>;

export const day = z.object({
  schema_version: z.literal(1),
  date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  generated_at: isoDateTime,
  following: z.array(card),
  new: z.array(card),
  long_reads: z.array(card),
  /** Added 17 Dec 2026; earlier days have none. */
  books: z.array(card).default([]),
  papers: z.array(card),
  source_count: z.number().int(),
  failing_sources: z.array(z.string()),
});
export type Day = z.infer<typeof day>;

export const sourceInfo = z.object({
  id: z.string(),
  name: z.string(),
  site_url: webUrl,
  kind: z.enum(["feed", "sitemap", "page_links"]),
  speed: z.enum(["fast", "slow", "papers", "books"]),
  topics: z.array(z.string()),
  follow: z.boolean(),
  paywall: z.enum(["open", "metered", "paid"]),
  status: z.enum(["active", "paused"]),
  last_ok_at: isoDateTime.nullable(),
  failing: z.boolean(),
  last_error: z.string().nullable(),
});
export type SourceInfo = z.infer<typeof sourceInfo>;

export const sourcesFile = z.object({
  schema_version: z.literal(1),
  generated_at: isoDateTime,
  topics: z.record(z.string(), z.string()),
  sources: z.array(sourceInfo),
});
export type SourcesFile = z.infer<typeof sourcesFile>;
