/**
 * @jest-environment jsdom
 *
 * Sprint M2b (D9), laid out BY PAGE in sprint M2d: the v2 PAGE keys sit in the Organisation and Programme
 * boxes (`lib/permissionLayout.ts`) — TD-965 B2: every page a three-way (No access / View / View and change), extra
 * switches only for approvals — the ones the server lets nobody here store drawn disabled with a padlock under ONE legend
 * line, the `never_grantable` and `alias` keys not drawn at all but kept in the saved set. The set is one list
 * (today's keys + the stored page keys); Reset weighs the page part against the role's own (`v2_preset`, or
 * the Admins table's `table_presets`). Nothing here re-derives who may hold what: `grantable`, `reason`,
 * `held` and `v2_gaps` are served.
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import PermissionEditor from './PermissionEditor'
import PermissionHistory from './PermissionHistory'
import PermissionChips from './PermissionChips'
import { permName } from './permName'
import * as api from '@/lib/admin-api/admins'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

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
const PRESET_V2 = ['invitations.view', 'team.view', 'sponsors.view', 'sponsors.edit']
const k = (key: string, grantable: boolean, reason: api.StaffV2Key['reason'], held = false): api.StaffV2Key => ({
  key, page: key.split('.')[0], level: key.split('.')[1], grantable, reason, held,
})
const GROUPS: api.StaffV2Group[] = [
  { group: 'organisation', keys: [
    k('invitations.view', true, null), k('invitations.edit', false, 'not_held'), k('team.view', true, null),
    k('sponsors.view', true, null), k('sponsors.edit', true, null), k('billing.edit', false, 'never_grantable')] },
  // TD-965 B2: the programme keys the server serves beside today's keys (the aliases are served, never drawn).
  { group: 'programme', keys: [k('students.view', false, 'alias', true), k('scholars.view', false, 'alias', true),
    k('students.edit', true, null), k('scholars.approve', true, null), k('payments.view', true, null),
    k('spending.view', true, null), k('spending.edit', true, null)] },
]
const ADMIN: api.StaffPermissionsView = {
  id: 9, name: 'Staff One', role: 'admin', is_active: true, editable: true,
  preset: ['see_all', 'scholars', 'spending', 'payments_prepare'],
  permissions: ['see_all', 'scholars', 'spending', 'payments_prepare'], custom: false, keys: KEYS,
  tables: ['admins'], v2_keys: GROUPS, v2_held: PRESET_V2, v2_preset: PRESET_V2,
  table_presets: { admins: ['see_all', 'scholars', 'spending', 'payments_prepare', ...PRESET_V2], reviewers: ['review'] },
}
const plan = (over: Partial<api.StaffPermissionsPlan>): api.StaffPermissionsPlan => ({
  id: 9, role: 'admin', dry_run: true, changed: true, permissions: ADMIN.permissions, custom: true,
  added: [], removed: [], consequences: [], v2_held: PRESET_V2, ...over,
})
const name = (key: string) => permName((x, p) => (p ? `${x}(${Object.entries(p).map(([a, b]) => `${a}=${b}`).join(';')})` : x), key)
/** A page's three-way (named by the sidebar's label) and one of its options. */
const radio = (page: string, level: 'none' | 'view' | 'edit') => within(screen.getByRole('radiogroup', { name: page }))
  .getByRole('radio', { name: `admin.permEditor.level.${level}` }) as HTMLButtonElement
const level = (page: string) => (['none', 'view', 'edit'] as const)
  .find((l) => radio(page, l).getAttribute('aria-checked') === 'true')
const SPONSORS = 'admin.sponsors.nav'
const INVITATIONS = 'admin.nav.invitations'
const TEAM = 'admin.nav.reviewers'
const APPLICATIONS = 'admin.scholarship.nav'
const SCHOLARS = 'admin.scholars.nav'
const PAYMENTS = 'admin.payments.title'
const SPENDING = 'admin.spending.nav'

async function open(view: api.StaffPermissionsView = ADMIN, table?: 'admins' | 'reviewers') {
  mockApi.getStaffPermissions.mockResolvedValue(view)
  render(<PermissionEditor adminId={9} name="Staff One" token="tok" table={table} />)
  await waitFor(() => expect(screen.getByTestId('permission-editor')).toBeTruthy())
}

