"""Rafi's hindigeetmala.net song list: trimmed real pages (page 1 and the last page)."""

from conftest import ROOT
from test_resolve import film, song

from maestro.crawl.fetcher import Page
from maestro.crawl.runner import ExtractContext, load_extractor
from maestro.resolve import resolve

hgm = load_extractor(ROOT / "maestros" / "rafi", "hindigeetmala")
FIX = ROOT / "tests" / "fixtures" / "hindigeetmala"
SEED = "https://www.hindigeetmala.net/singer/mohammed_rafi.php"


def _create_mode(s):
    next(x for x in s.pack.data["sources"] if x["id"] == "hindigeetmala")["unit_mode"] = "create"


def _run(s, url, name):
    raw = s.record_raw_page(url, 200, "x", "p")
    page = Page(url=url, status=200, body=(FIX / name).read_bytes(), sha256="x", path=FIX)
    hgm.extract(ExtractContext(s, {"purpose": "spine"}, page, raw))


def _values(s, eid, field):
    return [r["value"] for r in s.conn.execute(
        "SELECT value FROM claim WHERE entity_id = %s AND field = %s AND status = 'active' ORDER BY id", (eid, field))]


def test_parse():
    first = hgm.parse((FIX / "page1.html").read_text("utf-8"))
    assert first["pages"] == 456
    chand = first["songs"][0]
    assert chand["film"] == {"key": "chaudhvin_ka_chand", "title": "Chaudhvin Ka Chand", "year": 1960}
    assert [n for _p, n in chand["actors"]] == ["Waheeda Rehman", "Guru Dutt"]
    assert "Raga - Pahadi" in chand["categories"]
    last = hgm.parse((FIX / "page456.html").read_text("utf-8"))
    assert [n for _p, n in last["songs"][1]["lyricists"]] == ["Naqsh Lyallpuri", "Asad Bhopali"]
    assert last["songs"][2]["film"]["title"] == "Non-Film (Mohammed Rafi)"


def test_extract_queues_pages_and_writes_units(store_for):
    s = store_for("rafi")
    _create_mode(s)
    s.conn.execute("DELETE FROM job")
    _run(s, SEED, "page1.html")
    urls = [r["url"] for r in s.conn.execute("SELECT url FROM job ORDER BY id")]
    assert len(urls) == 455 and urls[0] == SEED + "?page=2" and urls[-1] == SEED + "?page=456"
    _run(s, SEED + "?page=456", "page456.html")
    assert s.conn.execute("SELECT count(*) AS n FROM job").fetchone()["n"] == 455   # later pages queue nothing

    chand = s.entity_by_xref("hindigeetmala", "song:chaudavi_ka_chaand_ho_ya_aaftaab_ho", "song")
    assert _values(s, chand, "tier") == ["A"] and _values(s, chand, "raga") == ["Pahadi"]
    assert "Raga - Pahadi" not in _values(s, chand, "category")
    assert len(_values(s, chand, "on_screen")) == 2
    container = s.entity_by_xref("hindigeetmala", "movie:chaudhvin_ka_chand", "container")
    assert _values(s, container, "year") == [1960]

    ghazal = s.entity_by_xref("hindigeetmala", "song:zulmat_kade_men_mere_shab_rafi", "song")
    assert _values(s, ghazal, "tier") == [] and _values(s, ghazal, "category") == ["Non-Film (Mohammed Rafi)"]
    assert _values(s, ghazal, "part_of") == []
    assert s.entity_by_xref("hindigeetmala", "movie:non_film_mohammed_rafi", "container") is None
    roles = {r["value"]["role"] for r in s.conn.execute(
        "SELECT value FROM claim WHERE entity_id = %s AND field = 'credit' AND ref_entity_id = %s", (ghazal, s.maestro_entity()))}
    assert roles == {"singer"}


def test_a_page_in_another_role_queues_its_own_later_pages(store_for):
    """A singer's music_director page used to queue the singer page's later pages, so its own were never read."""
    s = store_for("rafi")
    _create_mode(s)
    s.conn.execute("DELETE FROM job")
    seed = SEED.replace("/singer/", "/music_director/")
    _run(s, seed, "page1.html")
    urls = [r["url"] for r in s.conn.execute("SELECT url FROM job ORDER BY id")]
    assert len(urls) == 455 and urls[0] == seed + "?page=2" and urls[-1] == seed + "?page=456"


