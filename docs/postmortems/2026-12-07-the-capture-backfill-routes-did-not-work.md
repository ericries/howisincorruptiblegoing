# The capture backfill routes did not work

**Date:** 2026-12-07
**Found by:** Eric asked for every open issue to be fixed, and one was "340
entries have no capture, so nothing can check them". Running the documented
recovery routes found that most of them returned nothing.

## What happened

`backfill_source_text.py --plan` listed 329 entries needing a capture, by route:
162 LinkedIn and 25 X through Apify, 43 YouTube transcripts, 22 plain fetches,
12 TikTok, and 59 genuinely unrecoverable (mostly endorsement blurbs that
incorruptible.co does not publish). Every route except TikTok had a defect:

| route | what happened | cause |
|---|---|---|
| plain fetch (22) | saved 0 | every page was a JS shell or unreachable; correctly refused |
| YouTube (43) | 0 | library not installed anywhere; then YouTube blocking this IP (separate postmortem) |
| LinkedIn (162) | **1 of 159** | supreme_coder/linkedin-post resolves `/feed/update/urn:li:activity:<id>/` and not `/posts/<slug>`; and concurrent runs exhaust its account pool |
| X (25) | **0**, three ways | apidojo/tweet-scraper returns nothing for a single tweet: by URL, by conversationIds (replies only, never the root), or by since_id/max_id search |
| TikTok (12) | 12 | worked |

Two more defects surfaced along the way:

- `_url_key`, the URL identity used by both capture writers and the quote
  gate, kept query strings and knew nothing of activity IDs. So the same post as
  `/posts/<slug>`, as `/feed/update/…` and with `?utm_source=` were three
  different keys.
- Captures written by the backfill dropped the author's headline, and this
  actor names that field `author.occupation`, which neither writer read.

## Five whys

**1. Why were 340 entries uncaptured?** Captures were made mandatory for new
entries only on 2026-10-28, and everything shipped before that was never captured.

**2. Why did recovery not happen in the six weeks since?** The routes had been
written but never run end to end at scale. The plan reported routes, not
yields, so "162 via apify:linkedin" read as recoverable when the route
returned under 1%.

**3. Why did the routes fail?** Each assumed an input form or actor behaviour
without a probe: post URLs in the shape stored in entries, a tweet scraper that
takes tweet URLs, and runs that can be parallelised.

**4. Why was it invisible?** A route that returns zero items, or one item from
159, still reports "SUCCEEDED". Nothing compared the items returned with the
items requested.

**5. Why does the system allow that?** The same class again: a step that
reports its own success rather than its coverage. The fix in each case below was
a probe first, then a mechanism that prints requested-against-returned.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | 59 captures recovered today: TikTok 12, X 23, LinkedIn 24. Coverage went from 522 to 580 of 985 (53.0% to 58.9%). Twelve recovered entries now fail the quote gate, so the captures did their job, and those twelve are listed in the item-9 work. | fix | shipped |
| 2 — the plan reported routes, not yields | The watchdog now runs one LinkedIn batch every morning until `apify:linkedin` reads 0, and its prompt states today's count (126). | mechanism | shipped |
| 3 — inputs assumed, not probed | `linkedin_feed_url()` emits the form that resolves, and `--linkedin-batch N` prints it; tested. `--x` uses api.fxtwitter.com, free, recovering 23 of 25, with tests for the URL mapping and parsing. The protocol says to run batches one at a time and that "no available accounts found" means stop. | make impossible | shipped |
| 3b — one post, three URL keys | `_url_key` maps a LinkedIn post to its activity ID and an X post to its status ID, and drops tracking queries on those hosts only (a YouTube URL *is* its `?v=`). Shared by both writers and the quote gate. Tested; quote-gate verdicts were byte-identical before and after. | make impossible | shipped |
| 3c — headlines dropped again | `index_dataset()` returns the headline, `build_record()` stores it, and both writers read `author.occupation`. Tested. | fix | shipped |
| 4 — SUCCEEDED with nothing | Every route prints `saved / rejected / not found`. | visible | shipped |
| 5 — success reported without coverage | Same class as the three postmortems written today. Named here; no new mechanism beyond the per-route counts. | visible | shipped |

## Open items

- **126 LinkedIn posts** await the daily batch, and roughly 40% of each batch
  resolves. Some never will: deleted posts, or posts not visible to anonymous
  readers.
- **43 YouTube transcripts** wait for the IP block to lift.
- **59 unrecoverable** have no public source. They stay unchecked, and the gate
  says so.
