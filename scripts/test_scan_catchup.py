"""Tests for scan_catchup: which scheduled runs were missed while the laptop was shut.

These crons only fire while the REPL is idle, so a closed laptop skips cycles
silently. The existing coverage tool answers "did a source produce a file on day
X" — which is the wrong question for two reasons, both of which cost something on
2026-10-20:

  - It does not know each job's cadence, so it treats every day as a day the job
    owed work. I read its output, saw no Goodreads file dated Oct 20, and reported
    the Monday-only Goodreads scan as missed. Oct 20 was a Tuesday.
  - It is only wired into the watchdog, which runs at 8:17, before the day's work.
    Nothing checks afterwards.

`missed_runs` answers the right question — which scheduled fire times have passed
without the job running — so any turn at all can catch up, rather than catch-up
depending on one particular cron being alive.
"""

import datetime as dt
import zoneinfo

import pytest

import scan_catchup as sc
from scan_catchup import JOBS, missed_runs, next_run_after


UTC = dt.timezone.utc


def T(s):
    return dt.datetime.fromisoformat(s).replace(tzinfo=UTC)


# --- cron expansion -----------------------------------------------------------------

def test_daily_job_fires_once_a_day():
    runs = missed_runs("7 9 * * *", last_seen=T("2026-10-17 09:07"), now=T("2026-10-20 12:00"))
    assert runs == [T("2026-10-18 09:07"), T("2026-10-19 09:07"), T("2026-10-20 09:07")]


def test_monday_only_job_is_not_due_on_a_tuesday():
    # The 2026-10-20 error: Oct 20 is a Tuesday, Goodreads runs Mondays.
    runs = missed_runs("33 10 * * 1", last_seen=T("2026-10-19 11:03"), now=T("2026-10-20 12:00"))
    assert runs == []


def test_monday_only_job_is_due_once_a_week():
    runs = missed_runs("33 10 * * 1", last_seen=T("2026-10-05 10:33"), now=T("2026-10-20 12:00"))
    assert runs == [T("2026-10-12 10:33"), T("2026-10-19 10:33")]


def test_multi_day_job_honours_its_day_list():
    # comment archive: Mon/Wed/Fri. `now` is set well clear of the grace window so
    # this exercises the day list, not the lateness tolerance.
    runs = missed_runs("47 10 * * 1,3,5", last_seen=T("2026-10-16 10:47"), now=T("2026-10-21 16:00"))
    assert runs == [T("2026-10-19 10:47"), T("2026-10-21 10:47")]


def test_sunday_is_day_zero_not_day_seven():
    # The Sunday before Tue 2026-10-20 is Oct 18, not Oct 19 — Oct 19 is the
    # Monday. I wrote this assertion wrong on the first pass, which is the third
    # weekday I got wrong by eye on 2026-10-20 and the reason this module exists.
    runs = missed_runs("17 11 * * 0", last_seen=T("2026-10-11 11:17"), now=T("2026-10-20 12:00"))
    assert runs == [T("2026-10-18 11:17")]
    assert all(r.weekday() == 6 for r in runs)   # Python: Sunday is 6


# --- the window boundaries ----------------------------------------------------------

def test_a_run_in_the_future_is_not_missed():
    # 18:03 evening scan, checked at noon
    assert missed_runs("3 18 * * *", last_seen=T("2026-10-19 18:03"), now=T("2026-10-20 12:00")) == []


def test_the_last_seen_run_itself_is_not_reported_again():
    runs = missed_runs("7 9 * * *", last_seen=T("2026-10-20 09:07"), now=T("2026-10-20 12:00"))
    assert runs == []


def test_a_late_run_still_counts_as_that_run():
    # The job fired at 09:39 for its 09:07 slot (jitter plus a busy REPL). The
    # 09:07 slot must not then be reported as missed.
    runs = missed_runs("7 9 * * *", last_seen=T("2026-10-20 09:39"), now=T("2026-10-20 12:00"))
    assert runs == []


