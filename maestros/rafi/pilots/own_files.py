"""Add recordings Amitabh owns (bought downloads, CD rips, his own 78/LP transfers) to the sound map.

Run on the PC, where the files are:

    python maestros/rafi/pilots/own_files.py match --folder "D:/Music/Lata" --canon web/canon/lata.json
        --maestro lata --ledger gem-tags-ledger.json --out data/pilots/own/lata
    (check own-matches.csv: fix a wrong unit in the unit column, or set status to skip)
    python maestros/rafi/pilots/own_files.py embed --out data/pilots/own/lata --map data/pilots/lata-audio-map
    python maestros/rafi/pilots/audio_map.py map --out data/pilots/lata-audio-map --models clap
        --gems <gems.csv> data/pilots/own/lata/own-gems.csv

Legal posture (CLAUDE.md): the files are read in place and never copied, moved, uploaded or changed;
only the derived vectors are kept. Any year is fine, because the files are lawfully owned. Files
whose names or tags say they are re-recordings (Saregama "Revival", Jhankar, remix, recreated,
cover, karaoke) are skipped: they are not the original record.

``match`` reads each file's tags (title, album, artist; ``mutagen`` if installed, else the file and
folder names), matches the title against the canon's units (spelling-tolerant, alternate titles
too), prefers a unit whose film the album or folder names, and writes ``own-matches.csv``:
``matched``, ``check`` (two units fit nearly as well, or no film agreement), ``no match`` or
``skip``. ``embed`` embeds the ``matched`` rows (and ``check`` rows once a person set their unit
and status) into a sound-map folder, as recordings with upload ``own:<album>``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from audio_gems import load_canon, norm, sim  # noqa: E402
from gem_recordings import _non_original, _rip_site  # noqa: E402

AUDIO = {".mp3", ".m4a", ".aac", ".flac", ".wav", ".ogg", ".opus", ".wma", ".aif", ".aiff", ".alac"}
FIELDS = ["file", "tag_title", "album", "artist", "status", "unit", "unit_title", "film", "year", "sim",
          "film_match", "gem", "runner_up", "note"]


def _tags(path: Path) -> dict:
    t = {"title": path.stem, "album": path.parent.name, "artist": ""}
    try:
        import mutagen

        f = mutagen.File(path, easy=True)
        if f and f.tags:
            for k in ("title", "album", "artist"):
                v = f.tags.get(k)
                if v:
                    t[k] = str(v[0])
    except Exception:  # noqa: BLE001  no mutagen, or tags it cannot read: names will do
        pass
    return t


def _all_tags(path: Path) -> str:
    """Every text tag of the file (comments, URL frames, encoder notes too), for the rip-site check."""
    try:
        import mutagen

        f = mutagen.File(path)
        if not f or not f.tags:
            return ""
        vals = []
        for v in f.tags.values():
            for x in (getattr(v, "text", None) or [getattr(v, "url", None) or v]):
                vals.append(str(x))
        return " ".join(vals)[:20000]
    except Exception:  # noqa: BLE001
        return ""


def match(args):
    units, containers, _ = load_canon(args.canon)
    gems = set()
    if args.ledger:
        led = json.load(open(args.ledger, encoding="utf-8"))
        gems = {str(t["unit"]) for t in led["tags"] if t.get("maestro") == args.maestro and not t.get("untagged_seen_at")}
    index = {}
    for u in units:
        film = (containers.get(str(u.get("container"))) or {}).get("title", "")
        for title in [u["title"], *u.get("alt_titles", [])]:
            k = norm(title)
            if len(k.split()) >= 2:
                index.setdefault(k.split()[0][:3], []).append((k, u, film))
    root = Path(args.folder)
    files = sorted(p for p in root.rglob("*") if p.suffix.lower() in AUDIO)
    rows = []
    for p in files:
        t = _tags(p)
        rel = str(p.relative_to(root))
        row = {"file": rel, "tag_title": t["title"], "album": t["album"], "artist": t["artist"]}
        rip = _rip_site(f"{rel} {_all_tags(p)}".lower())
        if rip:  # a file a piracy download site tagged (title, comment, URL frames) is a rip, not owned media
            rows.append({**row, "status": "skip", "note": f"rip-site tag ({rip})"})
            continue
        bad = _non_original(f"{t['title']} {t['album']} {p.name}".lower()) or _reissue(f"{t['album']} {rel}".lower())
        if bad:
            rows.append({**row, "status": "skip", "note": f"not the original record ({bad})"})
            continue
        k = norm(t["title"])
        cands = {}
        for uk, u, film in index.get(k.split()[0][:3] if k else "", []):
            s = sim(k, uk)
            if s < args.min_sim:
                continue
            fm = bool(film) and norm(film) in norm(f"{t['album']} {rel}")
            score = s + (0.1 if fm else 0)
            if u["id"] not in cands or score > cands[u["id"]][0]:
                cands[u["id"]] = (score, s, fm, u, film)
        ranked = sorted(cands.values(), key=lambda c: -c[0])
        if not ranked:
            rows.append({**row, "status": "no match"})
            continue
        score, s, fm, u, film = ranked[0]
        close = len(ranked) > 1 and ranked[1][0] >= score - 0.03
        status = "matched" if fm and not close else "check"
        rows.append({**row, "status": status, "unit": u["id"], "unit_title": u["title"], "film": film,
                     "year": u.get("year", ""), "sim": round(s, 3), "film_match": fm, "gem": str(u["id"]) in gems,
                     "runner_up": f"{ranked[1][3]['id']} {ranked[1][3]['title']} ({ranked[1][4]})" if len(ranked) > 1 else "",
                     "note": "two units fit nearly as well" if close else "" if fm else "album/folder names no film of this title"})
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "own-matches.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, FIELDS)
        w.writeheader()
        w.writerows(rows)
    (out / "source.json").write_text(json.dumps({"folder": str(root.resolve()), "canon": args.canon,
                                                 "maestro": args.maestro}), encoding="utf-8")
    from collections import Counter

    c = Counter(r["status"] for r in rows)
    print(json.dumps({"files": len(rows), **c, "gems": sum(1 for r in rows if r.get("gem") is True)}, indent=1))


def _reissue(text):
    for w in ("revival", "jhankar", "recreated", "remix", "lounge", "unplugged"):
        if w in text:
            return w
    return ""


def own_key(path: Path) -> str:
    """Stable id from the file's own bytes (first 1 MB and size), so renaming it changes nothing."""
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        h.update(fh.read(1 << 20))
    h.update(str(path.stat().st_size).encode())
    return h.hexdigest()[:16]


