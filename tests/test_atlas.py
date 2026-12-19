from pathlib import Path

from maestro import atlas

LEX = Path(__file__).resolve().parents[1] / "maestros" / "atlas" / "lexicon"


def test_shared_lexicons_are_sound():
    a = atlas.load(LEX)
    assert atlas.check(a, LEX) == []
    assert len(a.waves) >= 20 and all(w["sources"] for w in a.waves.values())


def test_place_from_banner_and_old_names():
    a = atlas.load(LEX)
    assert a.places.find("Filmistan Limited, Bombay") == ["bombay"]
    assert a.places.find("Gemini Studios, Bombay/Madras") == ["bombay", "madras"]
    assert a.places.find("Pancholi Art Pictures, Lahore (Panjab)") == ["lahore"]
    assert a.places.find("No city here") == []
    assert a.places.find("Hollywood Creative Films, Bombay/Los Angeles, America") == ["bombay", "los-angeles"]
    assert "ind" in a.places.ancestors("bombay") and "south-asia" in a.places.ancestors("bombay")


def test_genre_lookup_folds_labels():
    a = atlas.load(LEX)
    assert a.genres.lookup("hfgk", "सामाजिक") == "film-social"
    assert a.genres.lookup("hindigeetmala", "ghazals") == "filmi-ghazal"
    assert a.genres.lookup("hindigeetmala", "Filmfare Awards Winner") is None


def test_eras_place_years():
    a = atlas.load(LEX)
    assert a.waves_for("bollywood", 1957) == ["bw-golden-age"]
    assert a.waves_for("hollywood", 1967) == ["hw-new-hollywood"]
    assert a.waves_for("bollywood", None) == []


def test_rule_parsing():
    assert atlas.parse_rule("curated; year + genre=musical") == [[("curated", "")], [("year", ""), ("genre", "musical")]]


def _write(folder: Path, name: str, header: str, rows: list[str]) -> None:
    (folder / f"{name}.tsv").write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")


def test_check_finds_problems(tmp_path):
    _write(tmp_path, "places", "id\tname\tkind\tparent\twikidata\tlat\tlon\taliases\tvalid_from\tvalid_to\troles\tnotes",
           ["world\tWorld\tworld\t\t\t\t\t\t\t\t\t", "india\tIndia\tcountry\tworld\tX1\t22\t83\t\t\t\t\t",
            "bombay\tMumbai\tcity\tnowhere\t\t19\t72\tBombay\t\t\tstudio\t"])
    _write(tmp_path, "genres", "id\tname\tparent\tkind\twikidata\tmaps_from\tnotes",
           ["film\tFilm\t\tfilm\t\t\t", "film-social\tSocial\tfilm\tfilm\t\thfgk:Social\t",
            "film-drama\tDrama\tfilm\tfilm\t\thfgk:Social\t"])
    _write(tmp_path, "waves", "id\tname\tindustry\tkind\tstart\tend\tdefinition\trule\tsources\twikidata\tnotes",
           ["a\tA\tx\tera\t1930\t1950\tdef\tyear\thttps://e.org\t\t", "b\tB\tx\tera\t1950\t1960\tdef\tyear\t\t\t",
            "c\tC\tx\tmovement\t1940\t1930\tdef\tyear + mood=sad\thttps://e.org\t\t"])
    p = atlas.check(atlas.load(tmp_path), tmp_path)
    text = "\n".join(p)
    for needle in ["country ids are ISO", "is not a QID", "parent nowhere", "unknown roles", "maps to both",
                   "overlap", "needs at least one source", "ends before it starts", "unknown rule term 'mood'"]:
        assert needle in text, needle


def _ids(tags, k):
    return [e["id"] for e in tags[k]]


def test_tag_film_place_genre_and_era():
    a = atlas.load(LEX)
    t = atlas.tag_film(a, {"title": "Chal Chal Re Naujawan", "year": 1944, "banner": ["Filmistan Limited, Bombay"],
                           "subject": ["Social and Stunt"]}, "bollywood")
    assert t["place"] == [{"id": "bombay", "src": "banner"}]
    assert _ids(t, "genre") == ["film-social", "film-stunt"]
    assert _ids(t, "wave") == ["bw-early-sound"] and t["wave"][0]["by"] == "year"
    # no banner city: the country stands in; no year: no wave
    t = atlas.tag_film(a, {"title": "X", "country": ["India"]}, "bollywood")
    assert t["place"] == [{"id": "ind", "src": "country"}] and t["wave"] == []


