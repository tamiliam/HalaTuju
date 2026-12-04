/**
 * @jest-environment jsdom
 *
 * TD-623 (owner 2026-11-15, "permissions determine what the admin views and edits"): the Applications list's
 * assignee filter follows the SERVED keys — whoever reads every application (`students.view`, the server's
 * `b40_scope` 'all') or assigns (the `assign` door) — never the role label. The keys are what `GET admin/role/`
 * serves each preset (`test/staffPresets.servedPageKeys`).
 */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'

import AdminScholarshipList from './page'
import * as api from '@/lib/admin-api'
import { GiftScope, TWO_GIFTS } from '@/test/giftScope'
import { deferred, openAt, switchCrumbTo } from '@/test/giftUrl'
import { servedPageKeys } from '@/test/staffPresets'

let mockRole: Record<string, unknown> = { role: 'admin' }
jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (k: string, p?: { name?: string }) => (p?.name ? `${k}:${p.name}` : k) }),
}))
jest.mock('@/lib/admin-auth-context', () => ({
  // NAVKEYS: the served permissions open the page (Applications asks see_all/qc/review); each case sets its own page_keys.
  useAdminAuth: () => ({ token: 'tok', role: { permissions: jest.requireActual('@/test/staffPresets').servedPermissions(mockRole.role), ...mockRole } }),
}))
jest.mock('next/navigation', () => jest.requireActual('@/test/giftUrl').navigationMock)
jest.mock('@/lib/admin-api')

const mockApi = api as jest.Mocked<typeof api>
const empty = {
  count: 0, total_count: 0, total_pages: 1, page: 1, page_size: 25, next: null, previous: null, applications: [],
} as unknown as api.AdminScholarshipListData

beforeEach(() => {
  jest.clearAllMocks()
  mockApi.getScholarshipApplications.mockResolvedValue(empty)
  mockApi.getAssigneeFilter.mockResolvedValue({ reviewers: [], past_assignees: [] })
  mockApi.getSourceNames.mockResolvedValue({ sources: [] })
})

const filterShown = async (role: Record<string, unknown>) => {
  mockRole = role
  openAt('/admin/scholarship')
  const view = render(<GiftScope choices={TWO_GIFTS} settled><AdminScholarshipList /></GiftScope>)
  await waitFor(() => expect(mockApi.getScholarshipApplications).toHaveBeenCalled())
  const shown = !!screen.queryByLabelText('admin.scholarship.allAssignees')
  view.unmount()
  return shown
}

describe('TD-623: the assignee filter reads the served keys, not the role', () => {
  it.each([
    ['super', true],
    ['org_admin', true],
    ['admin', true],      // students.view (its see_all)
    ['qc', true],         // students.view (qc reads every application) — gained: the old rule asked role 'admin'
    ['reviewer', false],  // its list is already its own assigned applicants (finance cannot open the page at all)
  ])('%s on its served keys: shown = %s', async (role, expected) => {
    expect(await filterShown({ role, is_super_admin: role === 'super', page_keys: servedPageKeys(role) }))
      .toBe(expected)
  })

  it('an admin label with no keys sees no filter (the old role arm is gone)', async () => {
    expect(await filterShown({ role: 'admin', page_keys: [] })).toBe(false)
    expect(await filterShown({ role: 'admin' })).toBe(false)
  })

  it('a reviewer label given students.view sees it (the key decides)', async () => {
    expect(await filterShown({ role: 'reviewer', page_keys: ['students.view', 'review'] })).toBe(true)
  })

  it('QC (no assign door) gets the reviewer list in the filter, not only All / Unassigned', async () => {
    mockApi.getAssigneeFilter.mockResolvedValue({ reviewers: [{ id: 7, name: 'ZZ Reviewer' }], past_assignees: [] })
    mockRole = { role: 'qc', page_keys: servedPageKeys('qc') }
    expect(servedPageKeys('qc')).not.toContain('students.edit')   // no assign door: the old load was skipped
    openAt('/admin/scholarship')
    render(<GiftScope choices={TWO_GIFTS} settled><AdminScholarshipList /></GiftScope>)
    await waitFor(() => expect(mockApi.getAssigneeFilter).toHaveBeenCalled())
    const filter = await screen.findByLabelText('admin.scholarship.allAssignees')
    await waitFor(() => expect(filter.querySelector('optgroup[label="admin.scholarship.byReviewer"]')).not.toBeNull())
    expect(Array.from(filter.querySelectorAll('option')).map((o) => o.textContent)).toContain('ZZ Reviewer')
  })

  it('a reviewer (no filter, no assign) does not load the reviewer list', async () => {
    expect(await filterShown({ role: 'reviewer', page_keys: servedPageKeys('reviewer') })).toBe(false)
    expect(mockApi.getAssigneeFilter).not.toHaveBeenCalled()
  })
})

