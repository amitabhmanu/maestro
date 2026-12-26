"""The facts a gem shows: one song from several tags, and the audit's ledger."""

from pathlib import Path

import pytest

from maestro.gemfacts import read_fixes, read_names, settle, tidy_title

ATLAS = Path(__file__).parent.parent / "maestros" / "atlas"


def tag(canon, unit, title, film="Jaal", year=1952, by=("Hemant Kumar",), **kw):
    return {"canon": canon, "unit": unit, "title": title, "c": film, "year": year, "by": list(by), **kw}


def test_tidy_title_drops_the_sources_marks():
    assert tidy_title("6 Door Hai Kinara, Gaharee Nadee") == "Door Hai Kinara, Gaharee Nadee"
    assert tidy_title("Dekh Hamen Avaz Na Dena---2") == "Dekh Hamen Avaz Na Dena"
    assert tidy_title("Bade Bedard, Mithi-2 Batiyon Men") == "Bade Bedard, Mithi Batiyon Men"
    assert tidy_title("Ye Zindagi Usi Ki (Part-1)") == "Ye Zindagi Usi Ki (Part-1)"  # a version, not a repeat
    assert tidy_title("24K Magic") == "24K Magic" and tidy_title("Teri Mitti ...") == "Teri Mitti"


def test_settle_joins_one_song_and_keeps_versions_apart():
    rows = settle([tag("hemant", 1, "Ye Rat Ye Chandani Phir Kahan", cm=["S D Burman"]),
                   tag("sahir", 2, "Ye Rat Ye Chandani", film="Jal", ly=["Sahir Ludhianvi"]),
                   tag("lata", 3, "Ye Rat Ye Chandani", by=["Lata Mangeshkar", "Hemant Kumar"]),
                   tag("rafi", 4, "Aap Ke Pahlu (Part-1)", by=["Mohammed Rafi"]),
                   tag("sahir", 5, "Aap Ke Pahlu (Part-2)", by=["Mohammed Rafi"])])
    j = [r["j"] for r in rows]
    assert j[0] == j[1] and len(set(j)) == 4
    # the tags of one song say the same: its short title, its longest kept as `full`, everybody's credits
    assert rows[0]["title"] == rows[1]["title"] == "Ye Rat Ye Chandani" and rows[1]["full"].endswith("Phir Kahan")
    assert rows[1]["cm"] == ["S D Burman"] and rows[0]["ly"] == ["Sahir Ludhianvi"]


def test_settle_ledger_wins_and_reaches_every_tag():
    fixes = {("a", "1"): {"song": "x", "year": "1964", "singers": "Lata Mangeshkar; Mukesh", "archive": "-", "place": "ind"},
             ("b", "2"): {"song": "x"}, ("c", "3"): {"song": "y", "film": "-", "composer": "-"}}
    rows = settle([tag("a", 1, "Right", a="https://archive.org/download/x/y.mp3", ap="p", e="https://archive.org/embed/x/y.mp3",
                       v="https://www.youtube.com/watch?v=abcdefghijk"),
                   tag("b", 2, "Other Name", film="Else", year=1970), tag("c", 3, "Right", cm=["RCA"], ly=["Azmi"])],
                  fixes, {"Azmi": ["Kaifi Azmi"]})
    assert rows[0]["j"] == rows[1]["j"] != rows[2]["j"]
    assert rows[1]["year"] == 1964 and rows[1]["by"] == ["Lata Mangeshkar", "Mukesh"] and rows[1]["p"] == ["ind"]
    assert not {"a", "ap", "e"} & set(rows[0]) and rows[0]["v"]  # the wrong recording goes, the video stays
    assert "c" not in rows[2] and "cm" not in rows[2] and rows[2]["ly"] == ["Kaifi Azmi"]


def test_ledger_files_are_sound(tmp_path):
    assert read_fixes(ATLAS / "gem_fixes.tsv") and read_names(ATLAS / "gem_names.tsv")["Silk Sonic"] == []
    bad = tmp_path / "f.tsv"
    head = "canon\tunit\tfield\tvalue\tsource\n"
    for row in ("a\t1\tcolour\tred\tme\n", "a\t1\tyear\t1964\t\n", "a\t1\tyear\t1964\tme\na\t1\tyear\t1965\tme\n"):
        bad.write_text(head + row, encoding="utf-8")
        with pytest.raises(ValueError):
            read_fixes(bad)


def test_a_video_that_is_another_take_is_named_and_a_wrong_one_goes():
    rows = [{"canon": "a", "unit": 1, "title": "Magic Man", "year": 1975, "by": ["Heart"], "v": "https://www.youtube.com/watch?v=x", "e": "https://www.youtube-nocookie.com/embed/x"},
            {"canon": "a", "unit": 2, "title": "Mera Gana", "year": 1981, "v": "https://www.youtube.com/watch?v=y", "e": "https://www.youtube-nocookie.com/embed/y"}]
    live, gone = settle(rows, {("a", "1"): {"take": "live"}, ("a", "2"): {"youtube": "-"}})
    assert live["tk"] == "live" and live["e"]
    assert "v" not in gone and "e" not in gone


def test_a_video_moves_to_the_version_it_plays():
    rows = [{"canon": "a", "unit": 1, "title": "Zindagi Bhar", "by": ["Lata", "Rafi"], "v": "https://www.youtube.com/watch?v=AAAAAAAAAAA", "e": "https://www.youtube-nocookie.com/embed/AAAAAAAAAAA"},
            {"canon": "a", "unit": 2, "title": "Zindagi Bhar", "by": ["Rafi"]}]
    duet, solo = settle(rows, {("a", "1"): {"youtube": "-"}, ("a", "2"): {"youtube": "AAAAAAAAAAA"}})
    assert "v" not in duet and solo["e"].endswith("AAAAAAAAAAA")


def test_a_found_video_or_archive_recording_is_put_in_place():
    found = {"BBBBBBBBBBB": {"v": "https://www.youtube.com/watch?v=BBBBBBBBBBB", "e": "https://www.youtube-nocookie.com/embed/BBBBBBBBBBB"},
             "CCCCCCCCCCC": {"v": "https://www.youtube.com/watch?v=CCCCCCCCCCC"}}
    rows = [{"canon": "a", "unit": 1, "title": "Chura Liya", "v": "https://www.youtube.com/watch?v=CCCCCCCCCCC"},
            {"canon": "b", "unit": 2, "title": "Pal Pal"},
            {"canon": "c", "unit": 3, "title": "Ae Dil"}]
    linked, kept, heard = settle(rows, {("a", "1"): {"youtube": "BBBBBBBBBBB"}, ("b", "2"): {"youtube": "CCCCCCCCCCC"},
                                        ("c", "3"): {"archive": "item-1/Ae Dil.mp3"}}, found=found)
    assert linked["e"].endswith("BBBBBBBBBBB") and linked["v"].endswith("BBBBBBBBBBB")
    assert kept["v"].endswith("CCCCCCCCCCC") and "e" not in kept  # YouTube does not let it be embedded
    assert heard["a"] == "https://archive.org/download/item-1/Ae%20Dil.mp3" and heard["e"].startswith("https://archive.org/embed/item-1/")
    with pytest.raises(ValueError):
        settle([{"canon": "a", "unit": 1, "title": "X"}], {("a", "1"): {"youtube": "DDDDDDDDDDD"}}, found=found)
