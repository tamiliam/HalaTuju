/**
 * @jest-environment jsdom
 *
 * TD-1154: "Allow more uploads" on an EMPTY slot. A student who pressed Remove at her limit leaves a slot with no
 * live copy; the server still serves it (its counter row stays) and takes a grant on it, so the cockpit draws the
 * line on the slot's Missing row: the IC row, an earner's income-evidence row (any of its three papers), the STR
 * row, the higher-results row and the older placeholder rows. A slot a live copy carries keeps it on that copy's
 * row, once. Nothing is drawn where the server serves the slot as not open or below its limit; a slot no row takes
 * (another member's, an officer request's) is never on a Missing row and is listed under "Other upload slots"
 * (TD-1315, `AllowMoreOtherSlots.test.tsx`).
 */
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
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

const slot = (over: Record<string, unknown> = {}) => ({ doc_type: 'ic', household_member: '', request_code: '',
  uploads: 4, granted: 0, allowed_left: 0, grants: [], grant_open: true, can_grant: true, ...over })
const served = (...s: Record<string, unknown>[]): AllowMoreSlots =>
  ({ grant_max_each: 4, grant_max_total: 8, slots: s.map(slot) } as unknown as AllowMoreSlots)

function drawer(extra: Record<string, unknown>) {
  const app = { id: 7, documents: [], verdict: [], income_route: 'salary', ...extra }
  render(<DocumentsDrawer app={app as unknown as AdminScholarshipDetail} t={t as never} busy="" token="tok"
    canWrite={false} canGrantUploads setViewerDoc={() => {}} doReRunVision={() => {}} />)
}
const ALLOW = new RegExp(`^${L('button')}`)
const IC_MISSING = { required_doc_rows: [{ card: 'identity', doc_type: 'ic', state: 'missing' }] }
const settled = async () => { await waitFor(() => expect(api.getAllowMoreSlots).toHaveBeenCalled()); await Promise.resolve() }

beforeEach(() => { jest.resetAllMocks() })

describe('an emptied slot at its limit carries the link on its Missing row', () => {
  it('the student\'s IC: the Missing IC row has the link, and a grant posts that slot', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({}))
    api.allowMoreUploads.mockResolvedValue({ granted: 2, extra: 2, uploads: 4, allowed_left: 2, grant_max_each: 4, grant_max_total: 8 })
    drawer(IC_MISSING)
    const link = await screen.findByRole('button', { name: ALLOW })
    expect(screen.getByTestId('required-missing-ic').contains(link)).toBe(true)
    expect(link.getAttribute('aria-label')).toBe(L('linkFor', { doc: t('admin.scholarship.docsDrawer.type.ic') }))
    fireEvent.click(link)
    const dialog = await screen.findByTestId('allow-more-dialog')
    fireEvent.click(within(dialog).getAllByRole('radio')[1])
    fireEvent.change(within(dialog).getByLabelText(L('reason')), { target: { value: 'She removed it by mistake.' } })
    fireEvent.click(dialog.querySelector('button[type="submit"]') as HTMLButtonElement)
    await waitFor(() => expect(api.allowMoreUploads).toHaveBeenCalledWith(7, { doc_type: 'ic', household_member: '',
      request_code: '', extra: 2, reason: 'She removed it by mistake.' }, { token: 'tok' }))
  })

  it.each(['salary_slip', 'epf', 'income_support_doc'])('an earner\'s income-evidence row takes his emptied %s slot', async (dt) => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: dt, household_member: 'father' }))
    drawer({ required_doc_rows: [{ card: 'income', doc_type: 'income_evidence', member: 'father', state: 'missing' }] })
    const link = await screen.findByTestId(`allow-more-link-${dt}-father`)
    expect(screen.getByTestId('required-missing-income_evidence-father').contains(link)).toBe(true)
  })

  it('the STR row (served without a member) takes the earner\'s STR slot', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'str', household_member: 'mother' }))
    drawer({ income_route: 'str', income_earner: 'mother',
      required_doc_rows: [{ card: 'income', doc_type: 'str', state: 'missing' }] })
    const link = await screen.findByTestId('allow-more-link-str-mother')
    expect(screen.getByTestId('required-missing-str').contains(link)).toBe(true)
  })

  it('the older placeholder row (no rows served) takes the slot too', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'parent_ic', household_member: 'father' }))
    drawer({ income_working_members: ['father'] })
    expect(await screen.findByTestId('allow-more-link-parent_ic-father')).toBeTruthy()
  })
})

/** rev52 (Medium): one Missing row may carry several slots; each line names its paper (or member), so the
 *  officer cannot grant the wrong one, and each line's test ids and link name are its own. */
