"""MusicBrainz web service (ws/2): every release on which the maestro is a track artist.

Seed with `release_url(mbid)`; each page queues the next. Packs whose `canon_model.kind_tiers` name `own_release`, `band_release` or `guest_track` get that `work_kind` on each
recording (whose release holds it), and `canon_model.style_from_titles` adds `raga`, `tala`, `form` and `length_s`
read from the title (`maestro.ragatitle`). A `release?artist=` browse (`release_url(mbid,
by="artist")`) reads the releases the maestro is the release artist of instead: `track_artist=` leaves
those out for some artists (Fela Kuti, whose own albums credit his bands on the tracks), and there a
track also counts when the release's own artist credit names the maestro. For each track credited to the maestro
it writes a unit (keyed by the MusicBrainz recording id) with its title and a credit to the maestro
in the pack's primary role. Releases whose release group is a soundtrack become containers (keyed by
release group), so their recordings can be matched to a film's song list. Compilations add a
sighting of the recording but no container. Each unit also gets the catalogue numbers of the
releases it is on (`catalogue`), which resolution uses to match units that have no container.

MusicBrainz data is CC0. The API asks for at most one request per second and a descriptive
User-Agent; set `api_rps` on the pack's musicbrainz source.
"""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlencode, urlsplit

SOURCE = "musicbrainz"
API = "https://musicbrainz.org/ws/2/"
INC = "recordings+release-groups+artist-credits+labels"


BROWSE_KEYS = ("track_artist", "artist")


def release_url(artist_mbid: str, offset: int = 0, by: str = "track_artist", limit: int = 100,
                filters: dict | None = None) -> str:
    """A release browse page; `filters` (type, status) carry a narrowed browse to its next pages."""
    if by not in BROWSE_KEYS:
        raise ValueError(f"unknown MusicBrainz release browse: {by}")
    query = urlencode({by: artist_mbid, **(filters or {}), "limit": limit, "offset": offset, "fmt": "json"})
    return f"{API}release?{query}&inc={INC}"


def _year(date: str | None) -> int | None:
    return int(date[:4]) if date and date[:4].isdigit() else None


def _names(credit: list, mbid: str) -> bool:
    return any((c.get("artist") or {}).get("id") == mbid for c in credit or [])


def parse(data: dict, artist_mbid: str, by: str = "track_artist", own_tracks_on_shared: bool = False,
          bands: tuple = (), albums_only: bool = False, misdated: dict | None = None) -> dict:
    """Containers and tracks credited to the artist in one page of a release browse.

    With `by="artist"` a track whose own credit leaves the maestro out still counts when the
    release's artist credit names them (a band credit such as "Africa 70" on Fela's albums).
    With `own_tracks_on_shared` (work canons: a composer's pieces) that holds only on a release
    credited to the maestro (or their bands) alone: on a shared release ("Yo-Yo Ma, Piazzolla,
    Copland") only the tracks credited to the maestro are theirs.

    `misdated` (the pack's `identity.misdated_releases`) maps a release whose date is known to be
    wrong to its right year, or to None when only its date is to be ignored."""
    containers, tracks = {}, []
    for rel in data.get("releases", []):
        rg = rel.get("release-group") or {}
        # An albums-only browse (type=album) keeps studio albums and soundtracks: a compilation,
        # live album or remix album only repeats songs under new recordings.
        if albums_only and set(rg.get("secondary-types") or []) - {"Soundtrack"}:
            continue
        soundtrack = "Soundtrack" in (rg.get("secondary-types") or [])
        live = "Live" in (rg.get("secondary-types") or [])
        issued, first = _year(rel.get("date")), _year(rg.get("first-release-date"))
        if rel.get("id") in (misdated or {}):
            issued = first = misdated[rel["id"]]
        own_release = _names(rel.get("artist-credit"), artist_mbid)
        release_names = by == "artist" and own_release
        if release_names and own_tracks_on_shared:
            mine = {artist_mbid, *bands}
            release_names = all((c.get("artist") or {}).get("id") in mine for c in rel.get("artist-credit") or [])
        if soundtrack and rg.get("id"):
            containers[rg["id"]] = {"title": rg.get("title") or rel.get("title"),
                                    "year": _year(rg.get("first-release-date") or rel.get("date"))}
        catalogues = sorted({li["catalog-number"] for li in rel.get("label-info") or []
                             if li.get("catalog-number") and li["catalog-number"].lower() != "[none]"})
        for medium in rel.get("media") or []:
            for t in medium.get("tracks") or []:
                credit = t.get("artist-credit") or (t.get("recording") or {}).get("artist-credit") or []
                if not _names(credit, artist_mbid) and not release_names:
                    continue
                rec = t.get("recording") or {}
                tracks.append({
                    "recording": rec.get("id"),
                    "title": rec.get("title") or t.get("title"),
                    "length": round(rec["length"] / 1000) if rec.get("length") else None,
                    "track_title": t.get("title"),
                    "credit": "".join(c.get("name", "") + c.get("joinphrase", "") for c in credit).strip(),
                    "release": rel.get("id"),
                    "catalogues": catalogues,
                    "live": live,
                    "own_release": own_release,
                    # The release group's first date dates a reissue by its original album.
                    "release_year": min((y for y in (issued, first) if y), default=None),
                    # This release's own date: a song added to a later edition is not as old as the album.
                    "issue_year": issued or first,
                    "container": rg.get("id") if soundtrack else None,
                })
    return {"containers": containers, "tracks": [t for t in tracks if t["recording"]],
            "count": data.get("release-count", 0), "offset": data.get("release-offset", 0),
            "page_size": len(data.get("releases", []))}


