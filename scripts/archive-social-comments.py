#!/usr/bin/env python3
"""
scripts/archive-social-comments.py

Builds the local archive of short, quotable social comments about Incorruptible —
raw material for social posts, never shipped to the timeline.

Two input shapes:
  --platform linkedin  Apify harvestapi/linkedin-post-search (posts, plus
                       `comments` arrays when scrapeComments=true)
  --platform twitter   Apify apidojo/tweet-scraper (@ericries mentions/replies)

Anchor-passing items go to a queue; Claude classifies them in the cron turn and
re-runs with --apply-verdicts. Verified records append to
data/archive/linkedin-comments/YYYY-MM-DD.json.

The directory keeps its linkedin-comments name for continuity with the site's
reader-quote pipeline (src/lib/reader-quotes.ts, scripts/promote-reader-quotes.py);
the per-record `platform` field is what distinguishes sources now.

Local-only archive (gitignored) — never pushed to the site. Downstream: the
social-media agent turns these into quote cards + schedules them via Buffer.

Schema per record is documented in
  data/archive/linkedin-comments/FORMAT-NOTES.md
and reference_linkedin_comment_archive.md in memory.

Usage:
  python3 scripts/archive-social-comments.py <scan.json> [--platform linkedin|twitter] [--scan-source=name]
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scan_state import write_watermark  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_DIR = ROOT / "data" / "archive" / "linkedin-comments"

# Every lane that feeds this archive, and the two things a lane decides.
# moves_clock: judging it is evidence the Mon/Wed/Fri comment-archive job ran,
#   so it writes the `linkedin-comments` watermark scan_catchup reads.
# erics_feed: comments here sit under Eric's own posts and inherit the book.
# One table, because on 2026-12-09 the clock keyed this lane on one spelling
# and the anchor rule on another, so no label satisfied both, and the job ran
# but was reported missed. An unknown label is refused at the command line.
LANES = {
    "linkedin-comments-author":  {"moves_clock": True,  "erics_feed": True},
    "linkedin-comments-keyword": {"moves_clock": True,  "erics_feed": False},
    "linkedin-keyword":          {"moves_clock": False, "erics_feed": False},
    "linkedin-keyword-bare":     {"moves_clock": False, "erics_feed": False},
    "linkedin-mentions":         {"moves_clock": False, "erics_feed": False},
    "twitter-mentions":          {"moves_clock": False, "erics_feed": False},
}
ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
ENTRIES_DIR = ROOT / "content" / "entries"
CROSS_POSTS = ROOT / "data" / "cross-posts.json"

# ---- Book-anchor gate ----
# The script emits every anchor-passing item (post/comment mentioning
# Incorruptible / Eric Ries / @ericries, OR under a book-anchored parent,
# OR from Eric's author feed) to:
#   data/archive/linkedin-comments/.llm-queue.json
# The daily cron prompt tells Claude to read that queue, classify each item
# in-turn using its own judgment, and re-run this script with
# `--apply-verdicts <path>` to append verified records to today's archive.
#
# No external LLM API is called and no regex classifier runs. The single
# source of truth for "is this superlative praise?" is Claude's own
# inference in the cron turn (regex retired 2026-09-25 as redundant with
# in-turn classification).

BOOK_ANCHOR_RE = re.compile(
    r"\b(incorruptible|eric\s*ries|@ericries|@ericriesactual)\b",
    re.IGNORECASE,
)

LLM_QUEUE_PATH = ARCHIVE_DIR / ".llm-queue.json"
# Candidates judged and rejected, with the reason. A skip used to be recorded
# nowhere, so the same rejects returned to the queue every run and the cron
# prompt had to ask for consistency across nights from memory. Recording the
# judgment makes it structural, and gives `_apply_verdicts_mode` the evidence
# it needs to tell "judged everything, kept nothing" from "called with
# nothing" — see docs/postmortems/2026-10-31-the-sidebar-remembered-in-prose.md
# Deliberately OUTSIDE data/archive/, which is gitignored. This is a judgment
# ledger, not raw scraped material: it has to survive a change of machine, like
# data/ondisk-image-skips.json, which is the same pattern for image matches.
# CLAUDE.md: "Everything the scanner needs lives in this repository."
SKIPPED_PATH = ROOT / "data" / "comment-skips.json"

# Emoji ranges we care about (BMP + supplemental plane pictographs). Also
# catches ⭐/🌟 (U+2B50/U+1F31F) and other common social punctuation.
EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F600-\U0001F64F"
    "\U0001F900-\U0001F9FF"
    "]",
    re.UNICODE,
)

URL_RE = re.compile(r"https?://\S+")
COMMENT_URN_RE = re.compile(r"commentUrn=urn%3Ali%3Acomment%3A%28[^)]+%2C(\d+)%29", re.IGNORECASE)
ACTIVITY_ID_RE = re.compile(r"activity[-:](\d+)", re.IGNORECASE)


def _rel(path: Path) -> str:
    """Repo-relative path for display, falling back to the absolute one.

    `Path.relative_to` raises when the target is outside ROOT. That turned a
    cosmetic log line into a hard failure *after* the archive had already been
    written, which is the worst possible place for it.
    """
    try:
        return str(Path(path).relative_to(ROOT))
    except ValueError:
        return str(path)


def _substantive_text(text: str) -> str:
    """Strip URLs and emoji so the quality gate measures real words, not padding."""
    if not text:
        return ""
    stripped = URL_RE.sub("", text)
    stripped = EMOJI_RE.sub("", stripped)
    return re.sub(r"\s+", " ", stripped).strip()


def _stable_identifier(*, kind: str, permalink: str | None, raw_id: str | None) -> str | None:
    """Prefer the URL-embedded LinkedIn activity/comment id — the raw `id` field
    varies across harvestapi scan modes for the same underlying object.

    For a comment we prefer the comment id embedded in `commentUrn=`. For a
    post we prefer the numeric part of `activity-<id>-` in the URL slug.
    Falls back to `raw_id` when the URL doesn't include a stable token.
    """
    if permalink:
        if kind == "comment":
            m = COMMENT_URN_RE.search(permalink)
            if m:
                return f"comment:{m.group(1)}"
        # for both posts and comments, activity id is the container id
        m = ACTIVITY_ID_RE.search(permalink)
        if m:
            return f"{'comment' if kind == 'comment' else 'activity'}:{m.group(1)}" if kind == "comment" else f"activity:{m.group(1)}"
    if raw_id:
        return f"{kind}:{raw_id}"
    return None





def has_emoji(text: str) -> bool:
    return bool(EMOJI_RE.search(text or ""))


def _sentence_span_containing(text: str, needle: str) -> str:
    """Return the sentence-like span of `text` that contains `needle`.

    We split on . ? ! or newlines and pick the smallest contiguous chunk that
    contains the needle. If we cannot find it (e.g. needle is emojis or
    matched span crosses sentence boundaries), fall back to the full text.
    """
    if not text or not needle:
        return text or ""
    # Preserve indexes: split by regex on sentence terminators + newlines.
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    parts = [p.strip() for p in parts if p and p.strip()]
    lower_needle = needle.lower()
    best = None
    for p in parts:
        if lower_needle in p.lower():
            if best is None or len(p) < len(best):
                best = p
    return best or text.strip()


# ---- normalization ----

def _get(d: dict | None, *keys):
    if not d:
        return None
    for k in keys:
        if k in d and d[k] is not None:
            return d[k]
    return None


def _author_from(actor_or_author: dict | None) -> dict:
    a = actor_or_author or {}
    return {
        "name": a.get("name"),
        "headline": a.get("position") or a.get("info"),
        "profile_url": a.get("linkedinUrl"),
    }


def _post_permalink(post: dict) -> str | None:
    return _get(post, "linkedinUrl", "shareLinkedinUrl", "url")


def _comment_permalink(cmt: dict) -> str | None:
    return _get(cmt, "linkedinUrl", "url")


# ---- dedupe against already-shipped entries ----

def _load_known_source_urls() -> set[str]:
    urls: set[str] = set()
    if ENTRIES_DIR.exists():
        for f in ENTRIES_DIR.glob("*.json"):
            try:
                d = json.loads(f.read_text())
            except Exception:
                continue
            u = d.get("source_url")
            if u:
                urls.add(u.rstrip("/"))
            for extra in d.get("source_urls") or []:
                if isinstance(extra, dict) and extra.get("url"):
                    urls.add(extra["url"].rstrip("/"))
    if CROSS_POSTS.exists():
        try:
            cp = json.loads(CROSS_POSTS.read_text())
            for item in cp if isinstance(cp, list) else cp.values():
                u = item.get("source_url") if isinstance(item, dict) else None
                if u:
                    urls.add(u.rstrip("/"))
        except Exception:
            pass
    return urls


def _load_known_author_names() -> set[str]:
    names: set[str] = set()
    if ENTRIES_DIR.exists():
        for f in ENTRIES_DIR.glob("*.json"):
            try:
                d = json.loads(f.read_text())
            except Exception:
                continue
            n = (d.get("attribution") or "").strip()
            if n:
                names.add(n.lower())
    return names


def _already_have(permalink: str | None, author_name: str | None,
                  known_urls: set[str], known_names: set[str]) -> bool:
    if permalink and permalink.rstrip("/") in known_urls:
        return True
    if author_name and author_name.strip().lower() in known_names:
        return True
    return False






# ---- Twitter/X ---------------------------------------------------------------------
# Added 2026-10-20 at Eric's request: "you can add the twitter and cardono
# comments to the comment archive. expand it to include cases like that."
#
# The X material is the same kind as the LinkedIn lane and sometimes better —
# Kevin Payne's replies to Eric ("Metrics outlive principles. Once the dashboard
# rewards extraction, the people who remember why the company worked stop getting
# promoted") are sharper than most of what the LinkedIn sweep returns. Engagement
# is deliberately not a gate: these feed social posts, not the timeline, so a
# zero-like reply with a great sentence is worth more than a popular "congrats!".
#
# "Cases like that" also widens what qualifies beyond superlatives, to any
# observation that uses the book's argument. That judgment stays in the cron turn
# — this file only decides what is worth a human look.

ERIC_HANDLES = {"ericries", "ericriesactual"}


def _twitter_author(a: dict | None) -> dict:
    a = a or {}
    return {
        "name": a.get("name") or a.get("userName") or "",
        "headline": a.get("description") or "",
        "profile_url": a.get("url") or (f"https://x.com/{a['userName']}" if a.get("userName") else None),
        "followers": a.get("followers"),
    }


def _twitter_date(raw: str | None) -> str | None:
    """Twitter's "Tue Oct 20 23:02:09 +0000 2026" to ISO, or the raw value back.

    Never drop a record over a date: the text is the thing being archived.
    """
    if not raw:
        return None
    try:
        return datetime.datetime.strptime(raw, "%a %b %d %H:%M:%S %z %Y").isoformat()
    except (ValueError, TypeError):
        return raw


def queue_from_tweets(items: list[dict], *, scan_source: str, seen: set[str]) -> list[dict]:
    """Anchor-passing tweets, in the same queue shape as the LinkedIn path."""
    by_id = {str(t.get("id")): t for t in items if t.get("id")}
    out: list[dict] = []
    for t in items:
        if t.get("isRetweet"):
            continue
        author = t.get("author") or {}
        if (author.get("userName") or "").lower() in ERIC_HANDLES:
            continue          # Eric's own posts are never archive candidates
        text = (t.get("text") or t.get("fullText") or "").strip()
        if not text:
            continue

        # A reply to Eric inherits the book context exactly as a comment on his
        # LinkedIn feed does — his best repliers never name the book.
        anchored = (
            BOOK_ANCHOR_RE.search(text)
            or (t.get("inReplyToUsername") or "").lower() in ERIC_HANDLES
        )
        if not anchored:
            continue

        ident = f"tweet:{t.get('id')}"
        if ident in seen:
            continue

        parent = by_id.get(str(t.get("inReplyToId") or t.get("conversationId") or ""))
        parent_meta = None
        if parent is not None and str(parent.get("id")) != str(t.get("id")):
            parent_meta = {
                "text": (parent.get("text") or parent.get("fullText") or "").strip(),
                "permalink": parent.get("url") or parent.get("twitterUrl"),
                "author": _twitter_author(parent.get("author")),
            }

        out.append({
            "identifier": ident,
            "platform": "twitter",
            "kind": "comment",
            "source_scan": scan_source,
            "text": text,
            "permalink": t.get("url") or t.get("twitterUrl"),
            "posted_at": _twitter_date(t.get("createdAt")),
            "reactions": t.get("likeCount"),
            "comments_count": t.get("replyCount"),
            "author": _twitter_author(author),
            "parent_post": parent_meta,
        })
    return out


def normalize_post_meta(post: dict) -> dict:
    """A compact snapshot of a post for use as parent_post context on a comment record."""
    return {
        "author": _author_from(post.get("author") or post.get("actor")),
        "permalink": _post_permalink(post),
        "content_preview": ((post.get("content") or post.get("commentary") or "")[:240]).strip(),
    }


def _load_skipped() -> list[dict]:
    """Previously judged-and-rejected candidates."""
    try:
        return json.loads(SKIPPED_PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return []


def _skipped_identifiers() -> set[str]:
    return {r.get("identifier") for r in _load_skipped() if r.get("identifier")}


def _skip_rows(verdicts: list[dict], *, urls: dict[str, str], now_iso: str) -> list[dict]:
    """One record per skip verdict, carrying the post's URL as well as its id.

    Until 2026-12-07 a skip record held only the identifier, so anything that
    knew a post by URL -- the weekly recall audit -- could not tell a judged
    post from an unseen one. See judged() below for the records written before.
    """
    rows = []
    for v in verdicts:
        if v.get("decision") != "skip" or not v.get("identifier"):
            continue
        row = {"identifier": v["identifier"]}
        if urls.get(v["identifier"]):
            row["url"] = urls[v["identifier"]]
        row["reason"] = (v.get("reason") or "").strip() or "(no reason given)"
        row["skipped_at"] = now_iso
        rows.append(row)
    return rows


_X_STATUS_RE = re.compile(r"(?:x|twitter)\.com/[^/]+/status/(\d+)", re.IGNORECASE)


def identifiers_for_url(url: str) -> list[str]:
    """Every identifier this archive could have filed `url` under.

    Uses the same rules _stable_identifier and the tweet path use, so a URL
    and its record are compared on the archive's own terms.
    """
    out: list[str] = []
    if not url:
        return out
    m = _X_STATUS_RE.search(url)
    if m:
        return [f"tweet:{m.group(1)}"]
    for kind in ("comment", "post"):
        ident = _stable_identifier(kind=kind, permalink=url, raw_id=None)
        if ident and ident not in out:
            out.append(ident)
    return out


def judged(url: str) -> str | None:
    """'kept', 'skipped: <reason>', or None if no verdict was ever recorded.

    The weekly recall audit asks this of every post production returned.
    On 2026-12-06 it compared URLs to identifiers by hand, matched nothing,
    and all 27 posts were re-read as if new.
    """
    idents = set(identifiers_for_url(url))
    if not idents:
        return None
    for r in _load_skipped():
        if r.get("identifier") in idents or (url and r.get("url") == url):
            return f"skipped: {r.get('reason')}"
    if ARCHIVE_DIR.exists():
        for f in ARCHIVE_DIR.glob("*.json"):
            if f.name.startswith("."):
                continue
            try:
                for r in json.loads(f.read_text()):
                    if r.get("identifier") in idents:
                        return "kept"
            except (json.JSONDecodeError, OSError):
                continue
    return None


def _record_skips(rows: list[dict]) -> int:
    """Append skip judgments, newest last, without duplicating one."""
    if not rows:
        return 0
    existing = _load_skipped()
    known = {r.get("identifier") for r in existing}
    fresh = [r for r in rows if r.get("identifier") not in known]
    if fresh:
        SKIPPED_PATH.parent.mkdir(parents=True, exist_ok=True)
        SKIPPED_PATH.write_text(json.dumps(existing + fresh, indent=2, ensure_ascii=False))
    return len(fresh)


def _load_seen_identifiers() -> set[str]:
    """Return every `identifier` present in any archive file so far, so the
    same post/comment isn't re-captured on a later scan."""
    seen: set[str] = set()
    for f in ARCHIVE_DIR.glob("*.json"):
        # Skip hidden files (e.g. .llm-queue.json — that's the pending-classification
        # queue, not archived records)
        if f.name.startswith("."):
            continue
        try:
            for r in json.loads(f.read_text()):
                ident = r.get("identifier")
                if ident:
                    seen.add(ident)
        except Exception:
            pass
    return seen


