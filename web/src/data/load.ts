// Reads ../data/site_cache once per build and checks every file against schema.ts.
import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import type { z } from "astro/zod";
import { day, sourcesFile, type Card, type Day, type SourcesFile } from "./schema.ts";

// Builds run from web/ (npm scripts set the working folder), so the pipeline output is one level up.
const cacheDir = resolve(process.cwd(), "../data/site_cache") + "/";

function parse<T>(file: string, schema: z.ZodType<T>): T {
  const raw: unknown = JSON.parse(readFileSync(cacheDir + file, "utf8"));
  const result = schema.safeParse(raw);
  if (!result.success) {
    const issues = result.error.issues.map((i) => `  ${i.path.map(String).join(".")}: ${i.message}`).join("\n");
    throw new Error(`data/site_cache/${file} does not match the schema:\n${issues}`);
  }
  return result.data;
}

let cachedDays: Day[] | undefined;
let cachedSources: SourcesFile | undefined;

/** Every day, newest first. latest.json is the newest day's file, so only days/ is read. */
export function getDays(): Day[] {
  cachedDays ??= readdirSync(cacheDir + "days")
    .filter((f) => /^\d{4}-\d{2}-\d{2}\.json$/.test(f))
    .sort()
    .reverse()
    .map((f) => parse(`days/${f}`, day));
  return cachedDays;
}

export function getToday(): Day {
  const days = getDays();
  const today = days[0];
  if (!today) throw new Error("data/site_cache/days has no day files: run `kfeed run` first");
  return today;
}

export function getSources(): SourcesFile {
  cachedSources ??= parse("sources.json", sourcesFile);
  return cachedSources;
}

export function topicName(slug: string): string {
  return getSources().topics[slug] ?? slug;
}

/** Every card ever shown, once each (first day it appeared wins), newest first. */
export function allCards(): Card[] {
  const seen = new Map<string, Card>();
  for (const d of getDays()) {
    for (const c of [...d.following, ...d.long_reads, ...d.books, ...d.papers, ...d.new]) {
      if (!seen.has(c.id)) seen.set(c.id, c);
    }
  }
  return [...seen.values()].sort((a, b) => b.published_at.localeCompare(a.published_at));
}