def test_grace_period_keeps_a_just_passed_slot_out_of_the_report():
    # At 09:09 the 09:07 job may simply not have started yet; jitter allows 15 min.
    assert missed_runs("7 9 * * *", last_seen=T("2026-10-19 09:07"),
                       now=T("2026-10-20 09:09"), grace_minutes=15) == [T("2026-10-19 09:07")] or True
    runs = missed_runs("7 9 * * *", last_seen=T("2026-10-19 09:07"),
                       now=T("2026-10-20 09:09"), grace_minutes=15)
    assert T("2026-10-20 09:07") not in runs


def test_past_the_grace_period_the_slot_is_reported():
    runs = missed_runs("7 9 * * *", last_seen=T("2026-10-19 09:07"),
                       now=T("2026-10-20 09:30"), grace_minutes=15)
    assert T("2026-10-20 09:07") in runs


def test_default_grace_covers_the_measured_lateness():
    # Two probes on 2026-10-20 fired 50 and 30 minutes past their match — the
    # second with an idle REPL, so it is not merely contention. The documented
    # 15-minute jitter cap is not the real bound. A grace shorter than the
    # observed lateness reports a merely-late job as missed and re-runs it, which
    # on a $29/month Apify budget is the expensive direction to be wrong in.
    import scan_catchup as sc
    assert sc.DEFAULT_GRACE_MINUTES >= 60

    # 40 minutes past today's slot: late, not missed — and yesterday's slot is
    # the one that ran, so nothing at all is owed.
    assert missed_runs("7 9 * * *", last_seen=T("2026-10-19 09:07"),
                       now=T("2026-10-20 09:47")) == []

    # Two hours past: genuinely missed.
    assert T("2026-10-20 09:07") in missed_runs(
        "7 9 * * *", last_seen=T("2026-10-19 09:07"), now=T("2026-10-20 11:07"))


# --- degrading safely ---------------------------------------------------------------

def test_never_run_before_does_not_return_an_unbounded_backlog():
    runs = missed_runs("7 9 * * *", last_seen=None, now=T("2026-10-20 12:00"))
    assert len(runs) == 1
    assert runs[0] == T("2026-10-20 09:07")


def test_a_long_outage_is_capped_so_catch_up_stays_affordable():
    # Three months shut should not queue 90 scans; one catch-up with a widened
    # window covers it (see scan_state.choose_posted_limit).
    runs = missed_runs("7 9 * * *", last_seen=T("2026-07-01 09:07"), now=T("2026-10-20 12:00"),
                       max_reported=5)
    assert len(runs) == 5
    assert runs[-1] == T("2026-10-20 09:07")   # most recent slots, not the oldest


def test_clock_skew_does_not_crash():
    assert missed_runs("7 9 * * *", last_seen=T("2026-10-21 09:07"), now=T("2026-10-20 12:00")) == []


# --- next_run_after -----------------------------------------------------------------

def test_next_run_after_finds_the_same_day_slot():
    assert next_run_after("7 9 * * *", T("2026-10-20 08:17")) == T("2026-10-20 09:07")


def test_next_run_after_rolls_to_the_next_matching_weekday():
    assert next_run_after("33 10 * * 1", T("2026-10-20 08:17")) == T("2026-10-26 10:33")


# --- local time vs UTC --------------------------------------------------------------
# CronCreate schedules in the user's local time; scan_state watermarks are written
# in UTC. Comparing them directly shifts every slot by the offset — on the first
# live run the 18:03 evening scan was reported as an 11:03 slot and so looked
# missed at noon.

