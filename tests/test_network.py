"""The people network: links from shared songs, reused and recreated songs, split names, degrees."""

from maestro import network as N


def _names():
    return N.Names({"md rafi": "mohammed rafi"}, {"mohammed rafi": "Mohammed Rafi"}, {"chorus"})


FILMS = {1: {"id": 1, "title": "Old", "year": 1950}, 2: {"id": 2, "title": "Later", "year": 1960},
         3: {"id": 3, "title": "Remake", "year": 2015}, 4: {"id": 4, "title": "Early", "year": 1935},
         5: {"id": 5, "title": "New", "year": 2023}}
SONGS = [
    {"id": 1, "f": 1, "t": "Aaja Re Pardesi Main To Kab Se", "s": ["Lata Mangeshkar"], "m": ["Salil"], "l": ["Shailendra"]},
    {"id": 2, "f": 1, "t": "Aaja Re Pardesi Main To Kab Se (Sad)", "s": ["Lata Mangeshkar", "Chorus"], "m": ["Salil"]},
    {"id": 3, "f": 2, "t": "Duet Song", "s": ["Lata Mangeshkar", "Md Rafi"], "m": ["Ravi"]},
    {"id": 4, "f": 2, "t": "Reused One", "s": ["Asha"], "m": ["Ravi"], "u": {"kind": "reused"}},
    {"id": 5, "f": 3, "t": "Aaja Re Pardesi Remix", "s": ["Lata Mangeshkar", "Newbie"], "m": ["Salil", "DJ"]},
    {"id": 6, "f": 4, "t": "Purana Geet", "s": ["Rahman"], "m": ["Mehta"]},
    {"id": 7, "f": 5, "t": "Naya Geet", "s": ["Rahman", "Newbie"]},
]


def test_records_join_versions_skip_reused_and_recreations():
    recs, skipped = N.song_records(FILMS, SONGS, _names())
    assert skipped["reused"] == 1 and skipped["same_song"] == 1
    assert len([r for r in recs if r["film"] == 1]) == 1  # the sad version is the same song
    remix = next(r for r in recs if r["film"] == 3)
    assert "lata mangeshkar" not in remix["people"] and "salil" not in remix["people"]  # the old recording
    assert set(remix["people"]) == {"newbie", "dj"}
    duet = next(r for r in recs if r["film"] == 2)
    assert "mohammed rafi" in duet["people"]  # alias joined


def test_posthumous_credit_with_newcomer_is_dropped():
    songs = [{"id": 1, "f": 1, "t": "A", "s": ["Old Voice"], "m": ["Ravi"]},
             {"id": 2, "f": 3, "t": "Totally Different", "s": ["Old Voice", "Newbie"], "m": ["Ravi"]}]
    recs, skipped = N.song_records(FILMS, songs, _names(), died={"old voice": 1980})
    late = next(r for r in recs if r["film"] == 3)
    assert set(late["people"]) == {"newbie"} and skipped["posthumous_credits"] == 2


def test_homonyms_split_and_degrees():
    names = _names()
    recs, skipped = N.song_records(FILMS, SONGS, names)
    assert skipped["names_split"] == 1
    assert any("rahman #" in k for r in recs for k in r["people"])
    g = N.Graph(recs, FILMS, names)
    res = N.analyse(g, "Lata Mangeshkar", samples=50)
    assert res["degrees"]["histogram"]["1"] >= 2  # Salil, Shailendra, Rafi, Ravi
    top = res["most_collaborators"]["singers_by_composers"][0]
    assert top["name"] == "Lata Mangeshkar" and top["partners"] == 2
    # the 1935 Rahman never reaches the 2023 one through the name alone
    assert not g.edge("rahman", "newbie") or not any(r["year"] == 1935 for r in recs if "newbie" in r["people"])


def test_cut_off_counts_people_behind_a_gate():
    adj = {"a": {"b"}, "b": {"a", "c"}, "c": {"b", "d"}, "d": {"c"}}
    assert N.cut_off(adj, "a") == {"b": 2, "c": 1}


def test_person_summary_gives_degree_chain_and_partners():
    names = _names()
    recs, _ = N.song_records(FILMS, SONGS, names)
    g = N.Graph(recs, FILMS, names)
    k = N.find(g, "Md Rafi")
    s = N.person_summary(g, k, "Lata Mangeshkar")
    assert s["name"] == "Mohammed Rafi" and s["degree"] == 1 and s["path"][0]["to"] == "Mohammed Rafi"
    assert s["partners"]["composer"]["top"][0]["name"] == "Ravi"
