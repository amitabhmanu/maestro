"""Playable media for the atlas (`maestro-media`): whole films and songs that can be watched or heard
inside the site, each with the reason it may be shown.

- `films`: for every register film with a Wikidata id, Wikidata's Internet Archive item (P724), YouTube
  video (P1651) and Commons video (P10), with its copyright status (P6216). An Internet Archive film is
  offered only when Wikidata says the film is in the public domain (uploaders' own licence notes on
  archive.org are not trusted: many are wrong) or it was released before 1931 (public domain in the United
  States by date). A Commons video is free by Commons' rules. A YouTube video Wikidata names is listed
  as a link; whether it may be embedded is checked where a YouTube key is (the PC).
- `recordings`: song recordings found on the Internet Archive by a canon's recordings search (rows marked
  new, same as before or better than before, piracy rips and covers already left out), as listen links
  and archive.org embeds.
- `coverage`: per canon, how many songs can be played in the site (a recording, or an official upload
  that allows embedding) and how many only link out.

The film ledger is `maestros/atlas/media.tsv`. Nothing is downloaded or hosted.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any

from maestro.images import _q, sparql

DEFAULT_LEDGER = Path("maestros/atlas/media.tsv")
RECORDINGS = Path("maestros/atlas/recordings.tsv")
REC_COLUMNS = ["maestro", "unit", "title", "year", "identifier", "file", "page", "embed", "licence", "note"]
COLUMNS = ["subject", "register", "title", "year", "kind", "id", "embed", "status", "basis"]
PD = "Q19652"  # public domain
PD_BY_DATE_BEFORE = 1931  # US: works published before 1931 are in the public domain as of 2026
CLEAN = {"new", "same as before", "better than before"}


def ia_embed(identifier: str, file: str = "") -> str:
    tail = f"/{urllib.parse.quote(file)}" if file else ""
    return f"https://archive.org/embed/{urllib.parse.quote(identifier)}{tail}"


def film_media(registers: dict[str, dict[str, Any]], user_agent: str, chunk: int = 300,
               pause: float = 1.0, log=print) -> list[dict[str, Any]]:
    films: dict[str, tuple[str, dict[str, Any]]] = {}
    for slug, reg in registers.items():
        for f in reg.get("films", []):
            if f.get("wikidata"):
                films.setdefault(f["wikidata"], (slug, f))
    qs = list(films)
    rows: list[dict[str, Any]] = []
    for i in range(0, len(qs), chunk):
        v = " ".join("wd:" + q for q in qs[i:i + chunk])
        q = (f"SELECT ?i ?ia ?yt ?vid ?cs WHERE {{ VALUES ?i {{{v}}} "
             "{ ?i wdt:P724 ?ia } UNION { ?i wdt:P1651 ?yt } UNION { ?i wdt:P10 ?vid } "
             "OPTIONAL { ?i wdt:P6216 ?cs } }")
        found: dict[str, dict[str, set[str]]] = {}
        for b in sparql(q, user_agent):
            d = found.setdefault(_q(b["i"]["value"]), {"ia": set(), "yt": set(), "vid": set(), "cs": set()})
            for k in ("ia", "yt", "vid", "cs"):
                if k in b:
                    d[k].add(_q(b[k]["value"]) if k == "cs" else b[k]["value"])
        for qid, d in found.items():
            slug, f = films[qid]
            year = f.get("year") if isinstance(f.get("year"), int) else None
            base = {"subject": qid, "register": slug, "title": f.get("title") or "", "year": year or ""}
            pd = PD in d["cs"]
            for ident in sorted(d["ia"]):
                if pd:
                    st, why = "playable", "Wikidata: public domain"
                elif year and year < PD_BY_DATE_BEFORE:
                    st, why = "playable", f"released {year}: public domain in the US by date"
                else:
                    st, why = "link", "no public domain statement: link only"
                rows.append({**base, "kind": "internet_archive", "id": ident,
                             "embed": ia_embed(ident) if st == "playable" else "", "status": st, "basis": why})
            for vid in sorted(d["vid"]):
                name = urllib.parse.unquote(vid.rsplit("/", 1)[-1]).replace(" ", "_")
                rows.append({**base, "kind": "commons_video", "id": name,
                             "embed": f"https://commons.wikimedia.org/wiki/File:{urllib.parse.quote(name)}?embedplayer=yes",
                             "status": "playable", "basis": "Wikimedia Commons file (free by Commons' rules)"})
            for yt in sorted(d["yt"]):
                rows.append({**base, "kind": "youtube", "id": yt, "embed": "", "status": "unchecked",
                             "basis": "named on Wikidata; embedding to check with the YouTube key"})
        if (i // chunk) % 20 == 0:
            log(f"films {min(i + chunk, len(qs))}/{len(qs)}: {len(rows)} media rows")
        time.sleep(pause)
    return rows


def write_ledger(path: Path, rows: list[dict[str, Any]]) -> None:
    rows = sorted(rows, key=lambda r: (r["register"], str(r["year"]), r["title"].lower(), r["kind"], r["id"]))
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write("# Atlas film media (maestro-media films): Wikidata's Internet Archive items, Commons videos and YouTube\n"
                "# videos for register films. status: playable (embed allowed, basis says why), link (link out only),\n"
                "# unchecked (YouTube: embedding not yet checked).\n")
        w = csv.DictWriter(f, COLUMNS, delimiter="\t", extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def read_rows(path: Path) -> list[dict[str, str]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        lines = [ln for ln in f if not ln.startswith("#")]
    return list(csv.DictReader(lines, delimiter="\t" if "\t" in lines[0] else ","))


def recordings(rows: list[dict[str, str]]) -> dict[str, dict[str, dict[str, Any]]]:
    """{maestro slug: {unit id: listen entry}} from a recordings search's best.csv (clean rows only)."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for r in rows:
        if r.get("status") not in CLEAN or r.get("source") != "Internet Archive" or not r.get("identifier"):
            continue
        out.setdefault(r["maestro"], {})[str(r["unit"])] = {
            "kind": "listen", "site": "Internet Archive", "url": r.get("page") or f"https://archive.org/details/{r['identifier']}",
            "embed": ia_embed(r["identifier"], r.get("file", "")), "title": r.get("title", ""),
            "note": "; ".join(x for x in (r.get("license"), r.get("quality_note")) if x)}
    return out