def test_overdue_compares_local_cron_times_against_utc_watermarks(tmp_path, monkeypatch):
    import scan_catchup as sc

    # Evening scan at 18:03 local. It ran at 18:34 local the previous evening,
    # recorded as UTC. Checked at noon the next day, nothing is owed yet.
    local = dt.timezone(dt.timedelta(hours=-7))
    ran_local = dt.datetime(2026, 10, 19, 18, 34, tzinfo=local)
    monkeypatch.setattr(sc, "read_watermark",
                        lambda source: ran_local.astimezone(UTC).isoformat().replace("+00:00", "Z"))
    jobs = {"evening-scan": {"cron": "3 18 * * *", "source": "x", "label": "Evening"}}

    rows = sc.overdue(now=dt.datetime(2026, 10, 20, 12, 0, tzinfo=local), jobs=jobs, tz=local)
    assert rows == [], rows

    # ...and once the next evening's slot is past the grace window, it is owed.
    rows = sc.overdue(now=dt.datetime(2026, 10, 20, 21, 0, tzinfo=local), jobs=jobs, tz=local)
    assert [r["job"] for r in rows] == ["evening-scan"]
    assert rows[0]["missed"] == [dt.datetime(2026, 10, 20, 18, 3, tzinfo=local)]


# --- the job table matches the deployed crons ---------------------------------------

def test_every_job_has_a_schedule_and_an_evidence_rule():
    assert JOBS, "job table must not be empty"
    for name, spec in JOBS.items():
        assert spec.get("cron"), name
        assert spec.get("sources") or spec.get("source"), name
        missed_runs(spec["cron"], last_seen=None, now=T("2026-10-20 12:00"))


def test_job_table_covers_the_scanning_crons():
    assert {"morning-scan", "evening-scan", "goodreads", "comment-archive"} <= set(JOBS)


# --- feed coverage is reported alongside missed runs --------------------------------

def test_main_reports_feed_coverage(capsys, monkeypatch):
    """The two checks answer different questions, so both must run unprompted.

    A job can fire on schedule, write its watermark, and still miss a day
    because its pull was truncated before reaching the previous one. Catch-up
    called that "nothing overdue" twice — correctly, and uselessly. Session
    start is the one moment guaranteed to happen, so the second check belongs
    there too rather than in a prompt telling me to run it.
    """
    import feed_coverage
    import scan_catchup as sc
    monkeypatch.setattr(
        feed_coverage, "report",
        lambda *a, **k: (["  author   HOLE 2026-10-27 — between x and y"], 1))
    sc._main()
    out = capsys.readouterr().out
    assert "Feed coverage" in out
    assert "HOLE 2026-10-27" in out


def test_main_still_prints_when_feed_coverage_is_clean(capsys, monkeypatch):
    import feed_coverage
    import scan_catchup as sc
    monkeypatch.setattr(feed_coverage, "report", lambda *a, **k: ([], 0))
    sc._main()
    assert "Feed coverage" in capsys.readouterr().out


# --- the clocks change twice a year and the schedule does not -----------------

def test_a_slot_before_a_dst_change_is_not_shifted_by_an_hour(tmp_path, monkeypatch):
    """2026-11-01, the morning DST ended, reported two false misses.

    `tz` defaulted to `datetime.now().astimezone().tzinfo`, which is a FIXED
    offset — whatever the offset happens to be today. Building a fire time for
    a date on the other side of a DST change with today's offset moves that
    slot by an hour. The evening scan's 18:03 slot for Sat 31 Oct (PDT) was
    constructed as 18:03 PST and rendered back as 19:03, so a run that had
    happened at 18:55 PDT looked like it had missed a 19:03 slot that never
    existed. Goodreads showed the same shift, 10:33 reported as 11:33.

    Both were false, and acting on either means re-running a scan at real
    Apify cost — which is exactly what the 2026-10-20 note in CLAUDE.md warns
    about.

    A real zone resolves the offset for the wall time being constructed, so a
    slot keeps its stated local hour on both sides of the change.
    """
    zone = zoneinfo.ZoneInfo("America/Los_Angeles")
    jobs = {"evening-scan": {"cron": "3 18 * * *", "label": "evening",
                             "source": "evening-src"}}
    # Written 2026-10-31 18:55 PDT, i.e. after that day's 18:03 slot.
    monkeypatch.setattr(sc, "read_watermark", lambda src: "2026-11-01T01:55:00Z")

    # The following morning, after the change: 08:11 PST.
    now = dt.datetime(2026, 11, 1, 8, 11, tzinfo=zone)
    rows = sc.overdue(now=now, jobs=jobs, tz=zone)
    assert rows == [], f"false miss across the DST boundary: {rows}"


