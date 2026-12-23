/**
 * Guards against two source_url failure modes, both observed in October 2026.
 *
 * 1. Fabricated citations. On 2026-10-16 an entry was written in a batch with
 *    ".../activity-7515320000000000000-xxxx" standing in for a URL that was not
 *    to hand. It was spotted by eye before commit, but nothing in the pipeline
 *    would have stopped it, and a false citation is indistinguishable from a
 *    real one once it ships. CLAUDE.md's rule — never create an entry you
 *    cannot source — needs an enforcement point, not just a reminder.
 *
 * 2. Silent duplicates. Three entries were built on
 *    thoughteconomics.com/eric-ries/, two of them near-identical, and nobody
 *    noticed for five days. scan-triage.py dedupes within a single dataset; it
 *    cannot see an entry created by a different cycle on a different day.
 */

/** URLs legitimately shared across many entries — never duplicate warnings. */
export const SHARED_CANONICAL_URLS: readonly string[] = [
  'https://incorruptible.co',
  'https://www.incorruptible.co',
  'https://www.amazon.com/Incorruptible-Good-Companies-Great-Stay/product-reviews/B0FWZZBPZB',
  'https://www.amazon.com/Incorruptible-Good-Companies-Great-Stay/dp/B0FWZZBPZB',
  // The Eric Ries Show episode with Reid Hoffman. Legitimately shared: one entry
  // is the episode itself (type=podcast), the other is a standout line from it
  // (type=social), with different blockquotes. Resolved in the 2026-10-25 recall
  // audit — a genuine shared canonical page, not a duplicate.
  'https://www.youtube.com/watch?v=amMWk-Ky-EE',
  // Non-Obvious publishes the longlist and the winners on one page per year.
  // One entry is the longlist placement (2026-12-03), the other the Most
  // Important win (2026-12-17), with different blockquotes. Added 2026-12-23.
  'https://www.nonobvious.com/awards/2026',
];

const PLACEHOLDER_TOKENS = [
  'xxxx', 'yyyy', 'zzzz', 'placeholder', 'example.com', 'example.org',
  'todo', 'tbd', 'fixme', 'lorem',
];

/**
 * True when a URL looks invented rather than observed.
 *
 * Deliberately conservative: a false positive costs one manual confirmation,
 * a false negative ships a fake citation.
 */
export function looksFabricated(url: string): boolean {
  if (!url) return false;
  const lower = url.toLowerCase();

  for (const tok of PLACEHOLDER_TOKENS) {
    if (lower.includes(tok)) return true;
  }

  // LinkedIn activity ids are 19 densely-varied digits. A run of 8+ trailing
  // zeros is not something the platform mints — it is a human padding a gap.
  const activity = lower.match(/activity[-:](\d{6,})/);
  if (activity && /0{8,}$/.test(activity[1])) return true;

  // Same reasoning for X status ids.
  const status = lower.match(/status\/(\d{6,})/);
  if (status && /0{8,}$/.test(status[1])) return true;

  return false;
}

export interface DuplicateGroup {
  url: string;
  files: string[];
}

/**
 * Entries sharing a source_url, excluding the canonical book/Amazon pages.
 *
 * Shared sources are not always wrong — an event entry and a reaction can
 * legitimately cite the same post — so callers should treat this as a warning
 * to review, not an automatic failure.
 */
export function findDuplicateSourceUrls(
  entries: Array<{ file: string; source_url?: string | null }>
): DuplicateGroup[] {
  const shared = new Set(SHARED_CANONICAL_URLS.map((u) => u.replace(/\/+$/, '')));
  // Group on a trailing-slash-insensitive key, but report the URL as written so
  // the warning can be pasted straight into a browser.
  const byUrl = new Map<string, { display: string; files: string[] }>();

  for (const e of entries) {
    const raw = (e.source_url || '').trim();
    if (!raw) continue;
    const key = raw.replace(/\/+$/, '');
    if (shared.has(key)) continue;
    const group = byUrl.get(key) || { display: raw, files: [] };
    group.files.push(e.file);
    byUrl.set(key, group);
  }

  const out: DuplicateGroup[] = [];
  for (const { display, files } of byUrl.values()) {
    if (files.length > 1) out.push({ url: display, files });
  }
  return out.sort((a, b) => b.files.length - a.files.length);
}

