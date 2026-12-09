"""Recover source text for entries that shipped without it.

    python3 scripts/backfill_source_text.py --plan          # what is recoverable, by route
    python3 scripts/backfill_source_text.py --local         # free: from raw archives already on disk
    python3 scripts/backfill_source_text.py --fetch [--limit N]   # free: plain HTTP, with extraction
    python3 scripts/backfill_source_text.py --from-dataset <id> --platform linkedin

625 entries carry a blockquote and no captured source text, so nothing can
verify them (docs/postmortems/2026-10-28-the-quote-gate-verified-three-percent.md).
`quote_integrity --require-capture` stops that backlog growing. This recovers
what is still recoverable, cheapest route first.

THE RULE THAT MATTERS: a bad capture is worse than none. Saving a JS shell or a
cookie wall would make `quote_integrity` report ABSENT for a sound entry, which
is precisely the false accusation its first run produced. So nothing is written
unless the text is plausibly the document.

"Contains the quote" is deliberately NOT that test. Saving only text that agrees
with the entry would make the checker vacuous — a capture that proves an entry
WRONG is the most valuable kind there is.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import html as _html
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "review_bot"))

from quote_integrity import (  # noqa: E402
    ENTRIES,
    SOURCE_TEXTS,
    _url_key,
    missing_capture,
)
from verify_quotes import is_conclusive  # noqa: E402

UA = "Mozilla/5.0 (compatible; IncorruptibleBot/1.0)"

# Hosts no anonymous fetch can read. They need an Apify route, not a retry.
AUTH_WALLED = ("linkedin.com", "x.com", "twitter.com", "instagram.com",
               "tiktok.com", "facebook.com")

# Hosts measured on 2026-10-28 to return a shell, a 403, or a page that simply
# does not carry the quoted text. Listed so --plan can tell the difference
# between "not tried yet" and "tried and known not to work".
KNOWN_UNRECOVERABLE = {
    "incorruptible.co": "homepage renders ~7KB carrying 4 of 55 blurbs; the rest are not published there",
    "amazon.com": "403 to anonymous clients; bestseller pages are generated per-request anyway",
    "forbes.com": "403 to anonymous clients",
    "usatoday.com": "403 to anonymous clients",
    "nytimes.com": "paywalled",
    "wsj.com": "paywalled",
    "ft.com": "paywalled",
}

_TAGS = re.compile(r"(?s)<[^>]+>")
_DROP = re.compile(r"(?is)<(script|style|noscript|template)\b.*?</\1>")


def extract_text(raw: str) -> str:
    """Visible text from an HTML page.

    Run before any matching. Testing a quote against raw markup is why the
    incorruptible.co blurbs looked absent: they are split across tags, so a
    substring search over the HTML finds none of them even when they are there.
    """
    if not raw:
        return ""
    raw = _DROP.sub(" ", raw)
    return re.sub(r"\s+", " ", _html.unescape(_TAGS.sub(" ", raw))).strip()


def should_save(entry: dict, text: str) -> bool:
    """Is this plausibly the document the entry cites?

    Delegates to the same `is_conclusive` the verifiers use, so a page that
    cannot convict an entry also cannot be stored as evidence against it.
    """
    return is_conclusive(page=text, quote=entry.get("blockquote", ""),
                         attribution=entry.get("attribution"))


# Shortest text that can meaningfully be a post. Below this there is nothing
# to verify against either way.
MIN_POST_CHARS = 20


def should_save_known_url(entry: dict, text: str) -> bool:
    """Provenance for a url-keyed dataset, where it is established not inferred.

    `should_save` guesses whether a fetched PAGE is the right document, because
    a fetch can land on a shell, a wall or a redirect. A dataset keyed by post
    url is a different situation: we asked the scraper for that exact url and
    it returned that exact url. Applying the HTML heuristic here would reject
    every post shorter than 1200 characters — which is most LinkedIn posts, and
    would have silently dropped the bulk of a 353-entry backfill.
    """
    return len((text or "").strip()) >= MIN_POST_CHARS


def build_record(entry: dict, text: str, *, platform: str, captured_at: str,
                 backfilled: bool = False, author_headline: str | None = None) -> dict:
    """The capture record, in the shape quote_integrity reads."""
    rec = {
        "entry_id": entry.get("id", ""),
        "source_url": entry.get("source_url", ""),
        "platform": platform,
        "captured_at": captured_at,
        "chars": len(text),
        "full_text": text,
    }
    if author_headline:
        # attribution_title is written from this; see lib/source_texts.capture.
        rec["author_headline"] = author_headline
    if backfilled:
        # Weaker evidence than a ship-time capture: the page may have changed
        # in the months since. Worth knowing when a mismatch turns up later.
        rec["backfilled"] = True
    # How much this capture is allowed to prove. A scraped HTML page may be
    # nothing but nav and headline, so it can confirm a quote but must never
    # convict one. A url-keyed API response is the whole post and may.
    rec["evidence"] = "weak" if platform == "web" else "strong"
    return rec


def save_record(rec: dict, archive_dir: Path = SOURCE_TEXTS) -> Path:
    archive_dir = Path(archive_dir)
    archive_dir.mkdir(parents=True, exist_ok=True)
    p = archive_dir / f"{rec['entry_id']}.json"
    p.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
    return p


# --- entry loading -------------------------------------------------------------------

def load_entries() -> list[dict]:
    out = []
    for f in sorted(ENTRIES.glob("*.json")):
        try:
            out.append(json.loads(f.read_text()))
        except (json.JSONDecodeError, OSError):
            pass
    return out


def gap_entries() -> list[dict]:
    entries = load_entries()
    gaps = set(missing_capture(entries))
    return [e for e in entries if e.get("id") in gaps]


def _host(url: str) -> str:
    m = re.match(r"https?://(?:www\.)?([^/]+)", url or "")
    return m.group(1).lower() if m else ""


def route_for(entry: dict) -> str:
    """Which recovery route this entry needs."""
    url = entry.get("source_url") or ""
    host = _host(url)
    if not url:
        return "no-url"
    for bad, _ in KNOWN_UNRECOVERABLE.items():
        if host == bad or host.endswith("." + bad):
            return "unrecoverable"
    # A bare domain root is not a stable document. The homepage served today is
    # not the one the entry quoted months ago, so a capture of it can only ever
    # manufacture a false ABSENT. Three were stored on the first backfill run
    # before this rule existed.
    if re.sub(r"^https?://[^/]+", "", url) in ("", "/"):
        return "unstable-url"
    if "youtube.com" in url or "youtu.be" in url:
        return "youtube-transcript"
    for w in AUTH_WALLED:
        if w in url:
            return "apify:" + w.split(".")[0]
    return "fetch"


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- routes ---------------------------------------------------------------------------

def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


URL_FIELDS = ("linkedinUrl", "url", "twitterUrl", "webVideoUrl", "webUrl", "postUrl")
TEXT_FIELDS = ("content", "fullText", "text", "commentary", "full_text", "description")


def index_local_archives(root: Path) -> dict[str, tuple[str, str]]:
    """url-key -> (text, source-file), from every raw dataset already on disk."""
    idx: dict[str, tuple[str, str]] = {}
    for f in root.glob("*/*.json"):
        if f.parent.name == "source-texts":
            continue
        try:
            data = json.loads(f.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        for node in _walk(data):
            url = next((node[k] for k in URL_FIELDS
                        if isinstance(node.get(k), str) and node[k].startswith("http")), None)
            if not url:
                continue
            # Goodreads nests the review url one level down.
            text = max((node.get(k) or "" for k in TEXT_FIELDS), key=len)
            if len(text) < 40:
                continue
            key = _url_key(url)
            if key not in idx or len(text) > len(idx[key][0]):
                idx[key] = (text, f.name)
    return idx


def run_local(entries: list[dict], archive_root: Path) -> tuple[int, int]:
    idx = index_local_archives(archive_root)
    saved = skipped = 0
    for e in entries:
        hit = idx.get(_url_key(e.get("source_url")))
        if not hit:
            continue
        text, src = hit
        if not should_save(e, text):
            skipped += 1
            continue
        save_record(build_record(e, text, platform="local-archive",
                                 captured_at=_now(), backfilled=True))
        saved += 1
        print(f"  saved {e['id']}  (from {src})")
    return saved, skipped


def fetch_text(url: str, timeout: int = 20) -> str | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return extract_text(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def run_fetch(entries: list[dict], limit: int | None = None) -> tuple[int, int, int]:
    saved = shells = failed = 0
    todo = [e for e in entries if route_for(e) == "fetch"]
    if limit:
        todo = todo[:limit]
    for e in todo:
        text = fetch_text(e["source_url"])
        if text is None:
            failed += 1
            print(f"  unreachable  {e['id']}")
            continue
        if not should_save(e, text):
            shells += 1
            print(f"  not-the-doc  {e['id']}  ({len(text)} chars)")
            continue
        save_record(build_record(e, text, platform="web",
                                 captured_at=_now(), backfilled=True))
        saved += 1
        print(f"  saved        {e['id']}  ({len(text)} chars)")
    return saved, shells, failed


def index_dataset(data) -> dict[str, tuple[str, str | None]]:
    """url key -> (longest text, author headline) for every post-like node."""
    idx: dict[str, tuple[str, str | None]] = {}
    for node in _walk(data):
        # Every url the node carries, inputUrl included: LinkedIn answers a
        # share/ugcPost request with a different activity id in `url`.
        us = [node[k] for k in (*URL_FIELDS, "inputUrl")
              if isinstance(node.get(k), str) and node[k].startswith("http")]
        if not us:
            continue
        text = max((node.get(k) or "" for k in TEXT_FIELDS), key=len)
        if len(text) < 40:
            continue
        author = node.get("author") if isinstance(node.get("author"), dict) else {}
        headline = (author.get("info") or author.get("headline") or author.get("occupation")
                    or author.get("description") or None)
        for u in us:
            key = _url_key(u)
            if key not in idx or len(text) > len(idx[key][0]):
                idx[key] = (text, headline)
    return idx


_FX_RE = re.compile(r"(?:x|twitter)\.com/([^/?#]+)/status/(\d+)", re.IGNORECASE)


def fxtwitter_url(source_url: str | None) -> str | None:
    """The free api.fxtwitter.com JSON url for an X status, or None."""
    m = _FX_RE.search(source_url or "")
    return f"https://api.fxtwitter.com/{m.group(1)}/status/{m.group(2)}" if m else None


def parse_fxtwitter(payload: dict) -> tuple[str, str | None] | None:
    if not isinstance(payload, dict) or payload.get("code") != 200:
        return None
    tweet = payload.get("tweet") or {}
    text = tweet.get("text") or ""
    if not text:
        return None
    return text, ((tweet.get("author") or {}).get("description") or None)


def run_x_fxtwitter(entries: list[dict]) -> tuple[int, int, int]:
    """X posts by status id, free. apidojo/tweet-scraper returns nothing for a
    single tweet by any input tried on 2026-12-07; this does."""
    gaps = set(missing_capture(entries))
    saved = skipped = failed = 0
    for e in entries:
        if e.get("id") not in gaps:
            continue
        api = fxtwitter_url(e.get("source_url"))
        if not api:
            continue
        try:
            req = urllib.request.Request(api, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                got = parse_fxtwitter(json.loads(r.read().decode()))
        except (urllib.error.URLError, json.JSONDecodeError, TimeoutError):
            got = None
        if not got:
            failed += 1
            continue
        text, headline = got
        if not should_save_known_url(e, text):
            skipped += 1
            continue
        save_record(build_record(e, text, platform="twitter", captured_at=_now(),
                                 backfilled=True, author_headline=headline))
        saved += 1
    return saved, skipped, failed


# The daily LinkedIn batch remembers what it asked for and what failed, so a
# post that will not resolve is retired after two attempts (2026-12-08).
ATTEMPTS = SOURCE_TEXTS.parent / ".linkedin-capture-attempts.json"
PENDING_BATCH = SOURCE_TEXTS.parent / ".linkedin-batch-pending.json"


def next_batch(urls: list[str], attempts: dict[str, int], n: int) -> list[str]:
    """The next n urls, skipping any that have already failed twice."""
    return [u for u in urls if attempts.get(u, 0) < 2][:n]


def record_attempts(pending: list[str], captured: set[str], attempts: dict[str, int]) -> dict[str, int]:
    """Count one more failed attempt for each pending url that did not come back."""
    out = dict(attempts)
    for u in pending:
        if u not in captured:
            out[u] = out.get(u, 0) + 1
    return out


def linkedin_feed_url(source_url: str | None) -> str | None:
    """The /feed/update/urn:li:<kind>:<id>/ form of a LinkedIn post url.

    supreme_coder/linkedin-post resolves this form and not the /posts/<slug>
    form: 3 of 3 against 1 of 159 on 2026-12-07. Pulse articles have no id.
    """
    u = source_url or ""
    for pat, kind in ((r"activity[-:](\d+)", "activity"), (r"ugcPost[-:](\d+)", "ugcPost"),
                      (r"share[-:](\d+)", "share")):
        m = re.search(pat, u)
        if m and "linkedin.com" in u:
            return f"https://www.linkedin.com/feed/update/urn:li:{kind}:{m.group(1)}/"
    return None


_YT_RE = re.compile(r"(?:youtube\.com/watch\?v=|youtu\.be/)([\w-]{11})")


def youtube_oembed_url(url: str | None) -> str | None:
    m = _YT_RE.search(url or "")
    if not m:
        return None
    return f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={m.group(1)}&format=json"


def run_youtube_titles(entries: list[dict]) -> tuple[int, int]:
    """Fill page_title on captured YouTube entries from oEmbed, free."""
    added = failed = 0
    for e in entries:
        api = youtube_oembed_url(e.get("source_url")) or youtube_oembed_url(e.get("video_url"))
        f = SOURCE_TEXTS / f"{e.get('id')}.json"
        if not api or not f.exists():
            continue
        rec = json.loads(f.read_text())
        if rec.get("page_title"):
            continue
        try:
            with urllib.request.urlopen(urllib.request.Request(api, headers={"User-Agent": UA}), timeout=20) as r:
                title = json.loads(r.read().decode()).get("title")
        except (urllib.error.URLError, json.JSONDecodeError, TimeoutError):
            title = None
        if not title:
            failed += 1
            continue
        rec["page_title"] = title
        f.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
        added += 1
    return added, failed


TERMINAL = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT", "TIMED_OUT"}


def _dataset_items(dataset_id: str) -> list:
    url = f"https://api.apify.com/v2/datasets/{dataset_id}/items?format=json&clean=true"
    with urllib.request.urlopen(url, timeout=120) as r:
        return json.loads(r.read().decode())


def _dataset_run_status(dataset_id: str) -> str | None:
    """Status of the run that writes this dataset, or None if it cannot be told."""
    try:
        with urllib.request.urlopen(f"https://api.apify.com/v2/datasets/{dataset_id}", timeout=30) as r:
            run_id = json.loads(r.read().decode()).get("data", {}).get("actRunId")
        if not run_id:
            return None
        with urllib.request.urlopen(f"https://api.apify.com/v2/actor-runs/{run_id}", timeout=30) as r:
            return json.loads(r.read().decode()).get("data", {}).get("status")
    except Exception:
        return None


def read_dataset(dataset_id: str) -> tuple[list, bool]:
    """The items, and whether the run behind them has finished writing.

    2026-12-09: an ingest seconds after launch read an empty dataset as a
    finished one. Status is read AFTER the items, so a run finishing between
    the two reads makes the read look unsettled, never the reverse.
    """
    items = _dataset_items(dataset_id)
    return items, _dataset_run_status(dataset_id) in TERMINAL


def finish_batch(pending: list[str], captured: set[str], attempts: dict[str, int],
                 settled: bool, returned: int | None = None) -> tuple[dict[str, int], bool]:
    """Strikes for a finished batch; (attempts, keep_pending).

    Two strikes retire a post, so a strike needs evidence about THAT post: an
    unfinished run counts nothing and stays pending for a re-run, and a run that
    returned nothing at all is the actor failing, which no post is charged for.
    """
    if not settled:
        return attempts, True
    if returned == 0:
        return attempts, False
    return record_attempts(pending, captured, attempts), False


def run_from_dataset(entries: list[dict], dataset_id: str, platform: str,
                     items: list | None = None) -> tuple[int, int]:
    """Ingest an Apify dataset keyed by post url — the auth-walled route.

    The dataset is fetched here rather than through the Apify MCP tool because
    the items endpoint is a plain GET and the MCP response carries a field-schema
    dump that is 15x larger (see scan-triage.py).
    """
    data = items if items is not None else _dataset_items(dataset_id)
    idx = index_dataset(data)
    saved = skipped = 0
    for e in entries:
        text, headline = idx.get(_url_key(e.get("source_url")), (None, None))
        if not text:
            continue
        if not should_save_known_url(e, text):
            skipped += 1
            continue
        save_record(build_record(e, text, platform=platform, captured_at=_now(),
                                 backfilled=True, author_headline=headline))
        saved += 1
        print(f"  saved {e['id']}")
    return saved, skipped


# --- CLI --------------------------------------------------------------------------------

def _plan(entries: list[dict]) -> None:
    import collections
    routes = collections.Counter(route_for(e) for e in entries)
    print(f"{len(entries)} entries need a capture.\n")
    for route, n in routes.most_common():
        print(f"  {n:4}  {route}")
    print("\nKnown-unrecoverable hosts and why:")
    for h, why in KNOWN_UNRECOVERABLE.items():
        n = sum(1 for e in entries if _host(e.get('source_url') or '') == h)
        if n:
            print(f"  {n:4}  {h:24} {why}")


def _main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--from-dataset")
    ap.add_argument("--x", action="store_true", help="X posts by status id via api.fxtwitter.com (free)")
    ap.add_argument("--youtube-titles", action="store_true", help="fill page_title on YouTube captures via oEmbed (free)")
    ap.add_argument("--linkedin-batch", type=int, metavar="N",
                    help="print the next N uncaptured LinkedIn posts as feed/update urls, as JSON, "
                         "for supreme_coder/linkedin-post; run batches ONE AT A TIME")
    ap.add_argument("--platform", default="linkedin")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()

    entries = gap_entries()

    if args.plan or not (args.local or args.fetch or args.from_dataset or args.x or args.linkedin_batch or args.youtube_titles):
        _plan(entries)
        return 0
    if args.local:
        saved, skipped = run_local(entries, SOURCE_TEXTS.parent)
        print(f"\nlocal: saved {saved}, rejected {skipped} as not-the-document")
    if args.fetch:
        saved, shells, failed = run_fetch(entries, args.limit)
        print(f"\nfetch: saved {saved}, rejected {shells} shells, {failed} unreachable")
    if args.youtube_titles:
        # Every captured entry, not gap_entries(): titles go on captures that exist.
        added, failed = run_youtube_titles(load_entries())
        print(f"youtube titles: added {added}, {failed} not found")
        return 0
    if args.linkedin_batch:
        gaps = set(missing_capture(entries))
        pairs = [(linkedin_feed_url(e.get("source_url")), e["id"]) for e in entries
                 if e.get("id") in gaps and route_for(e) == "apify:linkedin"]
        pairs = [(u, i) for u, i in pairs if u]
        attempts = json.loads(ATTEMPTS.read_text()) if ATTEMPTS.exists() else {}
        batch = next_batch([u for u, _ in pairs], attempts, args.linkedin_batch)
        PENDING_BATCH.write_text(json.dumps({u: i for u, i in pairs if u in batch}, indent=1))
        print(json.dumps(batch))
        retired = sum(1 for u, _ in pairs if attempts.get(u, 0) >= 2)
        print(f"# {len(pairs)} uncaptured LinkedIn posts; {retired} retired after two failed "
              f"attempts; {len(pairs) - retired} still recoverable", file=sys.stderr)
        return 0
    if args.x:
        saved, skipped, failed = run_x_fxtwitter(entries)
        print(f"\nx: saved {saved}, rejected {skipped} as not-the-document, {failed} not found")
    if args.from_dataset:
        items, settled = read_dataset(args.from_dataset)
        saved, skipped = run_from_dataset(entries, args.from_dataset, args.platform, items=items)
        if args.platform == "linkedin" and PENDING_BATCH.exists():
            pending = json.loads(PENDING_BATCH.read_text())
            captured = {u for u, i in pending.items() if (SOURCE_TEXTS / f"{i}.json").exists()}
            attempts = json.loads(ATTEMPTS.read_text()) if ATTEMPTS.exists() else {}
            attempts, keep = finish_batch(list(pending), captured, attempts, settled, returned=len(items))
            ATTEMPTS.write_text(json.dumps(attempts, indent=1))
            if keep:
                print(f"batch: run not finished -- {len(captured)}/{len(pending)} so far, no strikes "
                      f"counted; re-run --from-dataset {args.from_dataset} once it has")
            elif not items:
                PENDING_BATCH.unlink()
                print("batch: the run returned NOTHING -- the actor failed, not the posts; no strikes "
                      "counted. Stop for the day (see the 'no available accounts' note in CRONS.md).")
            else:
                PENDING_BATCH.unlink()
                print(f"batch: {len(captured)}/{len(pending)} recovered; failures counted")
        print(f"\ndataset: saved {saved}, rejected {skipped} as not-the-document")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