beforeEach(() => { jest.clearAllMocks(); mockApi.saveStaffPermissions.mockResolvedValue(plan({})) })
afterEach(cleanup)

it('draws each page once, in its box; a locked option with a padlock under one legend; hidden keys not drawn', async () => {
  await open()
  const org = screen.getByTestId('perm-box-organisation')
  expect(within(org).getByText('admin.permLayout.box.organisation')).toBeTruthy()
  expect(within(org).getByRole('radiogroup', { name: INVITATIONS })).toBeTruthy()
  // Team is a three-way too; `team.edit` is not served, so its "View and change" is disabled.
  expect(level(TEAM)).toBe('view')
  expect(radio(TEAM, 'view').disabled).toBe(false)
  expect(radio(TEAM, 'none').disabled).toBe(false)
  expect(radio(TEAM, 'edit').disabled).toBe(true)
  expect(level(SPONSORS)).toBe('edit')
  // D4: Invitations' "View and change" is not_held (M3c A12) — that option alone disabled, with a padlock; off (not held).
  expect(level(INVITATIONS)).toBe('view')
  expect(radio(INVITATIONS, 'edit').disabled).toBe(true)
  expect(radio(INVITATIONS, 'view').disabled).toBe(false)
  expect(radio(INVITATIONS, 'none').disabled).toBe(false)
  expect(within(radio(INVITATIONS, 'edit')).getByTestId('perm-padlock')).toBeTruthy()
  expect(screen.getAllByTestId('perm-legend')).toHaveLength(1)
  expect(screen.getByTestId('perm-legend').textContent).toBe('admin.permEditor.notAssignable')
  // D3: never_grantable and alias keys are not drawn; the old key's row stands in (Applications is see_all).
  for (const key of ['billing.edit', 'students.view']) expect(screen.queryByRole('switch', { name: name(key) })).toBeNull()
  expect(screen.queryByText('admin.billing.title')).toBeNull()                 // the row has nothing served
  expect(level(APPLICATIONS)).toBe('view')
  // D6: no Pages heading, no group headings, no reasons, no "Custom".
  for (const gone of [/admin\.permV2\.(title|intro|group|reason)/, /admin\.permEditor\.custom/]) {
    expect(screen.queryAllByText(gone)).toHaveLength(0)
  }
  expect(screen.queryByTestId('perm-other')).toBeNull()                        // every served key is placed
  expect(mockApi.saveStaffPermissions).not.toHaveBeenCalled()
})

it('the three-way sends the right set: View and change, View, then No access', async () => {
  await open({ ...ADMIN, v2_held: ['invitations.view', 'team.view'] })
  const base = [...ADMIN.permissions, 'invitations.view', 'team.view']
  expect(level(SPONSORS)).toBe('none')
  fireEvent.click(radio(SPONSORS, 'edit'))
  expect(level(SPONSORS)).toBe('edit')
  await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
    [...base, 'sponsors.view', 'sponsors.edit'], true, { token: 'tok' }))
  fireEvent.click(radio(SPONSORS, 'view'))
  expect(level(SPONSORS)).toBe('view')
  await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
    [...base, 'sponsors.view'], true, { token: 'tok' }))
  fireEvent.click(radio(SPONSORS, 'none'))                    // back to the set it holds: nothing to ask
  expect(level(SPONSORS)).toBe('none')
  expect(screen.getByText('admin.permEditor.noChange(name=Staff One)')).toBeTruthy()
  expect(mockApi.saveStaffPermissions).toHaveBeenCalledTimes(2)
})

it('"No access" clears the whole page, and the locked option never moves', async () => {
  await open()
  fireEvent.click(radio(SPONSORS, 'none'))
  await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
    [...ADMIN.permissions, 'invitations.view', 'team.view'], true, { token: 'tok' }))
  fireEvent.click(radio(INVITATIONS, 'edit'))                 // disabled: nothing happens
  expect(level(INVITATIONS)).toBe('view')
})

it('hidden keys are never drawn yet still saved as held', async () => {
  await open({ ...ADMIN, v2_held: [...PRESET_V2, 'billing.edit'] })
  expect(screen.queryByRole('switch', { name: name('billing.edit') })).toBeNull()
  fireEvent.click(radio(TEAM, 'none'))
  await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
    [...ADMIN.permissions, 'invitations.view', 'sponsors.view', 'sponsors.edit', 'billing.edit'], true, { token: 'tok' }))
})

