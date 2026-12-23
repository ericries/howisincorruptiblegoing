import { validateEntry } from '../src/lib/validate';
import { scanEntry } from '../src/lib/injection';
import { looksFabricated, findDuplicateSourceUrls, findSameTypeDuplicates, findReshareDuplicates, activityId } from '../src/lib/source-url-integrity';
import { findWeekdayMismatches } from '../src/lib/weekday-consistency';
import { findEventsMissingFromStrip } from '../src/lib/event-strip-coverage';
import type { ValidationResult } from '../src/lib/schema';
import * as fs from 'fs';
import * as path from 'path';

/**
 * reshare activity id -> the activity id it reshared, read off the raw archive.
 * harvestapi puts the reshared post under `repost`, so a reshare record knows
 * its original even when the two were pulled in different scans.
 */
function reshareMap(): Map<string, string> {
  const out = new Map<string, string>();
  const dir = path.join(process.cwd(), 'data', 'archive', 'linkedin-raw');
  if (!fs.existsSync(dir)) return out;
  for (const name of fs.readdirSync(dir)) {
    if (!name.endsWith('.json')) continue;
    let rows: unknown;
    try {
      rows = JSON.parse(fs.readFileSync(path.join(dir, name), 'utf8'));
    } catch {
      continue;
    }
    const items = Array.isArray(rows) ? rows : ((rows as { items?: unknown[] })?.items ?? []);
    for (const r of items as Array<Record<string, unknown>>) {
      if (!r || typeof r !== 'object') continue;
      const repost = r.repost as { linkedinUrl?: string } | null | undefined;
      const mine = activityId(String(r.linkedinUrl ?? r.url ?? ''));
      const theirs = repost ? activityId(String(repost.linkedinUrl ?? '')) : null;
      if (mine && theirs && mine !== theirs) out.set(mine, theirs);
    }
  }
  return out;
}

// Read PNG/JPEG dimensions from file header without external deps.
function readImageDimensions(filePath: string): { width: number; height: number } | null {
  const buf = fs.readFileSync(filePath);
  // PNG: 8-byte signature, then IHDR width @ offset 16, height @ offset 20.
  if (
    buf.length >= 24 &&
    buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47
  ) {
    return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
  }
  // JPEG: scan for SOFn marker (0xFFC0..0xFFCF, excl. 0xC4/0xC8/0xCC).
  if (buf.length >= 4 && buf[0] === 0xff && buf[1] === 0xd8) {
    let i = 2;
    while (i + 8 < buf.length) {
      if (buf[i] !== 0xff) return null;
      const marker = buf[i + 1];
      const segLen = buf.readUInt16BE(i + 2);
      if (marker >= 0xc0 && marker <= 0xcf && marker !== 0xc4 && marker !== 0xc8 && marker !== 0xcc) {
        return { height: buf.readUInt16BE(i + 5), width: buf.readUInt16BE(i + 7) };
      }
      i += 2 + segLen;
    }
  }
  return null;
}

/**
 * Why an image file cannot be trusted, or null if it can. Existence is not
 * enough: lint used to stop at existsSync, and passed a 0-byte TikTok cover on
 * 2026-11-19. The bytes must also be the format the extension names.
 */
export function imageFileProblem(filePath: string): string | null {
  const buf = fs.readFileSync(filePath);
  if (buf.length === 0) return 'is 0 bytes';
  const ext = path.extname(filePath).toLowerCase();
  const isPng = buf.length >= 8 && buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47;
  const isJpeg = buf.length >= 3 && buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff;
  const isWebp = buf.length >= 12 && buf.toString('ascii', 0, 4) === 'RIFF' && buf.toString('ascii', 8, 12) === 'WEBP';
  const actual = isPng ? 'PNG' : isJpeg ? 'JPEG' : isWebp ? 'WebP' : 'not an image';
  if (ext === '.png' && !isPng) return `is named .png but its bytes are ${actual}${actual === 'not an image' ? ' (not a PNG)' : ''}`;
  if ((ext === '.jpg' || ext === '.jpeg') && !isJpeg) return `is named ${ext} but its bytes are ${actual}${actual === 'not an image' ? ' (not a JPEG)' : ''}`;
  if (!readImageDimensions(filePath)) return 'has no readable dimensions';
  return null;
}

