/**
 * @jest-environment jsdom
 *
 * TD-921 [H]: "Allow more uploads" on the cockpit document row.
 *  * hidden without the served `can_grant_uploads` (and the route is never called);
 *  * TD-NEW-grant-button-closed-case: nothing drawn where the slot's served `grant_open` is false;
 *    at the limit the line carries an inline "Allow more uploads" link (no separate button);
 *    every extra used: the limit line says none are left, with no link;
 *  * shown at the limit; the number picker offers exactly 1..min(each, total - granted), both SERVED;
 *  * a reason under 10 characters blocks the submit; each refusal code shows its own plain message;
 *  * a grant refreshes the slot (the open-again line replaces the button).
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import * as adminApi from '@/lib/admin-api'
import type { AdminScholarshipDetail, AllowMoreSlots } from '@/lib/admin-api'
import en from '@/messages/en.json'

jest.mock('@/lib/admin-api')
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k, locale: 'en' }) }))
const api = adminApi as jest.Mocked<typeof adminApi>

const t = (key: string, params?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v.replace(/\{(\w+)\}/g, (_m, k) => params?.[k] ?? `{${k}}`) : key
}
const L = (key: string, params?: Record<string, string>) => t(`admin.scholarship.allowMore.${key}`, params)

const doc = { id: 11, doc_type: 'salary_slip', household_member: 'father', original_filename: 'Sample Name A.pdf',
  content_type: 'application/pdf', download_url: null, verification_status: 'pending', vision_fields: null }
const slot = (over: Record<string, unknown> = {}) => ({ doc_type: 'salary_slip', household_member: 'father', request_code: '',
  uploads: 4, granted: 0, allowed_left: 0, grants: [], grant_open: true, can_grant: true, ...over })
const served = (s: Record<string, unknown>, limits = { grant_max_each: 4, grant_max_total: 8 }): AllowMoreSlots =>
  ({ ...limits, slots: [slot(s)] } as unknown as AllowMoreSlots)

function drawer(canGrantUploads: boolean | undefined) {
  const app = { id: 7, documents: [doc], verdict: [], income_route: 'salary' }
  render(<DocumentsDrawer app={app as unknown as AdminScholarshipDetail} t={t as never} busy="" token="tok"
    canWrite={false} canGrantUploads={canGrantUploads} setViewerDoc={() => {}} doReRunVision={() => {}} />)
}
/** The link's accessible name STARTS with its visible words and then names the document (review round 1), so a
 *  match on the start finds it, and a null on the start also rules out the old separate button. */
const ALLOW = new RegExp(`^${L('button')}`)
// The box is its own chunk (LazyAllowMoreDialog), so it arrives a moment after the press.
const openDialog = async () => {
  fireEvent.click(await screen.findByRole('button', { name: ALLOW }))
  await screen.findByTestId('allow-more-dialog')
}
const reasonBox = () => screen.getByLabelText(L('reason')) as HTMLTextAreaElement
const submit = () => screen.getByTestId('allow-more-dialog').querySelector('button[type="submit"]') as HTMLButtonElement
const pickerLabels = () => screen.getAllByRole('radio').map((r) => r.textContent)

beforeEach(() => { jest.resetAllMocks() })

