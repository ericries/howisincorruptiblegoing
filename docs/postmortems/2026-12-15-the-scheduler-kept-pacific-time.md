# The machine moved to UTC+10; the scheduler stayed on Pacific time

**Date:** 2026-12-15
**Found by:** the watchdog firing at 02:47 by the Mac's clock, which no 8:17 job can do. Nobody asked; it was noticed while reading `date` for the report.

## What happened

Eric travelled, and the Mac's zone changed to Australia/Brisbane (UTC+10) while
the Claude session kept running. The session's cron scheduler had resolved its
zone at startup and kept firing on Pacific time: the `17 8 * * *` watchdog fired
at 16:47 UTC — 08:47 PT, 02:47 Brisbane.

Two errors followed in one day:

1. During the 12-15 catch-up I hand-converted the DisrupTV one-shot (meant for
   Dec 18 11:37 PT, just after an embargo) into the new zone, `37 5 19 12 *`.
   Since the scheduler counts in PT, that would have fired on Dec 19 at 05:37 PT,
   18 hours late. The original `37 11 18 12 *` was right; it is restored.
2. `scan_catchup.py` built every slot in the machine's zone and reported the
   18:03 evening scan as missed for "Tue 15 18:03" — at 08:50 PT on the 15th,
   nine hours before it was due. Not acted on.

## Five whys

**1. Why did it happen?** Two components each assumed "local time" meant the same
zone. The scheduler's local is fixed when the process starts; the machine's local
is whatever `/etc/localtime` says now.

**2. Why was that possible?** Nothing recorded the scheduler's actual clock.
`scan_catchup._local_zone()` was written carefully for DST (2026-11-01) but
could only ever see the machine's zone.

**3. Why did that condition exist?** The DST fix proved slots land on their stated
local hour *in the machine's zone*, and the assumption that the scheduler shares
that zone was never written down as an assumption, so no test exercised it.

**4. Why was it not already prevented?** There was no evidence on disk of when jobs
actually fire — only watermarks, which record when work finished, not when the
scheduler fired. Without a fire time there is nothing to compare a slot against.

**5. Why does the system allow that class of thing?** The repo knows the cron
expressions but not the clock that interprets them. A schedule is
(expression, zone), and the zone half lives in a process nothing can inspect.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | DisrupTV one-shot restored to `37 11 18 12 *`; the false evening-scan miss was not run | fix | shipped |
| 2 — the local condition | `cron-prompt.py <job> --fired` records each scheduled fire and its expression to `data/cron-fires.json`; every pointer now passes `--fired`, so hand-run reads do not pollute it (`test_the_pointer_marks_a_scheduled_fire`) | mechanism | shipped |
| 3 — the process | `scan_catchup.zone_mismatch()`: a recurring cron is late, never early, so a fire more than 3h past its most recent slot is a zone disagreement; tested in both directions and on the 12-15 instance | failing test | shipped |
| 4 — why it wasn't caught | `scan_catchup.py` prints ZONE MISMATCH above its findings and says not to trust them — the session-start step and the watchdog both run it | make it visible | shipped |
| 5 — the system | catch-up could convert slots into the scheduler's inferred zone instead of only warning; declined for now — an offset inferred from a late fire is ambiguous by the queue delay, and a loud warning plus a session restart (which re-resolves the zone) is enough for a travel event | structural change | declined |

## Open items

None open. Level 5 is declined with the reason above. A restart of the Claude
session would put the scheduler on the Mac's zone again, after which the crons'
local hours mean the new zone.
