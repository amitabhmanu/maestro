"""Freely licensed images for the atlas: maestro portraits, film posters and stills, and portraits of the
composers, lyricists and singers the registers credit (`maestro-images`).

Images come only from Wikimedia Commons, named by Wikidata: image (P18) for people and films, film poster
(P3383) for films; `posters` adds a frame of each film that plays from Commons and the posters (by file
name) in each film's Commons category (P373). Each Commons file's licence is read from its file page (the machine-readable
`licensetpl_*` and `fileinfotpl_*` markup that every Commons licence template carries; file pages are open
to crawlers, the API is not), and only public domain files and free licences are accepted. The ledger
(`maestros/atlas/images.tsv`, one row per subject and file) keeps file, licence, author, the attribution
line and the verdict, so the site credits every image it shows. Thumbnails are Commons' own scaled copies
(`thumb_url`); nothing is copied into the repository.

Steps (each resumable; the ledger only grows, a file re-checked replaces its own row):
- `collect`: subjects (catalogue maestros, register films, film composers and lyricists from Wikidata,
  register singers matched by exact name to Wikidata's playback singers) and their Commons files.
- `check`: fetch each file page once at the polite rate and record its licence and verdict.
- `report`: counts per group, the rejected files and why, the credits list, and a contact-sheet sample.
- `site`: the public site's share: `canon/images.json` (a portrait per catalogue maestro) and `credits.html`
  (every accepted image with author, licence and its Commons page).
Nothing here is specific to one maestro.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import random
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_LEDGER = Path("maestros/atlas/images.tsv")
COLUMNS = ["subject", "kind", "label", "year", "group", "role", "file", "status", "reason", "licence",
           "licence_url", "author", "attribution", "credit_line", "width", "height", "mime", "checked"]
SPARQL = "https://query.wikidata.org/sparql"
COMMONS_FILE = "https://commons.wikimedia.org/wiki/File:"
PLAYBACK_SINGER = "Q2643890"

# Licences accepted as free (Amitabh, plan R0: public domain or a free licence only). Matched against the
# template's short name, lower case, spaces folded. GFDL alone is not enough: it needs the full licence text
# beside every copy, which a thumbnail cannot carry.
FREE = [r"^public domain", r"^pd\b", r"^cc0", r"^cc[- ]by(-sa)?[- ]\d", r"^cc[- ]by(-sa)?$", r"^cc[- ]pd",
        r"^godl", r"^ogl", r"^open government licen", r"^attribution$", r"^free art licen", r"^fal\b",
        r"^copyrighted free use", r"^no restrictions", r"^nara", r"^ccby"]
NOT_FREE = [r"non-?commercial", r"\bnc\b", r"no ?deriv", r"\bnd\b", r"fair use", r"non-free"]
TROUBLE = re.compile(r"(nominated for deletion|deletion request|copyright violation|possibly unfree|"
                     r"lacks? (author|source|permission)|no permission|missing permission)", re.IGNORECASE)


def norm_file(name: str) -> str:
    """'http://commons.wikimedia.org/wiki/Special:FilePath/A%20b.jpg' or 'A b.jpg' -> 'A_b.jpg'."""
    name = urllib.parse.unquote(name.rsplit("/", 1)[-1]).strip()
    name = re.sub(r"^(File|Image):", "", name)
    return name.replace(" ", "_")


# Wikimedia serves thumbnails only at its standard widths (https://w.wiki/GHai); others answer 400.
THUMB_WIDTHS = (20, 40, 60, 120, 250, 330, 500, 960, 1280)
VIDEO_EXTS = ("webm", "ogv", "mpg", "mpeg")
IMAGE_EXTS = ("jpg", "jpeg", "png", "gif", "tif", "tiff", "webp", "svg")
# a file in a film's Commons category is taken as its poster only when its name says so
POSTER_NAME = re.compile(r"(poster|one[-_ ]sheet|window[-_ ]card|affiche|plakat|cartel)", re.IGNORECASE)
LOBBY_NAME = re.compile(r"lobby[-_ ]?card", re.IGNORECASE)
ROLE_RANK = {"poster": 0, "still": 1, "frame": 2}
NOT_ART = re.compile(r"(\.svg$|locator|location[_ ]map|satellite|^ISS\d|_map_|blank)", re.IGNORECASE)


def thumb_url(file: str, width: int = 250) -> str:
    """Commons' scaled copy of a file (upload.wikimedia.org thumb path; SVG and TIFF thumbs are PNG/JPEG)."""
    f = norm_file(file)
    h = hashlib.md5(f.encode("utf-8")).hexdigest()
    q = urllib.parse.quote(f)
    ext = f.rsplit(".", 1)[-1].lower()
    if ext in VIDEO_EXTS:  # a still frame Commons draws from the video
        return f"https://upload.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{q}/{width}px--{q}.jpg"
    suffix = ".png" if ext == "svg" else ".jpg" if ext in ("tif", "tiff", "pdf", "djvu") else ""
    lead = "page1-" if ext in ("pdf", "djvu", "tif", "tiff") else ""
    return f"https://upload.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{q}/{lead}{width}px-{q}{suffix}"


