"""The people network of a film register (`maestro-network`): who worked with whom, and what that says.

Reads a register snapshot as `maestro-explore` writes it (`canon/films/<register>.json` plus its song shards),
builds a graph whose nodes are people (singers, composers, lyricists) and whose edges are the songs they share,
and writes the findings as one JSON file (`maestro-network/1`):

- people: each person's roles, songs, films, first and last year;
- edges: per pair the songs and films they share, their years and roles, and the earliest song as an example;
- most collaborators by role (singers with the most music directors, music directors with the most singers,
  lyricists with the most music directors, singers with the most duet partners);
- degrees from one person (default Lata Mangeshkar, like Bacon numbers) on the whole graph and on duets only,
  with the people farthest away and the path to them;
- centrality: who is closest to everyone (mean distance), sampled betweenness (who most paths pass through);
- bridges: people with few songs on many shortest paths, people whose collaborators span the most decades,
  and the people whose absence cuts others off from the centre (articulation points).

Rules the counts keep: a reused song (`u` in the snapshot: a song reused in a later film) adds nothing, since it
is not a new musical offering; songs of one film whose openings match are one song (similar titles are the same
song), so a song's versions add no second collaboration. Names are folded (`resolve.fold`), parenthetical notes
dropped, and the register's people lexicons (`people.tsv`, then `network_aliases.tsv`, which wins) join
spellings; credits that are not people (`not_people.tsv`, "Others", "Instrumental") are left out.

Nothing here is specific to one maestro or register: the register and the centre person are arguments.
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter, deque
from pathlib import Path
from typing import Any, Iterable

from maestro.resolve import fold

ROLES = {"s": "singer", "m": "composer", "l": "lyricist"}
SKIP = {"others", "other", "instrumental", "unknown", "music", "na", "n a", "various", "various artists",
        "chorus", "korus", "group", "party", "traditional", "folk", "none", "dialogue", "dialogues"}
CREDIT_HEADS = {"rap", "rap by", "additional lyrics", "additional vocals", "vocals", "featuring", "feat", "ft"}
TITLE_WORDS = 5  # songs of one film whose first five words match are one song


def load_lifespans(lexicon_dir: Path | None, alias: dict[str, str]) -> dict[str, int]:
    """Folded person key -> year of death, from `network_lifespans.tsv` (name, wikidata, died)."""
    out: dict[str, int] = {}
    p = Path(lexicon_dir) / "network_lifespans.tsv" if lexicon_dir else None
    if p and p.is_file():
        for line in p.read_text(encoding="utf-8").splitlines():
            row = line.split("\t")
            if len(row) >= 3 and not line.startswith("#") and row[2].strip().isdigit():
                k = fold(row[0])
                out[alias.get(k, k)] = int(row[2])
    return out


def load_lexicons(lexicon_dir: Path | None) -> tuple[dict[str, str], dict[str, str], set[str]]:
    """(folded variant -> folded key, folded key -> display name, folded non-person names)."""
    alias: dict[str, str] = {}
    display: dict[str, str] = {}
    nonpeople: set[str] = set()
    if not lexicon_dir:
        return alias, display, nonpeople
    for name in ("people.tsv", "network_aliases.tsv"):
        p = Path(lexicon_dir) / name
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            row = line.split("\t")
            if len(row) < 2 or not row[0].strip() or row[0].startswith("#"):
                continue
            canon = row[1].strip()
            alias[fold(row[0])] = fold(canon)
            display[fold(canon)] = canon
    for name in ("not_people.tsv", "network_not_collaborators.tsv"):
        p = Path(lexicon_dir) / name
        if p.is_file():
            for line in p.read_text(encoding="utf-8").splitlines():
                if line.strip() and not line.startswith("#"):
                    k = fold(line.split("\t")[0])
                    nonpeople.add(alias.get(k, k))
    return alias, display, nonpeople


class Names:
    """Folds a credit to one key per person; keeps the commonest spelling for display."""

    def __init__(self, alias: dict[str, str], display: dict[str, str], nonpeople: set[str]):
        self.alias, self.display, self.nonpeople = alias, display, nonpeople | SKIP
        self.seen: dict[str, Counter] = {}
        self.split: dict[str, list[str]] = {}

    def keys(self, raw: str) -> list[str]:
        out = []
        raw = re.sub(r"\s*\((?![0-9]+\))[^)]*\)?", "", raw or "").strip()  # "(Vocalist)", "(Original by ...)"
        for part in re.split(r"\s+&\s+|\s+/\s+|\s*\+\s*|\s+and\s+", raw):
            if ":" in part:  # "Rap by: Ikka" is Ikka; "Piano: Anurag Shanker" is not a singer
                head, _, part = part.partition(":")
                if fold(head) not in CREDIT_HEADS:
                    continue
            k = fold(part)
            k = self.alias.get(k, k)
            if not k or k in self.nonpeople or len(k) < 2 or k.split()[0] in ("traditional", "folk"):
                continue
            self.seen.setdefault(k, Counter())[part.strip()] += 1
            out.append(k)
        return out

    def name(self, k: str) -> str:
        if k in self.display:
            return self.display[k]
        c = self.seen.get(k)
        return c.most_common(1)[0][0] if c else k


def load_register(snapshot: Path) -> tuple[dict[int, dict[str, Any]], list[dict[str, Any]]]:
    """The register's films by id and all its songs, read from the snapshot and its song shards."""
    snap = json.loads(Path(snapshot).read_text(encoding="utf-8"))
    films = {f["id"]: f for f in snap.get("films", [])}
    root = Path(snapshot).parent.parent.parent  # canon/films/x.json -> site root
    songs: list[dict[str, Any]] = []
    for rel in (snap.get("song_files") or {}).values():
        p = root / rel
        if p.is_file():
            songs.extend(json.loads(p.read_text(encoding="utf-8")).get("songs", []))
    songs.extend(snap.get("songs") or [])
    return films, songs


