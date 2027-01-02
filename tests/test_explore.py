"""Canon explorer: snapshot contents, private claims, and the written site."""

import json

from maestro.explore import _xref_link, main, snapshot, write_site
from test_resolve import film, person, song


def build(s):
    naushad = person(s, "hfgk_online", "1", "Naushad")
    lata = person(s, "hfgk_online", "2", "Lata Mangeshkar")
    lata2 = person(s, "musicbrainz", "x2", "Lata")
    s.merge_entities(lata, lata2, "test")
    f = film(s, "hfgk_online", "10", "Mela", 1948)
    s.upsert_claim(f, "title", value="Mela", source_id="hfgk_online")
    s.upsert_claim(f, "song_count", value=2, source_id="hfgk_online")
    a = song(s, "hfgk_online", "100", "Ye Zindagi Ke Mele", f, naushad)
    s.upsert_claim(a, "title", value="Ye Zindagi Ke Mele", source_id="hfgk_online")
    s.upsert_claim(a, "title_hi", value="ये ज़िंदगी के मेले", source_id="hfgk_online")
    b = song(s, "hfgk_online", "101", "Mohan Ki Muraliya", f, naushad)
    s.upsert_claim(b, "credit", ref_entity_id=lata, value={"role": "singer"}, source_id="hfgk_online")
    # The same song from MusicBrainz, merged: its title becomes an alternative, its link a source link.
    mb = song(s, "musicbrainz", "4257aa51-13d4-4a64-a977-689fcfd9bbd8", "Mohan Ki Muraliyaa")
    s.upsert_claim(mb, "title", value="Mohan Ki Muraliyaa", source_id="musicbrainz")
    s.upsert_claim(mb, "credit", ref_entity_id=lata2, value={"role": "singer"}, source_id="musicbrainz")
    s.merge_entities(b, mb, "test")
    return a, b, f, lata


def test_snapshot(store_for):
    s = store_for("rafi")
    a, b, f, lata = build(s)
    snap = snapshot(s)
    assert snap["maestro"]["slug"] == "rafi" and snap["maestro"]["unit"] == "song"
    units = {u["id"]: u for u in snap["units"]}
    assert set(units) == {a, b}
    ub = units[b]
    assert ub["year"] == 1948 and ub["tier"] == "A" and ub["container"] == f
    assert ub["alt_titles"] == ["Mohan Ki Muraliyaa"]
    assert sorted(ub["credits"]["singer"]) == sorted([s.maestro_entity(), lata])  # merged person counts once
    assert ub["lineages"] == ["hfgk", "musicbrainz"]
    assert {"source": "musicbrainz", "url": "https://musicbrainz.org/recording/4257aa51-13d4-4a64-a977-689fcfd9bbd8"} in ub["links"]
    assert units[a]["title_alt_script"] == ["ये ज़िंदगी के मेले"]
    assert snap["containers"][str(f)]["title"] == "Mela" and snap["containers"][str(f)]["listed"] == 2
    assert snap["people"][str(lata)]["name"] == "Lata Mangeshkar" and snap["people"][str(lata)]["aliases"] == ["Lata"]
    assert snap["coverage"]["canon_units"] == 2
    assert snap["gemness"]["default"] == "provisional" and snap["gemness"]["models"][0]["provisional"]
    json.dumps(snap, default=str)
    assert "draft" not in snap


def test_draft_snapshot_is_marked_in_the_index(store_for, tmp_path):
    s = store_for("rafi")
    build(s)
    snap = snapshot(s, draft="Review still open.")
    assert snap["draft"]["note"] == "Review still open." and snap["draft"]["open_reviews"] >= 0
    write_site(tmp_path, [snap])
    index = json.loads((tmp_path / "canon" / "index.json").read_text("utf-8"))
    assert index["maestros"][0]["draft"] is True


def test_private_claims_stay_out(store_for):
    s = store_for("rafi")
    a, *_ = build(s)
    secret = song(s, "hfgk_online", "900", "Private find", rafi=False)
    s.upsert_claim(secret, "credit", ref_entity_id=s.maestro_entity(), value={"role": "singer"},
                   source_id="hfgk_online", private=True)
    s.upsert_claim(secret, "xref", value="p", source_id="mohdrafi", private=True)
    s.conn.execute("UPDATE claim SET visibility = 'private' WHERE entity_id = %s", (secret,))
    s.upsert_claim(a, "note", value="x", source_id="hfgk_online")
    assert secret not in {u["id"] for u in snapshot(s)["units"]}
    assert secret in {u["id"] for u in snapshot(s, include_private=True)["units"]}