def _apply_verdicts_mode(verdicts_path: Path) -> int:
    """Second-pass entry point. Read a JSON list of LLM verdicts from Claude's
    cron turn and append them to today's archive as `<llm>`-flagged records.

    Verdict schema (each item):
      {
        "identifier": "comment:1234567" or "activity:1234567" or "post:...",
        "kind": "post" | "comment",
        "source_scan": "linkedin-keyword" | "linkedin-author-eries",
        "text": "<full text of the item>",
        "pull_quote": "<verbatim short pull-quote, <=360 chars>",
        "permalink": "https://linkedin.com/...",
        "posted_at": "2026-09-24T..." (or null),
        "reactions": 12 (or null),
        "comments_count": 3 (or null),
        "author": {"name": "...", "headline": "...", "profile_url": "..."},
        "parent_post": {...} | null
      }
    """
    verdicts = json.loads(verdicts_path.read_text())
    if not isinstance(verdicts, list):
        print("verdicts JSON must be a list", file=sys.stderr)
        return 2

    # A pull_quote that is not a substring of its own text is a quote the person
    # did not write. The prompt has said since October that an assert in the
    # verdict-writing script makes this impossible — but that script is a scratch
    # file rewritten every cycle, so it was a habit, not a mechanism. On
    # 2026-11-09 the habit held and the apply ran anyway (a curly apostrophe
    # against a straight one), and an audit then found 16 older records the same
    # way: spans lifted and tidied with a capital or a full stop the writer never
    # used. Refuse the whole file rather than write a partial batch.
    nonverbatim = [
        (v.get("identifier"), v.get("pull_quote"))
        for v in verdicts
        if v.get("decision") != "skip"
        and (v.get("pull_quote") or "").strip()
        and (v.get("pull_quote") or "").strip() not in (v.get("text") or "")
    ]
    if nonverbatim:
        for ident, pq in nonverbatim:
            print(f"NOT VERBATIM {ident}: {pq!r} is not a substring of its own text",
                  file=sys.stderr)
        print(f"Refusing all {len(verdicts)} verdict(s). Slice the span out of the "
              f"text by index rather than retyping it.", file=sys.stderr)
        return 1

    known_urls = _load_known_source_urls()
    known_names = _load_known_author_names()
    seen_identifiers = _load_seen_identifiers()

    today = datetime.date.today().isoformat()
    archive_path = ARCHIVE_DIR / f"{today}.json"
    existing: list[dict] = json.loads(archive_path.read_text()) if archive_path.exists() else []

    now_iso = (datetime.datetime.now(datetime.UTC)
               .replace(microsecond=0, tzinfo=None).isoformat() + "Z")
    # Read the queue NOW: it is deleted further down, the watermark decision at
    # the end needs its lane map, and the skip rows need its permalinks.
    lanes: dict[str, str] = {}
    urls: dict[str, str] = {}
    if LLM_QUEUE_PATH.exists():
        try:
            for item in json.loads(LLM_QUEUE_PATH.read_text()):
                if item.get("identifier"):
                    lanes[item["identifier"]] = str(item.get("source_scan") or "")
                    if item.get("permalink"):
                        urls[item["identifier"]] = str(item["permalink"])
        except (json.JSONDecodeError, OSError):
            lanes, urls = {}, {}
    recorded_skips = _record_skips(_skip_rows(verdicts, urls=urls, now_iso=now_iso))
    # Keep the whole judged set, skips included: the watermark decision below
    # needs to know which LANE fed these, and `verdicts` is about to lose the
    # skips.
    verdicts_seen = list(verdicts)
    verdicts = [v for v in verdicts if v.get("decision") != "skip"]

    added = 0
    skipped_seen = 0
    skipped_short = 0
    for v in verdicts:
        ident = v.get("identifier")
        text = v.get("text") or ""
        if not ident or not text:
            continue
        if ident in seen_identifiers:
            skipped_seen += 1
            continue
        substantive = _substantive_text(text)
        # A verdict has already been through judgment in the cron turn, so this
        # floor's only remaining job is to reject an empty or emoji-only record.
        # It was 12 characters, which silently dropped "Great book!" (11) on
        # 2026-10-23 after it had been judged a keeper — Eric: "please include
        # all two-word superlatives for use in future social media posters.
        # 'excellent book!!' definitely counts."
        if len(substantive) < 4:
            skipped_short += 1
            continue
        quote = (v.get("pull_quote") or "").strip() or _sentence_span_containing(text, "")[:360]
        author = v.get("author") or {}
        rec = {
            "captured_at": (datetime.datetime.now(datetime.UTC)
                            .replace(microsecond=0, tzinfo=None).isoformat() + "Z"),
            "source_scan": v.get("source_scan") or "unknown",
            # Added 2026-10-20 when the archive gained Twitter/X. Records written
            # before that have no platform key; readers should default to
            # "linkedin", which is what every one of them is.
            "platform": v.get("platform") or "linkedin",
            "item_kind": v.get("kind") or "comment",
            "identifier": ident,
            "superlative_matches": ["<llm>"],
            "full_text": text,
            "pull_quote": quote,
            # Carried from the verdict, not assumed. FORMAT-NOTES item 6 asks
            # for this because it changes how the social agent attributes the
            # card; writing a literal False made it an untrue field rather
            # than a missing one, on 200 of 208 records.
            "quotes_the_book": bool(v.get("quotes_the_book")),
            "has_emoji": has_emoji(text),
            "low_confidence": len(substantive) < 40,
            "already_have": _already_have(
                v.get("permalink"), author.get("name"),
                known_urls, known_names,
            ),
            "author": author,
            "permalink": v.get("permalink"),
            "posted_at": v.get("posted_at"),
            "reactions": v.get("reactions"),
            "comments_count": v.get("comments_count"),
            "parent_post": v.get("parent_post"),
        }
        seen_identifiers.add(ident)
        existing.append(rec)
        added += 1

    archive_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False))
    # Clear the queue file after applying.
    if LLM_QUEUE_PATH.exists():
        LLM_QUEUE_PATH.unlink()
    print(
        f"Applied {added} LLM-verified records (skipped: seen={skipped_seen}, "
        f"short={skipped_short}), recorded {recorded_skips} skip judgment(s) "
        f"to {_rel(archive_path)}. Queue cleared."
    )

    # The job records its own completion rather than relying on a final
    # line of the prompt being read. The watermark was missing entirely
    # until 2026-10-20, so scan_catchup reported this job as never run.
    #
    # Evidence that judgment happened, which a keeper is only one form of. An
    # all-skip cycle is a completed cycle and the common case for this lane; an
    # empty verdicts file is not, and still claims nothing about the window.
    # ...but only when the judgment came from the comment-archive lanes. The
    # daily scans also feed this queue with comments found incidentally on
    # keyword and mention posts, and those are a shallower thing: they say
    # nothing about whether the Mon/Wed/Fri author-feed pull happened. Letting
    # them write this watermark hid a missed Friday pull on 2026-11-27 and a
    # missed Wednesday pull on 2026-12-02, both found by listing the archive
    # files rather than by scan_catchup, which is the check that exists to
    # find them.
    # The queue carries source_scan on every item, skips included, so look the
    # lane up there rather than on the verdict rows -- a hand-written skip row
    # is usually just {identifier, decision, reason}. When the queue cannot say
    # (no queue on disk, as in tests), fall through to writing: a missing
    # watermark reports the lane overdue forever, which is the worse failure.
    judged = [v.get("identifier") for v in verdicts_seen if v.get("identifier")]
    resolved = [lanes[i] for i in judged if i in lanes]
    from_comment_archive = (
        not resolved
        or any(LANES.get(l, {}).get("moves_clock") for l in resolved)
    )
    if (added or recorded_skips) and from_comment_archive:
        write_watermark(
            "linkedin-comments",
            datetime.datetime.now(datetime.UTC)
            .replace(microsecond=0, tzinfo=None).isoformat() + "Z",
        )
    return 0