def song_records(films: dict[int, dict[str, Any]], songs: Iterable[dict[str, Any]], names: Names,
                 died: dict[str, int] | None = None) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """One record per new song: {film, year, title, people: {key: set(roles)}}; plus counts of what was left out."""
    merged: dict[tuple[int, str], dict[str, Any]] = {}
    skipped = Counter()
    for s in songs:
        if s.get("u"):
            skipped["reused"] += 1
            continue
        f = films.get(s.get("f"))
        if not f:
            skipped["no_film"] += 1
            continue
        title_key = " ".join(fold(s.get("t") or "").split()[:TITLE_WORDS])
        key = (s["f"], title_key or f"#{s.get('id')}")
        rec = merged.get(key)
        if rec is None:
            rec = merged[key] = {"film": s["f"], "year": f.get("year") if isinstance(f.get("year"), int) else None,
                                 "title": s.get("t") or "", "id": s.get("id"), "people": {}}
        else:
            skipped["same_song"] += 1
        for code, role in ROLES.items():
            for raw in s.get(code) or []:
                for k in names.keys(raw):
                    rec["people"].setdefault(k, set()).add(role)
    recs = [r for r in merged.values() if r["people"]]
    skipped["recreated_credits"] = drop_recreated(recs)
    skipped["posthumous_credits"] = drop_posthumous(recs, died or {})
    skipped["names_split"] = split_homonyms(recs, names)
    return [r for r in recs if r["people"]], dict(skipped)


RECREATED_GAP = 5  # years
HOMONYM_GAP = 15  # years without a credit after which one name is taken as a second person


