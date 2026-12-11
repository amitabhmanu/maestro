"""English Wikipedia film articles: the songs of films a register already knows (track listings).

`film_url(article)` is a film's article. Its Soundtrack, Music or Songs section gives:

  - track listing tables ({{Track listing}}, class "tracklist") and song tables (a wikitable with a Song or
    Title column and a Singer column): each row becomes a song (source `wikipedia`, xref
    `<article>#<n>`, in order across the tables) with `title`, `part_of` the film, `credit_unlinked`
    singers, lyricists and composers when the table has those columns, `duration`, and `version`
    when the title marks one ("Reprise", "Remix", "Female", "Unplugged"...), the table's caption as
    `album_part` ("Bonus tracks"), and a `note` column when there is one;
  - a "Main article" link to the soundtrack's own article ("Dil Chahta Hai (soundtrack)"): that page is
    queued (the film records it as `soundtrack_article`) and read the same way, with its album infobox
    (`record_company` label, `album_release` date).

A film score is not a song list: a track listing whose heading or caption names a score ("Original Motion
Picture Score", "Complete score"), that follows a "Film score by ..." album infobox, or that comes after a
lead naming only the score is left out, and the film gets a `score_tracks` count instead. A song already
listed for the film (another edition of the album, or the film and its soundtrack page) is not listed again.
Franchise pages ("Music of Superman", "Superman music", "List of ... albums") are not followed: they mix
many films.

Song titles go through the pack's lyrics policy like any title. The film is the container whose
`wikipedia` claim names this article (or whose `soundtrack_article` names the soundtrack page); a page
that matches no register film writes nothing.
"""

from __future__ import annotations

import html
import re
from urllib.parse import quote, unquote, urlsplit

from maestro.wikitable import Table, read_tables

SOURCE = "wikipedia"
VERSION = "4"
BASE = "https://en.wikipedia.org/wiki/"
MUSIC_HEADINGS = re.compile(r"\b(soundtrack|music|songs?|track ?list(?:ing)?|album|musical numbers?)\b", re.I)
_SPLIT = re.compile(r"\s*(?:,|;|\band\b|&|/|\n)\s*")
_VERSION = re.compile(r"\((?:[^()]*\b)?(reprise|remix|remixed|unplugged|female|male|duet|sad|version|club mix|"
                      r"lounge|instrumental|theme|redux|reloaded|lofi|lo-fi|acoustic|recreated|revisited|"
                      r"extended|dance mix|film version|mashup)\b[^()]*\)", re.I)


def film_url(article: str) -> str:
    return BASE + quote(article.replace(" ", "_"), safe="()',!-.:_&")


def article_of(url: str) -> str:
    return unquote(urlsplit(url).path.split("/wiki/", 1)[1]).replace("_", " ")


def _col(headers: list[str], *names: str) -> int | None:
    for i, h in enumerate(headers):
        h = h.lower().strip()
        if any(h == n or h.startswith(n) for n in names):
            return i
    return None


def _names(text: str) -> list[str]:
    text = re.sub(r"\[\d+\]|\[[a-z]\]", "", text or "")
    out = []
    for n in _SPLIT.split(text):
        n = n.strip(" .\u200b")
        if n and len(n) <= 60 and not n.lower().startswith(("feat", "featuring")):
            out.append(re.sub(r"^(?:feat\.?|featuring)\s+", "", n, flags=re.I))
    return out


def _title(text: str) -> str:
    t = re.sub(r"\[\d+\]|\[[a-z]\]", "", text or "").strip()
    m = re.match(r'^"(.+?)"\s*(.*)$', t)
    if m:
        t = m.group(1) + (f" {m.group(2)}" if m.group(2) else "")
    return t.strip().strip('"').strip()


_ALL_LYRICS = re.compile(r"[Aa]ll lyrics (?:are |were )?(?:written|penned|by)(?: by)? (.+?)(?:;|\.(?:\s|$)|$)")
_ALL_MUSIC = re.compile(r"[Aa]ll (?:music|songs|tracks) (?:is |are |was |were )?(?:composed|written|produced|by)(?: by)? "
                        r"(.+?)(?:;|\.(?:\s|$)|$)")
_TAG = re.compile(r"<[^>]+>")


def _plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub("", fragment))).strip()


