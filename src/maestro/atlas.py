"""The atlas lexicons: places, genres and waves shared by every canon and register.

Three TSV tables (default folder `maestros/atlas/lexicon/`; a pack may name its own under
`lexicon.places`, `lexicon.genres`, `lexicon.waves`):

- places.tsv: id, name, kind (world, region, country, state, city, historical), parent, wikidata, lat, lon,
  aliases (| separated other and old names, e.g. Bombay|बंबई), valid_from, valid_to, roles, notes.
  Countries use ISO 3166 alpha-3 ids in lower case, so they join the map shapes.
- genres.tsv: id, name, parent, kind (music, film, theme), wikidata, maps_from (| separated source:label
  pairs, such as hindigeetmala:Ghazals or hfgk:सामाजिक), notes. Each kind is a tree.
- waves.tsv: id, name, industry, kind (era, movement), start, end (blank = ongoing), definition, rule,
  sources (| separated URLs), wikidata, notes. Eras of one industry tile its timeline without overlap.
  Music waves (scenes, movements and media shifts outside any film industry) take industry `music` and kind
  movement; their rules read a song's own genre and place (`style=reggae,dub + place=kingston`), and
  `curated` joins the songs of the maestros `wave_maestros.tsv` lists for that wave (wave, wikidata, name,
  status confirmed|proposed, sources, notes; only confirmed rows count) within the wave's years.
- industries.tsv: id, name, wikidata, country, places (place:years spans used when a film names no place),
  genre (its film songs' genre), domains (link hosts of its film pages), languages (Language=genre pairs,
  * for any other), register (slug of the register listing its films), sources, notes.

`load()` reads them, `check()` lists every problem (an empty list means the tables are sound), and
`Places.find()` / `Genres.lookup()` read a place or a genre out of a source's label. `maestro-atlas`
runs the check, reports how much of a register snapshot the tables cover, and writes the JSON the
review page reads. Nothing here is specific to one maestro.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from maestro.resolve import SKELETON_MIN, fold, skeleton

DEFAULT_DIR = Path("maestros/atlas/lexicon")
PLACE_KINDS = {"world", "region", "country", "state", "city", "historical"}
PLACE_ROLES = {"film_centre", "music_centre", "birthplace"}
GENRE_KINDS = {"music", "film", "theme"}
WAVE_KINDS = {"era", "movement"}
RULE_TERMS = {"year", "curated", "genre", "producer", "studio", "released_before", "release", "films", "wikidata", "style", "place"}
MUSIC = "music"  # the industry of music waves: no film industry, no register
QID = re.compile(r"^Q\d+$")


def _rows(path: Path) -> list[dict[str, str]]:
    """A TSV with '#' comment lines and a header row, as dicts (cells stripped)."""
    with path.open(encoding="utf-8") as f:
        lines = [ln for ln in f if ln.strip() and not ln.startswith("#")]
    reader = csv.reader(lines, delimiter="\t", quoting=csv.QUOTE_NONE)
    header = [h.strip() for h in next(reader)]
    out = []
    for n, row in enumerate(reader, start=2):
        row += [""] * (len(header) - len(row))
        d = {h: (row[i].strip() if i < len(row) else "") for i, h in enumerate(header)}
        d["_line"] = str(n)
        if len(row) > len(header):
            d["_extra"] = "\t".join(row[len(header):])
        out.append(d)
    return out


def _split(s: str, sep: str = "|") -> list[str]:
    return [x.strip() for x in s.split(sep) if x.strip()]


def _year(s: str) -> int | None:
    return int(s) if s.strip().isdigit() else None


def _key(s: str) -> str:
    return fold(s).replace(" ", "")


@dataclass
class Places:
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)
    index: dict[str, str] = field(default_factory=dict)  # folded name or alias -> id

    def find(self, label: str) -> list[str]:
        """Place ids named in a label such as 'Filmistan Limited, Bombay' or 'Bombay/Madras'.

        Reads the last comma part (where banners put the city), split on '/', and drops
        bracketed notes. When that part names only a country ('..., Bombay/Los Angeles, America'),
        the part before it is read too and its cities win. Returns [] when nothing matches."""
        parts = label.split(",")
        tails = parts[:0:-1] or parts  # comma parts after the company name, last first
        found: list[str] = []
        for tail in tails[:2]:
            out = []
            for part in re.split(r"[/&]", tail):
                part = re.sub(r"\(.*?\)", "", part).strip()
                pid = self.index.get(_key(part)) if part else None
                if pid and pid not in out:
                    out.append(pid)
            if any(self.rows[p]["kind"] != "country" for p in out):
                return out
            found = found or out
        return found

    def ancestors(self, pid: str) -> list[str]:
        out, seen = [], set()
        cur = self.rows.get(pid, {}).get("parent")
        while cur and cur not in seen:
            seen.add(cur)
            out.append(cur)
            cur = self.rows.get(cur, {}).get("parent")
        return out


@dataclass
class Genres:
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)
    index: dict[tuple[str, str], str] = field(default_factory=dict)  # (source, folded label) -> id
    by_qid: dict[tuple[str, str], str] = field(default_factory=dict)  # (kind, Wikidata QID) -> id

    def lookup(self, source: str, label: str) -> str | None:
        return self.index.get((source, _key(label)))

    def lookup_all(self, source: str, label: str) -> list[str]:
        """Every node a label names; compound labels ('Social and Stunt') give one per part, and a two-word
        label no table lists ('Crime comedy') one per word when each word is a label."""
        hit = self.index.get((source, _key(label)))
        if hit:
            return [hit]
        out: list[str] = []
        for part in re.split(r"\s+and\s+|\s*,\s*", label):
            h = self.index.get((source, _key(part))) or self.index.get((source, _key(part + "-oriented")))
            if h and h not in out:
                out.append(h)
        words = label.split()
        if not out and len(words) == 2:
            hits = [self.index.get((source, _key(w))) for w in words]
            if all(hits):
                out = list(dict.fromkeys(hits))
        return out


@dataclass
class Atlas:
    places: Places
    genres: Genres
    waves: dict[str, dict[str, Any]]
    wave_films: list[dict[str, Any]] = field(default_factory=list)
    studios: dict[str, dict[str, Any]] = field(default_factory=dict)
    studio_index: dict[str, str] = field(default_factory=dict)  # folded name or alias -> studio id
    industries: dict[str, dict[str, Any]] = field(default_factory=dict)
    wave_maestros: list[dict[str, Any]] = field(default_factory=list)
    _listed: dict[str, set[str]] | None = None

    def industry_for_host(self, host: str) -> str | None:
        for iid, r in self.industries.items():
            if host in r["domains"]:
                return iid
        return None

    def industry_place(self, iid: str, year: int | None) -> str | None:
        """The place an industry's films are from when they name none: the span holding the year
        (an undated film takes the industry's country)."""
        r = self.industries.get(iid)
        if not r:
            return None
        for pid, lo, hi in r["places"]:
            if lo is None and hi is None:
                return pid
            if year is not None and (lo or -9999) <= year <= (hi or 9999):
                return pid
        return r["country"] or None

    def industry_genre(self, iid: str, languages: list[str]) -> tuple[str, str] | None:
        """(genre id, src) for a film song of that industry: the first language the industry maps, else its genre."""
        r = self.industries.get(iid)
        if not r:
            return None
        for lang in languages:
            g = r["languages"].get(_key(lang))
            if g:
                return g, "language"
        if languages and "*" in r["languages"]:
            return r["languages"]["*"], "language"
        return (r["genre"], "industry") if r["genre"] else None

    def studio(self, name: str) -> str | None:
        """The studio a production company or Notes label names ('MGM', 'Metro-Goldwyn-Mayer Pictures')."""
        return self.studio_index.get(_key(name)) or self.studio_index.get(_key(re.sub(r"\s*\(.*?\)", "", name)))

    def listed(self) -> dict[str, set[str]]:
        """Confirmed films of each curated wave, keyed by title|year and by Wikidata id."""
        if self._listed is None:
            self._listed = {}
            for r in self.wave_films:
                if r.get("status", "confirmed") in ("confirmed", ""):
                    keys = self._listed.setdefault(r["wave"], set())
                    keys.add(_title_key(r.get("title", ""), r.get("year")))
                    if r.get("wikidata"):
                        keys.add(r["wikidata"])
        return self._listed

    def wave_members(self, status: str = "confirmed") -> dict[str, set[str]]:
        """Wikidata ids of the maestros each curated music wave lists, by status."""
        out: dict[str, set[str]] = {}
        for r in self.wave_maestros:
            if (r.get("status") or "confirmed") == status and r.get("wikidata"):
                out.setdefault(r["wave"], set()).add(r["wikidata"])
        return out

    def waves_for(self, industry: str, year: int | None, kind: str = "era") -> list[str]:
        """Waves whose year rule alone places a film of that industry and year (eras, by default)."""
        if year is None:
            return []
        return [w["id"] for w in self.waves.values()
                if w["industry"] == industry and w["kind"] == kind and w["rule"].strip() == "year"
                and w["start"] <= year <= (w["end"] or 9999)]


def load(folder: Path = DEFAULT_DIR) -> Atlas:
    places = Places()
    for r in _rows(folder / "places.tsv"):
        r["aliases"] = _split(r.get("aliases", ""))
        r["roles"] = _split(r.get("roles", ""))
        places.rows[r["id"]] = r
    for pid, r in places.rows.items():
        for name in [r["name"], *r["aliases"]]:
            places.index.setdefault(_key(name), pid)
    genres = Genres()
    for r in _rows(folder / "genres.tsv"):
        r["maps_from"] = _split(r.get("maps_from", ""))
        genres.rows[r["id"]] = r
        for m in r["maps_from"]:
            src, _, label = m.partition(":")
            genres.index.setdefault((src.strip(), _key(label)), r["id"])
        if r.get("wikidata"):
            genres.by_qid.setdefault((r["kind"], r["wikidata"]), r["id"])
    waves = {}
    for r in _rows(folder / "waves.tsv"):
        r["start"], r["end"] = _year(r.get("start", "")), _year(r.get("end", ""))
        r["sources"] = _split(r.get("sources", ""))
        waves[r["id"]] = r
    wave_films = _rows(folder / "wave_films.tsv") if (folder / "wave_films.tsv").exists() else []
    atlas = Atlas(places, genres, waves, wave_films)
    for r in _rows(folder / "industries.tsv") if (folder / "industries.tsv").exists() else []:
        r["domains"] = set(_split(r.get("domains", "")))
        r["sources"] = _split(r.get("sources", ""))
        langs = {}
        for pair in _split(r.get("languages", "")):
            k, _, v = pair.partition("=")
            langs["*" if k.strip() == "*" else _key(k)] = v.strip()
        r["languages"] = langs
        spans = []
        for s in _split(r.get("places", "")):
            pid, _, yrs = s.partition(":")
            lo, _, hi = yrs.partition("-") if yrs else ("", "", "")
            spans.append((pid.strip(), _year(lo), _year(hi)))
        r["places"] = spans
        atlas.industries[r["id"]] = r
    if (folder / "wave_maestros.tsv").exists():
        for r in _rows(folder / "wave_maestros.tsv"):
            r["sources"] = _split(r.get("sources", ""))
            atlas.wave_maestros.append(r)
    for r in _rows(folder / "studios.tsv") if (folder / "studios.tsv").exists() else []:
        r["aliases"] = _split(r.get("aliases", ""))
        r["sources"] = _split(r.get("sources", ""))
        atlas.studios[r["id"]] = r
        for name in [r["name"], *r["aliases"]]:
            atlas.studio_index.setdefault(_key(name), r["id"])
    return atlas


def parse_rule(rule: str) -> list[list[tuple[str, str]]]:
    """'curated; year + genre=musical' -> [[('curated','')], [('year',''), ('genre','musical')]]."""
    alts = []
    for alt in _split(rule, ";"):
        terms = []
        for t in alt.split(" + "):
            name, _, value = t.strip().partition("=")
            terms.append((name.strip(), value.strip()))
        alts.append(terms)
    return alts


def _tree_problems(rows: dict[str, dict[str, Any]], what: str) -> list[str]:
    out = []
    for rid, r in rows.items():
        seen, cur = {rid}, r.get("parent")
        while cur:
            if cur not in rows:
                out.append(f"{what} {rid}: parent {cur} is not in the table")
                break
            if cur in seen:
                out.append(f"{what} {rid}: parent chain loops")
                break
            seen.add(cur)
            cur = rows[cur].get("parent")
    return out


def check(atlas: Atlas, folder: Path = DEFAULT_DIR) -> list[str]:
    """Every problem in the tables; [] when they are sound."""
    out: list[str] = []
    seen_alias: dict[str, str] = {}
    for sid, r in atlas.studios.items():
        if r.get("place") and r["place"] not in atlas.places.rows:
            out.append(f"studio {sid}: place {r['place']} is not in places.tsv")
        if r.get("wikidata") and not re.fullmatch(r"Q\d+", r["wikidata"]):
            out.append(f"studio {sid}: wikidata {r['wikidata']!r} is not a QID")
        if not any(u.startswith("https://") for u in r["sources"]):
            out.append(f"studio {sid}: no https source")
        for name in [r["name"], *r["aliases"]]:
            other = seen_alias.setdefault(_key(name), sid)
            if other != sid:
                out.append(f"studio name {name!r} names both {other} and {sid}")
    for iid, r in atlas.industries.items():
        for pid, lo, hi in r["places"]:
            if pid not in atlas.places.rows:
                out.append(f"industry {iid}: place {pid} is not in places.tsv")
            if lo is not None and hi is not None and hi < lo:
                out.append(f"industry {iid}: span {pid} ends before it starts")
        if r["country"] and atlas.places.rows.get(r["country"], {}).get("kind") != "country":
            out.append(f"industry {iid}: country {r['country']} is not a country in places.tsv")
        for g in [r["genre"], *r["languages"].values()]:
            if g and g not in atlas.genres.rows:
                out.append(f"industry {iid}: genre {g} is not in genres.tsv")
        if r.get("wikidata") and not QID.match(r["wikidata"]):
            out.append(f"industry {iid}: wikidata {r['wikidata']!r} is not a QID")
        if not any(u.startswith("https://") for u in r["sources"]):
            out.append(f"industry {iid}: no https source")
        for d in r["domains"]:
            other = atlas.industry_for_host(d)
            if other != iid:
                out.append(f"industry host {d} names both {other} and {iid}")
    for w in atlas.waves.values():
        if atlas.industries and w["industry"] not in atlas.industries and w["industry"] != MUSIC:
            out.append(f"wave {w['id']}: industry {w['industry']} is not in industries.tsv")
    for name in ("places", "genres", "waves"):
        ids = [r["id"] for r in _rows(folder / f"{name}.tsv")]
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup:
            out.append(f"{name}: duplicate ids {', '.join(dup)}")
        for r in _rows(folder / f"{name}.tsv"):
            if "_extra" in r:
                out.append(f"{name} line {r['_line']}: more cells than the header")
            if not r["id"] or not r.get("name"):
                out.append(f"{name} line {r['_line']}: id and name are required")
    P = atlas.places.rows
    out += _tree_problems(P, "place")
    for pid, r in P.items():
        if r["kind"] not in PLACE_KINDS:
            out.append(f"place {pid}: kind {r['kind']!r} is not one of {sorted(PLACE_KINDS)}")
        if r["kind"] != "world" and not r["parent"]:
            out.append(f"place {pid}: needs a parent")
        if r["wikidata"] and not QID.match(r["wikidata"]):
            out.append(f"place {pid}: wikidata {r['wikidata']!r} is not a QID")
        if r["kind"] in {"city", "country", "state"} and not (r["lat"] and r["lon"]):
            out.append(f"place {pid}: {r['kind']} needs coordinates")
        for k in ("lat", "lon"):
            if r[k]:
                try:
                    v = float(r[k])
                    if abs(v) > (90 if k == "lat" else 180):
                        out.append(f"place {pid}: {k} out of range")
                except ValueError:
                    out.append(f"place {pid}: {k} {r[k]!r} is not a number")
        bad = set(r["roles"]) - PLACE_ROLES
        if bad:
            out.append(f"place {pid}: unknown roles {sorted(bad)}")
        if r["kind"] == "country" and not re.fullmatch(r"[a-z]{3}", pid):
            out.append(f"place {pid}: country ids are ISO 3166 alpha-3 in lower case")
    names: dict[str, str] = {}
    for pid, r in P.items():
        for n in [r["name"], *r["aliases"]]:
            k = _key(n)
            if k in names and names[k] != pid:
                out.append(f"place name {n!r} is used by both {names[k]} and {pid}")
            names.setdefault(k, pid)
    G = atlas.genres.rows
    out += _tree_problems(G, "genre")
    for gid, r in G.items():
        if r["kind"] not in GENRE_KINDS:
            out.append(f"genre {gid}: kind {r['kind']!r} is not one of {sorted(GENRE_KINDS)}")
        if r["parent"] and r["parent"] in G and G[r["parent"]]["kind"] != r["kind"]:
            out.append(f"genre {gid}: its parent {r['parent']} is of another kind")
        if r["wikidata"] and not QID.match(r["wikidata"]):
            out.append(f"genre {gid}: wikidata {r['wikidata']!r} is not a QID")
        for m in r["maps_from"]:
            if ":" not in m:
                out.append(f"genre {gid}: maps_from {m!r} needs source:label")
    seen_map: dict[tuple[str, str], str] = {}
    for gid, r in G.items():
        for m in r["maps_from"]:
            src, _, label = m.partition(":")
            k = (src.strip(), _key(label))
            if k in seen_map and seen_map[k] != gid:
                out.append(f"genre label {m!r} maps to both {seen_map[k]} and {gid}")
            seen_map.setdefault(k, gid)
    W = atlas.waves
    for wid, r in W.items():
        if r["kind"] not in WAVE_KINDS:
            out.append(f"wave {wid}: kind {r['kind']!r} is not one of {sorted(WAVE_KINDS)}")
        if r["start"] is None:
            out.append(f"wave {wid}: start year is required")
        elif r["end"] is not None and r["end"] < r["start"]:
            out.append(f"wave {wid}: ends before it starts")
        if not r["sources"]:
            out.append(f"wave {wid}: every wave needs at least one source")
        for s in r["sources"]:
            if not s.startswith("https://"):
                out.append(f"wave {wid}: source {s!r} is not an https URL")
        if not r.get("definition"):
            out.append(f"wave {wid}: needs a definition")
        if r["wikidata"] and not QID.match(r["wikidata"]):
            out.append(f"wave {wid}: wikidata {r['wikidata']!r} is not a QID")
        if not r.get("rule"):
            out.append(f"wave {wid}: needs a rule")
        for alt in parse_rule(r.get("rule", "")):
            for name, value in alt:
                base = name.split(":")[0]
                if base not in RULE_TERMS:
                    out.append(f"wave {wid}: unknown rule term {name!r}")
                if base == "genre" and value and f"film-{value}" not in G:
                    out.append(f"wave {wid}: rule genre {value!r} is not a film genre (film-{value})")
                if base == "style":
                    for v in _split(value, ","):
                        if G.get(v, {}).get("kind") != "music":
                            out.append(f"wave {wid}: rule style {v!r} is not a music genre")
                if base == "place":
                    for v in _split(value, ","):
                        if v not in P:
                            out.append(f"wave {wid}: rule place {v!r} is not in places.tsv")
                if base in ("style", "place") and r["industry"] != MUSIC:
                    out.append(f"wave {wid}: {base}= rules are for music waves (industry {MUSIC})")
        if r["industry"] == MUSIC and r["kind"] != "movement":
            out.append(f"wave {wid}: music waves are movements (they overlap; no era tiles a music timeline)")
    eras: dict[str, list[dict[str, Any]]] = {}
    for r in W.values():
        if r["kind"] == "era" and r["start"] is not None:
            eras.setdefault(r["industry"], []).append(r)
    for ind, rs in eras.items():
        rs.sort(key=lambda r: r["start"])
        for a, b in zip(rs, rs[1:]):
            if a["end"] is None or a["end"] >= b["start"]:
                out.append(f"waves: eras {a['id']} and {b['id']} of {ind} overlap")
            elif b["start"] > a["end"] + 1:
                out.append(f"waves: gap between eras {a['id']} and {b['id']} of {ind}")
    seen_member: set[tuple[str, str]] = set()
    for r in atlas.wave_maestros:
        w = W.get(r.get("wave", ""))
        what = f"wave_maestros {r.get('wave')} {r.get('name') or r.get('wikidata')}"
        if not w:
            out.append(f"{what}: wave not in waves.tsv")
        elif w["industry"] != MUSIC or not any(t[0] == "curated" for alt in parse_rule(w["rule"]) for t in alt):
            out.append(f"{what}: only a music wave whose rule says curated takes a maestro list")
        if not QID.match(r.get("wikidata") or ""):
            out.append(f"{what}: wikidata id missing or malformed")
        if (r.get("status") or "confirmed") not in ("confirmed", "proposed"):
            out.append(f"{what}: status must be confirmed or proposed")
        if not r["sources"]:
            out.append(f"{what}: needs a source")
        key = (r.get("wave", ""), r.get("wikidata", ""))
        if key in seen_member:
            out.append(f"{what}: listed twice")
        seen_member.add(key)
    return out


def coverage(atlas: Atlas, register: dict[str, Any] | None = None,
             canons: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """How much of a register snapshot (films' banners and subjects) and canon snapshots (song
    categories) the tables cover, with the labels left over, most frequent first."""
    rep: dict[str, Any] = {}
    if register:
        films = register.get("films", [])
        placed = 0
        unplaced: dict[str, int] = {}
        subj_hit = subj_tot = 0
        unmapped: dict[str, int] = {}
        for f in films:
            ids = [p for b in (f.get("banner") or []) for p in atlas.places.find(b)]
            if ids:
                placed += 1
            else:
                for b in f.get("banner") or []:
                    tail = b.rsplit(",", 1)[-1].strip() if "," in b else ""
                    if tail:
                        unplaced[tail] = unplaced.get(tail, 0) + 1
            for g in f.get("genre") or []:
                subj_tot += 1
                if atlas.genres.lookup("hfgk", g):
                    subj_hit += 1
                else:
                    unmapped[g] = unmapped.get(g, 0) + 1
        rep["register"] = {
            "films": len(films), "with_banner": sum(1 for f in films if f.get("banner")), "placed": placed,
            "unplaced_labels": sorted(unplaced.items(), key=lambda x: -x[1])[:40],
            "subjects": subj_tot, "subjects_mapped": subj_hit,
            "unmapped_subjects": sorted(unmapped.items(), key=lambda x: -x[1])[:40],
            "eras": _era_counts(atlas, films, "bollywood"),
        }
    if canons:
        hit = tot = 0
        left: dict[str, int] = {}
        for snap in canons:
            for u in snap.get("units", []):
                for c in u.get("category") or []:
                    tot += 1
                    if atlas.genres.lookup("hindigeetmala", c):
                        hit += 1
                    else:
                        left[c] = left.get(c, 0) + 1
        rep["categories"] = {"labels": tot, "mapped": hit,
                             "unmapped": sorted(left.items(), key=lambda x: -x[1])}
    return rep


def _era_counts(atlas: Atlas, films: list[dict[str, Any]], industry: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in films:
        for w in atlas.waves_for(industry, f.get("year")):
            out[w] = out.get(w, 0) + 1
    return out


# ---- tagging films -------------------------------------------------------------

STREAMING = {"netflix", "amazonprimevideo", "primevideo", "amazonstudios", "disney+", "disneyplus", "disney+hotstar",
             "hotstar", "jiohotstar", "zee5", "jiocinema", "sonyliv", "appletv+", "appletvplus", "hbomax", "max",
             "hulu", "paramount+", "peacock", "mxplayer", "voot", "altbalaji", "erosnow"}


def _skey(s: str) -> str:
    return re.sub(r"[^a-z0-9+]", "", fold(s))


def _title_key(title: str, year: Any) -> str:
    return f"{_key(title)}|{year or ''}"


def _film_facts(f: dict[str, Any]) -> dict[str, Any]:
    """What tagging reads from a register film or a canon container, whichever spelling it uses."""
    def qids(v):
        return {x.get("qid") for x in (v or []) if isinstance(x, dict) and x.get("qid")}
    return {
        "title": f.get("title") or "", "year": f.get("year"), "wikidata": f.get("wikidata"),
        "banner": f.get("banner") or [], "subject": f.get("genre") or f.get("subject") or [],
        "country": f.get("country") or [], "wd_genre": qids(f.get("wd_genre")),
        "wd_genre_labels": {x["qid"]: x.get("label") or "" for x in f.get("wd_genre") or [] if isinstance(x, dict) and x.get("qid")}, "movement": qids(f.get("movement")),
        "channels": [*(f.get("broadcaster") or []), *(f.get("dist") or [])],
        "prod": [*(f.get("prod") or []), *(f.get("banner") or [])], "released": f.get("released") or "",
    }


def tag_film(atlas: Atlas, f: dict[str, Any], industry: str) -> dict[str, Any]:
    """Place, film genres and waves for one film, each with where it came from:
    {"place": [{"id", "src"}], "genre": [{"id", "src"}], "wave": [{"id", "by"}]}.
    `src` names the field read (banner, country, subject, wikidata); `by` the rule that placed the film
    (year, a Wikidata statement, genre, release, a reviewed list). Nothing here is a guess."""
    x = _film_facts(f)
    places: list[dict[str, str]] = []
    for b in x["banner"]:
        for pid in atlas.places.find(b):
            if all(p["id"] != pid for p in places):
                places.append({"id": pid, "src": "banner"})
    if not places:
        for name in x["prod"]:
            sid = atlas.studio(name)
            pid = atlas.studios[sid].get("place") if sid else None
            if pid and all(p["id"] != pid for p in places):
                places.append({"id": pid, "src": "studio"})
    if not places:
        for c in x["country"]:
            pid = atlas.places.index.get(_key(c))
            if pid and atlas.places.rows[pid]["kind"] == "country" and all(p["id"] != pid for p in places):
                places.append({"id": pid, "src": "country"})
    genres: list[dict[str, str]] = []
    for label in x["subject"]:
        for gid in atlas.genres.lookup_all("hfgk", label) or atlas.genres.lookup_all("wikipedia", label):
            if all(g["id"] != gid for g in genres):
                genres.append({"id": gid, "src": "subject"})
    for q in sorted(x["wd_genre"]):
        gid = atlas.genres.by_qid.get(("film", q))
        # a genre item the tree does not list ("romantic comedy film", "action thriller") is read by its label
        found = [gid] if gid else atlas.genres.lookup_all(
            "wikipedia", re.sub(r"\s+film$", "", x["wd_genre_labels"].get(q, "")))
        for gid in found:
            if all(g["id"] != gid for g in genres):
                genres.append({"id": gid, "src": "wikidata"})
    gids = {g["id"] for g in genres}
    year = x["year"] if isinstance(x["year"], int) else None
    listed = atlas.listed()
    waves: list[dict[str, str]] = []
    for w in atlas.waves.values():
        if w["industry"] != industry or year is None:
            continue
        if not (w["start"] <= year <= (w["end"] or 9999)):
            continue
        by = None
        for alt in parse_rule(w["rule"]):
            ok, why = True, []
            for name, value in alt:
                base, _, prop = name.partition(":")
                if base == "year":
                    why.append("year")
                elif base == "curated":
                    have = listed.get(w["id"], set())
                    ok = _title_key(x["title"], year) in have or bool(x["wikidata"]) and x["wikidata"] in have
                    why.append("reviewed list")
                elif base == "wikidata":
                    p, _, q = value.partition("=") if not prop else (prop, "", value)
                    have = x["movement"] if p == "P135" else x["wd_genre"] if p == "P136" else set()
                    ok = q in have
                    why.append(f"wikidata {p}")
                elif base == "genre":
                    ok = f"film-{value}" in gids
                    why.append(f"genre {value}")
                elif base == "release":
                    ok = value == "streaming" and any(_skey(c) in STREAMING for c in x["channels"])
                    why.append("released on streaming")
                elif base == "released_before":
                    ok = bool(x["released"]) and x["released"] < value
                    why.append(f"released before {value}")
                elif base == "studio" and atlas.studio(value):
                    ok = any(atlas.studio(p) == atlas.studio(value) for p in x["prod"])
                elif base in ("producer", "studio"):
                    ok = any(_key(value) in _key(p) for p in x["prod"])
                    why.append(f"{base} {value}")
                elif base == "films":
                    names = {_title_key(t.rsplit(" ", 1)[0], t.rsplit(" ", 1)[-1]) for t in value.split(",")}
                    ok = _title_key(x["title"], year) in names
                    why.append("named in the source")
                else:
                    ok = False
                if not ok:
                    break
            if ok:
                by = " + ".join(why)
                break
        if by:
            waves.append({"id": w["id"], "by": by})
    return {"place": places, "genre": genres, "wave": waves}


def tag_register(atlas: Atlas, snap: dict[str, Any], industry: str) -> dict[str, Any]:
    """Tag every film of a register snapshot in place (`atlas` on each film) and return counts."""
    counts: dict[str, dict[str, int]] = {"place": {}, "genre": {}, "wave": {}}
    untagged = {"place": 0, "genre": 0}
    for f in snap.get("films", []):
        t = tag_film(atlas, f, industry)
        f["atlas"] = t
        for k in ("place", "genre", "wave"):
            for e in t[k]:
                counts[k][e["id"]] = counts[k].get(e["id"], 0) + 1
        for k in untagged:
            untagged[k] += not t[k]
    snap["atlas"] = {"industry": industry, "counts": counts, "untagged": untagged}
    return snap["atlas"]


# ---- tagging canons -------------------------------------------------------------

# Hindi Geetmala marks a song from an album or a concert with one of these categories (any spelling).
NON_FILM_LABEL = re.compile(r"^\s*(non[\s-]*film(i)?(\s+album)?\s*(\(.*\))?|live performance)\s*$", re.IGNORECASE)


class RegisterIndex:
    """A register snapshot's films, found by Wikidata id or by title and year (also its other titles)."""

    def __init__(self, snap: dict[str, Any], industry: str):
        self.industry = industry
        self.slug = (snap.get("register") or {}).get("slug", "")
        self.by_qid: dict[str, dict[str, Any]] = {}
        self.by_title: dict[str, list[dict[str, Any]]] = {}
        self.by_skel: dict[tuple[str, Any], list[dict[str, Any]]] = {}
        for f in snap.get("films", []):
            if f.get("wikidata"):
                self.by_qid.setdefault(f["wikidata"], f)
            for t in {f.get("title") or "", *(f.get("alt") or []), *(f.get("aka") or [])}:
                if t:
                    self.by_title.setdefault(_key(t), []).append(f)
                    sk = skeleton(fold(t))
                    if len(sk) >= SKELETON_MIN and f not in self.by_skel.setdefault((sk, f.get("year")), []):
                        self.by_skel[(sk, f.get("year"))].append(f)

    def find(self, title: str, year: Any, wikidata: str | None = None, alts: list[str] | tuple = ()) -> dict | None:
        """The register's film: same Wikidata id; else same title and year; else one film of that title a year
        off; an undated film only when the register has one film of that title."""
        if wikidata and wikidata in self.by_qid:
            return self.by_qid[wikidata]
        cands: dict[int, dict[str, Any]] = {}
        for t in [title, *alts]:
            for f in self.by_title.get(_key(t or ""), []):
                cands[id(f)] = f
        fs = list(cands.values())
        if not fs and isinstance(year, int):
            # a transliteration that spells the vowels its own way ('Roti Kapada Aur Makaan'): same consonants, same year
            sk = skeleton(fold(title or ""))
            hits = self.by_skel.get((sk, year), []) if len(sk) >= SKELETON_MIN else []
            return hits[0] if len(hits) == 1 else None
        if not fs:
            return None
        if isinstance(year, int):
            exact = [f for f in fs if f.get("year") == year]
            if len(exact) == 1:
                return exact[0]
            near = [f for f in fs if isinstance(f.get("year"), int) and abs(f["year"] - year) == 1]
            return near[0] if not exact and len(near) == 1 else None
        return fs[0] if len(fs) == 1 else None


def _hosts(c: dict[str, Any]) -> list[str]:
    from urllib.parse import urlparse
    out = []
    for link in c.get("links") or []:
        h = urlparse(link.get("url") or "").netloc
        if h and h not in out:
            out.append(h)
    return out


SOUNDTRACK_NOTE = re.compile(r"\s*[\(\[][^)\]]*(soundtrack|motion picture|score|o\.?s\.?t)[^)\]]*[\)\]]\s*$|"
                             r"\s*[-:]?\s*(original\s+)?(motion picture\s+)?(soundtrack|score|o\.?s\.?t\.?)\s*$", re.IGNORECASE)


def _title_variants(title: str) -> list[str]:
    """A release title read as a film title: 'Dead Man Walking: Music From and Inspired by the Motion Picture',
    'Lover (Original Motion Picture Soundtrack)' and 'Kuch Naa Kaho - Erzähl mir nichts von Liebe' also give
    the part before the note or subtitle."""
    out = []
    t = SOUNDTRACK_NOTE.sub("", title or "").strip()
    if t and t != title:
        out.append(t)
    for sep in (":", " - "):
        head, _, rest = (title or "").partition(sep)
        if rest and re.search(r"soundtrack|motion picture|\bfilm\b|\bscore\b|music from", rest, re.IGNORECASE):
            out.append(head.strip())
    return [x for x in dict.fromkeys(out) if x]


# containers that are never films: their songs are non-film songs (a session's place is where it was recorded)
NON_FILM_KINDS = {"album", "session", "concert", "live", "single", "ep", "compilation", "broadcast"}


def _is_album(c: dict[str, Any]) -> bool:
    k = c.get("kind")
    return bool(NON_FILM_KINDS & set(k if isinstance(k, list) else [k]))


def home_of(atlas: Atlas, entry: dict[str, Any] | None) -> dict[str, Any]:
    """A maestro's home place and genres from the explorer catalogue entry (country, genre)."""
    entry = entry or {}
    pid = atlas.places.index.get(_key(entry.get("country") or ""))
    # only a genre the catalogue names whole: a mixed label ('Qawwali and film songs') says nothing of one song
    g = atlas.genres.lookup("catalogue", entry.get("genre") or "")
    if entry.get("atlas_genre") in atlas.genres.rows:  # the catalogue may name the atlas genre itself
        g = entry["atlas_genre"]
    # the home city: where the maestro lived and worked (catalogue `city`, a place id or name), not the birthplace
    c = entry.get("city") or ""
    city = c if c in atlas.places.rows else atlas.places.index.get(_key(c)) if c else None
    return {"place": pid, "city": city, "qid": entry.get("wikidata"), "genres": [g] if g else []}


def home_industry(atlas: Atlas, home: dict[str, Any]) -> str | None:
    """The canon's main industry: the first with a register whose country is the maestro's home, else the first
    of that country."""
    of_home = [i for i, r in atlas.industries.items() if r["country"] and r["country"] == home.get("place")]
    with_reg = [i for i in of_home if atlas.industries[i].get("register")]
    return (with_reg or of_home or [None])[0]


def _under(atlas: Atlas, gid: str, anc: str) -> bool:
    cur, seen = gid, set()
    while cur and cur not in seen:
        if cur == anc:
            return True
        seen.add(cur)
        cur = atlas.genres.rows.get(cur, {}).get("parent")
    return False


def tag_container(atlas: Atlas, c: dict[str, Any], default: str,
                  registers: dict[str, RegisterIndex] | None = None) -> dict[str, Any]:
    """Tags for one canon container: an album gets none of its own (its songs take the maestro's home); a film
    is found in its industry's register when there is one (its banner, studio and subjects come from there),
    and takes its industry's place when neither the film nor the register names one."""
    if _is_album(c):
        return {"film": False, "industry": None, "place": [], "genre": [], "wave": []}
    registers = registers or {}
    host_ind = [i for i in (atlas.industry_for_host(h) for h in _hosts(c)) if i]
    host_ind = list(dict.fromkeys(host_ind))
    order = host_ind or [default, *[i for i in registers if i != default]]
    match, ind = None, None
    for i in order:
        reg = registers.get(i)
        if reg and i != order[0] and not isinstance(c.get("year"), int):
            continue  # an undated film is looked for only in its own industry's register
        alts = [*(c.get("alt_titles") or []), *_title_variants(c.get("title") or "")]
        f = reg.find(c.get("title") or "", c.get("year"), c.get("wikidata"), alts) if reg else None
        if f:
            match, ind = f, i
            break
    if ind is None and len(host_ind) == 1:
        ind = host_ind[0]
    elif ind is None and len(host_ind) > 1:
        # a specific host (one industry's own film site) beats the general Hindi film sites
        own = [i for i in host_ind if not atlas.industries[i].get("register")]
        ind = own[0] if len(own) == 1 else None
    facts = dict(match) if match else {}
    for k in ("title", "year", "banner", "subject", "language", "wikidata"):
        if c.get(k) and not facts.get(k):
            facts[k] = c[k]
    t = tag_film(atlas, facts, ind or default) if ind else {"place": [], "genre": [], "wave": []}
    if ind and not t["place"]:
        y = facts.get("year") if isinstance(facts.get("year"), int) else None
        pid = atlas.industry_place(ind, y)
        if pid:
            t["place"] = [{"id": pid, "src": "industry"}]
    langs = [*(c.get("language") or []), *(facts.get("lang") or [])]
    music = atlas.industry_genre(ind, langs) if ind else None
    return {"film": True, "industry": ind, "register_film": match.get("id") if match else None,
            "languages": list(dict.fromkeys(x.strip().title() for x in langs if x)),
            "music": {"id": music[0], "src": music[1]} if music else None, **t}


def tag_unit(atlas: Atlas, u: dict[str, Any], c: dict[str, Any] | None, home: dict[str, Any]) -> dict[str, Any]:
    """A song's place, genres and waves. A film song takes them through its film (genre: its industry's or its
    language's film song, plus the forms and themes Hindi Geetmala names); a song from an album, a session, a
    concert or no container takes where it was recorded (a session's place), else the maestro's home city, else
    the home country (`src` says which), and its own non-film genre. Every song then joins the music waves whose
    rules its year, genres, place or maestro meet (`music_waves`); a film song also keeps its film's waves."""
    ct = (c or {}).get("atlas") or {}
    cats = [x for x in u.get("category") or [] if x]
    film = bool(ct.get("film"))
    genres: list[dict[str, str]] = []

    def add(gid: str | None, src: str) -> None:
        if gid and all(g["id"] != gid for g in genres):
            genres.append({"id": gid, "src": src})

    if film:
        music = ct.get("music") or {}
        add(music.get("id"), music.get("src", "industry"))
        base = music.get("id")
        for label in cats:
            gid = atlas.genres.lookup("hindigeetmala", label)
            if not gid:
                continue
            row = atlas.genres.rows[gid]
            # a film form (ghazal, qawwali, mujra) is kept only under its own industry's film song
            if row["kind"] == "music" and _under(atlas, gid, "film-song") and not (base and _under(atlas, gid, base)):
                continue
            add(gid, "category")
        if (u.get("styles") or u.get("raga")) and base == "hindi-film-song":
            add("filmi-classical", "raga")
        place = list(ct.get("place") or [])
        year = (c or {}).get("year") if isinstance((c or {}).get("year"), int) else u.get("year")
        waves = list(ct.get("wave") or [])
        waves += [w for w in music_waves(atlas, year, genres, place, home.get("qid")) if w not in waves]
        return {"film": True, "industry": ct.get("industry"), "place": place, "genre": genres, "wave": waves}
    for label in cats:
        if NON_FILM_LABEL.match(label):
            continue
        gid = atlas.genres.lookup("hindigeetmala-nonfilm", label) or atlas.genres.lookup("hindigeetmala", label)
        if gid and not _under(atlas, gid, "film-song"):
            add(gid, "category")
    kinds = u.get("kind") or []
    for k in kinds if isinstance(kinds, list) else [kinds]:
        add(atlas.genres.lookup("kind", k or ""), "kind")  # a work's own kind: a film score is a film score
    if not any(atlas.genres.rows[g["id"]]["kind"] == "music" for g in genres):
        for gid in home.get("genres") or []:
            if not _under(atlas, gid, "film-song"):
                add(gid, "maestro")
    if not any(atlas.genres.rows[g["id"]]["kind"] == "music" for g in genres) and home.get("place"):
        # a non-film song no label names: the home country's plain non-film song (genres.tsv nonfilm-home:<place>)
        add(atlas.genres.lookup("nonfilm-home", home["place"]), "maestro")
    place = recorded_place(atlas, c)
    if not place and home.get("city"):
        place = [{"id": home["city"], "src": "home city"}]
    if not place and home.get("place"):
        place = [{"id": home["place"], "src": "home country"}]
    year, ysrc = song_year(u, c, home.get("cutoff"))
    waves = music_waves(atlas, year, genres, place, home.get("qid"))
    out = {"film": False, "industry": None, "place": place, "genre": genres, "wave": waves}
    if year is not None and ysrc != "song":
        out.update(year=year, year_src=ysrc)
    return out


def song_year(u: dict[str, Any], c: dict[str, Any] | None, cutoff: int | None = None) -> tuple[Any, str]:
    """A non-film song's year: its own, else its container's, else its first release when that falls within the
    maestro's working life (`cutoff`: the pack's reissues_after, else the death year); a later first release is a
    reissue and dates nothing."""
    if isinstance(u.get("year"), int):
        return u["year"], "song"
    if isinstance((c or {}).get("year"), int):
        return c["year"], "container"
    ry = u.get("release_year")
    ys = [y for y in (ry if isinstance(ry, list) else [ry]) if isinstance(y, int)]
    if ys and (cutoff is None or min(ys) <= cutoff):
        return min(ys), "first release"
    return None, "none"


def recorded_place(atlas: Atlas, c: dict[str, Any] | None) -> list[dict[str, str]]:
    """Where a non-film container was recorded: the place its own `place` field names ('RCA Victor Studio,
    800 17th Ave. South, Nashville, TN'), a city before a country."""
    if not c:
        return []
    labels = c.get("place") or []
    found: list[str] = []
    for label in labels if isinstance(labels, list) else [labels]:
        for pid in atlas.places.find(str(label)):
            if pid not in found:
                found.append(pid)
    cities = [p for p in found if atlas.places.rows[p]["kind"] != "country"]
    return [{"id": p, "src": "recorded"} for p in (cities or found)[:1]]


def music_waves(atlas: Atlas, year: Any, genres: list[dict[str, str]], places: list[dict[str, str]],
                qid: str | None) -> list[dict[str, str]]:
    """The music waves a song joins: its year in the wave's span and, per the wave's rule, one of its genres
    under a `style=` genre, its place in or under a `place=` place, or its maestro on the wave's reviewed list
    (`curated`, confirmed rows of wave_maestros.tsv). `by` says which terms placed it."""
    if not isinstance(year, int):
        return []
    gids = [g["id"] for g in genres]
    pids: set[str] = set()
    for p in places:
        pids.add(p["id"])
        pids.update(atlas.places.ancestors(p["id"]))
    members = atlas.wave_members()
    out = []
    for w in atlas.waves.values():
        if w["industry"] != MUSIC or w["start"] is None or not (w["start"] <= year <= (w["end"] or 9999)):
            continue
        for alt in parse_rule(w["rule"]):
            ok, why = True, []
            for name, value in alt:
                vals = [v.strip() for v in value.split(",") if v.strip()]
                if name == "year":
                    why.append("year")
                elif name == "style":
                    hit = next((s for s in vals if any(_under(atlas, g, s) for g in gids)), None)
                    ok = hit is not None
                    why.append(f"style {hit}")
                elif name == "place":
                    hit = next((v for v in vals if v in pids), None)
                    ok = hit is not None
                    why.append(f"place {hit}")
                elif name == "curated":
                    ok = bool(qid) and qid in members.get(w["id"], set())
                    why.append("reviewed maestro list")
                else:
                    ok = False
                if not ok:
                    break
            if ok:
                out.append({"id": w["id"], "by": " + ".join(why)})
                break
    return out


def tag_canon(atlas: Atlas, snap: dict[str, Any], industry: str, registers: dict[str, RegisterIndex] | None = None,
              home: dict[str, Any] | None = None) -> dict[str, Any]:
    """Tag a canon snapshot in place: each container (`atlas` on it: film or album, industry, place, film genres,
    waves) and each tiered song (`atlas` on the unit). Units with no tier are not in the canon yet and stay untagged.
    `industry` is the canon's main industry, tried first for films no host names."""
    counts: dict[str, dict[str, int]] = {"place": {}, "genre": {}, "wave": {}, "industry": {}}
    untagged = {"place": 0, "genre": 0, "untiered": 0, "unknown_industry_films": 0}
    m = snap.get("maestro") or {}
    # a container with no kind of its own is of the pack's container type (an album canon's albums are albums)
    default_kind = m.get("container") if m.get("container") in NON_FILM_KINDS else None
    for c in (snap.get("containers") or {}).values():
        c["atlas"] = tag_container(atlas, c if c.get("kind") or not default_kind else {**c, "kind": default_kind},
                                   industry, registers)
        if c["atlas"]["film"] and not c["atlas"]["industry"]:
            untagged["unknown_industry_films"] += 1
    home = dict(home or {})
    cut = m.get("reissues_after") or m.get("died")
    home.setdefault("cutoff", cut if isinstance(cut, int) else None)
    conts = snap.get("containers") or {}
    for u in snap.get("units", []):
        if not u.get("tier"):
            untagged["untiered"] += 1
            u.pop("atlas", None)
            continue
        c = conts.get(str(u.get("container"))) if u.get("container") is not None else None
        t = tag_unit(atlas, u, c, home)
        u["atlas"] = t
        for k in ("place", "genre", "wave"):
            for e in t[k]:
                counts[k][e["id"]] = counts[k].get(e["id"], 0) + 1
        key = t["industry"] or ("non-film" if not t["film"] else "unknown")
        counts["industry"][key] = counts["industry"].get(key, 0) + 1
        untagged["place"] += not t["place"]
        untagged["genre"] += not any(atlas.genres.rows[g["id"]]["kind"] == "music" for g in t["genre"])
    snap["atlas"] = {"industry": industry, "counts": counts, "untagged": untagged}
    return snap["atlas"]


def report(atlas: Atlas, snap: dict[str, Any], industry: str, out: Path, sample: int = 50) -> dict[str, Any]:
    """The tagging review for a register snapshot: summary.json (by decade: films, with a city, with only a
    country, with a genre, per wave; counts per place, genre and wave), to-review.csv (films whose tags need a
    person: several cities, no year) and sample.csv (a fixed random sample, spread over the decades)."""
    import random

    if "atlas" not in snap:
        tag_register(atlas, snap, industry)
    films = snap.get("films", [])
    by_dec: dict[str, dict[str, int]] = {}
    review = []
    for f in films:
        t = f["atlas"]
        y = f.get("year")
        dec = f"{y // 10 * 10}s" if isinstance(y, int) else "undated"
        d = by_dec.setdefault(dec, {"films": 0, "city": 0, "country_only": 0, "no_place": 0, "genre": 0, "wave": 0})
        d["films"] += 1
        kinds = {atlas.places.rows[p["id"]]["kind"] for p in t["place"]}
        if kinds - {"country", "state", "region", "world"}:
            d["city"] += 1
        elif t["place"]:
            d["country_only"] += 1
        else:
            d["no_place"] += 1
        d["genre"] += bool(t["genre"])
        d["wave"] += bool(t["wave"])
        for w in t["wave"]:
            d[w["id"]] = d.get(w["id"], 0) + 1
        cities = [p["id"] for p in t["place"] if atlas.places.rows[p["id"]]["kind"] == "city"]
        base = {"film_id": f.get("id"), "title": f.get("title"), "year": y, "wikidata": f.get("wikidata") or ""}
        if len(cities) > 1:
            review.append({**base, "issue": "several_cities", "detail": " | ".join(f.get("banner") or []),
                           "proposed": cities[0]})
        if not isinstance(y, int):
            review.append({**base, "issue": "no_year", "detail": "no wave can be set", "proposed": ""})
    out.mkdir(parents=True, exist_ok=True)
    summary = {"industry": industry, "films": len(films), "by_decade": dict(sorted(by_dec.items())),
               **snap["atlas"]}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), "utf-8")
    cols = ["film_id", "title", "year", "wikidata", "issue", "detail", "proposed"]
    with (out / "to-review.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, cols)
        w.writeheader()
        w.writerows(review)
    rng = random.Random(27)
    decs = sorted(by_dec)
    pick: list[dict[str, Any]] = []
    pools = {d: [f for f in films if (f"{f['year'] // 10 * 10}s" if isinstance(f.get("year"), int) else "undated") == d]
             for d in decs}
    while len(pick) < min(sample, len(films)):
        for d in decs:
            if pools[d] and len(pick) < sample:
                pick.append(pools[d].pop(rng.randrange(len(pools[d]))))
    with (out / "sample.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["film_id", "title", "year", "banner", "subject", "place", "genre", "wave"])
        for f in sorted(pick, key=lambda f: (f.get("year") or 0, f.get("title") or "")):
            t = f["atlas"]
            w.writerow([f.get("id"), f.get("title"), f.get("year"), " | ".join(f.get("banner") or []),
                        " | ".join(f.get("genre") or []),
                        "; ".join(f"{p['id']} ({p['src']})" for p in t["place"]),
                        "; ".join(f"{g['id']} ({g['src']})" for g in t["genre"]),
                        "; ".join(f"{x['id']} ({x['by']})" for x in t["wave"])])
    summary["to_review"] = len(review)
    return summary


def _decade(y: Any) -> str:
    return f"{y // 10 * 10}s" if isinstance(y, int) else "undated"


def _unit_year(u: dict[str, Any], c: dict[str, Any] | None) -> Any:
    if isinstance((u.get("atlas") or {}).get("year"), int):
        return u["atlas"]["year"]  # a non-film song dated by its container or first release
    return (c or {}).get("year") if (c or {}).get("atlas", {}).get("film") and (c or {}).get("year") else u.get("year")


def canon_summary(atlas: Atlas, snap: dict[str, Any]) -> dict[str, Any]:
    """Counts for one tagged canon: songs by industry, place, music genre, theme, wave and decade, and what is left."""
    conts = snap.get("containers") or {}
    units = [u for u in snap.get("units", []) if u.get("atlas")]
    out: dict[str, Any] = {"songs": len(snap.get("units", [])), "tagged": len(units),
                           "film": sum(u["atlas"]["film"] for u in units), **snap["atlas"]}
    music: dict[str, int] = {}
    theme: dict[str, int] = {}
    country: dict[str, int] = {}
    by_dec: dict[str, dict[str, int]] = {}
    for u in units:
        t = u["atlas"]
        c = conts.get(str(u.get("container"))) if u.get("container") is not None else None
        for g in t["genre"]:
            d = music if atlas.genres.rows[g["id"]]["kind"] == "music" else theme
            d[g["id"]] = d.get(g["id"], 0) + 1
        for p in t["place"][:1]:
            row = atlas.places.rows[p["id"]]
            cid = p["id"] if row["kind"] == "country" else next(
                (a for a in atlas.places.ancestors(p["id"]) if atlas.places.rows[a]["kind"] == "country"), p["id"])
            country[cid] = country.get(cid, 0) + 1
        d = by_dec.setdefault(_decade(_unit_year(u, c)), {"songs": 0, "film": 0, "non_film": 0, "city": 0, "wave": 0})
        d["songs"] += 1
        d["film" if t["film"] else "non_film"] += 1
        d["city"] += any(atlas.places.rows[p["id"]]["kind"] == "city" for p in t["place"])
        d["wave"] += bool(t["wave"])
    src: dict[str, int] = {}
    for u in units:
        if not u["atlas"]["film"]:
            k = (u["atlas"]["place"] or [{"src": "none"}])[0]["src"]
            src[k] = src.get(k, 0) + 1
    out["non_film_place_src"] = src
    qid = _qid_of(snap)
    proposed = {}
    for wid, qids in atlas.wave_members("proposed").items():
        w = atlas.waves.get(wid)
        if w and qid in qids:
            proposed[wid] = sum(1 for u in units if isinstance(_unit_year(u, conts.get(str(u.get("container")))), int)
                                and w["start"] <= _unit_year(u, conts.get(str(u.get("container")))) <= (w["end"] or 9999))
    out["proposed_waves"] = proposed
    out["by_country"] = dict(sorted(country.items(), key=lambda x: -x[1]))
    out["music"] = dict(sorted(music.items(), key=lambda x: -x[1]))
    out["themes"] = dict(sorted(theme.items(), key=lambda x: -x[1]))
    out["by_decade"] = dict(sorted(by_dec.items()))
    return out


def canon_review_rows(atlas: Atlas, slug: str, snap: dict[str, Any]) -> list[dict[str, Any]]:
    """Films whose industry no source settles (with tiered songs in them), and tagged songs left with no place or genre."""
    conts = snap.get("containers") or {}
    songs_in: dict[str, int] = {}
    for u in snap.get("units", []):
        if u.get("atlas") and u.get("container") is not None:
            songs_in[str(u["container"])] = songs_in.get(str(u["container"]), 0) + 1
    rows = []
    for cid, c in conts.items():
        a = c.get("atlas") or {}
        if a.get("film") and not a.get("industry") and songs_in.get(cid):
            rows.append({"canon": slug, "kind": "film", "id": cid, "title": c.get("title"), "year": c.get("year"),
                         "issue": "industry_unknown", "detail": " | ".join(_hosts(c)), "songs": songs_in[cid]})
    for u in snap.get("units", []):
        a = u.get("atlas")
        if a and a["film"] is False and not any(atlas.genres.rows[g["id"]]["kind"] == "music" for g in a["genre"]):
            rows.append({"canon": slug, "kind": "song", "id": u["id"], "title": u.get("title"), "year": u.get("year"),
                         "issue": "no_genre", "detail": " | ".join(u.get("category") or []), "songs": 1})
    return rows


def sample_songs(snaps: dict[str, dict[str, Any]], quotas: dict[str, int], seed: int = 27) -> list[dict[str, Any]]:
    """A fixed random sample of tagged songs: `quotas` songs from each canon, film and non-film songs taken in turn."""
    import random

    rng = random.Random(seed)
    out = []
    for slug, n in quotas.items():
        snap = snaps.get(slug)
        if not snap:
            continue
        conts = snap.get("containers") or {}
        pools = [[u for u in snap["units"] if u.get("atlas") and u["atlas"]["film"] is f] for f in (True, False)]
        for p in pools:
            rng.shuffle(p)
        k = 0
        while n and any(pools):
            pool = pools[k % 2] or pools[(k + 1) % 2]
            u = pool.pop()
            c = conts.get(str(u.get("container"))) if u.get("container") is not None else None
            out.append({"canon": slug, "unit": u["id"], "title": u.get("title"), "year": u.get("year"),
                        "tier": u.get("tier"), "container": (c or {}).get("title"),
                        "container_kind": "film" if u["atlas"]["film"] else ("album" if c else "none"),
                        "categories": u.get("category") or [], "atlas": u["atlas"]})
            n -= 1
            k += 1
    return out


def tag_canons(atlas: Atlas, paths: list[Path], registers: dict[str, Path], catalogue: Path | None,
               out: Path | None = None, quotas: dict[str, int] | None = None,
               write: bool = False) -> dict[str, Any]:
    """Tag every canon snapshot named (in memory unless `write`), and write the R4c review files to `out`:
    summary.json (per canon counts), to-review.csv, sample.json/.csv."""
    regs = {i: RegisterIndex(json.loads(p.read_text(encoding="utf-8")), i) for i, p in registers.items()}
    cat = json.loads(catalogue.read_text(encoding="utf-8")) if catalogue else {"maestros": []}
    by_qid = {m.get("wikidata"): m for m in cat.get("maestros", []) if m.get("wikidata")}
    snaps: dict[str, dict[str, Any]] = {}
    summary: dict[str, Any] = {}
    review: list[dict[str, Any]] = []
    for path in paths:
        snap = json.loads(path.read_text(encoding="utf-8"))
        m = snap.get("maestro") or {}
        slug = m.get("slug") or path.stem
        home = home_of(atlas, by_qid.get(_qid_of(snap) or ""))
        ind = home_industry(atlas, home) or "bollywood"
        tag_canon(atlas, snap, ind, regs, home)
        snaps[slug] = snap
        summary[slug] = {"name": m.get("name"), "home": home, **canon_summary(atlas, snap)}
        review += canon_review_rows(atlas, slug, snap)
        if write:
            path.write_text(json.dumps(snap, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    sample = sample_songs(snaps, quotas or {s: 2 for s in snaps})
    if out:
        out.mkdir(parents=True, exist_ok=True)
        (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), "utf-8")
        (out / "sample.json").write_text(json.dumps(sample, ensure_ascii=False, indent=1), "utf-8")
        cols = ["canon", "kind", "id", "title", "year", "issue", "detail", "songs"]
        with (out / "to-review.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, cols)
            w.writeheader()
            w.writerows(review)
        with (out / "sample.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["canon", "title", "year", "tier", "container", "kind", "categories", "place", "genre", "wave"])
            for s in sample:
                a = s["atlas"]
                w.writerow([s["canon"], s["title"], s["year"], s["tier"], s["container"] or "", s["container_kind"],
                            " | ".join(s["categories"]), "; ".join(f"{p['id']} ({p['src']})" for p in a["place"]),
                            "; ".join(f"{g['id']} ({g['src']})" for g in a["genre"]),
                            "; ".join(f"{x['id']} ({x['by']})" for x in a["wave"])])
    return {"summary": summary, "review": review, "sample": sample}


def _qid_of(snap: dict[str, Any]) -> str | None:
    m = snap.get("maestro") or {}
    return (m.get("ids") or {}).get("wikidata") or m.get("wikidata")


def shelves(atlas: Atlas, catalogue: dict[str, Any], one_hit: list[dict[str, str]] | None = None,
            register: dict[str, Any] | None = None, canons: dict[str, str] | None = None) -> dict[str, Any]:
    """The picker's shelves as atlas groupings, so a place or genre page can list them: each catalogue collection
    (members placed by their country, genres by their catalogue genre) and the one-hit wonders (placed, typed and
    dated by their hit film in the register). `canons` maps Wikidata ids to canon slugs."""
    canons = canons or {}
    groups = []
    for cid, about in (catalogue.get("collections") or {}).items():
        members = []
        for m in catalogue.get("maestros", []):
            if m.get("collection") != cid:
                continue
            members.append(_member(atlas, m, canons))
        groups.append({"id": re.sub(r"[^a-z0-9]+", "-", cid.lower()).strip("-"), "name": cid, "about": about,
                       "members": members})
    if one_hit is not None:
        reg = RegisterIndex(register or {"films": []}, "bollywood")
        members = []
        for r in one_hit:
            if (r.get("class") or "").strip() != "one-hit wonder":
                continue
            year = int(r["film_year"]) if (r.get("film_year") or "").isdigit() else None
            hit = r.get("hit_film") or ""
            # 'Sneh Bandhan (aka Intezaar)', 'Village Girl (Gaon Ki Gori)', 'Lajwanti aka Radio Singer'
            alts = [x.strip() for x in re.split(r"\s+aka\s+|\(aka\s+|[()]", hit) if x.strip() and x.strip() != hit]
            f = reg.find(hit, year, alts=alts)
            tg = tag_film(atlas, f or {"title": r.get("hit_film") or "", "year": year}, "bollywood")
            if not tg["place"]:
                pid = atlas.industry_place("bollywood", year)
                tg["place"] = [{"id": pid, "src": "industry"}] if pid else []
            members.append({"name": r["name"], "hit_as": r.get("hit_as"), "hit_film": r.get("hit_film"),
                            "film_year": year, "rank": int(r["rank"]) if (r.get("rank") or "").isdigit() else None,
                            "register_film": f.get("id") if f else None,
                            "place": [p["id"] for p in tg["place"]],
                            "genre": ["hindi-film-song", *[g["id"] for g in tg["genre"]]],
                            "wave": [w["id"] for w in tg["wave"]]})
        groups.append({"id": "one-hit-wonders", "name": "One-hit wonders",
                       "about": "Bollywood singers, composers and lyricists with exactly one hit (Binaca Geetmala "
                                "1953-1983 and Songs of Yore's memorable songs 1939-1951), placed by their hit film.",
                       "members": members})
    # a shelf per music wave: the catalogue maestros whose `waves` name it
    for wid, w in atlas.waves.items():
        members = [_member(atlas, m, canons) for m in catalogue.get("maestros", []) if wid in (m.get("waves") or [])]
        if members:
            groups.append({"id": f"wave-{wid}", "name": w["name"], "about": w.get("definition") or "",
                           "wave": wid, "members": members})
    by_place: dict[str, dict[str, int]] = {}
    by_genre: dict[str, dict[str, int]] = {}
    for gr in groups:
        for m in gr["members"]:
            for pid in m["place"]:
                for p in [pid, *atlas.places.ancestors(pid)]:
                    by_place.setdefault(p, {}).setdefault(gr["id"], 0)
                    by_place[p][gr["id"]] += 1
            for gid in m["genre"]:
                by_genre.setdefault(gid, {}).setdefault(gr["id"], 0)
                by_genre[gid][gr["id"]] += 1
    return {"format": "maestro-atlas-shelves/1", "shelves": groups, "by_place": by_place, "by_genre": by_genre}


def _member(atlas: Atlas, m: dict[str, Any], canons: dict[str, str]) -> dict[str, Any]:
    """A catalogue maestro on a shelf: placed at the home city (else the country), filed under the atlas genre the
    catalogue names (else its genre label) and the music waves it lists."""
    home = home_of(atlas, m)
    pid = home.get("city") or home.get("place")
    gs = home["genres"] or atlas.genres.lookup_all("catalogue", m.get("genre") or "")
    return {"name": m["name"], "wikidata": m.get("wikidata"), "roles": m.get("roles") or [],
            "canon": canons.get(m.get("wikidata") or ""), "place": [pid] if pid else [], "genre": gs,
            "wave": [w for w in m.get("waves") or [] if w in atlas.waves]}


def maestro_waves(atlas: Atlas, entry: dict[str, Any], now: int = 2026) -> list[str]:
    """The music waves a catalogue maestro belongs to: a wave whose style rule takes the maestro's atlas genre,
    whose place rule (if any) takes their home city or country, and whose years meet their working life (from age
    18, or a group's founding, to death or now). Curated waves need the reviewed list instead."""
    home = home_of(atlas, entry)
    gids = home["genres"]
    born, died = entry.get("born"), entry.get("died")
    if not gids or not isinstance(born, int):
        return []
    lo, hi = born + (0 if entry.get("group") else 18), died if isinstance(died, int) else now
    places = [{"id": p, "src": "home"} for p in (home.get("city"), home.get("place")) if p]
    genres = [{"id": g, "src": "maestro"} for g in gids]
    out = []
    for w in music_waves_span(atlas, lo, hi):
        year = max(lo, w["start"])
        if any(x["id"] == w["id"] for x in music_waves(atlas, year, genres, places, entry.get("wikidata"))):
            out.append(w["id"])
    return out


def music_waves_span(atlas: Atlas, lo: int, hi: int) -> list[dict[str, Any]]:
    """Music waves alive at some point between two years."""
    return [w for w in atlas.waves.values() if w["industry"] == MUSIC and w["start"] is not None
            and w["start"] <= hi and (w["end"] or 9999) >= lo]


def review_json(atlas: Atlas) -> dict[str, Any]:
    """Everything the R1 review page shows, as plain JSON."""
    def clean(r: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in r.items() if not k.startswith("_")}
    return {
        "places": [clean(r) for r in atlas.places.rows.values()],
        "genres": [clean(r) for r in atlas.genres.rows.values()],
        "waves": [clean(r) for r in atlas.waves.values()],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="maestro-atlas", description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["check", "coverage", "review-json", "tag", "report", "canons", "shelves"])
    ap.add_argument("--industry", default="bollywood", help="industry whose waves apply (tag)")
    ap.add_argument("--dir", type=Path, default=DEFAULT_DIR, help="folder holding places.tsv, genres.tsv, waves.tsv")
    ap.add_argument("--register", type=Path, help="a register snapshot (canon/films/<slug>.json) for coverage")
    ap.add_argument("--canon", type=Path, action="append", default=[], help="canon snapshots for coverage")
    ap.add_argument("--out", type=Path, help="write JSON here instead of stdout (canons: a folder)")
    ap.add_argument("--film-register", action="append", default=[], metavar="INDUSTRY=FILE",
                    help="canons, shelves: a register snapshot per industry (bollywood=canon/films/hindi-films.json)")
    ap.add_argument("--catalogue", type=Path, help="canons, shelves: the explorer catalogue (home country and genre)")
    ap.add_argument("--quota", action="append", default=[], metavar="SLUG=N", help="canons: sample N songs of a canon")
    ap.add_argument("--write", action="store_true", help="canons: write the tags into the snapshot files")
    ap.add_argument("--one-hit", type=Path, help="shelves: the one-hit wonders CSV (class, name, hit_film, film_year)")
    ap.add_argument("--index", type=Path, help="shelves: canon/index.json, to link members to their canons")
    a = ap.parse_args(argv)
    atlas = load(a.dir)
    if a.command == "check":
        from maestro import halls

        problems = check(atlas, a.dir)
        if (a.dir / halls.FILE).exists():
            problems += halls.problems(halls.load(a.dir / halls.FILE), atlas)
        for p in problems:
            print(p)
        print(f"{len(atlas.places.rows)} places, {len(atlas.genres.rows)} genres, {len(atlas.waves)} waves: "
              f"{len(problems)} problems", file=sys.stderr)
        return 1 if problems else 0
    if a.command == "tag":
        out = {}
        for path, fn in [*([(a.register, tag_register)] if a.register else []), *((p, tag_canon) for p in a.canon)]:
            snap = json.loads(path.read_text(encoding="utf-8"))
            out[str(path)] = fn(atlas, snap, a.industry)
            path.write_text(json.dumps(snap, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0
    if a.command in ("canons", "shelves"):
        regs = {}
        for pair in a.film_register:
            k, _, v = pair.partition("=")
            regs[k.strip()] = Path(v.strip())
    if a.command == "canons":
        if not (a.canon and a.out):
            ap.error("canons needs --canon FILE (one or more) and --out DIR")
        quotas = {k: int(v) for k, _, v in (q.partition("=") for q in a.quota)} or None
        res = tag_canons(atlas, a.canon, regs, a.catalogue, a.out, quotas, a.write)
        print(json.dumps({s: {k: v[k] for k in ("songs", "tagged", "untagged")} for s, v in res["summary"].items()},
                         indent=1))
        print(f"{len(res['review'])} rows to review, {len(res['sample'])} sampled songs", file=sys.stderr)
        return 0
    if a.command == "shelves":
        if not (a.catalogue and a.out):
            ap.error("shelves needs --catalogue FILE and --out FILE")
        cat = json.loads(a.catalogue.read_text(encoding="utf-8"))
        rows = None
        if a.one_hit:
            with a.one_hit.open(encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
        reg = json.loads(regs["bollywood"].read_text(encoding="utf-8")) if "bollywood" in regs else None
        idx = json.loads(a.index.read_text(encoding="utf-8")) if a.index else {}
        canons = {m["wikidata"]: m["slug"] for m in idx.get("maestros", []) if m.get("wikidata")}
        data = shelves(atlas, cat, rows, reg, canons)
        a.out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({s["id"]: len(s["members"]) for s in data["shelves"]}))
        return 0
    if a.command == "report":
        if not (a.register and a.out):
            ap.error("report needs --register FILE and --out DIR")
        snap = json.loads(a.register.read_text(encoding="utf-8"))
        res = report(atlas, snap, a.industry, a.out)
        print(json.dumps({k: res[k] for k in ("films", "to_review", "untagged") if k in res}, indent=1))
        return 0
    if a.command == "coverage":
        reg = json.loads(a.register.read_text(encoding="utf-8")) if a.register else None
        canons = [json.loads(p.read_text(encoding="utf-8")) for p in a.canon]
        data: Any = coverage(atlas, reg, canons)
    else:
        data = review_json(atlas)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    if a.out:
        a.out.write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
