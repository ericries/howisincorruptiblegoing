# Catch-up keyed a job on one lane

**Date:** 2026-12-07
**Found by:** me in the 2026-12-05 watchdog, which reported Friday's evening scan
as missed when I had run it. I left it open; Eric asked for every open issue to be fixed.

## What happened

`scan_catchup.py` decided whether a job ran by reading **one** watermark per
job. The evening scan was keyed on `linkedin-mentions`. On 2026-12-04 the
evening scan ran: it pulled X mentions and TikTok, wrote both watermarks, and
ran the comment archive. It deliberately did not re-pull `linkedin-mentions`,
because that lane had been pulled nine hours earlier and the window was 24h.
Catch-up read the one lane and reported the job missed.

The same table tracked only 4 of the 7 jobs. The weekly recall audit was not
tracked at all: a closed laptop could skip it and nothing would say so.

## Five whys

**1. Why the false report?** The job was represented by one lane, and that
lane was the one the run skipped.

**2. Why one lane?** The table was written when each scan pulled every lane
every time, so any one lane stood in for the job. Once jobs started choosing
lanes by derived window, one lane stopped being a proxy for the job.

**3. Why wasn't the mismatch noticed when the windows changed?** The proxy
failed only in the safe direction, a redundant pull instead of a missed one,
so it cost money quietly rather than data loudly. The opposite failure, a
shallow lane advancing the comment archive's clock, was fixed on 2026-12-02 as
if it were a separate bug.

**4. Why were they fixed separately?** Each was diagnosed on its own symptom,
one a false miss and the other a false run. They are the same design error:
a job's identity reduced to one watermark that other activity can move or skip.

**5. Why does the system allow that?** `JOBS` records *which* lane proves a
run, but no test checked that it lists the lanes the job's prompt actually
writes. The table and the prompts drifted apart with nothing comparing them.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | Friday's report was already explained in `cf37d58`. Today `scan_catchup` reads correctly. | fix | shipped |
| 2 — one lane per job | `JOBS` entries take `sources`, and a job ran if **any** of its lanes did. Two pytest cases: one lane skipped means not owed, and all lanes stale means owed. | fix | shipped |
| 3 — the safe direction hid it | Same change, since one table now covers both directions. The comment-archive lane check from 2026-12-02 still guards the deep pull's own clock. | fix | shipped |
| 4 — the two bugs diagnosed separately | This postmortem names them as one class, and the 12-02 fix is cited above. | visible | shipped |
| 5 — table and prompts drifted | `test_every_lane_a_scan_prompt_watermarks_is_listed_for_its_job` pins the morning and evening lane sets. The recall audit is now tracked (`recall-alternate`, seeded with the real 12-06 launch time), and its prompt says to write that watermark. | fail loudly | shipped |
| — watchdog and sidebar untracked | Declined. Neither pulls data. A missed watchdog is caught by the next one (`cron_roll.py --check`), and a missed sidebar leaves the rail unchanged for a day, which the next sidebar run corrects. | — | declined |

## Open items

None.
