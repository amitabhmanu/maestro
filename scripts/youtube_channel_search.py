"""One-off: find YouTube channels for canons that have none (24 Dec 2026, Amitabh's choice).

The core `youtube` extractor never searches. This helper is separate and run by hand: one
`search.list` call (type=channel, 100 quota units) per maestro, on the pack's `identity.name`.
A channel is accepted only when its title, folded, equals one of the maestro's names
(`identity.name` and `variants`) or that name + " - Topic" (YouTube's auto-generated artist channel).
Everything else is listed for review, never guessed. Answers are cached in
`<data dir>/youtube-search/<slug>.json`, so a rerun costs nothing.

    uv run python scripts/youtube_channel_search.py --out FILE [--max-units 4000] SLUG ...

FILE gets {slug: {accepted: [{id, title}], review: [{id, title, description}]}}.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from youtube_labels import Api  # noqa: E402

from maestro import config  # noqa: E402
from maestro.pack import load_pack  # noqa: E402
from maestro.resolve import fold  # noqa: E402

SEARCH_UNITS = 100


def names_of(ident: dict) -> set[str]:
    return {fold(n) for n in [ident["name"], *ident.get("variants", [])]} - {""}


def judge(items: list[dict], names: set[str]) -> dict:
    accepted, review = [], []
    for it in items:
        sn = it.get("snippet", {})
        cid = it.get("id", {}).get("channelId") or sn.get("channelId")
        title = sn.get("channelTitle") or sn.get("title") or ""
        f = fold(title)
        base = f[: -len(" topic")].rstrip(" -") if f.endswith(" topic") else f
        row = {"id": cid, "title": title}
        if cid and base in names:
            accepted.append(row)
        elif cid:
            review.append({**row, "description": (sn.get("description") or "")[:160]})
    return {"accepted": accepted, "review": review}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("slugs", nargs="+")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--max-units", type=int, default=4000)
    args = p.parse_args(argv)
    cache = config.data_dir() / "youtube-search"
    cache.mkdir(parents=True, exist_ok=True)
    api = Api(config.setting("YOUTUBE_API_KEY"), 10**6, dry=False)  # units are counted here, not by calls
    out = json.loads(args.out.read_text(encoding="utf-8")) if args.out.exists() else {}
    spent = 0
    for slug in args.slugs:
        ident = load_pack(f"maestros/{slug}").data["identity"]
        f = cache / f"{slug}.json"
        if f.exists():
            data = json.loads(f.read_text(encoding="utf-8"))
        else:
            if spent + SEARCH_UNITS > args.max_units:
                raise SystemExit(f"stopped before {slug}: --max-units {args.max_units}")
            q = urllib.parse.quote(ident["name"])
            data = json.loads(api.get("https://www.googleapis.com/youtube/v3/search?part=snippet&type=channel"
                                      f"&maxResults=25&q={q}"))
            f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            spent += SEARCH_UNITS
        out[slug] = {"query": ident["name"], **judge(data.get("items", []), names_of(ident))}
        print(slug, [a["title"] for a in out[slug]["accepted"]] or "-> review", flush=True)
        # Only YouTube's own "- Topic" artist channels are read: same-name channels of other people
        # (fans, compilers) stay in review. A Topic channel has no uploads playlist; its releases
        # are its playlists (one unit a page of 50), read later as ordinary playlists.
        topics = [a for a in out[slug]["accepted"] if a["title"].strip().lower().endswith("topic")]
        out[slug]["review"] += [a for a in out[slug]["accepted"] if a not in topics]
        out[slug]["accepted"] = topics
        for a in topics:
            pf = cache / f"playlists-{a['id']}.json"
            if pf.exists():
                a["playlists"] = json.loads(pf.read_text(encoding="utf-8"))
                continue
            pls, token = [], None
            while True:
                url = ("https://www.googleapis.com/youtube/v3/playlists?part=snippet,contentDetails&maxResults=50"
                       f"&channelId={a['id']}" + (f"&pageToken={token}" if token else ""))
                if spent + 1 > args.max_units:
                    raise SystemExit(f"stopped in {slug}: --max-units {args.max_units}")
                data = json.loads(api.get(url))
                spent += 1
                pls += [{"id": i["id"], "title": i["snippet"].get("title", ""),
                         "items": i.get("contentDetails", {}).get("itemCount", 0)} for i in data.get("items", [])]
                token = data.get("nextPageToken")
                if not token:
                    break
            pf.write_text(json.dumps(pls, ensure_ascii=False, indent=1), encoding="utf-8")
            a["playlists"] = pls
    args.out.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"quota units spent: {spent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
