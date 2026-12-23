"""Jazz Discography Project (jazzdisco.org): Charlie Parker's sessions, for recording dates and places.

https://www.jazzdisco.org/charlie-parker/discography/ is one page (GFDL) listing every session by date:
an `<h3>` heading, the personnel, a `<p class="date">` line ("radio broadcast, Royal Roost, NYC,
December 11, 1948"; "Kansas City, MO, early 1937") and a table of tracks (matrix or take number,
title, issues). A title of "-" is another take of the row above; "(as Superman)" names the title a
take was issued under.

The source runs in `unit_mode: enrich` (23 Dec 2026): it creates no units and no credits. Each track
is matched by whole title to the canon's units of that title (the discogs enrich index). Each gets
`year`: the tune's earliest session year (the unit is the song, recordings are versions; titles the
canon still holds as several units all get it). A unit that is the only one of its title also gets
`date` (that session's date line) and `recorded_at` (the place part of it). Unmatched tracks are
left out.
"""

from __future__ import annotations

import html
import re

SOURCE = "jazzdisco"
EXTRACTOR = "jazzdisco"

SESSION = re.compile(r"<h3>(.*?)(?=<h3>|<h2>Others|<h2>Site Search|\Z)", re.S)
DATE = re.compile(r'<p class="date">([^\n<]*)')
ROW = re.compile(r"<tr><td[^>]*>([^<]*)<td[^>]*>([^<]*)<td>")
AS = re.compile(r"\s*\(as ([^)]+)\)\s*$", re.I)
YEAR = re.compile(r"\b(19[2-9]\d)\b")
MONTHS = ("january february march april may june july august september october november december "
          "spring summer fall autumn winter early late mid circa probably probaby possibly prob ca").split()
DESCRIPTORS = re.compile(r"^(?:private recording|radio broadcast|broadcast|tv broadcast|television broadcast|"
                         r"concert|probably|possibly|unknown(?: location)?|location unknown)$", re.I)


def place_of(line: str) -> str | None:
    """'radio broadcast, Royal Roost, NYC, December 11, 1948' -> 'Royal Roost, NYC'."""
    keep = []
    for part in (p.strip() for p in line.split(",")):
        words = part.lower().replace(".", "").split()
        if not part or YEAR.search(part) or re.fullmatch(r"\d{1,2}", part) or DESCRIPTORS.match(part):
            continue
        if words and (words[0] in MONTHS or all(w in MONTHS or w.isdigit() or w in ("and", "or", "of", "-") for w in words)):
            continue
        keep.append(part)
    return ", ".join(keep) or None


def parse(text: str) -> list[dict]:
    """Sessions in page order: {date, year, place, titles: [[title, issued-as title or None], ...]}."""
    out = []
    for m in SESSION.finditer(text):
        block = m.group(1)
        d = DATE.search(block)
        line = html.unescape(d.group(1)).strip() if d else ""
        years = [int(y) for y in YEAR.findall(line)]
        titles, last = [], None
        for _, raw in ROW.findall(block):
            t = html.unescape(raw).strip()
            if t in ("-", ""):
                t = last
            if not t:
                continue
            last = t
            a = AS.search(t)
            base = AS.sub("", t).strip()
            pair = [base, a.group(1).strip() if a else None]
            if pair not in titles:
                titles.append(pair)
        out.append({"date": line or None, "year": min(years) if years else None,
                    "place": place_of(line) if line else None, "titles": titles})
    return out


def extract(ctx) -> None:
    from maestro.extractors.discogs import ENRICH_MATCH, _unit_index
    from maestro.resolve import _title_keys

    store = ctx.store
    index, _, norm = _unit_index(store)
    first: dict[int, dict] = {}
    alone: set[int] = set()
    for s in parse(ctx.page.text):
        if not s["year"]:
            continue
        for base, issued in s["titles"]:
            cands = index.matches(_title_keys(norm, base), ENRICH_MATCH)
            if not cands and issued:
                cands = index.matches(_title_keys(norm, issued), ENRICH_MATCH)
            for uid in cands:
                if len(cands) == 1:
                    alone.add(uid)
                if uid not in first or s["year"] < first[uid]["year"]:
                    first[uid] = s

    def claim(eid, field, value):
        store.upsert_claim(eid, field, value=value, source_id=SOURCE, extractor=EXTRACTOR,
                           extractor_version="1", raw_page_id=ctx.raw_page_id)

    for uid, s in first.items():
        claim(uid, "year", s["year"])
        if uid in alone:
            claim(uid, "date", s["date"])
            if s["place"]:
                claim(uid, "recorded_at", s["place"])