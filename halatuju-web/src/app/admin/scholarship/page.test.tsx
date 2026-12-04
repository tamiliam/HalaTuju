/**
 * @jest-environment jsdom
 *
 * The Applications list, rendered (owner's item 3 — the gift switcher).
 *
 * ⚠ THE HEADING WAS ACTIVELY WRONG, AND THAT IS WHY IT IS TESTED FIRST. `admin.scholarship.title`
 * is `'{programmeName} Applicants'`, and `programmeName` is one of the five BRANDING auto-tokens
 * `t()` injects — the tenant's flagship name, never the selected gift. So it read "BrightPath
 * Bursary Applicants" while the breadcrumb said Test Programme, over 143 people who were not Test
 * Programme's. A rendered test is the only thing that can see it: the string is right, the wiring
 * was not.
 *
 * ⚠ AND THE SWITCHER MUST REACH THE ENDPOINT. Both halves are asserted from the outside — what the
 * heading SAYS, and what the request CARRIES — because a fix to one without the other leaves the
 * console still describing one gift while listing another's students.
 */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'

import AdminScholarshipList from './page'
import * as api from '@/lib/admin-api'

jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (k: string, vars?: Record<string, string>) =>
    vars ? `${k}|${Object.values(vars).join(',')}` : k }),
}))
// Re-pointed per test, so the page's own role guard can be exercised from the outside.
let authRole: { role: string } = { role: 'org_admin' }
jest.mock('@/lib/admin-auth-context', () => ({
  useAdminAuth: () => ({ token: 'tok', role: jest.requireActual('@/test/staffPresets').withServedKeys(authRole) }),   // NAVKEYS: the keys the server serves
}))
jest.mock('@/lib/admin-api')
// The page reads `?programme=` on mount and keeps it in step with `router.replace` (TD-296); the
// URL tests live in `page.url.test.tsx`. Here the router only has to exist.
jest.mock('next/navigation', () => ({ useRouter: () => ({ push: jest.fn(), replace: jest.fn() }) }))

// The breadcrumb's chosen gift. Re-pointed per test — the page reads the same context the crumb
// does, which is the whole reason the two can never disagree about which gift is open.
let scope: { chosen: string; programme: { code: string; name: string } | null } =
  { chosen: '', programme: null }
jest.mock('@/lib/programmeScope', () => ({
  useProgrammeScope: () => scope,
}))

const mockApi = api as jest.Mocked<typeof api>

const EMPTY_LIST: api.AdminScholarshipListData = {
  count: 0, total_count: 0, total_pages: 1, page: 1, page_size: 25,
  next: null, previous: null, applications: [],
}

beforeEach(() => {
  jest.clearAllMocks()
  authRole = { role: 'org_admin' }
  scope = { chosen: '', programme: null }
  mockApi.getScholarshipApplications.mockResolvedValue(EMPTY_LIST)
  mockApi.getAssigneeFilter.mockResolvedValue({ reviewers: [], past_assignees: [] })
  mockApi.getSourceNames.mockResolvedValue({ sources: [] })   // the Source filter's names (Sprint C)
})

const heading = () => screen.getByRole('heading', { level: 1 }).textContent

describe('the heading names the gift you are looking at', () => {
  it('names the SELECTED gift, not the tenant brand', async () => {
    scope = { chosen: 'bp-sabah', programme: { code: 'bp-sabah', name: 'Test Programme' } }
    render(<AdminScholarshipList />)
    // The explicit param shadows the branding auto-token, so one string serves both and the
    // ms/ta translations need no new key.
    await waitFor(() => expect(heading()).toBe('admin.scholarship.title|Test Programme'))
  })

  it('drops to a neutral heading when no gift is chosen', async () => {
    // ⚠ Several gifts and none chosen is a REAL state. The heading must not name one — that is
    // the defect — and must not read as an error, because listing every gift is a useful answer.
    render(<AdminScholarshipList />)
    await waitFor(() => expect(heading()).toBe('admin.scholarship.titleAll'))
  })
})

