"""Wikipedia's Filmfare Award pages: the maestro's wins and nominations.

Seeds (robots.txt allows /wiki/ pages):
- https://en.wikipedia.org/wiki/Filmfare_Award_for_Best_Male_Playback_Singer (or Female) for a singer,
- https://en.wikipedia.org/wiki/Filmfare_Award_for_Best_Lyricist for a lyricist,
- https://en.wikipedia.org/wiki/Filmfare_Award_for_Best_Music_Director for a music director.

The "Winners and nominees" tables list year, person, song (playback and lyricist pages) and film per
row; the winner's row is in bold (and marked with a dagger). A row naming the maestro becomes a
`filmfare` mention, strength 2 for a win and 1 for a nomination. The music director award is for a
film's whole score: a row that names a song ('Taxi Driver (for the song "Jaaye To Jaayen Kahan")')
is a mention of that song; any other row is a film-level mention (`kind: container`), kept as
evidence about the film and never spread over its songs, so a quiet song of an award-winning score
can still be a rare gem.
"""
from __future__ import annotations

import re

from maestro.popularity import names_maestro, record_mention
from maestro.wikitable import read_tables

SOURCE = "wikipedia"
PERSON_COLUMNS = ("singer", "lyricist", "music director", "composer")
FOR_SONG = re.compile(r"""\(\s*for\s+the\s+songs?\s+["“]([^"”]+)["”].*?\)""", re.I)


def parse(page: str) -> list[dict]:
    out = []
    for t in read_tables(page):
        if not t.headings or t.headings[0] != "Winners and nominees":
            continue
        heads = [h.lower() for h in t.header_texts()]
        who = next((h for h in PERSON_COLUMNS if h in heads), None)
        if not who or not {"year", "film"} <= set(heads):
            continue
        i = {h: heads.index(h) for h in ("year", who, "film", "song") if h in heads}
        for row in t.body():
            if len(row) <= max(i.values()):
                continue
            m = re.match(r"(\d{4})", row[i["year"]].text)
            person_cell = row[i[who]]
            film = row[i["film"]].text.strip()
            if "song" in i:
                song = row[i["song"]].text.strip().strip('"“”').strip()
                if not song or row[i["song"]].text == person_cell.text:
                    continue  # a note spanning the row ("Award won by a female singer")
            else:
                found = FOR_SONG.search(film)
                song = found.group(1).strip() if found else None
                film = FOR_SONG.sub("", film).strip()
            if not m or not film:
                continue
            person = re.sub(r"[‡†*]", "", person_cell.text).strip()
            won = person_cell.bold or bool(re.search(r"[‡†]", person_cell.text))
            out.append({"year": int(m.group(1)), "person": person, "role": who, "song": song,
                        "film": film, "won": won})
    return out


def award_name(url: str) -> str:
    """The award the page is about, from its address."""
    for key, name in (("_Female_", "Best Female Playback"), ("_Male_", "Best Male Playback"),
                      ("_Lyricist", "Best Lyricist"), ("_Music_Director", "Best Music Director")):
        if key in url or key.replace("_", " ") in url:
            return name
    return "Best Playback"


def extract(ctx) -> None:
    award = award_name(ctx.page.url)
    for r in parse(ctx.page.text):
        if not names_maestro(ctx.store, r["person"]):
            continue
        what = "won" if r["won"] else "nominated"
        note = f"Filmfare {award}, {what} ({r['year']})"
        # The award year is the ceremony's; the film is from the year before.
        if r["song"]:
            record_mention(ctx, SOURCE, "filmfare", r["song"], strength=2 if r["won"] else 1, year=r["year"] - 1,
                           container=r["film"], note=note, extractor="filmfare", award_year=r["year"], won=r["won"])
        else:
            record_mention(ctx, SOURCE, "filmfare", r["film"], strength=2 if r["won"] else 1, year=r["year"] - 1,
                           note=note, extractor="filmfare", award_year=r["year"], won=r["won"], kind="container")
