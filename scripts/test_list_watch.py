"""Year-end lists that name the book in someone else's column.

2026-12-07: Harvey Schachter put Incorruptible in The Globe and Mail's top 10
business books of 2026. Every scan missed it. The LinkedIn posts about the list
were by other listed authors and named their own books; the headline named Jim
Collins. Searches keyed on "Incorruptible" cannot see a placement like that,
so this watches the lists themselves.
"""
from __future__ import annotations

import datetime as dt
import json

import list_watch as lw

GLOBE_INDEX = """<a href="/business/careers/management/article-jim-collinss-illuminating-look-at-careers-is-the-best-business-book-of/">x</a>
<a href="/business/careers/management/article-to-succeed-follow-your-contribution/">y</a>
<a href="https://www.theglobeandmail.com/business/careers/management/article-jim-collinss-illuminating-look-at-careers-is-the-best-business-book-of/">dup</a>"""

LIST_PAGE = "<p>10. Incorruptible by Eric Ries: The author of the entrepreneurial classic</p>"
OTHER_LIST = "<p>1. What to Make of a Life by Jim Collins</p>"

CONFIG = {
    "season": {"from": "11-01", "to": "01-31"},
    "indexes": [{"id": "globe-schachter", "curator": "The Globe and Mail (Harvey Schachter)",
                 "url": "https://www.theglobeandmail.com/authors/harvey-schachter/",
                 "link_pattern": "best-(business|management)-book"}],
    "news_queries": [],
}
DEC = dt.date(2026, 12, 8)
COLUMN = "https://www.theglobeandmail.com/business/careers/management/article-jim-collinss-illuminating-look-at-careers-is-the-best-business-book-of/"


def _fetcher(pages):
    calls = []
    def fetch(url):
        calls.append(url)
        return pages.get(url)
    fetch.calls = calls
    return fetch


def test_candidates_are_absolute_matching_and_deduplicated():
    got = lw.candidates(GLOBE_INDEX, "https://www.theglobeandmail.com/authors/harvey-schachter/",
                        "best-(business|management)-book")
    assert got == [COLUMN]


def test_a_hit_needs_the_book_and_the_author():
    assert lw.is_hit(LIST_PAGE)
    assert not lw.is_hit(OTHER_LIST)
    assert not lw.is_hit("an incorruptible judge")        # the word alone is a collision


def test_the_globe_column_is_found(tmp_path):
    fetch = _fetcher({CONFIG["indexes"][0]["url"]: GLOBE_INDEX, COLUMN: LIST_PAGE})
    report = lw.run(CONFIG, {}, fetch, DEC, tmp_path)
    assert [h["url"] for h in report["hits"]] == [COLUMN]
    assert report["hits"][0]["curator"] == "The Globe and Mail (Harvey Schachter)"


def test_a_shipped_list_is_not_reported_again(tmp_path):
    (tmp_path / "e.json").write_text(json.dumps({"id": "e", "source_url": COLUMN + "?utm=x"}))
    fetch = _fetcher({CONFIG["indexes"][0]["url"]: GLOBE_INDEX, COLUMN: LIST_PAGE})
    assert lw.run(CONFIG, {}, fetch, DEC, tmp_path)["hits"] == []


def test_a_checked_page_is_not_fetched_again(tmp_path):
    seen: dict = {}
    pages = {CONFIG["indexes"][0]["url"]: GLOBE_INDEX, COLUMN: OTHER_LIST}
    lw.run(CONFIG, seen, _fetcher(pages), DEC, tmp_path)
    again = _fetcher(pages)
    lw.run(CONFIG, seen, again, DEC, tmp_path)
    assert COLUMN not in again.calls


def test_a_hit_stays_reported_until_it_ships(tmp_path):
    seen: dict = {}
    pages = {CONFIG["indexes"][0]["url"]: GLOBE_INDEX, COLUMN: LIST_PAGE}
    lw.run(CONFIG, seen, _fetcher(pages), DEC, tmp_path)
    assert [h["url"] for h in lw.run(CONFIG, seen, _fetcher(pages), DEC, tmp_path)["hits"]] == [COLUMN]


def test_an_unreadable_source_is_reported_not_skipped(tmp_path):
    report = lw.run(CONFIG, {}, _fetcher({}), DEC, tmp_path)
    assert report["unreachable"] == ["globe-schachter"]


def test_out_of_season_does_nothing(tmp_path):
    fetch = _fetcher({})
    report = lw.run(CONFIG, {}, fetch, dt.date(2026, 7, 1), tmp_path)
    assert report["in_season"] is False and fetch.calls == []


def test_season_wraps_the_new_year():
    assert lw.in_season(CONFIG["season"], dt.date(2027, 1, 15))
    assert lw.in_season(CONFIG["season"], dt.date(2026, 11, 1))
    assert not lw.in_season(CONFIG["season"], dt.date(2026, 10, 31))


NEWS = """<rss><channel><title>q</title>
<item><title>Our Top 5 Business Books of the Year - 425 Business</title><link>https://news.google.com/rss/articles/A</link><source url="https://425business.com">425 Business</source></item>
<item><title>Jim Collins’s illuminating look at careers is the best business book of 2026 - The Globe and Mail</title><link>https://news.google.com/rss/articles/B</link><source url="https://www.theglobeandmail.com">The Globe and Mail</source></item>
</channel></rss>"""


def test_new_headlines_are_shown_once(tmp_path):
    cfg = dict(CONFIG, indexes=[], news_queries=['"best business books" 2026'])
    seen: dict = {}
    fetch = lambda url: NEWS
    first = lw.run(cfg, seen, fetch, DEC, tmp_path)["headlines"]
    assert [h["source"] for h in first] == ["425 Business", "The Globe and Mail"]
    assert lw.run(cfg, seen, fetch, DEC, tmp_path)["headlines"] == []


# The first live run printed 78 headlines: Guardian poetry lists, Shopify
# how-tos, gold prices. A lane nobody can act on gets skimmed, then ignored.
def test_only_lists_that_could_carry_the_book_are_shown():
    keep = ["Our Top 5 Business Books of the Year - 425 Business",
            "The best books of 2026, as chosen by The Economist - The Economist",
            "The 100 best books of 2026 - The Globe and Mail",
            "The best history and politics books of 2026 - The Guardian",
            "Best leadership books of 2026 - Inc.",
            "Scouted: Amazon’s Editors Reveal Their Favorite Books of 2026 - NewsBreak"]
    drop = ["Five of the best romance books of 2026 - The Guardian",
            "The best fiction of 2026 - The Guardian",
            "The best children’s books of 2026 - The Guardian",
            "Best books of 2026 for teens and kids - The Globe and Mail",
            "Top 10 Business Skills You Need as an Entrepreneur - Shopify",
            "Gold Rate Today (December 7, 2026): Gold Prices Slip - Times Now",
            "The best poetry books of 2026 - The Observer",
            "The Best Books of 2026: Mystery Novels - Crime Reads"]
    assert [t for t in keep if lw.could_list_the_book(t)] == keep
    assert [t for t in drop if lw.could_list_the_book(t)] == []
