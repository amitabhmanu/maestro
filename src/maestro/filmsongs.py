"""The songs of a film register: each film's song list with its credits, and the songs that are not new
musical offerings.

`load_songs(store)` reads every song of every film (publishable claims only: a long HFGK title is read
from its publishable `first_line`), grouped by the film's group root. `mark_reuse(songs, years)` marks
songs that repeat an earlier film's song:

  - for listed (non-HFGK) songs, the same title as an earlier film's listed song is that film's song
    (`reused`), unless the song's own credits name other writers; it takes the earlier film's credits.

  - `reused`: the same song in a later film, as HFGK lists it: the same opening words (consonants of the
    first four words), the same music director and a singer in common. The earliest film keeps it.
  - `recreated`: a later film's new recording of an older composition: the title marks it
    ("Recreated", "Remix", "Revisited") or a note says so, or its opening words match an older film's
    song whose music director it credits.

Neither counts as a new musical offering (`new_songs` in a film's row): a song reused in a later film
is the earlier film's song. Versions inside one film ("Reprise", "Female", "Sad") are the same
composition too, so a film's count of compositions leaves them out.

`roles(singers)` describes a song's singing: solo, duet, trio or group, and whether a chorus joins.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from maestro.resolve import Groups, fold

CHORUS = re.compile(r"\b(chorus|korus|others|group|children|kids)\b", re.I)
# Words that say a song is an older film's song made again. A remix alone is a version of the film's own
# song (a remix of "Challa" in the same film), not an older film's.
RECREATION = re.compile(r"\b(recreat\w*|revisit\w*|reprised from|original(?:ly)? (?:from|by|composed|sung)"
                        r"|from the (?:\d{4} )?film|old song|rehash\w*)\b", re.I)
SAME_COMPOSITION = {"reprise", "female", "male", "sad", "duet", "unplugged", "version", "film version", "instrumental",
                    "theme", "extended", "acoustic", "lofi", "lo-fi", "remix", "remixed", "club mix", "dance mix",
                    "mashup", "lounge", "redux", "reloaded", "revisited"}


def title_key(title: str | None, words: int = 4) -> str:
    """The consonants of a title's first words: "Tute Na Dil Tute Na" meets "Toote Na Dil Toote Na"."""
    from maestro.films import skeleton

    t = re.sub(r"\([^)]*\)", " ", fold(title or ""))
    w = re.sub(r"[^a-z0-9 ]+", " ", t).split()
    keys = [k for k in (skeleton(x) for x in w) if k]  # vowel-only words ("A", "Aa") spelt every way: left out
    return " ".join(keys[:words])


def load_songs(store, groups: Groups | None = None) -> dict[int, list[dict[str, Any]]]:
    groups = groups or Groups(store)
    songs: dict[int, dict[str, Any]] = {}
    for r in store.conn.execute(
            """SELECT m.entity_id AS song, m.ref_entity_id AS film, m.value ->> 'position' AS pos, m.source_id
               FROM claim m JOIN entity e ON e.id = m.entity_id AND e.type = 'song'
               WHERE m.field = 'part_of' AND m.status = 'active'""").fetchall():
        songs[r["song"]] = {"id": r["song"], "film_record": r["film"], "film": groups.find(r["film"]),
                            "n": int(r["pos"]) if (r["pos"] or "").isdigit() else None, "src": r["source_id"],
                            "title": None, "first_line": None, "sing": [], "lyr": [], "md": [], "screen": [],
                            "raga": [], "dur": None, "ver": None, "note": None, "part": None,
                            "sec_lyr": [], "sec_md": [], "basis": None, "page": None}
    rows = store.conn.execute(
        """SELECT c.entity_id, c.field, c.value, p.label AS person FROM claim c
           JOIN entity e ON e.id = c.entity_id AND e.type = 'song'
           LEFT JOIN entity p ON p.id = c.ref_entity_id
           WHERE c.status = 'active' AND c.visibility = 'publishable'
             AND c.field IN ('title', 'first_line', 'credit', 'credit_unlinked', 'on_screen', 'raga', 'duration',
                             'version', 'note', 'album_part', 'xref')
           ORDER BY c.id""").fetchall()
    roles = {"singer": "sing", "lyricist": "lyr", "composer": "md"}
    for r in rows:
        s = songs.get(r["entity_id"])
        if s is None:
            continue
        f, v = r["field"], r["value"]
        if f == "xref":
            if s["page"] is None and isinstance(v, str) and "#" in v:
                s["page"] = v.rsplit("#", 1)[0]  # the article that lists the song ("Film X (soundtrack)#3")
        elif f in ("title", "first_line") and s[f] is None and isinstance(v, str):
            s[f] = v
        elif f in ("credit", "credit_unlinked") and isinstance(v, dict):
            name = r["person"] or v.get("name")
            # a songwriter credit ("words and music by") is both lyricist and composer
            keys = ("lyr", "md") if v.get("role") == "songwriter" else \
                ("screen",) if v.get("role") == "on_screen" else (roles.get(v.get("role")),)
            if v.get("scope") == "section":  # named once for the whole song list: used only if nothing closer
                keys = tuple("sec_" + k for k in keys if k in ("lyr", "md"))
            for key in keys:
                if key and name and name not in s[key]:
                    s[key].append(name)
        elif f == "on_screen" and r["person"] and r["person"] not in s["screen"]:
            s["screen"].append(r["person"])
        elif f == "raga" and isinstance(v, str) and v not in s["raga"]:
            s["raga"].append(v)
        elif f == "duration":
            s["dur"] = v
        elif f == "version":
            s["ver"] = v
        elif f == "note":
            s["note"] = v
        elif f == "album_part":
            s["part"] = v
    out: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for s in songs.values():
        if s["lyr"] or s["md"]:
            s["basis"] = "song"
        elif s["sec_lyr"] or s["sec_md"]:
            s["lyr"], s["md"], s["basis"] = list(s["sec_lyr"]), list(s["sec_md"]), "section"
        s["title"] = s["title"] or s["first_line"]
        if s["title"]:
            out[s["film"]].append(s)
    for film_songs in out.values():
        film_songs.sort(key=lambda s: (s["src"] != "hfgk_online", s["n"] or 0, s["id"]))
    return out


