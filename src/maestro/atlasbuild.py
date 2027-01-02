"""The atlas build (`maestro-explore --atlas`): one small atlas file for the first view and shards for the rest,
from every canon and register snapshot the site publishes, plus the observations the review gate reads.

Writes under `<out>/canon/atlas/`:

- `atlas.json`: the lexicons (places, genres, waves, industries), per place, genre and wave the films and songs
  they hold (by register, canon and decade), the canons and registers with their counts and playable coverage,
  the shelves, the approved observations, and the list of shards with their sizes.
- `canon/<slug>.json`: each tiered song's place, genres and waves, and each container's tags.
- `films/<register>-<decade>.json`: each register film's tags, its free image (Commons, with credit) and a
  whole film to watch where one may be embedded; `films/<register>-<decade>-about.json` the film page's
  credits (other titles, director, music, lyrics, writer, cast, banner, remakes, Wikipedia article, the song
  file that lists its songs). No IMDb ids.
- `lenses/<lens>.json`: film teams, banners and languages per register (`films`), ragas, lyric words (aggregate waves only), gems (the tags visitors see), one-hit
  wonders, reported copied tunes (citations only; computed matches stay private) and playable coverage.
- `observations.json`: every observation the templates produce, each with its evidence, guardrail values,
  the view it links to and its status (`candidate` until the user keeps it; `user` decisions in
  `maestros/atlas/observations.tsv` win and survive rebuilds).

Reused songs count once: register song counts use each film's new songs, and canon songs are units.
Nothing here is specific to one maestro.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import re
import unicodedata
import urllib.parse
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from maestro import atlas as A
from maestro.gemfacts import read_fixes, read_names, settle
from maestro.resolve import fold, skeleton

OUT = Path("canon/atlas")
DECISIONS = Path("maestros/atlas/observations.tsv")
TUNE_SOURCES = Path("maestros/hindi-films/lexicon/tune_sources.tsv")
# where a reported source tune comes from (the `origin` column of a tune_sources table)
TUNE_ORIGINS = {"western": "Western pop", "latin": "Latin and Caribbean", "mideast": "Middle East and Mediterranean",
                "asian": "East and Southeast Asian", "pakistani": "Pakistani", "folk": "Folk and traditional",
                "classical": "Classical and film scores"}
ONE_HIT = Path("maestros/atlas/one-hit-wonders.csv")
GEM_FIXES = Path("maestros/atlas/gem_fixes.tsv")  # the gem audit's corrections, each with its source
GEM_NAMES = Path("maestros/atlas/gem_names.tsv")  # one spelling for each person a gem credits
TITLE_WINDOWS = Path("maestros/atlas/lexicon/title_windows.tsv")  # the window of the ride a title asks for
TITLE_SCENES = Path("maestros/atlas/lexicon/title_scenes.tsv")  # what words in a title say of the scene
NETWORK = Path("maestros/atlas/network.tsv")  # register<TAB>centre: registers whose people network the atlas shows
NETWORK_SAMPLES = 300  # betweenness sources sampled per register

# guardrails: an observation needs at least this much evidence, and an effect at least this large
MIN_FILMS = 100        # films in a decade before a share is read
MIN_SONGS = 50         # songs in a decade (or a canon) before a share is read
MIN_SHARE = 0.20       # a "most of" claim needs a share at least this large ...
MIN_LEAD = 1.5         # ... and this many times the runner-up
MIN_SWING = 0.05       # rise and fade: at least five points up, then down
MIN_GENRE_SONGS = 20   # a genre's first and last songs, its share in an outlier
MIN_PEERS = 5          # canons of one industry before one is called an outlier
MIN_RATIO = 2.0        # an outlier's share against its peers' mean
MIN_COUNT = 5          # a count worth stating (copied tunes by composer, one-hit wonders by decade)


def _dump(path: Path, data: Any) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str)
    path.write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def _gz(path: Path) -> int:
    return len(gzip.compress(path.read_bytes(), 9))


def _dec(y: Any) -> str:
    return f"{y // 10 * 10}s" if isinstance(y, int) else "undated"


def _ids(entries: list[dict[str, Any]]) -> list[str]:
    return [e["id"] for e in entries]


def _bump(d: dict, *keys: str, n: int = 1) -> None:
    for k in keys[:-1]:
        d = d.setdefault(k, {})
    d[keys[-1]] = d.get(keys[-1], 0) + n


def _pct(x: float) -> str:
    return f"{round(100 * x)}%"


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    return list(csv.DictReader(lines, delimiter="\t" if lines and "\t" in lines[0] else ","))


# ---- registers -------------------------------------------------------------------

def _images_by_subject(rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    """The image a subject shows: its accepted poster, else a still, else a frame of the film, else its first
    accepted image."""
    from maestro.images import ROLE_RANK, file_page, thumb_url

    def rank(role):
        return ROLE_RANK.get(role or "", len(ROLE_RANK))

    out: dict[str, dict[str, str]] = {}
    for r in rows:
        if r.get("status") != "accepted":
            continue
        cur = out.get(r["subject"])
        if cur and rank(r.get("role")) >= rank(cur.get("role")):
            continue
        out[r["subject"]] = {"role": r.get("role", ""), "thumb": thumb_url(r["file"], 250),
                             "page": file_page(r["file"]), "credit": r.get("credit_line", "")}
    return out


def _film_media(rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    """A film to watch inside the site, per Wikidata id: every row the site lets us embed (Amitabh, 12 Dec 2026),
    those with known rights first (Commons, then archive.org, then YouTube), then YouTube and archive.org uploads
    whose rights are not confirmed (the page names the source and uploader); a YouTube trailer or clip only when
    there is no whole film (`clip`)."""
    kinds = {"commons_video": 0, "internet_archive": 1, "youtube": 2}
    unconfirmed = {"youtube": 3, "internet_archive": 4}

    def rank(r):
        k = r.get("kind", "")
        return unconfirmed.get(k, 5) if r.get("rights") == "unconfirmed" else kinds.get(k, 5)

    out: dict[str, dict[str, str]] = {}
    for r in sorted(rows, key=rank):
        if r.get("status") not in ("playable", "clip") or not r.get("embed"):
            continue
        cur = out.get(r["subject"])
        if cur and not (cur.get("clip") and r["status"] == "playable"):
            continue
        rec = {"kind": r["kind"], "embed": r["embed"], "basis": r.get("basis", "")}
        for k in ("rights", "source", "channel"):
            if r.get(k):
                rec[k] = r[k]
        if r["status"] == "clip":
            rec["clip"] = True
        out[r["subject"]] = rec
    return out


ABOUT_FIELDS = (("alt", "a"), ("dir", "d"), ("md", "m"), ("lyr", "l"), ("wri", "wr"), ("banner", "b"), ("lang", "lg"))


def film_about(f: dict[str, Any]) -> dict[str, Any]:
    """The film page's credits for one register film (compact keys; empty fields left out)."""
    rec: dict[str, Any] = {"id": f["id"]}
    if f.get("title_hi"):
        rec["h"] = f["title_hi"]
    for src, key in ABOUT_FIELDS:
        v = [x for x in f.get(src) or [] if x and x != "Others"]
        if v:
            rec[key] = list(dict.fromkeys(v))[:3] if src == "banner" else list(dict.fromkeys(v))
    if f.get("cast"):
        rec["c"] = f["cast"][:8]
    remakes = [r.get("label") for r in f.get("remade_as") or [] if r.get("label") and not re.fullmatch(r"Q\d+", r["label"])]
    if remakes:
        rec["r"] = remakes
    if f.get("wikipedia"):
        rec["wp"] = f["wikipedia"]
    if f.get("hfgk"):
        rec["hf"] = f["hfgk"]
    if f.get("song_file"):
        rec["sf"] = f["song_file"]
    for src, key in (("reused_songs", "ru"), ("soundtrack_songs", "st")):
        if isinstance(f.get(src), int) and f[src]:
            rec[key] = f[src]
    return rec


def build_register(at: A.Atlas, snap: dict[str, Any], industry: str, images: dict[str, Any],
                   media: dict[str, Any]) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Tag a register's films; return its shards (by decade) and its counts."""
    A.tag_register(at, snap, industry)
    shards: dict[str, list[dict[str, Any]]] = {}
    agg: dict[str, Any] = {"films": {}, "songs": {}, "with_songs": {}, "with_genre": {}, "place": {}, "genre": {},
                           "wave": {}, "images": 0, "watch": 0}
    for f in snap.get("films", []):
        t = f["atlas"]
        y = f.get("year") if isinstance(f.get("year"), int) else None
        if not t["place"]:
            pid = at.industry_place(industry, y)
            t["place"] = [{"id": pid, "src": "industry"}] if pid else []
        d = _dec(y)
        new = f.get("new_songs") if isinstance(f.get("new_songs"), int) else (f.get("songs") or 0)
        rec: dict[str, Any] = {"id": f["id"], "t": f.get("title") or "", "y": y, "p": _ids(t["place"]),
                               "g": _ids(t["genre"]), "w": _ids(t["wave"]), "n": new}
        if f.get("wikidata"):
            rec["q"] = f["wikidata"]
            if f["wikidata"] in images:
                rec["img"] = images[f["wikidata"]]
                agg["images"] += 1
            if f["wikidata"] in media:
                rec["watch"] = media[f["wikidata"]]
                agg["watch"] += not media[f["wikidata"]].get("clip")
        shards.setdefault(d, []).append(rec)
        _bump(agg["films"], d)
        _bump(agg["songs"], d, n=new or 0)
        if new:
            _bump(agg["with_songs"], d)
        if rec["g"]:
            _bump(agg["with_genre"], d)
        for k, key in (("place", "p"), ("genre", "g"), ("wave", "w")):
            for x in rec[key]:
                _bump(agg[k], x, d)
                # songs of a place, genre or wave: the films' new songs
                _bump(agg[k], x, "songs", n=new or 0)
    return shards, agg


# ---- art -------------------------------------------------------------------------