def file_page(file: str) -> str:
    return COMMONS_FILE + urllib.parse.quote(norm_file(file))


# ---- reading a Commons file page ------------------------------------------------------------------

def _spans(page: str, cls: str) -> list[str]:
    return [_text(m) for m in re.findall(rf'<span class="{cls}"[^>]*>(.*?)</span>', page, re.DOTALL)]


def _text(s: str) -> str:
    s = re.sub(r"<(style|script)\b.*?</\1>", " ", s, flags=re.DOTALL)  # template styles are not text
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _cell(page: str, tid: str) -> str:
    m = re.search(rf'id="{tid}"[^>]*>.*?</td>\s*<td[^>]*>(.*?)</td>', page, re.DOTALL)
    return _text(m.group(1)) if m else ""


def _author(page: str) -> str:
    """The Author field; a Creator template (a table of its own) gives just the creator's name."""
    m = re.search(r'id="fileinfotpl_aut"[^>]*>.*?</td>\s*<td[^>]*>(.*?)(?=<td id="fileinfotpl_|</table>\s*</div>\s*</div>|$)',
                  page, re.DOTALL)
    if not m:
        return ""
    cell = m.group(1)
    if "commons-creator" in cell:
        names = [_text(x) for x in re.findall(r'<span class="fn"[^>]*>(.*?)</span>\s*(?:&#160;|<|$)', cell, re.DOTALL)]
        names = [n for n in names if n]
        if names:
            return ", ".join(dict.fromkeys(names))
    return _cell(page, "fileinfotpl_aut")


def parse_file_page(raw: str) -> dict[str, Any]:
    """Licence names and links, attribution, author, source, size and trouble notes from a file page."""
    page = raw.replace("&#95;", "_")
    shorts = _spans(page, "licensetpl_short")
    links = _spans(page, "licensetpl_link")
    attr_req = "true" in [x.lower() for x in _spans(page, "licensetpl_attr_req")]
    attr = _spans(page, "licensetpl_attr")
    size = re.search(r"\(([\d,]+)\s*×\s*([\d,]+) pixels, file size: [^,]*, MIME type: <span class=\"mime-type\">([^<]+)<", page)
    if not size:
        size = re.search(r"([\d,]+)\s*×\s*([\d,]+)\s*pixels.*?MIME type:\s*(?:<[^>]+>)?\s*([\w/+.-]+)", page, re.DOTALL)
    body = re.search(r'<div id="mw-content-text".*?(?=<div class="printfooter"|$)', page, re.DOTALL)
    trouble = TROUBLE.search(_text(body.group(0)) if body else "")
    missing = "noarticletext" in page or "There is currently no text in this page" in page
    return {
        "licences": list(dict.fromkeys(s for s in shorts if s)),
        "links": list(dict.fromkeys(x for x in links if x.startswith("http"))),
        "attribution_required": attr_req,
        "attribution": attr[0] if attr else "",
        "author": _author(page)[:300],
        "source": _cell(page, "fileinfotpl_src")[:300],
        "width": int(size.group(1).replace(",", "")) if size else None,
        "height": int(size.group(2).replace(",", "")) if size else None,
        "mime": size.group(3) if size else "",
        "trouble": trouble.group(0) if trouble else "",
        "missing": missing,
    }


