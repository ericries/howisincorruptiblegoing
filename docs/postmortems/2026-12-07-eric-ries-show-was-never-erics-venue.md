# The Eric Ries Show was never Eric's venue

**Date:** 2026-12-07
**Found by:** me on 2026-12-03, while declining to put the Oxide episode on the
rail by hand. I flagged it as open on 12-04 and 12-05, and fixed it when Eric
asked for all open issues to be fixed and root-caused.

## What happened

The What's New rail excludes Eric amplifying himself, encoded as
`isSelfAmplification`: the quoted speaker is Eric AND the venue is his.
Three entries from Eric's own show passed it and sat in the rail's candidate
list:

- `2026-04-17-eric-ries-show-investment-case`, with blockquote_source *"Eric
  Ries on The Eric Ries Show (YouTube)"*. That is Eric on his own show, the
  exact case the rule exists for.
- `2026-11-20-thoughtbot-purpose-trust-chad-pytel` and
  `2026-12-03-oxide-everyone-the-same-base-salary`, both quoting the show's own
  episode description or announcement.

None was ever featured, because the sidebar job excluded them by hand each
night. That is the only reason the failure stayed invisible.

## Five whys

**1. Why did they pass?** `isEricVenue` recognised linkedin.com/in/eries, x.com/ericries,
tiktok.com/@ericriesactual and two websites. The show lives on YouTube and podcast hosts,
where a watch URL looks the same for every channel.

**2. Why was the show missing?** The venue list was built from URLs, and the show
cannot be identified from a URL. A rule that can only see URLs cannot represent a
venue that is not visible in one.

**3. Why was the speaker check also wrong?** It tested
`startsWith('Eric Ries')`. The show's own descriptions are attributed to "The
Eric Ries Show", which the show writes, but which does not start with his name.

**4. Why was it not caught?** The rule was carried in memory and in the sidebar
prompt ("Eric-on-Eric's-channel is excluded"), and applied by hand every night.
A rule a person applies correctly hides the code's failure to apply it. The test
file covered his social handles and never a show.

**5. Why does the system allow that?** Same as the other two postmortems today:
a judgment carried in prose while the code that claims to enforce it does
something narrower. The rule was right; nobody checked that the code covered
its whole scope.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instances | The three show entries are now excluded by the filter itself, and they no longer appear among `sidebar-state` candidates. The INVARIANT check still passes. | fix | shipped |
| 2 — a venue not visible in a URL | The venue is Eric's when the URL is his, **or** the source line names The Eric Ries Show. | make impossible | shipped |
| 3 — the speaker check | "The Eric Ries Show" counts as Eric as a speaker, since its descriptions are his show's own words. | fix | shipped |
| 4 — the prose rule hid the gap | Five vitest cases: Eric on the show (excluded), the show's own description (excluded), a guest on the show (eligible), a third party mentioning the show (eligible), and Eric quoted in someone else's YouTube video (eligible). The last three pin what the fix must not touch. | fail loudly | shipped |
| 5 — rules in prose, narrower in code | The editorial question this exposed is put to Eric, not decided in code: should **guests** on his show (Reid Hoffman) be excluded too? Today they are eligible, as the rule has always said. | visible | open |

## Open items

- **Guests on The Eric Ries Show:** eligible or excluded? One entry is affected
  today (`2026-02-18-reid-hoffman-business-philosophy`). Asked 2026-12-07.
