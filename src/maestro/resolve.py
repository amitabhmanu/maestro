"""Entity resolution: decide which records are the same person, container or unit.

Stages (design doc, component 5), cheapest first:

1. Normalise names and titles: Unicode folding, punctuation, and the pack's lexicons
   (`lexicon.transliteration`, `lexicon.people_aliases`, `lexicon.container_aliases`: TSV files of
   `variant<TAB>canonical`, relative to the pack folder). `lexicon.not_people` lists credit names
   that are no person (a chorus); credits to them become `credit_unlinked` claims first.
   A unit credit to a bare surname takes the full name its container credits in that role.
2. Block: only records that share a normalised key (and, for units, a resolved container) are compared.
3. Decide: records from *different* sources with the same key are merged automatically (a reversible
   `same_as` claim). Records that one source keeps apart (two ids in the same source) are never merged
   automatically: the pair goes to the review queue. So do near matches (a name contained in another,
   a title within a small edit distance).

Every decision is a claim; nothing is deleted. A reviewer's "distinct" decision is a `distinct_from`
claim that stops the pair being queued again.
"""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from maestro.store import Store

NEAR_TITLE_RATIO = 0.88  # container titles at or above this go to review
REVIEW_TITLE_RATIO = 0.8  # unit titles in one container at or above this are compared
AUTO_TITLE_RATIO = 0.93  # a mutual best match at or above this is merged
CLEAR_TITLE_RATIO = 0.85  # ... and so is one at or above this that leads every other candidate by CLEAR_MARGIN
CLEAR_MARGIN = 0.2
TIE_MARGIN = 0.03  # two candidates this close (a song and its reprise) always go to review


# ---- normalisation -------------------------------------------------------------

# Cyrillic and Greek letters drawn like Latin ones. Some pages slip them into Latin names
# ("Chitragupт", "Nirupа Roy"), and the name then fails to match itself.
_LOOKALIKES = str.maketrans(
    "аеорсухткмніјѕ"
    "АВЕКМНОРСТХІЈЅ"
    "οαιν"
    "ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ",
    "aeopcyxtkmnijs"
    "ABEKMHOPCTXIJS"
    "oaiv"
    "ABEZHIKMNOPTYX",
)
_HAS_LATIN = re.compile(r"[A-Za-z]")


def fix_lookalikes(text: str) -> str:
    """Turn Cyrillic or Greek look-alike letters into Latin ones, only in words that also hold Latin letters."""
    return re.sub(r"\w+", lambda m: m.group(0).translate(_LOOKALIKES) if _HAS_LATIN.search(m.group(0))
                  else m.group(0), text or "")


def fold(text: str) -> str:
    """Lower-case, strip accents and punctuation, collapse spaces. Keeps letters of any script."""
    text = unicodedata.normalize("NFKD", fix_lookalikes(text or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace("‘", "'").replace("’", "'").replace("`", "'")
    text = re.sub(r"['\"]", "", text.lower())
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _lexicon_paths(pack_dir: Path, rel: str | list[str] | None) -> list[Path]:
    """The lexicon files a pack names, in reverse order of precedence (so later reads win).

    A lexicon entry is one path or a list of paths relative to the pack folder; with a list the
    earlier files win, so a pack lists its own table first and a shared one (e.g. the Hindi film
    register's `../hindi-films/lexicon/people.tsv`) after it. Missing files are skipped."""
    rels = [rel] if isinstance(rel, str) else list(rel or [])
    return [p for p in (Path(pack_dir) / r for r in reversed(rels)) if p.is_file()]


def _rows(path: Path):
    with path.open(encoding="utf-8") as fh:
        for row in csv.reader(fh, delimiter="\t"):
            if len(row) >= 2 and row[0].strip() and not row[0].startswith("#"):
                yield row


def load_lexicon(pack_dir: Path, rel: str | list[str] | None) -> dict[str, str]:
    """A `variant<TAB>canonical` table (or several, see `_lexicon_paths`), keyed by the folded variant.
    Missing files give an empty table."""
    table = {}
    for path in _lexicon_paths(pack_dir, rel):
        for row in _rows(path):
            table[fold(row[0])] = fold(row[1])
    return table


def load_display_names(pack_dir: Path, rel: str | list[str] | None) -> dict[str, str]:
    """The canonical spellings of a `variant<TAB>canonical` table as written, keyed by the folded
    variant and by the folded canonical name."""
    names = {}
    for path in _lexicon_paths(pack_dir, rel):
        for row in _rows(path):
            names[fold(row[0])] = row[1].strip()
            if row[1].strip():
                names[fold(row[1])] = row[1].strip()
    return names


_PART_WORDS = {"pt", "part"}


@dataclass
class Normaliser:
    translit: dict[str, str] = field(default_factory=dict)
    people: dict[str, str] = field(default_factory=dict)
    containers: dict[str, str] = field(default_factory=dict)
    people_names: dict[str, str] = field(default_factory=dict)

    @classmethod
    def for_store(cls, store: Store) -> "Normaliser":
        lex = store.pack.data.get("lexicon", {})
        pack_dir = store.pack.path.parent
        return cls(
            translit=load_lexicon(pack_dir, lex.get("transliteration")),
            people=load_lexicon(pack_dir, lex.get("people_aliases")),
            containers=load_lexicon(pack_dir, lex.get("container_aliases")),
            people_names=load_display_names(pack_dir, lex.get("people_aliases")),
        )

    def _words(self, text: str) -> str:
        return " ".join(self.translit.get(w, w) for w in fold(text).split())

    def person(self, name: str) -> str:
        key = fold(name)
        return self.people.get(key, self._words(key))

    def person_name(self, name: str) -> str | None:
        """The pack's preferred spelling of a person's name ("Manna De" -> "Manna Dey"), if it has one."""
        return self.people_names.get(fold(name))

    def title(self, title: str) -> str:
        # Drop a trailing language or version tag such as "(Telugu)" or "[2]".
        title = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]\s*$", "", title or "")
        # Bare numbers are repeat marks ("Arati-2") or part numbers, not words of the title.
        return " ".join(w for w in self._words(title).split() if not w.isdigit() and w not in _PART_WORDS)

    def container(self, title: str) -> str:
        key = self.title(title)
        return self.containers.get(key, key)


# ---- groups and review queue ---------------------------------------------------

class Groups:
    """Union-find over active same_as claims, so merged records count once.

    A group's root is the record that stands for it everywhere (canon unit ids, snapshot ids, gem
    tags), so it must not depend on the order claims come back in. It is the group's canon unit: a
    record not merged away that credits the maestro in an in-scope role, the lowest id if several
    (two canon units joined through a third record). A group without one is rooted at its lowest id
    not merged away, else its lowest id.
    """

    def __init__(self, store: Store):
        self.parent: dict[int, int] = {}
        self.src: dict[int, set[str]] = {}
        # Sources whose ids do not mean distinct things (MusicBrainz keeps a recording per release
        # version): two of their records may still be one unit.
        self.loose = {s["id"] for s in store.pack.data.get("sources", []) if s.get("distinct_ids") is False}
        rows = store.conn.execute(
            "SELECT entity_id, ref_entity_id FROM claim WHERE field = 'same_as' AND status = 'active'"
        ).fetchall()
        self.away: set[int] = {r["entity_id"] for r in rows}
        self.credited: set[int] | None = None  # None: every record may stand for its group (registers)
        if not store.is_register:
            # Read the maestro without creating it (Store.maestro_entity would write).
            self.credited = {r["entity_id"] for r in store.conn.execute(
                """SELECT DISTINCT c.entity_id FROM claim c
                   JOIN claim m ON m.entity_id = c.ref_entity_id AND m.field = 'is_maestro' AND m.status = 'active'
                   WHERE c.field = 'credit' AND c.status = 'active' AND c.value ->> 'role' = ANY(%s)""",
                (store.pack.data["roles"]["in_scope"],)).fetchall()}
        for r in rows:
            self.union(r["ref_entity_id"], r["entity_id"])

    def _rank(self, x: int) -> tuple[bool, bool, int]:
        return (x in self.away, self.credited is not None and x not in self.credited, x)

    def find(self, x: int) -> int:
        root = x
        while self.parent.get(root, root) != root:
            root = self.parent[root]
        while self.parent.get(x, x) != root:  # path compression
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, keep: int, other: int) -> None:
        """Record that `other` is merged into `keep`. The joined group's root is its best record
        (see the class note), whichever order the merges arrive in."""
        self.away.add(other)
        a, b = self.find(keep), self.find(other)
        if a != b:
            if self._rank(a) > self._rank(b):
                a, b = b, a
            self.parent[b] = a
            if b in self.src:
                self.src.setdefault(a, set()).update(self.src.pop(b))

    def note_sources(self, records: list[dict]) -> None:
        """Remember which sources each record comes from, so a group knows all its members' sources."""
        for r in records:
            self.src.setdefault(self.find(r["id"]), set()).update(r["sources"])

    def sources(self, x: int) -> set[str]:
        return self.src.get(self.find(x), set())

    def can_join(self, a: int, b: int) -> bool:
        """Two groups may be merged automatically only if no source lists records in both:
        a source that keeps two records apart knows they are different."""
        return self.find(a) != self.find(b) and not ((self.sources(a) & self.sources(b)) - self.loose)

    def members(self, ids: list[int]) -> dict[int, list[int]]:
        out: dict[int, list[int]] = defaultdict(list)
        for i in ids:
            out[self.find(i)].append(i)
        return out


def _distinct_pairs(store: Store) -> set[tuple[int, int]]:
    rows = store.conn.execute(
        "SELECT entity_id, ref_entity_id FROM claim WHERE field = 'distinct_from' AND status = 'active'"
    ).fetchall()
    return {tuple(sorted((r["entity_id"], r["ref_entity_id"]))) for r in rows}


def queue_review(store: Store, kind: str, subject_ids: list[int], evidence: dict[str, Any], priority: int = 0) -> bool:
    """Add a review item unless the same one exists. Returns True when a new item was queued."""
    row = store.conn.execute(
        """INSERT INTO review_item (kind, subject_ids, evidence, priority)
           VALUES (%s, %s, %s, %s) ON CONFLICT (kind, subject_ids) DO NOTHING RETURNING id""",
        (kind, sorted(subject_ids), Jsonb(evidence), priority),
    ).fetchone()
    return row is not None


