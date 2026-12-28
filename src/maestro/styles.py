"""A canon's style taxonomy (for Hindi film canons, the raga) in the explorer snapshot.

A pack names its taxonomy (`taxonomies.style`, e.g. raga) and the table of names that goes with it
(`lexicon.styles`, a TSV such as maestros/hindi-films/lexicon/ragas.tsv: name, other names, thaat, time,
season, light, mood). Sources word a raga their own way ("Yaman / Kalyani (raga)", "Desh or Des",
"Sohni / Hamsanandi & Bahar"): `names()` reads the table's names out of such a label.

`add_style(snap, pack_dir)` gives each snapshot unit `styles`, one entry per raga:
    {"n": name, "src": [sources that say so], "as": [labels as the sources wrote them], "st": status}
(from the unit's `raga` labels and `raga_src`, label -> sources, which the snapshot keeps), where status is `confirmed` (the user said so: a `user` claim), `sourced` (a site says so) or
`inferred` (a model, or the original song of a reused one; never counted as a new song). A unit whose
sources name ragas that share nothing is `style_disputed`. The snapshot gets `style`: the taxonomy,
the table's entries for the names in use, and how many units have one. It reads only the snapshot,
so `maestro-explore --relink` can add it to a saved snapshot without the database.

`maestro-raga disputed --snapshot canon/<slug>.json` lists the units whose sources disagree;
`maestro-raga confirm --pack maestros/<slug> UNIT RAGA` records the user's answer as a `user` raga
claim (the user's earlier answer on that unit is superseded, never deleted).
"""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from maestro.resolve import fold

TIMES = {  # traditional prahars (Bhatkhande's time theory), in the order of a day
    "d1": "Early morning, 6-9 am", "d2": "Late morning, 9-12", "d3": "Afternoon, 12-3 pm",
    "d4": "Late afternoon to sunset, 3-6 pm", "n1": "Evening, 6-9 pm", "n2": "Night, 9-12",
    "n3": "Midnight, 12-3 am", "n4": "Before dawn, 3-6 am",
}
STATUS_ORDER = {"confirmed": 0, "sourced": 1, "inferred": 2}
INFERRED_SOURCES = {"audio", "reuse"}
PERSON_NAMES = {"Hemant"}  # ragas named like singers: in prose only as "raga Hemant"


def _plain(s: str) -> str:
    """Accents dropped, length kept where it can be ("Rāg" -> "Rag")."""
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _key(s: str) -> str:
    return fold(s).replace(" ", "")


def load_table(path: Path | list[Path] | None) -> dict[str, dict[str, Any]]:
    """Name -> {thaat, time, season, light, mood, aliases}; '#' lines are comments. Given several
    tables, a name or alias the earlier ones hold is not taken again from a later one."""
    if isinstance(path, list):
        table: dict[str, dict[str, Any]] = {}
        taken: set[str] = set()
        for p in path:
            for name, e in load_table(p).items():
                if _key(name) in taken:
                    continue
                e["aliases"] = [a for a in e["aliases"] if _key(a) not in taken]
                table[name] = e
            taken |= {_key(n) for name, e in table.items() for n in (name, *e["aliases"])}
        return table
    table = {}
    if not path or not path.exists():
        return table
    with path.open(encoding="utf-8") as f:
        for row in csv.reader((ln for ln in f if ln.strip() and not ln.startswith("#")), delimiter="\t"):
            row += [""] * (7 - len(row))
            name, aliases, thaat, time, season, light, mood = (x.strip() for x in row[:7])
            table[name] = {"aliases": [a.strip() for a in aliases.split("|") if a.strip()], "thaat": thaat or None,
                           "time": time or None, "season": season or None, "light": light.lower() == "yes",
                           "mood": mood or None}
    return table


