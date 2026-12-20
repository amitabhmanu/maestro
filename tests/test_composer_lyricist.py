"""Composer and lyricist canons: awards by role, names that hold another's, team records, Binaca by role."""

from types import SimpleNamespace

from conftest import ROOT
from test_popularity import _canon, ctx
from test_rafi_hamraaz import hamraaz, page

from maestro.crawl.fetcher import Page
from maestro.crawl.runner import ExtractContext, load_extractor
from maestro.extractors import binaca, filmfare, hindigeetmala_binaca
from maestro.popularity import credits_maestro, names_maestro, score_canon

MUSIC_DIRECTOR = """
<h2>Winners and nominees</h2><h3>1950s</h3>
<table class="wikitable"><tr><th>Year</th><th>Photos of winners</th><th>Music Director</th><th>Film</th></tr>
<tr><th rowspan="2">1954 <small>(1st)</small></th><td rowspan="2"></td><td><b>Naushad Ali</b> ‡</td><td><b><i>Baiju Bawra</i> (for the song "Tu Ganga Ki Mauj")</b></td></tr>
<tr><td>Rajesh Roshan</td><td>Some Film</td></tr>
<tr><th>1964 <small>(11th)</small></th><td></td><td><b>Roshan</b> ‡</td><td><b><i>Taj Mahal</i></b></td></tr>
</table>
"""

LYRICIST = """
<h2>Winners and nominees</h2><h3>1960s</h3>
<table class="wikitable"><tr><th>Year</th><th>Photos of winners</th><th>Lyricist</th><th>Song</th><th>Film</th><th>Ref.</th></tr>
<tr><th rowspan="2">1964 <small>(11th)</small></th><td rowspan="2"></td><td><b>Sahir Ludhianvi</b> †</td><td><b>"Jo Waada Kiya"</b></td><td><i><b>Taj Mahal</b></i></td><td></td></tr>
<tr><td>Sahir Ludhianvi</td><td>"Chalo Ek Bar Phir Se"</td><td>Gumrah</td><td></td></tr>
</table>
"""


def test_filmfare_reads_music_director_and_lyricist_pages():
    md = filmfare.parse(MUSIC_DIRECTOR)
    assert [(r["person"], r["song"], r["film"], r["won"]) for r in md] == [
        ("Naushad Ali", "Tu Ganga Ki Mauj", "Baiju Bawra", True), ("Rajesh Roshan", None, "Some Film", False),
        ("Roshan", None, "Taj Mahal", True)]
    ly = filmfare.parse(LYRICIST)
    assert [(r["person"], r["song"], r["won"]) for r in ly] == [
        ("Sahir Ludhianvi", "Jo Waada Kiya", True), ("Sahir Ludhianvi", "Chalo Ek Bar Phir Se", False)]
    assert filmfare.award_name("https://en.wikipedia.org/wiki/Filmfare_Award_for_Best_Lyricist") == "Best Lyricist"
    assert filmfare.award_name("https://en.wikipedia.org/wiki/Filmfare_Award_for_Best_Music_Director") == "Best Music Director"


def _as_composer(s, name="Roshan", not_names=("Rajesh Roshan",)):
    ident = s.pack.data["identity"]
    ident.update(name=name, variants=[], not_names=list(not_names))
    s.pack.data["roles"].update(primary="composer", in_scope=["composer"])


def test_not_names_keep_another_person_out(store_for):
    s = store_for("rafi")
    _as_composer(s)
    assert names_maestro(s, "Roshan") and names_maestro(s, "Rajesh Roshan, Roshan")
    assert not names_maestro(s, "Rajesh Roshan")
    assert credits_maestro(s, {"singer": "Lata Mangeshkar", "composer": ["Roshan"]}) is True
    assert credits_maestro(s, {"singer": "Roshan", "composer": ["Rajesh Roshan"]}) is False
    assert credits_maestro(s, {"singer": "Roshan"}) is None  # the row names no composer
    _as_composer(s, "Ravi", ("Ravi Shankar",))
    s.pack.data["identity"]["variants"] = ["Ravi Shankar Sharma"]
    assert names_maestro(s, "Ravi Shankar Sharma") and not names_maestro(s, "Pandit Ravi Shankar")


def test_music_director_award_for_a_whole_score_is_film_evidence(store_for):
    s = store_for("rafi")
    _as_composer(s)
    c = SimpleNamespace(store=s, raw_page_id=None,
                        page=SimpleNamespace(url="https://en.wikipedia.org/wiki/Filmfare_Award_for_Best_Music_Director",
                                             text=MUSIC_DIRECTOR))
    filmfare.extract(c)
    vals = [r["value"] for r in s.conn.execute("SELECT value FROM claim WHERE field = 'mention' ORDER BY id")]
    assert [(v["title"], v.get("kind")) for v in vals] == [("Taj Mahal", "container")]
    res = score_canon(s)
    assert not res["unmatched_mentions"]  # film-level evidence is not a missing song


