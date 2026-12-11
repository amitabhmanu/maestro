"""Ragas: the core Wikipedia raga list extractor for a maestro canon, the raga table and the snapshot's styles."""

from conftest import ROOT
from test_resolve import film, song

from maestro.crawl.fetcher import Page
from maestro.crawl.runner import ExtractContext, load_extractor
from maestro.explore import snapshot
from maestro.styles import Names, add_style, load_table

TABLE = ROOT / "maestros" / "hindi-films" / "lexicon" / "ragas.tsv"
SEED = "https://en.wikipedia.org/wiki/List_of_film_songs_based_on_ragas"
PAGE = """<table class="wikitable"><tr><th>Rāg</th><th>Song</th><th>Film</th><th>Music composer</th>
<th>Singer(s)</th><th>Lang</th></tr>
<tr><td>Darbari Kanada</td><td>"O Duniya Ke Rakhwale"</td><td><a href="/wiki/Baiju_Bawra_(film)">Baiju Bawra</a></td><td>Naushad</td><td>Mohammed Rafi</td><td>Hindi</td></tr>
<tr><td>Yaman / Kalyani (raga)</td><td>"Chaudhvin Ka Chand Ho"</td><td><a href="/wiki/Chaudhvin_Ka_Chand_(1960_film)">Chaudhvin Ka Chand</a></td><td>Ravi</td><td>Mohammad Rafi</td><td>Hindi</td></tr>
<tr><td>Bhairavi</td><td>"Tute Na Dil"</td><td><a href="/wiki/Andaz_(1949_film)">Andaz</a></td><td>Naushad</td><td>Mukesh</td><td>Hindi</td></tr>
<tr><td>Malkauns</td><td>"Man Tadpat Hari Darshan Ko Aaj"</td><td><a href="/wiki/Baiju_Bawra_(film)">Baiju Bawra</a></td><td>Naushad</td><td>Mohammed Rafi</td><td>Hindi</td></tr>
<tr><td>Kalyani</td><td>Something</td><td>X</td><td>Y</td><td>Mohammed Rafi</td><td>Telugu</td></tr>
</table>"""


def _values(s, eid, field):
    return [r["value"] for r in s.conn.execute(
        "SELECT value FROM claim WHERE entity_id = %s AND field = %s AND status = 'active' ORDER BY id", (eid, field))]


def test_parse_reads_singers_year_and_hindi_rows_only():
    wr = load_extractor(ROOT / "maestros" / "rafi", "wikipedia_ragas")
    rows = wr.parse(PAGE)
    assert [r["film"] for r in rows] == ["Baiju Bawra", "Chaudhvin Ka Chand", "Andaz", "Baiju Bawra"]
    assert rows[1]["year"] == 1960 and rows[0]["year"] is None and rows[1]["song"] == "Chaudhvin Ka Chand Ho"
    assert wr.sung_by(rows[1], ["Mohammed Rafi", "Mohammad Rafi"]) and not wr.sung_by(rows[2], ["Mohammed Rafi"])
    assert not wr.sung_by({"singers": "Hemlata (singer)"}, ["Lata Mangeshkar", "Lataji"])


def test_extract_adds_ragas_only_and_lists_gaps(store_for):
    s = store_for("rafi")
    wr = load_extractor(s.pack.path.parent, "wikipedia_ragas")
    baiju = film(s, "hfgk_online", "200", "Baiju Bawra", 1952)
    duniya = song(s, "hfgk_online", "201", "O Duniya Ke Rakhwale, Sun Dard Bhare Mere Nale", baiju)
    chand = film(s, "hfgk_online", "100", "Chaudhvin Ka Chand", 1960)
    cka = song(s, "hfgk_online", "101", "Chaudhvin Ka Chand Ho Ya Aaftab Ho", chand)
    raw = s.record_raw_page(SEED, 200, "x", "p")
    ctx = ExtractContext(s, {"purpose": "enrich"}, Page(url=SEED, status=200, body=PAGE.encode(), sha256="x", path=None), raw)
    wr.extract(ctx)
    wr.extract(ctx)                                          # read whole again: gaps are not kept twice
    assert _values(s, duniya, "raga") == ["Darbari Kanada"] and _values(s, cka, "raga") == ["Yaman / Kalyani (raga)"]
    assert not s.conn.execute("SELECT 1 FROM claim WHERE source_id = 'wikipedia_ragas' AND field IN "
                              "('title', 'xref', 'credit', 'part_of', 'tier')").fetchall()   # no lineage
    gaps = _values(s, s.maestro_entity(), "listing_gap")
    assert [(g["title"], g["reason"], g["raga"]) for g in gaps] == [("Man Tadpat Hari Darshan Ko Aaj", "song_not_in_film", "Malkauns")]


