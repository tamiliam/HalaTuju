/**
 * @jest-environment jsdom
 *
 * TD-965 B2 (owner, "picture ok" 13 Dec 2026): the rules of the by-page editor that the Editor, Pages and NullRow
 * suites do not pin one by one — an extra switch needs its row at View (`perm-needs-view-note`); a switch's
 * companions (`SWITCH_ALSO`) go on and off with it; "No access" clears the row's extra switches and is locked
 * while a capped extra is on; the "Can be given" tags from the server's `given_as`; the ceiling over today's
 * keys (`keys_not_held`, `removals_capped`) and over a Change the editor lacks; choose()'s View round trip;
 * and the Mentoring switch under Scholars.
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import PermissionEditor from './PermissionEditor'
import * as api from '@/lib/admin-api/admins'
import { MENTORING, SWITCH_ALSO } from '@/lib/permissionLayout'
import en from '@/messages/en.json'

jest.mock('@/lib/i18n', () => ({
  useT: () => ({
    t: (k: string, p?: Record<string, string>) =>
      p ? `${k}(${Object.entries(p).map(([a, b]) => `${a}=${b}`).join(';')})` : k,
  }),
}))
jest.mock('@/lib/admin-api/admins')
const mockApi = api as jest.Mocked<typeof api>

const KEYS = ['review', 'see_all', 'scholars', 'qc', 'spending', 'payments_prepare', 'payments_check',
  'payments_approve', 'award_withdraw_request', 'award_withdraw_approve']
const MENTORING_READ = ['mentoring', 'view'].join('.')
const PAYMENTS_VIEW = ['payments', 'view'].join('.')
const SPENDING_VIEW = ['spending', 'view'].join('.')
const v2 = (key: string, reason: api.StaffV2Key['reason'] = null, held = false): api.StaffV2Key => ({
  key, page: key.split('.')[0], level: key.split('.')[1], grantable: reason === null, reason, held,
})
/** Every key these rows need, all givable by this editor unless a case overrides one (`served`). */
const served = (over: Record<string, api.StaffV2Key> = {}): api.StaffV2Group[] => [
  { group: 'organisation', keys: ['team.view', 'team.edit', 'sponsors.view', 'sponsors.edit', 'sponsors.approve']
    .map((x) => over[x] ?? v2(x)) },
  { group: 'programme', keys: [v2('students.view', 'alias'), v2('scholars.view', 'alias'),
    ...['students.edit', 'scholars.approve', MENTORING_READ, MENTORING, PAYMENTS_VIEW, SPENDING_VIEW, 'spending.edit']
      .map((x) => over[x] ?? v2(x))] },
]
const STAFF: api.StaffPermissionsView = {
  id: 9, name: 'Staff One', role: 'admin', is_active: true, editable: true, preset: [], permissions: [],
  custom: true, keys: KEYS, tables: ['admins'], v2_keys: served(), v2_held: [], v2_preset: [],
}
const plan = (): api.StaffPermissionsPlan => ({
  id: 9, role: 'admin', dry_run: true, changed: true, permissions: [], custom: true, added: [], removed: [],
  consequences: [],
})

const SPONSORS = 'admin.sponsors.nav'
const APPLICATIONS = 'admin.scholarship.nav'
const SCHOLARS = 'admin.scholars.nav'
const PAYMENTS = 'admin.payments.title'
const SPENDING = 'admin.spending.nav'
const APPROVE_SPONSOR = 'admin.permLayout.sponsorsApprove.name'
const MENTOR_SWITCH = 'admin.permLayout.mentoringSwitch.name'
type Level = 'none' | 'view' | 'edit'
const radio = (row: string, l: Level) => within(screen.getByRole('radiogroup', { name: row }))
  .getByRole('radio', { name: `admin.permEditor.level.${l}` }) as HTMLButtonElement
const level = (row: string) => (['none', 'view', 'edit'] as const)
  .find((l) => radio(row, l).getAttribute('aria-checked') === 'true')
const sw = (name: string) => screen.getByRole('switch', { name }) as HTMLButtonElement
const isOn = (name: string) => sw(name).getAttribute('aria-checked') === 'true'
const subRow = (key: string) => document.querySelector(`[data-key="${key}"]`) as HTMLElement
const asked = () => mockApi.saveStaffPermissions
const lastSent = () => mockApi.saveStaffPermissions.mock.calls.at(-1)?.[1]

async function open(view: Partial<api.StaffPermissionsView> = {}) {
  mockApi.getStaffPermissions.mockResolvedValue({ ...STAFF, ...view })
  render(<PermissionEditor adminId={9} name="Staff One" token="tok" />)
  await waitFor(() => expect(screen.getByTestId('permission-editor')).toBeTruthy())
}