/**
 * Entries of the SAME type sharing a source_url. Always a duplicate.
 *
 * `findDuplicateSourceUrls` above is deliberately a warning, because mixed
 * types on one URL are legitimate: an event and a reaction to it, a milestone
 * and the review page it counts. Narrowing to a single type removes that
 * ambiguity — every same-type collision to date has been a real duplicate.
 * Three Thought Economics media entries sat on one interview URL, and on
 * 2026-10-20 a Goodreads review was shipped a second time because the
 * freshness check compared one dataset against the previous dataset instead of
 * against the timeline. The warning surfaced that one, but only after the entry
 * and its quote card had been written; a failure stops it at the commit.
 */
export function findSameTypeDuplicates(
  entries: Array<{ file: string; type?: string | null; source_url?: string | null }>
): DuplicateGroup[] {
  const shared = new Set(SHARED_CANONICAL_URLS.map((u) => u.replace(/\/+$/, '')));
  const byKey = new Map<string, { display: string; files: string[] }>();

  for (const e of entries) {
    const raw = (e.source_url || '').trim();
    if (!raw) continue;
    const url = raw.replace(/\/+$/, '');
    if (shared.has(url)) continue;
    const key = `${e.type || ''}\u0000${url}`;
    const group = byKey.get(key) || { display: raw, files: [] };
    group.files.push(e.file);
    byKey.set(key, group);
  }

  const out: DuplicateGroup[] = [];
  for (const { display, files } of byKey.values()) {
    if (files.length > 1) out.push({ url: display, files });
  }
  return out.sort((a, b) => b.files.length - a.files.length);
}

/** Activity id out of a LinkedIn post URL — the only canonical part of one. */
export function activityId(url: string): string | null {
  const m = /activity[-:](\d{10,})/i.exec(url || '');
  return m ? m[1] : null;
}

/**
 * Two entries citing one piece of writing, where one of them cites a RESHARE
 * of the other's source.
 *
 * findSameTypeDuplicates compares source_url literally, which is blind to this:
 * on 2026-11-06 a "Hard Problems publishes a review" entry was written from the
 * publisher's LinkedIn post, two sentences long, announcing Daniel Burka's
 * review — already on the timeline since the 3rd. Different URL, same review.
 *
 * `reshares` maps a reshare's activity id to the activity id it reshared; the
 * caller builds it from the raw archive, where harvestapi records the original
 * under `repost.linkedinUrl`. Unlike findSameTypeDuplicates this ignores type:
 * a publisher's announcement is often filed under a different one.
 */
export function findReshareDuplicates(
  entries: Array<{
    file: string;
    source_url?: string | null;
    source_urls?: Array<{ url?: string | null } | string> | null;
  }>,
  reshares: Map<string, string>
): DuplicateGroup[] {
  const idsOf = (e: (typeof entries)[number]): Set<string> => {
    const urls = [e.source_url, ...(e.source_urls || []).map((s) => (typeof s === 'string' ? s : s?.url))];
    const out = new Set<string>();
    for (const u of urls) {
      const url = String(u || '');
      // A comment permalink — /feed/update/urn:li:activity:<PARENT>?commentUrn=…
      // — carries its PARENT post's id, not the commenter's. Reading it as the
      // entry's own source made three endorsements left under one post look like
      // duplicates of the entry that reshared that post (first run, 2026-11-06),
      // which is the same trap check_source_urls.py fell into on 2026-11-04.
      if (/commentUrn=/i.test(url)) continue;
      const id = activityId(url);
      if (id) out.add(id);
    }
    return out;
  };

  const ids = entries.map((e) => ({ file: e.file, ids: idsOf(e) }));
  const out: DuplicateGroup[] = [];

  for (const e of ids) {
    for (const id of e.ids) {
      const original = reshares.get(id);
      if (!original) continue;
      // The entry citing both the reshare and what it reshared is coherent, not
      // a duplicate — that is exactly how a reshare SHOULD be recorded.
      if (e.ids.has(original)) continue;
      const others = ids.filter((o) => o.file !== e.file && o.ids.has(original));
      for (const o of others) {
        out.push({ url: `activity:${id} reshares activity:${original}`, files: [o.file, e.file].sort() });
      }
    }
  }
  return out;
}