def parse_args(argv=None):
    return _parser().parse_args(argv)


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?",
                    help="Path to Apify scan JSON (post items array). Omit when using --apply-verdicts.")
    ap.add_argument("--scan-source", default=None, choices=sorted(LANES),
                    help="Which lane this scan is; see LANES.")
    ap.add_argument("--platform", default="linkedin", choices=["linkedin", "twitter"],
                    help="Input shape: harvestapi LinkedIn posts, or apidojo tweets.")
    ap.add_argument("--apply-verdicts", metavar="PATH",
                    help="Second-pass mode: read a JSON list of LLM verdicts from Claude's cron turn and append them as <llm>-flagged records.")
    ap.add_argument("--judged", nargs="+", metavar="URL",
                    help="Recall-audit mode: print each URL's recorded verdict (kept / skipped: why / UNJUDGED).")
    return ap


def main() -> int:
    ap = _parser()
    args = ap.parse_args()

    if args.judged:
        unjudged = 0
        for u in args.judged:
            v = judged(u)
            unjudged += v is None
            print(f"{v or 'UNJUDGED':<40.40s}  {u}")
        print(f"\n{len(args.judged) - unjudged}/{len(args.judged)} judged, {unjudged} never given a verdict")
        return 0

    if args.apply_verdicts:
        return _apply_verdicts_mode(Path(args.apply_verdicts))

    if not args.input:
        ap.error("input JSON is required unless --apply-verdicts is used")
    if not args.scan_source:
        ap.error("--scan-source is required: name the lane (see LANES)")

    data = json.loads(Path(args.input).read_text())
    items = data if isinstance(data, list) else data.get("items", [])

    known_urls = _load_known_source_urls()
    known_names = _load_known_author_names()
    seen_identifiers = _load_seen_identifiers()

    today = datetime.date.today().isoformat()
    archive_path = ARCHIVE_DIR / f"{today}.json"
    existing: list[dict] = []
    if archive_path.exists():
        existing = json.loads(archive_path.read_text())

    if args.platform == "twitter":
        llm_queue = queue_from_tweets(items, scan_source=args.scan_source, seen=seen_identifiers)
        print(f"Scanned {len(items)} tweets.")
    else:
        llm_queue = queue_from_posts(items, scan_source=args.scan_source, seen=seen_identifiers,
                                     verbose=True)

    return _persist_queue(llm_queue)