describe('the switcher reaches the endpoint', () => {
  it('sends the chosen gift so the server can narrow the list', async () => {
    scope = { chosen: 'bp-sabah', programme: { code: 'bp-sabah', name: 'Test Programme' } }
    render(<AdminScholarshipList />)
    await waitFor(() => expect(mockApi.getScholarshipApplications).toHaveBeenCalled())
    expect(mockApi.getScholarshipApplications.mock.calls[0][0])
      .toEqual(expect.objectContaining({ programme: 'bp-sabah' }))
  })

  it('sends NO gift when none is chosen, and that lists every gift', async () => {
    // ⚠ Undefined, never an empty string: the server treats a blank the same way, but sending
    // nothing is what says "no narrowing was asked for" rather than "narrow to nothing".
    render(<AdminScholarshipList />)
    await waitFor(() => expect(mockApi.getScholarshipApplications).toHaveBeenCalled())
    // The filters argument is optional on the client, so prove it was passed BEFORE reading it —
    // an optional chain alone would pass vacuously if the call carried no filters at all.
    const [filters] = mockApi.getScholarshipApplications.mock.calls[0]
    expect(filters).toBeDefined()
    expect(filters?.programme).toBeUndefined()
  })
})

/*
 * Per-gift referral sources, Sprint 2 (2026-10-08): the hard-coded list is gone. The Source filter
 * is every source row the registry holds (switched-off ones too, so their old applicants stay
 * findable) by its SERVED name, then the three fixed choices from i18n; a tooltip never renders a
 * raw message key — a new source the screen cannot name shows its code.
 */
describe('the Source filter and tooltips read the registry', () => {
  const row = (referral_source: string) => ({
    id: 1, profile_id: 'p', name: 'Asha', status: 'submitted', bucket: '', verdict: '',
    referral_source, submitted_at: null, assigned_to_id: null, call_language: '',
  }) as unknown as api.AdminScholarshipListData['applications'][number]

  it('offers every source by name, then the fixed three', async () => {
    mockApi.getSourceNames.mockResolvedValue({ sources: [
      { code: 'tara', name: 'Tara Foundation', show_in_apply: false },
      { code: 'smc', name: 'Sri Murugan Centre', show_in_apply: true },
    ] } as unknown as Awaited<ReturnType<typeof api.getSourceNames>>)
    render(<AdminScholarshipList />)
    const filter = await screen.findByLabelText('admin.scholarship.allSources') as HTMLSelectElement
    await waitFor(() => expect(Array.from(filter.options).map((o) => o.value))
      .toEqual(['', 'smc', 'tara', 'halatuju', 'social', 'other']))
    expect(Array.from(filter.options).map((o) => o.textContent)).toEqual([
      'admin.scholarship.allSources', 'Sri Murugan Centre', 'Tara Foundation',
      'scholarship.apply.org.halatuju', 'scholarship.apply.org.social', 'scholarship.apply.org.other',
    ])
  })

  it('names a source in the tooltip, and shows a code it cannot name rather than a key', async () => {
    mockApi.getSourceNames.mockResolvedValue({ sources: [{ code: 'smc', name: 'Sri Murugan Centre' }] } as
      unknown as Awaited<ReturnType<typeof api.getSourceNames>>)
    mockApi.getScholarshipApplications.mockResolvedValue({
      ...EMPTY_LIST, count: 2, total_count: 2, applications: [row('smc'), { ...row('newsrc'), id: 2 }],
    })
    render(<AdminScholarshipList />)
    await waitFor(() => expect(screen.getAllByTitle('Sri Murugan Centre').length).toBeGreaterThan(0))
    expect(screen.getAllByTitle('newsrc').length).toBeGreaterThan(0)
    expect(document.querySelector('[title^="scholarship.apply.org."]')).toBeNull()
    // The column: a source with no acronym entry reads as its code in capitals — not "Other".
    expect(screen.getAllByTitle('newsrc').every((el) => el.textContent === 'NEWSRC')).toBe(true)
  })

  it('names a new source in the column by its served name (review fix)', async () => {
    mockApi.getSourceNames.mockResolvedValue({ sources: [{ code: 'newsrc', name: 'A New Source' }] } as
      unknown as Awaited<ReturnType<typeof api.getSourceNames>>)
    mockApi.getScholarshipApplications.mockResolvedValue({
      ...EMPTY_LIST, count: 1, total_count: 1, applications: [row('newsrc')],
    })
    render(<AdminScholarshipList />)
    await waitFor(() => expect(screen.getAllByTitle('A New Source').length).toBeGreaterThan(0))
    expect(screen.getAllByTitle('A New Source').every((el) => el.textContent === 'A New Source')).toBe(true)
    expect(screen.queryByText('Other')).toBeNull()
  })

  it('a failed names read still gets the fixed three', async () => {
    mockApi.getSourceNames.mockRejectedValue(new Error('500'))
    render(<AdminScholarshipList />)
    const filter = await screen.findByLabelText('admin.scholarship.allSources') as HTMLSelectElement
    await waitFor(() => expect(mockApi.getSourceNames).toHaveBeenCalled())
    expect(Array.from(filter.options).map((o) => o.value)).toEqual(['', 'halatuju', 'social', 'other'])
  })

  it('a reviewer and QC get the source names too (sources Sprint C — they read source-names)', async () => {
    // Superseded "a role the Sources endpoint refuses gets only the fixed three": the names now
    // come from an endpoint every list role may call, so their filter names the sources too.
    mockApi.getSourceNames.mockResolvedValue({ sources: [{ code: 'smc', name: 'Sri Murugan Centre' }] })
    for (const role of ['reviewer', 'qc']) {
      authRole = { role }
      const { unmount } = render(<AdminScholarshipList />)
      const filter = await screen.findByLabelText('admin.scholarship.allSources') as HTMLSelectElement
      await waitFor(() => expect(Array.from(filter.options).map((o) => o.value))
        .toEqual(['', 'smc', 'halatuju', 'social', 'other']))
      unmount()
    }
    expect(mockApi.getSources).not.toHaveBeenCalled()
  })
})