def split_homonyms(recs: list[dict[str, Any]], names: Names) -> int:
    """One spelling used by two people decades apart ("Rahman" in 1936 and in 2023) would join their eras.
    A name whose credits stop for fifteen years or more is split at each such gap: the stretch with the most
    credits keeps the name (and the undated songs), the others are people named with their years
    ("Rahman (2023)"). Returns how many names were split; `names.split` lists them."""
    years: dict[str, list[int]] = {}
    for r in recs:
        if r["year"]:
            for k in r["people"]:
                years.setdefault(k, []).append(r["year"])
    cuts: dict[str, list[tuple[int, int]]] = {}
    for k, ys in years.items():
        ys = sorted(set(ys))
        segs, start = [], ys[0]
        for a, b in zip(ys, ys[1:]):
            if b - a >= HOMONYM_GAP:
                segs.append((start, a))
                start = b
        if segs:
            segs.append((start, ys[-1]))
            cuts[k] = segs
    names.split = {}
    main: dict[str, int] = {}  # the segment with most credits keeps the plain name and takes undated songs
    for k, segs in cuts.items():
        count = Counter(next(a for a, b in segs if a <= y <= b) for y in years[k])
        main[k] = max(segs, key=lambda ab: count[ab[0]])[0]
        base = names.name(k)
        for a, b in segs:
            if a == main[k]:
                continue
            nk = f"{k} #{a}"
            names.display[nk] = f"{base} ({a}-{b})" if a != b else f"{base} ({a})"
            names.split.setdefault(base, []).append(names.display[nk])
    for r in recs:
        for k in [k for k in r["people"] if k in cuts and r["year"]]:
            a = next(a for a, b in cuts[k] if a <= r["year"] <= b)
            if a != main[k]:
                r["people"][f"{k} #{a}"] = r["people"].pop(k)
    return len(cuts)
LATE_RELEASE_GRACE = 5  # a film released this long after a credited person died may still be their own work


def drop_posthumous(recs: list[dict[str, Any]], died: dict[str, int]) -> int:
    """A song dated more than five years after a credited person died is a recreation of their recording (or
    tune, or words). When it also credits someone who first appears after that death, the people who were
    already working by then are the old recording's, not new collaborators: their credits on it are dropped
    and the newcomers keep their links. A late song whose people all date from before (a shelved film released
    late) is left as it is."""
    first: dict[str, int] = {}
    for r in recs:
        if r["year"]:
            for k in r["people"]:
                first[k] = min(first.get(k, r["year"]), r["year"])
    dropped = 0
    for r in recs:
        y = r["year"]
        dead = [died[k] for k in r["people"] if y and k in died and y > died[k] + LATE_RELEASE_GRACE]
        if not dead:
            continue
        cut = min(dead)
        if any(first.get(k, 0) > cut for k in r["people"]):
            for k in [k for k in r["people"] if first.get(k, 9999) <= cut]:
                del r["people"][k]
                dropped += 1
    return dropped


VERSION_WORDS = {"remix", "recreated", "reprise", "version", "unplugged", "mashup", "mix", "lofi", "reloaded",
                 "female", "male", "sad", "happy", "duet", "solo", "club", "dance", "rap", "remake"}


def _title_words(title: str) -> list[str]:
    """A title's first six words without bracketed notes or version words ("Hungama Ho Gaya (Remix)")."""
    words = fold(re.sub(r"\([^)]*\)?|\[[^\]]*\]?", " ", title or "")).split()
    return [w for w in words if w not in VERSION_WORDS][:6]


def _opens_like(a: list[str], b: list[str]) -> bool:
    """One title's words open the other's: two words at least, or one long word ("Mehbooba")."""
    n = min(len(a), len(b))
    if n == 0 or a[:n] != b[:n]:
        return False
    return n >= 2 or len(a[0]) >= 7


def drop_recreated(recs: list[dict[str, Any]]) -> int:
    """A song that opens like an earlier song of the same person, at least five years before, is that song
    recreated (a remix, a recreated hit, a poem set again): the person's credit on it is the old recording or
    the old words, not a new collaboration, so it is dropped; the song's new people keep their links.
    Extends the register's reused rule (same opening words, music director and singer) to recreations."""
    seen: dict[str, list[tuple[int, list[str]]]] = {}
    dropped = 0
    for r in sorted(recs, key=lambda r: (r["year"] or 9999)):
        words = _title_words(r["title"])
        for k in list(r["people"]):
            for y, w in seen.get(k, []):
                if r["year"] and r["year"] - y >= RECREATED_GAP and _opens_like(words, w):
                    del r["people"][k]
                    dropped += 1
                    break
        if r["year"]:
            for k in r["people"]:
                seen.setdefault(k, []).append((r["year"], words))
    return dropped


