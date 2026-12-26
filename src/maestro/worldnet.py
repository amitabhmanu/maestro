"""The world network of music (`maestro-world`): musicians everywhere as one graph, and who sits at its centre.

Nodes are people and groups. Links come from two places:

- Wikidata, for the whole world (`fetch` keeps its answers under `<data dir>/atlas/world`, `build` reads them):
  a song or record that credits both (composer, lyricist, performer, producer), membership of a group, teacher and
  pupil, family, and "influenced by";
- our own canons (`web/canon/*.json`) and the Hindi film register, read by `maestro.network`'s rules, whose songs
  hold thousands of credits Wikidata lacks.

Links are of two sorts, and the measures keep them apart:

- **contact** links, which carry the degrees and the centrality: `w` one song or record credits both, `b` member of
  the group, `t` teacher and pupil, `f` family;
- **other** links, never counted in a degree: `p` performs the work of someone who died before they were
  `MIN_AGE` (Lata singing Meerabai), `i` influenced by.

Guardrails: orchestras, choirs and groups with more than `MAX_MEMBERS` members are left out (two players a century
apart in one orchestra never met); a credit to "various artists" or a fictional character is no person; a canon's
name joins a Wikidata musician only when exactly one musician of that name fits the song's year (and, for the Hindi
register, South Asia), or when one of them is far better known than the rest; otherwise it stays a name of its own,
and an unmatched one-word name is left out. Everything here describes what is documented: a well documented country has more
links, so a rank compares records, not worth.

Needs `pip install -e ".[world]"` (igraph and numpy, for communities, betweenness and the layout).
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Iterable

from maestro import network as N
from maestro.resolve import fold

LEXICON = Path("maestros/atlas/lexicon")
MIN_AGE = 12  # a contact needs both alive, the younger at least this old
MAX_MEMBERS = 60
MAX_PERFORMERS = 3  # a work with more performers is a standard or a compilation: singing it is no meeting
MAX_ON_SONG = 8  # a canon's song crediting more people (a mashup, a charity record) links them to the maestro only
RECORDING = 1900  # someone who died before this never recorded: an undated name on their work is a performer or a poet
LATE = 10  # a song this many years after someone's death is no meeting with them
WELL_KNOWN = 8  # among namesakes, one with this many times the articles of the next is meant
WEST = {"europe", "north-america", "latin-america", "oceania"}  # regions whose musicians often share a record
CONTACT = "wbtf"
USER_AGENT = "music-network/0.1"
KINDS = {"w": "share a song or record", "b": "member of the group", "t": "teacher and pupil", "f": "family",
         "p": "performs the work of", "i": "influenced by"}
NOT_PEOPLE = {"Q3108914", "Q4233718", "Q235858"}  # various artists, anonymous, traditional
PROPS = ("P31", "P106", "P27", "P495", "P136", "P569", "P570", "P571")
_MUSICIAN = "wdt:P106/wdt:P279* wd:Q639669"
_GROUP = "wdt:P31/wdt:P279* wd:Q215380"
LINKS = {  # file -> (kind, query); ?a is the pupil, member, child, follower; ?w a work that credits both
    "infl": ("i", f"SELECT DISTINCT ?a ?b {{?a wdt:P737 ?b. {{?a {_MUSICIAN}}} UNION {{?a {_GROUP}}}}}"),
    "infl2": ("i", f"SELECT DISTINCT ?a ?b {{?a wdt:P737 ?b. ?b {_MUSICIAN}}}"),
    "teach1": ("t", f"SELECT DISTINCT ?a ?b {{?a wdt:P1066 ?b. ?a {_MUSICIAN}}}"),
    "teach2": ("t", f"SELECT DISTINCT ?a ?b {{?b wdt:P802 ?a. ?b {_MUSICIAN}}}"),
    "memb1": ("b", f"SELECT DISTINCT ?a ?b {{?a wdt:P463 ?b. ?b {_GROUP}}}"),
    "memb2": ("b", f"SELECT DISTINCT ?a ?b {{?b wdt:P527 ?a. ?b {_GROUP}. ?a wdt:P31 wd:Q5}}"),
    "fam_sib": ("f", f"SELECT DISTINCT ?a ?b {{?a wdt:P3373 ?b. ?a {_MUSICIAN}. ?b {_MUSICIAN}}}"),
    "fam_sp": ("f", f"SELECT DISTINCT ?a ?b {{?a wdt:P26 ?b. ?a {_MUSICIAN}. ?b {_MUSICIAN}}}"),
    "fam_ch": ("f", f"SELECT DISTINCT ?a ?b {{?b wdt:P40 ?a. ?a {_MUSICIAN}. ?b {_MUSICIAN}}}"),
    "w_cp": ("w", "SELECT DISTINCT ?w ?a ?b {?w wdt:P86 ?a; wdt:P175 ?b}"),
    "w_lp": ("w", "SELECT DISTINCT ?w ?a ?b {?w wdt:P676 ?a; wdt:P175 ?b}"),
    "w_cl": ("w", "SELECT DISTINCT ?w ?a ?b {?w wdt:P86 ?a; wdt:P676 ?b}"),
    "w_rp": ("w", "SELECT DISTINCT ?w ?a ?b {?w wdt:P162 ?a; wdt:P175 ?b. ?w wdt:P31/wdt:P279* wd:Q2188189}"),
    "w_pp": ("w", "SELECT DISTINCT ?w ?a ?b {?w wdt:P175 ?a,?b. ?w wdt:P31/wdt:P279* wd:Q2188189. "
                  "FILTER(STR(?a)<STR(?b))}"),
}
# stage productions credit composers long dead and casts who took turns: they join nobody
STAGED = "SELECT DISTINCT ?w {?w wdt:P31/wdt:P279* wd:Q43099500; wdt:P175|wdt:P86 []}"
CLASSES = {  # file -> root classes whose subclasses count
    "occ": "Q639669 Q36834 Q753110 Q822146 Q177220 Q486748 Q158852 Q183945 Q1415090 Q386854",
    "grp": "Q215380 Q2088357 Q54982412 Q84310035 Q10648343",  # groups, writing and production teams, duos
    "big": "Q42998 Q131186",  # orchestras, choirs
}
LATIN = "de fr es it nl sv pl pt id tr da nb fi cs hu ro ca".split()
SOUTH_ASIA = "Q668 Q129286 Q843 Q902 Q854 Q837 Q889 Q1775277"  # musicians to match the Hindi register's names


# ---------------------------------------------------------------- fetch
def _ask(query: str, user_agent: str, cols: str = "", tries: int = 4) -> list[list[str]]:
    """A Wikidata query's rows as plain values (entity ids bare, literals without quotes or language); `cols` names
    the columns where the SELECT line computes some."""
    from maestro.images import sparql

    def val(b: dict[str, Any] | None) -> str:
        v = (b or {}).get("value", "")
        return v.rsplit("/", 1)[-1] if v.startswith("http://www.wikidata.org/") else re.sub(r"[\t\r\n]+", " ", v)

    names = cols.split() or re.findall(r"\?(\w+)", query.split("{", 1)[0])
    return [[val(b.get(n)) for n in names] for b in sparql(query, user_agent, tries)]


def _write(p: Path, rows: Iterable[Iterable[str]]) -> None:
    tmp = p.with_suffix(p.suffix + ".part")
    tmp.write_text("".join("\t".join(r) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(p)


def _is_q(x: str) -> bool:
    return x[:1] == "Q" and x[1:].isdigit()


def fetch(raw: Path, user_agent: str, extra: Iterable[str] = (), batch: int = 600, workers: int = 3) -> None:
    """Ask Wikidata for the links, the classes and every node's facts and labels. Files already there are kept, so an
    interrupted run goes on; delete the folder to refresh."""
    (raw / "links").mkdir(parents=True, exist_ok=True)
    (raw / "nodes").mkdir(exist_ok=True)
    for name, roots in CLASSES.items():
        p = raw / f"{name}.tsv"
        if not p.exists():
            v = " ".join("wd:" + q for q in roots.split())
            _write(p, _ask(f"SELECT DISTINCT ?o {{VALUES ?r {{{v}}} ?o wdt:P279* ?r}}", user_agent))
    for name, (_, query) in LINKS.items():
        p = raw / "links" / f"{name}.tsv"
        if not p.exists():
            _write(p, _ask(query, user_agent))
            time.sleep(1)
    p = raw / "staged.tsv"
    if not p.exists():
        _write(p, _ask(STAGED, user_agent))
    p = raw / "work_years.tsv"
    if not p.exists():
        years = {r[0]: r[1] for x in ("P86", "P676", "P162") for r in _ask(
            f"SELECT ?w (MIN(YEAR(?d)) AS ?y) {{?w wdt:{x} []; wdt:P577 ?d}} GROUP BY ?w", user_agent, "w y") if r[1]}
        _write(p, sorted(years.items()))
    p = raw / "south_asia.tsv"
    if not p.exists():
        rows = []
        for c in SOUTH_ASIA.split():
            rows += _ask(f"SELECT DISTINCT ?a {{?a wdt:P27 wd:{c}; wdt:P106 ?o. VALUES ?r {{wd:Q639669 wd:Q822146 "
                         f"wd:Q753110}} ?o wdt:P279* ?r}}", user_agent)
        _write(p, rows)
    ids = {x for f in (raw / "links").glob("*.tsv") for r in _rows(f) for x in r[-2:]}
    ids |= {r[0] for r in _rows(p)} | set(extra)
    have = {r[0] for f in (raw / "nodes").glob("*.labels.tsv") for r in _rows(f)}
    todo = sorted(x for x in ids - have if _is_q(x))
    start = len(list((raw / "nodes").glob("*.labels.tsv")))
    props = " ".join("wdt:" + x for x in PROPS)

    def one(k: int) -> None:
        v = " ".join("wd:" + x for x in todo[k * batch:(k + 1) * batch])
        _write(raw / "nodes" / f"{start + k}.facts.tsv",
               _ask(f"SELECT ?i ?p ?v {{VALUES ?i {{{v}}} VALUES ?p {{{props}}} ?i ?p ?v}}", user_agent))
        _write(raw / "nodes" / f"{start + k}.labels.tsv", _ask(
            f"SELECT ?i ?s ?l ?m {{VALUES ?i {{{v}}} ?i wikibase:sitelinks ?s. OPTIONAL{{?i rdfs:label ?l "
            f"FILTER(LANG(?l)='en')}} OPTIONAL{{?i rdfs:label ?m FILTER(LANG(?m)='mul')}}}}", user_agent))

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, range((len(todo) + batch - 1) // batch)))
    # names with no English label: a Latin-script one if there is one
    p = raw / "other_labels.tsv"
    best = {r[0]: (("", ""), r[1]) for r in _rows(p)} if p.exists() else {}
    bare = sorted({r[0] for f in (raw / "nodes").glob("*.labels.tsv") for r in _rows(f)
                   if not any(r[2:])} - set(best))
    for k in range(0, len(bare), 500):
        v = " ".join("wd:" + x for x in bare[k:k + 500])
        for q, label, lang in _ask(f"SELECT ?i ?l (LANG(?l) AS ?g) {{VALUES ?i {{{v}}} ?i rdfs:label ?l}}", user_agent, "i l g"):
            rank = (f"{LATIN.index(lang):02d}" if lang in LATIN else "99", lang)
            if q not in best or rank < best[q][0]:
                best[q] = (rank, label)
    _write(p, [[q, v[1]] for q, v in best.items()])


def fetch_labels(ids: Iterable[str], path: Path, user_agent: str, batch: int = 500, workers: int = 3) -> dict[str, tuple[str, int]]:
    """Label and first year of the works and genres shown; answers are kept in `path` and only new ids asked."""
    have = {r[0]: r for r in _rows(path)} if path.exists() else {}
    todo = sorted(x for x in set(ids) - set(have) if _is_q(x))

    def one(k: int) -> list[list[str]]:
        v = " ".join("wd:" + x for x in todo[k:k + batch])
        got = {r[0]: r for r in _ask(
            f"SELECT ?i (SAMPLE(?x) AS ?l) (MIN(YEAR(?d)) AS ?y) {{VALUES ?i {{{v}}} OPTIONAL{{?i rdfs:label ?e "
            f"FILTER(LANG(?e)='en')}} OPTIONAL{{?i rdfs:label ?m FILTER(LANG(?m)='mul')}} OPTIONAL{{?i rdfs:label ?o}} "
            f"BIND(COALESCE(?e,?m,?o) AS ?x) OPTIONAL{{?i wdt:P577|wdt:P571 ?d}}}} GROUP BY ?i", user_agent, "i l y")}
        return [got.get(x) or [x, "", ""] for x in todo[k:k + batch]]

    with ThreadPoolExecutor(workers) as ex:
        for rows in ex.map(one, range(0, len(todo), batch)):
            have.update({r[0]: r for r in rows})
    _write(path, have.values())
    return {q: (r[1], int(r[2]) if len(r) > 2 and r[2].lstrip("-").isdigit() else 0) for q, r in have.items()}


def _rows(p: Path) -> list[list[str]]:
    return [l.split("\t") for l in Path(p).read_text(encoding="utf-8").splitlines() if l and not l.startswith("#")]


# ---------------------------------------------------------------- nodes
class Node:
    __slots__ = ("id", "name", "born", "died", "group", "region", "country", "genres", "known", "musical", "big",
                 "human", "slug", "songs", "years")

    def __init__(self, id: str, name: str = "", **kw: Any):
        self.id, self.name = id, name
        self.born = self.died = None
        self.region = self.country = self.slug = ""
        self.genres: list[str] = []
        self.known = self.songs = 0
        self.group = self.musical = self.big = self.human = False
        self.years: list[int] = []
        for k, v in kw.items():
            setattr(self, k, v)


def _year(v: str) -> int | None:
    m = re.match(r"(-?\d{1,4})-", v)
    return int(m[1]) if m else None


def load_nodes(raw: Path, lexicon: Path = LEXICON) -> dict[str, Node]:
    cls = {k: {r[0] for r in _rows(raw / f"{k}.tsv")} for k in CLASSES}
    region = {r[0]: (r[2], r[1]) for r in _rows(lexicon / "world_countries.tsv") if len(r) >= 3}
    nodes: dict[str, Node] = {}
    for f in sorted((raw / "nodes").glob("*.labels.tsv")):
        for r in _rows(f):
            r += [""] * (4 - len(r))
            nodes[r[0]] = Node(r[0], r[2] or r[3], known=int(r[1] or 0))
    if (raw / "other_labels.tsv").exists():
        for r in _rows(raw / "other_labels.tsv"):
            if r[0] in nodes and len(r) > 1:
                nodes[r[0]].name = nodes[r[0]].name or r[1]
    places: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for f in sorted((raw / "nodes").glob("*.facts.tsv")):
        for r in _rows(f):
            n = nodes.get(r[0])
            if n is None or len(r) < 3:
                continue
            p, v = r[1], r[2]
            if p == "P31":
                n.human |= v == "Q5"
                n.group |= v in cls["grp"]
                n.big |= v in cls["big"]
            elif p == "P106":
                n.musical |= v in cls["occ"]
            elif p in ("P569", "P571") and (y := _year(v)) is not None:
                n.born = y if n.born is None else min(n.born, y)
            elif p == "P570" and (y := _year(v)) is not None:
                n.died = y if n.died is None else max(n.died, y)
            elif p in ("P27", "P495") and v in region:
                places[r[0]][p].append(v)
            elif p == "P136" and v not in n.genres:
                n.genres.append(v)
    for q, by in places.items():
        cs = by["P27"] or by["P495"]
        # several citizenships: the region most of them name, then its first country as listed (commonest musicians first)
        order = {c: i for i, c in enumerate(region)}
        best = Counter(region[c][0] for c in cs).most_common()
        top = {r for r, k in best if k == best[0][1]}
        c = min((c for c in cs if region[c][0] in top), key=lambda c: order[c])
        nodes[q].region, nodes[q].country = region[c]
    for n in nodes.values():
        n.musical |= n.group
    return nodes


def met(a: Node, b: Node, year: int | None = None) -> bool:
    """Could the two have worked together? False when one died before the other was MIN_AGE (a group: before it began),
    or LATE years before the song of `year` they share."""
    for x, y in ((a, b), (b, a)):
        if x.died is not None and y.born is not None and x.died < y.born + (0 if y.group else MIN_AGE):
            return False
        if year and x.died is not None and x.died < year - LATE:
            return False
    return True


def dated(a: Node, b: Node) -> bool:
    """False when one died before records were common and nothing dates the other: a performer with no dates at all is
    taken to be of our time."""
    return not any(x.died is not None and x.died < 1925 and y.born is None and y.died is None
                   for x, y in ((a, b), (b, a)))


# ---------------------------------------------------------------- links
class Links:
    """(a, b) with a < b -> {kind: [count, example]}; `i`, `t` and `p` keep a direction in `to` (a set of nodes: the
    influence, the teacher, the author). An example is a Wikidata work id or (title, film, year)."""

    def __init__(self) -> None:
        self.e: dict[tuple[str, str], dict[str, list[Any]]] = {}
        self.to: dict[tuple[str, str, str], set[str]] = defaultdict(set)

    def add(self, a: str, b: str, kind: str, example: Any = None, n: int = 1, to: str | None = None) -> None:
        if a == b:
            return
        k = (a, b) if a < b else (b, a)
        x = self.e.setdefault(k, {}).setdefault(kind, [0, example])
        x[0] += n
        if x[1] is None or (isinstance(x[1], str) and isinstance(example, str) and int(example[1:]) < int(x[1][1:])):
            x[1] = example  # the oldest item number: usually the best known work
        if to:
            self.to[(k[0], k[1], kind)].add(to)


def wikidata_links(raw: Path, nodes: dict[str, Node], links: Links) -> Counter:
    out: Counter = Counter()
    members: Counter = Counter()
    pairs = {f: {tuple(r) for r in _rows(raw / "links" / f"{f}.tsv") if len(r) >= 2} for f in LINKS}
    staged = {r[0] for r in _rows(raw / "staged.tsv")} if (raw / "staged.tsv").exists() else set()
    work_year = {r[0]: int(r[1]) for r in _rows(raw / "work_years.tsv")} if (raw / "work_years.tsv").exists() else {}
    member_pairs = pairs["memb1"] | pairs["memb2"]
    for _, g in member_pairs:
        members[g] += 1
    big = {g for g, k in members.items() if k > MAX_MEMBERS} | {q for q, n in nodes.items() if n.big}
    sung: dict[str, set[str]] = defaultdict(set)
    for f in ("w_cp", "w_lp", "w_rp"):
        for w, _, b in pairs[f]:
            sung[w].add(b)
    for w, a, b in pairs["w_pp"]:
        sung[w] |= {a, b}
    seen: set[tuple[str, str, str, str]] = set()
    for f, (kind, _) in LINKS.items():
        for r in pairs[f]:
            w, a, b = (r[0], r[1], r[2]) if len(r) == 3 else ("", r[0], r[1])
            na, nb = nodes.get(a), nodes.get(b)
            if a == b:
                continue
            if na is None or nb is None or {a, b} & NOT_PEOPLE or not (na.human or na.group) \
                    or not (nb.human or nb.group) or not na.name or not nb.name:
                out["no person"] += 1
                continue
            if a in big or b in big:
                out["orchestra, choir or very large group"] += 1
                continue
            if w in staged:
                out["stage production"] += 1
                continue
            if kind in "it" and not (na.musical and nb.musical):
                out["not both musicians"] += 1
                continue
            key = (kind, w, min(a, b), max(a, b)) if kind in "wbf" else (kind, w, a, b)
            if key in seen:  # one work crediting two people in two ways is one link
                continue
            seen.add(key)
            standard = kind == "w" and f != "w_cl" and len(sung[w]) > MAX_PERFORMERS
            if standard and f in ("w_pp", "w_rp"):
                out["fellow performers of a standard or compilation"] += 1
            elif standard:
                links.add(a, b, "p", w, to=a)
            elif kind == "w" and not (met(na, nb, work_year.get(w)) and (f == "w_cl" or dated(na, nb))):
                links.add(a, b, "p", w, to=min((a, b), key=lambda q: (nodes[q].died or 9999, nodes[q].born or 9999)))
            elif kind == "t" and not met(na, nb):
                out["teacher died too early"] += 1
            else:
                links.add(a, b, kind, w or None, to=b if kind in "itb" else None)
    return out


# ---------------------------------------------------------------- our canons and the film register
SPLIT = re.compile(r"\s*(?:&|\+|,|/|;|·|\*|\s-|\bfeat\.?|\bft\.?|\bfeaturing\b|\bwith\b|\bcon\b|\band\b|\by\b|\bet\b|\bund\b|\bvs\.?|\bpresents\b)\s+", re.I)
NOT_NAMES = N.SKIP | {"anonymous", "orchestra", "his orchestra", "band", "trad", "no artist", "friends", "duet", "data",
                      "bothered com", "public domain", "arranged", "adapted", "copyright control", "unknown artist",
                      "various artists", "original cast", "studio orchestra", "choir"}
# titles of recordings pasted together from others: their artists did not meet on them
PASTED = re.compile(r"mash.?up|mega.?mix|medley|\bre-?mix|\bmix\)|\bmix\]| / .+ / ", re.I)
ENSEMBLE = re.compile(r"\b(orchestra|orquesta|orchestre|choir|chorus|ensemble|his|quartet|quintet|trio|sextet|"
                      r"all stars|conjunto|philharmonic|symphony|cast|singers)\b")


# credits that name nobody ("Female voice", "Lyrics-Shabbir Ahmed"): never a node of their own
NOBODY = re.compile(r"\b(voices?|(?:fe)?male|stree|chorus|lyrics|productions?|traditional|instrumental|orch|conducted|composer|"
                    r"(?:guest|film|folk|various) artists|folk song|awaaz)\b")
# forms of address that lead a South Asian credit ("Pt. Hariprasad Chaurasia", "Ustad Alla Rakha")
HONORIFIC = re.compile(r"^(?:(?:pandit|pt|ustad|ust|vidwan|vidushi|padma\w+|sangee?tha kalanidhi|maestro|dr|prof|smt|sri|shri)\s+)+"
                       r"(?=\S+\s+\S)")


class Matcher:
    """Joins a credited name to one Wikidata musician, or gives the name a node of its own."""

    def __init__(self, nodes: dict[str, Node]):
        self.nodes = nodes
        self.by: dict[str, list[str]] = defaultdict(list)
        for q, n in nodes.items():
            if n.name and (n.musical or n.slug) and not n.big:
                self.by[self.key(n.name)].append(q)
        self.squeezed: dict[str, list[str]] = defaultdict(list)  # "Shiv Kumar Sharma" is Shivkumar Sharma
        for k, qs in self.by.items():
            if len(k.split()) > 1:
                self.squeezed[k.replace(" ", "")] += qs
        self.fixed: dict[str, str] = {}  # a canon maestro's own names
        self.meant: dict[tuple[str, str], str] = {}  # (region, name) -> the one meant there (picker names, spellings)
        self.own: dict[tuple[str, str], str] = {}  # (region, squeezed name) -> the node made for it
        self.namesakes: dict[str, list[tuple[set[str], int, int, str]]] = defaultdict(list)  # network_namesakes.tsv
        self.count: Counter = Counter()
        self.clash: Counter = Counter()

    @staticmethod
    def key(name: str) -> str:
        return HONORIFIC.sub("", re.sub(r"^the ", "", fold(name or "")))

    def mean(self, name: str, q: str) -> None:
        self.meant.setdefault((self.nodes[q].region, self.key(name).replace(" ", "")), q)

    def who(self, name: str, roles: Iterable[str], year: int | None) -> str:
        """The credited name, or the name a namesake is shown by when the role and year are theirs."""
        for theirs, a, b, shown in self.namesakes.get(self.key(name), ()):
            if set(roles) <= theirs and year and a <= year <= b:
                return shown
        return name

    def pick(self, name: str, years: list[int], region: str | None, home: str = "") -> str | None:
        k = self.key(name)
        if k in self.fixed and self._fits(self.nodes[self.fixed[k]], years, None):
            return self.fixed[k]
        q = self.meant.get((region or home, k.replace(" ", "")))
        if q and self._fits(self.nodes[q], years, None):
            return q
        c = [q for q in self.by.get(k) or self.squeezed.get(k.replace(" ", ""), ()) if self._fits(self.nodes[q], years, region)
             and (region or q[0] != "Q" or self.nodes[q].slug or self._likely(self.nodes[q], home, " " in k))]
        if len(c) > 1:
            c.sort(key=lambda q: -self.nodes[q].known)
            if self.nodes[c[0]].known < WELL_KNOWN * max(1, self.nodes[c[1]].known):
                self.clash[name] += 1
                return None
        return c[0] if c else None

    @staticmethod
    def _likely(n: Node, home: str, full: bool) -> bool:
        """A namesake from another part of the world must be well known to be the one meant, and so must a one-word name."""
        near = not n.region or n.region == home or {n.region, home} <= WEST
        return n.known >= ((0 if full else 5) if near else (15 if full else 40))

    @staticmethod
    def _fits(n: Node, years: list[int], region: str | None) -> bool:
        if region and n.region != region and (n.region or " " not in fold(n.name)):
            return False
        ys = sorted(years)
        mid = ys[len(ys) // 2] if ys else None  # the middle year: a stray reissue date does not decide
        return mid is None or n.born is None or mid >= n.born + (-3 if n.group else 8)

    def node(self, name: str, years: list[int], region: str, only_region: bool = False, words: int = 2) -> str | None:
        k = self.key(name)
        q = self.pick(name, years, region if only_region else None, region)
        if q:
            self.count["joined"] += 1
            return q
        if len(k.split()) < words:
            self.count["short name left out"] += 1
            return None
        if NOBODY.search(k):
            self.count["not a name"] += 1
            return None
        nid = self.own.setdefault((region, k.replace(" ", "")), f"n:{region}:{k}")
        if nid not in self.nodes:
            self.nodes[nid] = Node(nid, name, region=region, human=True, musical=True)
            self.count["own node"] += 1
        self.nodes[nid].years += years[:1] + years[-1:]
        return nid


def register_links(snapshot: Path, lexicon: Path, m: Matcher, links: Links, region: str = "south-asia") -> Counter:
    films, songs = N.load_register(snapshot)
    names = N.Names(*N.load_lexicons(lexicon))
    recs, _ = N.song_records(films, songs, names, N.load_lifespans(lexicon, names.alias))
    for rec in recs:
        named = {k: m.who(names.name(k), roles, rec["year"]) for k, roles in rec["people"].items()}
        rec["people"] = {k if named[k] == names.name(k) else named[k]: v for k, v in rec["people"].items()}
    g = N.Graph(recs, films, names)
    ids: dict[str, str | None] = {}
    taken: dict[str, str] = {}
    for k in sorted(g.people, key=lambda k: -g.people[k]["songs"]):
        p = g.people[k]
        # a name the network split into two people is two people here too: only the busier may be the known one
        x = m.node(names.name(k), sorted(p["years"]), region, only_region=True)
        if x and x in taken and " #" in k:  # split by a gap in the years; without it, a second spelling
            x = f"n:{region}:{k}"
            m.nodes.setdefault(x, Node(x, names.name(k), region=region, human=True, musical=True))
        if x:
            taken[x] = k
            m.nodes[x].songs = max(m.nodes[x].songs, p["songs"])
        ids[k] = x
    for (a, b), e in g.edges.items():
        x, y = ids[a], ids[b]
        if x and y and x != y:
            r = g.records[e["example"]]
            ex = (r["title"], g.films.get(r["film"], {}).get("title") or "", r["year"] or 0)
            _shared(m.nodes, links, x, y, ex, e["songs"])
    return Counter({"people": len(g.people), "songs": len(recs)})


def _shared(nodes: dict[str, Node], links: Links, a: str, b: str, ex: Any, n: int = 1) -> None:
    if met(nodes[a], nodes[b], ex[2] or None):
        links.add(a, b, "w", ex, n)
    else:
        links.add(a, b, "p", ex, n, to=min((a, b), key=lambda q: (nodes[q].died or 9999, nodes[q].born or 9999)))


def canon_links(web: Path, catalogue: dict[str, Any], nodes: dict[str, Node], m: Matcher, links: Links,
                regions: dict[str, str]) -> Counter:
    """Each tiered song of each canon links the people it credits. The maestro is on every one of their songs."""
    out: Counter = Counter()
    index = json.loads((web / "canon" / "index.json").read_text(encoding="utf-8"))["maestros"]
    snaps = []
    for ent in index:
        s = json.loads((web / ent["file"]).read_text(encoding="utf-8"))
        q = ent.get("wikidata") or f"c:{ent['slug']}"
        n = nodes.setdefault(q, Node(q, ent["name"], human=True))
        n.slug, n.musical, n.name, n.big = ent["slug"], True, ent["name"], False
        n.region = n.region or regions.get(q, "")
        n.songs = max(n.songs, len([u for u in s["units"] if u.get("tier")]))
        for v in [ent["name"], *(s["maestro"].get("variants") or [])]:
            k = m.key(v)
            if len(k.split()) > 1 or v == ent["name"]:
                m.fixed.setdefault(k, q)
        snaps.append((q, s))
    for q, s in snaps:
        me, people = nodes[q], s["people"]
        early = bool(me.died and me.died < RECORDING)
        own = {m.key(v) for v in [me.name, *(s["maestro"].get("variants") or [])]}
        squeezed = {k.replace(" ", "") for k in own if " " in k}
        songs: list[tuple[list[set[str]], tuple[str, str, int]]] = []
        years: dict[str, list[int]] = defaultdict(list)
        shown: dict[str, str] = {}
        titles = {k: c.get("title") or "" for k, c in (s.get("containers") or {}).items()}

        def keys(raw: Iterable[str], year: int | None) -> set[str]:
            out_: set[str] = set()
            for x in raw:
                x = re.sub(r"\s*\([^)]*\)", "", x).strip()
                k = m.key(x)
                if len(k) < 3 or k in own or k.replace(" ", "") in squeezed or k in NOT_NAMES or ENSEMBLE.search(k) or any(ch.isdigit() for ch in k):
                    continue
                shown.setdefault(k, x)
                out_.add(k)
                if year:
                    years[k].append(year)
            return out_

        for u in s["units"]:
            if not u.get("tier"):
                continue
            y = u.get("year")
            makers = [m.who(people.get(str(p), {}).get("name") or "", [role], y)
                      for role, ids in (u.get("credits") or {}).items() for p in ids]
            makers += [x for c in u.get("credits_unlinked") or []
                       for x in re.split(r"[–—/,&]|\band\b", c.get("name") or "")]
            # each artist credit is one recording: guests of two recordings of a song did not meet on it
            sets = [keys(makers, y)]
            if not PASTED.search(u["title"]):
                sets += [keys(SPLIT.split(c), y) for c in u.get("artist_credit") or []]
            if any(sets):
                songs.append((sets, (u["title"], titles.get(str(u.get("container")), ""), y or 0)))
        ids = {k: m.node(shown[k], sorted(years[k]), me.region) for k in shown}
        for sets, ex in songs:
            pairs = set()
            for ks in sets:
                on = sorted({ids[k] for k in ks if ids[k]} - {q})
                pairs |= {(q, a) for a in on}
                if len(on) <= MAX_ON_SONG:
                    pairs |= {(a, b) for i, a in enumerate(on) for b in on[i + 1:]}
            for a, b in sorted(pairs):
                if early and None in (nodes[a].born, nodes[b].born):
                    if q in (a, b):
                        links.add(a, b, "p", ex, to=q)
                else:
                    _shared(nodes, links, a, b, ex)
            out["songs"] += 1
    out["canons"] = len(snaps)
    return out


def meant_names(m: Matcher, catalogue: dict[str, Any], lexicon: Path, regions: dict[str, str]) -> None:
    """Whom a name means in its own region: the picker's maestros, and the spellings of `network_names.tsv`."""
    for x in catalogue["maestros"]:
        q = x.get("wikidata")
        if q and q not in m.nodes:  # not a musician on Wikidata (Annamacharya is a poet there)
            m.nodes[q] = Node(q, x["name"], born=x.get("born"), died=x.get("died"), human=not x.get("group"),
                              group=bool(x.get("group")))
        if q:
            m.nodes[q].region = m.nodes[q].region or regions.get(q, "")
            m.nodes[q].musical = True
            if not m.nodes[q].group:  # the picker's dates were checked: Wikidata has Chitra Singh born in 2000
                m.nodes[q].born, m.nodes[q].died = x.get("born") or m.nodes[q].born, x.get("died") or m.nodes[q].died
            m.mean(x["name"], q)
    p = lexicon / "network_namesakes.tsv"
    for r in _rows(p) if p.exists() else []:
        if len(r) > 4 and r[2].isdigit():
            m.namesakes[m.key(r[0])].append((set(r[1].split(",")), int(r[2]), int(r[3]), r[4]))
    p = lexicon / "network_names.tsv"
    for r in _rows(p) if p.exists() else []:
        if len(r) > 1 and r[1] in m.nodes:
            m.mean(r[0], r[1])