class Names:
    """Reads a table's names out of a source's label."""

    def __init__(self, table: dict[str, dict[str, Any]]):
        self.table = table
        self.index: dict[str, str] = {}
        for name, e in table.items():
            for n in (name, *e["aliases"]):
                self.index.setdefault(_key(n), name)

    def _one(self, part: str) -> str | None:
        part = re.sub(r"\[[^\]]*\]", "", part)
        part = re.sub(r"\((?:raga|raag|hindustani|carnatic|hindustani raga|eastern folk version)\)", "", part, flags=re.IGNORECASE)
        part = re.sub(r"^\s*(?:raa?g[a]?)\s+", "", part, flags=re.IGNORECASE).strip(" \"'“”.,")
        if not part:
            return None
        if _key(part) in self.index:
            return self.index[_key(part)]
        bare = re.sub(r"\([^)]*\)", " ", part).strip()
        if _key(bare) in self.index:
            return self.index[_key(bare)]
        for paren in re.findall(r"\(([^)]*)\)", part):   # "(Alaiya) Bilawal", "Gour Sarang (Goud Sarang)"
            if _key(paren) in self.index:
                return self.index[_key(paren)]
        words = fold(bare).split()                        # "Bhageshri (Carnatic) Bageshri (Hindustani)"
        for w in words:
            if _key(w) in self.index and len(w) >= 4:
                return self.index[_key(w)]
        return None

    def mentions(self, text: str) -> list[tuple[int, str, str]]:
        """The table's ragas named in running prose, in order: (position, name, as written). A name counts
        only capitalised ("Bahar", not the "bahar" of a song title), not when a capitalised word follows
        (a person: "Hemant Kumar") or when it is only "X, too"; the longest name wins ("Maru Bihag", not
        "Bihag")."""
        if not hasattr(self, "_prose"):
            spellings = sorted({_plain(n) for name, e in self.table.items() for n in (name, *e["aliases"])},
                               key=len, reverse=True)
            alts = [re.escape(s[0].upper()) + "(?i:" + re.sub(r"\\ ", r"[\\s-]+", re.escape(s[1:])) + ")"
                    for s in spellings if len(s) >= 3]
            self._prose = re.compile(r"(?<![\w-])(?:" + "|".join(alts) + r")(?!\w)")
        out = []
        plain = _plain(text)
        for m in self._prose.finditer(plain):
            after = plain[m.end():m.end() + 20]
            # A person ("Hemant Kumar", "Durga Khote", "Pahadi Sanyal"), or a raga named only as also heard.
            if re.match(r"\s+(?!(?:Raa?ga?s?|Raag|Thaat|Anga?)\b)[A-Z][a-z]", after) or re.match(r",?\s+too\b", after):
                continue
            if m.group(0) in PERSON_NAMES and not re.search(r"\bRaa?ga?\s+$|\bRaag\s+$", plain[max(0, m.start() - 6):m.start()], re.IGNORECASE):
                continue
            hit = self.names(m.group(0))
            if hit and hit[0] in self.table:
                out.append((m.start(), hit[0], m.group(0)))
        return out

    def names(self, label: str) -> list[str]:
        """The table's names in a label, in order. Several ragas ("A & B", "A + B") give several names;
        alternatives ("Yaman / Kalyani", "Desh or Des") give the first that the table knows. A label the
        table does not know is kept as written (cleaned), so nothing a source said is lost."""
        out: list[str] = []
        for part in re.split(r"\s*(?:&|\+|,|\band\b)\s*", label):
            if not part.strip():
                continue
            alts = [a for a in re.split(r"\s*(?:/|\bor\b)\s*", part) if a.strip()]
            hit = next((n for n in map(self._one, alts) if n), None)
            if hit is None:
                hit = re.sub(r"\s*\[[^\]]*\]|\s*\((?:raga|raag)\)", "", alts[0] if alts else part).strip(" \"'“”")
            if hit and hit not in out:
                out.append(hit)
        return out


def table_path(pack_data: dict[str, Any], pack_dir: Path | None) -> Path | list[Path] | None:
    """The pack's style table, or its tables when `lexicon.styles` lists several (a Carnatic table
    before the Hindustani one: earlier files win a name both hold)."""
    rel = (pack_data.get("lexicon") or {}).get("styles")
    if not rel or not pack_dir:
        return None
    if isinstance(rel, list):
        paths = [pack_dir / r for r in rel]
        return paths[0] if len(paths) == 1 else (paths or None)
    return pack_dir / rel


def unit_styles(labels: dict[str, list[str]], names: Names) -> tuple[list[dict[str, Any]], bool]:
    """labels: a label as a source wrote it -> the sources that wrote it. Returns the unit's `styles`
    and whether its sources disagree outright."""
    by: dict[str, dict[str, Any]] = {}
    per_source: dict[str, set[str]] = {}
    for label, sources in labels.items():
        for n in names.names(label):
            e = by.setdefault(n, {"n": n, "src": [], "as": []})
            for s in sources:
                if s not in e["src"]:
                    e["src"].append(s)
                per_source.setdefault(s, set()).add(n)
            if label not in e["as"] and _key(label) != _key(n):
                e["as"].append(label)
    for e in by.values():
        e["st"] = ("confirmed" if "user" in e["src"] else
                   "sourced" if any(s not in INFERRED_SOURCES for s in e["src"]) else "inferred")
        if not e["as"]:
            del e["as"]
    out = sorted(by.values(), key=lambda e: (STATUS_ORDER[e["st"]], -len(e["src"]), e["n"]))
    if any(e["st"] == "confirmed" for e in out):       # the user's word settles it: the rest stays as evidence
        return out, False
    sets = [v for s, v in per_source.items() if s not in INFERRED_SOURCES]
    disputed = len(sets) > 1 and not set.intersection(*sets)
    return out, disputed


