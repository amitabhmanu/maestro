"""Singable song translations shown as subtitles (`maestro-translate`).

A translation is written from what a song means, not word by word, and its singable track keeps the
original's line lengths and rhyme (Amitabh, 18 Dec 2026). One file per song, format `maestro-translation/1`:

    {"format": "maestro-translation/1", "unit": 231, "title": "<the unit's title in the canon>",
     "lang": "ar", "dir": "rtl", "title_en": "...", "year": 1965, "credits": "...",
     "rights": {"status": "public_domain", "basis": "why the words are free"},
     "text_source": "where the sung text comes from", "meter": {"original": "...", "singable": "..."},
     "brief": ["what the song conveys, its context ..."], "sources": ["https://..."], "notes": ["..."],
     "lines": [{"orig": "...", "translit": "...", "gloss": "...", "meaning": "...", "sing": "..."}]}

Where the files live decides who may see them, because the original text and a translation of it are
lyrics:

- `maestros/<slug>/translations/`: public. Only words in the public domain (`rights.status` starts with
  `public_domain`, with a `basis`); the translation itself is this project's own work. `maestro-lyrics`
  refuses any other file there.
- `<data dir>/<slug>/translations/` (git-ignored): private. Copyrighted words the user supplied; a
  translation of them is a derivative work, so it never leaves the private layer and reaches a site only
  with `--include-private` (a local preview).

    maestro-translate check --pack maestros/umm-kulthum [--include-private]
        rights, required fields, and each singable line's syllables against the original's
    maestro-translate vtt --pack ... --out DIR [--track sing|meaning|gloss|orig] [--include-private]
        WebVTT per song (times from a `times` list in the file, else an estimated pace)
    maestro-translate site --pack ... --site web [--include-private]
        writes canon/translations/<slug>.json and lists it in canon/index.json (the explorer's subtitles)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

FORMAT = "maestro-translation/1"
TRACKS = ("orig", "translit", "gloss", "meaning", "sing")
REQUIRED = ("unit", "title", "lang", "rights", "lines")
# seconds a line when no recording has been timed: Arabic qasida lines are long and stretched
PACE = {"ar": 7.0, "fa": 6.0, "ur": 6.0, "ja": 3.6, "es": 3.4, "pt": 3.4, "fr": 3.4}
FIT_SLACK = 1


def is_public_domain(rights: dict[str, Any] | None) -> bool:
    return bool(rights) and str(rights.get("status", "")).startswith("public_domain") and bool(rights.get("basis"))


def public_dir(pack_dir: Path) -> Path:
    return Path(pack_dir) / "translations"


def private_dir(slug: str) -> Path:
    from maestro.config import data_dir
    return data_dir() / slug / "translations"


def load(pack_dir: Path, slug: str | None = None, include_private: bool = False) -> list[dict[str, Any]]:
    """Every translation of a maestro, each marked `_file` and `_private`."""
    pack_dir = Path(pack_dir)
    slug = slug or pack_dir.name
    out = []
    dirs = [(public_dir(pack_dir), False)] + ([(private_dir(slug), True)] if include_private else [])
    for d, private in dirs:
        for f in sorted(d.glob("*.json")) if d.is_dir() else []:
            t = json.loads(f.read_text("utf-8"))
            t["_file"], t["_private"] = str(f), private
            out.append(t)
    return out


def problems(t: dict[str, Any]) -> list[str]:
    """What is wrong with one translation file (empty when it may be used where it lies)."""
    bad = [f"missing {k}" for k in REQUIRED if not t.get(k)]
    if t.get("format") != FORMAT:
        bad.append(f"format is not {FORMAT}")
    if not t.get("_private") and not is_public_domain(t.get("rights")):
        bad.append("in the public folder but its words are not marked public domain with a basis "
                   "(copyrighted lyrics and their translations go in the private data folder)")
    for i, line in enumerate(t.get("lines") or [], 1):
        if not line.get("orig") or not line.get("sing"):
            bad.append(f"line {i}: needs orig and sing")
    return bad


# ---------------------------------------------------------------- syllable fit

def _en_word(w: str) -> int:
    w = w.lower().strip("'")
    if not w:
        return 0
    try:
        import pronouncing  # optional (pip install pronouncing): CMU dictionary counts
        for cand in (w, w.rstrip("'") + "g" if w.endswith("in'") else None):
            ph = pronouncing.phones_for_word(cand) if cand else []
            if ph:
                return pronouncing.syllable_count(ph[0])
    except ImportError:
        pass
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups) - (1 if w.endswith("e") and len(groups) > 1 and not w.endswith(("le", "ee")) else 0)
    return max(1, n)


def english_syllables(line: str) -> int:
    return sum(_en_word(w) for w in re.findall(r"[A-Za-z']+", line.replace("-", " ")))


def _romanised_syllables(translit: str) -> int:
    """Syllables of a romanised line (Arabic, Persian, Urdu...): one per vowel group."""
    return len(re.findall(r"[aiueo]+", translit.lower().replace("-", " ").replace("'", " ")))


def morae(romaji: str) -> int:
    """Japanese morae from romaji: each vowel, a syllable-final n, and the first of a doubled consonant."""
    r = unicodedata.normalize("NFC", romaji.lower()).replace("ō", "oo").replace("ū", "uu").replace("-", "")
    return (len(re.findall(r"[aiueo]", r)) + len(re.findall(r"n(?![aiueoy])", r))
            + len(re.findall(r"([kstpgdbcz])\1", r)))


def original_units(t: dict[str, Any], line: dict[str, Any]) -> int | None:
    """The original line's length in the units its verse counts: a stated `units` wins (a Spanish
    octosilabo is 8 by metric count, whatever its letters), else syllables or morae of the romanisation."""
    if line.get("units"):
        return int(line["units"])
    if t.get("lang") == "ja" and line.get("translit"):
        return morae(line["translit"])
    if line.get("translit"):
        return _romanised_syllables(line["translit"])
    return None


def fit(t: dict[str, Any]) -> list[dict[str, Any]]:
    """Each line: original units, English syllables, and `ok`, `off` or `kept` (sung as in the original)."""
    rows = []
    for line in t["lines"]:
        o, e = original_units(t, line), english_syllables(line["sing"])
        kept = line.get("kept_as_sound") or line["sing"].strip(" ,.;:!?") == line["orig"].strip(" ,.;:!?")
        ok = o is not None and (abs(o - e) <= FIT_SLACK or (line.get("masculine") and e == o - 1))
        rows.append({"units": o, "syllables": e, "fit": "kept" if kept else "ok" if ok else "off" if o else "unknown"})
    return rows


# ---------------------------------------------------------------- WebVTT

def _ts(t: float) -> str:
    h, rest = divmod(t, 3600)
    m, s = divmod(rest, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"


def vtt(t: dict[str, Any], track: str = "sing", with_original: bool = True) -> str:
    """WebVTT cues, one a line: the `times` list (seconds from the recording's start, one a line, tapped
    along to a recording) where the file has one, else an even estimated pace."""
    pace = PACE.get(t.get("lang"), 4.0)
    times = t.get("times") or []
    timed = len(times) == len(t["lines"])
    out = [f"WEBVTT\n\nNOTE {t.get('title_en') or t['title']} | {track} | "
           f"{'timed to ' + t['times_recording'] if timed and t.get('times_recording') else 'timed' if timed else 'estimated times, not matched to a recording'}"]
    for i, line in enumerate(t["lines"]):
        a = times[i] if timed else i * pace
        b = times[i + 1] if timed and i + 1 < len(times) else a + pace
        text = [line["orig"]] if with_original and track != "orig" else []
        text.append(line.get(track) or line["orig"])
        out.append(f"{i + 1}\n{_ts(a)} --> {_ts(b)}\n" + "\n".join(text))
    return "\n\n".join(out) + "\n"


# ---------------------------------------------------------------- site file

def site_file(translations: list[dict[str, Any]], snapshot: dict[str, Any] | None, slug: str) -> tuple[dict[str, Any], list[str]]:
    """The explorer's translations file: by unit id, only where the snapshot's unit still has the title
    the translation names (store ids change when a canon is rebuilt). Returns it and the skipped files."""
    units = {u["id"]: u for u in (snapshot or {}).get("units", [])}
    songs, skipped = {}, []
    for t in translations:
        u = units.get(t["unit"])
        if snapshot is not None and (not u or u.get("title") != t["title"]):
            skipped.append(f"{t['_file']}: unit {t['unit']} is {'missing' if not u else repr(u.get('title'))} in the snapshot, not {t['title']!r}")
            continue
        clean = {k: v for k, v in t.items() if not k.startswith("_") and k != "format"}
        clean["fit"] = fit(t)
        clean["private"] = t["_private"]
        songs[str(t["unit"])] = clean
    return {"format": FORMAT, "maestro": slug, "songs": songs}, skipped


def link_in_index(site: Path, slug: str, rel: str) -> bool:
    idx_path = site / "canon" / "index.json"
    if not idx_path.is_file():
        return False
    raw = idx_path.read_text("utf-8")
    index = json.loads(raw)
    entry = next((m for m in index.get("maestros", []) if m["slug"] == slug), None)
    if entry is None:
        return False
    entry["translations"] = rel
    compact = "\n" not in raw.strip()
    idx_path.write_text(json.dumps(index, ensure_ascii=False, **({"separators": (",", ":")} if compact else {"indent": 1})), "utf-8")
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="maestro-translate", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "vtt", "site"):
        s = sub.add_parser(name)
        s.add_argument("--pack", required=True, help="the maestro's pack folder")
        s.add_argument("--include-private", action="store_true",
                       help="also the private translations in the data folder (never for the public site)")
        if name == "vtt":
            s.add_argument("--out", type=Path, required=True)
            s.add_argument("--track", choices=TRACKS, default="sing")
        if name == "site":
            s.add_argument("--site", type=Path, required=True, help="explorer site folder (web)")
    args = ap.parse_args(argv)
    pack_dir = Path(args.pack)
    pack_dir = pack_dir.parent if pack_dir.suffix in (".yaml", ".yml") else pack_dir
    slug = pack_dir.name
    ts = load(pack_dir, slug, args.include_private)
    bad = {t["_file"]: problems(t) for t in ts}
    bad = {k: v for k, v in bad.items() if v}
    for f, ps in bad.items():
        for p in ps:
            print(f"{f}: {p}", file=sys.stderr)
    if args.cmd == "check":
        for t in ts:
            rows = fit(t)
            off = [i + 1 for i, r in enumerate(rows) if r["fit"] == "off"]
            print(f"{Path(t['_file']).name}: {len(rows)} lines, {len(rows) - len(off)} fit"
                  + (f", off: lines {off}" if off else "") + (" (private)" if t["_private"] else ""))
        return 1 if bad else 0
    if bad:
        return 1
    if args.cmd == "vtt":
        args.out.mkdir(parents=True, exist_ok=True)
        for t in ts:
            p = args.out / f"{Path(t['_file']).stem}.{args.track}.vtt"
            p.write_text(vtt(t, args.track), "utf-8")
            print(p)
        return 0
    # site
    if any(t["_private"] for t in ts) and not args.include_private:
        return 1
    snap_path = args.site / "canon" / f"{slug}.json"
    snap = json.loads(snap_path.read_text("utf-8")) if snap_path.is_file() else None
    if snap is None:
        print(f"{snap_path} not found: write the maestro's snapshot first", file=sys.stderr)
        return 1
    data, skipped = site_file(ts, snap, slug)
    for s in skipped:
        print(s, file=sys.stderr)
    rel = f"canon/translations/{slug}.json"
    out = args.site / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    linked = link_in_index(args.site, slug, rel)
    print(f"{out}: {len(data['songs'])} songs" + ("" if linked else " (not listed: canon/index.json has no such maestro)"))
    return 0 if not skipped else 1


if __name__ == "__main__":
    sys.exit(main())