describe('Reviewer Fix B: the filter has its own list, per gift', () => {
  const optionsOf = (filter: HTMLElement, group: string) =>
    Array.from(filter.querySelectorAll(`optgroup[label="${group}"] option`)).map((o) => o.textContent)

  it('reads the filter list, never the assign pickers\' list', async () => {
    expect(await filterShown({ role: 'org_admin', page_keys: servedPageKeys('org_admin') })).toBe(true)
    expect(mockApi.getAssigneeFilter).toHaveBeenCalled()
    expect(mockApi.getAssignableAdmins).not.toHaveBeenCalled()
  })

  it('asks for the chosen gift and asks again when the gift changes', async () => {
    mockRole = { role: 'org_admin', page_keys: servedPageKeys('org_admin') }
    openAt('/admin/scholarship?programme=bpb-sabah-2026')
    render(<GiftScope choices={TWO_GIFTS} settled><AdminScholarshipList /></GiftScope>)
    await waitFor(() => expect(mockApi.getAssigneeFilter).toHaveBeenLastCalledWith('bpb-sabah-2026', { token: 'tok' }))
    switchCrumbTo('Flagship')
    await waitFor(() => expect(mockApi.getAssigneeFilter).toHaveBeenLastCalledWith('brightpath-flagship', { token: 'tok' }))
  })

  it('with no gift chosen asks for every gift (no programme sent)', async () => {
    expect(await filterShown({ role: 'org_admin', page_keys: servedPageKeys('org_admin') })).toBe(true)
    expect(mockApi.getAssigneeFilter).toHaveBeenLastCalledWith(undefined, { token: 'tok' })
  })

  it('shows past holders under Past reviewers, a never-signed-in one labelled', async () => {
    mockApi.getAssigneeFilter.mockResolvedValue({
      reviewers: [{ id: 7, name: 'ZZ Current' }],
      past_assignees: [{ id: 8, name: 'ZZ Revoked', signed_in: true }, { id: 9, name: 'ZZ Pending', signed_in: false }],
    })
    mockRole = { role: 'org_admin', page_keys: servedPageKeys('org_admin') }
    openAt('/admin/scholarship')
    render(<GiftScope choices={TWO_GIFTS} settled><AdminScholarshipList /></GiftScope>)
    const filter = await screen.findByLabelText('admin.scholarship.allAssignees')
    await waitFor(() => expect(optionsOf(filter, 'admin.scholarship.pastReviewers')).toHaveLength(2))
    expect(optionsOf(filter, 'admin.scholarship.byReviewer')).toEqual(['ZZ Current'])
    expect(optionsOf(filter, 'admin.scholarship.pastReviewers'))
      .toEqual(['ZZ Revoked', 'admin.scholarship.pastNotSignedIn:ZZ Pending'])
    expect(filter.querySelector('option[value="9"]')).not.toBeNull()   // still findable
  })
})

