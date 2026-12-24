"""Cristóbal Díaz Ayala's Encyclopedic Discography of Cuban Music (FIU Libraries), for recording years.

The discography is a set of PDFs, one per letter section (SECCION01C, SECCION06S...), that the
site keeps from cloud machines: the user saves them (`maestro-import --extractor diaz_ayala --url
<the PDF's address> <file>.pdf`, `--opt artist="CELIA CRUZ"`; for a group's entry add the singer's initials,
`--opt artist="SONORA MATANCERA" --opt singer=CC`). The PDF's text is read with
`pdftotext -layout` (poppler; Git for Windows ships it). An artist's entry opens on their name in
capitals, centred, and runs to the next such heading. In it:

- 78 rpm sides, one a line: `[matrix] date label catalogue place Title / genre composer orchestra`
  ("9155 ca. 1963 S 8109 NY Espinita / b ...", "1947 Lima 503 CU Ocanasordi / gu"); the date is a
  year, "05/59" or "1952-53"; a line without one shares the date of the side above it.
- LPs and CDs: a header ("Lp Tico 1143 “Son con guaguancó” 1966. ...", "Grabado en Madrid, 1971")
  and then the tracks, "Title / genre composer orchestra". The header's recording year is the year
  after "Grabado" (recorded), else its earliest year. A compilation ("Editado en", "Contiene
  grabaciones", "recopilación", "anteriormente") gives no year unless it says when it was recorded.

The source runs in `unit_mode: enrich`: it creates no units and no credits. A track is matched by
whole title to the canon's units of that title (the discogs enrich index); each gets `year`, the
earliest the discography gives for that title (the unit is the song; recordings are versions). A
unit that is the only one of its title also gets `recorded_at` (the place code or the header's
city) and, for a side dated "05/59", `date` ("1959-05"). Unmatched tracks are left out.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

SOURCE = "diaz_ayala"
EXTRACTOR = "diaz_ayala"

PLACES = {"CU": "Cuba", "NY": "New York", "Me": "Mexico", "Ve": "Venezuela", "PR": "Puerto Rico",
          "Mx": "Mexico", "Co": None,  # Colombia or the Columbia label: no place "Pa": "Panama", "Es": "Spain", "Ar": "Argentina", "Pe": "Peru",
          "Mi": "Miami", "FU": "United States"}
CITIES = ("Nueva York", "New York", "La Habana", "Habana", "México", "Madrid", "Miami", "Caracas",
          "San Juan", "Puerto Rico", "Philadelphia", "Santo Domingo", "Los Ángeles", "Los Angeles")
CITY_EN = {"Nueva York": "New York", "Habana": "Havana", "La Habana": "Havana", "México": "Mexico City",
           "Los Ángeles": "Los Angeles"}
DATE = re.compile(r"^(?:[A-Za-z]{0,4}[ -]?(?:\d+-)*\d{2,6}[A-Z]?\s+)?(?:ca\.?\s*)?"
                  r"(?P<d>\d{1,2}/\d{1,2}/\d{2,4}|\d\d/\d\d|1[89]\d\d(?:-\d\d)?|19\d_\.?|[3-6]\d-[3-6]\d)(?=\s)")
PLACE_TITLE = re.compile(r"(?:^|\s)(?:" + "|".join(PLACES) + r")(?:\s+(?:" + "|".join(PLACES) + r"))?\s+(?P<t>\S.*)$")
HEADER = re.compile(r"^(?:Lp|LP|CD|Cd|EP|Ep)\s*\S")
COMPILATION = re.compile(r"\bEditado en|\bEd\. en|Contiene|recopilaci|anteriormente|\(varios\)", re.I)
RECORDED = re.compile(r"Grabad[oa]s?\b[^.]*?\b((?:19|20)\d\d)")
YEAR = re.compile(r"\b((?:19|20)\d\d)\b")
CAPS = re.compile(r"^\s{10,}(?P<h>[A-ZÁÉÍÓÚÑÜ“\"][A-ZÁÉÍÓÚÑÜ“”\"'.\-]+(?: [A-ZÁÉÍÓÚÑÜ“”\"'.\-]+)+)(?:\s*\([a-z]{2}\))?\s*$")


def text_of(body: bytes) -> str:
    """The saved file's text: a PDF through `pdftotext -layout`, anything else as UTF-8."""
    if not body.startswith(b"%PDF"):
        return body.decode("utf-8", errors="replace")
    exe = shutil.which("pdftotext")
    if not exe:
        raise RuntimeError("diaz_ayala: pdftotext (poppler) is needed to read the saved PDF")
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "in.pdf", Path(tmp) / "out.txt"
        src.write_bytes(body)
        subprocess.run([exe, "-enc", "UTF-8", "-layout", str(src), str(out)], check=True, capture_output=True)
        return out.read_text(encoding="utf-8", errors="replace")


def _fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").upper()


def section(text: str, artist: str) -> list[str]:
    """The lines of `artist`'s entry: from their centred capital heading to the next heading."""
    lines = text.splitlines()
    want = " ".join(_fold(artist).split())
    start = next((i for i, l in enumerate(lines) if (m := CAPS.match(l)) and " ".join(_fold(m.group("h")).split()) == want), None)
    if start is None:
        return []
    end = next((i for i in range(start + 1, len(lines)) if CAPS.match(lines[i])
                and " ".join(_fold(CAPS.match(lines[i]).group("h")).split()) != want), len(lines))
    return lines[start + 1:end]


