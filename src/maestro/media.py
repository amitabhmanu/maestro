"""Playable media for the atlas (`maestro-media`): whole films and songs that can be watched or heard
inside the site, each with the reason it may be shown.

- `films`: for every register film with a Wikidata id, Wikidata's Internet Archive item (P724), YouTube
  video (P1651) and Commons video (P10), with its copyright status (P6216). Whatever a site lets us embed is
  shown (Amitabh, 12 Dec 2026), each row with its `rights`: public domain (Wikidata says so, or released before
  1931; uploaders' own licence notes on archive.org are not trusted), free licence (Commons), rights holder
  (a channel in `youtube_channels.tsv`) or unconfirmed, when the page names the site, uploader and link. A YouTube video Wikidata names is listed
  as a link; whether it may be embedded is checked where a YouTube key is (the PC).
- `recordings`: song recordings found on the Internet Archive by a canon's recordings search (rows marked
  new, same as before or better than before, piracy rips and covers already left out), as listen links
  and archive.org embeds.
- `youtube`: asks the YouTube Data API (`videos.list`, status, length and channel only; one quota unit per
  50 videos; the key from `YOUTUBE_API_KEY`, sent only on the request) whether each YouTube video the film
  ledger and the canon snapshots name still exists, is public and allows embedding, and is not blocked in
  India or the United States. Answers go to `maestros/atlas/youtube.tsv` (resumable: checked videos are
  skipped unless `--recheck`), and the film ledger's YouTube rows become playable (a whole film, 40 minutes
  or more, in YouTube's privacy-enhanced player), clip (a trailer or song clip that may be embedded) or link.
- `coverage`: per canon, how many songs can be played in the site (a recording, or an official upload
  that allows embedding) and how many only link out.

The film ledger is `maestros/atlas/media.tsv`. Nothing is downloaded or hosted.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
import re
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any

from maestro.images import _q, sparql

DEFAULT_LEDGER = Path("maestros/atlas/media.tsv")
RECORDINGS = Path("maestros/atlas/recordings.tsv")
WRONG = Path("maestros/atlas/recordings_wrong.tsv")  # files that hold another song than the one they were matched to
REC_COLUMNS = ["maestro", "unit", "title", "year", "identifier", "file", "page", "embed", "licence", "note"]
COLUMNS = ["subject", "register", "title", "year", "kind", "id", "embed", "status", "rights", "source", "channel", "basis"]
PD = "Q19652"  # public domain
PD_BY_DATE_BEFORE = 1931  # US: works published before 1931 are in the public domain as of 2026
CLEAN = {"new", "same as before", "better than before"}
# Amitabh, 12 Dec 2026: whatever a site lets us embed is shown; where the rights are not clear, the page says
# where it came from (site, uploader, link).
IA_UNCONFIRMED = "uploaded to the Internet Archive; rights not confirmed, the Internet Archive allows embedding"
YT_LEDGER = Path("maestros/atlas/youtube.tsv")
YT_COLUMNS = ["id", "found", "privacy", "upload", "embeddable", "blocked", "allowed", "seconds", "channel", "checked"]
YT_API = "https://www.googleapis.com/youtube/v3/videos"
YT_REGIONS = ("IN", "US")  # the site's audience: a video blocked in either is not embedded
FULL_FILM_SECONDS = 40 * 60
YT_CHANNELS = Path("maestros/atlas/youtube_channels.tsv")  # channels that hold the rights to the films they upload
YT_ID = re.compile(r"(?:youtu\.be/|[?&]v=|/shorts/|/embed/)([\w-]{11})")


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
                else:  # the Internet Archive lets anyone embed its items: shown, with where it came from
                    st, why = "playable", IA_UNCONFIRMED
                rows.append({**base, "kind": "internet_archive", "id": ident, "embed": ia_embed(ident), "status": st,
                             "rights": "unconfirmed" if why == IA_UNCONFIRMED else "public domain",
                             "source": f"https://archive.org/details/{ident}", "basis": why})
            for vid in sorted(d["vid"]):
                name = urllib.parse.unquote(vid.rsplit("/", 1)[-1]).replace(" ", "_")
                rows.append({**base, "kind": "commons_video", "id": name,
                             "embed": f"https://commons.wikimedia.org/wiki/File:{urllib.parse.quote(name)}?embedplayer=yes",
                             "status": "playable", "rights": "free licence", "source": f"https://commons.wikimedia.org/wiki/File:{urllib.parse.quote(name)}",
                             "basis": "Wikimedia Commons file (free by Commons' rules)"})
            for yt in sorted(d["yt"]):
                rows.append({**base, "kind": "youtube", "id": yt, "embed": "", "status": "unchecked",
                             "basis": "named on Wikidata; embedding to check with the YouTube key"})
        if (i // chunk) % 20 == 0:
            log(f"films {min(i + chunk, len(qs))}/{len(qs)}: {len(rows)} media rows")
        time.sleep(pause)
    return rows


def yt_id(url: str) -> str | None:
    m = YT_ID.search(url or "")
    return m.group(1) if m else None


def nocookie(vid: str) -> str:
    return f"https://www.youtube-nocookie.com/embed/{vid}"


def iso_seconds(d: str) -> int | None:
    """Seconds in an ISO 8601 duration such as PT1H2M3S (None if it is not one)."""
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", d or "")
    if not m or not d.strip("PT"):
        return None
    dd, h, mi, se = (int(x or 0) for x in m.groups())
    return ((dd * 24 + h) * 60 + mi) * 60 + se


def youtube_ids(film_rows: list[dict[str, str]], snaps: list[dict[str, Any]]) -> list[str]:
    """Every YouTube video id the film ledger and the canon snapshots' watch links name."""
    ids = {r["id"] for r in film_rows if r.get("kind") == "youtube" and re.fullmatch(r"[\w-]{11}", r.get("id", ""))}
    for snap in snaps:
        for u in snap.get("units", []):
            for m in u.get("media") or []:
                if m.get("kind") == "watch" and (v := yt_id(m.get("url", ""))):
                    ids.add(v)
    return sorted(ids)


