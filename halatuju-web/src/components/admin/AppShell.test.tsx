/**
 * @jest-environment jsdom
 *
 * Renders the actual shell for every role. The registry snapshot in navigation.test.ts proves
 * `visibleNav` returns the right ids; this proves the SHELL puts them on screen — that the
 * groups compose, the reserved slots render disabled rather than as links, and a role sees no
 * scope it cannot reach.
 *
 * It is not a substitute for looking at it: this asserts structure, not whether the thing is
 * pleasant to use. The browser pass is still owed (see the sprint notes).
 */
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'

import { AppShell } from './AppShell'
import type { AdminRoleName } from '@/lib/navigation'
import { usePinProgramme } from '@/lib/programmeScopeCore'
import { useGiftInUrl } from '@/lib/useGiftInUrl'
import { switchCrumbTo, switchCrumbToAll } from '@/test/giftUrl'
import * as adminApi from '@/lib/admin-api'

let mockRole: Record<string, unknown> = {}
// Default null: with no token the shell runs no probes, so the dark-shipped features stay dark.
// A test that needs a live probe sets this and resets it afterwards.
let mockToken: string | null = null

const mockPush = jest.fn()
const mockReplace = jest.fn()

// A programme page by default, so the scope tests below see all three groups. A test that needs
// the shell OUTSIDE a gift sets this and restores it — see `folds the Programme group away`.
let mockPath = '/admin/scholarship'
jest.mock('next/navigation', () => ({
  usePathname: () => mockPath,
  useRouter: () => ({ push: mockPush, replace: mockReplace }),
}))
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k }) }))
jest.mock('@/lib/admin-auth-context', () => ({ useAdminAuth: () => ({ role: jest.requireActual('@/test/staffPresets').withServedKeys(mockRole), token: mockToken }) }))   // NAVKEYS: the keys the server serves (permissions and page_keys)
jest.mock('@/lib/admin-supabase', () => ({ adminSignOut: jest.fn() }))
// No token, so the probe hook resolves to nothing and the badge never fetches — the dark
// features stay dark, which is the correct default (see canSee).
jest.mock('@/lib/admin-api', () => ({
  getPendingSponsorCount: jest.fn(() => Promise.resolve({ count: 0 })),
  getOrgRequestCount: jest.fn(() => Promise.reject(new Error('404'))),
  getBillingUsage: jest.fn(() => Promise.reject(new Error('404'))),
  // Only reached once a test supplies a token; the shell treats a failure as furniture.
  getAdminScopes: jest.fn(() => Promise.resolve({ organisations: [], programmes: [] })),
  // #39 S2: the Payments badge counts the runs whose served `your_step` is this person's.
  getPaymentRuns: jest.fn(() => Promise.resolve({ runs: [] })),
  // The super-only System health light (2026-10-28).
  getSystemHealth: jest.fn(() => Promise.resolve({
    overall: 'amber', checked_at: new Date().toISOString(),
    rows: [{ key: 'email', status: 'amber', code: 'recent_failure', params: {}, last_ok_at: null }],
  })),
}))

const asRole = (role: AdminRoleName, extra: Record<string, unknown> = {}) => {
  mockRole = { role, admin_name: 'Test Person', is_super_admin: role === 'super', ...extra }
}

/** The desktop sidebar (the mobile drawer is not mounted until the hamburger is pressed). */
const sidebar = () => screen.getByRole('navigation', { name: 'admin.shell.primaryNav' })

