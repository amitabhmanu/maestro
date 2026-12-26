"""A Wikipedia list of a maestro's songs or works kept as one or more tables: "List of songs recorded by
the Beatles", "List of compositions by Franz Schubert" (the Deutsch catalogue).

Seed with the list's article (robots.txt allows /wiki/; the API is not used). Every wikitable whose header
names a title column (Song, Title, Name, Work) is read, one unit per row, with the columns it can find:
- year: a Year or Date column (the first four-digit year in the cell);
- catalogue: a catalogue-number column (D utd, D, BWV, K, Op., Catalogue): kept as `catalogue` and as the
  unit's key, so a work listed twice stays one unit (a title that carries its number, "Symphony, D 82",
  keeps it: many works share a bare title);
- container: a release or album column (its first entry) becomes a container the unit is `part_of`;
- writers: a Songwriter(s), Composer(s), Writer(s) or Lyricist(s) column: the maestro's own names are
  credits, other names `credit_unlinked` (a group's members' names, "Lennon–McCartney", stay unlinked);
- article: the title cell's link, kept as an `xref`;
- raga and tala: a Raga or Tala column (a Carnatic composer's kritis, 26 Dec 2026), kept as `raga` and `tala`;
- first line: a First lines column (Russian Wikipedia's "Первые строки" in the list of Vysotsky's songs)
  names the song by its first line (up to the first ellipsis); the titles column then becomes a
  `variant_title` claim (only the first line is kept, as the lyrics policy allows).
With the option `sections=a,b` (`maestro-crawl --opt`) only tables under headings holding one of those
words are read (Vysotsky's songs, not his poems or prose).
A row without a title, or a table without a title column, is skipped. Each unit gets `work_kind` claims the
pack's `canon_model.kind_tiers` can tier: its table's section heading, folded ("Unreleased songs" ->
`unreleased_songs`), and the word a row uses for a piece that is lost, a sketch or a fragment (19 Dec 2026).
"""

from __future__ import annotations

import re

from maestro.wikitable import read_tables

SOURCE = "wikipedia"
TITLE = re.compile(r"^(song|title|name|work|composition|k[rṛ]iti)s?\b|^(авторские )?назван")
RAGA = re.compile(r"^(r[aā]a?ga?m?|raag)$")
TALA = re.compile(r"^(t[aā][lḷ]a?m?|taal)$")
FIRST = re.compile(r"^(first lines?|первые строки)")
YEAR = re.compile(r"^(year|date|composed|released?|дата)\b")
CAT = re.compile(r"^(d\s*utd|d|bwv|k|kv|op\.?|opus|catalogue|cat\.?)$")
RELEASE = re.compile(r"^(?!year)(.*release|.*album)")
WRITER = re.compile(r"^(songwriter|composer|writer|lyricist|music)")
NOTE = re.compile(r"\b(lost|fragment|sketch|incomplete|unfinished)\b", re.IGNORECASE)
SPLIT = re.compile(r",|\band\b|&|/|\n")


def _col(heads, pattern, prefer=None):
    hits = [i for i, h in enumerate(heads) if pattern.search(h)]
    if prefer:
        for i in hits:
            if prefer.search(heads[i]):
                return i
    return hits[0] if hits else None


