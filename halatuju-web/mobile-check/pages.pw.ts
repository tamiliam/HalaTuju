/**
 * `npm run mobile-check` — every public page and every sandbox surface, at 360 and 390 px, in
 * English, Malay and Tamil, in a real (Chromium, phone-emulated) browser. One test per cell.
 *
 * Named `*.pw.ts`, not `*.spec.ts`: Jest's default pattern would pick up a `.spec.ts` and run it.
 *
 * ⚠ READ-ONLY, ENFORCED HERE RATHER THAN HOPED FOR. It never signs in and never submits:
 *   - every request that is not GET/HEAD/OPTIONS is aborted before it leaves the browser;
 *   - Supabase auth (`/auth/v1/`) is aborted — otherwise every visit would MINT AN ANONYMOUS USER
 *     on the real project (AuthProvider does that on mount), a hundred rows per run;
 *   - the Turnstile challenge is aborted, since nothing here needs a captcha token;
 *   - locally, API READS are proxied to the live API (GET/HEAD only — the write rule above runs
 *     first), so this branch's pages are drawn with real data. See targets.ts.
 * Pages are measured as an anonymous visitor whose sign-in failed quietly, which is how they
 * render for one.
 *
 * Each cell writes its numbers to `output/results/` (run.mjs reads them afterwards to print the
 * improvements and, with `--update`, rewrite the baseline) and a screenshot to
 * `output/screenshots/`. Both are gitignored.
 */
import * as fs from 'fs'
import * as path from 'path'
import { expect, test, type Page } from '@playwright/test'
import { measureBars, measurePage, type Measurement } from './measure'
import {
  APP_API, BASE, EXPECTED_LANG, LOCALE_KEY, LOCALES, PROXY_API, PUBLIC_BASE, RESULTS_DIR, SANDBOX_ON,
  SHOTS_DIR, WIDTHS, allTargets, cellKey, fileSafe, landedProblem, liveApi, publicTargets, readBaseline, sandboxSlugs, sandboxTargets, staleBaselineKeys, worseThan,
  type Locale, type Target,
} from './targets'

const BASELINE = readBaseline()
const PHONE_UA = 'Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) '
  + 'Chrome/120.0.0.0 Mobile Safari/537.36'

test.describe.configure({ mode: 'parallel' })

/**
 * Blocks writes and sign-ins, proxies the local app's API reads to the live API (targets.ts says
 * why), and returns a probe listing any API call that failed to answer.
 */
async function readOnly(page: Page): Promise<() => string[]> {
  const aborted = new Set<string>()
  const apiFailures: string[] = []
  const appApi = new URL(APP_API)
  const live = PROXY_API ? liveApi() : ''
  await page.route('**/*', async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const write = !['GET', 'HEAD', 'OPTIONS'].includes(req.method())
    if (write || url.pathname.startsWith('/auth/v1/') || url.hostname === 'challenges.cloudflare.com') {
      aborted.add(req.url())
      return route.abort()
    }
    if (PROXY_API && url.origin === appApi.origin && url.pathname.startsWith('/api/')) {
      const origin = req.headers().origin ?? new URL(page.url() || PUBLIC_BASE).origin
      const cors = {
        'access-control-allow-origin': origin,
        'access-control-allow-credentials': 'true',
        'access-control-allow-methods': 'GET, HEAD, OPTIONS',
        'access-control-allow-headers': req.headers()['access-control-request-headers'] ?? '*',
        vary: 'Origin',
      }
      if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers: cors })
      try {
        const response = await route.fetch({ url: `${live}${url.pathname}${url.search}` })
        // The body arrives decoded, so the encoding and length the live server sent no longer apply.
        const headers = { ...response.headers() }
        delete headers['content-encoding']
        delete headers['content-length']
        return route.fulfill({ response, headers: { ...headers, ...cors } })
      } catch (err) {
        aborted.add(req.url())
        apiFailures.push(`${req.method()} ${url.pathname} via ${live} — ${(err as Error).message}`)
        return route.abort()
      }
    }
    return route.continue()
  })
  page.on('requestfailed', (req) => {
    if (aborted.has(req.url())) return
    if (/\/api\/v1\//.test(req.url())) apiFailures.push(`${req.method()} ${req.url()} — ${req.failure()?.errorText}`)
  })
  // An API that ANSWERS with an error is no better than one that does not answer: the page is drawn
  // as its error or empty state, and `--update` would record that screen as the baseline. Seen for
  // proxied and direct calls alike (a fulfilled route still emits `response`).
  page.on('response', (res) => {
    if (/\/api\/v1\//.test(res.url()) && apiErrorStatus(res.status())) {
      apiFailures.push(`${res.request().method()} ${res.url()} — HTTP ${res.status()}`)
    }
  })
  return () => apiFailures
}