describe('several lines on one Missing row each name their slot', () => {
  const TYPE = (dt: string) => t(`admin.scholarship.docsDrawer.type.${dt}`)
  const EVIDENCE = ['salary_slip', 'epf', 'income_support_doc']

  it('the father\'s income-evidence row: one named line per paper, and a grant posts the paper picked', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served(...EVIDENCE.map((dt) => ({ doc_type: dt, household_member: 'father' }))))
    api.allowMoreUploads.mockResolvedValue({ granted: 1, extra: 1, uploads: 4, allowed_left: 1, grant_max_each: 4, grant_max_total: 8 })
    drawer({ required_doc_rows: [{ card: 'income', doc_type: 'income_evidence', member: 'father', state: 'missing' }] })
    const row = await screen.findByTestId('required-missing-income_evidence-father')
    const links = await within(row).findAllByRole('button', { name: ALLOW })
    expect(links.map((l) => l.getAttribute('data-testid'))).toEqual(EVIDENCE.map((dt) => `allow-more-link-${dt}-father`))
    const names = links.map((l) => l.getAttribute('aria-label') || '')
    expect(new Set(names).size).toBe(3)
    EVIDENCE.forEach((dt, i) => {
      expect(names[i].endsWith(` — ${TYPE(dt)}`)).toBe(true)
      expect(within(row).getByTestId(`allow-more-paper-${dt}-father`).textContent).toBe(TYPE(dt))
    })
    fireEvent.click(links[1])
    const dialog = await screen.findByTestId('allow-more-dialog')
    expect(dialog.textContent).toContain(TYPE('epf'))
    fireEvent.click(within(dialog).getAllByRole('radio')[0])
    fireEvent.change(within(dialog).getByLabelText(L('reason')), { target: { value: 'He removed the EPF by mistake.' } })
    fireEvent.click(dialog.querySelector('button[type="submit"]') as HTMLButtonElement)
    await waitFor(() => expect(api.allowMoreUploads).toHaveBeenCalledWith(7, expect.objectContaining(
      { doc_type: 'epf', household_member: 'father', request_code: '' }), { token: 'tok' }))
  })

  it('the member-less STR row takes the current earner\'s slot and the blank one, never a former earner\'s', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served(
      { doc_type: 'str', household_member: 'mother' }, { doc_type: 'str', household_member: '' },
      { doc_type: 'str', household_member: 'father' }))
    drawer({ income_route: 'str', income_earner: 'mother',
      required_doc_rows: [{ card: 'income', doc_type: 'str', state: 'missing' }] })
    const row = await screen.findByTestId('required-missing-str')
    const links = await within(row).findAllByRole('button', { name: ALLOW })
    expect(links.map((l) => l.getAttribute('data-testid'))).toEqual(['allow-more-link-str-mother', 'allow-more-link-str'])
    expect(within(row).queryByTestId('allow-more-link-str-father')).toBeNull()
    expect(within(screen.getByTestId('allow-more-other')).getByTestId('allow-more-link-str-father')).toBeTruthy()   // TD-1315
    const names = links.map((l) => l.getAttribute('aria-label'))
    expect(new Set(names).size).toBe(2)
    expect(within(row).getByTestId('allow-more-paper-str-mother').textContent).toBe(t('scholarship.docs.income.wizard.member.mother'))
  })

  it('server order, blank STR slot first: every line has its own heading, the blank one "No member named"', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'str', household_member: '' }, { doc_type: 'str', household_member: 'mother' }))
    drawer({ income_route: 'str', income_earner: 'mother',
      required_doc_rows: [{ card: 'income', doc_type: 'str', state: 'missing' }] })
    const row = await screen.findByTestId('required-missing-str')
    const links = await within(row).findAllByRole('button', { name: ALLOW })
    expect(links.map((l) => l.getAttribute('data-testid'))).toEqual(['allow-more-link-str', 'allow-more-link-str-mother'])
    expect(within(row).getByTestId('allow-more-paper-str').textContent).toBe(L('noMember'))
    expect(within(row).getByTestId('allow-more-paper-str-mother').textContent).toBe(t('scholarship.docs.income.wizard.member.mother'))
    expect(links[0].getAttribute('aria-label')!.endsWith(` — ${L('noMember')}`)).toBe(true)
    // each heading sits inside its own line's block, never between two blocks
    expect(screen.getByTestId('allow-more-str').contains(within(row).getByTestId('allow-more-paper-str'))).toBe(true)
  })

  it('a lone line for a member\'s slot on the member-less STR row still names the member', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'str', household_member: 'mother' }))
    drawer({ income_route: 'str', income_earner: 'mother',
      required_doc_rows: [{ card: 'income', doc_type: 'str', state: 'missing' }] })
    const link = await screen.findByTestId('allow-more-link-str-mother')
    const mother = t('scholarship.docs.income.wizard.member.mother')
    expect(link.getAttribute('aria-label')!.endsWith(` — ${mother}`)).toBe(true)
    expect(screen.getByTestId('allow-more-paper-str-mother').textContent).toBe(mother)
  })

  // TD-1315: a slot the STR row does not take is listed in "Other upload slots" instead, never on the row.
  const offRow = async (rowId: string, ids: string[]) => {
    const other = await screen.findByTestId('allow-more-other')
    expect(within(other).getAllByRole('button', { name: ALLOW }).map((l) => l.getAttribute('data-testid'))).toEqual(ids)
    const row = screen.getByTestId(rowId)
    expect(within(row).queryByRole('button', { name: ALLOW })).toBeNull()
    expect(within(row).queryByText(L('limitReachedShort'))).toBeNull()
  }

  it('earner changed after consent: the former earner\'s STR slot is not the STR row\'s', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'str', household_member: 'father' }))
    drawer({ income_route: 'str', income_earner: 'mother', profile_completed_at: '2026-12-01T10:00:00+08:00',
      required_doc_rows: [{ card: 'income', doc_type: 'str', state: 'missing' }] })
    await offRow('required-missing-str', ['allow-more-link-str-father'])
  })

  it('not on the STR route: the earner is not read, so a member\'s STR slot stays off the STR row', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'str', household_member: 'mother' }))
    drawer({ income_route: 'salary', income_earner: 'mother',
      required_doc_rows: [{ card: 'income', doc_type: 'str', state: 'missing' }] })
    await offRow('required-missing-str', ['allow-more-link-str-mother'])
  })

  it('an officer request\'s STR slot never shows on the STR Missing row', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'str', household_member: '', request_code: 'doc_str_1' },
      { doc_type: 'str', household_member: 'mother', request_code: 'doc_str_2' }))
    drawer({ income_route: 'str', income_earner: 'mother',
      required_doc_rows: [{ card: 'income', doc_type: 'str', state: 'missing' }] })
    await offRow('required-missing-str', ['allow-more-link-str-doc_str_1', 'allow-more-link-str-mother-doc_str_2'])
  })

  it('no earner served: the member-less STR row takes only the blank slot', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'str', household_member: 'father' }, { doc_type: 'str', household_member: '' }))
    drawer({ income_route: 'str', required_doc_rows: [{ card: 'income', doc_type: 'str', state: 'missing' }] })
    const row = await screen.findByTestId('required-missing-str')
    const links = await within(row).findAllByRole('button', { name: ALLOW })
    expect(links.map((l) => l.getAttribute('data-testid'))).toEqual(['allow-more-link-str'])
  })
})

