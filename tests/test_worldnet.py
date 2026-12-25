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
    pytest.importorskip("igraph")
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