def open_reviews(store: Store, limit: int = 50, kind: str | None = None) -> list[dict[str, Any]]:
    return store.conn.execute(
        """SELECT id, kind, subject_ids, evidence, priority FROM review_item
           WHERE status = 'open' AND (%(kind)s::text IS NULL OR kind = %(kind)s)
           ORDER BY priority DESC, id LIMIT %(limit)s""",
        {"kind": kind, "limit": limit},
    ).fetchall()


def decide_review(store: Store, item_id: int, decision: str, note: str | None = None, keep_id: int | None = None) -> int | None:
    """Record a reviewer's decision. `merge` merges the subjects into `keep_id` (default: the first);
    `distinct` marks them as different; `dismiss` closes the item with no claim. Returns the claim id."""
    item = store.conn.execute("SELECT * FROM review_item WHERE id = %s", (item_id,)).fetchone()
    if item is None:
        raise ValueError(f"no review item {item_id}")
    if item["status"] != "open":
        raise ValueError(f"review item {item_id} is already {item['status']}")
    ids = list(item["subject_ids"])
    claim_id = None
    reason = f"review {item_id}: {note or decision}"
    if decision == "merge":
        keep = keep_id if keep_id is not None else ids[0]
        if keep not in ids:
            raise ValueError(f"keep_id {keep} is not one of {ids}")
        for other in ids:
            if other != keep:
                claim_id = store.merge_entities(keep, other, reason, source_id="user")
        status = "decided"
    elif decision == "distinct":
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                claim_id = store.upsert_claim(a, "distinct_from", ref_entity_id=b, value={"reason": reason},
                                              source_id="user", kind="decided")
        status = "decided"
    elif decision == "dismiss":
        status = "dismissed"
    else:
        raise ValueError("decision must be merge, distinct or dismiss")
    store.conn.execute(
        """UPDATE review_item SET status = %s, decision = %s, note = %s, decided_claim_id = %s, decided_at = now()
           WHERE id = %s""",
        (status, decision, note, claim_id, item_id),
    )
    return claim_id


def decide_pair(store: Store, keep_id: int, other_id: int, decision: str, note: str | None = None) -> int:
    """Record a person's decision about two entities that no review item asks about (e.g. a stray
    recording the matcher never paired). `merge` makes `other_id` the same as `keep_id`; `distinct`
    keeps them apart. Refuses entities of different types, a merge the user already marked distinct,
    and a pair already in one group. Open review items about exactly this pair are closed with it.
    Returns the claim id."""
    rows = {r["id"]: r for r in store.conn.execute(
        "SELECT id, type FROM entity WHERE id = ANY(%s)", ([keep_id, other_id],)).fetchall()}
    for i in (keep_id, other_id):
        if i not in rows:
            raise ValueError(f"no entity {i}")
    if keep_id == other_id:
        raise ValueError("give two different entities")
    if rows[keep_id]["type"] != rows[other_id]["type"]:
        raise ValueError(f"{keep_id} is a {rows[keep_id]['type']} and {other_id} a {rows[other_id]['type']}")
    groups = Groups(store)
    a, b = groups.find(keep_id), groups.find(other_id)
    reason = f"user: {note or decision}"
    if decision == "merge":
        if a == b:
            raise ValueError(f"{keep_id} and {other_id} are already one entity")
        group_a, group_b = _all_members(store, groups, a), _all_members(store, groups, b)
        clash = _distinct_pairs(store) & {tuple(sorted((x, y))) for x in group_a for y in group_b}
        if clash:
            raise ValueError(f"marked distinct before: {sorted(clash)}; supersede that claim first")
        claim_id = store.merge_entities(keep_id, other_id, reason, source_id="user")
    elif decision == "distinct":
        if a == b:
            raise ValueError(f"{keep_id} and {other_id} are merged; undo the merge instead")
        claim_id = store.upsert_claim(keep_id, "distinct_from", ref_entity_id=other_id, value={"reason": reason},
                                      source_id="user", kind="decided")
    else:
        raise ValueError("decision must be merge or distinct")
    store.conn.execute(
        """UPDATE review_item SET status = 'decided', decision = %s, note = %s, decided_claim_id = %s,
                  decided_at = now()
           WHERE status = 'open' AND subject_ids = %s::bigint[]""",
        (decision, note, claim_id, sorted([keep_id, other_id])),
    )
    return claim_id


def _all_members(store: Store, groups: "Groups", root: int) -> list[int]:
    """Every entity id in the group whose root is `root` (ids linked by same_as claims, plus the root)."""
    ids = {r["entity_id"] for r in store.conn.execute(
        "SELECT entity_id FROM claim WHERE field = 'same_as' AND status = 'active'").fetchall()}
    ids |= {r["ref_entity_id"] for r in store.conn.execute(
        "SELECT ref_entity_id FROM claim WHERE field = 'same_as' AND status = 'active'").fetchall()}
    return [i for i in ids | {root} if groups.find(i) == root]


# ---- resolution passes --------------------------------------------------------

@dataclass
class ResolveStats:
    merged: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    queued: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    unlinked: int = 0  # credits to records that name no person (`unlink_non_people`)
    completed: int = 0  # surname-only credits given their full name (`complete_surname_credits`)

    def as_dict(self) -> dict[str, Any]:
        return {"merged": dict(self.merged), "queued": dict(self.queued),
                **({"unlinked_credits": self.unlinked} if self.unlinked else {}),
                **({"completed_credits": self.completed} if self.completed else {})}


def _records(store: Store, type_: str) -> list[dict[str, Any]]:
    """Entities of a type with the source(s) that identify them (from xref claims)."""
    return store.conn.execute(
        """SELECT e.id, e.label,
                  coalesce(array_agg(DISTINCT x.source_id) FILTER (WHERE x.source_id IS NOT NULL), '{}') AS sources
           FROM entity e
           LEFT JOIN claim x ON x.entity_id = e.id AND x.field = 'xref' AND x.status = 'active'
           WHERE e.type = %s GROUP BY e.id, e.label ORDER BY e.id""",
        (type_,),
    ).fetchall()


def _merge_or_queue(store, groups, distinct, stats, kind, recs, evidence, priority=1, roles=None):
    """Within one block: merge records that come from different sources; queue same-source pairs.

    With `roles` (people only), a same-source pair credited in a shared role is merged too: one
    database listing the same full name twice in the same role is a duplicate entry far more often
    than two namesakes (decided by the user for Rafi's HFGK data, 2026-11-12). Merges are reversible.
    """
    roots = {}
    for r in recs:
        roots.setdefault(groups.find(r["id"]), r)
    recs = list(roots.values())
    if len(recs) < 2:
        return
    keep = recs[0]
    for other in recs[1:]:
        pair = tuple(sorted((keep["id"], other["id"])))
        if pair in distinct:
            continue
        shared_role = roles is not None and set(roles.get(keep["id"], {})) & set(roles.get(other["id"], {}))
        shared_strict = (set(keep["sources"]) & set(other["sources"])) - groups.loose
        if shared_strict and shared_role:
            store.merge_entities(keep["id"], other["id"],
                                 f"same name {evidence.get('key')!r} and role {sorted(shared_role)} in one source")
            groups.union(keep["id"], other["id"])
            stats.merged[kind] += 1
            continue
        if shared_strict:
            if queue_review(store, f"same_{kind}_same_source", list(pair),
                            {**evidence, "labels": [keep["label"], other["label"]]}, priority):
                stats.queued[kind] += 1
            continue
        if groups.src and not groups.can_join(keep["id"], other["id"]):
            if queue_review(store, f"same_{kind}_conflict", list(pair),
                            {**evidence, "labels": [keep["label"], other["label"]]}, priority):
                stats.queued[kind] += 1
            continue
        store.merge_entities(keep["id"], other["id"],
                             f"same normalised {kind} key {evidence.get('key')!r} from different sources")
        groups.union(keep["id"], other["id"])
        stats.merged[kind] += 1


def _role_counts(store: Store) -> dict[int, dict[str, int]]:
    """For each person: how many units credit them, per role."""
    out: dict[int, dict[str, int]] = defaultdict(dict)
    for r in store.conn.execute(
        """SELECT c.ref_entity_id AS pid, c.value ->> 'role' AS role, count(DISTINCT c.entity_id) AS n
           FROM claim c JOIN entity e ON e.id = c.entity_id AND e.type = %s
           WHERE c.field = 'credit' AND c.status = 'active' GROUP BY 1, 2""",
        (store.pack.unit,),
    ).fetchall():
        out[r["pid"]][r["role"]] = r["n"]
    return out


_JOINT = re.compile(r"\s*(\+|&|/|\band\b)\s*|[^\s]-[^\s]")


def _is_joint_credit(label: str) -> bool:
    """A credit naming two or more people ("Hasrat Jaipuri + Neeraj", "Sardar Malik-Premnath")."""
    return bool(_JOINT.search(label or ""))


def resolve_people(store: Store, norm: Normaliser, stats: ResolveStats) -> None:
    groups, distinct = Groups(store), _distinct_pairs(store)
    maestro = store.maestro_entity()
    recs = [r for r in _records(store, "person") if r["id"] != maestro]
    blocks: dict[str, list[dict]] = defaultdict(list)
    for r in recs:
        blocks[norm.person(r["label"])].append(r)
    roles = _role_counts(store)
    for key, block in blocks.items():
        if key:
            _merge_or_queue(store, groups, distinct, stats, "person", block, {"key": key}, roles=roles)

    # Near matches: a one- or two-word name contained in a longer one ("naushad" / "naushad ali"),
    # between people credited in the same role. These always go to review.
    by_first: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    for key, block in blocks.items():
        if key:
            by_first[key.split()[0]].append((key, block[0]))
    for first, entries in by_first.items():
        if len(first) < 3 or len(entries) < 2:
            continue
        for i, (ka, ra) in enumerate(entries):
            for kb, rb in entries[i + 1:]:
                short, long_ = sorted((ka.split(), kb.split()), key=len)
                if len(short) > 2 or long_[: len(short)] != short:
                    continue
                if _is_joint_credit(ra["label"]) or _is_joint_credit(rb["label"]):
                    continue  # "A + B" or "A-B" names two people, not a variant of A
                a, b = groups.find(ra["id"]), groups.find(rb["id"])
                if a == b or tuple(sorted((a, b))) in distinct:
                    continue
                shared = set(roles.get(ra["id"], {})) & set(roles.get(rb["id"], {}))
                if not shared:
                    continue
                units = sum(roles[ra["id"]].get(x, 0) + roles[rb["id"]].get(x, 0) for x in shared)
                if queue_review(store, "person_near_name", [a, b], {
                    "labels": [ra["label"], rb["label"]], "shared_roles": sorted(shared),
                    "units": {ra["label"]: roles[ra["id"]], rb["label"]: roles[rb["id"]]},
                }, priority=min(units, 1000)):
                    stats.queued["person"] += 1