/*
 * Request #41: scoped to one gift, the Source filter offers only THAT gift's sources (the server
 * narrows on the same gift code the list sends), re-read when the gift changes. A selected source
 * the new gift does not have falls back to All sources — only after a successful read.
 */
describe('the Source filter follows the chosen gift (request #41)', () => {
  type Names = Awaited<ReturnType<typeof api.getSourceNames>>
  const names = (...codes: string[]) => ({ sources: codes.map((c) => ({ code: c, name: c.toUpperCase() })) }) as Names
  const SABAH = { chosen: 'bp-sabah', programme: { code: 'bp-sabah', name: 'Sabah' } }
  const FLAGSHIP = { chosen: 'bp-flagship', programme: { code: 'bp-flagship', name: 'Flagship' } }
  const filter = () => screen.getByLabelText('admin.scholarship.allSources') as HTMLSelectElement
  const lastListSource = () => mockApi.getScholarshipApplications.mock.calls.at(-1)?.[0]?.source

  it('asks for the chosen gift\'s names, and for every source when none is chosen', async () => {
    scope = SABAH
    const view = render(<AdminScholarshipList />)
    await waitFor(() => expect(mockApi.getSourceNames).toHaveBeenCalled())
    expect(mockApi.getSourceNames.mock.calls[0]).toEqual([{ programme: 'bp-sabah' }, { token: 'tok' }])
    view.unmount()
    mockApi.getSourceNames.mockClear()
    scope = { chosen: '', programme: null }
    render(<AdminScholarshipList />)
    await waitFor(() => expect(mockApi.getSourceNames).toHaveBeenCalled())
    expect(mockApi.getSourceNames.mock.calls[0][0]).toEqual({ programme: undefined })
  })

  it('re-reads on a gift switch and drops a selected source the new gift does not have', async () => {
    scope = FLAGSHIP
    mockApi.getSourceNames.mockResolvedValue(names('pptm', 'smc'))
    const view = render(<AdminScholarshipList />)
    await waitFor(() => expect(Array.from(filter().options).map((o) => o.value)).toContain('pptm'))
    fireEvent.change(filter(), { target: { value: 'pptm' } })
    await waitFor(() => expect(lastListSource()).toBe('pptm'))

    mockApi.getSourceNames.mockResolvedValue(names('cumig', 'smc'))
    scope = SABAH
    view.rerender(<AdminScholarshipList />)
    await waitFor(() => expect(mockApi.getSourceNames).toHaveBeenLastCalledWith(
      { programme: 'bp-sabah' }, { token: 'tok' }))
    await waitFor(() => expect(filter().value).toBe(''))
    expect(Array.from(filter().options).map((o) => o.value))
      .toEqual(['', 'cumig', 'smc', 'halatuju', 'social', 'other'])
    await waitFor(() => expect(lastListSource()).toBeUndefined())
  })

  it('keeps a selected source the new gift has, and a fixed choice', async () => {
    for (const kept of ['smc', 'social']) {
      scope = FLAGSHIP
      mockApi.getSourceNames.mockResolvedValue(names('pptm', 'smc'))
      const view = render(<AdminScholarshipList />)
      await waitFor(() => expect(Array.from(filter().options).map((o) => o.value)).toContain('smc'))
      fireEvent.change(filter(), { target: { value: kept } })
      mockApi.getSourceNames.mockResolvedValue(names('cumig', 'smc'))
      scope = SABAH
      view.rerender(<AdminScholarshipList />)
      await waitFor(() => expect(Array.from(filter().options).map((o) => o.value)).toContain('cumig'))
      expect(filter().value).toBe(kept)
      view.unmount()
    }
  })

  it('a failed read never resets the selected source', async () => {
    scope = FLAGSHIP
    mockApi.getSourceNames.mockResolvedValue(names('pptm'))
    const view = render(<AdminScholarshipList />)
    await waitFor(() => expect(Array.from(filter().options).map((o) => o.value)).toContain('pptm'))
    fireEvent.change(filter(), { target: { value: 'pptm' } })
    mockApi.getSourceNames.mockRejectedValue(new Error('500'))
    scope = SABAH
    view.rerender(<AdminScholarshipList />)
    await waitFor(() => expect(mockApi.getSourceNames).toHaveBeenCalledTimes(2))
    await act(async () => { await Promise.resolve() })
    expect(filter().value).toBe('pptm')
  })
})

