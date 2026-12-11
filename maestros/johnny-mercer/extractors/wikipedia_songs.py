"""Wikipedia's "List of songs with lyrics by Johnny Mercer": a partial list (about 50 songs) in one table
of year, song title, composer and notable recordings.

Seed: https://en.wikipedia.org/wiki/List_of_songs_with_lyrics_by_Johnny_Mercer (robots.txt allows /wiki/).
Each row becomes a unit (keyed by the song's article, else its title) with its year, a lyricist credit to
Mercer (the list is of his lyrics; he is also the composer where the composer cell names him) and the
other composers as `credit_unlinked` claims. The list names no films: the film register places them.
"""

from __future__ import annotations

import re

from maestro.wikitable import read_tables

SOURCE = "wikipedia"
NOTE = re.compile(r",?\s*(original|\(|english lyrics|lyrics by).*$", re.IGNORECASE)


def _composers(text: str) -> list[str]:
    text = NOTE.sub("", text).strip()
    return [n.strip() for n in re.split(r",|\band\b|&|/", text) if n.strip()]


def parse(page: str) -> list[dict]:
    out = []
    for t in read_tables(page):
        heads = [h.lower() for h in t.header_texts()]
        if "year" not in heads or not any(h.startswith("song") for h in heads):
            continue
        ys, ss = heads.index("year"), next(i for i, h in enumerate(heads) if h.startswith("song"))
        cs = next((i for i, h in enumerate(heads) if h.startswith("compos")), None)
        for row in t.body():
            if len(row) <= max(ys, ss):
                continue
            title = row[ss].text.strip('"“” ')
            if not title:
                continue
            m = re.match(r"\s*(\d{4})", row[ys].text)
            link = next((l for l in row[ss].links if l.startswith("/wiki/")), None)
            out.append({"title": title, "year": int(m.group(1)) if m else None,
                        "article": link.split("#")[0][len("/wiki/"):] if link else None,
                        "composers": _composers(row[cs].text) if cs is not None and cs < len(row) else []})
    return out


def extract(ctx) -> None:
    store, pack = ctx.store, ctx.store.pack
    maestro = store.maestro_entity()
    names = {pack.data["identity"]["name"].lower(), *(v.lower() for v in pack.data["identity"].get("variants", []))}

    def claim(eid, field, value=None, ref=None):
        store.upsert_claim(eid, field, value=value, ref_entity_id=ref, source_id=SOURCE,
                           extractor="wikipedia_songs", extractor_version="1", raw_page_id=ctx.raw_page_id)

    for s in parse(ctx.page.text):
        key = f"song:{s['article'] or s['title']}"
        uid = store.find_or_create_by_xref(pack.unit, SOURCE, key, s["title"])
        claim(uid, "title", s["title"])
        if s["year"]:
            claim(uid, "year", s["year"])
        claim(uid, "credit", {"role": "lyricist"}, ref=maestro)
        for c in s["composers"]:
            if c.lower() in names:
                claim(uid, "credit", {"role": "composer"}, ref=maestro)
            else:
                claim(uid, "credit_unlinked", {"role": "composer", "name": c})
        if s["article"]:
            claim(uid, "xref", f"https://en.wikipedia.org/wiki/{s['article']}")