def lineage_links(path: Path, nodes: dict[str, Node], m: Matcher, links: Links, region: str = "south-asia") -> Counter:
    """The cited teacher and pupil table of the Indian classical canons (`lineages.tsv`). A row is itself the evidence that
    the two met, so no dates are tested; `parent` rows are family."""
    out: Counter = Counter()
    rows = [r for r in _rows(path) if len(r) > 4 and r[4].startswith("https://")] if path.exists() else []
    for teacher, pupil, relation, _, _ in (r[:5] for r in rows):
        a, b = (m.node(x, [], region) for x in (teacher, pupil))
        if not a or not b:
            out["name not placed"] += 1
        elif relation == "parent":
            links.add(a, b, "f")
            out["family"] += 1
        else:
            links.add(a, b, "t", to=a)
            out["teaching"] += 1
    return out


# ---------------------------------------------------------------- measure
def gather(raw: Path, web: Path, catalogue: Path, lexicon: Path = LEXICON, register: str = "hindi-films",
           ) -> tuple[dict[str, Node], Links, dict[str, Any]]:
    nodes = load_nodes(raw, lexicon)
    links = Links()
    report: dict[str, Any] = {"wikidata_musicians": sum(n.musical for n in nodes.values()),
                              "left_out": dict(wikidata_links(raw, nodes, links))}
    report["wikidata_links"] = len(links.e)
    cat = json.loads(Path(catalogue).read_text(encoding="utf-8"))
    country = {r[1]: r[3] for r in _rows(lexicon / "places.tsv") if len(r) > 3 and r[2] == "country"}
    regions = {x["wikidata"]: country.get(x.get("country"), "") for x in cat["maestros"] if x.get("wikidata")}
    regions.update({f"c:{s}": r for s, r in CANON_REGIONS.items()})
    m = Matcher(nodes)
    meant_names(m, cat, lexicon, regions)
    report["lineages"] = dict(lineage_links(lexicon / "lineages.tsv", nodes, m, links))
    report["shelves"] = shelves(cat)
    report["cited"] = dict(cited_links(lexicon / "maestro_links.tsv", nodes, links))
    m.count.clear()
    report["canons"] = dict(canon_links(web, cat, nodes, m, links, regions))
    report["canon_names"] = dict(m.count)
    m.count.clear()
    snap = web / "canon" / "films" / f"{register}.json"
    if snap.exists():
        report["register"] = dict(register_links(snap, Path("maestros") / register / "lexicon", m, links))
        report["register_names"] = dict(m.count)
    report["ambiguous_names"] = sorted(m.clash)
    report["maestros"] = [x["wikidata"] for x in cat["maestros"] if x.get("wikidata") in nodes]
    report["maestros"] += [q for q, n in nodes.items() if n.slug and q not in set(report["maestros"])]
    report["maestro_pairs"] = maestro_pairs(links, nodes, report["maestros"])
    for n in nodes.values():
        if n.born is None and n.years:
            n.years.sort()
    return nodes, links, report


