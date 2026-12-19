from maestro.extractors.wikipedia_song_table import parse

PAGE = """<h2>Main songs</h2><table class="wikitable"><tr><th>Song</th><th>Core catalogue release(s)</th>
<th>Songwriter(s)</th><th>Year</th></tr>
<tr><td>"<a href="/wiki/Help!_(song)">Help!</a>"</td><td>Help! (A-side of "I'm Down")</td><td>Lennon–McCartney</td><td>1965</td></tr>
</table><h2>Unreleased songs</h2><table class="wikitable"><tr><th>Song</th><th>Year</th><th>Notes</th></tr>
<tr><td>"Carnival of Light"</td><td>1967</td><td>Sound collage</td></tr></table>
<h2>Works</h2><table class="wikitable"><tr><th>D utd</th><th>Name</th><th>Date</th><th>Additional info</th></tr>
<tr><td>1B</td><td>Fantasy, D 1B</td><td>1810</td><td>Fragment</td></tr></table>"""


def test_rows_become_songs_with_section_kinds():
    r = parse(PAGE)
    assert [x["title"] for x in r] == ["Help!", "Carnival of Light", "Fantasy, D 1B"]
    assert r[0]["release"] == "Help!" and r[0]["year"] == 1965 and r[0]["article"] == "Help!_(song)"
    assert r[0]["writers"] == ["Lennon–McCartney"] and r[0]["section"] == "main_songs"
    assert r[1]["section"] == "unreleased_songs" and r[1]["release"] is None
    assert r[2]["catalogue"] == "1B" and r[2]["note"] == "Fragment" and r[2]["year"] == 1810
