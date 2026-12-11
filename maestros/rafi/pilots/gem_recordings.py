"""Find the best legal recording of each tagged gem (Rafi, Lata, ...), and say how good it is.

Run on a machine that can reach archive.org (the PC):

    python maestros/rafi/pilots/gem_recordings.py search --gems GEMS.json --out DIR
        [--before gems.csv ...] [--measure] [--rps 1]
    python maestros/rafi/pilots/gem_recordings.py rip-check MATCHES.csv ... --out FLAGS.csv

``GEMS.json`` lists the gems: ``[{"maestro", "unit", "title", "year", "container"}, ...]`` (rows
of the gem-tags ledger). ``--before`` takes earlier ``find-gems`` outputs (``gems.csv``) so the
report can say what each gem had before.

Sources, each searched in several ways (title words alone, title with film, film with singer):

* Internet Archive items (mediatype audio): every audio file of each item, with format, bitrate
  (size over length), the item's collection and what its description says about the transfer
  (78 rpm, LP, cassette, CD, remaster).

Wikimedia Commons was tried and dropped (25 Nov 2026): its search API is disallowed by robots.txt
and it holds almost no Indian film songs.

The best pick must name the singer or agree on film or year, and must look like the original
record: covers, karaoke, mixes, pitch-shifted copies, instrumentals and modern-sounding recordings
(noise floor under -60 dB) are kept as candidates but never picked; uploads that are rips from
piracy download sites are flagged (``rip_site``) and never picked either. Each gem's earlier match
(``--before``) is always a candidate, so a search never loses what the sound map already has.

Legal posture (CLAUDE.md, Amitabh's approval 14 Nov 2026): only songs published in 1965 or
earlier (public domain in India) are searched; later gems are listed with what would fill the gap.
No piracy sites, no scraping against terms: two public APIs, robots.txt honoured, one request a
second. ``--measure`` fetches each gem's top candidates to a temporary file, measures quality
(bandwidth, noise floor, clipping, duration) and deletes the file at once. Nothing else is kept.

Writes ``candidates.csv`` (every candidate), ``best.csv`` (one row per gem) and ``summary.json``.
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from audio_gems import LAST_PD_YEAR, Http, _discard, _year, norm, sim  # noqa: E402

IA_SEARCH = "https://archive.org/advancedsearch.php"
NAMES = {"rafi": ["mohammed rafi", "mohd rafi", "md rafi", "rafi"],
         "lata": ["lata mangeshkar", "lata"]}
LOSSLESS = {"Flac", "FLAC", "24bit Flac", "WAVE", "Apple Lossless Audio", "AIFF"}
LOSSY = {"VBR MP3", "MP3", "128Kbps MP3", "64Kbps MP3", "Ogg Vorbis", "Ogg Opus"}
TRANSFER = [  # (pattern in item text, label); first match wins
    (r"\b78\s*-?\s*(rpm|r\.p\.m)|shellac|gramophone record", "78 rpm transfer"),
    (r"\b(lp|vinyl|33\s*rpm|ep record|45\s*rpm)\b", "vinyl transfer"),
    (r"\b(cassette|tape)\b", "tape transfer"),
    (r"\b(remaster|digitally restored|restored)\b", "remaster"),
    (r"\b(cd|compact disc)\b", "CD source"),
    (r"\b(radio|broadcast|vividh bharati|ceylon)\b", "radio recording"),
]


# ---------------------------------------------------------------- search

def search(args):
    gems = json.load(open(args.gems, encoding="utf-8"))
    if isinstance(gems, dict):  # a ledger
        gems = [t for t in gems["tags"] if not t.get("untagged_seen_at")]
    before = _before(args.before or [])
    http = Http(args.rps)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    # metadata (trimmed, no audio) and search results persist, so a song list of thousands that
    # shares films and compilations fetches each item and each query once, across restarts too
    cache_path = out / "search-cache.json"
    disk = json.load(open(cache_path, encoding="utf-8")) if cache_path.exists() else {}
    meta_cache: dict[str, dict | None] = disk.get("meta", {})
    QUERY_CACHE.clear()
    QUERY_CACHE.update(disk.get("queries", {}))
    cand_rows, best_rows = [], []
    done = set()
    if args.resume and (out / "best.csv").exists():  # carry on after an interruption
        best_rows = list(csv.DictReader(open(out / "best.csv", encoding="utf-8")))
        if (out / "candidates.csv").exists():
            cand_rows = list(csv.DictReader(open(out / "candidates.csv", encoding="utf-8")))
        done = {(r["maestro"], str(r["unit"])) for r in best_rows}
        print(f"resuming: {len(done)} gems already done", file=sys.stderr)
    for n, g in enumerate(gems, 1):
        if (g.get("maestro", ""), str(g["unit"])) in done:
            continue
        for attempt in range(1, 31):  # a network outage (the PC slept) is waited out, never recorded
            FAILS[0] = 0
            row, cands = _search_gem(args, http, meta_cache, before, g)
            if not FAILS[0]:
                break
            print(f"  network failures on {g['unit']} (attempt {attempt}); waiting 2 minutes", file=sys.stderr)
            meta_cache = {k: v for k, v in meta_cache.items() if v}
            time.sleep(120)
        else:
            sys.exit("network still down after an hour; rerun with --resume")
        for c in cands:
            cand_rows.append({"maestro": row["maestro"], "unit": g["unit"], "eligible": _eligible(c), **c})
        best_rows.append(row)
        print(f"{n}/{len(gems)} {row['maestro']} {g['unit']}: {row['status']}"
              f" ({len(cands)} candidates)", file=sys.stderr)
        _write(out / "candidates.csv", cand_rows)  # after every gem, so an interruption loses nothing
        _write(out / "best.csv", best_rows)
        if n % 20 == 0:
            cache_path.write_text(json.dumps({"meta": {k: v for k, v in meta_cache.items() if v},
                                              "queries": QUERY_CACHE}), encoding="utf-8")
    _write(out / "candidates.csv", cand_rows)
    _write(out / "best.csv", best_rows)
    summary = _summary(best_rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


def _search_gem(args, http, meta_cache, before, g):
    """One gem: its candidates and its best.csv row. Network failures are counted in FAILS."""
    year = g.get("year")
    b = before.get((g.get("maestro"), str(g["unit"])), {})
    row = {"maestro": g.get("maestro", ""), "unit": g["unit"], "year": year or "", "title": g["title"],
           "film": g.get("container") or "", "before": b.get("status", ""),
           "before_identifier": b.get("identifier", ""), "before_file": b.get("file", "")}
    if not year or int(year) > LAST_PD_YEAR:
        row.update(status="after 1965: no legal free source",
                   gap="your own copy (CD, purchased download, Carvaan); analyse locally, keep features only")
        return row, []
    cands = _ia_candidates(http, meta_cache, g)
    prev = _before_candidate(http, meta_cache, g, b)
    if prev:
        cands = [c for c in cands if (c["identifier"], c["file"]) != (prev["identifier"], prev["file"])] + [prev]
    cands.sort(key=_rank, reverse=True)
    if args.measure:
        for c in [c for c in cands if _eligible(c)][: args.measure_top] + ([prev] if prev else []):
            if "measured_q" not in c and "quality_note" not in c:
                c.update(_measure(http, c["download"]))
                note = str(c.get("quality_note", ""))
                if "urlopen error" in note or "getaddrinfo" in note:
                    FAILS[0] += 1
                if c.get("noise_floor_db") not in (None, "") and c["noise_floor_db"] < -60:
                    c["non_original"] = c["non_original"] or "modern recording (noise floor under -60 dB)"
    cands.sort(key=_rank, reverse=True)
    if prev:
        row["before_flag"] = prev["rip_site"] or prev.get("item_rip") or prev["non_original"]
    good = [c for c in cands if _eligible(c)]
    if good:
        c = good[0]
        status = ("same as before" if prev and c is prev else "better than before" if prev else "new")
        row.update(status=status, **{k: c.get(k, "") for k in BEST_FIELDS}, n_candidates=len(cands))
    elif cands:
        row.update(status="only doubtful candidates (wrong song, cover or rip)", n_candidates=len(cands),
                   gap="your own copy (78/LP/CD); or a collector's upload to the Internet Archive")
    else:
        row.update(status="no legal source found", n_candidates=0,
                   gap="your own copy (78/LP/CD); or a collector's upload to the Internet Archive")
    return row, cands


BEST_FIELDS = ["source", "identifier", "file", "download", "page", "match_title", "sim", "singer_named",
               "film_or_year", "rip_site", "item_rip",
               "format", "lossless", "kbps", "length_s", "transfer", "license", "quality",
               "bandwidth_khz", "noise_floor_db", "clipped_pct", "quality_note"]


def _before(paths):
    out = {}
    for p in paths:
        maestro = "rafi"  # the Rafi pilot's folders (audio-map/) carry no maestro prefix
        for part in Path(p).parts:  # lata-audio... -> lata
            for m in NAMES:
                if part.lower().startswith(m):
                    maestro = m
        for r in csv.DictReader(open(p, encoding="utf-8")):
            out[(r.get("maestro") or maestro, r["unit"])] = r
    return out


def _queries(g):
    raw = [w for w in re.sub(r"[^A-Za-z ]+", " ", g["title"]).split() if len(w) > 1]
    # the canon spells as HFGK does (Kabhee, Hamane); uploads use common spellings (Kabhi, Hamne),
    # so long words are searched fuzzily (Lucene word~1)
    fuzzy = [w.lower() + "~1" if len(w) >= 3 else w.lower() for w in raw[:4]]
    film = (g.get("container") or "").strip()
    short = NAMES.get(g.get("maestro"), [g.get("maestro", "")])[-1]
    qs = []
    if len(raw) >= 2:
        qs.append(" ".join(raw[:4]))
        qs.append(" AND ".join(fuzzy))
    if film and raw:
        qs.append(f'{" ".join(raw[:3])} "{film}"')
    if film:
        qs.append(f'"{film}" {short}')
        fw = [w.lower() + "~1" if len(w) >= 4 else w.lower() for w in re.sub(r"[^A-Za-z ]+", " ", film).split()]
        if len(fw) > 1:  # Preet Parayi / Parai
            qs.append(" AND ".join(fw + [short]))
    return list(dict.fromkeys(qs))


def _ia_candidates(http, cache, g):
    k = norm(g["title"])
    found = {}
    for q in _queries(g):
        url = IA_SEARCH + "?" + urllib.parse.urlencode(
            # whole radio programmes (Radio Ceylon, SLBC) name every film and fill all 20 rows of a
            # film query, crowding out song uploads; they never hold a song as a file of its own
            {"q": f"({q}) AND mediatype:(audio) AND NOT identifier:(radio-ceylon* OR slbc-*)", "fl[]": ["identifier"], "rows": 20, "output": "json"}, doseq=True)
        if url not in QUERY_CACHE:
            try:
                QUERY_CACHE[url] = [d["identifier"] for d in json.loads(http.get(url))["response"]["docs"]]
            except Exception as e:  # noqa: BLE001
                print(f"  search failed ({q}): {e}", file=sys.stderr)
                FAILS[0] += 1
                continue
        for ident in QUERY_CACHE[url]:
            meta = _metadata(http, cache, ident)
            if not meta:
                continue
            m = meta.get("metadata", {})
            text = " ".join(_s(m.get(f)) for f in ("title", "description", "subject", "notes", "creator")).lower()
            files = [f for f in meta.get("files", []) if f.get("format") in LOSSLESS | LOSSY]
            item_title = _s(m.get("title"))
            for f in files:
                title = f.get("title") or (item_title if len(files) <= 3 else "") or Path(f["name"]).stem
                s = sim(k, norm(str(title)))
                if s < 0.72:
                    continue
                c = _ia_candidate(ident, meta, f, title, s, g, text)
                key = (ident, f["name"])
                if key not in found or _rank(c) > _rank(found[key]):
                    found[key] = c
    # an item's derivatives (VBR MP3 made from a FLAC) are the same recording: keep its best file
    by_rec = {}
    for c in found.values():
        rk = (c["identifier"], Path(c["file"]).stem)
        if rk not in by_rec or _rank(c) > _rank(by_rec[rk]):
            by_rec[rk] = c
    return list(by_rec.values())


QUERY_CACHE: dict[str, list[str]] = {}  # search URL -> identifiers
FILE_KEYS = ("name", "title", "artist", "album", "comment", "creator", "format", "size", "length", "source")

FAILS = [0]  # network failures while searching the current gem (a sleeping PC loses DNS)


def _metadata(http, cache, ident):
    """An item's metadata; a failed fetch is not cached, so a network outage is not remembered."""
    if ident not in cache:
        try:
            meta = json.loads(http.get(f"https://archive.org/metadata/{ident}"))
            cache[ident] = {"metadata": meta.get("metadata", {}),  # trimmed: what the rules read
                            "files": [{k: f[k] for k in FILE_KEYS if k in f} for f in meta.get("files", [])]}
        except Exception:  # noqa: BLE001
            FAILS[0] += 1
            return None
    return cache[ident]


