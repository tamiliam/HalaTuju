/**
 * What `npm run mobile-check` measures, and where — the matrix and the settings in one place.
 *
 * Read by the Playwright config and the spec. Nothing here touches a browser.
 *
 *   MOBILE_BASE         the site to measure. Default http://localhost:3100, where the config starts
 *                       `next dev` with the design sandbox switched on. A remote base (for example
 *                       https://halatuju.xyz) measures the public pages only — the sandbox does not
 *                       exist in a production build.
 *   MOBILE_PUBLIC_BASE  optional: measure the PUBLIC pages from here instead — the "measure the live
 *                       site" mode (https://halatuju.xyz), for checking a deploy AFTER it lands. It
 *                       measures production, not this branch, so it can never stand in for the
 *                       default run before a push.
 *
 * ⚠ THE DEFAULT RUN MEASURES THIS BRANCH, WITH LIVE DATA. Locally the app calls its API at
 * `APP_API` (`NEXT_PUBLIC_API_URL`, normally localhost:8000), which is usually not running — and the live API
 * refuses a localhost origin (no CORS header). So the spec PROXIES: each GET/HEAD the page sends to
 * `APP_API/api/…` is fetched from `LIVE_API` by Playwright's own request client (not bound by CORS)
 * and handed back with an `access-control-allow-origin` for the page; preflights are answered too.
 * Writes are still aborted before they leave. The page is this branch's code over production's
 * read-only data — the same data the live site shows. If an API call fails or answers with an error
 * status (`apiErrorStatus` in pages.pw.ts: 401/403 are fine for an anonymous visitor), the spec refuses to
 * record the cell rather than measure a page drawn without its data.
 *   MOBILE_ONLY         optional: a comma list of target ids or paths (`/about,/contact`). Limits BOTH the
 *                       warm-up and the measured cells to those targets, for a short run. An entry that
 *                       names no target stops the run (never a silent run of 0 cells). Unset = every
 *                       target, exactly as before. Meant for checking the tool itself; `--update` from a
 *                       limited run only touches the cells it measured. The stale-baseline test always
 *                       judges the FULL target list.
 *   MOBILE_UPDATE=1     rewrite the baseline after the run (`npm run mobile-check -- --update`).
 *   MOBILE_ALLOW_WORSE=1  let that rewrite RAISE numbers. See run.mjs for why it exists.
 */
import * as fs from 'fs'
import * as path from 'path'
import { MOBILE_CLASS } from '../src/lib/mobileClass'

export const WEB_ROOT = path.resolve(__dirname, '..')
export const OUTPUT_DIR = path.join(__dirname, 'output')
export const RESULTS_DIR = path.join(OUTPUT_DIR, 'results')
export const SHOTS_DIR = path.join(OUTPUT_DIR, 'screenshots')
export const BASELINE_PATH = path.join(__dirname, 'baseline.json')

export const BASE = (process.env.MOBILE_BASE || 'http://localhost:3100').replace(/\/$/, '')
export const PUBLIC_BASE = (process.env.MOBILE_PUBLIC_BASE || BASE).replace(/\/$/, '')

export function isLocal(base: string): boolean {
  return /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(base)
}

/** The sandbox only exists on a local dev server started with NEXT_PUBLIC_SANDBOX=1. */
export const SANDBOX_ON = isLocal(BASE)

/**
 * The API the LOCAL app calls: `NEXT_PUBLIC_API_URL` from the process environment, else next.config.js's
 * own default. This tool opens no env file (TD-NEW-mobile-check-envfileapi-reads-env): `next dev` is
 * started by the config with this same process env, so both sides read the same value. To point the
 * app elsewhere, set the variable in the shell for the run.
 * It is taken from the shell environment for the run, not from .env.local.
 */
