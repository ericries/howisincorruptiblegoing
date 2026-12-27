# One late job was reported as a zone shift

**Date:** 2026-12-27
**Found by:** the weekly recall audit, which runs `scan_catchup.py` and printed
"ZONE MISMATCH — … trust nothing here" over a schedule that was correct.

## What happened

`scan_catchup.py` printed:

    ZONE MISMATCH — the scheduler is not counting in this machine's zone,
    so every slot below is in the wrong zone. Convert by hand; trust nothing here.
      comment-archive last fired Fri 25 18:16 here, 7.5h after its `47 10 * * 1,3,5` slot

The machine and the scheduler were both on Pacific time. In the same file,
`data/cron-fires.json`, the watchdog had fired at 08:47 for an 08:17 slot and the
morning scan at 09:37 for 09:07, both on time. The comment archive's 18:16
"fire" was the catch-up on 12-25: after a day of load averages over 100, the
morning scan, comment archive, evening scan and sidebar were run together in the
evening, and the comment archive was invoked with `--fired`. The comment archive
runs only on Mon/Wed/Fri, so that stale record stays the job's latest fire until
Monday, and the false alarm would have repeated in every session until then.

## Five whys

**1. Why did it happen?** `zone_warnings` treated any single fire more than three
hours past its slot as proof the scheduler was counting in another zone.

**2. Why was that possible?** It was built on 2026-12-15 from one case, a real
zone shift, and a real zone shift shows up in every job. It didn't account for
the two ordinary ways one job alone runs late: a hand-run catch-up, and a cron
that fires late because the laptop was shut (crons fire only while the REPL is
idle, so a laptop opened at noon fires the 09:07 scan at noon).

**3. Why did that condition exist?** The test that pinned the behaviour
(`test_the_last_fire_is_read_back_from_what_cron_prompt_recorded`) recorded only
fires that were wrong, so no test held a mix of late and on-time jobs. The check
was tested only on the case it was built to catch, never on the case it should
stay quiet about.

**4. Why was it not already prevented?** Nothing tells a scheduler fire apart from
a hand run: `--fired` is a flag the caller passes, and a catch-up passes it just
as the cron does. That distinction belongs in the reading, which can see whether
other jobs agree, not in the writer, which can't know.

**5. Why does the system allow that class of thing?** It's the class in
`feedback_a_gate_must_not_accuse_when_it_cannot_read`: the check reached a
verdict from less evidence than it needed, and its wording ("trust nothing")
made the false positive expensive. Bottoms out there. The general rule already
exists; this check simply never applied it.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | the comment-archive record is now reported as a late fire, not a zone mismatch | fix | shipped |
| 2 — the local condition | `zone_warnings` needs `ZONE_SHIFT_MIN_JOBS = 2` jobs to agree before it claims a shift | check | shipped |
| 3 — the process | `test_one_late_job_is_a_late_fire_not_a_zone_shift` pins the mixed case alongside the original all-wrong case | failing test | shipped |
| 4 — why it wasn't caught | a lone late fire still prints, as one line via `late_fires()`, so nothing is hidden, and it says plainly that it isn't a zone shift | visible | shipped |
| 5 — the system | declined: the general rule is already recorded; a second copy of it here would be prose, and the mechanism above is the enforcement | — | declined |

## Open items

None.