describe('AppShell renders the scope sidebar per role', () => {
  it('gives a super all three scopes', () => {
    asRole('super')
    render(<AppShell>content</AppShell>)
    const nav = sidebar()
    expect(within(nav).getByText('admin.nav.group.platform')).toBeTruthy()
    expect(within(nav).getByText('admin.nav.group.organisation')).toBeTruthy()
    expect(within(nav).getByText('admin.nav.group.programme')).toBeTruthy()
  })

  // ⚠ THE PLUMBING, not the rule — the rule has its own tests in navigation.test.ts. This proves
  // the shell actually hands the path to `visibleNav`; without that the fold is dead code and
  // every test above still passes, because they all sit on a programme page.
  it('folds the Programme group away for a super on a platform page (owner, 2026-09-14)', () => {
    mockPath = '/admin'
    try {
      asRole('super')
      render(<AppShell>content</AppShell>)
      const nav = sidebar()
      expect(within(nav).getByText('admin.nav.group.platform')).toBeTruthy()
      expect(within(nav).getByText('admin.nav.group.organisation')).toBeTruthy()
      expect(within(nav).queryByText('admin.nav.group.programme')).toBeNull()
    } finally {
      mockPath = '/admin/scholarship'
    }
  })

  // T5c P5 (2026-11-04): a reviewer gains ONE organisation row, Programmes (its landing), and nothing else there.
  it('gives a reviewer the programme scope and only Programmes under organisation — no platform', () => {
    asRole('reviewer')
    render(<AppShell>content</AppShell>)
    const nav = sidebar()
    expect(within(nav).getByText('admin.nav.group.programme')).toBeTruthy()
    expect(within(nav).getByText('admin.nav.group.organisation')).toBeTruthy()
    // T5c P5b: ONE organisation row, "Overview" (the old Programmes label is gone), and no Invitations / People.
    expect(within(nav).getByText('admin.orgPage.nav')).toBeTruthy()
    expect(within(nav).queryByText('admin.nav.programmes')).toBeNull()
    expect(within(nav).queryByText('admin.nav.invitations')).toBeNull()
    expect(within(nav).queryByText('admin.nav.group.platform')).toBeNull()
  })

  // Source sign-in (2026-10-30): the Programme rows only, never folded; the header names the source
  // ("MUETMyWay · Source"); and the shell's two staff probes are not fired for the role.
  it('gives a source user the Programme rows, names its source, and probes nothing', async () => {
    mockToken = 'tok'
    jest.mocked(adminApi.getOrgRequestCount).mockClear()
    jest.mocked(adminApi.getBillingUsage).mockClear()
    jest.mocked(adminApi.getPendingSponsorCount).mockClear()
    jest.mocked(adminApi.getPaymentRuns).mockClear()
    try {
      asRole('source_partner', { source_name: 'MUETMyWay', org_name: 'BrightPath' })
      render(<AppShell>content</AppShell>)
      const nav = sidebar()
      expect(within(nav).getByText('admin.nav.group.programme')).toBeTruthy()
      expect(within(nav).getByText('admin.scholars.nav')).toBeTruthy()
      expect(within(nav).queryByText('admin.nav.group.organisation')).toBeNull()
      expect(screen.getAllByText('admin.sourceConsole.roleLine').length).toBeGreaterThan(0)
      await waitFor(() => expect(adminApi.getAdminScopes).toHaveBeenCalled())
      expect(adminApi.getOrgRequestCount).not.toHaveBeenCalled()
      expect(adminApi.getBillingUsage).not.toHaveBeenCalled()
      // Nor the two badge counts — neither row is on a source user's menu (review L9).
      expect(adminApi.getPendingSponsorCount).not.toHaveBeenCalled()
      expect(adminApi.getPaymentRuns).not.toHaveBeenCalled()
    } finally { mockToken = null }
  })

  // M1b (TD-604): a member ("No group") is drawn like a mentor — no scope list, no staff probes —
  // and their menu is Profile alone; they land there (`defaultRoute`, proven in navigation.test.ts).
  it('gives a member Profile only, asks for no scopes and fires no staff probe', async () => {
    mockToken = 'tok'
    mockPath = '/admin/profile'
    jest.mocked(adminApi.getAdminScopes).mockClear()
    jest.mocked(adminApi.getOrgRequestCount).mockClear()
    jest.mocked(adminApi.getBillingUsage).mockClear()
    jest.mocked(adminApi.getPendingSponsorCount).mockClear()
    jest.mocked(adminApi.getPaymentRuns).mockClear()
    try {
      asRole('member', { permissions: [] })
      render(<AppShell>content</AppShell>)
      const nav = sidebar()
      expect(within(nav).queryByText('admin.nav.group.organisation')).toBeNull()
      expect(within(nav).queryByText('admin.nav.group.programme')).toBeNull()
      expect(within(nav).queryByText('admin.nav.group.platform')).toBeNull()
      await new Promise((r) => setTimeout(r, 0))
      expect(adminApi.getAdminScopes).not.toHaveBeenCalled()
      expect(adminApi.getOrgRequestCount).not.toHaveBeenCalled()
      expect(adminApi.getBillingUsage).not.toHaveBeenCalled()
      expect(adminApi.getPendingSponsorCount).not.toHaveBeenCalled()
      expect(adminApi.getPaymentRuns).not.toHaveBeenCalled()
    } finally { mockToken = null; mockPath = '/admin/scholarship' }
  })

  it('never renders the utility scope in the sidebar — it lives in the account menu', () => {
    asRole('super')
    render(<AppShell>content</AppShell>)
    expect(within(sidebar()).queryByText('admin.nav.group.utility')).toBeNull()
  })

  // ⚠ THIS ASSERTION FLIPPED ON 2026-09-11, and the reason is the point. Billing rates was the
  // registry's last reserved slot and this test proved it rendered as disabled TEXT. Its page
  // shipped, so the row is now a real link — and the shell reads the LIVE registry, so there is
  // nothing left here to render as a slot. The disabled-slot MECHANISM is still proven, against
  // a synthetic row, in `Sidebar.test.tsx` — the component that actually draws it.
  it('renders Billing rates as a real link now that its page exists', () => {
    asRole('super')
    render(<AppShell>content</AppShell>)
    const nav = sidebar()
    expect(within(nav).getByText('admin.nav.billingRates').closest('[aria-disabled]')).toBeNull()
    const hrefs = within(nav).getAllByRole('link').map((a) => a.getAttribute('href'))
    expect(hrefs).toContain('/admin/billing-rates')
  })

  it('marks the current page for a screen reader as well as visually', () => {
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    const current = within(sidebar()).getAllByRole('link')
      .filter((a) => a.getAttribute('aria-current') === 'page')
    expect(current).toHaveLength(1)
    expect(current[0].getAttribute('href')).toBe('/admin/scholarship')
  })

  it('shows the person and renders the page content', () => {
    asRole('org_admin', { org_name: 'BrightPath' })
    render(<AppShell>the page</AppShell>)
    expect(screen.getAllByText('Test Person').length).toBeGreaterThan(0)
    expect(screen.getByText('the page')).toBeTruthy()
  })
})

