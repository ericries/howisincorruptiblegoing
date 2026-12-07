# Blockquotes and titles quoted what their sources did not say

**Date:** 2026-12-07
**Found by:** the quote gate's standing backlog of 14 failures. Recovering 59
captures today added 12 more, and Eric asked for every open issue to be fixed
and root-caused. Repairing those 26 found the title class.

## What happened

**The 26 blockquote failures.** I read each one against its capture. The kinds:

| kind | n | entries |
|---|---|---|
| checker gap: decoration that is not words | 5 | invisible isolates around `@handles`, an emoji mid-sentence, markdown `*asterisks*`, a ▪️ bullet, the Unicode hyphen U+2010 |
| **composite**: real sentences joined across gaps with no ` … ` | 11 | Shaherose, Brochstein, Dan Heath, Deanna Andersen, Aurelie Amidan, Nick Moran, Takao Sakai, Raj Singh, Lydia Frank, Julie Stuecken, Denise Hearn |
| **edited**: words changed from the source | 6 | typos silently corrected (Erik Musalem: "wad interviewed by scoot cook"), hyphens added to hashtags (Wouter), a full stop added (Best Bookstore), a URL dropped unmarked (Ho Nam), a quoted question cut in the middle and closed early (Jim Ritchie-Dunham), a quotation closed mid-speech (TBPN) |
| **misattributed**: words the poster was quoting | 1 | Cian McLoughlin, whose quote was what Boardy, an AI agent, wrote |
| **wrong medium**: the quote is not in what was captured | 3 | Frances Frei's comment against the post; Taylor Guitars, Brian Boland's reshared post against Eric's caption; a spoken video quote against the written caption |
| reordered | 1 | Chris Heuer's three lines, quoted in a different order from his post |

**The titles.** Three of those entries also misquoted in the **title**.
Chris Heuer's said "doing the hard thing" where he wrote "do the hard thing".
Ho Nam's said "*It* gets to the heart" where he wrote "*which* gets to the
heart". Cian McLoughlin's stitched two phrases a sentence apart with an em dash.
Nothing checks a title. Measured across the site: **91 of the quoted fragments
in 568 checkable titles** are absent from capture, blockquote and transcript.

## Five whys

**1. Why were blockquotes composited?** They were written to read well:
the best sentences pulled together, the dull ones between them dropped, and
no cut mark. Each edit looked like tidying.

**2. Why did the gate not stop it at the time?** These entries predate their
captures. Most were written before 2026-10-28 and recovered only today, and an
uncapturable quote could not be checked against anything. That is the purpose of
the capture backfill, and it found 12 of these 26 within hours.

**3. Why were titles never checked?** The rule "blockquotes must be EXACT" was
stated for blockquotes, and the gate was built for that field. Titles were
treated as editorial, but this site's titles lead with people's words by design,
so they make the same claim as a blockquote and were held to nothing.

**4. Why did the checker itself raise 5 false failures?** Its folding was
written from the failures seen up to 2026-11-01: quote style, dash style and
Unicode bold. Invisible format characters, emoji and markdown emphasis had not
happened yet, so the checker accused sound entries of fabrication, which is the
costliest error it can make.

**5. Why does the system allow that?** The same root as every postmortem
today: a rule enforced on the field where the last failure happened, and not on
every field that makes the same claim. Here that is a person's words in quotation
marks, whether they sit in a blockquote or a title.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the 26 instances | All repaired, **26 to 0 failures**, each taken byte-exact from its capture with every gap marked ` … `. Unsourced sentences were removed, not kept: Boardy's words in Cian's entry, the typo-corrected sentence in Erik's. Frances Frei's comment was fetched and captured as her entry's source. The two video quotes were replaced with the post's own captured words, because nothing can check spoken words without a transcript. Three titles corrected. | fix | shipped |
| 2 — composites written before captures existed | The capture backfill runs daily (see the backfill postmortem). Each new capture is checked on the next gate run, which is how 12 of these surfaced. | mechanism | shipped |
| 3 — titles held to nothing | `scripts/title_quotes.py` holds any quoted fragment of three words or more in a new or changed title to the blockquote standard: the same normaliser, cuts honoured, checked against capture, blockquote and transcript. In the hook. Six pytest cases, including the apostrophe inside "Don't". | fail loudly | shipped |
| 4 — the checker convicted decoration | Both normalisers, Python and TypeScript, fold invisible format characters, emoji and symbols with their variation selector, markdown asterisks, and U+2010/U+2011 hyphens. Six new cases in the shared corpus, including one pinning that folding a symbol never rescues a substituted word. 32 cases; both sides pass. | fail loudly | shipped |
| 5 — a rule enforced on one field | Every field that quotes a person now has a gate: blockquote (`quote_integrity`), title (`title_quotes`), summary names (`summary_grounding`). | make impossible | shipped |

## Open items

None. The 91 legacy title fragments were worked to **0**:
- **22** were the check's own false positives. Quote marks a title cannot nest
  and punctuation it adds are editing, so titles are now held to the **words
  in their order** (three tests, including one that "It" for "which" still
  fails).
- **8** were episode or video titles, quoted correctly, which no capture held.
  YouTube's oEmbed endpoint now fills `page_title` on captures for free
  (`backfill_source_text.py --youtube-titles`, 86 filled), and
  `capture_item()` keeps it going forward.
- **15** were stitched phrases, rebuilt from exact source words with the gaps marked.
- **46** were rewritten by hand. A quote that could be checked became the
  exact source words. One that could not (a LinkedIn Live headline, an English
  rendering of a Portuguese phrase, a label read off a graphic recording) lost
  its quotation marks and became a plain description. Two were paraphrases
  presented as quotes: Reid Hoffman's "a work of business philosophy" was in
  fact "it also becomes philosophical", and Gil Friend's line had a word
  changed. Every rewrite was verified by the gate before it was written.
