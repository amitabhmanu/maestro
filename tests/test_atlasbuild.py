import json
from pathlib import Path

from maestro import atlas as A
from maestro import atlasbuild as B

ROOT = Path(__file__).resolve().parents[1]


def _reg(films, with_songs, place=None, genre=None, with_genre=None):
    return {"films": films, "songs": {}, "with_songs": with_songs, "with_genre": with_genre or films,
            "place": place or {}, "genre": genre or {}, "wave": {}, "images": 0, "watch": 0}


def test_city_share_needs_sample_share_and_lead():
    at = A.load()
    regs = {"hindi-films": _reg({"1950s": 1000, "1960s": 50}, {}, place={
        "bombay": {"1950s": 800, "1960s": 40}, "madras": {"1950s": 100, "1960s": 5}})}
    obs = B.observations(at, regs, {}, {}, {"hindi-films": "Hindi"})
    share = [o for o in obs if o["template"] == "share_rank"]
    # the 1960s have too few films to read
    assert len(share) == 1 and share[0]["text"] == \
        "In the 1950s, Mumbai made 89% of the Hindi films whose city is known."
    regs["hindi-films"]["place"]["madras"]["1950s"] = 700  # no clear lead: nothing to say
    assert not [o for o in B.observations(at, regs, {}, {}, {"hindi-films": "Hindi"}) if o["template"] == "share_rank"]


def test_rise_and_fade_reads_only_decades_with_genres():
    at = A.load()
    films = {"1930s": 500, "1940s": 500, "1950s": 500, "1960s": 500}
    regs = {"r": _reg(films, {}, genre={"film-stunt": {"1930s": 10, "1940s": 100, "1950s": 20, "1960s": 400}},
                      with_genre={"1930s": 500, "1940s": 500, "1950s": 500, "1960s": 50})}
    obs = [o for o in B.observations(at, regs, {}, {}, {"r": "Hindi"}) if o["template"] == "rise_fade"]
    assert len(obs) == 1 and "rose from 2%" in obs[0]["text"] and "fell to 4% in the 1950s" in obs[0]["text"]


def test_outliers_need_peers_of_one_industry():
    at = A.load()
    canons = {}
    for i in range(6):
        g = {"filmi-ghazal": {"1950s": 30}} if i == 0 else {"filmi-ghazal": {"1950s": 2}}
        canons[f"c{i}"] = {"industry": "bollywood", "songs": {"1950s": 200}, "film": 200, "genre": g, "years": {}, "ragas": {}}
    # an album canon filed under the same industry is nobody's peer and never an outlier
    canons["album"] = {"industry": "bollywood", "songs": {"1950s": 200}, "film": 0,
                       "genre": {"ghazal": {"1950s": 200}}, "years": {}, "ragas": {}}
    canons["fr"] = {"industry": None, "songs": {"1950s": 200}, "genre": {"film-score": {"1950s": 200}},
                    "years": {}, "ragas": {}}
    names = {k: k for k in canons}
    obs = [o for o in B.observations(at, {}, canons, {}, names) if o["template"] == "outlier"]
    assert [o["evidence"]["canon"] for o in obs] == ["c0"] and "other 5 canons" in obs[0]["text"]


def test_reported_tunes_match_register_songs():
    reg = {"films": [{"id": 1, "title": "Jewel Thief", "year": 1967}]}
    songs = {1: [{"id": 9, "f": 1, "t": "Yeh Dil Na Hota Bechara"}]}
    rows = [{"song": "Yeh Dil Na Hota Bechara", "film": "Jewel Thief", "year": "1967", "composer": "S. D. Burman",
             "source_song": "X", "source_artist": "Y", "source_year": "1950", "cited_by": "https://a | https://b", "origin": "western"},
            {"song": "Z", "film": "Nowhere", "year": "1970", "composer": "", "cited_by": ""}]
    t = B.tune_lens(rows, reg, songs)["tunes"]
    assert t[0]["register_song"] == 9 and t[0]["cited_by"] == ["https://a", "https://b"]
    assert t[1]["register_film"] is None and t[0]["status"] == "reported"
    assert t[0]["origin"] == "western" and t[1]["origin"] is None
    lens = B.tune_lens([dict(rows[0], cited_by="https://a https://b")], reg, songs)
    assert lens["tunes"][0]["cited_by"] == ["https://a", "https://b"]
    assert lens["composers"] == {"S. D. Burman": {"western": 1}} and lens["origins"]["western"] == "Western pop"


