"""Recover the source text for entries that shipped without it.

625 entries carry a blockquote and no captured source text, so nothing can
verify them. The forward gate (`quote_integrity --require-capture`) stops the
backlog growing; this recovers what can still be recovered.

The rule that matters here is that a BAD capture is worse than no capture. A
saved JS shell or cookie wall would make `quote_integrity` report ABSENT for a
sound entry — manufacturing exactly the false accusations that the first run of
that checker produced. So nothing is written unless the text is plausibly the
document, and "contains the quote" is deliberately NOT the test: that would be
circular and would guarantee every capture verifies.
"""

from __future__ import annotations

import json

import pytest

from backfill_source_text import (
    build_record,
    extract_text,
    should_save,
)


# --- turning a page into text ---------------------------------------------------------

def test_extract_strips_tags_and_unescapes():
    html = "<p>It&#39;s <b>governance</b> &amp; purpose</p>"
    assert extract_text(html) == "It's governance & purpose"


def test_extract_drops_script_and_style_bodies():
    """Script bodies are most of a modern page and none of its text."""
    html = "<style>.a{color:red}</style><script>var x='quote';</script><p>Real words</p>"
    assert extract_text(html) == "Real words"


def test_extract_collapses_whitespace_across_tags():
    """A quote spanning two paragraphs must come out as one line.

    The endorsement blurbs on incorruptible.co are split across markup; a raw
    substring test against the HTML found none of them.
    """
    assert extract_text("<p>first half</p>\n\n<p>second half</p>") == "first half second half"


def test_extract_handles_empty_input():
    assert extract_text("") == ""


# --- refusing to save a shell ---------------------------------------------------------

def test_will_not_save_a_js_shell():
    """YouTube returns ~250 characters of extracted text. Saving that would
    make every video entry report ABSENT."""
    entry = {"id": "e", "blockquote": "a" * 80, "attribution": "Someone"}
    assert should_save(entry, "Enable JavaScript to continue") is False


def test_will_not_save_a_cookie_wall_however_long():
    entry = {"id": "e", "blockquote": "a" * 80, "attribution": "Someone"}
    wall = "We use cookies to improve your experience. " * 80
    assert should_save(entry, wall) is False


def test_saves_a_page_that_names_the_author():
    entry = {"id": "e", "blockquote": "x" * 80, "attribution": "Rita McGrath"}
    page = "lorem " * 400 + " an article by Rita McGrath about governance"
    assert should_save(entry, page) is True


def test_saves_a_page_carrying_the_quote():
    entry = {"id": "e", "blockquote": "the ratchet only turns one way", "attribution": "Nobody"}
    page = "lorem " * 400 + " he wrote that the ratchet only turns one way today"
    assert should_save(entry, page) is True


def test_does_not_require_the_quote_to_match():
    """Saving only quote-matching text would make the checker vacuous.

    A capture that proves the entry WRONG is the most valuable kind. The gate
    is "is this the document", never "does this agree with us".
    """
    entry = {"id": "e", "blockquote": "something we claimed", "attribution": "Rita McGrath"}
    page = "lorem " * 400 + " Rita McGrath wrote something entirely different"
    assert should_save(entry, page) is True


# --- the record written to disk -------------------------------------------------------

def test_build_record_has_the_fields_the_checker_reads():
    entry = {"id": "e1", "source_url": "https://example.com/p", "attribution": "A"}
    rec = build_record(entry, "the text", platform="web", captured_at="2026-10-28T00:00:00Z")
    assert rec["entry_id"] == "e1"
    assert rec["source_url"] == "https://example.com/p"
    assert rec["full_text"] == "the text"
    assert rec["platform"] == "web"
    assert rec["chars"] == len("the text")
    assert rec["captured_at"] == "2026-10-28T00:00:00Z"


def test_build_record_marks_how_it_was_recovered():
    """A backfilled capture is weaker evidence than one taken at ship time:
    the page may have changed in the months since. Say so in the record."""
    rec = build_record({"id": "e", "source_url": "u"}, "t", platform="web",
                       captured_at="2026-10-28T00:00:00Z", backfilled=True)
    assert rec["backfilled"] is True


def test_record_round_trips_through_the_checker(tmp_path):
    """The written file must be readable by quote_integrity, not just by us."""
    from quote_integrity import check_entry, Verdict

    entry = {"id": "e", "source_url": "https://example.com/p",
             "blockquote": "the ratchet only turns one way", "attribution": "A"}
    rec = build_record(entry, "he said the ratchet only turns one way", platform="web",
                       captured_at="2026-10-28T00:00:00Z", backfilled=True)
    (tmp_path / "e.json").write_text(json.dumps(rec))
    assert check_entry(entry, archive_dir=tmp_path).verdict is Verdict.EXACT


# --- provenance differs by route ------------------------------------------------------

