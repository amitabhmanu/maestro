"""hindigeetmala.net's song list for a singer, music director or lyricist (the pack's `roles.primary`):
every song the site credits to them, with film, year and credits.

Seed: https://www.hindigeetmala.net/singer/<identity.ids.hindigeetmala>.php, e.g. mohammed_rafi
(/music_director/ or /lyricist/ for a composer or lyricist maestro)
(robots.txt allows everything). The list
runs over pages of ten (`?page=2` ... "Page 1 of 456" in the title); the first page queues the rest.
Each song is marked up with schema.org microdata: title, singers, music director, film with its year,
lyricist, actors on screen and the site's categories (moods, and ragas such as "Raga - Pahadi").

A song becomes a unit keyed by the site's song page, in a film container keyed by its film page.
Albums named "Non-Film (...)" are not films: their songs stay uncontained with that category.
Film songs with a year are Tier A.

With the pack's `unit_mode: enrich` (Amitabh's choice, 15 Nov 2026) the site adds details only: each
song is placed in the canon's own film (same film-title key, years at most one apart; a film
the canon still holds twice is searched as one) and matched to that film's song by title. A matched song gains the site's ragas, actors on
screen and categories; nothing that counts as a sighting (title, credit, part_of, tier) is written, so
the site adds no lineage. A song the canon cannot place becomes a `listing_gap` claim on the maestro
(reason `film_not_in_canon` or `song_not_in_film`; `later_recording` for a composer's or lyricist's old
song listed again on a later film or album), the list Amitabh checks by hand. Non-film songs get no tier from this source: the site lists only a
handful, and a third Tier B lineage with so few songs throws the estimate off (6,085 for 234 on a test).

A source's `non_film_tier` (e.g. B, for a maestro whose canon includes non-film work: Amitabh, 3 Dec 2026)
turns that off: the maestro's non-film songs become units of that tier at any year, also in enrich mode.
The site files some non-film albums as films (Jagjit Singh's "Kahkashan 2", "Paigham E Mohabbat");
the source's `non_film_albums` names them (or its `non_film_album_pattern` matches them, for a maestro
with many albums such as Ghulam Ali's "Mahtab (Ghulam Ali)"), and their songs count as non-film, in an
album container.
"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from html import unescape
from urllib.parse import urljoin

SOURCE = "hindigeetmala"
EXTRACTOR = "hindigeetmala"
BASE = "https://www.hindigeetmala.net/"


ROLE_PAGES = {"singer": "singer", "composer": "music_director", "lyricist": "lyricist"}


def maestro_paths(store) -> list[str]:
    """The maestro's list pages on the site, from the pack's `identity.ids.hindigeetmala` (a name, or a
    list when the site files the maestro under two names: Yesudas and K J Yesudas) and `roles.primary`:
    /singer/<name>.php, /music_director/<name>.php or /lyricist/<name>.php. The first is the main one."""
    names = (store.pack.data["identity"].get("ids") or {}).get("hindigeetmala")
    if not names:
        raise ValueError("the pack has no identity.ids.hindigeetmala (the <name> in /singer/<name>.php)")
    kind = ROLE_PAGES.get(store.pack.data["roles"]["primary"], "singer")
    return [f"/{kind}/{n}.php" for n in ([names] if isinstance(names, str) else names)]


def maestro_path(store) -> str:
    return maestro_paths(store)[0]


def maestro_roles(store) -> set[str]:
    """The song roles that make a song the maestro's (the pack's `roles.in_scope`)."""
    return set(store.pack.data["roles"]["in_scope"]) & set(ROLE_PAGES)

TRACK = re.compile(r'<tr itemprop="track".*?</tr></table></td></tr>', re.S)
NON_FILM = re.compile(r"^non[- ]?film", re.I)


def _non_film(source: dict, film: dict | None) -> bool:
    """A song outside films: no film, a "Non-Film (...)" album, or an album the pack names."""
    pattern = source.get("non_film_album_pattern")
    return (film is None or bool(NON_FILM.match(film["title"])) or film["title"] in source.get("non_film_albums", [])
            or bool(pattern and re.search(pattern, film["title"], re.I)))


def _out_of_scope(source: dict, film: dict | None) -> bool:
    """A film the pack names in `out_of_scope_films` (A R Rahman's Hollywood films): its songs stay untiered."""
    return film is not None and film["title"].casefold() in {x.casefold() for x in source.get("out_of_scope_films", [])}


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", s))).strip()


def _people(chunk: str, kind: str) -> list[tuple[str, str]]:
    """(page path, name) for each link to a person page of this kind."""
    return [(path, _text(name).rstrip(",").strip()) for path, name in
            re.findall(rf'href="(/{kind}/[^"]+)"[^>]*>(?:<span[^>]*>)?([^<]+)', chunk)]


def parse(page: str) -> dict:
    """The page count and one dict per song: key, title, singers, composers, lyricists, actors,
    film (key, title, year), categories."""
    m = re.search(r"Page \d+ of (\d+)", page)
    songs = []
    for tr in TRACK.findall(page):
        head = re.search(r'<a href="/song/([^"]+)\.htm"\s+itemprop="url"><span itemprop="name">([^<]+)</span>', tr)
        if not head:
            continue
        film = re.search(r'href="/movie/([^"]+)\.htm"><span itemprop="name">([^<]+)</span>\s*(?:\((\d{4})\))?', tr)
        songs.append({
            "key": head.group(1), "title": _text(head.group(2)),
            "singers": _people(tr, "singer"), "composers": _people(tr, "music_director"),
            "lyricists": _people(tr, "lyricist"), "actors": _people(tr, "actor"),
            "film": {"key": film.group(1), "title": _text(film.group(2)),
                     "year": int(film.group(3)) if film.group(3) else None} if film else None,
            "categories": [_text(c) for c in re.findall(r'<span itemprop="genre">([^<]+)</span>', tr)],
        })
    return {"pages": int(m.group(1)) if m else 1, "songs": songs}


def _person(store, path: str, name: str) -> int:
    if path in maestro_paths(store):
        eid = store.maestro_entity()
        store.upsert_claim(eid, "xref", value=path, source_id=SOURCE)
        return eid
    return store.find_or_create_by_xref("person", SOURCE, path, name)


GAP_FIELD = "listing_gap"


def _canon_index(store):
    """Per film-title key, the canon's films (merge roots) and their years; per film, its songs' titles."""
    from maestro.resolve import SKELETON_MIN, Groups, Normaliser, _squash_container, skeleton

    cached = getattr(store, "_hgm_canon_index", None)
    if cached is not None:
        return cached
    norm, groups = Normaliser.for_store(store), Groups(store)
    films: dict[str, dict[int, set[int]]] = {}
    skeletons: dict[tuple[str, int], set[tuple[int, str]]] = {}  # (consonants, year) -> (film root, squash key)
    for r in store.conn.execute(
            """SELECT e.id, e.label, (SELECT min((c.value #>> '{}')::int) FROM claim c WHERE c.entity_id = e.id
                     AND c.field = 'year' AND c.status = 'active' AND jsonb_typeof(c.value) = 'number') AS year
               FROM entity e WHERE e.type = 'container'
                 AND NOT EXISTS (SELECT 1 FROM claim x WHERE x.entity_id = e.id AND x.field = 'xref'
                                 AND x.source_id = %s AND x.status = 'active')""", (SOURCE,)).fetchall():
        key = _squash_container(norm.container(r["label"]))
        if key:
            years = films.setdefault(key, {}).setdefault(groups.find(r["id"]), set())
            if r["year"]:
                years.add(r["year"])
        sk = skeleton(norm.container(r["label"]))
        if r["year"] and len(sk) >= SKELETON_MIN:
            skeletons.setdefault((sk, r["year"]), set()).add((groups.find(r["id"]), key))
    songs: dict[int, list[tuple[int, str]]] = {}
    for r in store.conn.execute(
            """SELECT e.id, e.label, p.ref_entity_id AS film FROM entity e
               JOIN claim p ON p.entity_id = e.id AND p.field = 'part_of' AND p.status = 'active'
               WHERE e.type = %s""", (store.pack.unit,)).fetchall():
        key = norm.title(r["label"])
        if key:
            songs.setdefault(groups.find(r["film"]), []).append((groups.find(r["id"]), key))
    store._hgm_skeletons = skeletons
    cached = store._hgm_canon_index = (films, songs, norm, groups)
    return cached


def place(store, film: dict, title: str) -> tuple[list[int], str]:
    """The canon songs a listing names (one, or the versions of one song that tie), or none with the
    reason it could not be placed. The thresholds are resolve's own for titles in one film."""
    from maestro.resolve import (AUTO_TITLE_RATIO, CLEAR_MARGIN, CLEAR_TITLE_RATIO, TIE_MARGIN,
                                 _squash_container, title_similarity)

    films, songs, norm, _groups = _canon_index(store)
    roots = [root for root, years in films.get(_squash_container(norm.container(film["title"])), {}).items()
             if not years or not film["year"] or any(abs(y - film["year"]) <= 1 for y in years)]
    if not roots and film["year"]:
        # One letter spelt differently ("Chunaria"/"Chunariya", "Jashan"/"Jashn"): the same consonants
        # in the same year. Looser, so the year must agree outright.
        from maestro.resolve import close_spelling, skeleton
        mine = _squash_container(norm.container(film["title"]))
        roots = sorted({root for root, key in getattr(store, "_hgm_skeletons", {}).get(
            (skeleton(norm.container(film["title"])), film["year"]), ()) if close_spelling(mine, key)})
    if not roots:
        return [], "film_not_in_canon"
    # A film the canon still holds twice (HFGK's and Atul's Pyaasa, not yet merged) is searched as one:
    # the song's title decides, with the same thresholds.
    key = norm.title(title)
    best: dict[int, float] = {}
    for root in roots:
        for unit, k in songs.get(root, []):
            best[unit] = max(best.get(unit, 0.0), title_similarity(key, k))
    ranked = sorted(best.items(), key=lambda x: -x[1])
    if not ranked or ranked[0][1] < CLEAR_TITLE_RATIO:
        return [], "song_not_in_film"
    top = ranked[0][1]
    tied = [u for u, sim in ranked if top - sim < TIE_MARGIN]
    if top >= AUTO_TITLE_RATIO:
        return tied, "matched"          # versions of one song ("... (Sad)") all get the details
    rest = ranked[len(tied)][1] if len(ranked) > len(tied) else 0.0
    if len(tied) == 1 and top - rest >= CLEAR_MARGIN:
        return tied, "matched"
    return [], "song_not_in_film"


LATER_MIX = re.compile(r"\b(remix\w*|mix|recreat\w*|revisit\w*|reprise\w*|unplugged|coke studio|mtv unplugged)\b", re.I)
OPENING_MIN = 5  # consonants a later title's opening needs before it alone may name an older song
OPENING_FUZZY_MIN = 8  # ... and before one letter of it may differ


def later_recording(store, song: dict) -> bool:
    """Whether a composer's or lyricist's later listing is an older song of the canon recorded again (a
    remix, a cover album, a film's remake of it), not a new song: its title opens with the same words as
    one of the canon's register songs ("Phir Wohi Shaam", 2009, is "Phir Vahee Sham Vahee Gham", 1964).
    A singer's later recording is a performance of their own, so singers' canons do not ask."""
    if store.pack.data["roles"]["primary"] == "singer":
        return False
    from maestro.filmsongs import title_key

    source = next((x for x in store.pack.data.get("sources", []) if x["id"] == SOURCE), {})
    if song["title"] in source.get("later_recordings", []):  # named in the pack: an opening the rule cannot see
        return True
    film = " ".join(str(song["film"]["title"]).split()).casefold()
    if film in {x.casefold() for x in source.get("later_recording_films", [])}:  # a record or film of remakes
        return True
    keys = getattr(store, "_hgm_openings", None)
    if keys is None:
        keys = store._hgm_openings = {
            k for r in store.conn.execute(
                """SELECT DISTINCT c.value #>> '{}' AS title FROM claim c JOIN entity e ON e.id = c.entity_id
                   WHERE e.type = %s AND c.field IN ('title', 'first_line') AND c.status = 'active'
                     AND c.source_id <> %s""", (store.pack.unit, SOURCE)).fetchall()
            if len(k := title_key(r["title"], 12).replace(" ", "")) >= OPENING_MIN}
    plain = re.sub(r"\([^)]*\)", " ", song["title"])
    mine = title_key(LATER_MIX.sub(" ", plain), 12).replace(" ", "")
    if len(mine) < OPENING_MIN:
        return False
    if any(k.startswith(mine) or mine.startswith(k) for k in keys):
        return True
    # One letter spelt differently in a longer opening ("Hasi Raat" for "Haseen Rat", "Mai" for "Main").
    n = len(mine)
    return n >= OPENING_FUZZY_MIN and any(
        len(k) >= OPENING_FUZZY_MIN and SequenceMatcher(None, mine[:len(k)], k[:n]).ratio() >= 0.85 for k in keys)


def _enrich(ctx, songs: list[dict], claim, source: dict) -> None:
    from maestro.lyrics import first_line

    store, maestro = ctx.store, ctx.store.maestro_entity()
    for s in songs:
        film = s["film"]
        if _non_film(source, film):
            continue
        units, why = place(store, film, s["title"])
        url = urljoin(BASE, f"song/{s['key']}.htm")
        gap = None if units else {"title": first_line(s["title"]), "film": film["title"], "year": film["year"],
                                  "url": url, "reason": why}
        # A re-read (after a fix, or once the canon has the film) supersedes this listing's earlier gap
        # when the outcome changed; claims are never deleted.
        store.conn.execute(
            """UPDATE claim SET status = 'superseded' WHERE entity_id = %s AND field = %s AND source_id = %s
                 AND status = 'active' AND value ->> 'url' = %s AND value IS DISTINCT FROM %s::jsonb""",
            (maestro, GAP_FIELD, SOURCE, url, json.dumps(gap) if gap else None))
        if gap:
            claim(maestro, GAP_FIELD, gap)
            continue
        for unit in units:
            for path, name in s["actors"]:
                claim(unit, "on_screen", ref=_person(store, path, name))
            for c in s["categories"]:
                if c.lower().startswith("raga - "):
                    claim(unit, "raga", c[7:].strip())
                else:
                    claim(unit, "category", c)


def extract(ctx) -> None:
    from maestro.lyrics import first_line

    data = parse(ctx.page.text)
    if "page=" not in ctx.page.url:
        # Later pages of the list this page heads (one of the maestro's names on the site).
        here = re.sub(r"^https?://[^/]+", "", ctx.page.url).split("?")[0]
        # The maestro's page in another role (a singer's music_director page) heads a list of its own.
        names = {p.rsplit("/", 1)[-1] for p in maestro_paths(ctx.store)}
        own = here if here.rsplit("/", 1)[-1] in names else maestro_path(ctx.store)
        for p in range(2, data["pages"] + 1):
            ctx.enqueue(urljoin(BASE, f"{own.lstrip('/')}?page={p}"), EXTRACTOR, "spine")
        if here == maestro_path(ctx.store):
            # The maestro's other names on the site (a second spelling, a team: Jeet-Pritam) are read too.
            for other in maestro_paths(ctx.store)[1:]:
                ctx.enqueue(urljoin(BASE, other.lstrip("/")), EXTRACTOR, "spine")

    store, raw = ctx.store, ctx.raw_page_id
    maestro = store.maestro_entity()

    def claim(eid, field, value=None, ref=None):
        store.upsert_claim(eid, field, value=value, ref_entity_id=ref, source_id=SOURCE,
                           extractor=EXTRACTOR, extractor_version="1", raw_page_id=raw)

    source = next((x for x in store.pack.data.get("sources", []) if x["id"] == SOURCE), {})
    songs = data["songs"]
    if source.get("unit_mode") == "enrich":
        # With enrich_until, only film songs dated after that year create units: the years the
        # register does not cover (HFGK stops at 1985). Earlier, undated and non-film songs add details.
        # With non_film_tier, non-film songs are created at any year.
        until = source.get("enrich_until")
        later = [s for s in songs if (source.get("non_film_tier") and _non_film(source, s["film"]))
                 or (until is not None and not _non_film(source, s["film"]) and s["film"]["year"]
                     and s["film"]["year"] > until)]
        again = [s for s in later if later_recording(store, s)]
        for s in again:  # kept on the maestro as evidence (covers and remakes say a song lasted), not as units
            claim(maestro, GAP_FIELD, {"title": first_line(s["title"]), "film": (s["film"] or {}).get("title"),
                                       "year": (s["film"] or {}).get("year"),
                                       "url": urljoin(BASE, f"song/{s['key']}.htm"), "reason": "later_recording"})
        later = [s for s in later if s not in again]
        songs = [s for s in songs if s not in again]
        _enrich(ctx, [s for s in songs if s not in later], claim, source)
        songs = later

    for s in songs:
        film = s["film"]
        non_film = _non_film(source, film)
        album = non_film and film is not None and not NON_FILM.match(film["title"])
        song = store.find_or_create_by_xref("song", SOURCE, f"song:{s['key']}", s["title"])
        claim(song, "title", s["title"])
        if non_film:
            claim(song, "category", "Non-Film album" if album else film["title"] if film else "Non-Film")
            if film and film["year"]:
                claim(song, "year", film["year"])
        if album:
            aid = store.find_or_create_by_xref("container", SOURCE, f"album:{film['key']}", film["title"])
            claim(aid, "title", film["title"])
            claim(aid, "container_kind", "album")
            if film["year"]:
                claim(aid, "year", film["year"])
            claim(song, "part_of", {}, ref=aid)
        elif not non_film:
            fid = store.find_or_create_by_xref("container", SOURCE, f"movie:{film['key']}", film["title"])
            claim(fid, "title", film["title"])
            if film["year"]:
                claim(fid, "year", film["year"])
            claim(song, "part_of", {}, ref=fid)
        sings = False
        roles = maestro_roles(store)
        for role, people in (("singer", s["singers"]), ("composer", s["composers"]), ("lyricist", s["lyricists"])):
            for path, name in people:
                pid = _person(store, path, name)
                claim(song, "credit", {"role": role}, ref=pid)
                sings = sings or (role in roles and pid == maestro)
        for path, name in s["actors"]:
            claim(song, "on_screen", ref=_person(store, path, name))
        for c in s["categories"]:
            if c.lower().startswith("raga - "):
                claim(song, "raga", c[7:].strip())
            else:
                claim(song, "category", c)
        if sings:
            if non_film and source.get("non_film_tier"):
                store.upsert_claim(song, "tier", value=source["non_film_tier"], source_id="claude", kind="decided",
                                   extractor=EXTRACTOR)
            elif not non_film and film["year"] and not _out_of_scope(source, film):
                store.upsert_claim(song, "tier", value="A", source_id="claude", kind="decided", extractor=EXTRACTOR)
