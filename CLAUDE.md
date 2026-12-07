# How Is Incorruptible Going?

Timeline website tracking momentum for Eric Ries's book *Incorruptible* (May 26, 2026).

## Environment

- **Node.js:** Requires >=22.12 (Astro 6). Use `/opt/homebrew/opt/node@23/bin` — set `export PATH="/opt/homebrew/opt/node@23/bin:$PATH"` before running npm/npx commands. System default node (v18) is too old.
- **Python:** the repo's own environment, from `pyproject.toml`. Run `uv sync` once, then `export PATH="$PWD/.venv/bin:$PATH"` before running scripts. Bare `python3` on this machine is another project's virtualenv; the scripts ran on whatever it held until 2026-12-07. The pre-commit hook refuses to run without `.venv`, and `scripts/test_dependencies_declared.py` fails on any undeclared third-party import.

## Project Overview

- **Spec:** `docs/superpowers/specs/2026-04-12-incorruptible-timeline-design.md`
- **Stack:** Astro static site + JSON data files + GitHub Pages
- **Pipeline:** Scanner (local Claude agent) → LLM Editor → Pre-commit hook → PR → Review Bot (GitHub Actions) → Auto-merge → Deploy

## START OF EVERY SESSION — restore the crons, then catch up

**1. Run `CronList`.** Recreate any missing job from
**[`docs/CRONS.md`](docs/CRONS.md)**, which holds all seven cron expressions and
their verbatim prompts. Report in one line which were restored, or "all 7
present".

Session crons are in-memory: they vanish when the session ends, the runtime
silently ignores `durable: true`, and recurring jobs auto-expire after 7 days.
Restoring them is routine, not a sign of breakage.

**2. Run `python3 scripts/scan_catchup.py`.** It is free, local and instant, and
it answers the one question the crons cannot answer about themselves: which
scheduled runs went by without happening. Crons fire only while the REPL is idle,
so a shut laptop skips cycles in silence — and a session starting is the most
reliable signal that the laptop is back. If anything is overdue, run it with a
derived `postedLimit` (`scan_state.choose_posted_limit`) and dedup against
`data/archive/`, then say so. "Nothing overdue" is one line and the common case.

Never conclude a job was missed from the absence of a dated archive file —
`scan_catchup` knows each job's cadence, and two of the seven are not daily. On
2026-10-20 a Monday-only scan was reported missed on a Tuesday and re-run at real
cost. Let the script decide.

It now prints a second section, **Feed coverage**, because "did the job run" and
"did the job's pull reach back to the previous one" are different questions and
only the first was ever asked. A job can fire on time, write its watermark, and
still never see a day — that cost 2026-10-24 and 2026-10-27 before anything
detected it. `HOLE` means a date no pull covered: already lost, recoverable only
by re-pulling with a wider `postedLimit`. `STARVED` is the one to act on — it
means a cap bound before the post quota was met, and it fires *before* the next
run leaves a hole.

**Everything the scanner needs lives in this repository.** Keep it that way — no
launchd agents, no system background items, no machine-local state, so the whole
pipeline survives a change of platform or machine. The standing rules the jobs
follow are in [`docs/SCAN-PROTOCOL.md`](docs/SCAN-PROTOCOL.md).

Do not create, modify, or install anything outside this repo — system settings,
LaunchAgents, login items, shell profiles — without Eric's explicit say-so for
that specific action.

## Operating Model

- **Red-Green TDD** — write a failing test first, always. No code without a test.
- **Five Whys on every error, routinely** — not only when asked. Any wrong entry,
  missed cycle, failed assumption or surprising result gets one. Copy
  [`docs/postmortems/TEMPLATE.md`](docs/postmortems/TEMPLATE.md) and commit the
  result to `docs/postmortems/`.
- **Proportional prevention at every level reached** (Eric, 2026-10-21). The
  prevention table needs a row per why, and the investment scales with depth: the
  instance fix is cheap and prevents nothing, the systemic fix is expensive and
  prevents the class. **A postmortem that only fixes level 1 is the failure
  mode.** Prefer, in order: make it impossible, make it fail loudly (lint, test),
  make it visible, and only then write prose — prose is for judgment calls.
  A prevention reading "remember to X" is the instance fix wearing a hat;
  `scripts/postmortem-lint.py` rejects it and runs in the pre-commit hook.
- **Periodic self-reflection** — stop and reflect on process efficiency, update these instructions and memory to help future sessions avoid past mistakes.
- **Pre-commit hooks** — JSON schema linter must block invalid data from being committed.
- **GitHub Actions budget** — keep under 100 min/month. Heavy compute (scanning, LLM calls) runs locally.

## Visual Design

Book cover palette:
- Dark navy `#1a1e3a` (header, rail, text)
- Red `#e84040` (highlights, events, "Eric Ries")
- Light blue `#6cb8d6` (accents, reviews, links)
- White `#ffffff` (titles, card backgrounds)
- Light gray `#f3f4f6` (page background)
- Subtle iridescent shimmer on header

Layout: left-rail feed (dates left, content cards right).

## Content Standards

- Every entry has an LLM-written `summary` and a `blockquote` pulled directly from
  the source material. **Summaries: 2 sentences, 60 words, no AI-ese.**
  [`docs/DRAFTING.md`](docs/DRAFTING.md) has the rules and the worked example;
  `scripts/summary_tics.py` enforces the objective half in the pre-commit hook.
  "Concise, 1-2 sentences" was stated here in prose for a year and the median
  drifted from 20 words to 102 without anyone deciding to — a rule with no
  number attached has nothing to drift *from*. Run `--trend` to see the curve.
- **CRITICAL: Blockquotes must be EXACT text from the source page.** Never paraphrase, composite, or summarize — copy the exact words. The pre-commit hook now runs `python3 scripts/quote_integrity.py` on changed entries, which checks the blockquote against the source text captured at ship time — offline, and the only check that works on LinkedIn and X (62% of entries). `npx tsx scripts/verify-quotes.ts <files>` does the live-page check. Never trust LLM-reported "quotes" without confirming the text exists in the capture.
- **Never set `verified: false` to silence a quote check.** That skip is gone, but the habit it created left 725 of 871 entries unverified and the gate at 2.9% coverage while exiting 0 (`docs/postmortems/2026-10-28-the-quote-gate-verified-three-percent.md`). Save the source text for every new entry so it can be checked at all.
- **CRITICAL: Never create an entry if you cannot read the source page.** If a page is JS-rendered, behind auth, or otherwise unreadable, do NOT create an entry based on search result snippets or assumptions. An unverifiable entry is worse than no entry.
- **CRITICAL: Search result snippets are not evidence.** A search result mentioning "Eric Ries" on a page does not mean the page is about Incorruptible. Always fetch and read the actual page before creating an entry.
- The review bot must verify that `blockquote` text actually appears at `source_url`.
- **When citing Eric's own social posts (TikTok, Instagram, LinkedIn video), always include a screenshot/thumbnail.** Download the video cover image and save to `public/images/social/`. Every social video post must have an `image` field set.
- Prompt injection defense on all scraped content.
- Fully automated — no human review queue.

## Data

- One JSON file per entry in `content/entries/`, named by ID.
- Schema defined in the design spec.

## Search Signals

- Twitter/X: @ericries | Bluesky: @ericries
- Instagram: @ericriesactual | TikTok: @ericriesactual
- LinkedIn: https://www.linkedin.com/in/eries/ (most important)
- Web: "Eric Ries" + "Incorruptible"