def _containers_of_units(store: Store) -> dict[int, int]:
    return {r["entity_id"]: r["ref_entity_id"] for r in store.conn.execute(
        """SELECT DISTINCT ON (entity_id) entity_id, ref_entity_id FROM claim
           WHERE field = 'part_of' AND status = 'active' ORDER BY entity_id, id""").fetchall()}


def _years(store: Store) -> dict[int, int]:
    return {r["entity_id"]: int(r["y"]) for r in store.conn.execute(
        """SELECT DISTINCT ON (entity_id) entity_id, value #>> '{}' AS y FROM claim
           WHERE field = 'year' AND status = 'active' AND jsonb_typeof(value) = 'number'
           ORDER BY entity_id, id""").fetchall()}


def resolve_containers(store: Store, norm: Normaliser, stats: ResolveStats) -> None:
    """Containers (films, albums, sessions) from different sources.

    1. Same title and year: merge across sources, review within one.
    2. Across sources, a title whose spellings fold to the same key (`_squash`), with years at most
       one apart (a soundtrack can be dated by its release, a film by its certificate), or with no
       year on one side: merged when it is the only candidate.
    3. Across sources, a similar title (ratio >= NEAR_TITLE_RATIO) with years at most one apart and
       a single candidate: review.
    """
    groups, distinct = Groups(store), _distinct_pairs(store)
    years = _years(store)
    recs = _records(store, "container")
    groups.note_sources(recs)
    blocks: dict[tuple, list[dict]] = defaultdict(list)
    for r in recs:
        r["key"] = norm.container(r["label"])
        r["squashed"] = _squash_container(r["key"])
        r["year"] = years.get(r["id"])
        blocks[(r["key"], r["year"])].append(r)
    # Containers dated to different days (two recording sessions at one studio) are different.
    dates = {r["entity_id"]: r["d"] for r in store.conn.execute(
        """SELECT DISTINCT ON (entity_id) entity_id, value #>> '{}' AS d FROM claim
           WHERE field = 'date' AND status = 'active' ORDER BY entity_id, id""").fetchall()}
    for (key, year), block in blocks.items():
        if key:
            dated = [r for r in block if r["id"] in dates]
            apart = {tuple(sorted((a["id"], b["id"]))) for a in dated for b in dated
                     if a["id"] != b["id"] and dates[a["id"]] != dates[b["id"]]}
            _merge_or_queue(store, groups, distinct | apart, stats, "container", block, {"key": key, "year": year})

    by_squash: dict[str, list[dict]] = defaultdict(list)
    for r in recs:
        if r["squashed"]:
            by_squash[r["squashed"]].append(r)

    def close_years(a, b):
        return a["year"] is None or b["year"] is None or abs(a["year"] - b["year"]) <= 1

    def candidates(r, pool):
        """One record per other group: records an earlier merge already joined are one candidate."""
        out: dict[int, dict] = {}
        for o in pool:
            if o is not r and close_years(r, o) and groups.can_join(o["id"], r["id"]):
                out.setdefault(groups.find(o["id"]), o)
        return list(out.values())

    for r in recs:
        near = candidates(r, by_squash.get(r["squashed"], []))
        # Two films a year apart with one title are remakes; a third record cannot tell which one it is.
        if len(near) == 1 and len(candidates(near[0], by_squash[r["squashed"]])) == 1:
            a, b = sorted((groups.find(r["id"]), groups.find(near[0]["id"])))
            if (a, b) not in distinct and a != b:
                store.merge_entities(a, b, f"container titles {r['label']!r} / {near[0]['label']!r}, "
                                           "same spelling key, close years, different sources")
                groups.union(a, b)
                stats.merged["container"] += 1

    # Across sources, the same consonants and the same year: one letter spelt differently that the
    # squash key keeps ("Chunaria"/"Chunariya", "Jashan"/"Jashn", "Parai"/"Parayi", "Gul Sanovar"/
    # "Gul Sanobar" is not one of them). Looser, so the year must agree outright and each side must be
    # the other's only candidate.
    by_skel: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for r in recs:
        if r["year"] is not None and r["key"]:
            r["skeleton"] = skeleton(r["key"])
            if len(r["skeleton"]) >= SKELETON_MIN:
                by_skel[(r["skeleton"], r["year"])].append(r)

    def same_skeleton(r):
        out: dict[int, dict] = {}
        for o in by_skel.get((r.get("skeleton"), r["year"]), []):
            if o is not r and groups.can_join(o["id"], r["id"]) and close_spelling(r["squashed"], o["squashed"]):
                out.setdefault(groups.find(o["id"]), o)
        return list(out.values())

    for r in recs:
        if r["year"] is None or len(r.get("skeleton") or "") < SKELETON_MIN:
            continue
        near = same_skeleton(r)
        if len(near) == 1 and len(same_skeleton(near[0])) == 1:
            a, b = sorted((groups.find(r["id"]), groups.find(near[0]["id"])))
            if (a, b) not in distinct and a != b:
                store.merge_entities(a, b, f"container titles {r['label']!r} / {near[0]['label']!r}, "
                                           "same consonants, same year, different sources")
                groups.union(a, b)
                stats.merged["container"] += 1

    # A film three sources hold (HFGK's "Parayi", MusicBrainz's "Parai", Atul's "Paraayi") has more
    # than one candidate each, so the rule above leaves it split. Anchor such a cluster on the record of
    # the pack's most reliable source in it, when that source holds exactly one group there, and join
    # the others to it one by one (a source already in the group is never joined twice: its second
    # copy stays for review).
    reliability = {x["id"]: x.get("reliability", 0.5) for x in store.pack.data.get("sources", [])}
    for cluster in by_skel.values():
        roots: dict[int, set[str]] = defaultdict(set)
        for r in cluster:
            roots[groups.find(r["id"])].update(groups.sources(r["id"]))
        if len(roots) < 2:
            continue
        rel = {g: max((reliability.get(src, 0.5) for src in srcs), default=0.0) for g, srcs in roots.items()}
        top = max(rel.values())
        anchors = [g for g, v in rel.items() if v == top]
        if len(anchors) != 1:
            continue
        anchor = anchors[0]
        anchor_keys = {r["squashed"] for r in cluster if groups.find(r["id"]) == anchor}
        for g in sorted(roots, key=lambda g: -rel[g]):
            keys = {r["squashed"] for r in cluster if groups.find(r["id"]) == groups.find(g)}
            if not any(close_spelling(x, y) for x in anchor_keys for y in keys):
                continue
            a, b = sorted((groups.find(anchor), groups.find(g)))
            if a != b and (a, b) not in distinct and groups.can_join(a, b):
                store.merge_entities(a, b, "container titles with the same consonants and year, joined to "
                                           "the most reliable source's film")
                groups.union(a, b)
                stats.merged["container"] += 1

    _match_reissues(store, groups, distinct, stats, recs)
    _match_later_releases(store, norm, groups, distinct, stats, recs)

    by_year: dict[int, list[dict]] = defaultdict(list)
    for r in recs:
        if r["year"] is not None and r["squashed"]:
            by_year[r["year"]].append(r)
    for r in recs:
        if r["year"] is None or not r["squashed"]:
            continue
        pool = [o for y in (r["year"] - 1, r["year"], r["year"] + 1) for o in by_year.get(y, [])]
        similar = {groups.find(o["id"]): o for o in pool
                   if o is not r and o["id"] > r["id"] and close_years(r, o) and groups.can_join(o["id"], r["id"])
                   and SequenceMatcher(None, r["squashed"], o["squashed"]).ratio() >= NEAR_TITLE_RATIO}
        similar = list(similar.values())
        if len(similar) == 1:
            a, b = sorted((groups.find(r["id"]), groups.find(similar[0]["id"])))
            if a != b and (a, b) not in distinct and queue_review(
                    store, "container_near_title", [a, b],
                    {"labels": [r["label"], similar[0]["label"]], "years": [r["year"], similar[0]["year"]]}, priority=2):
                stats.queued["container"] += 1


def _match_reissues(store: Store, groups: Groups, distinct: set, stats: ResolveStats, recs: list[dict]) -> None:
    """A container dated after the pack's `identity.reissues_after` (a soundtrack reissued on CD or
    online decades later) is the film of the same spelling key dated no later than that year, when
    exactly one such film exists and no source lists both."""
    cutoff = store.pack.data["identity"].get("reissues_after")
    if not cutoff:
        return
    early: dict[str, set[int]] = defaultdict(set)
    for r in recs:
        if r["squashed"] and r["year"] is not None and r["year"] <= cutoff:
            early[r["squashed"]].add(groups.find(r["id"]))
    dated_early = {g for gs in early.values() for g in gs}
    for r in recs:
        if r["year"] is None or r["year"] <= cutoff or not r["squashed"]:
            continue
        g = groups.find(r["id"])
        if g in dated_early:
            continue  # already joined to its film
        cands = {groups.find(c) for c in early.get(r["squashed"], ())}
        cands = {c for c in cands if c != g and groups.can_join(c, g) and tuple(sorted((c, g))) not in distinct}
        if len(cands) == 1:
            a, b = sorted((g, cands.pop()))
            store.merge_entities(a, b, f"container {r['label']!r} dated {r['year']}, after "
                                       f"{cutoff}: a reissue of the only earlier container of that title")
            groups.union(a, b)
            dated_early.add(groups.find(a))
            stats.merged["container"] += 1


RELEASE_SONGS_SHARE = 0.5  # of a later release's songs that must be the film's for the two to merge
RELEASE_SHORT_LETTERS = 6  # a title this short may still vouch for a film ...
RELEASE_SHORT_RATIO = 0.9  # ... when it opens one of the film's songs this closely