it('Reset weighs the page part against the role\'s own', async () => {
  await open()
  const reset = () => screen.getByTestId('perm-reset') as HTMLButtonElement
  fireEvent.click(radio(TEAM, 'none'))
  await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenCalled())
  expect(reset().disabled).toBe(false)
  fireEvent.click(reset())
  expect(level(TEAM)).toBe('view')
  expect(screen.getByText('admin.permEditor.reset(preset=admin.role.admin)')).toBeTruthy()
})

it('opened from the Admins table, the served table preset (with its page keys) is the preset', async () => {
  await open(ADMIN, 'admins')
  expect((screen.getByTestId('perm-reset') as HTMLButtonElement).disabled).toBe(true)
  fireEvent.click(radio(SPONSORS, 'view'))
  expect((screen.getByTestId('perm-reset') as HTMLButtonElement).disabled).toBe(false)
  await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenCalled())
})

it('opened from the Reviewers table, no page keys are drawn', async () => {
  await open({ ...ADMIN, role: 'reviewer', tables: ['admins', 'reviewers'], permissions: ['review'] }, 'reviewers')
  expect(screen.queryByTestId('perm-section-admins')).toBeNull()
  expect(screen.queryByRole('radiogroup')).toBeNull()
})

it('a save keeps the page keys the server answers with', async () => {
  mockApi.saveStaffPermissions.mockResolvedValue(plan({ dry_run: false, v2_held: ['invitations.view', 'sponsors.view'] }))
  await open()
  fireEvent.click(radio(TEAM, 'none'))
  await waitFor(() => expect((screen.getByText('admin.permEditor.save') as HTMLButtonElement).disabled).toBe(false))
  fireEvent.click(screen.getByText('admin.permEditor.save'))
  await waitFor(() => expect(level(SPONSORS)).toBe('view'))
  expect(level(TEAM)).toBe('none')
})

it('an older api with no page keys draws only the rows over today\'s keys and sends today\'s keys as before', async () => {
  await open({ ...ADMIN, v2_keys: undefined, v2_held: undefined, v2_preset: undefined })
  // TD-965 B2: Applications and Scholars stand on today's keys alone; Payments and Spending need a served View.
  expect(screen.getAllByRole('radiogroup').map((g) => g.getAttribute('aria-label'))).toEqual([APPLICATIONS, SCHOLARS])
  expect(screen.queryByTestId('perm-legend')).toBeNull()
  expect(level(APPLICATIONS)).toBe('view')
  expect(radio(APPLICATIONS, 'edit').disabled).toBe(true)          // `students.edit` is not served
  fireEvent.click(radio(APPLICATIONS, 'none'))
  await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
    ['scholars', 'spending', 'payments_prepare'], true, { token: 'tok' }))
})

describe('D5: the boxes count and collapse', () => {
  it('"N of M on" moves with the working set; a locked control is not counted', async () => {
    await open()
    // Invitations, Team, Sponsors: a three-way each, counted once, all on (Team's change is not served).
    expect(screen.getByTestId('perm-box-organisation-count').textContent).toBe('admin.permEditor.boxCount(n=3;m=3)')
    // Applications, Scholars + 2, Payments' 3, Spending: eight; Applications, Scholars, Prepare, Spending on.
    expect(screen.getByTestId('perm-box-programme-count').textContent).toBe('admin.permEditor.boxCount(n=4;m=8)')
    fireEvent.click(radio(TEAM, 'none'))
    fireEvent.click(radio(SPONSORS, 'view'))                  // still on: a three-way is on unless "No access"
    expect(screen.getByTestId('perm-box-organisation-count').textContent).toBe('admin.permEditor.boxCount(n=2;m=3)')
    fireEvent.click(radio(INVITATIONS, 'none'))
    expect(screen.getByTestId('perm-box-organisation-count').textContent).toBe('admin.permEditor.boxCount(n=1;m=3)')
  })

  it('both open on load; collapsing hides the rows and keeps the working set', async () => {
    await open()
    const box = screen.getByTestId('perm-box-organisation')
    const head = within(box).getByRole('button', { expanded: true })
    fireEvent.click(radio(TEAM, 'none'))
    fireEvent.click(head)
    expect(head.getAttribute('aria-expanded')).toBe('false')
    expect(screen.queryByRole('radiogroup', { name: TEAM })).toBeNull()   // hidden rows leave the tree
    expect(screen.getByTestId('perm-box-programme').querySelector('[aria-expanded="true"]')).toBeTruthy()
    fireEvent.click(head)
    expect(level(TEAM)).toBe('none')
    expect(screen.getAllByText('admin.permEditor.changed').length).toBeGreaterThan(0)
  })
})