beforeEach(() => { jest.clearAllMocks(); mockApi.saveStaffPermissions.mockResolvedValue(plan()) })
afterEach(cleanup)

describe('a. an extra switch needs its row at View', () => {
  it('at No access: off, disabled, with the note; a click sends nothing', async () => {
    await open()
    expect(level(SPONSORS)).toBe('none')
    expect(sw(APPROVE_SPONSOR).disabled).toBe(true)
    expect(within(subRow('sponsors.approve')).getByTestId('perm-needs-view-note').textContent)
      .toBe('admin.permEditor.needsView')
    fireEvent.click(sw(APPROVE_SPONSOR))
    expect(isOn(APPROVE_SPONSOR)).toBe(false)
    expect(asked()).not.toHaveBeenCalled()
  })

  it('at View the note goes and the switch turns on; at View and change it stays free', async () => {
    await open()
    fireEvent.click(radio(SPONSORS, 'view'))
    expect(within(subRow('sponsors.approve')).queryByTestId('perm-needs-view-note')).toBeNull()
    expect(sw(APPROVE_SPONSOR).disabled).toBe(false)
    fireEvent.click(sw(APPROVE_SPONSOR))
    await waitFor(() => expect(lastSent()).toEqual(['sponsors.view', 'sponsors.approve']))
    fireEvent.click(radio(SPONSORS, 'edit'))
    expect(sw(APPROVE_SPONSOR).disabled).toBe(false)
    expect(within(subRow('sponsors.approve')).queryByTestId('perm-needs-view-note')).toBeNull()
  })

  it('one already on at No access (a hand-made row) is not noted and may go off', async () => {
    await open({ v2_held: ['sponsors.approve'] })
    expect(isOn(APPROVE_SPONSOR)).toBe(true)
    expect(sw(APPROVE_SPONSOR).disabled).toBe(false)
    expect(within(subRow('sponsors.approve')).queryByTestId('perm-needs-view-note')).toBeNull()
    fireEvent.click(sw(APPROVE_SPONSOR))
    await waitFor(() => expect(lastSent()).toEqual([]))
  })
})

describe('b. SWITCH_ALSO: a switch\'s companions go on and off with it', () => {
  it('the layout names Mentoring\'s read as its only companion', () => {
    expect(SWITCH_ALSO).toEqual({ [MENTORING]: [MENTORING_READ] })
  })

  it('on adds the companion; off takes it away', async () => {
    await open({ permissions: ['scholars'] })
    fireEvent.click(sw(MENTOR_SWITCH))
    await waitFor(() => expect(lastSent()).toEqual(['scholars', MENTORING, MENTORING_READ]))
    cleanup()
    jest.clearAllMocks()
    mockApi.saveStaffPermissions.mockResolvedValue(plan())
    await open({ permissions: ['scholars'], v2_held: [MENTORING, MENTORING_READ] })
    expect(isOn(MENTOR_SWITCH)).toBe(true)
    fireEvent.click(sw(MENTOR_SWITCH))
    await waitFor(() => expect(lastSent()).toEqual(['scholars']))
  })
})

describe('c. "No access" clears the row\'s extra switches', () => {
  it('Scholars: the withdrawals and Mentoring (with its read) go with the row', async () => {
    await open({ permissions: ['scholars', 'award_withdraw_request', 'award_withdraw_approve'],
      v2_held: [MENTORING, MENTORING_READ] })
    fireEvent.click(radio(SCHOLARS, 'none'))
    expect(level(SCHOLARS)).toBe('none')
    await waitFor(() => expect(lastSent()).toEqual([]))
  })

  it('Payments read at View by Check and Approve: No access takes both', async () => {
    await open({ permissions: ['payments_check', 'payments_approve'] })
    expect(level(PAYMENTS)).toBe('view')
    fireEvent.click(radio(PAYMENTS, 'none'))
    await waitFor(() => expect(lastSent()).toEqual([]))
  })

  it('locked while a capped extra is on; free when uncapped, or when the capped extra is off', async () => {
    const view = { permissions: ['scholars', 'award_withdraw_request'], keys_not_held: ['award_withdraw_request'] }
    await open({ ...view, removals_capped: true })
    expect(sw('admin.perm.award_withdraw_request.name').disabled).toBe(true)
    expect(radio(SCHOLARS, 'none').disabled).toBe(true)
    expect(radio(SCHOLARS, 'edit').disabled).toBe(false)              // the capped extra stays on at Change
    fireEvent.click(radio(SCHOLARS, 'none'))
    expect(level(SCHOLARS)).toBe('view')
    expect(asked()).not.toHaveBeenCalled()
    cleanup()
    await open(view)
    expect(radio(SCHOLARS, 'none').disabled).toBe(false)
    cleanup()
    await open({ ...view, permissions: ['scholars'], removals_capped: true })
    expect(radio(SCHOLARS, 'none').disabled).toBe(false)
  })
})

