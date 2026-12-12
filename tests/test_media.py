from maestro import media as M


def test_recordings_keep_clean_internet_archive_rows():
    rows = [
        {"maestro": "rafi", "unit": "7", "title": "A", "status": "new", "source": "Internet Archive",
         "identifier": "x 1", "file": "a b.mp3", "page": "https://archive.org/details/x", "license": "PD by date",
         "quality_note": "heavy surface noise"},
        {"maestro": "rafi", "unit": "8", "status": "only doubtful candidates (wrong song, cover or rip)",
         "source": "Internet Archive", "identifier": "y"},
        {"maestro": "lata", "unit": "9", "status": "no legal source found", "source": "", "identifier": ""},
    ]
    out = M.recordings(rows)
    assert list(out) == ["rafi"] and list(out["rafi"]) == ["7"]
    e = out["rafi"]["7"]
    assert e["embed"] == "https://archive.org/embed/x%201/a%20b.mp3" and e["kind"] == "listen"
    assert e["note"] == "PD by date; heavy surface noise"


def test_coverage_counts_each_song_once():
    snap = {"units": [
        {"id": 1, "tier": "A", "media": [{"kind": "watch", "embed": "https://www.youtube-nocookie.com/embed/x"}]},
        {"id": 2, "tier": "A", "media": [{"kind": "lyrics"}]},
        {"id": 3, "tier": "A"},
        {"id": 4, "tier": "A", "media": [{"kind": "watch"}]},
        {"id": 5, "tier": None, "media": [{"kind": "watch"}]},
        {"id": 6, "tier": "A", "media": [{"kind": "watch"}]},  # not yet checked, or may not be embedded
    ]}
    c = M.coverage(snap, {"4": {"kind": "listen"}})
    assert c == {"songs": 5, "recording": 1, "video": 1, "link_only": 2, "none": 1}


def test_recordings_ledger_feeds_explorer_listen_links(tmp_path, monkeypatch):
    from maestro.explore import add_media

    rows = M.recording_rows([
        {"maestro": "rafi", "unit": "7", "title": "Old", "status": "new", "source": "Internet Archive",
         "identifier": "x", "file": "a.mp3"},
        {"maestro": "rafi", "unit": "7", "title": "A", "status": "better than before", "source": "Internet Archive",
         "identifier": "z", "file": "b.mp3", "license": "PD by date"},
    ])
    assert len(rows) == 1 and rows[0]["identifier"] == "z"
    path = tmp_path / "recordings.tsv"
    import csv
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write("# comment\n")
        w = csv.DictWriter(f, fieldnames=M.REC_COLUMNS, delimiter="\t")
        w.writeheader()
        w.writerows(rows)
    recs = M.listen_entries(path)["rafi"]
    snap = {"maestro": {"slug": "rafi"}, "units": [{"id": 7, "title": "A"}, {"id": 8, "title": "B"}]}
    add_media(snap, {}, recs)
    m = snap["units"][0]["media"][0]
    assert m["kind"] == "listen" and m["url"] == "https://archive.org/details/z"
    assert m["embed"] == "https://archive.org/embed/z/b.mp3" and "title" not in m
    assert "media" not in snap["units"][1]
    snap["units"][0]["title"] = "Renamed"  # a unit id that now names another song gets no recording
    assert "media" not in add_media(snap, {}, recs)["units"][0]


def test_coverage_counts_songs_in_watchable_films():
    snap = {"containers": {"1": {"title": "Here Come the Waves", "kind": ["film"], "year": 1945}},
            "units": [{"id": 1, "tier": "A", "container": 1}, {"id": 2, "tier": "B", "container": None}]}
    led = [{"title": "Here Come The Waves", "year": "1944", "status": "playable"},
           {"title": "Other", "year": "1945", "status": "link"}]
    c = M.coverage(snap, {}, led)
    assert c["in_watchable_film"] == 1 and c["watchable_films"] == 1


def test_coverage_reads_kindless_containers_as_films():
    snap = {"containers": {"1": {"title": "Achhut Kanya", "year": 1936}, "2": {"title": "Achhut Kanya", "kind": ["album"], "year": 1936}},
            "units": [{"id": 1, "tier": "A", "container": 1}, {"id": 2, "tier": "B", "container": 2}]}
    c = M.coverage(snap, {}, [{"title": "Achhut Kanya", "year": "1936", "status": "playable"}])
    assert c["in_watchable_film"] == 1 and c["watchable_films"] == 1


def _item(vid, embeddable=True, privacy="public", duration="PT2H10M", blocked=None, allowed=None):
    cd = {"duration": duration}
    if blocked or allowed:
        cd["regionRestriction"] = {k: v for k, v in (("blocked", blocked), ("allowed", allowed)) if v}
    return {"id": vid, "status": {"privacyStatus": privacy, "uploadStatus": "processed", "embeddable": embeddable},
            "contentDetails": cd, "snippet": {"channelTitle": "Label"}}


def test_iso_seconds():
    assert M.iso_seconds("PT1H2M3S") == 3723 and M.iso_seconds("PT45S") == 45 and M.iso_seconds("P1DT1M") == 86460
    assert M.iso_seconds("") is None and M.iso_seconds("P") is None and M.iso_seconds("PT") is None