describe('D7: the Scholars note, as the server tells it', () => {
  const note = () => screen.queryByTestId('perm-scholars-note')

  it('at rest from v2_gaps; while changed from the dry run', async () => {
    mockApi.saveStaffPermissions.mockResolvedValue(plan({ v2_gaps: ['announcements', 'surveys'],
      consequences: ['scholars_needed'] }))
    await open({ ...ADMIN, v2_gaps: ['surveys'] })
    expect(note()?.textContent).toBe('admin.permEditor.scholarsNote(pages=admin.permV2.page.surveys)')
    fireEvent.click(radio(TEAM, 'none'))
    await waitFor(() => expect(note()?.textContent).toBe(
      'admin.permEditor.scholarsNote(pages=admin.permV2.page.announcements, admin.permV2.page.surveys)'))
    // Said once, by the note: the save bar's line does not repeat it (M2d review fix).
    expect(screen.getByRole('status').textContent).not.toContain('scholars_needed')
    expect(screen.getByRole('status').textContent).toContain('admin.permEditor.nothingElse')
    expect((screen.getByText('admin.permEditor.save') as HTMLButtonElement).disabled).toBe(false)   // not a refusal
  })

  it('a change that closes the gap clears it; none served, none shown', async () => {
    mockApi.saveStaffPermissions.mockResolvedValue(plan({ v2_gaps: [] }))
    await open({ ...ADMIN, v2_gaps: ['surveys'] })
    fireEvent.click(radio(TEAM, 'none'))
    await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenCalled())
    await waitFor(() => expect(note()).toBeNull())
    cleanup()
    await open()
    expect(note()).toBeNull()
  })

  it('a fixed card shows no note, no legend and no save bar', async () => {
    // As the server serves a fixed card: each key's `held` says what opens today.
    const asHeld = GROUPS.map((g) => ({ ...g, keys: g.keys.map((x) => ({ ...x, held: x.held || PRESET_V2.includes(x.key) })) }))
    await open({ ...ADMIN, editable: false, v2_gaps: ['surveys'], v2_keys: asHeld })
    expect(note()).toBeNull()
    expect(screen.queryByTestId('perm-legend')).toBeNull()
    expect(screen.queryByTestId('perm-save-bar')).toBeNull()
    expect(radio(SPONSORS, 'view').disabled).toBe(true)
    expect(level(SPONSORS)).toBe('edit')                    // D4: shows what it holds
    expect(screen.getAllByRole('radio').every((b) => (b as HTMLButtonElement).disabled)).toBe(true)
  })
})

describe('permName: a v2 page key reads "<page>: <level>"', () => {
  it('words both kinds of key', () => {
    expect(name('see_all')).toBe('admin.perm.see_all.name')
    expect(name('sponsors.edit')).toBe(
      'admin.permV2.name(page=admin.permV2.page.sponsors;level=admin.permV2.level.edit)')
    expect(name('mentor.assigned')).toBe('admin.mentors.switches.assigned')   // S6d part 3b: its own name
    expect(name('mentor.super')).toBe('admin.mentors.switches.super')         // S6d part 3c: the history row's name
  })

  it('has every page and level in all three languages', () => {
    const pages = ['invitations', 'team', 'sources', 'sponsors', 'billing', 'requests', 'settings', 'students',
      'scholars', 'contracts', 'programmes', 'announcements', 'surveys', 'development', 'mentoring', 'payments',
      'spending']
    for (const m of [en, ms, ta]) {
      const v2 = (m as { admin: { permV2: Record<string, Record<string, string> | string> } }).admin.permV2
      expect(Object.keys(v2.page as object).sort()).toEqual([...pages].sort())
      expect(Object.keys(v2.level as object).sort()).toEqual(['approve', 'check', 'edit', 'prepare', 'view'])
      expect(v2.group).toBeUndefined()            // M2d D6: no group headings, no reasons
      expect(v2.reason).toBeUndefined()
    }
  })

  it('the history and the chips word a v2 key', () => {
    render(<PermissionHistory name="Staff One" role="admin" rows={[{ kind: 'edit', role: 'admin', before: [],
      after: ['team.view'], added: ['team.view'], removed: [], at: '2026-11-12T00:00:00Z', by: '', by_super: false,
      by_migration: true }]} />)
    expect(screen.getByText(`admin.permHistory.on(perm=${name('team.view')})`)).toBeTruthy()
    render(<PermissionChips row={{ custom: true, permissions_added: [], permissions_removed: ['surveys.edit'] }} />)
    expect(screen.getByText(name('surveys.edit'))).toBeTruthy()
  })
})

