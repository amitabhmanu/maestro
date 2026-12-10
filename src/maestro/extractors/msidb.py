"""Malayalam Sangeetham Info (msidb.org, also malayalasangeetham.info): Malayalam films and albums
with their full song lists (music, lyricist, singers, raga), for any Malayalam film maestro.

robots.txt (checked 10 Dec 2026) welcomes AI crawlers on content pages (m.php film, a.php album,
s.php/as.php song, displayProfile.php) with a 10 s crawl delay, and bars every filtered list
(songs.php?singers=..., processSearch.php, list*.php, search.php). So a singer's songs cannot be read
from the site's own per-singer lists: the film and album pages are walked by id instead. Queue them
with `python -m maestro.extractors.msidb --pack maestros/<slug> --kind film --from 1 --to N`
(and `--kind album`), then `maestro-crawl` fetches them at the pack's rate.

Pages are read in English (en.msidb.org). A page whose songs never name the maestro (one of the pack's
identity variants among a song's singers, or whatever roles.in_scope holds) is left alone: nothing is
stored. On a page that does, every song is stored with its credits and raga, the film or album gets
`song_count` (the container check), and the maestro's songs get their tier: film songs Tier A, album songs the tier the source's `non_film_tier` names (default B).

The singer profile (displayProfile.php?category=singers&artist=<identity.ids.msidb>) gives counts only
("5,271 film songs in 2,458 films"); its links are filtered lists, so it is a checksum, not a seed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from html import unescape

from maestro.popularity import names_maestro

SOURCE = "msidb"
EXTRACTOR = "msidb"
BASE = "https://en.msidb.org/"
KINDS = {"film": "m.php", "album": "a.php"}

ROW = re.compile(r"<tr><td data-lbl=\"Song\">(.*?)</tr>", re.S)
CELL = re.compile(r'<td data-lbl="(\w+)">(.*?)</td>', re.S)


def page_url(kind: str, mid: int) -> str:
    return f"{BASE}{KINDS[kind]}?mid={mid}"


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _names(s: str) -> list[str]:
    t = _text(s)
    return [] if t in ("", "—", "-") else [n.strip() for n in t.split(",") if n.strip()]


def parse(page: str) -> dict:
    """Title, year, release date, kind and songs (key, title, composers, lyricists, singers, ragas)."""
    title = re.search(r"<title>(.*?)</title>", page, re.S)
    head = _text(title.group(1)) if title else ""
    m = re.match(r"(.*?)\s*/\s*.*?\((\d{4})\)\s*Malayalam (Movie|Album)", head) or \
        re.match(r"(.*?)\s*(?:/.*?)?\((\d{4})\)\s*Malayalam (Movie|Album)", head)
    flat = re.sub(r"\s*\|[\s|]*", "|", re.sub(r"<[^>]+>", "|", re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)))
    release = re.search(r"\|Date of Release\|([^|]+)\|", flat)
    songs = []
    for row in ROW.findall(page):
        link = re.search(r'href="(a?s)\.php\?(\d+)"[^>]*>([^<]+)</a>', row)
        if not link:
            continue
        cells = {k: v for k, v in CELL.findall('<td data-lbl="Song">' + row)}
        songs.append({"key": f"{link.group(1)}:{link.group(2)}", "title": _text(link.group(3)),
                      "composers": _names(cells.get("Musician", "")), "lyricists": _names(cells.get("Lyricist", "")),
                      "singers": _names(cells.get("Singers", "")), "ragas": _names(cells.get("Raga", ""))})
    return {"title": _text(m.group(1)) if m else head or None, "year": int(m.group(2)) if m else None,
            "kind": ("album" if m.group(3) == "Album" else "film") if m else None,
            "release": release.group(1).strip() if release else None,
            "songs": songs}


def extract(ctx) -> None:
    store, raw = ctx.store, ctx.raw_page_id
    data = parse(ctx.page.text)
    roles = set(store.pack.data["roles"]["in_scope"])
    role_of = {"singer": "singers", "composer": "composers", "lyricist": "lyricists"}
    if not any(names_maestro(store, n) for s in data["songs"] for r, k in role_of.items() if r in roles for n in s[k]):
        return

    maestro = store.maestro_entity()
    source = next((x for x in store.pack.data.get("sources", []) if x["id"] == SOURCE), {})

    def claim(eid, field, value=None, ref=None):
        store.upsert_claim(eid, field, value=value, ref_entity_id=ref, source_id=SOURCE,
                           extractor=EXTRACTOR, extractor_version="1", raw_page_id=raw)

    def person(name: str) -> int:
        if names_maestro(store, name):
            claim(maestro, "xref", f"name:{name}")
            return maestro
        pid = store.find_or_create_by_xref("person", SOURCE, f"name:{name}", name)
        claim(pid, "name", name)
        return pid

    mid = re.search(r"mid=(\d+)", ctx.page.url)
    kind = data["kind"] or ("album" if "a.php" in ctx.page.url else "film")
    cid = store.find_or_create_by_xref("container", SOURCE, f"{kind}:{mid.group(1) if mid else ctx.page.url}",
                                       data["title"] or ctx.page.url)
    claim(cid, "title", data["title"])
    claim(cid, "language", "Malayalam")
    if kind == "album":
        claim(cid, "container_kind", "album")
    if data["year"]:
        claim(cid, "year", data["year"])
    if data["release"]:
        claim(cid, "release_date", data["release"])
    claim(cid, "song_count", len(data["songs"]))
    for s in data["songs"]:
        sid = store.find_or_create_by_xref("song", SOURCE, s["key"], s["title"])
        claim(sid, "title", s["title"])
        claim(sid, "part_of", {}, ref=cid)
        mine = False
        for role, key in role_of.items():
            for name in s[key]:
                pid = person(name)
                claim(sid, "credit", {"role": role}, ref=pid)
                mine = mine or (pid == maestro and role in roles)
        for r in s["ragas"]:
            claim(sid, "raga", r)
        if mine:
            tier = source.get("non_film_tier", "B") if kind == "album" else "A"
            store.upsert_claim(sid, "tier", value=tier, source_id="claude", kind="decided", extractor=EXTRACTOR)


def plan(store, kind: str, first: int, last: int, priority: int = 0) -> dict:
    """Queue the film or album pages first..last (ids are dense, starting at 1)."""
    queued = 0
    for mid in range(first, last + 1):
        store.enqueue_crawl(page_url(kind, mid), EXTRACTOR, "spine", priority=priority)
        queued += 1
    store.conn.commit()
    return {"kind": kind, "from": first, "to": last, "queued": queued}


def main(argv: list[str] | None = None) -> int:
    from maestro import config
    from maestro.pack import load_pack
    from maestro.store import Store

    p = argparse.ArgumentParser(description="Queue Malayalam Sangeetham Info film or album pages by id.")
    p.add_argument("--pack", required=True)
    p.add_argument("--dsn")
    p.add_argument("--kind", choices=sorted(KINDS), required=True)
    p.add_argument("--from", dest="first", type=int, default=1)
    p.add_argument("--to", dest="last", type=int, required=True)
    p.add_argument("--priority", type=int, default=0)
    args = p.parse_args(argv)
    pack = load_pack(args.pack)
    dsn = config.dsn_for(pack.slug, args.dsn)
    if not dsn:
        p.error(f"--dsn (or {config.dsn_env_name(pack.slug)}) is required")
    store = Store.connect(dsn, pack)
    store.migrate()
    store.sync_sources()
    print(json.dumps(plan(store, args.kind, args.first, args.last, args.priority), indent=2))
    store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
