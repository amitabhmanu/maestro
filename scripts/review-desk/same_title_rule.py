"""Same-title rule for ghazal and qawwali canons (Mehdi Hassan, Ghulam Ali, Nusrat, Rahat, Yesudas; 10 Dec 2026),
also used for the W4 world pilots (Umm Kulthum, Piaf, Jobim, Celia Cruz, Fela Kuti, Hibari Misora; 18 Dec 2026).

A ghazal or qawwali sung on many albums and in many concerts is one song with several recordings (the
packs' default, told to Amitabh on 10 Dec 2026), and his song-merge rule (20 Nov 2026) keeps versions
that are called out as different apart. So, over one maestro's grouped review export, each
`unit_same_title` question (titles the resolver already found alike, spellings included) is split
by what the titles add in brackets: members with no note merge ("Mustt Mustt" x 6, "Pyar Bhare Do
Sharmile Nain" and "Pyar Bharay, Do Sharmeelay Nain"), and a note naming a version ("Mustt Mustt (Duck
Pond mix)", "(Live in India)") makes its own group with the members that carry the same note. A note
that only names the maestro ("(Ghulam Ali)") is no note. Members in two different films never merge (a film song title reused in another film).
Writes an answers file for `maestro-review --apply` and the questions left open.

    python scripts/review-desk/same_title_rule.py EXPORT.json DSN ANSWERS.json SKIPPED.json
"""
import json
import re
import sys
from collections import defaultdict

import psycopg
from psycopg.rows import dict_row

from maestro.resolve import fold

RULE = ("Same-title rule (10 Dec 2026): one ghazal or qawwali on many releases is one song; titles that name a "
        "version (remix, mix, live, part) stay their own song, per Amitabh's song-merge rule of 20 Nov 2026")


# A take is the same piece ("Ko-Ko (take 2)", "Now's the Time (master take)", "alt. take"): such notes
# never keep recordings apart (Charlie Parker, WG7 North America, 19 Dec 2026).
TAKE = re.compile(r"^(?:(?:master|alternate|alt\.?|original|issued|unissued|complete|incomplete|rejected)\s+)*"
                  r"(?:take|tk\.?|breakdown|false start)s?\b[\s\d,/&a-z.-]*$|^(?:master|alternate|alt\.?)$", re.IGNORECASE)


def note(label, maestro_words):
    """What a title adds in brackets, folded, without the maestro's own name (take notes left out)."""
    notes = [" ".join(w for w in fold(n).split() if w not in maestro_words)
             for n in re.findall(r"\(([^)]*)\)", label or "") if not TAKE.match(n.strip())]
    return " | ".join(n for n in notes if n)


def films(conn, ids):
    """Per unit, its film containers (album and single containers do not count)."""
    out = defaultdict(set)
    for r in conn.execute(
            """SELECT p.entity_id, p.ref_entity_id FROM claim p JOIN entity c ON c.id = p.ref_entity_id
               WHERE p.field = 'part_of' AND p.status = 'active' AND p.entity_id = ANY(%s)
                 AND NOT EXISTS (SELECT 1 FROM claim k WHERE k.entity_id = c.id
                                 AND k.field IN ('container_kind', 'kind') AND k.status = 'active'
                                 AND k.value #>> '{}' IN ('album', 'single'))""", (ids,)).fetchall():
        out[r["entity_id"]].add(r["ref_entity_id"])
    return out


def main(export, dsn, answers_path, skipped_path):
    e = json.load(open(export, encoding="utf-8"))
    conn = psycopg.connect(dsn, row_factory=dict_row)
    pack_name = e.get("maestro", "")
    maestro_words = set()
    for r in conn.execute("SELECT DISTINCT e.label FROM entity e JOIN claim c ON c.entity_id = e.id "
                          "WHERE c.field = 'is_maestro' AND c.status = 'active'").fetchall():
        maestro_words |= set(fold(r["label"]).split())
    maestro_words |= set(fold(pack_name.replace("-", " ")).split())
    answers, skipped = [], defaultdict(list)
    for q in e["questions"]:
        if q["kind"] != "unit_same_title" or any(m.get("type") not in ("song", "work") for m in q["members"]):
            skipped["not a same-title song question"].append(q["id"])
            continue
        ids = [m["id"] for m in q["members"]]
        f = films(conn, ids)
        groups = defaultdict(list)
        for m in sorted(q["members"], key=lambda m: m["id"]):
            groups[note(m["label"], maestro_words)].append(m["id"])
        bad = [g for g in groups.values() if len({c for i in g for c in f.get(i, ())}) > 1]
        if bad:
            skipped["same title in two films"].append(q["id"])
            continue
        answers.append({"items": [p["item"] for p in q["pairs"]], "groups": list(groups.values()),
                        "note": "same-title rule (10 Dec 2026)", "question": q["id"], "kind": q["kind"]})
    json.dump({"rule": RULE, "answers": answers}, open(answers_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(skipped, open(skipped_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(e["maestro"], len(answers), "answered;", {k: len(v) for k, v in skipped.items()})


if __name__ == "__main__":
    main(*sys.argv[1:5])