# canons with no Wikidata id have no catalogue country either
CANON_REGIONS = {"p-unnikrishnan": "south-asia", "aditya-a": "south-asia", "the-yellow-diary": "south-asia",
                 "shailender-vyas": "south-asia", "los-churumbeles-de-espana": "europe"}


def cited_links(path: Path, nodes: dict[str, Node], links: Links) -> Counter:
    """Links between a maestro and someone else that Wikidata and our credits lack, each with the page that states it
    (`maestro_links.tsv`: person, id, relation, other, id, source, evidence). `pupil of`, `taught`, `worked with`,
    `member of` and `family` are contacts; `influenced by` never counts as a step."""
    kinds = {"pupil of": "t", "taught": "t", "worked with": "w", "member of": "b", "family": "f", "influenced by": "i"}
    out: Counter = Counter()
    for r in _rows(path) if path.exists() else []:
        if len(r) < 6 or not r[5].startswith("https://") or r[2] not in kinds:
            continue
        a, k, b = r[1], kinds[r[2]], r[4]
        for q, name in ((a, r[0]), (b, r[3])):
            n = nodes.setdefault(q, Node(q, name, human=True))
            n.name, n.musical = n.name or name, True
        links.add(a, b, k, to={"pupil of": b, "taught": a, "member of": b, "influenced by": b}.get(r[2]))
        out[r[2]] += 1
    return out


