"""Reported copied tunes: Hindi film songs that published lists say copy an earlier song's tune.

Input: ``lexicon/tune_sources.tsv`` (song, film, year, composer, source_song, source_artist,
source_year, cited_by), imported with ``maestro-import --extractor tune_sources``. Each row is a
report gathered from the pages in ``cited_by``, not a finding: the claim is ``tune_source`` with
``status: reported``. The film is found by title and year (one year either way), the song by the
first eight consonants of its title, spaces ignored (``song_matches``). A row whose film is
found but not its song is kept on the film as ``listing_gap`` (reason
``tune_source_song_not_found``); a row whose film is not in the register is printed.
"""

from __future__ import annotations

import csv
import io
import re

from maestro.resolve import Groups, fold, skeleton

SOURCE = "tune_lists"
VERSION = "1"


def parse(text: str) -> list[dict]:
    lines = [l for l in text.splitlines() if l.strip() and not l.startswith("#")]
    return list(csv.DictReader(io.StringIO("\n".join(lines)), delimiter="\t"))


def song_key(title: str, n: int | None = 8) -> str:
    """The first consonants of a title, spaces ignored: "Babuji Dheere Chalna" meets HFGK's
    "Babu Ji Dhire Chalana, Pyar Men...". Leading track marks ("5d ") and stray figures are dropped."""
    t = re.sub(r"^\s*\d+[a-z]?\s+", " ", fold(title or ""))
    t = re.sub(r"[0-9.]+", " ", t)
    return skeleton(t)[:n]


def song_matches(report: str, title: str) -> bool:
    """A reported title matches a register title that begins with it, or (six consonants or more)
    holds it later on: HFGK's "Suno Aur Gaur Se Suno...Aao Twist Karen" for "Aao Twist Karen"."""
    want, have = song_key(report), song_key(title, None)
    if len(want) < 2:
        return False
    return have.startswith(want) or (len(want) >= 6 and want in have)


def _film_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]", "", fold(title or ""))


def extract(ctx) -> None:
    store = ctx.store
    groups = Groups(store)
    members_of: dict[int, set[int]] = {}
    for r in store.conn.execute(
            "SELECT entity_id, ref_entity_id FROM claim WHERE field = 'same_as' AND status = 'active'").fetchall():
        for x in (r["entity_id"], r["ref_entity_id"]):
            members_of.setdefault(groups.find(x), {groups.find(x)}).add(x)
    films: dict[str, list[tuple[int, int | None]]] = {}
    for r in store.conn.execute(
            """SELECT t.entity_id, t.value #>> '{}' AS title,
                      (SELECT (y.value #>> '{}')::int FROM claim y WHERE y.entity_id = t.entity_id
                        AND y.field = 'year' AND y.status = 'active' LIMIT 1) AS year
               FROM claim t JOIN entity e ON e.id = t.entity_id AND e.type = 'container'
               WHERE t.field IN ('title', 'alt_title') AND t.status = 'active'""").fetchall():
        films.setdefault(_film_key(r["title"]), []).append((r["entity_id"], r["year"]))

    def claim(eid, field, value):
        store.upsert_claim(eid, field, value=value, source_id=SOURCE, extractor="tune_sources",
                           extractor_version=VERSION, raw_page_id=ctx.raw_page_id)

    # The list is read whole each time: earlier claims from it are superseded, not kept twice.
    store.conn.execute("""UPDATE claim SET status = 'superseded' WHERE extractor = 'tune_sources'
                          AND status = 'active'""")
    stats = {"rows": 0, "songs": 0, "song_not_found": 0, "film_not_found": 0}
    for row in parse(ctx.page.text):
        stats["rows"] += 1
        year = int(row["year"]) if (row.get("year") or "").isdigit() else None
        roots = {groups.find(eid) for eid, y in films.get(_film_key(row["film"]), [])
                 if year is None or y is None or abs(y - year) <= 1}
        value = {"status": "reported", "source_song": row["source_song"], "source_artist": row["source_artist"],
                 "source_year": int(row["source_year"]) if row["source_year"].isdigit() else None,
                 "cited_by": row["cited_by"].split()}
        if not roots:
            stats["film_not_found"] += 1
            print(f"tune_sources: film not in register: {row['film']} ({row['year']}) for {row['song']}")
            continue
        hits = set()
        for root in roots:
            members = sorted(members_of.get(root, {root}))
            songs = store.conn.execute(
                """SELECT DISTINCT m.entity_id, t.value #>> '{}' AS title FROM claim m
                   JOIN claim t ON t.entity_id = m.entity_id AND t.field IN ('title', 'first_line')
                    AND t.status = 'active'
                   WHERE m.field = 'part_of' AND m.status = 'active' AND m.ref_entity_id = ANY(%s)""",
                (members,)).fetchall()
            hits |= {s["entity_id"] for s in songs if song_matches(row["song"], s["title"])}
        if hits:
            for sid in sorted(hits):
                claim(sid, "tune_source", value)
            stats["songs"] += 1
        else:
            stats["song_not_found"] += 1
            for root in sorted(roots):
                claim(root, "listing_gap", {"reason": "tune_source_song_not_found", "song": row["song"], **value})
            print(f"tune_sources: song not found in {row['film']}: {row['song']}")
    print(f"tune_sources: {stats}")