def test_user_decisions_win(tmp_path):
    p = tmp_path / "observations.tsv"
    p.write_text("id\tdecision\ttext\nx:1\treword\tBetter words.\nx:2\tdrop\t\n", encoding="utf-8")
    obs = [{"id": "x:1", "text": "a", "status": "candidate"}, {"id": "x:2", "text": "b", "status": "candidate"},
           {"id": "x:3", "text": "c", "status": "candidate"}]
    out = B.apply_decisions(obs, p)
    assert [(o["status"], o["text"]) for o in out] == [("reword", "Better words."), ("drop", "b"), ("candidate", "c")]


def test_build_writes_atlas_and_shards(tmp_path):
    web = tmp_path
    (web / "canon" / "films").mkdir(parents=True)
    reg = {"register": {"slug": "hindi-films"}, "films": [
        {"id": 1, "title": "Shaheed", "year": 1948, "banner": ["Filmistan, Bombay"], "songs": 3, "new_songs": 3,
         "wikidata": "Q1"}], "song_files": {}}
    (web / "canon" / "films" / "hindi-films.json").write_text(json.dumps(reg))
    snap = {"maestro": {"slug": "x", "name": "X", "ids": {}}, "units": [
        {"id": 5, "title": "A", "year": 1948, "tier": "A", "container": 7}],
        "containers": {"7": {"title": "Shaheed", "year": 1948, "kind": ["film"]}}}
    (web / "canon" / "x.json").write_text(json.dumps(snap))
    (web / "canon" / "index.json").write_text(json.dumps({
        "maestros": [{"slug": "x", "name": "X", "file": "canon/x.json"}],
        "registers": [{"slug": "hindi-films", "name": "Hindi cinema", "file": "canon/films/hindi-films.json"}]}))
    empty = tmp_path / "empty.tsv"
    empty.write_text("subject\n")
    res = B.build(web, images=empty, media=empty, recordings=empty, log=lambda m: None)
    a = json.loads((web / "canon" / "atlas" / "atlas.json").read_text())
    assert a["entries"]["place"]["bombay"]["films"]["hindi-films"] == {"1940s": 1}
    assert a["entries"]["place"]["bombay"]["songs"]["x"] == {"1940s": 1}
    shard = json.loads((web / "canon" / "atlas" / "canon" / "x.json").read_text())
    assert shard["units"]["5"][0] == ["bombay"]
    films = json.loads((web / "canon" / "atlas" / "films" / "hindi-films-1940s.json").read_text())["films"]
    assert films[0]["p"] == ["bombay"] and films[0]["n"] == 3
    assert res["atlas"]["gzip"] > 0 and res["shards"] >= 3


def test_reported_titles_meet_hfgk_spellings():
    film = [{"id": 1, "t": "3 Ho Mahabooba, Mahabooba, Gulashan Men Gul Khilate Hain"},
            {"id": 2, "t": "Dil Ne Yeh Kaha Hain Dil Se"}, {"id": 3, "t": "5d Mil Gaya Hamako Sathee Mil Gaya"},
            {"id": 4, "t": "Raja Ko Rani Se Pyaar (Version I)"}, {"id": 5, "t": "Jai Maa Kaali"}]
    assert B._match_song("Mehbooba Mehbooba", film) == 1
    assert B._match_song("Dil Ne Yeh Kaha Hai Dil Se", film) == 2
    assert B._match_song("Mil Gaya Hum Ko Saathi", film) == 3
    assert B._match_song("Raja Ko Rani Se Pyar Ho Gaya", film) == 4
    assert B._match_song("Jai Kaali", film) is None


