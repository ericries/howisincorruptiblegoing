# The repo ran on another project's Python

**Date:** 2026-12-07
**Found by:** Eric approved installing `youtube-transcript-api`; the install
failed with "No module named pip", and asking why found the rest.

## What happened

`python3` on this machine resolves to `~/aai-ws/.venv/bin/python3`, the
virtualenv of a different project, activated by the shell profile. Every
script, every gate in the pre-commit hook and every scan cycle has run on
whatever that environment held:

- **Pillow**, which draws every quote card on the site, was present there.
- **requests**, which `backfill_source_text.py` reaches through
  `review_bot/verify_quotes.py`, was present there.
- **youtube-transcript-api**, which every scan prompt names as the free
  transcript route, was **absent**. The scripts advised `pip install`, and that
  interpreter has no pip.

Once the library was installed in an environment this repo controls, all 25
pending videos failed with **`IpBlocked`**: YouTube is blocking this IP. The
script treated a block like a per-video failure, moved on, and retried each
video in a second language. That was 50 requests into a block.

## Five whys

**1. Why could the transcript route not run?** The library was not installed
anywhere this repo's scripts would import it from.

**2. Why did nobody notice?** The scripts that needed it were rarely run, and
when one failed, the failure read as "transcripts unavailable", which
the protocol already treats as normal (show notes are an allowed fallback).
A missing dependency and a video without captions looked the same.

**3. Why was a dependency missing at all?** The repo never declared its Python
dependencies. There was no `pyproject.toml` and no requirements file. The
environment was inherited from the shell, and whatever the shell activated
counted as the environment.

**4. Why did that work for months?** The other project happened to hold
Pillow and requests, so the two dependencies that mattered daily were satisfied
by coincidence. It would have kept working until that project changed its
environment, and then card generation would have broken with nothing in this
repo to explain why.

**5. Why does the system allow this?** CLAUDE.md requires that "everything the
scanner needs lives in this repository", and it pinned Node explicitly but
never mentioned Python. A rule stated without its mechanism covers only the
cases someone happened to think of.

The IP block is a second, independent failure. Retrying each video in a
second language, and moving on after a block, made the script hit a blocked
IP 50 times. A block is a property of the network, not of a video.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instance | `pyproject.toml` declares Pillow (pinned to the 12.3.0 that drew every card), requests and youtube-transcript-api. `uv sync` builds `./.venv` (gitignored), and `uv.lock` is committed. | fix | shipped |
| 2 — a missing dependency looked like missing captions | The script's import failure names the cause and the command (`uv sync`), not `pip install`. | visible | shipped |
| 3 — nothing declared the environment | `scripts/test_dependencies_declared.py` parses every script with `ast` and fails on any third-party import not in `pyproject.toml`. It found `requests`, which nobody had listed. | fail loudly | shipped |
| 4 — the environment was inherited by coincidence | The pre-commit hook puts `.venv/bin` first on PATH and **refuses to run without it** rather than falling back to whatever `python3` is. | make impossible | shipped |
| 5 — the rule named Node and not Python | CLAUDE.md's Environment section now states the Python setup beside the Node line. The hook's refusal enforces it. | mechanism | shipped |
| — the IP block | The script stops on the first `IpBlocked` or `RequestBlocked` and exits 3, with no language retry; covered by `test_archive_youtube_transcripts.py`. SCAN-PROTOCOL says exit 3 means retry next cycle, and allows one paid subtitle pull for a single high-value video after two days blocked. | fail loudly | shipped |
| — scans call bare `python3` | `lib/repo_python.ensure()`: each of the six scripts that import a third-party library re-launches itself, same arguments, on `./.venv` when started on another interpreter. It is a no-op in CI, under pytest, without `.venv`, and after one re-exec. `test_dependencies_declared` fails if a third-party importer skips the call or makes it after the import. Proven end to end: started on `~/aai-ws/.venv`, ran on the repo `.venv`, arguments intact. | make impossible | shipped |

## Open items

- **The IP block itself.** It lies outside the repo and lifts on YouTube's
  schedule. The script now reports it in one request instead of extending it.
  Yale's blockquote stays the calendar's words until a transcript can be fetched.
- None beyond the block. Scan cycles that call bare `python3` were the last gap,
  and they are closed: see the final row of the table.