describe('d. the "Can be given" tags, from the server\'s given_as', () => {
  const POWERS = ['manage_team', 'payment_runs', 'payment_fallback', 'platform_sponsors', 'credit_approve']
  const GIVEN: Record<string, string[]> = {
    manage_team: ['team.edit'], payment_runs: [PAYMENTS_VIEW, 'payments_prepare'], payment_fallback: [],
    platform_sponsors: ['sponsors.platform_approve'], credit_approve: ['payments_approve'],
  }
  const lead = (givenAs?: Record<string, string[]>) => open({ role: 'org_admin',
    org_admin_powers: { held: true, powers: POWERS, ...(givenAs ? { given_as: givenAs } : {}) } })
  const tag = (p: string) => screen.queryByTestId(`perm-given-${p}`)?.textContent
  const at = (page: string, what: string) => `admin.permLayout.orgAdminPowers.at(page=${page};what=${what})`
  const givable = (...where: string[]) => `admin.permLayout.orgAdminPowers.givable(where=${where.join(', ')})`
  const KEPT = 'admin.permLayout.orgAdminPowers.kept'

  it('a mapped power shows where it can be given: a row level, or a row\'s switch', async () => {
    await lead(GIVEN)
    expect(tag('manage_team')).toBe(givable(at('admin.nav.reviewers', 'admin.permEditor.level.edit')))
    expect(tag('credit_approve')).toBe(givable(at(PAYMENTS, 'admin.perm.payments_approve.name')))
    expect(tag('platform_sponsors')).toBe(givable(at(SPONSORS, 'admin.permLayout.sponsorsPlatformApprove.name')))
  })

  it('a power given at both levels of one row reads once, at the higher', async () => {
    await lead(GIVEN)
    expect(tag('payment_runs')).toBe(givable(at(PAYMENTS, 'admin.permEditor.level.edit')))
    expect(tag('payment_runs')?.split(PAYMENTS)).toHaveLength(2)
  })

  it('an empty given_as reads "Organisation admin only"; so does the Invite an Admin line, which is always there', async () => {
    await lead(GIVEN)
    expect(tag('payment_fallback')).toBe(KEPT)
    expect(en.admin.permLayout.orgAdminPowers.kept).toBe('Organisation admin only')
    const list = screen.getByTestId('perm-org-admin-powers-list')
    expect(Array.from(list.querySelectorAll('[data-power]')).map((li) => li.getAttribute('data-power')))
      .toEqual([...POWERS, 'invite_admin'])
    expect(tag('invite_admin')).toBe(KEPT)
  })

  it('no given_as from the server (an older api): no power carries a tag', async () => {
    await lead()
    for (const p of POWERS) expect(tag(p)).toBeUndefined()
    // FLAGGED for the lead: the Invite an Admin line still reads "Organisation admin only" here. PowersRow
    // words it locally (it is a Team door, never in given_as), so it does not wait for the server's map.
    expect(tag('invite_admin')).toBe(KEPT)
  })
})

describe('e. the ceiling over today\'s keys: a held key the editor lacks, under capped removals', () => {
  const cases: [string, string, Partial<api.StaffPermissionsView>, Level][] = [
    ['see_all', APPLICATIONS, { permissions: ['see_all'], keys_not_held: ['see_all'] }, 'view'],
    ['scholars.approve', SCHOLARS, { permissions: ['scholars'], v2_held: ['scholars.approve'],
      v2_keys: served({ 'scholars.approve': v2('scholars.approve', 'not_held', true) }) }, 'edit'],
    ['payments_prepare', PAYMENTS, { permissions: ['payments_prepare'], keys_not_held: ['payments_prepare'] }, 'edit'],
    ['spending', SPENDING, { permissions: ['spending'], keys_not_held: ['spending'] }, 'edit'],
  ]
  it.each(cases)('%s: the row is locked where it stands and nothing is sent', async (_key, row, view, at) => {
    await open({ ...view, removals_capped: true })
    expect(level(row)).toBe(at)
    expect(within(radio(row, at)).getByTestId('perm-padlock')).toBeTruthy()
    const lower: Level[] = at === 'edit' ? ['none', 'view'] : ['none']
    for (const l of lower) {
      expect(radio(row, l).disabled).toBe(true)
      fireEvent.click(radio(row, l))
    }
    expect(level(row)).toBe(at)
    expect(asked()).not.toHaveBeenCalled()
  })

  it('see_all not held by the person either: View cannot be added', async () => {
    await open({ keys_not_held: ['see_all'] })
    expect(level(APPLICATIONS)).toBe('none')
    expect(radio(APPLICATIONS, 'view').disabled).toBe(true)
    expect(radio(APPLICATIONS, 'edit').disabled).toBe(true)
    fireEvent.click(radio(APPLICATIONS, 'view'))
    expect(asked()).not.toHaveBeenCalled()
  })
})

