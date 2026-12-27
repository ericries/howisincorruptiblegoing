"""Which scheduled scan runs were missed, and are therefore owed work.

These crons only fire while the REPL is idle. A shut laptop skips a cycle with no
error anywhere; a long-running turn swallows any slot it overlaps. Both happened
in the week of 2026-10-20.

`scan-coverage.py` already asks "did source X produce an archive file on day Y".
That is the wrong question twice over:

  - It does not know each job's cadence, so every day looks like a day the job
    owed work. Reading its output on 2026-10-20 I reported the Monday-only
    Goodreads scan and the Mon/Wed/Fri comment archive as missed. It was a
    Tuesday; neither was due, and re-running them cost real Apify budget.
  - It is wired only into the watchdog at 8:17, which runs before the day's work
    and so can never see that day's failures.

This module asks instead: which scheduled fire times have passed without the job
running? That question can be answered by any turn — a cron, a session start, or
Eric asking — so catch-up stops depending on one particular cron still being
alive, which is the thing that keeps failing.

Everything here is pure computation over the cron expression and the watermark.
It makes no network calls and costs nothing to run.
"""

from __future__ import annotations

import datetime as _dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from scan_state import read_watermark  # noqa: E402

import json as _json
import os as _os
import zoneinfo as _zoneinfo
from pathlib import Path as _Path
UTC = _dt.timezone.utc

# The documented 15-minute jitter cap is not the real bound. Two probe jobs on
# 2026-10-20 fired 50 and 30 minutes past their match — and the second with an
# idle REPL, so the lateness is not merely a turn holding the scheduler up.
# Whatever the mechanism, a job can be well over half an hour late and still be
# coming.
#
# The asymmetry decides the number: calling a late job "missed" re-runs a scan
# that was about to happen anyway, which costs real money against a $29/month
# Apify budget. Waiting an extra half hour to notice a genuine miss costs nothing,
# because the catch-up runs the job either way. So err long.
DEFAULT_GRACE_MINUTES = 75

# A three-month outage should not queue ninety scans. One catch-up with a widened
# postedLimit (scan_state.choose_posted_limit) covers the whole gap, so there is
# nothing to gain from enumerating every slot — and a lot of budget to lose.
DEFAULT_MAX_REPORTED = 5

# Mirrors the deployed crons; keep in step with docs/CRONS.md. `sources` are
# the scan_state watermark keys the job writes; it ran if ANY of them did.
# Keying a job on one lane reported Friday's evening scan as missed on
# 2026-12-05 when it had deliberately skipped that one lane.
JOBS: dict[str, dict] = {
    "morning-scan":    {"cron": "7 9 * * *",
                        "sources": ["linkedin-keyword", "linkedin-keyword-bare", "twitter-keyword", "youtube"],
                        "label": "Morning content scan"},
    "evening-scan":    {"cron": "3 18 * * *",
                        "sources": ["linkedin-mentions", "twitter-mentions", "tiktok"],
                        "label": "Evening content scan"},
    "goodreads":       {"cron": "33 10 * * 1",    "source": "goodreads",
                        "label": "Goodreads review scan (Mondays)"},
    "comment-archive": {"cron": "47 10 * * 1,3,5", "source": "linkedin-comments",
                        "label": "LinkedIn comment archive (Mon/Wed/Fri)"},
    # Untracked until 2026-12-07: a closed laptop could skip the weekly audit
    # and nothing would say so. The audit writes `recall-alternate`, the one
    # lane no other job touches.
    "recall-audit":    {"cron": "17 11 * * 0",    "sources": ["recall-alternate"],
                        "label": "Weekly LinkedIn recall audit (Sundays)"},
}


# --- cron expression ----------------------------------------------------------------

def _parse(expr: str) -> tuple[int, int, set[int]]:
    """(minute, hour, weekdays) for the subset of cron these jobs use.

    Day-of-month and month are always "*" here; a job that needed them would be a
    new shape and should fail loudly rather than be silently mis-scheduled.
    """
    minute, hour, dom, month, dow = expr.split()
    if dom != "*" or month != "*":
        raise ValueError(f"unsupported cron (day-of-month/month must be *): {expr!r}")
    days = set(range(7)) if dow == "*" else {int(d) % 7 for d in dow.split(",")}
    return int(minute), int(hour), days


def _cron_weekday(d: _dt.date) -> int:
    """Cron numbers Sunday 0; Python numbers Monday 0."""
    return (d.weekday() + 1) % 7


