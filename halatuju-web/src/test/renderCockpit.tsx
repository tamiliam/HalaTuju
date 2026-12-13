/**
 * THE COCKPIT RENDER HARNESS — mounts the REAL `view.tsx` for a given role and stage.
 *
 * ⚠ **A TEST FILE MUST NOT IMPORT `view.tsx` ITSELF — mount it through `renderCockpit`.** The
 * four `jest.mock` calls below are hoisted above the imports of THIS module, so the page loads
 * with the mocks in place. A test file that imported the page directly, ahead of this module,
 * would give it the REAL `admin-api` and every mock here would be decoration. `renderCockpit`
 * refuses to run if the registry did not take, so that mistake fails loudly rather than quietly
 * testing nothing.
 *
 * What is mocked, and why each one:
 *   * `@/lib/admin-api`  — automocked. No network. The detail fetch resolves to the fixture and
 *     every other call the screen makes ON MOUNT resolves to a sane empty value, so an
 *     unprimed call can never leave an unhandled rejection behind.
 *   * `@/lib/i18n`       — `t` echoes its key (the house pattern: `admin/spending/page.test.tsx`,
 *     `AppShell.test.tsx`, `ScholarshipDocuments.test.tsx`). Assertions read against i18n KEYS,
 *     so a copy change never breaks a cockpit test, and a key that does not resolve is caught by
 *     `src/messages/__tests__/namespaces-i18n.test.ts` instead.
 *   * `@/lib/admin-auth-context` — the signed-in officer: role + token.
 *   * `next/navigation` — `useParams()` supplies the route id; the page reads it directly.
 *
 * ⚠ **ZERO `console.error`.** A React warning (a bad key, an update outside `act`, a prop type)
 * is a defect the suite would otherwise swallow, and the cockpit is exactly where one hides.
 * `renderCockpit` installs a spy and `expectNoConsoleErrors()` — wired into an `afterEach` by
 * `installCockpitConsoleGuard()` — fails the test that produced one.
 */
import { act, render, screen, type RenderResult } from '@testing-library/react'
import type { JSXElementConstructor, ReactNode } from 'react'

import { AdminScholarshipDetailView } from '@/app/admin/scholarship/[id]/view'
import type { AdminRoleName } from '@/lib/navigation'
import * as adminApi from '@/lib/admin-api'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { buildApplicationDetail, type BuildOptions, type Stage } from '@/test/adminApplicationDetail'
import { servedPageKeys, servedPermissions } from '@/test/staffPresets'

jest.mock('@/lib/admin-api')
// `tOr` reads the key as present (the echo `t` would otherwise send every `tOr` to its fallback),
// so cockpit assertions keep reading i18n KEYS (#90 P2d1: the card rows word server codes with it).
jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (k: string) => k, locale: 'en' }),
  tOr: (t: (k: string) => string, k: string) => t(k),
}))
jest.mock('@/lib/admin-auth-context', () => ({
  useAdminAuth: () => (jest.requireMock('@/lib/admin-auth-context') as {
    __cockpitAuth: { token: string | null; role: Record<string, unknown> | null }
  }).__cockpitAuth,
}))
jest.mock('next/navigation', () => ({
  useParams: () => ({ id: '7' }),
  // One shared `push` so a test can see where the page navigated (`cockpitRouterPush`).
  __push: jest.fn(),
  useRouter: () => ({
    push: (jest.requireMock('next/navigation') as { __push: jest.Mock }).__push,
    replace: jest.fn(), refresh: jest.fn(),
  }),
  usePathname: () => '/admin/scholarship/7',
}))

const api = adminApi as jest.Mocked<typeof adminApi>

/** The `router.push` every cockpit render shares; cleared by the test that reads it. */
export const cockpitRouterPush = (jest.requireMock('next/navigation') as { __push: jest.Mock }).__push

/** The mocked auth module's mutable cell — `useAdminAuth` above reads it on every render, so a
 *  test may change role between mounts without re-mocking anything. */
const authModule = jest.requireMock('@/lib/admin-auth-context') as {
  __cockpitAuth: { token: string | null; role: Record<string, unknown> | null }
}
authModule.__cockpitAuth = { token: 'test-token', role: null }

/** The reviewer the fixture assigns cases to (`assigned_to_id: 42`). A role given this id is the
 *  admin who HOLDS the case, which is what `canWrite` and the self-QC guard both turn on. */
export const ASSIGNED_ADMIN_ID = 42

export interface CockpitAuth {
  role: AdminRoleName
  /** The signed-in admin's own id. Defaults to `ASSIGNED_ADMIN_ID` for a reviewer/admin (so they
   *  hold the case and may write) and to a DIFFERENT id for qc/org_admin (so the two-person
   *  control is not self-tripped). */
  adminId?: number | null
  token?: string | null
  /** The served permission list (#39). Defaults to the role's PRESET, as `/admin/role/` serves it;
   *  pass a list to mount a person with a saved CUSTOM set. */
  permissions?: string[]
  /** The served `page_keys` (the doors the page reads). Defaults to the role's preset; pass the preset plus
   *  a key to mount a team member GRANTED it, as `GET /admin/role/` serves them (TD-851). */
  pageKeys?: string[]
}