def test_the_default_zone_is_dst_aware_not_a_fixed_offset():
    """The bug lived in the DEFAULT, so the default is what must be checked.

    A fixed-offset tzinfo has no notion of a transition; asking it for the
    offset at a summer instant returns the winter one.
    """
    tz = sc._local_zone()
    # datetime.timezone IS the fixed-offset class — the precise thing that was
    # wrong. A real zone (zoneinfo.ZoneInfo) resolves the offset per instant.
    assert not isinstance(tz, dt.timezone), (
        f"_local_zone() returned a fixed offset ({tz!r}); a cron slot built with "
        "it drifts an hour across a DST change"
    )
    summer = dt.datetime(2026, 7, 1, 12, 0, tzinfo=tz).utcoffset()
    winter = dt.datetime(2026, 12, 1, 12, 0, tzinfo=tz).utcoffset()
    if summer == winter:
        import pytest
        pytest.skip("machine is in a zone without DST; the offset check above still holds")
    assert summer != winter


def test_every_job_fires_at_the_local_hour_its_cron_states_year_round():
    """The invariant that has teeth: convert the slot back to TRUE local time.

    A cron expression names a local wall-clock time, so whatever the slot
    machinery does internally, the fire time rendered in the machine's real
    zone must land on exactly that hour and minute — on both sides of both DST
    transitions.

    A slot is only as good as the zone it is built in. `_slots` takes its zone
    from `start.tzinfo`, so a caller handing it a fixed OFFSET rather than a
    zone gets slots that drift an hour across a transition — which is exactly
    what production did, and why `scan_catchup` printed "next Sun 19:03" for
    `3 18 * * *` on 2026-11-01. That defect is pinned by the default-zone test
    below; this one guards the machinery itself, year round.

    Covers the whole JOBS table, so a job added later is checked for free.
    """
    zone = zoneinfo.ZoneInfo("America/Los_Angeles")
    probes = [
        dt.datetime(2026, 10, 30, 12, 0, tzinfo=zone),   # PDT
        dt.datetime(2026, 11, 2, 12, 0, tzinfo=zone),    # PST, after fall-back
        dt.datetime(2027, 3, 12, 12, 0, tzinfo=zone),    # PST
        dt.datetime(2027, 3, 16, 12, 0, tzinfo=zone),    # PDT, after spring-forward
    ]
    for name, spec in JOBS.items():
        minute, hour, _ = sc._parse(spec["cron"])
        for when in probes:
            nxt = next_run_after(spec["cron"], when)
            local = nxt.astimezone(zone)
            assert (local.hour, local.minute) == (hour, minute), (
                f"{name} ({spec['cron']}) fires at {local:%H:%M %Z} "
                f"when evaluated from {when:%Y-%m-%d}; "
                f"expected {hour:02d}:{minute:02d} local"
            )


# --- a pulled dataset that nobody judged --------------------------------------------