def _item_rip(ident, meta):
    """A rip tag on any file of the item: a compilation holding piracy-tagged files is dropped whole
    (Amitabh, 30 Nov 2026)."""
    m = meta.get("metadata", {})
    text = " ".join([ident, _s(m.get("title")), _s(m.get("description"))] +
                    [_s(f.get(x)) for f in meta.get("files", []) for x in ("name", "title", "artist", "album", "comment")])
    return _rip_site(text.lower())


def _ia_candidate(ident, meta, f, title, s, g, text):
    m = meta.get("metadata", {})
    names = NAMES.get(g.get("maestro"), [])
    ftext = " ".join(_s(f.get(x)) for x in ("title", "artist", "creator", "album", "name")).lower()
    length = _seconds(f.get("length"))
    size = int(f.get("size") or 0)
    alltext = f"{text} {ftext} {ident.lower()}"
    c = {"source": "Internet Archive", "identifier": ident, "file": f["name"],
         "download": f"https://archive.org/download/{ident}/{urllib.parse.quote(f['name'])}",
         "page": f"https://archive.org/details/{ident}", "match_title": str(title)[:120],
         "sim": round(s, 3), "singer_named": any(nm in alltext for nm in names),
         "film_or_year": _film_or_year(g, alltext),
         "non_original": _cover_account(m) or _non_original(f"{ftext} {ident.lower()}"),
         "rip_site": _rip_site(alltext),
         "item_rip": _item_rip(ident, meta),
         "format": f.get("format"), "lossless": f.get("format") in LOSSLESS,
         "original": f.get("source") == "original",
         "kbps": round(size * 8 / length / 1000) if length and size else "",
         "length_s": round(length) if length else "", "transfer": _transfer(text),
         "item_year": _year(m.get("year") or m.get("date")) or "",
         "license": _s(m.get("licenseurl")) or "none stated (public domain by date)",
         "collection": ",".join(m.get("collection", []) if isinstance(m.get("collection"), list)
                                else [_s(m.get("collection"))])}
    c["quality"] = _quality(c)
    return c