/** The id a QC or org_admin signs in as by default — deliberately NOT the assignee's, because a
 *  `qc` who reviewed the case may not QC it (the cockpit hides the panel; the backend refuses). */
export const OTHER_ADMIN_ID = 43

function authFor({ role, adminId, token = 'test-token', permissions, pageKeys }: CockpitAuth) {
  const own = adminId !== undefined
    ? adminId
    : (role === 'reviewer' || role === 'admin' ? ASSIGNED_ADMIN_ID : OTHER_ADMIN_ID)
  return {
    token,
    role: {
      is_admin: true,
      is_super_admin: role === 'super',
      role,
      permissions: permissions ?? servedPermissions(role),
      page_keys: pageKeys ?? servedPageKeys(role),   // M3c: the cockpit reads the server's doors
      admin_id: own,
      admin_name: 'Test Officer 04',
      org_name: 'Test Organisation',
      owning_org_id: 11,
      owning_org_name: 'Test Organisation',
      reviewer_profile_complete: true,
    },
  }
}

/** POST-AWARD-CUT: the write flags the server serves (`views_admin.base.served_write_flags`); access S1 adds
 *  the QC door (`can_qc`) and the pre-award close door (`can_close_pre_award`). */
type WriteFlags = Partial<Pick<AdminScholarshipDetail,
  'can_write' | 'can_cancel_decline' | 'can_tranche' | 'can_qc' | 'can_close_pre_award' | 'can_reopen_decision' | 'can_grant_uploads'>>
const ALL_WRITES: WriteFlags = { can_write: true, can_cancel_decline: true, can_tranche: true }

/**
 * Every admin-api call the cockpit makes ON MOUNT, primed with a sane empty answer.
 *
 * ⚠ The automock returns `undefined`, and `undefined.then` is a TypeError inside a `useEffect` —
 * which React reports as an error on a background microtask, not as a failed assertion. Priming
 * all four is what keeps an unprimed call from becoming a mystery.
 */
export function primeCockpitApi(app: AdminScholarshipDetail): void {
  api.getScholarshipApplication.mockResolvedValue(app)
  api.getAssignableAdmins.mockResolvedValue({ admins: [
    { id: ASSIGNED_ADMIN_ID, name: 'Test Reviewer 01', role: 'reviewer',
      email: 'reviewer@example.test', languages: ['en'], corrections: 0, paused: false,
      gifts: [] },
    { id: OTHER_ADMIN_ID, name: 'Test Reviewer 05', role: 'reviewer',
      email: 'reviewer05@example.test', languages: ['en'], corrections: 0, paused: false,
      gifts: [] },
  ] })
  api.getVerdictCaseSummary.mockResolvedValue({ enabled: false })
  api.getWitnessChoices.mockResolvedValue({ sources: [] })   // P1 (TD-967): the Witness card's own choices
  // Request #55: the notes card's own fetch. No notes, nothing to add — the card stays quiet.
  api.getReviewerNotes.mockResolvedValue({ notes: [], viewer: 'reader', window_open: false, reason: 'finished', can_add: false, max_length: 2000 })
}

export interface CockpitOptions extends CockpitAuth {
  /** The stage to build, when no `app` is supplied. */
  stage?: Stage
  /** Field overrides (and the `outcome` road) handed to `buildApplicationDetail`. */
  build?: BuildOptions
  /** A payload built by hand, instead of `stage` + `build`. */
  app?: AdminScholarshipDetail
  /** Mount inside this — e.g. a `ProgrammeScopeProvider`, to see what the page tells the
   *  breadcrumb (2026-09-28). Absent, the page mounts bare, exactly as before. */
  wrapper?: JSXElementConstructor<{ children: ReactNode }>
  /**
   * Make the detail GET REJECT with a 404, the way a deleted application and one belonging to
   * ANOTHER organisation both arrive (the org fence answers 404, never 403). Added 2026-10-05
   * for request #25: the cockpit's unhappy path could not be mounted at all before, because
   * `primeCockpitApi` is called INSIDE this function and a test had no window to reject in.
   * Everything else is primed as usual, so the failure under test is the one being asked for.
   */
  loadFails?: boolean
  /**
   * POST-AWARD-CUT review: the served write flags, ALWAYS stated by the test — the harness never works
   * them out from the role (the server's rule has one home). A flag neither here nor on `app` is false,
   * the safe default. `true` = all three (a writer who also holds the tranche key).
   */
  writes?: true | WriteFlags
}

export interface MountedCockpit extends RenderResult {
  app: AdminScholarshipDetail
  api: jest.Mocked<typeof adminApi>
}

/**
 * Mount the cockpit. Returns the Testing Library result plus the payload it was given, so an
 * assertion can name a value the fixture chose without re-deriving it.
 *
 * The caller still awaits something (`findBy*`): the detail arrives through a promise, so the
 * first paint is the loading line and nothing is on screen until it resolves.
 */
