"""Parsers of the W4 pilots' pack readers (Umm Kulthum, Hibari Misora, Fela Kuti)."""

import importlib.util

from conftest import ROOT


def _load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_arwiki_list_rows_films_and_lost_songs():
    m = _load(ROOT / "maestros/umm-kulthum/extractors/arwiki_list.py")
    page = """<h2>العشرينيات</h2><table><tr><th>السنة</th><th>اسم الأغنية</th><th>كلمات</th><th>لحن</th>
    <th>المقام</th><th>القالب</th><th>النوع</th></tr>
    <tr><td>1924</td><td>لي لذة</td><td>أ</td><td>ب</td><td>حجاز</td><td>قصيدة</td><td>عاطفي</td></tr>
    <tr><td>1925</td><td><s id="x">غيري على السلوان قادر</s></td><td>أ</td><td>ب</td><td></td><td>دور</td><td></td></tr></table>
    <h2>الأفلام</h2><table><tr><th></th><th>السنة</th><th>اسم الفيلم</th><th>اسم الأغنية</th><th>كلمات</th>
    <th>لحن</th><th>المقام</th><th>القالب</th><th></th></tr>
    <tr><td></td><td>1936</td><td>وداد</td><td>يا بشير الأنس</td><td>أحمد رامي</td><td>زكريا أحمد</td><td>عجم</td><td>طقطوقة</td><td></td></tr>
    <tr><td></td><td>1957</td><td>رابعة العدوية</td><td>حانة الأقدار</td><td>ط</td><td>م</td><td></td><td>قصيدة</td><td></td></tr></table>"""
    rows = m.parse(page)
    assert [(r["title"], r["lost"], r["is_film"]) for r in rows] == [
        ("لي لذة", False, False), ("غيري على السلوان قادر", True, False),
        ("يا بشير الأنس", False, True), ("حانة الأقدار", False, False)]
    assert rows[2]["film"] == "وداد" and rows[2]["composer"] == "زكريا أحمد"


def test_jawiki_singles_sides_reissues_and_ai():
    m = _load(ROOT / "maestros/hibari/extractors/jawiki_singles.py")
    page = """<h2>ディスコグラフィー</h2><h3>シングル</h3><table><tr><th></th><th>発売日</th><th>タイトル</th>
    <th>型番</th><th>備考</th></tr>
    <tr><td>3</td><td>1950年3月20日</td><td>涙の紅バラ/私のボーイフレンド</td><td>A736</td><td></td></tr>
    <tr><td>364</td><td>2015年5月29日</td><td>八月五日の夜だった</td><td></td><td>再発売。</td></tr>
    <tr><td>367</td><td>2019年12月18日</td><td>あれから</td><td></td><td>人工知能(AI)</td></tr></table>"""
    s = m.parse(page)
    assert s[0]["sides"] == ["涙の紅バラ", "私のボーイフレンド"] and s[0]["date"] == "1950-03-20"
    assert (s[1]["reissue"], s[2]["ai"]) == (True, True)


def test_fela_discography_songs_from_notes():
    m = _load(ROOT / "maestros/fela/extractors/wikipedia_discography.py")
    page = """<table class="wikitable"><tr><th>Year</th><th>Title</th><th>Notes</th><th>Label</th></tr>
    <tr><td>1976</td><td>Zombie</td><td>b/w "Mister Follow Follow"; the 2001 CD adds "Mistake"</td><td>C</td></tr>
    <tr><td>1972</td><td>Shakara</td><td>"Lady" / "Shakara (Oloje)"</td><td>E</td></tr>
    <tr><td>1979</td><td>Unknown Soldier (Part 1 &amp; 2)</td><td></td><td>P</td></tr></table>"""
    a = m.parse(page)
    assert [x["songs"] for x in a] == [["Zombie", "Mister Follow Follow"], ["Lady", "Shakara (Oloje)"],
                                       ["Unknown Soldier"]]