ART_FILMS = 12
LENS_ART = {"borrowed-tunes": "reg:hindi-films", "ragas": "reg:hindi-films", "languages": "reg:hindi-films",
            "teams": "all", "studios": "all"}


def build_art(at: A.Atlas, reg_shards: dict[str, dict[str, list[dict[str, Any]]]],
              lex_images: dict[str, dict[str, str]], canons: dict[str, dict[str, Any]] | None = None,
              reg_of: dict[str, str] | None = None) -> dict[str, Any]:
    """Pictures for every page (`art.json`): per place, genre and wave its own Commons picture where Wikidata
    names one, and the free pictures of its films (posters first, then stills, then frames; films with the most
    new songs first), rolled up to parent places and genres; the same for each decade, register and all films.
    Song genres and themes (tagged on canon songs, not films) take the films holding most of the canons' songs
    of that genre; a maestro (`maestro:<slug>`) the films holding most of their songs. Lens pages use a register's or all films' pictures (`LENS_ART`)."""
    from maestro.images import ROLE_RANK

    def up(rows: dict[str, dict[str, Any]], i: str) -> list[str]:
        out, cur = [i], rows.get(i, {}).get("parent")
        while cur and cur not in out:
            out.append(cur)
            cur = rows.get(cur, {}).get("parent")
        return out

    cands: dict[str, list[tuple]] = {}
    for slug, sh in reg_shards.items():
        for d, films in sh.items():
            for f in films:
                im = f.get("img")
                if not im:
                    continue
                key = (ROLE_RANK.get(im.get("role", ""), 3), -(f.get("n") or 0), f.get("y") or 9999, f["id"])
                item = {"r": slug, "d": d, "id": f["id"], "t": f.get("t", ""), "y": f.get("y"),
                        "thumb": im["thumb"], "credit": im.get("credit", ""), "role": im.get("role", "")}
                keys = {"all", f"reg:{slug}"} | ({f"decade:{d}"} if d != "undated" else set())
                for pid in f.get("p", []):
                    keys |= {f"place:{x}" for x in up(at.places.rows, pid)}
                for gid in f.get("g", []):
                    keys |= {f"genre:{x}" for x in up(at.genres.rows, gid)}
                keys |= {f"wave:{w}" for w in f.get("w", [])}
                for k in keys:
                    cands.setdefault(k, []).append((key, item))
    # song genres, themes and waves from the canons' songs, through each song's register film
    films_by = {(slug, f["id"]): (d, f) for slug, sh in reg_shards.items() for d, fs in sh.items() for f in fs if f.get("img")}
    song_hits: dict[str, dict[tuple[str, int], int]] = {}
    for cslug, snap in (canons or {}).items():
        conts = snap.get("containers") or {}
        for u in snap.get("units", []):
            t = u.get("atlas")
            c = conts.get(str(u.get("container"))) if t and u.get("container") is not None else None
            ca = (c or {}).get("atlas") or {}
            slug = (reg_of or {}).get(ca.get("industry") or "")
            if not slug or ca.get("register_film") is None or (slug, ca["register_film"]) not in films_by:
                continue
            keys = {f"genre:{x}" for g in _ids(t["genre"]) for x in up(at.genres.rows, g)} | {f"wave:{w}" for w in _ids(t["wave"])}
            keys.add(f"maestro:{snap.get('slug') or cslug}")
            for k in keys:
                hit = song_hits.setdefault(k, {})
                hit[(slug, ca["register_film"])] = hit.get((slug, ca["register_film"]), 0) + 1
    for k, hits in song_hits.items():
        if k in cands:  # films tagged with it directly come first
            continue
        for (slug, fid), n in hits.items():
            d, f = films_by[(slug, fid)]
            im = f["img"]
            cands.setdefault(k, []).append(((ROLE_RANK.get(im.get("role", ""), 3), -n, -(f.get("n") or 0), f["id"]),
                                            {"r": slug, "d": d, "id": f["id"], "t": f.get("t", ""), "y": f.get("y"),
                                             "thumb": im["thumb"], "credit": im.get("credit", ""), "role": im.get("role", "")}))
    out: dict[str, Any] = {}
    for k, xs in cands.items():
        xs.sort(key=lambda x: x[0])
        out[k] = {"films": [x[1] for x in xs[:ART_FILMS]]}
    lex = {"place": at.places.rows, "genre": at.genres.rows, "wave": at.waves}
    for kind, rows in lex.items():
        for i, r in rows.items():
            q = r.get("wikidata")
            if q and q in lex_images:
                out.setdefault(f"{kind}:{i}", {"films": []})["img"] = lex_images[q]
    for lens, key in LENS_ART.items():
        if key in out:
            out[f"lens:{lens}"] = out[key]
    return out


# ---- sound ---------------------------------------------------------------------

SOUND_CLIPS = 6
LENS_SOUND = {"ragas": "raga", "borrowed-tunes": "reg:hindi-films", "languages": "reg:hindi-films",
              "teams": "reg:hindi-films", "studios": "reg:hindi-films"}


YEAR_PICS = 4
YEAR_TOP = 3