export function renderCockpit(options: CockpitOptions): MountedCockpit {
  if (!jest.isMockFunction(api.getScholarshipApplication)) {
    throw new Error(
      'renderCockpit: @/lib/admin-api is not mocked. Import "@/test/renderCockpit" BEFORE '
      + '"./view" in the test file — the mocks are hoisted into this module, and the page '
      + 'captures the real functions if it loads first.')
  }
  const given = options.app
    ?? buildApplicationDetail(options.stage ?? 'interviewing', options.build ?? {})
  const auth = authFor(options)
  const flags = options.writes === true ? ALL_WRITES : options.writes ?? {}
  const app = { ...given, can_write: flags.can_write ?? given.can_write ?? false,
    can_cancel_decline: flags.can_cancel_decline ?? given.can_cancel_decline ?? false,
    can_tranche: flags.can_tranche ?? given.can_tranche ?? false,
    can_qc: flags.can_qc ?? given.can_qc ?? false,
    can_close_pre_award: flags.can_close_pre_award ?? given.can_close_pre_award ?? false,
    can_reopen_decision: flags.can_reopen_decision ?? given.can_reopen_decision ?? false,
    can_grant_uploads: flags.can_grant_uploads ?? given.can_grant_uploads ?? false }
  authModule.__cockpitAuth = auth
  primeCockpitApi(app)
  if (options.loadFails) {
    const gone = new Error('Not found') as Error & { status?: number; code?: string }
    gone.status = 404
    gone.code = 'not_found'
    api.getScholarshipApplication.mockRejectedValue(gone)
  }
  const result = render(<AdminScholarshipDetailView />,
                        options.wrapper ? { wrapper: options.wrapper } : undefined)
  return Object.assign(result, { app, api })
}

// ── The console guard ────────────────────────────────────────────────────────────────────────
let consoleSpy: jest.SpyInstance | null = null

/** Start recording `console.error`. Called from `installCockpitConsoleGuard`'s `beforeEach`. */
export function startCockpitConsoleGuard(): void {
  consoleSpy = jest.spyOn(console, 'error').mockImplementation(() => {})
}

/**
 * Fail with the first message if anything wrote to `console.error` during the test.
 *
 * ⚠ IT REFUSES TO PASS WHEN NO SPY WAS INSTALLED. A guard that returns quietly because its own
 * set-up did not run is the decorative-test shape this sprint exists to retire; the harness must
 * fail loudly instead of reporting a clean run it never watched.
 */
export function expectNoConsoleErrors(): void {
  const spy = consoleSpy
  consoleSpy = null
  if (!spy) {
    throw new Error(
      'expectNoConsoleErrors: no console spy was installed, so nothing was watched. Call '
      + 'installCockpitConsoleGuard() once at the top of the test file.')
  }
  const calls = spy.mock.calls.slice()
  spy.mockRestore()
  if (calls.length > 0) {
    throw new Error(
      'The cockpit wrote to console.error, which means React reported a defect this test would '
      + `otherwise have swallowed:\n${calls.map((c) => c.map(String).join(' ')).join('\n')}`)
  }
}

/**
 * Wire the console guard and the mock reset into one `describe`. Call it once at the top of a
 * cockpit test file.
 */
export function installCockpitConsoleGuard(): void {
  beforeEach(() => {
    jest.clearAllMocks()
    startCockpitConsoleGuard()
  })
  afterEach(async () => {
    await settleCockpit()
    expectNoConsoleErrors()
  })
}

/**
 * Let late async work (a lazy part's chunk, the notes card's fetch) finish INSIDE act before the
 * console check. A test that ends straight after a click left those updates to land outside act,
 * and whether they did depended on machine speed: a cloud-build flake (22 Nov and 23 Nov, in
 * view.failReasons.test.tsx, "not wrapped in act" from ReviewerNotesCard and LazyPartScreen).
 * Real defects still fail: only act's own timing is changed, not what is reported.
 */
export async function settleCockpit(): Promise<void> {
  await settleTick()
  await settleTick()
  await settleTick()
}

/**
 * The shared "page is loaded AND settled" wait: the student's name, then `settleCockpit()`.
 *
 * The name showing is NOT settled. The load's passive effects are still queued when it appears
 * (DecisionCard resets its alert in one effect and attaches the phone-bar alert listener in
 * another), so a press made straight after the name can lose its result on a slow machine. Every
 * cockpit test that presses something waits through this, never on the bare name. Returns the
 * name element, as `findByText` would.
 */
export async function cockpitLoaded(name = 'Test Student 07'): Promise<HTMLElement> {
  const element = await screen.findByText(name)
  await settleCockpit()
  return element
}

/** One macrotask turn inside act. Three in a row, not a loop, so no lint suppression is needed. */
function settleTick(): Promise<void> {
  return act(async () => { await new Promise((resolve) => { setTimeout(resolve, 0) }) })
}