class Graph:
    def __init__(self, records: list[dict[str, Any]], films: dict[int, dict[str, Any]], names: Names):
        self.names, self.films = names, films
        self.people: dict[str, dict[str, Any]] = {}
        self.edges: dict[tuple[str, str], dict[str, Any]] = {}
        self.records = sorted(records, key=lambda r: (r["year"] or 9999, r["film"], r["id"] or 0))
        for i, r in enumerate(self.records):
            ks = sorted(r["people"])
            for k in ks:
                p = self.people.setdefault(k, {"roles": Counter(), "songs": 0, "films": set(), "years": []})
                p["songs"] += 1
                p["films"].add(r["film"])
                for role in r["people"][k]:
                    p["roles"][role] += 1
                if r["year"]:
                    p["years"].append(r["year"])
            for a in range(len(ks)):
                for b in range(a + 1, len(ks)):
                    e = self.edges.get((ks[a], ks[b]))
                    if e is None:
                        e = self.edges[(ks[a], ks[b])] = {"songs": 0, "films": set(), "years": [], "pairs": Counter(),
                                                           "example": i}
                    e["songs"] += 1
                    e["films"].add(r["film"])
                    if r["year"]:
                        e["years"].append(r["year"])
                    for ra in r["people"][ks[a]]:
                        for rb in r["people"][ks[b]]:
                            e["pairs"][(ra, rb)] += 1  # (role of the first key, role of the second)
        self.adj: dict[str, set[str]] = {k: set() for k in self.people}
        for a, b in self.edges:
            self.adj[a].add(b)
            self.adj[b].add(a)

    # ---- helpers ----
    def role(self, k: str) -> str:
        return self.people[k]["roles"].most_common(1)[0][0]

    def edge(self, a: str, b: str) -> dict[str, Any] | None:
        return self.edges.get((a, b) if a < b else (b, a))

    def bfs(self, src: str, adj: dict[str, set[str]] | None = None) -> tuple[dict[str, int], dict[str, str]]:
        adj = adj or self.adj
        dist, parent = {src: 0}, {}
        q = deque([src])
        while q:
            v = q.popleft()
            for w in adj[v]:
                if w not in dist:
                    dist[w] = dist[v] + 1
                    parent[w] = v
                    q.append(w)
        return dist, parent

    def path(self, parent: dict[str, str], dst: str) -> list[str]:
        out = [dst]
        while out[-1] in parent:
            out.append(parent[out[-1]])
        return out

    def describe_path(self, ks: list[str]) -> list[dict[str, Any]]:
        steps = []
        for a, b in zip(ks, ks[1:]):
            e = self.edge(a, b)
            r = self.records[e["example"]]
            f = self.films.get(r["film"], {})
            steps.append({"from": self.names.name(a), "to": self.names.name(b), "songs": e["songs"],
                          "example": {"title": r["title"], "film": f.get("title"), "year": r["year"]}})
        return steps

    def person(self, k: str, **extra: Any) -> dict[str, Any]:
        p = self.people[k]
        ys = p["years"]
        return {"name": self.names.name(k), "role": self.role(k), "songs": p["songs"], "films": len(p["films"]),
                "from": min(ys) if ys else None, "to": max(ys) if ys else None, **extra}


def betweenness(adj: dict[str, set[str]], nodes: list[str], samples: int, seed: int = 7) -> dict[str, float]:
    """Brandes' betweenness from a random sample of sources (unweighted), scaled to the full node count."""
    rng = random.Random(seed)
    srcs = nodes if samples >= len(nodes) else rng.sample(nodes, samples)
    bc = dict.fromkeys(nodes, 0.0)
    for s in srcs:
        stack, preds = [], {s: []}
        sigma, dist = {s: 1}, {s: 0}
        q = deque([s])
        while q:
            v = q.popleft()
            stack.append(v)
            for w in adj[v]:
                if w not in dist:
                    dist[w] = dist[v] + 1
                    sigma[w] = 0
                    preds[w] = []
                    q.append(w)
                if dist[w] == dist[v] + 1:
                    sigma[w] += sigma[v]
                    preds[w].append(v)
        delta = dict.fromkeys(stack, 0.0)
        while stack:
            w = stack.pop()
            for v in preds[w]:
                delta[v] += sigma[v] / sigma[w] * (1 + delta[w])
            if w != s:
                bc[w] += delta[w]
    scale = len(nodes) / max(1, len(srcs)) / 2  # undirected pairs
    return {k: v * scale for k, v in bc.items()}