def maestro_pairs(links: Links, nodes: dict[str, Node], qs: list[str]) -> dict[str, Any]:
    """How our maestros reach each other, with a canon or not: straight, through one person they both met (a shared
    teacher, bandmate, collaborator, relative), or further. `between` ranks the people who stand between two maestros."""
    adj: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for (a, b), v in links.e.items():
        if set(v) & set(CONTACT):
            adj[a][b] = adj[b][a] = v
    ours = [q for q in dict.fromkeys(qs) if q in nodes]
    mine = set(ours)
    steps: Counter = Counter()
    reach: dict[str, dict[int, int]] = {}
    for q in ours:
        seen, ring, d = {q}, [q], 0
        mine_at: Counter = Counter()
        while ring and len(seen & mine) < len(mine):
            d += 1
            ring = [w for w in {w for v in ring for w in adj[v]} if w not in seen]
            seen.update(ring)
            mine_at[d] += sum(w in mine for w in ring)
        reach[q] = {k: n for k, n in mine_at.items() if n}
        steps.update(reach[q])

    def taught(teacher: str, pupil: str) -> bool:
        return teacher in links.to.get((min(teacher, pupil), max(teacher, pupil), "t"), ())

    between, teachers = [], []
    for x in list(adj):
        near = [q for q in adj[x] if q in mine]
        if len(near) > 1:
            between.append((len(near), x))
        pupils = [q for q in near if taught(x, q)]
        if len(pupils) > 1:
            teachers.append({"id": x, "name": nodes[x].name, "pupils": sorted(nodes[q].name for q in pupils)})
    between.sort(key=lambda t: (-t[0], nodes[t[1]].name))
    n = len(ours)
    return {"maestros": n, "pairs": n * (n - 1) // 2, "steps": {str(d): k // 2 for d, k in sorted(steps.items())},
            "reach": reach, "between": [{"id": x, "name": nodes[x].name, "n": k} for k, x in between if x not in mine][:40],
            "shared_teachers": sorted(teachers, key=lambda t: (-len(t["pupils"]), t["name"])),
            "alone": sorted(nodes[q].name for q in ours if not adj[q])}


