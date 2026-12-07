# The image gates read a different surface from the one that breaks

**Date:** 2026-12-07
**Found by:** two incidents I reported and left open, on 2026-11-19 and
2026-12-05. Eric then asked for every open issue to be fixed and root-caused.
Probing the fix found 38 more instances that nothing had reported.

## What happened

- **2026-11-19.** A TikTok cover URL, printed truncated and then fed to curl,
  returned 403 and saved a **0-byte** `.jpg`. Lint passed it, because the image
  check was `fs.existsSync` and nothing else.
- **2026-12-05.** `backfill-quote-cards.py` generated twenty cards and rewrote
  twenty entries to point at them. The entries were committed and the PNGs were
  not, so for one commit **the live site referenced twenty images that existed
  only on this laptop**. Lint passed: every file was on disk.
- **2026-12-07, found by the fix.** Running a real decoder over all 1,249
  referenced images found **38 files whose bytes are not the format their name
  says**: 27 PNGs named `.jpg`, 8 JPEGs named `.png`, and 3 WebPs named `.png`
  or `.jpg`. Every one of them rendered, because browsers sniff the bytes, so
  nothing had ever looked wrong.

## Five whys

**1. Why did a broken image pass?** The check asked whether the file existed.
A 0-byte file exists. A file only on this laptop exists, locally.

**2. Why was existence the check?** It was written for the failure seen first,
a typo'd path to a file that was never downloaded, and existence is the exact
test for that. It was never revisited when the failure changed shape.

**3. Why did neither later failure prompt a better check?** Both were reported
in prose, a commit message and a session report, and marked "worth closing",
and the next scan cycle arrived before anyone closed them. A finding written
down but not mechanised is a finding that waits for the next instance.

**4. Why does "exists" keep being mistaken for "works"?** Because the check
runs on the surface it can reach easily, the filesystem, while the thing that
breaks lives elsewhere: the bytes (decodability) and git's index
(deployability). Each gate passed because it read its own surface correctly.

**5. Why does the system allow that?** It is the same class as the quote gate
at 2.9% coverage and the summary gate that never checked new entries: **a gate
reports on what it reads, not on what ships.** The fix in every case was to
make the gate read the surface that breaks. This bottoms out as a design rule
for every gate here: name the surface the failure lives on, and check that one.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instances | The 0-byte cover was replaced on 2026-11-19, and the twenty cards committed in `181aff4`. All 38 mislabelled files fixed: 35 renamed to their true extension with every reference updated (`git mv`, so history follows; pixels unchanged, no transparency lost), and 3 WebPs converted in place with `sips`. Highlights floor 37/37 and every image renders after the build. | fix | shipped |
| 2 — existence as the check | `imageFileProblem()` in `lint-entries.ts`: a file must be non-empty, its bytes must match its extension, and its dimensions must be readable. Four vitest cases cover a real PNG, 0 bytes, WebP behind `.png`, and an HTML 403 page behind `.jpg`. | fail loudly | shipped |
| 3 — findings left in prose | Both open items are now tests rather than lines in a report. | mechanism | shipped |
| 4 — the deploy surface was unchecked | `scripts/check_image_refs_tracked.py` runs in the hook and fails when a changed entry points at an image not in git's index. An image staged in the same commit passes. Three pytest cases. | fail loudly | shipped |
| 5 — gates read what they can reach | A single gate cannot prevent this; it is a review question. Each postmortem's table now has to name the surface the failure lives on, which this one does. The three cases are in this file and the two linked postmortems, so the next gate written is written against them. | visible | shipped |

## Open items

None. All 38 mislabelled images are fixed, and both checks are in the hook.
