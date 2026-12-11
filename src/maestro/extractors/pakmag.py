"""Pakistan Film Magazine (pakmag.net): Pakistani films and their songs, for any Pakistani film maestro.

Seeds (robots.txt allows /film/ and asks for a 10 s crawl delay; checked 10 Dec 2026):

- an artist's film-records page, https://pakmag.net/film/artist/<Name>.php (e.g. MehdiHassan): every
  film song the site credits to the artist, one row each, with year (or "Unreleased film"), film (its
  details.php id and language), song (its music.php id), singers, music director, poet and actors on
  screen. The rows under "Some super hit songs" repeat songs of the full "Song list" below them: they
  become `pakmag_hit` mentions (the site's own pick of his hits), not units twice.
- a film page, https://pakmag.net/film/details.php?pid=N: the film's full song list with the same
  credits, so a film page gives `song_count` (the container check) and the songs the maestro did not sing.
  A film page with no song of the maestro's stores nothing.
- an artist profile, https://pakmag.net/film/artist.php?pid=N, for artists without a film-records page
  (Nusrat Fateh Ali Khan, Rahat Fateh Ali Khan): it queues the film pages it links (a poster grid,
  possibly not every film).

Credits on the site are names, not links: people are keyed by name (`name:<name>`), and a credit is the
maestro's when the name is one of the pack's identity variants. The site calls its own counts
incomplete (Mehdi Hassan: "684 film songs ... incomplete list").

A song the maestro sings is Tier A in a released film and Tier C in an unreleased one.
"""

from __future__ import annotations

import re
from html import unescape

from maestro.popularity import names_maestro, record_mention

SOURCE = "pakmag"
EXTRACTOR = "pakmag"

ROW = re.compile(r"<table id='dbTable'>(.*?)</table>", re.S)
FILM_ROW = re.compile(r"<table id='songlist'[^>]*>(.*?)</table>", re.S)
SUPER_HITS = re.compile(r"<h5>[^<]*Some super hit songs</h5>", re.I)
SONG_LIST = re.compile(r"<h5>[^<]*Song list</h5>", re.I)
CREDIT_KEYS = {"Singer(s)": "singers", "Music": "composers", "Poet": "lyricists", "Actor(s)": "actors"}


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _names(s: str) -> list[str]:
    out = []
    for n in s.split(","):
        n = re.sub(r"\s*&\s*Co\.?$", "", n.strip()).strip()
        if n and n.strip("?"):
            out.append(n)
    return out


def _credits(text: str) -> dict[str, list[str]]:
    """'Singer(s): A, B, Music: C, Poet: D, Actor(s): E' -> lists of names per role."""
    out = {v: [] for v in CREDIT_KEYS.values()}
    parts = re.split(r"(Singer\(s\)|Music|Poet|Actor\(s\)):", text)
    for key, val in zip(parts[1::2], parts[2::2]):
        out[CREDIT_KEYS[key]] = _names(val.strip().rstrip(","))
    return out


def _song_title(s: str) -> str:
    return _text(s).rstrip(".").strip()


def parse_artist(page: str) -> dict:
    """{'hits': [song ids], 'songs': [...]} from an artist's film-records page."""
    start = page.find('id="songography"')
    body = page[start:] if start >= 0 else page
    hits_at = SUPER_HITS.search(body)
    list_at = SONG_LIST.search(body)
    songs, hits = [], []
    for m in ROW.finditer(body):
        row = m.group(1)
        film = re.search(r'details\.php\?pid=(\d+)"[^>]*>([^<]+)</a>\s*-\s*<h6[^>]*>\s*([^<)]+)\)', row)
        song = re.search(r'music\.php\?pid=(\d+)"[^>]*>([^<]+)</a>', row)
        if not film or not song:
            continue
        when = re.search(r"<b>([^<]+)</b>", row)
        year = re.match(r"(\d{4})", when.group(1)) if when else None
        cred = re.search(r"</div><h6>(.*?)</h6>", row, re.S)
        s = {"key": song.group(1), "title": _song_title(song.group(2)),
             "film": {"key": film.group(1), "title": _text(film.group(2)), "language": film.group(3).strip(),
                      "year": int(year.group(1)) if year else None,
                      "unreleased": bool(when and "unreleased" in when.group(1).lower())},
             **_credits(_text(cred.group(1)) if cred else "")}
        in_hits = hits_at and m.start() > hits_at.start() and (not list_at or m.start() < list_at.start())
        (hits if in_hits else songs).append(s)
    return {"hits": hits, "songs": songs}


