"""A work-level canon (a lyricist's songs) placed in films: Wikipedia song articles, the Academy's song
nominations, and `maestro-films place` against a film register; then one song across two films."""

from types import SimpleNamespace

from maestro.completeness import load_units
from maestro.extractors import oscar_songs, wikipedia_song_articles as wsa
from maestro.films import place_canon
from maestro.resolve import Groups, resolve

W = "https://en.wikipedia.org/wiki/"


def _ctx(store, url, text):
    queued = []
    page = SimpleNamespace(url=url, text=text)
    return SimpleNamespace(store=store, page=page, raw_page_id=None, options={}, job={"purpose": "spine"},
                           enqueue=lambda *a, **k: queued.append(a) or {}), queued


def _article(lead, box=""):
    return (f'<html><body><h1>Song</h1><div class="mw-parser-output"><table class="infobox">{box}</table>'
            f"<p>{lead}</p></div></body></html>")


MOON = _article(
    '"<b>Moon River</b>" is a song composed by <a href="https://en.wikipedia.org/wiki/Henry_Mancini">Henry Mancini</a> '
    'with lyrics by <a href="https://en.wikipedia.org/wiki/Johnny_Mercer">Johnny Mercer</a>. It was first performed '
    'in the 1961 film <i><a href="https://en.wikipedia.org/wiki/Breakfast_at_Tiffany%27s_(film)">Breakfast at '
    "Tiffany's</a></i>.",
    "<tr><th>Released</th><td>September 1961</td></tr><tr><th>Composer</th><td>Henry Mancini</td></tr>"
    "<tr><th>Lyricist</th><td>Johnny Mercer</td></tr>")


def test_song_article_film_stage_and_genre_link():
    got = wsa.parse_article(MOON)
    assert got["title"] == "Moon River" and got["year"] == 1961
    assert got["film"] == {"title": "Breakfast at Tiffany's", "article": "Breakfast_at_Tiffany's_(film)", "year": 1961}
    assert {"role": "lyricist", "name": "Johnny Mercer"} in got["credits"]
    stage = wsa.parse_article(_article(
        '"<b>Come Rain or Come Shine</b>" is a song from the Broadway musical <i><a href="/wiki/St._Louis_Woman">'
        "St. Louis Woman</a></i>, with music by Harold Arlen and lyrics by Johnny Mercer, written in 1946."))
    assert stage["film"] is None and stage["stage"]["title"] == "St. Louis Woman"
    genre = wsa.parse_article(_article(
        '"<b>Lazybones</b>" is a 1933 song; it was later heard in a 1950s film, a <a href="/wiki/Comedy_film">'
        "comedy film</a> of the day, among many others."))
    assert genre["film"] is None
    cat = wsa.parse_category('<div id="mw-pages"><ul><li><a href="/wiki/Moon_River" title="Moon River">Moon River</a>'
                             '</li><li><a href="/wiki/List_of_songs_x" title="L">L</a></li></ul></div>'
                             '<div class="printfooter"></div>')
    assert cat == {"members": ["Moon_River"], "next": None}


OSCARS = """<html><body><h2>1960s</h2><table class="wikitable"><tr><th>Year</th><th>Film</th><th>Song</th>
<th>Nominees</th></tr>
<tr><td>1961 (34th)</td><td><b><a href="https://en.wikipedia.org/wiki/Breakfast_at_Tiffany%27s_(film)">Breakfast at
Tiffany's</a></b></td><td><b>"Moon River"</b></td><td><b>Henry Mancini (music); Johnny Mercer (lyrics)</b></td></tr>
<tr><td>1960 (33rd)</td><td><a href="https://en.wikipedia.org/wiki/The_Facts_of_Life_(film)">The Facts of Life</a>
</td><td>"The Facts of Life"</td><td>Johnny Mercer (music &amp; lyrics)</td></tr>
<tr><td>1960 (33rd)</td><td>The Alamo</td><td>"The Green Leaves of Summer"</td>
<td>Dimitri Tiomkin (music); Paul Francis Webster (lyrics)</td></tr></table></body></html>"""