def _slots(expr: str, start: _dt.datetime, end: _dt.datetime):
    """Every fire time of `expr` in (start, end], oldest first."""
    minute, hour, days = _parse(expr)
    day = start.date()
    while day <= end.date():
        if _cron_weekday(day) in days:
            t = _dt.datetime.combine(day, _dt.time(hour, minute), tzinfo=start.tzinfo)
            if start < t <= end:
                yield t
        day += _dt.timedelta(days=1)


def next_run_after(expr: str, when: _dt.datetime) -> _dt.datetime:
    """The first fire time strictly after `when`. Used to describe the schedule."""
    for t in _slots(expr, when, when + _dt.timedelta(days=8)):
        return t
    raise ValueError(f"no run within 8 days for {expr!r}")


# --- the question that matters ------------------------------------------------------

def missed_runs(expr: str, last_seen: _dt.datetime | None, now: _dt.datetime,
                *, grace_minutes: int = DEFAULT_GRACE_MINUTES,
                max_reported: int = DEFAULT_MAX_REPORTED) -> list[_dt.datetime]:
    """Fire times that have passed (plus grace) since `last_seen` without running.

    `last_seen` is when the job last actually completed, not when it was due — a
    job that fired at 09:39 for its 09:07 slot has covered that slot.

    Returns the most recent `max_reported` slots. A never-run job returns at most
    its latest due slot: there is no backlog to replay, only work to start.
    """
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    cutoff = now - _dt.timedelta(minutes=grace_minutes)

    if last_seen is None:
        start = now - _dt.timedelta(days=8)
        slots = [t for t in _slots(expr, start, cutoff)]
        return slots[-1:]

    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=UTC)
    if last_seen >= now:          # clock skew: nothing is owed
        return []

    # Step back to the slot `last_seen` was covering, so a late run still counts.
    minute, hour, _ = _parse(expr)
    slot_of_last = last_seen.replace(hour=hour, minute=minute, second=0, microsecond=0)
    anchor = slot_of_last if slot_of_last <= last_seen else last_seen

    slots = [t for t in _slots(expr, anchor, cutoff)]
    return slots[-max_reported:]


# --- applying it to the deployed jobs -----------------------------------------------

def _local_zone() -> _dt.tzinfo:
    """The machine's real, DST-aware zone — not today's fixed offset.

    `_dt.datetime.now().astimezone().tzinfo` is a fixed offset: whatever the
    offset happens to be at the moment it is called. Building a cron fire time
    for a date on the other side of a DST change with today's offset moves that
    slot by an hour, which on 2026-11-01 reported two jobs as having missed
    slots that never existed — the 18:03 evening scan as 19:03 and the 10:33
    Goodreads scan as 11:33. Acting on a false miss costs a re-run.

    A real zone resolves the offset for the wall time being constructed, so a
    slot keeps its stated local hour on both sides of the change.
    """
    name = _os.environ.get("TZ")
    if name:
        try:
            return _zoneinfo.ZoneInfo(name)
        except Exception:
            pass
    try:
        parts = _Path("/etc/localtime").resolve().parts
        if "zoneinfo" in parts:
            key = "/".join(parts[parts.index("zoneinfo") + 1:])
            return _zoneinfo.ZoneInfo(key)
    except Exception:
        pass
    # No zone database reachable. A fixed offset is wrong across a transition
    # but right the rest of the year, which beats refusing to report at all.
    return _dt.datetime.now().astimezone().tzinfo


def overdue(now: _dt.datetime | None = None, jobs: dict | None = None,
            tz: _dt.tzinfo | None = None) -> list[dict]:
    """Every job owing work, with the slots it missed. Empty list is the happy path.

    Cron expressions are in the machine's LOCAL time (that is what CronCreate
    schedules against) while watermarks are written in UTC, so both sides are
    converted to local before being compared. Skipping that conversion shifts
    every slot by the UTC offset — on the first live run it turned the 18:03
    evening scan into an 11:03 slot that looked missed at noon.
    """
    now = now or _dt.datetime.now(UTC)
    tz = tz or _local_zone()
    now = now.astimezone(tz)
    out = []
    for name, spec in (jobs or JOBS).items():
        last, wm, lane = None, None, None
        for src in spec.get("sources") or [spec["source"]]:
            mark = read_watermark(src)
            if not mark:
                continue
            try:
                t = _dt.datetime.fromisoformat(str(mark).replace("Z", "+00:00")).astimezone(tz)
            except ValueError:
                continue
            if last is None or t > last:
                last, wm, lane = t, mark, src
        slots = missed_runs(spec["cron"], last, now)
        if slots:
            out.append({"job": name, "label": spec["label"],
                        "source": lane or (spec.get("sources") or [spec.get("source")])[0],
                        "last_seen": wm, "missed": slots})
    return out