/**
 * Which API statuses refuse the cell. The visitor is ANONYMOUS (sign-in is blocked), so:
 *   - 401 and 403 are LEGITIMATE — a page may ask for signed-in data and quietly fall back, which
 *     is exactly how it looks to a stranger; that IS the screen to measure;
 *   - every other 4xx (400, 404, 409, 422, 429 …) means the data the page asked for did not come
 *     back — each `visit` URL names real data, so the page on screen is not the real one;
 *   - every 5xx is the API failing.
 */
function apiErrorStatus(status: number): boolean {
  if (status === 401 || status === 403) return false
  return status >= 400
}

/**
 * One step of a measurement, named: a timeout or failure says WHICH wait gave up (Mobile M1b — a
 * starved page used to fail with only "Timeout 30000ms exceeded" and no hint of the step).
 */
async function step<T>(name: string, run: () => Promise<T>): Promise<T> {
  try {
    return await run()
  } catch (err) {
    throw new Error(`mobile-check step "${name}" failed: ${String((err as Error).message).split(/\r?\n/)[0]}`)
  }
}

async function measureCell(page: Page, target: Target, locale: Locale): Promise<Measurement> {
  const apiFailures = await readOnly(page)
  await page.addInitScript(([key, value]) => {
    try { window.localStorage.setItem(key, value) } catch { /* storage blocked: the lang wait fails loudly */ }
  }, [LOCALE_KEY, locale])

  const response = await step('load the page', () => page.goto(target.url, { waitUntil: 'networkidle', timeout: 90_000 }))
  // TD-450 part b: the page the server finally answered with must not be an error page.
  if (response && response.status() >= 400) {
    throw new Error(`mobile-check: ${target.url} answered HTTP ${response.status()}, so the cell would measure an error page`)
  }
  // A redirect-only route is measured where it lands (targets.ts `finalPath`), never mid-redirect.
  await step(`land on ${target.finalPath}`,
    () => page.waitForURL((u) => u.pathname === target.finalPath, { timeout: 60_000 }))
  // ⚠ WAIT FOR THE WORDS, NOT THE LOAD EVENT. The server always sends English (it cannot read
  // localStorage); the chosen catalogue arrives after hydration and only then does `<html lang>`
  // change. A snapshot before that measures the English page in every column — the lesson from
  // the first live probe, where pre-hydration numbers looked fine and were not.
  // ⚠ `polling: 200` on EVERY wait, never the default: the default polls on requestAnimationFrame,
  // and a page whose main thread is starved (cold compiles, three workers) runs no frames — the
  // wait then times out without ever having looked.
  await step(`wait for <html lang="${EXPECTED_LANG[locale]}">`, () => page.waitForFunction(
    (lang) => document.documentElement.lang === lang, EXPECTED_LANG[locale], { timeout: 30_000, polling: 200 }))
  // ⚠ …AND FOR THE DATA. For English the wait above is VACUOUS — the server's HTML is already
  // `lang="en"` — and `networkidle` can fire before a client fetch has even started, so one run
  // measured /course/[id] as its "Loading course details…" spinner (0 targets instead of 32). So:
  // the app must have booted (`window.next` is set by Next's client at hydration), no spinner or
  // `aria-busy` box may be showing, and the DOM must have stopped changing for 800 ms.
  await step('wait for the app to boot', () =>
    page.waitForFunction(() => 'next' in window, null, { timeout: 30_000, polling: 200 }))
  await step('wait for the network to go quiet', () => page.waitForLoadState('networkidle', { timeout: 30_000 }))
  await step('wait for the page to settle', () => page.waitForFunction(() => {
    const w = window as unknown as { __mcSig?: string; __mcAt?: number }
    // Mid-navigation (a redirect such as /stpm/search → /search) there can be no <body> for a
    // moment; that is "not settled", never an error — a throw here ends the wait and fails the cell.
    if (!document.body) return false
    const busy =Array.from(document.querySelectorAll('.animate-spin, [aria-busy="true"]')).some((e) => {
      const r = e.getBoundingClientRect()
      return r.width > 0 && r.height > 0
    })
    const sig = `${document.body.innerHTML.length}:${document.getElementsByTagName('*').length}`
    const now = Date.now()
    if (busy || w.__mcSig !== sig) { w.__mcSig = sig; w.__mcAt = now; return false }
    return now - (w.__mcAt ?? now) > 800
  }, null, { timeout: 30_000, polling: 200 }))
  await page.evaluate(() => document.fonts.ready.then(() => undefined))
  await page.evaluate(() => new Promise<void>((r) => requestAnimationFrame(() => requestAnimationFrame(() => r()))))

  // TD-450 part b: after everything has settled, the page must still be the one asked for. The early
  // wait only proves it passed through `finalPath`; a late redirect (to /login, an error page) is
  // caught here, before it is measured and recorded as this target.
  const landed = landedProblem(page.url(), target)
  if (landed) throw new Error(`mobile-check: ${landed}, so this cell would measure a different page`)

  const failures = apiFailures()
  if (target.kind === 'public' && failures.length) {
    throw new Error('The API did not answer, or answered with an error, so this page was drawn without '
      + 'its data and measuring it '
      + 'would record a different screen. Is the live API reachable from this machine? (Locally its '
      + `reads are proxied there — see mobile-check/targets.ts.)\n  ${failures.slice(0, 3).join('\n  ')}`)
  }
  // On a sandbox surface, measure the surface (inside <main>) and any open dialog (a Sheet is
  // portalled to <body>, outside <main>) — never the sandbox's own picker chrome.
  return page.evaluate(measurePage, target.kind === 'sandbox' ? 'main, [role="dialog"]' : 'body')
}

