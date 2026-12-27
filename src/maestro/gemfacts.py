"""The facts a gem shows: which tags are one song, its title, year, film and credits, and its recording.

A gem can be tagged in several canons (its singer's, its composer's, its lyricist's) and in a film register, each with
its own spelling, and some with less than the whole story. `settle` joins the tags of one song, gives every tag of it
the same facts, and applies the audit's ledger last, so a rebuild keeps every correction. Tags are never changed.

`gem_fixes.tsv` (canon, unit, field, value, source): one correction of one tagged song, with where it comes from.
  song      tags with the same value are one song, and join nothing else (his and her versions, a duet and a solo)
  title     the name to show
  year      the year of the song's film or first release ("-" when not known)
  film      the film or album ("-" for none: a compilation, or a studio's address)
  singers, composer, lyricist      names, `;` between them ("-" for none)
  raga      as names; "-" when none is sure
  place     places of the atlas (`places.tsv` ids), where a tag has the wrong one
  archive, youtube                 "-" takes a recording or video of another song away; a YouTube id puts there a video
            that another tag holds, or one the gem recordings search found (`gem_videos`: checked in the YouTube ledger);
            an Internet Archive "identifier/file" puts there that recording
  take      what the video plays, when it is the song but not the recording of the year shown ("live, 1996")
`gem_names.tsv` (spelling, name): one name for each person, and credit lines that are not names."""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote
from typing import Any

from .resolve import fold, skeleton

FIELDS = ("song", "title", "year", "film", "singers", "composer", "lyricist", "raga", "place", "archive", "youtube", "take")
_LISTS = {"singers": "by", "composer": "cm", "lyricist": "ly", "raga": "r", "place": "p"}
# words that set two versions of a song in one film apart
_VERSION = re.compile(r"\b(?:part|pt|version|unplugged|remix|live|reprise|sad|happy|male|female|duet|solo|slow|fast)\b[ .-]*\w{0,3}", re.I)


def _read(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader((ln for ln in fh if not ln.startswith("#")), delimiter="\t", quoting=csv.QUOTE_NONE))


