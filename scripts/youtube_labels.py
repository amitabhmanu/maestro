"""YouTube views for many Hindi film canons from the same label channels, at a fraction of the quota.

Reading a label's uploads one canon at a time (`maestro-crawl --extractor youtube`) asks YouTube for
every page of the label again for each canon, and for one videos.list call per page that names the
maestro: for the 45 composer, lyricist and singer canons of Dec 2026 that came to about 14,700 quota
units, a day and a half of the key's quota. Most of those videos are the same videos (a Saregama
upload names its singer, composer and lyricist), so this script:

1. walks each uploads playlist page by page, taking a page from the stores that already fetched it
   (`--reuse-from`, the same pool `maestro-crawl --reuse-from` uses) or else from YouTube (one unit);
   pages it fetches are kept in `<data dir>/youtube-shared/pages/`;
2. picks, per canon and per page, the videos whose title or description names the maestro: exactly
   the ids the youtube extractor would ask videos.list about for that page;
3. asks videos.list (part=snippet,statistics, 50 ids a unit) once for the union of those ids over all
   the canons, keeping each answer in `<data dir>/youtube-shared/videos/`;
4. for each canon and page, imports YouTube's answers for that page's ids as the page
   `videos_url(ids)` (`import_page`, extractor youtube), so the extractor's own filters (songs only,
   sung or credited by the maestro, views > 0) and `record_mention` run as in a crawl, the page is
   kept in the canon's raw store and replays like any other. The body is the API's own items for
   those ids, in that order; only the batching differs from a crawl.

    uv run python scripts/youtube_labels.py --pack maestros/naushad --pack maestros/ravi ... \
        --playlist UU_A7K2dXFsTMAciGmnNxy-Q ... --reuse-from rafi [--dry-run] [--max-units N]

The key is read from YOUTUBE_API_KEY (.env) and sent only as the request's `key` parameter.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from maestro import config
from maestro.crawl.pool import page_pool
from maestro.crawl.runner import import_page
from maestro.extractors.youtube import playlist_url, videos_url
from maestro.pack import load_pack
from maestro.resolve import fold
from maestro.rawstore import RawStore
from maestro.store import Store

RPS = 2.0


class Api:
    def __init__(self, key: str, max_units: int, dry: bool):
        self.key, self.max_units, self.dry, self.units, self._last = key, max_units, dry, 0, 0.0

    def get(self, url: str) -> bytes:
        if self.dry:
            raise RuntimeError("dry run: would fetch " + url)
        if self.units >= self.max_units:
            raise SystemExit(f"stopped at --max-units {self.max_units}")
        wait = 1 / RPS - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        self.units += 1
        req = urllib.request.Request(url + "&key=" + self.key, headers={"User-Agent": "maestro (personal research)"})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                body = e.read()[:300]
                if e.code == 403 and b"quota" in body.lower():
                    raise SystemExit(f"YouTube quota exhausted after {self.units} units: {body!r}")
                if e.code >= 500 and attempt < 3:
                    time.sleep(5 * (attempt + 1))
                    continue
                raise
        raise RuntimeError("unreachable")


class Names:
    """`popularity.names_maestro` over text already folded and padded with spaces."""

    def __init__(self, ident: dict):
        self.mine = {fold(n) for n in [ident["name"], *ident.get("variants", [])]} - {""}
        self.others = {fold(n) for n in ident.get("not_names", [])} - {""} - self.mine
        self.order = sorted(self.mine | self.others, key=len, reverse=True)

    def named(self, folded: str) -> bool:
        if not any(f" {n} " in folded for n in self.mine):
            return False
        if not self.others:
            return True
        for name in self.order:
            folded = folded.replace(f" {name} ", " \x01 " if name in self.mine else " \x02 ")
        return "\x01" in folded


def shared_dir() -> Path:
    d = config.data_dir() / "youtube-shared"
    (d / "pages").mkdir(parents=True, exist_ok=True)
    (d / "videos").mkdir(parents=True, exist_ok=True)
    return d


def walk(playlist: str, pool, api: Api, pages_dir: Path, stats: dict) -> list[dict]:
    """Every page of an uploads playlist, from the pool, the shared folder or YouTube."""
    index_file = pages_dir / "index.json"
    index = json.loads(index_file.read_text()) if index_file.exists() else {}
    out, url = [], playlist_url(playlist)
    while url:
        body = pool(url) if pool else None
        if body is not None:
            stats["reused"] += 1
        elif url in index and (pages_dir / index[url]).exists():
            body = (pages_dir / index[url]).read_bytes()
            stats["shared"] += 1
        else:
            body = api.get(url)
            name = hashlib.sha256(body).hexdigest() + ".json"
            (pages_dir / name).write_bytes(body)
            index[url] = name
            index_file.write_text(json.dumps(index))
            stats["fetched"] += 1
        data = json.loads(body)
        if "error" in data:
            raise SystemExit(f"YouTube error on {url}: {data['error']}")
        out.append(data)
        tok = data.get("nextPageToken")
        url = playlist_url(playlist, tok) if tok else None
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pack", action="append", required=True)
    p.add_argument("--playlist", action="append", required=True, help="uploads playlist id (UU...)")
    p.add_argument("--reuse-from", action="append", default=[], metavar="SLUG")
    p.add_argument("--max-units", type=int, default=3000, help="stop before asking YouTube more than this")
    p.add_argument("--dry-run", action="store_true", help="count only: fetch nothing, import nothing")
    args = p.parse_args(argv)

    key = config.setting("YOUTUBE_API_KEY")
    if not key and not args.dry_run:
        p.error("YOUTUBE_API_KEY is not set (environment or .env)")
    api = Api(key or "", args.max_units, args.dry_run)
    sd = shared_dir()
    pool = page_pool(args.reuse_from, "youtube/v3/playlistItems") if args.reuse_from else None
    stats = {"reused": 0, "shared": 0, "fetched": 0}
    pages = []
    for pl in args.playlist:
        got = walk(pl, pool, api, sd / "pages", stats)
        print(f"{pl}: {len(got)} pages", file=sys.stderr, flush=True)
        pages.extend(got)

    packs = [load_pack(x) for x in args.pack]
    stores = {pk.slug: Store.connect(config.dsn_for(pk.slug, None), pk) for pk in packs}
    # Each upload's title and description, folded once (as `names_maestro` folds them).
    folded = [[(it.get("snippet", {}).get("resourceId", {}).get("videoId"),
                f" {fold(it.get('snippet', {}).get('title', '') + ' ' + it.get('snippet', {}).get('description', ''))} ")
               for it in data.get("items", [])] for data in pages]
    plan: dict[str, list[list[str]]] = {}
    union: set[str] = set()
    for slug, store in stores.items():
        names = Names(store.pack.data["identity"])
        groups = []
        for items in folded:
            ids = [vid for vid, text in items if vid and names.named(text)]
            if ids:
                groups.append(ids)
                union.update(ids)
        plan[slug] = groups
        print(f"{slug}: {len(groups)} pages name the maestro, {sum(map(len, groups))} videos", file=sys.stderr, flush=True)
    vdir = sd / "videos"
    have = {f.stem for f in vdir.glob("*.json")}
    todo = sorted(union - have)
    print(f"videos: {len(union)} distinct, {len(todo)} to ask for ({-(-len(todo) // 50)} units); pages {stats}",
          file=sys.stderr, flush=True)
    if args.dry_run:
        return 0
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        data = json.loads(api.get(videos_url(batch)))
        found = {it["id"]: it for it in data.get("items", [])}
        for vid in batch:  # a video YouTube no longer has is kept as an empty answer
            (vdir / f"{vid}.json").write_text(json.dumps(found.get(vid)), encoding="utf-8")
    for slug, store in stores.items():
        raw = RawStore.for_slug(slug)
        done = 0
        for ids in plan[slug]:
            items = [json.loads((vdir / f"{v}.json").read_text(encoding="utf-8")) for v in ids]
            body = {"kind": "youtube#videoListResponse", "items": [it for it in items if it]}
            with tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False) as tf:
                tf.write(json.dumps(body, ensure_ascii=False).encode("utf-8"))
            try:
                import_page(store, "youtube", videos_url(ids), Path(tf.name), raw.root)
            finally:
                os.unlink(tf.name)
            done += 1
        store.conn.commit() if not store.conn.autocommit else None
        n = store.conn.execute("SELECT count(*) AS n FROM claim WHERE source_id = 'youtube' AND field = 'mention' "
                               "AND status = 'active'").fetchone()
        print(f"{slug}: imported {done} pages; youtube mentions now {n['n'] if isinstance(n, dict) else n[0]}",
              file=sys.stderr, flush=True)
        store.close()
    print(json.dumps({"units": api.units, "pages": stats, "videos": len(union)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
