"""Read the songs of YouTube "- Topic" artist channels by channel-limited search (24 Dec 2026).

Amitabh chose this for the world canons with no official channel. A Topic channel (YouTube's own
auto-generated artist channel of label art tracks) has no uploads playlist the API can read, so
its videos are listed with `search.list?channelId=...&type=video` (100 quota units a page of 50).
The core `youtube` extractor never searches; this helper is separate and run by hand (or by
`scripts/youtube_topic_search.ps1`, which waits for the quota to reset and resumes).

Input: `<data dir>/gaps/youtube-topic-channels.json` (from `youtube_channel_search.py`).
State, all append-only, under `<data dir>/gaps/topic/`:
- `units.tsv`: quota day (Pacific, UTC-8), canon, channel, units, what;
- `progress.tsv`: canon, channel, page number, next page token (or DONE);
- `pages/<channel>-<n>.json`: each search page as YouTube sent it.
After each search page, one `videos.list` call (1 unit) fetches those videos and the page is
imported into the canon's store with the `youtube` extractor (`import_page`), which keeps a video
only when it is a song whose art-track line ("Title · Artist") or title names the maestro, and
matches it to a canon song by folded title.

    uv run python scripts/youtube_topic_search.py [--daily-cap 8000] [--min-subs 100] [SLUG ...]

Exit code 0: every channel is done. 3: the day's cap (or YouTube's quota) is reached; run again
after the reset (13:30 IST).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from youtube_labels import Api  # noqa: E402

from maestro import config  # noqa: E402
from maestro.crawl.runner import import_page  # noqa: E402
from maestro.extractors.youtube import videos_url  # noqa: E402
from maestro.pack import load_pack  # noqa: E402
from maestro.store import Store  # noqa: E402

SEARCH, VIDEOS = 100, 1
PT = timezone(timedelta(hours=-8))  # YouTube's quota day (Pacific; winter offset)


def quota_day() -> str:
    return datetime.now(PT).date().isoformat()


class Ledger:
    def __init__(self, root: Path):
        self.root = root
        (root / "pages").mkdir(parents=True, exist_ok=True)
        self.units_f, self.prog_f = root / "units.tsv", root / "progress.tsv"

    def _rows(self, f: Path) -> list[list[str]]:
        if not f.exists():
            return []
        with f.open(encoding="utf-8", newline="") as fh:
            return [r for r in csv.reader(fh, delimiter="\t") if r]

    def _add(self, f: Path, row: list) -> None:
        with f.open("a", encoding="utf-8", newline="") as fh:
            csv.writer(fh, delimiter="\t").writerow(row)

    def spent_today(self) -> int:
        day = quota_day()
        return sum(int(r[3]) for r in self._rows(self.units_f) if r[0] == day)

    def spend(self, slug: str, channel: str, units: int, what: str) -> None:
        self._add(self.units_f, [quota_day(), slug, channel, units, what])

    def state(self, channel: str) -> tuple[int, str | None, bool]:
        """(pages read, next token, done) for a channel."""
        rows = [r for r in self._rows(self.prog_f) if r[1] == channel]
        if not rows:
            return 0, None, False
        last = rows[-1]
        return int(last[2]), (None if last[3] in ("", "DONE") else last[3]), last[3] == "DONE"

    def progress(self, slug: str, channel: str, n: int, token: str | None) -> None:
        self._add(self.prog_f, [slug, channel, n, token or "DONE"])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("slugs", nargs="*", help="canons (default: every canon in the channel file)")
    p.add_argument("--daily-cap", type=int, default=8000, help="units this helper may use per quota day")
    p.add_argument("--min-subs", type=int, default=100,
                   help="skip a canon's extra Topic channels with fewer subscribers (its largest is always read)")
    args = p.parse_args(argv)
    gaps = config.data_dir() / "gaps"
    channels = json.loads((gaps / "youtube-topic-channels.json").read_text(encoding="utf-8"))["canons"]
    led = Ledger(gaps / "topic")
    api = Api(config.setting("YOUTUBE_API_KEY"), 10**9, dry=False)
    raw_root = None
    for slug in args.slugs or list(channels):
        chans = sorted(channels.get(slug, []), key=lambda c: -int(c.get("subs", 0)))
        chans = [c for i, c in enumerate(chans) if i == 0 or int(c.get("subs", 0)) >= args.min_subs]
        if not chans:
            continue
        pack = load_pack(f"maestros/{slug}")
        store = Store.connect(config.dsn_for(pack.slug, None), pack)
        raw_root = config.raw_dir(pack.slug)
        for ch in chans:
            cid = ch["id"]
            n, token, done = led.state(cid)
            while not done:
                if led.spent_today() + SEARCH + VIDEOS > args.daily_cap:
                    print(f"daily cap {args.daily_cap} reached ({quota_day()}); resume after the reset", flush=True)
                    store.close()
                    return 3
                url = ("https://www.googleapis.com/youtube/v3/search?part=snippet&type=video&maxResults=50"
                       f"&order=date&channelId={cid}" + (f"&pageToken={token}" if token else ""))
                try:
                    data = json.loads(api.get(url))
                except SystemExit as e:  # quota exhausted (other users of the key)
                    print(e, flush=True)
                    store.close()
                    return 3
                except urllib.error.HTTPError as e:
                    print(f"{slug} {cid}: HTTP {e.code}; channel left for later", flush=True)
                    break
                led.spend(slug, cid, SEARCH, "search")
                n += 1
                (led.root / "pages" / f"{cid}-{n}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                ids = [i["id"]["videoId"] for i in data.get("items", []) if i.get("id", {}).get("videoId")]
                if ids:
                    body = api.get(videos_url(ids))
                    led.spend(slug, cid, VIDEOS, "videos")
                    with tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False) as tf:
                        tf.write(body)
                    try:
                        import_page(store, "youtube", videos_url(ids), Path(tf.name), raw_root)
                        store.conn.commit()
                    finally:
                        Path(tf.name).unlink(missing_ok=True)
                token = data.get("nextPageToken")
                if not ids:
                    token = None
                led.progress(slug, cid, n, token)
                done = token is None
                print(f"{slug} {ch['title']}: page {n}, {len(ids)} videos, {led.spent_today()} units today", flush=True)
        store.close()
    print("all channels done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