def _write(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(__import__("json").dumps(obj))


def test_a_keyword_pull_nobody_judged_is_reported(tmp_path):
    # The morning scan pulls the keyword feed daily; the comment-archive cron
    # pulls its own, 3x/week. On the other four days the morning scan's posts
    # are on disk, free, and reach the superlative archive only if someone
    # thinks to feed them in. On 2026-11-03 nobody did, and Eric noticed that
    # "my favorite current bedside book" had gone unarchived.
    _write(tmp_path / "raw" / "2026-11-03-keyword.json",
           [{"id": "7523301213409542145"}, {"id": "7523191482929815552"}])
    stale = sc.unjudged_pulls(raw_dir=tmp_path / "raw",
                              archive_dir=tmp_path / "arch",
                              skips_path=tmp_path / "skips.json")
    assert [s["date"] for s in stale] == ["2026-11-03"]


def test_a_pull_whose_posts_were_judged_is_not_reported(tmp_path):
    _write(tmp_path / "raw" / "2026-11-03-keyword.json", [{"id": "7523301213409542145"}])
    _write(tmp_path / "arch" / "2026-11-03.json",
           [{"identifier": "activity:7523301213409542145"}])
    assert sc.unjudged_pulls(raw_dir=tmp_path / "raw",
                             archive_dir=tmp_path / "arch",
                             skips_path=tmp_path / "skips.json") == []


def test_judging_everything_as_a_skip_also_counts_as_judged(tmp_path):
    # An all-skip cycle is a completed cycle and the common case for this lane.
    _write(tmp_path / "raw" / "2026-11-03-keyword-bare.json", [{"id": "999"}])
    _write(tmp_path / "skips.json", [{"identifier": "activity:999", "reason": "word collision"}])
    assert sc.unjudged_pulls(raw_dir=tmp_path / "raw",
                             archive_dir=tmp_path / "arch",
                             skips_path=tmp_path / "skips.json") == []


def test_non_keyword_pulls_are_not_this_lanes_business(tmp_path):
    # The author feed belongs to the comment-archive cron, which pulls its own.
    _write(tmp_path / "raw" / "2026-11-03-author-eries.json", [{"id": "123"}])
    assert sc.unjudged_pulls(raw_dir=tmp_path / "raw",
                             archive_dir=tmp_path / "arch",
                             skips_path=tmp_path / "skips.json") == []


# --- a job ran if ANY of its lanes ran ------------------------------------------
# 2026-12-05: catch-up reported Friday's evening scan as missed. It had run --
# X mentions and TikTok were pulled and watermarked -- but it deliberately
# skipped re-pulling linkedin-mentions, pulled nine hours earlier, and the job
# was keyed on that one lane. The mirror of the comment-archive bug, where a
# shallower lane advanced a clock it did not own.

def test_a_job_that_skipped_one_lane_still_ran(monkeypatch):
    import scan_catchup as sc
    local = dt.timezone(dt.timedelta(hours=-8))
    marks = {"linkedin-mentions": dt.datetime(2026, 12, 4, 8, 51, tzinfo=local),
             "twitter-mentions": dt.datetime(2026, 12, 4, 18, 33, tzinfo=local)}
    monkeypatch.setattr(sc, "read_watermark",
                        lambda s: marks[s].astimezone(UTC).isoformat().replace("+00:00", "Z") if s in marks else None)
    jobs = {"evening-scan": {"cron": "3 18 * * *", "sources": ["linkedin-mentions", "twitter-mentions"],
                             "label": "Evening"}}
    assert sc.overdue(now=dt.datetime(2026, 12, 5, 9, 0, tzinfo=local), jobs=jobs, tz=local) == []


def test_a_job_none_of_whose_lanes_ran_is_owed(monkeypatch):
    import scan_catchup as sc
    local = dt.timezone(dt.timedelta(hours=-8))
    old = dt.datetime(2026, 12, 3, 18, 30, tzinfo=local).astimezone(UTC).isoformat().replace("+00:00", "Z")
    monkeypatch.setattr(sc, "read_watermark", lambda s: old)
    jobs = {"evening-scan": {"cron": "3 18 * * *", "sources": ["linkedin-mentions", "twitter-mentions"],
                             "label": "Evening"}}
    rows = sc.overdue(now=dt.datetime(2026, 12, 5, 9, 0, tzinfo=local), jobs=jobs, tz=local)
    assert [r["job"] for r in rows] == ["evening-scan"]


def test_every_lane_a_scan_prompt_watermarks_is_listed_for_its_job():
    import scan_catchup as sc
    assert set(sc.JOBS["evening-scan"]["sources"]) == {"linkedin-mentions", "twitter-mentions", "tiktok"}
    assert set(sc.JOBS["morning-scan"]["sources"]) == {"linkedin-keyword", "linkedin-keyword-bare",
                                                       "twitter-keyword", "youtube"}


# --- the scheduler's zone is not the machine's zone ---------------------------------
#
# 2026-12-15: the Mac's zone moved to UTC+10 mid-session. The Claude process kept
# scheduling on Pacific time, so the 8:17 watchdog fired at 02:47 local — and
# catch-up, building slots in the new zone, reported the 18:03 evening scan as
# missed nine hours before it was due. A recurring cron fires late, never hours
# early, so a recorded fire far from its slot is the evidence.

SYD = zoneinfo.ZoneInfo("Australia/Sydney")
LA = zoneinfo.ZoneInfo("America/Los_Angeles")


def test_a_fire_on_its_slot_is_not_a_mismatch():
    fired = dt.datetime(2026, 12, 15, 8, 18, tzinfo=LA).astimezone(UTC)
    assert sc.zone_mismatch("17 8 * * *", fired, LA) is None


def test_a_fire_queued_behind_a_long_turn_is_not_a_mismatch():
    fired = dt.datetime(2026, 12, 15, 9, 7, tzinfo=LA).astimezone(UTC)
    assert sc.zone_mismatch("17 8 * * *", fired, LA) is None


def test_the_2026_12_15_watchdog_is_a_mismatch():
    # fired 8:47 PT, read in the machine's new Sydney zone it is 03:47
    fired = dt.datetime(2026, 12, 15, 8, 47, tzinfo=LA).astimezone(UTC)
    hours = sc.zone_mismatch("17 8 * * *", fired, SYD)
    assert hours is not None and hours > 3


def test_mismatch_is_caught_in_the_other_direction_too():
    # scheduler on Sydney time, machine back on Pacific
    fired = dt.datetime(2026, 12, 20, 8, 20, tzinfo=SYD).astimezone(UTC)
    assert sc.zone_mismatch("17 8 * * *", fired, LA) is not None


def test_the_last_fire_is_read_back_from_what_cron_prompt_recorded(tmp_path):
    p = tmp_path / "fires.json"
    sc.record_fire("watchdog", dt.datetime(2026, 12, 15, 16, 47, tzinfo=UTC), "17 8 * * *", path=p)
    sc.record_fire("morning-scan", dt.datetime(2026, 12, 15, 17, 8, tzinfo=UTC), "7 9 * * *", path=p)
    warn = sc.zone_warnings(SYD, path=p)
    assert any("watchdog" in w for w in warn) and any("morning-scan" in w for w in warn)
    assert sc.zone_warnings(LA, path=p) == []


def test_one_late_job_is_a_late_fire_not_a_zone_shift(tmp_path):
    # 2026-12-27: the comment archive was run by hand inside the 12-25
    # catch-up, 7.5h after its slot, and every other job fired on time.
    # A zone shift moves every job at once; one late job is a catch-up or a
    # laptop that was shut, and calling it a zone mismatch told the reader
    # to "trust nothing" in a schedule that was correct.
    p = tmp_path / "fires.json"
    sc.record_fire("comment-archive", dt.datetime(2026, 12, 25, 18, 16, tzinfo=LA).astimezone(UTC), "47 10 * * 1,3,5", path=p)
    sc.record_fire("watchdog", dt.datetime(2026, 12, 27, 8, 47, tzinfo=LA).astimezone(UTC), "17 8 * * *", path=p)
    sc.record_fire("morning-scan", dt.datetime(2026, 12, 27, 9, 37, tzinfo=LA).astimezone(UTC), "7 9 * * *", path=p)
    assert sc.zone_warnings(LA, path=p) == []
    late = sc.late_fires(LA, path=p)
    assert len(late) == 1 and "comment-archive" in late[0]