def _title(part: str) -> str | None:
    part = re.sub(r"^(?:" + "|".join(PLACES) + r")\s+", "", part.strip())
    t = re.split(r"\s+/|/\s*[a-zA-Z]{1,10}(?:-[a-zA-Z]{1,10})*\b|\s{2,}", part, maxsplit=1)[0]
    t = t.strip(" *·.,;").replace("*", "").strip()
    return t if len(re.sub(r"[^A-Za-zÁÉÍÓÚÑÜáéíóúñü]", "", t)) >= 2 else None


def _year_of(d: str) -> tuple[int | None, str | None]:
    if "_" in d:
        return None, None
    if re.fullmatch(r"\d\d-\d\d", d):  # "ca.47-49": the earliest year
        return 1900 + int(d[:2]), None
    if re.fullmatch(r"\d\d/\d\d", d):
        mm, yy = d.split("/")
        return 1900 + int(yy), f"19{yy}-{mm}" if 1 <= int(mm) <= 12 else None
    if "/" in d:
        a, b, y = (int(x) for x in d.split("/"))
        y = y if y > 99 else 1900 + y
        # Day and month order differs between entries ("12/15/50", "21/10/1925"): only a date that
        # can be read one way is kept.
        md = (a, b) if b > 12 >= a else (b, a) if a > 12 >= b else None
        return y, f"{y}-{md[0]:02d}-{md[1]:02d}" if md and md[1] <= 31 else None
    return int(d[:4]), None


def _header(par: str) -> tuple[int | None, str | None]:
    rec = RECORDED.search(par)
    years = [int(y) for y in YEAR.findall(par)]
    if rec:
        year = int(rec.group(1))
    elif COMPILATION.search(par) or not years:
        return None, None
    else:
        year = min(years)
    city = next((c for c in CITIES if c in par), None)
    return year, CITY_EN.get(city, city) if city else None


def parse(lines: list[str], singers: list[str] | None = None) -> list[dict]:
    """Tracks in the entry: {title, year, place, date}. With `singers` (a group's entry, whose last
    column gives each side's singers by initials: "CC" for Celia Cruz in the Sonora Matancera's),
    only lines that end on one of those initials are kept."""
    sung = re.compile(r"(?:^|[\s,])(?:" + "|".join(map(re.escape, singers)) + r")(?:,\s*[A-Za-z]*)*\s*$") if singers else None
    out, year, place, date, i = [], None, None, None, 0
    while i < len(lines):
        raw = lines[i]
        line = raw.strip()
        i += 1
        if not line or line.isdigit() or line.startswith("Ver:"):
            continue
        if HEADER.match(line) and len(raw) - len(raw.lstrip()) <= 3:  # an indented "LP ..." is a reissue note
            par = [line]
            while i < len(lines) and lines[i].strip() and not re.search(r"\s/\s*[a-z]", lines[i]):
                par.append(lines[i].strip())
                i += 1
            year, place = _header(" ".join(par))
            date = None
            continue
        if HEADER.match(line) or re.match(r"^(?:CD|LP|Lp)[A-Z][a-z]", line):
            continue  # a reissue of the side above
        m = DATE.match(line)
        if m:
            year, date = _year_of(m.group("d"))
            pm = PLACE_TITLE.search(line[m.end():])
            code = re.search(r"\s(" + "|".join(PLACES) + r")\s", line[m.end() - 1:])
            place = PLACES.get(code.group(1)) if code else None
            title = _title(pm.group("t")) if pm else None
        else:
            pm = PLACE_TITLE.search(line) if re.match(r"^[A-Z][a-z]{0,8}\s", line) and "/" in line else None
            title = _title(pm.group("t") if pm else line) if ("/" in line or re.search(r"\S\s{2,}\S", line)) else None
        if title and year and (sung is None or sung.search(line)):
            out.append({"title": title, "year": year, "place": place, "date": date})
    return out


def extract(ctx) -> None:
    from maestro.extractors.discogs import ENRICH_MATCH, _unit_index
    from maestro.resolve import _title_keys

    artist = ctx.options.get("artist") or ctx.store.pack.data["identity"]["name"]
    singers = [s.strip() for s in ctx.options.get("singer", "").split(",") if s.strip()] or None
    tracks = parse(section(text_of(ctx.page.body), artist), singers)
    if not tracks:
        return
    index, _, norm = _unit_index(ctx.store)
    first: dict[int, dict] = {}
    alone: set[int] = set()
    for t in tracks:
        cands = index.matches(_title_keys(norm, t["title"]), ENRICH_MATCH)
        for uid in cands:
            if len(cands) == 1:
                alone.add(uid)
            if uid not in first or t["year"] < first[uid]["year"]:
                first[uid] = t

    def claim(eid, field, value):
        ctx.store.upsert_claim(eid, field, value=value, source_id=SOURCE, extractor=EXTRACTOR,
                               extractor_version="1", raw_page_id=ctx.raw_page_id)

    for uid, t in first.items():
        # Another section of the discography (the maestro's own entry, a group's) may have dated the
        # song already: its earliest year stands, a later one is superseded.
        old = ctx.store.conn.execute(
            "SELECT id, value FROM claim WHERE entity_id = %s AND field = 'year' AND source_id = %s AND status = 'active'",
            (uid, SOURCE)).fetchall()
        best = min([t["year"]] + [r["value"] for r in old if isinstance(r["value"], int)])
        for r in old:
            if r["value"] != best:
                ctx.store.conn.execute("UPDATE claim SET status = 'superseded' WHERE id = %s", (r["id"],))
        if best < t["year"]:
            continue
        claim(uid, "year", t["year"])
        if uid in alone:
            if t["place"]:
                claim(uid, "recorded_at", t["place"])
            if t["date"]:
                claim(uid, "date", t["date"])