def test_person_names_prefer_the_pack_spelling_and_untagged_labels(store_for):
    s = store_for("rafi")
    manna = person(s, "hfgk_online", "3700", "Manna De")
    suman_q = person(s, "hfgk_online", "29102", "Suman [?]")
    suman = person(s, "hfgk_online", "4777", "Suman Kalyanpur")
    s.merge_entities(suman_q, suman, "review")  # the tagged record is the merge root
    chitra = person(s, "hfgk_online", "77", "Chitragupт")
    iqbal = person(s, "hfgk_online", "88", "Iqbal [2]")
    a = song(s, "hfgk_online", "100", "Song A")
    for p in (manna, suman, chitra, iqbal):
        s.upsert_claim(a, "credit", ref_entity_id=p, value={"role": "singer"}, source_id="hfgk_online")
    people = snapshot(s)["people"]
    assert people[str(manna)] == {"name": "Manna Dey", "aliases": ["Manna De"]}
    root = str(next(int(k) for k in people if int(k) in (suman_q, suman)))
    assert people[root] == {"name": "Suman Kalyanpur", "aliases": ["Suman [?]"]}
    assert people[str(chitra)] == {"name": "Chitragupt"}
    assert people[str(iqbal)] == {"name": "Iqbal [2]"}  # a tag that tells two people apart stays


def test_xref_links():
    assert _xref_link("wikidata", "film:Q3225241") == "https://www.wikidata.org/wiki/Q3225241"
    assert _xref_link("musicbrainz", "work:348be3d3-a436-452a-9848-deb64186113d").startswith("https://musicbrainz.org/work/")
    assert _xref_link("bnf", "work:cb169477798") == "https://data.bnf.fr/ark:/12148/cb169477798"
    assert _xref_link("atulsongaday", "http://wp.me/phTr2-edz") == "http://wp.me/phTr2-edz"
    assert _xref_link("discogs", "master:1883154:ghazal") == "https://www.discogs.com/master/1883154"
    assert _xref_link("discogs", "release:20601124:A") == "https://www.discogs.com/release/20601124"
    assert _xref_link("hfgk_online", "5814") is None


def test_site(store_for, tmp_path):
    s = store_for("rafi")
    build(s)
    write_site(tmp_path, [snapshot(s)])
    assert "<title>Canon Explorer</title>" in (tmp_path / "index.html").read_text("utf-8")
    assert 'name="viewport" content="width=device-width' in (tmp_path / "index.html").read_text("utf-8")  # phones
    index = json.loads((tmp_path / "canon" / "index.json").read_text("utf-8"))
    assert index["maestros"][0]["slug"] == "rafi" and index["maestros"][0]["units"] == 2
    assert json.loads((tmp_path / "canon" / "rafi.json").read_text("utf-8"))["format"] == 1
    # The picker's catalogue ships beside the page, and the index names each canon's Wikidata item.
    catalogue = json.loads((tmp_path / "catalogue.json").read_text("utf-8"))
    assert catalogue["format"] == "maestro-catalogue/1"
    assert all(m["name"] and m.get("wikidata", "Q").startswith("Q") and m["region"] in catalogue["regions"].values()
               for m in catalogue["maestros"])
    # Most have a Wikidata item; a few lesser-known film composers have none yet and match by name.
    assert sum("wikidata" in m for m in catalogue["maestros"]) > 0.9 * len(catalogue["maestros"])
    # A maestro's collection (a shelf of its own in the picker) is one the catalogue describes.
    assert all(m["collection"] in catalogue["collections"] for m in catalogue["maestros"] if "collection" in m)
    assert "wikidata" in index["maestros"][0] and "roles" in index["maestros"][0]
    # A later run for another maestro keeps the first one listed.
    main(["--out", str(tmp_path)])
    assert len(json.loads((tmp_path / "canon" / "index.json").read_text("utf-8"))["maestros"]) == 1