def test_film_about_and_films_lens_use_song_credits():
    from maestro import atlasbuild as B

    film = {"id": 7, "title": "Awara", "year": 1951, "title_hi": "आवारा", "alt": ["Awaara"], "dir": ["Raj Kapoor"],
            "md": ["Shankar-Jaikishan"], "lyr": ["Shailendra", "Others"], "imdb": "tt1", "banner": ["R K Films, Bombay", "R. K. Films"],
            "remade_as": [{"label": "Avare"}, {"label": "Q6056191"}], "song_file": "1950s", "lang": ["Hindi"]}
    a = B.film_about(film)
    assert a["h"] == "आवारा" and a["l"] == ["Shailendra"] and a["r"] == ["Avare"] and a["sf"] == "1950s"
    assert "imdb" not in json.dumps(a) and "tt1" not in json.dumps(a)
    score = {"id": 8, "title": "Waves", "year": 1944, "md": ["Robert E. Dolan"], "lyr": ["Johnny Mercer"], "banner": ["Paramount"]}
    songs = {"r": {7: [{"m": ["Shankar-Jaikishan"], "l": ["Shailendra"]}, {"m": ["Shankar-Jaikishan"], "l": ["Shailendra"]}],
                   8: [{"m": ["Harold Arlen"], "l": ["Johnny Mercer"]}, {"m": ["Harold Arlen"], "l": ["Johnny Mercer"], "u": {"kind": "reused"}}]}}
    lens = B.films_lens({"r": {"films": [film, score]}}, songs)["registers"]["r"]
    teams = {(t["composer"], t["lyricist"]): t["films"] for t in lens["teams"]}
    assert teams == {("Shankar-Jaikishan", "Shailendra"): {"1950s": 1}, ("Harold Arlen", "Johnny Mercer"): {"1940s": 1}}
    assert [b["films"] for b in lens["banners"] if b["name"] in ("R K Films", "R. K. Films")] == [{"1950s": 1}]
    assert lens["languages"] == [{"language": "Hindi", "films": {"1950s": 1}}]


def test_team_faces_match_exact_names_in_role():
    from maestro.atlasbuild import team_faces

    lens = {"registers": {"r": {"teams": [{"composer": "S D Burman", "lyricist": "Sahir Ludhianvi"},
                                          {"composer": "Ravi", "lyricist": "Shakeel"}]}}}
    row = lambda q, label, role, kind="person": {"subject": q, "kind": kind, "label": label, "role": role,
                                                 "file": label + ".jpg", "status": "accepted", "credit_line": "x"}
    rows = [row("Q1", "S. D. Burman", "composer"), row("Q2", "Sahir Ludhianvi", "singer"),
            row("Q3", "Ravi", "composer"), row("Q4", "Ravi", "composer"), row("Q5", "Shakeel", "lyricist")]
    faces = team_faces(lens, rows)
    assert set(faces) == {"S D Burman", "Shakeel"}  # Sahir only as a singer; two Ravis share the name
    assert faces["S D Burman"]["thumb"].startswith("https://upload.wikimedia.org/") and "/120px-" in faces["S D Burman"]["thumb"]


def test_build_art_ranks_posters_and_rolls_up_places():
    from maestro import atlas as A
    from maestro.atlasbuild import build_art

    at = A.load()
    img = lambda role: {"thumb": f"https://upload.wikimedia.org/x/{role}.jpg", "credit": "c", "role": role}
    sh = {"hindi-films": {"1950s": [
        {"id": 1, "t": "A", "y": 1951, "p": ["bombay"], "g": [], "w": ["bw-golden-age"], "n": 12, "img": img("frame")},
        {"id": 2, "t": "B", "y": 1952, "p": ["bombay"], "g": [], "w": [], "n": 2, "img": img("poster")},
        {"id": 3, "t": "C", "y": 1953, "p": ["calcutta"], "g": [], "w": [], "n": 30},
    ]}}
    art = build_art(at, sh, {"Q1156": {"thumb": "t", "page": "p", "credit": "c"}})
    assert [f["id"] for f in art["place:bombay"]["films"]] == [2, 1]  # a poster before a frame
    assert [f["id"] for f in art["place:ind"]["films"]] == [2, 1]  # rolled up to the country
    assert art["decade:1950s"]["films"][0]["r"] == "hindi-films" and "place:calcutta" not in art
    assert art["lens:ragas"] == art["reg:hindi-films"]
    assert art["place:bombay"]["img"]["thumb"] == "t"
    canon = {"rafi": {"slug": "rafi", "units": [{"id": 5, "container": 9, "atlas": {"genre": [{"id": "filmi-qawwali"}], "wave": []}}],
                      "containers": {"9": {"atlas": {"industry": "bollywood", "register_film": 1}}}}}
    art = build_art(at, sh, {}, canon, {"bollywood": "hindi-films"})
    assert [f["id"] for f in art["maestro:rafi"]["films"]] == [1]  # the films holding the maestro's songs