// ── N4: the rail's pin, and the G-then-X chord ───────────────────────────────
describe('the rail pin', () => {
  beforeEach(() => window.localStorage.clear())

  it('starts hover-open — the first paint must not depend on storage', () => {
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    expect(sidebar().style.width).toBe('48px')
  })

  it('pins on click, and says so to a screen reader', () => {
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    const pin = screen.getByRole('button', { name: 'admin.shell.pinNav' })
    expect(pin.getAttribute('aria-pressed')).toBe('false')

    fireEvent.click(pin)
    expect(sidebar().style.width).toBe('216px')
    expect(screen.getByRole('button', { name: 'admin.shell.unpinNav' })
      .getAttribute('aria-pressed')).toBe('true')
  })

  it('remembers the choice for the next visit', () => {
    asRole('org_admin')
    const first = render(<AppShell>content</AppShell>)
    fireEvent.click(screen.getByRole('button', { name: 'admin.shell.pinNav' }))
    first.unmount()

    render(<AppShell>content</AppShell>)
    expect(sidebar().style.width).toBe('216px')
  })

  it('survives storage being unavailable rather than taking the shell down', () => {
    const boom = jest.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('SecurityError: storage disabled')
    })
    asRole('org_admin')
    expect(() => render(<AppShell>content</AppShell>)).not.toThrow()
    boom.mockRestore()
  })
})