def parse(page: str, sections: list[str] | None = None) -> list[dict]:
    out = []
    for t in read_tables(page):
        if "wikitable" not in t.classes:
            continue
        if sections and not any(x in (t.heading or "").lower() for x in sections):
            continue
        heads = [re.sub(r"\[.*?\]|\(s\)|[\"'\u2019]", "", h).strip().lower() for h in t.header_texts()]
        ti, fi = _col(heads, TITLE), _col(heads, FIRST)
        if ti is None and fi is None:
            continue
        yi, ri, wi = _col(heads, YEAR), _col(heads, RELEASE), _col(heads, WRITER)
        gi, li = _col(heads, RAGA), _col(heads, TALA)
        ci = _col(heads, CAT, prefer=re.compile(r"utd"))
        section = re.sub(r"\W+", "_", (t.heading or "").lower()).strip("_") or None
        for row in t.body():
            cell = row[ti] if ti is not None and ti < len(row) else None
            first = re.sub(r"\s+", " ", row[fi].text).strip('"“” .,') if fi is not None and fi < len(row) else ""
            first = re.split(r"…|\.\.\.", first)[0].strip(" ,.;") if first else ""
            names = re.sub(r"\s+", " ", cell.text).strip('"“” <>*') if cell else ""
            # a list keyed by first lines (Vysotsky's) names each song by its first line; its titles
            # cell runs several titles together (the table breaks them with <br>), kept as a variant
            title = first or names
            # "Jagadānanda kāraka జగదానంద కారక": the romanised title, its Indic-script spelling a variant
            script = re.search(r"\s([\u0900-\u0dff][\u0900-\u0dff\s\-–]*)$", title) if not first else None
            if script and re.search(r"[A-Za-z]", title[:script.start()]):
                title, names = title[:script.start()].strip(), script.group(1).strip()
            cell = cell if cell and cell.text.strip() else (row[fi] if fi is not None and fi < len(row) else None)
            if not title or title.lower() in heads:
                continue
            get = lambda i: row[i].text.strip() if i is not None and i < len(row) else ""
            m = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", get(yi))
            cat = re.sub(r"\s+", " ", get(ci)).strip()
            rel = next((p.strip('"“” ') for p in re.split(r"\n|;", get(ri)) if p.strip()), "")
            rel = re.sub(r"\s*\((?:[AB]-side|double a-side|\d{4} )[^)]*\)\s*$", "", rel, flags=re.IGNORECASE)
            link = next((l for l in (cell.links if cell else []) if l.startswith("/wiki/")), None)
            out.append({"title": title, "year": int(m.group(1)) if m else None,
                        "catalogue": cat if cat and cat not in ("—", "-", "–") else None,
                        "release": rel or None,
                        "writers": [w.strip() for w in SPLIT.split(get(wi)) if w.strip()],
                        "article": link.split("#")[0][len("/wiki/"):] if link else None,
                        "note": (NOTE.search(title) or NOTE.search(get(len(row) - 1)) or [None])[0],
                        "section": section, "first_line": first or None,
                        "raga": re.sub(r"\s+", " ", get(gi)).strip() or None,
                        "tala": re.sub(r"\s+", " ", get(li)).strip() or None,
                        "names": names if names and names != title else None})
    return out


def extract(ctx) -> None:
    store, pack = ctx.store, ctx.store.pack
    ident = pack.data["identity"]
    maestro = store.maestro_entity()
    role = pack.data["roles"]["primary"]
    own = {ident["name"].lower(), *(v.lower() for v in ident.get("variants", []))}
    writer_role = "composer" if pack.unit == "work" else "songwriter"

    def claim(eid, field, value=None, ref=None):
        store.upsert_claim(eid, field, value=value, ref_entity_id=ref, source_id=SOURCE,
                           extractor="wikipedia_song_table", extractor_version="1", raw_page_id=ctx.raw_page_id)

    seen = set()
    sections = [x.strip().lower() for x in (ctx.options.get("sections") or "").split(",") if x.strip()]
    for s in parse(ctx.page.text, sections or None):
        key = f"cat:{s['catalogue']}" if s["catalogue"] else f"song:{s['article'] or s['title']}"
        if key in seen:
            continue
        seen.add(key)
        uid = store.find_or_create_by_xref(pack.unit, SOURCE, key, s["title"])
        claim(uid, "title", s["title"])
        claim(uid, "credit", {"role": role}, ref=maestro)
        if s["year"]:
            claim(uid, "year", s["year"])
        if s["names"]:
            claim(uid, "variant_title", s["names"])
        if s["catalogue"]:
            claim(uid, "catalogue", s["catalogue"])
        if s["section"]:
            claim(uid, "work_kind", s["section"])
        if s["note"]:
            claim(uid, "work_kind", s["note"].lower())
        for w in s["writers"]:
            if w.lower() in own:
                claim(uid, "credit", {"role": writer_role, "name": w}, ref=maestro)
            else:
                claim(uid, "credit_unlinked", {"role": writer_role, "name": w})
        if s["release"]:
            cid = store.find_or_create_by_xref("container", SOURCE, f"release:{s['release']}", s["release"])
            claim(cid, "title", s["release"])
            claim(uid, "part_of", {}, ref=cid)
        # A list of a composer's works in ragas (Tyagaraja's kritis): the raga and tala each row names.
        if s["raga"] and s["raga"] not in ("—", "-", "–", "?"):
            claim(uid, "raga", s["raga"])
        if s["tala"] and s["tala"] not in ("—", "-", "–", "?"):
            claim(uid, "tala", s["tala"])
        if s["article"]:
            claim(uid, "xref", f"https://en.wikipedia.org/wiki/{s['article']}")