export function lintEntryFile(
  contents: string,
  filename: string,
): ValidationResult {
  const errors: string[] = [];

  // Parse JSON
  let data: unknown;
  try {
    data = JSON.parse(contents);
  } catch (e) {
    return { valid: false, errors: [`JSON parse error: ${(e as Error).message}`] };
  }

  // Schema validation
  const schemaResult = validateEntry(data);
  if (!schemaResult.valid) {
    errors.push(...schemaResult.errors);
  }

  // Injection detection
  if (typeof data === 'object' && data !== null) {
    const injectionResult = scanEntry(data as Record<string, unknown>);
    if (injectionResult.detected) {
      errors.push(...injectionResult.reasons.map((r) => `injection detected: ${r}`));
    }
  }

  // Filename must match id
  if (typeof data === 'object' && data !== null) {
    const entry = data as Record<string, unknown>;
    const expectedFilename = `${entry.id}.json`;
    if (filename !== expectedFilename) {
      errors.push(`filename "${filename}" does not match id "${entry.id}" (expected "${expectedFilename}")`);
    }
  }

  // Local image refs must exist on disk (under public/)
  if (typeof data === 'object' && data !== null) {
    const entry = data as Record<string, unknown>;
    for (const key of ['image', 'attribution_image']) {
      const val = entry[key];
      if (typeof val === 'string' && val.startsWith('/')) {
        const diskPath = path.join(process.cwd(), 'public', val);
        if (!fs.existsSync(diskPath)) {
          errors.push(`${key} "${val}" does not exist on disk at public${val}`);
        } else if (imageFileProblem(diskPath)) {
          errors.push(`${key} "${val}" ${imageFileProblem(diskPath)}`);
        } else if (val.startsWith('/images/podcasts/')) {
          // Podcast covers render in the UpcomingStrip poster row at 1:1.
          // Wide/banner images blow up oversized; require near-square.
          const dims = readImageDimensions(diskPath);
          if (dims) {
            const ratio = dims.width / dims.height;
            if (ratio < 0.9 || ratio > 1.1) {
              errors.push(
                `${key} "${val}" is ${dims.width}x${dims.height} (aspect ${ratio.toFixed(2)}); ` +
                `podcast covers must be near-square (0.9–1.1) for the poster row. ` +
                `Use the iTunes Search API artworkUrl600 (always 600x600) instead of show-site banners.`,
              );
            }
          }
        }
      }
    }
  }

  return { valid: errors.length === 0, errors };
}

export interface LintFailure {
  file: string;
  errors: string[];
}

// Print a compact failure summary at the END of the lint output so a
// downstream `tail -N` cannot silently hide FAILs (see
// docs/postmortems/2026-07-06-lint-failure-hidden-by-tail.md).
export function formatLintSummary(failures: LintFailure[]): string {
  if (failures.length === 0) {
    return '\nLint: OK — all entries valid.';
  }
  const lines = [`\nLint: ${failures.length} failure(s):`];
  for (const { file, errors } of failures) {
    lines.push(`❌ ${file}`);
    for (const err of errors) {
      lines.push(`   - ${err}`);
    }
  }
  return lines.join('\n');
}