def _match_later_releases(store, norm, groups, distinct, stats, recs) -> None:
    """A release from a source whose ids do not mean distinct things (MusicBrainz) dated years after a
    film of the same title is usually that film's soundtrack put out again (MusicBrainz's "Chori Chori"
    of 1975 is the 1956 film's), even before the pack's `identity.reissues_after`. Its songs decide:
    the release joins the earlier film of its title (squash key, or the same consonants spelt
    closely) that shares the most of its songs, when at least half of them open like that film's
    songs; with fewer, it goes to review. Short titles count too ("Aaja Ab To Aaja" opens "Aja Ab To
    Aja, Meri Qismat Ke Kharidar"): the songs only vouch for the film here, they are not merged."""
    if not groups.loose:
        return
    container_of = _containers_of_units(store)
    units = {r["id"]: r["label"] for r in store.conn.execute(
        "SELECT id, label FROM entity WHERE type = %s", (store.pack.unit,)).fetchall()}
    songs: dict[int, list[str]] = defaultdict(list)
    for u, c in container_of.items():
        if u in units:
            key = norm.title(units[u])
            if key:
                songs[groups.find(c)].append(key)
    films: dict[str, set[int]] = defaultdict(set)
    year_of: dict[int, int] = {}
    label_of: dict[int, str] = {}
    for r in recs:
        if r["year"] is None or not r["squashed"]:
            continue
        g = groups.find(r["id"])
        if set(groups.sources(g)) - groups.loose:
            films[r["squashed"]].add(g)
            if r.get("skeleton"):
                films["~" + r["skeleton"]].add(g)
            year_of[g] = min(year_of.get(g, r["year"]), r["year"])
            label_of.setdefault(g, r["label"])

    def opens_like(k: str, t: str) -> bool:
        if title_similarity(k, t, CLEAR_TITLE_RATIO) >= CLEAR_TITLE_RATIO:
            return True
        sk, st = _squash(k.replace(" ", "")), _squash(t.replace(" ", ""))
        return len(sk) >= RELEASE_SHORT_LETTERS and _prefix_similarity(sk, st, RELEASE_SHORT_RATIO) >= RELEASE_SHORT_RATIO

    def shared(release: int, film: int) -> int:
        theirs = songs.get(film, [])
        return sum(1 for k in songs.get(release, []) if any(opens_like(k, t) for t in theirs))

    done: set[int] = set()
    for r in recs:
        g = groups.find(r["id"])
        if g in done or r["year"] is None or not r["squashed"] or set(groups.sources(g)) - groups.loose:
            continue  # only releases no strict source lists, and each group once
        done.add(g)
        own = songs.get(g, [])
        if not own:
            continue
        cands = set(films.get(r["squashed"], ()))
        if r.get("skeleton"):
            cands |= {f for f in films.get("~" + r["skeleton"], ())
                      if any(close_spelling(r["squashed"], o["squashed"]) for o in recs
                             if o["squashed"] and groups.find(o["id"]) == f)}
        cands = {f for f in cands if f != g and year_of.get(f, r["year"]) < r["year"]
                 and tuple(sorted((f, g))) not in distinct and groups.can_join(f, g)}
        if not cands:
            continue
        hits = {f: shared(g, f) for f in cands}
        matched = [f for f, n in hits.items() if n]
        if not matched:
            continue
        # Two earlier records sharing its songs are one film held twice (HFGK's and Atul's), not a
        # remake: a remake's songs are new. The release joins the one sharing the most.
        film = max(matched, key=lambda f: (hits[f], -f))
        if hits[film] >= max(1, RELEASE_SONGS_SHARE * len(own)):
            a, b = sorted((film, g))
            store.merge_entities(a, b, f"release {r['label']!r} dated {r['year']}: {hits[film]} of its "
                                       f"{len(own)} songs are the {year_of[film]} film's")
            groups.union(a, b)
            stats.merged["container"] += 1
            continue
        for f in matched:
            a, b = sorted((f, g))
            if queue_review(store, "container_near_title", [a, b],
                            {"labels": [label_of[f], r["label"]], "years": [year_of[f], r["year"]],
                             "shared_songs": hits[f], "songs": len(own)}, priority=2):
                stats.queued["container"] += 1


_SQUASH = [("oo", "u"), ("ee", "i"), ("q", "k"), ("w", "v"), ("ph", "f"), ("aye", "ae"), ("ay", "ai"),
           ("ai", "e"), ("au", "o")]


def _squash_container(key: str) -> str:
    """A container title's squash key, a little looser than a unit title's: a word-final "h" after a
    vowel goes ("Kya Yeh Bombay Hai"/"Kya Ye Bombay Hai") and "th" is "t" ("Grihasthi"/"Grihasti")."""
    return _squash(re.sub(r"(?<=[aeiou])h\b", "", key).replace(" ", "").replace("th", "t"))


def skeleton(key: str) -> str:
    """A title's consonants only, for transliterations that spell vowels their own way: HFGK's
    "Teree Bahon Men", "Aakhri Ghalati", "Rusavaee" meet "Teri Baahon Mein", "Aakhri Galti", "Rusvai"."""
    t = key.replace(" ", "")
    for a, b in (("ow", "o"), ("aw", "a"), ("x", "ks"), ("w", "v"), ("q", "k"), ("z", "j"), ("ph", "f")):
        t = t.replace(a, b)
    t = re.sub(r"[aeiouyh]", "", t)
    return re.sub(r"(.)\1+", r"\1", t)


SKELETON_MIN = 3  # consonants a container title needs before its skeleton alone may join two records
# ... and how alike the two spellings must still be (squash keys): dropping every vowel and "h" can fold
# different titles together ("Mandi" and the Marathi "Mahananda" are both "mnd"; ratio 0.57), while
# real spelling variants stay close ("Ham Donon"/"Hum Dono" 0.80, "Chunaria"/"Chunariya" 0.94).
SKELETON_SPELLING_RATIO = 0.78


def close_spelling(a: str, b: str) -> bool:
    """Whether two container squash keys are spelling variants, not merely the same consonants."""
    return SequenceMatcher(None, a, b).ratio() >= SKELETON_SPELLING_RATIO


def _squash(text: str) -> str:
    """A rough Latin-script key for Indic transliterations: doubled letters and common vowel spellings folded."""
    for a, b in _SQUASH:
        text = text.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", text)


def _letter_bound(a: Counter, la: int, b: str) -> float:
    """An upper bound on SequenceMatcher(None, x, b).ratio() for any x with letter counts `a` and
    length `la` (the shared letters, as in difflib's quick_ratio), far cheaper than the ratio."""
    if not la and not b:
        return 1.0
    common = sum(min(n, a.get(ch, 0)) for ch, n in Counter(b).items())
    return 2.0 * common / (la + len(b))


def _prefix_similarity(sa: str, la: str, floor: float = 0.0) -> float:
    """The best ratio of `sa` against the openings of `la` a few letters shorter or longer than it.
    With `floor`, openings that cannot beat both the floor and the best so far are not compared, so a
    result under `floor` may be lower than the exact best (one at or above it is exact)."""
    counts, best = Counter(sa), 0.0
    for n in range(max(1, len(sa) - 3), len(sa) + 4):
        b = la[:n]
        if _letter_bound(counts, len(sa), b) < max(best, floor):
            continue
        best = max(best, SequenceMatcher(None, sa, b).ratio())
    return best


TITLE_LETTERS = 32  # compare at most this many letters: the opening line, not the whole verse
MIN_TITLE_LETTERS = 10


def title_similarity(a: str, b: str, floor: float = 0.0) -> float:
    """How alike two normalised titles are, comparing their openings letter by letter.

    One source may give the first line and another the whole opening, often after a spoken or sung
    lead-in ("O Sss ...", "Duniya Chala-Chali Ka Mela ... Do Din Ki Zindagi Hai"), so each title's
    opening is also tried against the other from each later word. Letters are compared, not words,
    because transliterations split words and spell vowels differently ("rang lo" / "ranglo",
    "jaadoogar" / "jadugar"). At most TITLE_LETTERS letters are compared.

    Callers that only ask whether the result reaches a threshold pass it as `floor`: comparisons that
    cannot reach it are skipped, so a result under `floor` is only a lower bound.
    """
    wa, wb = a.split(), b.split()
    if min(len(wa), len(wb)) < 2:
        return 1.0 if wa == wb else 0.0
    best = 0.0
    for x, y in ((wa, wb), (wb, wa)):
        sx = _squash("".join(x))
        for j in range(len(y)):
            sy = _squash("".join(y[j:]))
            n = min(len(sx), len(sy), TITLE_LETTERS)
            if n < MIN_TITLE_LETTERS:
                break
            pen = 0.02 if j else 0.0
            best = max(best, _prefix_similarity(sx[:n], sy, max(best, floor) + pen) - pen)
            if best >= 0.999:
                return best
    return best


SHORT_TITLE_LETTERS = 6  # a release database's short title ("O Sunta Ja", "Ruk Ja Raat") ...


def short_title_similarity(a: str, b: str) -> float:
    """How closely the shorter of two titles opens the longer, for titles under MIN_TITLE_LETTERS
    that `title_similarity` does not compare. A release database often keeps only a song's first
    words ("Ruk Ja Raat" for "Ruk Ja Rat, Thahar Ja Re Chanda"); callers use it only when one record
    comes from such a source."""
    sa, sb = _squash(a.replace(" ", "")), _squash(b.replace(" ", ""))
    if len(sa) > len(sb):
        sa, sb = sb, sa
    if len(sa) < SHORT_TITLE_LETTERS or len(sa) >= MIN_TITLE_LETTERS:
        return 0.0
    return _prefix_similarity(sa, sb)


def catalogue_key(number: str) -> str | None:
    """A release's catalogue number reduced for matching: letters and digits only, upper case,
    without a trailing letter suffix ("BCD 16953 AR" and "BCD-16953" -> "BCD16953")."""
    key = re.sub(r"[^0-9A-Z]", "", fold(number).upper())
    key = re.sub(r"(?<=\d)[A-Z]+$", "", key)
    return key if re.search(r"\d", key) and len(key) >= 3 else None


def matrix_key(matrix: str) -> str | None:
    """A master's matrix number reduced for matching: letters and digits only, upper case
    ("E0-VB-4267" and "E0VB-4267" -> "E0VB4267"; "D4AB-0519" -> "D4AB519"). A trailing take or remake number ("-2") makes the
    key None: it names one take, which may not be the master another source lists."""
    if re.search(r"\d-\d{1,2}$", matrix.strip()):
        return None
    key = re.sub(r"[^0-9A-Z]", "", fold(matrix).upper())
    key = re.sub(r"(?<=[A-Z])0+(?=\d)", "", key)  # "D4AB-0519" and "D4-AB-519"
    return key if re.search(r"\d{3}", key) else None