def yt_row(vid: str, item: dict[str, Any] | None, today: str) -> dict[str, str]:
    """One ledger row from a `videos.list` item (None: YouTube returned nothing, so deleted or private)."""
    if not item:
        return {"id": vid, "found": "no", "checked": today}
    st, cd, sn = item.get("status") or {}, item.get("contentDetails") or {}, item.get("snippet") or {}
    rr = cd.get("regionRestriction") or {}
    secs = iso_seconds(cd.get("duration", ""))
    return {"id": vid, "found": "yes", "privacy": st.get("privacyStatus", ""), "upload": st.get("uploadStatus", ""),
            "embeddable": "yes" if st.get("embeddable") else "no",
            "blocked": " ".join(sorted(rr.get("blocked") or [])), "allowed": " ".join(sorted(rr.get("allowed") or [])),
            "seconds": "" if secs is None else str(secs), "channel": sn.get("channelTitle", ""), "checked": today}


def yt_verdict(r: dict[str, str]) -> tuple[bool, str]:
    """(may be embedded, reason) for one ledger row."""
    if r.get("found") != "yes":
        return False, "no longer on YouTube (deleted or private)"
    if r.get("privacy") != "public":
        return False, f"{r.get('privacy') or 'not public'} on YouTube"
    if r.get("upload") not in ("processed", ""):
        return False, f"upload {r['upload']}"
    if r.get("embeddable") != "yes":
        return False, "the uploader does not allow embedding"
    blocked, allowed = set(r.get("blocked", "").split()), set(r.get("allowed", "").split())
    out = [c for c in YT_REGIONS if c in blocked or (allowed and c not in allowed)]
    if out:
        return False, "blocked in " + " and ".join(out)
    return True, f"YouTube allows embedding (checked {r.get('checked', '')})"


def read_youtube(path: Path = YT_LEDGER) -> dict[str, dict[str, str]]:
    return {r["id"]: r for r in read_rows(path)} if path.exists() else {}


