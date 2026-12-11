"""Pakistan Film Magazine and Malayalam Sangeetham Info: trimmed real pages (10 Dec 2026)."""

from conftest import ROOT

from maestro.crawl.fetcher import Page
from maestro.crawl.runner import ExtractContext, load_extractor

pakmag = load_extractor(ROOT / "maestros" / "mehdi-hassan", "pakmag")
msidb = load_extractor(ROOT / "maestros" / "yesudas", "msidb")
FIX = ROOT / "tests" / "fixtures"


def _run(s, ext, url, path):
    raw = s.record_raw_page(url, 200, "x", "p")
    page = Page(url=url, status=200, body=path.read_bytes(), sha256="x", path=path.parent)
    ext.extract(ExtractContext(s, {"purpose": "spine"}, page, raw))


def _values(s, eid, field):
    return [r["value"] for r in s.conn.execute(
        "SELECT value FROM claim WHERE entity_id = %s AND field = %s AND status = 'active' ORDER BY id", (eid, field))]


def test_pakmag_parse_artist():
    data = pakmag.parse_artist((FIX / "pakmag" / "artist_mehdi.html").read_text("utf-8"))
    assert len(data["hits"]) == 2 and len(data["songs"]) == 4
    first = data["songs"][0]
    assert first["title"] == "Ankhon Mein Chalay Ao, Ham Dil Mein Chhupa Len Gay"
    assert first["film"] == {"key": "88", "title": "Kanwari Beva", "language": "Urdu", "year": 1956, "unreleased": False}
    assert first["singers"] == ["Mehdi Hassan", "Kousar Parveen"] and first["actors"] == []
    last = data["songs"][-1]
    assert last["film"]["unreleased"] and last["film"]["year"] is None and last["composers"] == ["Ghulam Ali"]


def test_pakmag_parse_film():
    data = pakmag.parse_film((FIX / "pakmag" / "film_binroye.html").read_text("utf-8"))
    assert (data["title"], data["year"], data["language"]) == ("Bin Roye", 2015, "Urdu")
    assert data["songs"][0]["singers"] == ["Harshdeep Kaur", "Shiraz Uppal"]
    assert data["songs"][0]["lyricists"] == ["Mahira Khan"]


def test_pakmag_extract_artist(store_for):
    s = store_for("mehdi-hassan")
    _run(s, pakmag, "https://pakmag.net/film/artist/MehdiHassan.php", FIX / "pakmag" / "artist_mehdi.html")
    song = s.entity_by_xref("pakmag", "772", "song")
    assert _values(s, song, "tier") == ["A"]
    unreleased = s.entity_by_xref("pakmag", "10750", "song")
    assert _values(s, unreleased, "tier") == ["C"]
    hits = [v for v in _values(s, s.maestro_entity(), "mention") if v["signal"] == "pakmag_hit"]
    assert len(hits) == 2


def test_pakmag_film_without_the_maestro_stores_nothing(store_for):
    s = store_for("mehdi-hassan")
    _run(s, pakmag, "https://pakmag.net/film/details.php?pid=4310", FIX / "pakmag" / "film_binroye.html")
    assert s.entity_by_xref("pakmag", "4310", "container") is None


def test_msidb_parse_and_extract(store_for):
    data = msidb.parse((FIX / "msidb" / "film_maniyara.html").read_text("utf-8"))
    assert (data["title"], data["year"], data["kind"], data["release"]) == ("Maniyara", 1983, "film", "11/11/1983")
    assert len(data["songs"]) == 5 and data["songs"][1]["ragas"] == ["Sindhu Bhairavi"]
    s = store_for("yesudas")
    _run(s, msidb, "https://en.msidb.org/m.php?mid=5000", FIX / "msidb" / "film_maniyara.html")
    film = s.entity_by_xref("msidb", "film:5000", "container")
    assert _values(s, film, "song_count") == [5]
    song = s.entity_by_xref("msidb", "s:7442", "song")
    assert _values(s, song, "tier") == ["A"] and _values(s, song, "raga") == ["Sindhu Bhairavi"]
