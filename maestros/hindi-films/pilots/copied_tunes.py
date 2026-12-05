"""Pilot: can song vectors detect a copied tune?

Question (Amitabh, 29 Nov 2026): some Hindi film songs copy the tune of an earlier song ("Jab koi
baat bigad jaye", Jurm 1990, from "Five Hundred Miles", 1961). Can we vectorize songs and see
whether the vectors point from a copy to its source?

Method. A copy keeps the melody and harmony but usually changes key, tempo, language, singer and
arrangement, so a plain "sound" vector (timbre, genre: MFCC, CLAP) should not find it. Cover-song
identification methods are built for exactly this, so the pilot compares four representations:

* ``timbre``  MFCC mean and spread (a stand-in for "what the recording sounds like"). Baseline.
* ``2dftm``   2D Fourier magnitude of beat-synchronous chroma patches (Bertin-Mahieux & Ellis
              2012): one fixed-length vector per song, key and time-shift invariant, so it can go
              in a vector index.
* ``chroma``  Qmax local alignment (Serra et al. 2009) of beat-synchronous chroma after optimal
              transposition: finds the longest stretch where the two songs follow the same
              harmony and melody, whatever the key and tempo. Pairwise, not a vector.
* ``melody``  the same alignment on the predominant melody only (pYIN pitch, folded to a
              12-bin melody chroma), so arrangement and chords drop out.

Each track is a 30-second preview from the iTunes Search API (previews published by the rights
holders for listening). A preview is written to a temporary file, analysed and deleted at once;
only derived features (chroma and pitch sequences, no audio) are kept in ``features.npz``.

    python copied_tunes.py fetch  tracks.tsv --out DIR [--country IN]   # needs itunes.apple.com
    python copied_tunes.py archive tracks.tsv --out DIR                 # full tracks <= 1965, archive.org
    python copied_tunes.py local  tracks.tsv --out DIR                  # your own files (path column)
    python copied_tunes.py rank   tracks.tsv --out DIR                  # offline, from features
    python copied_tunes.py selftest                                     # synthetic check

``tracks.tsv`` columns: id, role (copy | source | decoy), pair (copy and source share it), title,
artist, year, country (iTunes store), itunes_id (optional: pins the match), ia (identifier[/file]: pins an archive.org file), path (local: a full
track you own; read in place, never copied).
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

SR = 22050
HOP = 512
UA = "maestro-pilot/0.1 (+https://github.com/amitabhmanu/maestro)"


# ---------------------------------------------------------------- tracks and fetching

def load_tracks(path):
    with open(path, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader((l for l in f if not l.startswith("#")), delimiter="\t")]
    for r in rows:
        r["id"] = r["id"].strip()
    return rows


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(.*?\)|\[.*?\]|- .*remaster.*", " ", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def sim(a, b):
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


class Http:
    def __init__(self, gap: float):
        self.gap, self.last = gap, 0.0

    def get(self, url: str) -> bytes:
        wait = self.gap - (time.monotonic() - self.last)
        if wait > 0:
            time.sleep(wait)
        self.last = time.monotonic()
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code in (403, 429, 503) and attempt < 3:
                    time.sleep(20 * 2 ** attempt)
                    continue
                raise
        raise RuntimeError("unreachable")


def itunes_match(http, t, default_country):
    country = (t.get("country") or default_country).strip() or "US"
    if (t.get("itunes_id") or "").strip():
        url = f"https://itunes.apple.com/lookup?id={t['itunes_id'].strip()}&country={country}"
    else:
        term = f"{t['title']} {t['artist']}"
        url = ("https://itunes.apple.com/search?" + urllib.parse.urlencode(
            {"term": term, "entity": "song", "limit": 25, "country": country}))
    res = json.loads(http.get(url)).get("results", [])
    best, best_s = None, 0.0
    for r in res:
        if not r.get("previewUrl"):
            continue
        s = sim(t["title"], r.get("trackName", "")) * 0.7 + sim(t["artist"], r.get("artistName", "")) * 0.3
        if norm(t["artist"]).split()[:1] and norm(t["artist"]).split()[0] in norm(r.get("artistName", "")):
            s += 0.1
        if s > best_s:
            best, best_s = r, s
    return best, best_s


def fetch(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    feats_path = out / "features.npz"
    feats = dict(np.load(feats_path, allow_pickle=True)) if feats_path.exists() else {}
    meta_path = out / "matches.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    http = Http(args.gap)
    for t in load_tracks(args.tracks):
        if t["id"] in meta and f"{t['id']}|chroma" in feats and not args.refresh:
            continue
        try:
            r, score = itunes_match(http, t, args.country)
        except Exception as e:  # noqa: BLE001
            print(f"{t['id']}: search failed: {e}", file=sys.stderr)
            continue
        if not r or score < args.min_match:
            print(f"{t['id']}: no preview match ({score:.2f})", file=sys.stderr)
            meta[t["id"]] = {"status": "no_match", "score": round(score, 3),
                             "found": r and f"{r.get('trackName')} / {r.get('artistName')}"}
            continue
        fd, tmp = tempfile.mkstemp(suffix=".m4a")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(http.get(r["previewUrl"]))
            f_ = analyse(tmp)
        except Exception as e:  # noqa: BLE001
            print(f"{t['id']}: {e}", file=sys.stderr)
            continue
        finally:
            try:
                os.remove(tmp)  # never keep the audio
            except OSError:
                pass
        for k, v in f_.items():
            feats[f"{t['id']}|{k}"] = v
        meta[t["id"]] = {"status": "ok", "score": round(score, 3), "itunes_id": r.get("trackId"),
                         "track": r.get("trackName"), "artist": r.get("artistName"),
                         "album": r.get("collectionName"), "released": r.get("releaseDate", "")[:10],
                         "tempo": float(f_["tempo"][0])}
        print(f"{t['id']}: {r.get('trackName')} / {r.get('artistName')} ({score:.2f})", file=sys.stderr)
        np.savez_compressed(feats_path, **feats)
        meta_path.write_text(json.dumps(meta, indent=1, ensure_ascii=False))


# ---------------------------------------------------------------- features

def local(args):
    """Analyse the user's own lawfully obtained audio files (``path`` column), whole tracks.

    Files are read in place and never copied, moved or changed; only features are written."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    feats_path, meta_path = out / "features.npz", out / "matches.json"
    feats = dict(np.load(feats_path, allow_pickle=True)) if feats_path.exists() else {}
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    for t in load_tracks(args.tracks):
        path = (t.get("path") or "").strip()
        if not path or (t["id"] in meta and f"{t['id']}|chroma" in feats and not args.refresh):
            continue
        if not Path(path).is_file():
            print(f"{t['id']}: no file at {path}", file=sys.stderr)
            continue
        try:
            f_ = analyse(path)
        except Exception as e:  # noqa: BLE001
            print(f"{t['id']}: {e}", file=sys.stderr)
            continue
        for k, v in f_.items():
            feats[f"{t['id']}|{k}"] = v
        meta[t["id"]] = {"status": "ok", "file": Path(path).name, "beats": int(f_["chroma"].shape[1]),
                         "tempo": float(f_["tempo"][0])}
        print(f"{t['id']}: {Path(path).name} ({f_['chroma'].shape[1]} beats)", file=sys.stderr)
        np.savez_compressed(feats_path, **feats)
        meta_path.write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")