def _before_candidate(http, cache, g, b):
    """The file the sound map already uses for this gem, as a candidate (never lost by a search)."""
    ident, name = b.get("identifier"), b.get("file")
    if not ident or not name:
        return None
    meta = _metadata(http, cache, ident)
    f = next((f for f in (meta or {}).get("files", []) if f.get("name") == name), None)
    if not meta or not f:
        return None
    m = meta.get("metadata", {})
    text = " ".join(_s(m.get(x)) for x in ("title", "description", "subject", "notes", "creator")).lower()
    title = f.get("title") or Path(name).stem
    c = _ia_candidate(ident, meta, f, title, max(sim(norm(g["title"]), norm(str(title))), 0.85), g, text)
    c["before"] = True
    return c


NON_ORIGINAL = re.compile(r"\b(cover(ed)? by|cover|karaoke|re-?mix|mix|pitch|instrumental|unplugged|tribute|"
                          r"recreated|revival|jhankar|reprise|guitar|flute|piano|sax(ophone)?|harmonium|violin|live)\b|\bwith (mamta|tanusrita|friends?|my|me)\b")
RIP_SITES = re.compile(r"pagal ?new|pagal ?world|hotmentos|songs ?\.? ?pk|djmaza|mr-?jatt|webmusic|downloadming|"
                       r"songspk|bestwap|wapking|djpunjab|mp3mad|raag\.fm|freshmaza|mymp3song|songsdl|mp3hungama|radiorocking|"
                       r"(www\.|@ ?)[a-z0-9-]+\.(com|net|in|pk|me|co)\b")


