"""Eric's reposts are his own signal that a post is book-related.

2026-12-11: Eric asked whether we always scan his LinkedIn reposts. We did
not. Only the Mon/Wed/Fri comment-archive pull saw them, and it never feeds
the timeline; the daily scans saw a reposted post only if its own text named
the book or tagged him, and never knew he had reposted it. 152 reposts from
late October, about 45 on the timeline, six invisible to every daily lane.
"""
from __future__ import annotations

import json

import pytest

import reposts as rp

ERIC = {"name": "Eric Ries"}


def _post(url, author, text, header=None, repost=None, date="2026-12-10"):
    d = {"linkedinUrl": url, "author": {"name": author, "info": "Founder"}, "content": text,
         "postedAt": {"date": date + "T10:00:00Z"}}
    if header:
        d["header"] = {"text": header}
    if repost:
        d["repost"] = repost
    return d


PLAIN = _post("https://www.linkedin.com/posts/marc_a-worthwhile-read-activity-7500000000000000001-xY",
              "Marc Levy", "A worthwhile and timely read.", header="Eric Ries reposted this")
QUOTE = _post("https://www.linkedin.com/posts/eries_congrats-activity-7500000000000000002-ab", "Eric Ries",
              "Huge congrats", repost={"linkedinUrl": "https://www.linkedin.com/posts/rick_activity-7500000000000000003-cd",
                                       "author": {"name": "Rick Klau"}, "content": "A little over 22 years ago"})
OWN = _post("https://www.linkedin.com/posts/eries_news-activity-7500000000000000004-ef", "Eric Ries", "My own post")
SELF = _post("https://www.linkedin.com/posts/eries_again-activity-7500000000000000005-gh", "Eric Ries", "Again",
             header="Eric Ries reposted this")


def test_a_plain_repost_is_a_candidate_under_its_own_url():
    c = rp.candidates([PLAIN])
    assert [x["url"] for x in c] == [PLAIN["linkedinUrl"]]
    assert c[0]["author"] == "Marc Levy" and c[0]["kind"] == "repost"


def test_a_quote_share_offers_the_inner_post_and_carries_erics_note():
    c = rp.candidates([QUOTE])
    assert [x["url"] for x in c] == [QUOTE["repost"]["linkedinUrl"]]
    assert c[0]["eric_note"] == "Huge congrats" and c[0]["kind"] == "quote-share"


def test_erics_own_posts_are_not_candidates():
    assert rp.candidates([OWN, SELF]) == []


def test_the_same_post_in_several_pulls_is_one_candidate():
    assert len(rp.candidates([PLAIN, dict(PLAIN), PLAIN])) == 1


def test_a_shipped_post_is_dropped_whatever_url_form_cites_it(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps({"id": "a",
        "source_url": "https://www.linkedin.com/feed/update/urn:li:activity:7500000000000000001/"}))
    (tmp_path / "b.json").write_text(json.dumps({"id": "b", "source_url": "https://example.com",
        "source_urls": [{"url": "https://www.linkedin.com/posts/rick_activity-7500000000000000003-cd"}]}))
    assert rp.open_candidates([PLAIN, QUOTE], tmp_path, {}) == []


def test_a_judged_repost_is_not_offered_again(tmp_path):
    ledger = tmp_path / "ledger.json"
    rp.record(ledger, PLAIN["linkedinUrl"], "skip", "not about the book", today="2026-12-11")
    judged = json.loads(ledger.read_text())
    assert rp.open_candidates([PLAIN], tmp_path, judged) == []
    assert list(judged.values())[0]["reason"] == "not about the book"


def test_a_verdict_needs_a_decision_and_a_reason(tmp_path):
    with pytest.raises(ValueError):
        rp.record(tmp_path / "l.json", PLAIN["linkedinUrl"], "maybe", "x", today="2026-12-11")
    with pytest.raises(ValueError):
        rp.record(tmp_path / "l.json", PLAIN["linkedinUrl"], "skip", "", today="2026-12-11")