def roles(singers: list[str]) -> dict[str, Any]:
    voices = [n for n in singers if not CHORUS.search(n)]
    chorus = len(voices) < len(singers)
    kind = {0: "chorus" if chorus else "", 1: "solo", 2: "duet", 3: "trio"}.get(len(voices), "group")
    return {"kind": kind, "chorus": chorus}


def _names_overlap(a: list[str], b: list[str]) -> bool:
    from maestro.films import names_agree

    return bool(names_agree(a, b))


def mark_reuse(by_film: dict[int, list[dict[str, Any]]], years: dict[int, int | None],
               titles: dict[int, str]) -> int:
    """Mark songs that repeat an earlier film's song (see the module docstring). Returns how many."""
    index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for film, songs in by_film.items():
        for s in songs:
            k = title_key(s["title"])
            if len(k.replace(" ", "")) >= 5:
                index[k].append(s)
    marked = 0
    for film, songs in by_film.items():
        y = years.get(film)
        for s in songs:
            if s.get("reuse"):
                continue
            text = " ".join(filter(None, [s["title"], s.get("note"), s.get("part"), s.get("ver")]))
            earlier = []
            k = title_key(s["title"])
            for o in index.get(k, []):
                oy = years.get(o["film"])
                if o["film"] == film or oy is None or y is None or oy >= y:
                    continue
                earlier.append(o)
            earlier.sort(key=lambda o: years[o["film"]])
            for o in earlier:
                # A listed song already in an earlier film is that film's song: its credits win, and a credit
                # the later article gives its whole song list never applies to it (Amitabh, 28 Nov 2026).
                if s["src"] != "hfgk_online" and o["src"] != "hfgk_online" and title_key(s["title"], 9) == \
                        title_key(o["title"], 9) and (s["basis"] != "song" or _names_overlap(s["md"], o["md"])):
                    s["reuse"] = {"kind": "reused", "film": o["film"], "title": titles.get(o["film"]),
                                  "year": years[o["film"]], "rule": "an earlier film's song: its credits win"}
                    s["lyr"], s["md"], s["basis"] = list(o["lyr"]), list(o["md"]), "earlier film"
                    break
                same_md = _names_overlap(s["md"], o["md"])
                if s["src"] == o["src"] == "hfgk_online" and same_md and _names_overlap(s["sing"], o["sing"]):
                    s["reuse"] = {"kind": "reused", "film": o["film"], "title": titles.get(o["film"]),
                                  "year": years[o["film"]], "rule": "same opening words, music director and singer"}
                    break
                if s["src"] != "hfgk_online" and same_md:
                    s["reuse"] = {"kind": "recreated", "film": o["film"], "title": titles.get(o["film"]),
                                  "year": years[o["film"]], "rule": "an older film's song, its music director credited"}
                    break
            own = any(o is not s and title_key(o["title"], 2) == title_key(s["title"], 2) for o in songs)
            if not s.get("reuse") and s["src"] != "hfgk_online" and RECREATION.search(text) and not own:
                o = earlier[0] if earlier else None
                s["reuse"] = {"kind": "recreated", "rule": "the listing says it is a recreation or remix",
                              **({"film": o["film"], "title": titles.get(o["film"]), "year": years[o["film"]]}
                                 if o else {})}
            if s.get("reuse"):
                marked += 1
    return marked


def is_new_composition(s: dict[str, Any]) -> bool:
    return not s.get("reuse") and not is_soundtrack_only(s) and (s.get("ver") or "").lower() not in SAME_COMPOSITION


def is_soundtrack_only(s: dict[str, Any]) -> bool:
    return s.get("placement") == "soundtrack"


def film_articles(store, groups: Groups | None = None) -> dict[int, set[str]]:
    """Each film's own Wikipedia articles (merged records as one film)."""
    groups = groups or Groups(store)
    out: dict[int, set[str]] = defaultdict(set)
    for r in store.conn.execute(
            """SELECT c.entity_id, c.value FROM claim c JOIN entity e ON e.id = c.entity_id AND e.type = 'container'
               WHERE c.field = 'wikipedia' AND c.status = 'active'""").fetchall():
        if isinstance(r["value"], str):
            out[groups.find(r["entity_id"])].add(r["value"].replace("_", " "))
    return out


def mark_soundtrack(by_film: dict[int, list[dict[str, Any]]], years: dict[int, int | None],
                    articles: dict[int, set[str]], from_year: int | None) -> int:
    """From `from_year` on, a track found only on a soundtrack album's page (not the film's own article) is
    "on the soundtrack", not one of the film's songs: modern albums mix the film's songs with licensed records
    (Amitabh, R3b, 11 Dec 2026). The track is kept and shown, but counts neither as a film song nor as a new
    composition. Returns how many were marked."""
    if from_year is None:
        return 0
    marked = 0
    for film, songs in by_film.items():
        y = years.get(film)
        if y is None or y < from_year:
            continue
        own = articles.get(film, set())
        for s in songs:
            if s.get("page") and s["page"].replace("_", " ") not in own:
                s["placement"] = "soundtrack"
                marked += 1
    return marked
