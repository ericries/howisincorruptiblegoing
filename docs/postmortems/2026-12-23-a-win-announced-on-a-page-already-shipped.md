# A Most Important Book of the Year win, announced on a page already shipped, went unseen for six days

**Date:** 2026-12-23
**Found by:** the morning scan, through Simon Rogers (a fellow longlisted author) congratulating "the five 2026 winners" on LinkedIn. Nothing designed to find it did.

## What happened

On 2026-12-17 the Non-Obvious Book Awards named their five 2026 winners, and
Incorruptible won Most Important Book of the Year. The win was published on
https://www.nonobvious.com/awards/2026, the same page the 2026-12-03 longlist
entry already cited. No scan saw it until 2026-12-23. The entry shipped that
morning, six days late.

## Five whys

**1. Why did it happen?** No lane read the winners. The keyword searches find posts
that say "Incorruptible", and the announcement came from Non-Obvious's own channels
and a YouTube show. The first LinkedIn post that named the book with the result came
six days later, from another author.

**2. Why was that possible?** The list watcher had no Non-Obvious index. And even
with one, it only follows links it has not seen. The winners went onto a URL that was
already seen and already shipped, so the watcher would have passed over it as done.

**3. Why did that condition exist?** The watcher was built for one shape, a new list
on a new page (the Globe and Mail column, 2026-12-07). It had no notion of a staged
award, where the same page gets a longlist, then a shortlist, then winners. The
longlist entry itself said the shortlist and winners were coming, and nothing
carried that date forward.

**4. Why was it not already prevented?** A longlist entry is recorded as finished
when it ships. Nothing in the pipeline marks it as one step of a process with a
result still to come. The same gap was live for the Porchlight longlist (2026-12-10),
whose shortlist comes in January.

**5. Why does the system allow that class of thing?** The pipeline discovers
change by finding new URLs. A page that changes underneath an existing URL is
invisible to every lane by construction.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | the win shipped as 2026-12-17-non-obvious-most-important-book-of-the-year; the shared URL added to SHARED_CANONICAL_URLS | fix | shipped |
| 2 — the local condition | list_watch.py gains a `results` lane: pages already shipped from are re-read and a fingerprint of the text around the book is compared. RESULT CHANGED prints when it moves; tests cover baseline, no change, far change, and the 12-17 win | failing test | shipped |
| 3 — the process | the Porchlight 2026 longlist page has a result watch, baselined 2026-12-23 | mechanism | shipped |
| 4 — why it wasn't caught | tests/award-results-watched.test.ts fails any longlist, shortlist or finalist milestone without a result watch, until a later entry cites the same page. It runs in the pre-commit hook, and on first run it named the live Porchlight case | failing test | shipped |
| 5 — the system | change-under-a-URL is now a lane rather than a blind spot, but only for award pages. A general "re-read what we cited" pass for other staged sources (preorder pages, award shortlists cited only by LinkedIn) is declined for now: the cost is a fetch per cited URL per run, and award pages are the only shape that has cost anything | structural change | declined |

## Open items

None open. Level 5 is declined with the reason above.
