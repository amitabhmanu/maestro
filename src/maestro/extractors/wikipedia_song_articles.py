"""Wikipedia song articles: a maestro's songs that have their own article, with the film they were
written for when the article's lead names one.

Seed with a category of the maestro's songs, e.g. https://en.wikipedia.org/wiki/Category:Songs_with_lyrics_by_Johnny_Mercer
(robots.txt allows /wiki/; the API is not used). A category page queues each article in it (lists and
subcategories are left out) and its next page. An article becomes a unit keyed by its title, with the
song's title, the first year its infobox gives (Published, else Released), credits from the infobox
(Composer(s), Lyricist(s), Songwriter(s): the maestro as a credit, others as `credit_unlinked`) and,
when the lead says the song is from a film ("in the 1961 film Breakfast at Tiffany's", "written for
the film ..."), a `part_of` claim on that film (a container keyed by the film's article, with its year)
and the kind `film_song` (the pack's `canon_model.kind_tiers` may tier it).
A song the lead places in a stage musical gets a `stage_show` claim instead (no container yet).
"""

from __future__ import annotations

import html
import re
from urllib.parse import unquote, urljoin

SOURCE = "wikipedia"
WIKI = "https://en.wikipedia.org/wiki/"
ROLES = {"composer": "composer", "composers": "composer", "music": "composer", "lyricist": "lyricist",
         "lyricists": "lyricist", "lyrics": "lyricist", "songwriter": "songwriter", "songwriters": "songwriter",
         "songwriter(s)": "songwriter", "composer(s)": "composer", "lyricist(s)": "lyricist"}
LINK = re.compile(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.DOTALL)
# "... in the 1961 film <i><a title="Breakfast at Tiffany's (film)">", "for the musical film <i>...": a film's
# title is in italics, which keeps out a linked genre ("a 1934 film, a <a>comedy film</a>").
FILM = re.compile(r"\b(?:(\d{4})\s+)?(?:[A-Za-z-]+\s+){0,2}(?:<a\b[^>]*>\s*)?(film|motion picture|movie|musical)"
                  r"(?:\s*</a>)?\s*(?:,\s*)?<i\b[^>]*>\s*<a\b[^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>", re.DOTALL)


def text(s: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()


def article(href: str) -> str | None:
    url = urljoin(WIKI, href)
    if not url.startswith(WIKI) or "#" in url.split("/wiki/", 1)[1][:1]:
        return None
    name = unquote(url[len(WIKI):].split("#")[0])
    return None if ":" in name else name


def parse_category(page: str) -> dict:
    body = page[page.find('id="mw-pages"'):] if 'id="mw-pages"' in page else ""
    links = [article(h) for h, _t in LINK.findall(body.split('class="printfooter"')[0])]
    members = sorted({a for a in links if a and not a.startswith("List_of")})
    nxt = re.search(r'href="([^"]*pagefrom=[^"]*)"[^>]*>next page', page)
    return {"members": members, "next": urljoin(WIKI, html.unescape(nxt.group(1))) if nxt else None}


def _infobox(page: str) -> dict[str, str]:
    i = page.find('class="infobox')
    if i < 0:
        return {}
    box = page[i:page.find("</table>", i)]
    out = {}
    for th, td in re.findall(r"<th\b[^>]*>(.*?)</th>\s*<td\b[^>]*>(.*?)</td>", box, re.DOTALL):
        out[text(th).lower()] = td
    return out


def _names(cell: str) -> list[str]:
    cell = re.sub(r"<sup\b.*?</sup>", "", cell, flags=re.DOTALL)
    parts = re.split(r"<br\s*/?>|<li\b[^>]*>|,|\band\b|&amp;", cell)
    return [n for n in (text(p).strip(" .") for p in parts) if n and len(n) < 60]


def parse_article(page: str) -> dict:
    m = re.search(r"<h1\b[^>]*>(.*?)</h1>", page, re.DOTALL)
    page_title = text(m.group(1)) if m else ""
    box = _infobox(page)
    year = None
    for key in ("published", "released", "written"):
        y = re.search(r"\b(1[89]\d\d|20\d\d)\b", text(box.get(key, "")))
        if y:
            year = int(y.group(1))
            break
    credits = []
    for key, cell in box.items():
        role = ROLES.get(key)
        if role:
            credits += [{"role": role, "name": n} for n in _names(cell)]
    body = page[page.find("mw-parser-output"):]
    lead = [p for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.DOTALL) if len(text(p)) > 60][:2]
    bold = re.search(r"<b\b[^>]*>(.*?)</b>", lead[0], re.DOTALL) if lead else None
    title = text(bold.group(1)).strip('"“”') if bold else re.sub(r"\s*\([^)]*\)$", "", page_title)
    film = stage = None
    for p in lead:
        for fm in FILM.finditer(p):
            kind, href, label = fm.group(2), fm.group(3), text(fm.group(4))
            name = article(href)
            if not name:
                continue
            if kind == "musical" and "film" not in name.lower():
                stage = stage or {"title": label, "article": name}
                continue
            fy = fm.group(1) or (re.search(r"\((\d{4})[^)]*film\)", name.replace("_", " ")) or [None, None])[1]
            film = {"title": label, "article": name, "year": int(fy) if fy else None}
            break
        if film:
            break
    return {"title": title, "page_title": page_title, "year": year, "credits": credits, "film": film,
            "stage": stage if not film else None}