def shelves(catalogue: dict[str, Any], genres: Iterable[str] = ("hindustani", "carnatic")) -> dict[str, list[str]]:
    """The picker's Indian classical maestros by tradition, canon or not: the page lists them on their own."""
    return {g: [x["wikidata"] for x in catalogue["maestros"] if x.get("atlas_genre") == g and x.get("wikidata")]
            for g in genres}


def giant(links: Links, kinds: str = CONTACT) -> tuple[list[str], list[tuple[str, str]], int, int]:
    """The largest connected web of these links: its node ids, its links, and the people and islands outside it."""
    import igraph as ig

    es = [k for k, v in links.e.items() if set(v) & set(kinds)]
    vs = sorted({x for e in es for x in e})
    ix = {v: i for i, v in enumerate(vs)}
    g = ig.Graph(n=len(vs), edges=[(ix[a], ix[b]) for a, b in es])
    cc = g.connected_components()
    parts = list(cc)
    big = set(max(parts, key=len))
    ids = [v for i, v in enumerate(vs) if i in big]
    keep = set(ids)
    return ids, [e for e in es if e[0] in keep], len(vs) - len(ids), len(parts) - 1


def measure(ids: list[str], es: list[tuple[str, str]], nodes: dict[str, Node], samples: int = 1500, seed: int = 7
            ) -> dict[str, Any]:
    """Links, mean steps to a random person and the share of shortest chains through each person (sampled), the
    communities, and the mean steps between regions."""
    import random

    import igraph as ig
    import numpy as np

    ix = {v: i for i, v in enumerate(ids)}
    g = ig.Graph(n=len(ids), edges=[(ix[a], ix[b]) for a, b in es])
    rnd = random.Random(seed)
    src = rnd.sample(range(len(ids)), min(samples, len(ids)))
    total = np.zeros(len(ids))
    count = np.zeros(0, dtype=np.int64)
    for i in range(0, len(src), 100):
        d = np.asarray(g.distances(source=src[i:i + 100]), dtype=np.int32)
        total += d.sum(0)
        c = np.bincount(d.ravel(), minlength=len(count))
        c[:len(count)] += count
        count = c
    mean = (total / len(src)).tolist()
    hist = {d: int(k) for d, k in enumerate(count) if d and k}
    btw = g.betweenness(directed=False, sources=src)
    scale = 100 / (len(src) * len(ids))
    regs = sorted({nodes[v].region for v in ids} - {""})
    by = {r: [i for i, v in enumerate(ids) if nodes[v].region == r] for r in regs}
    steps = {}
    for r in regs:
        s = rnd.sample(by[r], min(120, len(by[r])))
        d = np.asarray(g.distances(source=s), dtype=np.int32)
        steps[r] = {t: round(float(d[:, by[t]].mean()), 2) for t in regs}
    ig.set_random_number_generator(random.Random(seed))
    c = g.community_leiden(objective_function="modularity", resolution=1.0, n_iterations=4)
    sizes = c.sizes()
    order = sorted(range(len(sizes)), key=lambda i: -sizes[i])
    rank = {k: i for i, k in enumerate(order)}
    return {"graph": g, "links": g.degree(), "mean": mean, "through": [b * scale for b in btw],
            "group": [rank[k] for k in c.membership], "groups": len(c), "modularity": round(c.modularity, 3),
            "steps": steps, "hist": {d: k / sum(hist.values()) for d, k in hist.items()},
            "average": sum(mean) / len(mean), "farthest": max(hist), "samples": len(src)}