def _merge_by_matrix(store, groups, distinct, stats, unit_recs) -> None:
    kinds = {r["id"]: r for r in unit_recs}
    by_key: dict[str, list[int]] = defaultdict(list)
    for r in store.conn.execute(
        """SELECT c.entity_id, c.value #>> '{}' AS v FROM claim c JOIN entity e ON e.id = c.entity_id
           WHERE e.type = %s AND c.field = 'matrix' AND c.status = 'active' ORDER BY c.entity_id""",
        (store.pack.unit,)).fetchall():
        key = matrix_key(r["v"] or "")
        if key and r["entity_id"] in kinds and r["entity_id"] not in by_key[key]:
            by_key[key].append(r["entity_id"])
    for key, ids in sorted(by_key.items()):
        for other in ids[1:]:
            a, b = groups.find(ids[0]), groups.find(other)
            if a == b or tuple(sorted((a, b))) in distinct or not groups.can_join(a, b):
                continue
            keep, gone = sorted((a, b))
            store.merge_entities(keep, gone, f"same matrix {key}")
            groups.union(keep, gone)
            stats.merged["unit"] += 1


def _catalogues_of_units(store: Store) -> dict[int, set[str]]:
    """Catalogue numbers a unit's own sources give. A source in `unit_mode: enrich` attached its
    numbers to units by title likeness, so they are no evidence that two units are one song:
    a compilation's number would let a weak title match through."""
    enrich = sorted(x["id"] for x in store.pack.data.get("sources", []) if x.get("unit_mode") == "enrich")
    out: dict[int, set[str]] = defaultdict(set)
    for r in store.conn.execute(
        """SELECT c.entity_id, c.value #>> '{}' AS v FROM claim c JOIN entity e ON e.id = c.entity_id
           WHERE e.type = %s AND c.field = 'catalogue' AND c.status = 'active'
             AND NOT (c.source_id = ANY(%s))""", (store.pack.unit, enrich)
    ).fetchall():
        key = catalogue_key(r["v"] or "")
        if key:
            out[r["entity_id"]].add(key)
    return out


def resolve_units(store: Store, norm: Normaliser, stats: ResolveStats) -> None:
    """Units with alike titles in one context: the same container (a film, a session) or, for
    records with no shared container, the same release catalogue number (a release database
    such as MusicBrainz knows which issue a recording is on, not which session made it)."""
    groups, distinct = Groups(store), _distinct_pairs(store)
    container_of = _containers_of_units(store)
    blocks: dict[tuple, list[dict]] = defaultdict(list)
    unit_recs = _records(store, store.pack.unit)
    groups.note_sources(unit_recs)
    for r in unit_recs:
        c = container_of.get(r["id"])
        blocks[(groups.find(c) if c else None, norm.title(r["label"]))].append(r)
    for (container, key), block in blocks.items():
        if key and container is not None:
            _merge_or_queue(store, groups, distinct, stats, "unit", block, {"key": key, "container": container})

    # Other titles inside one container, from different sources: a clear, mutual best match is
    # merged; a weaker one goes to review.
    by_container: dict[int, list[tuple[str, dict]]] = defaultdict(list)
    for (container, key), block in blocks.items():
        if key and container is not None:
            by_container[container].extend((key, r) for r in block)
    for container, entries in by_container.items():
        _match_titles(store, groups, distinct, stats, entries, {"container": container})

    # The same matrix number (a master's ledger number) from different sources is the same recording.
    _merge_by_matrix(store, groups, distinct, stats, unit_recs)

    # Then the same catalogue number: each issue is a context of its own.
    by_catalogue: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    catalogues = _catalogues_of_units(store)
    for r in unit_recs:
        key = norm.title(r["label"])
        if key:
            for cat in catalogues.get(r["id"], ()):
                by_catalogue[cat].append((key, r))
    for cat, entries in sorted(by_catalogue.items()):
        if len({s for _k, r in entries for s in r["sources"]}) > 1:
            _match_titles(store, groups, distinct, stats, entries, {"catalogue": cat})

    _match_reused(store, norm, groups, distinct, stats, unit_recs, container_of)

    if store.pack.data["canon_model"].get("match_titles_across_containers"):
        if _has_kind_containers(store):
            _match_works_across_containers(store, norm, groups, distinct, stats, unit_recs, container_of)
            _match_floating_by_title(store, norm, groups, distinct, stats, unit_recs, container_of)
        else:
            _match_uncontained_by_title(store, norm, groups, distinct, stats, unit_recs)


REUSE_KEY_LETTERS = 5  # titles are compared only when one opens like the other, from its first or second word


def _opening_keys(key: str) -> set[str]:
    words = key.split()
    return {k for k in (_squash("".join(words[i:]))[:REUSE_KEY_LETTERS] for i in range(min(2, len(words))))
            if len(k) == REUSE_KEY_LETTERS}


def _match_reused(store, norm, groups, distinct, stats, unit_recs, container_of) -> None:
    """A recording found only in containers dated after the pack's `identity.reissues_after` (an old
    song reused in a new film, a compilation only a later release dates) is not a new offering: it is
    the canon song of a like title in a container dated no later than that year.

    Only units credited to the maestro that no source has given a tier are matched: a song a register
    lists (a shelved film's song released late) is an original, and a source's list of a later film's
    songs without credits names other singers' songs too. Candidates are canon songs with a tier, so
    copies that are themselves floating never multiply the choices. When the late container's title
    names films of the canon (a CD of two old soundtracks), only songs of those films are candidates,
    and a match elsewhere goes to review. A clear best match (similarity >= AUTO_TITLE_RATIO, leading
    the next by TIE_MARGIN) merges; a tie at that level goes to review; looser titles are left."""
    cutoff = store.pack.data["identity"].get("reissues_after")
    if not cutoff:
        return
    first: dict[int, int] = {}  # container group -> its earliest year
    for cid, y in _years(store).items():
        g = groups.find(cid)
        first[g] = min(first.get(g, y), y)
    tiered: set[int] = set()
    for r in store.conn.execute("SELECT DISTINCT entity_id FROM claim WHERE field = 'tier' AND status = 'active'"):
        tiered.add(groups.find(r["entity_id"]))
    early: dict[int, str] = {}
    late: dict[int, str] = {}
    for r in unit_recs:
        c = container_of.get(r["id"])
        key = norm.title(r["label"])
        if c is None or not key:
            continue
        y = first.get(groups.find(c))
        if y is None:
            continue
        (early if y <= cutoff else late).setdefault(groups.find(r["id"]), key)
    maestro = store.maestro_entity()
    credited = {groups.find(r["entity_id"]) for r in store.conn.execute(
        """SELECT DISTINCT entity_id FROM claim WHERE field = 'credit' AND status = 'active'
             AND ref_entity_id = %s""", (maestro,)).fetchall()}
    late = {g: k for g, k in late.items() if g not in early and g not in tiered and g in credited}
    early = {g: k for g, k in early.items() if g in tiered}
    # Which canon films a late container's title names ("Aar Paar / Mr. & Mrs. 55", a CD of two).
    def film_key(label: str) -> str:  # "Mr. & Mrs. 55" and "Mr And Mrs 55" alike
        return _squash_container(norm.container(re.sub(r"(?i)\band\b|&", " ", label)))

    ckeys: dict[int, set[str]] = defaultdict(set)
    clabels: dict[int, list[str]] = defaultdict(list)
    for r in _records(store, "container"):
        g = groups.find(r["id"])
        clabels[g].append(r["label"])
        k = film_key(r["label"])
        if k:
            ckeys[g].add(k)
    film_of: dict[int, int] = {}
    for r in unit_recs:
        c = container_of.get(r["id"])
        if c is not None:
            film_of.setdefault(groups.find(r["id"]), groups.find(c))
    early_films = {c for c, y in first.items() if y <= cutoff}

    def named_films(c: int) -> set[int]:
        parts = [p for label in clabels.get(c, []) for p in re.split(r"\s*(?:/|,| - )\s*", label) if p]
        text = " ".join(film_key(p) for p in parts)
        return {f for f in early_films if f != c and any(len(k) >= 4 and k in text for k in ckeys[f])}
    index: dict[str, set[int]] = defaultdict(set)
    for g, key in early.items():
        for k in _opening_keys(key):
            index[k].add(g)
    for g0, key in sorted(late.items()):
        g = groups.find(g0)
        pool = {groups.find(c) for k in _opening_keys(key) for c in index.get(k, ())}
        cands = sorted(((title_similarity(key, early[c], AUTO_TITLE_RATIO), c) for c in pool
                        if c in early and groups.can_join(g, c) and tuple(sorted((g, c))) not in distinct),
                       reverse=True)
        cands = [(sim, c) for sim, c in cands if sim >= AUTO_TITLE_RATIO]
        if not cands:
            continue
        named = named_films(film_of[g0]) if g0 in film_of else set()
        outside = bool(named) and not any(film_of.get(c) in named for _s, c in cands)
        if named and not outside:
            cands = [(s_, c) for s_, c in cands if film_of.get(c) in named]
        sim, c = cands[0]
        if not outside and (len(cands) == 1 or sim - cands[1][0] >= TIE_MARGIN):
            keep, other = sorted((g, c))
            store.merge_entities(keep, other, f"title {key!r} ~ {early[c]!r} ({sim:.2f}): a recording reused "
                                              f"after {cutoff} is the earlier unit, not a new one")
            groups.union(keep, other)
            if keep != c:
                early[keep] = early.pop(c)
                film_of[keep] = film_of.get(c)
            stats.merged["unit"] += 1
        else:
            for sim, c in cands[:3]:
                if queue_review(store, "unit_reused", [g, c],
                                {"labels": [key, early[c]], "similarity": round(sim, 3),
                                 "candidates": len(cands), "reissues_after": cutoff}, priority=1):
                    stats.queued["unit"] += 1


WRITER_ROLES = ("composer", "lyricist", "songwriter")