def test_names_read_the_table_out_of_source_labels():
    n = Names(load_table(TABLE))
    assert n.names("Yaman / Kalyani (raga)") == ["Yaman"] and n.names("Yaman Kalyan") == ["Yaman"]
    assert n.names("Charukesi") == ["Charukeshi"] and n.names("Desh or Des") == ["Desh"]
    assert n.names("Pahadi [circular reference]") == ["Pahadi"] and n.names("(Alaiya) Bilawal") == ["Bilawal"]
    assert n.names("Sohni / Hamsanandi & Bahar") == ["Sohni", "Bahar"]
    assert n.names("Bhāgeshri (Carnatic) Bageshri (Hindustani)") == ["Bageshri"]
    assert n.names("Bheem / Gavati") == ["Bheem"]           # unknown to the table: kept as written


def test_add_style_statuses_sources_and_disputes():
    pack = {"taxonomies": {"style": "raga"}, "lexicon": {"styles": "ragas.tsv"}}
    snap = {"units": [
        {"id": 1, "raga": ["Charukeshi", "Charukesi"], "raga_src": {"Charukeshi": ["hindigeetmala"], "Charukesi": ["wikipedia_ragas"]}},
        {"id": 2, "raga": ["Darbari", "Adana"], "raga_src": {"Darbari": ["hindigeetmala"], "Adana": ["wikipedia_ragas"]}},
        {"id": 3, "raga": ["Darbari", "Adana"], "raga_src": {"Darbari": ["hindigeetmala"], "Adana": ["user"]}},
        {"id": 4, "raga": ["Pilu"]},                          # a snapshot written before sources were kept
        {"id": 5},
    ]}
    add_style(snap, pack, TABLE.parent)
    u = {x["id"]: x for x in snap["units"]}
    assert u[1]["styles"] == [{"n": "Charukeshi", "src": ["hindigeetmala", "wikipedia_ragas"], "as": ["Charukesi"], "st": "sourced"}]
    assert "style_disputed" not in u[1]
    assert u[2]["style_disputed"] and {e["n"] for e in u[2]["styles"]} == {"Darbari", "Adana"}
    assert u[3]["styles"][0] == {"n": "Adana", "src": ["user"], "st": "confirmed"} and "style_disputed" not in u[3]
    assert u[4]["styles"][0]["src"] == ["unrecorded"] and "styles" not in u[5]
    st = snap["style"]
    assert st["taxonomy"] == "raga" and st["units"] == 4 and st["disputed"] == 1
    assert st["table"]["Darbari"]["time"] == "n3" and st["table"]["Pilu"]["light"] is True
    assert st["by_status"] == {"sourced": 3, "confirmed": 1}
    add_style(snap, pack, TABLE.parent)                       # again (--relink): same result, sources kept
    assert snap["units"][0]["styles"][0]["src"] == ["hindigeetmala", "wikipedia_ragas"]
    assert add_style({"units": []}, {}, None) == {"units": []}


def test_snapshot_keeps_each_ragas_source(store_for):
    s = store_for("rafi")
    f = film(s, "hfgk_online", "10", "Mela", 1948)
    a = song(s, "hfgk_online", "100", "Ye Zindagi Ke Mele", f)
    s.upsert_claim(a, "title", value="Ye Zindagi Ke Mele", source_id="hfgk_online")
    s.upsert_claim(a, "raga", value="Pahadi", source_id="hindigeetmala")
    s.upsert_claim(a, "raga", value="Pahadi [circular reference]", source_id="wikipedia_ragas")
    snap = snapshot(s)
    u = next(x for x in snap["units"] if x["id"] == a)
    assert u["styles"] == [{"n": "Pahadi", "src": ["hindigeetmala", "wikipedia_ragas"], "as": ["Pahadi [circular reference]"], "st": "sourced"}]
    assert snap["style"]["taxonomy"] == "raga" and snap["style"]["table"]["Pahadi"]["light"] is True


SOY = """<html><head><title>Film songs based on classical ragas (10) – Bihag and its family | Songs of Yore</title></head>
<body><div class="entry-content" itemprop="text"><p>I present a few songs in Bihag, along with Maru Bihag and Nat Bihag.</p>
<p>1. Tere sur aur mere geet by Lata Mangeshkar from Goonj Uthi Shehnaai (1959), music Vasant Desai</p>
<p>This is the iconic song of Bihag. It is purely incidental that Hemant also sang that year.</p>
<p>2. Tum to pyar ho by Mohammad Rafi and Lata Mangeshkar from Sehra (1963), music Ramlal</p>
<p>We now shift to Maru Bihag – a more popular variant of Bihag.</p>
<p>3. Payal wali dekhna by Kishore Kumar from Ek Raaz (1963), music Chitragupta</p>
<p>A mention in passing of raga Nand. It is close to Bihag. Chandrakantha.com lists only one song in this raga:</p>
<p>4. Tu jahan jahan chalega by Lata Mangeshkar from Mera Saaya (1966), music Madan Mohan</p>
<p>The next two songs are based on the raag Bhairavi.</p>
<p>5. Song five by Lata Mangeshkar from Film Five (1960)</p>
<p>6. Song six by Lata Mangeshkar from Film Six (1961)</p>
<p>A classical piece by Hemant Kumar, too: Desh</p>
<p>7. Song seven by Lata Mangeshkar from Film Seven (1962)</p>
<p>Categories Bihag and its family, Guest Authors</p></div><div id="comments"></div></body></html>"""