def test_tag_film_wave_rules():
    a = atlas.load(LEX)
    a.wave_films, a._listed = [], None  # rules alone; the reviewed lists are set below
    parallel = {"title": "Ankur", "year": 1974, "movement": [{"qid": "Q7134948", "label": "parallel cinema"}]}
    assert {"id": "bw-parallel", "by": "wikidata P135"} in atlas.tag_film(a, parallel, "bollywood")["wave"]
    # a curated wave needs the film on its reviewed list
    assert "bw-angry-young-man" not in _ids(atlas.tag_film(a, {"title": "Deewaar", "year": 1975}, "bollywood"), "wave")
    a.wave_films = [{"wave": "bw-angry-young-man", "title": "Deewaar", "year": "1975", "status": "confirmed"},
                    {"wave": "bw-angry-young-man", "title": "Trishul", "year": "1978", "status": "candidate"}]
    a._listed = None
    assert "bw-angry-young-man" in _ids(atlas.tag_film(a, {"title": "Deewaar", "year": 1975}, "bollywood"), "wave")
    assert "bw-angry-young-man" not in _ids(atlas.tag_film(a, {"title": "Trishul", "year": 1978}, "bollywood"), "wave")
    ott = {"title": "Gulabo Sitabo", "year": 2020, "broadcaster": ["Amazon Prime Video"]}
    assert "bw-ott" in _ids(atlas.tag_film(a, ott, "bollywood"), "wave")
    assert "bw-ott" not in _ids(atlas.tag_film(a, {"title": "Pathaan", "year": 2023}, "bollywood"), "wave")


def test_tag_film_hollywood_rules():
    a = atlas.load(LEX)
    t = atlas.tag_film(a, {"title": "Aladdin", "year": 1992}, "hollywood")
    assert "hw-disney-renaissance" in _ids(t, "wave") and "hw-blockbuster" in _ids(t, "wave")
    musical = {"title": "Top Hat", "year": 1935, "wd_genre": [{"qid": "Q842256"}], "released": "1935-08-29"}
    t = atlas.tag_film(a, musical, "hollywood")
    assert _ids(t, "genre") == ["film-musical"]
    assert "hw-musical-golden-age" in _ids(t, "wave") and "hw-pre-code" not in _ids(t, "wave")
    t = atlas.tag_film(a, {**musical, "year": 1933, "released": "1933-03-09"}, "hollywood")
    assert "hw-pre-code" in _ids(t, "wave")
    freed = {"title": "Meet Me in St. Louis", "year": 1944, "prod": ["Arthur Freed"], "dist": ["MGM"]}
    # studio= reads producers and banners only, so a distributor alone does not place it
    assert "hw-freed-unit" not in _ids(atlas.tag_film(a, freed, "hollywood"), "wave")
    freed["banner"] = ["Metro-Goldwyn-Mayer"]
    assert "hw-freed-unit" in _ids(atlas.tag_film(a, freed, "hollywood"), "wave")


def test_tag_register_counts_and_untagged():
    a = atlas.load(LEX)
    snap = {"films": [{"title": "A", "year": 1950, "banner": ["X, Bombay"], "genre": ["Social"]},
                      {"title": "B", "year": 1951}]}
    out = atlas.tag_register(a, snap, "bollywood")
    assert out["counts"]["wave"]["bw-golden-age"] == 2 and out["untagged"] == {"place": 1, "genre": 1}
    assert snap["films"][0]["atlas"]["place"][0]["id"] == "bombay"


def test_studio_gives_place_and_hollywood_genres():
    a = atlas.load(LEX)
    t = atlas.tag_film(a, {"title": "Meet Me in St. Louis", "year": 1944, "banner": ["MGM"],
                           "genre": ["Musical"], "prod": ["Arthur Freed"]}, "hollywood")
    assert t["place"] == [{"id": "culver-city", "src": "studio"}] and [g["id"] for g in t["genre"]] == ["film-musical"]
    assert "hw-freed-unit" in _ids(t, "wave") and "hw-musical-golden-age" in _ids(t, "wave")
    t = atlas.tag_film(a, {"title": "X", "year": 1944, "banner": ["United Artists"], "country": ["United States"],
                           "genre": ["Crime comedy"]}, "hollywood")
    assert t["place"] == [{"id": "usa", "src": "country"}]
    assert [g["id"] for g in t["genre"]] == ["film-crime", "film-comedy"]


