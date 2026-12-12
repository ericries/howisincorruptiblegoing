import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    globals: true,
    include: ['tests/**/*.test.ts'],
    // The pre-commit hook runs this suite. On 2026-12-10..12, with load
    // averages over 100 from other apps, tests that take milliseconds timed
    // out against the 5s default and blocked three commits that were fine.
    // A hung test still fails; a starved one no longer does.
    testTimeout: 30_000,
    hookTimeout: 30_000,
  },
});
