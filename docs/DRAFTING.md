# Drafting: how to write for this site without sounding like a machine

Eric, 2026-11-01, on an entry summary: *"careful about AI-ese, this reads like
LLM speak."* He was right, and the sentence he quoted is the worked example
below.

This page is the standing guidance. `scripts/summary_tics.py` enforces the part
a machine can be sure about and runs in the pre-commit hook on changed entries.

## The measurement that prompted it

CLAUDE.md has said summaries are *"concise, 1-2 sentences"* since the site was
built. Median summary length, by month:

| 2026-01 | 2026-04 | 2026-05 | 2026-08 | 2026-10 | 2026-11 |
|---|---|---|---|---|---|
| 20 words | 26 | 38 | 57 | 65 | **102** |

A five-fold drift nobody chose. No summary was unreasonable beside the one
before it, which is the whole mechanism: a rule written in prose gives you
nothing to measure against, so the baseline becomes *yesterday's output*.
`summary_tics.py --trend` reprints that table on demand.

## The worked example

The flagged summary, at 127 words:

> Balayan heads Maure Inmobiliaria, analyses the Buenos Aires property market
> and has a standing books slot on Neura, where she recommended Incorruptible
> last Thursday. Her written summary is unusually faithful for a second-hand
> account: financial gravity as a silent force that grows with investors and
> short-term return pressure, the diagnosis located in governance and legal
> structure rather than in human greed, and Costco and Patagonia as the
> structural answers. **Her own verdict is that trust is the most underrated
> asset in business.** The line she opens on — that doing the right thing
> carries tangible costs and intangible benefits, so ROI logic pushes the other
> way — **is Eric's own argument rendered in Spanish, not her coinage**; he puts
> it almost identically on the Yaniv Bernstein podcast.

Four faults, in order of how much they cost:

1. **Sentence 3 restates the blockquote**, which is printed two inches below it.
   The summary introduces the quote; it never previews it.
2. **Sentence 4 narrates my own research.** Checking that she had not coined
   Eric's argument was the right thing to do — that is
   `feedback_third_party_concept_attribution` working. Publishing the check is
   not. Verification belongs in my head and in `source_urls`, never in prose.
3. **"is Eric's own argument … not her coinage"** — the corrective antithesis,
   the most recognisable LLM tell there is.
4. **"unusually faithful for a second-hand account"** — editorialising a grade
   onto someone's work. State what she wrote; the reader grades it.

At 53 words:

> Balayan runs Maure Inmobiliaria in Buenos Aires and has a standing books slot
> on Neura, where she recommended Incorruptible on air last Thursday. Her
> written summary tracks the book closely: financial gravity growing with
> investors and short-term return pressure, governance and legal structure as
> what fixes it, Costco and Patagonia as the examples.

Nothing factual was lost. The Yaniv Bernstein check still happened.

## Tense: an entry is a dated record sitting next to its own date

Eric, 2026-11-01, on a draft that ran "Eric **spoke** at the Long Now
Foundation… The subject **is** how to build accountability": *"spoke (past
tense) is (present tense). please rethink this."*

One slip, but it pointed at a class. Six entries still say "upcoming" about
events that happened months ago, and the fix for the Long Now sentence went
into a draft that itself said "last Thursday".

1. **What someone did → past tense.** It happened on the date printed beside
   it, and it stays happened. *"Courtois queued at the summit, then wrote up
   what he had seen."*
2. **Who someone is → present tense.** Roles and standing facts don't expire.
   *"Barros writes Entre Futuros."* *"Courtois chairs SKEMA Business School."*
3. **Keep one frame per sentence**, and don't drift between sentences. The
   failure Eric caught is an action sentence in the past followed by a
   description of the same event in the present. If the second sentence is
   about the event, it stays past: *"He argued that accountability has to be
   built into the structure."*
4. **A scheduled event takes present tense with an absolute date**, which reads
   correctly before and after it happens: *"The summit takes place in Amsterdam
   on 19 November."* Never *"Eric will speak next week."*
5. **No relative time words. Ever.** upcoming, tomorrow, yesterday, next week,
   last Thursday, recently, currently, this month. They were true for one day.
   Use the absolute date — and if the source only gives you a relative one you
   cannot resolve, **cut it**: the entry's date already carries the when.
   Balayan's source says *"el jueves pasado"*, which is either the Thursday
   just gone or the one before, so the summary says neither.
