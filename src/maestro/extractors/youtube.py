"""YouTube: how many times each of the maestro's songs has been watched (`youtube` mentions).

Searching costs 100 of the API's 10,000 daily quota units, so this extractor never searches. It reads
the uploads of the channels that publish the maestro's catalogue (record labels), where a page of 50
videos costs one unit:

1. Seed with `channel_url(handle)` (e.g. "@saregamamusic"): channels.list gives the channel's uploads
   playlist, and its first page is queued.
2. Each playlistItems page queues the next one, and one videos.list call (one unit) for those of its
   50 videos whose title or description names the maestro (any `identity.variants` spelling).
3. Each video becomes a `youtube` mention with strength = views. Label titles look like
   "Title | Film | Singer | Composer" or "Title - Singer | Film"; descriptions often carry
   "Film: X" or "Movie: X". The film, when found, becomes the mention's container. Compilations,
   shows, covers and ads (`is_song`) are skipped, and so is a video whose title and singer line do
   not name the maestro (`sung_by_maestro`).

A label with 100,000 uploads costs about 2,000 units for the playlist and fewer for the videos. The key
is read from YOUTUBE_API_KEY and sent as the `key` query parameter on the request only (the pack's
source sets `api_auth.param`), so it never appears in a stored URL.
"""

from __future__ import annotations

import json
import re
from urllib.parse import parse_qs, urlencode, urlsplit

from maestro.popularity import names_maestro, record_mention

SOURCE = "youtube"
API = "https://www.googleapis.com/youtube/v3/"


def channel_url(handle: str) -> str:
    return API + "channels?" + urlencode({"part": "contentDetails", "forHandle": handle})


def playlist_url(playlist: str, page_token: str | None = None) -> str:
    q = {"part": "snippet", "playlistId": playlist, "maxResults": 50}
    if page_token:
        q["pageToken"] = page_token
    return API + "playlistItems?" + urlencode(q)


def videos_url(ids: list[str]) -> str:
    return API + "videos?" + urlencode({"part": "snippet,statistics", "id": ",".join(ids)})


SEP = re.compile(r"\s*[|｜]\s*|\s+[-–—]\s+")
NOISE = re.compile(r"\b(?:full\s+(?:video\s+)?songs?|full\s+video|with\s+lyrics|lyrics?|lyrical|audio|video|hd|4k|full|"
                   r"remaster(?:ed)?|official|evergreen|classic|songs?|bollywood|hindi|retro|music|movie|film|"
                   r"comedy|romantic|sad|duet|love|qawwali|ghazal|bhajan|patriotic|in\s+colou?r|colou?red|\d0'?s)\b", re.I)
# Videos that are not one recording of one song: compilations, shows, covers, remixes and ads.
NOT_A_SONG = re.compile(r"\b(?:jukebox|best\s+of|top\s+\d+|\d+\s+(?:rare\s+|best\s+|hit\s+|non[- ]?stop\s+)?songs|"
                        r"songs\s+of|hits\s+of|non[- ]?stop|medley|mash[- ]?up|(?:party|dance|dj)\s+mix|mix\s+vol|vol(?:ume)?\.?\s*\d+|"
                        r"radio|show|geetmala|season\s+\d+|episode|live\s+(?:concert|performance|in)|concert|recreat(?:ed|ion)|"
                        r"cover|unplugged|tribute|karaoke|instrumental|reprise|trailer|teaser|promo|interview|carvaan|"
                        r"collection|full\s+album|lo-?fi|chill|remix|slowed|reverb|lp\s+recording|old\s+is\s+gold|"
                        r"songs?\s+of\s+the\s+day|podcast|all\s+songs|playlist|special|top\s+(?:[\w']+\s+){0,3}songs|hits\s+vol)\b|"
                        r"#|ज्यूकबॉक्स|वॉल्यूम", re.I)
SINGER_LINE = re.compile(r"^\s*(?:singers?|artists?|vocals?|sung\s+by|voice)\s*[:\-–]\s*(.+)$", re.I | re.M)
FILM_LINE = re.compile(r"^\s*(?:film|movie|album)(?:\s+name)?\s*[:\-–]\s*(.+?)\s*$", re.I | re.M)
DEVANAGARI = re.compile(r"[ऀ-ॿ]")
CJK = "\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af"
BRACKETED = re.compile(r"[【「『]([^】」』]+)[】」』]")


def is_song(title: str) -> bool:
    """False for jukeboxes, 'best of' and 'top N' lists, collections, mixes and remixes, radio and TV
    shows, concerts, covers and ads."""
    return not NOT_A_SONG.search(title)