def test_mentions_read_ragas_out_of_prose():
    n = Names(load_table(TABLE))
    found = [(name, said) for _, name, said in n.mentions(
        "We now shift to Maru-Bihag, not Bihag. Hemant Kumar sang it; raga Hemant is rare. Khamaj, too. "
        "O sajna barkha bahar aayee. Another one in Dev Gandhar")]
    assert found == [("Maru Bihag", "Maru-Bihag"), ("Bihag", "Bihag"), ("Hemant", "Hemant"), ("Devgandhari", "Dev Gandhar")]


def test_songsofyore_reads_each_songs_raga():
    from maestro.extractors.songsofyore import ragas

    got = [(s["title"], s["raga"]) for s in ragas(SOY, Names(load_table(TABLE)))]
    assert got == [("Tere sur aur mere geet", "Bihag"), ("Tum to pyar ho", "Maru Bihag"),
                   ("Payal wali dekhna", "Maru Bihag"),       # the section goes on
                   ("Tu jahan jahan chalega", "Nand"),        # "only one song in this raga:"
                   ("Song five", "Bhairavi"), ("Song six", "Bhairavi"),   # "the next two songs"
                   ("Song seven", "Bhairavi")]                # a classical piece is not about the song


def test_songsofyore_line_raga_and_intro():
    from maestro.extractors.songsofyore import ragas

    page = SOY.replace("Bihag and its family", "Rafi").replace(
        "1. Tere sur aur mere geet by", "1. Tere sur aur mere geet, in Malkauns from Baiju (1952) by").replace(
        "This is the iconic song of Bihag.", "So I post links to the songs of Rafi in Gara:")
    got = {s["title"]: s["raga"] for s in ragas(page, Names(load_table(TABLE)))}
    assert got["Tere sur aur mere geet"] == "Malkauns" and got["Tum to pyar ho"] == "Maru Bihag"


def test_confirm_records_the_users_raga(store_for):
    from maestro.styles import confirm, disputed

    s = store_for("rafi")
    f = film(s, "hfgk_online", "10", "Anpadh", 1962)
    a = song(s, "hfgk_online", "100", "Aap Ki Nazron Ne Samjha", f)
    s.upsert_claim(a, "raga", value="Darbari", source_id="hindigeetmala")
    s.upsert_claim(a, "raga", value="Adana", source_id="wikipedia_ragas")
    snap = snapshot(s)
    assert [u["id"] for u in disputed(snap)] == [a]
    confirm(s, a, "Darbari")
    confirm(s, a, "Adana")                                    # changed my mind: the first answer is superseded
    assert _values(s, a, "raga") == ["Darbari", "Adana", "Adana"]
    snap = snapshot(s)
    u = next(x for x in snap["units"] if x["id"] == a)
    assert u["styles"][0] == {"n": "Adana", "src": ["wikipedia_ragas", "user"], "st": "confirmed"} and not disputed(snap)


def test_songsofyore_ragas_only_for_the_maestros_songs(store_for):
    s = store_for("lata")
    f = film(s, "hfgk_online", "10", "Bazaar", 1982)
    a = song(s, "hfgk_online", "100", "Karoge Yaad To", f)
    page = ("<title>Khayyam at the Mountain Peak (1): Songs on Pahadi | Songs of Yore</title>"
            '<div class="entry-content">\n<p>1. Karoge yaad to har baat yaad ayegi from Bazaar (1982)</p></div>'
            "<p>Categories Pahadi</p>")
    raw = s.record_raw_page("https://www.songsofyore.com/x/", 200, "x", "p")
    from maestro.extractors import songsofyore
    ctx = ExtractContext(s, {"purpose": "enrich"}, Page(url="https://www.songsofyore.com/x/", status=200,
                                                        body=page.encode(), sha256="x", path=None), raw)
    songsofyore._add_ragas(ctx, "songsofyore")
    assert _values(s, a, "raga") == []                       # no singer named, and the post is not about Lata
    ctx.page = Page(url=ctx.page.url, status=200, sha256="y", path=None,
                    body=page.replace("Khayyam at", "Lata Mangeshkar at").encode())
    songsofyore._add_ragas(ctx, "songsofyore")
    assert _values(s, a, "raga") == ["Pahadi"]
