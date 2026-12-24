"""Popularity and gem scoring: table reading, popularity extractors, mention matching, scores, gems."""

import importlib.util
import json

import pytest
from types import SimpleNamespace

from maestro.explore import snapshot
from maestro.popularity import _rank_scores, names_maestro, record_mention, score_canon, unit_summary
from maestro.wikitable import read_tables
from test_resolve import film, person, song

from conftest import ROOT


def load(slug, name):
    path = ROOT / "maestros" / slug / "extractors" / f"{name}.py"
    if not path.exists():
        path = ROOT / "src" / "maestro" / "extractors" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"t_{slug}_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SINGLES = """
<h2 id="Singles">Singles</h2><h3 id="1940s">1940s</h3>
<table class="wikitable"><tbody>
<tr><th rowspan="2">Year</th><th rowspan="2">Single (A-side, B-side)</th><th colspan="2">Peak chart positions</th><th rowspan="2">Album</th></tr>
<tr><th>US Country<sup class="reference">[6]</sup></th><th>US</th></tr>
<tr><td rowspan="2">1948</td><td>"Bouquet of Roses" b/w "Texarkana Baby"</td><td>1</td><td>13</td><td rowspan="2">Non-album tracks</td></tr>
<tr><td>"Rockin' Alone" b/w "Prisoner's Song"</td><td>—</td><td>—</td></tr>
<tr><td colspan="5">"—" denotes releases that did not chart</td></tr>
</tbody></table>
<h2 id="Charted_B-sides">Charted B-sides</h2>
<table class="wikitable"><tr><th rowspan="2">Year</th><th rowspan="2">B-side</th><th colspan="2">Peak chart positions</th><th rowspan="2">A-side single</th></tr>
<tr><th>US Country</th><th>US</th></tr>
<tr><td>1948</td><td>"Texarkana Baby"</td><td>1</td><td>18</td><td>"Bouquet of Roses"</td></tr></table>
"""

FILMFARE = """
<h2>Winners and nominees</h2><h3>1960s</h3>
<table class="wikitable"><tr><th>Year</th><th>Photos of winners</th><th>Singer</th><th>Song</th><th>Film</th><th>Ref.</th></tr>
<tr><th rowspan="3">1961 <small>(8th)</small></th><td rowspan="3"></td><td><b>Mohammed Rafi</b> ‡</td><td><b>"Chaudhvin Ka Chand"</b></td><td><i><b>Chaudhvin Ka Chand</b></i></td><td></td></tr>
<tr><td colspan="3">Other nominees were female singers</td><td></td></tr>
<tr><td>Mukesh</td><td>"Some Song"</td><td>Some Film</td><td></td></tr>
</table>
"""


def ctx(store):
    return SimpleNamespace(store=store, raw_page_id=None, page=None)


def test_read_tables_expands_spans():
    t = [x for x in read_tables(SINGLES) if x.heading == "1940s"][0]
    assert t.headings == ["Singles", "1940s"]
    assert t.header_texts() == ["Year", "Single (A-side, B-side)", "Peak chart positions US Country",
                                "Peak chart positions US", "Album"]
    body = t.body()
    assert [c.text for c in body[1]] == ["1948", '"Rockin\' Alone" b/w "Prisoner\'s Song"', "—", "—", "Non-album tracks"]


def test_arnold_singles_parse():
    mod = load("eddy-arnold", "wikipedia_singles")
    rows = mod.parse(SINGLES)
    bouquet = next(r for r in rows if r["title"] == "Bouquet of Roses")
    assert bouquet["peaks"] == {"billboard_country": (1, "US Country"), "billboard_hot100": (13, "US")}
    assert bouquet["flip"] == "Texarkana Baby" and not bouquet["b_side"]
    assert next(r for r in rows if r["title"] == "Rockin' Alone")["peaks"] == {}
    tex = next(r for r in rows if r["title"] == "Texarkana Baby")
    assert tex["b_side"] and tex["peaks"]["billboard_hot100"] == (18, "US")


def test_filmfare_parse_and_maestro_names(store_for):
    mod = load("rafi", "filmfare")
    rows = mod.parse(FILMFARE)
    assert [(r["person"], r["song"], r["won"]) for r in rows] == [
        ("Mohammed Rafi", "Chaudhvin Ka Chand", True), ("Mukesh", "Some Song", False)]
    s = store_for("rafi")
    assert names_maestro(s, "Mohammad Rafi, Geeta Dutt") and not names_maestro(s, "Mukesh")


def test_rank_scores():
    r = _rank_scores({1: 10, 2: 5, 3: 5}, [1, 2, 3, 4])
    assert r[4] == 0 and r[1] == 0.875 and r[2] == r[3] == 0.5


def _canon(s):
    burman = person(s, "hfgk_online", "1", "S D Burman")
    other = person(s, "hfgk_online", "2", "Someone Else")
    hit_film = film(s, "hfgk_online", "10", "Pyaasa", 1957)
    s.upsert_claim(hit_film, "title", value="Pyaasa", source_id="hfgk_online")
    hit = song(s, "hfgk_online", "100", "Jinhen Naaz Hai Hind Par Vo Kahan Hain", hit_film, burman)
    side = song(s, "hfgk_online", "101", "Hum Aapki Aankhon Mein Is Dil Ko Basa Den", hit_film, burman)
    plain = [song(s, "hfgk_online", str(200 + i), f"Plain Song Number {i} Of The Canon", None, other) for i in range(30)]
    return hit, side, plain, hit_film


def test_mentions_match_and_score(store_for):
    s = store_for("rafi")
    hit, side, plain, f = _canon(s)
    c = ctx(s)
    record_mention(c, "wikipedia", "filmfare", "Jinhen Naaz Hai Hind Par", strength=2, year=1957,
                   container="Pyaasa", note="Filmfare, won")
    record_mention(c, "wikipedia", "binaca_geetmala", "Jinhen Naaz Hai Hind Par", strength=40, year=1957,
                   container="Pyaasa (film)", note="#1")
    record_mention(c, "wikipedia", "filmfare", "A Song Not In The Canon", strength=1, year=1960,
                   container="Unknown Film", note="nominated")
    record_mention(c, "wikipedia", "not_in_pack", "Jinhen Naaz Hai Hind Par", strength=1, note="x")
    s.upsert_claim(plain[0], "on_release", value="rel-1", source_id="musicbrainz")
    res = score_canon(s)
    u = res["units"]
    assert {e.signal for e in u[hit].evidence} == {"filmfare", "binaca_geetmala"}
    assert u[hit].popularity > u[plain[0]].popularity > u[plain[1]].popularity == 0
    assert res["unmatched_mentions"][0]["title"] == "A Song Not In The Canon"
    assert res["ignored_mentions"] == {"not_in_pack": 1}
    assert "youtube" in res["listed_without_data"]
    # Hit lists name 1 unit of 32: too thin to call anything forgotten, so no team or shadow gems.
    assert not res["gems"]["reach_known"] and not any(x.gem for x in u.values())
    summary = unit_summary(u[hit])
    assert summary["score"] > 80 and summary["evidence"][0]["source"] == "wikipedia"
    assert summary["reach"] == round(100 * u[hit].reach)  # the explorer map's popularity axis
    # Low popularity, the rule that makes a gem the user tags a rare gem in the explorer.
    assert summary["low"] is False and unit_summary(u[plain[0]])["low"] is True
    assert res["low_rule"]["low"] == sum(1 for x in u.values() if x.low)
    json.dumps(summary)


def test_gems_from_picks_and_shadow(store_for):
    s = store_for("rafi")
    hit, side, plain, f = _canon(s)
    c = ctx(s)
    # Deep enough hit lists: the hit plus one plain song charted (2 of 32 units).
    record_mention(c, "wikipedia", "binaca_geetmala", "Jinhen Naaz Hai Hind Par", strength=40, container="Pyaasa", note="#1")
    record_mention(c, "wikipedia", "binaca_geetmala", "Plain Song Number 3 Of The Canon", strength=5, note="#36")
    s.upsert_claim(plain[5], "pick", value=True, source_id="user", kind="decided")
    res = score_canon(s)
    u = res["units"]
    assert res["gems"]["reach_known"] and res["gems"]["hit_list_years"] == [1957, 1957]
    # A hit beside it makes a lead to listen to, not a gem: only experts and picks speak for quality.
    assert not u[side].gem and u[side].lead and any(r.startswith("sibling:") for r in u[side].lead_reasons)
    assert u[plain[5]].gem and u[plain[5]].gem_reasons[0] == "your pick"
    assert not u[hit].gem


GEM_LIST = "https://www.songsofyore.com/some-hidden-gems-of-mohammad-rafi-the-romantic-solos/"  # gem_list in the pack
BEST_OF = "https://www.songsofyore.com/rafis-best-songs-by-madan-mohan/"  # best_of in the pack


def test_gems_come_from_pure_gem_lists(store_for):
    s = store_for("rafi")
    hit, side, plain, f = _canon(s)
    other = person(s, "hfgk_online", "3", "A Third Composer")
    rare = song(s, "hfgk_online", "301", "Koi Sagar Dil Ko Behlata Nahin Ab", None, other)
    praised = song(s, "hfgk_online", "302", "Tasveer Banata Hoon Teri Khoon E Jigar Se", None, other)
    vetoed = song(s, "hfgk_online", "303", "Mujhe Duniya Walo Sharabi Na Samjho", None, other)
    # A bigger canon, so that a voice naming a few units is a choosy one.
    fillers = [song(s, "hfgk_online", str(1000 + i), f"Filler Song {i} Nobody Wrote About", None, other) for i in range(400)]
    c = ctx(s)

    def gem_list(title, url=GEM_LIST, expert="AV", **kw):
        record_mention(c, "songsofyore", "songsofyore", title, strength=1, note=f"{expert}: a list", expert=expert,
                       url=url, **kw)

    gem_list("Koi Sagar Dil Ko Behlata Nahin Ab")
    gem_list("Mujhe Duniya Walo Sharabi Na Samjho")
    s.upsert_claim(vetoed, "pick", value=False, source_id="user", kind="decided")
    for i in range(10):
        gem_list(f"Filler Song {i} Nobody Wrote About")
    gem_list("Tasveer Banata Hoon Teri Khoon E Jigar Se", url=BEST_OF, expert="AK")  # praise is not a gem claim
    gem_list("Filler Song 300 Nobody Wrote About", url="https://example.org/unclassified-list", expert="X")
    res = score_canon(s)
    u, lists = res["units"], res["gems"]["lists"]
    assert lists[GEM_LIST]["counts"] and lists[GEM_LIST]["purity"] == 1.0
    assert lists[BEST_OF]["intent"] == "best_of" and not lists[BEST_OF]["counts"]
    assert lists["https://example.org/unclassified-list"]["intent"] == "unclassified"
    assert u[rare].gem and u[rare].gem_reasons == ["AV: a list"]
    assert not u[praised].gem and not u[fillers[300]].gem
    assert u[vetoed].quality > 0.6 and not u[vetoed].gem  # the user said it is not a gem

    # A gem list that slips in hits fails its purity test, and then none of its units are gems.
    for title in ["Jinhen Naaz Hai Hind Par"] + [f"Plain Song Number {i} Of The Canon" for i in (11, 12)]:
        record_mention(c, "wikipedia", "binaca_geetmala", title, strength=30, note="#11")
        gem_list(title)
    res = score_canon(s)
    assert res["gems"]["lists"][GEM_LIST]["purity"] < 0.9 and not res["units"][rare].gem


def test_snapshot_carries_popularity(store_for):
    s = store_for("rafi")
    hit, side, plain, f = _canon(s)
    record_mention(ctx(s), "wikipedia", "filmfare", "Jinhen Naaz Hai Hind Par", strength=2, container="Pyaasa", note="won")
    snap = snapshot(s)
    units = {x["id"]: x for x in snap["units"]}
    assert units[hit]["pop"]["evidence"][0]["note"] == "won"
    assert "pop" not in units[plain[1]]
    assert snap["popularity"]["signals"]["filmfare"]["units"] == 1
    assert units[hit]["pop"]["low"] is False and "low_rule" in snap["popularity"]


def test_picks_from_explorer_tags(tmp_path):
    from maestro.popularity import explorer_tags
    f = tmp_path / "tags.json"
    f.write_text(json.dumps({"format": "maestro-gem-tags/1", "tags": [
        {"maestro": "rafi", "unit": 12, "title": "A"}, {"maestro": "eddy-arnold", "unit": 7, "title": "B"}]}))
    assert explorer_tags(str(f), "rafi") == [12]
    f.write_text("{}")
    with pytest.raises(SystemExit):
        explorer_tags(str(f), "rafi")


def test_wikidata_articles_parse():
    mod = load("rafi", "wikidata_articles")
    data = {"results": {"bindings": [
        {"item": {"value": "http://www.wikidata.org/entity/Q1"}, "en": {"value": "Song One"}, "links": {"value": "3"},
         "types": {"value": "http://www.wikidata.org/entity/Q7366"}},
        {"item": {"value": "http://www.wikidata.org/entity/Q2"}, "en": {"value": "A Film"}, "links": {"value": "9"},
         "year": {"value": "1960"}, "types": {"value": "http://www.wikidata.org/entity/Q11424"}}]}}
    items = {i["qid"]: i for i in mod.parse(data)}
    assert items["Q1"]["links"] == 3 and not items["Q1"]["container"]
    assert items["Q2"]["container"] and items["Q2"]["year"] == 1960


BINACA_PAGE = """<meta itemprop="name" content="Binaca Geetmala Annual List for Year 1977 - Page 1 of 5"/>
<a href="/geetmala/binaca_geetmala_1953.php">1953</a><a href="/geetmala/binaca_geetmala_1977.php?page=2">2</a>
<table class="w760">
<tr itemprop="track" itemscope itemtype="https://schema.org/MusicRecording"><td class="w760"><table class="b1"><tr><td rowspan="2"><a href="/song/x.htm"><img alt="x"></a><br><span class="song">2</span></td>
<td rowspan="2"><a href="/song/x.htm"  itemprop="url"><span itemprop="name">Shabaab Pe Main, Pardaa Hai Pardaa</span></a></td>
<td class="w150"><span itemprop="byArtist"><a itemprop="url" href="/singer/mohammed_rafi.php"><span itemprop="name">Mohammed Rafi</span></a></span></td>
<td class="w150"><span itemprop="byArtist"><a itemprop="url" href="/music_director/laxmikant_pyarelal.php"><span itemprop="name">Laxmikant Pyarelal</span></a></span></td>
<td class="w150"></td></tr>
<tr><td class="w150 bgee"><span itemprop="inAlbum"><a itemprop="url" href="/movie/amar_akbar_anthony_1977.htm"><span itemprop="name">Amar Akbar Anthony</span> (1977)</a></span></td>
<td></td><td></td></tr></table></td></tr>
</table>"""


def test_hindigeetmala_binaca_parse():
    d = load("rafi", "hindigeetmala_binaca").parse(BINACA_PAGE)
    assert d["year"] == 1977 and d["pages"] == [2] and d["years"] == [1953]
    assert d["songs"] == [{"rank": 2, "title": "Shabaab Pe Main, Pardaa Hai Pardaa", "singers": ["Mohammed Rafi"],
                           "composers": ["Laxmikant Pyarelal"], "film": "Amar Akbar Anthony", "film_year": 1977}]


def test_expert_post_lines():
    p = load("rafi", "songsofyore").parse_line
    assert p("1. Ishq deewana husn bhi ghayal – Sanghursh (1968) – Lyrics: Shakeel Badayuni")["film"] == "Sanghursh"
    assert p("2. Tasveer banata hun teri – Deewana – 1952 – Naushad – Shakeel Badayuni")["year"] == 1952
    assert p("3. Music Composer S Mohindar: Hazaaron rang badlega zamana from the film Shiri Farhad (1956), lyrics")["title"] \
        == "Hazaaron rang badlega zamana"
    assert p("4. Hue hum jinke liye barbaad from Deedar (1951), lyrics Shakeel Badayuni")["film"] == "Deedar"
    assert p("5. 1946 – Kah ke bhi na aaye tum – Safar – C Ramachandra – G.S Nepali")["title"] == "Kah ke bhi na aaye tum"
    assert p("6. Hai kali-kali ke labh par (Lala Rukh, 1957): Lotan. Based on a poem")["film"] == "Lala Rukh"
    assert p("Not a numbered line") is None


def test_lastfm_titles_and_pages():
    mod = load("rafi", "lastfm")
    assert mod.split_title('Chaudhvin Ka Chand (From "Chaudhvin Ka Chand")') == ("Chaudhvin Ka Chand", "Chaudhvin Ka Chand")
    assert mod.split_title('Gulabi Ankhen - From "The Train"') == ("Gulabi Ankhen", "The Train")
    assert mod.split_title("Baharon Phool Barsao (Remastered)") == ("Baharon Phool Barsao", None)
    data = mod.parse(json.dumps({"toptracks": {"track": [
        {"name": 'Kya Hua Tera Wada (From "Hum Kisi Se Kam Nahin")', "listeners": "1200", "playcount": "9000",
         "url": "https://www.last.fm/music/x"}], "@attr": {"artist": "Mohammed Rafi", "page": "1", "totalPages": "3"}}}))
    assert data["pages"] == 3 and data["tracks"][0]["container"] == "Hum Kisi Se Kam Nahin"
    assert data["tracks"][0]["listeners"] == 1200
    assert "page=2" in mod.top_tracks_url("Mohammed Rafi", 2)


def test_api_key_as_query_parameter(monkeypatch):
    from maestro.crawl.fetcher import Fetcher, api_headers
    monkeypatch.setenv("LASTFM_API_KEY", "secret")
    from maestro.pack import load_pack
    creds = api_headers(load_pack(ROOT / "maestros" / "rafi").data)
    assert creds["ws.audioscrobbler.com"] == {"?api_key": "secret"}
    seen = []

    class Resp:
        status = 200
        def read(self):
            return b"{}"
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def opener(req, timeout):
        seen.append((req.full_url, dict(req.header_items())))
        return Resp()

    import tempfile
    f = Fetcher(tempfile.mkdtemp(), 1.0, opener=opener, api_hosts={"ws.audioscrobbler.com": 2.0}, api_headers=creds,
                sleep=lambda s: None)
    f._get("https://ws.audioscrobbler.com/2.0/?method=x")
    assert seen[0][0].endswith("&api_key=secret") and not any("secret" in v for v in seen[0][1].values())
    # An error that quotes the request URL never stores the key (a seed with a stray "\r" did).
    assert f.redact("InvalidURL: URL can't contain control characters. '/2.0/?x=1\r&api_key=secret'") == \
        "InvalidURL: URL can't contain control characters. '/2.0/?x=1\r&api_key=***'"


def test_count_signal_popular_only_at_the_top():
    """A few Last.fm listeners do not make a song popular, even when Last.fm names a small share of
    the canon: only the top of the units a count signal names is popular."""
    from maestro.completeness import Unit
    from maestro.popularity import Scored, count_thresholds, low_popularity
    facet_of = {"lastfm": "enduring", "wikipedia_articles": "enduring"}
    scored = {i: Scored(unit=Unit(id=i, label=f"u{i}"), facet_of=facet_of) for i in range(1000)}
    for i in range(100):  # 10% of the canon, 100 distinct listener counts
        scored[i].signals["lastfm"] = float(i + 1)
    scored[500].signals["wikipedia_articles"] = 1.0
    th = count_thresholds(scored, facet_of)
    assert set(th) == {"lastfm"} and th["lastfm"] == 91.0
    assert low_popularity(scored[5], th) and low_popularity(scored[90], th)
    assert not low_popularity(scored[99], th)
    assert not low_popularity(scored[500], th)  # an article is a list: being on it is enough


def test_youtube_titles_and_pages():
    from maestro.extractors import youtube as yt
    assert yt.split_title("Chahoonga Main Tujhe | Dosti | Mohammed Rafi | Laxmikant-Pyarelal") == ("Chahoonga Main Tujhe", "Dosti")
    assert yt.split_title("Baharo Phool Barsao - Mohammed Rafi", "Film: Suraj (1966)\nSinger: Mohammed Rafi") == ("Baharo Phool Barsao", "Suraj")
    assert yt.split_title('Gulabi Aankhen (From "The Train")') == ("Gulabi Aankhen", "The Train")
    assert yt.split_title("Teri Galiyon Mein (HD) | Mohammed Rafi Hits")[0] == "Teri Galiyon Mein"
    assert yt.split_title("Dard E Dil with lyrics | दर्द ए दिल गाने के बोल | Karz | Rishi Kapoor") == ("Dard E Dil", "Karz")
    assert yt.split_title("Kya Hua Tera Wada with lyrics", "Movie: Hum Kisise Kum Nahin (1977)") == ("Kya Hua Tera Wada", "Hum Kisise Kum Nahin")
    assert yt.split_title("Shishi Bhari Gulab Ki | Full Video")[1] is None
    from types import SimpleNamespace
    naushad = SimpleNamespace(pack=SimpleNamespace(data={"identity": {"name": "Naushad", "variants": ["Naushad Ali"]},
                                                         "roles": {"in_scope": ["composer"]}}))
    assert yt.sung_by_maestro(naushad, "Madhuban Mein Radhika | Kohinoor | Mohammed Rafi", "Singer: Mohammed Rafi\nMusic Director: Naushad")
    assert not yt.sung_by_maestro(naushad, "Song | Film", "Singer: Rafi\nAlso watch: Naushad hits")
    celia = SimpleNamespace(pack=SimpleNamespace(data={"identity": {"name": "Celia Cruz"}, "roles": {"in_scope": ["singer"]}}))
    art = "Provided to YouTube by Sony Music Latin\n\nBurundanga · Celia Cruz · La Sonora Matancera\n\nCelia Cruz Vol. 1\n\n℗ 1953"
    assert yt.sung_by_maestro(celia, "Burundanga", art)
    assert not yt.sung_by_maestro(celia, "Burundanga", art.replace("Celia Cruz ·", "Daniel Santos ·"))
    assert yt.split_title("Burundanga", art) == ("Burundanga", None)
    assert yt.split_title("周杰倫 Jay Chou【告白氣球 Love Confession】Official MV") == ("告白氣球", None)
    assert yt.split_title("山下達郎「クリスマス・イブ」Music Video")[0] == "クリスマス・イブ"
    # An artist's own channel: the name comes first, and words songs are named with stay in the title.
    assert yt.split_title("Edith Piaf - La vie en rose (Official Audio)", "", ["Edith Piaf"]) == ("La vie en rose", None)
    assert yt.split_title("Bob Marley & The Wailers - Is This Love (Official Music Video)", "", ["Bob Marley"])[0] == "Is This Love"
    assert yt.split_title("Chahoonga Main Tujhe Full Video Song HD | Dosti", "", ["Mohammed Rafi"]) == ("Chahoonga Main Tujhe", "Dosti")
    for t in ["15 Rare Songs Of O.P Nayyar | Tadapte Hain Machalte", "Top 10 Songs of Shashi Kapoor | Likhe Jo Khat Tujhe",
              "Best of Mohammad Rafi | Jukebox", "Hindi Retro Party Mix Vol 2 | DJ Tarun Makhijani",
              "Sonu Nigam Live Concert | Dil Ke Jharoke Mein", "Ameen Sayani's Geetmala | Season 40",
              "Aajkal Tere Mere Pyar Ke Charche | Old Hindi Song Recreation", "Darr Ke Aage Jeet Hai #JeetengePhirSe"]:
        assert not yt.is_song(t), t
    assert yt.is_song("Chahoonga Main Tujhe | Dosti | Mohammed Rafi")
    for t in ["Pyaasa Hindi Movie | Old Classic Songs Collection", "Geet | Mere Mitwa | Full Album",
              "Likhe Jo khat Tuje | LoFi Chill Mix | Kanyadaan", "Original LP Recording | Chaudhvin Ka Chand",
              "Old is Gold | O Mere Dil Ke Chain", "Platinum Song Of The Day | Ruke Ruke Se Qadam",
              "Dharmputra (1961) - All Songs | Shashi Kapoor", "Makar Sankranti Special | Popular Playlist",
              "Dev Anand Top Songs | Evergreen", "Top Independence Day Songs", "Hindi Retro Hits Vol-1"]:
        assert not yt.is_song(t), t
    rafi = ("Mohammed Rafi", "Mohd Rafi", "Md. Rafi")
    assert yt.split_title("Dhund Ke Laoon Kahan Se Main - Manna Dey, Mohammed Rafi, Bahu Begum Song", people=rafi) == ("Dhund Ke Laoon Kahan Se Main", "Bahu Begum")
    assert yt.split_title("Door Desh Ka Raja - Geeta Dutt, Mohd Rafi - Veer Babruvahan Song", people=rafi) == ("Door Desh Ka Raja", "Veer Babruvahan")
    assert yt.split_title('"Dafliwale Dafli Baja" - Rishi Kapoor, Jaya Prada, Sargam Song', people=rafi) == ("Dafliwale Dafli Baja", "Sargam")
    assert yt.split_title("Mujhe Kitna Pyaar Hai - Romantic Song in Colour | Dil Tera Deewana")[1] == "Dil Tera Deewana"
    assert yt.split_title("Mujhe Kitna Pyaar Hai, Lata Mangeshkar, Mohammed Rafi, Dil Tera Deewana") == ("Mujhe Kitna Pyaar Hai", "Dil Tera Deewana")
    assert yt.split_title("Hum Bekhudi Mein Tumko Pukare Chale Gaye with lyrics | हम बेखुदी | Mohammed Rafi", people=rafi) == ("Hum Bekhudi Mein Tumko Pukare Chale Gaye", None)
    assert yt.split_title("Sar Jo Tera Chakraye with Lyrics - Comedy Hindi Song | Mohammed Rafi | Pyaasa", people=rafi) == ("Sar Jo Tera Chakraye", "Pyaasa")
    assert yt.split_title("Aaja Tujhko Pukare | Mohammedd Rafi Hits | Neel Kamal", people=rafi) == ("Aaja Tujhko Pukare", "Neel Kamal")
    assert yt.split_title("Tumhari Nazar Kyon Khafa Ho Gayi Full | Do Kaliyan")[0] == "Tumhari Nazar Kyon Khafa Ho Gayi"
    assert "forHandle=%40saregamamusic" in yt.channel_url("@saregamamusic")
    assert "pageToken=T2" in yt.playlist_url("UU1", "T2") and "id=a%2Cb" in yt.videos_url(["a", "b"])


def test_reissues_popular_only_at_the_top():
    """Compilations put old songs on many releases: only the top of the canon by releases is popular,
    and a unit on two releases or fewer never is."""
    from maestro.completeness import Unit
    from maestro.popularity import Scored, count_thresholds, low_popularity
    facet_of = {"reissues": "enduring"}
    scored = {i: Scored(unit=Unit(id=i, label=f"u{i}"), facet_of=facet_of) for i in range(100)}
    for i in range(100):
        scored[i].signals["reissues"] = float(i + 1)  # 1..100 releases
    th = count_thresholds(scored, facet_of)
    assert th["reissues"] == 91.0
    assert low_popularity(scored[50], th) and low_popularity(scored[90], th)
    assert not low_popularity(scored[95], th)
    few = {i: Scored(unit=Unit(id=i, label=f"v{i}"), facet_of=facet_of, signals={"reissues": 1.0}) for i in range(10)}
    assert count_thresholds(few, facet_of)["reissues"] == 2.0


def test_filmfare_names_the_award_from_the_page():
    mod = load("rafi", "filmfare")
    assert mod.award_name("https://en.wikipedia.org/wiki/Filmfare_Award_for_Best_Female_Playback_Singer") == "Best Female Playback"
    assert mod.award_name("https://en.wikipedia.org/wiki/Filmfare_Award_for_Best_Male_Playback_Singer") == "Best Male Playback"


def test_counts_add_up_and_fixed_cutoff(store_for):
    from maestro.popularity import popular_because
    s = store_for("rafi")
    hit, side, plain, f = _canon(s)
    other = person(s, "hfgk_online", "3", "A Third Composer")
    words = ["Ambar", "Badal", "Chanda", "Dharti", "Ganga", "Jamuna", "Kajal", "Mehfil", "Nadiya"]
    v = {w: song(s, "hfgk_online", f"9{i}", f"Ek Geet {w} Ke Naam Ka Hai", None, other) for i, w in enumerate(words)}
    c = ctx(s)
    yt = lambda w, views, vid: record_mention(c, "youtube", "youtube", f"Ek Geet {w} Ke Naam Ka Hai", strength=views,
                                              url=f"https://www.youtube.com/watch?v={vid}", note=f"{views:,} YouTube views")
    # A song on two uploads (one read twice) has the views of both: 600,000 + 500,000.
    yt("Ambar", 600_000, "a")
    yt("Ambar", 500_000, "b")
    yt("Ambar", 500_000, "b")
    yt("Badal", 900_000, "c")
    yt("Chanda", 50_000_000, "d")  # makes the canon's own top 10% far too high
    for i, w in enumerate(words[3:]):
        yt(w, 1000 * (i + 1), f"x{i}")
    res = score_canon(s)
    u = res["units"]
    a, b, ch, low4 = v["Ambar"], v["Badal"], v["Chanda"], v["Dharti"]
    assert u[a].signals["youtube"] == 1_100_000 and u[a].parts["youtube"] == 2
    assert res["low_rule"]["count_thresholds"]["youtube"] == 1_000_000  # the fixed cut-off, lower than the top 10%
    assert not u[a].low and u[b].low and not u[ch].low
    assert "over 2 uploads" in popular_because(u[a], res["low_rule"]["count_thresholds"])[0]
    # One measure: low popularity is exactly a reach under 50, and units with no evidence score 0.
    for x in u.values():
        assert x.low == (x.reach < 0.5)
    assert u[plain[20]].reach == 0
    # Within each half, more evidence ranks higher; a small count is near the bottom, not mid-canon.
    assert u[ch].reach > u[a].reach >= 0.5 > u[b].reach > u[low4].reach
    assert u[low4].reach < 0.15


def test_stream_titles_match_by_film_tail_and_opening(store_for):
    from maestro.popularity import mention_titles
    assert mention_titles("Ye Mahalon, Ye Takton, From ''Pyaasa''", None)[0] == ("Ye Mahalon, Ye Takton", "Pyaasa")
    assert mention_titles("Jo Baat Tujh Mein Hai -- Mohd.Rafi -- Taj Mahal", None)[0] == ("Jo Baat Tujh Mein Hai", "Taj Mahal")
    assert mention_titles("Isharon Isharon Mein - Revival", None)[0] == ("Isharon Isharon Mein", None)
    assert mention_titles("Mera Dil Ye Pukare - Heartlock Mix", None)[0] == ("Mera Dil Ye Pukare", None)
    assert mention_titles("Thoda Resham Lagta Hai (Trap Mix)", None)[0] == ("Thoda Resham Lagta Hai", None)
    assert mention_titles("Dekha Ek Khwab - With Dialogue By Amitabh", None)[0] == ("Dekha Ek Khwab", None)
    assert ("Tujhse Naraz Nahin Zindagi", "Lata Mangeshkar") in mention_titles("Tujhse Naraz Nahin Zindagi - Lata Mangeshkar", None)
    from maestro.popularity import _same_film_name
    assert _same_film_name("gunga jumna", "ganga jamuna") and not _same_film_name("mandi", "mahananda")
    s = store_for("rafi")
    hit, side, plain, f = _canon(s)
    c = ctx(s)
    lf = lambda title, n: record_mention(c, "lastfm", "lastfm", title, strength=n, note=f"{n} Last.fm listeners")
    lf('Jinhen Naaz Hai Hind Par - From "Pyaasa"', 300)  # film in the title
    lf("Hum Aapki Aankhon Mein Is Dil", 40)  # the opening line alone, no film named
    lf("Plain Song Number Of", 5)  # opens thirty songs: no guess
    res = score_canon(s)
    u = res["units"]
    assert u[hit].signals.get("lastfm") == 300 and u[side].signals.get("lastfm") == 40
    assert [m["title"] for m in res["unmatched_mentions"]] == ["Plain Song Number Of"]


def test_queue_twins(store_for):
    from maestro.popularity import queue_twins
    from maestro.resolve import open_reviews
    s = store_for("rafi")
    hit, side, plain, f = _canon(s)
    twin = song(s, "musicbrainz", "mb-1", "Hum Aapki Aankhon Mein Is Dil Ko Basa Den (From Pyaasa)", None, None)
    s.upsert_claim(twin, "year", value=1957, source_id="musicbrainz")
    res = score_canon(s)
    twins = queue_twins(s, res)
    assert [sorted(t["units"]) for t in twins] == [sorted([twin, side])]
    assert any(sorted(r["subject_ids"]) == sorted([twin, side]) for r in open_reviews(s, kind="unit_near_title"))
    assert queue_twins(s, res) == []  # queued once



def test_queue_twins_compilation_names_its_film(store_for):
    from maestro.popularity import queue_twins
    s = store_for("rafi")
    hit, side, plain, f = _canon(s)
    comp = song(s, "musicbrainz", "mb-2", "Jinhen Naaz Hai Hind Par (Pyaasa)", None, None)
    s.upsert_claim(comp, "year", value=2003, source_id="musicbrainz")  # the compilation's year
    other = song(s, "musicbrainz", "mb-3", "Jinhen Naaz Hai Hind Par Vo", None, None)
    s.upsert_claim(other, "year", value=2003, source_id="musicbrainz")  # no film named: too far in time
    twins = queue_twins(s, score_canon(s))
    assert [sorted(t["units"]) for t in twins] == [sorted([comp, hit])]


def test_binaca_film_spelling_matches(store_for):
    s = store_for("rafi")
    _canon(s)
    gj = film(s, "hfgk_online", "11", "Ganga Jamuna", 1961)
    s.upsert_claim(gj, "title", value="Ganga Jamuna", source_id="hfgk_online")
    swan = song(s, "hfgk_online", "102", "Do Hanson Ka Joda Bichhad Gayo Re, Ghadi Ki Ghadi", gj, None)
    record_mention(ctx(s), "wikipedia", "binaca_geetmala", "Do Hanso Ka Joda Bichhad Gayo Re", strength=30,
                   year=1962, container="Gunga Jumna", note="#2")
    assert {e.signal for e in score_canon(s)["units"][swan].evidence} == {"binaca_geetmala"}


def test_maestro_name_is_not_a_song(store_for):
    s = store_for("rafi")
    hit, side, plain, f = _canon(s)
    name = s.pack.data["identity"]["name"]
    talk = song(s, "hfgk_online", "103", f"{name} Speaks About His Life", None, None)
    record_mention(ctx(s), "lastfm", "lastfm", f"{name} - Jinhen Naaz Hai Hind Par", strength=50, note="50 listeners")
    u = score_canon(s)["units"]
    assert u[hit].signals.get("lastfm") == 50 and not u[talk].signals.get("lastfm")


def test_short_and_partial_stream_titles():
    from maestro.popularity import mention_titles, words_within
    # A label's catalogue note names the film.
    assert mention_titles("Angh Se Achhi Hai (Language: Hindi; Film: Chorni; Film Artists: Jeetendra", None)[0] \
        == ("Angh Se Achhi Hai", "Chorni")
    # 'Film - Title' and 'Title - Other line - Remix'.
    readings = mention_titles("Bandini - O Jogi Jab Se Tu Aaya", None)
    assert ("O Jogi Jab Se Tu Aaya", "Bandini") in readings
    # One of the unit's words left out; the first two words must agree.
    assert words_within("ye dil tum bin lagta nahin", "ye dil tum bin kahin lagta nahin ham kya karen")
    assert not words_within("ye dil tum bin lagta nahin", "ye dil tum bin kahin aur lagta nahin")
    assert not words_within("dil tum bin lagta nahin", "ye dil tum bin lagta nahin ham kya karen")
    assert mention_titles("Dil Ka Diya Jalake Gaya Yeh Koi - Commentary", None)[0] == ("Dil Ka Diya Jalake Gaya Yeh Koi", None)


def test_short_titles_and_scraps(store_for):
    s = store_for("rafi")
    hit, side, plain, f = _canon(s)
    other = person(s, "hfgk_online", "3", "Another")
    rasik = song(s, "hfgk_online", "104", "Rasik Balama Hae Dil Kyon Lagaya Tose", f, other)
    hanson = song(s, "hfgk_online", "105", "Do Hanson Ka Joda Bichhad Gayo Re Gajab Bhayo Ram", f, other)
    aaaa = song(s, "hfgk_online", "106", "A A A A Sajan Sang Kahe Neha Lagae", None, other)
    c = ctx(s)
    lf = lambda title, n: record_mention(c, "lastfm", "lastfm", title, strength=n, note=f"{n} Last.fm listeners")
    lf("Rasik Balma", 30)  # shorter than an opening line, alike enough
    lf("Do Hanso Ka Joda Bichhad Gayo Re", 20)  # 'Hanso' and 'Hanson' open alike
    lf("Jinhen Naaz Hai Hind Par Vo - AA", 10)  # a scrap ('AA') names no song
    lf("Hum Aapki Aankhon Mein Dil Ko Basa Den", 7)  # one word of the unit left out
    name = s.pack.data["identity"]["name"]
    lf(f"Rasik Balma - {name[:-3]}", 3)  # the maestro's name cut short is not a song
    lf("Rasik Balma - www.Songs.pk", 2)  # a short title is no scrap once the site is cut away
    u = score_canon(s)["units"]
    assert sum(e.strength for e in u[rasik].evidence if e.signal == "lastfm") == 35 and u[hanson].signals.get("lastfm") == 20
    assert u[hit].signals.get("lastfm") == 10 and not u[aaaa].signals.get("lastfm")
    assert u[side].signals.get("lastfm") == 7