AUDIO_EXT = (".mp3", ".ogg", ".flac")


def archive_match(http, t):
    """Best Internet Archive audio file for a row: (identifier, file name, item title, score).

    ``ia`` (identifier or identifier/file) pins it; otherwise an advanced search on the title (and
    the artist's surname), then the file whose own title or name best matches the row's title."""
    pin = (t.get("ia") or "").strip()
    if pin:
        ident, _, fname = pin.partition("/")
        cands = [{"identifier": ident, "title": "", "creator": ""}]
    else:
        q = f'title:("{t["title"]}") AND mediatype:audio'
        url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
            [("q", q), ("fl[]", "identifier"), ("fl[]", "title"), ("fl[]", "creator"), ("fl[]", "year"),
             ("rows", "25"), ("output", "json")])
        cands = json.loads(http.get(url))["response"]["docs"]
        for c in cands:
            cr = c.get("creator") or ""
            cr = " ".join(cr) if isinstance(cr, list) else cr
            c["_s"] = sim(t["title"], c.get("title") or "") * 0.7 + sim(t["artist"], cr) * 0.3
        cands = sorted(cands, key=lambda c: -c["_s"])[:3]
        fname = ""
    best = None
    for c in cands:
        md = json.loads(http.get(f"https://archive.org/metadata/{c['identifier']}"))
        when = str((md.get("metadata") or {}).get("date") or (md.get("metadata") or {}).get("year") or "")
        y = re.search(r"(18|19|20)\d\d", when)
        if y and int(y.group()) > 1965:
            continue  # the item says it was published after 1965: not public domain in India
        files = md.get("files", [])
        for f in files:
            name = f.get("name", "")
            if not name.lower().endswith(AUDIO_EXT) or (fname and name != fname):
                continue
            try:
                length = float(f.get("length") or 0)
            except ValueError:
                length = 0.0
            if length and not (60 <= length <= 900):
                continue
            score = max(sim(t["title"], f.get("title") or ""), sim(t["title"], Path(name).stem),
                        sim(t["title"], c.get("title") or "") * 0.9)
            if fname:
                score = 1.0
            if name.lower().endswith(".mp3"):
                score += 0.01  # prefer mp3 among equal copies
            if not best or score > best[3]:
                best = (c["identifier"], name, f'{c.get("title") or ""} [{when or "no date"}]', score)
    return best