def test_a_short_post_from_a_url_keyed_dataset_is_saved():
    """The 1200-char floor is an HTML heuristic and must not apply here.

    `should_save` guesses whether a fetched PAGE is the right document, because
    a fetch can land on anything. A dataset keyed by post url is different: we
    asked the scraper for that exact url and it returned that exact url, so
    provenance is established, not inferred. Many real LinkedIn posts are
    300-600 characters — applying the page heuristic would have silently
    dropped most of a 353-entry backfill.
    """
    from backfill_source_text import should_save_known_url

    entry = {"id": "e", "blockquote": "short but real", "attribution": "A"}
    assert should_save_known_url(entry, "Short but real post text.") is True


def test_an_empty_or_trivial_dataset_text_is_still_rejected():
    from backfill_source_text import should_save_known_url

    entry = {"id": "e", "blockquote": "q", "attribution": "A"}
    assert should_save_known_url(entry, "") is False
    assert should_save_known_url(entry, "   ") is False


def test_a_bare_domain_root_is_never_captured():
    """A homepage today is not the page the entry quoted months ago.

    The first backfill run stored kpmg.com, octopus.energy and mishcon.com as
    "source text" because `is_conclusive` saw the company name on its own
    homepage. Those captures can only ever produce false ABSENT verdicts, which
    is the exact harm this module is supposed to avoid.
    """
    from backfill_source_text import route_for

    for u in ("https://kpmg.com/", "https://octopus.energy", "http://www.mishcon.com/"):
        assert route_for({"source_url": u}) == "unstable-url", u


def test_a_url_with_a_path_still_routes_to_fetch():
    from backfill_source_text import route_for

    assert route_for({"source_url": "https://kpmg.com/news/some-article"}) == "fetch"


# --- backfilled captures keep the author's headline -----------------------------
# Two writers made capture records: lib.source_texts.capture() at ship time and
# build_record() here. On 2026-12-07 the first learned to keep author_headline,
# the only source attribution_title is ever written from. This one had to too,
# or every backfilled entry's attribution_title would stay uncheckable.
import backfill_source_text as bst  # noqa: E402


def test_the_dataset_index_keeps_text_and_headline():
    data = [{"linkedinUrl": "https://www.linkedin.com/posts/a_b-activity-1-x",
             "content": "A post long enough to be the document, about governance and mission.",
             "author": {"name": "Ann", "info": "CEO, Example Co"}},
            {"url": "https://x.com/u/status/9", "text": "A tweet long enough to be kept as the document here.",
             "author": {"name": "U", "description": "Investor"}}]
    idx = bst.index_dataset(data)
    li = idx[bst._url_key("https://www.linkedin.com/posts/a_b-activity-1-x")]
    assert li == ("A post long enough to be the document, about governance and mission.", "CEO, Example Co")
    assert idx[bst._url_key("https://x.com/u/status/9")][1] == "Investor"


def test_build_record_carries_the_headline():
    rec = bst.build_record({"id": "e", "source_url": "u"}, "text", platform="linkedin",
                           captured_at="t", author_headline="CEO, Example Co")
    assert rec["author_headline"] == "CEO, Example Co"


def test_supreme_coder_keeps_the_headline_under_occupation():
    # supreme_coder/linkedin-post names it author.occupation, not info.
    data = [{"url": "https://www.linkedin.com/posts/a_b-activity-7-x?utm_source=share",
             "text": "A post long enough to be the document, about governance and mission.",
             "author": {"firstName": "A", "occupation": "Partner, Example"}}]
    assert list(bst.index_dataset(data).values())[0][1] == "Partner, Example"


def test_a_posts_url_and_its_feed_update_form_share_a_key():
    a = bst._url_key("https://www.linkedin.com/posts/chris-ertel_x-activity-7488975491710803968-lZDf")
    b = bst._url_key("https://www.linkedin.com/feed/update/urn:li:activity:7488975491710803968/")
    assert a == b


# --- X posts by status id, free --------------------------------------------------
# 2026-12-07: apidojo/tweet-scraper returned nothing for single tweets -- by
# startUrls, by conversationIds (replies only, never the root), and by a
# since_id/max_id search -- each run exiting in ~3s. api.fxtwitter.com returns
# one tweet's full text and its author's bio by status id, without auth.

def test_fxtwitter_url_from_an_x_or_twitter_status_url():
    assert bst.fxtwitter_url("https://x.com/garrytan/status/2050602968526020843") == \
        "https://api.fxtwitter.com/garrytan/status/2050602968526020843"
    assert bst.fxtwitter_url("https://twitter.com/sgblank/status/2073089903865315793?s=20") == \
        "https://api.fxtwitter.com/sgblank/status/2073089903865315793"
    assert bst.fxtwitter_url("https://www.linkedin.com/posts/x-activity-1") is None


def test_parse_fxtwitter_returns_text_and_bio():
    payload = {"code": 200, "tweet": {"id": "1", "text": "the tweet",
                                      "author": {"name": "G", "description": "President & CEO @ycombinator"}}}
    assert bst.parse_fxtwitter(payload) == ("the tweet", "President & CEO @ycombinator")
    assert bst.parse_fxtwitter({"code": 404, "message": "NOT_FOUND"}) is None