describe('f. choose(): a View that a kept key already brings is not sent', () => {
  it('Check held: Change then back to View sends no payments.view, and ends with no change', async () => {
    await open({ permissions: ['payments_check'] })
    expect(level(PAYMENTS)).toBe('view')
    fireEvent.click(radio(PAYMENTS, 'edit'))
    await waitFor(() => expect(lastSent()).toEqual(['payments_check', 'payments_prepare']))
    fireEvent.click(radio(PAYMENTS, 'view'))
    expect(level(PAYMENTS)).toBe('view')
    expect(screen.getByText('admin.permEditor.noChange(name=Staff One)')).toBeTruthy()
    expect(mockApi.saveStaffPermissions.mock.calls.every(([, set]) => !set.includes(PAYMENTS_VIEW))).toBe(true)
  })

  it('Spending held: View stores spending.view, as nothing kept brings it', async () => {
    await open({ permissions: ['spending'] })
    fireEvent.click(radio(SPENDING, 'view'))
    await waitFor(() => expect(lastSent()).toEqual([SPENDING_VIEW]))
  })
})

describe('g. View and change is refused when the editor lacks the Change key', () => {
  const cases: [string, string, Partial<api.StaffPermissionsView>][] = [
    ['sponsors.edit', SPONSORS, { v2_held: ['sponsors.view'], v2_keys: served({ 'sponsors.edit': v2('sponsors.edit', 'not_held') }) }],
    ['students.edit', APPLICATIONS, { permissions: ['see_all'], v2_keys: served({ 'students.edit': v2('students.edit', 'not_held') }) }],
    ['payments_prepare', PAYMENTS, { v2_held: [PAYMENTS_VIEW], keys_not_held: ['payments_prepare'] }],
    ['spending', SPENDING, { v2_held: [SPENDING_VIEW], keys_not_held: ['spending'] }],
  ]
  it.each(cases)('%s: the option is padlocked and disabled, from View and from No access', async (_key, row, view) => {
    await open(view)
    expect(level(row)).toBe('view')
    expect(radio(row, 'edit').disabled).toBe(true)
    expect(within(radio(row, 'edit')).getByTestId('perm-padlock')).toBeTruthy()
    fireEvent.click(radio(row, 'edit'))
    expect(level(row)).toBe('view')
    expect(asked()).not.toHaveBeenCalled()
    fireEvent.click(radio(row, 'none'))
    expect(radio(row, 'edit').disabled).toBe(true)
  })
})

describe('h. the Mentoring switch under Scholars', () => {
  it('needs Scholars View; on it sends mentoring.edit with its read', async () => {
    await open()
    expect(level(SCHOLARS)).toBe('none')
    expect(sw(MENTOR_SWITCH).disabled).toBe(true)
    expect(within(subRow(MENTORING)).getByTestId('perm-needs-view-note').textContent).toBe('admin.permEditor.needsView')
    fireEvent.click(radio(SCHOLARS, 'view'))
    expect(sw(MENTOR_SWITCH).disabled).toBe(false)
    fireEvent.click(sw(MENTOR_SWITCH))
    await waitFor(() => expect(lastSent()).toEqual(['scholars', MENTORING, MENTORING_READ]))
  })

  it('stays on from View and change back to View; Scholars at No access clears it', async () => {
    await open({ permissions: ['scholars'], v2_held: ['scholars.approve', MENTORING, MENTORING_READ] })
    expect(level(SCHOLARS)).toBe('edit')
    expect(isOn(MENTOR_SWITCH)).toBe(true)
    fireEvent.click(radio(SCHOLARS, 'view'))
    expect(isOn(MENTOR_SWITCH)).toBe(true)
    await waitFor(() => expect([...(lastSent() ?? [])].sort()).toEqual([MENTORING, MENTORING_READ, 'scholars']))
    fireEvent.click(radio(SCHOLARS, 'none'))
    expect(isOn(MENTOR_SWITCH)).toBe(false)
    expect(sw(MENTOR_SWITCH).disabled).toBe(true)
    await waitFor(() => expect(lastSent()).toEqual([]))
  })
})