def is_post(item: dict) -> bool:
    """Posts carry an `author`; comments carry an `actor` and a `postId`.

    harvestapi emits every comment TWICE — nested under its post, and again as
    a flat top-level sibling. Both land in the same list, so the only reliable
    way to tell them apart is the shape of the item itself.
    """
    return bool(item.get("author"))


def count_by_shape(items: list[dict]) -> tuple[int, int]:
    """(posts, comments) measured from the data, not from the list length.

    The old counter was `scanned_posts += 1` inside `for post in items`, so it
    reported "Scanned 250 posts" for a pull containing 40. The number took its
    meaning from the loop variable's name rather than from anything observed.
    """
    posts = [i for i in items if is_post(i)]
    nested = sum(len(p.get("comments") or []) for p in posts)
    flat = sum(1 for i in items if not is_post(i))
    # The two representations describe the same comments; count them once.
    return len(posts), max(nested, flat)


def queue_from_posts(items: list[dict], *, scan_source: str, seen: set[str],
                     verbose: bool = False) -> list[dict]:
    """Anchor-passing LinkedIn posts and comments, as queue records."""
    scanned_posts, scanned_comments = count_by_shape(items)
    llm_queue: list[dict] = []

    # Index posts by id first, so a flat comment encountered BEFORE its post
    # can still resolve its parent. Previously the flat record was treated as a
    # post, queued with parent_post None, and won the identifier dedup over the
    # nested record that knew its parent — because the stream usually starts
    # with a comment.
    posts_by_id = {str(i.get("id")): i for i in items if is_post(i)}

    for item in items:
        if not is_post(item):
            _queue_comment(item, posts_by_id.get(str(item.get("postId"))),
                           scan_source=scan_source, seen=seen, queue=llm_queue)
            continue
        post = item

        post_text = post.get("content") or post.get("commentary") or ""
        if post_text and BOOK_ANCHOR_RE.search(post_text):
            permalink = _post_permalink(post)
            kind = "comment" if permalink and "commentUrn=" in permalink else "post"
            ident = _stable_identifier(
                kind=kind, permalink=permalink,
                raw_id=_get(post, "id", "postId", "entityId"),
            )
            if ident and ident not in seen:
                llm_queue.append({
                    "identifier": ident,
                    "platform": "linkedin",
                    "kind": kind,
                    "source_scan": scan_source,
                    "text": post_text,
                    "permalink": permalink,
                    "posted_at": (post.get("postedAt") or {}).get("date") or post.get("createdAt"),
                    "reactions": (post.get("engagement") or {}).get("likes"),
                    "comments_count": (post.get("engagement") or {}).get("comments"),
                    "author": _author_from(post.get("author") or post.get("actor")),
                    "parent_post": None,
                })

        for cmt in post.get("comments") or []:
            _queue_comment(cmt, post, scan_source=scan_source, seen=seen, queue=llm_queue)

    if verbose:
        print(f"Scanned {scanned_posts} posts / {scanned_comments} comments.")
        orphans = [r for r in llm_queue
                   if r.get("kind") == "comment" and not r.get("parent_post")]
        if orphans:
            # Loud, because an empty parent_post is indistinguishable at
            # classification time from a comment that never needed context.
            print(f"  WARNING: {len(orphans)} comment(s) have an unresolved parent "
                  f"post — their postId was not in this pull:")
            for r in orphans[:5]:
                print(f"    {r.get('parent_post_id')}  {(r.get('text') or '')[:60]}")
    return llm_queue