# Credit lines for the other roles a canon may cover ("Music Director: Naushad", "Lyrics - Sahir Ludhianvi").
ROLE_LINES = {
    "composer": re.compile(r"^\s*(?:music(?:\s+(?:director|composer|composed\s+by|by|direction))?|composers?|composed\s+by|"
                           r"music\s+director)\s*[:\-–]\s*(.+)$", re.I | re.M),
    "lyricist": re.compile(r"^\s*(?:(?:song\s+)?lyrics?(?:\s+(?:by|writer))?|lyricists?|written\s+by|geetkar)\s*[:\-–]\s*(.+)$",
                           re.I | re.M),
}


def sung_by_maestro(store, title: str, description: str) -> bool:
    """The title names the maestro, or the description's singer line does, or (in a composer's or
    lyricist's canon) its music or lyrics line does: a name elsewhere in the description is often
    another song's credit or a playlist plug."""
    if names_maestro(store, title):
        return True
    # YouTube's art tracks (an artist's "- Topic" channel): "Provided to YouTube by <label>", a blank
    # line, then "Title · Artist · Artist": the performers follow the title.
    if (description or "").startswith("Provided to YouTube by"):
        for line in description.splitlines()[1:6]:
            if " · " in line:
                if names_maestro(store, " · ".join(line.split(" · ")[1:])):
                    return True
                break
    lines = [SINGER_LINE]
    lines += [ROLE_LINES[r] for r in (store.pack.data.get("roles") or {}).get("in_scope", []) if r in ROLE_LINES]
    return any(names_maestro(store, m.group(1)) for rx in lines for m in rx.finditer(description or ""))


def _clean(part: str) -> str:
    part = re.sub(r"[\(\[][^\)\]]*[\)\]]", "", part)
    part = NOISE.sub("", part)
    return re.sub(r"\s{2,}", " ", part).strip(" -|:,'\"“”")


# Descriptors a label or artist appends to a song's name ("... Full Video Song HD", "... (Official Video)").
# Only a trailing run is cut from the name: the wider NOISE list holds words songs are named with
# ("Is This Love", "Sad Lisa").
NAME_TAIL = re.compile(r"(?:\s+(?:(?:full|video|audio|lyrical)(?:\s+(?:video|audio))?\s+songs?|full|video|audio|lyrics?|"
                       r"lyrical|with\s+lyrics|hd|4k|hq|official|remaster(?:ed)?))+\s*$", re.I)


def _clean_name(part: str) -> str:
    part = re.sub(r"[\(\[][^\)\]]*[\)\]]", "", part)
    part = NAME_TAIL.sub("", f" {part.strip()}")
    return re.sub(r"\s{2,}", " ", part).strip(" -|:,'\"“”")


def _film_of_credits(part: str) -> str | None:
    """'Manna Dey, Mohammed Rafi, Bahu Begum Song' -> 'Bahu Begum' (Ultra's 'Song - cast, singers, Film Song')."""
    m = re.match(r"(.+?)\s+Song\b", part, re.I)
    if not m:
        return None
    return _clean(m.group(1).split(",")[-1]) or None


def _is_artist(part: str, people: list[str] | tuple[str, ...]) -> bool:
    """The part is the maestro's name, alone or leading a band or feature credit ("Bob Marley & The
    Wailers", "ABBA ft. ...")."""
    from maestro.resolve import fold

    p = fold(part)
    for n in people:
        f = fold(n)
        if f and len(f) >= 3 and (p == f or p.startswith(f + " ")):
            return True
    return False


