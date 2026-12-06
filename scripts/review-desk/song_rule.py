"""Amitabh's standing song-merge rule (20 Nov 2026) over one maestro's grouped review export.

Similar song titles in one film are the same song unless the records call them different (part,
male/female, happy/sad, fast/slow, version, reprise..., or different singers). Separate entries in the
film's listing (HFGK, else Hindi Geetmala) stay separate; an outside copy (Atul, MusicBrainz, Discogs,
Hindi Geetmala before the listing) that names no version joins the listing entry it names, else the
first. Writes an answers file for `maestro-review --apply` and a file of the questions left open, with why.

    python logs/song_rule.py EXPORT.json ANSWERS.json SKIPPED.json
"""
import json
import re
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher

from maestro.resolve import MIN_TITLE_LETTERS, TITLE_LETTERS, _prefix_similarity, _squash, fold
from maestro.review_desk import version_markers

SONG_KINDS = {"unit_near_title", "same_unit_same_source"}
GENERIC = {"kumar", "mohammed", "mohammad", "mohd", "md", "begum", "bai", "the", "and", "chorus", "others", "co"}
RULE = ("Amitabh 20 Nov 2026 (standing rule, applied 6 Dec to batch 1): similar titles in one film are the same "
        "song unless explicitly called out as different (part, male/female, happy/sad, fast/slow, version, reprise, "
        "different singers); separate entries in a film's listing (HFGK, else Hindi Geetmala) stay separate; an "
        "unmarked outside copy joins the listing entry it names, else the first")
_MARK = re.compile(r"\((?:[^)]*)\)|\b(?:part|pt|version|ver)\.?\s*(?:\d+|i{1,3}|iv)\b|\b(?:male|female|happy|sad|fast|slow|reprise|revival|remix|jhankar|duet|solo)\b")


def core(label):
    return " ".join(_MARK.sub(" ", fold(label or "")).split())


OPEN_MIN = 0.8


def opening(a, b):
    """How alike two titles' openings are (squashed letters, so spellings meet; no lead-in skipping)."""
    a = _squash("".join(re.sub(r"^\d+\s+", "", core(a)).split()))
    b = _squash("".join(re.sub(r"^\d+\s+", "", core(b)).split()))
    if not a or not b:
        return 0.0
    if min(len(a), len(b)) < MIN_TITLE_LETTERS:
        x, y = sorted((a, b), key=len)
        return _prefix_similarity(x, y) if len(x) >= 6 else float(x == y)
    n = min(len(a), len(b), TITLE_LETTERS)
    return max(_prefix_similarity(a[:n], b), _prefix_similarity(b[:n], a))


def similar(a, b):
    return opening(a, b) >= OPEN_MIN


def singer_words(m):
    return {w for s in m["facts"].get("singer", []) for w in fold(s).split() if w not in GENERIC and len(w) > 1}


def decide(q):
    ms = q["members"]
    if q["kind"] not in SONG_KINDS:
        return None, "not a song question"
    if any(m.get("type") != "song" for m in ms):
        return None, "member is not a song"
    if len({p.get("evidence", {}).get("container") for p in q["pairs"]}) != 1 or \
            any(p.get("evidence", {}).get("container") is None for p in q["pairs"]):
        return None, "spans different films (or film unknown)"
    listing = [m for m in ms if "hfgk_online" in m["sources"]]
    if not listing:
        listing = [m for m in ms if "hindigeetmala" in m["sources"]]
    outside = [m for m in ms if m not in listing]
    if not listing:
        # no listing entry: one group, unless two copies come from one source or markers disagree
        src = Counter(s for m in ms for s in m["sources"])
        if any(c > 1 for c in src.values()):
            return None, "no listing entry and two copies from one source"
        mk = {}
        for m in ms:
            for k, v in version_markers(m["label"]).items():
                if mk.setdefault(k, v) != v:
                    return None, "no listing entry and versions differ"
        if not all(similar(ms[0]["label"], m["label"]) for m in ms[1:]):
            return None, "no listing entry and titles not close enough"
        return [[m["id"] for m in ms]], "merge: no listing entry, one song"
    listing.sort(key=lambda m: m["id"])
    groups = {m["id"]: [m["id"]] for m in listing}
    for o in sorted(outside, key=lambda m: m["id"]):
        omk = version_markers(o["label"])
        # the listing entries whose titles open like the copy's, best first (ties: the first entry)
        scored = sorted(((opening(m["label"], o["label"]), m) for m in listing), key=lambda x: (-x[0], x[1]["id"]))
        cands = [m for sc, m in scored if sc >= OPEN_MIN]
        if not cands:
            return None, "outside title not similar to any listed song"
        if omk:
            named = [m for m in cands if all(version_markers(m["label"]).get(k) == v for k, v in omk.items())]
            if not named:
                return None, "outside title names a version the listing does not mark"
            cands = named
        else:
            # an unmarked copy prefers unmarked listing entries, else the first
            unmarked = [m for m in cands if not version_markers(m["label"])]
            cands = unmarked or cands
        ow = singer_words(o)
        if ow:
            same = [m for m in cands if not singer_words(m) or singer_words(m) & ow]
            if not same:
                return None, "outside copy names other singers"
            cands = same
        groups[cands[0]["id"]].append(o["id"])
    out = list(groups.values())
    return out, ("merge" if any(len(g) > 1 for g in out) else "distinct: separate listing entries")


def main(export, answers_path, skipped_path):
    e = json.load(open(export, encoding="utf-8"))
    answers, skipped, stats = [], defaultdict(list), Counter()
    for q in e["questions"]:
        groups, why = decide(q)
        if groups is None:
            skipped[why].append(q["id"])
            stats["left"] += 1
            continue
        answers.append({"items": [p["item"] for p in q["pairs"]], "groups": groups, "note": "song-merge rule (Amitabh, 20 Nov)",
                        "question": q["id"], "kind": q["kind"]})
        stats["merge" if why.startswith("merge") else "distinct"] += 1
    json.dump({"rule": RULE, "answers": answers}, open(answers_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(skipped, open(skipped_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(e["maestro"], dict(stats), {k: len(v) for k, v in skipped.items() if k != "not a song question"})


if __name__ == "__main__":
    main(*sys.argv[1:4])