describe('G then a letter jumps', () => {
  const press = (key: string) => fireEvent.keyDown(document, { key })

  beforeEach(() => { mockPush.mockClear(); window.localStorage.clear() })

  it('opens the page the chord names', () => {
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    press('g'); press('t')
    expect(mockPush).toHaveBeenCalledWith('/admin/organisation/staff')
  })

  it('does nothing for a letter nobody claims', () => {
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    press('g'); press('z')
    expect(mockPush).not.toHaveBeenCalled()
  })

  it('will not carry a reviewer to a page their menu does not offer', () => {
    asRole('reviewer')
    render(<AppShell>content</AppShell>)
    press('g'); press('p')          // Sponsors — organisation scope, not theirs
    expect(mockPush).not.toHaveBeenCalled()
  })

  it('ignores the chord while someone is typing', () => {
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    const input = document.createElement('input')
    document.body.appendChild(input)
    input.focus()
    press('g'); press('t')
    expect(mockPush).not.toHaveBeenCalled()
    input.remove()
  })

  it('needs the prefix — a bare letter navigates nowhere', () => {
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    press('t')
    expect(mockPush).not.toHaveBeenCalled()
  })

  it('disarms after a wrong second key instead of staying armed', () => {
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    press('g'); press('z')          // consumed, goes nowhere
    press('t')                      // must NOT be read as the second half
    expect(mockPush).not.toHaveBeenCalled()
  })

  it('is not fired by Ctrl-G — that belongs to the browser', () => {
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    fireEvent.keyDown(document, { key: 'g', ctrlKey: true })
    press('t')
    expect(mockPush).not.toHaveBeenCalled()
  })
})

/**
 * TD-205. The count endpoint existed, was correct, and was already being called — the shell kept
 * only "did it answer?" and threw the NUMBER away, so four bug reports sat unnoticed on
 * production for two days with the count sitting unread in a resolved promise. These tests are
 * about the number REACHING THE SCREEN; the queryset behind it is pinned in
 * test_org_requests_endpoints.py.
 */
describe('a request waiting on us is visible without going looking', () => {
  const withRequests = (count: number) => {
    mockToken = 'test-token'          // no token → no probe → Requests stays dark by design
    const api = jest.requireMock('@/lib/admin-api')
    api.getOrgRequestCount.mockResolvedValue({ count })
    api.getPendingSponsorCount.mockResolvedValue({ count: 0 })
  }

  afterEach(() => {
    mockToken = null
    const api = jest.requireMock('@/lib/admin-api')
    api.getOrgRequestCount.mockRejectedValue(new Error('404'))
  })

  it('puts the waiting count on the Requests row', async () => {
    withRequests(4)                       // requests #5-#8, the real ones
    asRole('super')
    render(<AppShell>content</AppShell>)
    const row = await screen.findByText('admin.requests.nav')
    const link = row.closest('a') as HTMLElement
    expect(within(link).getByText('4')).toBeTruthy()
  })

  it('says nothing when nothing is waiting', async () => {
    withRequests(0)
    asRole('super')
    render(<AppShell>content</AppShell>)
    const row = await screen.findByText('admin.requests.nav')
    const link = row.closest('a') as HTMLElement
    expect(within(link).queryByText('0')).toBeNull()
  })

  it('keeps the dark-ship probe working — a 404 still hides Requests entirely', async () => {
    mockToken = 'test-token'
    const api = jest.requireMock('@/lib/admin-api')
    api.getOrgRequestCount.mockRejectedValue(new Error('404'))
    asRole('super')
    render(<AppShell>content</AppShell>)
    expect(screen.queryByText('admin.requests.nav')).toBeNull()
  })
})

