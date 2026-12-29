# The Goodreads lane forgot that it had run, and forgot a decline

**Date:** 2026-12-29
**Found by:** the watchdog's catch-up check ("goodreads … missed: Mon 28 10:33"),
then a re-triage of the 12-28 pull that still showed Amy Wass as NEW.

## What happened

The 12-28 Goodreads scan ran at 11:03: it pulled 30 reviews, shipped Andreas
Konstantinou and Esteban (629ce19), and declined Amy Wass as mixed with
`goodreads_triage.py --decline 8962040093`. The next morning:

1. `scan_catchup.py` reported the scan as missed. `.scan-state.json` still held
   `goodreads: 2026-12-21T19:05:00Z`, because nothing wrote the 12-28 watermark.
   The Goodreads job in docs/CRONS.md never mentions a watermark; the 12-21 one
   had been written by hand.
2. Re-triaging the same pull still listed Amy Wass as NEW. The ledger held the
   decline under `8962040093`, the number in her review URL. Since the
   tortuga actor took over on 2026-12-07, triage has looked declines up only
   by `reviewKcaId` (`kca://…`). All 34 other declines were keyed by kca id;
   this was the first one recorded from the URL.

## Five whys

**1. Why did it happen?** The watermark write was a step that existed only in my
memory of the job; the decline was saved under an id that triage never reads.

**2. Why was that possible?** Both pieces of state were written by hand next to
a script that already had the information: triage reads every row's
`scrapedAt` and `reviewId`, yet it neither recorded the run nor matched the
review number.

**3. Why did that condition exist?** `--decline` accepts any string and reports
"recorded" without checking the id against the shape triage looks up. That
"recorded" was true and useless: a write that no reader will ever match.

**4. Why was it not already prevented?** No test went from a decline written
through the CLI back through triage. The existing tests pass declines in under
the key triage expects, so they test only half the round trip, the same lesson
as `feedback_verify_in_dom`: a test that reads one side of a seam isn't testing
the seam.

**5. Why does the system allow that class of thing?** Run-state for the scan
lanes is written by the person following each job, one job at a time, so
every job's prose has to remember it. Three jobs have now dropped a step the
catch-up check depends on: the morning comment-archive feed (12-27), this
watermark, and the morning scan's `record_run`, whose signature I called
wrongly on 12-26. Bottoms out there: the remedy is to move each write into
the script the job already runs, which this postmortem does for Goodreads.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | 12-28 watermark written from the pull's own `scrapedAt`; the Amy Wass decline now holds | fix | shipped |
| 2 — the local condition | `goodreads_triage.py` writes the `goodreads` watermark itself from the earliest `scrapedAt`, so no run can forget it | impossible | shipped |
| 3 — the process | triage matches a decline under either the kca id or the review number | impossible | shipped |
| 4 — why it wasn't caught | `test_triaging_a_pull_records_that_the_scan_ran` and `test_a_decline_recorded_by_review_number_holds` go through `main()` and `triage()` end to end | failing test | shipped |
| 5 — the system | the other lanes still write watermarks by hand; `scan-triage.py --archive` could record them the same way, but it serves seven sources with different watermark names and launch-time semantics, so that needs a design rather than a patch | mechanism | open |

## Open items

- Move the remaining lanes' watermark writes into `scan-triage.py --archive`
  (or an explicit `--source` flag on it), so writing the archive records the
  run. Until then the catch-up check is what catches a forgotten write, as it
  did here.
