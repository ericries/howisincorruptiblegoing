# A batch read too early charged every post a strike

**Date:** 2026-12-09
**Found by:** me, in the watchdog: the ingest printed "0/20 recovered;
failures counted" seconds after the batch was launched.

## What happened

The daily LinkedIn capture batch (`supreme_coder/linkedin-post`, 20 URLs) was
launched at 16:48:38Z and ingested at once with
`backfill_source_text.py --from-dataset`. The dataset read was empty, and all
20 posts took a strike in `.linkedin-capture-attempts.json`. Two strikes
retire a post for good. Re-run after the fix, the run had SUCCEEDED in 12
seconds with zero items. Its log needs an API token, so the cause is
unconfirmed, but on 2026-12-07 the actor's shared account pool ran dry in the
same way. The 20 posts were charged a second strike. Both rounds were undone
by hand, and the plan still reads 135 recoverable.

## Five whys

**1. Why did 20 posts take strikes?** Each was counted as a failed capture.

**2. Why?** `--from-dataset` read the dataset once and treated whatever came
back as the run's verdict, with no check that the run had finished.

**3. Why was that possible when `scan-triage.fetch()` exists to wait for
completion?** This path was written apart from scan-triage and never used it.
The same "a dataset read is not a finished run" lesson had been learned
for scans (2026-11-02) and not carried to this script.

**4. Why did the second read, which waited, still charge them?** A
finished run that returned nothing was read as twenty separate post
failures. A strike is meant to say something about a post. A whole batch coming back
empty says something about the actor.

**5. Why does the system allow that?** The strike counter only weighed
whether a post was captured, never whether the evidence could say anything
about that post. Retirement is permanent, so a counter that cannot tell
"this post failed" from "nothing ran" spends recoverable posts on outages.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | The 40 false strikes are removed and the batch is re-queued. The plan reads 135 recoverable. | fix | shipped |
| 2 — no completion check | `read_dataset()` returns the items and whether the run behind them has finished. An unfinished run keeps the batch pending and counts nothing. Tested. | make impossible | shipped |
| 3 — a second reader beside scan-triage | The status check reads the run the way scan-triage does, items first and status second, so a run finishing between the two reads looks unsettled, never complete. | fail loudly | shipped |
| 4 — an outage read as post failures | `finish_batch()` charges no strikes when the whole batch returned nothing, and prints that the actor failed and to stop for the day. Tested. | make impossible | shipped |
| 5 — strikes without evidence | Both rules live in `finish_batch()`, the one place a strike is decided. Every strike now needs a finished run that returned items, which is evidence about the post. | make impossible | shipped |

## Open items

None.