def test_media_links():
    from maestro.explore import add_media, media_kind

    assert media_kind("https://www.youtube.com/watch?v=abc") == ("watch", "YouTube")
    assert media_kind("https://www.last.fm/music/Mohammed+Rafi/_/Chaudhvin+Ka+Chand") == ("listen", "Last.fm")
    assert media_kind("https://www.last.fm/music/Mohammed+Rafi") is None  # the artist, not a track
    assert media_kind("https://www.hindigeetmala.net/geetmala/binaca_geetmala_1953.php") is None  # a chart, not a song
    assert media_kind("http://wp.me/phTr2-u4g", "atulsongaday", {"atulsongaday": "lyrics"}) == ("lyrics", "atulsongaday")
    snap = {"sources": {"atulsongaday": {"url": "https://atulsongaday.me"}}, "units": [
        {"id": 1, "links": [{"source": "atulsongaday", "url": "http://wp.me/phTr2-u4g"},
                            {"source": "hfgk_online", "url": "https://hamraaz.org/x"}],
         "pop": {"evidence": [{"signal": "youtube", "source": "youtube", "note": "9,000 YouTube views",
                               "url": "https://www.youtube.com/watch?v=best"},
                              {"signal": "youtube", "source": "youtube", "note": "10 YouTube views",
                               "url": "https://www.youtube.com/watch?v=other"},
                              {"signal": "lastfm", "source": "lastfm", "note": "5 listeners",
                               "url": "https://www.last.fm/music/Mohammed+Rafi/_/Song"}]}},
        {"id": 2, "media": [{"kind": "watch", "site": "YouTube", "url": "https://youtu.be/stale0"}]}]}
    pack = {"media_links": {"lyrics_sites": ["hindigeetmala.net"], "sources": {"atulsongaday": "lyrics"}}}
    add_media(snap, pack)
    u1, u2 = snap["units"]
    assert u1["media"] == [
        {"kind": "watch", "site": "YouTube", "url": "https://www.youtube.com/watch?v=best", "note": "9,000 YouTube views"},
        {"kind": "listen", "site": "Last.fm", "url": "https://www.last.fm/music/Mohammed+Rafi/_/Song", "note": "5 listeners"},
        {"kind": "lyrics", "site": "atulsongaday.me", "url": "http://wp.me/phTr2-u4g"}]
    assert "media" not in u2  # recomputed from the snapshot, so stale links go
    assert "site%3Ahindigeetmala.net" in snap["media_search"]["lyrics"][0]["url"]
    assert "lyrics" not in add_media({"units": []}, {"media_links": {"lyrics_sites": []}})["media_search"]


def test_gemness_models():
    from maestro import gemness

    assert gemness.scores(None) == {}
    assert gemness.scores({"score": 40, "evidence": []}) == {}  # no expert word, no lead: unrated, not zero
    assert gemness.scores({"quality": 90, "lead": {"score": 60}}) == {"provisional": {"score": 90, "basis": "expert"}}
    assert gemness.scores({"lead": {"score": 67, "reasons": []}}) == {"provisional": {"score": 67, "basis": "lead"}}
    assert gemness.scores({"picked": True}) == {"provisional": {"score": 100, "basis": "expert"}}
    ids = [m["id"] for m in gemness.describe()["models"]]
    assert len(ids) == len(set(ids))





def test_slim_film_leaves_out_empty_fields_but_keeps_zero():
    f = {"id": 1, "title": "Awara", "title_hi": None, "md": [], "lyr": ["Shailendra"], "songs": 0, "period": "",
         "flags": [], "extra": {}}
    from maestro.explore import slim_film

    assert slim_film(f) == {"id": 1, "title": "Awara", "lyr": ["Shailendra"], "songs": 0}


def test_min_popularity_limits_the_snapshot(store_for, monkeypatch):
    s = store_for("rafi")
    a, b, f, lata = build(s)
    pops = {u["id"]: (u.get("pop") or {}).get("score") or 0 for u in snapshot(s)["units"]}
    monkeypatch.setitem(s.pack.data["canon_model"], "min_popularity", 100)
    snap = snapshot(s)
    kept = {i for i, p in pops.items() if p >= 100}
    assert {u["id"] for u in snap["units"]} == kept
    assert snap["limited"] == {"min_popularity": 100, "of": 2}
    assert snap["coverage"]["canon_units"] == 2  # coverage still counts the whole catalogue
    import maestro.explore as explore
    monkeypatch.setattr(explore, "unit_summary", lambda sc, low: {"score": 60 if sc["_id"] == a else 40})
    monkeypatch.setattr(explore, "score_canon", lambda store, include_private=False: {
        "units": {a: {"_id": a}, b: {"_id": b}}, "low_rule": {"count_thresholds": {}},
        **{k: {} for k in ("signals", "facets_present", "gems", "listed_without_data", "unmatched_mentions")}})
    monkeypatch.setattr(explore.gemness, "scores", lambda summary: None)
    monkeypatch.setitem(s.pack.data["canon_model"], "min_popularity", 50)
    snap = snapshot(s)
    assert [u["id"] for u in snap["units"]] == [a]
    assert list(snap["containers"]) == [str(f)] and str(lata) not in snap["people"]
