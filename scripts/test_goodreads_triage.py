"""A Goodreads review gets one verdict, and keeps it.

The weekly Goodreads job deduplicated against content/entries/ only, so a
review DECLINED last Monday -- mixed, critical, thin -- came back as new the
next Monday and was read and judged again. And its triage was written by
hand each week; the prompt opened with field-shape warnings because two of
those hand-written versions had misread the nested JSON (2026-10-26,
2026-11-09). One script, one ledger.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import goodreads_triage as gt  # noqa: E402


def row(rid, name="Ann", url=None, rating=5, text="Great book about governance."):
    return {"id": f"kca://review:goodreads/{rid}", "rating": rating, "text": text,
            "createdAt": 1764979200000, "likeCount": 0,
            "creator": {"name": name, "followersCount": 10, "textReviewsCount": 20},
            "shelving": {"webUrl": url or f"https://www.goodreads.com/review/show/{rid}"}}


def test_rows_are_deduplicated_by_review_id():
    out = gt.triage([row("1"), row("1"), row("2")], shipped_urls=set(), shipped_names=set(), declined={})
    assert [r.review_id for r in out] == ["kca://review:goodreads/1", "kca://review:goodreads/2"]


def test_a_shipped_review_is_marked_shipped_by_url():
    out = gt.triage([row("1")], shipped_urls={"https://www.goodreads.com/review/show/1"},
                    shipped_names=set(), declined={})
    assert out[0].status == "shipped"


def test_a_declined_review_keeps_its_verdict_and_reason():
    out = gt.triage([row("1")], shipped_urls=set(), shipped_names=set(),
                    declined={"kca://review:goodreads/1": {"reason": "mixed: two criticisms", "on": "2026-11-30"}})
    assert out[0].status == "declined" and "two criticisms" in out[0].note


def test_a_reviewer_already_shipped_elsewhere_is_flagged_not_hidden():
    # Carol Van Den Hende, 2026-10-26: new URL, first-name display name, same person.
    out = gt.triage([row("1", name="Carol Van Den Hende")], shipped_urls=set(),
                    shipped_names={"carol van den hende"}, declined={})
    assert out[0].status == "new" and "already on the timeline" in out[0].note


def test_only_new_reviews_need_reading():
    out = gt.triage([row("1"), row("2"), row("3")],
                    shipped_urls={"https://www.goodreads.com/review/show/1"}, shipped_names=set(),
                    declined={"kca://review:goodreads/2": {"reason": "thin", "on": "x"}})
    assert [r.status for r in out] == ["shipped", "declined", "new"]


def test_declining_writes_the_ledger(tmp_path, monkeypatch):
    monkeypatch.setattr(gt, "LEDGER", tmp_path / "declines.json")
    gt.decline("kca://review:goodreads/9", reason="critical", url="https://x/9", on="2026-12-07")
    gt.decline("kca://review:goodreads/9", reason="critical again", url="https://x/9", on="2026-12-14")
    data = json.loads((tmp_path / "declines.json").read_text())
    assert data["kca://review:goodreads/9"]["reason"] == "critical"   # first verdict stands


# --- the replacement actor's flat shape ------------------------------------------
# easyapi/goodreads-review-scraper broke on 2026-12-07 (exit 91, zero requests)
# after its author updated it. tortuga/goodreads-scraper replaces it. Its rows
# are flat, but its reviewKcaId is the same kca:// id, so the decline ledger
# and dedup carry over unchanged.

TORTUGA = {"type": "review", "reviewId": "8646862188",
           "reviewKcaId": "kca://review:goodreads/amzn1.gr.review:goodreads.v1.AANsSQOkUFVJBHH-_Q",
           "url": "https://www.goodreads.com/review/show/8646862188", "rating": "4",
           "text": "A useful book.", "reviewerName": "Ufuk Safak",
           "reviewer": {"displayName": "Ufuk Safak", "reviewsCount": 19, "followersCount": 0}}


def test_the_replacement_actors_rows_parse():
    r = gt._parse(TORTUGA)
    assert (r.review_id, r.url, r.name, r.rating, r.reviews, r.followers) == (
        TORTUGA["reviewKcaId"], TORTUGA["url"], "Ufuk Safak", "4", 19, 0)


def test_a_decline_recorded_under_the_old_actor_still_holds():
    out = gt.triage([TORTUGA], shipped_urls=set(), shipped_names=set(),
                    declined={TORTUGA["reviewKcaId"]: {"reason": "thin", "on": "2026-11-30"}})
    assert out[0].status == "declined"


def test_triaging_a_pull_records_that_the_scan_ran(tmp_path, monkeypatch):
    # 2026-12-29: the 12-28 scan ran and shipped two reviews, but the job never
    # said to write the watermark, so scan_catchup reported Goodreads as missed.
    # Triage is the one step every run takes on the archived pull, so it records
    # the run itself, dated by the pull's own scrape time rather than "now".
    import scan_state
    state = tmp_path / "state.json"
    monkeypatch.setattr(scan_state, "STATE_PATH", state)
    monkeypatch.setattr(gt, "_shipped", lambda: (set(), set()))
    monkeypatch.setattr(gt, "load_ledger", lambda: {})
    ds = tmp_path / "2026-12-28.json"
    ds.write_text(json.dumps([
        {"reviewId": "1", "url": "https://www.goodreads.com/review/show/1", "rating": 5, "text": "x",
         "reviewerName": "A", "reviewer": {"reviewsCount": 1, "followersCount": 0}, "scrapedAt": "2026-12-28T19:03:25Z"},
        {"reviewId": "2", "url": "https://www.goodreads.com/review/show/2", "rating": 4, "text": "y",
         "reviewerName": "B", "reviewer": {"reviewsCount": 1, "followersCount": 0}, "scrapedAt": "2026-12-28T19:03:21Z"},
    ]))
    assert gt.main([str(ds)]) == 0
    assert scan_state.read_watermark("goodreads", path=state) == "2026-12-28T19:03:21Z"


def test_a_decline_recorded_by_review_number_holds():
    # 2026-12-29: Amy Wass was declined with `--decline 8962040093`, the number
    # in her review URL, but triage looked declines up only by the kca:// id,
    # so the verdict was saved and ignored, and she came back as NEW. The CLI
    # takes whatever id the person has in hand; both must hold.
    row = {"reviewId": "8962040093", "reviewKcaId": "kca://review:goodreads/x",
           "url": "https://www.goodreads.com/review/show/8962040093", "rating": 4, "text": "t",
           "reviewerName": "Amy Wass", "reviewer": {"reviewsCount": 522, "followersCount": 2}}
    out = gt.triage([row], shipped_urls=set(), shipped_names=set(),
                    declined={"8962040093": {"reason": "mixed", "on": "2026-12-28"}})
    assert out[0].status == "declined"
