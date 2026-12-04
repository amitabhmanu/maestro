"""Songs of Yore posts (and posts on other expert blogs) about the maestro's songs: expert opinion for gems.

songsofyore.com's robots.txt shuts out AI crawlers, so its pages are never crawled: the user saves
a post ("Webpage, HTML only") and it is imported with `maestro-import --extractor songsofyore --url
<post url> <file>`. Saved copies live in manual-imports/<slug>/expert/.

A post lists its songs as numbered lines, in one of these shapes:
  "1. Title – Film (1968) – Lyrics: ... – Music: ..."
  "2. Title – [duet with X –] Film – 1952 – composer – lyricist – actor"
  "3. Music Composer X: Title from the film Film (1956), lyrics by ..."
  "4. Title [by Rafi and X] from Film (1951), lyrics ..."
  "5. 1946 – Title [(duet with X)] – Film – composer – lyricist – actor"
  "6. Title (Film, 1957): actor ..." (Dustedoff)
Each song becomes a `songsofyore` esteem mention whose voice (`expert`) is the post's author (a
guest author when the post names one, else the site's author) and whose framing comes from the
post's title: posts about hidden, less heard, rare, forgotten or unrecognised songs single their
songs out as gems; other posts ("best songs of ...") praise them. `--opt framing=gem|praise|listed`
overrides. Only the song, its film and year and the post's title are kept, not the post's text.

Posts that name a song's raga (the site's series "Film songs based on classical ragas", posts on one
raga, a composer's classical songs) also give the maestro's songs a `raga` claim, when the pack has a
raga table (`lexicon.styles`): `ragas(page, names)` reads which raga the post puts each song in (see
there). Like Hindi Geetmala's ragas, these are placed in the canon's own film by title and add no
lineage; a song another singer sang is left alone, and so is a song whose line names no singer unless
the post's title names the maestro.
"""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import urlsplit

from maestro.popularity import record_mention

SOURCE = "songsofyore"
# Other expert blogs, by host: (source id, signal, the blog's author when the page does not name one).
BLOGS = {"songsofyore.com": (SOURCE, "songsofyore", None),
         "madhulikaliddle.com": ("dustedoff", "expert_posts", "Madhulika Liddle"),
         "anuradhawarrier.blogspot.com": ("anuradhawarrier", "expert_posts", "Anuradha Warrier")}
GEM_WORDS = re.compile(r"\b(gems?|hidden|less[- ]heard|rare|forgotten|unrecognised|unrecognized|unsung|obscure|"
                       r"underrated|lesser[- ]known)\b", re.IGNORECASE)
DASH = r"\s+[–—-]\s+|\s*[–—]\s*"


def _text(html: str) -> str:
    html = re.sub(r"<br\s*/?>|</p>|</h\d>|</li>|</div>", "\n", html)
    return unescape(re.sub(r"<[^>]+>", "", html))


def _body(page: str) -> str:
    i = page.find('class="entry-content')
    j = page.find('id="comments"', max(i, 0))
    return page[max(i, 0): j if j > 0 else len(page)]


def parse_line(line: str) -> dict | None:
    m = re.match(r"\s*(\d{1,3})\.\s*(.+)$", line)
    if not m:
        return None
    n, rest = int(m.group(1)), m.group(2).strip()
    c = re.match(r"(?:Music Composer|Composer|Music)\s+[^:]{2,40}:\s*(.+?)\s+from the film\s+(.+?)\s*\((\d{4})\)", rest, re.IGNORECASE)
    if c:
        return {"n": n, "title": c.group(1).strip(" '\"‘’“”"), "film": c.group(2).strip(), "year": int(c.group(3))}
    f = re.match(r"(.+?)\s+(?:by\s+[^()]{2,80}?\s+)?from\s+(?:the film\s+)?(.+?)\s*\((\d{4})\)", rest)
    if f and not re.search(DASH, f.group(1)):
        return {"n": n, "title": f.group(1).strip(" '\"‘’“”"), "film": f.group(2).strip(), "year": int(f.group(3))}
    f = re.match(r"(.+?)\s*\(([^,()]+),\s*(\d{4})\)", rest)  # "Title (Film, 1957): actor"
    if f and not re.search(DASH, f.group(1)):
        return {"n": n, "title": f.group(1).strip(" '\"‘’“”"), "film": f.group(2).strip(), "year": int(f.group(3))}
    parts = [p.strip() for p in re.split(DASH, rest) if p.strip()]
    if len(parts) >= 3 and re.fullmatch(r"\d{4}", parts[0]):  # "1946 – Title – Film – composer – ..."
        return {"n": n, "title": re.sub(r"\s*\((?:duet )?with [^)]*\)", "", parts[1]).strip(), "film": parts[2],
                "year": int(parts[0])}
    if len(parts) < 2:
        return None
    title, rest_parts = parts[0], [p for p in parts[1:] if not re.match(r"(duet )?with\b", p, re.IGNORECASE)]
    if not rest_parts:
        return None
    f = re.match(r"(.+?)\s*\((\d{4})\)", rest_parts[0])
    if f:
        return {"n": n, "title": title, "film": f.group(1).strip(), "year": int(f.group(2))}
    y = re.match(r"-?\s*(\d{4})\b", rest_parts[1]) if len(rest_parts) > 1 else None
    film_year = re.match(r"(.+?)\s*-\s*(\d{4})$", rest_parts[0])  # "Baradari -1955"
    if film_year:
        return {"n": n, "title": title, "film": film_year.group(1).strip(), "year": int(film_year.group(2))}
    if y:
        return {"n": n, "title": title, "film": rest_parts[0], "year": int(y.group(1))}
    return None