def cut_off(adj: dict[str, set[str]], root: str) -> dict[str, int]:
    """For each person, how many others lose every path to `root` without them (iterative Tarjan from root)."""
    disc, low, size = {root: 0}, {root: 0}, {root: 1}
    cut: Counter = Counter()
    t = 1
    stack = [(root, None, iter(sorted(adj[root])))]
    while stack:
        v, parent, it = stack[-1]
        for w in it:
            if w == parent:
                continue
            if w in disc:
                low[v] = min(low[v], disc[w])
            else:
                disc[w] = low[w] = t
                size[w] = 1
                t += 1
                stack.append((w, v, iter(sorted(adj[w]))))
                break
        else:
            stack.pop()
            if parent is not None:
                low[parent] = min(low[parent], low[v])
                size[parent] += size[v]
                if low[v] >= disc[parent] and parent != root:
                    cut[parent] += size[v]
    return dict(cut)


def analyse(g: Graph, centre: str, top: int = 25, samples: int = 400) -> dict[str, Any]:
    names = g.names
    ck = fold(centre)
    ck = names.alias.get(ck, ck)
    if ck not in g.people:
        raise ValueError(f"{centre!r} is not in the network")
    out: dict[str, Any] = {}

    def ranked(rows: list[tuple[str, Any]], **kw: Any) -> list[dict[str, Any]]:
        return [g.person(k, **{n: f(v) for n, f in kw.items()}) for k, v in rows[:top]]

    # most collaborators by role pair (a partner counts with 1+ shared song, and "regular" with 3+)
    def by_pair(mine: str, theirs: str) -> list[dict[str, Any]]:
        rows = []
        for k, p in g.people.items():
            if p["roles"][mine] < 1:
                continue
            ps = {o: _held(g, k, o, mine, theirs) for o in g.adj[k] if o != k}
            ps = {o: n for o, n in ps.items() if n}
            if ps:
                regular = [o for o, n in ps.items() if n >= 3]
                rows.append((k, (len(ps), len(regular), ps)))
        rows.sort(key=lambda kv: (-kv[1][0], -kv[1][1], names.name(kv[0])))
        res = []
        for k, (n, nreg, ps) in rows[:top]:
            most = sorted(ps, key=lambda o: (-ps[o], names.name(o)))[:5]
            res.append(g.person(k, partners=n, regular=nreg,
                                most_with=[{"name": names.name(o), "songs": ps[o]} for o in most]))
        return res

    out["most_collaborators"] = {
        "singers_by_composers": by_pair("singer", "composer"),
        "composers_by_singers": by_pair("composer", "singer"),
        "lyricists_by_composers": by_pair("lyricist", "composer"),
        "composers_by_lyricists": by_pair("composer", "lyricist"),
        "singers_by_duet_partners": by_pair("singer", "singer"),
    }

    # degrees from the centre
    dist, parent = g.bfs(ck)
    hist = Counter(dist.values())
    far = sorted((k for k in dist if dist[k] == max(dist.values())), key=lambda k: -g.people[k]["songs"])
    duet_adj = {k: {o for o in g.adj[k] if _held(g, k, o, "singer", "singer")} for k in g.people
                if g.people[k]["roles"]["singer"]}
    ddist, dparent = g.bfs(ck, duet_adj)
    dfar = sorted((k for k in ddist if ddist[k] == max(ddist.values())), key=lambda k: -g.people[k]["songs"])
    famous = sorted(g.people, key=lambda k: -g.people[k]["songs"])[:400]
    out["degrees"] = {
        "centre": names.name(ck), "centre_songs": g.people[ck]["songs"],
        "people": len(g.people), "reachable": len(dist), "unreachable": len(g.people) - len(dist),
        "histogram": {str(d): hist[d] for d in sorted(hist)},
        "mean": round(sum(dist.values()) / max(1, len(dist) - 1), 3),
        "farthest": [dict(g.person(k, degree=dist[k]), path=g.describe_path(g.path(parent, k)[::-1]))
                     for k in far[:8]],
        "big_names_at_2_or_more": [g.person(k, degree=dist[k], path=g.describe_path(g.path(parent, k)[::-1]))
                                   for k in famous if dist.get(k, 0) >= 2][:top],
        "duets": {
            "singers": len(duet_adj), "reachable": len(ddist),
            "histogram": {str(d): c for d, c in sorted(Counter(ddist.values()).items())},
            "mean": round(sum(ddist.values()) / max(1, len(ddist) - 1), 3),
            "farthest": [dict(g.person(k, degree=ddist[k]), path=g.describe_path(g.path(dparent, k)[::-1]))
                         for k in dfar[:8]],
        },
    }

    # who is closest to everyone (exact BFS from the best-connected 300 in the centre's component)
    comp = list(dist)
    cands = sorted(comp, key=lambda k: -len(g.adj[k]))[:300]
    close = []
    for k in cands:
        d, _ = g.bfs(k)
        close.append((k, sum(d.values()) / max(1, len(d) - 1)))
    close.sort(key=lambda kv: kv[1])
    out["closest_to_everyone"] = [g.person(k, mean_distance=round(m, 3), collaborators=len(g.adj[k]))
                                  for k, m in close[:top]]
    out["centre_rank"] = next((i + 1 for i, (k, _) in enumerate(close) if k == ck), None)

    # betweenness on the centre's component
    adj_c = {k: g.adj[k] for k in comp}
    bc = betweenness(adj_c, comp, samples)
    byb = sorted(comp, key=lambda k: -bc[k])
    out["betweenness"] = [g.person(k, betweenness=round(bc[k]), collaborators=len(g.adj[k])) for k in byb[:top]]
    # bridges: on many shortest paths for their output (fewer than 60 songs)
    small = [k for k in byb if g.people[k]["songs"] < 60][:top]
    out["small_bridges"] = [g.person(k, betweenness=round(bc[k]), collaborators=len(g.adj[k]),
                                     rank=byb.index(k) + 1) for k in small]
    # era bridges: collaborators whose careers start furthest apart
    span = []
    steady = {k: [o for o in g.adj[k] if len(g.edge(k, o)["films"]) >= 2 and g.people[o]["years"]] for k in comp}
    for k in comp:
        firsts = [min(g.people[o]["years"]) for o in steady[k]]
        if len(firsts) >= 5:
            span.append((k, (min(firsts), max(firsts))))
    span.sort(key=lambda kv: (-(kv[1][1] - kv[1][0]), -g.people[kv[0]]["songs"]))
    out["era_bridges"] = []
    for k, (a, b) in span[:top]:
        old = min(steady[k], key=lambda o: (min(g.people[o]["years"]), -g.people[o]["songs"]))
        new = max(steady[k], key=lambda o: (min(g.people[o]["years"]), g.people[o]["songs"]))
        out["era_bridges"].append(g.person(k, earliest_partner={"name": names.name(old), "from": a},
                                           latest_partner={"name": names.name(new), "from": b}))
    cuts = cut_off(adj_c, ck)
    out["gatekeepers"] = [g.person(k, cut_off=n) for k, n in sorted(cuts.items(), key=lambda kv: -kv[1])[:top]]
    return out