def _canon():
    return {
        "maestro": {"slug": "x", "ids": {"wikidata": "Q1"}},
        "containers": {
            "1": {"title": "Kanwari Beva", "year": 1956, "language": ["Urdu"],
                  "links": [{"url": "https://pakmag.net/film/details.php?pid=1"}]},
            "2": {"title": "Shaheed", "year": 1948, "links": [{"url": "https://musicbrainz.org/release-group/a"}]},
            "3": {"title": "Saugaat", "kind": ["album"], "links": [{"url": "https://www.hindigeetmala.net/album/x"}]},
            "4": {"title": "Passion: Sources", "year": 1989, "links": [{"url": "https://musicbrainz.org/release-group/b"}]},
            "5": {"title": "Dead Man Walking: Music From and Inspired by the Motion Picture", "year": 1995,
                  "links": [{"url": "https://musicbrainz.org/release-group/c"}]},
        },
        "units": [
            {"id": 1, "tier": "A", "container": 1, "category": ["Ghazals"]},
            {"id": 2, "tier": "A", "container": 2, "category": ["Qawwalis", "Sad Songs"], "styles": [{"id": "yaman"}]},
            {"id": 3, "tier": "B", "container": 3, "category": ["Non-Film album", "Ghazals"]},
            {"id": 4, "tier": "B", "container": None, "category": []},
            {"id": 5, "tier": "B", "container": 4},
            {"id": 6, "tier": None, "container": 2},
            {"id": 7, "tier": "A", "container": 5},
        ],
    }


def test_industries_table_and_spans():
    a = atlas.load(LEX)
    assert {"bollywood", "lollywood", "mollywood", "hollywood"} <= set(a.industries)
    assert a.industry_for_host("pakmag.net") == "lollywood"
    assert a.industry_place("mollywood", 1970) == "madras"
    assert a.industry_place("mollywood", 1995) == "in-kl"
    assert a.industry_genre("lollywood", ["Punjabi"]) == ("punjabi-film-song", "language")
    assert a.industry_genre("lollywood", ["Sindhi"]) == ("pakistani-film-song", "industry")
    assert a.industry_genre("bollywood", ["Gujarati"]) == ("regional-indian-film-song", "language")


def test_tag_canon_film_and_non_film_songs():
    a = atlas.load(LEX)
    hindi = atlas.RegisterIndex({"films": [{"id": 9, "title": "Shaheed", "year": 1948, "banner": ["Filmistan, Bombay"],
                                            "lang": ["Hindi"]}]}, "bollywood")
    hw = atlas.RegisterIndex({"films": [{"id": 7, "title": "Dead Man Walking", "year": 1995}]}, "hollywood")
    home = atlas.home_of(a, {"country": "Pakistan", "genre": "Ghazal"})
    assert home == {"place": "pak", "city": None, "qid": None, "genres": ["ghazal"]}
    snap = _canon()
    res = atlas.tag_canon(a, snap, "lollywood", {"bollywood": hindi, "hollywood": hw}, home)
    C, U = snap["containers"], {u["id"]: u for u in snap["units"]}
    assert C["1"]["atlas"]["industry"] == "lollywood" and C["1"]["atlas"]["place"] == [{"id": "pak", "src": "industry"}]
    assert C["2"]["atlas"]["register_film"] == 9 and C["2"]["atlas"]["place"][0]["id"] == "bombay"
    assert C["5"]["atlas"]["industry"] == "hollywood"  # a soundtrack release read as its film
    g = lambda u: [x["id"] for x in U[u]["atlas"]["genre"]]
    # a Pakistani film song: its language's genre; the Hindi film form 'Film ghazal' is not put on it
    assert g(1) == ["urdu-film-song"]
    assert g(2) == ["hindi-film-song", "filmi-qawwali", "theme-sad", "filmi-classical"]
    # a film song keeps its film's waves and joins the music waves its genre, place and year meet
    w = lambda u: [x["id"] for x in U[u]["atlas"]["wave"]]
    assert w(2) == ["bw-golden-age", "mw-sound-film", "mw-partition"] and w(1) == ["mw-sound-film", "mw-partition"]  # Pakistan stands in for Lahore and Karachi
    # an album song: home country (no home city given), the non-film ghazal
    assert U[3]["atlas"] == {"film": False, "industry": None, "place": [{"id": "pak", "src": "home country"}],
                             "genre": [{"id": "ghazal", "src": "category"}], "wave": []}
    assert g(4) == ["ghazal"] and U[4]["atlas"]["genre"][0]["src"] == "maestro"
    assert U[5]["atlas"]["place"] == [] and "atlas" not in U[6]  # unknown film; untiered song left alone
    assert res["untagged"]["untiered"] == 1 and res["untagged"]["unknown_industry_films"] == 1
    rows = atlas.canon_review_rows(a, "x", snap)
    assert [(r["issue"], r["title"]) for r in rows] == [("industry_unknown", "Passion: Sources")]
    s = atlas.sample_songs({"x": snap}, {"x": 4})
    assert len(s) == 4 and [x["container_kind"] for x in s[:2]] in (["film", "album"], ["film", "none"])