def archive(args):
    """Full tracks from the Internet Archive, published in 1965 or earlier only (public domain in
    India; Amitabh's approval of 14 Nov 2026). Each file is analysed from a temporary copy and
    deleted at once; only features are kept. robots.txt is honoured, one request a second."""
    import urllib.robotparser

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    feats_path, meta_path = out / "features.npz", out / "matches.json"
    feats = dict(np.load(feats_path, allow_pickle=True)) if feats_path.exists() else {}
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    http = Http(args.gap)
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(http.get("https://archive.org/robots.txt").decode("utf-8", "replace").splitlines())
    for t in load_tracks(args.tracks):
        if t["id"] in meta and f"{t['id']}|chroma" in feats and not args.refresh:
            continue
        year = int(t["year"]) if (t.get("year") or "").strip().isdigit() else None
        if year is None or year > 1965:
            print(f"{t['id']}: skipped, not published by 1965 ({t.get('year')})", file=sys.stderr)
            continue
        try:
            m = archive_match(http, t)
        except Exception as e:  # noqa: BLE001
            print(f"{t['id']}: search failed: {e}", file=sys.stderr)
            continue
        if not m or m[3] < args.min_match:
            meta[t["id"]] = {"status": "no_match", "found": m and f"{m[0]}/{m[1]}", "score": m and round(m[3], 3)}
            print(f"{t['id']}: no archive match", file=sys.stderr)
            meta_path.write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
            continue
        url = f"https://archive.org/download/{m[0]}/{urllib.parse.quote(m[1])}"
        if not rp.can_fetch(UA, url):
            print(f"{t['id']}: robots.txt disallows {url}", file=sys.stderr)
            continue
        fd, tmp = tempfile.mkstemp(suffix=Path(m[1]).suffix)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(http.get(url))
            f_ = analyse(tmp)
        except Exception as e:  # noqa: BLE001
            print(f"{t['id']}: {e}", file=sys.stderr)
            continue
        finally:
            try:
                os.remove(tmp)  # never keep the audio
            except OSError:
                pass
        for k, v in f_.items():
            feats[f"{t['id']}|{k}"] = v
        meta[t["id"]] = {"status": "ok", "ia": f"{m[0]}/{m[1]}", "item": m[2], "score": round(m[3], 3),
                         "beats": int(f_["chroma"].shape[1]), "tempo": float(f_["tempo"][0])}
        print(f"{t['id']}: {m[0]}/{m[1]} ({m[3]:.2f})", file=sys.stderr)
        np.savez_compressed(feats_path, **feats)
        meta_path.write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")