def _match_works_across_containers(store, norm, groups, distinct, stats, unit_recs, container_of) -> None:
    """A canon of works (`canon_model.unit: work`, a lyricist's songs): one song placed in two films by
    different sources (its first film by one, a later film that reused it by another) is one work.
    Units in containers of the canon's kind, each credited to the maestro as a writer (or placed by
    `maestro-films place`), with the same
    title, merge when no source holds both and the co-writers they name agree (or one names none);
    the earliest film stays the container. Co-writers that disagree send the pair to review."""
    if store.pack.data["canon_model"]["unit"] != "work":
        return
    from maestro.films import names_agree

    kind = store.pack.data["canon_model"]["container"]
    of_kind = {r["entity_id"] for r in store.conn.execute(
        """SELECT entity_id FROM claim WHERE field = 'container_kind' AND status = 'active'
             AND value #>> '{}' = %s""", (kind,)).fetchall()}
    # Credited to the maestro as a writer, or placed in its film by `maestro-films place` (a register song
    # of the same title as one of the canon's, in a film the rules tie to the maestro).
    credited = {r["entity_id"] for r in store.conn.execute(
        """SELECT entity_id FROM claim WHERE status = 'active' AND (field = 'placement'
             OR (field = 'credit' AND ref_entity_id = %s AND value ->> 'role' = ANY(%s)))""",
        (store.maestro_entity(), list(WRITER_ROLES))).fetchall()}
    cowriters: dict[int, list[str]] = defaultdict(list)
    for r in store.conn.execute(
            """SELECT entity_id, value ->> 'name' AS name FROM claim WHERE field = 'credit_unlinked'
                 AND status = 'active' AND value ->> 'role' = ANY(%s)""", (list(WRITER_ROLES),)).fetchall():
        cowriters[r["entity_id"]].append(r["name"])
    by_key: dict[str, list[int]] = defaultdict(list)
    for r in unit_recs:
        key = norm.title(r["label"])
        if key and container_of.get(r["id"]) in of_kind:
            by_key[key].append(r["id"])
    for key, ids in sorted(by_key.items()):
        members = groups.members(ids)
        gs = sorted(g for g, ms in members.items() if any(m in credited for m in ms))
        if len(gs) < 2:
            continue
        names = {g: [n for m in members[g] for n in cowriters.get(m, [])] for g in gs}
        for g in gs[1:]:
            a, b = groups.find(gs[0]), groups.find(g)
            if a == b or tuple(sorted((a, b))) in distinct or not groups.can_join(a, b):
                continue
            if names_agree(names[gs[0]], names[g]) is False:
                if queue_review(store, "unit_same_title", [a, b],
                                {"labels": [key, key], "cowriters": [names[gs[0]], names[g]]}, priority=0):
                    stats.queued["unit"] += 1
                continue
            keep, other = sorted((a, b))
            store.merge_entities(keep, other, f"title {key!r}: one work, placed in two films by different sources")
            groups.union(keep, other)
            stats.merged["unit"] += 1


def _has_kind_containers(store: Store) -> bool:
    return store.conn.execute(
        """SELECT EXISTS (SELECT 1 FROM claim WHERE field = 'container_kind' AND status = 'active'
             AND value #>> '{}' = %s) AS x""", (store.pack.data["canon_model"]["container"],)).fetchone()["x"]


YEAR_SLACK = 2  # a work's year differs between sources (composition, premiere, publication)


def _match_uncontained_by_title(store, norm, groups, distinct, stats, unit_recs) -> None:
    """No source places units in containers (a composer's works with no catalogue): units from
    different sources whose whole titles match are merged when each is the other's only candidate
    and their years, where both are known, are at most YEAR_SLACK apart. Other matches go to review.
    A unit of a `*_recording` kind only matches another recording, never a work."""
    years = _years(store)
    openings = bool(store.pack.data["canon_model"].get("match_title_openings"))
    recordings = {groups.find(r["entity_id"]) for r in store.conn.execute(
        """SELECT entity_id FROM claim WHERE field = 'work_kind' AND status = 'active'
             AND value #>> '{}' LIKE '%%\\_recording' ESCAPE '\\'""").fetchall()}
    keys: dict[int, set[str]] = defaultdict(set)
    year: dict[int, int] = {}
    for r in unit_recs:
        g = groups.find(r["id"])
        keys[g] |= _title_keys(norm, r["label"])
        if r["id"] in years:
            year[g] = min(year.get(g, years[r["id"]]), years[r["id"]])

    def candidates(g):
        out = []
        for c in keys:
            if c == g or groups.find(c) != c or not groups.can_join(g, c) or tuple(sorted((g, c))) in distinct:
                continue
            if (g in recordings) != (c in recordings):
                continue  # a recording (kind *_recording) is not the work it records
            if g in year and c in year and abs(year[g] - year[c]) > YEAR_SLACK:
                continue
            sim = max((whole_title_similarity(x, y) for x in keys[g] for y in keys[c]), default=0.0)
            if openings and sim < WHOLE_TITLE_RATIO:
                sim = max(sim, max((opening_similarity(x, y) for x in keys[g] for y in keys[c]), default=0.0))
            if sim >= WHOLE_TITLE_RATIO:
                out.append((sim, c))
        return out

    for g0 in sorted(keys):
        g = groups.find(g0)
        if g != g0:
            continue
        cands = candidates(g)
        if len(cands) == 1 and [c for _s, c in candidates(cands[0][1])] == [g]:
            sim, c = cands[0]
            keep, other = sorted((g, c))
            store.merge_entities(keep, other, f"title {sorted(keys[g])[0]!r} ~ {sorted(keys[c])[0]!r} ({sim:.2f}): "
                                              "each the other's only match, different sources")
            groups.union(keep, other)
            keys[keep] = keys.pop(other) | keys[keep]
            if other in year:
                year[keep] = min(year.get(keep, year[other]), year.pop(other))
            stats.merged["unit"] += 1
        else:
            for sim, c in cands:
                if queue_review(store, "unit_same_title", [g, c],
                                {"labels": [sorted(keys[g])[0], sorted(keys[c])[0]], "similarity": round(sim, 3),
                                 "years": [year.get(g), year.get(c)]}, priority=0):
                    stats.queued["unit"] += 1


OPENING_LETTERS = 9  # the shorter title's letters before an opening alone may match (`opening_similarity`)


def _opening_key(t: str) -> str:
    """A title's letters for `opening_similarity`: a leading track number gone, no spaces, and the
    aspirate "h" after a consonant dropped, so IAST ("Sādhiñcenē", "rucirā") meets common spellings
    ("Sadhinchene", "Ruchira")."""
    t = re.sub(r"^\d{1,3}\s+", "", t).replace(" ", "")
    return _squash(re.sub(r"(?<=[bcdgjkpstr])h", "", t))


def opening_similarity(a: str, b: str) -> float:
    """How closely the shorter of two titles opens the longer, for works known by their opening words
    (a Carnatic kriti by its pallavi: MusicBrainz's "Sadhinchene" is Wikipedia's "Sādhiñcenē ō manasā").
    Used only where the pack sets `canon_model.match_title_openings`."""
    x, y = _opening_key(a), _opening_key(b)
    if len(x) > len(y):
        x, y = y, x
    if len(x) < OPENING_LETTERS:
        return 0.0
    return _prefix_similarity(x, y)


def _release_years(store: Store) -> dict[int, int]:
    return {r["entity_id"]: r["y"] for r in store.conn.execute(
        """SELECT entity_id, min((value #>> '{}')::int) AS y FROM claim
           WHERE field = 'release_year' AND status = 'active' AND jsonb_typeof(value) = 'number'
           GROUP BY entity_id""").fetchall()}


WHOLE_TITLE_RATIO = 0.9  # canon-wide matching compares whole titles: no context narrows the field


def _whole_core(t: str) -> str:
    words = t.split()
    if len(words) > 1 and words[0] in ("the", "a", "an"):
        words = words[1:]
    return _squash("".join(words))


def whole_title_similarity(a: str, b: str) -> float:
    """How alike two whole normalised titles are, ignoring a leading article and spelling-level
    differences ("The Rovin' Gambler" / "Roving Gambler"). Unlike `title_similarity`, a title that
    only opens another ("Turn the World Around" / "... the Other Way") does not score high."""
    x, y = _whole_core(a), _whole_core(b)
    if not x or not y:
        return 0.0
    return 1.0 if x == y else SequenceMatcher(None, x, y, autojunk=False).ratio()


class WholeTitleIndex:
    """Finds the titles whose `whole_title_similarity` to a query reaches a threshold, without
    comparing every pair: titles are bucketed by length (a ratio of r needs the shorter title to be at
    least r/(2-r) of the longer), and cheap upper bounds are checked before the full comparison."""

    def __init__(self, items: dict[int, set[str]]):
        self.by_len: dict[int, list[tuple[str, int]]] = defaultdict(list)
        for ident, titles in items.items():
            for t in titles:
                core = _whole_core(t)
                if core:
                    self.by_len[len(core)].append((core, ident))

    def matches(self, titles: set[str], threshold: float) -> dict[int, float]:
        out: dict[int, float] = {}
        f = threshold / (2 - threshold)
        for t in titles:
            x = _whole_core(t)
            if not x:
                continue
            sm = SequenceMatcher(None, autojunk=False)
            sm.set_seq2(x)  # the query is indexed once and compared with each candidate
            lo, hi = int(len(x) * f), int(len(x) / f) + 1
            for n in range(max(lo, 1), hi + 1):
                for core, ident in self.by_len.get(n, ()):
                    if core == x:
                        sim = 1.0
                    else:
                        sm.set_seq1(core)
                        if sm.real_quick_ratio() < threshold or sm.quick_ratio() < threshold:
                            continue
                        sim = sm.ratio()
                    if sim >= threshold and sim > out.get(ident, 0.0):
                        out[ident] = sim
        return out


def _title_keys(norm: Normaliser, label: str) -> set[str]:
    """The normalised title, and the same with any bracketed part kept ("The Richest Man (in the
    World)" is also "the richest man in the world")."""
    return {k for k in (norm.title(label), norm.title(re.sub(r"[()\[\]]", " ", label))) if k}


