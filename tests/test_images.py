from maestro import images as I

PAGE = """<html><body><div id="mw-content-text"><div class="fullImageLink"></div>
<div class="fileInfo">(954 × 642 pixels, file size: 384 KB, MIME type: <span class="mime-type">image/jpeg</span>)</div>
<table><tr><td id="fileinfotpl&#95;aut" class="fileinfo-paramfield">Author</td><td>India Post, <a href="x">Government of India</a></td></tr>
<tr><td id="fileinfotpl&#95;src">Source</td><td>[1]</td></tr></table>
<span class="licensetpl&#95;short" style="display:none;">CC BY-SA 4.0</span>
<span class="licensetpl&#95;link" style="display:none;">https://creativecommons.org/licenses/by-sa/4.0</span>
<span class="licensetpl&#95;attr&#95;req" style="display:none;">true</span>
<span class="licensetpl&#95;attr" style="display:none;">Photo by A. Person</span>
</div><div class="printfooter"></div></body></html>"""


def test_parse_and_accept_free_licence():
    info = I.parse_file_page(PAGE)
    assert info["licences"] == ["CC BY-SA 4.0"] and info["width"] == 954 and info["mime"] == "image/jpeg"
    assert info["author"] == "India Post, Government of India" and info["attribution"] == "Photo by A. Person"
    assert I.verdict(info) == ("accepted", "", "CC BY-SA 4.0")
    assert I.credit_line(info, "CC BY-SA 4.0") == "Photo by A. Person / Wikimedia Commons, CC BY-SA 4.0"


def test_verdicts_for_unfree_unknown_and_flagged_files():
    base = {"licences": [], "trouble": "", "missing": False}
    assert I.verdict({**base, "licences": ["Public domain"]})[0] == "accepted"
    assert I.verdict({**base, "licences": ["PD-US-no notice"]})[0] == "accepted"
    assert I.verdict({**base, "licences": ["GFDL"]})[0] == "rejected"
    assert I.verdict({**base, "licences": ["GFDL", "CC BY 3.0"]}) == ("accepted", "", "CC BY 3.0")
    assert I.verdict({**base, "licences": ["CC BY-NC 2.0"]})[0] == "review"
    assert I.verdict({**base, "licences": ["GPL"]})[0] == "rejected"
    assert I.verdict({**base, "licences": ["GPL", "CC BY-SA 4.0"]})[0] == "accepted"
    assert I.verdict(base) == ("rejected", "no machine-readable licence", "")
    assert I.verdict({**base, "licences": ["CC0"], "trouble": "Nominated for deletion"})[0] == "rejected"
    assert I.verdict({"missing": True})[0] == "rejected"
    flagged = PAGE.replace("</div><div class=\"printfooter\">", "This file has been nominated for deletion.</div><div class=\"printfooter\">")
    assert I.verdict(I.parse_file_page(flagged))[0] == "rejected"


def test_file_names_and_thumbnails():
    assert I.norm_file("http://commons.wikimedia.org/wiki/Special:FilePath/Mohammed%20Rafi%202016%20postcard%20of%20India.jpg") \
        == "Mohammed_Rafi_2016_postcard_of_India.jpg"
    assert I.thumb_url("Mohammed Rafi 2016 postcard of India.jpg", 120) == (
        "https://upload.wikimedia.org/wikipedia/commons/thumb/1/14/Mohammed_Rafi_2016_postcard_of_India.jpg/"
        "120px-Mohammed_Rafi_2016_postcard_of_India.jpg")
    assert I.thumb_url("Logo.svg", 120).endswith("/120px-Logo.svg.png")


class _Page:
    def __init__(self, status, body=""):
        self.status, self.text = status, body


class _Fetcher:
    def __init__(self):
        self.urls = []

    def fetch(self, url):
        self.urls.append(url)
        return _Page(404) if "Gone" in url else _Page(200, PAGE)


def test_merge_check_and_report(tmp_path):
    found = [{"subject": "Q1", "kind": "film", "label": "A", "year": 1950, "group": "hindi-films 1950s",
              "role": "poster", "file": "A.jpg"},
             {"subject": "Q2", "kind": "maestro", "label": "B", "year": "", "group": "maestros", "role": "portrait",
              "file": "A.jpg"},
             {"subject": "Q3", "kind": "film", "label": "C", "year": 1951, "group": "hindi-films 1950s",
              "role": "still", "file": "Gone.jpg"}]
    rows = I.merge([], found)
    f = _Fetcher()
    assert I.check(rows, f) == 2 and len(f.urls) == 2  # a file two subjects share is read once
    assert f.urls[0].endswith("File:A.jpg")  # maestros first
    assert {r["subject"]: r["status"] for r in rows} == {"Q1": "accepted", "Q2": "accepted", "Q3": "rejected"}
    p = tmp_path / "images.tsv"
    I.write_ledger(p, rows)
    back = I.read_ledger(p)
    assert len(back) == 3 and I.merge(back, found[:1])[0]["status"] in ("accepted", "rejected")
    assert I.check(back, f) == 0  # nothing left unchecked
    s = I.report(back, tmp_path / "rep")
    assert s["hindi-films 1950s"] == {"files": 2, "accepted": 1, "rejected": 1, "review": 0, "unchecked": 0,
                                      "subjects": 2, "with_accepted": 1}
    assert (tmp_path / "rep" / "credits.json").exists() and (tmp_path / "rep" / "rejected.csv").exists()


