"""The world network's rules on small made-up data: who counts as having met whom, and which name is whose."""

import json

import pytest

from maestro import worldnet as W

FACTS = {  # id: (label, articles, born, died, occupation or group class, country)
    "Q1": ("Teacher", 30, 1887, 1979, "Q639669", "Q142"), "Q2": ("Pupil", 10, 1927, 2021, "Q639669", "Q668"),
    "Q3": ("Old Poet", 50, 1797, 1869, "Q639669", "Q668"), "Q4": ("Asha Example", 40, 1933, None, "Q639669", "Q668"),
    "Q5": ("The Band", 60, 1960, None, "Q215380", "Q30"), "Q6": ("City Orchestra", 60, 1880, None, "Q42998", "Q30"),
    "Q7": ("John Smith", 5, 1930, None, "Q639669", "Q30"), "Q8": ("John Smith", 6, 1940, None, "Q639669", "Q30"),
    "Q9": ("Late Star", 100, 1970, None, "Q639669", "Q30"), "Q10": ("Drummer", 3, 1940, None, "Q639669", "Q30"),
    "Q11": ("Farah Khan", 3, 1960, None, "Q639669", "Q30"),
}


@pytest.fixture
def raw(tmp_path):
    (tmp_path / "links").mkdir()
    (tmp_path / "nodes").mkdir()
    for f in W.LINKS:
        (tmp_path / "links" / f"{f}.tsv").write_text("")
    put = lambda name, rows: (tmp_path / "links" / f"{name}.tsv").write_text("".join("\t".join(r) + "\n" for r in rows))
    put("teach1", [("Q2", "Q1")])
    put("memb1", [("Q10", "Q5"), ("Q10", "Q6"), ("Q2", "Q6")])
    put("memb2", [("Q10", "Q5")])
    put("w_cp", [("Q100", "Q2", "Q4"), ("Q101", "Q3", "Q4"), *[("Q102", "Q7", x) for x in ("Q4", "Q5", "Q9", "Q10")]])
    put("w_cl", [("Q100", "Q2", "Q4")])
    put("w_pp", [("Q102", "Q4", "Q9")])
    put("infl", [("Q9", "Q5")])
    (tmp_path / "occ.tsv").write_text("Q639669\n")
    (tmp_path / "grp.tsv").write_text("Q215380\nQ42998\n")
    (tmp_path / "big.tsv").write_text("Q42998\n")
    facts, labels = [], []
    for q, (name, known, born, died, cls, country) in FACTS.items():
        labels.append((q, str(known), name, ""))
        group = cls in ("Q215380", "Q42998")
        facts += [(q, "P31", cls if group else "Q5"), (q, "P495" if group else "P27", country)]
        facts += [] if group else [(q, "P106", cls)]
        facts.append((q, "P571" if group else "P569", f"{born}-01-01T00:00:00Z"))
        if died:
            facts.append((q, "P570", f"{died}-01-01T00:00:00Z"))
    for n, rows in (("labels", labels), ("facts", facts)):
        (tmp_path / "nodes" / f"0.{n}.tsv").write_text("".join("\t".join(r) + "\n" for r in rows))
    return tmp_path


def test_links_keep_contact_apart_from_repertoire(raw):
    nodes, links = W.load_nodes(raw), W.Links()
    out = W.wikidata_links(raw, nodes, links)
    e = {k: set(v) for k, v in links.e.items()}
    assert e[("Q1", "Q2")] == {"t"} and links.to[("Q1", "Q2", "t")] == {"Q1"}
    assert links.e[("Q10", "Q5")]["b"][0] == 1  # stated twice, counted once
    assert links.e[("Q2", "Q4")]["w"][0] == 1  # one work, two sorts of credit
    assert e[("Q3", "Q4")] == {"p"} and links.to[("Q3", "Q4", "p")] == {"Q3"}  # a poet dead for decades is never met
    assert e[("Q4", "Q7")] == {"p"}  # four performers: a standard
    assert ("Q4", "Q9") not in e  # its singers did not meet on it
    assert not any("Q6" in k for k in e) and out["orchestra, choir or very large group"] == 2
    assert e[("Q5", "Q9")] == {"i"}
    ids, es, _, _ = W.giant(links)
    assert set(ids) == {"Q1", "Q2", "Q4"} and len(es) == 2


def test_names_join_one_fitting_musician(raw):
    m = W.Matcher(W.load_nodes(raw))
    assert m.node("Late Star", [1995], "north-america") == "Q9"
    assert m.node("Late Star", [1950], "north-america") == "n:north-america:late star"  # not born yet
    assert m.node("John Smith", [1970], "europe") == "n:europe:john smith" and m.clash["John Smith"] == 1
    assert m.node("Farah Khan", [1990], "south-asia") == "n:south-asia:farah khan"  # an obscure namesake elsewhere
    assert m.node("Drummer", [1970], "south-asia") is None  # one word, not well known


def test_song_after_death_is_no_meeting(raw):
    n = W.load_nodes(raw)
    assert W.met(n["Q1"], n["Q2"], 1960)
    assert not W.met(n["Q1"], n["Q2"], 2005)
    assert not W.met(n["Q3"], n["Q4"])


