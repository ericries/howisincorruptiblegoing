# A list placement no search could see

**Date:** 2026-12-08
**Found by:** Eric, who saw it on LinkedIn and asked whether a Canadian
columnist had named the book. Every scan had missed it.

## What happened

On 2026-12-07 Harvey Schachter's year-end column in The Globe and Mail put
Incorruptible tenth in his top 10 business books of 2026. The headline names
only Jim Collins. Shipped as `2026-12-07-globe-and-mail-schachter-top-10-of-2026`.

Nothing in the pipeline saw it, and nothing was broken. `scan_catchup` read
"nothing overdue" and feed coverage read clean for both LinkedIn lanes,
2026-11-30 to 2026-12-07. No post in any pull on any platform mentions the
column. A LinkedIn search for "Schachter" found the posts about the list:
Dan Pontefract ("Thrilled to be alongside my pals Henry Mintzberg, Liane
Davey, Caroline Webb, Joe O'Connor & Jared Lindzon") and Jared Lindzon's
reshare, which thanks Schachter for including *Do More in Four*. Neither names
Incorruptible.

The first run of the new watcher found a second miss within minutes: Tatler
Asia's "6 essential 2026 books on power and leadership" (Cat Wang, 11-30),
which no search had surfaced. Shipped as
`2026-11-30-tatler-asia-essential-books-power-leadership`.

## Five whys

**1. Why was it missed?** Every lane searches for the book's name, and no post
about this list contained it.

**2. Why did no post contain it?** A list is announced by the people on it, and
each names their own book. The headline names the top pick. A book ranked
tenth is in the article body only.

**3. Why did a news search not catch it?** One was tried after the fact:
Google News does not return the column for "Eric Ries" Incorruptible, because
it indexes headlines, not a list's tenth entry. The morning WebSearch step has
the same blind spot.

**4. Why was there no lane for this?** Every lane is keyed on mentions of the
book: by name, by author, by tag. A placement in someone else's list is
recognition the book receives without being mentioned anywhere a search
looks. Until year-end lists started there was little of it, and the earlier
lists that were shipped (FT, Barnes & Noble, Aspen) were found because the
book's publisher, or someone on the list, named it.

**5. Why does the system allow that class?** Discovery assumes that news about
the book contains the book's name. For recognition granted *by* others, the
place to look is the curator's page, not the conversation about it.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | The Globe column shipped, with its source text captured. It took the rail slot of the oldest pin (Masters of Scale, 11-11). | fix | shipped |
| 2 — lists are announced by others | `scripts/list_watch.py` reads list indexes directly (Schachter's author page, Porchlight lists and awards, Goodreads Choice nonfiction). It follows new list links and checks each page for "Incorruptible" with "Ries". It reports a HIT until an entry cites the page. Eleven tests, including the Globe column as a fixture. | make impossible | shipped |
| 3 — news search reads headlines | The watcher's second lane takes Google News headlines for year-end list queries, keeps those that could carry a business book (a test pins the filter against the 78-headline first run), and shows each once for a hand check. Its links cannot be followed without a browser, so this lane stays a prompt rather than a check. | make visible | shipped |
| 4 — no lane for recognition | Wired into the morning scan as source 6 in `docs/CRONS.md`. Its own season window (Nov to Jan) is in data, not in the prompt. Its first run found Tatler Asia, a second miss. | mechanism | shipped |
| 5 — discovery assumed a mention | Every run prints NOT WATCHED: FT, Inc., Fast Company, Bloomberg, Washington Post, Forbes, Thinkers50, Next Big Idea Club, strategy+business, Amazon and B&N editors. These are the curators plain HTTP cannot read, so each blind spot is stated, not assumed covered. Reaching them needs the Apify fetcher, which scripts cannot call without a token. | make visible | shipped |

## Open items

- Eric approved the Apify route the same day. Fast Company and Thinkers50 are
  now read through apify/web-fetch with a per-run budget (`2b62fb8`). They
  report NEEDS APIFY_TOKEN until the token is in the repo's gitignored
  `.env`, which Eric adds himself so it never passes through a session.