def parse(page: str) -> dict:
    title = re.search(r"<title>([^<|]+)", page)
    post = re.sub(r"\s+[–—-]\s+Dustedoff$", "", unescape(title.group(1)).strip()) if title else ""
    text = _text(_body(page))
    guest = re.search(r"[Gg]uest article by ([A-Z][\w.]*(?: [A-Z][\w.]*){0,3})", text)
    author = re.search(r'<meta name="author" content="([^"]+)"', page)
    songs, seen = [], set()
    for line in text.split("\n"):
        s = parse_line(line)
        if s:
            s["title"] = re.sub(r",\s+in\s+(?:raga\s+)?[A-Z][\w ]{2,25}$", "", s["title"])  # "..., in Malkauns"
        if s and s["n"] not in seen and len(s["title"]) <= 120:
            seen.add(s["n"])
            songs.append(s)
    expert = guest.group(1) if guest else (author.group(1) if author else SOURCE)
    expert = re.sub(r"\s+[A-Z]\.?(?=\s)", "", expert)  # "Ashok M Vaishnav" and "Ashok Vaishnav" are one voice
    return {"post": post, "expert": expert,
            "framing": "gem" if GEM_WORDS.search(post) else "praise", "songs": songs}


NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5}
# A song line without a number: "Lau lagati geet by Lata Mangeshkar from Bhabhi Ki Chudiyan (1961), ..."
# or "Mohammad Rafi sings Man re tu kahe na dheer dhare from Chitralekha (1964), ...".
_BARE = re.compile(r"(?:(?P<who>[A-Z][\w .]{2,60}?) sings (?P<t1>.+?)|(?P<t2>.+?) by (?P<by>.{2,90}?)) from "
                   r"(?:the film )?(?P<film>[^()]{2,60}?)\s*\((?P<year>\d{4})\)")
# The post says outright which raga this song is in.
_STRONG = re.compile(r"\b(?:(?:is|one|song|songs|set|composed|sung|piece)\s+(?:also\s+)?in|"
                     r"(?:shift|shifts|move|moves|come|comes|turn|back)\s+(?:on\s+)?to)\s+(?:the\s+)?"
                     r"(?:raa?ga?\s+|raag\s+)?$", re.IGNORECASE)
_AHEAD = re.compile(r"\b(?:next|following|present|presenting)\b(?:\s+(?:the\s+)?(?P<n>two|three|four|five))?\s+"
                    r"(?:songs?|ones?)\b", re.IGNORECASE)
_IN_THIS = re.compile(r"\bsongs?\s+in\s+this\s+raa?ga\b", re.IGNORECASE)   # "... lists only one song in this raga:"
_INTRO = re.compile(r"\bsongs\b[^.:]{0,60}?\bin\s+", re.IGNORECASE)
_CLASSICAL = re.compile(r"\bclassical (?:pieces?|territory|renditions?)\b|^On to classical", re.IGNORECASE)
_LINE_RAGA = r"(?:,\s*|\s+)in\s+(?:raa?ga?\s+)?([A-Z][\w/ -]{2,30}?)"


def _song_line(line: str) -> dict | None:
    s = parse_line(line)
    if s:
        by = re.search(r"\bby\s+(.{2,90}?)\s+(?:from|in)\b", line)
        s["singers"] = by.group(1) if by else ""
        inr = re.search(_LINE_RAGA + r"(?=\s+from\b|,|$)", line)
        s["line_raga"] = inr.group(1) if inr else None
        return s
    if len(line) > 220 or re.match(r"\s*(?:Raga|Raag|Tarana)\b", line):
        return None
    m = _BARE.match(line.strip())
    if not m:
        return None
    return {"n": None, "title": (m.group("t1") or m.group("t2")).strip(" '\"‘’“”"), "film": m.group("film").strip(),
            "year": int(m.group("year")), "singers": m.group("who") or m.group("by") or "", "line_raga": None}


