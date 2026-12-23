#!/usr/bin/env python3
"""Watch year-end book lists for a placement nobody posts about.

Usage:
  python3 scripts/list_watch.py            # check, update data/list-watch-seen.json
  python3 scripts/list_watch.py --force    # run out of season too

2026-12-07: Harvey Schachter put Incorruptible in The Globe and Mail's top 10
business books of 2026, and every scan missed it. The LinkedIn posts about the
list came from other listed authors naming their own books, and the headline
named Jim Collins. A search keyed on "Incorruptible" cannot see a placement in
someone else's list, so this reads the lists.

Two lanes, configured in data/list-watch.json:
  indexes       pages that link to a curator's lists (an author page, a list
                hub). New links matching `link_pattern` are fetched and checked
                for the book; a HIT is a list naming it that no entry cites yet.
  news_queries  Google News headline searches. Its links are encoded and
                cannot be followed without a browser, so new headlines are
                printed for the scan to open by hand. Each is shown once.

A source marked `"via": "apify"` refuses plain HTTP and is read through
apify/web-fetch instead. That costs money, so `apify_budget` caps paid page
fetches per run (the rest wait for the next run), and the token comes from
APIFY_TOKEN or the repo's gitignored .env -- never from a committed file.
Without one, those sources print as NEEDS APIFY_TOKEN. Curators no route can
read are listed under `not_watched` and printed every run, so a blind spot is
a visible gap rather than a silent pass.
"""
from __future__ import annotations

import datetime as dt
import html as _html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "data" / "list-watch.json"
SEEN = ROOT / "data" / "list-watch-seen.json"
ENTRIES = ROOT / "content" / "entries"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36"
APIFY_FETCH = "https://apify--web-fetch.apify.actor/?url={url}&formats=html&unwrap=true"
ENV_FILE = ROOT / ".env"
NEWS_RSS = "https://news.google.com/rss/search?q={q}+when:14d&hl=en-US&gl=US&ceid=US:en"

_HREF = re.compile(r'href="([^"#]+)"', re.I)
_DROP = re.compile(r"(?is)<(script|style)[^>]*>.*?</\1>")
_TAGS = re.compile(r"<[^>]+>")


def in_season(season: dict, today: dt.date) -> bool:
    """Is `today` inside the MM-DD window? The window may wrap the new year."""
    md = today.strftime("%m-%d")
    lo, hi = season["from"], season["to"]
    return lo <= md <= hi if lo <= hi else (md >= lo or md <= hi)


def candidates(page: str, base: str, pattern: str) -> list[str]:
    """Absolute links on `page` whose URL matches `pattern`, first-seen order."""
    rx = re.compile(pattern, re.I)
    out: list[str] = []
    for href in _HREF.findall(page or ""):
        url = urllib.parse.urljoin(base, _html.unescape(href))
        if rx.search(url) and url not in out:
            out.append(url)
    return out


def page_text(page: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(_TAGS.sub(" ", _DROP.sub(" ", page or ""))))


def is_hit(page: str) -> bool:
    """The book named on the page: "Incorruptible" alone is an ordinary word."""
    text = page_text(page)
    return bool(re.search(r"\bIncorruptible\b", text)) and bool(re.search(r"\bRies\b", text))


def _key(url: str) -> str:
    p = urllib.parse.urlsplit(url.strip())
    return f"{p.netloc.lower().removeprefix('www.')}{p.path.rstrip('/')}"


def shipped_urls(entries_dir: Path) -> set[str]:
    keys: set[str] = set()
    for f in entries_dir.glob("*.json"):
        d = json.loads(f.read_text())
        urls = [d.get("source_url") or ""] + [(s or {}).get("url", "") for s in d.get("source_urls") or []]
        keys |= {_key(u) for u in urls if u}
    return keys


def headlines(rss: str) -> list[dict]:
    try:
        root = ET.fromstring(rss)
    except ET.ParseError:
        return []
    out = []
    for item in root.iter("item"):
        src = item.find("source")
        out.append({"title": (item.findtext("title") or "").strip(),
                    "source": (src.text or "").strip() if src is not None else ""})
    return out


_A_LIST = re.compile(r"\b(best|top|favou?rite|picks?)\b.*\bbooks?\b|\bbooks?\b.*\b(best|top|favou?rite|picks?)\b", re.I)
# Genre lists a business book cannot be on. "nonfiction" must survive "fiction".
_NOT_OURS = re.compile(r"(?<!non)(?<!non-)\bfiction\b|\bnovels?\b|poetry|romance|children|\bkids\b|\bteens?\b|"
                       r"young adult|crime|thriller|myster|fantasy|horror|science|cookbook|\bfood\b|music|"
                       r"sports|translated", re.I)


def could_list_the_book(title: str) -> bool:
    """A book list whose subject leaves room for a business book."""
    return bool(_A_LIST.search(title)) and not _NOT_OURS.search(title)


def load_token(env_file: Path = ENV_FILE) -> str | None:
    """APIFY_TOKEN from the environment, else from the repo's gitignored .env."""
    if os.environ.get("APIFY_TOKEN"):
        return os.environ["APIFY_TOKEN"]
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip() == "APIFY_TOKEN" and v.strip():
                return v.strip().strip('"').strip("'")
    return None


