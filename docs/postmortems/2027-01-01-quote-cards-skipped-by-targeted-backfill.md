# 55 entries shipped without quote cards, and I first called the fix a mistake

**Date:** 2027-01-01
**Found by:** a bare run of `backfill-quote-cards.py` during Eric's request to add Sri Shivananda, which unexpectedly generated 54 cards. I then misread the surprise.

## What happened

- The Shivananda ship ran `python3 scripts/backfill-quote-cards.py` with no arguments, which is how SCAN-PROTOCOL.md says to run it. It generated 54 cards for entries dated 2026-11-02 to 2026-12-31. Every one already had a face (`attribution_image`) and `image: null`.
- I assumed those entries had been left uncarded on purpose. I reverted the cards and told Eric that either a choice had been made or the step had drifted. I did not check the corpus first.
- The corpus answers it: 330 eligible entries with a face already carry a card, and 61 did not. Face plus card is the normal state.
- The session transcript shows where the gap came from. Recent backfill runs reported `skipped 0`, `skipped 1` or `skipped 2`. A bare run skips about 1,045 entries, so those runs were given hand-picked entry ids. The ids picked were entries with no face, such as Anne Witherspoon's. Entries with a face were never passed, so they never got a card.
- In the evening scan the same bare run generated 55 cards, the 54 plus Shivananda's. I looked at a sample (Shivananda, José Monteiro) and kept them.

## Five whys

**1. Why did 55 entries ship without cards?** The backfill was run with chosen ids instead of bare, and the ids chosen were entries that had no face.

**2. Why was that possible?** The script accepts ids for targeted runs, and nothing compares what the run covered with what it should have covered. A targeted run that leaves eligible entries behind exits 0, the same as a complete run.

**3. Why did the process drift from bare to targeted?** I had decided that a face made a card unnecessary. That rule appears nowhere in the repo: `is_eligible()` ignores `attribution_image`, and 330 entries contradict it. A judgment I carried in my head quietly overrode the written step.

**4. Why was it not caught?** No gate checks for a missing card. Lint checks that image paths exist, not that an eligible entry has an image. The backfill prints a count, but a run of `Generated 1 card(s); skipped 0` looks healthy. And when the bare run finally surfaced the gap, I explained it away instead of counting the corpus (memory/feedback_a_count_is_not_a_finding.md).

**5. Why does the system allow this class of thing?** Steps that fill in data at ship time (cards, source texts, images) are written as commands to run, not as states to check. When the command is run differently, the missing data goes unnoticed. The source-text step has the same shape, and `quote_integrity.py` closed it only by reporting coverage.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | Bare backfill run in the evening scan of 2027-01-01. 55 cards generated, a sample inspected, committed. | fix | shipped |
| 2 — the local condition | `backfill-quote-cards.py --check <files>` exits 1 for any given entry that is still eligible for a card. Three tests in `scripts/test_backfill_quote_cards.py`. | check or test | shipped |
| 3 — the process | The pre-commit hook runs `--check` on every staged entry, so an uncarded entry can't be committed, however the backfill was run. | mechanism | shipped |
| 4 — why it wasn't caught | The same hook line makes the gap fail at ship time instead of surfacing months later in a bare run. | mechanism | shipped |
| 5 — the system | Audit the other ship-time fill steps (`backfill-source-texts.py`, `find_ondisk_images.py`) for the same gap and give each a state check. | structural change | open |

## Open items

- Level 5: `backfill-source-texts.py` has no `--check` equivalent in the hook. `quote_integrity.py` reports coverage, which partly covers it.
