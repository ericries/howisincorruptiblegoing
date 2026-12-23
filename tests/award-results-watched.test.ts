import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';

// 2026-12-17: Non-Obvious named Incorruptible its Most Important Book of the Year
// on the page we had cited for the longlist, and nothing noticed for six days.
// Every longlist or shortlist placement must have a result watch in
// data/list-watch.json, so the page is re-read until the result is in. A later
// entry citing the same page (the result itself) retires the watch.
const ROOT = path.resolve(__dirname, '..');
const ENTRIES = path.join(ROOT, 'content', 'entries');
const norm = (u: string) => u.replace(/^https?:\/\/(www\.)?/, '').replace(/[?#].*$/, '').replace(/\/+$/, '').toLowerCase();

describe('award placements', () => {
  it('every longlist or shortlist entry has a result watch until its result ships', () => {
    const cfg = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'list-watch.json'), 'utf-8'));
    const watched = new Set((cfg.results ?? []).map((r: { url: string }) => norm(r.url)));
    const entries = fs.readdirSync(ENTRIES).filter((f) => f.endsWith('.json'))
      .map((f) => JSON.parse(fs.readFileSync(path.join(ENTRIES, f), 'utf-8')));
    const byUrl = new Map<string, number>();
    for (const e of entries) byUrl.set(norm(e.source_url ?? ''), (byUrl.get(norm(e.source_url ?? '')) ?? 0) + 1);
    const stage = /\b(longlist|shortlist|finalist)\b/i;
    const unwatched = entries
      .filter((e) => e.type === 'milestone' && (stage.test(e.title ?? '') || stage.test(e.type_metadata?.award_label ?? '')))
      .filter((e) => (byUrl.get(norm(e.source_url)) ?? 0) < 2)
      .filter((e) => !watched.has(norm(e.source_url)))
      .map((e) => e.id);
    expect(unwatched).toEqual([]);
  });
});
