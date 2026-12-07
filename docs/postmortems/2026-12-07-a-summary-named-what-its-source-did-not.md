# A summary named what its source did not

**Date:** 2026-12-07
**Found by:** me on 2026-12-06, re-reading my own summary before commit. Eric then
asked for the fix, a five whys and prevention. The probe that request prompted
is what found the second, older instance, which nobody had noticed.

## What happened

On 2026-12-06 I shipped `2026-12-02-sxicex-top-three-books-of-2026`, a Thai
account's top three books of the year. The post reads, in full on the
Incorruptible side, "Beyond Belief … the other 2 books are: Incorruptible …
by Eric Ries, Q: The Hidden Power of Questions … by Lani Watson". It names no
author for Beyond Belief.

My summary said: *"Its three books of the year are **Elizabeth Loftus and Hugo
Mercier** on belief, Lani Watson on questions, and this one."* Loftus and
Mercier are real researchers on memory and belief. The attribution came from
me, not the source. I caught it re-reading the summary, before the commit.

Asked to prevent recurrence, I measured the class instead of the instance. A
corpus-grounded probe over every entry found:

- **`2026-07-31-chris-ertel-most-important-in-a-decade`**, live since 31 July.
  The summary said Ertel *"co-wrote **Moves that Matter** with Lisa Kay
  Solomon, after years at Deloitte Monitor"*, and `attribution_title` said
  *"co-author of Moves that Matter; ex-Deloitte Monitor"*. No such book exists.
  Ertel and Solomon wrote **Moments of Impact** (Simon & Schuster, 2014; Open
  Library). The Deloitte Monitor claim had no source either. The entry has no
  capture, so no gate could ever have checked it.
- **`2026-09-07-kim-scott-labor-day-books-employees`** listed eight books from
  her post, including *"Claire Stapleton's Don't Be Evil"*, which I cannot
  place. The post is not on disk and there is no capture. The summary now says
  only what the captured blockquote supports.
- **`2026-10-19-christopher-williams-favorite-mainstage-talk`** named Sheila
  Bair on the NACD mainstage. That was **true** (NACD's 2026 speakers page lists
  her beside Ian Bremmer and Eric) but sourced nowhere in the repo. That page
  is now a `source_url`.

## Five whys

**1. Why did invented names reach a summary?**
I wrote the summary from what I knew rather than from the capture. "Beyond
Belief" plus a theme of belief retrieved two plausible authors, and nothing
asked whether the source said so. The same happened with Ertel, where a
half-remembered title ("Moves that Matter") replaced the real one.

**2. Why did no gate stop it?**
A gate for exactly this class already exists. `summary_drift.py` checks that
"every proper noun and number in the new summary" appears in a source. But
`check_entry_vs_head` returns `None` when there is no previous summary:
**it only ever checked rewrites.** Every new entry's summary, since that gate
was written, has gone unchecked. Measured: `summary_drift` on the Loftus
summary as a new file returns `None`. A test now pins that behaviour, so the
boundary is explicit rather than discovered.

**3. Why was the gate built that way?**
It was written for one job, the ~400-summary legacy rewrite pass, where the
danger was a subagent "supplying the clarity it needs". Its sources were
chosen for that job. They include `title`, `attribution_title` and
`blockquote_source`, which are fields **I write in the same moment as the
summary**, so they cannot vouch for it. That is how "Moves that Matter" sat in
two fields of one entry and each made the other look sourced. It also accepts
a multi-word name if every *word* is known, and every word of "Moves that
Matter" is an everyday word.

**4. Why could `attribution_title` never be checked at all?**
`attribution_title` is written from the author's scraped headline (LinkedIn
`author.info`, X `author.description`). **No capture ever saved the
headline.** The canonical writer, `lib.source_texts.capture()`, had no field
for it, and my scan-time captures bypassed `capture()` entirely with
hand-written `json.dump` calls that dropped it too. So the one field
most likely to carry an invented credential had no source on disk to be
compared against. When I first ran a grounding check, 1,640 findings appeared,
and most were employer names that were true but unverifiable.

**5. Why does the system allow this class?**
Verification grew where failures were loud. Every earlier incident was a
**quote** failure: 14 composited blockquotes, the Chesky composite,
"seriousness" for "significance". So blockquotes got a byte-exact gate with
coverage reporting, and summaries got gates for *style* (`summary_tics`) and
*length*, while every factual claim in a summary was taken on trust. A proper
noun in a summary was the one fact on the site no machine ever compared to
anything. The site's standard says blockquotes must be exact, and it never
said what a summary may assert. This bottoms out here: it is a decision about
which fields count as claims, and the answer is all of them.