ROOT = Path(__file__).resolve().parent.parent
FIRES = ROOT / "data" / "cron-fires.json"

# A recurring cron fires late — up to ~15 minutes of jitter, and longer when a
# turn is running, since due jobs queue — but never early. A fire more than this
# far past its most recent slot is not lateness; it is a scheduler counting in
# another zone. On 2026-12-15 the Mac moved to UTC+10 while the session kept
# scheduling on Pacific time: the 8:17 watchdog fired at 02:47 local, and
# catch-up, building slots in the new zone, reported an evening scan missed nine
# hours before it was due. The same session hand-converted a one-shot into the
# new zone and would have fired it a day late.
MISMATCH_HOURS = 3


def zone_mismatch(expr: str, fired: _dt.datetime, tz: _dt.tzinfo) -> float | None:
    """Hours between a fire and its most recent slot in `tz`, if implausibly many."""
    local = fired.astimezone(tz)
    start = local - _dt.timedelta(days=8)
    slots = [t for t in _slots(expr, start, local + _dt.timedelta(minutes=2))]
    if not slots:
        return None
    hours = (local - slots[-1]).total_seconds() / 3600
    return round(hours, 1) if hours > MISMATCH_HOURS else None


def _fires_path(path: Path | None) -> Path:
    return Path(path or _os.environ.get("CRON_FIRES_PATH") or FIRES)


def record_fire(job: str, when: _dt.datetime, cron: str, path: Path | None = None) -> None:
    """Record a scheduled fire with its own expression — JOBS here holds only the
    scan jobs, and the watchdog is the one that fires every day."""
    p = _fires_path(path)
    data = _json.loads(p.read_text()) if p.exists() else {}
    data[job] = {"fired": when.astimezone(UTC).isoformat().replace("+00:00", "Z"), "cron": cron}
    p.write_text(_json.dumps(data, indent=2, sort_keys=True) + "\n")


def _mismatches(tz: _dt.tzinfo | None, path: Path | None) -> list[str]:
    p = _fires_path(path)
    if not p.exists():
        return []
    tz = tz or _local_zone()
    out = []
    for job, rec in sorted(_json.loads(p.read_text()).items()):
        fired = _dt.datetime.fromisoformat(rec["fired"].replace("Z", "+00:00"))
        h = zone_mismatch(rec["cron"], fired, tz)
        if h is not None:
            out.append(f"{job} last fired {fired.astimezone(tz):%a %d %H:%M} here, "
                       f"{h:g}h after its `{rec['cron']}` slot")
    return out


# A zone shift moves every job at once; a single late job is a catch-up run
# or a laptop that was shut. On 2026-12-27 one hand-run catch-up job printed
# ZONE MISMATCH over a schedule that was correct. Two jobs must agree.
ZONE_SHIFT_MIN_JOBS = 2


def zone_warnings(tz: _dt.tzinfo | None = None, path: Path | None = None) -> list[str]:
    out = _mismatches(tz, path)
    return out if len(out) >= ZONE_SHIFT_MIN_JOBS else []


def late_fires(tz: _dt.tzinfo | None = None, path: Path | None = None) -> list[str]:
    """A lone late fire: worth a line, not an accusation."""
    out = _mismatches(tz, path)
    return out if len(out) < ZONE_SHIFT_MIN_JOBS else []


RAW_DIR = ROOT / "data" / "archive" / "linkedin-raw"
COMMENT_ARCHIVE_DIR = ROOT / "data" / "archive" / "linkedin-comments"
COMMENT_SKIPS = ROOT / "data" / "comment-skips.json"


def _judged_ids(archive_dir: Path, skips_path: Path) -> set[str]:
    """Every post/comment id this repo has a recorded judgment for.

    A keep lands in the dated archive; a skip lands in data/comment-skips.json.
    Both are judgments, and an all-skip cycle is a completed cycle.
    """
    import json as _json

    ids: set[str] = set()
    for path in sorted(archive_dir.glob("*.json")) if archive_dir.is_dir() else []:
        try:
            rows = _json.loads(path.read_text())
        except (ValueError, OSError):
            continue
        ids.update(str(r.get("identifier", "")).split(":")[-1]
                   for r in rows if isinstance(r, dict))
    if skips_path.is_file():
        try:
            for r in _json.loads(skips_path.read_text()):
                if isinstance(r, dict):
                    ids.add(str(r.get("identifier", "")).split(":")[-1])
        except (ValueError, OSError):
            pass
    ids.discard("")
    return ids