/**
 * ── The gift must be known before the rail offers to CONFIGURE one (owner, 2026-09-08) ──
 *
 * `navigation.test.ts` proves `visibleNav` hides the row; this proves the SHELL feeds it the right
 * answer — which is the half that was starved for six weeks in the `programmeName` prop next door.
 * The wiring runs shell → `ProgrammeScopeProvider` → `useProgrammeScope().chosen` → `visibleNav`,
 * and every link in it is invisible to a unit test of either end.
 */
describe('the rail waits for a gift before offering Configuration', () => {
  const withGifts = (programmes: Array<{ code: string; name: string; is_active: boolean }>) => {
    mockToken = 'test-token'
    const api = jest.requireMock('@/lib/admin-api')
    api.getAdminScopes.mockResolvedValue({ organisations: [], programmes })
  }

  afterEach(() => {
    mockToken = null
    const api = jest.requireMock('@/lib/admin-api')
    api.getAdminScopes.mockResolvedValue({ organisations: [], programmes: [] })
  })

  const G = (code: string, name: string) => ({ code, name, is_active: true })

  it('hides Configuration when there are several gifts and none is chosen', async () => {
    withGifts([G('bp-flagship', 'BrightPath Bursary'), G('bp-sabah', 'Test Programme')])
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    // Applications STAYS — a list of every gift is a true answer, and it is the row that keeps
    // the group from emptying. In the RAIL: since Mobile M6a the phone row names the page too.
    const rail = await screen.findByRole('navigation', { name: 'admin.shell.primaryNav' })
    expect(within(rail).getByText('admin.scholarship.nav')).toBeTruthy()
    // ⚠ Await the REMOVAL itself, not a neighbour. Configuration is on screen from the first
    // paint by design (see the third case below), so "the fetch has landed" is the moment this
    // row goes, and no other row marks it: Applications is painted before the fetch too, so
    // finding it proved nothing and this assertion was a race. It passed on a fast machine and
    // failed in the deploy gate on Node 18 after H13 made the import graph wider (2026-09-20).
    await waitFor(() => expect(screen.queryByText('admin.programme.config.nav')).toBeNull())
  })

  it('#39 S2: badges Payments with the runs whose next step is yours, and nothing at zero', async () => {
    withGifts([G('bp-flagship', 'BrightPath Bursary')])
    const api = jest.requireMock('@/lib/admin-api')
    api.getPaymentRuns.mockResolvedValue({ runs: [
      { id: 1, your_step: 'approve' }, { id: 2, your_step: null }, { id: 3, your_step: 'approve' },
    ] })
    asRole('admin')
    const { unmount } = render(<AppShell>content</AppShell>)
    const link = (await screen.findByText('admin.payments.title')).closest('a') as HTMLElement
    await waitFor(() => expect(within(link).getByText('2')).toBeTruthy())
    unmount()
    api.getPaymentRuns.mockClear()
    api.getPaymentRuns.mockResolvedValue({ runs: [{ id: 2, your_step: null }] })
    render(<AppShell>content</AppShell>)
    const again = (await screen.findByText('admin.payments.title')).closest('a') as HTMLElement
    await waitFor(() => expect(api.getPaymentRuns).toHaveBeenCalled())
    expect(within(again).queryByText('0')).toBeNull()
    api.getPaymentRuns.mockResolvedValue({ runs: [] })
  })

  it('TD-525: does not ask for the payment runs when a super has no organisation (the server refuses it)', async () => {
    withGifts([G('bp-flagship', 'BrightPath Bursary')])
    const api = jest.requireMock('@/lib/admin-api')
    api.getPaymentRuns.mockClear()
    asRole('super', { owning_org_id: null })
    const { unmount } = render(<AppShell>content</AppShell>)
    await screen.findByText('admin.payments.title')
    await waitFor(() => expect(api.getAdminScopes).toHaveBeenCalled())
    expect(api.getPaymentRuns).not.toHaveBeenCalled()
    unmount()
    // A super WITH an organisation keeps the badge: the server answers them.
    asRole('super', { owning_org_id: 7 })
    render(<AppShell>content</AppShell>)
    await waitFor(() => expect(api.getPaymentRuns).toHaveBeenCalled())
  })

  it('shows Configuration when the tenant has exactly one gift — nothing to choose', async () => {
    // ⚠ PRODUCTION TODAY IS THIS CASE for every tenant but BrightPath. `programmeScope` resolves a
    // sole gift on its own, so nobody sees any of this behaviour until a second gift exists.
    withGifts([G('bp-flagship', 'BrightPath Bursary')])
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    expect(await screen.findByText('admin.programme.config.nav')).toBeTruthy()
    // ...and the rail names the gift it settled on, instead of the bare scope word.
    expect(within(sidebar()).getByText('BrightPath Bursary')).toBeTruthy()
  })

  /*
   * ── (f) The rail's Programme rows carry the gift (TD-296, 2026-09-28) ── so Overview →
   * Applications → Payments keeps it in the address bar. But NOT while a detail page has pinned
   * its record's gift: the pin never selects (review F2), and a rail link naming it would select it
   * one click later — narrowing a reviewer's all-gifts Applications list to the applicant they had
   * just opened.
   */
  const railHref = (labelKey: string) =>
    within(sidebar()).getByText(labelKey).closest('a')?.getAttribute('href')

  it('(f) carries the chosen gift on every Programme row, and on no other', async () => {
    withGifts([G('bp-flagship', 'BrightPath Bursary')])
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    await waitFor(() => expect(railHref('admin.payments.title')).toBe('/admin/payments?programme=bp-flagship'))
    expect(railHref('admin.scholarship.nav')).toBe('/admin/scholarship?programme=bp-flagship')
    expect(railHref('admin.nav.programmeOverview'))
      .toBe('/admin/programme/overview?programme=bp-flagship')
    expect(railHref('admin.orgPage.nav')).toBe('/admin/organisation/programmes')
  })

  it('(f) with several gifts and none chosen, the rows carry nothing', async () => {
    withGifts([G('bp-flagship', 'BrightPath Bursary'), G('bp-sabah', 'Test Programme')])
    asRole('admin')
    render(<AppShell>content</AppShell>)
    await waitFor(() => expect(railHref('admin.scholarship.nav')).toBe('/admin/scholarship'))
  })

  it('(f) ⚠ a PINNED record does not put its gift on the rail — the pin never selects', async () => {
    withGifts([G('bp-flagship', 'BrightPath Bursary'), G('bp-sabah', 'Test Programme')])
    asRole('admin')
    function OnARecord() { usePinProgramme({ code: 'bp-sabah', name: 'Test Programme' }); return null }
    render(<AppShell><OnARecord /></AppShell>)
    await waitFor(() => expect(within(sidebar()).getByText('Test Programme')).toBeTruthy())
    expect(railHref('admin.scholarship.nav')).toBe('/admin/scholarship')
    expect(railHref('admin.payments.title')).toBe('/admin/payments')
  })

  it('TD-302: "All gifts" on Applications takes the gift off the rail too', async () => {
    // Through the REAL shell, so the path it hands the crumb is the one that decides the offer.
    withGifts([G('bp-flagship', 'BrightPath Bursary'), G('bp-sabah', 'Test Programme')])
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    await waitFor(() => expect(screen.getByRole('button', { name: 'admin.shell.switchProgramme' }))
      .toBeTruthy())
    switchCrumbTo('Test Programme')
    await waitFor(() => expect(railHref('admin.scholarship.nav'))
      .toBe('/admin/scholarship?programme=bp-sabah'))
    switchCrumbToAll()
    await waitFor(() => expect(railHref('admin.scholarship.nav')).toBe('/admin/scholarship'))
    expect(railHref('admin.nav.programmeOverview')).toBe('/admin/programme/overview')
  })

  it('⚠ REVIEW F2: a mistyped link hides the money rows only while its page is open', async () => {
    // Single gift, org_admin: an unknown `?programme=` is no gift for that page — and once the page
    // goes, it must be forgotten, or the rail hides Payments for the rest of the session.
    withGifts([G('bp-flagship', 'BrightPath Bursary')])
    asRole('org_admin')
    window.history.replaceState({}, '', '/admin/payments?programme=not-a-gift')
    function ListPage() { useGiftInUrl(); return null }
    try {
      const view = render(<AppShell><ListPage /></AppShell>)
      await waitFor(() => expect(within(sidebar()).queryByText('admin.payments.title')).toBeNull())
      view.rerender(<AppShell>{null}</AppShell>)
      await waitFor(() => expect(railHref('admin.payments.title'))
        .toBe('/admin/payments?programme=bp-flagship'))
    } finally {
      window.history.replaceState({}, '', '/')
    }
  })

  it('shows Configuration while the list is still on its way — a row must not pop in', () => {
    // ⚠ AN EMPTY `programmes` IS TWO FACTS. Before the fetch resolves it means "not asked yet",
    // and treating that as "no gift chosen" would hide the row on the first paint of every page
    // load and slide it in a moment later. Rendered and asserted synchronously, i.e. pre-fetch.
    withGifts([G('bp-flagship', 'BrightPath Bursary'), G('bp-sabah', 'Test Programme')])
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    expect(screen.getByText('admin.programme.config.nav')).toBeTruthy()
  })
})

