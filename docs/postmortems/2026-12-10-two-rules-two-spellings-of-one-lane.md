# Two rules keyed one lane on two spellings

**Date:** 2026-12-10
**Found by:** the watchdog. `scan_catchup` reported the comment archive
missed on Wednesday 12-09, the day it had run and applied 39 judgments.

## What happened

`archive-social-comments.py` decides two things from a scan's
`--scan-source` label:

- whether judging it moves the comment-archive clock. Since `3ae7422` that
  meant labels starting `linkedin-comments`.
- whether comments inherit the book anchor from Eric's own feed. That
  meant labels starting `linkedin-author-eries`.

`docs/CRONS.md` documented `linkedin-author-eries` and `linkedin-keyword`.
Run as written on 12-09, the job archived 11 records and the clock never
moved, so the next watchdog would have re-run a paid pull. Run as it was on
11-30, 12-04 and 12-07, with `linkedin-comments-*` labels, the clock moved,
but every comment on Eric's own feed lost its anchor and was dropped unless
it named the book. Re-reading those three raw pulls under the fix surfaced
72 comments that had never been judged, and 5 of them were keepers.

## Five whys

**1. Why was a run reported missed?** Its label did not start with
`linkedin-comments`, which the clock required.

**2. Why did the run use that label?** CRONS.md said to. The clock rule
changed in `3ae7422` and the documented command did not.

**3. Why could the two drift apart?** The label was free text. No list of
lanes existed, so any spelling was accepted and silently matched whichever
rule its prefix happened to satisfy.

**4. Why did the anchor rule break unnoticed for three runs?** It failed
silently. A comment that loses its anchor is never queued, so nothing
records that it existed. The queue only ever shows what was kept in.

**5. Why does the system allow that?** Two rules about one lane lived in
two places, keyed on string prefixes. It is the one-rule-one-implementation
failure again, this time inside a single file.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | Yesterday's 11 records relabelled and the clock reset to the real run time (12-09T19:19Z). Catch-up reads nothing overdue. | fix | shipped |
| 2 — docs drifted from code | CRONS.md now gives `linkedin-comments-author` and `linkedin-comments-keyword`, pointing at the raw files the job saves. A test reads every `--scan-source` in CRONS.md and fails if one is not a known lane. | fail loudly | shipped |
| 3 — free-text labels | `LANES` is one table with `moves_clock` and `erics_feed` per lane. Both rules read it, `--scan-source` is restricted to it, and it is required when building a queue. Tests pin which lanes move the clock and which inherit the anchor. | make impossible | shipped |
| 4 — the silent drop | The three affected raw pulls were re-queued under the fixed rule, at no cost: 72 judged, 5 kept (Hiebert, Ghairat, Litvinova, Orrico, Miller). | fix | shipped |
| 5 — one lane, two rules | A lane's properties now live in exactly one place. A new rule about lanes adds a column to `LANES` rather than a prefix test. | make impossible | shipped |

## Open items

None.