const targets = [...publicTargets(), ...sandboxTargets()]

for (const target of targets) {
  for (const width of WIDTHS) {
    for (const locale of LOCALES) {
      const key = cellKey(target.id, width, locale)
      test(key, async ({ browser }) => {
        const context = await browser.newContext({
          viewport: { width, height: 800 },
          deviceScaleFactor: 2,
          isMobile: true,
          hasTouch: true,
          userAgent: PHONE_UA,
          colorScheme: 'light',
          locale: 'en-MY',
        })
        const page = await context.newPage()
        try {
          const m = await measureCell(page, target, locale)
          const file = fileSafe(key)
          fs.mkdirSync(RESULTS_DIR, { recursive: true })
          fs.mkdirSync(SHOTS_DIR, { recursive: true })
          // A public page: what the first screen shows. A sandbox surface: the whole surface — its
          // first screen is the sandbox's own picker, which tells the owner nothing.
          const shot = path.join(SHOTS_DIR, `${file}.png`)
          // An open dialog is shown as the phone shows it: the screen, not the surface beneath.
          const dialog = (await page.locator('[role="dialog"]').count()) > 0
          if (target.kind === 'sandbox' && !dialog) await page.locator('main').first().screenshot({ path: shot })
          else await page.screenshot({ path: shot })
          // Mobile M4b — hard rules, not ratchets: one bottom bar at a time, and nothing of the page
          // left under the fixed tab bar at its end. Measured after the screenshot (it scrolls).
          const bars = await page.evaluate(measureBars)
          fs.writeFileSync(path.join(RESULTS_DIR, `${file}.json`), JSON.stringify({ key, ...m, ...bars }, null, 2))
          expect(bars.bottomBars, `${key}: the tab bar and a page's own bar are drawn together (the swap rule)`)
            .toBeLessThanOrEqual(1)
          expect(bars.coveredByBar, `${key}: the page ends under the tab bar — ${bars.covered}`).toBe(0)

          const now = { overflow: m.overflow, smallInputs: m.smallInputs, smallTargets: m.smallTargets, spills: m.spills }
          const worse = worseThan(now, BASELINE.cells[key])
          const detail = [
            m.widest ? `widest: ${m.widest}` : '',
            ...m.smallInputExamples.map((e) => `small field: ${e}`),
            ...m.smallTargetExamples.map((e) => `small target: ${e}`),
            ...m.spillExamples.map((e) => `spill: ${e}`),
          ].filter(Boolean).join('\n  ')
          expect(worse, `${key} (${m.url}) is worse than the baseline:\n  ${worse.join('\n  ')}\n  ${detail}`)
            .toEqual([])
        } finally {
          await context.close()
        }
      })
    }
  }
}

// TD-450 part b: a baseline cell no target produces any more (a page removed or renamed) would stop being
// checked without a word. It needs no browser. Fix: remove the page's cells from baseline.json in the same
// commit as the change that removed the page (the one case the "never edit by hand" note allows).
test('the baseline holds no cell for a target that no longer exists', () => {
  const stale = staleBaselineKeys(Object.keys(BASELINE.cells), allTargets(), SANDBOX_ON)
  expect(stale, `baseline.json holds ${stale.length} cell(s) no target produces:\n  ${stale.join('\n  ')}`).toEqual([])
})