# Accounts that upload their own cover recordings, matched on the item's creator. One singer pair
# (credited "SA Feroz" / "Safeer Kahlon", 46 items: karaoke duets, "my humble attempt") supplied 40
# best picks of the full run before this rule (Dec 2026).
COVER_ACCOUNTS = ["sa feroz", "safeer kahlon"]


def _cover_account(m):
    creator = _s(m.get("creator")).lower()
    for name in COVER_ACCOUNTS:
        if name in creator:
            return f"cover account ({name})"
    return ""


def _non_original(text):
    m = NON_ORIGINAL.search(text.replace("_", " "))
    return m.group(0) if m else ""


# Sites whose own archive is on the Internet Archive, uploaded by the site itself: their name is a
# signature, not the mark of a piracy download site re-hosting label files. VintageSense.com: a
# vintage subcontinent music site; its owner uploaded ~260 items (2013, CC BY 3.0, source "78",
# "mainly produced / recorded before 1960"), one song per file, named with song id, year, film and
# singers. Measured quality (noise floor, bandwidth) still decides whether a file is a good pick.
TRUSTED_SITES = re.compile(r"(www\.)?vintagesense\.com")


def _rip_site(text):
    m = RIP_SITES.search(TRUSTED_SITES.sub(" ", text))
    return m.group(0) if m else ""