def ragas(page: str, names) -> list[dict]:
    """The songs of a post with the raga it puts each in: {title, film, year, singers, raga} (raga as the
    post writes it). A song's raga is, in this order: one named in its own line ("..., in Malkauns from");
    one its paragraph places it in outright ("This song is in Nat Bihag", "We now shift to Maru Bihag");
    a raga an earlier line announced for the next songs ("The next two songs are based on the raag
    Bhairavi", "... lists only one song in this raga:"); the first of the post's own ragas (its title and
    categories) that the paragraph names; the first raga the paragraph names; and, in a post on given ragas
    (its title or categories name them, or a line such as "the songs of Rafi in Gara:"), the raga of the
    song before it (the post's first raga for its first song). A song nothing names is left out."""
    head = re.search(r"<title>([^<|]+)", page)
    title = unescape(head.group(1)) if head else ""
    lines = [ln.strip() for ln in _text(_body(page)).split("\n") if ln.strip()]
    cats = next((ln for ln in lines if ln.startswith("Categories")), "")
    own = [n for _, n, _ in names.mentions(re.sub(r"^.*?\(\d+\)\s*", "", title) + " | " + cats)]
    blocks: list[tuple[dict, list[str]]] = []
    for ln in lines:
        if ln.startswith("Categories"):
            break
        s = _song_line(ln)
        if s:
            blocks.append((s, []))
        elif blocks:
            blocks[-1][1].append(ln)
    out, current, ahead, sticky = [], (own[0] if own else None), None, False   # ahead: (raga as written, songs left)
    for s, para in blocks:
        own_lines, next_ahead, next_current = [], None, None
        for ln in para:
            if _CLASSICAL.search(ln):        # the post's classical pieces follow: not about this song
                break
            a, this, intro = _AHEAD.search(ln), _IN_THIS.search(ln), _INTRO.search(ln)
            hits = names.mentions(ln[a.end():]) if a else []
            before = names.mentions(ln[:this.start()]) if this and ln.rstrip().endswith(":") else []
            if before:   # "A mention in passing of raga Dhani. ... lists only one song in this raga:"
                said = [w for i, _, w in before if re.search(r"\braa?ga?\s+$", ln[max(0, i - 6):i], re.IGNORECASE)]
                next_ahead = ((said or [before[0][2]])[0], 1)
            elif hits:
                next_ahead = (hits[0][2], NUMBERS.get((a.group("n") or "").lower(), 1))
                own_lines.append(ln[:a.start()])
            elif intro and ln.rstrip().endswith(":") and names.mentions(ln[intro.start():]):
                next_current = names.mentions(ln[intro.start():])[-1][2]
                own_lines.append(ln[:intro.start()])
            else:
                own_lines.append(ln)
        text = " ".join(own_lines)
        found = names.mentions(text)
        raga = s["line_raga"] or (ahead[0] if ahead else None)
        raga = raga or next((w for i, _, w in found if _STRONG.search(text[max(0, i - 40):i])), None)
        raga = raga or next((w for _, n, w in found if n in own), None)
        raga = raga or (found[0][2] if found else None)
        raga = raga or (current if own or sticky else None)
        ahead = (ahead[0], ahead[1] - 1) if ahead and ahead[1] > 1 else None
        ahead = next_ahead or ahead
        if raga:
            current = raga if own or sticky else current
            title_ = re.sub(_LINE_RAGA + "$", "", s["title"]) if s["line_raga"] else s["title"]
            title_ = re.sub(r"\s+(?:\(?(?:duet\s+)?with|by)\s+[A-Z].*$", "", title_)
            out.append({"title": title_, "film": s["film"], "year": s["year"], "singers": s["singers"], "raga": raga})
        if next_current:                     # "... the songs of Rafi in Gara:" holds for the songs after
            current, sticky = next_current, True
    return out


def extract(ctx) -> None:
    data = parse(ctx.page.text)
    host = re.sub(r"^www\.", "", urlsplit(ctx.page.url).netloc)
    source, signal, blog_author = BLOGS.get(host, (SOURCE, "songsofyore", None))
    expert = data["expert"] if data["expert"] not in (SOURCE, None) or not blog_author else blog_author
    framing = ctx.options.get("framing") or data["framing"]
    site = "Songs of Yore" if source == SOURCE else host
    for s in data["songs"]:
        record_mention(ctx, source, signal, s["title"], strength=1, year=s["year"], container=s["film"],
                       expert=expert, framing=framing, url=ctx.page.url, extractor="songsofyore",
                       note=f"{expert}, {site}: “{data['post']}”")
    _add_ragas(ctx, source)


def _add_ragas(ctx, source: str) -> None:
    from maestro.extractors.hindigeetmala import place
    from maestro.extractors.wikipedia_ragas import sung_by
    from maestro.styles import Names, load_table, table_path

    store = ctx.store
    table = load_table(table_path(store.pack.data, store.pack.path.parent))
    if not table:
        return
    ident = store.pack.data["identity"]
    who = [ident["name"], *ident.get("variants", [])]
    head = re.search(r"<title>([^<]+)", ctx.page.text)
    about_maestro = bool(head) and sung_by({"singers": unescape(head.group(1))}, who)
    for s in ragas(ctx.page.text, Names(table)):
        # A line that names no singer counts only in a post about the maestro ("Classical songs of Rafi").
        if not sung_by(s, who) if s["singers"] else not about_maestro:
            continue
        units, _why = place(store, {"title": s["film"], "year": s["year"]}, s["title"])
        for unit in units:
            store.upsert_claim(unit, "raga", value=s["raga"], source_id=source, extractor="songsofyore",
                               extractor_version="2", raw_page_id=ctx.raw_page_id)
