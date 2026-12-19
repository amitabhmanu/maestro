"""Singable translations: where copyrighted words may live, syllable fit, WebVTT and the site file."""

import json
from pathlib import Path

import pytest

from maestro.lyrics import Policy, check_snapshot, check_translations
from maestro.translations import (FORMAT, english_syllables, fit, load, morae, problems, site_file, vtt)

ROOT = Path(__file__).resolve().parents[1]


def _t(**kw):
    t = {"format": FORMAT, "unit": 7, "title": "Yo soy", "lang": "es", "_private": False, "_file": "x.json",
         "rights": {"status": "public_domain", "basis": "Marti died in 1895"},
         "lines": [{"orig": "Yo soy un hombre sincero", "units": 8, "sing": "I am a man true and honest"},
                   {"orig": "de donde crece la palma", "units": 8, "sing": "from where the palm trees are growing"}]}
    t.update(kw)
    return t


def test_public_folder_takes_only_public_domain_words():
    assert problems(_t()) == []
    bad = problems(_t(rights={"status": "copyrighted", "basis": "Jobim died in 1994"}))
    assert any("not marked public domain" in p for p in bad)
    assert any("not marked public domain" in p for p in problems(_t(rights={"status": "public_domain"})))  # no basis
    assert problems(_t(rights={"status": "copyrighted"}, _private=True)) == []  # private folder: allowed


def test_syllables_and_fit():
    assert english_syllables("I am a man true and honest") == 8
    assert morae("uta wa chakkiri-bushi") == 9
    assert morae("otoko wa Jirochō") == 8
    assert [r["fit"] for r in fit(_t())] == ["ok", "ok"]
    off = _t(lines=[{"orig": "Yo soy un hombre sincero", "units": 8, "sing": "I am"}])
    assert fit(off)[0]["fit"] == "off"


def test_vtt_uses_taps_else_estimates():
    t = _t()
    assert "00:00:03.400 --> 00:00:06.800" in vtt(t) and "estimated" in vtt(t)
    timed = vtt(_t(times=[1.5, 9.25]))
    assert "00:00:01.500 --> 00:00:09.250" in timed and "estimated" not in timed
    assert "I am a man true and honest" in timed and "Yo soy un hombre sincero" in timed


def test_site_file_needs_the_units_title():
    snap = {"units": [{"id": 7, "title": "Yo soy"}, {"id": 8, "title": "Other"}]}
    data, skipped = site_file([_t(), _t(unit=8, _file="y.json")], snap, "celia-cruz")
    assert list(data["songs"]) == ["7"] and len(skipped) == 1
    assert data["songs"]["7"]["fit"][0]["fit"] == "ok" and "_file" not in data["songs"]["7"]


def test_lyrics_check_reads_translation_files(tmp_path):
    policy = Policy({"legal": {"lyrics": "first_line_only", "purpose": "personal_then_foss"}})
    ok = {"format": FORMAT, "songs": {"7": {"title": "a", "rights": {"status": "public_domain", "basis": "old"}}}}
    p = tmp_path / "t.json"
    p.write_text(json.dumps(ok))
    assert check_snapshot(p, policy)["ok"]
    ok["songs"]["8"] = {"title": "b", "rights": {"status": "copyrighted", "basis": "new"}}
    p.write_text(json.dumps(ok))
    assert not check_snapshot(p, policy)["ok"]


def test_repo_translations_are_public_domain_and_fit():
    for slug in ("umm-kulthum", "celia-cruz", "hibari"):
        pack = ROOT / "maestros" / slug
        assert check_translations(pack)["ok"], slug
    pytest.importorskip("pronouncing")  # the fit counts use the CMU dictionary (extra `translate`)
    for slug in ("umm-kulthum", "celia-cruz", "hibari"):
        for t in load(ROOT / "maestros" / slug):
            assert t["lines"] and all(r["fit"] != "off" for r in fit(t)), t["_file"]