def analyse(path: str) -> dict:
    import librosa

    try:
        y, sr = librosa.load(path, sr=SR, mono=True)
    except Exception:  # noqa: BLE001  libsndfile cannot read AAC (.m4a) without ffmpeg
        y, sr = decode_av(path), SR
    return analyse_signal(y, sr)


def decode_av(path: str) -> np.ndarray:
    """Decode any container (AAC in .m4a) to mono float32 at SR with PyAV (bundles ffmpeg)."""
    import av

    with av.open(path) as c:
        rs = av.AudioResampler(format="flt", layout="mono", rate=SR)
        parts = []
        for frame in c.decode(audio=0):
            for f in rs.resample(frame):
                parts.append(f.to_ndarray().reshape(-1))
        for f in rs.resample(None):
            parts.append(f.to_ndarray().reshape(-1))
    return np.concatenate(parts).astype(np.float32)


def analyse_signal(y, sr) -> dict:
    import librosa

    y_h, y_p = librosa.effects.hpss(y)
    tempo, beats = librosa.beat.beat_track(y=y_p, sr=sr, hop_length=HOP)
    chroma = librosa.feature.chroma_cqt(y=y_h, sr=sr, hop_length=HOP, bins_per_octave=36)
    # melody: pYIN on the harmonic part, folded to a one-hot melody chroma per frame
    f0, voiced, _ = librosa.pyin(y_h, fmin=80, fmax=1000, sr=sr, hop_length=HOP, frame_length=2048)
    n = min(chroma.shape[1], len(f0))
    mel = np.zeros((12, n))
    ok = voiced[:n] & ~np.isnan(f0[:n])
    pc = np.round(librosa.hz_to_midi(f0[:n][ok])).astype(int) % 12
    mel[pc, np.flatnonzero(ok)] = 1.0
    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=20)
    sync = lambda X: librosa.util.sync(X, beats, aggregate=np.median) if len(beats) > 4 else X[:, ::20]  # noqa: E731
    return {
        "chroma": sync(chroma[:, :n]).astype(np.float32),
        # Melody: share of each beat's frames on each pitch class (mean, not median: a median of
        # one-hot frames is empty for most beats, and empty beats matched every other song).
        "melody": (librosa.util.sync(mel, beats, aggregate=np.mean) if len(beats) > 4
                   else mel[:, ::20]).astype(np.float32),
        "timbre": np.concatenate([mfcc.mean(1), mfcc.std(1)]).astype(np.float32),
        "tempo": np.array([float(np.atleast_1d(tempo)[0])], dtype=np.float32),
        "voiced": np.array([float(ok.mean())], dtype=np.float32),
    }


def twodftm(chroma, patch=32):
    """2D Fourier magnitude of beat-chroma patches, median over patches (key/shift invariant)."""
    X = chroma / (chroma.max(0, keepdims=True) + 1e-9)
    X = X ** 1.96  # power law as in Bertin-Mahieux & Ellis
    if X.shape[1] < patch:
        X = np.pad(X, ((0, 0), (0, patch - X.shape[1])), mode="wrap")
    mags = [np.abs(np.fft.fft2(X[:, i:i + patch])).ravel() for i in range(0, X.shape[1] - patch + 1)]
    v = np.median(mags, axis=0)
    v = np.log1p(v)
    return (v - v.mean()) / (v.std() + 1e-9)