def build_years(reg_shards: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    """The year-by-year index the waves page plays (`years.json`): per register and release year, how many films,
    how many in each wave, the films with most new songs (`top`) and up to four with a free picture (`pics`,
    posters first). Undated films are left out."""
    from maestro.images import ROLE_RANK

    out: dict[str, dict[str, Any]] = {}
    for slug, sh in reg_shards.items():
        years: dict[str, Any] = {}
        by: dict[int, list[tuple[str, dict[str, Any]]]] = {}
        for d, films in sh.items():
            for f in films:
                if isinstance(f.get("y"), int):
                    by.setdefault(f["y"], []).append((d, f))
        for y, rows in sorted(by.items()):
            waves: dict[str, int] = {}
            for _, f in rows:
                for w in f.get("w", []):
                    waves[w] = waves.get(w, 0) + 1
            top = sorted((r for r in rows if r[1].get("n")), key=lambda r: (-r[1]["n"], r[1]["id"]))[:YEAR_TOP]
            pics = sorted((r for r in rows if r[1].get("img")),
                          key=lambda r: (ROLE_RANK.get(r[1]["img"].get("role", ""), 3), -(r[1].get("n") or 0), r[1]["id"]))[:YEAR_PICS]
            years[str(y)] = {"n": len(rows), "w": waves,
                             "top": [{"d": d, "id": f["id"], "t": f.get("t", ""), "n": f["n"]} for d, f in top],
                             "pics": [{"d": d, "id": f["id"], "t": f.get("t", ""), "thumb": f["img"]["thumb"],
                                       "credit": f["img"].get("credit", "")} for d, f in pics]}
        out[slug] = years
    return out


def build_sound(at: A.Atlas, snaps: dict[str, dict[str, Any]], shards: dict[str, dict[str, Any]],
                rows: list[dict[str, str]], names: dict[str, str]) -> dict[str, Any]:
    """Clips for the pages (`sound.json`): the canons' song recordings on the Internet Archive (the recordings
    ledger), each under the places, genres (with their parents), waves, decade, raga and maestro its song is
    tagged with, the best-known songs first (reach), at most `SOUND_CLIPS` a page. The site streams a short
    stretch from archive.org when a visitor turns sound on; nothing is copied."""
    def up(table: dict[str, dict[str, Any]], i: str) -> list[str]:
        out, cur = [i], table.get(i, {}).get("parent")
        while cur and cur not in out:
            out.append(cur)
            cur = table.get(cur, {}).get("parent")
        return out

    units = {slug: {str(u["id"]): u for u in snap.get("units", [])} for slug, snap in snaps.items()}
    cands: dict[str, list[tuple]] = {}
    for r in rows:
        slug, u = r.get("maestro"), units.get(r.get("maestro"), {}).get(str(r.get("unit")))
        if not u or not r.get("identifier") or not r.get("file"):
            continue
        conts = snaps[slug].get("containers") or {}
        c = conts.get(str(u.get("container"))) or {}
        y = u.get("year") if isinstance(u.get("year"), int) else c.get("year") if isinstance(c.get("year"), int) else None
        tags = (shards.get(slug) or {}).get("units", {}).get(str(u["id"])) or [[], [], []]
        ragas = [x["n"] for x in u.get("styles") or [] if x.get("st") in ("confirmed", "sourced")]
        item = {"a": f"https://archive.org/download/{urllib.parse.quote(r['identifier'])}/{urllib.parse.quote(r['file'])}",
                "p": r.get("page") or f"https://archive.org/details/{r['identifier']}", "t": u.get("title") or r.get("title", ""),
                "m": names.get(slug, slug), "s": slug, "f": c.get("title") or "", "y": y}
        if ragas:
            item["r"] = ragas[0]
        keys = {"all", f"maestro:{slug}"} | ({f"decade:{_dec(y)}"} if y else set())
        keys |= {f"place:{x}" for pid in tags[0] for x in up(at.places.rows, pid)}
        keys |= {f"genre:{x}" for gid in tags[1] for x in up(at.genres.rows, gid)}
        keys |= {f"wave:{w}" for w in tags[2]}
        keys |= {f"raga:{x}" for x in ragas} | ({"raga"} if ragas else set())
        reg = at.industries.get((shards.get(slug) or {}).get("industry") or "", {}).get("register")
        if reg:
            keys.add(f"reg:{reg}")
        reach = (u.get("pop") or {}).get("reach") or 0
        for k in keys:
            cands.setdefault(k, []).append((-reach, item["t"], item))
    out: dict[str, Any] = {}
    for k, xs in cands.items():
        xs.sort(key=lambda x: (x[0], x[1]))
        out[k] = [x[2] for x in xs[:SOUND_CLIPS]]
    for lens, key in LENS_SOUND.items():
        if key in out:
            out[f"lens:{lens}"] = out[key]
    return out


# ---- canons ----------------------------------------------------------------------

def build_canon(at: A.Atlas, snap: dict[str, Any], regs: dict[str, A.RegisterIndex], entry: dict[str, Any] | None
                ) -> tuple[dict[str, Any], dict[str, Any]]:
    """Tag a canon; return its shard and its counts (songs by decade per place, genre and wave; years per genre)."""
    home = A.home_of(at, entry)
    ind = A.home_industry(at, home)
    A.tag_canon(at, snap, ind or "bollywood", regs, home)
    conts = snap.get("containers") or {}
    units: dict[str, list[list[str]]] = {}
    agg: dict[str, Any] = {"industry": ind, "home": home, "songs": {}, "film": 0, "place": {}, "genre": {},
                           "wave": {}, "years": {}, "ragas": {}}
    for u in snap.get("units", []):
        t = u.get("atlas")
        if not t:
            continue
        c = conts.get(str(u.get("container"))) if u.get("container") is not None else None
        y = A._unit_year(u, c)
        d = _dec(y)
        units[str(u["id"])] = [_ids(t["place"]), _ids(t["genre"]), _ids(t["wave"])]
        _bump(agg["songs"], d)
        agg["film"] += bool(t["film"])
        for k in ("place", "genre", "wave"):
            for x in _ids(t[k]):
                _bump(agg[k], x, d)
        if isinstance(y, int):
            for g in _ids(t["genre"]):
                lo, hi = agg["years"].get(g, (y, y))
                agg["years"][g] = (min(lo, y), max(hi, y))
        for s in u.get("styles") or []:
            if s.get("st") in ("confirmed", "sourced") and s.get("n"):
                _bump(agg["ragas"], s["n"], d)
    if not agg["film"]:  # a canon with no film song belongs to no film industry (Ravi Shankar is not Hindi cinema)
        ind = agg["industry"] = None
    containers = {cid: {"film": c["atlas"]["film"], "industry": c["atlas"].get("industry"),
                        "p": _ids(c["atlas"]["place"]), "g": _ids(c["atlas"]["genre"]), "w": _ids(c["atlas"]["wave"])}
                  for cid, c in conts.items() if c.get("atlas")}
    shard = {"format": "maestro-atlas-canon/1", "slug": (snap.get("maestro") or {}).get("slug"),
             "industry": ind, "units": units, "containers": containers}
    return shard, agg


# ---- lenses ----------------------------------------------------------------------

def _gem_media(u: dict[str, Any]) -> dict[str, str]:
    """A gem's ways to hear it: a free Internet Archive recording (`a` streamable file, `ap` its page, `e` its
    embed), else a YouTube video that may be embedded (`e`), and the watch link (`v`). Links only."""
    out: dict[str, str] = {}
    for m in u.get("media") or []:
        if m.get("site") == "Internet Archive" and m.get("embed") and "a" not in out:
            mt = re.match(r"^https://archive\.org/embed/(.+)$", m["embed"])
            if mt and "/" in mt.group(1):
                out.update({"a": "https://archive.org/download/" + mt.group(1), "ap": m.get("url") or "", "e": m["embed"]})
        elif m.get("kind") == "watch" and m.get("site") == "YouTube":
            out.setdefault("v", m.get("url") or "")
            if m.get("embed") and "e" not in out:
                out["e"] = m["embed"]
    return {k: v for k, v in out.items() if v}


def gem_videos() -> dict[str, dict[str, str]]:
    """Every video of the YouTube ledger that YouTube still has: its watch link, and its privacy-enhanced embed when
    it may be embedded (`maestro-media youtube`). A gem fix may name one of them."""
    from maestro import media as M

    out = {}
    for vid, r in M.read_youtube().items():
        if r.get("found") == "yes":
            ok, _ = M.yt_verdict(r)
            out[vid] = {"v": f"https://www.youtube.com/watch?v={vid}", **({"e": M.nocookie(vid)} if ok else {})}
    return out


def _gem_ragas(u: dict[str, Any]) -> list[str]:
    """The ragas a source or the user names for a song, the surest first (confirmed, then by how many sources
    agree); a raga only inferred, or one whose sources share nothing, is left out."""
    if u.get("style_disputed"):
        return []
    rows = [s for s in u.get("styles") or [] if s.get("st") in ("confirmed", "sourced")]
    return [s["n"] for s in sorted(rows, key=lambda s: (s["st"] != "confirmed", -len(s.get("src") or [])))]


HOURS = ("sunrise", "dawn", "morning", "noon", "gold", "dusk", "moon", "night")
AIRS = ("clear", "rain", "overcast", "mist", "breeze", "spring")
SCENES = ("sea", "river", "hills", "flowers", "village", "town", "farm", "mustard", "desert", "prairie", "forest",
          "temple", "taj", "bombay", "sky")


def _fold_word(w: str) -> str:
    """One key for a romanised word's spellings: Raat = Rat, Chaandni = Chandni, Hawa = Hava, Neend = Nind."""
    w = "".join(ch for ch in unicodedata.normalize("NFD", w.lower()) if "a" <= ch <= "z").replace("w", "v")
    return re.sub(r"(.)\1+", r"\1", w.replace("ee", "i").replace("oo", "u"))


WINDOWS = ("home", "jet", "road", "taxi")


def title_rules(path: Path = TITLE_SCENES) -> list[tuple[list[tuple[bool, list[str]]], dict[str, str]]]:
    """The rows of `title_scenes.tsv` as ([(whole title?, folded words)], {t: hour, x: air, at: place}), and those of
    `title_windows.tsv` with {w: window}."""
    out = []
    for r in _rows(path):
        got = {k: (r.get(c) or "").strip() for k, c in (("t", "hour"), ("x", "air"), ("at", "place"), ("w", "window"))}
        for k, allowed in (("t", HOURS), ("x", AIRS), ("at", SCENES), ("w", WINDOWS)):
            if got[k] and got[k] != "-" and got[k] not in allowed:
                raise ValueError(f"{path}: {got[k]!r} in {r['pattern']!r} is not one of {', '.join(allowed)}")
        pats = [(p.startswith("="), [_fold_word(w) + ("*" if w.endswith("*") else "") for w in p.lstrip("=").split()])
                for p in r["pattern"].split("|")]
        out.append((pats, {k: v for k, v in got.items() if v}))
    return out


def title_scene(title: str, rules: list[tuple[list[tuple[bool, list[str]]], dict[str, str]]]) -> dict[str, Any]:
    """What a title says of its scene: hour `t`, air `x`, place `at` and the title's words that say so, `q`."""
    words = [(w, _fold_word(w)) for w in re.findall(r"[^\W\d_]+", title or "")]
    words = [(w, f) for w, f in words if f]
    out: dict[str, Any] = {}
    said: list[tuple[int, str]] = []
    for pats, gives in rules:
        new = {k: v for k, v in gives.items() if k not in out}
        if not new:
            continue
        for whole, pat in pats:
            n = len(pat)
            i = next((i for i in range(len(words) - n + 1) if all(
                f.startswith(p[:-1]) if p.endswith("*") else f == p for p, (_, f) in zip(pat, words[i:i + n]))), None)
            if i is None or (whole and n != len(words)):
                continue
            out.update(new)
            if any(v != "-" for v in new.values()):
                said.append((i, " ".join(w for w, _ in words[i:i + n])))
            break
    out = {k: v for k, v in out.items() if v != "-"}
    if out:
        out["q"] = [q for _, q in sorted(dict.fromkeys(said))]
    return out


_CREW = re.compile(r"^(?:others?|and others|chorus|group|(?:fe)?male voice|unknown|not known)$", re.I)
_JOINT = re.compile(r"\s*(?:,|;|&|=|:|\bfeat(?:uring)?\b\.?|\bft\b\.?|\bwith\b|\band\b|\bet\b|\by\b|\bcon\b)\s*", re.I)


def known_names(snaps: dict[str, dict[str, Any]]) -> dict[str, str]:
    """Every canon maestro's name by each folded spelling of it, leaving out a spelling two of them share."""
    out: dict[str, set[str]] = {}
    for snap in snaps.values():
        m = snap.get("maestro") or {}
        for n in [m.get("name"), *(m.get("variants") or [])]:
            if n and fold(n):
                out.setdefault(fold(n), set()).add(m["name"])
    return {k: next(iter(v)) for k, v in out.items() if len(v) == 1}


def gem_credits(u: dict[str, Any], people: dict[str, Any], known: dict[str, str]) -> dict[str, Any]:
    """Everyone a song credits: `by` its singers, `more` when unnamed others or a chorus sing too, `cm` who composed
    it and `ly` who wrote the words. Where only a release database holds the song, it files each canon's songs under
    that maestro alone, so the partners every one of its releases names ("Geeta Dutt & Mohammed Rafi") join them."""
    def name(n: str) -> str:
        return known.get(fold(n), n)

    roles: dict[str, list[str]] = {}
    more = False
    for role, ids in (u.get("credits") or {}).items():
        roles[role] = [(people.get(str(i)) or {}).get("name") for i in ids]
    for x in u.get("credits_unlinked") or []:
        roles.setdefault(x.get("role") or "", []).append(x.get("name"))
    for role, ns in roles.items():
        more = more or (role == "singer" and any(n and _CREW.match(n) for n in ns))
        roles[role] = list(dict.fromkeys(name(n) for n in ns if n and not _CREW.match(n)))
    by = roles.get("singer") or roles.get("instrumentalist") or []
    cm = roles.get("composer") or roles.get("songwriter") or []
    ly = roles.get("lyricist") or []
    if len(by) == 1 and set(u.get("lineages") or []) <= {"musicbrainz", "discogs"}:
        lists = [[name(n) for n in _JOINT.split(a) if n.strip()] for a in u.get("artist_credit") or []]
        if lists and all(by[0] in x for x in lists):
            by = by + [n for n in dict.fromkeys(lists[0]) if n not in by + cm + ly and not _CREW.match(n)
                       and all(n in x for x in lists)]
    out: dict[str, Any] = {k: v for k, v in (("by", by), ("cm", cm), ("ly", ly)) if v}
    if more:
        out["more"] = True
    return out


def gem_lens(tags: list[dict[str, Any]], snaps: dict[str, dict[str, Any]], shards: dict[str, dict[str, Any]],
             reg_films: dict[str, dict[int, dict[str, Any]]] | None = None, scenes: Any = (), known: dict[str, str] | None = None,
             reg_songs: dict[str, dict[int, list[dict[str, Any]]]] | None = None, fixes: Any = None, spelt: Any = None, windows: Any = (),
             videos: dict[str, dict[str, str]] | None = None) -> dict[str, Any]:
    """The gem tags visitors see, each with its song's tags, whether it is a rare gem (low popularity), its
    container and how to hear it. A register song's tag (`maestro` = the register slug) takes its film's tags
    from `reg_films` ({register: {film id: film shard row}}) and carries `reg`, `film` and `decade` for its film page.
    Every song names all its singers (`by`), composers and lyricists (`gem_credits`), in the canons' own spelling.
    A raga-based song names its ragas (`r`); `ragas` gives each one's traditional time, season and mood. What a
    title says of its scene (`title_scene`, with the rules `scenes`) is `s`; the window its title, else its
    film's (`c`), asks for (rules `windows`) is `o`. A register song takes its composers and
    lyricists from its own row in `reg_songs` ({register: {film id: song rows}}). `gemfacts.settle` joins the tags of
    one song (`j`) and gives them the same facts, the audit's corrections (`fixes`, `spelt`) last; a fix may name a
    video of `videos` (`gem_videos`), the YouTube ledger's videos, that no tag holds."""
    out = []
    ragas: dict[str, Any] = {}
    known = known_names(snaps) if known is None else known
    for t in tags:
        slug, uid = t.get("maestro"), str(t.get("unit"))
        if reg_films and slug in reg_films:
            f = reg_films[slug].get(t.get("film")) if isinstance(t.get("film"), int) else None
            y = t.get("year") if isinstance(t.get("year"), int) else (f or {}).get("y")
            g = {"canon": slug, "unit": t.get("unit"), "title": t.get("title"), "year": y, "rare": False,
                 "p": (f or {}).get("p") or [], "g": (f or {}).get("g") or [], "w": (f or {}).get("w") or [],
                 "reg": slug, "c": t.get("container") or (f or {}).get("t") or "", "by": [known.get(fold(n), n) for n in t.get("singers") or [] if not _CREW.match(n)]}
            if any(_CREW.match(n) for n in t.get("singers") or []):
                g["more"] = True
            song = next((x for x in ((reg_songs or {}).get(slug) or {}).get(t.get("film"), []) if x.get("id") == t.get("unit")), {})
            for k, col in (("cm", "m"), ("ly", "l")):
                if ns := [known.get(fold(n), n) for n in song.get(col) or [] if not _CREW.match(n)]:
                    g[k] = ns
            if f:
                g.update({"film": f["id"], "decade": _dec(f.get("y") if isinstance(f.get("y"), int) else None)})
            out.append(g)
            continue
        snap = snaps.get(slug)
        if not snap:
            continue
        u = next((x for x in snap["units"] if str(x["id"]) == uid), None)
        if not u:
            continue
        p, g, w = (shards[slug]["units"].get(uid) or [[], [], []])
        c = (snap.get("containers") or {}).get(str(u.get("container"))) or {}
        pop = u.get("pop") or {}
        row = {"canon": slug, "unit": u["id"], "title": u.get("title"), "year": u.get("year"),
               "rare": bool(pop.get("low")), "p": p, "g": g, "w": w}
        if c.get("title"):
            row["c"] = c["title"]
        if isinstance(pop.get("reach"), (int, float)):
            row["reach"] = round(pop["reach"])
        row.update(gem_credits(u, snap.get("people") or {}, known))
        row.update(_gem_media(u))
        style = snap.get("style") or {}
        if style.get("taxonomy") == "raga" and (names := _gem_ragas(u)):
            row["r"] = names
            for n in names:
                info = (style.get("table") or {}).get(n) or {}
                ragas.setdefault(n, {k: info[k] for k in ("time", "season", "mood") if info.get(k)})
        out.append(row)
    settle(out, fixes, spelt, set(known.values()), videos)
    for g in out:
        full = g.pop("full", "")
        if said := title_scene(g.get("title") or "", scenes) or title_scene(full, scenes):
            g["s"] = said
        if asks := title_scene(g.get("title") or "", windows):
            g["o"] = asks
        elif (asks := title_scene(g.get("c") or "", windows)) and asks["w"] != "road":
            g["o"] = asks | {"c": True}
    return {"format": "maestro-atlas-gems/3", "gems": out, "ragas": ragas}


def _song_key(title: str) -> str:
    """A register song title for matching a reported song: HFGK's position ("3 Ho Mahabooba", "5d Mil Gaya"),
    stray numbers ("Dheere 0.0 Dheere"), notes in brackets ("(Version I)") and words like "ho"/"o" that open a
    line are dropped."""
    k = fold(re.sub(r"\([^)]*\)?", " ", title))
    k = re.sub(r"\b\d+[a-z]?\b", " ", k)
    k = re.sub(r"^\s*(?:ho|o|oh|ae|ai|aye|e|are|arre)\s+", "", k)
    return " ".join(k.split())


def _skeleton_close(a: str, b: str) -> bool:
    """Two titles whose consonant skeletons agree over the shorter one, allowing a slip or two
    ("Dil Ne Yeh Kaha Hain" / "Hai", "Mere Rang Me" / "Mein", "Koee Yahan aha Nache")."""
    sa, sb = skeleton(a), skeleton(b)
    n = min(len(sa), len(sb))
    if n < 6:
        return False
    return SequenceMatcher(None, sa[:n + 2], sb[:n + 2]).ratio() >= 0.85 or (len(sb) >= 8 and sb in sa)


def _match_song(title: str, film_songs: list[dict[str, Any]]) -> int | None:
    """The register song a reported title names: the same opening by fold, else by consonant skeleton
    ("Mehbooba Mehbooba" meets HFGK's "Mahabooba, Mahabooba, Gulashan Men")."""
    key = _song_key(title)
    if not key:
        return None
    for match in (lambda a, b: a.startswith(b) or b.startswith(a),
                  lambda a, b: (sa := skeleton(a)) and (sb := skeleton(b)) and len(min(sa, sb, key=len)) >= 4
                  and (sa.startswith(sb) or sb.startswith(sa)),
                  _skeleton_close):
        for s in film_songs:
            sk = _song_key(s.get("t") or "")
            if sk and match(sk, key):
                return s["id"]
    return None


def tune_lens(rows: list[dict[str, str]], reg: dict[str, Any], songs: dict[int, list[dict[str, Any]]]
              ) -> dict[str, Any]:
    """Reported copied tunes (each with its citations), matched to the register's film and song where they can be."""
    idx = A.RegisterIndex(reg, "bollywood")
    out = []
    for r in rows:
        year = int(r["year"]) if (r.get("year") or "").isdigit() else None
        f = idx.find(r.get("film") or "", year)
        song = None
        if f:
            song = _match_song(r.get("song") or "", songs.get(f["id"], []))
        out.append({"song": r.get("song"), "film": r.get("film"), "year": year, "composer": r.get("composer"),
                    "source_song": r.get("source_song"), "source_artist": r.get("source_artist"),
                    "source_year": int(r["source_year"]) if (r.get("source_year") or "").isdigit() else None,
                    "cited_by": [x for x in re.split(r"[\s|]+", r.get("cited_by") or "") if x],
                    "origin": (r.get("origin") or "").strip() or None,
                    "register_film": f["id"] if f else None, "register_song": song, "status": "reported"})
    composers: dict[str, dict[str, int]] = {}
    for t in out:
        if t["composer"]:
            by = composers.setdefault(t["composer"], {})
            by[t["origin"] or "unknown"] = by.get(t["origin"] or "unknown", 0) + 1
    return {"format": "maestro-atlas-tunes/1",
            "about": "Songs reported as copying an earlier tune, with the pages that report it. A report is not "
                     "proof. Matches computed from audio are not published.",
            "origins": TUNE_ORIGINS, "composers": composers, "tunes": out}


def _banner_key(name: str) -> str:
    """'R K Films, Bombay' and 'R. K. Films' are one banner: the part before a comma, letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", name.split(",")[0].lower())


def films_lens(regs: dict[str, dict[str, Any]], songs: dict[str, dict[int, list[dict[str, Any]]]] | None = None,
               top: int = 40) -> dict[str, Any]:
    """Per register: the composer and lyricist teams with the most films (from each song's own credits, so a
    film's score composer is not paired with its songwriters; one film counts once per team), the banners with
    the most films and the films by language, each by decade."""
    out: dict[str, Any] = {"format": "maestro-atlas-films-lens/1", "registers": {}}
    skip = {"", "Others", "Unknown", "Traditional", "traditional"}
    for slug, snap in regs.items():
        teams: dict[tuple[str, str], dict[str, int]] = {}
        banners: dict[str, dict[str, int]] = {}
        forms: dict[str, dict[str, int]] = {}
        langs: dict[str, dict[str, int]] = {}
        for f in snap.get("films", []):
            d = _dec(f.get("year") if isinstance(f.get("year"), int) else None)
            pairs = set()
            for x in ((songs or {}).get(slug) or {}).get(f["id"], []):
                if x.get("u"):  # a reused song is the earlier film's team
                    continue
                ms = [m for m in x.get("m") or [] if m not in skip]
                for m in ms:
                    for ly in x.get("l") or []:
                        if ly not in skip and ly not in ms:
                            pairs.add((m, ly))
            for pair in pairs:
                _bump(teams, pair, d)
            for b in dict.fromkeys(_banner_key(x) for x in f.get("banner") or [] if x):
                if b:
                    _bump(banners, b, d)
            for x in f.get("banner") or []:
                k = _banner_key(x)
                if k:
                    form = x.split(",")[0].strip()
                    forms.setdefault(k, {})[form] = forms.setdefault(k, {}).get(form, 0) + 1
            for lg in dict.fromkeys(f.get("lang") or []):
                _bump(langs, lg, d)
        best = lambda by: sorted(by.items(), key=lambda kv: (-sum(kv[1].values()), str(kv[0])))[:top]  # ties by name
        out["registers"][slug] = {
            "teams": [{"composer": m, "lyricist": ly, "films": by} for (m, ly), by in best(teams)],
            "banners": [{"name": max(forms[k].items(), key=lambda kv: kv[1])[0], "films": by} for k, by in best(banners)],
            "languages": [{"language": lg, "films": by} for lg, by in best(langs)],
        }
    return out


def people_lens(web: Path, index: dict[str, Any], snaps: dict[str, dict[str, Any]], names: dict[str, str],
                rows: list[dict[str, str]] | None = None) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The people lens: for each register `maestros/atlas/network.tsv` names, its people network (`maestro.network`,
    read with the register pack's lexicon folder) with the findings, and each canon maestro's degree from the
    register's centre, chain and partners; plus a compact graph per register for the chain finder."""
    from maestro import network as N

    rows = _rows(NETWORK) if rows is None else rows
    files = {r["slug"]: r["file"] for r in index.get("registers", [])}
    out: dict[str, Any] = {"format": "maestro-atlas-people/1", "registers": {}}
    graphs: dict[str, Any] = {}
    for row in rows:
        slug, centre = row.get("register", ""), row.get("centre", "")
        if slug not in files or not (web / files[slug]).exists():
            continue
        try:
            g, res = N.build(web / files[slug], Path("maestros") / slug / "lexicon", centre, samples=NETWORK_SAMPLES)
        except ValueError:  # the centre is not in this register (a register without that person)
            continue
        res["canons"] = {}
        for c in snaps:
            k = N.find(g, names.get(c, ""))
            if k:
                res["canons"][c] = N.person_summary(g, k, centre)
        res["graph"] = f"canon/atlas/lenses/people-{slug}-graph.json"
        out["registers"][slug] = res
        graphs[slug] = N.compact(g)
    return (out, graphs) if out["registers"] else None


def team_faces(lens: dict[str, Any], rows: list[dict[str, str]], width: int = 120) -> dict[str, dict[str, str]]:
    """Portraits for the teams lens: a composer or lyricist whose name is exactly (folded) the label of an
    accepted Commons image of a person credited in that role (or a catalogue maestro). Names nobody matches
    keep their initials; a name two people share is left out."""
    from maestro.images import file_page, thumb_url

    key = lambda s: re.sub(r"[^a-z]", "", fold(s or ""))
    by: dict[str, list[dict[str, str]]] = {}
    for r in rows:
        if r.get("status") == "accepted" and r.get("kind") in ("person", "maestro") and r.get("file"):
            by.setdefault(key(r.get("label", "")), []).append(r)
    out: dict[str, dict[str, str]] = {}
    for reg in lens.get("registers", {}).values():
        for t in reg.get("teams", []):
            for name, role in ((t["composer"], "composer"), (t["lyricist"], "lyricist")):
                cands = [r for r in by.get(key(name), [])
                         if r["kind"] == "maestro" or role in r.get("role", "").split("+")]
                if len({r["subject"] for r in cands}) != 1:
                    continue
                r = cands[0]
                out[name] = {"thumb": thumb_url(r["file"], width), "page": file_page(r["file"]),
                             "credit": r.get("credit_line", "")}
    return out


def words_lens(words: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Each canon's rise-and-fade words (counts only, never lyric text)."""
    return {"format": "maestro-atlas-words/1",
            "canons": {slug: {"text": w.get("text"), "min_songs": w.get("min_songs"), "waves": w.get("waves", [])[:40]}
                       for slug, w in words.items()}}


# ---- observations ----------------------------------------------------------------

def _obs(template: str, key: str, text: str, view: str, evidence: dict[str, Any], guard: dict[str, Any]
         ) -> dict[str, Any]:
    oid = template + ":" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]
    return {"id": oid, "template": template, "key": key, "text": text, "view": view, "evidence": evidence,
            "guard": guard, "status": "candidate"}


def build_capitals(at: A.Atlas, cat: dict[str, Any], canon_by_qid: dict[str, str], canons: dict[str, dict[str, Any]]
                   ) -> dict[str, Any]:
    """Each music capital (places with the music_centre role): the picker's maestros whose home city it is (with
    their canon when there is one), the music waves its maestros were active in or whose rule names the place (or
    a place it lies in), and the canons whose songs it holds."""
    P = at.places.rows
    out: dict[str, Any] = {}
    for pid, row in P.items():
        if "music_centre" not in row.get("roles", []):
            continue
        anc = {pid, *at.places.ancestors(pid)}
        maestros = [m for m in cat.get("maestros", []) if (m.get("city") == pid or
                                                            at.places.index.get(A._key(m.get("city") or "")) == pid)]
        waves: dict[str, dict[str, Any]] = {}
        for w, wr in at.waves.items():
            if wr["industry"] != A.MUSIC:
                continue
            named = any(name == "place" and anc & {v.strip() for v in value.split(",")}
                        for alt in A.parse_rule(wr["rule"]) for name, value in alt)
            if named:
                waves[w] = {"rule": True, "maestros": 0}
        for m in maestros:
            for w in m.get("waves") or []:
                waves.setdefault(w, {"rule": False, "maestros": 0})["maestros"] += 1
        out[pid] = {
            "maestros": [{"name": m["name"], "wikidata": m.get("wikidata"), "canon": canon_by_qid.get(m.get("wikidata")),
                          "genre": m.get("atlas_genre") or m.get("genre"), "roles": m.get("roles") or []}
                         for m in sorted(maestros, key=lambda m: m["name"])],
            "waves": dict(sorted(waves.items(), key=lambda x: (at.waves[x[0]]["start"] or 0))),
            "canons": sorted(s for s, c in canons.items() if (c.get("home") or {}).get("city") == pid),
        }
    return out



def observations(at: A.Atlas, regs: dict[str, dict[str, Any]], canons: dict[str, dict[str, Any]],
                 lenses: dict[str, Any], names: dict[str, str]) -> list[dict[str, Any]]:
    """Every observation the templates produce, each only where its guardrails hold."""
    obs: list[dict[str, Any]] = []
    P, G = at.places.rows, at.genres.rows

    def pname(i):
        return (P.get(i) or {}).get("name", i)

    def gname(i):
        return (G.get(i) or {}).get("name", i)

    for slug, r in regs.items():
        rname = names[slug]
        decs = sorted(d for d, n in r["films"].items() if d != "undated" and n >= MIN_FILMS)
        # share and rank: the city that made most of each decade's films (cities only: a country is a fallback),
        # one observation per city across the decades it leads
        leads: dict[str, list[tuple[str, int, int, list]]] = {}
        for d in decs:
            cities = {p: v.get(d, 0) for p, v in r["place"].items() if P.get(p, {}).get("kind") == "city"}
            known = sum(cities.values())
            ranked = sorted(cities.items(), key=lambda x: -x[1])
            if known >= MIN_FILMS and ranked and ranked[0][1] / known >= MIN_SHARE and (
                    len(ranked) < 2 or ranked[0][1] >= MIN_LEAD * max(ranked[1][1], 1)):
                leads.setdefault(ranked[0][0], []).append((d, ranked[0][1], known, ranked[1:3]))
        for p, rows in leads.items():
            shares = [(d, n / k) for d, n, k, _ in rows]
            top = max(shares, key=lambda x: x[1])
            span = rows[0][0] if len(rows) == 1 else f"{rows[0][0]} to the {rows[-1][0]}"
            obs.append(_obs("share_rank", f"{slug}|city|{p}",
                            f"From the {span}, {pname(p)} made {_pct(min(s for _, s in shares))} to "
                            f"{_pct(top[1])} of the {rname} films whose city is known, most in the {top[0]}."
                            if len(rows) > 1 else
                            f"In the {span}, {pname(p)} made {_pct(top[1])} of the {rname} films whose city is known.",
                            f"#atlas/place/{p}",
                            {"place": p, "by_decade": {d: [n, k, dict(ru)] for d, n, k, ru in rows}},
                            {"min_films": MIN_FILMS, "min_share": MIN_SHARE, "min_lead": MIN_LEAD}))
        # rise and fade: a film genre whose share of films peaks in one decade
        for g, v in r["genre"].items():
            if G.get(g, {}).get("kind") != "film":
                continue
            gd = [d for d in decs if r["with_genre"].get(d, 0) >= MIN_FILMS]  # decades whose films name genres
            shares = [(d, v.get(d, 0) / r["with_genre"][d]) for d in gd]
            if len(shares) < 3:
                continue
            ev = {"genre": g, "shares": {d: round(x, 3) for d, x in shares}}
            known = f"the {rname} films with a known genre"
            i = max(range(len(shares)), key=lambda k: shares[k][1])
            (dp, sp), (df, sf), (dl, sl) = shares[i], shares[0], shares[-1]
            if 0 < i < len(shares) - 1:
                (d0, s0), (d2, s2) = shares[i - 1], shares[i + 1]
                if sp - s0 >= MIN_SWING and sp - s2 >= MIN_SWING:
                    obs.append(_obs("rise_fade", f"{slug}|{g}",
                                    f"{gname(g)} films rose from {_pct(s0)} of {known} in the {d0} to {_pct(sp)} in "
                                    f"the {dp}, then fell to {_pct(s2)} in the {d2}.", f"#atlas/genre/{g}", ev,
                                    {"min_films": MIN_FILMS, "swing": round(min(sp - s0, sp - s2), 3)}))
            elif i == 0 and sf - sl >= MIN_SWING and sl <= sf / 2:
                obs.append(_obs("rise_fade", f"{slug}|{g}",
                                f"{gname(g)} films fell from {_pct(sf)} of {known} in the {df} to {_pct(sl)} in the {dl}.",
                                f"#atlas/genre/{g}", ev, {"min_films": MIN_FILMS, "swing": round(sf - sl, 3)}))
            elif i == len(shares) - 1 and sl - sf >= MIN_SWING and sf <= sl / 2:
                obs.append(_obs("rise_fade", f"{slug}|{g}",
                                f"{gname(g)} films rose from {_pct(sf)} of {known} in the {df} to {_pct(sl)} in the {dl}.",
                                f"#atlas/genre/{g}", ev, {"min_films": MIN_FILMS, "swing": round(sl - sf, 3)}))
    # cross-industry: how many films had songs, decade by decade, in each register
    if len(regs) >= 2:
        a, b = list(regs)[:2]
        rows = []
        for d in sorted(set(regs[a]["films"]) & set(regs[b]["films"])):
            na, nb = regs[a]["films"][d], regs[b]["films"][d]
            if d == "undated" or na < MIN_FILMS or nb < MIN_FILMS:
                continue
            sa, sb = regs[a]["with_songs"].get(d, 0) / na, regs[b]["with_songs"].get(d, 0) / nb
            if sa - sb >= MIN_SWING * 4:  # a gap of 20 points or more
                rows.append((d, sa, sb))
        if len(rows) >= 3:
            obs.append(_obs("cross_industry", f"songs|{a}|{b}",
                            f"In each decade from the {rows[0][0]} to the {rows[-1][0]}, {_pct(min(x[1] for x in rows))} to "
                            f"{_pct(max(x[1] for x in rows))} of {names[a]} films have songs in the register, against "
                            f"{_pct(min(x[2] for x in rows))} to {_pct(max(x[2] for x in rows))} of {names[b]} films "
                            f"(the {names[b]} register lists songs mainly for musicals and films with original songs).",
                            "#atlas/waves", {"by_decade": {d: [round(sa, 3), round(sb, 3)] for d, sa, sb in rows}},
                            {"min_films": MIN_FILMS}))
    # canons: firsts and lasts per music genre, outliers against film canons of the same industry
    music = {g for g, row in G.items() if row["kind"] in ("music", "theme")}
    by_ind: dict[str, list[str]] = {}
    for slug, c in canons.items():
        total = sum(c["songs"].values())
        # only film canons are peers: an album canon filed under its country's industry (Muddy Waters under
        # American cinema) is no film canon's peer (WG7 North America, Amitabh 19 Dec 2026)
        if total >= MIN_SONGS and c["industry"] and c.get("film"):
            by_ind.setdefault(c["industry"], []).append(slug)
        found = []
        for g, (lo, hi) in c["years"].items():
            n = sum(c["genre"].get(g, {}).values())
            if (n >= MIN_GENRE_SONGS and hi - lo >= 5 and G.get(g, {}).get("kind") == "music"
                    and not g.endswith("film-song") and n < total):
                found.append((n, g, lo, hi))
        for n, g, lo, hi in sorted(found, reverse=True)[:3]:
            obs.append(_obs("first_last", f"{slug}|{g}",
                            f"In {names[slug]}'s canon, the {n:,} songs tagged \u201c{gname(g)}\u201d run from {lo} to {hi}.",
                            f"#{slug}/browse", {"canon": slug, "genre": g, "songs": n, "first": lo, "last": hi},
                            {"min_songs": MIN_GENRE_SONGS}))
    for ind, slugs in by_ind.items():
        if len(slugs) < MIN_PEERS:
            continue
        tot = {s: sum(canons[s]["songs"].values()) for s in slugs}
        for g in music:
            shares = {s: sum(canons[s]["genre"].get(g, {}).values()) / tot[s] for s in slugs}
            for s in slugs:
                peers = [v for k, v in shares.items() if k != s]
                mean = sum(peers) / len(peers)
                n = sum(canons[s]["genre"].get(g, {}).values())
                if n >= MIN_GENRE_SONGS and shares[s] >= 0.05 and shares[s] >= MIN_RATIO * max(mean, 0.005):
                    obs.append(_obs("outlier", f"{s}|{g}",
                                    f"{_pct(shares[s])} of {names[s]}'s songs are tagged \u201c{gname(g)}\u201d, "
                                    f"{shares[s] / max(mean, 0.005):.1f} times the average of the other "
                                    f"{len(peers)} canons of {at.industries.get(ind, {}).get('name', ind)} "
                                    f"({_pct(mean)}).", f"#atlas/genre/{g}",
                                    {"canon": s, "genre": g, "songs": n, "share": round(shares[s], 3),
                                     "peer_mean": round(mean, 3)}, {"min_songs": MIN_GENRE_SONGS, "peers": len(peers)}))
        # rise and fade inside a canon: a wave or genre is trivially tied to years, so only music genres
    # music waves: a wave holding a large share of a canon's dated songs; the canons a wave gathers; the canons
    # a music capital is home to; the picker's maestros active in a wave (its shelf)
    W = at.waves
    mwaves = {w for w, row in W.items() if row["industry"] == A.MUSIC}

    def wname(i):
        return (W.get(i) or {}).get("name", i)

    def wspan(i):
        row = W.get(i) or {}
        return f"{row.get('start')} to {row.get('end') or 'now'}"

    in_wave: dict[str, list[tuple[int, str]]] = {}
    for slug, c in canons.items():
        dated = sum(n for d, n in (c.get("songs") or {}).items() if d != "undated")
        for w, decs in (c.get("wave") or {}).items():
            if w not in mwaves:
                continue
            n = sum(decs.values())
            in_wave.setdefault(w, []).append((n, slug))
            if dated >= MIN_SONGS and n >= MIN_GENRE_SONGS and n / dated >= MIN_SHARE:
                obs.append(_obs("wave_share", f"{slug}|{w}",
                                f"{n:,} of {names[slug]}'s {dated:,} dated songs ({_pct(n / dated)}) belong to "
                                f"{wname(w)} ({wspan(w)}).", f"#atlas/wave/{w}",
                                {"canon": slug, "wave": w, "songs": n, "dated": dated},
                                {"min_songs": MIN_SONGS, "min_share": MIN_SHARE}))
    for w, rows in in_wave.items():
        rows = sorted((r for r in rows if r[0] >= MIN_COUNT), reverse=True)
        if len(rows) >= 2 and rows[0][0] >= MIN_GENRE_SONGS:
            obs.append(_obs("wave_canons", w,
                            f"{len(rows)} canons in the atlas have songs in {wname(w)}; {names[rows[0][1]]} holds "
                            f"the most ({rows[0][0]:,}), then {names[rows[1][1]]} ({rows[1][0]:,}).",
                            f"#atlas/wave/{w}", {"wave": w, "canons": {s: n for n, s in rows}},
                            {"min_count": MIN_COUNT, "min_songs": MIN_GENRE_SONGS}))
    homes: dict[str, list[str]] = {}
    for slug, c in canons.items():
        city = (c.get("home") or {}).get("city")
        if city and "music_centre" in (P.get(city) or {}).get("roles", []):
            homes.setdefault(city, []).append(slug)
    for city, slugs in homes.items():
        if len(slugs) >= 2:
            obs.append(_obs("capital_canons", city,
                            f"{pname(city)} is the home city of {len(slugs)} canons in the atlas: "
                            f"{', '.join(names[s] for s in sorted(slugs, key=lambda s: names[s]))}.",
                            f"#atlas/place/{city}", {"place": city, "canons": sorted(slugs)}, {"min_canons": 2}))
    for sh in (lenses.get("shelves") or {}).get("shelves", []):
        w = sh["id"][5:] if sh["id"].startswith("wave-") else None
        n = len(sh.get("members") or [])
        if w in mwaves and n >= MIN_COUNT * 2:
            obs.append(_obs("wave_shelf", w,
                            f"{n} maestros on the picker were working during {wname(w)} ({wspan(w)}) in its genres "
                            f"and places.", f"#atlas/wave/{w}", {"wave": w, "maestros": n},
                            {"min_maestros": MIN_COUNT * 2}))
    # ragas by decade: the raga a canon used most in a decade
    for slug, c in canons.items():
        per: dict[str, dict[str, int]] = {}
        for raga, decs in c["ragas"].items():
            for d, n in decs.items():
                per.setdefault(d, {})[raga] = n
        for d, rs in sorted(per.items()):
            total = sum(rs.values())
            ranked = sorted(rs.items(), key=lambda x: -x[1])
            if d != "undated" and total >= MIN_GENRE_SONGS and ranked[0][1] / total >= 0.10 and (
                    len(ranked) < 2 or ranked[0][1] > ranked[1][1]):
                obs.append(_obs("raga_decade", f"{slug}|{d}",
                                f"Of {names[slug]}'s {total} songs of the {d} with a sourced raga, {ranked[0][0]} "
                                f"leads with {ranked[0][1]} ({_pct(ranked[0][1] / total)}).",
                                f"#{slug}/ragas", {"canon": slug, "decade": d, "top": ranked[:3], "songs": total},
                                {"min_songs": MIN_GENRE_SONGS}))
    # words: the strongest rise-and-fade words per canon (counts only)
    for slug, w in (lenses.get("words", {}).get("canons") or {}).items():
        for x in (w.get("waves") or [])[:3]:
            obs.append(_obs("word_wave", f"{slug}|{x['word']}",
                            f"“{x['word']}” appears in {x['inside']} of the {x['total']} {names[slug]} songs that "
                            f"use it between {x['from']} and {x['to']}, {x['ratio']:.0f} times its rate elsewhere.",
                            f"#{slug}/words", {"canon": slug, **x}, {"min_songs": w.get("min_songs")}))
    # gems and coverage per canon
    gems = lenses.get("gems", {}).get("gems") or []
    by_canon: dict[str, list[dict[str, Any]]] = {}
    for g in gems:
        if not g.get("reg"):  # a register song's tag has no canon to speak of
            by_canon.setdefault(g["canon"], []).append(g)
    for slug, gs in by_canon.items():
        if len(gs) >= MIN_COUNT:
            rare = sum(g["rare"] for g in gs)
            obs.append(_obs("gems", f"{slug}|rare",
                            f"{rare} of the {len(gs)} songs tagged as gems in {names[slug]}'s canon are rare gems "
                            f"(little known by every popularity measure).", f"#{slug}/gems",
                            {"canon": slug, "tagged": len(gs), "rare": rare}, {"min_count": MIN_COUNT}))
    for slug, cov in (lenses.get("coverage", {}).get("canons") or {}).items():
        n = cov.get("songs") or 0
        play = (cov.get("recording") or 0) + (cov.get("video") or 0)
        if n >= MIN_SONGS and play:
            obs.append(_obs("coverage", f"{slug}|play",
                            f"{_pct(play / n)} of {names[slug]}'s {n:,} songs can be played on the site "
                            f"({cov.get('recording', 0):,} archive.org recordings, {cov.get('video', 0):,} official uploads).",
                            f"#{slug}/coverage", {"canon": slug, **cov}, {"min_songs": MIN_SONGS}))
    # one-hit wonders by decade of the hit; copied tunes by composer
    ohw = [m for s in (lenses.get("shelves") or {}).get("shelves", []) if s["id"] == "one-hit-wonders" for m in s["members"]]
    if ohw:
        dec: dict[str, int] = {}
        for m in ohw:
            _bump(dec, _dec(m.get("film_year")))
        d, n = max(dec.items(), key=lambda x: x[1])
        if n >= MIN_COUNT and d != "undated":
            obs.append(_obs("one_hit", "decade", f"{n} of the {len(ohw)} one-hit wonders had their hit in the {d}.",
                            "#atlas/shelf/one-hit-wonders", {"by_decade": dec}, {"min_count": MIN_COUNT}))
    tunes = (lenses.get("tunes") or {}).get("tunes") or []
    comp: dict[str, int] = {}
    for t in tunes:
        for c in re.split(r"\s*(?:,|&| and )\s*", t.get("composer") or ""):
            if c:
                _bump(comp, c)
    for c, n in sorted(comp.items(), key=lambda x: -x[1])[:3]:
        if n >= MIN_COUNT:
            obs.append(_obs("copied_tunes", f"composer|{c}",
                            f"{c} is named in {n} of the {len(tunes)} reported copied tunes (reports, with their "
                            f"citations; not proof).", "#atlas/lens/copied-tunes", {"composer": c, "reports": n},
                            {"min_count": MIN_COUNT}))
    return obs


def apply_decisions(obs: list[dict[str, Any]], path: Path = DECISIONS) -> list[dict[str, Any]]:
    """The user's keep, reword and drop marks (by observation id) over the generated candidates."""
    marks = {r["id"]: r for r in _rows(path)}
    for o in obs:
        m = marks.get(o["id"])
        if m:
            o["status"] = m.get("decision") or o["status"]
            if m.get("decision") == "reword" and m.get("text"):
                o["text"] = m["text"]
    return obs


# ---- the build -------------------------------------------------------------------

def lyric_lens(study: dict[str, Any], depth: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """The lyric-word lens: the curated study (`maestros/atlas/lyric_study.json`) joined with the counts-only result of
    `scripts/lyric_depth.py` (`maestros/hindi-films/lyric-depth/depth.json`): the words that came in and went out at
    each year, the themes, the company of every word it has, what decides a song's words, and the grammar of women's
    and men's songs; and apart (loaded when a visitor asks for it) each
    word's songs per year. Word counts and statistics only, never a line of lyrics."""
    main = {k: v for k, v in study.items() if k != "theme_names"}
    if not depth:
        return main, None
    lo, hi = study["turning"][0][0], study["turning"][-1][0]
    main["turn_words"] = {str(r["year"]): [[w for w, _ in r["in"]], [w for w, _ in r["out"]]]
                          for r in depth["turning"] if lo <= r["year"] <= hi}
    names = study.get("theme_names") or {}
    spans = [f"period {p}" for p in ("1948-1954", "1955-1961", "1962-1968", "1969-1975", "1976-1985", "1986-1999", "2000-2030")]
    main["themes"] = []
    for t in depth["themes"]["themes"]:
        name, kind = names.get(" ".join(t["words"][:2]), [", ".join(t["words"][:3]), "idea"])
        main["themes"].append({"name": name, "kind": kind, "words": t["words"][:12], "share": round(100 * t["share"], 1),
                               "stable": round(t["stable"], 2), "by": [round(100 * t["by"][s][0], 1) for s in spans],
                               "women": round(100 * t["by"]["voice woman"][0], 1), "men": round(100 * t["by"]["voice man"][0], 1)})
    # how far each fact about a song foretells its words (share of the guesswork removed, on films held out), and the
    # words each fact says most about that no other fact does
    dr, facts = depth["drivers"], ("lyricist", "year", "voice", "composer", "genre", "city")
    main["drivers"] = {"songs": dr["songs"], "words": len(dr["words"]),
                       "together": round(100 * sum(w["explained"] for w in dr["words"]) / len(dr["words"]), 1),
                       "facts": {f: [round(100 * max(0, dr[k][f]), 2) for k in ("mean_alone", "mean_only")] for f in facts},
                       "most": {f: [w["word"] for w in sorted(dr["words"], key=lambda w: -w["only"][f])[:5]]
                                for f in ("lyricist", "year", "voice", "genre")}}
    # the past tense is left out: its "the" is also the English word, common after 2000
    grammar = depth["voice"]["grammar"]
    main["grammar"] = {who: {"songs": [grammar[g][s.removeprefix("period ")]["songs"] for s in spans],
                             **{k: [round(100 * grammar[g][s.removeprefix("period ")][k][0], 1) for s in spans]
                                for k in ("main", "ham", "question", "negation", "if", "future", "yaad", "tu", "tum", "aap")}}
                       for who, g in (("women", "woman"), ("men", "man"))}
    meaning = depth["meaning"]
    main["company_all"] = {w: [[e["songs"], [[x, n] for x, n, _ in e["with"]]] for e in (by[k] for k in meaning["eras"])]
                           for w, by in meaning["company"].items() if any(e["with"] for e in by.values())}
    counts, per_year = depth["counts"], depth["corpus"]["years"]
    years = list(range(min(map(int, per_year)), max(map(int, per_year)) + 1))
    words: dict[str, list[int]] = {}
    alias: dict[str, str] = {}     # the folded key, where it is not the spelling shown ("ishk" for "ishq")
    for key, row in counts["words"].items():
        label = row.get("label") or key
        words[label] = [int(row["years"].get(str(y), 0)) for y in years]
        if key != label:
            alias[key] = label
    return main, {"format": "maestro-atlas-lyric-years/1", "years": years,
                  "songs": [int(per_year.get(str(y), 0)) for y in years], "words": words, "alias": alias}


def build_lineages(path: Path) -> list[dict[str, Any]]:
    """The cited teacher and pupil links (`lineages.tsv`, the guru-shishya parampara of the Indian classical
    canons, 26 Dec 2026): each maestro page lists its teachers and pupils with the page that says so."""
    out = []
    for r in _rows(path):
        if r.get("teacher") and r.get("pupil") and (r.get("source") or "").startswith("https://"):
            out.append({"teacher": r["teacher"], "pupil": r["pupil"], "relation": r.get("relation") or "teacher",
                        "school": r.get("school") or None, "source": r["source"]})
    return out


def build(web: Path, atlas_dir: Path = A.DEFAULT_DIR, catalogue: Path | None = None,
          images: Path | None = None, media: Path | None = None, recordings: Path | None = None,
          log=print) -> dict[str, Any]:
    from maestro import halls as H
    from maestro import media as M

    at = A.load(atlas_dir)
    out = web / OUT
    index = json.loads((web / "canon" / "index.json").read_text(encoding="utf-8"))
    cat = json.loads((catalogue or Path("src/maestro/explorer/catalogue.json")).read_text(encoding="utf-8"))
    by_qid = {m.get("wikidata"): m for m in cat.get("maestros", []) if m.get("wikidata")}
    img_rows = _rows(images or Path("maestros/atlas/images.tsv"))
    med_rows = _rows(media or M.DEFAULT_LEDGER)
    img = _images_by_subject(img_rows)
    film_media = _film_media(med_rows)
    reg_ind = {r["register"]: i for i, r in at.industries.items() if r.get("register")}
    shards: list[dict[str, Any]] = []
    names: dict[str, str] = {}

    def wrote(path: Path, kind: str, n: int) -> None:
        shards.append({"file": path.relative_to(web).as_posix(), "kind": kind, "bytes": n, "gzip": _gz(path)})

    # registers
    reg_snaps: dict[str, dict[str, Any]] = {}
    reg_aggs: dict[str, dict[str, Any]] = {}
    reg_songs: dict[str, dict[int, list[dict[str, Any]]]] = {}
    reg_shards: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for r in index.get("registers", []):
        slug = r["slug"]
        ind = reg_ind.get(slug)
        if not ind:
            continue
        snap = json.loads((web / r["file"]).read_text(encoding="utf-8"))
        names[slug] = r["name"].replace(" cinema", "") if r["name"].endswith(" cinema") else r["name"]
        reg_snaps[ind] = snap
        sh, agg = build_register(at, snap, ind, img, film_media)
        agg["industry"] = ind
        reg_aggs[slug] = agg
        reg_shards[slug] = sh
        for d, films in sorted(sh.items()):
            p = out / "films" / f"{slug}-{d}.json"
            wrote(p, "films", _dump(p, {"format": "maestro-atlas-films/1", "register": slug, "decade": d, "films": films}))
        about: dict[str, list[dict[str, Any]]] = {}
        for f in snap.get("films", []):
            about.setdefault(_dec(f.get("year") if isinstance(f.get("year"), int) else None), []).append(film_about(f))
        for d, films in sorted(about.items()):
            p = out / "films" / f"{slug}-{d}-about.json"
            wrote(p, "film-about", _dump(p, {"format": "maestro-atlas-film-about/1", "register": slug, "decade": d,
                                              "song_files": snap.get("song_files") or {}, "films": films}))
        songs: dict[int, list[dict[str, Any]]] = {}
        for sf in (snap.get("song_files") or {}).values() if isinstance(snap.get("song_files"), dict) else snap.get("song_files") or []:
            fp = web / "canon" / "films" / Path(sf if isinstance(sf, str) else sf.get("file", "")).name
            if fp.exists():
                for s in json.loads(fp.read_text(encoding="utf-8")).get("songs", []):
                    songs.setdefault(s["f"], []).append(s)
        reg_songs[slug] = songs
        log(f"{slug}: {sum(agg['films'].values()):,} films, {agg['images']:,} with an image, {agg['watch']:,} to watch")
    reg_index = {i: A.RegisterIndex(s, i) for i, s in reg_snaps.items()}
    # canons
    snaps: dict[str, dict[str, Any]] = {}
    canon_shards: dict[str, dict[str, Any]] = {}
    canon_aggs: dict[str, dict[str, Any]] = {}
    for m in index.get("maestros", []):
        slug = m["slug"]
        snap = json.loads((web / m["file"]).read_text(encoding="utf-8"))
        names[slug] = m["name"]
        sh, agg = build_canon(at, snap, reg_index, by_qid.get(m.get("wikidata") or ""))
        snaps[slug], canon_shards[slug], canon_aggs[slug] = snap, sh, agg
        p = out / "canon" / f"{slug}.json"
        wrote(p, "canon", _dump(p, sh))
    log(f"{len(snaps)} canons tagged")
    # lenses
    lenses: dict[str, Any] = {}
    gem_file = web / "canon" / "gem-tags.json"
    tags = json.loads(gem_file.read_text(encoding="utf-8")).get("tags", []) if gem_file.exists() else []
    reg_films = {slug: {f["id"]: f for films in sh.values() for f in films} for slug, sh in reg_shards.items()}
    lenses["gems"] = gem_lens(tags, snaps, canon_shards, reg_films, title_rules(atlas_dir / "title_scenes.tsv"),
                              reg_songs=reg_songs, fixes=read_fixes(GEM_FIXES), spelt=read_names(GEM_NAMES),
                              windows=title_rules(atlas_dir / "title_windows.tsv"), videos=gem_videos())
    words = {}
    for slug in snaps:
        wp = web / "canon" / "words" / f"{slug}.json"
        if wp.exists():
            words[slug] = json.loads(wp.read_text(encoding="utf-8"))
    lenses["words"] = words_lens(words)
    study = atlas_dir / "lyric_study.json"
    if study.exists():
        depth = atlas_dir.parent / "hindi-films" / "lyric-depth" / "depth.json"
        lenses["lyric_study"], lyric_years = lyric_lens(json.loads(study.read_text(encoding="utf-8")),
                                                        json.loads(depth.read_text(encoding="utf-8")) if depth.exists() else None)
        if lyric_years:
            lenses["lyric_years"] = lyric_years
    ragas: dict[str, Any] = {}
    for slug, c in canon_aggs.items():
        for raga, decs in c["ragas"].items():
            for d, n in decs.items():
                _bump(ragas, raga, slug, d, n=n)
    # each raga's traditional time, thaat, season and mood, from the canons' own raga table (`style.table`)
    info: dict[str, Any] = {}
    times: dict[str, str] = {}
    for snap in snaps.values():
        st = snap.get("style") or {}
        if st.get("taxonomy") != "raga":
            continue
        times.update(st.get("times") or {})
        for name, row in (st.get("table") or {}).items():
            if name in ragas and name not in info:
                info[name] = {k: row[k] for k in ("thaat", "time", "season", "mood") if row.get(k)}
    lenses["ragas"] = {"format": "maestro-atlas-ragas/1", "ragas": ragas, "info": info, "times": times}
    recs = M.listen_entries(recordings) if recordings else M.listen_entries()
    lenses["coverage"] = {"format": "maestro-atlas-coverage/1", "canons": {
        slug: M.coverage(snap, recs.get(slug, {}), med_rows) for slug, snap in snaps.items()}}
    one_hit = _rows(ONE_HIT) if ONE_HIT.exists() else None
    canon_by_qid = {m["wikidata"]: m["slug"] for m in index.get("maestros", []) if m.get("wikidata")}
    lenses["shelves"] = A.shelves(at, cat, one_hit, reg_snaps.get("bollywood"), canon_by_qid)
    tune_rows = _rows(TUNE_SOURCES)
    if tune_rows and "hindi-films" in reg_aggs:
        lenses["tunes"] = tune_lens(tune_rows, reg_snaps["bollywood"], reg_songs["hindi-films"])
    lenses["films"] = films_lens({slug: reg_snaps[agg["industry"]] for slug, agg in reg_aggs.items()}, reg_songs)
    lenses["films"]["faces"] = team_faces(lenses["films"], img_rows)
    people = people_lens(web, index, snaps, names)
    if people:
        lenses["people"], graphs = people
        for slug, graph in graphs.items():
            p = out / "lenses" / f"people-{slug}-graph.json"
            wrote(p, "lens", _dump(p, graph))
    lens_names = {"gems": "gems", "words": "words", "ragas": "ragas", "coverage": "coverage", "shelves": "shelves",
                  "tunes": "copied-tunes", "films": "films", "people": "people",
                  "lyric_study": "lyric-words", "lyric_years": "lyric-words-years"}
    for k, data in lenses.items():
        p = out / "lenses" / f"{lens_names[k]}.json"
        wrote(p, "lens", _dump(p, data))
    # pictures for every page
    lex_img = {r["subject"]: v for r in img_rows if r.get("kind") in ("place", "genre", "wave")
               for v in [img.get(r["subject"])] if v}
    p = out / "art.json"
    reg_of = {agg["industry"]: slug for slug, agg in reg_aggs.items()}
    wrote(p, "art", _dump(p, {"format": "maestro-atlas-art/1",
                               "art": build_art(at, reg_shards, lex_img, snaps, reg_of)}))
    # the year-by-year index the waves page plays
    p = out / "years.json"
    wrote(p, "years", _dump(p, {"format": "maestro-atlas-years/1", "years": build_years(reg_shards)}))
    # clips for the pages
    rec_rows = _rows(recordings or M.RECORDINGS)
    p = out / "sound.json"
    wrote(p, "sound", _dump(p, {"format": "maestro-atlas-sound/1", "sound": build_sound(at, snaps, canon_shards, rec_rows, names)}))
    # observations
    obs = apply_decisions(observations(at, reg_aggs, canon_aggs, lenses, names))
    p = out / "observations.json"
    wrote(p, "observations", _dump(p, {"format": "maestro-atlas-observations/1", "observations": obs}))
    # the atlas file
    entries: dict[str, dict[str, Any]] = {"place": {}, "genre": {}, "wave": {}}
    for slug, r in reg_aggs.items():
        for k, ent in entries.items():
            for x, v in r[k].items():
                e = ent.setdefault(x, {"films": {}, "film_songs": {}, "songs": {}})
                e["films"][slug] = {d: n for d, n in v.items() if d != "songs"}
                e["film_songs"][slug] = v.get("songs", 0)
    for slug, c in canon_aggs.items():
        for k, ent in entries.items():
            for x, v in c[k].items():
                ent.setdefault(x, {"films": {}, "film_songs": {}, "songs": {}})["songs"][slug] = v
    portraits = {}
    pj = web / "canon" / "images.json"
    if pj.exists():
        portraits = json.loads(pj.read_text(encoding="utf-8")).get("maestros", {})
    hall_rows = H.load(atlas_dir / H.FILE)
    halls = H.build(at, hall_rows, cat, {s: {"name": names[s], "qid": c["home"].get("qid") or A._qid_of(snaps[s]),
                                             "n": sum(c["songs"].values())} for s, c in canon_aggs.items()}, portraits)
    p = out / "lenses" / "maestros.json"
    wrote(p, "lens", _dump(p, halls))
    hall_of = {g["id"]: {"id": h["id"], "name": h["name"]} for h in halls["halls"] for g in h["groups"]}
    canon_hall = {m["slug"]: hall_of.get(m["group"]) for m in halls["maestros"] if m.get("slug")}
    atlas_file = {
        "format": "maestro-atlas/1",
        "lexicon": {
            "places": {i: {k: r.get(k) for k in ("name", "kind", "parent", "lat", "lon", "wikidata")}
                       for i, r in at.places.rows.items()},
            "genres": {i: {k: r.get(k) for k in ("name", "kind", "parent", "wikidata")} for i, r in at.genres.rows.items()},
            "waves": {i: {k: r.get(k) for k in ("name", "industry", "kind", "start", "end", "definition", "sources")}
                      for i, r in at.waves.items()},
            "industries": {i: {"name": r["name"], "country": r["country"], "register": r.get("register")}
                           for i, r in at.industries.items()},
        },
        "entries": entries,
        "capitals": build_capitals(at, cat, canon_by_qid, canon_aggs),
        "registers": {slug: {"name": names[slug], "industry": r["industry"], "films": r["films"], "songs": r["songs"],
                             "with_songs": r["with_songs"], "images": r["images"], "watch": r["watch"]}
                      for slug, r in reg_aggs.items()},
        "canons": {slug: {"name": names[slug], "industry": c["industry"], "home": c["home"], "songs": c["songs"],
                          "film": c["film"], "portrait": portraits.get((snaps[slug].get("maestro") or {}).get("ids", {})
                                                                     .get("wikidata") or "", {}).get("thumb"),
                          "hall": canon_hall.get(slug),
                          "role": (((snaps[slug].get("maestro") or {}).get("roles") or {}).get("primary")),
                          "coverage": lenses["coverage"]["canons"].get(slug)}
                   for slug, c in canon_aggs.items()},
        "shelves": [{"id": s["id"], "name": s["name"], "members": len(s["members"])} for s in lenses["shelves"]["shelves"]],
        "observations": [o for o in obs if o["status"] in ("keep", "reword")],
        "lineages": build_lineages(atlas_dir / "lineages.tsv"),
        "shards": shards,
    }
    p = out / "atlas.json"
    n = _dump(p, atlas_file)
    first = {"file": p.relative_to(web).as_posix(), "kind": "atlas", "bytes": n, "gzip": _gz(p)}
    summary = {"atlas": first, "shards": len(shards), "shard_bytes": sum(s["bytes"] for s in shards),
               "shard_gzip": sum(s["gzip"] for s in shards), "observations": len(obs),
               "by_template": {}, "largest": sorted(shards, key=lambda s: -s["gzip"])[:5]}
    for o in obs:
        _bump(summary["by_template"], o["template"])
    return summary
