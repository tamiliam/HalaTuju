/**
 * @jest-environment jsdom
 *
 * TD-921 — web = API parity for the "Manage applications" switch (`students.manage`).
 *
 *  * the web door `manage_applications` is the API's (`staff_tables.DOOR_KEYS`);
 *  * the Team > Permissions layout lists the key under Applications;
 *  * Reopen, Cancel reopen and the Close card draw only from the SERVED flags
 *    (`can_reopen_decision`, `can_close_pre_award`), never from the role (super or otherwise);
 *  * [H] the Allow more uploads control draws only from the served `can_grant_uploads`, and its web route is the API's.
 */
import { screen } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit, cockpitLoaded } from '@/test/renderCockpit'
import { closeOffer, POST_AWARD_STATUSES } from '@/lib/closeOffer'
import { DOOR_KEYS } from '@/lib/pageDoors'
import { LAYOUT_KEYS } from '@/lib/permissionLayout'
import { pyDictOfSeqs, readApi } from '@/test/apiSource'
import { readWeb } from '@/test/sourceGuard'
import { buildDocument } from '@/test/adminApplicationDetail'
import * as adminApi from '@/lib/admin-api'

installCockpitConsoleGuard()

const WRITER = { can_write: true, can_cancel_decline: true, can_tranche: true }
const reopenBtn = () => screen.queryByRole('button', { name: 'admin.scholarship.recordVerdict.reopen' })
const cancelReopenBtn = () => screen.queryByRole('button', { name: 'admin.scholarship.recordVerdict.cancelReopen' })
const closeCard = () => screen.queryByText('admin.closure.title')

describe('the door and the key match the API', () => {
  it('pageDoors.manage_applications is the API door', () => {
    const doors = pyDictOfSeqs(readApi('apps/courses/staff_tables.py'), 'DOOR_KEYS')
    expect(doors.manage_applications).toEqual(['students.manage'])
    expect(DOOR_KEYS.manage_applications).toEqual(doors.manage_applications)
  })
  it('the permissions layout lists students.manage', () => {
    expect(LAYOUT_KEYS).toContain('students.manage')
  })
  it('the API catalogue gives the key the manage tier', () => {
    expect(readApi('apps/courses/staff_permissions_v2.py')).toMatch(/'students\.manage':\s+\(PROGRAMME, 'students', MANAGE, LEAD_ONLY\)/)
  })
})

describe('Reopen and Cancel reopen follow the served can_reopen_decision, never the role', () => {
  it.each([
    ['super', false, false],
    ['org_admin', true, true],
    ['reviewer', true, true],
    ['org_admin', false, false],
  ] as const)('%s with can_reopen_decision=%s: Reopen shows=%s', async (role, flag, shows) => {
    renderCockpit({ role, writes: { ...WRITER, can_reopen_decision: flag }, stage: 'awaiting_qc',
      build: { outcome: 'recommend' } })
    await cockpitLoaded()
    expect(!!reopenBtn()).toBe(shows)
  })

  it.each([
    ['super', false, false],
    ['org_admin', true, true],
  ] as const)('%s with can_reopen_decision=%s: Cancel reopen shows=%s', async (role, flag, shows) => {
    renderCockpit({ role, writes: { ...WRITER, can_reopen_decision: flag }, stage: 'interviewing',
      build: { decision_reopened_at: '2026-11-19T09:00:00+08:00', decision_reopen_reason: 'x' } })
    await cockpitLoaded()
    expect(!!cancelReopenBtn()).toBe(shows)
  })
})

describe('Close follows the served can_close_pre_award at BOTH stages', () => {
  it.each([
    ['super', false, false],
    ['org_admin', true, true],
  ] as const)('pre-award, %s with the flag %s: card shows=%s', async (role, flag, shows) => {
    renderCockpit({ role, writes: { ...WRITER, can_close_pre_award: flag }, stage: 'submitted' })
    await cockpitLoaded()
    expect(!!closeCard()).toBe(shows)
  })
  it('post-award statuses are hidden without the flag and shown with it', () => {
    for (const status of ['active', 'maintenance']) {
      expect(closeOffer(status, false).show).toBe(false)
      expect(closeOffer(status, true).show).toBe(true)
    }
    expect(POST_AWARD_STATUSES).toContain('active')
  })
})

describe('[H] Allow more uploads: the control follows the served can_grant_uploads, and the route is the API\'s', () => {
  const api = adminApi as jest.Mocked<typeof adminApi>
  const slots = { grant_max_each: 4, grant_max_total: 8, slots: [{ doc_type: 'salary_slip', household_member: 'father',
    request_code: '', uploads: 4, granted: 0, allowed_left: 0, grants: [], grant_open: true, can_grant: true }] }
  const doc = () => buildDocument('salary_slip', { id: 91, household_member: 'father', download_url: null })
  // the link's accessible name names the document (review round 1); this test's t answers the bare key
  const grantBtn = () => screen.queryByRole('button', { name: 'admin.scholarship.allowMore.linkFor' })

  it.each([
    ['super', false, false],
    ['org_admin', true, true],
    ['reviewer', true, true],
    ['org_admin', false, false],
  ] as const)('%s with can_grant_uploads=%s: the button shows=%s', async (role, flag, shows) => {
    api.getAllowMoreSlots.mockResolvedValue(slots)
    renderCockpit({ role, writes: { ...WRITER, can_grant_uploads: flag }, stage: 'interviewing', build: { documents: [doc()] } })
    await cockpitLoaded()
    if (shows) expect(await screen.findByRole('button', { name: 'admin.scholarship.allowMore.linkFor' })).toBeTruthy()
    else expect(grantBtn()).toBeNull()
    // The slots are fetched only for who is served the flag (the route stays off every other cockpit load).
    expect(api.getAllowMoreSlots).toHaveBeenCalledTimes(shows ? 1 : 0)
  })

  it('the web route is the API route, and the flag is served by the case detail', () => {
    const urls = readApi('apps/scholarship/urls_upload_grants.py')
    expect(urls).toContain("path('admin/scholarship/applications/<int:pk>/documents/allow-more/'")
    const client = readWeb('src/lib/admin-api/uploadGrants.ts', 'the allow-more client')
    expect(client).toContain('`/api/v1/admin/scholarship/applications/${id}/documents/allow-more/`')
    expect(readApi('apps/scholarship/views_admin/base.py')).toContain("'can_grant_uploads': may_grant_uploads(admin, app)")
  })

  it('the control is never drawn from the role', () => {
    const drawer = readWeb('src/app/admin/scholarship/[id]/view/DocumentsDrawer.tsx', 'the drawer')
    const dialog = readWeb('src/app/admin/scholarship/[id]/view/AllowMoreDialog.tsx', 'the dialog')
    const row = readWeb('src/app/admin/scholarship/[id]/view/AllowMoreRow.tsx', 'the row')
    for (const src of [drawer, dialog, row]) expect(src).not.toMatch(/isSuper|hasPerm\(|holdsDoor\(/)
  })
})
