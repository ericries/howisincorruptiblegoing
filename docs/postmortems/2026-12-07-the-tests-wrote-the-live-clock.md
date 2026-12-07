# The tests wrote the live clock

**Date:** 2026-12-07
**Found by:** me, starting the Monday comment-archive job. Its window derived to
"24h" because the `linkedin-comments` watermark read 19:22:03Z, the minute I
had printed the cron prompts. The job had not run since Friday.

## What happened

Five tests in `test_archive_social_comments.py` call `_apply_verdicts_mode`,
which writes the `linkedin-comments` watermark through `scan_state`. They
patched the archive directory and the LLM queue, but not the state file, so
**every test run marked the LinkedIn comment archive as having just run**.
Proven by setting the watermark to a known value and running each test alone:
five changed it.

The same tests wrote the committed `data/comment-skips.json`. **40 fixture
records** (`comment:deep-<hex>`, `comment:shallow-<hex>`) were in it, 30 of
them already committed on 2026-12-02 and 2026-12-07. They came from a test I
wrote on 12-02, which used random IDs precisely *because* it knew it was
writing the real file.

## Five whys

**1. Why did the watermark move?** A test called the real writer.

**2. Why did patching not stop it?** The tests did not patch it, and could
not easily have done so: every `scan_state` function bound its path as a
**default argument**, `path: Path = STATE_PATH`, fixed when the module loaded.
Patching the module constant afterwards changes nothing.

**3. Why was writing live state from a test possible at all?** Nothing
separated the two. Tests ran against the repository's real `data/` directory
by default, and each test was trusted to opt out of the files it touched.

**4. Why was it not caught?** A wrong watermark only shows when a job is
judged late or a window comes out too small. Today a job fired straight after
a test run and derived "24h" for a five-day gap. That window would have left
a hole the next run could not see, because the clock said it had been covered.
The fixture records were caught by nothing at all: my 12-02 test avoided
*colliding* with them using random IDs, and so treated the pollution as a
fact to work around rather than a bug.

**5. Why does the system allow that?** Same as every finding today: no
check looked at the surface that breaks. The suite verified behaviour and
never verified that it **left the world as it found it**.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | The watermark is restored to Friday's real run (2026-12-04T16:52Z), so today's job derives the right window. The 40 fixture records are removed from `comment-skips.json` by their exact generated pattern. | fix | shipped |
| 2 — paths bound at import | All eight `scan_state` functions take an optional `path` (default None) and resolve it at call time, so redirecting the module constant works everywhere. | make impossible | shipped |
| 3 — tests touched real files by default | `scripts/conftest.py` gives every test a temporary `scan_state` directory, and the comment-archive tests get a temporary `comment-skips.json`. | make impossible | shipped |
| 4 — nothing noticed | A session-scoped guard in `conftest.py` fingerprints six live state files before the suite and **fails the run** if any changed. It went red on the first try, catching both files, before the isolation was fixed. | fail loudly | shipped |
| 5 — the suite never checked the world it left | The guard is that check, for every test in every module, including tests not yet written. | fail loudly | shipped |

## Open items

None.