def embed(args):
    import numpy as np

    from audio_map import Embedder, embed_file

    out = Path(args.out)
    src = json.loads((out / "source.json").read_text(encoding="utf-8"))
    root = Path(args.folder or src["folder"])
    rows = [r for r in csv.DictReader(open(out / "own-matches.csv", encoding="utf-8"))
            if r["status"] == "matched" or (r["status"] == "ok" and r["unit"])]
    mp = Path(args.map)
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    for m in models:
        (mp / "emb" / m).mkdir(parents=True, exist_ok=True)
    files_csv = mp / "files.csv"
    known = {r["key"]: r for r in csv.DictReader(open(files_csv, encoding="utf-8"))} if files_csv.exists() else {}
    embedders = None
    gem_rows = []
    for n, r in enumerate(rows, 1):
        p = root / r["file"]
        k = own_key(p)
        known[k] = {"key": k, "identifier": f"{args.prefix}:{norm(r['album'])[:40] or 'own'}", "file": r["file"], "units": r["unit"]}
        if r.get("gem") == "True":
            gem_rows.append({"unit": r["unit"], "key": k, "status": "own copy"})
        if all((mp / "emb" / m / f"{k}.npy").exists() for m in models):
            continue
        embedders = embedders or {m: Embedder(m) for m in models}
        try:
            vecs, dur = embed_file(str(p), embedders)  # read in place; the file is not copied or changed
        except Exception as e:  # noqa: BLE001
            print(f"{r['file']}: {e}", file=sys.stderr)
            continue
        for name, v in vecs.items():
            np.save(mp / "emb" / name / f"{k}.npy", v.astype(np.float16))
        print(f"[{n}/{len(rows)}] {dur:.0f}s {r['file']}", file=sys.stderr)
    with open(files_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, ["key", "identifier", "file", "units"])
        w.writeheader()
        w.writerows(known.values())
    with open(out / "own-gems.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, ["unit", "key", "status"])
        w.writeheader()
        w.writerows(gem_rows)
    print(f"{len(rows)} own recordings in {mp}, {len(gem_rows)} of them gems", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("match")
    m.add_argument("--folder", required=True, help="folder of audio files you own (read only)")
    m.add_argument("--canon", required=True, help="explorer snapshot (web/canon/<slug>.json) or reduced canon")
    m.add_argument("--maestro", required=True)
    m.add_argument("--ledger", help="gem-tags ledger, to mark gems")
    m.add_argument("--out", required=True)
    m.add_argument("--min-sim", type=float, default=0.8)
    e = sub.add_parser("embed")
    e.add_argument("--out", required=True, help="the folder match wrote")
    e.add_argument("--map", required=True, help="sound-map folder (files.csv, emb/)")
    e.add_argument("--folder", help="where the files are now, if they moved since match")
    e.add_argument("--models", default="clap")
    e.add_argument("--prefix", default="own", help="identifier prefix; 'own-unverified' for files whose source "
                                                   "Amitabh has yet to confirm (kept out of published maps)")
    args = ap.parse_args()
    {"match": match, "embed": embed}[args.cmd](args)


if __name__ == "__main__":
    main()