A sixth finding came up while verifying the fix. Run by hand in zsh, an
unquoted list of paths arrives as one argument that does not exist, and
**`summary_drift` and `summary_tics` both reported "0 checked" and exited 0**.
They had a `continue` for missing paths, left over from before the hook
learned to filter deletions with `--diff-filter=d`. A gate that reads nothing
and reports success is the shape of the 2.9% quote gate
(2026-10-28-the-quote-gate-verified-three-percent.md).

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | Loftus/Mercier removed before commit (`0b816ad`). Ertel corrected to *Moments of Impact* in summary and attribution_title, with the Deloitte claim cut and Open Library added as a source. Kim Scott reduced to what her blockquote supports. Bair given her NACD source. | fix | shipped |
| 2 — the local condition | `scripts/summary_grounding.py` checks what `summary_drift` skips: **every new entry's summary and attribution_title**, and any changed attribution_title. Wired into `.husky/pre-commit` with no `--no-verify` hint. The exact Loftus summary, replayed as a new entry with its real capture, now exits 1. | fail loudly | shipped |
| 3 — the gate's design | Grounding sources **exclude** `title`, `attribution_title` and `blockquote_source`, so no field I write can vouch for another (`test_grounding_sources_exclude_the_fields_i_write`). Phrases are checked as units, so an invented title made of everyday words fails (`test_an_invented_title_made_of_ordinary_words_is_still_flagged`). What counts as a name, and which entities the corpus already knows, are both **derived from captures and transcripts**, never from entry fields, so repeating a name across my own summaries cannot make it known. | make impossible | shipped |
| 4 — attribution_title had no source | `capture()` now stores `author_headline`. New `capture_item(entry_id, item, platform)` captures a raw scraper item whole, with body, author and headline. Scan-time captures use it in place of hand-written `json.dump`, which also restores the no-shrink and earliest-wins rules they skipped. 217 headlines backfilled from the raw archives at no cost, using each capture's existing text so no quote's evidence changed (quote gate unchanged: 394 exact, 14 failures). | make impossible | shipped |
| 4b — the two gates' boundary | `summary_drift` owns rewrites; `summary_grounding` owns new entries and attribution_title. `fields_to_check()` encodes the split, and four tests pin it from both sides, so neither can silently drop its half. | fail loudly | shipped |
| 5 — summaries were trusted prose | Summary claims are now checked like quotes, with coverage reported every run ("checked N/M, K with no capture, NOT checked"). The legacy backlog is **136 unsourced phrases** across the checked entries, report-only via `--report`, since a 136-entry repair pass is Eric's call. | make visible | shipped |
| 6 — gates passed on paths they could not read | `summary_drift` and `summary_tics` now exit 2 on a missing path instead of reporting "0 checked" (tests in both suites). | fail loudly | shipped |
| — | Uncaptured entries are still unchecked: 340 of 983 have no capture, including Ertel's and Kim Scott's. The gate says so in its own output rather than passing them. Recovering them is `backfill_source_text.py`'s existing job. | visible | open |

## Open items

- **340 entries have no capture**, so summary grounding cannot check them. The
  gate reports the number every run. Ertel and Kim Scott are among them, which
  is why both were corrected by hand against outside sources.
- **147 legacy unsourced phrases** (measured again after the day's 59 new
  captures, 217 headlines and 86 page titles; 12 more were my checker's own
  false positive on possessives, "Manny's" and "Kepler's", now fixed and
  tested). **Sorted, not left to Eric**, by risk:
  the high-risk subset (people's names, awards, works) was checked one by one,
  and all ten are true (Sean Brown hosts McKinsey's podcast; Henderson's own
  book was an FT & McKinsey finalist; Zita Cobb founded Shorefast). A seeded
  random sample of eight from the rest (employers, programmes, venues) was
  checked: all eight true. So **18 of 18 verified**, and the residue is
  true-but-uncaptured detail written from headlines and episode pages. Stripping
  it would degrade sound summaries. Left in place, and the gate stops any new
  one. `--report` lists them if a source ever shows one wrong.
- The free YouTube transcript route needs `youtube-transcript-api`, which is
  not installed. Installing it is outside the repo and waits for Eric.
