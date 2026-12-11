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
        {"id": 1, "tier": "A", "media": [{"kind": "watch"}]},
        {"id": 2, "tier": "A", "media": [{"kind": "lyrics"}]},
        {"id": 3, "tier": "A"},
        {"id": 4, "tier": "A", "media": [{"kind": "watch"}]},
        {"id": 5, "tier": None, "media": [{"kind": "watch"}]},
    ]}
    c = M.coverage(snap, {"4": {"kind": "listen"}})
    assert c == {"songs": 4, "recording": 1, "video": 1, "link_only": 1, "none": 1}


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