def _held(g: Graph, a: str, b: str, ra: str, rb: str) -> int:
    """How many songs they share with a in role ra and b in role rb."""
    e = g.edge(a, b)
    if not e:
        return 0
    return e["pairs"][(ra, rb) if a < b else (rb, ra)]


def find(g: Graph, name: str) -> str | None:
    """The person key for a name as written (folded, through the lexicon's aliases), or None."""
    k = fold(name)
    k = g.names.alias.get(k, k)
    return k if k in g.people else None


def person_summary(g: Graph, k: str, centre: str, top: int = 6) -> dict[str, Any]:
    """One person's place in the network: degree and chain from the centre, partners by their main role."""
    ck = find(g, centre)
    out = g.person(k, collaborators=len(g.adj[k]), graph_name=g.names.name(k))
    own, _ = g.bfs(k)  # the person's own rings: how many people at each degree from them
    hist = Counter(own.values())
    out["rings"] = {str(d): hist[d] for d in sorted(hist) if d}
    out["mean"] = round(sum(own.values()) / max(1, len(own) - 1), 3)
    out["unreachable"] = len(g.people) - len(own)
    if ck:
        dist, parent = g.bfs(ck)
        if k in dist:
            out["degree"] = dist[k]
            out["path"] = g.describe_path(g.path(parent, k)[::-1])
    by: dict[str, list[tuple[str, int]]] = {}
    for o in g.adj[k]:
        by.setdefault(g.role(o), []).append((o, g.edge(k, o)["songs"]))
    out["partners"] = {role: {"count": len(rows), "top": [{"name": g.names.name(o), "songs": n}
                                                           for o, n in sorted(rows, key=lambda r: (-r[1], g.names.name(r[0])))[:top]]}
                       for role, rows in sorted(by.items())}
    return out