export const APP_API = (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000').replace(/\/$/, '')

/**
 * The live API, a non-secret constant (a public service URL). It must equal the Dockerfile's
 * `ARG API_URL` default, which is what Cloud Build actually bakes in; if the two disagree, or the
 * Dockerfile has none, the check stops rather than pick one. Change both together.
 */
export const LIVE_API = 'https://halatuju-api-90344691621.asia-southeast1.run.app'

export function liveApi(): string {
  const docker = (fs.readFileSync(path.join(WEB_ROOT, 'Dockerfile'), 'utf8')
    .match(/^ARG API_URL=(\S+)$/m) ?? [])[1]?.replace(/\/$/, '')
  if (!docker || LIVE_API !== docker) {
    throw new Error(`mobile-check: cannot settle the live API - targets.ts says ${LIVE_API}, `
      + `the Dockerfile's ARG API_URL says ${docker ?? 'nothing'}. They must exist and agree.`)
  }
  return LIVE_API
}

/** Proxy the local app's API calls to the live API (see the header): only when pages are local. */
export const PROXY_API = isLocal(PUBLIC_BASE)

/**
 * 360 is the narrowest phone in the standard (small Android); 390 is today's iPhone. 375 and 430
 * are in the standard too; two widths keep a full run short, and 360 is the harder of the four.
 */
export const WIDTHS = [360, 390] as const
export const LOCALES = ['en', 'ms', 'ta'] as const
export type Locale = (typeof LOCALES)[number]

/** What `<html lang>` reads once each catalogue is committed (`src/components/HtmlLang.tsx`). */
export const EXPECTED_LANG: Record<Locale, string> = { en: 'en', ms: 'ms-MY', ta: 'ta' }

/** The localStorage key the app reads its language from (`src/lib/storage.ts` KEY_LOCALE). */
export const LOCALE_KEY = 'halatuju_locale'

export interface Target {
  /** The baseline key's first part: a route from mobileClass.ts, or `sandbox:<slug>`. */
  id: string
  url: string
  kind: 'public' | 'sandbox'
  /**
   * The path the page must END on before it is measured. For a redirect-only route (mobileClass
   * `redirect`) that is where it sends the visitor: `/login` is measured as `/`, never as the empty
   * page it draws for a moment first (Mobile M1a — under load one run measured `/login` mid-redirect,
   * recorded 0 targets, and the ratchet then demanded 0 of the real page).
   */
  finalPath: string
}

/** Every route with a `visit` URL in mobileClass.ts — the pages a stranger can open. */
export function allPublicTargets(): Target[] {
  return Object.entries(MOBILE_CLASS)
    .filter(([, e]) => e.visit)
    .flatMap(([route, e]) => [
      {
        id: route, url: `${PUBLIC_BASE}${e.visit}`, kind: 'public' as const,
        finalPath: (e.redirect ?? e.visit ?? route).split('?')[0],
      },
      // Another screen of the same route (Mobile M3): its own baseline id, `<route>=<url>`.
      ...(e.alsoVisit ?? []).map((url) => ({
        id: `${route}=${url}`, url: `${PUBLIC_BASE}${url}`, kind: 'public' as const, finalPath: url.split('?')[0],
      })),
    ])
}

/**
 * The sandbox slugs, read from `src/sandbox/surfaces.tsx` (and the lists it spreads in) so they are never copied by
 * hand. That module mounts real React screens and cannot be imported into Node, so its source is
 * read instead: every `slug: '…'` at the indentation of a SURFACES entry. Two cross-checks keep
 * the reading honest — one `render:` per slug in the array, and (in the spec) the sandbox index
 * page linking exactly these slugs.
 */
/**
 * The modules holding surface lists: `SURFACES` itself and the lists it spreads in (kept apart
 * because surfaces.tsx is on the oversize ledger). Each is read the same way — every
 * `export const …SURFACES: Surface[] = [` block, up to its closing `]` at column 0.
 */
const SURFACE_FILES = ['surfaces.tsx', 'sheetSurfaces.tsx', 'headerSurfaces.tsx', 'discoverySurfaces.tsx',
  'scholarshipM4Surfaces.tsx', 'studentM4bSurfaces.tsx', 'studentM4cSurfaces.tsx',
  'sponsorM5Surfaces.tsx', 'adminM6Surfaces.tsx', 'cockpitM6bSurfaces.tsx',
  'adminM7Surfaces.tsx', 'm8Surfaces.tsx', 'consoleM8Surfaces.tsx']

export function sandboxSlugs(): string[] {
  const slugs: string[] = []
  let renders = 0
  for (const file of SURFACE_FILES) {
    const src = fs.readFileSync(path.join(WEB_ROOT, 'src', 'sandbox', file), 'utf8').replace(/\r\n?/g, '\n')
    const start = src.search(/export const [A-Z_]*SURFACES: Surface\[\] = \[/)
    const end = src.indexOf('\n]\n', start)
    if (start === -1 || end === -1) throw new Error(`mobile-check: no surface list found in ${file}`)
    const block = src.slice(start, end)
    slugs.push(...Array.from(block.matchAll(/^ {4}slug: '([^']+)'/gm), (m) => m[1]))
    renders += (block.match(/^ {4}render: /gm) ?? []).length
  }
  if (slugs.length < 15 || slugs.length !== renders) {
    throw new Error(`mobile-check: read ${slugs.length} slugs and ${renders} renders from the surface `
      + 'lists; the reader no longer matches how they are written — fix sandboxSlugs()')
  }
  return slugs
}

export function allSandboxTargets(): Target[] {
  if (!SANDBOX_ON) return []
  return sandboxSlugs().map((slug) => ({
    id: `sandbox:${slug}`, url: `${BASE}/sandbox/${slug}`, kind: 'sandbox' as const, finalPath: `/sandbox/${slug}`,
  }))
}

export const cellKey = (id: string, width: number, locale: Locale) => `${id} @${width} ${locale}`

/** A cell key as a file name: no slashes, brackets or spaces; the home page reads as `home`. */
export const fileSafe = (key: string) => key.replace(/^\/ /, 'home ')
  .replace(/[^\w@.-]+/g, '_').replace(/^_+|_+$/g, '')

/** The four numbers the ratchet holds, per cell. `spills` arrived in the Mobile M8 follow-up: a baseline
 *  cell written before it has none, and is then held to zero spills (see `worseThan`). */
export interface Numbers {
  overflow: number
  smallInputs: number
  smallTargets: number
  spills?: number
}

export interface Baseline {
  _how_this_works?: string
  measured?: Record<string, string>
  cells: Record<string, Numbers>
}

export function readBaseline(): Baseline {
  if (!fs.existsSync(BASELINE_PATH)) return { cells: {} }
  return JSON.parse(fs.readFileSync(BASELINE_PATH, 'utf8')) as Baseline
}

/**
 * Overflow is a pixel count that can wobble by a pixel or two with font rendering, so growth
 * inside this slack is not "worse". Appearing where the baseline had none always is.
 */
export const OVERFLOW_SLACK_PX = 8

/** Why a cell is worse than its baseline, or [] if it is not. A cell with no baseline is held
 *  to zero sideways scroll, zero small fields and zero spills; its tap targets are recorded, not judged.
 *  A baseline cell with no `spills` yet (written before the metric) is held to zero spills too. */
export function worseThan(now: Numbers, base: Numbers | undefined): string[] {
  const out: string[] = []
  const spills = now.spills ?? 0
  if (!base) {
    if (now.overflow > 0) out.push(`new cell scrolls sideways by ${now.overflow}px (must be 0)`)
    if (now.smallInputs > 0) out.push(`new cell has ${now.smallInputs} text field(s) under 16px (must be 0)`)
    if (spills > 0) out.push(`new cell has ${spills} spill(s) out of their box (must be 0)`)
    return out
  }
  if (spills > (base.spills ?? 0)) out.push(`spills out of their box ${base.spills ?? 0} → ${spills}`)
  if (base.overflow === 0 && now.overflow > 0) out.push(`now scrolls sideways by ${now.overflow}px (baseline 0)`)
  if (base.overflow > 0 && now.overflow > base.overflow + OVERFLOW_SLACK_PX) {
    out.push(`sideways scroll grew ${base.overflow}px → ${now.overflow}px`)
  }
  if (now.smallInputs > base.smallInputs) out.push(`small text fields ${base.smallInputs} → ${now.smallInputs}`)
  if (now.smallTargets > base.smallTargets) out.push(`small tap targets ${base.smallTargets} → ${now.smallTargets}`)
  return out
}

/**
 * TD-450 part b. Why a cell's landed page is not the page its target asked for, or null if it is.
 * `finalPath` is where the target must END (a redirect-only route ends on its destination); the
 * origin must be the target's own too, so a bounce to another host cannot pass. The query and hash
 * are not compared. Called after the page has settled, so a redirect that fires late (a client-side
 * push to /login or an error page) is caught here, not measured as if it were the page.
 */
export function landedProblem(landed: string, target: Pick<Target, 'url' | 'finalPath'>): string | null {
  let got: URL
  let want: URL
  try {
    got = new URL(landed)
    want = new URL(target.url)
  } catch {
    return `the landed address "${landed}" could not be read`
  }
  if (got.origin !== want.origin) return `asked for ${want.origin}${target.finalPath} but landed on ${got.origin}${got.pathname}`
  if (got.pathname !== target.finalPath) return `asked for ${target.finalPath} but landed on ${got.pathname}`
  return null
}

/**
 * TD-450 batch 18. Why a page cannot be measured because Next fell back to its error shell
 * (`<html id="__next_error__">`, no `lang`), or null if it did not. `htmlId` is the `<html>` element's id.
 * The usual cause is a client crash on mount, so the page errors are named too.
 */
export function errorShellProblem(htmlId: string | null | undefined, url: string, pageErrors: string[] = []): string | null {
  if (htmlId !== '__next_error__') return null
  const why = pageErrors.length > 0 ? ` Page error(s): ${pageErrors.join(' | ')}` : ' No page error was captured.'
  return `mobile-check: ${url} rendered Next's error shell (html#__next_error__, no lang), so no cell could be measured.${why}`
}

/** Every baseline key a full run can measure: each target at each width and language. */
export function currentCellKeys(targets: Pick<Target, 'id'>[]): string[] {
  return targets.flatMap((t) => WIDTHS.flatMap((w) => LOCALES.map((l) => cellKey(t.id, w, l))))
}

/**
 * TD-450 part b. Baseline cells that no current target produces: a removed or renamed page leaves
 * its cell behind and it silently stops being checked. A sandbox cell is only judged when the
 * sandbox is on (a live-site run has no sandbox targets, and `--update` keeps those cells on purpose).
 */
export function staleBaselineKeys(baselineKeys: string[], targets: Pick<Target, 'id'>[], sandboxOn: boolean): string[] {
  const current = new Set(currentCellKeys(targets))
  return baselineKeys.filter((k) => (sandboxOn || !k.startsWith('sandbox:')) && !current.has(k)).sort()
}

/**
 * `MOBILE_ONLY`: the targets named by a comma list of ids or paths, in their usual order. Unset or
 * blank returns `all` untouched. An entry matching no target throws. Matching is by id or END path,
 * so MOBILE_ONLY=/ also picks /login (it ends on /) and /search also picks /stpm/search.
 */
export function selectTargets(all: Target[], only: string | undefined): Target[] {
  const wanted = (only ?? '').split(',').map((e) => e.trim()).filter(Boolean)
  if (wanted.length === 0) return all
  const unknown = wanted.filter((w) => !all.some((t) => t.id === w || t.finalPath === w))
  if (unknown.length) {
    throw new Error(`mobile-check: MOBILE_ONLY names no target for: ${unknown.join(', ')}`)
  }
  return all.filter((t) => wanted.some((w) => t.id === w || t.finalPath === w))
}

/** Every target a full run measures: public pages first, then sandbox surfaces. */
export function allTargets(): Target[] {
  return [...allPublicTargets(), ...allSandboxTargets()]
}

function limited(): Target[] {
  return selectTargets(allTargets(), process.env.MOBILE_ONLY)
}

/** The public targets this run measures (all of them unless MOBILE_ONLY limits it). */
export function publicTargets(): Target[] {
  return limited().filter((t) => t.kind === 'public')
}

/** The sandbox targets this run measures (all of them unless MOBILE_ONLY limits it). */
export function sandboxTargets(): Target[] {
  return limited().filter((t) => t.kind === 'sandbox')
}

/** TD-1090: one progress line per page and language of the warm-up, so a hung run looks different from a slow one. */
export function warmLine(locale: Locale, index: number, total: number, pathName: string, ms: number): string {
  return `warm ${locale} ${index}/${total} ${pathName} ${Math.round(ms / 1000)} s`
}
