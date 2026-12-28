"""Indian classical canons (26 Dec 2026): raga, tala and form from recording titles, raga tables in layers,
kriti openings, and a composer's list with raga and tala columns."""

from pathlib import Path

from maestro.extractors.wikipedia_song_table import parse
from maestro.ragatitle import read
from maestro.resolve import opening_similarity
from maestro.styles import Names, load_table

LEX = Path(__file__).resolve().parent.parent / "maestros"
HINDUSTANI = [LEX / "hindi-films/lexicon/ragas.tsv", LEX / "indian-classical/lexicon/hindustani-ragas.tsv",
              LEX / "indian-classical/lexicon/carnatic-ragas.tsv"]
CARNATIC = [HINDUSTANI[2], HINDUSTANI[0], HINDUSTANI[1]]


def test_titles_name_raga_tala_and_form():
    n = Names(load_table(HINDUSTANI))
    got = read("Raga Ramkali: Khayal Vilambit And Druit In Teentaal", n)
    assert got["raga"] == "Ramkali" and got["tala"] == ["Teental"] and set(got["form"]) == {"khayal", "vilambit", "drut"}
    assert read("Chandra Kauns (Raga)", n)["raga"] == "Chandrakauns"
    assert read("Dhun Mishra Pahadi", n)["raga"] == "Pahadi"
    assert read("Bhimpalási", n)["raga"] == "Bhimpalasi"
    assert "raga" not in read("Bahar Aayi", n)  # a song title holding a raga's word is not a raga
    assert read("Raga: Devgiri Bilawal", n)["raga"] == "Devgiri Bilawal"
    assert read("Offering", n) == {}


def test_layered_tables_keep_carnatic_names_for_carnatic_canons():
    assert Names(load_table(HINDUSTANI)).names("Kalyāṇi") == ["Yaman"]
    c = Names(load_table(CARNATIC))
    assert c.names("Kalyāṇi") == ["Kalyani"] and c.names("Yaman") == ["Yaman"]
    assert c.names("Tōdi") == ["Todi"] and c.names("Shankarābharanam") == ["Shankarabharanam"]


def test_kriti_openings_match_across_spellings():
    assert opening_similarity("01 sadhinchene", "sadhincene o manasa") == 1.0
    assert opening_similarity("brochevarevare", "brocevarevare raghupate") == 1.0
    assert opening_similarity("rama rama", "rama nannu brovara") == 0.0  # too short to match by opening


def test_song_table_reads_raga_and_tala_columns():
    page = """<h2>Other Kritis</h2><table class="wikitable"><tr><th>Composition</th><th>Raga</th><th>Tāḷa</th></tr>
    <tr><td>Jagadānanda kāraka జగదానంద కారక</td><td>Nāṭa</td><td>Ādi</td></tr></table>"""
    (row,) = parse(page)
    assert row["title"] == "Jagadānanda kāraka" and row["names"] == "జగదానంద కారక"
    assert row["raga"] == "Nāṭa" and row["tala"] == "Ādi"