def layout(g: Any, group: list[int], seed: int = 7) -> list[tuple[float, float]]:
    """Each community a disc sized by its people, laid out from the links between communities; inside, its own links."""
    import math
    import random

    import igraph as ig
    import numpy as np

    ig.set_random_number_generator(random.Random(seed))
    k = max(group) + 1
    mem: list[list[int]] = [[] for _ in range(k)]
    for i, c in enumerate(group):
        mem[c].append(i)
    between: Counter = Counter()
    for e in g.es:
        a, b = group[e.source], group[e.target]
        if a != b:
            between[(min(a, b), max(a, b))] += 1
    rad = [math.sqrt(len(m)) for m in mem]
    es = list(between)
    # a link counts for more between small communities, so that size alone does not decide who sits together
    q = ig.Graph(n=k, edges=es)
    w = [between[e] / math.sqrt(len(mem[e[0]]) * len(mem[e[1]])) * 20 for e in es]
    pos = [list(p) for p in q.layout_fruchterman_reingold(weights=[math.log1p(x) + .02 for x in w], niter=1000)]
    span = max(max(abs(p[0]), abs(p[1])) for p in pos) or 1
    R = math.sqrt(sum(r * r for r in rad)) * 1.05
    pos = [[p[0] / span * R, p[1] / span * R] for p in pos]
    # push overlapping discs apart (the smaller moves more), pull everything gently inwards
    xy, r = np.array(pos), np.array(rad)
    need = (r[:, None] + r[None, :]) * 1.04 + 2
    share = r[None, :] ** 2 / (r[:, None] ** 2 + r[None, :] ** 2)
    for step in range(1500):
        d = xy[:, None, :] - xy[None, :, :]
        dist = np.sqrt((d ** 2).sum(-1)) + 1e-6
        over = np.clip(need - dist, 0, None)
        np.fill_diagonal(over, 0)
        if step > 1200 and over.max() < .5:
            break
        xy += (d / dist[..., None] * (over * share)[..., None]).sum(1) * .5
        if step < 1200:
            xy *= (.9988, .9968)  # a wide map: screens are wider than tall
    pos = xy.tolist()
    out: list[tuple[float, float]] = [(0.0, 0.0)] * len(group)
    for c, m in enumerate(mem):
        sub = g.induced_subgraph(m)
        p = [tuple(x) for x in sub.layout_fruchterman_reingold(niter=200, grid=len(m) > 400)] if len(m) > 2 \
            else [(i, 0.0) for i in range(len(m))]
        cx, cy = sum(x for x, _ in p) / len(p), sum(y for _, y in p) / len(p)
        far = sorted(range(len(m)), key=lambda i: math.hypot(p[i][0] - cx, p[i][1] - cy))
        for r, i in enumerate(far):  # even out the density: the angle is the layout's, the distance its rank
            a = math.atan2(p[i][1] - cy, p[i][0] - cx)
            d = rad[c] * math.sqrt((r + .5) / len(m))
            out[m[i]] = (pos[c][0] + d * math.cos(a), pos[c][1] + d * math.sin(a))
    return out