def test_non_film_song_with_no_label_is_a_light_song():
    a = atlas.load(LEX)
    u = {"id": 1, "tier": "B", "category": ["Non-Filmi"]}
    t = atlas.tag_unit(a, u, None, atlas.home_of(a, {"country": "India", "genre": "Hindi film songs"}))
    assert [x["id"] for x in t["genre"]] == ["sa-light-song"] and t["place"][0]["id"] == "ind"


def test_shelves_group_members_by_place_and_genre():
    a = atlas.load(LEX)
    cat = {"collections": {"Rare and revered": "x"},
           "maestros": [{"name": "G", "wikidata": "Q2", "country": "Pakistan", "genre": "Ghazal",
                         "collection": "Rare and revered"}]}
    reg = {"films": [{"id": 1, "title": "Roti Kapda Aur Makaan", "year": 1974, "banner": ["Vishal, Bombay"]}]}
    rows = [{"class": "one-hit wonder", "name": "J", "hit_film": "Roti Kapada Aur Makaan", "film_year": "1974",
             "rank": "1"}, {"class": "one-off (under 10 songs)", "name": "K", "hit_film": "Z", "film_year": "1950"}]
    out = atlas.shelves(a, cat, rows, reg, {"Q2": "g"})
    rr, ohw = out["shelves"]
    assert rr["members"][0]["place"] == ["pak"] and rr["members"][0]["canon"] == "g"
    assert len(ohw["members"]) == 1 and ohw["members"][0]["register_film"] == 1
    assert ohw["members"][0]["place"] == ["bombay"] and ohw["members"][0]["wave"]
    assert out["by_place"]["south-asia"] == {"rare-and-revered": 1, "one-hit-wonders": 1}


def test_check_music_waves(tmp_path):
    _write(tmp_path, "places", "id\tname\tkind\tparent\twikidata\tlat\tlon\taliases\tvalid_from\tvalid_to\troles\tnotes",
           ["world\tWorld\tworld\t\t\t\t\t\t\t\t\t", "jam\tJamaica\tcountry\tworld\t\t18\t-77\t\t\t\t\t",
            "kingston\tKingston\tcity\tjam\t\t18\t-76.8\t\t\t\tmusic_centre\t"])
    _write(tmp_path, "genres", "id\tname\tparent\tkind\twikidata\tmaps_from\tnotes",
           ["music\tMusic\t\tmusic\t\t\t", "reggae\tReggae\tmusic\tmusic\t\tmusicbrainz:reggae\t",
            "film\tFilm\t\tfilm\t\t\t", "film-musical\tMusical\tfilm\tfilm\t\t\t"])
    _write(tmp_path, "waves", "id\tname\tindustry\tkind\tstart\tend\tdefinition\trule\tsources\twikidata\tnotes",
           ["ok\tOK\tmusic\tmovement\t1959\t1990\tdef\tyear + style=reggae + place=kingston\thttps://e.org\t\t",
            "bad\tBad\tmusic\tera\t1959\t1990\tdef\tyear + style=reggae,musical + place=lagos\thttps://e.org\t\t"])
    p = atlas.check(atlas.load(tmp_path), tmp_path)
    text = "\n".join(p)
    assert not [x for x in p if x.startswith("wave ok")], text
    for needle in ["rule style 'musical' is not a music genre", "rule place 'lagos' is not in places.tsv",
                   "music waves are movements"]:
        assert needle in text, needle