def test_youtube_check_and_verdicts():
    ids = [f"vid{i:08d}" for i in range(7)]
    answers = {ids[0]: _item(ids[0]), ids[1]: _item(ids[1], embeddable=False),
               ids[2]: _item(ids[2], blocked=["IN"]), ids[3]: _item(ids[3], allowed=["GB", "US"]),
               ids[4]: _item(ids[4], privacy="unlisted"), ids[6]: _item(ids[6], duration="PT3M10S")}
    calls = []

    def fetch(batch):
        calls.append(list(batch))
        return {"items": [answers[v] for v in batch if v in answers]}

    saved = []
    done = M.check_youtube(ids, "KEY", {}, fetch=fetch, today="2026-12-12", pause=0, save=saved.append)
    assert len(calls) == 1 and len(calls[0]) == 7 and saved
    v = {k: M.yt_verdict(r) for k, r in done.items()}
    assert v[ids[0]] == (True, "YouTube allows embedding (checked 2026-12-12)")
    assert v[ids[1]][1] == "the uploader does not allow embedding"
    assert v[ids[2]][1] == "blocked in IN" and v[ids[3]][1] == "blocked in IN"
    assert v[ids[4]][1] == "unlisted on YouTube" and v[ids[5]][1].startswith("no longer on YouTube")
    assert done[ids[0]]["seconds"] == "7800" and done[ids[0]]["channel"] == "Label"
    # resumable: nothing left to ask
    M.check_youtube(ids, "KEY", done, fetch=fetch, pause=0)
    assert len(calls) == 1

    rows = [{"subject": "Q1", "kind": "youtube", "id": ids[0]}, {"subject": "Q2", "kind": "youtube", "id": ids[6]},
            {"subject": "Q3", "kind": "youtube", "id": ids[1]}, {"subject": "Q4", "kind": "youtube", "id": "notchecked1"},
            {"subject": "Q5", "kind": "internet_archive", "id": "x", "status": "playable", "embed": "e"}]
    M.apply_youtube(rows, done, channels=set())  # embeddable: shown, with its source named
    assert rows[0]["status"] == "playable" and rows[0]["rights"] == "unconfirmed" and rows[0]["channel"] == "Label"
    assert rows[0]["source"] == f"https://www.youtube.com/watch?v={ids[0]}"
    M.apply_youtube(rows, done, channels={"Label"})
    assert rows[0]["status"] == "playable" and rows[0]["rights"] == "rights holder" and rows[0]["embed"] == f"https://www.youtube-nocookie.com/embed/{ids[0]}"
    assert "130-minute upload by Label" in rows[0]["basis"]
    old = [{"subject": "Q9", "kind": "youtube", "id": ids[0], "year": "1925"},
           {"subject": "Q8", "kind": "internet_archive", "id": "x", "status": "link", "embed": "",
            "basis": "no public domain statement: link only"}]
    M.apply_youtube(old, done, channels=set())
    assert old[0]["rights"] == "public domain"
    assert old[1]["status"] == "playable" and old[1]["embed"] == "https://archive.org/embed/x" and old[1]["rights"] == "unconfirmed"
    assert rows[1]["status"] == "clip" and rows[2]["status"] == "link" and rows[2]["embed"] == ""
    assert rows[3]["status"] == "unchecked" and rows[4]["status"] == "playable"


def test_youtube_ledger_round_trip_and_explorer_links(tmp_path):
    from maestro.explore import add_media

    done = {"aaaaaaaaaaa": M.yt_row("aaaaaaaaaaa", _item("aaaaaaaaaaa"), "2026-12-12"),
            "bbbbbbbbbbb": M.yt_row("bbbbbbbbbbb", _item("bbbbbbbbbbb", embeddable=False), "2026-12-12"),
            "ccccccccccc": M.yt_row("ccccccccccc", None, "2026-12-12")}
    path = tmp_path / "youtube.tsv"
    M.write_youtube(path, done)
    back = M.read_youtube(path)
    assert back["aaaaaaaaaaa"]["embeddable"] == "yes" and back["ccccccccccc"]["found"] == "no"
    snap = {"maestro": {"slug": "x"}, "units": [
        {"id": 1, "title": "A", "links": [{"source": "s", "url": "https://www.youtube.com/watch?v=aaaaaaaaaaa"}]},
        {"id": 2, "title": "B", "links": [{"source": "s", "url": "https://youtu.be/bbbbbbbbbbb"}]},
        {"id": 3, "title": "C", "links": [{"source": "s", "url": "https://www.youtube.com/watch?v=ccccccccccc"}]},
        {"id": 4, "title": "D", "links": [{"source": "s", "url": "https://www.youtube.com/watch?v=ddddddddddd"}]}]}
    add_media(snap, {}, {}, back)
    u = {x["id"]: x.get("media") for x in snap["units"]}
    assert u[1][0]["embed"] == "https://www.youtube-nocookie.com/embed/aaaaaaaaaaa"
    assert u[2][0]["noembed"] == "the uploader does not allow embedding" and "embed" not in u[2][0]
    assert u[3] is None  # gone from YouTube: the link is left out
    assert "embed" not in u[4][0] and "noembed" not in u[4][0]  # not checked yet
    ids = M.youtube_ids([{"kind": "youtube", "id": "eeeeeeeeeee"}, {"kind": "youtube", "id": "bad"}], [snap])
    assert ids == ["aaaaaaaaaaa", "bbbbbbbbbbb", "ddddddddddd", "eeeeeeeeeee"]