def extract(ctx) -> None:
    store, pack = ctx.store, ctx.store.pack
    url = ctx.page.url
    if "/wiki/Category:" in url:
        cat = parse_category(ctx.page.text)
        for a in cat["members"]:
            ctx.enqueue(WIKI + a, "wikipedia_song_articles", ctx.job.get("purpose") or "spine")
        if cat["next"]:
            ctx.enqueue(cat["next"], "wikipedia_song_articles", ctx.job.get("purpose") or "spine")
        return
    from maestro.films import names_agree

    song = parse_article(ctx.page.text)
    if not song["title"]:
        return
    ident = pack.data["identity"]
    me = [ident["name"], *ident.get("variants", [])]
    in_scope = set(pack.data["roles"]["in_scope"])
    mine = [c for c in song["credits"] if names_agree([c["name"]], me)]
    roles = {r for c in mine for r in (("lyricist", "composer") if c["role"] == "songwriter" else (c["role"],))}
    if song["credits"] and not roles & in_scope:
        return  # the infobox names the writers, and the maestro is not one of them
    maestro = store.maestro_entity()
    name = unquote(url.split("/wiki/", 1)[1].split("#")[0])

    def claim(eid, field, value=None, ref=None):
        store.upsert_claim(eid, field, value=value, ref_entity_id=ref, source_id=SOURCE,
                           extractor="wikipedia_song_articles", extractor_version="1", raw_page_id=ctx.raw_page_id)

    uid = store.find_or_create_by_xref(pack.unit, SOURCE, f"song:{name}", song["title"])
    claim(uid, "title", song["title"])
    claim(uid, "xref", WIKI + name)
    if song["year"]:
        claim(uid, "year", song["year"])
    for role in sorted(roles & in_scope) or ["lyricist" if pack.data["roles"]["primary"] == "lyricist" else
                                             pack.data["roles"]["primary"]]:
        claim(uid, "credit", {"role": role}, ref=maestro)
    for c in song["credits"]:
        if c not in mine:
            claim(uid, "credit_unlinked", {"role": c["role"], "name": c["name"]})
    if song["film"]:
        f = song["film"]
        cid = store.find_or_create_by_xref("container", SOURCE, f"film:{f['article']}", f["title"])
        claim(cid, "title", f["title"])
        claim(cid, "container_kind", "film")
        claim(cid, "wikipedia", WIKI + f["article"])
        if f["year"]:
            claim(cid, "year", f["year"])
        claim(uid, "part_of", {}, ref=cid)
        claim(uid, "work_kind", "film_song")  # tiered by the pack's canon_model.kind_tiers
    elif song["stage"]:
        claim(uid, "stage_show", song["stage"]["title"])