def test_build_sound_files_clips_under_each_tag_best_known_first():
    from maestro import atlas as A
    from maestro.atlasbuild import build_sound

    at = A.load()
    snaps = {"rafi": {"units": [
        {"id": 1, "title": "Known", "year": 1960, "container": 9, "pop": {"reach": 90}, "styles": [{"n": "Yaman", "st": "sourced"}]},
        {"id": 2, "title": "Rare", "year": 1955, "container": 9, "pop": {"reach": 10}}],
        "containers": {"9": {"title": "Film", "year": 1960}}}}
    shards = {"rafi": {"industry": "bollywood", "units": {"1": [["bombay"], ["filmi-qawwali"], ["bw-golden-age"]],
                                                          "2": [["bombay"], [], []]}}}
    rows = [{"maestro": "rafi", "unit": "1", "identifier": "a b", "file": "x y.mp3"},
            {"maestro": "rafi", "unit": "2", "identifier": "c", "file": "z.mp3"},
            {"maestro": "rafi", "unit": "3", "identifier": "d", "file": "w.mp3"}]
    snd = build_sound(at, snaps, shards, rows, {"rafi": "Mohammed Rafi"})
    assert [c["t"] for c in snd["place:bombay"]] == ["Known", "Rare"] and "place:ind" in snd
    assert snd["raga:Yaman"][0]["a"] == "https://archive.org/download/a%20b/x%20y.mp3"
    assert snd["lens:ragas"] == snd["raga"] and snd["maestro:rafi"][0]["m"] == "Mohammed Rafi"
    assert "genre:filmi-qawwali" in snd and "wave:bw-golden-age" in snd and "decade:1950s" in snd
    assert snd["reg:hindi-films"] and len(snd["all"]) == 2


def test_build_years_counts_films_and_waves_per_year():
    from maestro.atlasbuild import build_years
    sh = {"hindi-films": {"1950s": [
        {"id": 1, "t": "A", "y": 1951, "w": ["bw-golden-age"], "n": 9, "img": {"role": "still", "thumb": "s.jpg", "credit": "c"}},
        {"id": 2, "t": "B", "y": 1951, "w": ["bw-golden-age", "bw-parallel"], "n": 0, "img": {"role": "poster", "thumb": "p.jpg"}},
        {"id": 3, "t": "C", "y": 1952, "w": [], "n": 4}], "undated": [{"id": 4, "t": "D", "y": None, "w": [], "n": 1}]}}
    ys = build_years(sh)["hindi-films"]
    assert sorted(ys) == ["1951", "1952"]
    assert ys["1951"]["n"] == 2 and ys["1951"]["w"] == {"bw-golden-age": 2, "bw-parallel": 1}
    assert [f["id"] for f in ys["1951"]["top"]] == [1]
    assert [f["id"] for f in ys["1951"]["pics"]] == [2, 1]
    assert ys["1952"]["pics"] == []