def read_fixes(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    """{(canon, unit): {field: value}}. A field nobody knows, or two answers to one question, is an error."""
    out: dict[tuple[str, str], dict[str, str]] = {}
    for r in _read(path):
        canon, unit, field, value = ((r.get(k) or "").strip() for k in ("canon", "unit", "field", "value"))
        if field not in FIELDS or not value or not (r.get("source") or "").strip():
            raise ValueError(f"{path}: {canon} {unit} {field!r} needs a known field, a value and a source")
        row = out.setdefault((canon, unit), {})
        if field in row:
            raise ValueError(f"{path}: {canon} {unit} has two rows for {field}")
        row[field] = value
    return out


def read_names(path: Path) -> dict[str, list[str]]:
    """{credit line: the people it names} (several joined by `;`, none when it is "-")."""
    return {r["spelling"].strip(): _names(r["name"]) for r in _read(path)}


def _names(value: str) -> list[str]:
    return [] if value.strip() == "-" else [n.strip() for n in value.split(";") if n.strip()]


def tidy_title(title: str) -> str:
    """A title without the marks its source keeps for itself: HFGK's position ("1 Ruk Jana"), repeats ("---2", "-4"),
    drawn-out vowels ("ऽऽऽ", "Sss") and hums before the first word, and the dots of a cut line. The later HFGK volumes
    write a short opening a in lower case ("anevala Pal"): a word of such a title starts with a capital again."""
    t = re.sub(r"^\s*\d+\s+(?=\D)", "", title or "")
    t = re.sub(r"\(\s*aa?lapa?\s*\)", " ", t, flags=re.I)
    t = re.sub(r"\s*(?:-{2,}\s*\d*|(?<!part)(?<!pt)-\d+\b)", "", t, flags=re.I)
    t = re.sub(r"\bH?\w{0,2}\s?ऽ+", " ", t)
    t = re.sub(r"\b(\w{1,5}?)\s?[Ss]{2,3}\b(?<![aeiou]ss)", lambda m: m.group(1) if len(m.group(1)) > 1 else m.group(0), t)
    t = re.sub(r"^(?:\W*\b(?:hoon|hun|o|a|ass|oss|sss?)\b[\s,]*(?:sss?\b[\s,]*)?){2,}", "", t, flags=re.I)
    t = re.sub(r"\s+([,!?])", r"\1", re.sub(r"\s+", " ", t)).strip(" ,.…")
    words = t.split(" ")
    if sum(w[:1].isupper() for w in words) * 2 > len(words):
        t = " ".join(w[:1].upper() + w[1:] if w[:1].islower() else w for w in words)
    return t or (title or "")


@lru_cache(maxsize=None)
def _key(s: str) -> str:
    return skeleton(fold(re.sub(r"\([^)]*\)", " ", s or "")))


def near(a: str, b: str) -> bool:
    """Two spellings of one name: "Nikita Gandhi" and "Nikhita Gandhi", "Chinmayi" and "Chinmayi Sripaada"."""
    x, y = _key(a), _key(b)
    return x == y or (min(len(x), len(y)) > 2 and (x.startswith(y) or y.startswith(x)))


def _same_people(a: list[str], b: list[str]) -> bool:
    return len(a) == len(b) and all(any(near(x, y) for y in b) for x in a)


def _same_song(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """One song in two canons: the same film (by its consonants) within a year, the same singers, and openings that
    agree over the shorter one. Versions the records mark apart ("Part-1", "Unplugged") stay apart."""
    if a["canon"] == b["canon"] or _key(a.get("c") or "") != _key(b.get("c") or ""):
        return False
    ya, yb = a.get("year"), b.get("year")
    if isinstance(ya, int) and isinstance(yb, int) and abs(ya - yb) > 1:
        return False
    if a.get("by") and b.get("by") and not _same_people(a["by"], b["by"]):
        return False
    ta, tb = a["title"], b["title"]
    marks = [sorted(fold(m) for m in _VERSION.findall(t)) for t in (ta, tb)]
    if marks[0] != marks[1]:
        return False
    x, y = _key(ta), _key(tb)
    if fold(ta) == fold(tb):
        return True
    n = min(len(x), len(y))
    return n >= 6 and bool(a.get("c")) and x[:n] == y[:n]


def settle(rows: list[dict[str, Any]], fixes: dict[tuple[str, str], dict[str, str]] | None = None,
           names: dict[str, list[str]] | None = None, famous: set[str] | frozenset[str] = frozenset(),
           found: dict[str, dict[str, str]] | None = None) -> list[dict[str, Any]]:
    """Join the rows of one song (`j`, the song's number) and give them one set of facts; `full` is the longest title
    they had. `famous` holds the names with a canon here, whose spelling wins. `found` ({YouTube id: {"v": watch
    link, "e": embed when it may be embedded}}) holds the videos a `youtube` fix may name that no tag holds."""
    fixes, names, found = fixes or {}, names or {}, found or {}
    fixed: list[dict[str, Any]] = []
    videos = {g["v"][-11:]: {k: g[k] for k in ("v", "e") if g.get(k)} for g in rows if "youtube" in (g.get("v") or "")}
    for g in rows:
        fix = fixes.get((str(g["canon"]), str(g["unit"])), {})
        g["title"] = tidy_title(g.get("title") or "")
        for k in ("by", "cm", "ly"):
            if g.get(k):
                g[k] = list(dict.fromkeys(m for n in g[k] for m in names.get(n, [n])))
        now: dict[str, Any] = {}
        for field, value in fix.items():
            if field in _LISTS:
                now[_LISTS[field]] = _names(value)
            elif field == "year":
                now["year"] = int(value) if value.isdigit() else None
            elif field == "film":
                now["c"] = "" if value == "-" else value
            elif field == "title":
                now["title"] = value
            elif field == "take":
                now["tk"] = value
            elif field in ("archive", "youtube", "take"):
                keep = (lambda u: "archive.org" in u) if field == "youtube" else (lambda u: "archive.org" not in u)
                for k in ("a", "ap") if field == "archive" else ("v",):
                    g.pop(k, None)
                if g.get("e") and not keep(g["e"]):
                    del g["e"]
                if field == "youtube" and value != "-":
                    if value not in videos and value not in found:
                        raise ValueError(f"{g['canon']} {g['unit']}: no tag holds the video {value}")
                    g.update({**videos.get(value, {}), **found.get(value, {})})
                elif field == "archive" and value != "-":
                    if "/" not in value.strip("/"):
                        raise ValueError(f"{g['canon']} {g['unit']}: an archive fix names identifier/file, not {value}")
                    path = quote(value.strip("/"))
                    g.update({"a": "https://archive.org/download/" + path,
                              "ap": "https://archive.org/details/" + path.split("/")[0],
                              "e": "https://archive.org/embed/" + path})
        g.update(now)
        fixed.append({**now, "song": fix.get("song")})
    # tags of one song
    groups: list[list[int]] = []
    by_song: dict[str, list[int]] = {}
    for i, g in enumerate(rows):
        song = fixed[i]["song"]
        if song:
            if song not in by_song:
                by_song[song] = []
                groups.append(by_song[song])
            by_song[song].append(i)
            continue
        home = next((grp for grp in groups if not fixed[grp[0]]["song"] and all(rows[k]["canon"] != g["canon"] for k in grp)
                     and any(_same_song(rows[k], g) for k in grp)), None)
        if home is None:
            groups.append([i])
        else:
            home.append(i)
    # one set of facts for each
    for j, grp in enumerate(groups):
        tags = [rows[i] for i in grp]

        def first(key: str) -> Any:
            return next((fixed[i][key] for i in grp if key in fixed[i]), None)

        def told(key: str) -> bool:
            return any(key in fixed[i] for i in grp)

        facts: dict[str, Any] = {}
        years = [t["year"] for t in tags if isinstance(t.get("year"), int)]
        facts["year"] = first("year") if told("year") else max(set(years), key=years.count) if years else None
        good = [t["title"] for t in tags if len(t["title"].split()) > 1 or (facts["year"] or 0) >= 1990]
        facts["title"] = first("title") or min(good or [t["title"] for t in tags], key=len)
        facts["c"] = first("c") if told("c") else next((t["c"] for t in tags if t.get("c")), "")
        singers: list[str] = []
        for n in first("by") if told("by") else [n for t in sorted(tags, key=lambda t: -len(t.get("by") or [])) for n in t.get("by") or []]:
            i = next((i for i, o in enumerate(singers) if near(o, n)), None)
            if i is None:
                singers.append(n)
            elif len(n) > len(singers[i]) and singers[i] not in famous:
                singers[i] = n
        facts["by"] = singers
        for k in ("cm", "ly"):
            facts[k] = first(k) if told(k) else next((t[k] for t in tags if any(n in famous for n in t.get(k) or [])),
                                                     next((t[k] for t in tags if t.get(k)), []))
        for k in ("r", "p"):
            if told(k):
                facts[k] = first(k)
        if told("tk"):
            facts["tk"] = first("tk")
        full = max((t["title"] for t in tags), key=len)
        for t in tags:
            t["j"], t["full"] = j, full
            t.update(facts)
            if any(x.get("more") for x in tags):
                t["more"] = True
            for k in ("c", "by", "cm", "ly", "r"):
                if not t.get(k):
                    t.pop(k, None)
    return rows
