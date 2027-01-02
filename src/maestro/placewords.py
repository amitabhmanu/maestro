"""Lyric words by place (`maestro-words-places`): the `maestro-words` counts for every song of many canons,
grouped by where each song was made.

Amitabh, 24 and 25 Dec 2026: lyric words for all the songs of each location, Hindi first; for Hindi film
songs the place is the film's city (Bombay, Calcutta, Lahore, Madras), not the maestro's home city.

Songs come from each canon's published snapshot (Tier A, dated) with the full lyrics its store holds
(private `lyrics` claims; songs without lyrics are left out). A song's place is the first place the atlas
gave it (`canon/atlas/canon/<slug>.json`: a film song takes its film's place, other songs where they were
recorded or the maestro's home). One song in several canons (singer, composer, lyricist) counts once:
same film (title and year) and same opening words. Places with fewer than `--min-place` songs join their
country (or the next place up that has enough), so every group is large enough to count.

Each group is built like one canon's words file (`lyricwords.build`: words per year, waves, concepts),
plus `distinctive`: the words heard more in that place than in the other places in the same years
(observed against year-matched expected songs), counts only. Nothing here holds lyric text:
every file passes `lyricwords.check_publishable`.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from maestro import lyricwords as lw

FORMAT = "maestro-words-places/1"
MIN_PLACE = 150      # songs with lyrics a place needs to stand on its own
DISTINCTIVE = 40     # distinctive words kept per place
PRIOR = 50           # songs of weight the overall share has in each year's expected share


def film_key(container: dict[str, Any] | None) -> str | None:
    if not container:
        return None
    return "".join(lw.key(w) for w in lw.words_of(container.get("title") or "")) + f"|{container.get('year') or ''}"


def canon_songs(snap: dict[str, Any], shard: dict[str, Any] | None, lyrics: dict[int, str],
                drop_genres: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    """The canon's dated Tier A songs that have lyrics, with their place and a film key shared across canons.
    Songs the atlas tags with one of `drop_genres` (another language's film songs: Yesudas's Malayalam songs
    among the Hindi places) are left out."""
    units = (shard or {}).get("units", {})
    containers = snap.get("containers", {})
    out = []
    for s in lw.songs_from_snapshot(snap):
        text = lyrics.get(s["id"])
        if not text:
            continue
        tags = units.get(str(s["id"]))
        if tags and drop_genres & set(tags[1]):
            continue
        place = tags[0][0] if tags and tags[0] else None
        film = film_key(containers.get(str(s["container"]))) or f"{snap['maestro']['slug']}:{s['container']}"
        out.append({**s, "text": text, "kind": "lyrics", "container": film, "place": place,
                    "canon": snap["maestro"]["slug"]})
    return out


def dedupe_across(songs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One song held by several canons counts once: same film and the same first six words."""
    seen, out = set(), []
    for s in songs:
        k = (s["container"], "".join(lw.key(w) for w in lw.words_of(s["text"])[:6]))
        if k in seen:
            continue
        seen.add(k)
        out.append(s)
    return out


def group_places(songs: list[dict[str, Any]], places: dict[str, dict[str, Any]], min_place: int) -> dict[str, str]:
    """place id -> the group it counts in: itself when it has `min_place` songs, else the nearest place up
    its parents that gathers enough (counting the small places folded into it), else 'world'."""
    n = Counter(s["place"] or "unknown" for s in songs)

    def chain(p: str) -> list[str]:
        out = []
        while p in places and p not in out:
            out.append(p)
            p = places[p].get("parent") or ""
        return out

    # Deepest places first: a place stands when its own songs plus those folded into it reach min_place;
    # otherwise its songs fold into its parent. Places that stand never count again higher up.
    acc = Counter({p: c for p, c in n.items() if p in places})
    stands: set[str] = set()
    for p in sorted({q for p in acc for q in chain(p)}, key=lambda p: -len(chain(p))):
        if acc[p] >= min_place:
            stands.add(p)
        else:
            parent = places[p].get("parent")
            if parent in places:
                acc[parent] += acc[p]
    return {p: next((q for q in chain(p) if q in stands), "world") for p in n}


def distinctive(per_place: dict[str, Counter], years_place: Counter, per_rest: dict[str, Counter], years_rest: Counter,
                stop: set[str], min_songs: int, top: int = DISTINCTIVE) -> list[dict[str, Any]]:
    """Words a place uses more than other places did in the same years. For each year the place has songs,
    the other places' share of songs using the word (smoothed toward its share over all songs) gives
    the expected count; a word is distinctive when its observed songs beat that by z > 3. Only words heard
    in `min_songs` songs of the place; years no other place has are left out."""
    rest_total = sum(years_rest.values())
    if not rest_total:
        return []
    out = []
    n_place = sum(n for y, n in years_place.items() if years_rest.get(y))
    for k, c in per_place.items():
        obs = sum(n for y, n in c.items() if years_rest.get(y))
        if obs < min_songs or k in stop or not n_place:
            continue
        r = per_rest.get(k, Counter())
        # Smooth toward the word's share over every place's songs, so a word the few other songs of a year
        # happen to lack is not read as the place's own.
        overall = (sum(r.values()) + sum(c.values())) / (rest_total + sum(years_place.values()))
        exp = 0.0
        for y, n in years_place.items():
            ny = years_rest.get(y, 0)
            if ny:
                exp += n * (r.get(y, 0) + PRIOR * overall) / (ny + PRIOR)
        var = max(exp * (1 - exp / n_place), 1e-9)
        z = (obs - exp) / math.sqrt(var)
        if z > 3:
            out.append({"key": k, "z": round(z, 2), "songs": obs, "share": round(obs / n_place, 4),
                        "expected_share": round(exp / n_place, 4)})
    out.sort(key=lambda r: -r["z"])
    return out[:top]


