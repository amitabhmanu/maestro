"""Japanese Wikipedia's singles table for Hibari Misora (美空ひばり, section ディスコグラフィー > シングル).

Seed: https://ja.wikipedia.org/wiki/美空ひばり (robots.txt allows /wiki/ pages).

Columns: number, release date (1949年8月10日), title ("A side/B side", sides split on a slash), catalogue
number (A570, SAS-4...), note. Each single becomes a container (kind single, keyed by its number) and
each of her sides a song, `part_of` it with its side, year, catalogue number and kind `single_side`
(Tier A by the pack's `kind_tiers`). A side the note gives to another artist ("A面は霧島昇『...』") is
not in the title column, so it is never hers. Reissues (再発売) add nothing: the song was already
issued, and so is any single after `identity.reissues_after` (1990) that is not of
unpublished tapes (the 2003 Best & Best singles). A posthumous single of unpublished tapes (未発表) is Tier C, and the 2019 AI-voiced single
(人工知能) is left out (WG4 default). Titles are the songs' names, kept under `legal.lyric_fields`.
"""

from __future__ import annotations

import re

from maestro.wikitable import read_tables

SOURCE = "jawiki"
VERSION = "1"
SIDES = re.compile(r"\s*[/／]\s*")
DATE = re.compile(r"(\d{4})年(?:(\d{1,2})月)?(?:(\d{1,2})日)?")


def parse(page_html: str) -> list[dict]:
    """One dict per single: number, date, year, sides, catalogue, note, reissue, unpublished, ai."""
    out = []
    for t in read_tables(page_html, cls=None):
        if "シングル" not in t.headings:
            continue
        heads = [h.strip() for h in t.header_texts()]
        if "タイトル" not in heads or "発売日" not in heads:
            continue
        col = {h: i for i, h in enumerate(heads)}
        for row in t.body():
            cell = lambda h: row[col[h]].text.strip() if h in col and col[h] < len(row) else ""  # noqa: E731
            m = DATE.search(cell("発売日"))
            title = cell("タイトル")
            if not m or not title:
                continue
            note = cell("備考")
            num = row[0].text.strip() if row else ""
            date = "-".join(p.zfill(2) for p in m.groups() if p)
            out.append({"number": num, "date": date, "year": int(m.group(1)),
                        "sides": [s for s in SIDES.split(title) if s],
                        "catalogue": cell("型番") or None, "note": note or None,
                        "reissue": "再発売" in note or "再発" in note,
                        "unpublished": "未発表" in note, "ai": "人工知能" in note})
    return out


def extract(ctx) -> None:
    store = ctx.store
    pack = store.pack

    def claim(eid, field, value=None, ref=None):
        store.upsert_claim(eid, field, value=value, ref_entity_id=ref, source_id=SOURCE,
                           extractor="jawiki_singles", extractor_version=VERSION, raw_page_id=ctx.raw_page_id)

    maestro = store.maestro_entity()
    role = pack.data["roles"]["primary"]
    last_new = pack.data["identity"].get("reissues_after") or 9999
    for s in parse(ctx.page.text):
        if s["reissue"] or s["ai"] or (s["year"] > last_new and not s["unpublished"]):
            continue  # a reissue (marked, or any later single not of unpublished tapes) is no new song
        key = f"single:{s['number'] or s['catalogue'] or s['date']}"
        cid = store.find_or_create_by_xref("container", SOURCE, key, " / ".join(s["sides"]))
        claim(cid, "title", " / ".join(s["sides"]))
        claim(cid, "kind", "single")
        claim(cid, "year", s["year"])
        claim(cid, "release_date", s["date"])
        if s["catalogue"]:
            claim(cid, "catalogue", s["catalogue"])
        if s["note"]:
            claim(cid, "note", s["note"])
        posthumous = s["unpublished"]
        for n, side in enumerate(s["sides"]):
            uid = store.find_or_create_by_xref(pack.unit, SOURCE, f"{key}#{n + 1}", side)
            claim(uid, "title", side)
            claim(uid, "credit", {"role": role}, ref=maestro)
            claim(uid, "part_of", {"side": "AB"[n] if n < 2 else str(n + 1)}, ref=cid)
            claim(uid, "year", s["year"])
            claim(uid, "work_kind", "single_side")
            if s["catalogue"]:
                claim(uid, "catalogue", s["catalogue"])
            if posthumous:
                store.upsert_claim(uid, "tier", value="C", source_id="claude", kind="decided",
                                   extractor="jawiki_singles")