def verdict(info: dict[str, Any]) -> tuple[str, str, str]:
    """(status, reason, licence): accepted when any licence on the file is free and nothing flags it."""
    if info.get("missing"):
        return "rejected", "file not on Commons", ""
    if info.get("trouble"):
        return "rejected", f"flagged on Commons: {info['trouble'].lower()}", " | ".join(info["licences"])
    lic = info.get("licences") or []
    if not lic:
        return "rejected", "no machine-readable licence", ""
    free = [x for x in lic if any(re.search(p, x.lower()) for p in FREE)
            and not any(re.search(p, x.lower()) for p in NOT_FREE)]
    if free:
        return "accepted", "", free[0]
    if all(x.lower().startswith("gfdl") for x in lic):
        return "rejected", "GFDL only (needs the full licence text beside every copy)", lic[0]
    if all(re.match(r"(l?gpl|gnu (lesser )?general public)", x.lower()) for x in lic):
        # a software licence; Amitabh, R5 (12 Dec 2026): not used for images
        return "rejected", "GPL only (a software licence, not used for images)", " | ".join(lic)
    return "review", "licence not on the accepted list", " | ".join(lic)


def credit_line(info: dict[str, Any], licence: str) -> str:
    """'Author / Commons, CC BY-SA 4.0' (attribution text when the template gives one)."""
    who = info.get("attribution") or info.get("author") or "Unknown author"
    who = re.sub(r"\s*\(talk\)|\s*\(\s*\)", "", who).strip()[:160]
    return f"{who} / Wikimedia Commons, {licence}" if licence else f"{who} / Wikimedia Commons"


# ---- collecting subjects and their files ---------------------------------------------------------

def sparql(query: str, user_agent: str, tries: int = 4) -> list[dict[str, Any]]:
    data = urllib.parse.urlencode({"query": query}).encode()
    for attempt in range(tries):
        req = urllib.request.Request(SPARQL, data=data, headers={
            "Accept": "application/sparql-results+json", "User-Agent": user_agent})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)["results"]["bindings"]
        except Exception:  # the query service drops connections when busy
            if attempt == tries - 1:
                raise
            time.sleep(5 * 2 ** attempt)
    return []


