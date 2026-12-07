"""A summary may only name what its source names.

On 2026-12-06 a summary credited "Elizabeth Loftus and Hugo Mercier" with a
book called Beyond Belief. The post named no author for it; the pair came
from memory, plausible and wrong. It was caught by re-reading, before commit.

The probe that followed found the same failure already live. Since 2026-07-31
an entry had said Chris Ertel co-wrote "Moves that Matter" with Lisa Kay
Solomon. The book is Moments of Impact (Simon & Schuster, 2014). The wrong
title sat in the summary AND in attribution_title, which is why metadata is
not treated as a source below: I write both fields in the same moment, so one
cannot vouch for the other.

Every quote has had a byte-exact gate since 2026-10-28. Summaries had length
and style gates and nothing that checked a single claim, so a proper noun in
a summary was the one fact on the site no machine ever compared to anything.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import summary_grounding as sg  # noqa: E402

# Everyday words for the tests. Production derives this from the corpus.
ORDINARY = {"her", "his", "the", "cites", "praises", "former", "moves", "that",
            "matter", "account", "its", "three", "books", "year", "are", "and",
            "this", "one", "strategist", "who", "with", "on", "questions",
            "power", "of", "beyond", "belief", "is", "a", "reviews",
            "they", "discussed", "wrote", "it", "point", "book"}


def ordinary(word: str) -> bool:
    return word.lower() in ORDINARY


def bad(text, sources):
    return sg.ungrounded(text, sources, ordinary)


THAI = ("Beyond Belief เป็น Top ของหนังสือ 1 ใน 3 ของปี 2026\n\nอีก 2 หนังสือ คือ\n\n"
        "📕 Incorruptible: Why Good Companies Go Bad... and How Great Companies Stay Great "
        "by Eric Ries\n\n📖 Q: The Hidden Power of Questions in a World That Wants Answers "
        "by Lani Watson")


def test_invented_authors_are_flagged():
    s = ("Its three books of the year are Elizabeth Loftus and Hugo Mercier on belief, "
         "Lani Watson on questions, and this one.")
    assert set(bad(s, THAI)) == {"Elizabeth Loftus", "Hugo Mercier"}


def test_the_corrected_summary_passes():
    s = ("Its three books of the year are Beyond Belief, Lani Watson on the power of "
         "questions, and this one.")
    assert bad(s, THAI) == []


def test_an_invented_title_made_of_ordinary_words_is_still_flagged():
    # Every word of "Moves that Matter" is an everyday word, so a word-level
    # check passes it. Only the phrase as a unit is unsourced.
    src = "Chris Ertel and Lisa Kay Solomon, authors of Moments of Impact."
    s = "Ertel is a strategist who co-wrote Moves that Matter with Lisa Kay Solomon."
    assert bad(s, src) == ["Moves that Matter"]


def test_a_short_form_of_a_sourced_name_passes():
    src = "Senior Lecturer\nJeffrey Bussgang\nSenior Lecturer\nAllison Mnookin"
    assert bad("The course taught by Jeff Bussgang and Allison Mnookin.", src) == []


def test_a_sentence_opening_everyday_word_is_not_a_name():
    assert bad("Her Goodreads reviews run long.", "") == []
    assert bad("Cites Ries on governance.", "") == []


def test_sourced_names_pass_case_and_spacing_insensitively():
    assert bad("Lani  Watson wrote it.", "by lani watson") == []


def test_allowlisted_canon_needs_no_source():
    assert bad("Eric Ries wrote Incorruptible for LinkedIn readers.", "") == []


def test_grounding_sources_exclude_the_fields_i_write():
    entry = {"summary": "He co-wrote Moves that Matter.",
             "attribution": "Chris Ertel",
             "attribution_title": "Strategist, co-author of Moves that Matter",
             "title": "Moves that Matter author endorses it",
             "blockquote": "The most important business book in a decade."}
    src = sg.grounding_text(entry, capture="Chris Ertel wrote this post.")
    assert "Moves that Matter" not in src          # metadata is not a source
    assert "Chris Ertel" in src                    # the scraped author is
    assert "most important business book" in src   # the verified quote is


def test_attribution_title_is_checked_too():
    entry = {"summary": "A strategist.",
             "attribution": "Chris Ertel",
             "attribution_title": "Strategist; co-author of Moves that Matter",
             "blockquote": "x"}
    found = sg.check_entry(entry, capture="Chris Ertel. Moments of Impact.",
                           ordinary=ordinary)
    assert [(f.field, f.phrase) for f in found] == [("attribution_title", "Moves that Matter")]


def test_an_entry_without_a_capture_is_unchecked_not_passed():
    entry = {"summary": "Elizabeth Loftus wrote it.", "attribution": "x", "blockquote": "y"}
    assert sg.check_entry(entry, capture=None, ordinary=ordinary) is None


def test_a_possessive_is_the_name_it_inflects():
    src = "Rory Sutherland and Reid Hoffman. Masters of Scale."
    assert bad("Sutherland's point, on Reid Hoffman's Masters of Scale.", src) == []


def test_a_possessive_does_not_launder_an_unsourced_name():
    assert bad("Loftus's book on belief.", "nothing here") == ["Loftus"]


def test_a_name_the_corpus_already_carries_is_known():
    # Novo Nordisk is in dozens of captures. A podcast summary naming it is
    # describing the book's own case, not inventing one.
    corpus = {"novo nordisk"}
    assert sg.ungrounded("They discussed Novo Nordisk.", "", ordinary,
                         known=lambda p: p.lower() in corpus) == []


def test_the_corpus_does_not_rescue_an_invented_name():
    corpus = {"novo nordisk"}
    assert sg.ungrounded("Elizabeth Loftus wrote it.", "", ordinary,
                         known=lambda p: p.lower() in corpus) == ["Elizabeth Loftus"]


def test_the_scraped_headline_grounds_attribution_title():
    entry = {"summary": "x", "attribution": "Jeff Cherry",
             "attribution_title": "Managing General Partner, Conscious Venture Partners",
             "blockquote": "y"}
    cap = {"full_text": "post body", "author_headline": "Managing General Partner: Conscious Venture Partners"}
    assert sg.check_entry(entry, capture=cap, ordinary=ordinary) == []


# --- the boundary with summary_drift -------------------------------------------
# summary_drift.py checks REWRITES of a summary against the old one, and
# returns None for a new entry by design. That design left every new entry's
# summary unchecked, which is the gap the Loftus summary walked through. The
# two gates now split the rule and must not both drop the same half.

import subprocess  # noqa: E402
import summary_drift as sd  # noqa: E402

BAD = ("Its three books of the year are Elizabeth Loftus and Hugo Mercier on belief, "
       "Lani Watson on questions, and this one.")


def test_summary_drift_still_does_not_check_new_entries():
    import uuid
    p = sd.ROOT / "content" / "entries" / f"zz-untracked-{uuid.uuid4().hex}.json"
    p.write_text('{"id": "x", "summary": "Elizabeth Loftus wrote it."}')
    try:
        assert sd.check_entry_vs_head(p) is None   # untracked: nothing to diff against
    finally:
        p.unlink()


def test_summary_grounding_checks_what_summary_drift_skips():
    entry = {"id": "new", "summary": BAD, "attribution": "@sxicex", "blockquote": "q"}
    found = sg.check_entry(entry, capture=THAI, ordinary=ordinary)
    assert {f.phrase for f in found} == {"Elizabeth Loftus", "Hugo Mercier"}


def test_vs_head_scope_new_entry_checks_both_fields():
    assert sg.fields_to_check(new={"summary": "a", "attribution_title": "b"}, old={}) == \
        ("summary", "attribution_title")


def test_vs_head_scope_existing_entry_leaves_summary_rewrites_to_drift():
    old = {"summary": "a", "attribution_title": "b"}
    assert sg.fields_to_check(new={"summary": "CHANGED", "attribution_title": "b"}, old=old) == ()
    assert sg.fields_to_check(new={"summary": "a", "attribution_title": "CHANGED"}, old=old) == \
        ("attribution_title",)


def test_the_scraped_author_replaces_the_typed_attribution_when_captured():
    # attribution is typed by hand from the scraped name. When the capture
    # carries the scraped name itself, the typed copy must not vouch for
    # anything -- a typo would otherwise ground itself.
    entry = {"summary": "x", "attribution": "Jeff Cherri", "blockquote": "y"}
    src = sg.grounding_text(entry, {"full_text": "body", "author": "Jeff Cherry"})
    assert "Jeff Cherry" in src and "Cherri" not in src


def test_older_captures_without_an_author_fall_back_to_attribution():
    entry = {"summary": "x", "attribution": "Jeff Cherry", "blockquote": "y"}
    assert "Jeff Cherry" in sg.grounding_text(entry, {"full_text": "body"})


def test_a_possessive_place_name_matches_its_source():
    # "Manny's" and "Kepler's Books" were flagged as unsourced on 2026-12-07:
    # the phrase lost its "'s" and the source kept it.
    assert bad("An evening at Manny's.", "Join us at Manny's tonight") == []
    assert bad("A reading at Kepler's Books.", "Kepler’s Books, Menlo Park") == []