/** The System health light (2026-10-28): a super's alone — no other role renders it or asks for it. */
describe('the System health light is for a super admin alone', () => {
  afterEach(() => { mockToken = null })

  it('shows for a super, between the theme selector and help, and takes the worst row', async () => {
    mockToken = 'test-token'
    asRole('super')
    render(<AppShell>content</AppShell>)
    const light = screen.getByTestId('system-health-light')
    // straight after the theme selector in the bar
    const theme = screen.getByRole('combobox', { name: 'theme.label' })
    expect(theme.compareDocumentPosition(light) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    await waitFor(() => expect(light.getAttribute('data-status')).toBe('amber'))
    expect(jest.requireMock('@/lib/admin-api').getSystemHealth).toHaveBeenCalled()
  })

  it.each(['admin', 'org_admin', 'reviewer', 'qc', 'finance', 'partner'] as AdminRoleName[])(
    'is absent for %s, and nothing is fetched', (role) => {
      mockToken = 'test-token'
      const api = jest.requireMock('@/lib/admin-api')
      api.getSystemHealth.mockClear()
      asRole(role)
      render(<AppShell>content</AppShell>)
      expect(screen.queryByTestId('system-health-light')).toBeNull()
      expect(api.getSystemHealth).not.toHaveBeenCalled()
    })
})

/*
 * Mobile M6a: the phone menu carries what the bar holds from md — who you are, Guide, FAQ, Profile, the
 * theme and Log out. Its Log out is the ACCOUNT MENU's Log out, not a second copy: both run the one
 * `signOut` (adminSignOut, THEN replace to /admin/login), which this pins from the outside.
 */
describe('the phone menu (Mobile M6a)', () => {
  const signOutMock = () => jest.requireMock('@/lib/admin-supabase').adminSignOut as jest.Mock
  beforeEach(() => { mockReplace.mockClear(); signOutMock().mockClear() })
  const openMenu = () => fireEvent.click(screen.getByRole('button', { name: 'common.menu' }))
  const drawer = () => screen.getByRole('dialog', { name: 'admin.shell.primaryNav' })

  it('names who you are and offers Guide, FAQ, Profile, the theme and Log out', async () => {
    asRole('org_admin', { org_name: 'Yayasan Contoh' })
    render(<AppShell>content</AppShell>)
    openMenu()
    const d = drawer()
    expect(within(d).getByText('Test Person')).toBeTruthy()
    expect(within(d).getByRole('link', { name: /admin\.profile/ }).getAttribute('href')).toBe('/admin/profile')
    expect(within(d).getByRole('radiogroup', { name: 'theme.label' })).toBeTruthy()
    expect(within(d).getByRole('button', { name: /header\.logout/ })).toBeTruthy()
  })

  it('Log out there signs out FIRST, then goes to the sign-in page — exactly what the account menu does', async () => {
    const order: string[] = []
    signOutMock().mockImplementation(async () => { order.push('signOut') })
    mockReplace.mockImplementation((to: string) => { order.push(`replace ${to}`) })
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    openMenu()
    fireEvent.click(within(drawer()).getByRole('button', { name: /header\.logout/ }))
    await waitFor(() => expect(order).toEqual(['signOut', 'replace /admin/login']))

    // The account menu's door, for comparison: the same two steps in the same order.
    order.length = 0
    fireEvent.click(within(drawer()).getByRole('button', { name: 'common.dismiss' }))
    fireEvent.click(screen.getByRole('button', { name: 'admin.shell.account' }))
    fireEvent.click(await screen.findByRole('menuitem', { name: /header\.logout/ }))
    await waitFor(() => expect(order).toEqual(['signOut', 'replace /admin/login']))
  })

  it('Log out marks the sign-out BEFORE the session ends, so the guard drops ?next= (review round 2)', async () => {
    const { adminSignedOutHref } = jest.requireActual('@/lib/adminReturnPath')
    const seen: string[] = []
    // What the layout guard would answer at the moment SIGNED_OUT lands, on a case page.
    signOutMock().mockImplementation(async () => { seen.push(adminSignedOutHref('/admin/scholarship/513')) })
    asRole('org_admin')
    render(<AppShell>content</AppShell>)
    fireEvent.click(screen.getByRole('button', { name: 'admin.shell.account' }))
    fireEvent.click(await screen.findByRole('menuitem', { name: /header\.logout/ }))
    await waitFor(() => expect(seen).toEqual(['/admin/login']))
  })

  it('the phone row names the page from the registry, and the gift-less organisation under it', () => {
    asRole('org_admin', { owning_org_name: 'Yayasan Contoh' })
    render(<AppShell>content</AppShell>)
    const where = document.querySelector('[data-phone-where]') as HTMLElement
    expect(where.textContent).toContain('admin.scholarship.nav')
    expect(where.textContent).toContain('Yayasan Contoh')
  })
})

// TD-450 part a: the phone drawer says aria-modal, so it holds focus, holds the page still, and gives
// both back when it closes.
describe('the phone drawer is a real modal (TD-450 a)', () => {
  const open = () => {
    asRole('super')
    render(<AppShell>content</AppShell>)
    const opener = screen.getByRole('button', { name: 'common.menu' })
    opener.focus()
    fireEvent.click(opener)
    return { opener, drawer: document.querySelector('[data-admin-drawer]') as HTMLElement }
  }
  const items = (drawer: HTMLElement) => Array.from(drawer.querySelectorAll<HTMLElement>(
    'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled])'))

  it('moves focus inside, locks the page scroll, and undoes both on close', () => {
    const { opener, drawer } = open()
    expect(drawer.contains(document.activeElement)).toBe(true)
    expect(document.body.style.overflow).toBe('hidden')
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(document.querySelector('[data-admin-drawer]')).toBeNull()
    expect(document.body.style.overflow).toBe('')
    expect(document.activeElement).toBe(opener)
  })

  it('Tab from the last control wraps to the first, Shift+Tab from the first wraps to the last', () => {
    const { drawer } = open()
    const list = items(drawer)
    list[list.length - 1].focus()
    fireEvent.keyDown(document, { key: 'Tab' })
    expect(document.activeElement).toBe(list[0])
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })
    expect(document.activeElement).toBe(list[list.length - 1])
  })
})