describe('S2 / M4a: Organisation admin powers and the Payments row', () => {
  const POWERS = ['manage_team', 'pay_bill', 'approve_requests', 'payment_runs', 'payment_fallback', 'platform_sponsors',
    'credit_approve', 'vircle_id']
  const KEY = ['organisation', 'admin'].join('.')
  const VIEW = ['payments', 'view'].join('.')
  const powersSwitch = () => screen.getByRole('switch', { name: 'admin.permLayout.orgAdminPowers.name' }) as HTMLButtonElement
  const LEAD: api.StaffPermissionsView = { ...ADMIN, role: 'org_admin', permissions: ['see_all', 'scholars', 'manage_team'],
    preset: ['see_all', 'scholars', 'manage_team'], org_admin_powers: { held: true, powers: POWERS } }

  it('an organisation admin\'s card: the powers switch with its served list, then Invite an Admin; Payments worded, no controls', async () => {
    await open(LEAD)
    expect(powersSwitch().getAttribute('aria-checked')).toBe('true')
    expect(powersSwitch().disabled).toBe(false)
    const list = screen.getByTestId('perm-org-admin-powers-list')
    expect(Array.from(list.querySelectorAll('[data-power]')).map((li) => li.getAttribute('data-power'))).toEqual([...POWERS, 'invite_admin'])    // the card adds the Team door's power last
    expect(list.querySelectorAll('li')[0].textContent).toBe('admin.permLayout.orgAdminPowers.power.manage_team')
    const row = screen.getByTestId('perm-box-programme').querySelector('[data-row="payments"]') as HTMLElement
    expect(row.getAttribute('data-worded')).toBe('true')
    expect(within(row).getByText('admin.permLayout.payments.withPowers')).toBeTruthy()
    expect(within(row).queryByRole('switch')).toBeNull()
    expect(within(row).queryByRole('radiogroup')).toBeNull()
    expect(screen.queryByRole('radiogroup', { name: PAYMENTS })).toBeNull()
    expect(screen.queryByRole('switch', { name: 'admin.perm.payments_prepare.name' })).toBeNull()
    expect(mockApi.saveStaffPermissions).not.toHaveBeenCalled()
  })

  it('unticking the powers asks with the set minus the key; ticking back is no change', async () => {
    await open(LEAD)
    fireEvent.click(powersSwitch())
    expect(powersSwitch().getAttribute('aria-checked')).toBe('false')
    await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
      [...LEAD.permissions, ...PRESET_V2], true, { token: 'tok' }))
    fireEvent.click(powersSwitch())
    expect(screen.getByText('admin.permEditor.noChange(name=Staff One)')).toBeTruthy()
    expect(mockApi.saveStaffPermissions).toHaveBeenCalledTimes(1)
  })

  it('a fixed card draws the powers as held, disabled; a team card has no powers row', async () => {
    await open({ ...LEAD, editable: false })
    expect(powersSwitch().getAttribute('aria-checked')).toBe('true')
    expect(powersSwitch().disabled).toBe(true)
    cleanup()
    await open()
    expect(screen.queryByTestId('perm-org-admin-powers')).toBeNull()
    expect(screen.getByTestId('perm-box-programme').querySelector('[data-worded]')).toBeNull()
  })

  // Rewritten (was "View is on and locked while Prepare is on"): B2 removed that lock by design. Prepare is the
  // row's "View and change" and the three-way reads it; picking View takes Prepare away and stores View alone.
  it('Payments reads View and change while Prepare is held; View drops Prepare and stores payments.view', async () => {
    await open()
    expect(level(PAYMENTS)).toBe('edit')
    expect(radio(PAYMENTS, 'view').disabled).toBe(false)            // no longer locked while Prepare is on
    expect(screen.queryAllByText('admin.permEditor.changed')).toHaveLength(0)
    fireEvent.click(radio(PAYMENTS, 'view'))
    expect(level(PAYMENTS)).toBe('view')
    await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
      ['see_all', 'scholars', 'spending', ...PRESET_V2, VIEW], true, { token: 'tok' }))
    fireEvent.click(radio(PAYMENTS, 'none'))
    await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
      ['see_all', 'scholars', 'spending', ...PRESET_V2], true, { token: 'tok' }))
    expect(mockApi.saveStaffPermissions.mock.calls.every(([, set]) => !set.includes(KEY))).toBe(true)
  })
})