describe('Fix B review L2: the person filter and the names always agree', () => {
  type Reply = { reviewers: { id: number; name: string }[]; past_assignees: { id: number; name: string; signed_in: boolean }[] }
  const SEVEN: Reply = { reviewers: [{ id: 7, name: 'ZZ Seven' }], past_assignees: [] }
  const OTHER: Reply = { reviewers: [{ id: 8, name: 'ZZ Eight' }], past_assignees: [] }
  const select = () => screen.getByLabelText('admin.scholarship.allAssignees') as HTMLSelectElement
  const names = () => Array.from(select().querySelectorAll('option')).map((o) => o.textContent)
  const lastListAssigned = () => {
    const calls = mockApi.getScholarshipApplications.mock.calls
    return calls[calls.length - 1]?.[0]?.assigned
  }

  const renderAt = (url: string) => {
    mockRole = { role: 'org_admin', page_keys: servedPageKeys('org_admin') }
    openAt(url)
    render(<GiftScope choices={TWO_GIFTS} settled><AdminScholarshipList /></GiftScope>)
  }

  it('a person from the URL is kept, never shown as Anyone, while the first names load', async () => {
    const first = deferred<Reply>()
    mockApi.getAssigneeFilter.mockReturnValue(first.promise)
    renderAt('/admin/scholarship?programme=bpb-sabah-2026&assigned=7')
    await waitFor(() => expect(lastListAssigned()).toBe('7'))
    expect(select().value).toBe('7')                                  // the "Loading" option, not Anyone
    expect(names()).toContain('common.loading')
    await act(async () => { first.resolve(SEVEN) })
    await waitFor(() => expect(names()).toContain('ZZ Seven'))
    expect(select().value).toBe('7')
    expect(names()).not.toContain('common.loading')
    expect(lastListAssigned()).toBe('7')
  })

  it('a gift change drops the old names at once, and a person the new gift lacks', async () => {
    mockApi.getAssigneeFilter.mockResolvedValueOnce(SEVEN)
    renderAt('/admin/scholarship?programme=bpb-sabah-2026')
    await waitFor(() => expect(names()).toContain('ZZ Seven'))
    fireEvent.change(select(), { target: { value: '7' } })
    await waitFor(() => expect(lastListAssigned()).toBe('7'))
    const second = deferred<Reply>()
    mockApi.getAssigneeFilter.mockReturnValueOnce(second.promise)
    switchCrumbTo('Flagship')
    await waitFor(() => expect(mockApi.getAssigneeFilter).toHaveBeenLastCalledWith('brightpath-flagship', { token: 'tok' }))
    expect(names()).not.toContain('ZZ Seven')                         // the old gift's person is gone at once
    expect(select().value).toBe('7')                                  // still filtered, so never "Anyone"
    await act(async () => { second.resolve(OTHER) })
    await waitFor(() => expect(select().value).toBe(''))
    expect(names()).toContain('ZZ Eight')
    await waitFor(() => expect(lastListAssigned()).toBeUndefined())  // the list is no longer filtered
  })

  it('a failed call leaves no stale names and no person filter', async () => {
    mockApi.getAssigneeFilter.mockResolvedValueOnce(SEVEN)
    renderAt('/admin/scholarship?programme=bpb-sabah-2026')
    await waitFor(() => expect(names()).toContain('ZZ Seven'))
    fireEvent.change(select(), { target: { value: '7' } })
    await waitFor(() => expect(lastListAssigned()).toBe('7'))
    mockApi.getAssigneeFilter.mockRejectedValueOnce(new Error('down'))
    switchCrumbTo('Flagship')
    await waitFor(() => expect(select().value).toBe(''))
    expect(names()).not.toContain('ZZ Seven')
    await waitFor(() => expect(lastListAssigned()).toBeUndefined())
  })

  it('a person the new gift still has stays chosen', async () => {
    mockApi.getAssigneeFilter.mockResolvedValue(SEVEN)
    renderAt('/admin/scholarship?programme=bpb-sabah-2026')
    await waitFor(() => expect(names()).toContain('ZZ Seven'))
    fireEvent.change(select(), { target: { value: '7' } })
    switchCrumbTo('Flagship')
    await waitFor(() => expect(mockApi.getAssigneeFilter).toHaveBeenLastCalledWith('brightpath-flagship', { token: 'tok' }))
    await waitFor(() => expect(names()).toContain('ZZ Seven'))
    expect(select().value).toBe('7')
    expect(lastListAssigned()).toBe('7')
  })

  it('a person id with leading zeros in the URL is read as that person', async () => {
    mockApi.getAssigneeFilter.mockResolvedValue(SEVEN)
    renderAt('/admin/scholarship?programme=bpb-sabah-2026&assigned=007')
    await waitFor(() => expect(names()).toContain('ZZ Seven'))
    expect(select().value).toBe('7')
    expect(lastListAssigned()).toBe('7')
    expect(window.location.search).toContain('assigned=7')
    expect(window.location.search).not.toContain('assigned=007')
  })

  it('an over-long digit string in the URL is no person filter', async () => {
    mockApi.getAssigneeFilter.mockResolvedValue(SEVEN)
    renderAt('/admin/scholarship?programme=bpb-sabah-2026&assigned=' + '9'.repeat(40))
    await waitFor(() => expect(names()).toContain('ZZ Seven'))
    expect(select().value).toBe('')
    expect(lastListAssigned()).toBeUndefined()
  })
})