def _match_floating_by_title(store, norm, groups, distinct, stats, unit_recs, container_of) -> None:
    """A unit no container of the canon's kind holds (a release database's recording, seen only on
    compilations) is matched to a contained unit with the same or a near title anywhere in the canon.
    It merges when exactly one such unit could be it: from another source, recorded no later than
    the floating unit was first released. Several candidates (a song recorded more than once) go to
    review, one pair each. A container counts when its `container_kind` is the pack's container."""
    kind = store.pack.data["canon_model"]["container"]
    of_kind = {r["entity_id"] for r in store.conn.execute(
        """SELECT entity_id FROM claim WHERE field = 'container_kind' AND status = 'active'
             AND value #>> '{}' = %s""", (kind,)).fetchall()}
    years, released = _years(store), _release_years(store)
    defaults = {x["id"]: x["default_tier"] for x in store.pack.data.get("sources", []) if x.get("default_tier")}
    tiers: dict[int, str] = {}
    for r in store.conn.execute(
        """SELECT entity_id, value #>> '{}' AS t FROM claim WHERE field = 'tier' AND status = 'active'"""
    ).fetchall():
        tiers.setdefault(groups.find(r["entity_id"]), r["t"])
    anchored: dict[int, str] = {}
    floating: dict[int, str] = {}
    keys: dict[int, set[str]] = {}
    first_release: dict[int, int] = {}
    unit_year: dict[int, int] = {}
    for r in unit_recs:
        key = norm.title(r["label"])
        if r["id"] in container_of and container_of[r["id"]] in of_kind and key:
            g = groups.find(r["id"])
            anchored.setdefault(g, key)
            keys.setdefault(g, _title_keys(norm, r["label"]))
            y = years.get(r["id"]) or years.get(container_of[r["id"]])
            if y:
                unit_year[g] = min(unit_year.get(g, y), y)
    for r in unit_recs:
        g, key = groups.find(r["id"]), norm.title(r["label"])
        if key and g not in anchored:
            floating.setdefault(g, key)
            keys.setdefault(g, _title_keys(norm, r["label"]))
        if r["id"] in released:
            first_release[g] = min(first_release.get(g, released[r["id"]]), released[r["id"]])
    index = WholeTitleIndex({c: keys[c] for c in anchored})
    for g0, key in sorted(floating.items()):
        g = groups.find(g0)
        if g in anchored:
            continue  # joined an anchored unit earlier in this pass
        cands = []
        for c0, sim in index.matches(keys[g0], WHOLE_TITLE_RATIO).items():
            c = groups.find(c0)
            if c not in anchored or c == g or not groups.can_join(g, c) or tuple(sorted((g, c))) in distinct:
                continue
            if c in unit_year and g in first_release and unit_year[c] > first_release[g]:
                continue  # recorded after the floating unit was already on a release
            cands.append((sim, c, anchored[c]))
        best: dict[int, tuple[float, int, str]] = {}
        for x in cands:  # an anchored unit that absorbed others is listed once, at its best
            if x[0] > best.get(x[1], (0.0,))[0]:
                best[x[1]] = x
        cands = sorted(best.values(), key=lambda x: (-x[0], x[1]))
        # A release database's recording was issued: prefer candidates of its source's default tier
        # (issued takes) over unissued alternates of the same title.
        want = {defaults[x] for x in groups.sources(g) if x in defaults}
        if len(want) == 1 and any(tiers.get(c) in want for _s, c, _k in cands):
            cands = [x for x in cands if tiers.get(x[1]) in want]
        if len(cands) == 1:
            sim, c, ckey = cands[0]
            keep, other = sorted((g, c))
            store.merge_entities(keep, other, f"title {key!r} ~ {ckey!r} ({sim:.2f}): the only {kind} unit of that "
                                              f"title (first released {first_release.get(g, '?')})")
            groups.union(keep, other)
            anchored[keep] = anchored.pop(c)
            keys[keep] = keys.pop(c) | keys.get(g0, set())
            stats.merged["unit"] += 1
        else:
            for sim, c, ckey in cands:
                if queue_review(store, "unit_same_title", [g, c],
                                {"labels": [key, ckey], "floating": g, "similarity": round(sim, 3),
                                 "candidates": len(cands),
                                 "recorded": unit_year.get(c), "first_released": first_release.get(g)},
                                priority=0):
                    stats.queued["unit"] += 1


def _match_titles(store, groups, distinct, stats, entries, context) -> None:
    """Within one context, merge each clear, mutual best title match between records of different
    sources; queue weaker or tied ones for review."""
    # Scores between groups (records already merged count as one), keeping each pair's best.
    scores: dict[tuple[int, int], tuple[float, str, str, dict, dict]] = {}
    for i, (ka, ra) in enumerate(entries):
        for j in range(i + 1, len(entries)):
            kb, rb = entries[j]
            a, b = groups.find(ra["id"]), groups.find(rb["id"])
            if a == b or (set(ra["sources"]) & set(rb["sources"])) - groups.loose:
                continue  # one source listing two titles in a context means two units
            sim = title_similarity(ka, kb, REVIEW_TITLE_RATIO)
            if sim < REVIEW_TITLE_RATIO and (set(ra["sources"]) | set(rb["sources"])) & groups.loose:
                sim = short_title_similarity(ka, kb)
            pair = (min(a, b), max(a, b))
            if sim >= REVIEW_TITLE_RATIO and sim > scores.get(pair, (0.0,))[0]:
                scores[pair] = (sim, ka, kb, ra, rb)
    ranked: dict[int, list[tuple[float, int]]] = defaultdict(list)  # per group: its candidates, best first
    for (a, b), (sim, *_rest) in scores.items():
        ranked[a].append((sim, b))
        ranked[b].append((sim, a))
    for lst in ranked.values():
        lst.sort(reverse=True)

    def margin(x):  # how far the best candidate leads the next one (1.0 when there is no other)
        lst = ranked[x]
        return lst[0][0] - lst[1][0] if len(lst) > 1 else 1.0

    where = ", ".join(f"{k} {v}" for k, v in context.items())
    for (a0, b0), (sim, ka, kb, ra, rb) in sorted(scores.items(), key=lambda kv: -kv[1][0]):
        a, b = groups.find(a0), groups.find(b0)
        if a == b or tuple(sorted((a, b))) in distinct:
            continue
        if not groups.can_join(a, b):
            continue  # one side's group already holds a record from the other's source
        mutual = ranked[a0][0][1] == b0 and ranked[b0][0][1] == a0
        lead = min(margin(a0), margin(b0))
        clear = lead >= TIE_MARGIN and (sim >= AUTO_TITLE_RATIO or (sim >= CLEAR_TITLE_RATIO and lead >= CLEAR_MARGIN))
        if mutual and clear:
            keep, other = sorted((a, b))
            store.merge_entities(keep, other, f"title {ka!r} ~ {kb!r} ({sim:.2f}) in {where}, different sources")
            groups.union(keep, other)
            stats.merged["unit"] += 1
        elif queue_review(store, "unit_near_title", [a, b],
                          {"labels": [ra["label"], rb["label"]], **context, "similarity": round(sim, 3)},
                          priority=1):
            stats.queued["unit"] += 1


def unlink_non_people(store: Store) -> int:
    """Turn credits to records that name no person into `credit_unlinked` claims.

    Some sources file a chorus or a group under a person id ("Chorus Vocal", HFGK's "Korus"). The
    pack's `lexicon.not_people` table (`name<TAB>shown as`) lists those names; each active credit to
    such a record is superseded by a `credit_unlinked` claim carrying the shown name, the way a
    source's unnamed credits are kept. It runs on every resolve, so a re-crawl or replay is corrected
    again. Returns the number of credits turned.
    """
    names = load_display_names(store.pack.path.parent, store.pack.data.get("lexicon", {}).get("not_people"))
    if not names:
        return 0
    ids = [r["id"] for r in store.conn.execute("SELECT id, label FROM entity WHERE type = 'person'").fetchall()
           if fold(r["label"]) in names]
    rows = store.conn.execute(
        """SELECT c.*, e.label FROM claim c JOIN entity e ON e.id = c.ref_entity_id
           WHERE c.ref_entity_id = ANY(%s) AND c.field = 'credit' AND c.status = 'active' ORDER BY c.id""",
        (ids,)).fetchall()
    for r in rows:
        role = (r["value"] or {}).get("role") if isinstance(r["value"], dict) else None
        shown = names[fold(r["label"])]
        if shown:  # an empty "shown as" drops the credit: a piece of another name, such as a degree
            store.upsert_claim(r["entity_id"], "credit_unlinked", value={"role": role, "name": shown},
                               **_carried(r))
        store.conn.execute("UPDATE claim SET status = 'superseded' WHERE id = %s", (r["id"],))
    return len(rows)


def _carried(r: dict) -> dict:
    """The provenance of a claim, for the claim that supersedes it."""
    return {"source_id": r["source_id"], "kind": r["kind"], "confidence": r["confidence"],
            "extractor": r["extractor"], "extractor_version": r["extractor_version"],
            "raw_page_id": r["raw_page_id"], "private": r["visibility"] == "private"}


def complete_surname_credits(store: Store) -> int:
    """Give a unit's surname-only credit the full name its container credits.

    Some sources credit a song to a bare surname ("Malik", "Dehalvi") where the film's own credits
    name the person in full ("Varma Malik"). When the container's credits in the same role hold
    exactly one other person whose name ends with that word, the unit's credit is superseded by a
    credit to that person; with none or several (two Dehalvis in one film) it stays as it is. A
    container that credits the bare name itself is left alone. Runs on every resolve. Returns the
    number of credits moved.
    """
    groups = Groups(store)
    unit = store.pack.unit
    one_word = {r["id"]: fold(r["label"]) for r in store.conn.execute(
        "SELECT id, label FROM entity WHERE type = 'person'").fetchall()
        if len(fold(r["label"]).split()) == 1 and len(fold(r["label"])) >= 3}
    if not one_word:
        return 0
    rows = store.conn.execute(
        """SELECT c.*, p.ref_entity_id AS container FROM claim c
           JOIN entity u ON u.id = c.entity_id AND u.type = %s
           JOIN claim p ON p.entity_id = c.entity_id AND p.field = 'part_of' AND p.status = 'active'
           WHERE c.ref_entity_id = ANY(%s) AND c.field = 'credit' AND c.status = 'active' ORDER BY c.id""",
        (unit, list(one_word))).fetchall()
    film_credits: dict[tuple[int, str], list[tuple[int, str]]] = defaultdict(list)
    for r in store.conn.execute(
        """SELECT DISTINCT c.entity_id, c.value ->> 'role' AS role, c.ref_entity_id, e.label
           FROM claim c JOIN entity e ON e.id = c.ref_entity_id
           WHERE c.entity_id = ANY(%s) AND c.field = 'credit' AND c.status = 'active'""",
        (list({r["container"] for r in rows}),)).fetchall():
        film_credits[(r["entity_id"], r["role"])].append((r["ref_entity_id"], fold(r["label"])))
    moved = 0
    for r in rows:
        role = (r["value"] or {}).get("role") if isinstance(r["value"], dict) else None
        word, me = one_word[r["ref_entity_id"]], groups.find(r["ref_entity_id"])
        credited = film_credits.get((r["container"], role), [])
        if any(groups.find(pid) == me for pid, _ in credited):
            continue  # the film credits the bare name too: it is a person of its own
        full = {groups.find(pid) for pid, name in credited
                if len(name.split()) > 1 and name.split()[-1] == word}
        if len(full) != 1:
            continue
        store.upsert_claim(r["entity_id"], "credit", value=r["value"], ref_entity_id=full.pop(), **_carried(r))
        store.conn.execute("UPDATE claim SET status = 'superseded' WHERE id = %s", (r["id"],))
        moved += 1
    return moved