def test_songs_match_hfgk_films(store_for):
    s = store_for("rafi")
    f = film(s, "hfgk_online", "100", "Chaudhvin Ka Chand", 1960)
    u = song(s, "hfgk_online", "101", "Chaudhvin Ka Chand Ho Ya Aaftab Ho", f)
    _create_mode(s)
    _run(s, SEED + "?page=1", "page1.html")
    resolve(s)
    chand = s.entity_by_xref("hindigeetmala", "song:chaudavi_ka_chaand_ho_ya_aaftaab_ho", "song")
    merged = {r["ref_entity_id"] for r in s.conn.execute(
        "SELECT ref_entity_id FROM claim WHERE field = 'same_as' AND status = 'active' AND entity_id IN (%s, %s)", (u, chand))}
    assert merged & {u, chand}


def test_film_already_merged_across_sources_is_one_candidate(store_for):
    # HFGK's Boot Polish is merged with MusicBrainz's and Atul's; Hindi Geetmala dates it a year later.
    s = store_for("rafi")
    hfgk = film(s, "hfgk_online", "3330", "Boot Polish", 1953)
    mb = s.find_or_create_by_xref("container", "musicbrainz", "rg1", "Boot Polish")
    atul = film(s, "atulsongaday", "f1", "Boot Polish", 1953)
    resolve(s)
    from maestro.resolve import Groups
    assert Groups(s).find(mb) == Groups(s).find(atul) == Groups(s).find(hfgk)
    hgm = film(s, "hindigeetmala", "movie:boot_polish", "Boot Polish", 1954)
    resolve(s)
    assert Groups(s).find(hgm) == Groups(s).find(hfgk)


def test_film_spellings_with_th_and_final_h_match():
    from maestro.resolve import _squash_container
    assert _squash_container("ghar grihasthi") == _squash_container("ghar grihasti")
    assert _squash_container("kya yeh bombay hai") == _squash_container("kya ye bombay hai")
    assert _squash_container("pyaasa") == _squash_container("pyasa")


def test_enrich_mode_adds_details_and_lists_gaps(store_for):
    s = store_for("rafi")
    assert next(x for x in s.pack.data["sources"] if x["id"] == "hindigeetmala")["unit_mode"] == "enrich"
    chand = film(s, "hfgk_online", "100", "Chaudhvin Ka Chand", 1960)
    u = song(s, "hfgk_online", "101", "Chaudhvin Ka Chand Ho Ya Aaftab Ho", chand)
    other = song(s, "hfgk_online", "102", "Mili Khak Mein Mohabbat", chand)
    baiju = film(s, "hfgk_online", "200", "Baiju Bawra", 1952)
    song(s, "hfgk_online", "201", "O Duniya Ke Rakhwale", baiju)
    before = s.conn.execute("SELECT count(*) AS n FROM entity WHERE type IN ('song', 'container')").fetchone()["n"]
    _run(s, SEED, "page1.html")
    _run(s, SEED + "?page=456", "page456.html")
    assert s.conn.execute("SELECT count(*) AS n FROM entity WHERE type IN ('song', 'container')").fetchone()["n"] == before
    assert _values(s, u, "raga") == ["Pahadi"] and len(_values(s, u, "on_screen")) == 2
    assert _values(s, other, "raga") == []
    assert not s.conn.execute("SELECT 1 FROM claim c JOIN entity e ON e.id = c.entity_id WHERE e.type = 'song' "
                              "AND c.source_id = 'hindigeetmala' AND c.field IN "
                              "('title', 'xref', 'credit', 'part_of', 'tier')").fetchall()   # no lineage on songs
    gaps = {g["title"]: g["reason"] for g in _values(s, s.maestro_entity(), "listing_gap")}
    assert gaps["Man Tadpat Hari Darshan Ko Aaj"] == "song_not_in_film"          # Baiju Bawra is there, the song is not
    assert gaps["Shankar Bhole Bhaale"] == "film_not_in_canon"
    assert "Zulmat Kade Men Mere Shab E Gam Kaa Josh Hai" not in gaps            # non-film: not a film gap