def _embed(X, m=3):
    """Delay embedding (m beats) of an L2-normalised 12 x N sequence."""
    X = X / (np.linalg.norm(X, axis=0, keepdims=True) + 1e-9)
    N = X.shape[1] - m + 1
    if N < 2:
        return X
    return np.vstack([X[:, i:i + N] for i in range(m)])


def _oti(a, b):
    """Transposition of b that best matches a (optimal transposition index)."""
    ga, gb = a.mean(1), b.mean(1)
    return int(np.argmax([ga @ np.roll(gb, k) for k in range(12)]))


def _qmax_py(R, go=5.0, ge=0.5):
    """Serra et al. (2009) Qmax on a binary cross-recurrence plot R (N x M)."""
    N, M = R.shape
    Q = np.zeros((N + 2, M + 2))
    best = 0.0
    for i in range(2, N + 2):
        for j in range(2, M + 2):
            if R[i - 2, j - 2]:
                q = max(Q[i - 1, j - 1], Q[i - 2, j - 1], Q[i - 1, j - 2]) + 1.0
            else:
                q = 0.0
                for di, dj in ((1, 1), (2, 1), (1, 2)):
                    prev = Q[i - di, j - dj]
                    if prev > 0:
                        q = max(q, prev - (go if R[i - 2 - di + 1, j - 2 - dj + 1] else ge))
            Q[i, j] = q
            if q > best:
                best = q
    return best


try:  # numba makes the pairwise alignment ~100x faster; the pure-Python version gives the same result
    from numba import njit
    _qmax = njit(cache=True)(_qmax_py)
except ImportError:  # pragma: no cover
    _qmax = _qmax_py


def voiced_only(X):
    """Drop beats with no pitch (silence, unvoiced or instrumental beats): an empty beat has no
    direction, and in the recurrence plot it matched every beat of every other song."""
    keep = X.sum(0) > 1e-6
    return X[:, keep]


def align_score(a, b, kappa=0.1, m=3, keys=2):
    """Qmax local-alignment score of sequences a and b over the best transpositions and 1x/2x tempo."""
    a, b = voiced_only(a), voiced_only(b)
    if a.shape[1] < m + 4 or b.shape[1] < m + 4:
        return 0.0
    ga = a.mean(1)
    ks = np.argsort([-(ga @ np.roll(b.mean(1), k)) for k in range(12)])[:keys]
    best = 0.0
    for b2 in _tempo_variants(b):
        for k in ks:
            B = np.roll(b2, int(k), axis=0)
            Ea, Eb = _embed(a, m), _embed(B, m)
            D = 1.0 - Ea.T @ Eb / m
            ta = np.quantile(D, kappa, axis=1, keepdims=True)
            tb = np.quantile(D, kappa, axis=0, keepdims=True)
            R = (D <= ta) & (D <= tb) & (D < 1.0 - 1e-6)  # orthogonal beats never count as alike
            best = max(best, _qmax(R) / np.sqrt(min(R.shape)))
    return best