def build_places(songs: list[dict[str, Any]], lex: lw.Lexicon, places: dict[str, dict[str, Any]], *,
                 min_place: int = MIN_PLACE, min_songs: int = lw.MIN_SONGS) -> dict[str, Any]:
    songs = dedupe_across(songs)
    groups = group_places(songs, places, min_place)
    by_group: dict[str, list] = defaultdict(list)
    for s in songs:
        by_group[groups[s["place"] or "unknown"]].append(s)
    # Words per place, counted with spellings joined over all songs, for distinctive words.
    allsongs = lw.dedupe(songs)
    _, _, _, joined_all = lw.count(allsongs, lex)
    def tally(ss):
        years, per = Counter(), defaultdict(Counter)
        for s in ss:
            years[s["year"]] += 1
            for k in {joined_all.get(k, k) for k in (lex.norm(w) for w in lw.words_of(s["text"])) if len(k) >= 2}:
                per[k][s["year"]] += 1
        return years, per
    tallies = {g: tally(lw.dedupe(ss)) for g, ss in by_group.items()}
    files, index = {}, []
    for g, ss in sorted(by_group.items(), key=lambda kv: -len(kv[1])):
        info = places.get(g, {"name": "World" if g == "world" else g})
        data = lw.build(ss, lex, maestro={"slug": g, "name": info.get("name", g), "wikidata": info.get("wikidata")},
                        min_songs=min_songs)
        data["format"] = FORMAT
        data["place"] = {"id": g, "name": info.get("name", g), "kind": info.get("kind"), "parent": info.get("parent"),
                         "places": sorted({s["place"] or "unknown" for s in ss}),
                         "canons": dict(Counter(s["canon"] for s in ss).most_common())}
        years_g, per_g = tallies[g]
        years_r, per_r = Counter(), defaultdict(Counter)
        for h, (yh, ph) in tallies.items():
            if h != g:
                years_r.update(yh)
                for k, c in ph.items():
                    per_r[k].update(c)
        data["distinctive"] = [{**d, "label": data["words"].get(d["key"], {}).get("label", d["key"])}
                               for d in distinctive(per_g, years_g, per_r, years_r, lex.stop, min_songs)]
        files[g] = data
        years = [int(y) for y in data["years"]]
        index.append({"place": g, "name": data["place"]["name"], "kind": data["place"]["kind"],
                      "songs": sum(data["years"].values()), "years": [min(years), max(years)] if years else None,
                      "canons": len(data["place"]["canons"]), "file": f"canon/words/places/{g}.json"})
    return {"index": {"format": FORMAT, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "min_place": min_place, "min_songs": min_songs, "songs": len(songs), "places": index},
            "files": files}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="maestro-words-places", description=__doc__.split("\n\n")[0])
    ap.add_argument("--pack", action="append", required=True, metavar="DIR",
                    help="a canon's pack folder (repeatable); its store DSN comes from .env")
    ap.add_argument("--site", type=Path, required=True,
                    help="site folder holding canon/<slug>.json and canon/atlas/ (read)")
    ap.add_argument("--lexicon-pack", default=None, help="pack whose lyric lexicons to use (default: the first)")
    ap.add_argument("--out", type=Path, required=True, help="folder for index.json and <place>.json (counts only)")
    ap.add_argument("--drop-genre", action="append", default=[], metavar="GENRE",
                    help="leave out songs the atlas tags with this genre (repeatable: malayalam-film-song)")
    ap.add_argument("--min-place", type=int, default=MIN_PLACE)
    ap.add_argument("--min-songs", type=int, default=lw.MIN_SONGS)
    args = ap.parse_args(argv)

    from maestro.config import dsn_for
    from maestro.pack import load_pack
    from maestro.store import Store

    atlas = json.loads((args.site / "canon" / "atlas" / "atlas.json").read_text("utf-8"))
    places = atlas["lexicon"]["places"]
    lex_pack = load_pack(Path(args.lexicon_pack or args.pack[0]) / "maestro.yaml")
    lex = lw.Lexicon.for_pack(lex_pack.data, lex_pack.path.parent)
    songs = []
    for d in args.pack:
        pack = load_pack(Path(d) / "maestro.yaml")
        slug = pack.path.parent.name
        snap_path = args.site / "canon" / f"{slug}.json"
        dsn = dsn_for(slug, None)
        if not dsn or not snap_path.is_file():
            print(f"{slug}: skipped ({'no store' if not dsn else 'no snapshot'})", file=sys.stderr)
            continue
        shard_path = args.site / "canon" / "atlas" / "canon" / f"{slug}.json"
        shard = json.loads(shard_path.read_text("utf-8")) if shard_path.is_file() else None
        store = Store.connect(dsn, pack)
        got = canon_songs(json.loads(snap_path.read_text("utf-8")), shard, lw.lyrics_by_unit(store),
                          frozenset(args.drop_genre))
        store.close()
        print(f"{slug}: {len(got)} songs with lyrics", file=sys.stderr)
        songs += got
    out = build_places(songs, lex, places, min_place=args.min_place, min_songs=args.min_songs)
    for g, data in out["files"].items():
        bad = lw.check_publishable(data, args.min_songs)
        if bad:
            print(f"{g}: " + "; ".join(bad[:5]), file=sys.stderr)
            return 1
    args.out.mkdir(parents=True, exist_ok=True)
    for g, data in out["files"].items():
        (args.out / f"{g}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    (args.out / "index.json").write_text(json.dumps(out["index"], ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps({p["name"]: p["songs"] for p in out["index"]["places"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