describe('the button follows the served can_grant_uploads', () => {
  it.each([[false], [undefined]])('flag %s: no route call, no button, no line', async (flag) => {
    drawer(flag)
    await Promise.resolve()
    expect(api.getAllowMoreSlots).not.toHaveBeenCalled()
    expect(screen.queryByText(L('button'))).toBeNull()
    expect(screen.queryByText(L('limitReachedShort'))).toBeNull()
  })

  it('flag true, slot at its limit: the limit line carries the inline link, and the cap line shows', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ granted: 0, allowed_left: 0 }))
    drawer(true)
    const link = await screen.findByRole('button', { name: ALLOW })
    expect(link.getAttribute('data-testid')).toBe('allow-more-link-salary_slip')
    const line = screen.getByText(L('limitReachedShort')).parentElement as HTMLElement
    expect(line.contains(link)).toBe(true)              // the link sits in the limit line itself
    expect(screen.getAllByRole('button', { name: ALLOW })).toHaveLength(1)   // no separate old button
    // its accessible name names the document, so a screen reader tells one row's link from another's
    expect(link.getAttribute('aria-label')).toBe(L('linkFor', { doc: link.getAttribute('aria-label')!.slice(`${L('button')}: `.length) }))
    expect(link.getAttribute('aria-label')).toContain(t('admin.scholarship.docsDrawer.type.salary_slip'))
    expect(link.textContent).toBe(L('button'))
    expect(screen.queryByText(/cannot send this document again/)).toBeNull()
    expect(screen.getByText(L('given', { granted: '0', total: '8' }))).toBeTruthy()
  })

  it('the link opens the dialog', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({}))
    drawer(true)
    fireEvent.click(await screen.findByTestId('allow-more-link-salary_slip'))
    expect(screen.getByTestId('allow-more-dialog')).toBeTruthy()
  })

  it.each([
    ['at the limit', { granted: 0, allowed_left: 0 }],
    ['after a grant', { granted: 2, allowed_left: 2, grants: [{ when: '2026-12-07T10:14:00+08:00', by_name: 'Sample Name B', extra: 2 }] }],
  ])('grant_open false (closed case, awaiting QC, locked type), %s: nothing is drawn', async (_label, over) => {
    api.getAllowMoreSlots.mockResolvedValue(served({ ...over, grant_open: false, can_grant: false }))
    drawer(true)
    await waitFor(() => expect(api.getAllowMoreSlots).toHaveBeenCalled())
    await Promise.resolve()
    expect(screen.queryByText(L('limitReachedShort'))).toBeNull()
    expect(screen.queryByRole('button', { name: ALLOW })).toBeNull()
    expect(screen.queryByText(L('noneLeft'))).toBeNull()
    expect(screen.queryByText(/Sample Name B/)).toBeNull()
  })

  it('a slot below its limit with nothing granted shows nothing', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ allowed_left: 2 }))
    drawer(true)
    await waitFor(() => expect(api.getAllowMoreSlots).toHaveBeenCalled())
    expect(screen.queryByText(L('button'))).toBeNull()
    expect(screen.queryByText(L('limitReachedShort'))).toBeNull()
  })

  it('every extra used and at the limit again: the limit line says none are left, with no link', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ granted: 8, allowed_left: 0, can_grant: false }))
    drawer(true)
    const none = await screen.findByText(L('noneLeft'))
    expect(none.parentElement?.textContent).toBe(`${L('limitReachedShort')}${L('noneLeft')}`)
    expect(screen.queryByRole('button', { name: ALLOW })).toBeNull()
    expect(screen.queryByTestId('allow-more-link-salary_slip')).toBeNull()
  })

  it('after a grant the open-again line shows, with the trail line', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ granted: 2, allowed_left: 2,
      grants: [{ when: '2026-12-07T10:14:00+08:00', by_name: 'Sample Name B', extra: 2 }] }))
    drawer(true)
    expect(await screen.findByText(L('openAgain', { n: '2' }))).toBeTruthy()
    expect(screen.getByText(/Sample Name B allowed 2 more uploads/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: ALLOW })).toBeNull()
  })
})

