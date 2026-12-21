"""Pages other canon stores already fetched, so a new canon does not ask the site for them again.

A composer's or lyricist's films are mostly films the singers' canons have crawled: the page is the
same page, whoever it was fetched for. `page_pool` indexes those stores' raw pages by URL (newest
first) and hands back the body when it is still on disk and matches its recorded hash. The new store
records the page as its own, so it stays replayable and backed up on its own.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable, Iterable

import psycopg

from maestro import config
from maestro.rawstore import RawStore


def index_pages(slugs: Iterable[str], match: str) -> dict[str, list[tuple[str, str, RawStore]]]:
    """URL -> [(sha256, recorded path, raw store)], newest fetch first, over the given maestros' stores."""
    found: dict[str, list] = {}
    for slug in slugs:
        dsn = config.dsn_for(slug, None)
        if not dsn:
            raise SystemExit(f"--reuse-from {slug}: no store ({config.dsn_env_name(slug)} is not set)")
        raw = RawStore.for_slug(slug)
        with psycopg.connect(dsn, autocommit=True, options="-c default_transaction_read_only=on") as conn:
            for url, sha, path, at in conn.execute(
                    "SELECT url, sha256, path, fetched_at FROM raw_page "
                    "WHERE http_status = 200 AND strpos(url, %s) > 0", (match,)):
                found.setdefault(url, []).append((at, sha, path, raw))
    return {u: [(s, p, r) for _, s, p, r in sorted(v, key=lambda x: x[0], reverse=True)] for u, v in found.items()}


def page_pool(slugs: Iterable[str], match: str, *, base: Path | None = None) -> Callable[[str], bytes | None]:
    pages = index_pages(slugs, match)

    def get(url: str) -> bytes | None:
        for sha, recorded, raw in pages.get(url, []):
            path = raw.locate(sha, recorded, base or Path.cwd())
            if path is None:
                continue
            body = path.read_bytes()
            if hashlib.sha256(body).hexdigest() == sha:
                return body
        return None

    return get
