/**
 * Playwright `globalSetup` for `npm run mobile-check` (Mobile M1b): visit every page ONCE PER
 * LANGUAGE, one at a time, before anything is measured.
 *
 * WHY. `next dev` compiles a route the first time it is asked for. With three workers asking for
 * three cold routes at once on a busy machine, the compiles starve the pages' main threads and a
 * cell could time out waiting for `<html lang>` — with no page snapshot to say why (reported by the
 * Profiles session, 2026-10-31). Visiting each URL serially first pays every compile up front; the
 * measured visits then hit warm routes. Nothing is measured or recorded here.
 *
 * WHY EVERY LANGUAGE (TD-889, 2026-12-03). Malay and Tamil arrive as lazy message slices
 * (`src/lib/messageChunks.ts`), and `next dev` compiles a slice the first time a page asks for it.
 * A warm-up in English alone left every ms/ta slice cold, so those compiles ran INSIDE the measured
 * cells and 76 ms/ta cells timed out on the network-idle wait. So: one pass in English (the routes),
 * then one pass each in Malay and Tamil with the language set the same way the measured cell sets
 * it (`pages.pw.ts` measureCell), waiting until the words have arrived and the network is quiet.
 *
 * Read-only like the spec: every non-GET request, Supabase auth and Turnstile are aborted. A page
 * that fails to load here is not an error (but one that renders Next's error shell stops the run) — the measured visit will report it properly.
 * Only a LOCAL base is warmed: a deployed site has nothing to compile.
 */
import { chromium, type Browser } from '@playwright/test'
import {
  BASE, errorShellProblem, EXPECTED_LANG, isLocal, LOCALE_KEY, LOCALES, publicTargets, PUBLIC_BASE, sandboxTargets, warmLine,
  type Locale,
} from './targets'

/** One serial pass over every URL in one language. English is the app's default: nothing is set. */
async function warmIn(browser: Browser, urls: string[], locale: Locale): Promise<string | null> {
  // A context of its own: localStorage is kept per context, so one language never leaks into the next.
  const context = await browser.newContext()
  const page = await context.newPage()
  let pageErrors: string[] = []
  page.on('pageerror', (e) => { pageErrors.push(e.message) })
  await page.route('**/*', (route) => {
    const req = route.request()
    const url = new URL(req.url())
    if (!['GET', 'HEAD', 'OPTIONS'].includes(req.method()) || url.pathname.startsWith('/auth/v1/')
      || url.hostname === 'challenges.cloudflare.com') return route.abort()
    return route.continue()
  })
  if (locale !== 'en') {
    await page.addInitScript(([key, value]) => {
      try { window.localStorage.setItem(key, value) } catch { /* storage blocked: the measured visit reports it */ }
    }, [LOCALE_KEY, locale])
  }
  let problem: string | null = null
  for (const [index, url] of urls.entries()) {
    const pageStarted = Date.now()
    try {
      const navigation = page.goto(url, { waitUntil: 'load', timeout: 180_000 })
      // Cleared before the new document can report anything; a late error from the previous document
      // can still slip in, which only affects the message wording.
      pageErrors = []
      await navigation
      if (locale !== 'en') {
        // The slices are asked for after hydration, so "load" is too early: wait for the words
        // (`<html lang>` changes when the catalogue is committed), then for the network to go quiet.
        await page.waitForFunction(
          (lang) => document.documentElement.lang === lang, EXPECTED_LANG[locale], { timeout: 90_000, polling: 200 })
        await page.waitForLoadState('networkidle', { timeout: 60_000 })
      } else if (index === 0) {
        // The AuthProvider's crash (no Supabase env) lands in a useEffect AFTER hydration, so the
        // error-shell check straight after "load" would miss it. One quiet-network wait on the first
        // address is enough: every page shares the same provider.
        await page.waitForLoadState('networkidle', { timeout: 30_000 }).catch(() => { /* best effort */ })
      }
    } catch {
      // The measured visit reports a page that will not load; warming it is best effort.
    }
    // TD-1090: one line per page and language, so a hung run no longer looks like a working one.
    console.log(warmLine(locale, index + 1, urls.length, new URL(url).pathname, Date.now() - pageStarted))
    // TD-450 batch 18: a page that fell to Next's error shell (a client crash, e.g. no Supabase env)
    // cannot be measured and would only fail every cell 30 s later. Stop here, with the reason.
    // (A timeout above lands here too: the error shell has no lang, so the ms/ta wait never ends.)
    const htmlId = await page.evaluate(() => document.documentElement.id).catch(() => null)
    problem = errorShellProblem(htmlId, url, pageErrors)
    if (problem) break
  }
  await context.close()
  return problem
}

export default async function warmUp(): Promise<void> {
  const urls = [
    ...(isLocal(PUBLIC_BASE) ? publicTargets().map((t) => t.url) : []),
    ...(isLocal(BASE) ? sandboxTargets().map((t) => t.url) : []),
  ]
  if (urls.length === 0) return
  const started = Date.now()
  const browser = await chromium.launch()
  // English first: it compiles every route. Then Malay and Tamil compile their message slices.
  for (const locale of LOCALES) {
    const problem = await warmIn(browser, urls, locale)
    if (problem) {
      await browser.close()
      throw new Error(problem)
    }
  }
  await browser.close()
  console.log(`mobile-check: warmed ${urls.length} page(s) in ${LOCALES.length} languages in ${Math.round((Date.now() - started) / 1000)} s`)
}