def test_place_gives_versions_of_one_song_the_details(store_for):
    s = store_for("rafi")
    f = film(s, "hfgk_online", "1", "Jab Jab Phool Khile", 1965)
    a = song(s, "hfgk_online", "2", "Pardesiyon Se Na Ankhiyan Milana", f)
    b = song(s, "hfgk_online", "3", "Pardesiyon Se Na Ankhiyan Milana", f)
    units, why = hgm.place(s, {"title": "Jab Jab Phool Khile", "year": 1965}, "Pardesiyon Se Na Aankhiyan Milana (Sad)")
    assert why == "matched" and set(units) == {a, b}


def test_place_searches_a_film_the_canon_holds_twice(store_for):
    s = store_for("rafi")
    hfgk = film(s, "hfgk_online", "6373", "Pyasa", 1957)
    atul = film(s, "atulsongaday", "f1", "Pyaasa", 1957)
    u = song(s, "hfgk_online", "1", "Jinhen Naaz Hai Hind Par Woh Kahan Hain", hfgk)
    song(s, "atulsongaday", "2", "Sar Jo Tera Chakraye", atul)
    units, why = hgm.place(s, {"title": "Pyaasa", "year": 1957}, "Jinhe Naaz Hai Hind Par Wo Kahan Hain")
    assert why == "matched" and units == [u]
    assert hgm.place(s, {"title": "Pyaasa", "year": 1957}, "Ye Duniya Agar Mil Bhi Jaye")[1] == "song_not_in_film"


def test_reread_supersedes_a_gap_once_the_song_is_placed(store_for):
    s = store_for("rafi")
    _run(s, SEED, "page1.html")
    gaps = lambda: {g["title"]: g["reason"] for g in _values(s, s.maestro_entity(), "listing_gap")}
    assert gaps()["Chaudhavi Ka Chand Ho, Ya Aaftab Ho"] == "film_not_in_canon"
    f = film(s, "hfgk_online", "100", "Chaudhvin Ka Chand", 1960)
    u = song(s, "hfgk_online", "101", "Chaudhvin Ka Chand Ho Ya Aaftab Ho", f)
    s._hgm_canon_index = None
    _run(s, SEED, "page1.html")
    assert "Chaudhavi Ka Chand Ho, Ya Aaftab Ho" not in gaps() and _values(s, u, "raga") == ["Pahadi"]
    n = len(_values(s, s.maestro_entity(), "listing_gap"))
    _run(s, SEED, "page1.html")                     # the same outcome again: nothing new, nothing superseded
    assert len(_values(s, s.maestro_entity(), "listing_gap")) == n


def test_enrich_until_creates_only_songs_after_the_register_ends(store_for):
    s = store_for("rafi")
    src = next(x for x in s.pack.data["sources"] if x["id"] == "hindigeetmala")
    src["enrich_until"] = 1959                    # Chaudhvin Ka Chand (1960) is past it, Baiju Bawra (1952) is not
    _run(s, SEED, "page1.html")
    films = {r["label"]: r["id"] for r in s.conn.execute(
        "SELECT e.id, e.label FROM entity e WHERE e.type = 'container'").fetchall()}
    years = {lbl: _values(s, fid, "year") for lbl, fid in films.items()}
    assert films and all(y and y[0] > 1959 for y in years.values())
    gaps = {g["title"] for g in _values(s, s.maestro_entity(), "listing_gap")}
    assert "Chaudhavi Ka Chand Ho, Ya Aaftab Ho" not in gaps   # created, not a gap


def test_place_finds_a_film_spelt_one_letter_differently_in_the_same_year(store_for):
    s = store_for("rafi")
    f = film(s, "hfgk_online", "1", "Dil Apna Aur Preet Parayi", 1960)
    u = song(s, "hfgk_online", "2", "Ajeeb Dastan Hai Yeh Kahan Shuru Kahan Khatam", f)
    units, why = hgm.place(s, {"title": "Dil Apna Aur Preet Parai", "year": 1960}, "Ajib Dastan Hai Yeh")
    assert why == "matched" and units == [u]
    s._hgm_canon_index = None
    assert hgm.place(s, {"title": "Dil Apna Aur Preet Parai", "year": 1962}, "Ajib Dastan Hai Yeh")[1] == "film_not_in_canon"


