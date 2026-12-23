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


# --- the Apify route (Eric, 2026-12-08: "sure") --------------------------------
# Curators that refuse plain HTTP (Fast Company, Thinkers50) are read through
# apify/web-fetch. It is paid, so it is capped per run, and without a token
# those sources are reported, not silently dropped.

FC = {"id": "fastcompany", "curator": "Fast Company", "via": "apify",
      "url": "https://www.fastcompany.com/section/books",
      "link_pattern": r"/9\d+/[^\"]*(best|top-\d+)[^\"]*books"}
FC_INDEX = '<a href="https://www.fastcompany.com/91460655/best-business-books-2026">a</a>'
FC_LIST = "https://www.fastcompany.com/91460655/best-business-books-2026"


def test_an_apify_source_without_a_token_is_reported(tmp_path):
    cfg = dict(CONFIG, indexes=[FC])
    plain = _fetcher({})
    report = lw.run(cfg, {}, plain, DEC, tmp_path, apify_fetch=None)
    assert report["needs_token"] == ["fastcompany"] and plain.calls == []


def test_an_apify_source_is_read_through_apify_only(tmp_path):
    cfg = dict(CONFIG, indexes=[FC])
    plain, paid = _fetcher({}), _fetcher({FC["url"]: FC_INDEX, FC_LIST: LIST_PAGE})
    report = lw.run(cfg, {}, plain, DEC, tmp_path, apify_fetch=paid)
    assert [h["url"] for h in report["hits"]] == [FC_LIST]
    assert plain.calls == [] and paid.calls == [FC["url"], FC_LIST]


def test_paid_fetches_stop_at_the_budget_and_resume_next_run(tmp_path):
    many = "".join(f'<a href="https://www.fastcompany.com/9{i}/best-books-{i}">x</a>' for i in range(5))
    cfg = dict(CONFIG, indexes=[FC], apify_budget=3)
    seen: dict = {}
    pages = {FC["url"]: many, **{f"https://www.fastcompany.com/9{i}/best-books-{i}": OTHER_LIST for i in range(5)}}
    first = _fetcher(pages)
    r1 = lw.run(cfg, seen, _fetcher({}), DEC, tmp_path, apify_fetch=first)
    assert len(first.calls) == 3 and r1["deferred"] == 3     # the index costs one too
    second = _fetcher(pages)
    lw.run(cfg, seen, _fetcher({}), DEC, tmp_path, apify_fetch=second)
    assert len([c for c in second.calls if c != FC["url"]]) == 2


def test_the_token_comes_from_the_environment_or_the_repo_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    env = tmp_path / ".env"
    assert lw.load_token(env) is None
    env.write_text("# local secrets\nOTHER=1\nAPIFY_TOKEN=apify_api_abc\n")
    assert lw.load_token(env) == "apify_api_abc"
    monkeypatch.setenv("APIFY_TOKEN", "from_env")
    assert lw.load_token(env) == "from_env"


# Thinkers50's /booklists/ page IS the list; its links go to biographies.
def test_an_index_that_is_itself_a_list_is_checked(tmp_path):
    t50 = {"id": "thinkers50", "curator": "Thinkers50", "via": "apify", "self": True,
           "url": "https://thinkers50.com/booklists/", "link_pattern": "booklists-20\\d\\d"}
    cfg = dict(CONFIG, indexes=[t50])
    paid = _fetcher({t50["url"]: LIST_PAGE})
    report = lw.run(cfg, {}, _fetcher({}), DEC, tmp_path, apify_fetch=paid)
    assert [h["url"] for h in report["hits"]] == [t50["url"]]
    assert paid.calls == [t50["url"]]          # the index was not fetched twice


# --- results: a page already shipped from can change underneath us ----------------
#
# 2026-12-17: Non-Obvious named Incorruptible its Most Important Book of the Year
# on the same page we had cited for the longlist on 12-03. Every lane missed it for
# six days: the watcher only follows links it has not seen, and that page was seen
# and shipped. A result watch re-reads such a page and reports when the text around
# the book changes.

LONGLIST = "<p>The Longlist</p><p>Incorruptible Eric Ries</p><p>Inside the Box</p>"
WON = "<p>Most Important · 2026 Winner</p><p>Incorruptible by Eric Ries</p><p>Why Good Companies Go Bad</p>" + LONGLIST
RESULT_CFG = {"season": {"from": "11-01", "to": "01-31"}, "indexes": [], "news_queries": [],
              "results": [{"id": "non-obvious-2026", "curator": "Non-Obvious Company",
                           "url": "https://www.nonobvious.com/awards/2026"}]}


def test_a_first_read_of_a_result_page_records_a_baseline(tmp_path):
    seen = {}
    rep = lw.run(RESULT_CFG, seen, _fetcher({"https://www.nonobvious.com/awards/2026": LONGLIST}), DEC, tmp_path)
    assert rep["result_changes"] == []
    assert "non-obvious-2026" in seen["results"]


def test_an_unchanged_result_page_reports_nothing(tmp_path):
    seen = {}
    f = _fetcher({"https://www.nonobvious.com/awards/2026": LONGLIST})
    lw.run(RESULT_CFG, seen, f, DEC, tmp_path)
    assert lw.run(RESULT_CFG, seen, f, DEC, tmp_path)["result_changes"] == []


def test_the_2026_non_obvious_win_is_reported_as_a_change(tmp_path):
    seen = {}
    lw.run(RESULT_CFG, seen, _fetcher({"https://www.nonobvious.com/awards/2026": LONGLIST}), DEC, tmp_path)
    rep = lw.run(RESULT_CFG, seen, _fetcher({"https://www.nonobvious.com/awards/2026": WON}), DEC, tmp_path)
    assert [c["id"] for c in rep["result_changes"]] == ["non-obvious-2026"]


def test_a_change_far_from_the_book_is_not_reported(tmp_path):
    seen = {}
    pad = "<p>" + "x" * 2000 + "</p>"
    lw.run(RESULT_CFG, seen, _fetcher({"https://www.nonobvious.com/awards/2026": LONGLIST + pad + "<p>Newsletter</p>"}), DEC, tmp_path)
    moved = LONGLIST + pad + "<p>Newsletter signup changed</p>"
    rep = lw.run(RESULT_CFG, seen, _fetcher({"https://www.nonobvious.com/awards/2026": moved}), DEC, tmp_path)
    assert rep["result_changes"] == []