def test_gem_lens_media_and_register_songs():
    from maestro.atlasbuild import gem_lens
    snaps = {"rafi": {"style": {"taxonomy": "raga", "table": {"Yaman": {"thaat": "Kalyan", "time": "n1", "mood": "romantic"}}},
                      "units": [{"id": 7, "title": "Song", "year": 1955, "container": 3, "pop": {"low": True, "reach": 12},
                                 "styles": [{"n": "Desh", "src": ["audio"], "st": "inferred"},
                                            {"n": "Yaman", "src": ["hindigeetmala"], "st": "sourced"}],
                                 "media": [{"kind": "listen", "site": "Internet Archive", "url": "https://archive.org/details/x",
                                            "embed": "https://archive.org/embed/x/a%20b.mp3"},
                                           {"kind": "watch", "site": "YouTube", "url": "https://www.youtube.com/watch?v=abcdefghijk",
                                            "embed": "https://www.youtube-nocookie.com/embed/abcdefghijk"}]}],
                      "containers": {"3": {"title": "Film"}}}}
    shards = {"rafi": {"units": {"7": [["bombay"], ["hindi-film-song"], ["bw-golden-age"]]}}}
    reg = {"hindi-films": {920: {"id": 920, "t": "Shahjehan", "y": 1946, "p": ["bombay"], "g": [], "w": ["bw-early-sound"]}}}
    tags = [{"maestro": "rafi", "unit": 7}, {"maestro": "hindi-films", "unit": 5, "title": "Gham Diye", "year": 1946,
                                           "container": "Shahjehan", "film": 920, "singers": ["K L Saigal"]}]
    lens = gem_lens(tags, snaps, shards, reg)
    out = lens["gems"]
    assert out[0]["r"] == ["Yaman"] and lens["ragas"] == {"Yaman": {"time": "n1", "mood": "romantic"}}
    assert out[0]["a"] == "https://archive.org/download/x/a%20b.mp3" and out[0]["e"].startswith("https://archive.org/embed/")
    assert out[0]["v"].endswith("abcdefghijk") and out[0]["c"] == "Film" and out[0]["rare"] and out[0]["reach"] == 12
    assert out[1]["w"] == ["bw-early-sound"] and out[1]["film"] == 920 and out[1]["decade"] == "1940s" and out[1]["by"] == ["K L Saigal"]


def test_gem_credits_name_everyone():
    from maestro.atlasbuild import gem_credits, known_names
    known = known_names({"r": {"maestro": {"name": "Mohammed Rafi", "variants": ["Md. Rafi"]}},
                         "g": {"maestro": {"name": "Geeta Dutt", "variants": []}}})
    people = {"1": {"name": "Lata Mangeshkar"}, "2": {"name": "Manna Dey"}, "3": {"name": "Md Rafi"}, "4": {"name": "Shailendra"},
              "5": {"name": "Geeta Dutt"}}
    duet = {"credits": {"singer": [1, 2, 3], "lyricist": [4]}, "credits_unlinked": [{"role": "singer", "name": "Others"}], "lineages": ["hfgk"]}
    assert gem_credits(duet, people, known) == {"by": ["Lata Mangeshkar", "Manna Dey", "Mohammed Rafi"], "ly": ["Shailendra"], "more": True}
    # a release database's joint credit counts only where every release names the partner
    mb = {"credits": {"singer": [5]}, "lineages": ["musicbrainz"],
          "artist_credit": ["Geeta Dutt & Mohammed Rafi", "Geeta Dutt, Md. Rafi & Majrooh Sultanpuri"]}
    assert gem_credits(mb, people, known) == {"by": ["Geeta Dutt", "Mohammed Rafi"]}
    assert gem_credits({**mb, "artist_credit": [*mb["artist_credit"], "Geeta Dutt"]}, people, known) == {"by": ["Geeta Dutt"]}
    assert gem_credits({**mb, "lineages": ["hfgk", "musicbrainz"]}, people, known) == {"by": ["Geeta Dutt"]}


