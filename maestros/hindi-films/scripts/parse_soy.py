"""Read saved Songs of Yore 'Best songs of <year>' overview posts: the MEMORABLE SONGS list.
Each film header 'Film: Lyrics X; Music Y' is followed by numbered lines 'N. title – singers (lyricist ...)'.
Output JSON rows like the Binaca rows: chart_year, rank (None), title, singers, composers, lyricists, film, film_year, source."""
import glob, html, json, re, sys
HEAD = re.compile(r"^([^:\d][^:]{0,60}):\s*(.*\b(?:Music|Lyrics|Lyricist)\b.*)$", re.I)
SONG = re.compile(r"^(\d{1,3})\.\s*(.+)$")
def split_names(s):
    s = re.sub(r"\(.*?\)", "", s)
    return [n.strip(" .?") for n in re.split(r",|&|\band\b|/", s) if n.strip(" .?") and len(n.strip()) > 1]
def credits(h):
    mus = re.search(r"Music(?: by)?\s*[:\-]?\s*([^;]+)", h, re.I)
    lyr = re.search(r"Lyric(?:s|ist)?(?: by)?\s*[:\-]?\s*([^;]+)", h, re.I)
    return (split_names(mus.group(1)) if mus else [], split_names(lyr.group(1)) if lyr else [])
rows = []
for f in sys.argv[2:]:
    t = open(f, encoding="utf-8", errors="replace").read()
    m = re.search(r"Best songs of (\d{4})|(\d{4}) best songs", t)
    year = int(m.group(1) or m.group(2))
    for cut in ('id="comments"', 'class="comments-area', 'id="respond"'):
        k = t.find(cut)
        if k > 0: t = t[:k]
    txt = html.unescape(re.sub(r"<(br|/p|/li|/h\d|/div)[^>]*>", "\n", t)); txt = re.sub(r"<[^>]+>", "", txt)
    lines = [l.strip() for l in txt.split("\n") if l.strip()]
    start = next((i for i, l in enumerate(lines) if HEAD.match(l) and i + 1 < len(lines) and SONG.match(lines[i + 1])), None)
    if start is None: print("no list", f); continue
    film = None; comp = lyr = []; n = 0; nf = False
    for l in lines[start:]:
        if re.match(r"^(Leave a Reply|Comments|\d+ Comments|Share this)", l, re.I) or re.search(r"comments? on .Best songs", l, re.I): break
        if re.match(r"^(NON[- ]?FILM|NFS\b)", l, re.I) and not SONG.match(l): nf = True; film = "NFS"; continue
        h = HEAD.match(l)
        if h and not SONG.match(l):
            film = h.group(1).strip(); comp, lyr = credits(h.group(2)); continue
        s = SONG.match(l)
        if s and film:
            body = s.group(2)
            parts = re.split(r"\s+[–—-]\s*(?:by\s+)?|\s*[–—]\s*", body, maxsplit=1)
            title = parts[0].strip(); rest = parts[1] if len(parts) > 1 else ""
            own_l = re.search(r"\(\s*Lyric(?:s|ist)?\s*[:\-]?\s*([^)]+)\)", rest, re.I)
            own_m = re.search(r"music\s*[:\-]?\s*([^(;]+)", rest, re.I)
            singers = split_names(re.split(r",?\s*music\b", rest, flags=re.I)[0])
            rows.append({"n": int(s.group(1)), "chart_year": year, "rank": None, "title": title, "singers": singers,
                         "composers": split_names(own_m.group(1)) if own_m else comp,
                         "lyricists": split_names(own_l.group(1)) if own_l else lyr,
                         "film": None if nf else film, "film_year": year, "non_film": nf, "source": "songsofyore"})
            n += 1
    # the list is numbered 1, 2, 3...; readers' comments and award notes restart or jump the numbering
    mine = [r for r in rows if r["chart_year"] == year and r["source"] == "songsofyore"]
    keep, prev = [], 0
    for r in mine:
        if not (prev < r["n"] <= prev + 5):
            break
        keep.append(r); prev = r["n"]
    rows = [r for r in rows if r["chart_year"] != year] + keep
    print(year, len(keep), "songs", file=sys.stderr)
json.dump(rows, open(sys.argv[1], "w"), ensure_ascii=False, indent=0)