if (SANDBOX_ON) {
  test('the sandbox index links exactly the surfaces this check measures', async ({ page }) => {
    // The slug list is read from surfaces.tsx source (targets.ts says why). This is its
    // cross-check against the running app: a surface the reader missed would show up here.
    await page.goto(`${BASE}/sandbox`, { waitUntil: 'networkidle', timeout: 90_000 })
    const links = page.locator('main a[href^="/sandbox/"]')
    // `evaluateAll` does not wait: on a slow start the page still shows its loading state and reads 0 links
    // (TD-904). Wait for the first link, the real sign that the list is drawn.
    await expect(links.first(), 'the sandbox index never drew its list of links').toBeVisible({ timeout: 60_000 })
    const linked = await links
      .evaluateAll((as) => as.map((a) => (a.getAttribute('href') ?? '').replace('/sandbox/', '')))
    expect([...linked].sort()).toEqual([...sandboxSlugs()].sort())
  })
}

/**
 * A48: the theme and language segments stay INSIDE the menu. The signed-out phone menu draws the same
 * `DisplayControls` as the desktop account dropdown, so one run covers both: at the phone's own width,
 * then with the language row's parent squeezed to 256 px (the desktop AccountPanel: w-72 less mx-2 and
 * px-2). Before the fix "தமிழ்" ran past the right edge (nowrap + flex items that could not shrink).
 */
for (const locale of LOCALES) {
  test(`A48: the menu theme and language rows fit their box, at phone width and at 256 px (${locale})`, async ({ browser }) => {
    const context = await browser.newContext({ viewport: { width: 375, height: 800 }, userAgent: PHONE_UA, isMobile: true, hasTouch: true })
    try {
      const page = await context.newPage()
      await readOnly(page)
      await page.addInitScript(([key, value]) => {
        try { window.localStorage.setItem(key, value) } catch { /* ignore */ }
      }, [LOCALE_KEY, locale])
      // The sandbox surface that opens the signed-out phone menu on mount (`defaultMenuOpen`).
      await step('load the signed-out menu surface', () => page.goto(`${BASE}/sandbox/header-signed-out-menu`, { waitUntil: 'networkidle', timeout: 90_000 }))
      await step(`wait for <html lang="${EXPECTED_LANG[locale]}">`, () => page.waitForFunction(
        (lang) => document.documentElement.lang === lang, EXPECTED_LANG[locale], { timeout: 30_000, polling: 200 }))
      await step('wait for the phone menu', async () => {
        await page.locator('[role="radiogroup"]').first().waitFor({ timeout: 60_000 })
      })
      const measure = () => page.evaluate(() => Array.from(document.querySelectorAll('[role="radiogroup"]')).map((g) => {
        const box = g.getBoundingClientRect()
        return {
          label: g.getAttribute('aria-label') ?? '', scroll: g.scrollWidth, client: g.clientWidth, right: box.right,
          buttons: Array.from(g.querySelectorAll('button[role="radio"]')).map((b) => {
            const r = b.getBoundingClientRect()
            const lh = parseFloat(getComputedStyle(b).lineHeight) || 20
            const range = document.createRange()
            range.selectNodeContents(b)
            const textH = Array.from(range.getClientRects()).reduce((m, q) => Math.max(m, q.height), 0)
            return { text: b.textContent ?? '', right: r.right, height: r.height, textH, lh }
          }),
        }
      }))
      const check = (groups: Awaited<ReturnType<typeof measure>>, where: string) => {
        expect(groups.length, `${where}: theme and language radiogroups`).toBeGreaterThanOrEqual(2)
        for (const g of groups) {
          expect(g.scroll, `${where}: ${g.label} scrollWidth ${g.scroll} > clientWidth ${g.client}`).toBeLessThanOrEqual(g.client)
          for (const b of g.buttons) {
            expect(b.right, `${where}: "${b.text}" right ${b.right} past the box edge ${g.right}`).toBeLessThanOrEqual(g.right + 0.5)
            expect(b.height, `${where}: "${b.text}" is ${b.height} px tall`).toBeGreaterThanOrEqual(44)
            expect(b.textH, `${where}: "${b.text}" text is ${b.textH} px tall (line ${b.lh}) - it wrapped`).toBeLessThan(b.lh * 1.5)
          }
        }
      }
      check(await measure(), `phone 375 ${locale}`)
      await page.evaluate(() => {
        const groups = document.querySelectorAll('[role="radiogroup"]')
        for (const g of Array.from(groups)) (g.parentElement as HTMLElement).style.width = '256px'
      })
      const squeezed = await measure()
      console.log(`A48 widths at 256 (${locale}):`, JSON.stringify(squeezed.map((g) => ({ l: g.label, s: g.scroll, c: g.client }))))
      check(squeezed, `squeezed 256 ${locale}`)
    } finally {
      await context.close()
    }
  })
}