/*
 * ⚠ THIS PAGE HAD NO ROLE GUARD, AND A REAL ROLE WAS BEING ROUTED HERE (2026-09-08).
 *
 * The registry omits `finance` from `applications` deliberately — `_b40_scope` is 'none', so every
 * call it makes here can only 403 — yet the old landing rule sent finance to `/admin`, which
 * bounced it straight to this page. Their first screen after signing in was a list built for
 * somebody else, failing silently. `defaultRoute` is the real fix; this is the second line of it.
 */
describe('the page refuses a role the registry never gave it', () => {
  it('shows a refusal to finance and asks the server for nothing', async () => {
    authRole = { role: 'finance' }
    render(<AdminScholarshipList />)
    expect(screen.queryByRole('heading', { level: 1 })).toBeNull()
    await waitFor(() => expect(screen.getByText('apiErrors.superAdminRequired')).toBeTruthy())
    // ⚠ NOT MERELY HIDDEN. A guard that renders a refusal while still fetching would put a 403 in
    // the console and a wasted round trip on the wire every time somebody lands here.
    expect(mockApi.getScholarshipApplications).not.toHaveBeenCalled()
  })

  it('still lets every role the registry DOES list through', async () => {
    for (const role of ['super', 'org_admin', 'admin', 'qc', 'reviewer']) {
      authRole = { role }
      const { unmount } = render(<AdminScholarshipList />)
      await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toBeTruthy())
      unmount()
    }
  })
})

// A3.15: the list effect reads `t` and `mayView` through refs instead of carrying a lint
// suppression. The `useT` mock above hands back a NEW `t` on every render; the list must still
// be read once, and again only when a filter (a real dependency) changes.
describe('the list does not re-read when `t` or the role payload changes identity (A3.15)', () => {
  it('reads once, and stays at one after more renders', async () => {
    const view = render(<AdminScholarshipList />)
    await waitFor(() => expect(mockApi.getScholarshipApplications).toHaveBeenCalled())
    await act(async () => {})
    const before = mockApi.getScholarshipApplications.mock.calls.length
    authRole = { role: 'org_admin' }   // a refreshed payload: same role, new object
    view.rerender(<AdminScholarshipList />)
    view.rerender(<AdminScholarshipList />)
    await act(async () => {})
    expect(mockApi.getScholarshipApplications).toHaveBeenCalledTimes(before)
  })
})