def run(config: dict, seen: dict, fetch, today: dt.date, entries_dir: Path, apify_fetch=None) -> dict:
    """One pass. Mutates `seen`; returns hits, new headlines and what could not be read."""
    report = {"in_season": in_season(config["season"], today), "hits": [], "headlines": [],
              "unreachable": [], "needs_token": [], "checked": 0, "deferred": 0,
              "result_changes": [], "result_baselines": []}
    if not report["in_season"]:
        return report
    checked = seen.setdefault("checked", {})
    shown = seen.setdefault("headlines", {})
    shipped = shipped_urls(entries_dir)
    stamp = today.isoformat()

    budget = config.get("apify_budget", 15)
    for src in config.get("indexes", []):
        paid = src.get("via") == "apify"
        if paid and apify_fetch is None:
            report["needs_token"].append(src["id"])
            continue
        get = apify_fetch if paid else fetch
        if paid:
            if budget <= 0:
                report["deferred"] += 1
                continue
            budget -= 1                           # the index page is a paid fetch too
        index = get(src["url"])
        if not index:
            report["unreachable"].append(src["id"])
            continue
        if src.get("self"):                       # the index page is itself a list
            checked[src["url"]] = {"at": stamp, "hit": is_hit(index), "source": src["id"]}
            if checked[src["url"]]["hit"] and _key(src["url"]) not in shipped:
                report["hits"].append({"url": src["url"], "curator": src["curator"]})
        for url in candidates(index, src["url"], src["link_pattern"]):
            if url not in checked:
                if paid:
                    if budget <= 0:
                        report["deferred"] += 1   # not marked checked: next run takes it
                        continue
                    budget -= 1
                page = get(url)
                if page is None:
                    continue                      # retried next run
                checked[url] = {"at": stamp, "hit": is_hit(page), "source": src["id"]}
                report["checked"] += 1
            if checked[url]["hit"] and _key(url) not in shipped:
                report["hits"].append({"url": url, "curator": src["curator"]})

    results = seen.setdefault("results", {})
    for r in config.get("results", []):
        paid = r.get("via") == "apify"
        get = apify_fetch if paid else fetch
        if get is None:
            report["needs_token"].append(r["id"])
            continue
        page = get(r["url"])
        if not page:
            report["unreachable"].append(r["id"])
            continue
        fp = result_fingerprint(page)
        prior = results.get(r["id"])
        results[r["id"]] = {"at": stamp, "fp": fp}
        if prior is None:
            report["result_baselines"].append(r["id"])
        elif prior.get("fp") != fp:
            report["result_changes"].append({"id": r["id"], "url": r["url"], "curator": r["curator"]})

    for q in config.get("news_queries", []):
        rss = fetch(NEWS_RSS.format(q=urllib.parse.quote_plus(q)))
        if not rss:
            report["unreachable"].append(f"news: {q}")
            continue
        for h in headlines(rss):
            if h["title"] and h["title"] not in shown and could_list_the_book(h["title"]):
                shown[h["title"]] = stamp
                report["headlines"].append(h)
    return report


WINDOW = 400


def result_fingerprint(page: str) -> str:
    """A hash of the text around each mention of the book, and nothing else.

    A result watch re-reads a page we have already shipped from -- a longlist
    that will later carry the shortlist and the winners on the same URL. Hashing
    the whole page would report every footer and newsletter-box edit; hashing
    only the neighbourhood of "Incorruptible" reports what moved next to it.
    """
    import hashlib
    text = page_text(page)
    spans = [text[max(0, m.start() - WINDOW): m.end() + WINDOW]
             for m in re.finditer(r"incorruptible", text, re.I)]
    return hashlib.sha1("\n--\n".join(spans).encode("utf-8")).hexdigest()


def http_fetch(url: str) -> str | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return None


def make_apify_fetch(token: str):
    def fetch(url: str) -> str | None:
        try:
            req = urllib.request.Request(APIFY_FETCH.format(url=urllib.parse.quote(url, safe="")),
                                         headers={"Authorization": f"Bearer {token}"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            return None
    return fetch


def main(argv: list[str]) -> int:
    config = json.loads(CONFIG.read_text())
    seen = json.loads(SEEN.read_text()) if SEEN.exists() else {}
    today = dt.date.today()
    if "--force" in argv:
        config = dict(config, season={"from": "01-01", "to": "12-31"})
    token = load_token()
    report = run(config, seen, http_fetch, today, ENTRIES,
                 apify_fetch=make_apify_fetch(token) if token else None)
    if not report["in_season"]:
        print(f"List watch: out of season ({config['season']['from']} to {config['season']['to']}).")
        return 0
    SEEN.write_text(json.dumps(seen, indent=2, ensure_ascii=False, sort_keys=True) + "\n")

    n_idx = len(config.get("indexes", []))
    read = n_idx - len([u for u in report["unreachable"] if not u.startswith("news:")]) - len(report["needs_token"])
    print(f"List watch: {read}/{n_idx} "
          f"list indexes read, {report['checked']} new list page(s) checked.")
    for c in report["result_changes"]:
        print(f"  RESULT CHANGED  {c['curator']}: {c['url']} -- the text around the book moved; read the page now")
    if report["result_baselines"]:
        print(f"  result watches baselined: {', '.join(report['result_baselines'])}")
    for h in report["hits"]:
        print(f"  HIT  {h['curator']}: {h['url']}")
    if not report["hits"]:
        print("  no unshipped list names the book.")
    for u in report["unreachable"]:
        print(f"  UNREACHABLE  {u}")
    for u in report["needs_token"]:
        print(f"  NEEDS APIFY_TOKEN  {u}  (add it to the repo's .env)")
    if report["deferred"]:
        print(f"  {report['deferred']} paid page fetch(es) over budget, left for the next run")
    if report["headlines"]:
        print(f"\n  {len(report['headlines'])} new list headline(s) -- open each and check for the book:")
        for h in report["headlines"]:
            print(f"    · {h['title']}")
    blind = config.get("not_watched", [])
    if blind:
        print(f"\n  NOT WATCHED ({len(blind)}): " + "; ".join(f"{b['curator']} ({b['why']})" for b in blind))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