BINACA_ROW = """<tr itemprop="track"><td><span class="song">{rank}</span></td><td><a itemprop="url"><span itemprop="name">{title}</span></a>
<a href="/singer/lata.php">Lata Mangeshkar</a> <a href="/music_director/{md}.php">{mdname}</a>
<a href="/movie/{fk}.php"><span itemprop="name">{film}</span> (1957)</a></td></tr></table></td></tr>"""


def test_binaca_by_role_and_unchecked_lyricist_rows(store_for):
    page_html = "Annual List for Year 1957" + "".join([
        BINACA_ROW.format(rank=1, title="Jinhen Naaz Hai Hind Par", md="s_d_burman", mdname="S D Burman", fk="pyaasa", film="Pyaasa"),
        BINACA_ROW.format(rank=2, title="Some Other Hit", md="naushad", mdname="Naushad", fk="mother_india", film="Mother India")])
    s = store_for("rafi")
    roles = dict(s.pack.data["roles"])
    _as_composer(s, "S D Burman", ())
    hit, side, plain, f = _canon(s)
    c = SimpleNamespace(store=s, raw_page_id=None, page=SimpleNamespace(
        url="https://www.hindigeetmala.net/geetmala/binaca_geetmala_1957.php?page=2", text=page_html), enqueue=lambda *a, **k: None)
    hindigeetmala_binaca.extract(c)
    titles = [r["value"]["title"] for r in s.conn.execute("SELECT value FROM claim WHERE field = 'mention'")]
    assert titles == ["Jinhen Naaz Hai Hind Par"]
    # A lyricist: the list names no lyricists, so every row is kept unchecked and only matches count.
    s.conn.execute("DELETE FROM claim WHERE field = 'mention'")
    s.pack.data["roles"].update(primary="lyricist", in_scope=["lyricist"])
    hindigeetmala_binaca.extract(c)
    s.pack.data["roles"] = roles  # the test canon's songs credit the maestro as singer
    vals = [r["value"] for r in s.conn.execute("SELECT value FROM claim WHERE field = 'mention' ORDER BY id")]
    assert [v["title"] for v in vals] == ["Jinhen Naaz Hai Hind Par", "Some Other Hit"] and all(v["role_unchecked"] for v in vals)
    res = score_canon(s)
    assert "binaca_geetmala" in {e.signal for e in res["units"][hit].evidence}
    assert not res["unmatched_mentions"]


def test_wikipedia_binaca_reads_the_maestros_role():
    rows = binaca.parse("""<table class="wikitable"><tr><th>Year</th><th>Song</th><th>Film</th><th>Music director</th>
        <th>Lyricist</th><th>Singer(s)</th></tr><tr><td>1957</td><td>"Jinhen Naaz"</td><td>Pyaasa</td><td>S D Burman</td>
        <td>Sahir Ludhianvi</td><td>Mohammed Rafi</td></tr></table>""")
    assert rows[0]["composers"] == "S D Burman" and rows[0]["lyricists"] == "Sahir Ludhianvi"


def test_other_maestro_records_are_crawled_from_the_main_page(store_for):
    s = store_for("rafi")
    s.pack.data["identity"]["ids"]["hfgk"] = ["4357", "11539"]
    raw = s.record_raw_page("u", 200, "x", "p")
    hamraaz.extract(ExtractContext(s, {}, page("person.html", hamraaz.BASE + "person.php?id=4357"), raw))
    urls = [r["url"] for r in s.query_graph("SELECT url FROM job ORDER BY id")]
    assert hamraaz.BASE + "person.php?id=11539" in urls


def test_hindigeetmala_other_names_are_read_from_the_main_page(store_for):
    hgm = load_extractor(ROOT / "maestros" / "rafi", "hindigeetmala")
    s = store_for("rafi")
    s.pack.data["identity"]["ids"]["hindigeetmala"] = ["mohammed_rafi", "md_rafi"]
    s.conn.execute("DELETE FROM job")
    url = "https://www.hindigeetmala.net/singer/mohammed_rafi.php"
    fix = ROOT / "tests" / "fixtures" / "hindigeetmala"
    raw = s.record_raw_page(url, 200, "x", "p")
    hgm.extract(ExtractContext(s, {"purpose": "spine"}, Page(url=url, status=200, body=(fix / "page1.html").read_bytes(),
                                                              sha256="x", path=fix), raw))
    urls = [r["url"] for r in s.conn.execute("SELECT url FROM job ORDER BY id")]
    assert "https://www.hindigeetmala.net/singer/md_rafi.php" in urls
