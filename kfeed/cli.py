"""Command line: `kfeed <command>`. Run `kfeed run` for the whole pipeline."""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import sys
from pathlib import Path

from . import compose as compose_mod
from . import ingest as ingest_mod
from . import net
from .registry import RegistryError, load, validate
from .store import Store

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY = ROOT / "data" / "sources.json"
DEFAULT_DB = ROOT / "data" / "feed.db"
DEFAULT_OUT = ROOT / "data" / "site_cache"


def _registry(args):
    try:
        return load(args.registry)
    except RegistryError as e:
        sys.exit(f"data/sources.json has problems:\n{e}")


def cmd_validate(args) -> int:
    import json

    problems = validate(json.loads(Path(args.registry).read_text(encoding="utf-8")))
    for p in problems:
        print(p)
    if not problems:
        print("sources.json is valid")
    return 1 if problems else 0


def cmd_check(args) -> int:
    import feedparser

    reg = _registry(args)

    def probe(s):
        try:
            r = net.fetch(s.feed_url, via=s.via)
            if s.kind == "feed":
                n = len(feedparser.parse(r.body).entries)
            elif s.kind == "sitemap":
                n = sum(1 for u in ingest_mod.sitemap_urls(r.body) if ingest_mod._keep(s, u))
            else:
                n = sum(1 for u, _ in ingest_mod.page_links(r.body, s.feed_url) if ingest_mod._keep(s, u))
            return f"{'ok' if n else 'empty':5s} {n:4d}  {s.id}"
        except Exception as e:
            return f"fail     -  {s.id}: {type(e).__name__}: {e}"

    with cf.ThreadPoolExecutor(6) as pool:
        lines = list(pool.map(probe, reg.active()))
    print("\n".join(lines))
    return 0


def cmd_ingest(args) -> int:
    reg, store = _registry(args), Store(args.db)
    r = ingest_mod.ingest(reg, store, set(args.only) if args.only else None)
    print(f"ingest: {r.ok} read, {r.unchanged} unchanged, {r.failed} failed, {r.new_items} new items")
    store.close()
    return 0


def cmd_enrich(args) -> int:
    reg, store = _registry(args), Store(args.db)
    n = ingest_mod.enrich(reg, store, limit=args.limit)
    print(f"enrich: measured {n} posts")
    store.close()
    return 0


def cmd_compose(args) -> int:
    reg, store = _registry(args), Store(args.db)
    e = compose_mod.compose(reg, store, args.out)
    print(
        f"compose {e['date']}: {len(e['following'])} following, {len(e['new'])} new, "
        f"{len(e['long_reads'])} long reads, {len(e['books'])} books, {len(e['papers'])} papers"
    )
    store.close()
    return 0


def cmd_run(args) -> int:
    for step in (cmd_ingest, cmd_enrich, cmd_compose):
        step(args)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="kfeed", description="kurianbenoy-feed pipeline")
    ap.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    sub = ap.add_subparsers(dest="cmd", required=True)
    src = sub.add_parser("sources", help="check the source registry")
    srcsub = src.add_subparsers(dest="sub", required=True)
    srcsub.add_parser("validate", help="check sources.json without the network").set_defaults(fn=cmd_validate)
    srcsub.add_parser("check", help="fetch every active source and count its items").set_defaults(fn=cmd_check)
    p = sub.add_parser("ingest", help="fetch sources and store new items")
    p.add_argument("--only", nargs="*", help="source ids to fetch")
    p.set_defaults(fn=cmd_ingest)
    p = sub.add_parser("enrich", help="measure new posts and read their opening lines")
    p.add_argument("--limit", type=int, default=80)
    p.set_defaults(fn=cmd_enrich)
    sub.add_parser("compose", help="write the day's JSON").set_defaults(fn=cmd_compose)
    p = sub.add_parser("run", help="ingest, enrich and compose")
    p.add_argument("--only", nargs="*", help="source ids to fetch")
    p.add_argument("--limit", type=int, default=80)
    p.set_defaults(fn=cmd_run)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
