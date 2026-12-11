"""Wikipedia's "Academy Award for Best Original Song": every nominated song with its film, year and writers.

Seed: https://en.wikipedia.org/wiki/Academy_Award_for_Best_Original_Song (robots.txt allows /wiki/).
Its tables (one per decade: Year, Film, Song, Nominees; winners in bold) name the film each song was
written for. A row whose nominees name the maestro becomes a unit in that film (kind `film_song`, a
container keyed by the film's article, with the ceremony year; the pack's `canon_model.kind_tiers`
tiers it), with the maestro's credit in the role the row gives ("music", "lyrics", or both), the other
nominees as `credit_unlinked` claims, and an `oscar` mention (a win is stronger than a nomination).
The pack declares the source as `oscars` (the Academy's own record, its own lineage).
"""

from __future__ import annotations

import re
from urllib.parse import unquote

from maestro.popularity import names_maestro, record_mention
from maestro.wikitable import read_tables

SOURCE = "oscars"
WIKI = "https://en.wikipedia.org/wiki/"
ROLE = {"music": "composer", "lyrics": "lyricist", "music & lyrics": "songwriter", "music and lyrics": "songwriter",
        "words & music": "songwriter", "words and music": "songwriter"}


def _nominees(text: str) -> list[dict]:
    """ "Harry Warren (music); Johnny Mercer (lyrics)" -> people with roles."""
    out = []
    for part in text.split(";"):
        m = re.match(r"\s*(.+?)\s*\(([^)]*)\)\s*$", part)
        names, role = (m.group(1), ROLE.get(m.group(2).strip().lower(), "songwriter")) if m else (part, "songwriter")
        for n in re.split(r",|\band\b|&", names):
            if n.strip():
                out.append({"name": n.strip(), "role": role})
    return out


def parse(page: str) -> list[dict]:
    rows = []
    for t in read_tables(page):
        heads = [h.lower() for h in t.header_texts()]
        if not {"year", "film", "song"} <= set(heads):
            continue
        cols = {k: heads.index(k) for k in ("year", "film", "song")}
        who = next((i for i, h in enumerate(heads) if h.startswith(("nominee", "composer", "songwriter"))), None)
        for r in t.body():
            if len(r) <= max(cols.values()):
                continue
            y = re.match(r"\s*(\d{4})", r[cols["year"]].text)
            film_link = next((link for link in r[cols["film"]].links if link.startswith(WIKI)), None)
            rows.append({
                "year": int(y.group(1)) if y else None,
                "film": r[cols["film"]].text.strip(),
                "film_article": unquote(film_link[len(WIKI):]) if film_link else None,
                "song": r[cols["song"]].text.strip().strip('"“”'),
                "nominees": _nominees(r[who].text) if who is not None and who < len(r) else [],
                "won": r[cols["song"]].bold,
            })
    return [x for x in rows if x["song"] and x["film"]]


def extract(ctx) -> None:
    store, pack = ctx.store, ctx.store.pack
    in_scope = set(pack.data["roles"]["in_scope"])
    maestro = store.maestro_entity()

    def claim(eid, field, value=None, ref=None):
        store.upsert_claim(eid, field, value=value, ref_entity_id=ref, source_id=SOURCE,
                           extractor="oscar_songs", extractor_version="1", raw_page_id=ctx.raw_page_id)

    for row in parse(ctx.page.text):
        mine = [n for n in row["nominees"] if names_maestro(store, n["name"])]
        roles = {r for n in mine for r in (("composer", "lyricist") if n["role"] == "songwriter" else (n["role"],))}
        if not roles & in_scope:
            continue
        key = row["film_article"] or f"{row['film']}|{row['year']}"
        cid = store.find_or_create_by_xref("container", SOURCE, f"film:{key}", row["film"])
        claim(cid, "title", row["film"])
        claim(cid, "container_kind", "film")
        if row["year"]:
            claim(cid, "year", row["year"])
        if row["film_article"]:
            claim(cid, "wikipedia", WIKI + row["film_article"])
        uid = store.find_or_create_by_xref(pack.unit, SOURCE, f"oscar:{key}#{row['song']}", row["song"])
        claim(uid, "title", row["song"])
        claim(uid, "part_of", {}, ref=cid)
        claim(uid, "work_kind", "film_song")
        for role in sorted(roles & in_scope):
            claim(uid, "credit", {"role": role}, ref=maestro)
        for n in row["nominees"]:
            if n not in mine:
                claim(uid, "credit_unlinked", {"role": n["role"], "name": n["name"]})
        record_mention(ctx, SOURCE, "oscar", row["song"], strength=2 if row["won"] else 1, year=row["year"],
                       container=row["film"], note="won the Academy Award for Best Original Song" if row["won"]
                       else "nominated for the Academy Award for Best Original Song", extractor="oscar_songs",
                       award="won" if row["won"] else "nominated")