def _blocks(page_html: str) -> list[tuple[int, str]]:
    """Each rendered {{Track listing}}: its position and HTML (the credit line and the table)."""
    out = []
    for m in re.finditer(r'<div class="track-listing"', page_html):
        end = page_html.find("</table>", m.start())
        if end > 0:
            out.append((m.start(), page_html[m.start():end + 8]))
    return out


def _heading_at(page_html: str, pos: int) -> str:
    last = ""
    for m in _HEADING.finditer(page_html, 0, pos):
        last = m.group(2).replace("_", " ")
    return last


def song_tables(page_html: str, whole_page: bool = False) -> list[tuple[Table, dict[str, list[str]]]]:
    """Track listings and song tables, each with the credits its listing gives every song ("All lyrics
    are written by ..."): in music sections, or anywhere on a soundtrack's own page."""
    out = []
    boxes = [(m.start(), _album_type(page_html, m.start())) for m in _INFOBOX.finditer(page_html)]
    sections = [m.start() for m in re.finditer(r"<h2\b", page_html)]
    for pos, block in _blocks(page_html):
        heading = _heading_at(page_html, pos)
        if not (whole_page or MUSIC_HEADINGS.search(heading)):
            continue
        if _is_score(page_html, pos, block, heading, boxes, sections, whole_page):
            out.append((None, {"score": len(re.findall(r"<tr\b", block)) - 1}))
            continue
        text = _plain(block.split("<table", 1)[0])
        common = {}
        if m := _ALL_LYRICS.search(text):
            common["lyricists"] = _names(m.group(1))
        if m := _ALL_MUSIC.search(text):
            common["composers"] = _names(m.group(1))
        for t in read_tables(block, None):
            if "tracklist" in t.classes:
                t.headings = [heading] if heading else []
                out.append((t, common))
    for t in read_tables(page_html, None):
        cls = set(t.classes)
        if "wikitable" not in cls or "tracklist" in cls:
            continue
        headers = [h.lower() for h in t.header_texts()]
        has_song = _col(headers, "song", "title", "track") is not None
        has_singer = _col(headers, "singer", "artist", "vocal", "performer", "playback") is not None
        if has_song and has_singer and (whole_page or any(MUSIC_HEADINGS.search(h) for h in t.headings)):
            out.append((t, {}))
    return out


_INFOBOX = re.compile(r'<table class="infobox')
_ALBUM_TYPE = re.compile(r"\b(film score|score album|soundtrack album|studio album|compilation album|cast recording|"
                         r"live album|remix album|extended play|single)\b\s*(?:/\s*[a-z ]+?\s*)?by\b", re.I)


def _album_type(page_html: str, pos: int) -> str | None:
    """An album infobox's kind ("Film score by John Williams" -> "film score")."""
    m = _ALBUM_TYPE.search(_plain(page_html[pos:pos + 6000].replace("<", " <")))
    return m.group(1).lower() if m else None


