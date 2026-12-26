"""Deep analysis of lyric words on the full lyrics a set of canon stores holds (private), returning counts only.

Two steps, both run where the stores are:

  python scripts/lyric_depth.py extract --site web --out PRIVATE/corpus.jsonl --pack maestros/rafi --pack ...
  python scripts/lyric_depth.py analyse --corpus PRIVATE/corpus.jsonl --out depth.json [--only themes,meaning]

`corpus.jsonl` holds each song's words and never leaves the private folder. `depth.json` holds statistics over
groups of songs: every word it names is used by at least MIN_SONGS songs, every pair of words by at least MIN_SONGS,
and no song, line or phrase is in it.

Analyses (songs of one film share themes and writers, so films, not songs, are the unit of every resample and fold):
  counts    songs using each word per year and place
  turning   how much the vocabulary changes around each year, against films shuffled across that year
  dating    a model that tells a song's year from its words: its error, telling words, lyricists ahead of their time
  drivers   what each word's use depends on: year, lyricist, composer, film city, film genre, who sings
  turnover  the change of a word between two periods, split into the same lyricists changing and lyricists changing hands
  themes    themes found in the words (NMF), by period, place, lyricist and voice
  meaning   the company a word keeps in each era, and which words changed company more than chance
  voice     words and grammar of men's and women's solos, by period
  form      length, repetition and variety of words, by year
  tracks    chosen words by period in women's and men's solos, and with the mix of voices held fixed
  cities    each film city against Bombay songs of the same lyricist and years
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from maestro import lyricwords as lw

MIN_SONGS = 8
SEED = 7
PERIODS = [(1931, 1947), (1948, 1954), (1955, 1961), (1962, 1968), (1969, 1975), (1976, 1985), (1986, 1999), (2000, 2030)]
ERAS = [(1940, 1955), (1956, 1965), (1966, 1975), (1976, 1985), (1986, 1999), (2000, 2030)]
CITIES = ("madras", "calcutta", "poona", "lahore")
WOMEN = {"lata mangeshkar", "asha bhosle", "geeta dutt", "geeta roy", "shamshad begum", "suman kalyanpur", "suraiya",
         "noor jehan", "noorjehan", "amirbai karnataki", "zohrabai", "zohrabai ambalewali", "rajkumari", "usha mangeshkar",
         "usha khanna", "sudha malhotra", "mubarak begum", "jagjit kaur", "sharda", "vani jairam", "hemlata", "aarti mukherji",
         "arati mukherji", "anuradha paudwal", "alka yagnik", "kavita krishnamurthy", "sadhana sargam", "shreya ghoshal",
         "sunidhi chauhan", "k s chitra", "s janaki", "lalita deulkar", "meena kapoor", "sandhya mukherji", "nirmala devi",
         "chitalkar and lata", "kamal barot", "krishna kalle", "minu purushottam", "parveen sultana", "runa laila", "salma agha",
         "poornima", "kanan devi", "khursheed", "nazia hassan", "preeti sagar", "sulakshana pandit", "chandrani mukherji",
         "usha timothy", "anuradha", "usha", "lata", "asha", "asha bhonsle", "amirbai karnatki", "zohra bai ambalawali",
         "zohrabai ambalawali", "sulaksana pandit", "dilraj kaur", "sushma shresth", "sushma shreshtha", "alisha chinai",
         "richa sharma", "anushka manchanda", "antara mitra", "jaspinder narula", "suzanne d mello",
         "hema sardesai", "beena pani mukherjee", "beenapani mukherjee", "meenu purushottam", "neha kakkar",
         "preeti uttam", "asees kaur", "harshdeep kaur", "anuradha sriram", "hameeda bano", "hamida bano",
         "chandrani mukherjee", "arti mukherjee", "aarti mukherjee", "madhushree", "shashaa tirupati", "sasha tirupati",
         "nikhita gandhi", "nikita gandhi", "sapna mukherjee", "aditi singh sharma", "hard kaur", "palak muchhal",
         "yashita sharma", "dominique cerejo", "ila arun", "rekha bhardwaj", "shalmali kholgade", "pamela jain",
         "kavita seth", "neha bhasin", "mohantara", "tuntun", "uma devi", "shivangi kolhapure", "sulochana qadam",
         "sulochana kadam", "usha uthup", "sadhna sargam", "anupama deshpande", "kaushalya", "paro", "meena mangeshkar",
         "s janki", "jyotica tangri", "shweta pandit", "surinder kaur", "kavita krishnaamurty", "kavita krishnamurti",
         "ritu pathak", "vasundhara das", "sowmya raoh", "saraswati rane", "vani jayram", "annette pinto",
         "anusha mani", "shefali alvares", "bela shende", "sujatha mohan", "kanika kapoor", "caralisa monteiro",
         "ranu mukherjee", "pamela chopra", "chandbala", "parul ghosh", "naseem akhtar",
         "mahua kamat", "pratichee mohapatra", "madhubala jhaveri", "kavita paudwal", "chinmayi sripada", "chinmayi",
         "jyoti nooran", "sanah moidutty", "meghna mishra", "swarnalatha", "shruti pathak", "akriti kakkar", "tulsi kumar",
         "monali thakur", "monali", "seema ramchandani", "sangeeta datta", "sabita banerjee",
         "priya saraiya", "madhubanti bagchi", "sujata trivedi", "tanvi shah", "reena bhardwaj", "sneha pant",
         "mitali singh", "neeti mohan", "shilpa rao", "mahalakshmi iyer", "chithra k s", "chitra", "kavita", "chitra k s", "jonita gandhi",
         "dhvani bhanushali", "suman", "geeta", "shamshad", "rekha", "penaz masani", "chitra singh", "peenaz masani",
         "minoo purushottam"}
FIRST_STUDY = {"mohammed rafi", "md rafi", "mohd rafi", "rafi", "lata mangeshkar", "lata", "asha bhosle", "asha", "asha bhonsle",
               "kishore kumar", "kishore", "yesudas", "k j yesudas", "jagjit kaur"}      # songs of the first run (25 Dec 2026)
FUNCTION = """hai hain ho hun hoon tha thi the thin ke ki ka ko se me men mein main mai mujhe mujhko mera meri mere tu tum tumhe
tumhen tumko tumhara tumhari tumhare tera teri tere tujhe tujhko hum ham hamen hamko hamara hamari hamare aap apna apni apne ye yeh
yah wo woh vo vah is us in un jo jis jise to bhi na nahin nahi kya koi kuchh kuch aur kar karo kare karen de do le lo ab jab tab re o
oh ae ai aye ek ik hi par pe tak sa si ji ha haan hay haye kahin kaise kyun kyon kaun ne ja jaa gaya gayi gaye raha rahi rahe hua hui
hue kahan yahan wahan jaise waise la aise aisi aisa liye lie kisi kis har sab yun phir jaye jae aaye aaya aayi aa aao jao chale chala
chali chal mat bin bina kab kabhi agar magar ya kaisa kaisi diya diye di dekho dekh hota hoti hote karna kiya ki karta karti karte
jana jaana jaane jane hoga hogi honge haa ho mil bas zara tumse mujhse humse hamse unse inse usse isse us use unhe inhe unka unki unke
iska iski uska uski uske iske jiska jiski itna itni itne kitna kitni kitne o ho are arre are ahaa aha hmm la lala tan tana dha dhin
ta na ni sa ga ma pa kahe kaha kah keh bole bol bolo sun suno suna baat din aaj kal rang""".split()
SAME_PERSON = {"indeevar": "indivar"}
KEEP = {"din", "aaj", "kal", "rang", "baat"}


def place_songs(site: Path, packs: list[str]) -> tuple[list[dict[str, Any]], Any]:
    from maestro.config import dsn_for
    from maestro.pack import load_pack
    from maestro.placewords import canon_songs, dedupe_across
    from maestro.store import Store

    songs, lex = [], None
    registers = {f["id"]: f for p in (site / "canon/atlas/films").glob("hindi-films-*0s.json")
                 for f in json.loads(p.read_text("utf-8"))["films"]}
    genre = {(lw.key(f["t"]), f["y"]): (f.get("g") or [None])[0] for f in registers.values()}
    for d in packs:
        pack = load_pack(Path(d) / "maestro.yaml")
        slug = pack.path.parent.name
        if lex is None:
            lex = lw.Lexicon.for_pack(pack.data, pack.path.parent)
        snap_path, dsn = site / "canon" / f"{slug}.json", dsn_for(slug, None)
        if not dsn or not snap_path.is_file():
            print(f"{slug}: skipped", file=sys.stderr)
            continue
        snap = json.loads(snap_path.read_text("utf-8"))
        shard = site / "canon/atlas/canon" / f"{slug}.json"
        store = Store.connect(dsn, pack)
        lyrics = lw.lyrics_by_unit(store)
        store.close()
        units = {u["id"]: u for u in snap["units"]}
        people = {int(k): v["name"] for k, v in snap["people"].items()}
        role = {"singer": "singer", "composer": "composer", "lyricist": "lyricist"}.get(pack.data["roles"]["primary"])
        got = canon_songs(snap, json.loads(shard.read_text("utf-8")) if shard.is_file() else None, lyrics)
        for s in got:
            u = units[s["id"]]
            box = snap["containers"].get(str(u.get("container"))) or {}
            for r in ("singer", "composer", "lyricist"):
                ids = (u.get("credits") or {}).get(r) or []
                if not ids and r != "singer":    # a film with one writer or composer names him for all its songs
                    film = (box.get("credits") or {}).get(r) or []
                    ids = film if len(film) == 1 else []
                names = [" ".join(people[i].lower().replace(".", " ").split()) for i in ids if i in people]
                if not names and r == role:
                    names = [pack.data["identity"]["name"].lower()]
                s[r] = names
            s["genre"] = genre.get((lw.key(box.get("title") or ""), box.get("year")))
        songs += got
        print(f"{slug}: {len(got)}", file=sys.stderr)
    best: dict[tuple, dict] = {}
    for s in dedupe_across(sorted(songs, key=lambda s: -sum(bool(s[r]) for r in ("singer", "composer", "lyricist")))):
        best[(s["canon"], s["id"])] = s
    return list(best.values()), lex


def extract(args) -> None:
    songs, lex = place_songs(args.site, args.pack)
    _, _, forms, joined = lw.count(songs, lex)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        f.write(json.dumps({"labels": {k: c.most_common(1)[0][0] for k, c in forms.items()},
                            "stop": sorted(lex.stop)}, ensure_ascii=False) + "\n")
        for s in songs:
            lines = []
            for line in s["text"].splitlines():
                ks = [lex.norm(w) for w in lw.words_of(line)]
                ks = [joined.get(k, k) for k in ks if k]
                if ks:
                    lines.append(ks)
            if sum(map(len, lines)) >= 15:
                f.write(json.dumps({"y": s["year"], "f": str(s["container"]), "p": s["place"], "g": s["genre"],
                                    "l": s["lyricist"], "m": s["composer"], "s": s["singer"], "c": s["canon"],
                                    "w": lines}, ensure_ascii=False) + "\n")
    print(f"{args.out}: {len(songs)} songs", file=sys.stderr)


class Corpus:
    def __init__(self, path: Path):
        rows = [json.loads(x) for x in path.read_text("utf-8").splitlines()]
        self.labels, stop = rows[0]["labels"], set(rows[0]["stop"])
        self.songs = [s for s in rows[1:] if 1931 <= s["y"] <= 2026]
        lab = {k: v for k, v in self.labels.items()}
        self.stop = stop | {lw.key(w) for w in FUNCTION if w not in KEEP}
        # Newer pages write the nasal of an oblique plural (aankhon, baatein), older ones leave it out (aankho, baate)
        seen = Counter(k for s in self.songs for k in {k for ln in s["w"] for k in ln})
        plain = {}
        for k in seen:
            for end, cut in (("on", 1), ("ein", 2), ("en", 1)):
                if k.endswith(end) and len(k) - cut >= 4 and k[:-cut] in seen:
                    plain[k] = k[:-cut]
                    break
        for s in self.songs:
            s["w"] = [[plain.get(k, k) for k in ln] for ln in s["w"]]
        self.sets = [set(k for ln in s["w"] for k in ln) for s in self.songs]
        df = Counter(k for t in self.sets for k in t)
        films = defaultdict(set)
        for s, t in zip(self.songs, self.sets):
            for k in t:
                films[k].add(s["f"])
        self.df = df
        self.vocab = [k for k, n in df.most_common() if n >= MIN_SONGS and len(films[k]) >= 5]
        self.content = [k for k in self.vocab if k not in self.stop and len(k) > 2]
        self.lab = lambda k: lab.get(k, k)
        self.years = np.array([s["y"] for s in self.songs])
        self.film = np.unique([s["f"] for s in self.songs], return_inverse=True)[1]
        self.place = np.array([s["p"] or "unknown" for s in self.songs])
        self.lyr = np.array([SAME_PERSON.get(s["l"][0], s["l"][0]) if len(s["l"]) == 1 else "" for s in self.songs])
        self.comp = np.array([" & ".join(sorted(s["m"])) for s in self.songs])
        self.voice = np.array([self._voice(s["s"]) for s in self.songs])
        self.genre = np.array([s["g"] or "" for s in self.songs])
        self.fresh = np.array([bool(s["s"]) and not FIRST_STUDY & set(s["s"]) for s in self.songs])

    @staticmethod
    def _voice(names: list[str]) -> str:
        names = [n for n in names if n not in ("others", "chorus", "unknown")]
        if not names:
            return ""
        w = [n in WOMEN for n in names]
        return "woman" if all(w) else "man" if not any(w) else "both"

    def matrix(self, words: list[str]):
        """songs x words, 1 where the song uses the word."""
        from scipy.sparse import csr_matrix

        ix = {k: i for i, k in enumerate(words)}
        r, c = zip(*((i, ix[k]) for i, t in enumerate(self.sets) for k in t if k in ix))
        return csr_matrix((np.ones(len(r)), (r, c)), shape=(len(self.sets), len(words)))


def film_boot(film: np.ndarray, values: np.ndarray, weight: np.ndarray, n: int, rng) -> tuple[float, float, float]:
    """Mean of values/weight with a 95% range from resampling films."""
    k = film.max() + 1
    a, b = np.bincount(film, values, k), np.bincount(film, weight, k)
    keep = b > 0
    a, b = a[keep], b[keep]
    w = rng.multinomial(len(a), np.full(len(a), 1 / len(a)), size=n)
    m = (w @ a) / np.maximum(w @ b, 1e-9)
    return float(a.sum() / b.sum()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def r3(x: float) -> float:
    return round(float(x), 4)


def label_period(p: tuple[int, int]) -> str:
    return f"{p[0]}-{p[1]}"


def counts(c: Corpus, rng) -> dict[str, Any]:
    out: dict[str, Any] = {"songs": {}, "words": {}}
    groups = {"all": np.ones(len(c.songs), bool), **{p: c.place == p for p in ("bombay", *CITIES)}}
    X = c.matrix(c.vocab).tocsc()
    ys = np.arange(c.years.min(), c.years.max() + 1)
    for g, m in groups.items():
        out["songs"][g] = {int(y): int(n) for y, n in zip(ys, np.bincount(c.years[m] - ys[0], minlength=len(ys))) if n}
    for j, k in enumerate(c.vocab):
        rows = X[:, j].indices
        yrs = Counter(int(y) for y in c.years[rows])
        out["words"][k] = {"label": c.lab(k), "years": yrs, "films": len(set(c.film[rows])), "stop": k in c.stop,
                           "places": {p: n for p, n in Counter(c.place[rows]).items() if n >= MIN_SONGS}}
    return out


def _jsd(p: np.ndarray, q: np.ndarray) -> float:
    p, q = p / p.sum(), q / q.sum()
    m = (p + q) / 2
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(p > 0, p * np.log2(p / m), 0) + np.where(q > 0, q * np.log2(q / m), 0)
    return float(t.sum() / 2)


def turning(c: Corpus, rng, half: int = 4, draws: int = 200) -> list[dict[str, Any]]:
    """For each year y: distance between the words of the `half` years before y and from y on, against the same films
    shuffled between the two sides; and the same with only lyricists who wrote on both sides."""
    words = c.content[:1500]
    X = c.matrix(words)
    out = []
    for y in range(c.years.min() + half, 2020):
        row: dict[str, Any] = {"year": y}
        for name in ("all", "same_lyricists", "women_solos", "men_solos", "other_singers", "first_singers_same_size"):
            m = (c.years >= y - half) & (c.years < y + half)
            if name == "same_lyricists":
                both = set(c.lyr[m & (c.years < y)]) & set(c.lyr[m & (c.years >= y)]) - {""}
                m &= np.isin(c.lyr, list(both))
            elif name == "other_singers":     # songs none of the first run's singers sings: an independent repeat
                m &= c.fresh
            elif name == "first_singers_same_size":
                m &= ~c.fresh & (c.voice != "")
            elif name != "all":
                m &= c.voice == name.split("_")[0].replace("women", "woman").replace("men", "man")
            ix = np.flatnonzero(m)
            side = c.years[ix] >= y
            if min(side.sum(), (~side).sum()) < 120:
                continue
            if name == "first_singers_same_size":     # is a flat result for the others only a smaller sample?
                want = row.get("other_singers", {}).get("sides")
                if want:
                    got = [_shift(X, c.film, ix, side, want, rng) for _ in range(8)]
                    row[name] = {"z": round(float(np.mean([g[0] for g in got])), 1),
                                 "z_low": round(float(min(g[0] for g in got)), 1),
                                 "ratio": round(float(np.mean([g[1] for g in got])), 2)}
                continue
            fl = np.unique(c.film[ix], return_inverse=True)[1]
            nf = fl.max() + 1
            from scipy.sparse import csr_matrix
            F = csr_matrix((np.ones(len(ix)), (fl, np.arange(len(ix)))), shape=(nf, len(ix))) @ X[ix]
            fs = np.zeros(nf, bool)
            fs[fl[side]] = True
            tot = np.asarray(F.sum(0)).ravel()

            def dist(s: np.ndarray) -> float:
                a = np.asarray(F[s].sum(0)).ravel()
                return _jsd(a + .1, tot - a + .1)
            obs = dist(fs)
            null = np.array([dist(rng.permutation(fs)) for _ in range(draws)])
            row[name] = {"songs": int(len(ix)), "sides": [int((~side).sum()), int(side.sum())], "distance": r3(obs), "chance": r3(null.mean()),
                         "z": round(float((obs - null.mean()) / null.std()), 1)}
            if name == "all":
                na, nb = side.sum(), (~side).sum()
                a = np.asarray(X[ix[side]].sum(0)).ravel()
                b = np.asarray(X[ix[~side]].sum(0)).ravel()
                lo = np.log((a + .5) / (na - a + .5)) - np.log((b + .5) / (nb - b + .5))
                z = lo / np.sqrt(1 / (a + .5) + 1 / (b + .5))
                o = np.argsort(z)
                ok = lambda j: a[j] + b[j] >= 2 * MIN_SONGS
                row["in"] = [[c.lab(words[j]), round(float(z[j]), 1)] for j in o[::-1][:40] if ok(j)][:15]
                row["out"] = [[c.lab(words[j]), round(float(z[j]), 1)] for j in o[:40] if ok(j)][:15]
        if len(row) > 1:
            out.append(row)
    return out


def _shift(X, film: np.ndarray, ix: np.ndarray, side: np.ndarray, want: list[int], rng, draws: int = 50) -> tuple[float, float]:
    """The turning test on whole films drawn at random until each side has the wanted number of songs."""
    from scipy.sparse import csr_matrix

    take = []
    for s, n in ((False, want[0]), (True, want[1])):
        here = ix[side == s]
        order = rng.permutation(np.unique(film[here]))
        size = np.array([(film[here] == f).sum() for f in order])
        take.append(here[np.isin(film[here], order[:np.searchsorted(np.cumsum(size), n) + 1])])
    jx = np.concatenate(take)
    late = np.concatenate([np.zeros(len(take[0]), bool), np.ones(len(take[1]), bool)])
    fl = np.unique(film[jx], return_inverse=True)[1]
    F = csr_matrix((np.ones(len(jx)), (fl, np.arange(len(jx)))), shape=(fl.max() + 1, len(jx))) @ X[jx]
    fs = np.zeros(fl.max() + 1, bool)
    fs[fl[late]] = True
    tot = np.asarray(F.sum(0)).ravel()

    def dist(s: np.ndarray) -> float:
        a = np.asarray(F[s].sum(0)).ravel()
        return _jsd(a + .1, tot - a + .1)
    null = np.array([dist(rng.permutation(fs)) for _ in range(draws)])
    return (dist(fs) - null.mean()) / null.std(), dist(fs) / null.mean()


def _folds(film: np.ndarray, k: int, rng) -> np.ndarray:
    return rng.permutation(np.arange(film.max() + 1) % k)[film]


def dating(c: Corpus, rng) -> dict[str, Any]:
    """Ridge regression of the year on the words, each film predicted by a model that never saw it."""
    from sklearn.feature_extraction.text import TfidfTransformer
    from sklearn.linear_model import Ridge

    words = c.vocab[:6000]
    X = TfidfTransformer(sublinear_tf=True).fit_transform(c.matrix(words))
    m = np.flatnonzero((c.years >= 1940) & (c.years <= 1995))
    X, y, film, lyr = X[m], c.years[m].astype(float), c.film[m], c.lyr[m]
    pred = np.zeros(len(y))
    fold = _folds(film, 8, rng)
    for f in range(8):
        a = fold != f
        pred[~a] = Ridge(alpha=2.0).fit(X[a], y[a]).predict(X[~a])
    out: dict[str, Any] = {"songs": len(y), "error_years": r3(np.abs(pred - y).mean()),
                           "error_guessing_median": r3(np.abs(np.median(y) - y).mean()),
                           "correlation": r3(np.corrcoef(pred, y)[0, 1])}
    # whole lyricists held out: does the period show through a writer the model never read?
    names = [n for n, k in Counter(lyr).items() if n and k >= 60]
    gp = np.full(len(y), np.nan)
    for g in np.array_split(rng.permutation(names), 8):
        t = np.isin(lyr, g)
        if t.any():
            gp[t] = Ridge(alpha=2.0).fit(X[~t], y[~t]).predict(X[t])
    ok = ~np.isnan(gp)
    out["unseen_lyricists"] = {"songs": int(ok.sum()), "error_years": r3(np.abs(gp - y)[ok].mean()),
                               "correlation": r3(np.corrcoef(gp[ok], y[ok])[0, 1])}
    # ahead or behind: a held-out writer's predicted year against songs of the same years
    lead = np.full(len(y), np.nan)
    for n in names:
        for v in np.unique(y[lyr == n]):
            peers = ok & (lyr != n) & (np.abs(y - v) <= 1)
            if peers.sum() >= 20:
                lead[(lyr == n) & (y == v)] = gp[(lyr == n) & (y == v)] - gp[peers].mean()
    rows = []
    for n in names:
        t = (lyr == n) & ~np.isnan(lead)
        if t.sum() >= 60:
            mean, lo, hi = film_boot(np.unique(film[t], return_inverse=True)[1], lead[t], np.ones(t.sum()), 500, rng)
            rows.append({"lyricist": n, "songs": int(t.sum()), "median_year": int(np.median(y[t])),
                         "sounds_later_by": round(mean, 1), "range": [round(lo, 1), round(hi, 1)]})
    out["lyricists"] = sorted(rows, key=lambda r: -r["sounds_later_by"])
    model = Ridge(alpha=2.0).fit(X, y)
    o = np.argsort(model.coef_)
    out["late_words"] = [c.lab(words[j]) for j in o[::-1][:60]]
    out["early_words"] = [c.lab(words[j]) for j in o[:60]]
    return out


def drivers(c: Corpus, rng, top: int = 160) -> dict[str, Any]:
    """How much worse a word is predicted (log loss on unseen films) when one kind of fact is left out of the model."""
    from scipy.sparse import hstack
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import OneHotEncoder

    m = np.flatnonzero((c.years >= 1945) & (c.years <= 1985) & (c.lyr != "") & (c.comp != "") & (c.voice != ""))
    def rare(a, k=40):
        n = Counter(a)
        return np.array([v if n[v] >= k else "other" for v in a])
    enc = lambda a: OneHotEncoder().fit_transform(np.asarray(a).reshape(-1, 1))
    yrs = c.years[m]
    knots = np.stack([np.maximum(0, 1 - np.abs(yrs - k) / 5) for k in range(1945, 1986, 5)], 1)
    from scipy.sparse import csr_matrix
    blocks = {"year": csr_matrix(knots), "lyricist": enc(rare(c.lyr[m])), "composer": enc(rare(c.comp[m])),
              "city": enc(rare(c.place[m])), "genre": enc(rare(c.genre[m])), "voice": enc(c.voice[m])}
    n = len(m)
    words = [k for k in c.content if c.df[k] >= 150][:top]
    Y = c.matrix(words)[m].toarray()
    fold = _folds(np.unique(c.film[m], return_inverse=True)[1], 5, rng)
    out = []
    def loss(names, y):
        if not names:
            t = 0.0
            for f in range(5):
                p = np.clip(y[fold != f].mean(), 1e-4, 1)
                v = y[fold == f]
                t -= (v * np.log(p) + (1 - v) * np.log(1 - p)).sum()
            return t / n
        X = hstack([blocks[b] for b in names]).tocsr()
        t = 0.0
        for f in range(5):
            a = fold != f
            p = np.clip(LogisticRegression(C=.3, max_iter=300).fit(X[a], y[a]).predict_proba(X[~a])[:, 1], 1e-4, 1 - 1e-4)
            v = y[~a]
            t -= (v * np.log(p) + (1 - v) * np.log(1 - p)).sum()
        return t / n
    allb = list(blocks)
    for j, k in enumerate(words):
        y = Y[:, j]
        if y.sum() < 80:
            continue
        null, full = loss([], y), loss(allb, y)
        out.append({"word": c.lab(k), "songs": int(y.sum()), "explained": r3(1 - full / null),
                    "alone": {b: r3(1 - loss([b], y) / null) for b in allb},
                    "only": {b: r3((loss([x for x in allb if x != b], y) - full) / null) for b in allb}})
    return {"songs": n, "words": out,
            "mean_alone": {b: r3(np.mean([w["alone"][b] for w in out])) for b in allb},
            "mean_only": {b: r3(np.mean([w["only"][b] for w in out])) for b in allb},
            "groups": {b: int(x.shape[1]) for b, x in blocks.items()}}


def turnover(c: Corpus, rng) -> list[dict[str, Any]]:
    """Change of a word's share between two periods = lyricists of both periods changing (within) + their share of the
    songs shifting (mix) + newcomers replacing leavers (exchange)."""
    pairs = [((1945, 1952), (1955, 1962)), ((1955, 1962), (1966, 1973)), ((1964, 1971), (1974, 1983)),
             ((1976, 1985), (1990, 1999)), ((1990, 1999), (2005, 2016))]
    words = [k for k in c.content if c.df[k] >= 80]
    X = c.matrix(words).tocsr()
    out = []
    for a, b in pairs:
        ma = (c.years >= a[0]) & (c.years <= a[1]) & (c.lyr != "")
        mb = (c.years >= b[0]) & (c.years <= b[1]) & (c.lyr != "")
        na, nb = Counter(c.lyr[ma]), Counter(c.lyr[mb])
        both = [l for l in na if na[l] >= 10 and nb[l] >= 10]
        if ma.sum() < 300 or mb.sum() < 300 or not both:
            continue
        rate = lambda m: np.asarray(X[m].mean(0)).ravel()
        A, B = rate(ma), rate(mb)
        ba, bb = ma & np.isin(c.lyr, both), mb & np.isin(c.lyr, both)
        SA, SB = ba.sum(), bb.sum()
        inner = sum((na[l] / SA + nb[l] / SB) / 2 * (rate(mb & (c.lyr == l)) - rate(ma & (c.lyr == l))) for l in both)
        stay = (SA / ma.sum() + SB / mb.sum()) / 2
        within = stay * inner      # what the stayers' own change adds to the change of all songs
        inside = rate(bb) - rate(ba)
        d = B - A
        se = np.sqrt(A * (1 - A) / ma.sum() + B * (1 - B) / mb.sum()) + 1e-9
        o = np.argsort(-np.abs(d / se))[:60]
        out.append({"from": a, "to": b, "songs": [int(ma.sum()), int(mb.sum())], "stayers": len(both),
                    "stayers_share": r3(stay),
                    "within_share_of_change": r3(np.sum(np.sign(d[o]) * within[o]) / np.sum(np.abs(d[o]))),
                    "stayers_change_against_all": r3(np.sum(np.sign(d[o]) * inner[o]) / np.sum(np.abs(d[o]))),
                    "words": [{"word": c.lab(words[j]), "before": r3(A[j]), "after": r3(B[j]), "z": round(float(d[j] / se[j]), 1),
                               "same_writers_changed": r3(within[j]), "same_writers_total": r3(inside[j])} for j in o]})
    return out


def themes(c: Corpus, rng, k: int = 26) -> dict[str, Any]:
    from sklearn.decomposition import NMF
    from sklearn.feature_extraction.text import TfidfTransformer

    words = [w for w in c.content if c.df[w] >= 25 and c.df[w] < len(c.songs) * .3][:3000]
    X = TfidfTransformer().fit_transform(c.matrix(words))
    fits = []
    for s in range(3):
        nm = NMF(k, init="nndsvda" if s == 0 else "random", random_state=s, max_iter=400)
        W = nm.fit_transform(X)
        fits.append((W, nm.components_))
    W, H = fits[0]
    unit = lambda M: M / np.maximum(np.linalg.norm(M, axis=1, keepdims=True), 1e-12)
    stable = np.min([np.max(unit(H) @ unit(h).T, axis=1) for _, h in fits[1:]], axis=0)
    share = W * np.linalg.norm(H, axis=1)
    share = share / np.maximum(share.sum(1, keepdims=True), 1e-12)     # each song's words split over the themes
    out = []
    masks = {f"period {label_period(p)}": (c.years >= p[0]) & (c.years <= p[1]) for p in PERIODS}
    era = (c.years >= 1948) & (c.years <= 1985)
    masks |= {f"place {p}": era & (c.place == p) for p in ("bombay", *CITIES)}
    masks |= {f"voice {v}": era & (c.voice == v) for v in ("man", "woman", "both")}
    for l, n in Counter(c.lyr[era]).most_common(24):
        if l and n >= 80:
            masks[f"lyricist {l}"] = era & (c.lyr == l)
    for t in range(k):
        row = {"words": [c.lab(words[j]) for j in np.argsort(-H[t])[:16]], "stable": r3(stable[t]), "share": r3(share[:, t].mean())}
        row["by"] = {g: [r3(v) for v in film_boot(np.unique(c.film[m], return_inverse=True)[1], share[m, t], np.ones(m.sum()), 200, rng)]
                     for g, m in masks.items() if m.sum() >= 80}
        yr = {}
        for y in range(int(c.years.min()), 2021):
            m = np.abs(c.years - y) <= 1
            if m.sum() >= 60:
                yr[y] = r3(share[m, t].mean())
        row["years"] = yr
        out.append(row)
    return {"songs": len(c.songs), "groups": {g: int(m.sum()) for g, m in masks.items()}, "themes": out}


def meaning(c: Corpus, rng, draws: int = 60) -> dict[str, Any]:
    """Company: other words within the same or the next line. A pair counts once per song."""
    from scipy.sparse import csr_matrix

    words = [k for k in c.content if c.df[k] >= 40][:1400]
    ix = {k: i for i, k in enumerate(words)}
    V = len(words)
    pr, pc = [], []        # song, pair code
    for i, s in enumerate(c.songs):
        L = [{ix[k] for k in ln if k in ix} for ln in s["w"]]
        pairs = set()
        for a, ln in enumerate(L):
            near = ln | (L[a + 1] if a + 1 < len(L) else set())
            pairs |= {(min(u, v), max(u, v)) for u in ln for v in near if u != v}
        for u, v in pairs:
            pr.append(i)
            pc.append(u * V + v)
    codes, inv = np.unique(np.array(pc), return_inverse=True)
    n_all = np.bincount(inv)
    keep = np.flatnonzero(n_all >= 4)
    remap = np.full(len(codes), -1)
    remap[keep] = np.arange(len(keep))
    sel = remap[inv] >= 0
    P = csr_matrix((np.ones(sel.sum()), (np.array(pr)[sel], remap[inv][sel])), shape=(len(c.songs), len(keep)))
    pu, pv = codes[keep] // V, codes[keep] % V
    X = c.matrix(words)
    out: dict[str, Any] = {"eras": {}, "company": {}, "changed": []}

    def assoc(rows: np.ndarray):
        n = len(rows)
        pair = np.asarray(P[rows].sum(0)).ravel()
        f = np.asarray(X[rows].sum(0)).ravel()
        e = f[pu] * f[pv] / n
        return pair, f, np.maximum(0, np.log((pair + .5) / (e + .5))) * (pair >= 2)
    def table(rows):
        pair, f, a = assoc(rows)
        M = csr_matrix((np.r_[a, a], (np.r_[pu, pv], np.r_[pv, pu])), shape=(V, V))
        return pair, f, M
    def cos(M, N):
        num = np.asarray(M.multiply(N).sum(1)).ravel()
        d = np.sqrt(np.asarray(M.multiply(M).sum(1)).ravel() * np.asarray(N.multiply(N).sum(1)).ravel())
        return 1 - num / np.maximum(d, 1e-9)
    era_rows = {}
    for e in ERAS:
        rows = np.flatnonzero((c.years >= e[0]) & (c.years <= e[1]))
        if len(rows) >= 500:
            era_rows[label_period(e)] = rows
    probe = [k for k in words if c.df[k] >= 150][:260]
    comp: dict[str, dict] = defaultdict(dict)
    for name, rows in era_rows.items():
        out["eras"][name] = len(rows)
        pair, f, M = table(rows)
        near: dict[int, list] = defaultdict(list)
        n = len(rows)
        for q in np.flatnonzero(pair >= MIN_SONGS):
            u, v = int(pu[q]), int(pv[q])
            e = f[u] * f[v] / n
            z = (pair[q] - e) / math.sqrt(e)
            if z > 2:
                near[u].append((z, v, int(pair[q])))
                near[v].append((z, u, int(pair[q])))
        for k in probe:
            i = ix[k]
            comp[c.lab(k)][name] = {"songs": int(f[i]), "with": [[c.lab(words[v]), m, round(z, 1)]
                                                                 for z, v, m in sorted(near[i], reverse=True)[:14]]}
    out["company"] = comp
    names = list(era_rows)
    for a, b in zip(names, names[2:]):
        ra, rb = era_rows[a], era_rows[b]
        size = min(len(ra), len(rb))
        ra, rb = (rng.choice(r, size, replace=False) for r in (ra, rb))
        _, fa, Ma = table(ra)
        _, fb, Mb = table(rb)
        obs = cos(Ma, Mb)
        both = np.r_[ra, rb]
        fl = np.unique(c.film[both], return_inverse=True)[1]
        nul = []
        for _ in range(draws):
            s = (rng.random(fl.max() + 1) < .5)[fl]
            nul.append(cos(table(both[s])[2], table(both[~s])[2]))
        nul = np.array(nul)
        z = (obs - nul.mean(0)) / np.maximum(nul.std(0), 1e-6)
        ok = np.flatnonzero((fa >= 40) & (fb >= 40))
        out["changed"].append({"from": a, "to": b, "tested": len(ok), "songs_each": size,
                               "beyond_3": int((z[ok] > 3).sum()),
                               "words": [{"word": c.lab(words[j]), "z": round(float(z[j]), 1), "songs": [int(fa[j]), int(fb[j])]}
                                         for j in ok[np.argsort(-z[ok])][:50]],
                               "steady": [c.lab(words[j]) for j in ok[np.argsort(z[ok])][:25]]})
    return out


def voice(c: Corpus, rng) -> dict[str, Any]:
    out: dict[str, Any] = {"words": {}, "grammar": {}}
    words = [k for k in c.vocab if c.df[k] >= 60]
    X = c.matrix(words)
    for p in [(1945, 1960), (1961, 1972), (1973, 1985), (1986, 1999), (2000, 2030)]:
        era = (c.years >= p[0]) & (c.years <= p[1])
        a, b = era & (c.voice == "woman"), era & (c.voice == "man")
        if min(a.sum(), b.sum()) < 200:
            continue
        # compared within lyricist: a word counts as a woman's only if the same writers give it to women
        n1, n0 = np.zeros(len(words)), np.zeros(len(words))
        var = np.zeros(len(words))
        for l in set(c.lyr[a]) & set(c.lyr[b]):
            wa, wb = a & (c.lyr == l), b & (c.lyr == l)
            na, nb = wa.sum(), wb.sum()
            if min(na, nb) < 5:
                continue
            xa, xb = (np.asarray(X[m].sum(0)).ravel() for m in (wa, wb))
            t = xa + xb
            n1 += xa
            n0 += t * na / (na + nb)
            var += t * (na + nb - t) * na * nb / ((na + nb) ** 2 * max(na + nb - 1, 1))
        z = (n1 - n0) / np.sqrt(np.maximum(var, 1e-9))
        pick = lambda o: [[c.lab(words[j]), round(float(z[j]), 1), r3(X[a][:, j].mean()), r3(X[b][:, j].mean())] for j in o]
        o = np.argsort(z)
        out["words"][label_period(p)] = {"songs": [int(a.sum()), int(b.sum())], "women": pick(o[::-1][:45]), "men": pick(o[:45])}
    K = lambda s: {lw.key(w) for w in s.split()}
    forms = {"tu": K("tu tujhe tujhko tera teri tere tujhse"), "tum": K("tum tumhe tumhen tumko tumhara tumhari tumhare tumse"),
             "aap": K("aap aapka aapki aapke aapko aapse"), "main": K("main mujhe mujhko mera meri mere mujhse maine"),
             "ham": K("ham hum hamen hamko humko hamara hamari hamare hamse humse"),
             "question": K("kya kyun kyon kaun kahan kaise kab kisne"), "negation": K("na nahin nahi mat"),
             "past": K("tha thi the thin"), "if": K("agar gar jo"), "yaad": K("yaad yaaden yaadon")}
    tests = {n: (lambda t, s=s: bool(t & s)) for n, s in forms.items()}
    tests["future"] = lambda t: any(k.endswith(("unga", "ungi", "ega", "egi", "enge", "engi")) for k in t)
    F = {n: np.array([f(t) for t in c.sets], float) for n, f in tests.items()}
    for g, m0 in {"all": np.ones(len(c.songs), bool), "woman": c.voice == "woman", "man": c.voice == "man", "both": c.voice == "both"}.items():
        rows = {}
        for p in PERIODS:
            m = m0 & (c.years >= p[0]) & (c.years <= p[1])
            if m.sum() >= 80:
                rows[label_period(p)] = {"songs": int(m.sum()), **{n: [r3(v) for v in film_boot(
                    np.unique(c.film[m], return_inverse=True)[1], x[m], np.ones(m.sum()), 200, rng)] for n, x in F.items()}}
        out["grammar"][g] = rows
    return out


def form(c: Corpus, rng) -> dict[str, Any]:
    stat = defaultdict(list)
    english = {lw.key(w) for w in "love you baby darling my i am the is and world girl boy come dance party night heart sorry hello yes disco rock music life time good please".split()} - {"i", "is"} - c.stop
    for s in c.songs:
        toks = [k for ln in s["w"] for k in ln]
        uniq = {tuple(ln) for ln in s["w"]}
        stat["words"].append(len(toks))
        stat["different_words"].append(len(set(toks)))
        stat["repeated_lines"].append(1 - len(uniq) / len(s["w"]))
        stat["words_per_line"].append(len(toks) / len(s["w"]))
        seg = toks[:80]
        stat["variety_first_80"].append(len(set(seg)) / 80 if len(toks) >= 80 else np.nan)
        stat["english_song"].append(len(english & set(toks)) >= 2)
        nb = [(a[-1][-2:] == b[-1][-2:]) for a, b in zip(s["w"], s["w"][1:]) if a != b]
        stat["rhymed_neighbours"].append(np.mean(nb) if nb else np.nan)
    A = {k: np.array(v, float) for k, v in stat.items()}
    out: dict[str, Any] = {"periods": {}, "lyricists": {}}
    def rowof(m):
        r = {"songs": int(m.sum())}
        for k, v in A.items():
            q = m & ~np.isnan(v)
            if q.sum() >= 40:
                r[k] = [r3(x) for x in film_boot(np.unique(c.film[q], return_inverse=True)[1], v[q], np.ones(q.sum()), 200, rng)]
        return r
    for p in PERIODS:
        m = (c.years >= p[0]) & (c.years <= p[1])
        if m.sum() >= 80:
            out["periods"][label_period(p)] = rowof(m)
    for l, n in Counter(c.lyr[c.lyr != ""]).most_common(25):
        if n >= 80:
            out["lyricists"][l] = {**rowof(c.lyr == l), "median_year": int(np.median(c.years[c.lyr == l]))}
    return out


def cities(c: Corpus, rng, draws: int = 300) -> dict[str, Any]:
    """Each city's songs against Bombay songs of the same lyricist within three years (weights sum to the city's songs)."""
    words = [k for k in c.vocab if c.df[k] >= 30]
    X = c.matrix(words).tocsr()
    out = {}
    for city in CITIES:
        for how in ("same lyricist", "same years", "same lyricist and voice, no religious films", "placebo"):
            strict = how.startswith("same lyricist and")
            secular = ~np.isin(c.genre, ["film-mythological", "film-devotional"])
            here = c.place == city
            if how == "placebo":     # Bombay films drawn at random stand in for the city's
                pool = np.unique(c.film[(c.place == "bombay") & (c.years >= 1955) & (c.years <= 1985)])
                size = len(np.unique(c.film[here]))
                here = np.isin(c.film, rng.choice(pool, min(size, len(pool) // 3), replace=False))
            ci = np.flatnonzero(here & (secular | (not strict)) & (c.years <= 1985) & ((c.lyr != "") | (how == "same years")))
            w = np.zeros(len(c.songs))
            used = []
            for i in ci:
                m = (c.place == "bombay") & ~here & (np.abs(c.years - c.years[i]) <= 3)
                if strict:
                    m &= secular & (c.voice == c.voice[i])
                if how != "same years":
                    m &= c.lyr == c.lyr[i]
                n = m.sum()
                if n >= 5:
                    w[m] += 1 / n
                    used.append(i)
            if len(used) < 80:
                continue
            used = np.array(used)
            N = len(used)
            bi = np.flatnonzero(w)
            fa = np.unique(c.film[used], return_inverse=True)[1]
            fb = np.unique(c.film[bi], return_inverse=True)[1]
            from scipy.sparse import csr_matrix
            A = csr_matrix((np.ones(N), (fa, np.arange(N))), shape=(fa.max() + 1, N)) @ X[used]
            B = csr_matrix((w[bi], (fb, np.arange(len(bi)))), shape=(fb.max() + 1, len(bi))) @ X[bi]
            sa, sb = np.bincount(fa).astype(float), np.bincount(fb, w[bi])
            a, b = np.asarray(A.sum(0)).ravel() / N, np.asarray(B.sum(0)).ravel() / N
            bs = []
            for _ in range(draws):
                u = rng.multinomial(len(sa), np.full(len(sa), 1 / len(sa)))
                v = rng.multinomial(len(sb), np.full(len(sb), 1 / len(sb)))
                bs.append((A.T @ u) / (sa @ u) - (B.T @ v) / (sb @ v))
            sd = np.std(bs, 0)
            fl = np.asarray((A > 0).sum(0)).ravel()
            z = (a - b) / np.maximum(sd, .5 / N)
            ok = np.array([k not in c.stop for k in words]) & ((fl >= 5) & (a * N >= MIN_SONGS) | (b * N >= MIN_SONGS))
            o = [j for j in np.argsort(-z) if ok[j]]
            row = lambda j: [c.lab(words[j]), round(float(z[j]), 1), r3(a[j]), r3(b[j])]
            out[f"{city}, {how}"] = {"songs": N, "films": int(fa.max() + 1), "more": [row(j) for j in o[:40]],
                                     "less": [row(j) for j in o[::-1][:40]], "tested": len(o),
                                     "beyond_3": int(sum(abs(z[j]) > 3 for j in o))}
    return out


TRACK = """dil duniya jawani barbad yaad kismat mohabbat ulfat ishq husn khuda bhagwan prabhu julf mehfil wafa jaam sanam piya sajan saiya jiya
balam gori jadu diwana badan baho ang jism sanso hotho pyas chand chandani taro chanda raat yaar yari dost dosti bhai ladki gadi paisa kam
sathi jivan zindagi maa watan desh insan dharti pyar prem preet maut gam dard khushi aansu naina najar ghar love shahar waqt pal rab
maula allah baby jaan tanha sapna sapne ishqa"""


def tracks(c: Corpus, rng) -> dict[str, Any]:
    """Share of songs using each tracked word, by period, for women's solos, men's solos and all songs, and with every
    period given the same mix of voices."""
    words = [k for k in dict.fromkeys(lw.key(w) for w in TRACK.split()) if k in set(c.vocab)]
    X = c.matrix(words).tocsr()
    voices = ("woman", "man", "both")
    mix = np.array([(c.voice == v).sum() for v in voices], float)
    mix /= mix.sum()
    out: dict[str, Any] = {"songs": {}, "words": defaultdict(dict)}
    for p in PERIODS:
        m = (c.years >= p[0]) & (c.years <= p[1])
        n = [int((m & (c.voice == v)).sum()) for v in voices]
        if min(n) < 80:
            continue
        lab = label_period(p)
        out["songs"][lab] = dict(zip(voices, n)) | {"all": int(m.sum())}
        by = [np.asarray(X[m & (c.voice == v)].mean(0)).ravel() for v in voices]
        al = np.asarray(X[m].mean(0)).ravel()
        for j, k in enumerate(words):
            out["words"][c.lab(k)][lab] = {"all": r3(al[j]), "same_mix": r3(sum(w * b[j] for w, b in zip(mix, by))),
                                           "woman": r3(by[0][j]), "man": r3(by[1][j])}
        f = m & c.fresh
        if f.sum() >= 80:
            out["songs"][lab]["other_singers"] = int(f.sum())
            for j, k in enumerate(words):
                out["words"][c.lab(k)][lab]["other_singers"] = r3(X[f][:, j].mean())
    return out


ANALYSES = {f.__name__: f for f in (counts, turning, dating, drivers, turnover, themes, meaning, voice, form, cities, tracks)}


def analyse(args) -> None:
    c = Corpus(args.corpus)
    out = json.loads(args.out.read_text("utf-8")) if args.out.is_file() else {}
    out["corpus"] = {"songs": len(c.songs), "films": int(c.film.max() + 1), "vocabulary": len(c.vocab), "min_songs": MIN_SONGS,
                     "years": Counter(int(y) for y in c.years), "places": Counter(map(str, c.place)),
                     "voices": Counter(map(str, c.voice)), "canons": Counter(s["c"] for s in c.songs),
                     "lyricists": {k: n for k, n in Counter(map(str, c.lyr)).most_common(60)}}
    for n in args.only.split(",") if args.only else ANALYSES:
        t = time.time()
        out[n] = ANALYSES[n](c, np.random.default_rng(SEED))
        print(f"{n}: {time.time() - t:.0f}s", file=sys.stderr, flush=True)
        args.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"),
                                       default=lambda x: x.item() if hasattr(x, "item") else str(x)), "utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    e = sub.add_parser("extract")
    e.add_argument("--pack", action="append", required=True)
    e.add_argument("--site", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True, help="a private, git-ignored file")
    a = sub.add_parser("analyse")
    a.add_argument("--corpus", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--only", default="", help="comma-separated analyses (default: all)")
    args = ap.parse_args()
    {"extract": extract, "analyse": analyse}[args.step](args)


if __name__ == "__main__":
    main()