def unjudged_pulls(raw_dir: Path = RAW_DIR,
                   archive_dir: Path = COMMENT_ARCHIVE_DIR,
                   skips_path: Path = COMMENT_SKIPS) -> list[dict]:
    """Keyword datasets already on disk whose posts nobody ever judged.

    The morning scan pulls the keyword feed every day and asks one question of
    it — does anything here belong on the timeline. The superlative archive asks
    a different one, and is fed by the comment-archive cron, which runs three
    days a week off its own (capped, paid) pull. On the other four days the
    morning scan's dataset sits on disk, free, already paid for, and reaches
    the archive only if someone thinks to feed it in.

    On 2026-11-03 nobody did, and Kathleen Egan calling Incorruptible "my
    favorite current bedside book" went unarchived until Eric asked where the
    small quotes were. Feeding it costs nothing and needs no network; the only
    thing missing was anything that noticed. This is that.
    """
    import json as _json
    import re as _re

    if not raw_dir.is_dir():
        return []
    judged = _judged_ids(archive_dir, skips_path)
    out: list[dict] = []
    for path in sorted(raw_dir.glob("*-keyword*.json")):
        date = path.name[:10]
        if not _re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
            continue
        try:
            rows = _json.loads(path.read_text())
        except (ValueError, OSError):
            continue
        items = rows if isinstance(rows, list) else rows.get("items", [])
        ids = {str(r.get("id") or "") for r in items if isinstance(r, dict)}
        ids.discard("")
        if ids and not (ids & judged):
            out.append({"date": date, "file": path.name, "posts": len(ids)})
    return out


def _unjudged_section() -> None:
    stale = unjudged_pulls()
    if not stale:
        print("\nSuperlative archive: every keyword pull judged.")
        return
    print(f"\nSuperlative archive: {len(stale)} keyword pull(s) never judged.")
    for s in stale:
        print(f"  {s['date']}  {s['posts']} posts  {s['file']}")
    print("  python3 scripts/archive-social-comments.py "
          "data/archive/linkedin-raw/<file> --scan-source=linkedin-keyword")


def _feed_coverage() -> None:
    """Report truncated pulls alongside missed runs.

    These are different failures and only one of them was ever checked. A job
    can fire on time, write its watermark, and still never see a day of posts
    because `callOptions.maxItems` truncated the interleaved post/comment stream
    before it reached back to the previous pull. That happened on 2026-10-24 and
    again on 2026-10-27; both times this module said "nothing overdue" and was
    right. Session start is the one moment that reliably happens, so the second
    question gets asked here rather than in a prompt asking me to remember it.
    """
    import feed_coverage

    lines, problems = feed_coverage.report()
    print(f"\nFeed coverage: {problems} problem(s)." if problems
          else "\nFeed coverage: clean.")
    for line in lines:
        print(line)


def _main() -> int:
    # Local-aware, because the cron expressions are local. Passing a UTC `now`
    # here built the slots in UTC and then shifted them again on display, which
    # printed the 9:07 morning scan as "next Wed 02:07".
    now = _dt.datetime.now(_local_zone())
    warn = zone_warnings()
    if warn:
        print("ZONE MISMATCH — the scheduler is not counting in this machine's zone,")
        print("so every slot below is in the wrong zone. Convert by hand; trust nothing here.")
        for w in warn:
            print(f"  {w}")
        print()
    for w in late_fires():
        print(f"Late fire (one job only, so not a zone shift): {w}")
    rows = overdue(now)
    if not rows:
        print("Catch-up: nothing overdue.")
        for name, spec in JOBS.items():
            nxt = next_run_after(spec["cron"], now)
            print(f"  {name:16s} next {nxt:%a %H:%M}")
        _feed_coverage()
        _unjudged_section()
        return 0
    print(f"Catch-up: {len(rows)} job(s) owe work.")
    for r in rows:
        when = ", ".join(t.astimezone().strftime("%a %d %H:%M") for t in r["missed"])
        print(f"  {r['job']:16s} last ran {r['last_seen'] or 'never'}")
        print(f"  {'':16s} missed: {when}")
    print("\nRun each with a derived postedLimit (scan_state.choose_posted_limit)")
    print("and dedup client-side against data/archive/.")
    _feed_coverage()
    _unjudged_section()
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