def _is_score(page_html, pos, block, heading, boxes, sections, whole_page) -> bool:
    """A track listing of the film's score, not its songs."""
    cap = re.search(r"<caption.*?</caption>", block, re.S)
    named = f"{heading} {_plain(cap.group(0)) if cap else ''}".lower()
    columns = " ".join(_plain(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", block, re.S)[:8]).lower()
    if re.search(r"\bsongs?\b|musical numbers?|soundtrack album", named) or re.search(r"lyric|words", columns):
        return False
    if re.search(r"\bscore\b", named):
        return True
    if re.search(r"perform|artist|vocal|singer|extra|writer", columns):
        return False
    start = max([h for h in sections if h < pos], default=0)
    kinds = [k for i, k in boxes if start <= i < pos and k] or \
        ([k for i, k in boxes if i < pos and k][:1] if whole_page else [])
    if kinds:
        return kinds[-1] in ("film score", "score album")
    lead = _plain(page_html[max(start, pos - 1500):pos].replace("</", " </")).lower()
    return bool(re.search(r"\bscore\b", lead) and not re.search(r"\bsongs?\b", lead))


def score_tracks(page_html: str, whole_page: bool = False) -> int:
    return sum(c.get("score", 0) for t, c in song_tables(page_html, whole_page) if t is None)


def title_key(title: str) -> str:
    """The same track on two editions: same title, versions ("Reprise") kept apart."""
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\[.*?\]", "", (title or "").lower()))


def parse_songs(page_html: str, whole_page: bool = False) -> list[dict]:
    songs = []
    for t, common in song_tables(page_html, whole_page):
        if t is None:
            continue
        headers = [h.lower() for h in t.header_texts()]
        ti = _col(headers, "title", "song", "track")
        si = _col(headers, "singer", "artist", "vocal", "performer", "playback", "extra")
        li = _col(headers, "lyric", "lyricist", "written", "words")
        mi = _col(headers, "music", "composer", "composed")
        di = _col(headers, "length", "duration", "time")
        ni = _col(headers, "note", "remark")
        if ti is None:
            continue
        part = t.headings[-1] if t.headings else ""
        for row in t.body():
            cells = [c.text.strip() for c in row]
            if ti >= len(cells) or not cells[ti] or cells[ti].lower().startswith("total length"):
                continue
            title = _title(cells[ti])
            if not title or title.lower() in ("title", "song"):
                continue
            def get(i):
                return cells[i] if i is not None and i < len(cells) else ""
            v = _VERSION.search(title)
            songs.append({
                "title": title,
                "singers": _names(get(si)),
                "lyricists": _names(get(li)) or common.get("lyricists", []),
                "composers": _names(get(mi)) or common.get("composers", []),
                "duration": get(di) if re.fullmatch(r"\d{1,2}:\d{2}(?::\d{2})?", get(di)) else None,
                "note": get(ni) or None,
                "version": v.group(1).lower() if v else None,
                "part": part,
            })
    return songs


# Song lists: older Hollywood articles list the musical numbers as bullets, not tables:
#   "The Boy Next Door", Hugh Martin and Ralph Blane, 1944, performed by Judy Garland.
#   "Over the Rainbow" – music by Harold Arlen, lyrics by E. Y. Harburg; sung by Judy Garland
_LI = re.compile(r"<li\b[^>]*>(.*?)</li>", re.S)
_QUOTED = re.compile(r'^\s*["\u201c](.+?)["\u201d]\s*(.*)$', re.S)
_PERFORMED = re.compile(r"\b(?:performed|sung|reprised|danced|played)\s+(?:by|with)\s+", re.I)
_ROLE = re.compile(r"\b(words and music|music and lyrics|music|lyrics|words|composed)\s+by\s+", re.I)
_YEAR = re.compile(r"\b(1[89]\d\d|20\d\d)\b")


def _upto(text: str) -> str:
    """Names up to where the next clause starts."""
    return re.split(r"\s*(?:;|(?<!\b[A-Z])(?<!Bros)(?<!Jr)(?<!Sr)\.\s|\(|\bwith sections\b|\bperformed\b|\bsung\b|\bmusic by\b|\blyrics by\b|"
                    r"\bwords by\b|\bvoices?\b|\b(?:1[89]|20)\d\d\b)", text, maxsplit=1)[0]


def _people(text: str) -> list[str]:
    """Names in a clause; descriptions ("the film's producer", "melody adapted by ...") are dropped."""
    return [n for n in _names(_upto(text)) if n[:1].isupper() and " by " not in n and len(n.split()) <= 5
            and not any(w[:1].islower() and w not in _PARTICLES for w in n.split())
            and not re.search(r"\b(?:orchestra|band|chorus|sung|instrumental|reprise|ensemble|unknown)\b", n, re.I)]


_PARTICLES = {"de", "da", "del", "della", "di", "du", "van", "von", "der", "den", "la", "le", "y", "e", "al", "bin", "ibn"}


_VOICE = re.compile(r"([^,;()]+?)\s*\((?:singing\s+)?(?:voice|vocals?|dubbed)(?:\s+by)?:?\s*([^)]+)\)", re.I)
_NOT_SINGER = re.compile(r"\b(?:studio|cast|company)\b", re.I)
_PAREN_SKIP = re.compile(r"instrumental|reprise|uncredited|traditional|\bfrom\b|\bscore\b", re.I)


def _performers(text: str) -> tuple[list[str], list[str]]:
    """Singers after a dash ("– Judy Garland, Virginia O'Brien"); an actor whose singing was dubbed
    ("Angela Lansbury (voice: Virginia Rees)") counts as on screen, the voice as the singer."""
    on_screen = []

    def voice(m: re.Match) -> str:
        on_screen.append(m.group(1).strip())
        return m.group(2)
    text = _VOICE.sub(voice, text)
    text = re.sub(r"\([^)]*\)", "", text)
    text = re.split(r"(?<!\b[A-Z])\.\s", text, maxsplit=1)[0]
    singers = [n for n in _people(text) if not _NOT_SINGER.search(n)]
    return singers, [n for n in on_screen if n[:1].isupper()]


def _roles(text: str, out: dict) -> bool:
    """Names after "music by", "lyrics by" and "words and music by" in text; True if any role was named."""
    roles = list(_ROLE.finditer(text))
    for rm in roles:
        names = _people(text[rm.end():])
        kind = rm.group(1).lower()
        if kind in ("words and music", "music and lyrics"):
            out["composers"] += names
            out["lyricists"] += names
        elif kind in ("music", "composed"):
            out["composers"] += names
        else:
            out["lyricists"] += names
    return bool(roles)


def section_credit(lead: str) -> dict[str, list[str]]:
    """The writers a music section names for all its songs ("The songs were all written by Harry Warren
    (music) and Johnny Mercer (lyrics)", "Songs by Jule Styne and Sammy Cahn except where noted")."""
    out: dict[str, list[str]] = {"composers": [], "lyricists": [], "songwriters": []}
    lead = re.sub(r"\s+", " ", lead)
    m = re.search(r"\bby\s+(.+?)\s*\(music\)\s*(?:,|and|&)\s*(.+?)\s*\((?:lyrics|words)\)", lead, re.I)
    r = re.search(r"\bby\s+(.+?)\s*\((?:lyrics|words)\)\s*(?:,|and|&)\s*(.+?)\s*\(music\)", lead, re.I)
    if m:
        out["composers"], out["lyricists"] = _people(m.group(1)), _people(m.group(2))
    elif r:
        out["lyricists"], out["composers"] = _people(r.group(1)), _people(r.group(2))
    elif not _roles(lead, out):
        w = re.search(r"\b(?:songs?|numbers?)\b[^.:]{0,60}?\b(?:written\s+|composed\s+)?by\s+([^.:;]+)", lead, re.I)
        if w and not re.search(r"\b(?:sung|performed|vocals?|voiced|danced|played)\b", lead[w.start():w.start(1)], re.I):
            out["songwriters"] = _people(re.split(r"\s+except\b|,\s+unless\b", w.group(1))[0])
    return out


def parse_list_item(text: str) -> dict | None:
    """One bullet of a song list, or None when the bullet does not start with a quoted title."""
    m = _QUOTED.match(text)
    if not m or len(m.group(1)) > 120:
        return None
    raw = m.group(2).strip()
    paren = None
    if raw.startswith("("):
        depth = 0
        for i, ch in enumerate(raw):
            depth += {"(": 1, ")": -1}.get(ch, 0)
            if depth == 0:
                paren, raw = raw[1:i], raw[i + 1:].strip()
                break
    dash = re.match(r"^[\u2013\u2014-]\s*(.*)$", raw, re.S)
    if not dash and paren and (m_by := re.match(r"^by\s+(.*)$", raw, re.S | re.I)):
        dash = m_by  # "(Gene Autry, Fred Rose) by Gene Autry": writers, then performers
    colon = re.match(r"^:\s*([^.]*)", raw)
    if not dash and colon and not re.search(r"\b(?!and\b|with\b)[a-z]+\b", colon.group(1)):
        dash = colon  # "Sing While You Sell": Groucho, Harpo and Virginia O'Brien
    title, rest = m.group(1).strip().rstrip(","), raw.strip(" ,.\u2013\u2014-:")
    out = {"title": title, "singers": [], "on_screen": [], "lyricists": [], "composers": [], "songwriters": [],
           "written": None, "note": (f"({paren}) " if paren else "") + rest[:300] or None}
    performed = _PERFORMED.search(rest)
    if performed:
        out["singers"] = _people(rest[performed.end():])
    roles = _roles(rest, out)
    if dash and not performed and (not roles or dash.re.pattern.startswith("^by")):
        out["singers"], out["on_screen"] = _performers(_ROLE.split(dash.group(1), maxsplit=1)[0])
    elif not roles:
        head = rest[:performed.start()] if performed else rest
        head = re.sub(r"^(?:by|written by|composed by)\s+", "", head.strip(" ,"), flags=re.I)
        if head and not re.match(r"(?:traditional|instrumental|uncredited|reprise)", head, re.I):
            out["songwriters"] = _people(head)
    if paren and not _roles(paren, out) and not _PAREN_SKIP.search(paren):
        # "(DeSylva, Meyer) – Frank Sinatra": writers before the dash; "(Fred Astaire)" or "(with X & Y)"
        # with no dash after it names the performers.
        if dash and not (out["lyricists"] or out["songwriters"]) \
                and not re.match(r"\s*with\b", paren, re.I):
            out["songwriters"] = _people(re.sub(r"^\s*by\s+", "", paren.replace("(", " "), flags=re.I))
        elif not dash and not out["singers"]:
            out["singers"], out["on_screen"] = _performers(re.sub(r"^\s*with\s+", "", paren, flags=re.I))
    if y := _YEAR.search(rest):
        out["written"] = int(y.group(1))
    return out


def cast_roles(page_html: str) -> dict[str, str]:
    """Character name -> actor, from the Cast section's "Gene Kelly as Gabey" bullets (full name and first word)."""
    marks = [(m.start(), m.group(2)) for m in _HEADING.finditer(page_html)]
    out: dict[str, str] = {}
    for i, (pos, hid) in enumerate(marks):
        if not re.match(r"cast\b", hid, re.I):
            continue
        end = marks[i + 1][0] if i + 1 < len(marks) else len(page_html)
        for li in _LI.finditer(page_html[pos:end]):
            m = re.match(r"^\s*([^,;()]+?)\s+as\s+([^,;()]+)", _plain(li.group(1)))
            if m:
                actor, role = m.group(1).strip(), re.sub(r"\s*\[.*$", "", m.group(2)).strip(" .")
                if not role or not actor[:1].isupper():
                    continue
                out.setdefault(role, actor)
                out.setdefault(role.split()[0].strip('"'), actor)
    return out


def song_lists(page_html: str) -> list[dict]:
    """Songs listed as bullets in the article's music sections (h2/h3 whose title names music or songs).
    A singer named by the character played ("Gabey") becomes the actor of the Cast section."""
    marks = [(m.start(), m.group(2)) for m in _HEADING.finditer(page_html)]
    cast = cast_roles(page_html)
    out = []
    for i, (pos, hid) in enumerate(marks):
        if not MUSIC_HEADINGS.search(hid.replace("_", " ")):
            continue
        end = marks[i + 1][0] if i + 1 < len(marks) else len(page_html)
        section = re.sub(r"<(?:ul|ol)\b[^>]*>.*?</(?:ul|ol)>(?=\s*</li>)", "", page_html[pos:end], flags=re.S)
        first = re.search(r"<(?:ul|ol)\b", section)
        lead = re.sub(r"\[\d+\]|\[[a-z]\]", "", _plain(section[:first.start()].replace("</", " </"))) if first else ""
        default = section_credit(lead)
        for li in _LI.finditer(section):
            text = re.sub(r"\[\d+\]|\[[a-z]\]", "", _plain(li.group(1)))
            song = parse_list_item(text)
            if song:
                song["part"] = hid.replace("_", " ")
                song["singers"] = list(dict.fromkeys(cast.get(n, n) for n in song["singers"]))
                if not (song["composers"] or song["lyricists"] or song["songwriters"]) and any(default.values()):
                    for k, v in default.items():
                        song[k] = list(v)
                    song["credit_scope"] = "section"
                out.append(song)
    return out


_MAIN = re.compile(r'(?:Main article|Main articles|Further information|See also):\s*<a[^>]*href="(?:https://en\.wikipedia\.org)?/wiki/([^"#?]+)"')
_HEADING = re.compile(r'<h([23])[^>]*id="([^"]+)"')


def soundtrack_articles(page_html: str) -> list[str]:
    """"Main article" links of the film's music sections that name a soundtrack or album page."""
    marks = [(m.start(), m.group(2)) for m in _HEADING.finditer(page_html)]
    out = []
    for i, (pos, hid) in enumerate(marks):
        if not MUSIC_HEADINGS.search(hid.replace("_", " ")):
            continue
        end = marks[i + 1][0] if i + 1 < len(marks) else len(page_html)
        for target in _MAIN.findall(page_html[pos:end]):
            title = unquote(html.unescape(target)).replace("_", " ")
            if re.search(r"^(?:music of|list of)\b|\bmusic$|discography", title, re.I):
                continue  # a franchise's music page mixes many films
            if re.search(r"soundtrack|album|music", title, re.I) and title not in out:
                out.append(title)
    return out


def album_details(page_html: str) -> dict[str, str]:
    """The album infobox's Label and Released rows."""
    out: dict[str, str] = {}
    for t in read_tables(page_html, None):
        if "infobox" not in t.classes:
            continue
        for row in t.rows:
            if len(row) >= 2 and row[0].text.strip() in ("Label", "Released") and row[1].text.strip():
                key = "record_company" if row[0].text.strip() == "Label" else "album_release"
                out.setdefault(key, re.sub(r"\[\d+\]", "", row[1].text).strip())
        if out:
            break
    return out


def _film_for(store, article: str) -> tuple[int | None, bool]:
    """The register container for this page: (id, is a soundtrack page)."""
    for field, soundtrack in (("wikipedia", False), ("soundtrack_article", True)):
        row = store.conn.execute(
            """SELECT c.entity_id FROM claim c JOIN entity e ON e.id = c.entity_id AND e.type = 'container'
               WHERE c.field = %s AND c.status = 'active' AND lower(c.value #>> '{}') = lower(%s)
               ORDER BY (c.source_id = 'wikidata') DESC, c.id LIMIT 1""", (field, article)).fetchone()
        if row:
            return row["entity_id"], soundtrack
    return None, False


def extract(ctx) -> None:
    store = ctx.store
    article = article_of(ctx.page.url)
    film, is_soundtrack = _film_for(store, article)
    if film is None:
        return

    def claim(eid, field, value=None, ref=None):
        store.upsert_claim(eid, field, value=value, ref_entity_id=ref, source_id=SOURCE,
                           extractor="wikipedia_film_songs", extractor_version=VERSION, raw_page_id=ctx.raw_page_id)

    page = ctx.page.text
    if not is_soundtrack:
        for st in soundtrack_articles(page):
            claim(film, "soundtrack_article", st)
            ctx.enqueue(film_url(st), "wikipedia_film_songs", "enrich", priority=20)
    for k, v in album_details(page).items() if is_soundtrack else ():
        claim(film, k, v)
    if scored := score_tracks(page, whole_page=is_soundtrack):
        claim(film, "score_tracks", scored)
    songs = parse_songs(page, whole_page=is_soundtrack)
    if not songs and not is_soundtrack:
        songs = [{**s, "duration": None, "version": None} for s in song_lists(page)]
    # one song once per film: other editions of the album, or the film page and its soundtrack page
    seen = {title_key(r["t"]) for r in store.conn.execute(
        """SELECT t.value #>> '{}' AS t FROM claim m
           JOIN claim t ON t.entity_id = m.entity_id AND t.field = 'title' AND t.status = 'active'
           JOIN claim x ON x.entity_id = m.entity_id AND x.field = 'xref' AND x.source_id = %s
           WHERE m.field = 'part_of' AND m.ref_entity_id = %s AND m.status = 'active'
             AND NOT (x.value #>> '{}') LIKE %s""", (SOURCE, film, article.replace("%", r"\%") + "#%")).fetchall()}
    kept = []
    for s in songs:
        k = title_key(s["title"])
        if k and k not in seen:
            seen.add(k)
            kept.append(s)
    songs = kept
    if not songs:
        return
    year = store.conn.execute(
        "SELECT value FROM claim WHERE entity_id = %s AND field = 'year' AND status = 'active' LIMIT 1",
        (film,)).fetchone()
    tiers = store.pack.data["canon_model"].get("kind_tiers") or {}
    tier = None
    if tiers.get("film_song"):
        tier = "B" if year and isinstance(year["value"], int) and year["value"] > 1985 and \
            "B" in store.pack.data.get("tiers", {}) else tiers["film_song"]
    for n, s in enumerate(songs, 1):
        song = store.find_or_create_by_xref("song", SOURCE, f"{article}#{n}", s["title"])
        claim(song, "title", s["title"])
        claim(song, "part_of", {"position": n}, ref=film)
        claim(song, "work_kind", "film_song")
        for role, key in (("singer", "singers"), ("lyricist", "lyricists"), ("composer", "composers"),
                          ("songwriter", "songwriters"), ("on_screen", "on_screen")):
            scope = {"scope": "section"} if s.get("credit_scope") and role != "singer" and role != "on_screen" else {}
            for name in s.get(key, []):
                claim(song, "credit_unlinked", {"role": role, "name": name, **scope})
        for field in ("duration", "version", "note", "written"):
            if s.get(field):
                claim(song, field, s[field])
        if s["part"] and not MUSIC_HEADINGS.fullmatch(s["part"].strip()):
            claim(song, "album_part", s["part"])
        if tier:
            store.upsert_claim(song, "tier", value=tier, source_id="claude", kind="decided",
                               extractor="wikipedia_film_songs")
