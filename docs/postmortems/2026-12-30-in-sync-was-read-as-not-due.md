# "In-sync" was read as "no roll due" for three days

**Date:** 2026-12-30
**Found by:** me, rereading the watchdog job while working out when the
morning scan's cron would expire.

## What happened

The watchdog job says: "roll every job every run, even when nothing is
missing." On 12-27, 12-28 and 12-29 the watchdog ran `cron_roll.py --check`, got
seven lines of `✓ … in-sync … rolled 2026-12-26T16:53:08Z`, and reported "no
rolls due". Nothing was rolled. Six crons dated from 12-26 and the morning
scan from 12-25, so all seven were drifting toward expiries on Jan 1 and Jan 2,
the same cohort failure that took out five jobs on 2026-10-13. All seven were
rolled on 12-30 and now expire 2027-01-06.

## Five whys

**1. Why did it happen?** I read `in-sync` as a verdict on the cron's health.
It means only that the live pointer matches the file.

**2. Why was that possible?** The check printed nothing about age or expiry, so
the one question the watchdog exists to answer, "when does each cron die?", had
no line in its output. The ✓ mark answered a different question and looked
like it answered this one.

**3. Why did that condition exist?** `--check` was built on 11-16 to catch
*content* drift (a prompt edited but not re-rolled), when the habit was to roll
every day anyway. Once rolling stopped being automatic, the check's silence on
age became a hole.

**4. Why was it not already prevented?** No test pinned a stale roll. Every
test recorded a roll and checked it immediately, so "how old is it" never came
up.

**5. Why does the system allow that class of thing?** A green mark from one
check gets taken as an all-clear for a neighbouring question. It's the class in
`feedback_gate_reads_the_surface_that_breaks`. Bottoms out there.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | all seven rolled 12-30; expiry now 2027-01-06 | fix | shipped |
| 2 — the local condition | `--check` prints each cron's expiry on every line | visible | shipped |
| 3 — the process | a roll two or more days old reads `! roll-overdue` and sets a non-zero exit, so a skipped roll can't read as ✓ | fail loudly | shipped |
| 4 — why it wasn't caught | `test_check_says_when_a_cron_expires_and_flags_a_skipped_roll`; the older tests now pin their clock to their own roll date | failing test | shipped |
| 5 — the system | declined: the general lesson is already recorded; the mechanism above is the enforcement for this check | — | declined |

## Open items

None.
