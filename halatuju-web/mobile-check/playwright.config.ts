/**
 * Playwright config for `npm run mobile-check` (Mobile M0). Run it through `npm run mobile-check`,
 * not `npx playwright test` directly: `run.mjs` clears the old results first and reads them after.
 *
 * ⚠ LOCAL ONLY, NOT IN CLOUD BUILD. A full run is ~200 browser visits; inside the deploy gate it
 * would cost build minutes on every push. It runs on the dev box before a UI change is pushed
 * (the sprint-close and small-change workflows say so), and the Jest static guards — which DO run
 * in the gate — hold the line between runs.
 *
 * When MOBILE_BASE is local (the default), Playwright starts `next dev` on that port with the
 * design sandbox on (never another server already on that port, unless MOBILE_REUSE_SERVER=1 —
 * see the note at `reuseExistingServer`). ⚠ `next dev` writes `.next/`:
 * do not run `next build` in this folder while it is up, and stop a second `next dev` in the same
 * folder first — two servers sharing `.next/` corrupt each other's output.
 */
import * as fs from 'fs'
import * as path from 'path'
import { defineConfig } from '@playwright/test'
import { BASE, isLocal, OUTPUT_DIR, WEB_ROOT } from './targets'
import { dummySupabaseEnv } from './supabaseEnv'

// The files `next dev` loads. Existence is checked, the files are never opened.
const DEV_ENV_FILES = ['.env.development.local', '.env.local', '.env.development', '.env']

const port = new URL(BASE).port || '80'

export default defineConfig({
  testDir: __dirname,
  testMatch: /.*\.pw\.ts$/,
  // Every page visited once, serially, before measuring: cold `next dev` compiles happen there,
  // not inside a measured cell's timeouts (warmup.ts).
  globalSetup: path.join(__dirname, 'warmup.ts'),
  outputDir: path.join(OUTPUT_DIR, 'test-results'),
  // The first visit to each route makes `next dev` compile it, which can take a while. ⚠ Kept ABOVE
  // the sum of a cell's own step timeouts (pages.pw.ts: 90 + 60 + 30 × 4 = 270 s worst case), so a
  // hang is reported by the STEP that gave up, never as a bare "Test timeout" (Mobile M1b part 2:
  // one /admin/login cell hung on an untimed networkidle wait and said only that).
  timeout: 300_000,
  fullyParallel: true,
  workers: Number(process.env.MOBILE_WORKERS || 3),
  retries: 0,
  reporter: [['list']],
  use: { browserName: 'chromium', trace: 'off' },
  webServer: isLocal(BASE)
    ? {
      command: `npx next dev -p ${port}`,
      cwd: WEB_ROOT,
      url: `${BASE}/sandbox`,
      // ⚠ NOT reused by default. Port 3100 is fixed and other sessions run `next dev` from OTHER
      // checkouts; reusing whatever answers there would silently measure someone else's branch. If
      // the port is busy, Playwright stops with "port already used" — free it, or, when you know the
      // server on it is THIS worktree's (sandbox on), opt in with MOBILE_REUSE_SERVER=1.
      reuseExistingServer: process.env.MOBILE_REUSE_SERVER === '1',
      timeout: 240_000,
      // Existence of ANY dev env file only, never read (supabaseEnv.ts says why the dummies are guarded).
      env: { NEXT_PUBLIC_SANDBOX: '1', ...dummySupabaseEnv(process.env, DEV_ENV_FILES.some((f) => fs.existsSync(path.join(WEB_ROOT, f)))) },
      stdout: 'ignore',
      stderr: 'pipe',
    }
    : undefined,
})
