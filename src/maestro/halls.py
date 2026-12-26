"""The maestros page's halls: every maestro on the picker, shelved by tradition or part of the world.

The halls and the rules that fill them are data (`maestros/atlas/lexicon/maestro_halls.tsv`): a row with no parent is a
hall, a row under it one of its groups, and a maestro joins the first group whose filled columns all hold. A new
tradition is a new row, never code. `maestro-explore --atlas` writes the result as `canon/atlas/lenses/maestros.json`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from maestro import atlas as A

FILE = "maestro_halls.tsv"


def _split(s: str | None) -> list[str]:
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def load(path: Path) -> list[dict[str, Any]]:
    """The rows of the halls table, list columns split."""
    lines = [x for x in path.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]
    cols = lines[0].split("\t")
    rows = []
    for line in lines[1:]:
        r: dict[str, Any] = dict(zip(cols, line.split("\t")))
        for k in ("genres", "places", "labels", "roles"):
            r[k] = _split(r.get(k))
        rows.append(r)
    return rows


def problems(rows: list[dict[str, Any]], at: A.Atlas) -> list[str]:
    """What is wrong with the table: repeated ids, unknown parents, genres or places."""
    out, seen = [], set()
    tops = {r["id"] for r in rows if not r["parent"]}
    for r in rows:
        if r["id"] in seen:
            out.append(f"halls: {r['id']} is listed twice")
        seen.add(r["id"])
        if r["parent"] and r["parent"] not in tops:
            out.append(f"halls: {r['id']} sits under {r['parent']}, which is not a hall")
        out += [f"halls: {r['id']} names an unknown genre {g}" for g in r["genres"] if g not in at.genres.rows]
        out += [f"halls: {r['id']} names an unknown place {p}" for p in r["places"] if p not in at.places.rows]
    return out


def _genres(at: A.Atlas, m: dict[str, Any], home: dict[str, Any]) -> list[str]:
    return home["genres"] or at.genres.lookup_all("catalogue", m.get("genre") or "")


def group_of(at: A.Atlas, rows: list[dict[str, Any]], m: dict[str, Any]) -> str | None:
    """The group a catalogue maestro belongs to: the one its entry names (`hall`), else the first whose rule holds."""
    groups = [r for r in rows if r["parent"]]
    if m.get("hall") in {r["id"] for r in groups}:
        return m["hall"]
    home = A.home_of(at, m)
    pid = home.get("city") or home.get("place")
    places = {pid, *at.places.ancestors(pid)} if pid else set()
    if home.get("place"):
        places |= {home["place"], *at.places.ancestors(home["place"])}
    genres = _genres(at, m, home)
    label = (m.get("genre") or "").lower()
    role = (m.get("roles") or [""])[0]
    for r in groups:
        if (r["genres"] or r["labels"]) and not (
                any(A._under(at, g, anc) for g in genres for anc in r["genres"])
                or any(x.lower() in label for x in r["labels"])):
            continue
        if r["places"] and not places & set(r["places"]):
            continue
        if r["roles"] and role not in r["roles"]:
            continue
        if r["genres"] or r["labels"] or r["places"] or r["roles"]:
            return r["id"]
    return None


def build(at: A.Atlas, rows: list[dict[str, Any]], catalogue: dict[str, Any], canons: dict[str, dict[str, Any]],
          portraits: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The page's data: the halls in order, and every maestro once with their group, canon (when built) and size.

    `canons` maps slugs to {name, qid, n}. A catalogue entry finds its canon by Wikidata id, else by name."""
    by_qid = {c["qid"]: s for s, c in canons.items() if c.get("qid")}
    by_name = {c["name"].casefold(): s for s, c in canons.items()}
    people: list[dict[str, Any]] = []
    taken: set[str] = set()
    entries = list(catalogue.get("maestros", []))
    for m in entries:
        slug = by_qid.get(m.get("wikidata") or "") or by_name.get(m["name"].casefold())
        if slug in taken:
            continue  # the catalogue lists the maestro twice (with and without an id)
        home = A.home_of(at, m)
        genres = _genres(at, m, home)
        p: dict[str, Any] = {
            "name": m["name"], "group": group_of(at, rows, m), "roles": m.get("roles") or [],
            "born": m.get("born"), "died": m.get("died"), "place": home.get("city") or home.get("place"),
            "genre": genres[0] if genres else None, "label": m.get("genre")}
        if m.get("note"):
            p["note"] = m["note"]
        if slug:
            taken.add(slug)
            p.update(slug=slug, n=canons[slug]["n"])
        pic = portraits.get(m.get("wikidata") or "")
        if pic:
            p.update(thumb=pic.get("thumb"), credit=pic.get("credit"))
        people.append(p)
    for slug, c in canons.items():  # a canon no catalogue entry names still shows, unshelved
        if slug not in taken:
            people.append({"name": c["name"], "group": None, "roles": [], "slug": slug, "n": c["n"]})
    halls = [{"id": r["id"], "name": r["name"], "about": r.get("about") or "",
              "groups": [{"id": g["id"], "name": g["name"], "about": g.get("about") or ""}
                         for g in rows if g["parent"] == r["id"]]} for r in rows if not r["parent"]]
    return {"format": "maestro-halls/1", "halls": halls, "maestros": people}