def _q(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def collect(catalogue: dict[str, Any], registers: dict[str, dict[str, Any]], user_agent: str,
            chunk: int = 300, pause: float = 1.0, log=print) -> list[dict[str, Any]]:
    """Subjects with their Commons files: {subject, kind, label, year, group, role, file}. Groups: maestros,
    people (film composers, lyricists and singers), <register slug> films by decade."""
    rows: list[dict[str, Any]] = []

    def add(subject, kind, label, year, group, role, file):
        rows.append({"subject": subject, "kind": kind, "label": label, "year": year if year else "",
                     "group": group, "role": role, "file": norm_file(file)})

    maestros = {m["wikidata"]: m for m in catalogue.get("maestros", []) if m.get("wikidata")}
    films: dict[str, tuple[str, dict[str, Any]]] = {}
    for slug, reg in registers.items():
        for f in reg.get("films", []):
            if f.get("wikidata"):
                films.setdefault(f["wikidata"], (slug, f))
    qs = list(maestros)
    for i in range(0, len(qs), chunk):
        v = " ".join("wd:" + q for q in qs[i:i + chunk])
        for b in sparql(f"SELECT ?i ?img WHERE {{ VALUES ?i {{{v}}} ?i wdt:P18 ?img }}", user_agent):
            m = maestros[_q(b["i"]["value"])]
            add(m["wikidata"], "maestro", m["name"], m.get("born"), "maestros", "portrait", b["img"]["value"])
        time.sleep(pause)
    log(f"maestros: {sum(1 for r in rows if r['kind'] == 'maestro')} files for {len(maestros)}")
    people: dict[str, dict[str, Any]] = {}
    qs = list(films)
    for i in range(0, len(qs), chunk):
        v = " ".join("wd:" + q for q in qs[i:i + chunk])
        q = (f"SELECT ?i ?p ?img WHERE {{ VALUES ?i {{{v}}} "
             "{ ?i wdt:P18 ?img BIND(\"image\" AS ?p) } UNION { ?i wdt:P3383 ?img BIND(\"poster\" AS ?p) } }")
        for b in sparql(q, user_agent):
            slug, f = films[_q(b["i"]["value"])]
            dec = f"{f['year'] // 10 * 10}s" if isinstance(f.get("year"), int) else "undated"
            add(f["wikidata"], "film", f.get("title") or "", f.get("year"), f"{slug} {dec}",
                "poster" if b["p"]["value"] == "poster" else "still", b["img"]["value"])
        # one property list in VALUES (a UNION of BINDs times out on the endpoint)
        crew = (f"SELECT ?i ?pr ?who ?img ?l WHERE {{ VALUES ?i {{{v}}} VALUES ?pr {{ wdt:P86 wdt:P676 }} "
                "?i ?pr ?who . ?who wdt:P18 ?img . OPTIONAL { ?who rdfs:label ?l FILTER(lang(?l) = \"en\") } }")
        for b in sparql(crew, user_agent):
            w = _q(b["who"]["value"])
            p = people.setdefault(w, {"label": b.get("l", {}).get("value", w), "roles": set(), "files": set()})
            p["roles"].add("composer" if b["pr"]["value"].endswith("P86") else "lyricist")
            p["files"].add(b["img"]["value"])
        if (i // chunk) % 20 == 0:
            log(f"films {i + chunk}/{len(qs)}: {len(rows)} files so far, {len(people)} crew with images")
        time.sleep(pause)
    # singers: Wikidata's playback singers whose English label or alias is exactly a register singer's name
    sung = {_norm_name(n) for reg in registers.values() for f in reg.get("films", []) for n in (f.get("sing") or [])}
    q = (f"SELECT ?who ?name ?img WHERE {{ ?who wdt:P106 wd:{PLAYBACK_SINGER}; wdt:P18 ?img . "
         "{ ?who rdfs:label ?name } UNION { ?who skos:altLabel ?name } FILTER(lang(?name) = \"en\") }")
    by_name: dict[str, set[str]] = {}
    files: dict[str, set[str]] = {}
    labels: dict[str, str] = {}
    for b in sparql(q, user_agent):
        w = _q(b["who"]["value"])
        by_name.setdefault(_norm_name(b["name"]["value"]), set()).add(w)
        files.setdefault(w, set()).add(b["img"]["value"])
        labels.setdefault(w, b["name"]["value"])
    for n, ws in by_name.items():
        if n in sung and len(ws) == 1:
            w = next(iter(ws))
            p = people.setdefault(w, {"label": labels[w], "roles": set(), "files": set()})
            p["roles"].add("singer")
            p["files"] |= files[w]
    for w, p in people.items():
        if w in maestros:
            continue
        for f in sorted(p["files"]):
            add(w, "person", p["label"], "", "people", "+".join(sorted(p["roles"])), f)
    log(f"people: {len(people)} with images; total {len(rows)} subject files")
    return rows


def _norm_name(n: str) -> str:
    return re.sub(r"[^a-z]", "", n.lower())


# ---- the ledger ----------------------------------------------------------------------------------

def read_ledger(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        lines = [ln for ln in f if not ln.startswith("#")]
    return list(csv.DictReader(lines, delimiter="\t"))


def write_ledger(path: Path, rows: list[dict[str, Any]]) -> None:
    rows = sorted(rows, key=lambda r: (r["kind"], r["group"], str(r["label"]).lower(), r["subject"], r["file"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write("# Atlas images (maestro-images): one row per subject and Wikimedia Commons file. status: accepted (public\n"
                "# domain or a free licence), rejected (reason says why), review (a licence the rules do not know), unchecked.\n"
                "# credit_line is shown beside the image on the site and on the credits page.\n")
        w = csv.DictWriter(f, COLUMNS, delimiter="\t", extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: str(r.get(k, "") if r.get(k) is not None else "").replace("\t", " ").replace("\n", " ")
                        for k in COLUMNS})


def category_files(page: str) -> tuple[list[str], list[str]]:
    """(files, subcategories) listed on a Commons category page (its own media and subcategory sections)."""
    def section(i):
        m = re.search(rf'<div id="{i}"(.*?)(?=<div id="mw-(?:pages|category-media|subcategories)"|<div class="printfooter"|$)',
                      page, re.DOTALL)
        return m.group(1) if m else ""
    files = [norm_file(urllib.parse.unquote(x)) for x in re.findall(r'href="/wiki/File:([^"#?]+)"', section("mw-category-media"))]
    cats = [urllib.parse.unquote(x) for x in re.findall(r'href="/wiki/Category:([^"#?]+)"', section("mw-subcategories"))]
    return list(dict.fromkeys(files)), list(dict.fromkeys(cats))


def film_extras(registers: dict[str, dict[str, Any]], media_rows: list[dict[str, str]], ledger: list[dict[str, Any]],
                fetcher, user_agent: str, chunk: int = 300, limit: int | None = None,
                log=print) -> list[dict[str, Any]]:
    """More free pictures for register films, beyond what Wikidata names: a frame of each film that plays from
    Commons (role frame), and posters (by file name; lobby cards as stills) found in the film's Commons
    category (Wikidata P373) and its poster subcategories. Films that already have a poster in the ledger
    are not searched. Every file still goes through `check` before the site shows it."""
    films: dict[str, tuple[str, dict[str, Any]]] = {}
    for slug, reg in registers.items():
        for f in reg.get("films", []):
            if f.get("wikidata"):
                films.setdefault(f["wikidata"], (slug, f))
    rows: list[dict[str, Any]] = []

    def add(qid, role, file):
        slug, f = films[qid]
        dec = f"{f['year'] // 10 * 10}s" if isinstance(f.get("year"), int) else "undated"
        rows.append({"subject": qid, "kind": "film", "label": f.get("title") or "", "year": f.get("year") or "",
                     "group": f"{slug} {dec}", "role": role, "file": norm_file(file)})

    for r in media_rows:
        if r.get("kind") == "commons_video" and r.get("status") == "playable" and r.get("subject") in films:
            add(r["subject"], "frame", r["id"])
    log(f"frames: {len(rows)} films that play from Commons")
    has_poster = {r["subject"] for r in ledger if r.get("role") == "poster" and r.get("status") != "rejected"}
    qs = [q for q in films if q not in has_poster]
    cats: dict[str, str] = {}
    for i in range(0, len(qs), chunk):
        v = " ".join("wd:" + q for q in qs[i:i + chunk])
        for b in sparql(f"SELECT ?i ?c WHERE {{ VALUES ?i {{{v}}} ?i wdt:P373 ?c }}", user_agent):
            cats.setdefault(_q(b["i"]["value"]), b["c"]["value"])
    log(f"categories: {len(cats)} films without a poster have a Commons category")
    url = "https://commons.wikimedia.org/wiki/Category:"
    for n, (qid, cat) in enumerate(sorted(cats.items())[:limit], 1):
        def read(name):
            page = fetcher.fetch(url + urllib.parse.quote(name.replace(" ", "_")))
            return category_files(page.text) if page.status == 200 else ([], [])
        files, subs = read(cat)
        for sub in subs:
            if POSTER_NAME.search(sub) or LOBBY_NAME.search(sub):
                more, _ = read(sub)
                files += [f for f in more if f not in files]
        posters = 0
        for f in files:
            if f.rsplit(".", 1)[-1].lower() not in IMAGE_EXTS:
                continue
            if POSTER_NAME.search(f) and posters < 2:
                add(qid, "poster", f)
                posters += 1
            elif LOBBY_NAME.search(f):
                add(qid, "still", f)
        if n % 200 == 0:
            log(f"categories {n}/{min(len(cats), limit or len(cats))}: {len(rows)} files so far")
    return rows


def lexicon_images(atlas_dir: Path, user_agent: str) -> list[dict[str, Any]]:
    """The Commons image (P18) Wikidata names for each place, genre and wave of the atlas lexicons."""
    from maestro import atlas as A

    at = A.load(atlas_dir)
    subj: dict[str, tuple[str, str]] = {}
    for kind, rows in (("place", at.places.rows), ("genre", at.genres.rows), ("wave", at.waves)):
        for r in rows.values():
            if r.get("wikidata"):
                subj.setdefault(r["wikidata"], (kind, r.get("name") or ""))
    rows_out: list[dict[str, Any]] = []
    v = " ".join("wd:" + q for q in subj)
    seen: set[str] = set()
    for b in sparql(f"SELECT ?i ?img WHERE {{ VALUES ?i {{{v}}} ?i wdt:P18 ?img }}", user_agent):
        q = _q(b["i"]["value"])
        f = norm_file(b["img"]["value"])
        if q in seen or NOT_ART.search(f):  # one picture per subject; maps and satellite views are not art
            continue
        seen.add(q)
        kind, name = subj[q]
        rows_out.append({"subject": q, "kind": kind, "label": name, "year": "", "group": f"lexicon {kind}s",
                         "role": "image", "file": f})
    return rows_out


def merge(ledger: list[dict[str, Any]], found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add newly found subject files; keep every checked row (the ledger only grows)."""
    have = {(r["subject"], r["file"]): r for r in ledger}
    for r in found:
        k = (r["subject"], r["file"])
        if k in have:
            have[k].update({x: r[x] for x in ("label", "year", "group", "role")})
        else:
            have[k] = {**r, "status": "unchecked"}
    return list(have.values())


PRIORITY = {"maestro": 0, "person": 1}


def check(rows: list[dict[str, Any]], fetcher, limit: int | None = None, save=None, every: int = 200,
          log=print) -> int:
    """Read each unchecked file's page once (files shared by several subjects are read once)."""
    by_file: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_file.setdefault(r["file"], []).append(r)
    todo = [f for f, rs in by_file.items() if any(r.get("status") in ("", "unchecked", None) for r in rs)]
    todo.sort(key=lambda f: min((PRIORITY.get(r["kind"], 2), 0 if "hindi" in r["group"] else 1) for r in by_file[f]))
    done = 0
    for f in todo[:limit]:
        page = fetcher.fetch(file_page(f))
        if page.status == 404:
            info = {"missing": True}
        elif page.status != 200:
            log(f"{f}: HTTP {page.status}, left unchecked")
            continue
        else:
            info = parse_file_page(page.text)
        _apply(by_file[f], info, time.strftime("%Y-%m-%d"))
        done += 1
        if save and done % every == 0:
            save()
            log(f"checked {done}/{min(len(todo), limit or len(todo))}")
    if save:
        save()
    return done


def _apply(rows: list[dict[str, Any]], info: dict[str, Any], stamp: str) -> None:
    status, reason, lic = verdict(info)
    for r in rows:
        r.update({"status": status, "reason": reason, "licence": lic,
                  "licence_url": (info.get("links") or [""])[0], "author": info.get("author", ""),
                  "attribution": info.get("attribution", ""),
                  "credit_line": credit_line(info, lic) if status == "accepted" else "",
                  "width": info.get("width") or "", "height": info.get("height") or "",
                  "mime": info.get("mime", ""), "checked": stamp})


def reparse(rows: list[dict[str, Any]], raw_dir: Path) -> int:
    """Read the cached file pages again (after a parser fix) without fetching: a page is found by its
    canonical File: link, the newest copy wins. Returns how many rows changed."""
    pages: dict[str, Path] = {}
    for path in sorted(raw_dir.glob("*"), key=lambda p: p.stat().st_mtime):
        head = path.read_text("utf-8", errors="replace")[:100000]
        m = re.search(r'<link rel="canonical" href="https://commons\.wikimedia\.org/wiki/File:([^"]+)"', head)
        if m:
            pages[urllib.parse.unquote(html.unescape(m.group(1))).replace(" ", "_")] = path
    by_file: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        if r.get("status") not in ("", "unchecked", None) and r.get("reason") != "file not on Commons":  # a 404
            by_file.setdefault(r["file"], []).append(r)
    changed = 0
    for f, rs in by_file.items():
        path = pages.get(f)
        if not path:
            continue
        before = [dict(r) for r in rs]
        _apply(rs, parse_file_page(path.read_text("utf-8", errors="replace")), rs[0].get("checked", ""))
        changed += sum(a != b for a, b in zip(before, rs))
    return changed


def report(rows: list[dict[str, Any]], out: Path, sample: int = 24, seed: int = 5) -> dict[str, Any]:
    """summary.json (per group: subjects, files, accepted, rejected, review, unchecked), rejected.csv,
    credits.json (every accepted file with its credit line) and contact.json (a fixed sample per group)."""
    out.mkdir(parents=True, exist_ok=True)
    groups: dict[str, dict[str, Any]] = {}
    for r in rows:
        g = groups.setdefault(r["group"], {"subjects": set(), "with_accepted": set(), "files": 0,
                                           "accepted": 0, "rejected": 0, "review": 0, "unchecked": 0})
        g["subjects"].add(r["subject"])
        g["files"] += 1
        st = r.get("status") or "unchecked"
        g[st] = g.get(st, 0) + 1
        if st == "accepted":
            g["with_accepted"].add(r["subject"])
    summary = {k: {**{x: v for x, v in g.items() if not isinstance(v, set)}, "subjects": len(g["subjects"]),
                   "with_accepted": len(g["with_accepted"])} for k, g in sorted(groups.items())}
    (out / "summary.json").write_text(json.dumps(summary, indent=1), "utf-8")
    with (out / "rejected.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["group", "subject", "label", "file", "status", "reason", "licence"])
        for r in rows:
            if r.get("status") in ("rejected", "review"):
                w.writerow([r["group"], r["subject"], r["label"], r["file"], r["status"], r["reason"], r["licence"]])
    seen = set()
    credits = []
    for r in rows:
        if r.get("status") == "accepted" and r["file"] not in seen:
            seen.add(r["file"])
            credits.append({"file": r["file"], "page": file_page(r["file"]), "credit": r["credit_line"],
                            "licence": r["licence"], "licence_url": r["licence_url"]})
    (out / "credits.json").write_text(json.dumps(credits, ensure_ascii=False, indent=0), "utf-8")
    rng = random.Random(seed)
    contact = {}
    for k in sorted(groups):
        pool = [r for r in rows if r["group"] == k and r.get("status") in ("accepted", "review", "rejected")]
        rng.shuffle(pool)
        acc = [r for r in pool if r["status"] == "accepted"][:sample]
        other = [r for r in pool if r["status"] != "accepted"][: max(4, sample // 4)]
        contact[k] = [{x: r.get(x, "") for x in ("subject", "label", "year", "role", "file", "status", "reason",
                                                   "licence", "credit_line")} | {"thumb": thumb_url(r["file"], 120)}
                      for r in acc + other]
    (out / "contact.json").write_text(json.dumps(contact, ensure_ascii=False, indent=0), "utf-8")
    return summary


GROUP_ORDER = ("maestros", "people")


def site(rows: list[dict[str, Any]], web: Path) -> dict[str, int]:
    """Write `web/canon/images.json` (one accepted portrait per catalogue maestro, by Wikidata id) and
    `web/credits.html` (every accepted image, grouped, with its credit line and licence)."""
    acc = [r for r in rows if r.get("status") == "accepted"]
    portraits: dict[str, dict[str, str]] = {}
    for r in acc:
        if r["kind"] == "maestro" and r["subject"] not in portraits:
            portraits[r["subject"]] = {"thumb": thumb_url(r["file"], 250), "page": file_page(r["file"]),
                                       "credit": r.get("credit_line", "")}
    (web / "canon").mkdir(parents=True, exist_ok=True)
    (web / "canon" / "images.json").write_text(
        json.dumps({"format": "maestro-images/1", "maestros": portraits}, ensure_ascii=False, separators=(",", ":")),
        "utf-8")
    groups: dict[str, list[dict[str, Any]]] = {}
    seen: set[tuple[str, str]] = set()
    for r in acc:
        if (r["group"], r["file"]) in seen:
            continue
        seen.add((r["group"], r["file"]))
        groups.setdefault(r["group"], []).append(r)
    order = sorted(groups, key=lambda g: (GROUP_ORDER.index(g) if g in GROUP_ORDER else len(GROUP_ORDER), g))
    e = html.escape
    names = {"maestros": "Maestros", "people": "Composers, lyricists and singers"}
    parts: list[str] = []
    toc: list[str] = []
    for g in order:
        items = sorted(groups[g], key=lambda r: (str(r.get("year") or ""), r.get("label") or ""))
        lis = "".join(
            f'<li><img src="{e(thumb_url(r["file"], 120))}" alt="" loading="lazy" width="72" height="72">'
            f'<div><b>{e(r.get("label") or r["subject"])}</b>{" (" + e(str(r["year"])) + ")" if r.get("year") else ""}'
            f'{" · " + e(r["role"]) if r.get("role") else ""}<br><a href="{e(file_page(r["file"]))}">{e(r["file"])}</a>'
            f'<br><span>{e(r.get("credit_line") or "")}</span>'
            + (f' · <a href="{e(r["licence_url"])}">licence</a>' if str(r.get("licence_url", "")).startswith("http") else "")
            + "</div></li>" for r in items)
        title = names.get(g, g.replace("hindi-films", "Hindi films,").replace("hollywood-films", "American films,"))
        gid = re.sub(r"[^a-z0-9]+", "-", g.lower()).strip("-")
        toc.append(f'<a href="#{gid}">{e(title.rstrip(","))}</a>')
        parts.append(f'<section id="{gid}"><h2>{e(title)} <small>{len(items)}</small></h2><ul>{lis}</ul></section>')
    n = len({r["file"] for r in acc})
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Image credits</title>
<style>
:root {{ --bg:#fbfaf7; --ink:#1d1b24; --muted:#6b6778; --line:#e4e0d8; --link:#5b3fb8; color-scheme: light dark; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#14131a; --ink:#ecebf2; --muted:#a49fbf; --line:#2c2a36; --link:#b9a6ff; }} }}
body {{ margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 system-ui,sans-serif; }}
main {{ max-width:980px; margin:0 auto; padding:24px 16px 64px; }}
a {{ color:var(--link); overflow-wrap:anywhere; }} h1 {{ margin:0 0 6px; }} p {{ color:var(--muted); }}
h2 {{ margin:28px 0 8px; font-size:18px; }} h2 small {{ color:var(--muted); font-weight:400; }}
ul {{ list-style:none; margin:0; padding:0; display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:8px 18px; }}
li {{ display:flex; gap:10px; font-size:13px; border-top:1px solid var(--line); padding-top:8px; min-width:0; }}
li div {{ min-width:0; }} li span {{ color:var(--muted); }}
img {{ width:72px; height:72px; object-fit:contain; border-radius:6px; flex:none; background:var(--line); }}
nav {{ display:flex; flex-wrap:wrap; gap:4px 14px; font-size:13px; }}
</style></head><body><main><h1>Image credits</h1>
<p>{n:,} images, all from Wikimedia Commons, each public domain or under a free licence. Each line gives the
author and licence as the file's Commons page states them; follow the link for the full terms. Images are
shown from Commons' own servers; none is copied here. <a href="./">Back to the explorer</a></p>
<nav aria-label="Groups">{"".join(toc)}</nav>
{"".join(parts)}</main></body></html>"""
    (web / "credits.html").write_text(page, "utf-8")
    return {"portraits": len(portraits), "credited": n}


def main(argv: list[str] | None = None) -> int:
    from maestro.config import data_dir
    from maestro.crawl.fetcher import USER_AGENT, Fetcher

    ap = argparse.ArgumentParser(prog="maestro-images", description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["collect", "posters", "lexicon", "check", "reparse", "report", "site"])
    ap.add_argument("--media", type=Path, default=Path("maestros/atlas/media.tsv"),
                    help="posters: the film media ledger (films that play from Commons get a frame)")
    ap.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    ap.add_argument("--catalogue", type=Path, default=Path("src/maestro/explorer/catalogue.json"))
    ap.add_argument("--register", action="append", default=[], metavar="SLUG=FILE",
                    help="collect: a register snapshot (hindi-films=web/canon/films/hindi-films.json)")
    ap.add_argument("--limit", type=int, help="check: at most this many file pages")
    ap.add_argument("--rps", type=float, default=1.0, help="check: file pages a second (default 1)")
    ap.add_argument("--out", type=Path, help="report: output folder; site: the site folder (default web)")
    a = ap.parse_args(argv)
    ledger = read_ledger(a.ledger)
    if a.command == "collect":
        cat = json.loads(a.catalogue.read_text(encoding="utf-8"))
        regs = {}
        for pair in a.register:
            k, _, v = pair.partition("=")
            regs[k] = json.loads(Path(v).read_text(encoding="utf-8"))
        found = collect(cat, regs, USER_AGENT, log=lambda m: print(m, file=sys.stderr))
        rows = merge(ledger, found)
        write_ledger(a.ledger, rows)
        print(json.dumps({"subject_files": len(rows), "files": len({r["file"] for r in rows})}))
        return 0
    if a.command == "lexicon":
        from maestro import atlas as A

        found = lexicon_images(A.DEFAULT_DIR, USER_AGENT)
        rows = merge(ledger, found)
        write_ledger(a.ledger, rows)
        print(json.dumps({"found": len(found), "subject_files": len(rows)}))
        return 0
    if a.command == "posters":
        from maestro.media import read_rows

        regs = {}
        for pair in a.register:
            k, _, v = pair.partition("=")
            regs[k] = json.loads(Path(v).read_text(encoding="utf-8"))
        f = Fetcher(data_dir() / "atlas" / "raw", a.rps)
        found = film_extras(regs, read_rows(a.media) if a.media.exists() else [], ledger, f, USER_AGENT,
                            limit=a.limit, log=lambda m: print(m, file=sys.stderr))
        rows = merge(ledger, found)
        write_ledger(a.ledger, rows)
        by: dict[str, int] = {}
        for r in found:
            by[r["role"]] = by.get(r["role"], 0) + 1
        print(json.dumps({"found": by, "subject_files": len(rows)}))
        return 0
    if a.command == "check":
        f = Fetcher(data_dir() / "atlas" / "raw", a.rps)
        n = check(ledger, f, a.limit, save=lambda: write_ledger(a.ledger, ledger),
                  log=lambda m: print(m, file=sys.stderr))
        print(json.dumps({"checked": n}))
        return 0
    if a.command == "reparse":
        n = reparse(ledger, data_dir() / "atlas" / "raw")
        write_ledger(a.ledger, ledger)
        print(json.dumps({"changed": n}))
        return 0
    if a.command == "site":
        print(json.dumps(site(ledger, a.out or Path("web"))))
        return 0
    if not a.out:
        ap.error("report needs --out DIR")
    print(json.dumps(report(ledger, a.out), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