def _queue_comment(cmt: dict, post: dict | None, *, scan_source: str,
                   seen: set[str], queue: list[dict]) -> None:
    """Append one comment record, with its parent resolved where possible.

    Called for BOTH representations the actor emits — the nested one and the
    flat sibling. They produce the same stable identifier, so whichever arrives
    first wins the dedup; both now carry the parent, so order no longer decides
    whether context survives.
    """
    ctext = cmt.get("commentary") or cmt.get("text") or ""
    if not ctext:
        return
    post_text = (post or {}).get("content") or (post or {}).get("commentary") or ""
    # Comments on Eric's OWN feed inherit book context from the parent. On
    # keyword scans, comments under a book-anchored parent post also inherit
    # anchor. Otherwise, the comment itself must name the book.
    comment_anchor = (
        BOOK_ANCHOR_RE.search(ctext)
        or LANES.get(scan_source, {}).get("erics_feed")
        or BOOK_ANCHOR_RE.search(post_text or "")
    )
    if not comment_anchor:
        return

    cmt_permalink = _comment_permalink(cmt)
    ident = _stable_identifier(
        kind="comment", permalink=cmt_permalink, raw_id=_get(cmt, "id", "urn"),
    )
    if not ident or ident in seen:
        return
    # Already queued from the other representation in this same pass.
    if any(r.get("identifier") == ident for r in queue):
        if post is not None:
            for r in queue:
                if r.get("identifier") == ident and not r.get("parent_post"):
                    r["parent_post"] = normalize_post_meta(post)
        return

    queue.append({
        "identifier": ident,
        "platform": "linkedin",
        "kind": "comment",
        "source_scan": scan_source,
        "text": ctext,
        "permalink": cmt_permalink,
        "posted_at": cmt.get("createdAt") or (cmt.get("postedAt") or {}).get("date"),
        "reactions": (cmt.get("engagement") or {}).get("likes"),
        "comments_count": (cmt.get("engagement") or {}).get("comments"),
        "author": _author_from(cmt.get("actor") or cmt.get("author")),
        "parent_post": normalize_post_meta(post) if post else None,
        # Kept even when the post resolved, so a record whose parent could not
        # be found says WHICH post is missing rather than looking like a
        # comment nobody needed context for.
        "parent_post_id": str(cmt.get("postId")) if cmt.get("postId") else None,
    })