def write_youtube(path: Path, rows: dict[str, dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write("# YouTube videos the atlas names, as the YouTube Data API described them (maestro-media youtube):\n"
                "# found, privacy, upload status, embeddable, region blocks, length and channel; no titles or media.\n")
        w = csv.DictWriter(f, YT_COLUMNS, delimiter="\t", extrasaction="ignore", lineterminator="\n", restval="")
        w.writeheader()
        w.writerows(rows[k] for k in sorted(rows))


def yt_fetch(ids: list[str], key: str, user_agent: str) -> dict[str, Any]:
    import urllib.error
    import urllib.request

    q = urllib.parse.urlencode({"part": "status,contentDetails,snippet", "id": ",".join(ids),
                                "maxResults": 50, "key": key})
    req = urllib.request.Request(f"{YT_API}?{q}", headers={"User-Agent": user_agent, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:  # never let the key reach a log: report the status and API reason only
        try:
            why = json.loads(e.read().decode("utf-8"))["error"]["errors"][0]["reason"]
        except Exception:  # noqa: BLE001
            why = ""
        raise RuntimeError(f"YouTube API answered {e.code} {why}".strip()) from None


def check_youtube(ids: list[str], key: str, done: dict[str, dict[str, str]], fetch=None, today: str | None = None,
                  pause: float = 0.5, save=None, log=print) -> dict[str, dict[str, str]]:
    """Ask YouTube about each id not in `done` (50 a call); `save(done)` runs every 20 calls and at the end."""
    from maestro.crawl.fetcher import USER_AGENT

    today = today or time.strftime("%Y-%m-%d")
    fetch = fetch or (lambda batch: yt_fetch(batch, key, USER_AGENT))
    todo = [v for v in ids if v not in done]
    for n, i in enumerate(range(0, len(todo), 50), 1):
        batch = todo[i:i + 50]
        items = {it.get("id"): it for it in fetch(batch).get("items", [])}
        for v in batch:
            done[v] = yt_row(v, items.get(v), today)
        if save and n % 20 == 0:
            save(done)
            log(f"youtube {min(i + 50, len(todo))}/{len(todo)} checked")
        if pause:
            time.sleep(pause)
    if save:
        save(done)
    return done


def rights_channels(path: Path = YT_CHANNELS) -> set[str]:
    return {r["channel"] for r in read_rows(path)} if path.exists() else set()


def apply_youtube(film_rows: list[dict[str, Any]], yt: dict[str, dict[str, str]],
                  channels: set[str] | None = None) -> list[dict[str, Any]]:
    """The film ledger's YouTube rows after the check: playable (a whole film that may be embedded, and either in
    the public domain (Wikidata says so, or released before 1931) or uploaded by a channel that holds its rights,
    `youtube_channels.tsv`), clip (a shorter video that may be embedded), link (link out only, with the reason) or
    unchecked. Anyone can upload a whole film to YouTube, so YouTube allowing the embed is not enough."""
    channels = rights_channels() if channels is None else channels
    pd = {r["subject"] for r in film_rows if r.get("basis") == "Wikidata: public domain"}
    for r in film_rows:
        if r.get("kind") == "internet_archive":  # rows written before the 12 Dec rule
            if r.get("status") == "link" or r.get("basis", "").startswith("no public domain statement"):
                r.update(status="playable", embed=ia_embed(r["id"]), basis=IA_UNCONFIRMED)
            r["rights"] = "unconfirmed" if r.get("basis") == IA_UNCONFIRMED else "public domain"
            r["source"] = f"https://archive.org/details/{r['id']}"
            continue
        if r.get("kind") == "commons_video":
            r.update(rights="free licence", source=f"https://commons.wikimedia.org/wiki/File:{urllib.parse.quote(r['id'])}")
            continue
        if r.get("kind") != "youtube":
            continue
        y = yt.get(r["id"])
        if not y:
            r.update(status="unchecked", embed="", basis="named on Wikidata; embedding to check with the YouTube key")
            continue
        ok, why = yt_verdict(y)
        secs = int(y["seconds"]) if y.get("seconds", "").isdigit() else 0
        by = f" by {y['channel']}" if y.get("channel") else ""
        year = int(r["year"]) if str(r.get("year") or "").isdigit() else None
        free = r["subject"] in pd or (year is not None and year < PD_BY_DATE_BEFORE)
        rights = y.get("channel") in channels
        right = "public domain" if free else "rights holder" if rights else "unconfirmed"
        src = {"source": f"https://www.youtube.com/watch?v={r['id']}", "channel": y.get("channel", "")}
        if ok and secs >= FULL_FILM_SECONDS:
            r.update(status="playable", embed=nocookie(r["id"]), rights=right, **src,
                     basis=f"named on Wikidata; a {secs // 60}-minute upload{by}; {why}")
        elif ok:
            r.update(status="clip", embed=nocookie(r["id"]), rights=right, **src,
                     basis=f"named on Wikidata; a {max(secs // 60, 1)}-minute clip or trailer{by}; {why}")
        else:
            r.update(status="link", embed="", rights="", **src, basis=f"named on Wikidata; {why}")
    return film_rows


def write_ledger(path: Path, rows: list[dict[str, Any]]) -> None:
    rows = sorted(rows, key=lambda r: (r["register"], str(r["year"]), r["title"].lower(), r["kind"], r["id"]))
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write("# Atlas film media (maestro-media films): Wikidata's Internet Archive items, Commons videos and YouTube\n"
                "# videos for register films. status: playable (the site lets us embed it), clip (YouTube: a trailer or clip\n"
                "# that may be embedded), link (link out only), unchecked (YouTube: embedding not yet checked). rights: public\n"
                "# domain, free licence, rights holder or unconfirmed (the page then names the source and uploader).\n")
        w = csv.DictWriter(f, COLUMNS, delimiter="\t", extrasaction="ignore", lineterminator="\n", restval="")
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


def write_recordings(rows: list[dict[str, str]], path: Path = RECORDINGS, wrong: Path = WRONG) -> None:
    """Write the ledger, without the files heard or read to be another song (`recordings_wrong.tsv`)."""
    bad = {(r["maestro"], r["unit"], r["file"]) for r in read_rows(wrong)} if wrong.exists() else set()
    rows = [r for r in rows if (r["maestro"], str(r["unit"]), r["file"]) not in bad]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write("# Song recordings on the Internet Archive found by the recordings searches (clean rows only:\n"
                "# piracy rips and karaoke covers left out) and Great 78 Project sides matched by title\n"
                "# (maestro-media great78). Read by maestro-explore as listen links and embeds.\n")
        w = csv.DictWriter(f, fieldnames=REC_COLUMNS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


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
    (a YouTube upload checked to allow embedding), only a link out (Last.fm, lyrics pages), or nothing; and the films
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
        elif any(m.get("kind") == "watch" and m.get("embed") for m in u.get("media") or []):
            c["video"] += 1
        elif kinds:
            c["link_only"] += 1
        else:
            c["none"] += 1
    return c


# ---- Great 78 Project ------------------------------------------------------------------------------------------

IA_SEARCH = "https://archive.org/advancedsearch.php"
IA_META = "https://archive.org/metadata/"
G78_COLLECTIONS = ("georgeblood", "78rpm")
G78_LICENCE = "Great 78 Project transfer; rights not stated, the Internet Archive allows embedding"


def _fold(s: str) -> str:
    """A title folded for matching: accents, case, punctuation and a leading article gone."""
    import unicodedata

    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"\(.*?\)|\[.*?\]", " ", s)
    s = re.sub(r"[^a-z0-9\u0600-\u06ff\u3040-\u30ff\u4e00-\u9fff]+", " ", s).strip()
    return re.sub(r"^(?:the|le|la|les|l|el|los|las|o|a|un|une) ", "", s)


def _ia_json(url: str, user_agent: str, pause: float) -> Any:
    import urllib.request

    time.sleep(pause)
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def great78_items(creators: list[str], user_agent: str, pause: float = 1.0) -> list[dict[str, Any]]:
    """Every Great 78 Project (and 78rpm collection) side whose creator field names one of the spellings."""
    q = "(" + " OR ".join(f'creator:("{c}")' for c in creators) + ") AND collection:(" + " OR ".join(G78_COLLECTIONS) + ")"
    out, seen, page = [], set(), 1
    while True:
        params = [("q", q), ("rows", "200"), ("page", str(page)), ("output", "json")]
        params += [("fl[]", f) for f in ("identifier", "title", "date", "creator", "licenseurl")]
        docs = _ia_json(IA_SEARCH + "?" + urllib.parse.urlencode(params), user_agent, pause)["response"]["docs"]
        for d in docs:
            if d["identifier"] not in seen:
                seen.add(d["identifier"])
                out.append(d)
        if len(docs) < 200:
            return out
        page += 1


def great78_match(snap: dict[str, Any], items: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Pair tiered canon songs with sides of the same title (folded); a title two songs share is left alone,
    and each song keeps its earliest side."""
    by: dict[str, list[dict[str, Any]]] = {}
    for u in snap.get("units", []):
        if u.get("tier"):
            by.setdefault(_fold(u.get("title") or ""), []).append(u)
    best: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    for it in items:
        t = it.get("title") or ""
        t = t[0] if isinstance(t, list) else t
        us = by.get(_fold(t)) or []
        if len(us) != 1 or not _fold(t):
            continue
        u = us[0]
        k, y = str(u["id"]), str(it.get("date") or "9999")[:4]
        if k not in best or y < str(best[k][1].get("date") or "9999")[:4]:
            best[k] = (u, it)
    return list(best.values())


def great78_rows(slug: str, pairs: list[tuple[dict[str, Any], dict[str, Any]]], user_agent: str,
                 pause: float = 1.0, log=print) -> list[dict[str, str]]:
    """Recordings-ledger rows for matched sides: the side's main MP3 (not the alternate transfers)."""
    rows = []
    for u, it in pairs:
        ident = it["identifier"]
        try:
            files = _ia_json(IA_META + urllib.parse.quote(ident) + "/files", user_agent, pause).get("result", [])
        except Exception as e:  # noqa: BLE001 - one bad item does not stop the run
            log(f"{ident}: {e}")
            continue
        mp3 = sorted((f["name"] for f in files if f.get("name", "").lower().endswith(".mp3")),
                     key=lambda n: (bool(re.search(r"_(?:alt|\d+)\.mp3$|restored|denoise", n, re.IGNORECASE)), len(n)))
        if not mp3:
            continue
        y = str(it.get("date") or "")[:4]
        rows.append({"maestro": slug, "unit": str(u["id"]), "title": u.get("title") or "", "year": y if y.isdigit() else "",
                     "identifier": ident, "file": mp3[0], "page": f"https://archive.org/details/{ident}",
                     "embed": ia_embed(ident, mp3[0]), "licence": it.get("licenseurl") or G78_LICENCE,
                     "note": "78 rpm side, Great 78 Project; surface noise"})
    return rows


def main(argv: list[str] | None = None) -> int:
    from maestro.crawl.fetcher import USER_AGENT

    ap = argparse.ArgumentParser(prog="maestro-media", description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["films", "youtube", "recordings", "great78", "coverage"])
    ap.add_argument("--creator", action="append", default=[], help="great78: a spelling of the maestro in the sides' creator field")
    ap.add_argument("--register", action="append", default=[], metavar="SLUG=FILE")
    ap.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    ap.add_argument("--canon", type=Path, action="append", default=[], help="coverage: canon snapshots")
    ap.add_argument("--recordings", type=Path, action="append", default=[],
                    help="coverage: a recordings search's best.csv(.gz) (maestro, unit, status, source, identifier, file)")
    ap.add_argument("--out", type=Path, help="coverage: write JSON here")
    ap.add_argument("--youtube-ledger", type=Path, default=YT_LEDGER)
    ap.add_argument("--recheck", action="store_true", help="youtube: ask again about videos already checked")
    ap.add_argument("--apply-only", action="store_true", help="youtube: no API calls; update the film ledger from youtube.tsv")
    a = ap.parse_args(argv)
    if a.command == "youtube":
        film_rows = read_rows(a.ledger)
        snaps = [json.loads(p.read_text(encoding="utf-8")) for p in a.canon]
        done = {} if a.recheck else read_youtube(a.youtube_ledger)
        if not a.apply_only:
            from maestro.config import load_env

            load_env()
            key = os.environ.get("YOUTUBE_API_KEY")
            if not key:
                ap.error("YOUTUBE_API_KEY is not set (put it in .env)")
            ids = youtube_ids(film_rows, snaps)
            print(f"{len(ids)} videos, {sum(v not in done for v in ids)} to check", file=sys.stderr)
            check_youtube(ids, key, done, save=lambda d: write_youtube(a.youtube_ledger, d),
                          log=lambda m: print(m, file=sys.stderr))
        write_ledger(a.ledger, apply_youtube(film_rows, done))
        by: dict[str, int] = {}
        for r in done.values():
            ok, why = yt_verdict(r)
            k = "embeddable" if ok else why.split(" (")[0]
            by[k] = by.get(k, 0) + 1
        films: dict[str, int] = {}
        for r in film_rows:
            if r.get("kind") == "youtube":
                films[r["status"]] = films.get(r["status"], 0) + 1
        print(json.dumps({"videos": by, "film_rows": films}, indent=1))
        return 0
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
    if a.command == "great78":
        if len(a.canon) != 1 or not a.creator:
            ap.error("great78 needs one --canon snapshot and at least one --creator")
        snap = json.loads(a.canon[0].read_text(encoding="utf-8"))
        slug = (snap.get("maestro") or {}).get("slug") or a.canon[0].stem
        items = great78_items(a.creator, USER_AGENT)
        pairs = great78_match(snap, items)
        print(f"{slug}: {len(items)} sides, {len(pairs)} matched", file=sys.stderr)
        old = read_rows(RECORDINGS) if RECORDINGS.exists() else []
        have = {(r["maestro"], r["unit"]) for r in old}
        new = [r for r in great78_rows(slug, [p for p in pairs if (slug, str(p[0]["id"])) not in have], USER_AGENT,
                                       log=lambda m: print(m, file=sys.stderr))]
        write_recordings(old + new)
        print(json.dumps({"maestro": slug, "sides": len(items), "matched": len(pairs), "added": len(new)}))
        return 0
    if a.command == "recordings":
        rows = recording_rows([r for p in a.recordings for r in read_rows(p)])
        write_recordings(rows)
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