def split_title(title: str, description: str = "", people: list[str] | tuple[str, ...] = ()) -> tuple[str, str | None]:
    """'Chahoonga Main Tujhe | Dosti | Mohammed Rafi | Laxmikant-Pyarelal' -> ('Chahoonga Main Tujhe', 'Dosti').

    The film comes from the description's 'Film:' line when there is one, else '(From "Film")', else
    the last credit of a part ending in 'Song' ('Song - Actor, Singer, Film Song'), else the first later
    part that is not a cast list (commas), the maestro's name (the surname of any of `people`) or only noise.
    A quoted song name ('"Dafliwale" - Rishi Kapoor, ...') is the title; a title of commas alone
    ('Song, Singer, Singer, Film') gives its first and last items. Devanagari parts are skipped."""
    # East Asian uploads bracket the song: "周杰倫 Jay Chou【告白氣球 Love Confession】Official MV", "「真夜中のドア」".
    br = BRACKETED.search(title)
    if br:
        inner = br.group(1).strip()
        native = re.match(rf"[{CJK}][{CJK}\s·・'’!?！？,，.。-]*", inner)
        return (native.group(0).strip(" -·・") if native else _clean_name(inner)), None
    film = None
    m = FILM_LINE.search(description or "")
    if m:
        film = m.group(1)
    b = re.search(r"""[\(\[]\s*From\s+(?:the\s+(?:film|movie)\s+)?["“']?([^"”'\)\]]+?)["”']?\s*[\)\]]""", title, re.I)
    if b:
        film = film or b.group(1)
        title = title[:b.start()] + title[b.end():]
    quoted = re.match(r"""\s*["“]([^"”]+)["”]""", title)
    raw = [p for p in SEP.split(title) if p.strip() and not DEVANAGARI.search(p)]
    surnames = {n.split()[-1].lower().strip(".") for n in people if n.split() and len(n.split()[-1]) >= 4}
    if quoted:
        name = _clean(quoted.group(1))
        rest = raw[1:] if raw and _clean(raw[0]) == name else raw
    elif len(raw) == 1 and raw[0].count(",") >= 2:  # 'Song, Singer, Singer, Film'
        items = [_clean(x) for x in raw[0].split(",")]
        return items[0], film or (items[-1] if len(items) > 1 and items[-1] else None)
    else:
        cleaned = [(p, _clean(p)) for p in raw]
        cleaned = [(p, c) for p, c in cleaned if c]
        # "Édith Piaf - La vie en rose": an artist's own channel puts the maestro's name first.
        if len(cleaned) > 1 and _is_artist(cleaned[0][1], people):
            cleaned = cleaned[1:]
        name = _clean_name(cleaned[0][0]) or cleaned[0][1] if cleaned else _clean(title)
        rest = [p for p, _ in cleaned[1:]]
    if not film:
        for p in rest:
            film = _film_of_credits(p)
            if film:
                break
    if not film:
        for p in rest:
            c = _clean(p)
            if c and "," not in c and not surnames & {w.lower() for w in re.findall(r"\w+", c)}:
                film = c
                break
    if film:
        film = re.sub(r"\s*\(\d{4}\)$", "", film).strip(" :-'\"")
    return name, film or None


def extract(ctx) -> None:
    data = json.loads(ctx.page.text)
    if "error" in data:
        err = data["error"]
        raise ValueError(f"YouTube error {err.get('code')}: {err.get('message')}")
    kind = urlsplit(ctx.page.url).path.rsplit("/", 1)[-1]
    q = parse_qs(urlsplit(ctx.page.url).query)
    purpose = ctx.job.get("purpose") or "enrich"
    # `--opt own_channel=1`: the run reads the maestro's own channels (Wikidata P2397), whose uploads
    # are theirs even where a title does not name them ("Bohemian Rhapsody (Official Video)").
    own = str((getattr(ctx, "options", None) or {}).get("own_channel", "")).lower() in ("1", "true", "yes")
    if kind == "channels":
        for item in data.get("items", []):
            uploads = item.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
            if uploads:
                ctx.enqueue(playlist_url(uploads), "youtube", purpose)
        return
    if kind == "playlistItems":
        if data.get("nextPageToken"):
            ctx.enqueue(playlist_url(q["playlistId"][0], data["nextPageToken"]), "youtube", purpose)
        ids = []
        for item in data.get("items", []):
            sn = item.get("snippet", {})
            vid = sn.get("resourceId", {}).get("videoId")
            if vid and (own or names_maestro(ctx.store, f"{sn.get('title', '')} {sn.get('description', '')}")):
                ids.append(vid)
        if ids:
            ctx.enqueue(videos_url(ids), "youtube", purpose)
        return
    ident = ctx.store.pack.data["identity"]
    people = [ident["name"], *ident.get("variants", [])]
    for item in data.get("items", []):  # videos
        sn, st = item.get("snippet", {}), item.get("statistics", {})
        views = int(st.get("viewCount") or 0)
        raw_title, desc = sn.get("title", ""), sn.get("description", "")
        if views <= 0 or not is_song(raw_title) or not (own or sung_by_maestro(ctx.store, raw_title, desc)):
            continue
        title, film = split_title(raw_title, desc, people)
        if not title:
            continue
        record_mention(ctx, SOURCE, "youtube", title, strength=views, container=film,
                       url=f"https://www.youtube.com/watch?v={item.get('id')}", extractor="youtube",
                       channel=sn.get("channelTitle"), as_listed=sn.get("title"),
                       note=f"{views:,} YouTube views ({sn.get('channelTitle')})")