def test_site_writes_portraits_and_credits(tmp_path):
    rows = [
        {"subject": "Q1", "kind": "maestro", "label": "A", "year": "", "group": "maestros", "role": "", "file": "A.jpg",
         "status": "accepted", "credit_line": "X / Wikimedia Commons, CC BY 4.0", "licence_url": "https://cc/by"},
        {"subject": "Q2", "kind": "film", "label": "F <b>", "year": "1950", "group": "hindi-films 1950s", "role": "poster",
         "file": "F.jpg", "status": "accepted", "credit_line": "Public domain", "licence_url": ""},
        {"subject": "Q3", "kind": "maestro", "label": "C", "year": "", "group": "maestros", "role": "", "file": "C.jpg",
         "status": "rejected", "credit_line": "", "licence_url": ""},
    ]
    n = I.site(rows, tmp_path)
    assert n == {"portraits": 1, "credited": 2}
    import json
    imgs = json.loads((tmp_path / "canon" / "images.json").read_text())["maestros"]
    assert list(imgs) == ["Q1"] and imgs["Q1"]["thumb"].endswith("/250px-A.jpg")
    page = (tmp_path / "credits.html").read_text()
    assert "F &lt;b&gt;" in page and "C.jpg" not in page and page.index("Maestros") < page.index("Hindi films")


CREATOR_PAGE = """<link rel="canonical" href="https://commons.wikimedia.org/wiki/File:Bach_portrait.jpg">
<table><tr><td id="fileinfotpl_aut" class="fileinfo-paramfield">Author</td>
<td><div class="commons-creator vcard"><style>.mw-parser-output .commons-creator-table{color:inherit}</style>
<table class="commons-creator-table"><tr><th><span class="fn" id="creator"><bdi><a href="x"><span title="painter">Elias Gottlob Haussmann</span></a></bdi></span>&#160;(1695&#8211;1774)</th></tr>
<tr><td>Description</td><td>German painter</td></tr></table></div></td></tr>
<tr><td id="fileinfotpl_src">Source</td><td>somewhere</td></tr></table>
<span class="licensetpl_short">Public domain</span>"""


def test_creator_template_gives_the_name_and_styles_are_not_text(tmp_path):
    info = I.parse_file_page(CREATOR_PAGE)
    assert info["author"] == "Elias Gottlob Haussmann"
    assert I._text("<style>.a{b:c}</style>Ann <b>Lee</b>") == "Ann Lee"
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "p.html").write_text(CREATOR_PAGE, "utf-8")
    rows = [{"file": "Bach_portrait.jpg", "status": "accepted", "reason": "", "author": ".mw-parser-output x",
             "credit_line": ".mw-parser-output x / Wikimedia Commons, Public domain", "checked": "2026-12-11"},
            {"file": "Gone.jpg", "status": "rejected", "reason": "file not on Commons", "checked": "2026-12-11"}]
    assert I.reparse(rows, raw) == 1
    assert rows[0]["credit_line"] == "Elias Gottlob Haussmann / Wikimedia Commons, Public domain"
    assert rows[1]["reason"] == "file not on Commons"


def test_video_thumbnail_is_a_frame():
    assert I.thumb_url("Awaara (1951).webm", 250) == (
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4e/Awaara_%281951%29.webm/250px--Awaara_%281951%29.webm.jpg")


def test_film_extras_frames_and_category_posters():
    class Page:
        def __init__(self, status, text=""):
            self.status, self.text = status, text

    cat = ('<div id="mw-subcategories"><a href="/wiki/Category:Casablanca_(film)_posters">x</a>'
           '<a href="/wiki/Category:Humphrey_Bogart">y</a></div>'
           '<div id="mw-category-media"><a href="/wiki/File:Casablanca_lobby_card.jpg">a</a>'
           '<a href="/wiki/File:Bogart_1942.jpg">b</a><a href="/wiki/File:Casablanca_trailer.webm">c</a></div>'
           '<div class="printfooter"><a href="/wiki/File:Footer_poster.jpg">z</a></div>')
    sub = '<div id="mw-category-media"><a href="/wiki/File:Casablanca_poster.jpg">p</a></div>'
    seen = []

    class F:
        def fetch(self, url):
            seen.append(url)
            return Page(200, sub if url.endswith("posters") else cat) if "Casablanca" in url else Page(404)

    files, subs = I.category_files(cat)
    assert files == ["Casablanca_lobby_card.jpg", "Bogart_1942.jpg", "Casablanca_trailer.webm"]
    assert subs == ["Casablanca_(film)_posters", "Humphrey_Bogart"]
    regs = {"hw": {"films": [{"wikidata": "Q1", "title": "Casablanca", "year": 1942},
                             {"wikidata": "Q2", "title": "Has poster", "year": 1950},
                             {"wikidata": "Q3", "title": "Awaara", "year": 1951}]}}
    media = [{"subject": "Q3", "kind": "commons_video", "status": "playable", "id": "Awaara_(1951).webm"}]
    ledger = [{"subject": "Q2", "role": "poster", "status": "accepted", "file": "x.jpg"}]
    import maestro.images as mod
    asked = []
    old = mod.sparql
    mod.sparql = lambda q, ua: (asked.append(q), [{"i": {"value": "http://www.wikidata.org/entity/Q1"},
                                                  "c": {"value": "Casablanca (film)"}}])[1]
    try:
        rows = I.film_extras(regs, media, ledger, F(), "ua", log=lambda m: None)
    finally:
        mod.sparql = old
    assert "wd:Q2" not in asked[0] and "wd:Q1" in asked[0]
    got = {(r["subject"], r["role"], r["file"]) for r in rows}
    assert got == {("Q3", "frame", "Awaara_(1951).webm"), ("Q1", "still", "Casablanca_lobby_card.jpg"),
                   ("Q1", "poster", "Casablanca_poster.jpg")}
    assert len(seen) == 2 and rows[0]["group"] == "hw 1950s"