def test_title_scene_reads_hour_weather_and_place():
    from maestro.atlasbuild import title_rules, title_scene

    rules = title_rules()

    def of(title):
        s = title_scene(title, rules)
        return s.get("t"), s.get("x"), s.get("at")

    assert of("Ye Rat Ye Chandani Phir Kahan, Sun Ja Dil Ki Dastan") == ("moon", None, None)
    assert of("Yeh Raat Yeh Chaandni")[0] == "moon" and of("Suhani Raat Dhal Chuki")[0] == "night"
    assert of("Ye Parbaton Ke Dayare Ye Sham Ka Dhuan") == ("dusk", "mist", "hills")
    assert of("Zindagi Bhar Nahin Bhulegi Vo Barasat Ki Rat")[:2] == ("night", "rain")
    assert title_scene("Ye Rat Ye Chandani", rules)["q"] == ["Chandani"]
    # looking back is dusk, unless the title names its own hour
    assert of("Vo Jab Yaad Aae Bahut Yad Aae")[0] == of("Bachapan Ke Din Bhi Kya Din The")[0] == of("Yesterday")[0] == "dusk"
    assert of("Apakee Yad Atee Rahee Rat Bhar")[0] == "night" and of("Rimajhim Ke Tarane Yad Ae")[:2] == ("dusk", "rain")
    assert of("Ambarsariya")[2] == "mustard" and of("Nanhin Kali Sone Chali, Nind Bhare Pankh Lie")[2] == "flowers"
    # words that only look like clues
    assert of("Qismat Ki Hawa Kabhi Naram") == (None, None, None) and of("House of the Rising Sun") == (None, None, "town")
    assert title_scene("Pal Pal Dil Ke Pas", rules) == {} == title_scene("Tera Ghata", rules)
    assert of("Raindrops Keep Fallin' on My Head") == (None, "rain", None)
    assert of("Badal Jae Agar Malee")[1] is None and of("Vrindavan Ka Krishn Kanhaiya Sabaki Ankhon Ka Tara")[0] is None
    assert of("Khamoshee Barason Hai") == (None, None, None)


def test_title_windows_say_which_window_a_song_asks_for():
    from maestro.atlasbuild import TITLE_WINDOWS, title_rules, title_scene

    rules = title_rules(TITLE_WINDOWS)

    def of(title):
        return title_scene(title, rules).get("w")

    assert of("Neelagagan Kee Chhanv Men") == of("Chalo Diladar Chalo, Chand Ke Par Chalo") == of("Nel blu dipinto di blu") == "jet"
    assert of("Tere Ghar Ke Samane") == of("Mere Samnewali Khidki Mein") == of("Kisaka Rasta Dekhe Ai Dil") == "home"
    assert of("Musafir Hoon Yaro, Na Ghar Hai Na Thikana") == of("Zindagee Ka Safar Hai") == of("Ham Hain Rahi Pyar Ke") == "road"
    assert of("Babu Ji Dhire Chalana") == "taxi"
    # words that only look like clues: door is far, rahee goes on, wits fly, a child's wings
    for t in ("Kaheen Door Jab Din Dhal Jae", "Apakee Yad Atee Rahee Rat Bhar", "Mere Hosh Ud Gae", "Nind Bhare Pankh Lie", "Knockin\u2019 On Heaven\u2019s Door", "Home on the Range"):
        assert of(t) is None, t


def test_songs_take_the_window_that_suits_them():
    import json
    import shutil
    import subprocess

    import pytest

    if not shutil.which("node"):
        pytest.skip("node is not installed")
    js = """const fs=require("fs");const src=fs.readFileSync("src/maestro/explorer/ride.js","utf8").replace("const RIDE ","globalThis.RIDE ");(0,eval)(src);
      console.log(JSON.stringify(JSON.parse(fs.readFileSync(0,"utf8")).map(l=>RIDE.seats(l).map(x=>[x.ride,x.by]))))"""

    def g(year, genres=(), at=None, asks=None, wave="bw-golden-age"):
        return {"wave": wave, "country": "ind", "year": year, "place": "bombay", "genres": list(genres), "at": at, "asks": asks}

    wait = ["theme-waiting"]
    lines = [
        [g(1955, asks={"w": "home"}), g(1962, asks={"w": "jet"}), g(1950, asks={"w": "jet"}), g(1955, wait, asks={"w": "road"}), g(1955, wait, at="river"),
         g(1955, at="river", asks={"w": "home", "c": True})],
        [g(1955, wait) for _ in range(6)],
        [g(1955) for _ in range(20)]]
    r = subprocess.run(["node", "-e", js], input=json.dumps(lines), capture_output=True, text=True, check=True)
    asked, paced, plain = json.loads(r.stdout)
    # the title decides, flights only in the jet age; a song of the road or of a named place keeps the wave's ride
    assert asked == [["home", "title"], ["jet", "title"], ["golden", ""], ["golden", "road"], ["golden", ""], ["golden", ""]]
    # what a song is about moves it only after a stretch of the wave's own ride, and nothing moves without a reason
    assert [x[0] for x in paced] == ["home"] + ["golden"] * 5 and {x[0] for x in plain} == {"golden"}


