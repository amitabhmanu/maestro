"""Raga, tala and form read out of a classical recording's title (26 Dec 2026, Indian classical canons).

Release databases name a recital track as its raga, its parts and its tala in many ways: "Raga Yaman - Alap and
Gat", "Rag Maru Bihag Vilambit Teental", "Raga: Shudh Kalyan Alap, Jod", "Khayal - Raga Puriya Dhanashri",
"Chandra Kauns (Raga)", "Dhun Mishra Pahadi", or the bare raga ("Bhimpalási"). `read(title, names)` returns
what the title says, using the pack's raga table (`styles.Names`) to know a raga by any of its spellings:

    {"raga": "Yaman", "raga_as": "Raga Yaman", "tala": ["Teental"], "form": ["alap", "gat"]}

A raga counts only where the title marks it ("Raga X", "X (raga)") or a part of the title is wholly a raga the
table knows, so a song title that merely holds a raga's word ("Bahar Aayi") is not read as one. A marked raga
the table does not know is kept as written. Nothing here guesses from sound.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from maestro.styles import _key

FORMS = {  # form or movement words -> one key each
    "alap": "alap", "alaap": "alap", "aalap": "alap", "alapana": "alapana", "alapanai": "alapana",
    "jor": "jor", "jod": "jor", "jhala": "jhala", "jhaala": "jhala", "jara": "jhala",
    "gat": "gat", "gath": "gat", "khayal": "khayal", "khyal": "khayal", "khyaal": "khayal",
    "vilambit": "vilambit", "vilambit khayal": "vilambit", "madhya": "madhya", "madhyalaya": "madhya",
    "drut": "drut", "druit": "drut", "thumri": "thumri", "dadra": "dadra", "tappa": "tappa",
    "tarana": "tarana", "dhrupad": "dhrupad", "dhamar": "dhamar", "bhajan": "bhajan", "abhang": "abhang",
    "dhun": "dhun", "chaiti": "chaiti", "kajri": "kajri", "hori": "hori", "natya sangeet": "natya sangeet",
    "kriti": "kriti", "krithi": "kriti", "varnam": "varnam", "tillana": "tillana", "javali": "javali",
    "padam": "padam", "ragamalika": "ragamalika", "ragmalika": "ragamalika", "ragam tanam pallavi": "rtp",
    "ragam": "alapana", "tanam": "tanam", "pallavi": "pallavi", "tani avartanam": "tani", "thani avarthanam": "tani",
    "tabla solo": "tabla solo", "jugalbandi": "jugalbandi", "jhalla": "jhala",
}
TALAS = {
    "teental": "Teental", "tintal": "Teental", "teentaal": "Teental", "tintaal": "Teental", "trital": "Teental",
    "ektal": "Ektal", "ektaal": "Ektal", "ektala": "Ektal", "jhaptal": "Jhaptal", "jhaptaal": "Jhaptal",
    "rupak": "Rupak", "rupaktal": "Rupak", "roopak": "Rupak", "rupaka": "Rupak", "dadra tal": "Dadra",
    "keherwa": "Keherwa", "kaharwa": "Keherwa", "kaherwa": "Keherwa", "deepchandi": "Deepchandi",
    "addha": "Addha", "addha teental": "Addha", "jhoomra": "Jhoomra", "jhumra": "Jhoomra", "tilwada": "Tilwada",
    "chautal": "Chautal", "chautaal": "Chautal", "dhamar tal": "Dhamar", "sooltal": "Sooltal",
    "matta tal": "Matta", "pancham sawari": "Pancham Sawari", "ada chautal": "Ada Chautal",
    "chanchar": "Chanchar", "adi": "Adi", "adi tala": "Adi", "rupakam": "Rupaka", "misra chapu": "Misra Chapu",
    "mishra chapu": "Misra Chapu", "khanda chapu": "Khanda Chapu", "triputa": "Triputa", "jhampa": "Jhampa",
}
MARK = re.compile(r"\b(?:r[aā]a?g[aā]?m?|raag|ragini|rāgini)\b\s*[:\-–]?\s*", re.IGNORECASE)
TAIL = re.compile(r"\s*\((?:r[aā]a?g[aā]?|raag)\)\s*$", re.IGNORECASE)
SPLIT = re.compile(r"\s+[-–—/|]\s+|\s*[:;,()\[\]]\s*|\s+-\s*|\s*-\s+")


def _plain(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip()


def _words_found(text: str, table: dict[str, str]) -> list[str]:
    """Keys of `table` (one to three words) found in `text`, longest first, each once."""
    low = " " + re.sub(r"[^a-z ]+", " ", text.lower()) + " "
    out, taken = [], low
    for key in sorted(table, key=len, reverse=True):
        if f" {key} " in taken:
            out.append(table[key])
            taken = taken.replace(f" {key} ", " ")
    seen: list[str] = []
    for x in out:
        if x not in seen:
            seen.append(x)
    return seen


def _strip_extras(part: str) -> str:
    """A raga candidate without the form, tala and filler words that follow it ("Yaman Alap and Gat")."""
    words = part.split()
    keep: list[str] = []
    for w in words:
        lw = re.sub(r"[^a-z]", "", w.lower())
        if lw in FORMS or lw in TALAS or lw in {"in", "and", "tal", "taal", "tala", "&", "with", "on", "of", "the",
                                                 "fast", "slow", "medium", "composition", "comosition", "part",
                                                 "theme", "based", "vocal", "thanam", "tanam", "thilana", "tisra", "swaram", "a", "morning", "evening", "night"}:
            break
        keep.append(w)
    return " ".join(keep).strip(" .'\"")


def read(title: str, names: Any) -> dict[str, Any]:
    """See the module doc. `names` is a `styles.Names` over the pack's raga table (or None: no raga)."""
    if not title:
        return {}
    plain = _plain(title)
    out: dict[str, Any] = {}
    raga = raga_as = None
    if names is not None:
        tail = TAIL.search(plain)
        if tail:
            cand = _strip_extras(plain[:tail.start()].split(" - ")[-1])
            if cand:
                raga, raga_as = (names.names(cand) or [cand])[0], cand
        if raga is None:
            m = MARK.search(plain)
            if m:
                cand = _strip_extras(re.sub(r"(?i)^in\s+", "", SPLIT.split(plain[m.end():])[0]))
                if cand and not re.fullmatch(r"(?i)mala|malika|s|m|ragam|raga", cand):
                    known = names.names(cand)
                    raga, raga_as = (known[0] if known else cand), cand
        if raga is None:
            for part in SPLIT.split(plain):
                cand = part.strip()
                for word in ("dhun", "thumri", "dadra", "gat", "mishra", "misra"):  # "Dhun Mishra Pahadi", "Thumri Pilu"
                    cand = re.sub(rf"(?i)^{word}\s+(?:in\s+)?", "", cand)
                cand = _strip_extras(cand)
                if not cand:
                    continue
                hit = names._one(cand)
                if hit and _key(cand) in names.index:  # the whole part is a raga
                    raga, raga_as = hit, cand
                    break
    if raga:
        out["raga"], out["raga_as"] = raga, raga_as.strip()
    talas = _words_found(plain, TALAS)
    forms = _words_found(plain, FORMS)
    if talas:
        out["tala"] = talas
    if forms:
        out["form"] = forms
    return out
