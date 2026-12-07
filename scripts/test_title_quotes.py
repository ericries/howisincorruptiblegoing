"""Words a title puts in quotation marks must be words the source contains.

Titles lead with what people said (memory: entry titles lead with quotes), and
the quote gate checked only the blockquote. Repairing the quote-gate failures
on 2026-12-07 found three titles misquoting their own sources: "doing the hard
thing" for "do the hard thing" (Chris Heuer), "It gets to the heart" for "which
gets to the heart" (Ho Nam), and two phrases a sentence apart stitched with an
em dash (Cian McLoughlin). Measured across the site: 73 of 423.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import title_quotes as tq  # noqa: E402

SRC = "Anything worth doing is worth doing right. Figuring out how to do the hard thing is where all the value is."


def test_an_exact_title_quote_passes():
    assert tq.unsourced("Chris Heuer — 'Figuring out how to do the hard thing is where all the value is'", SRC) == []


def test_a_changed_word_fails():
    assert tq.unsourced("Chris Heuer — 'doing the hard thing is where all the value is'", SRC) == \
        ["doing the hard thing is where all the value is"]


def test_short_quoted_names_are_not_checked():
    # A book title or a two-word coinage in quotes is not a claim about a source.
    assert tq.unsourced("Reading 'Incorruptible' and 'financial gravity'", "") == []


def test_a_marked_cut_is_checked_segment_by_segment():
    assert tq.unsourced("'Anything worth doing … where all the value is'", SRC) == []


def test_typography_is_folded_like_the_quote_gate():
    assert tq.unsourced("“Figuring out how to do the hard thing”", SRC) == []


def test_an_apostrophe_inside_a_quote_does_not_end_it():
    src = "Don't simply build to make a sale. Build something worth protecting!"
    assert tq.unsourced("Cian McLoughlin: 'Build something worth protecting!'", src) == []
    assert tq.unsourced("'Don't simply build to make a sale'", src) == []


# --- a title is held to the WORDS, in order --------------------------------------
# Measured 2026-12-07: of 91 flagged fragments, many differed only by quote
# marks a title cannot nest ("Ries calls 'false proxies,' where" quoted inside
# a single-quoted title) or punctuation the title added ("traffic — you are
# traffic" where the speaker paused). Those are editing. A changed word is not.

def test_nested_quote_marks_dropped_by_the_title_pass():
    src = "The most interesting analytic is what Ries calls 'false proxies,' where metrics like hold time rise"
    assert tq.unsourced("'The most interesting analytic is what Ries calls false proxies, where metrics'", src) == []


def test_punctuation_the_title_added_passes():
    assert tq.unsourced("'You're not stuck in traffic — you are traffic'",
                        "You're not stuck in traffic you are traffic. Every transaction") == []


def test_a_changed_word_still_fails_under_the_word_rule():
    assert tq.unsourced("'It gets to the heart of what I call digging'",
                        "which gets to the heart of what I call digging your own grave") == \
        ["It gets to the heart of what I call digging"]


def test_a_quoted_episode_title_is_grounded_by_the_captured_page_title(tmp_path, monkeypatch):
    # A podcast entry's title often quotes the episode's own title, which the
    # show notes in full_text do not repeat. Captures now keep page_title.
    caps = tmp_path / "caps"; caps.mkdir()
    (caps / "e.json").write_text('{"full_text": "Show notes about governance.", '
                                 '"page_title": "The Lean Startup: Eric Ries Reveals the #1 Mistake New Founders Make"}')
    monkeypatch.setattr(tq, "CAPTURES", caps)
    monkeypatch.setattr(tq, "TRANSCRIPTS", tmp_path / "none")
    entry = {"id": "e", "blockquote": "", "title": "Leap Academy — 'Eric Ries Reveals the #1 Mistake New Founders Make'"}
    assert tq.unsourced(entry["title"], tq._source(entry)) == []
