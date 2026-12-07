# The audit could not see its own verdicts

**Date:** 2026-12-07
**Found by:** the 2026-12-06 recall audit, whose JUDGED column came back blank
for all 27 returned-but-unshipped posts. I had predicted this a week earlier
and left it open; Eric asked for every open issue to be fixed.

## What happened

The weekly recall audit's most valuable step, five audits running, is the
judgment half: for each post production returned but we did not ship, was it
judged and skipped, or never looked at? On 2026-12-06 I compared each post's
URL against `data/comment-skips.json` and matched **none of 27**, so every post
was re-read as if unseen. Replaying the same list through the archive's own
identifier logic shows **24 of 26 had verdicts**. The two without were never
queued, because they do not mention the book.

## Five whys

**1. Why did nothing match?** Skip records hold `identifier`, `reason` and
`skipped_at`, but no URL. The audit had URLs.

**2. Why no URL?** Skip rows were built from my verdicts, and a skip verdict
carries only the identifier. The queue item it came from had the permalink, and
the queue was deleted right after.

**3. Why compare by hand at all?** The identifier is a pure function of the URL
(`activity:<id>` from a LinkedIn slug, `tweet:<id>` from an X status). But that
function lived inside the archive script, and the audit's procedure was prose,
so each audit rebuilt the comparison in a one-off heredoc and got it wrong.

**4. Why was it not caught sooner?** A blank JUDGED column looks like "nothing
was judged", which is a plausible state, not an error. The comparison reported
findings (0 matches), not coverage (0 of 27 resolvable).

**5. Why does the system allow that?** It's the one-rule-one-implementation
failure: "which record is this URL" was implemented once correctly, in the
archive, and then reimplemented by hand every week. A rule needed by two jobs
belongs in a function both call.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | The 12-06 list replayed through `--judged` reads 24/26. The two UNJUDGED are correctly unjudged, because they never mention the book. | fix | shipped |
| 2 — skips carried no URL | `_skip_rows()` now writes `url` from the queue's permalink. The queue is read before it is deleted, which also fixed the ordering that would have lost it. | fix | shipped |
| 3 — the identifier rule reimplemented by hand | `identifiers_for_url()` and `judged()` derive identifiers with the archive's own `_stable_identifier`, so all 1,676 existing records resolve without a backfill. `--judged URL...` exposes it. Five pytest cases: a LinkedIn skip, a kept post, an X status, an unjudged URL, and the URL on new rows. | make impossible | shipped |
| 4 — findings without coverage | `--judged` ends with "N/M judged, K never given a verdict". | visible | shipped |
| 5 — one rule, two jobs | The recall-audit prompt in CRONS.md now tells the audit to call `--judged` instead of matching by hand, and records the fifth judgment miss (Meredith). | mechanism | shipped |

## A second instance: Goodreads declines

The weekly Goodreads job deduplicated against `content/entries/` only, so a
review **declined** one Monday, as mixed, critical or thin, came back as new the
next. Running the new triage over the 2026-11-30 pull gives 50 unique reviews:
32 shipped and **18 that had been read and declined, with nothing recording
it**. Its triage was also written by hand each week, which is why the prompt
opened with field-shape warnings from two misreadings (10-26, 11-09). Same
class as above: a verdict kept nowhere a later job could ask.

| why | prevention | kind | status |
|---|---|---|---|
| G1 — declines recorded nowhere | `data/goodreads-declines.json`, written by `goodreads_triage.py --decline <id> --reason ...`, where a reason is required and the first verdict stands. Seeded with the 19 reviews the 11-16, 11-23 and 11-30 runs judged and did not ship, each marked `seeded: true` with "reason not recorded at the time", so inherited verdicts stay distinguishable from deliberate ones. The 11-30 pull now reads 0 new. | fix | shipped |
| G2 — triage re-written by hand each week | `scripts/goodreads_triage.py` dedups by review id, reads the nested JSON, marks shipped / declined / NEW, and flags a reviewer already on the timeline under another URL (the Carol Van Den Hende case). Six pytest cases. | make impossible | shipped |
| G3 — the prompt taught field shapes instead of calling a tool | The Goodreads prompt opens with "DO NOT WRITE A TRIAGE SCRIPT" and the two commands. | mechanism | shipped |

## Open items

None.