# ---------------------------------------------------------------- write
MASK = {"w": 1, "b": 2, "t": 4, "f": 8, "p": 16, "i": 32}
FORWARD = 64  # the second person of the pair is the group, teacher, author or influence; without it, the first


def example_ids(links: Links, keep: set[str]) -> set[str]:
    return {v[k][1] for (a, b), v in links.e.items() if a in keep and b in keep for k in "wp"
            if k in v and isinstance(v[k][1], str)}


def group_labels(ids: list[str], group: list[int], nodes: dict[str, Node], genre: dict[str, str],
                 most: int = 60) -> list[dict[str, Any]]:
    """What each community is, said by its commonest country, the genres it holds far more than the rest, its middle
    birth years and its best connected people."""
    mem: dict[int, list[int]] = defaultdict(list)
    for i, c in enumerate(group):
        mem[c].append(i)
    every = Counter(x for v in ids for x in nodes[v].genres if x in genre)
    allg = sum(every.values()) or 1
    out = []
    for c in sorted(mem):
        m = mem[c]
        ns = [nodes[ids[i]] for i in m]
        countries = Counter(modern(n.country) for n in ns if n.country)
        known = sum(countries.values()) or 1
        gs = Counter(x for n in ns for x in n.genres if x in genre)
        tot = sum(gs.values()) or 1
        score = {g: k * math_log((k / tot) / (every[g] / allg)) for g, k in gs.items() if k >= 5 or k == max(gs.values())}
        born = sorted(n.born for n in ns if n.born and not n.group)
        out.append({"people": len(m), "countries": [[k, round(100 * v / known)] for k, v in countries.most_common(3)],
                    "genres": [genre[g] for g in sorted(score, key=lambda g: -score[g])[:3] if score[g] > 0],
                    "born": [born[len(born) // 4], born[3 * len(born) // 4]] if len(born) >= 8 else None})
        if len(out) >= most:
            break
    return out


def math_log(x: float) -> float:
    import math

    return math.log(x) if x > 0 else 0.0


# past states and kingdoms under the name of the country that took their place, for a community's label
MODERN = {"Kingdom of the Netherlands": "Netherlands", "Kingdom of Denmark": "Denmark", "People's Republic of China": "China",
          "Kingdom of Italy": "Italy", "Russian Empire": "Russia", "Soviet Union": "Russia", "British Raj": "India",
          "Dominion of India": "India", "Empire of Japan": "Japan", "Republic of Ireland": "Ireland",
          "Austrian Empire": "Austria", "Cisleithania": "Austria", "Austria–Hungary": "Austria", "East Germany": "Germany",
          "German Reich": "Germany", "Kingdom of Prussia": "Germany", "German Empire": "Germany", "West Germany": "Germany",
          "Czechoslovakia": "Czech Republic", "Socialist Federal Republic of Yugoslavia": "Yugoslavia",
          "United Kingdom of Great Britain and Ireland": "United Kingdom", "Kingdom of Great Britain": "United Kingdom",
          "Kingdom of England": "United Kingdom", "England": "United Kingdom", "British Hong Kong": "Hong Kong",
          "Kingdom of France": "France"}


def modern(country: str) -> str:
    return MODERN.get(country, country)


def _pairs_shown(p: dict[str, Any] | None, ix: dict[str, int], nodes: dict[str, Node]) -> dict[str, Any] | None:
    if not p:
        return None
    point = lambda rows: [{"i": ix.get(x["id"]), **{k: v for k, v in x.items() if k != "id"}} for x in rows]
    return {**{k: p[k] for k in ("maestros", "pairs", "steps", "alone")}, "between": point(p["between"]),
            "shared_teachers": point(p["shared_teachers"]), "outside": sorted(nodes[q].name for q in p["reach"] if q not in ix)}


def export(out: Path, nodes: dict[str, Node], links: Links, report: dict[str, Any], ids: list[str],
           es: list[tuple[str, str]], outside: int, islands: int, m: dict[str, Any], pos: list[tuple[float, float]],
           labels: dict[str, tuple[str, int]], genre: dict[str, str], alone: dict[str, Any], built: str) -> dict[str, Any]:
    """Write `map.json` (people, positions, links), `examples.json` (what each link rests on) and `findings.json`."""
    out.mkdir(parents=True, exist_ok=True)
    order = sorted(range(len(ids)), key=lambda i: -m["links"][i])  # the best connected first
    ix = {ids[i]: j for j, i in enumerate(order)}
    ns = [nodes[ids[i]] for i in order]
    regs = [r for r in ("europe", "north-america", "latin-america", "south-asia", "mena", "africa", "east-asia",
                        "southeast-asia", "oceania")]
    xs, ys = [p[0] for p in pos], [p[1] for p in pos]
    x0, y0, span = min(xs), min(ys), max(max(xs) - min(xs), max(ys) - min(ys)) or 1
    countries = [""] + [c for c, _ in Counter(n.country for n in ns if n.country).most_common()]
    cix = {c: i for i, c in enumerate(countries)}

    def year(n: Node, end: bool) -> int:
        if n.id[0] == "Q":
            return (n.died if end else n.born) or 0
        return 0

    people = {
        "name": [n.name for n in ns],
        "id": [int(n.id[1:]) if n.id[0] == "Q" else 0 for n in ns],
        "x": [round((pos[i][0] - x0) / span * 20000) for i in order],
        "y": [round((pos[i][1] - y0) / span * 20000) for i in order],
        "region": [regs.index(n.region) if n.region in regs else -1 for n in ns],
        "country": [cix.get(n.country, 0) for n in ns],
        "born": [year(n, False) for n in ns], "died": [year(n, True) for n in ns],
        "flags": [(1 if n.group else 0) | (2 if not n.musical else 0) for n in ns],
        "group": [m["group"][i] for i in order],
        "mean": [round(m["mean"][i] * 100) for i in order],
        "through": [round(m["through"][i] * 1000) for i in order],
        "known": [n.known for n in ns],
        "maestros": sorted(ix[q] for q in set(report.get("maestros") or ()) if q in ix),
        "canon": {str(j): n.slug for j, n in enumerate(ns) if n.slug},
        "seen": {str(j): [min(n.years), max(n.years)] for j, n in enumerate(ns) if n.id[0] != "Q" and n.years},
    }
    rows = []
    for (a, b), v in links.e.items():
        if a not in ix or b not in ix:
            continue
        i, j = ix[a], ix[b]
        if i > j:
            i, j, a, b = j, i, b, a
        mask = sum(MASK[k] for k in v)
        k2 = (a, b) if a < b else (b, a)
        for k in "tbpi":
            if b in links.to.get((k2[0], k2[1], k), ()):
                mask |= FORWARD
                break
        ex = next((v[k] for k in "wp" if k in v), None)
        rows.append((i, j, mask, ex[0] if ex else 0, ex[1] if ex else None))
    rows.sort(key=lambda r: r[:2])
    texts: dict[str, int] = {"": 0}
    la, lb, lm, ln, le = [], [], [], [], []
    prev = 0
    for i, j, mask, n, ex in rows:
        if isinstance(ex, str):
            t = labels.get(ex, ("", 0))
            ex = (t[0], "", t[1])
        s = "\t".join((ex[0][:70], ex[1][:60], str(ex[2] or ""))) if ex and ex[0] else ""
        la.append(i - prev)
        prev = i
        lb.append(j)
        lm.append(mask)
        ln.append(n)
        le.append(texts.setdefault(s, len(texts)))

    def dump(name: str, data: Any) -> None:
        (out / name).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    groups = group_labels(ids, m["group"], nodes, genre)
    dump("map.json", {"format": "maestro-world/1", "regions": regs, "countries": countries, "groups": groups,
                      "people": people, "links": {"a": la, "b": lb, "kind": lm, "n": ln}})
    dump("examples.json", {"format": "maestro-world-examples/1", "text": list(texts), "of": le})

    def who(j: int, **kw: Any) -> dict[str, Any]:
        n = ns[j]
        return {"i": j, "name": n.name, "region": n.region, "links": m["links"][order[j]],
                "mean": round(m["mean"][order[j]], 2), "through": round(m["through"][order[j]], 2), **kw}

    def top(key: Any, k: int, only: Any = None) -> list[dict[str, Any]]:
        js = [j for j in range(len(ns)) if ns[j].musical and (only is None or only(ns[j]))]
        return [who(j) for j in sorted(js, key=key)[:k]]

    close, through = (lambda j: m["mean"][order[j]]), (lambda j: -m["through"][order[j]])
    counts: Counter = Counter()
    for v in links.e.values():
        counts.update(list(v))
    pupils: Counter = Counter()
    fans: Counter = Counter()
    for (a, b, k), to in links.to.items():
        for t in to:
            if k == "t":
                pupils[t] += 1
            elif k == "i":
                fans[t] += 1
    pairs: Counter = Counter()
    for a, b in es:
        ra, rb = nodes[a].region, nodes[b].region
        if ra and rb:
            pairs[tuple(sorted((ra, rb)))] += 1
    find = {
        "format": "maestro-world-findings/1", "built": built, "people": len(ids), "links": len(es), "outside": outside,
        "islands": islands, "average": round(m["average"], 2), "farthest": m["farthest"], "samples": m["samples"],
        "hist": {str(d): round(v, 5) for d, v in m["hist"].items()}, "kinds": dict(counts),
        "communities": m["groups"], "modularity": m["modularity"],
        "closest": top(close, 40), "bridges": top(through, 40),
        "closest_by_region": {r: top(close, 8, lambda n, r=r: n.region == r) for r in regs},
        "bridges_by_region": {r: top(through, 8, lambda n, r=r: n.region == r) for r in regs},
        "by_region": {r: sum(n.region == r for n in ns) for r in regs}, "no_country": sum(not n.region for n in ns),
        "steps": m["steps"], "between": {f"{a}|{b}": k for (a, b), k in pairs.most_common()},
        "teachers": [{"name": nodes[q].name, "i": ix.get(q), "n": k} for q, k in pupils.most_common(25)],
        "influences": [{"name": nodes[q].name, "i": ix.get(q), "n": k} for q, k in fans.most_common(25)],
        "shelves": {g: [who(ix[q], slug=nodes[q].slug, pupils=pupils[q]) for q in qs if q in ix]
                    for g, qs in (report.get("shelves") or {}).items()},
        "shelves_outside": sorted(nodes[q].name for qs in (report.get("shelves") or {}).values() for q in qs
                                  if q in nodes and q not in ix),
        "maestros": _pairs_shown(report.get("maestro_pairs"), ix, nodes),
        "canons": [who(j, slug=n.slug) for j, n in enumerate(ns) if n.slug],
        "canons_outside": sorted(n.name for q, n in nodes.items() if n.slug and q not in ix),
        "wikidata_only": alone,
        "report": {k: v for k, v in report.items() if k not in ("maestros", "maestro_pairs", "shelves")},
    }
    dump("findings.json", find)
    return find


def wikidata_only(raw: Path, nodes: dict[str, Node], samples: int = 600) -> dict[str, Any]:
    """The same measures without our canons and register: how far the leaders rest on what we added."""
    links = Links()
    wikidata_links(raw, nodes, links)
    ids, es, _, _ = giant(links)
    m = measure(ids, es, nodes, samples)

    def lead(v: list[float], sign: int) -> list[str]:
        return [nodes[ids[i]].name for i in sorted(range(len(ids)), key=lambda i: sign * v[i]) if nodes[ids[i]].musical][:25]

    return {"people": len(ids), "links": len(es), "average": round(m["average"], 2),
            "closest": lead(m["mean"], 1), "bridges": lead(m["through"], -1)}


def main(argv: list[str] | None = None) -> None:
    from maestro.config import data_dir

    ap = argparse.ArgumentParser(prog="maestro-world", description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=["fetch", "build"], help="ask Wikidata for the links, or build the map from them")
    ap.add_argument("--raw", type=Path, help="Wikidata's answers (default <data dir>/atlas/world)")
    ap.add_argument("--web", type=Path, default=Path("web"))
    ap.add_argument("--catalogue", type=Path, default=Path("src/maestro/explorer/catalogue.json"))
    ap.add_argument("--out", type=Path, help="default <web>/canon/world")
    a = ap.parse_args(argv)
    raw = a.raw or data_dir() / "atlas" / "world"
    if a.what == "fetch":
        cat = json.loads(a.catalogue.read_text(encoding="utf-8"))
        fetch(raw, USER_AGENT, [x["wikidata"] for x in cat["maestros"] if x.get("wikidata")])
        return
    if not (raw / "links").is_dir():
        raise SystemExit(f"no Wikidata answers in {raw}: run maestro-world fetch first")
    nodes, links, report = gather(raw, a.web, a.catalogue)
    ids, es, outside, islands = giant(links)
    print(f"{len(ids)} people in one web, {len(es)} links; {outside} more in {islands} islands", flush=True)
    m = measure(ids, es, nodes)
    pos = layout(m["graph"], m["group"])
    keep = set(ids)
    labels = fetch_labels(example_ids(links, keep), raw / "works.tsv", USER_AGENT)
    genres = fetch_labels({g for v in ids for g in nodes[v].genres}, raw / "genres.tsv", USER_AGENT)
    find = export(a.out or a.web / "canon" / "world", nodes, links, report, ids, es, outside, islands, m, pos, labels,
                  {q: t[0] for q, t in genres.items() if t[0]}, wikidata_only(raw, nodes), time.strftime("%Y-%m-%d"))
    print(f"average {find['average']} steps, {find['communities']} communities -> {a.out or a.web / 'canon' / 'world'}")


if __name__ == "__main__":
    main()