// CLI entrypoint: lint all JSON files in content/entries/
const isMainModule = process.argv[1]?.endsWith('lint-entries.ts');
if (isMainModule) {
  const entriesDir = path.join(process.cwd(), 'content', 'entries');

  if (!fs.existsSync(entriesDir)) {
    console.log('No content/entries/ directory found — nothing to lint.');
    process.exit(0);
  }

  const files = fs.readdirSync(entriesDir).filter((f) => f.endsWith('.json'));

  if (files.length === 0) {
    console.log('No entry files found — nothing to lint.');
    process.exit(0);
  }

  const failures: LintFailure[] = [];
  const recordFailure = (file: string, message: string): void => {
    const existing = failures.find((f) => f.file === file);
    if (existing) {
      existing.errors.push(message);
    } else {
      failures.push({ file, errors: [message] });
    }
  };

  for (const file of files) {
    const filePath = path.join(entriesDir, file);
    const contents = fs.readFileSync(filePath, 'utf-8');
    const result = lintEntryFile(contents, file);

    if (!result.valid) {
      console.error(`\n❌ ${file}:`);
      for (const error of result.errors) {
        console.error(`   - ${error}`);
        recordFailure(file, error);
      }
    } else {
      console.log(`✓ ${file}`);
    }
  }

  // Check endorsement adjacency — no two endorsements should be adjacent in sorted order
  const allEntries = files
    .map((f) => {
      const data = JSON.parse(fs.readFileSync(path.join(entriesDir, f), 'utf-8'));
      // Spread the WHOLE entry, not a hand-listed projection.
      //
      // This used to name six fields, and that list was the shape every check
      // below saw. A check needing anything else received `undefined` and
      // reported "no findings" — silently, because absent and empty look the
      // same. On 2026-11-16 the new book-tour strip check read
      // `type_metadata`, which was not in the list, so it flagged all three
      // future events including the two that had just been given a city, and
      // the only tell was blank titles in its own output. Six unit tests on
      // synthetic objects with the right shape passed throughout.
      //
      // The explicit fields stay because existing checks rely on their
      // null-coalescing; the spread means the next check cannot hit this.
      return {
        ...data,
        file: f, type: data.type, date: data.date, id: data.id,
        parent_id: data.parent_id ?? null,
        source_url: data.source_url ?? null,
      };
    })
    .sort((a, b) => {
      // Sort by date, then by filename for same-date entries
      const dateCompare = a.date.localeCompare(b.date);
      if (dateCompare !== 0) return dateCompare;
      return a.file.localeCompare(b.file);
    });

  // Reaction parent_id must resolve to a non-reaction entry (no nesting, no orphans)
  const idToEntry = new Map(allEntries.map((e) => [e.id, e]));
  for (const e of allEntries) {
    if (e.type !== 'reaction') continue;
    if (!e.parent_id) continue; // validateEntry already caught this
    const parent = idToEntry.get(e.parent_id);
    if (!parent) {
      const msg = `ORPHAN REACTION: parent_id "${e.parent_id}" does not resolve to any entry`;
      console.error(`\n❌ ${e.file}: ${msg}`);
      recordFailure(e.file, msg);
    } else if (parent.type === 'reaction') {
      const msg = `NESTED REACTION: parent_id "${e.parent_id}" is itself a reaction; reactions cannot nest`;
      console.error(`\n❌ ${e.file}: ${msg}`);
      recordFailure(e.file, msg);
    }
  }

  // Highlights row floor — the carousel is meant to GROW over time, not be
  // pruned. The floor is the count of type_metadata.highlight entries we
  // currently honor. Any commit that drops the count below the floor fails
  // lint. Raise the floor whenever a new highlight is legitimately added
  // (do not lower it). See memory/feedback_highlights_row_grows.md and the
  // 2026-06-04 chat: "the top rows of highlights are meant to get longer
  // and longer, not be pruned".
  const HIGHLIGHTS_FLOOR = 39;
  // 2026-11-01: 33 → 34 when Sisodia's second endorsement joined the row, then
  // back to 33 the same day. Eric saw the two Sisodia cards on the page and said
  // "remove the older sisodia", so the 2026-10-04 card came out. The floor still
  // forbids the scanner trimming the row on its own judgement — that rule was
  // written because I did exactly that. It does not bind Eric, and it follows a
  // removal he directs.
  let highlightsCount = 0;
  for (const f of files) {
    const data = JSON.parse(fs.readFileSync(path.join(entriesDir, f), 'utf-8'));
    if (data.type_metadata?.highlight) highlightsCount++;
  }
  if (highlightsCount < HIGHLIGHTS_FLOOR) {
    const msg =
      `HIGHLIGHTS FLOOR: only ${highlightsCount} entries have type_metadata.highlight, ` +
      `floor is ${HIGHLIGHTS_FLOOR}. The carousel grows; it does not shrink. ` +
      `Restore missing highlight flags or, if a highlight was legitimately removed ` +
      `(e.g. the entry was deleted), lower the floor in scripts/lint-entries.ts.`;
    console.error(`\n❌ ${msg}`);
    recordFailure('<HIGHLIGHTS_FLOOR>', msg);
  }

  // Highlights row = the row of FACES at the top of the home page. Two
  // hard gates protect it:
  //
  //   (a) HIGHLIGHT_ELIGIBLE_ENDORSERS below is the canonical allowlist.
  //       Only names on this list can carry type_metadata.highlight. This
  //       is an intentional editorial constraint — non-household-name
  //       endorsers should use type_metadata.sidebar_quote instead, which
  //       surfaces the praise without putting them in the row of faces.
  //       See docs/postmortems/2026-07-01-highlights-row-tier-drift.md.
  //
  //   (b) Every highlight-flagged entry must have a real attribution_image
  //       (a face) on disk. Highlights.astro falls back to entry.image
  //       when attribution_image is null — and entry.image is now the
  //       auto-generated text-graphic quote card. That silent fallback is
  //       what filled the row with text tiles. See docs/postmortems/
  //       2026-07-01-highlights-row-text-graphic-fallback.md.
  //
  // To add someone to the row: (1) confirm they're on the allowlist —
  // adding to the allowlist is Eric's editorial call, not the scanner's;
  // (2) download a real headshot to public/images/people/{slug}.jpg;
  // (3) set both attribution_image and type_metadata.highlight on the entry.
  const HIGHLIGHT_ELIGIBLE_ENDORSERS = new Set([
    // Household names — launch-era set
    'reid hoffman', 'kim scott', 'dan heath', 'adam grant', 'seth godin',
    'daniel pink', 'mark cuban', 'frances frei', 'bob sutton', 'scott cook',
    'ken chenault', "tim o'reilly", 'matt blumberg', 'jessica jackley',
    'daniel h. pink',   // matches attribution field which carries middle initial
    // Clearly-peer additions (author/founder tier with real name recognition)
    'marty cagan',      // SVPG founder, INSPIRED/EMPOWERED/TRANSFORMED
    'steve blank',      // Lean Startup co-creator
    'nir eyal',         // Hooked / Indistractable
    'anil dash',        // long-time tech writer, ex-Fog Creek/Glitch
    'sarah lacy',       // Pando founder, ex-TechCrunch
    'rory sutherland',  // Ogilvy vice chairman, Alchemy author, TED speaker
    'jennifer pahlka',  // former US Deputy CTO, Recoding America author
    'karri saarinen',   // Linear cofounder
    'paul graham',      // Y Combinator co-founder, essayist
    // Added 2026-09-29 at Eric's direction
    'rebecca henderson', // Harvard University Professor, Reimagining Capitalism in a World on Fire
    'lenny rachitsky',   // Lenny's Newsletter (~1M subscribers), Lenny's Podcast
    // Added 2026-10-04 at Eric's direction
    'raj sisodia',       // Conscious Capitalism co-founder, author of 16 books
    // Added 2026-10-05 at Eric's direction
    'alistair croll',    // Co-author, Lean Analytics (the Lean Series); founder, FWD50
    // Added 2026-10-10 at Eric's direction
    'christina wodtke',  // Radical Focus / The Team That Managed Itself; Stanford lecturer
    // Added 2026-11-02 at Eric's direction. All four were pinned into
    // QUOTE_TAIL_ORDER in f4be76c ("alternate F/M in the back half of the quote
    // row") and never rendered, because a pin only reorders a card and a card
    // needs this flag. The alternation that commit was written to produce had
    // therefore never existed. Solivan's entry even carries a face_position, a
    // field only the quote card reads.
    'leah solivan',      // Founder, TaskRabbit
    'kieran snyder',     // Founder, Textio; VP AI Transformation, Microsoft
    'denise hearn',      // Co-author, The Myth of Capitalism (FT Best Book 2018) and The Big Fix
    'vlada bortnik',     // Founder and CEO, Marco Polo
    // Added 2026-12-18 at Eric's direction
    'judy samuelson',    // Aspen Institute Business and Society Program; The Six New Rules of Business
    // Added 2026-12-23 at Eric's direction
    'rita mcgrath',      // Columbia Business School; Thinkers50 Top 10; The End of Competitive Advantage
  ]);
  const normalize = (s: string) => s.toLowerCase().replace(/[‘’]/g, "'").trim();
  for (const f of files) {
    const data = JSON.parse(fs.readFileSync(path.join(entriesDir, f), 'utf-8'));
    if (!data.type_metadata?.highlight) continue;
    const attr = data.attribution ? normalize(data.attribution) : '';
    if (!HIGHLIGHT_ELIGIBLE_ENDORSERS.has(attr)) {
      const msg =
        `HIGHLIGHT ATTR NOT ON ALLOWLIST: attribution="${data.attribution}" ` +
        `is not on HIGHLIGHT_ELIGIBLE_ENDORSERS. Non-household-name endorsers ` +
        `should use type_metadata.sidebar_quote instead of highlight. To add ` +
        `a new name to the row, edit HIGHLIGHT_ELIGIBLE_ENDORSERS in ` +
        `scripts/lint-entries.ts — that is a deliberate editorial decision.`;
      console.error(`\n❌ ${f}: ${msg}`);
      recordFailure(f, msg);
      continue;
    }
    const ai = data.attribution_image;
    if (!ai) {
      const msg =
        `HIGHLIGHT WITHOUT FACE: attribution_image is null. Highlights.astro ` +
        `will fall back to the text quote-card. Download a real headshot to ` +
        `public/images/people/ and set attribution_image, or remove the highlight flag.`;
      console.error(`\n❌ ${f}: ${msg}`);
      recordFailure(f, msg);
      continue;
    }
    if (ai.startsWith('/images/cards/')) {
      const msg =
        `HIGHLIGHT WITH CARD IMAGE: attribution_image points at ${ai}, which ` +
        `is a quote-card (text graphic). Highlights row must show real faces. ` +
        `Replace with a headshot at /images/people/.`;
      console.error(`\n❌ ${f}: ${msg}`);
      recordFailure(f, msg);
      continue;
    }
    const facePath = path.join(process.cwd(), 'public', ai.replace(/^\//, ''));
    if (!fs.existsSync(facePath)) {
      const msg = `HIGHLIGHT FACE MISSING ON DISK: references attribution_image=${ai} but the file does not exist.`;
      console.error(`\n❌ ${f}: ${msg}`);
      recordFailure(f, msg);
    }
  }

  // --- source_url integrity ------------------------------------------------
  // A fabricated citation is indistinguishable from a real one after it ships,
  // so this fails the build. See src/lib/source-url-integrity.ts for the
  // 2026-10-16 near-miss that prompted it.
  for (const entry of allEntries) {
    const url = (entry as { source_url?: string }).source_url;
    if (url && looksFabricated(url)) {
      const msg =
        `FABRICATED SOURCE URL: source_url="${url}" contains a placeholder or an ` +
        `implausible id. Never invent a URL — fetch the real one from the ` +
        `archived dataset in data/archive/, or do not create the entry ` +
        `(CLAUDE.md: never create an entry you cannot source).`;
      console.error(`\n❌ ${entry.file}: ${msg}`);
      recordFailure(entry.file, msg);
    }
  }

  // Duplicates are a warning, not a failure: an event entry and a reaction can
  // legitimately cite the same post. Three Thought Economics entries sat on one
  // URL for five days because nothing surfaced it.
  const dupGroups = findDuplicateSourceUrls(
    allEntries.map((e) => ({
      file: e.file,
      source_url: (e as { source_url?: string }).source_url,
    }))
  );
  if (dupGroups.length > 0) {
    console.warn(`\n⚠️  ${dupGroups.length} source_url(s) shared by multiple entries — review for duplicates:`);
    for (const g of dupGroups) {
      console.warn(`   ${g.url}`);
      for (const f of g.files) console.warn(`      ${f}`);
    }
  }

  // A future event with no `type_metadata.city` will not render in the
  // book-tour strip, and will look correct everywhere else — its own page, the
  // What's New rail, the timeline. That is how the strip quietly stopped
  // updating: two events shipped on 2026-11-16 with the field unset, leaving
  // one future card. A warning rather than a failure because the right fix is
  // sometimes "this one really is virtual".
  const stripGaps = findEventsMissingFromStrip(
    allEntries.map((e) => ({
      file: e.file,
      ...(e as unknown as Record<string, unknown>),
    })) as never,
    new Date().toISOString().slice(0, 10),
  );
  if (stripGaps.length > 0) {
    console.warn(`\n⚠️  ${stripGaps.length} future event(s) with no type_metadata.city — ` +
                 `they will not appear in the book-tour strip:`);
    for (const g of stripGaps) {
      console.warn(`   ${g.date}  ${g.file}  ${g.title.slice(0, 60)}`);
    }
    console.warn(`   Add a city (and signup_url if there is an RSVP page), or ` +
                 `say "virtual" in the title or attribution_title if it has no venue.`);
  }

  // Same-type collisions are not ambiguous the way mixed-type ones are, so this
  // is a failure rather than a warning. It is the mechanism that replaces the
  // prompt line "grep content/entries/ for the source_url before writing" —
  // which was in the prompt on 2026-10-20 and did not stop a duplicate.
  const sameType = findSameTypeDuplicates(
    allEntries.map((e) => ({
      file: e.file,
      type: (e as { type?: string }).type,
      source_url: (e as { source_url?: string }).source_url,
    }))
  );
  for (const g of sameType) {
    const others = g.files.slice(1).join(', ');
    failures.push({
      file: g.files[0],
      errors: [
        `duplicate source_url shared with the same type: ${g.url}`,
        `also in: ${others}`,
        'Merge them, or correct the mis-sourced one. If the URL is genuinely a shared canonical page, add it to SHARED_CANONICAL_URLS in src/lib/source-url-integrity.ts.',
      ],
    });
  }

  // A reshare is not a second source. The raw archive records what a post
  // reshared under `repost.linkedinUrl`; resolve through it so an entry built on
  // the reshare collides with the entry built on the original.
  const reshares = reshareMap();
  // Report coverage, not just failures. A guard that reads a data file can pass
  // vacuously when the file moves or the actor renames a field, and silence is
  // indistinguishable from a clean run — the lesson of the quote gate sitting at
  // 2.9% coverage while exiting 0. An empty map with a populated archive is the
  // only shape that can't be a true negative, so it fails rather than prints.
  const rawDir = path.join(process.cwd(), 'data', 'archive', 'linkedin-raw');
  const rawCount = fs.existsSync(rawDir)
    ? fs.readdirSync(rawDir).filter((f) => f.endsWith('.json')).length
    : 0;
  if (rawCount > 0 && reshares.size === 0) {
    failures.push({
      file: 'data/archive/linkedin-raw',
      errors: [
        `reshare index is empty across ${rawCount} raw archive file(s)`,
        'The reshare duplicate check cannot fire. Has `repost.linkedinUrl` been renamed by the actor, or the archive moved?',
      ],
    });
  }
  console.log(`Reshare index: ${reshares.size} pair(s) from ${rawCount} raw archive file(s).`);
  const reshareGroups = findReshareDuplicates(
    allEntries.map((e) => ({
      file: e.file,
      source_url: (e as { source_url?: string }).source_url,
      source_urls: (e as { source_urls?: Array<{ url?: string }> }).source_urls,
    })),
    reshares
  );
  // Severity follows the same policy as duplicate source_urls: a SAME-type
  // pair is one piece of writing split in two and fails; a MIXED-type pair is
  // often legitimate — a podcast and a reaction to it are different entries by
  // design, and the resharer's own words are the whole point of the reaction
  // lane. This check could not tell them apart because it never saw `type`,
  // and it never ran at all before 2026-11-16: `source_urls` was missing from
  // the entry projection, so it had no second id to match on.
  const typeOf = new Map(allEntries.map((e) => [e.file, (e as { type?: string }).type]));
  for (const g of reshareGroups) {
    const sameType = typeOf.get(g.files[0]) === typeOf.get(g.files[1]);
    if (sameType) {
      failures.push({
        file: g.files[1],
        errors: [
          `source is a reshare of the source already cited by ${g.files[0]}: ${g.url}`,
          'One piece of writing, one entry. Fold the reshare into the existing entry as a source_urls item.',
        ],
      });
    } else {
      console.warn(`\n⚠️  ${g.files[1]} reshares a source cited by ${g.files[0]} ` +
                   `(${typeOf.get(g.files[1])} vs ${typeOf.get(g.files[0])}): ${g.url}`);
      console.warn(`   Mixed types, so probably legitimate — check the reshare adds ` +
                   `its own words rather than republishing the original's.`);
    }
  }

  // A weekday named in a title or attribution must match the entry's date. Three
  // shipped before this existed; the prompt line telling me to compute weekdays
  // was already there for two of them.
  for (const m of findWeekdayMismatches(
    allEntries.map((e) => ({
      file: e.file,
      date: (e as { date?: string }).date,
      title: (e as { title?: string }).title,
      attribution_title: (e as { attribution_title?: string }).attribution_title,
    }))
  )) {
    failures.push({
      file: m.file,
      errors: [`${m.field} says ${m.named}, but ${m.date} is a ${m.actual}`],
    });
  }

  let lastEndorsementIndex = -999;
  for (let i = 0; i < allEntries.length; i++) {
    const entry = allEntries[i];
    const isEndorsement = entry.type === 'endorsement' && entry.file.includes('-endorsement-');
    if (isEndorsement) {
      const gap = i - lastEndorsementIndex - 1;
      if (gap < 2 && lastEndorsementIndex >= 0) {
        const prevEndorsement = allEntries[lastEndorsementIndex];
        const msg = `ADJACENCY: only ${gap} entries after ${prevEndorsement.file} (need at least 2 non-endorsement entries between endorsements)`;
        console.error(`\n❌ ${entry.file}: ${msg}`);
        recordFailure(entry.file, msg);
      }
      lastEndorsementIndex = i;
    }
  }

  // Always print a trailing summary so `tail -N` on the piped output cannot
  // silently hide FAILs. See docs/postmortems/2026-07-06-lint-failure-hidden-by-tail.md.
  console.log(formatLintSummary(failures));

  process.exit(failures.length > 0 ? 1 : 0);
}
