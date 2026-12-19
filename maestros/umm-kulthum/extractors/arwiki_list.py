"""Arabic Wikipedia's list of Umm Kulthum's works (قائمة أعمال أم كلثوم), the canon's register.

Seed: https://ar.wikipedia.org/wiki/قائمة_أعمال_أم_كلثوم (robots.txt allows /wiki/ pages).

The list follows Victor Sahhab's book "al-Sab'a al-kibar" and counts about 318 songs and one
operetta. It has one table per decade (year, song, lyricist, composer, maqam, form, theme) and a
films table (year, film, song, lyricist, composer, maqam, form). Every row becomes one song with its
year and the maestro's singer credit; lyricist and composer are unlinked credits, the maqam, form
and theme their own claims. Film songs go into their film (a container keyed by its name and year)
and take Tier A; the radio serial Rabi'a al-'Adawiya (1957) shares the films table but is not a
film, so its songs stay Tier B with the serial as a note. Songs whose name the list strikes through
are lost recordings: Tier C. A title is the song's opening words, which `legal.lyric_fields` keeps to
the first line.
"""

from __future__ import annotations

import re

from maestro.wikitable import read_tables

SOURCE = "arwiki_list"
VERSION = "1"
LOST = "\u27e6lost\u27e7"  # marker put in front of struck-through text before the tables are read
DECADE_COLS = {"السنة": "year", "التاريخ": "year", "اسم الأغنية": "title", "كلمات": "lyricist",
               "لحن": "composer", "المقام": "maqam", "القالب": "form", "النوع": "theme",
               "اسم الفيلم": "film"}
NOT_FILMS = ("رابعة العدوية",)  # a radio serial, listed with the films


def _clean_title(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace(LOST, "")).strip(" -")


def parse(page_html: str) -> list[dict]:
    """One dict per song row: year, title, lyricist, composer, maqam, form, theme, film, lost."""
    out = []
    for t in read_tables(re.sub(r"<s(\s[^>]*)?>", lambda m: m.group(0) + LOST, page_html), cls=None):
        heads = t.header_texts()
        cols = {DECADE_COLS[h.strip()]: i for i, h in enumerate(heads) if h.strip() in DECADE_COLS}
        if "title" not in cols or "year" not in cols:
            continue
        for row in t.body():
            cell = {k: (row[i].text.strip() if i < len(row) else "") for k, i in cols.items()}
            m = re.match(r"(\d{4})", cell["year"])
            title = _clean_title(cell["title"])
            if not m or not title:
                continue
            film = _clean_title(cell.get("film", "")) or None
            out.append({"year": int(m.group(1)), "title": title,
                        "lyricist": cell.get("lyricist") or None, "composer": cell.get("composer") or None,
                        "maqam": cell.get("maqam") or None, "form": cell.get("form") or None,
                        "theme": cell.get("theme") or None, "film": film,
                        "is_film": bool(film) and not film.startswith(NOT_FILMS),
                        "lost": LOST in cell["title"], "section": t.heading})
    return out


def extract(ctx) -> None:
    store = ctx.store
    pack = store.pack

    def claim(eid, field, value=None, ref=None):
        store.upsert_claim(eid, field, value=value, ref_entity_id=ref, source_id=SOURCE,
                           extractor="arwiki_list", extractor_version=VERSION, raw_page_id=ctx.raw_page_id)

    maestro = store.maestro_entity()
    role = pack.data["roles"]["primary"]
    films: dict[tuple[str, int], int] = {}
    seen: dict[tuple, int] = {}
    for s in parse(ctx.page.text):
        base = (s["film"] or "", s["year"], s["title"])
        seen[base] = seen.get(base, 0) + 1
        key = "|".join(map(str, base)) + (f"#{seen[base]}" if seen[base] > 1 else "")
        uid = store.find_or_create_by_xref(pack.unit, SOURCE, key, s["title"])
        claim(uid, "title", s["title"])
        claim(uid, "year", s["year"])
        claim(uid, "credit", {"role": role}, ref=maestro)
        for r in ("lyricist", "composer"):
            if s[r]:
                claim(uid, "credit_unlinked", {"role": r, "name": s[r]})
        for f in ("maqam", "form", "theme"):
            if s[f]:
                claim(uid, f, s[f])
        if s["is_film"]:
            fk = (s["film"], s["year"])
            if fk not in films:
                fid = store.find_or_create_by_xref("container", SOURCE, f"film:{s['film']}|{s['year']}", s["film"])
                claim(fid, "title", s["film"])
                claim(fid, "year", s["year"])
                claim(fid, "kind", "film")
                films[fk] = fid
            claim(uid, "part_of", {}, ref=films[fk])
            claim(uid, "work_kind", "film_song")
        elif s["film"]:
            claim(uid, "note", f"Sung in the radio serial {s['film']}")
        tier = "C" if s["lost"] else ("A" if s["is_film"] else "B")
        store.upsert_claim(uid, "tier", value=tier, source_id="claude", kind="decided", extractor="arwiki_list")