def parse_film(page: str) -> dict:
    """The film (title, year, language) and its full song list from a details.php page."""
    head = re.search(r"Film songs in film </h5><h2 class='inline'>([^<]+)</h2><h5 class='inline'>\s*\(([^)]*)\)", page)
    if not head:
        head = re.search(r"Film credits of </h5><h2 class='inline'>([^<]+)</h2><h5 class='inline'>\s*\(([^)]*)\)", page)
    title, meta = (_text(head.group(1)), head.group(2)) if head else (None, "")
    lang, _, when = (x.strip() for x in meta.partition(" - "))
    year = re.match(r"(\d{4})", when)
    songs = []
    for row in FILM_ROW.findall(page):
        song = re.search(r'music\.php\?pid=(\d+)"[^>]*>\s*<h4[^>]*>([^<]+)</h4>', row)
        if not song:
            continue
        songs.append({"key": song.group(1), "title": _song_title(song.group(2)),
                      **_credits(_text(row[song.end():]))})
    return {"title": title, "language": lang or None, "year": int(year.group(1)) if year else None,
            "unreleased": "unreleased" in when.lower(), "songs": songs}


def extract(ctx) -> None:
    store, raw = ctx.store, ctx.raw_page_id
    maestro = store.maestro_entity()

    def claim(eid, field, value=None, ref=None):
        store.upsert_claim(eid, field, value=value, ref_entity_id=ref, source_id=SOURCE,
                           extractor=EXTRACTOR, extractor_version="1", raw_page_id=raw)

    def person(name: str) -> int:
        if names_maestro(store, name):
            claim(maestro, "xref", f"name:{name}")
            return maestro
        pid = store.find_or_create_by_xref("person", SOURCE, f"name:{name}", name)
        claim(pid, "name", name)
        return pid

    def film_entity(f: dict) -> int:
        fid = store.find_or_create_by_xref("container", SOURCE, f["key"], f["title"])
        claim(fid, "title", f["title"])
        if f.get("year"):
            claim(fid, "year", f["year"])
        if f.get("language"):
            claim(fid, "language", f["language"])
        if f.get("unreleased"):
            claim(fid, "release_status", "unreleased")
        return fid

    def song_entity(s: dict, fid: int, f: dict) -> None:
        sid = store.find_or_create_by_xref("song", SOURCE, s["key"], s["title"])
        claim(sid, "title", s["title"])
        claim(sid, "part_of", {}, ref=fid)
        mine = False
        for role, key in (("singer", "singers"), ("composer", "composers"), ("lyricist", "lyricists")):
            for name in s[key]:
                pid = person(name)
                claim(sid, "credit", {"role": role}, ref=pid)
                mine = mine or (pid == maestro and role in store.pack.data["roles"]["in_scope"])
        for name in s["actors"]:
            claim(sid, "on_screen", ref=person(name))
        if mine and (f.get("year") or f.get("unreleased")):
            store.upsert_claim(sid, "tier", value="C" if f.get("unreleased") else "A", source_id="claude",
                               kind="decided", extractor=EXTRACTOR)

    if "artist.php" in ctx.page.url:
        # An artist's profile without a film-records page (Nusrat, Rahat): queue the films it links.
        for key in dict.fromkeys(re.findall(r'details\.php\?pid=(\d+)', ctx.page.text)):
            ctx.enqueue(f"https://pakmag.net/film/details.php?pid={key}", EXTRACTOR, "spine")
        return

    if "details.php" in ctx.page.url:
        data = parse_film(ctx.page.text)
        roles = store.pack.data["roles"]["in_scope"]
        keys = {"singer": "singers", "composer": "composers", "lyricist": "lyricists"}
        if not any(names_maestro(store, n) for s in data["songs"] for r, k in keys.items() if r in roles for n in s[k]):
            return  # a film the profile links that has no song of the maestro's
        key = re.search(r"pid=(\d+)", ctx.page.url).group(1)
        f = {"key": key, "title": data["title"] or key, "year": data["year"], "language": data["language"],
             "unreleased": data["unreleased"]}
        fid = film_entity(f)
        claim(fid, "song_count", len(data["songs"]))
        for s in data["songs"]:
            song_entity(s, fid, f)
        return

    data = parse_artist(ctx.page.text)
    for s in data["songs"]:
        song_entity(s, film_entity(s["film"]), s["film"])
    for s in data["hits"]:
        record_mention(ctx, SOURCE, "pakmag_hit", s["title"], strength=1, cap=0.8,
                       note="Pakistan Film Magazine: one of the artist's super hit songs",
                       year=s["film"]["year"], container=s["film"]["title"], extractor=EXTRACTOR,
                       url=f"https://pakmag.net/film/music.php?pid={s['key']}")