def _film_or_year(g, text):
    film = norm(g.get("container") or "")
    if film and len(film) >= 4 and film in norm(text[:4000]):
        return "film"
    year = g.get("year")
    if year and any(str(y) in text for y in range(int(year) - 1, int(year) + 2)):
        return "year"
    return ""


def _eligible(c):
    return bool((c["singer_named"] or c["film_or_year"]) and not c["non_original"] and not c["rip_site"]
                and not c.get("item_rip")
                # a partial title match (Mere Sapno Ki Rani vs ... Tum Nahi Ho) needs film or year too
                and (c["sim"] >= 0.85 or (c["sim"] >= 0.75 and c["film_or_year"])))


def _quality(c):
    """A rough score from metadata (0-100); --measure refines it from the audio itself."""
    q = 40 if c["lossless"] else min(35, int(c["kbps"] or 96) // 8)
    q += {"remaster": 15, "CD source": 12, "vinyl transfer": 10, "78 rpm transfer": 6, "tape transfer": 2,
          "radio recording": 0}.get(c["transfer"], 4)
    q += 10 if c["singer_named"] else 0
    q += 5 if c.get("original") else 0
    return q


def _rank(c):
    # title match first (wrong song is worthless), then measured quality, then metadata quality
    measured = c.get("measured_q")
    return (_eligible(c), c["sim"] >= 0.85, measured if measured is not None else -1, c["quality"], c["sim"])


def _transfer(text):
    for pat, label in TRANSFER:
        if re.search(pat, text):
            return label
    return ""


def _s(v):
    return " ".join(map(str, v)) if isinstance(v, list) else str(v or "")


def _seconds(v):
    if not v:
        return None
    try:
        if ":" in str(v):
            parts = [float(x) for x in str(v).split(":")]
            return sum(x * 60 ** i for i, x in enumerate(reversed(parts)))
        return float(v)
    except ValueError:
        return None


# ---------------------------------------------------------------- measure

def _measure(http, url):
    """Fetch to a temp file, measure, delete. Bandwidth shows MP3 low-pass or a dull transfer;
    the noise floor shows surface hiss; clipping shows a harsh remaster."""
    import numpy as np

    try:
        import librosa
    except ImportError:
        return {"quality_note": "librosa missing: not measured"}
    fd, tmp = tempfile.mkstemp(suffix=Path(urllib.parse.urlsplit(url).path).suffix or ".audio")
    try:
        with open(fd, "wb") as fh:
            fh.write(http.get(url))
        y, sr = librosa.load(tmp, sr=None, mono=True, duration=240)
    except Exception as e:  # noqa: BLE001
        _discard(tmp)
        return {"quality_note": f"not measured: {e}"[:120]}
    _discard(tmp)  # never keep the audio
    spec = np.abs(librosa.stft(y, n_fft=4096)) ** 2
    mean = spec.mean(axis=1) + 1e-20
    db = 10 * np.log10(mean / mean.max())
    freqs = librosa.fft_frequencies(sr=sr, n_fft=4096)
    bw = float(freqs[np.nonzero(db > -60)[0].max()]) / 1000
    rms = librosa.feature.rms(y=y)[0] + 1e-9
    floor = float(20 * np.log10(np.percentile(rms, 5) / np.percentile(rms, 95)))
    clipped = float((np.abs(y) > 0.99).mean() * 100)
    mq = min(40, bw * 3) + min(40, -floor) + (20 if clipped < 0.05 else 10 if clipped < 0.5 else 0)
    notes = []
    notes.append("narrow (≤6 kHz), typical of a worn 78" if bw <= 6 else
                 "MP3 low-pass or dull transfer" if bw <= 11 else "full bandwidth")
    notes.append("heavy surface noise" if floor > -20 else "some hiss" if floor > -30 else "quiet background")
    if clipped >= 0.5:
        notes.append("clipped")
    return {"bandwidth_khz": round(bw, 1), "noise_floor_db": round(floor, 1), "clipped_pct": round(clipped, 3),
            "measured_q": round(mq), "quality_note": "; ".join(notes)}


# ---------------------------------------------------------------- report

def _summary(rows):
    had = lambda r: r["before"] in ("already matched", "found")  # noqa: E731
    by = collections.defaultdict(collections.Counter)
    for r in rows:
        m = by[r["maestro"]]
        m["gems"] += 1
        if r["year"] and int(r["year"]) <= LAST_PD_YEAR:
            m["public_domain"] += 1
            m["had_recording_before"] += had(r)
            m["has_good_recording_now"] += r["status"] in ("new", "better than before", "same as before")
            m["new"] += r["status"] == "new"
            m["better_than_before"] += r["status"] == "better than before"
            m["only_doubtful"] += r["status"].startswith("only doubtful")
            m["lossless"] += r.get("lossless") is True
            m["before_was_rip_or_cover"] += bool(had(r) and r["status"] != "same as before" and
                                                 r.get("before_flag"))
        else:
            m["after_1965"] += 1
    return {k: dict(v) for k, v in by.items()}


def rip_check(args):
    """Flag the recordings a sound map already uses that look like piracy-site rips or covers."""
    rows = []
    http, cache = (Http(args.rps), {}) if args.metadata else (None, None)
    for p in args.matches:
        for r in csv.DictReader(open(p, encoding="utf-8")):
            text = f"{r.get('identifier', '')} {r.get('file', '')} {r.get('archive_title', '')}".lower()
            own = text
            ident = r.get("identifier") or ""
            if http and ident:  # some rip tags live only in the item's metadata (ID3 titles, description)
                if ident not in cache:
                    try:
                        cache[ident] = json.loads(http.get(f"https://archive.org/metadata/{ident}"))
                    except Exception:  # noqa: BLE001
                        cache[ident] = {}
                meta = cache[ident] or {}
                m = meta.get("metadata", {})
                text += " " + " ".join([_s(m.get(x)) for x in ("title", "description", "subject", "notes")] +
                                       [_s(f.get(x)) for f in meta.get("files", [])
                                        for x in ("title", "artist", "album", "comment")]).lower()
            rip, cover = _rip_site(text), _non_original(own.replace("-", " "))
            where = "name" if _rip_site(own) else "item metadata" if rip else ""
            if rip or cover:
                rows.append({"matches": p, "unit": r.get("unit"), "group": r.get("group"),
                             "identifier": r.get("identifier"), "file": r.get("file"),
                             "rip_site": rip, "rip_where": where, "non_original": cover})
    _write(Path(args.out), rows)
    print(json.dumps(collections.Counter((r["matches"], "rip" if r["rip_site"] else "cover") for r in rows)
                     .most_common(), indent=1))


# ---------------------------------------------------------------- sweep

# Collections whose items the title search cannot reach: item titles name no song (VintageSense
# numbers its items; the record collectors' society files a disc under its sleeve), so the songs are
# found only by reading every item's file list.
SWEEPS = {
    "vintagesense": "identifier:*VintageSense*",
    "sirc": "collection:MudritSangeet AND mediatype:audio",  # Society of Indian Record Collectors (Chandvankar)
    "great78-india": "collection:georgeblood AND coverage:India",
}
VS_NAME = re.compile(r"VintageSense\.com_(?P<year>\d{4})_(?P<film>.+?)-+\d{4}-*_(?P<singers>.+?)_\d{4}-.*?-\d{4}-+"
                     r"(?P<song>.+?)_VintageSense", re.I)


def sweep(args):
    """Read every file of the SWEEPS collections, match them to the gems up to 1965, measure the
    eligible matches and re-pick each gem's best recording in an existing search output."""
    gems = json.load(open(args.gems, encoding="utf-8"))
    if isinstance(gems, dict):
        gems = [t for t in gems["tags"] if not t.get("untagged_seen_at")]
    gems = [g for g in gems if g.get("year") and int(g["year"]) <= LAST_PD_YEAR]
    buckets = collections.defaultdict(list)  # songs by the first letters of their title: thousands of
    for g in gems:                            # songs against tens of thousands of files stays fast
        k = norm(g["title"])
        if k:
            buckets[k[:2]].append((k, g))
    out = Path(args.out)
    best = list(csv.DictReader(open(out / "best.csv", encoding="utf-8")))
    cands_all = list(csv.DictReader(open(out / "candidates.csv", encoding="utf-8")))
    http = Http(args.rps)
    cache_path = out / "sweep-metadata.json"  # item metadata only (no audio), so a rerun skips fetches
    cache = json.load(open(cache_path, encoding="utf-8")) if cache_path.exists() else {}
    found = collections.defaultdict(dict)  # (maestro, unit) -> {(ident, stem): candidate}
    for name in args.collections:
        q = SWEEPS[name]
        url = IA_SEARCH + "?" + urllib.parse.urlencode({"q": q, "fl[]": "identifier", "rows": 10000, "output": "json"})
        idents = [d["identifier"] for d in json.loads(http.get(url))["response"]["docs"]]
        print(f"{name}: {len(idents)} items", file=sys.stderr)
        for i, ident in enumerate(idents, 1):
            if ident not in cache:
                meta = _metadata(http, {}, ident)
                if meta is None:
                    continue
                cache[ident] = {"metadata": meta.get("metadata", {}),
                                "files": [f for f in meta.get("files", []) if f.get("format") in LOSSLESS | LOSSY]}
                if i % 50 == 0:
                    cache_path.write_text(json.dumps(cache), encoding="utf-8")
            _sweep_item(ident, cache[ident], buckets, found, name)
        cache_path.write_text(json.dumps(cache), encoding="utf-8")
    byrow = {(r["maestro"], r["unit"]): r for r in best}
    changed = []
    for g in gems:
        key = (g.get("maestro", ""), str(g["unit"]))
        cands = sorted(found.get(key, {}).values(), key=_rank, reverse=True)
        if not cands:
            continue
        for c in [c for c in cands if _eligible(c)][: args.measure_top]:
            c.update(_measure(http, c["download"]))
            if c.get("noise_floor_db") not in (None, "") and c["noise_floor_db"] < -60:
                c["non_original"] = c["non_original"] or "modern recording (noise floor under -60 dB)"
        cands.sort(key=_rank, reverse=True)
        known = {(c["identifier"], c["file"]) for c in cands_all if (c["maestro"], c["unit"]) == key}
        for c in cands:
            if (c["identifier"], c["file"]) not in known:
                cands_all.append({"maestro": key[0], "unit": g["unit"], "eligible": _eligible(c), **c})
        new = next((c for c in cands if _eligible(c) and c.get("measured_q") is not None), None)
        r = byrow.get(key)
        if not new or r is None:
            continue
        old_q = _row_quality(r) if r["status"] in GOOD else None
        if old_q is not None and (r["identifier"], r["file"]) == (new["identifier"], new["file"]):
            continue
        if old_q is not None and new["measured_q"] <= old_q:
            continue
        had = r["before"] in ("already matched", "found")
        status = (r["status"] if r["status"] in ("new", "better than before") else
                  "better than before" if had else "new")
        prev = f"{r['status']}: {r.get('identifier', '')}/{r.get('file', '')}" if r["status"] in GOOD else r["status"]
        for k in BEST_FIELDS:
            r[k] = ""
        r.update(status=status, **{k: new.get(k, "") for k in BEST_FIELDS}, gap="",
                 found_by=f"sweep ({new['sweep']})", replaced=prev)
        changed.append((key, prev, new["measured_q"], old_q))
        print(f"{key}: {prev[:60]} -> {new['identifier']}/{new['file'][:60]} (q {old_q} -> {new['measured_q']})",
              file=sys.stderr)
    for r in best:  # _summary compares these as Python values
        r["lossless"] = r.get("lossless") in (True, "True")
    _write(out / "best.csv", best)
    _write(out / "candidates.csv", cands_all)
    s = _summary(best)
    s["sweep"] = {"collections": args.collections, "gems_with_matches": len(found), "picks_changed": len(changed)}
    (out / "summary.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
    print(json.dumps(s, indent=1))


def _sweep_item(ident, meta, buckets, found, sweep_name):
    m = meta["metadata"]
    text = " ".join(_s(m.get(f)) for f in ("title", "description", "subject", "notes", "creator")).lower()
    for f in meta["files"]:
        vs = VS_NAME.search(f["name"])
        if vs:
            title = vs["song"].replace("-", " ")
            ftext = f"{vs['film']} {vs['singers']} {vs['year']}".replace("-", " ").lower()
        else:
            title = f.get("title") or (_s(m.get("title")) if len(meta["files"]) <= 3 else "") or Path(f["name"]).stem
            ftext = ""
        nt = norm(str(title))
        if len(nt.split()) < 3:
            continue
        whole = f"{text} {ftext} {f['name'].lower()} {_s(f.get('artist')).lower()}"
        for gk, g in buckets.get(nt[:2], []):
            if not any(nm in whole for nm in NAMES.get(g.get("maestro"), [])):
                continue
            s = sim(gk, nt)
            if s < 0.72:
                continue
            c = _ia_candidate(ident, {"metadata": m, "files": meta["files"]}, f, title, s, g, f"{text} {ftext}")
            c["sweep"] = sweep_name
            key = (g.get("maestro", ""), str(g["unit"]))
            rk = (ident, Path(f["name"]).stem)
            if rk not in found[key] or _rank(c) > _rank(found[key][rk]):
                found[key][rk] = c


def _row_quality(r):
    """The measured quality of a best.csv row, recomputed from its stored measurements."""
    try:
        bw, floor, clipped = float(r["bandwidth_khz"]), float(r["noise_floor_db"]), float(r["clipped_pct"])
    except (KeyError, ValueError):
        return -1
    return round(min(40, bw * 3) + min(40, -floor) + (20 if clipped < 0.05 else 10 if clipped < 0.5 else 0))


def _write(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, keys)
        w.writeheader()
        w.writerows(rows)


GOOD = ("same as before", "better than before", "new")


def shopping(args):
    """The gems still without a clean legal recording, with store search links, for Amitabh to buy or
    look up in his own collection (own_files.py then adds what he has to the sound map)."""
    rows = []
    for r in csv.DictReader(open(args.best, encoding="utf-8")):
        if r["status"] in GOOD:
            continue
        words = re.sub(r"[^A-Za-z ]+", " ", r["title"]).split()[:5]
        q = " ".join(words + re.sub(r"[^A-Za-z ]+", " ", r["film"]).split()[:3])
        name = {"rafi": "Mohammed Rafi", "lata": "Lata Mangeshkar"}.get(r["maestro"], r["maestro"])
        rows.append({"maestro": r["maestro"], "unit": r["unit"], "year": r["year"], "film": r["film"],
                     "title": r["title"],
                     "why": "after 1965: no free legal source" if r["status"].startswith("after") else r["status"],
                     "itunes": "https://music.apple.com/in/search?term=" + urllib.parse.quote(f"{q} {name}"),
                     "saregama": "https://www.google.com/search?q=" + urllib.parse.quote(f"site:saregama.com {q}")})
    rows.sort(key=lambda r: (r["maestro"], int(r["year"] or 0), r["film"]))
    _write(Path(args.out), rows)
    print(f"{len(rows)} gems to find", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--gems", required=True, help="JSON list of gems, or the gem-tags ledger")
    s.add_argument("--out", required=True)
    s.add_argument("--before", nargs="*", help="earlier find-gems gems.csv files")
    s.add_argument("--measure", action="store_true", help="fetch, measure and delete the top candidates")
    s.add_argument("--measure-top", type=int, default=5)
    s.add_argument("--rps", type=float, default=1.0)
    s.add_argument("--resume", action="store_true", help="skip gems already in OUT/best.csv")
    r = sub.add_parser("rip-check", help="flag piracy-site rips and covers among recordings already matched")
    r.add_argument("matches", nargs="+", help="matches.csv / gem-matches.csv files")
    r.add_argument("--out", required=True, help="CSV to write")
    r.add_argument("--metadata", action="store_true", help="also read each item's archive.org metadata")
    r.add_argument("--rps", type=float, default=1.0)
    sh = sub.add_parser("shopping", help="gems still without a clean recording, with store search links")
    sh.add_argument("--best", required=True, help="best.csv from search")
    sh.add_argument("--out", required=True)
    sw = sub.add_parser("sweep", help="read whole collections the title search misses; re-pick gems in OUT")
    sw.add_argument("--gems", required=True)
    sw.add_argument("--out", required=True, help="an existing search output (best.csv, candidates.csv)")
    sw.add_argument("--collections", nargs="+", default=list(SWEEPS), choices=list(SWEEPS))
    sw.add_argument("--measure-top", type=int, default=3)
    sw.add_argument("--rps", type=float, default=1.0)
    args = ap.parse_args()
    {"search": search, "rip-check": rip_check, "shopping": shopping, "sweep": sweep}[args.cmd](args)


if __name__ == "__main__":
    main()