def add_style(snap: dict[str, Any], pack_data: dict[str, Any], pack_dir: Path | None) -> dict[str, Any]:
    """Add `styles` to each unit and `style` to the snapshot (see the module doc)."""
    taxonomy = (pack_data.get("taxonomies") or {}).get("style")
    table = load_table(table_path(pack_data, pack_dir))
    if not taxonomy or not table:
        snap.pop("style", None)
        return snap
    names = Names(table)
    used: set[str] = set()
    counts = {"units": 0, "disputed": 0, "by_status": {}}
    for u in snap.get("units", []):
        labels: dict[str, list[str]] = {}
        src_map = u.get("raga_src") or {}  # kept, so a later --relink still knows the sources
        for label in u.get("raga", []):
            labels[label] = src_map.get(label) or ["unrecorded"]
        u.pop("styles", None)
        u.pop("style_disputed", None)
        if not labels:
            continue
        styles, disputed = unit_styles(labels, names)
        if not styles:
            continue
        u["styles"] = styles
        if disputed:
            u["style_disputed"] = True
            counts["disputed"] += 1
        counts["units"] += 1
        best = styles[0]["st"]
        counts["by_status"][best] = counts["by_status"].get(best, 0) + 1
        used.update(e["n"] for e in styles)
    snap["style"] = {
        "taxonomy": taxonomy, "times": TIMES,
        "table": {n: {k: v for k, v in table[n].items() if v not in (None, False, [])}
                  for n in sorted(used) if n in table},
        "unknown": sorted(n for n in used if n not in table),
        **counts,
    }
    return snap


def disputed(snap: dict[str, Any]) -> list[dict[str, Any]]:
    """The snapshot's units whose sources name ragas that share nothing."""
    return [u for u in snap.get("units", []) if u.get("style_disputed")]


def confirm(store, unit: int, raga: str) -> int:
    """Record the user's raga for a unit: a `user` claim, which settles a dispute (see unit_styles)."""
    store.conn.execute("""UPDATE claim SET status = 'superseded' WHERE entity_id = %s AND field = 'raga'
                          AND source_id = 'user' AND status = 'active' AND value <> %s::jsonb""",
                       (unit, json.dumps(raga)))
    return store.upsert_claim(unit, "raga", value=raga, source_id="user", kind="decided", extractor="maestro-raga")


def main(argv: list[str] | None = None) -> int:
    import argparse
    import sys

    p = argparse.ArgumentParser(prog="maestro-raga", description="Ragas: list disputes, record the user's answers.")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("disputed", help="units whose sources disagree on the raga")
    d.add_argument("--snapshot", required=True, type=Path)
    c = sub.add_parser("confirm", help="record the user's raga for a unit")
    c.add_argument("--pack", required=True)
    c.add_argument("--dsn", help="default $MAESTRO_DSN_<SLUG>, then $MAESTRO_DSN (.env is read)")
    c.add_argument("unit", type=int)
    c.add_argument("raga")
    args = p.parse_args(argv)
    if args.cmd == "disputed":
        snap = json.loads(args.snapshot.read_text(encoding="utf-8"))
        for u in disputed(snap):
            said = "; ".join(f"{e['n']} ({', '.join(e['src'])})" for e in u.get("styles", []))
            print(f"{u['id']}\t{u.get('title')}\t{u.get('container') or ''}\t{u.get('year') or ''}\t{said}")
        return 0

    from maestro import config
    from maestro.pack import load_pack
    from maestro.store import Store

    pack = load_pack(args.pack)
    dsn = config.dsn_for(pack.slug, args.dsn)
    if not dsn:
        p.error(f"--dsn (or {config.dsn_env_name(pack.slug)} or MAESTRO_DSN) is required")
    table = load_table(table_path(pack.data, pack.path.parent))
    if table and not set(Names(table).names(args.raga)) <= set(table):
        print(f"note: the raga table does not know “{args.raga}”; it is kept as written", file=sys.stderr)
    store = Store.connect(dsn, pack)
    try:
        if not store.conn.execute("SELECT 1 FROM entity WHERE id = %s", (args.unit,)).fetchone():
            p.error(f"no unit {args.unit}")
        confirm(store, args.unit, args.raga)
    finally:
        store.close()
    print(f"{pack.slug}: unit {args.unit} confirmed as {args.raga}")
    return 0