6. **Reporting a claim about the future is not a relative time word.** *"He
   says the book will change how founders think"* is his claim, in past-tense
   reporting, and is fine.

`summary_tics.py` fails on rule 5. Rules 1–3 are read, not regexed — a tense
checker that is wrong 10% of the time is worse than none.

## Rules

### Hard — `summary_tics.py` fails the commit

- **2 sentences, 60 words.** CLAUDE.md's rule, with numbers attached so it can
  be checked. If it will not fit, you are summarising the source instead of
  introducing it.
- **No corrective antithesis** — *"not X, but Y"*, *"isn't X — it's Y"*,
  *"…, not her coinage."* Say the half you mean and delete the other.
  [Colin Gorrie][gorrie] names this, parallelism and the tricolon as the three
  devices LLMs reach for: *"what the LLM lacks is not technical ability, but
  taste"* — they are good devices, applied without discrimination.
- **No summary that quotes the blockquote back.** Six shared words trips it.
- **No blacklist words**: delve, leverage, tapestry, testament, realm, beacon,
  robust, pivotal, seamless, multifaceted, underscore, cutting-edge,
  game-changer, transformative, unlock, unleash, myriad, plethora, showcase,
  "landscape of". Words inside quotation marks are exempt — someone else may
  well have said "testament", and reporting it is not writing it.

### Titles — `summary_tics.py`, same split

Measured across the whole corpus on 2026-11-16. The median title ran 32–42
characters from December to March and **141 in September**; the em dash went
from 0% of titles to **87%**, a parenthetical from 0% to **82%**. Summaries had
a prose rule and drifted five-fold. Titles had no rule at all and drifted the
same way, unnoticed until the book-tour cards — which clamp to two lines — began
cutting the tail off mid-clause and Eric said they looked "ugly with the
extraneous text and emdashes".

- **130 characters, hard.** Over that fails. Over 95 warns. The number matters
  more than its exact value: a rule with no number has nothing to drift from,
  which is the entire lesson of the summary measurement above. The cap applies
  to a title you wrote or changed — 244 of ~960 were already over it, and a
  rule that taxes unrelated edits gets bypassed rather than followed.
- **An em dash must be followed by a quote, not an explanation.** The shape to
  keep is Eric's own: `Name — "their words"`. The shape that drifted in is
  `Thing (Place, Date) — a clause telling the reader what the entry is about`.
  The quote earns the dash. The explanation is the summary's job, and the
  card never shows it.
- **No parenthetical repeating a field.** `(Tokyo)` beside `city: Tokyo`,
  `(New Haven, 2 December)` beside a city and a date. The card renders those
  from its own fields, so the parenthetical is duplicated on screen and wasted
  in the clamp.

Three worked examples, all shortened on the day the rule was written:

| was | now |
|---|---|
| ZEBRAHOOD 2026 (Tokyo) — Eric joins the Zebras and Company gathering on whether a company can hold its mission as it grows *(122)* | ZEBRAHOOD 2026: Eric takes the keynote *(38)* |
| Yale SOM 50 (New Haven, 2 December) — a 50th-anniversary session on what pushes companies "away from their original purpose" *(124)* | Yale SOM 50: how to build and sustain a mission-driven company *(62)* |
| Corporate Rebels Summit, Amsterdam — Eric joins Ricardo Semler and Bill Anderson on a lineup… *(127)* | Corporate Rebels Summit: Eric and Ricardo Semler *(48)* |

Note what the short versions do: they name the thing and stop. Every one of the
long versions was trying to be the summary as well as the title, and the summary
is directly underneath on the entry page.

### Soft — reported, your judgement

- **More than one em dash.** One sharp aside is good writing; a second usually
  means a sentence wants splitting. The tell is density, not presence.
- **Tricolons.** Fine once. A tell when every summary has one — 27% of this
  site's do.
- **Narrated candor**: *"the honest answer"*, *"worth saying plainly"*,
  *"I would rather flag this than…"*. Moral framing of my own process. State
  the fact and let the reader decide whether it was honest. (This one is mine
  rather than the literature's; [Bronsdon][bronsdon] files it under misapplied
  moral adjectives.)

### Not mechanised — read for these

- **The grade.** "unusually faithful", "remarkably specific", "precisely the
  argument". Report what someone said, not how well they said it.