describe('the dialog', () => {
  it.each([
    [0, { grant_max_each: 4, grant_max_total: 8 }, ['1', '2', '3', '4']],
    [6, { grant_max_each: 4, grant_max_total: 8 }, ['1', '2']],
    [7, { grant_max_each: 4, grant_max_total: 8 }, ['1']],
    [0, { grant_max_each: 3, grant_max_total: 5 }, ['1', '2', '3']],
  ])('granted %s of %j: the picker offers exactly %j', async (granted, limits, labels) => {
    api.getAllowMoreSlots.mockResolvedValue(served({ granted }, limits))
    drawer(true)
    await openDialog()
    expect(pickerLabels()).toEqual(labels)
    expect(screen.getByText(L('used', { granted: String(granted), total: String(limits.grant_max_total) }))).toBeTruthy()
  })

  it('submit stays off until a number is chosen AND the reason has 10 characters', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({}))
    drawer(true)
    await openDialog()
    expect(screen.getByText(L('reasonHint', { min: '10' }))).toBeTruthy()
    fireEvent.change(reasonBox(), { target: { value: 'too short' } })   // 9 characters
    fireEvent.click(screen.getAllByRole('radio')[1])
    expect(submit().disabled).toBe(true)
    fireEvent.click(submit())
    expect(api.allowMoreUploads).not.toHaveBeenCalled()
    fireEvent.change(reasonBox(), { target: { value: 'The photo was cut off.' } })
    expect(submit().disabled).toBe(false)
    expect(submit().textContent).toBe(L('confirm', { n: '2' }))
  })

  it.each([
    ['bad_extra', 'refusal.badExtra'], ['reason_required', 'refusal.reasonRequired'], ['bad_slot', 'refusal.badSlot'],
    ['case_closed', 'refusal.caseClosed'], ['documents_locked', 'refusal.documentsLocked'],
    ['grant_cap_reached', 'refusal.capReached'], ['something_new', 'refusal.other'],
  ])('refusal %s shows its plain message, never the code', async (code, key) => {
    api.getAllowMoreSlots.mockResolvedValue(served({}))
    api.allowMoreUploads.mockRejectedValue(Object.assign(new Error(code), { code }))
    drawer(true)
    await openDialog()
    fireEvent.click(screen.getAllByRole('radio')[0])
    fireEvent.change(reasonBox(), { target: { value: 'The photo was cut off.' } })
    fireEvent.click(submit())
    const alert = await screen.findByRole('alert')
    expect(alert.textContent).toBe(L(key))
    expect(alert.textContent).not.toContain(code)
  })

  it('the cap refusal names what is left', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({}))
    api.allowMoreUploads.mockRejectedValue(Object.assign(new Error('x'), { code: 'grant_cap_reached', body: { left: 1 } }))
    drawer(true)
    await openDialog()
    fireEvent.click(screen.getAllByRole('radio')[0])
    fireEvent.change(reasonBox(), { target: { value: 'The photo was cut off.' } })
    fireEvent.click(submit())
    expect((await screen.findByRole('alert')).textContent).toBe(L('refusal.capReachedLeft', { left: '1' }))
  })

  it('a grant posts the slot, the number and the reason, then refreshes the slot', async () => {
    api.getAllowMoreSlots.mockResolvedValueOnce(served({ granted: 0, allowed_left: 0 }))
      .mockResolvedValue(served({ granted: 2, allowed_left: 2,
        grants: [{ when: '2026-12-07T10:14:00+08:00', by_name: 'Sample Name B', extra: 2 }] }))
    api.allowMoreUploads.mockResolvedValue({ granted: 2, extra: 2, uploads: 4, allowed_left: 2, grant_max_each: 4, grant_max_total: 8 })
    drawer(true)
    await openDialog()
    fireEvent.click(screen.getAllByRole('radio')[1])
    fireEvent.change(reasonBox(), { target: { value: 'The photo was cut off.' } })
    fireEvent.click(submit())
    expect(await screen.findByText(L('openAgain', { n: '2' }))).toBeTruthy()
    expect(api.allowMoreUploads).toHaveBeenCalledWith(7, { doc_type: 'salary_slip', household_member: 'father', request_code: '',
      extra: 2, reason: 'The photo was cut off.' }, { token: 'tok' })
    expect(api.getAllowMoreSlots).toHaveBeenCalledTimes(2)
    expect(screen.queryByTestId('allow-more-dialog')).toBeNull()
    expect(screen.queryByRole('button', { name: ALLOW })).toBeNull()
  })
})
