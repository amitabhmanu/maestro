"""Polite HTTP fetcher with a per-domain rate limit, robots.txt checks and a raw page cache."""

from __future__ import annotations

import time
import urllib.error
import urllib.request
import urllib.robotparser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import quote, quote_plus, urlencode, urlsplit

from maestro.rawstore import RawStore

USER_AGENT = "maestro-crawler/0.1 (+https://github.com/amitabhmanu/maestro)"


class Disallowed(Exception):
    """robots.txt forbids this URL for our user agent."""


@dataclass
class Page:
    url: str
    status: int
    body: bytes
    sha256: str
    path: Path

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


def _api_sources(pack_data: dict):
    for src in pack_data.get("sources", []):
        if src.get("access") == "api" and src.get("url"):
            yield urlsplit(src["url"]).netloc, src


def _token(src: dict) -> str | None:
    from maestro import config

    auth = src.get("api_auth")
    return config.setting(auth["env"]) if auth else None


def api_hosts(pack_data: dict) -> dict[str, float]:
    """Hosts of the pack's `access: api` sources, with their request rate (`api_rps`, default the crawl
    rate; `api_auth.rps` when the source's token is set)."""
    out = {}
    for host, src in _api_sources(pack_data):
        rps = src.get("api_rps", pack_data["budget"]["per_domain_rps"])
        if _token(src) and src["api_auth"].get("rps"):
            rps = src["api_auth"]["rps"]
        out[host] = rps
    return out


def api_headers(pack_data: dict) -> dict[str, dict[str, str]]:
    """Request credentials per API host: the token named by a source's `api_auth.env` (from the
    environment or `.env`), formatted by `api_auth.format`. Hosts without a token get none.

    An API that takes its key in the query string (`api_auth.param`, e.g. Last.fm's `api_key`) gets an
    entry whose name starts with "?": the fetcher adds it to the request URL only, so the key is never
    part of a stored page URL or job."""
    out = {}
    for host, src in _api_sources(pack_data):
        token = _token(src)
        if token:
            auth = src["api_auth"]
            value = auth.get("format", "{token}" if auth.get("param") else "Bearer {token}").format(token=token)
            name = "?" + auth["param"] if auth.get("param") else auth.get("header", "Authorization")
            out[host] = {name: value}
    return out


class Fetcher:
    """Fetches pages no faster than `rps` per domain and stores every body in `cache_dir`.

    The cache is the private data layer (git-ignored): extractors can be re-run over it without
    hitting the site again.
    """

    def __init__(
        self,
        cache_dir: Path,
        rps: float,
        *,
        user_agent: str = USER_AGENT,
        opener: Callable[..., object] = urllib.request.urlopen,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        api_hosts: dict[str, float] | None = None,
        api_headers: dict[str, dict[str, str]] | None = None,
        reuse: Callable[[str], bytes | None] | None = None,
    ):
        self.reuse = reuse  # pages other canon stores already fetched, by URL (see maestro.crawl.pool)
        self.reused = 0
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.interval = 1.0 / rps
        # Hosts of public APIs the pack lists (`access: api`): their robots.txt is written for web
        # crawlers, so it is not consulted; the API's own rate limit (`api_rps`) applies instead.
        self.api_intervals = {h: 1.0 / r for h, r in (api_hosts or {}).items()}
        self.user_agent = user_agent
        self.api_headers = api_headers or {}  # tokens: sent with requests, never stored with the page
        self._open = opener
        self._clock = clock
        self._sleep = sleep
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def _wait_turn(self, host: str) -> None:
        last = self._last.get(host)
        if last is not None:
            gap = self.api_intervals.get(host, self.interval) - (self._clock() - last)
            if gap > 0:
                self._sleep(gap)
        self._last[host] = self._clock()

    def redact(self, text: str) -> str:
        """`text` with every API credential this fetcher sends replaced by "***": an error raised on a
        request (a bad URL, a timeout) quotes the URL, query-string key included, and errors are stored."""
        for creds in self.api_headers.values():
            for v in creds.values():
                if v and len(v) >= 6:
                    for form in {v, quote_plus(v), quote(v, safe="")}:
                        text = text.replace(form, "***")
        return text

    RETRY_STATUS = (429, 503)  # the server asks us to slow down (MusicBrainz answers 503 when busy)
    RETRIES = 3

    def _get(self, url: str) -> tuple[int, bytes]:
        # a path or query with non-ASCII letters (Wikipedia's "Ela_é_Carioca") is sent percent-encoded;
        # characters already encoded or reserved are left as they are
        url = quote(url, safe=":/?&=%#+,;@!$'()*~[]")
        host = urlsplit(url).netloc
        creds = self.api_headers.get(host, {})
        params = {k[1:]: v for k, v in creds.items() if k.startswith("?")}
        if params:  # a key that belongs in the query string: on the request only, never on the page
            url += ("&" if "?" in url else "?") + urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": self.user_agent,
                                                   **{k: v for k, v in creds.items() if not k.startswith("?")}})
        for attempt in range(self.RETRIES + 1):
            self._wait_turn(host)
            try:
                with self._open(req, timeout=60) as resp:
                    return resp.status, resp.read()
            except urllib.error.HTTPError as exc:
                if exc.code not in self.RETRY_STATUS or attempt == self.RETRIES:
                    return exc.code, exc.read() if exc.fp else b""
                after = (exc.headers or {}).get("Retry-After", "")
                self._sleep(float(after) if after.isdigit() else 5.0 * 2 ** attempt)
            except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
                # a dropped connection (reset by peer, timeout) is tried again before the job fails
                if attempt == self.RETRIES:
                    raise
                self._sleep(5.0 * 2 ** attempt)
        raise AssertionError("unreachable")

    def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        if parts.netloc in self.api_intervals:
            return True
        root = f"{parts.scheme}://{parts.netloc}"
        if root not in self._robots:
            status, body = self._get(root + "/robots.txt")
            if status == 200 and not body.lstrip().lower().startswith(b"<"):
                rp = urllib.robotparser.RobotFileParser()
                rp.parse(body.decode("utf-8", errors="replace").splitlines())
                self._robots[root] = rp
            else:
                self._robots[root] = None  # no robots.txt: everything allowed
        rp = self._robots[root]
        return rp is None or rp.can_fetch(self.user_agent, url)

    def fetch(self, url: str) -> Page:
        if not self.allowed(url):
            raise Disallowed(url)
        held = self.reuse(url) if self.reuse else None
        if held is not None:
            self.reused += 1
            status, body = 200, held
        else:
            status, body = self._get(url)
        digest, path = RawStore(self.cache_dir).put(body)
        return Page(url=url, status=status, body=body, sha256=digest, path=path)
