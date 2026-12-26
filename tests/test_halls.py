"""The maestros page's halls (26 Dec 2026): data-driven shelving of every maestro on the picker."""

import json
from pathlib import Path

from maestro import atlas as A
from maestro import halls as H

ROOT = Path(__file__).resolve().parent.parent
ROWS = H.load(A.DEFAULT_DIR / H.FILE if A.DEFAULT_DIR.is_absolute() else ROOT / A.DEFAULT_DIR / H.FILE)
CAT = json.loads((ROOT / "src/maestro/explorer/catalogue.json").read_text(encoding="utf-8"))


def _group(at, **m):
    return H.group_of(at, ROWS, {"name": "X", "region": "South Asia", "country": "India", **m})


def test_table_is_sound_and_every_maestro_has_a_group():
    at = A.load()
    assert H.problems(ROWS, at) == []
    assert [m["name"] for m in CAT["maestros"] if H.group_of(at, ROWS, m) is None] == []


def test_indian_classical_is_its_own_hall_not_film():
    at = A.load()
    hall = {r["id"]: r["parent"] for r in ROWS}
    for m in CAT["maestros"]:
        if m.get("collection") == "Indian classical":
            assert hall[H.group_of(at, ROWS, m)] == "indian-classical", m["name"]
    assert _group(at, roles=["composer"], atlas_genre="carnatic") == "carnatic-composers"
    assert _group(at, roles=["instrumentalist"], atlas_genre="hindustani") == "hindustani-instrumental"
    assert _group(at, roles=["lyricist"], genre="Hindi film lyrics") == "hindi-film-lyricists"
    assert _group(at, roles=["composer"], genre="Tamil film music") == "regional-film"


def test_a_named_group_wins_and_unknown_ones_are_reported():
    at = A.load()
    assert _group(at, roles=["singer"], atlas_genre="hindustani", hall="hindustani-instrumental") == "hindustani-instrumental"
    bad = ROWS + [{"id": "x", "name": "X", "parent": "nowhere", "genres": ["no-such"], "places": [], "labels": [], "roles": []}]
    assert len(H.problems(bad, at)) == 2


def test_build_lists_each_maestro_once_with_their_canon():
    at = A.load()
    cat = {"maestros": [{"name": "Ravi Shankar", "wikidata": "Q1", "country": "India", "roles": ["instrumentalist"], "atlas_genre": "hindustani"},
                        {"name": "ravi shankar", "country": "India", "roles": ["instrumentalist"], "atlas_genre": "hindustani"},
                        {"name": "Vilayat Khan", "wikidata": "Q2", "country": "India", "roles": ["instrumentalist"], "atlas_genre": "hindustani"}]}
    canons = {"ravi-shankar": {"name": "Ravi Shankar", "qid": "Q1", "n": 9}, "stray": {"name": "Stray", "qid": "Q9", "n": 2}}
    out = H.build(at, ROWS, cat, canons, {"Q1": {"thumb": "t", "credit": "c"}})
    assert [(m["name"], m.get("slug"), m["group"]) for m in out["maestros"]] == [
        ("Ravi Shankar", "ravi-shankar", "hindustani-instrumental"), ("Vilayat Khan", None, "hindustani-instrumental"),
        ("Stray", "stray", None)]
    assert out["maestros"][0]["thumb"] == "t" and out["halls"][0]["id"] == "indian-classical"