describe('nothing extra is drawn', () => {
  it('a slot a live copy carries keeps the link on that copy\'s row, once', async () => {
    const doc = { id: 11, doc_type: 'ic', household_member: '', original_filename: 'x.pdf', content_type: 'application/pdf',
      download_url: null, verification_status: 'pending', vision_fields: null }
    api.getAllowMoreSlots.mockResolvedValue(served({}))
    drawer({ documents: [doc], required_doc_rows: [{ card: 'identity', doc_type: 'ic', state: 'missing', reason: 'unreadable' }] })
    const link = await screen.findByRole('button', { name: ALLOW })
    expect(screen.getAllByRole('button', { name: ALLOW })).toHaveLength(1)
    expect(screen.getByTestId('required-missing-ic').contains(link)).toBe(false)
  })

  it.each([
    ['served as not open', { grant_open: false, can_grant: false }],
    ['below its limit', { uploads: 2, allowed_left: 2 }],
  ])('%s: the Missing row has no link and no limit line', async (_label, over) => {
    api.getAllowMoreSlots.mockResolvedValue(served(over))
    drawer({ required_doc_rows: [...IC_MISSING.required_doc_rows,
      { card: 'income', doc_type: 'income_evidence', member: 'father', state: 'missing' }] })
    await settled()
    expect(screen.queryByRole('button', { name: ALLOW })).toBeNull()
    expect(screen.queryByText(L('limitReachedShort'))).toBeNull()
  })

  // TD-1315: a slot no Missing row takes is listed in "Other upload slots", never on a Missing row.
  it.each([
    ['another member\'s slot', { doc_type: 'salary_slip', household_member: 'mother' }, 'salary_slip-mother'],
    ['an officer request\'s slot', { request_code: 'doc_ic_1' }, 'ic-doc_ic_1'],
  ])('%s: no Missing row has its link; it is listed under Other upload slots', async (_label, over, id) => {
    api.getAllowMoreSlots.mockResolvedValue(served(over))
    drawer({ required_doc_rows: [...IC_MISSING.required_doc_rows,
      { card: 'income', doc_type: 'income_evidence', member: 'father', state: 'missing' }] })
    const other = await screen.findByTestId('allow-more-other')
    const link = within(other).getByTestId(`allow-more-link-${id}`)
    expect(screen.getAllByRole('button', { name: ALLOW })).toEqual([link])
    for (const row of ['required-missing-ic', 'required-missing-income_evidence-father']) {
      expect(within(screen.getByTestId(row)).queryByText(L('limitReachedShort'))).toBeNull()
    }
  })

  it('a waiting row never carries it', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'salary_slip', household_member: '' }))
    drawer({ income_route: '', required_doc_rows: [{ card: 'income', doc_type: 'income_proof', state: 'waiting' }] })
    const other = await screen.findByTestId('allow-more-other')   // TD-1315: listed there instead
    expect(screen.getAllByRole('button', { name: ALLOW })).toEqual([within(other).getByTestId('allow-more-link-salary_slip')])
    expect(within(screen.getByTestId('required-waiting-income_proof')).queryByRole('button', { name: ALLOW })).toBeNull()
  })
})