describe('S4: the Scholars row — No access / View scholars / Manage scholar files, and the withdrawal switches', () => {
  const MANAGE = 'scholars.approve'
  const withHeld = (held: boolean): api.StaffV2Group[] => GROUPS.map((g) => ({ ...g,
    keys: g.keys.map((x) => (x.key === MANAGE ? { ...x, held } : x)) }))
  const row = () => screen.getByTestId('perm-box-programme').querySelector('[data-row="scholars"]') as HTMLElement
  const NO_VIEW = ['see_all', 'spending', 'payments_prepare']
  const manageOnly = { ...ADMIN, permissions: NO_VIEW, v2_keys: withHeld(true), v2_held: [...PRESET_V2, MANAGE] }

  it('the three-way, then the two withdrawal switches in order, drawn once', async () => {
    await open()
    expect(Array.from(row().querySelectorAll('[data-key]')).map((n) => n.getAttribute('data-key')))
      .toEqual(['award_withdraw_request', 'award_withdraw_approve'])
    expect(within(row()).getAllByRole('radiogroup')).toHaveLength(1)
    expect(within(row()).getAllByRole('switch')).toHaveLength(2)
  })

  it('View alone: reads View, the options free, no "needs View" line', async () => {
    await open({ ...ADMIN, v2_keys: withHeld(false) })
    expect(level(SCHOLARS)).toBe('view')
    for (const l of ['none', 'view', 'edit'] as const) expect(radio(SCHOLARS, l).disabled).toBe(false)
    expect(screen.queryByTestId('perm-needs-view-note')).toBeNull()
  })

  // Rewritten (was "a row holding Manage: View is on and locked with the scholarsBrought line"): that line no
  // longer exists. Holding Manage now reads View and change; View drops Manage, No access drops both.
  it('holding Manage reads View and change; View drops Manage, and No access drops both', async () => {
    await open({ ...ADMIN, v2_keys: withHeld(true), v2_held: [...PRESET_V2, MANAGE] })
    expect(level(SCHOLARS)).toBe('edit')
    expect(radio(SCHOLARS, 'view').disabled).toBe(false)           // no longer locked on beside Manage
    expect(screen.queryAllByText('admin.permEditor.changed')).toHaveLength(0)
    fireEvent.click(radio(SCHOLARS, 'view'))
    expect(level(SCHOLARS)).toBe('view')
    await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
      ['see_all', 'spending', 'payments_prepare', ...PRESET_V2, 'scholars'], true, { token: 'tok' }))
    fireEvent.click(radio(SCHOLARS, 'none'))
    expect(level(SCHOLARS)).toBe('none')
    await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
      [...NO_VIEW, ...PRESET_V2], true, { token: 'tok' }))
  })

  it('View and change brings View; going back to View keeps it; No access takes both away', async () => {
    await open({ ...ADMIN, permissions: NO_VIEW, v2_keys: withHeld(false) })
    expect(level(SCHOLARS)).toBe('none')
    fireEvent.click(radio(SCHOLARS, 'edit'))
    expect(level(SCHOLARS)).toBe('edit')
    await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
      [...NO_VIEW, ...PRESET_V2, 'scholars', MANAGE], true, { token: 'tok' }))
    fireEvent.click(radio(SCHOLARS, 'view'))
    expect(level(SCHOLARS)).toBe('view')
    await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
      [...NO_VIEW, ...PRESET_V2, 'scholars'], true, { token: 'tok' }))
    fireEvent.click(radio(SCHOLARS, 'none'))
    expect(screen.getByText('admin.permEditor.noChange(name=Staff One)')).toBeTruthy()
  })

  it('a withdrawal switch is off, disabled and says why while Scholars is at No access', async () => {
    await open({ ...ADMIN, permissions: NO_VIEW, v2_keys: withHeld(false) })
    expect((screen.getByRole('switch', { name: 'admin.perm.award_withdraw_request.name' }) as HTMLButtonElement).disabled).toBe(true)
    expect(within(row()).getAllByTestId('perm-needs-view-note').map((n) => n.textContent))
      .toEqual(['admin.permEditor.needsView', 'admin.permEditor.needsView'])
    fireEvent.click(radio(SCHOLARS, 'view'))
    expect(within(row()).queryByTestId('perm-needs-view-note')).toBeNull()
    expect((screen.getByRole('switch', { name: 'admin.perm.award_withdraw_request.name' }) as HTMLButtonElement).disabled).toBe(false)
  })

  it('a hand-made Manage-only row reads View and change (as the server does), and is not marked changed', async () => {
    await open(manageOnly)
    expect(level(SCHOLARS)).toBe('edit')
    expect(screen.queryAllByText('admin.permEditor.changed')).toHaveLength(0)
  })

  it('a fixed card draws View and change held, with every option disabled', async () => {
    await open({ ...manageOnly, editable: false })
    expect(level(SCHOLARS)).toBe('edit')
    for (const l of ['none', 'view', 'edit'] as const) expect(radio(SCHOLARS, l).disabled).toBe(true)
  })
})