def extract(ctx) -> None:
    store, pack = ctx.store, ctx.store.pack
    ids = pack.data["identity"]["ids"]
    own = ids["musicbrainz"]
    # A band the maestro led (identity.ids.musicbrainz_bands) is browsed by release artist: its
    # releases are the maestro's records ("E. T. Mensah & His Tempos Band").
    q = parse_qs(urlsplit(ctx.page.url).query)
    by = mbid = None
    for key in BROWSE_KEYS:
        got = q.get(key, [None])[0]
        if got == own or (key == "artist" and got in (ids.get("musicbrainz_bands") or [])):
            by, mbid = key, got
            break
    if by is None:
        raise ValueError(f"musicbrainz extractor expects a release browse for {own}: {ctx.page.url}")
    filters = {k: q[k][0] for k in ("type", "status") if q.get(k)}
    limit = int(q.get("limit", ["100"])[0])
    page = parse(json.loads(ctx.page.text), mbid, by, own_tracks_on_shared=pack.unit == "work",
                 bands=tuple(ids.get("musicbrainz_bands") or ()), albums_only=filters.get("type") == "album",
                 misdated=pack.data["identity"].get("misdated_releases"))

    def claim(eid, field, value=None, ref=None):
        store.upsert_claim(eid, field, value=value, ref_entity_id=ref, source_id=SOURCE,
                           extractor="musicbrainz", extractor_version="1", raw_page_id=ctx.raw_page_id)

    cids = {}
    for rg, c in page["containers"].items():
        cid = store.find_or_create_by_xref("container", SOURCE, f"release-group:{rg}", c["title"])
        claim(cid, "title", c["title"])
        if c["year"]:
            claim(cid, "year", c["year"])
        cids[rg] = cid
    maestro = store.maestro_entity()
    role = pack.data["roles"]["primary"]
    # An Indian classical canon reads each recital's raga, tala and form out of its title.
    # A pack whose kind_tiers name release kinds tiers each recording by whose release holds it: the
    # maestro's own (alone or shared), a band's they played in, or someone else's (a guest track).
    release_kinds = {"own_release", "band_release", "guest_track"} & set(pack.data["canon_model"].get("kind_tiers") or {})
    names = None
    if pack.data["canon_model"].get("style_from_titles"):
        from maestro.ragatitle import read as read_title
        from maestro.styles import Names, load_table, table_path
        names = Names(load_table(table_path(pack.data, pack.path.parent)))
    for t in page["tracks"]:
        uid = store.find_or_create_by_xref(pack.unit, SOURCE, t["recording"], t["title"])
        claim(uid, "title", t["title"])
        claim(uid, "credit", {"role": role}, ref=maestro)
        claim(uid, "artist_credit", t["credit"])
        claim(uid, "on_release", t["release"])
        for cat in t["catalogues"]:
            claim(uid, "catalogue", cat)  # issue numbers let resolution match units across sources
        if t["live"]:
            claim(uid, "live", True)
        if t["release_year"]:
            claim(uid, "release_year", t["release_year"])
        if t["issue_year"]:
            claim(uid, "issue_year", t["issue_year"])
        if t["container"]:
            claim(uid, "part_of", {}, ref=cids[t["container"]])
        if release_kinds:
            claim(uid, "work_kind", "band_release" if mbid != own else "own_release" if t["own_release"] else "guest_track")
        if names is not None:
            got = read_title(t["title"], names)
            if got.get("raga"):
                claim(uid, "raga", got["raga_as"])
            for tala in got.get("tala", []):
                claim(uid, "tala", tala)
            for form in got.get("form", []):
                claim(uid, "form", form)
            if t["length"]:
                claim(uid, "length_s", t["length"])

    nxt = page["offset"] + page["page_size"]
    if page["page_size"] and nxt < page["count"]:
        ctx.enqueue(release_url(mbid, nxt, by, limit, filters), "musicbrainz", ctx.job.get("purpose") or "spine")
