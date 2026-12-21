"""The user's duplicate decisions from other canon stores, applied to the same records here.

The same people, films and songs turn up in many canons: HFGK's "Zohra" and "Zohra Bai Ambalawali" are
two ids of one source whoever's canon they are met in. When the user has already ruled on a pair in
one store, a new store need not ask again. A decision is carried only when

  - it is the user's own (`source_id = 'user'`; the matcher's merges are not decisions),
  - both records are the very source records ruled on (same entity type, source and source id), and
  - no other store says the opposite (then the question stays open).

Each carried decision keeps the usual `user` claim, with a note naming the store it came from.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Iterable

Key = tuple[str, str, str]  # entity type, source id, xref


def _xrefs(conn) -> dict[int, set[Key]]:
    out: dict[int, set[Key]] = defaultdict(set)
    for i, kind, source, value in conn.execute(
            """SELECT e.id, e.type, c.source_id, c.value #>> '{}' FROM claim c JOIN entity e ON e.id = c.entity_id
               WHERE c.field = 'xref' AND c.status = 'active' AND c.value IS NOT NULL"""):
        out[i].add((kind, source, value))
    return out


class Decisions:
    """One store's user decisions, by source record."""

    def __init__(self, conn):
        xref = _xrefs(conn)
        self.parent: dict[Key, Key] = {}
        self.apart: set[frozenset[Key]] = set()
        for i, keys in xref.items():  # one entity's ids are one record
            first = min(keys)
            for k in keys:
                self._union(first, k)
        ruled = conn.execute(
            """SELECT field, entity_id, ref_entity_id FROM claim
               WHERE field IN ('same_as', 'distinct_from') AND source_id = 'user' AND status = 'active'""").fetchall()
        for field, a, b in ruled:
            if a in xref and b in xref and field == "same_as":
                self._union(min(xref[a]), min(xref[b]))
        for field, a, b in ruled:
            if a in xref and b in xref and field == "distinct_from":
                self.apart.add(frozenset((self.find(min(xref[a])), self.find(min(xref[b])))))

    def find(self, k: Key) -> Key:
        while self.parent.get(k, k) != k:
            k = self.parent[k]
        return k

    def _union(self, a: Key, b: Key) -> None:
        self.parent.setdefault(a, a), self.parent.setdefault(b, b)
        x, y = self.find(a), self.find(b)
        if x != y:
            self.parent[max(x, y)] = min(x, y)

    def ruling(self, a: Iterable[Key], b: Iterable[Key]) -> str | None:
        ra, rb = ({self.find(k) for k in ks if k in self.parent} for ks in (a, b))
        same = bool(ra & rb)
        apart = any(frozenset((x, y)) in self.apart for x in ra for y in rb if x != y)
        return None if same == apart else "merge" if same else "distinct"


def carry(store, others: dict[str, Any], *, dry_run: bool = False) -> dict[str, int]:
    """Decide the open two-record review items the user has already ruled on in `others` (slug -> an open
    psycopg connection). Returns counts of merge, distinct, conflict and still open."""
    from maestro.resolve import decide_review

    rulings = {slug: Decisions(conn) for slug, conn in others.items()}
    mine: dict[int, set[Key]] = defaultdict(set)
    for r in store.conn.execute(
            """SELECT e.id, e.type, c.source_id, c.value #>> '{}' AS value FROM claim c
               JOIN entity e ON e.id = c.entity_id
               WHERE c.field = 'xref' AND c.status = 'active' AND c.value IS NOT NULL""").fetchall():
        mine[r["id"]].add((r["type"], r["source_id"], r["value"]))
    counts: Counter[str] = Counter()
    for item in store.conn.execute(
            "SELECT id, subject_ids FROM review_item WHERE status = 'open' ORDER BY priority DESC, id").fetchall():
        ids = item["subject_ids"]
        said: dict[str, list[str]] = defaultdict(list)
        if len(ids) == 2 and mine.get(ids[0]) and mine.get(ids[1]):
            for slug, d in rulings.items():
                if word := d.ruling(mine[ids[0]], mine[ids[1]]):
                    said[word].append(slug)
        if len(said) != 1:
            counts["conflict" if said else "open"] += 1
            continue
        (word, slugs), = said.items()
        counts[word] += 1
        if not dry_run:
            decide_review(store, item["id"], word, note=f"carried: the user's decision in {', '.join(slugs)}")
    return dict(counts)