def resolve(store: Store) -> ResolveStats:
    """Run every resolution pass once. Safe to re-run: existing merges and reviews are kept."""
    norm = Normaliser.for_store(store)
    stats = ResolveStats()
    stats.unlinked = unlink_non_people(store)
    stats.completed = complete_surname_credits(store)
    resolve_people(store, norm, stats)
    resolve_containers(store, norm, stats)
    resolve_units(store, norm, stats)
    close_settled_reviews(store)
    return stats


def close_settled_reviews(store: Store) -> int:
    """Close open review items whose subjects have since been merged into one entity, and items about
    a floating unit that has since been matched to a unit with a container (the question "which one
    is it?" is answered; what is left would compare two other units nobody asked about)."""
    groups = Groups(store)
    contained = {groups.find(r["entity_id"]) for r in store.conn.execute(
        """SELECT DISTINCT p.entity_id FROM claim p JOIN claim k ON k.entity_id = p.ref_entity_id
           WHERE p.field = 'part_of' AND p.status = 'active' AND k.field = 'container_kind'
             AND k.status = 'active' AND k.value #>> '{}' = %s""",
        (store.pack.data["canon_model"]["container"],)).fetchall()}
    closed = 0
    for item in open_reviews(store, limit=100000):
        floating = (item["evidence"] or {}).get("floating")
        if len({groups.find(i) for i in item["subject_ids"]}) == 1:
            store.conn.execute(
                """UPDATE review_item SET status = 'decided', decision = 'merge', note = 'merged by a resolution rule',
                   decided_at = now() WHERE id = %s""", (item["id"],))
            closed += 1
        elif floating is not None and groups.find(floating) in contained:
            store.conn.execute(
                """UPDATE review_item SET status = 'dismissed', note = 'the floating unit was matched since',
                   decided_at = now() WHERE id = %s""", (item["id"],))
            closed += 1
    return closed


def export_reviews(store: Store, limit: int = 100000) -> list[dict[str, Any]]:
    """Open review items with what a reviewer needs to decide each one: for every subject (taken at
    its merge root) its label, type, sources, and a few facts (year, container, credits, other
    identifiers). Used to build a review page outside the store."""
    groups = Groups(store)
    items = open_reviews(store, limit)
    roots = {groups.find(i) for it in items for i in it["subject_ids"]}
    members: dict[int, list[int]] = defaultdict(list)
    for r in store.conn.execute("SELECT id FROM entity").fetchall():
        g = groups.find(r["id"])
        if g in roots:
            members[g].append(r["id"])
    ids = [i for g in roots for i in members[g]]
    ent = {r["id"]: r for r in store.conn.execute(
        "SELECT id, type, label FROM entity WHERE id = ANY(%s)", (ids,)).fetchall()}
    facts: dict[int, dict[str, Any]] = {g: {"sources": set(), "facts": defaultdict(set)} for g in roots}
    rows = store.conn.execute(
        """SELECT c.entity_id, c.field, c.value, c.source_id, r.label AS ref_label, c.ref_entity_id
           FROM claim c LEFT JOIN entity r ON r.id = c.ref_entity_id
           WHERE c.entity_id = ANY(%s) AND c.status = 'active'
             AND c.field IN ('xref', 'year', 'release_year', 'part_of', 'credit', 'matrix', 'catalogue', 'title',
                             'work_kind', 'role', 'issues', 'date', 'primary_performer', 'film')""", (ids,)).fetchall()
    maestro = store.maestro_entity()
    for r in rows:
        g = groups.find(r["entity_id"])
        f = facts[g]
        if r["source_id"] not in ("claude", "user"):
            f["sources"].add(r["source_id"])
        field, v = r["field"], r["value"]
        if field == "xref":
            continue
        if field == "part_of":
            f["facts"]["in"].add(r["ref_label"] or "")
        elif field == "credit":
            if r["ref_entity_id"] != maestro:
                f["facts"][(v or {}).get("role") or "credit"].add(r["ref_label"] or "")
        elif field == "title":
            if v != ent.get(r["entity_id"], {}).get("label"):
                f["facts"]["also titled"].add(str(v))
        else:
            f["facts"][field.replace("_", " ")].add(v if isinstance(v, (int, str)) else json.dumps(v, ensure_ascii=False))
    # People: how they are credited, and on what (a few examples with the container and year).
    for r in store.conn.execute(
        """SELECT c.ref_entity_id, c.value ->> 'role' AS role, count(*) AS n,
                  (array_agg(u.label ORDER BY u.id))[1:3] AS examples
           FROM claim c JOIN entity u ON u.id = c.entity_id
           WHERE c.ref_entity_id = ANY(%s) AND c.field = 'credit' AND c.status = 'active'
           GROUP BY 1, 2""", (ids,)).fetchall():
        g = groups.find(r["ref_entity_id"])
        f = facts[g]["facts"]
        f[f"credited as {r['role']}"].add(f"{r['n']} times, e.g. " + "; ".join(r["examples"]))
    out = []
    for it in items:
        subjects = []
        for sid in it["subject_ids"]:
            g = groups.find(sid)
            e = ent.get(g) or {"type": "?", "label": "?"}
            fx = {k: sorted(map(str, v))[:6] for k, v in sorted(facts[g]["facts"].items()) if v}
            subjects.append({"id": g, "type": e["type"], "label": e["label"], "sources": sorted(facts[g]["sources"]),
                             "records": len(members[g]), "facts": fx})
        out.append({"id": it["id"], "kind": it["kind"], "priority": it["priority"],
                    "evidence": it["evidence"], "subjects": subjects})
    return out


# ---- grouped review ---------------------------------------------------------------

def review_questions(store: Store, limit: int = 100000) -> list[dict[str, Any]]:
    """Open review items grouped into questions a reviewer can answer safely.

    Merges are transitive: answering "same" to A-B and to A-C also makes B the same as C, which nobody
    was asked. So items that share a subject (at its merge root) form one question, shown whole:
    `members` are the distinct subjects, `pairs` the items it covers. When every pair is about the
    same floating unit (a record with no container of its own matched against several candidates),
    the question holds just that unit and its candidates, and `floating` names it, so a page can
    ask "which one is it?" instead.
    """
    items = export_reviews(store, limit)
    groups = Groups(store)
    # A floating unit's candidates are a question of their own ("which one is it?"): picking one
    # merges the floater into it and leaves the candidates as they are, so it cannot chain.
    by_floater: dict[int, list[dict[str, Any]]] = defaultdict(list)
    others = []
    for it in items:
        f = it["evidence"].get("floating")
        ids = [s["id"] for s in it["subjects"]]
        if f is not None and len(ids) == 2 and groups.find(f) in ids:
            by_floater[groups.find(f)].append(it)
        else:
            others.append(it)
    out = [_question(its, floating=f) for f, its in by_floater.items()]
    items = others
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        while parent.get(x, x) != x:
            x = parent[x]
        return x

    for it in items:
        a, *bs = [s["id"] for s in it["subjects"]]
        for b in bs:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra
    comps: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for it in items:
        comps[find(it["subjects"][0]["id"])].append(it)
    out += [_question(its) for its in comps.values()]
    out.sort(key=lambda q: (-q["priority"], q["id"]))
    return out


def _question(its: list[dict[str, Any]], floating: int | None = None) -> dict[str, Any]:
    members: dict[int, dict[str, Any]] = {}
    for it in its:
        for s in it["subjects"]:
            members.setdefault(s["id"], s)
    return {
        "id": min(it["id"] for it in its),
        "kind": Counter(it["kind"] for it in its).most_common(1)[0][0],
        "priority": max(it["priority"] for it in its),
        "floating": floating,
        "members": sorted(members.values(), key=lambda s: s["id"]),
        "pairs": [{"item": it["id"], "kind": it["kind"], "subjects": [s["id"] for s in it["subjects"]],
                   "evidence": it["evidence"]} for it in sorted(its, key=lambda x: x["id"])],
    }


def apply_groups(store: Store, item_ids: list[int], groups: list[list[int]] | None,
                 note: str | None = None) -> dict[str, int]:
    """Record a reviewer's answer to one grouped question.

    `item_ids` are the question's review items; `groups` partitions their subjects (any record of a
    subject's merge group may stand for it) into sets of one entity each, or None to skip. Each item
    whose subjects share a group is merged, each other item is marked distinct, and members of a group
    no item connects are merged too. Refuses, writing nothing, when an answer would join two groups
    through merges already in the store or put entries already marked distinct into one group.
    """
    rows = store.conn.execute(
        "SELECT id, subject_ids, status FROM review_item WHERE id = ANY(%s) ORDER BY id", (item_ids,)).fetchall()
    missing = set(item_ids) - {r["id"] for r in rows}
    if missing:
        raise ValueError(f"no review items {sorted(missing)}")
    rows = [r for r in rows if r["status"] == "open"]
    stats: Counter[str] = Counter()
    if groups is None:
        for r in rows:
            decide_review(store, r["id"], "dismiss", note)
            stats["dismiss"] += 1
        return dict(stats)
    g = Groups(store)
    group_of: dict[int, int] = {}
    for n, members in enumerate(groups):
        for m in members:
            root = g.find(m)
            if group_of.get(root, n) != n:
                raise ValueError(f"entity {m} is already merged with an entity in another group")
            group_of[root] = n
    roots = {g.find(s) for r in rows for s in r["subject_ids"]}
    if not roots <= group_of.keys():
        raise ValueError(f"every subject needs a group; missing {sorted(roots - group_of.keys())}")
    for a, b in _distinct_pairs(store):
        ra, rb = g.find(a), g.find(b)
        if ra in group_of and rb in group_of and group_of[ra] == group_of[rb]:
            raise ValueError(f"entities {a} and {b} are marked distinct but share a group")
    size = Counter(g.find(x) for x in list(g.parent))
    for r in rows:
        subj = list(r["subject_ids"])
        if len({group_of[g.find(s)] for s in subj}) == 1:
            keep = max(subj, key=lambda s: (size[g.find(s)], -s))
            decide_review(store, r["id"], "merge", note, keep_id=keep)
            for s in subj:
                g.union(keep, s)
            stats["merge"] += 1
        else:
            decide_review(store, r["id"], "distinct", note)
            stats["distinct"] += 1
    for members in groups:
        keep = members[0]
        for m in members[1:]:
            if g.find(m) != g.find(keep):
                store.merge_entities(keep, m, f"grouped review: {note or 'same group'}", source_id="user")
                g.union(keep, m)
                stats["group_merge"] += 1
    return dict(stats)