def test_linkedin_batch_uses_the_feed_update_form():
    # supreme_coder/linkedin-post returned 1 of 159 /posts/<slug> URLs and 3 of
    # 3 feed/update URLs on 2026-12-07. Emit the form that works.
    es = [{"id": "a", "source_url": "https://www.linkedin.com/posts/x_y-activity-111-AbCd"},
          {"id": "b", "source_url": "https://www.linkedin.com/posts/z-ugcPost-222-xx"},
          {"id": "c", "source_url": "https://www.linkedin.com/pulse/an-article-abc"}]
    assert bst.linkedin_feed_url(es[0]["source_url"]) == "https://www.linkedin.com/feed/update/urn:li:activity:111/"
    assert bst.linkedin_feed_url(es[1]["source_url"]) == "https://www.linkedin.com/feed/update/urn:li:ugcPost:222/"
    assert bst.linkedin_feed_url(es[2]["source_url"]) is None


# --- a YouTube capture keeps the video's own title -------------------------------
# Entry titles often quote the episode's title ("The Man Who Wrote the Startup
# Bible Has a WARNING for Every Founder"). The show notes do not repeat it, so
# title_quotes.py could not ground it. YouTube's oEmbed endpoint returns it
# with no key, and works while the transcript route is IP-blocked.

def test_youtube_oembed_url():
    assert bst.youtube_oembed_url("https://www.youtube.com/watch?v=nN96nUEgfsI") == \
        "https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=nN96nUEgfsI&format=json"
    assert bst.youtube_oembed_url("https://youtu.be/nN96nUEgfsI") == \
        "https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=nN96nUEgfsI&format=json"
    assert bst.youtube_oembed_url("https://x.com/a/status/1") is None


# --- a post that will not resolve is retired, not retried forever -----------------
# 2026-12-08: the morning batch re-offered 20 posts that had failed the day
# before, and 17 failed again -- deleted, or not visible to anonymous readers.
# Without a memory of attempts the daily batch would spend itself on them.

def test_the_batch_skips_posts_that_failed_twice():
    urls = ["u1", "u2", "u3"]
    assert bst.next_batch(urls, {"u1": 2, "u2": 1}, n=5) == ["u2", "u3"]


def test_an_attempt_that_returned_nothing_is_counted():
    attempts = bst.record_attempts(pending=["u1", "u2"], captured={"u2"}, attempts={"u1": 1})
    assert attempts == {"u1": 2}


def test_share_and_ugcpost_urls_share_a_key_with_their_feed_form():
    for kind in ("share", "ugcPost"):
        a = bst._url_key(f"https://www.linkedin.com/posts/x_slug-{kind}-7425174453350735872-npOa/")
        b = bst._url_key(f"https://www.linkedin.com/feed/update/urn:li:{kind}:7425174453350735872/")
        assert a == b, kind


def test_an_item_is_indexed_under_the_url_that_was_requested_too():
    # LinkedIn answers a share/ugcPost request with a DIFFERENT activity id in
    # `url`; only inputUrl ties the item to the entry that asked for it.
    data = [{"url": "https://www.linkedin.com/posts/a-activity-999-x",
             "inputUrl": "https://www.linkedin.com/feed/update/urn:li:share:123/",
             "text": "A post long enough to be the document, about governance and mission."}]
    idx = bst.index_dataset(data)
    assert bst._url_key("https://www.linkedin.com/posts/b-share-123-y") in idx


# 2026-12-09: the watchdog ingested a batch seconds after launching it. The run
# had not started writing, the read was empty, and all 20 posts took a strike --
# two strikes retire a post forever, so one more early read would have written
# off 20 recoverable posts for a run that never finished. A strike now needs a
# finished run.

def test_an_unfinished_run_counts_no_strikes_and_keeps_the_batch():
    attempts, keep = bst.finish_batch(pending=["u1", "u2"], captured=set(), attempts={"u1": 1},
                                      settled=False)
    assert attempts == {"u1": 1} and keep is True


def test_a_finished_run_counts_its_misses_and_clears_the_batch():
    attempts, keep = bst.finish_batch(pending=["u1", "u2"], captured={"u2"}, attempts={"u1": 1},
                                      settled=True)
    assert attempts == {"u1": 2} and keep is False


def test_a_dataset_whose_run_is_still_going_reads_as_unsettled(monkeypatch):
    monkeypatch.setattr(bst, "_dataset_items", lambda ds: [])
    monkeypatch.setattr(bst, "_dataset_run_status", lambda ds: "RUNNING")
    items, settled = bst.read_dataset("ds")
    assert items == [] and settled is False
    monkeypatch.setattr(bst, "_dataset_run_status", lambda ds: "SUCCEEDED")
    assert bst.read_dataset("ds")[1] is True


# The same morning the run then SUCCEEDED in 12 seconds with zero items. A whole
# batch returning nothing is the actor failing (on 2026-12-07 its account pool
# ran dry), not twenty posts each failing; it costs no post a strike.
def test_a_finished_run_that_returned_nothing_counts_no_strikes():
    attempts, keep = bst.finish_batch(pending=["u1", "u2"], captured=set(), attempts={"u1": 1},
                                      settled=True, returned=0)
    assert attempts == {"u1": 1} and keep is False