def _tempo_variants(b):
    """b at its own tempo, at double length (half tempo) and at half length (double tempo)."""
    out = [b]
    out.append(np.repeat(b, 2, axis=1))
    if b.shape[1] >= 16:
        out.append(b[:, : b.shape[1] // 2 * 2].reshape(12, -1, 2).mean(2))
    return out


# ---------------------------------------------------------------- ranking

def rank(args):
    out = Path(args.out)
    tracks = {t["id"]: t for t in load_tracks(args.tracks)}
    F = dict(np.load(out / "features.npz", allow_pickle=True))
    ids = [i for i in tracks if f"{i}|chroma" in F]
    missing = [i for i in tracks if i not in ids]
    chroma = {i: F[f"{i}|chroma"] for i in ids}
    melody = {i: F[f"{i}|melody"] for i in ids}
    timbre = np.array([F[f"{i}|timbre"] for i in ids])
    timbre = (timbre - timbre.mean(0)) / (timbre.std(0) + 1e-9)
    tf = np.array([twodftm(chroma[i]) for i in ids])

    def cos(M):
        M = M / (np.linalg.norm(M, axis=1, keepdims=True) + 1e-9)
        return M @ M.T

    n = len(ids)
    S = {"timbre": cos(timbre), "2dftm": cos(tf)}
    prev = _saved_alignments(out, ids) if args.reuse else {}
    for name, seqs in (("chroma", chroma), ("melody", melody)):
        if name in prev:
            S[name] = prev[name]
            continue
        M = np.zeros((n, n))
        for a in range(n):
            for b in range(n):
                if a != b:
                    M[a, b] = align_score(seqs[ids[a]], seqs[ids[b]])
        S[name] = (M + M.T) / 2  # symmetric
    S["chroma+melody"] = _z(S["chroma"]) + _z(S["melody"])
    # Hub correction (CSLS, Lample et al. 2018): a track that scores high against everything (a
    # drone-like pitch track, a dense chord loop) is pulled down by its own mean top-k similarity.
    for name in ("chroma", "melody"):
        S[f"{name} (hub-corrected)"] = _csls(S[name])
    S["chroma+melody (hub-corrected)"] = _z(S["chroma (hub-corrected)"]) + _z(S["melody (hub-corrected)"])

    queries = [(i, j) for i in ids for j in ids if i != j and tracks[i]["role"] == "copy"
               and tracks[j]["role"] == "source" and tracks[i]["pair"] == tracks[j]["pair"]]
    rows, summary = [], {}
    for name, M in S.items():
        ranks = []
        for q, src in queries:
            a = ids.index(q)
            order = [ids[b] for b in np.argsort(-M[a]) if b != a]
            r = order.index(src) + 1
            ranks.append(r)
            rows.append({"method": name, "copy": q, "source": src, "rank": r, "of": n - 1,
                         "top": order[0], "score": round(float(M[a, ids.index(src)]), 4)})
        ranks = np.array(ranks)
        rnd = np.mean([1.0 / k for k in range(1, n)])  # expected reciprocal rank at random
        summary[name] = {"queries": len(ranks), "gallery": n - 1,
                         "top1": int((ranks == 1).sum()), "top3": int((ranks <= 3).sum()),
                         "top5": int((ranks <= 5).sum()), "median_rank": float(np.median(ranks)),
                         "mrr": round(float(np.mean(1 / ranks)), 3), "mrr_random": round(float(rnd), 3)}
    with open(out / "ranks.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (out / "summary.json").write_text(json.dumps({"tracks": n, "missing": missing, "methods": summary}, indent=1))
    np.savez_compressed(out / "similarity.npz", ids=np.array(ids), **{k: v for k, v in S.items()})
    print(json.dumps(summary, indent=1))
    if missing:
        print("no features:", ", ".join(missing), file=sys.stderr)


def _saved_alignments(out, ids):
    """Chroma and melody alignment matrices from an earlier rank run over the same tracks."""
    p = out / "similarity.npz"
    if not p.exists():
        return {}
    z = np.load(p, allow_pickle=True)
    old = list(z["ids"])
    if set(ids) - set(old):
        return {}
    idx = [old.index(i) for i in ids]
    return {k: z[k][np.ix_(idx, idx)] for k in ("chroma", "melody") if k in z.files}


def _csls(M, k=10):
    """Cross-domain similarity local scaling: 2*s(a,b) - r(a) - r(b), r = mean of the k best scores."""
    X = M.copy()
    np.fill_diagonal(X, -np.inf)
    k = max(1, min(k, len(X) - 1))
    r = np.sort(X, axis=1)[:, -k:].mean(1)
    out = 2 * M - r[:, None] - r[None, :]
    np.fill_diagonal(out, 0.0)
    return out


def _z(M):
    v = M[~np.eye(len(M), dtype=bool)]
    return (M - v.mean()) / (v.std() + 1e-9)


# ---------------------------------------------------------------- synthetic self-test

def _align_row(job):
    a, seqs, idx = job
    return a, [align_score(seqs[a], seqs[b]) if b > a else 0.0 for b in idx]


def discover(args):
    """All-against-all search for tune pairs nobody listed: every track in the features is
    compared with every other (chroma and melody alignment, hub-corrected), and pairs that stand
    out for either signal are written to ``candidates.csv``. Pairs whose titles are alike
    (versions of one song) are marked ``same_title`` rather than dropped. Rows already computed
    are cached in ``align_cache.npz``, so an interrupted run resumes."""
    from concurrent.futures import ProcessPoolExecutor

    out = Path(args.out)
    tracks = {t["id"]: t for t in load_tracks(args.tracks)}
    F = dict(np.load(out / "features.npz", allow_pickle=True))
    ids = [i for i in tracks if f"{i}|chroma" in F]
    n = len(ids)
    cache_p = out / "align_cache.npz"
    S, done = {}, np.zeros(n, bool)
    if cache_p.exists():
        c = np.load(cache_p, allow_pickle=True)
        if list(c["ids"]) == ids:
            S = {k: c[k] for k in ("chroma", "melody")}
            done = c["done"]
    for name in ("chroma", "melody"):
        S.setdefault(name, np.zeros((n, n)))
    idx = list(range(n))
    seqs = {name: [F[f"{i}|{name}"] for i in ids] for name in ("chroma", "melody")}
    todo = [a for a in range(n) if not done[a]]
    print(f"{n} tracks, {len(todo)} rows to align", file=sys.stderr)
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for k0 in range(0, len(todo), 10):
            batch = todo[k0:k0 + 10]
            for name in ("chroma", "melody"):
                for a, row in pool.map(_align_row, [(a, seqs[name], idx) for a in batch]):
                    S[name][a, :] = row
            done[batch] = True
            np.savez_compressed(cache_p, ids=np.array(ids), done=done, **S)
            k = k0 + len(batch)
            rate = (time.time() - t0) / k
            print(f"row {k}/{len(todo)}, ~{rate * (len(todo) - k) / 60:.0f} min left", file=sys.stderr)
    full = {name: S[name] + S[name].T for name in S}
    hub = {name: _csls(full[name]) for name in full}
    z = {name: _z(hub[name]) for name in hub}
    rows = []
    order = {name: np.argsort(-hub[name], axis=1) for name in hub}
    for a in range(n):
        for b in range(a + 1, n):
            zc, zm = float(z["chroma"][a, b]), float(z["melody"][a, b])
            if max(zc, zm) < args.min_z:
                continue
            ta, tb = tracks[ids[a]], tracks[ids[b]]
            rank_ab = {name: int(np.where(order[name][a] == b)[0][0]) + 1 for name in hub}
            rank_ba = {name: int(np.where(order[name][b] == a)[0][0]) + 1 for name in hub}
            rows.append({
                "a": ids[a], "a_title": ta["title"], "a_artist": ta.get("artist", ""),
                "b": ids[b], "b_title": tb["title"], "b_artist": tb.get("artist", ""),
                "z_chords": round(zc, 2), "z_tune": round(zm, 2),
                "rank_chords": max(rank_ab["chroma"], rank_ba["chroma"]),
                "rank_tune": max(rank_ab["melody"], rank_ba["melody"]),
                "signal": "both" if min(zc, zm) >= args.min_z else ("chords" if zc >= zm else "tune"),
                "same_title": sim(ta["title"], tb["title"]) >= 0.6,
            })
    rows.sort(key=lambda r: -max(r["z_chords"], r["z_tune"]))
    with open(out / "candidates.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["a"])
        w.writeheader()
        w.writerows(rows)
    np.savez_compressed(out / "discover_similarity.npz", ids=np.array(ids), **{f"{k}_hub": v for k, v in hub.items()})
    print(f"{len(rows)} candidate pairs (z >= {args.min_z}); "
          f"{sum(not r['same_title'] for r in rows)} with different titles", file=sys.stderr)


def selftest(_args):
    """A tune, its copy (other key, tempo, timbre, added chords), and unrelated tunes."""
    rng = np.random.default_rng(1)
    sr = SR

    def render(notes, bpm, shift, timbre, chords):
        beat = 60 / bpm
        out = []
        for k, p in enumerate(notes):
            t = np.arange(int(sr * beat)) / sr
            f = 440 * 2 ** ((p + shift - 9) / 12)
            env = np.exp(-3 * t / beat)
            x = sum(a * np.sin(2 * np.pi * f * (h + 1) * t) for h, a in enumerate(timbre)) * env
            if chords:
                root = 220 * 2 ** ((p + shift - 9 - 12) / 12)
                x = x + 0.3 * sum(np.sin(2 * np.pi * root * r * t) for r in (1, 1.26, 1.5))
            click = np.zeros_like(t)
            click[:200] = rng.normal(0, 0.5, 200)
            out.append(x + click)
        y = np.concatenate(out)
        return y / np.abs(y).max()

    tune = list(rng.integers(0, 12, 48))
    others = [list(rng.integers(0, 12, 48)) for _ in range(4)]
    sigs = {"src": render(tune, 100, 0, [1, .5, .2], False),
            "copy": render(tune[8:] + tune[:8], 125, 5, [1, .1, .6, .3], True)}
    for k, o in enumerate(others):
        sigs[f"other{k}"] = render(o, 100 + 7 * k, k, [1, .5, .2], k % 2 == 0)
    F = {k: analyse_signal(v.astype(np.float32), sr) for k, v in sigs.items()}
    for name in ("chroma", "melody"):
        sc = {k: align_score(F["copy"][name], F[k][name]) for k in F if k != "copy"}
        print(name, {k: round(v, 2) for k, v in sorted(sc.items(), key=lambda x: -x[1])})
    v = {k: twodftm(F[k]["chroma"]) for k in F}
    print("2dftm", {k: round(float(v["copy"] @ v[k] / len(v[k])), 2) for k in F if k != "copy"})


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("tracks")
    f.add_argument("--out", required=True)
    f.add_argument("--country", default="US")
    f.add_argument("--gap", type=float, default=3.5, help="seconds between requests (iTunes ~20/min)")
    f.add_argument("--min-match", type=float, default=0.55)
    f.add_argument("--refresh", action="store_true")
    r = sub.add_parser("rank")
    r.add_argument("tracks")
    r.add_argument("--out", required=True)
    r.add_argument("--reuse", action="store_true",
                   help="reuse chroma/melody alignments from an earlier run's similarity.npz (minutes, not half an hour)")
    lo = sub.add_parser("local", help="analyse your own audio files named in the path column")
    lo.add_argument("tracks")
    lo.add_argument("--out", required=True)
    lo.add_argument("--refresh", action="store_true")
    ar = sub.add_parser("archive", help="full tracks published by 1965 from the Internet Archive")
    ar.add_argument("tracks")
    ar.add_argument("--out", required=True)
    ar.add_argument("--gap", type=float, default=1.0)
    ar.add_argument("--min-match", type=float, default=0.6)
    ar.add_argument("--refresh", action="store_true")
    d = sub.add_parser("discover", help="all-against-all search for unlisted tune pairs")
    d.add_argument("tracks")
    d.add_argument("--out", required=True)
    d.add_argument("--min-z", type=float, default=3.0, help="keep pairs this many SDs above the mean (either signal)")
    d.add_argument("--workers", type=int, default=1)
    sub.add_parser("selftest")
    a = p.parse_args()
    {"fetch": fetch, "local": local, "archive": archive, "rank": rank, "discover": discover, "selftest": selftest}[a.cmd](a)


if __name__ == "__main__":
    main()
