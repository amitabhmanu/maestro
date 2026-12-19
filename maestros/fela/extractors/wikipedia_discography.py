"""English Wikipedia's "Fela Kuti discography": his original albums and the songs on them.

Seed: https://en.wikipedia.org/wiki/Fela_Kuti_discography (robots.txt allows /wiki/ pages).

The table gives year, album title, notes and label. A Fela LP usually holds one or two long songs:
the notes say "b/w "Other song"" (the title song backed with another) or list the tracks in quotes
("Lady" / "Shakara (Oloje)"); with no quoted titles the title is the album's one song. Only the notes
before the first ";" are read (later clauses describe reissues, "with Ginger Baker" is dropped). Each
album up to `identity.reissues_after` becomes a container (kind album, keyed by year and title) and
each song a unit `part_of` it, kind `album_track`, Tier A. Later rows (CD reissues, anthologies,
archival sets) add nothing here: the songs they hold are already on the original albums, and the
unreleased ones come from MusicBrainz as Tier B. Part numbers ("Part 1&2") are left off titles.
"""

from __future__ import annotations

import re

from maestro.wikitable import read_tables

SOURCE = "wikipedia"
VERSION = "1"
QUOTED = re.compile(r'"([^"]+)"')
PARTS = re.compile(r"\s*\(?\s*parts?\s*\d+\s*(?:&|and)\s*\d+\s*\)?\s*$", re.I)


def _quoted(part: str) -> str:
    """The quoted title in one " / "-separated part of a note, prose around it dropped."""
    part = part.strip()
    m = re.search(r'"([^"]+)"', part)
    if m:
        return m.group(1)
    if part.startswith('"'):
        return part[1:]
    before, _, after = part.partition('"')
    return after if len(before.split()) > 4 else before  # 'tracks "Ariwo' / 'Ju Ju" only'


def _title(t: str) -> str:
    return PARTS.sub("", t.strip().strip('"').strip()).strip()


def parse(page_html: str) -> list[dict]:
    out = []
    for t in read_tables(page_html):
        heads = [h.strip().lower() for h in t.header_texts()]
        if heads[:2] != ["year", "title"]:
            continue
        for row in t.body():
            if len(row) < 2 or not re.match(r"\d{4}$", row[0].text.strip()):
                continue
            title = row[1].text.strip().strip('"')
            notes = row[2].text.strip() if len(row) > 2 else ""
            clauses = [c.strip() for c in notes.split(";")]
            main = clauses[1] if clauses[0].lower().startswith("with ") and len(clauses) > 1 else clauses[0]
            main = re.sub(r"^(double lp|\d{4} cd includes)\s*:\s*", "", main, flags=re.I)
            if main.lower().startswith("with "):  # "with Roy Ayers" left in a one-clause note
                main = main.split(";")[0]
            parts = re.split(r'\s+/\s+|\s*\bb/w\b\s*', main)
            songs = [_title(_quoted(p)) for p in parts if '"' in p]
            if re.match(r"the \d{4} .* adds", main, re.I):  # a note on a later reissue only
                songs = []
            if main.lower().startswith("b/w") or not songs:
                songs = [_title(title)] + songs
            seen, uniq = set(), []
            for s in songs:
                if s and s.lower() not in seen:
                    seen.add(s.lower())
                    uniq.append(s)
            out.append({"year": int(row[0].text.strip()), "album": title, "songs": uniq,
                        "label": row[3].text.strip() if len(row) > 3 else None})
    return out


def extract(ctx) -> None:
    store = ctx.store
    pack = store.pack

    def claim(eid, field, value=None, ref=None):
        store.upsert_claim(eid, field, value=value, ref_entity_id=ref, source_id=SOURCE,
                           extractor="wikipedia_discography", extractor_version=VERSION, raw_page_id=ctx.raw_page_id)

    maestro = store.maestro_entity()
    role = pack.data["roles"]["primary"]
    last_new = pack.data["identity"].get("reissues_after") or 9999
    for a in parse(ctx.page.text):
        if a["year"] > last_new:
            continue
        key = f"album:{a['year']}|{a['album']}"
        cid = store.find_or_create_by_xref("container", SOURCE, key, a["album"])
        claim(cid, "title", a["album"])
        claim(cid, "kind", "album")
        claim(cid, "year", a["year"])
        if a["label"]:
            claim(cid, "label", a["label"])
        for n, s in enumerate(a["songs"], 1):
            uid = store.find_or_create_by_xref(pack.unit, SOURCE, f"{key}#{n}", s)
            claim(uid, "title", s)
            claim(uid, "credit", {"role": role}, ref=maestro)
            claim(uid, "part_of", {"position": n}, ref=cid)
            claim(uid, "year", a["year"])
            claim(uid, "work_kind", "album_track")
            store.upsert_claim(uid, "tier", value="A", source_id="claude", kind="decided",
                               extractor="wikipedia_discography")