def test_non_film_place_and_music_waves():
    a = atlas.load(LEX)
    home = atlas.home_of(a, {"country": "United States", "city": "nashville", "genre": "Country", "wikidata": "Q721943"})
    assert home["city"] == "nashville" and home["qid"] == "Q721943"
    session = {"title": "Session", "kind": ["session"], "year": 1946,
               "place": ["RCA Victor Studio 1, 155 East 24th St., Manhattan, New York City"]}
    t = atlas.tag_container(a, session, "hollywood")
    assert t["film"] is False  # a recording session is never looked for among films
    u = {"id": 1, "tier": "A", "year": 1946, "container": 1}
    session["atlas"] = t
    x = atlas.tag_unit(a, u, session, home)
    assert x["place"] == [{"id": "new-york", "src": "recorded"}] and x["genre"][0]["id"] == "country"
    # no recorded place: the home city; a film score by its kind
    y = atlas.tag_unit(a, {"id": 2, "tier": "B", "year": 1930, "kind": ["film_score"]}, None, home)
    assert y["place"] == [{"id": "nashville", "src": "home city"}] and y["genre"][0] == {"id": "film-score", "src": "kind"}
    # music waves: style + place + year, and a curated wave only for a confirmed member
    g = [{"id": "reggae", "src": "category"}]
    assert [w["id"] for w in atlas.music_waves(a, 1975, g, [{"id": "kingston", "src": "recorded"}], None)] == ["mw-jamaica"]
    assert atlas.music_waves(a, 1995, g, [], None) == []
    a.wave_maestros = [{"wave": "mw-record-radio", "wikidata": "Q721943", "status": "proposed", "sources": ["x"]}]
    assert atlas.music_waves(a, 1946, [], [], "Q721943") == []
    a.wave_maestros[0]["status"] = "confirmed"
    assert atlas.music_waves(a, 1946, [], [], "Q721943") == [{"id": "mw-record-radio", "by": "reviewed maestro list"}]
    assert atlas.music_waves(a, 1951, [], [], "Q721943") == []


def test_catalogue_maestro_waves_and_wave_shelves():
    a = atlas.load(LEX)
    marley = {"name": "Bob Marley", "wikidata": "Q409", "born": 1945, "died": 1981, "country": "Jamaica",
              "city": "kingston", "genre": "Reggae", "atlas_genre": "reggae", "roles": ["singer"]}
    assert atlas.home_of(a, marley)["genres"] == ["reggae"]
    assert atlas.maestro_waves(a, marley) == ["mw-jamaica"]
    beatles = {"name": "The Beatles", "wikidata": "Q1299", "born": 1960, "died": 1970, "group": True,
               "country": "United Kingdom", "city": "liverpool", "genre": "British Invasion", "atlas_genre": "beat-music"}
    assert atlas.maestro_waves(a, beatles) == ["mw-british-invasion"]
    cat = {"collections": {}, "maestros": [{**marley, "waves": ["mw-jamaica"]}]}
    sh = atlas.shelves(a, cat)
    w = [s for s in sh["shelves"] if s["id"] == "wave-mw-jamaica"][0]
    assert w["members"][0]["place"] == ["kingston"] and w["members"][0]["genre"] == ["reggae"]
    assert sh["by_place"]["jam"]["wave-mw-jamaica"] == 1


def test_album_canon_containers_and_first_release_year():
    """An album canon's kind-less containers are albums, not films; a song with no year takes its container's,
    else its first release within the maestro's life (a later reissue dates nothing)."""
    a = atlas.load(LEX)
    snap = {"maestro": {"container": "album", "died": 1997},
            "containers": {"1": {"title": "Zombie", "year": 1976}},
            "units": [{"id": 1, "tier": "A", "container": 1},
                      {"id": 2, "tier": "A", "container": None, "release_year": [1975, 2001]},
                      {"id": 3, "tier": "A", "container": None, "release_year": [2010]}]}
    home = {"place": "nga", "city": "lagos", "qid": None, "genres": ["afrobeat"]}
    atlas.tag_canon(a, snap, "bollywood", {}, home)
    U = {u["id"]: u for u in snap["units"]}
    assert snap["containers"]["1"]["atlas"]["film"] is False and U[1]["atlas"]["film"] is False
    assert (U[1]["atlas"]["year"], U[1]["atlas"]["year_src"]) == (1976, "container")
    assert (U[2]["atlas"]["year"], U[2]["atlas"]["year_src"]) == (1975, "first release")
    assert "year" not in U[3]["atlas"] and U[3]["atlas"]["wave"] == []
    assert atlas._unit_year(U[2], None) == 1975
    assert [w["id"] for w in U[1]["atlas"]["wave"]] == ["mw-african-independence"]


def test_great78_match_folds_titles_and_skips_shared():
    from maestro import media

    snap = {"units": [{"id": 1, "tier": "A", "title": "De l’autre côté de la rue"},
                      {"id": 2, "tier": "A", "title": "Mon Dieu"}, {"id": 3, "tier": "B", "title": "Mon dieu"},
                      {"id": 4, "tier": None, "title": "Padam"}]}
    items = [{"identifier": "a", "title": "DE L'AUTRE COTE DE LA RUE", "date": "1947"},
             {"identifier": "b", "title": "De l'autre cote de la rue", "date": "1944"},
             {"identifier": "c", "title": "MON DIEU"}, {"identifier": "d", "title": "PADAM"}]
    pairs = media.great78_match(snap, items)
    assert [(u["id"], it["identifier"]) for u, it in pairs] == [(1, "b")]