def _persist_queue(llm_queue: list[dict]) -> int:
    """Merge new candidates into the pending queue for the cron-turn second pass."""
    existing_queue: list[dict] = []
    if LLM_QUEUE_PATH.exists():
        try:
            existing_queue = json.loads(LLM_QUEUE_PATH.read_text())
        except Exception:
            existing_queue = []
    # Dedup queue by identifier across both scan sources.
    seen_q = {q.get("identifier") for q in existing_queue if q.get("identifier")}
    seen_q |= _skipped_identifiers()
    fresh = [q for q in llm_queue if q.get("identifier") and q["identifier"] not in seen_q]
    merged_queue = existing_queue + fresh
    LLM_QUEUE_PATH.write_text(json.dumps(merged_queue, indent=2, ensure_ascii=False))
    if merged_queue:
        # COUNT WHAT CROSSED THE BOUNDARY, not what was offered. This said
        # len(llm_queue) until 2026-11-11, so a run that built 15 candidates and
        # admitted 1 printed "15 new candidates added (1 total pending)" — two
        # numbers that cannot both be true, which cost a cycle proving that the
        # other fourteen had merely been judged on earlier days. Same lesson as
        # count_by_shape: a number means what was measured, not what it sat next to.
        dropped = len(llm_queue) - len(fresh)
        seen_note = f", {dropped} already judged" if dropped else ""
        print(
            f"LLM queue: {len(fresh)} new candidate{'' if len(fresh) == 1 else 's'} added"
            f"{seen_note} ({len(merged_queue)} total pending). "
            f"Claude should now classify {_rel(LLM_QUEUE_PATH)} and re-run with "
            f"--apply-verdicts <path-to-verdicts.json>."
        )
    else:
        print("LLM queue empty (no anchor-passing candidates without regex hits).")

    return 0


if __name__ == "__main__":
    sys.exit(main())