def compact(g: Graph, min_songs: int = 1) -> dict[str, Any]:
    """The whole graph in a compact form for a path finder: names, roles, songs, years, and per edge
    [a, b, songs, first year, example song index]; example songs as [title, film, year]."""
    keys = sorted(g.people, key=lambda k: -g.people[k]["songs"])
    idx = {k: i for i, k in enumerate(keys)}
    ex: dict[int, int] = {}
    edges = []
    for (a, b), e in g.edges.items():
        if e["songs"] < min_songs:
            continue
        j = ex.setdefault(e["example"], len(ex))
        edges.append([idx[a], idx[b], e["songs"], min(e["years"]) if e["years"] else 0, j])
    songs = [None] * len(ex)
    for i, j in ex.items():
        r = g.records[i]
        songs[j] = [r["title"][:60], g.films.get(r["film"], {}).get("title"), r["year"]]
    people = []
    for k in keys:
        p = g.people[k]
        ys = p["years"]
        people.append([g.names.name(k), g.role(k)[0], p["songs"], min(ys) if ys else 0, max(ys) if ys else 0])
    return {"people": people, "edges": edges, "songs": songs}


def build(snapshot: Path, lexicon_dir: Path | None, centre: str, samples: int = 400, top: int = 25
          ) -> tuple[Graph, dict[str, Any]]:
    films, songs = load_register(snapshot)
    names = Names(*load_lexicons(lexicon_dir))
    records, skipped = song_records(films, songs, names, load_lifespans(lexicon_dir, names.alias))
    g = Graph(records, films, names)
    res = analyse(g, centre, top=top, samples=samples)
    roles = Counter(g.role(k) for k in g.people)
    res = {"format": "maestro-network/1", "register": json.loads(Path(snapshot).read_text(encoding="utf-8"))
           .get("register"), "songs": len(records), "skipped": skipped, "people": len(g.people),
           "people_by_role": dict(roles), "edges": len(g.edges), "betweenness_samples": samples,
           "names_split": names.split, **res}
    return g, res


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="maestro-network", description=__doc__.split("\n\n")[0])
    ap.add_argument("--register", required=True, type=Path, help="register snapshot, e.g. web/canon/films/hindi-films.json")
    ap.add_argument("--lexicon", type=Path, help="the register's lexicon folder (people.tsv, network_aliases.tsv, not_people.tsv)")
    ap.add_argument("--centre", default="Lata Mangeshkar")
    ap.add_argument("--samples", type=int, default=400, help="betweenness source sample")
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--out", required=True, type=Path, help="findings JSON")
    ap.add_argument("--graph", type=Path, help="also write the compact graph (for a path finder)")
    a = ap.parse_args(argv)
    try:
        g, res = build(a.register, a.lexicon, a.centre, a.samples, a.top)
    except ValueError as e:
        raise SystemExit(str(e))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.graph:
        a.graph.write_text(json.dumps(compact(g), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{res['people']} people, {res['edges']} links, {res['songs']} songs -> {a.out}")


if __name__ == "__main__":
    main()