def test_every_ride_has_passengers_and_every_file_of_the_ride_is_published():
    import re
    from pathlib import Path

    here = Path("src/maestro/explorer")
    ride, folk = ((here / f).read_text(encoding="utf-8") for f in ("ride.js", "folk.js"))
    rides = set(re.findall(r"^    (\w+): \{ (?:sign: \"\w+\", )?name:", ride, re.M)) | set(re.findall(r"RIDES\.(\w+) = ", ride))
    cast = set(re.findall(r"^    (\w+): \[\[", folk.split("const CAST = {")[1].split("};")[0], re.M))
    assert {"jet", "home", "golden"} <= rides and rides <= cast
    loaded = re.search(r"Promise\.all\(\[([^\]]+)\]\.map\(src", (here / "atlas.js").read_text(encoding="utf-8")).group(1)
    for f in re.findall(r'"(\w+\.js)"', loaded):
        assert f"explorer/{f}" in Path("scripts/netlify-build.sh").read_text() and f'"{f}"' in Path("src/maestro/explore.py").read_text()


def test_title_scenes_name_places_and_airs_the_ride_can_draw():
    from pathlib import Path

    from maestro.atlasbuild import AIRS, SCENES

    js = Path("src/maestro/explorer/ride.js").read_text(encoding="utf-8")
    at, wx = js.split("const AT = {")[1].split("};")[0], js.split("const WX = {")[1].split("};")[0]
    assert all(f"{s}: [" in at for s in SCENES) and all(f"{a}:" in wx for a in AIRS)


def test_lyric_study_holds_counts_only_and_ships_as_a_lens(tmp_path):
    """The lyric-word study (`#atlas/lens/lyric-words`): every word shown has a gloss, series fit the periods, no text
    longer than a word is a lyric, and the file on the site is the curated one."""
    study = json.loads((ROOT / "maestros/atlas/lyric_study.json").read_text(encoding="utf-8"))
    depth = json.loads((ROOT / "maestros/hindi-films/lyric-depth/depth.json").read_text(encoding="utf-8"))
    main, years = B.lyric_lens(study, depth)
    lenses = ROOT / "web/canon/atlas/lenses"
    assert main == json.loads((lenses / "lyric-words.json").read_text(encoding="utf-8"))
    assert years == json.loads((lenses / "lyric-words-years.json").read_text(encoding="utf-8"))
    assert main["songs"] == depth["corpus"]["songs"] == sum(years["songs"])
    assert all(" " not in w and sum(v) >= study["min_songs"] for w, v in years["words"].items())
    shown = {w for i, o in main["turn_words"].values() for w in i + o} | set(main["tracks"]) | set(main["company_all"])
    shown |= {w for b in study["breaks"] for w in b["in"] + b["out"]} | {w for t in main["themes"] for w in t["words"]}
    shown |= {w for ws in main["drivers"]["most"].values() for w in ws}
    assert shown <= set(years["words"])      # every word a visitor can click can be followed year by year
    assert len(main["themes"]) == 26 and {" ".join(t["words"][:2]) for t in main["themes"]} == set(study["theme_names"])
    assert B.lyric_lens(study, None)[1] is None
    assert all(len(v) == len(study["periods"]) for who in main["grammar"].values() for v in who.values())
    n = len(study["periods"])
    assert all(len(rows) == n and all(len(r) == 5 for r in rows) for rows in study["tracks"].values())
    used = set(study["tracks"]) | {r[0] for r in study["moral"]}
    used |= {w for b in study["breaks"] for w in b["in"] + b["out"]}
    used |= {r[0] for v in study["voice"] for r in v["women"] + v["men"]}
    used |= {c[0] for cells in study["company"]["words"].values() for _, cs in cells for c in cs}
    assert used <= set(study["words"])
    assert all(" " not in k and v[0] and v[1] for k, v in study["words"].items())
    for v in study["voice"]:  # the words shown are used by enough songs to publish
        assert all(r[1] * v["women_songs"] / 100 >= study["min_songs"] - .5 for r in v["women"])
        assert all(r[2] * v["men_songs"] / 100 >= study["min_songs"] - .5 for r in v["men"])