describe('TD-965 (owner, 12 Dec 2026): a viewer whose removals are capped may not take away a key they lack', () => {
  // Team is held by the person but not by the viewer: served `not_held`, held true.
  const teamNotHeld = (): api.StaffV2Group[] => [
    { group: 'organisation', keys: [
      k('invitations.view', true, null), k('invitations.edit', false, 'not_held'),
      k('team.view', false, 'not_held', true), k('sponsors.view', true, null), k('sponsors.edit', true, null)] },
  ]

  it('uncapped: the held not_held key may still be taken away', async () => {
    await open({ ...ADMIN, v2_keys: teamNotHeld() })
    expect(level(TEAM)).toBe('view')
    expect(radio(TEAM, 'none').disabled).toBe(false)
    fireEvent.click(radio(TEAM, 'none'))
    await waitFor(() => expect(mockApi.saveStaffPermissions).toHaveBeenLastCalledWith(9,
      [...ADMIN.permissions, 'invitations.view', 'sponsors.view', 'sponsors.edit'], true, { token: 'tok' }))
  })

  it('capped: Team View is padlocked and No access is blocked, and nothing is asked', async () => {
    await open({ ...ADMIN, v2_keys: teamNotHeld(), removals_capped: true })
    expect(level(TEAM)).toBe('view')
    expect(within(radio(TEAM, 'view')).getByTestId('perm-padlock')).toBeTruthy()
    expect(radio(TEAM, 'view').disabled).toBe(true)
    expect(radio(TEAM, 'none').disabled).toBe(true)
    fireEvent.click(radio(TEAM, 'none'))
    expect(level(TEAM)).toBe('view')
    expect(mockApi.saveStaffPermissions).not.toHaveBeenCalled()
  })

  it('capped: one of today\'s keys in keys_not_held blocks View and No access even when the person holds it', async () => {
    await open({ ...ADMIN, keys_not_held: ['spending'], removals_capped: true })
    expect(level(SPENDING)).toBe('edit')
    expect(within(radio(SPENDING, 'edit')).getByTestId('perm-padlock')).toBeTruthy()
    expect(radio(SPENDING, 'view').disabled).toBe(true)
    expect(radio(SPENDING, 'none').disabled).toBe(true)
    fireEvent.click(radio(SPENDING, 'none'))
    expect(level(SPENDING)).toBe('edit')
    expect(mockApi.saveStaffPermissions).not.toHaveBeenCalled()
  })

  it('uncapped: the same held key in keys_not_held may be taken away', async () => {
    await open({ ...ADMIN, keys_not_held: ['spending'] })
    expect(level(SPENDING)).toBe('edit')
    expect(radio(SPENDING, 'view').disabled).toBe(false)
    expect(radio(SPENDING, 'none').disabled).toBe(false)
  })
})
