#!/usr/bin/env python3
"""Triage a Goodreads pull: every review is shipped, declined, or new.

    python3 scripts/goodreads_triage.py data/archive/goodreads/<date>.json
    python3 scripts/goodreads_triage.py --decline <review-id> --reason "mixed: ..." --url <webUrl>

Replaces the triage the weekly job used to write by hand. Two of those
hand-written versions misread the nested JSON (2026-10-26, 2026-11-09), and
none recorded a DECLINE, so a review judged mixed or critical one Monday came
back as new the next and was read again. Declines now go in
data/goodreads-declines.json with a reason, and the first verdict stands.
See docs/postmortems/2026-12-07-the-audit-could-not-see-its-own-verdicts.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ENTRIES = REPO / "content" / "entries"
LEDGER = REPO / "data" / "goodreads-declines.json"


@dataclass
class Review:
    review_id: str
    url: str
    name: str
    rating: object
    followers: object
    reviews: object
    text: str
    status: str = "new"
    note: str = ""


def _parse(row: dict) -> Review:
    # tortuga/goodreads-scraper (since 2026-12-07): flat rows, reviewKcaId.
    if "reviewKcaId" in row:
        rv = row.get("reviewer") or {}
        return Review(review_id=str(row.get("reviewKcaId") or ""), url=str(row.get("url") or ""),
                      name=str(rv.get("displayName") or row.get("reviewerName") or ""),
                      rating=row.get("rating"), followers=rv.get("followersCount"),
                      reviews=rv.get("reviewsCount"), text=str(row.get("text") or ""))
    # easyapi/goodreads-review-scraper (broken 2026-12-07): NESTED dicts.
    creator = row.get("creator") or {}
    shelving = row.get("shelving") or {}
    return Review(review_id=str(row.get("id") or ""), url=str(shelving.get("webUrl") or ""),
                  name=str(creator.get("name") or ""), rating=row.get("rating"),
                  followers=creator.get("followersCount"), reviews=creator.get("textReviewsCount"),
                  text=str(row.get("text") or ""))


def _review_number(raw: dict, url: str) -> str:
    """The number in /review/show/<n>, which is what a person copies from the page."""
    n = str(raw.get("reviewId") or "")
    if not n and "/review/show/" in url:
        n = url.rsplit("/review/show/", 1)[1].split("?")[0].strip("/")
    return n


def triage(rows: list[dict], *, shipped_urls: set[str], shipped_names: set[str],
           declined: dict[str, dict]) -> list[Review]:
    out: list[Review] = []
    seen: set[str] = set()
    for raw in rows:
        r = _parse(raw)
        if not r.review_id or r.review_id in seen:
            continue                           # 80 rows can carry 50 reviews (2026-11-09)
        seen.add(r.review_id)
        if r.url and r.url.rstrip("/") in shipped_urls:
            r.status = "shipped"
        elif (key := next((k for k in (r.review_id, _review_number(raw, r.url)) if k and k in declined), None)):
            # Declines are recorded under whichever id the person had in hand:
            # the kca:// id or the number in the review URL (2026-12-29).
            d = declined[key]
            r.status, r.note = "declined", f"{d.get('reason')} ({d.get('on')})"
        elif r.name and r.name.lower() in shipped_names:
            r.note = "reviewer already on the timeline -- read before writing a second entry"
        out.append(r)
    return out


def _shipped() -> tuple[set[str], set[str]]:
    urls, names = set(), set()
    for f in ENTRIES.glob("*.json"):
        try:
            d = json.loads(f.read_text())
        except json.JSONDecodeError:
            continue
        for u in [d.get("source_url")] + [(x.get("url") if isinstance(x, dict) else x)
                                          for x in (d.get("source_urls") or [])]:
            if u:
                urls.add(str(u).split("?")[0].rstrip("/"))
        if d.get("attribution"):
            names.add(str(d["attribution"]).lower())
    return urls, names


def load_ledger() -> dict[str, dict]:
    return json.loads(LEDGER.read_text()) if LEDGER.exists() else {}


def decline(review_id: str, *, reason: str, url: str = "", on: str | None = None) -> bool:
    """Record a decline. The first verdict stands; returns False if already recorded."""
    data = load_ledger()
    if review_id in data:
        return False
    data[review_id] = {"reason": reason, "url": url, "on": on or dt.date.today().isoformat()}
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    return True


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", nargs="?")
    ap.add_argument("--decline", metavar="REVIEW_ID")
    ap.add_argument("--reason")
    ap.add_argument("--url", default="")
    a = ap.parse_args(argv)
    if a.decline:
        if not a.reason:
            ap.error("--decline needs --reason: a decline with no reason cannot be revisited")
        print("recorded" if decline(a.decline, reason=a.reason, url=a.url) else "already recorded")
        return 0
    if not a.dataset:
        ap.error("give a dataset, or --decline")
    rows = json.loads(Path(a.dataset).read_text())
    # Triage is the one step every Goodreads run takes on the archived pull, so
    # it records the run: on 2026-12-29 a scan that had shipped two reviews was
    # reported missed because the job never said to write this watermark.
    scraped = sorted(r["scrapedAt"] for r in rows if isinstance(r, dict) and r.get("scrapedAt"))
    if scraped:
        import scan_state
        scan_state.write_watermark("goodreads", scraped[0], path=scan_state.STATE_PATH)
    urls, names = _shipped()
    out = triage(rows, shipped_urls=urls, shipped_names=names, declined=load_ledger())
    counts = {s: sum(r.status == s for r in out) for s in ("shipped", "declined", "new")}
    print(f"Goodreads: {len(rows)} rows, {len(out)} unique reviews — "
          f"{counts['shipped']} shipped, {counts['declined']} declined before, {counts['new']} NEW to read")
    for r in out:
        if r.status == "new":
            print(f"\n  NEW {r.rating}★ {r.name} ({r.reviews} reviews, {r.followers} followers)  {r.url}")
            if r.note:
                print(f"      ⚠ {r.note}")
            print(f"      {r.text[:300].replace(chr(10), ' ')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