def test_non_film_tier_creates_non_film_songs_and_named_albums_in_enrich_mode(store_for):
    s = store_for("rafi")
    src = next(x for x in s.pack.data["sources"] if x["id"] == "hindigeetmala")
    src.update(unit_mode="enrich", non_film_tier="B", non_film_albums=["Mast Kalandar"])   # as if an album
    src.pop("enrich_until", None)
    _run(s, SEED + "?page=456", "page456.html")
    ghazal = s.entity_by_xref("hindigeetmala", "song:zulmat_kade_men_mere_shab_rafi", "song")
    assert _values(s, ghazal, "tier") == ["B"] and _values(s, ghazal, "part_of") == []
    album = s.entity_by_xref("hindigeetmala", "album:mast_kalandar", "container")
    assert album and _values(s, album, "container_kind") == ["album"]
    songs = [r["entity_id"] for r in s.conn.execute(
        "SELECT entity_id FROM claim WHERE field = 'part_of' AND ref_entity_id = %s AND status = 'active'", (album,))]
    assert songs and all(_values(s, u, "tier") == ["B"] for u in songs)
    assert all(_values(s, u, "category") == ["Non-Film album"] for u in songs)
    assert s.entity_by_xref("hindigeetmala", "movie:naag_lok", "container") is None    # films stay enrich-only


def test_later_recordings_of_a_composers_old_songs_are_not_new_songs(store_for):
    s = store_for("rafi")
    f = film(s, "hfgk_online", "1", "Jahan Ara", 1964)
    for i, title in enumerate(("Phir Vahee Sham, Vahee Gham, Vahee Tanahaee Hai",
                               "Lag Ja Gale Ke Phir Ye Haseen Rat Ho Na Ho")):
        s.upsert_claim(song(s, "hfgk_online", str(i + 2), title, f), "title", value=title, source_id="hfgk_online")
    again = ["Phir Wohi Shaam", "Lag Ja Gale Ki Phir Ye Hasi Raat Ho Na Ho", "Lag Ja Gale (Club Mix)",
             "Phir Wohi Shaam Vahi Gam Vah Tanhai (Flute Mix)"]
    assert not any(hgm.later_recording(s, {"title": t, "film": {"title": "X"}}) for t in again)     # a singer's recording is their own
    s.pack.data["roles"]["primary"] = "composer"
    assert all(hgm.later_recording(s, {"title": t, "film": {"title": "X"}}) for t in again)
    assert not any(hgm.later_recording(s, {"title": t, "film": {"title": "X"}}) for t in ("Tere Liye Hum Hain Jiye", "Lagan", "Phir"))
    src = next(x for x in s.pack.data["sources"] if x["id"] == "hindigeetmala")
    src["later_recordings"] = ["Ek Haseen Sham"]                             # named in the pack
    assert hgm.later_recording(s, {"title": "Ek Haseen Sham", "film": {"title": "X"}})
    src["later_recording_films"] = ["Classic Jams (Album)"]                  # a record of remakes
    assert hgm.later_recording(s, {"title": "Dil Haye Mera Dil", "film": {"title": "Classic  jams (Album)"}})
    assert not hgm.later_recording(s, {"title": "Dil Haye Mera Dil", "film": {"title": "Raja Jani"}})


def test_out_of_scope_films_keep_their_songs_untiered(store_for):
    s = store_for("rafi")
    _create_mode(s)
    next(x for x in s.pack.data["sources"] if x["id"] == "hindigeetmala")["out_of_scope_films"] = ["chaudhvin ka chand"]
    _run(s, SEED, "page1.html")
    chand = s.entity_by_xref("hindigeetmala", "song:chaudavi_ka_chaand_ho_ya_aaftaab_ho", "song")
    assert _values(s, chand, "tier") == [] and _values(s, chand, "raga") == ["Pahadi"]     # kept, with its film
    assert _values(s, chand, "part_of")
    others = [r["entity_id"] for r in s.conn.execute(
        "SELECT entity_id FROM claim WHERE field = 'tier' AND status = 'active'")]
    assert others                                                                        # other films keep Tier A