def test_oscar_rows_and_units(store_for):
    rows = oscar_songs.parse(OSCARS)
    assert [(r["year"], r["song"], r["won"]) for r in rows] == [
        (1961, "Moon River", True), (1960, "The Facts of Life", False), (1960, "The Green Leaves of Summer", False)]
    assert rows[1]["nominees"] == [{"name": "Johnny Mercer", "role": "songwriter"}]
    s = store_for("johnny-mercer")
    ctx, _ = _ctx(s, W + "Academy_Award_for_Best_Original_Song", OSCARS)
    oscar_songs.extract(ctx)
    units = load_units(s)
    assert sorted((u.tier, sorted(u.credits)) for u in units.values()) == [
        ("A", ["composer", "lyricist"]), ("A", ["lyricist"])]
    mentions = s.conn.execute("SELECT value FROM claim WHERE field = 'mention'").fetchall()
    assert sorted(m["value"]["award"] for m in mentions) == ["nominated", "won"]


def _register(store_for):
    r = store_for("hollywood-films")

    def film(qid, title, year, songs):
        fid = r.find_or_create_by_xref("container", "wikidata", qid, title)
        for f, v in (("title", title), ("year", year), ("wikidata", qid)):
            r.upsert_claim(fid, f, value=v, source_id="wikidata")
        for n, (t, credits) in enumerate(songs, 1):
            sid = r.find_or_create_by_xref("song", "wikipedia", f"{qid}#{n}", t)
            r.upsert_claim(sid, "title", value=t, source_id="wikipedia")
            r.upsert_claim(sid, "part_of", value={"position": n}, ref_entity_id=fid, source_id="wikipedia")
            for role, name in credits:
                r.upsert_claim(sid, "credit_unlinked", value={"role": role, "name": name}, source_id="wikipedia")
        return fid

    film("Q1", "Blues in the Night", 1941, [("Blues in the Night", [("lyricist", "Johnny Mercer")]),
                                             ("Says Who, Says You, Says I", [])])
    film("Q2", "You Were Never Lovelier", 1942, [("Dearly Beloved", []), ("I'm Old Fashioned", []), ("Finale", [])])
    film("Q3", "Lady Gangster", 1942, [("Blues in the Night", [("composer", "Harold Arlen")])])
    film("Q4", "Rosemary's Baby", 1968, [("Dream", [])])
    film("Q5", "Bride of the Regiment", 1930, [("Finale", [])])
    return r


def test_place_canon_in_register_films(store_for, tmp_path):
    reg = _register(store_for)
    c = store_for("johnny-mercer")
    me = c.maestro_entity()
    for t in ("Dearly Beloved", "I'm Old Fashioned", "Dream", "Finale", "Says Who, Says You, Says I"):
        u = c.find_or_create_by_xref("work", "musicbrainz", f"work:{t}", t)
        c.upsert_claim(u, "title", value=t, source_id="musicbrainz")
        c.upsert_claim(u, "credit", value={"role": "lyricist"}, ref_entity_id=me, source_id="musicbrainz")
    u = c.find_or_create_by_xref("work", "musicbrainz", "work:blues", "Blues in the Night")
    c.upsert_claim(u, "credit", value={"role": "lyricist"}, ref_entity_id=me, source_id="musicbrainz")
    c.upsert_claim(u, "credit_unlinked", value={"role": "composer", "name": "Harold Arlen"}, source_id="musicbrainz")
    got = place_canon(reg, c, "hollywood_films", tmp_path)
    # credited in its film; two canon titles make You Were Never Lovelier his film; "Finale" never by title;
    # Lady Gangster's "Blues in the Night" is the 1941 song again; Rosemary's Baby's "Dream" waits for review.
    assert got["credited"] == 1 and got["title in the maestro's film"] == 3 and got["reused"] == 1
    assert got["possible"] == 1 and "Rosemary" in (tmp_path / "possible-placements.csv").read_text()
    resolve(c)
    units = load_units(c, Groups(c))
    placed = {u.id: u for u in units.values() if u.container is not None}
    assert len(placed) == 4 and all(u.tier == "A" for u in placed.values())
    assert len(units) == 6  # the floating works merged into their film songs; "Dream" and "Finale" stay unplaced
    # The user accepts the possible one: placed with basis "user".
    again = place_canon(reg, c, "hollywood_films", None, {("Rosemary's Baby", 1968, "Dream")})
    assert again["user"] == 1 and again["possible"] == 0