- **Significance inflation.** A 16-reaction post is a 16-reaction post.
- **Setup/reversal as a substitute for a claim.** *"That floor exists because I
  trimmed the row three times. It does not bind Eric."* Two beats where one
  sentence of fact would do. I do this constantly in reports; it reads as
  cadence standing in for content.
- **Uniform rhythm.** Three sentences of the same length in a row is the
  [rhythm tell][oliviacal]. Vary deliberately.

## Blockquote length: long enough to carry the tone

Eric, 2026-12-02: prefer the longer quote when that is what it takes to get
the endorser's warmth across.

The pull toward a short quote is real and usually wrong. A sharp fragment
looks better on a card, so the span gets trimmed to its most quotable
sentence — and the sentence that actually says the person liked the book
gets left behind. Three entries were repaired the day this was written, and
in all three the praise was in the part that had been cut:

- Donna Weber ran 59 characters on "Good intentions fade under pressure,
  but good design holds." Two sentences earlier she had written
  "Incorruptible is required reading" and called the guidance simple enough
  to act on this quarter. 59 -> 296.
- Michael Hartmann ran 33 characters on "Build for handover. Not for exit."
  — his own slogan, with nothing about the book in it at all. The warmth was
  "It is refreshing to discover how much his thinking resonates with the
  principles that have shaped my own work... over the past two decades."
  33 -> 239.
- Stephen Johnston ran 71 characters on the rules-versus-rulers line and
  dropped "a surprisingly readable exploration of corporate governance
  issues". 71 -> 218.

So: find the sentence where the person says what they thought of the book,
and keep the span that contains it, even when a tighter line sits nearby.
The title can carry the sharp fragment — that is what a title is for — while
the blockquote carries the judgement. Weber and Hartmann both keep their
best line in the title and their regard in the quote.

Length is not the goal; tone is. A short quote that already carries the
regard stays short — Adam Hansen's "This is the best general business book I
have read in many years" needs nothing added. Do not pad a span to reach a
number, and do not join two spans that are not contiguous without marking
the cut with ` … `.

SLICE, NEVER RETYPE. A longer span is a longer chance to introduce a
character the source does not have. Take it out of the capture by index.
112 entries in the corpus currently pass the quote gate only after
normalisation, and every one began as a retyped quote.

## When the only source is the blockquote

Blurb endorsements — Sutton, O'Reilly, Levine, Blumberg and the rest of the
incorruptible.co set — have no captured source beyond the quote itself. The
first rewrite pass grew nine of them by an average of 24 words, and every added
word was a paraphrase of the quote printed directly below it. It passed the
echo check because a paraphrase shares no six-word run with its original.

**Do not write toward the target length.** The target is what a rich entry can
afford, not a quota. An entry with one sentence of source has one sentence of
summary in it.

For a blurb, the summary answers only: **who is this person, and where did this
appear.** It never characterises the quote. Sutton:

> Sutton is Professor Emeritus at Stanford and wrote The No Asshole Rule. His
> endorsement is among the blurbs on incorruptible.co.

Twenty-one words, and a reader who has never heard of him now knows why his
opinion carries. The previous version — "says Incorruptible destroys the myth
that only sleazy founders get rich" — spent its whole length restating what
the reader was about to read anyway.

## What this does not apply to

Blockquotes, titles and `attribution_title` are **source text or close to it**
and are governed by the quote rules in CLAUDE.md, not by this page. Never edit a
quote for style. `summary_tics.py` only ever reads `summary`.

## Sources

- [Colin Gorrie, *Why ChatGPT writes like that*][gorrie] — parallelism,
  antithesis, tricolon, and why taste rather than capability is what is missing.
- [finngi/tics][tics] — 27 deterministic rules in five categories (contrast,
  rhetoric, vocabulary, chatbot residue, formatting). Rust, so not installed
  here; `summary_tics.py` implements the subset that fits an entry summary.
- [conorbronsdon/avoid-ai-writing][bronsdon] — tiered severity, narrated
  candor, invented contrasts, hedge stacking, em-dash density.
- [Olivia Cal, *AI writing tells*][oliviacal] — the rhythm tell and the 2026
  word blacklist.

[gorrie]: https://www.deadlanguagesociety.com/p/rhetorical-analysis-ai
[tics]: https://github.com/finngi/tics
[bronsdon]: https://github.com/conorbronsdon/avoid-ai-writing/blob/main/SKILL.md
[oliviacal]: https://www.oliviacal.com/post/ai-writing-tells
