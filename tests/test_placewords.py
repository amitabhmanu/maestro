from collections import Counter

from maestro import placewords as pw
from maestro.lyricwords import clean_lyrics

PLACES = {"world": {"parent": ""}, "ind": {"parent": "world", "name": "India"},
          "mh": {"parent": "ind"}, "bombay": {"parent": "mh", "name": "Mumbai"}, "poona": {"parent": "mh"},
          "madras": {"parent": "ind", "name": "Chennai"}, "calcutta": {"parent": "ind"}}


def test_small_places_fold_into_the_next_place_up_that_has_enough():
    songs = [{"place": "bombay"}] * 200 + [{"place": "madras"}] * 160 + [{"place": "poona"}] * 5 \
        + [{"place": "calcutta"}] * 40 + [{"place": "ind"}] * 120 + [{"place": None}] * 3
    g = pw.group_places(songs, PLACES, 150)
    # Poona does not stand, and Maharashtra (5 once Mumbai stands alone) does not either: both go to India.
    assert g == {"bombay": "bombay", "madras": "madras", "poona": "ind", "calcutta": "ind", "ind": "ind",
                 "unknown": "world"}


def test_distinctive_compares_with_other_places_in_the_same_years():
    # 'bhajan' is in 30% of the place's songs and 5% elsewhere in the same years; 'pyaar' is common everywhere.
    years_p, years_r = Counter({1960: 100}), Counter({1960: 400, 1990: 400})
    per_p = {"bhajan": Counter({1960: 30}), "pyaar": Counter({1960: 40})}
    per_r = {"bhajan": Counter({1960: 20, 1990: 0}), "pyaar": Counter({1960: 160, 1990: 300})}
    out = pw.distinctive(per_p, years_p, per_r, years_r, set(), 8)
    assert [d["key"] for d in out] == ["bhajan"]
    assert out[0]["share"] == 0.3 and out[0]["expected_share"] < 0.1


def test_site_credit_lines_are_not_counted():
    text = "Chanda ki naav chali\nLyrics typed by: Someone\nTaaron ki baat"
    assert "typed" not in clean_lyrics(text) and "Taaron" in clean_lyrics(text)


def test_another_languages_film_songs_can_be_left_out():
    snap = {"maestro": {"slug": "yesudas"}, "containers": {"1": {"title": "Chitchor", "year": 1976}},
            "units": [{"id": 10, "tier": "A", "year": 1976, "container": 1, "title": "Gori tera gaon"},
                      {"id": 11, "tier": "A", "year": 1976, "container": 1, "title": "Other"}]}
    shard = {"units": {"10": [["bombay"], ["hindi-film-song"], []], "11": [["madras"], ["malayalam-film-song"], []]}}
    lyrics = {10: "words", 11: "words"}
    assert len(pw.canon_songs(snap, shard, lyrics)) == 2
    got = pw.canon_songs(snap, shard, lyrics, frozenset({"malayalam-film-song"}))
    assert [s["id"] for s in got] == [10] and got[0]["place"] == "bombay"