def test_build_writes_the_map(raw, tmp_path, monkeypatch):
    nodes, links = W.load_nodes(raw), W.Links()
    W.wikidata_links(raw, nodes, links)
    ids, es, outside, islands = W.giant(links)
    m = W.measure(ids, es, nodes, samples=3)
    pos = W.layout(m["graph"], m["group"])
    f = W.export(tmp_path / "out", nodes, links, {}, ids, es, outside, islands, m, pos, {"Q100": ("A Song", 1977)}, {}, {}, "2026-12-25")
    assert f["bridges"][0]["name"] == "Pupil" and f["teachers"] == [{"name": "Teacher", "i": f["teachers"][0]["i"], "n": 1}]
    d = json.loads((tmp_path / "out" / "map.json").read_text())
    x = json.loads((tmp_path / "out" / "examples.json").read_text())
    assert d["people"]["name"][0] == "Pupil" and len(d["links"]["b"]) == 2 == len(x["of"])
    assert "A Song\t\t1977" in x["text"]


def test_south_asian_credits_join_one_name(raw):
    m = W.Matcher(W.load_nodes(raw))
    assert m.node("Ustad Asha Example", [1970], "south-asia") == "Q4"
    assert m.node("Shivkumar Sharma", [1970], "south-asia") == m.node("Pandit Shiv Kumar Sharma", [1980], "south-asia")
    assert m.node("Female voice", [1990], "south-asia") is None and m.count["not a name"] == 1
    m.mean("Aasha Exampel", "Q4")
    assert m.node("Aasha Exampel", [1970], "south-asia") == "Q4"


def test_cited_links_and_who_stands_between(raw, tmp_path):
    src = "https://example.org/page"
    lineages = tmp_path / "lineages.tsv"
    lineages.write_text("# note\nteacher\tpupil\trelation\tschool\tsource\tevidence\n"
                        f"Allauddin Example\tAsha Example\tteacher\tmaihar\t{src}\tsays so\n"
                        f"Allauddin Example\tAnnapurna Example\tparent\tmaihar\t{src}\tsays so\n"
                        "Allauddin Example\tNikhil Example\tteacher\tmaihar\tno source\t\n")
    cited = tmp_path / "maestro_links.tsv"
    cited.write_text("person\tperson_id\trelation\tother\tother_id\tsource\tevidence\n"
                     f"Pupil\tQ2\tpupil of\tNew Teacher\tQ900\t{src}\tsays so\n"
                     f"New Teacher\tQ900\ttaught\tLate Star\tQ9\t{src}\tsays so\n"
                     f"Drummer\tQ10\tinfluenced by\tLate Star\tQ9\t{src}\tsays so\n")
    nodes, links = W.load_nodes(raw), W.Links()
    assert dict(W.lineage_links(lineages, nodes, W.Matcher(nodes), links)) == {"teaching": 1, "family": 1}
    guru = "n:south-asia:allauddin example"
    assert links.to[("Q4", guru, "t")] == {guru} and not any("nikhil" in q for q in nodes)
    assert dict(W.cited_links(cited, nodes, links)) == {"pupil of": 1, "taught": 1, "influenced by": 1}
    p = W.maestro_pairs(links, nodes, ["Q2", "Q9", "Q10", "Q4"])
    assert p["pairs"] == 6 and p["steps"] == {"2": 1}  # through the teacher both had, though we have no canon for them
    assert p["shared_teachers"] == [{"id": "Q900", "name": "New Teacher", "pupils": ["Late Star", "Pupil"]}]
    assert p["alone"] == ["Drummer"] and [x["id"] for x in p["between"]] == ["Q900"]


def test_namesakes_and_an_undated_poet_make_no_meeting(raw, tmp_path):
    (tmp_path / "network_namesakes.tsv").write_text(
        "# note\nname\troles\tfrom\tto\tshown\tnote\nAsha Example\tcomposer,lyricist\t2010\t2030\tAsha Example, of film music\tx\n")
    nodes = W.load_nodes(raw)
    m = W.Matcher(nodes)
    W.meant_names(m, {"maestros": []}, tmp_path, {})
    assert m.who("Ustad Asha Example", ["composer"], 2014) == "Asha Example, of film music"
    assert m.who("Asha Example", ["singer"], 2014) == m.who("Asha Example", ["composer"], 1970) == "Asha Example"
    # a composer who died before recording: an undated name on their work is not someone they met, nor are two such names
    web = tmp_path / "web"
    (web / "canon").mkdir(parents=True)
    (web / "canon" / "index.json").write_text(json.dumps({"maestros": [
        {"slug": "old", "name": "Old Composer", "wikidata": "Q800", "file": "canon/old.json"}]}))
    (web / "canon" / "old.json").write_text(json.dumps({"maestro": {"name": "Old Composer"}, "people": {}, "units": [
        {"tier": "A", "title": "Kriti", "credits_unlinked": [{"name": "Ancient Poet"}, {"name": "Village Bard"}]}]}))
    nodes["Q800"] = W.Node("Q800", "Old Composer", born=1767, died=1847, region="south-asia", human=True, musical=True)
    links = W.Links()
    W.canon_links(web, {}, nodes, m, links, {})
    assert len(links.e) == 2 and all(set(v) == {"p"} for v in links.e.values())