def recording_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """The recordings ledger (`maestros/atlas/recordings.tsv`) from recordings searches' best.csv files;
    a later file's row for the same unit wins."""
    by: dict[tuple[str, str], dict[str, str]] = {}
    for r in rows:
        if r.get("status") not in CLEAN or r.get("source") != "Internet Archive" or not r.get("identifier"):
            continue
        by[(r["maestro"], str(r["unit"]))] = {
            "maestro": r["maestro"], "unit": str(r["unit"]), "title": r.get("title", ""), "year": r.get("year", ""),
            "identifier": r["identifier"], "file": r.get("file", ""),
            "page": r.get("page") or f"https://archive.org/details/{r['identifier']}",
            "embed": ia_embed(r["identifier"], r.get("file", "")), "licence": r.get("license", ""),
            "note": r.get("quality_note", "")}
    return sorted(by.values(), key=lambda r: (r["maestro"], int(r["unit"]) if r["unit"].isdigit() else 0))


def listen_entries(path: Path = RECORDINGS) -> dict[str, dict[str, dict[str, str]]]:
    """{maestro slug: {unit id: explorer media entry}} from the recordings ledger (empty if there is none)."""
    if not path.exists():
        return {}
    out: dict[str, dict[str, dict[str, str]]] = {}
    for r in read_rows(path):
        note = "; ".join(x for x in (r.get("licence"), r.get("note")) if x)
        out.setdefault(r["maestro"], {})[r["unit"]] = {
            "kind": "listen", "site": "Internet Archive", "url": r["page"], "embed": r["embed"],
            "title": r.get("title", ""), **({"note": note} if note else {})}
    return out


def coverage(snap: dict[str, Any], recs: dict[str, dict[str, Any]], film_ledger: list[dict[str, str]] | None = None,
             registers: dict[str, Any] | None = None) -> dict[str, Any]:
    """Songs of a canon (tiered only) by how they can be played: an archive.org recording, an official upload
    (YouTube link, embedding to check), only a link out (Last.fm, lyrics pages), or nothing; and the films
    with a whole public domain film to watch."""
    from maestro.resolve import fold

    units = [u for u in snap.get("units", []) if u.get("tier")]
    c = {"songs": len(units), "recording": 0, "video": 0, "link_only": 0, "none": 0}
    watch: dict[str, set[int]] = {}
    for r in film_ledger or []:
        if r.get("status") == "playable" and str(r.get("year") or "").isdigit():
            watch.setdefault(fold(r.get("title") or ""), set()).add(int(r["year"]))
    if watch:
        conts = snap.get("containers") or {}
        films = set()
        for u in units:
            k = conts.get(str(u.get("container"))) if u.get("container") is not None else None
            # a container with no kind is a film (Hindi film canons file every song under its film)
            if not k or (k.get("kind") and "film" not in k["kind"]) or not isinstance(k.get("year"), int):
                continue
            if any(abs(y - k["year"]) <= 1 for y in watch.get(fold(k.get("title") or ""), ())):
                films.add(str(u["container"]))
                c["in_watchable_film"] = c.get("in_watchable_film", 0) + 1
        c["watchable_films"] = len(films)
    for u in units:
        kinds = {m.get("kind") for m in u.get("media") or []}
        if str(u["id"]) in recs:
            c["recording"] += 1
        elif "watch" in kinds:
            c["video"] += 1
        elif kinds:
            c["link_only"] += 1
        else:
            c["none"] += 1
    return c


def main(argv: list[str] | None = None) -> int:
    from maestro.crawl.fetcher import USER_AGENT

    ap = argparse.ArgumentParser(prog="maestro-media", description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["films", "recordings", "coverage"])
    ap.add_argument("--register", action="append", default=[], metavar="SLUG=FILE")
    ap.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    ap.add_argument("--canon", type=Path, action="append", default=[], help="coverage: canon snapshots")
    ap.add_argument("--recordings", type=Path, action="append", default=[],
                    help="coverage: a recordings search's best.csv(.gz) (maestro, unit, status, source, identifier, file)")
    ap.add_argument("--out", type=Path, help="coverage: write JSON here")
    a = ap.parse_args(argv)
    if a.command == "films":
        regs = {}
        for pair in a.register:
            k, _, v = pair.partition("=")
            regs[k] = json.loads(Path(v).read_text(encoding="utf-8"))
        rows = film_media(regs, USER_AGENT, log=lambda m: print(m, file=sys.stderr))
        write_ledger(a.ledger, rows)
        by = {}
        for r in rows:
            by[f"{r['kind']} {r['status']}"] = by.get(f"{r['kind']} {r['status']}", 0) + 1
        print(json.dumps(by, indent=1))
        return 0
    if a.command == "recordings":
        rows = recording_rows([r for p in a.recordings for r in read_rows(p)])
        RECORDINGS.parent.mkdir(parents=True, exist_ok=True)
        with RECORDINGS.open("w", encoding="utf-8", newline="") as f:
            f.write("# Song recordings on the Internet Archive found by the recordings searches (clean rows only:\n"
                    "# piracy rips and karaoke covers left out). Read by maestro-explore as listen links and embeds.\n")
            w = csv.DictWriter(f, fieldnames=REC_COLUMNS, delimiter="\t", lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        by: dict[str, int] = {}
        for r in rows:
            by[r["maestro"]] = by.get(r["maestro"], 0) + 1
        print(json.dumps(by))
        return 0
    recs: dict[str, dict[str, Any]] = {}
    if not a.recordings and RECORDINGS.exists():
        recs = listen_entries()
    for p in a.recordings:
        for k, v in recordings(read_rows(p)).items():
            recs.setdefault(k, {}).update(v)
    film_ledger = read_rows(a.ledger) if a.ledger.exists() else []
    out = {}
    for p in a.canon:
        snap = json.loads(p.read_text(encoding="utf-8"))
        slug = (snap.get("maestro") or {}).get("slug") or p.stem
        out[slug] = coverage(snap, recs.get(slug, {}), film_ledger)
    text = json.dumps(out, indent=1)
    if a.out:
        a.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
