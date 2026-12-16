/**
 * @jest-environment jsdom
 *
 * TD-1375: a live document row carries its OWN upload slot's "Allow more uploads" line. The officer payload
 * serves each document's `request_code`, and `slotForDoc` matches it exactly, with the server's pre-consent STR
 * fold (`document_replace.earner_tag`). So a funded student's semester slip (`in_programme`) never wears the
 * student's own slot's link, an officer request's copy carries that request's link (and is not listed again in
 * "Other upload slots"), and a pre-consent STR copy with no member takes the earner's slot.
 */
import { render, screen, waitFor, within } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import { slotForDoc } from './AllowMoreRow'
import * as adminApi from '@/lib/admin-api'
import type { AdminApplicantDocument, AdminScholarshipDetail, AllowMoreSlots } from '@/lib/admin-api'
import en from '@/messages/en.json'

jest.mock('@/lib/admin-api')
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k, locale: 'en' }) }))
const api = adminApi as jest.Mocked<typeof adminApi>

const t = (key: string, params?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v.replace(/\{(\w+)\}/g, (_m, k) => params?.[k] ?? `{${k}}`) : key
}
const ALLOW = new RegExp(`^${t('admin.scholarship.allowMore.button')}`)

const slot = (over: Record<string, unknown> = {}) => ({ doc_type: 'ic', household_member: '', request_code: '',
  uploads: 4, granted: 0, allowed_left: 0, grants: [], grant_open: true, can_grant: true, ...over })
const served = (...s: Record<string, unknown>[]): AllowMoreSlots =>
  ({ grant_max_each: 4, grant_max_total: 8, slots: s.map(slot) } as unknown as AllowMoreSlots)
const doc = (id: number, over: Record<string, unknown>) => ({ id, doc_type: 'other', household_member: '', original_filename: `f${id}.pdf`,
  content_type: 'application/pdf', download_url: null, verification_status: 'pending', vision_fields: null, superseded_at: null, ...over })
const CONSENTED = '2026-12-01T10:00:00+08:00'

function drawer(extra: Record<string, unknown>) {
  const app = { id: 7, documents: [], verdict: [], income_route: 'salary', profile_completed_at: CONSENTED, ...extra }
  render(<DocumentsDrawer app={app as unknown as AdminScholarshipDetail} t={t as never} busy="" token="tok"
    canWrite={false} canGrantUploads setViewerDoc={() => {}} doReRunVision={() => {}} />)
}
/** The document rows (a Missing row and the "Other upload slots" lines are dashed boxes). */
const docRows = () => Array.from(document.querySelectorAll('[data-docs-list] li'))
  .filter((li) => !li.className.includes('border-dashed')) as HTMLElement[]
const linkIds = (el: HTMLElement) => within(el).queryAllByRole('button', { name: ALLOW }).map((l) => l.getAttribute('data-testid'))
const settled = async () => { await waitFor(() => expect(api.getAllowMoreSlots).toHaveBeenCalled()); await Promise.resolve() }

beforeEach(() => { jest.resetAllMocks() })

describe('a live row carries its own slot', () => {
  it('a funded student\'s in-programme semester slip shows no link (its slot is never open)', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'semester_result' },
      { doc_type: 'semester_result', request_code: 'in_programme', grant_open: false, can_grant: false }))
    drawer({ documents: [doc(21, { doc_type: 'semester_result', request_code: 'in_programme' })] })
    const block = await screen.findByTestId('allow-more-other')
    const rows = docRows()
    expect(rows).toHaveLength(1)
    expect(linkIds(rows[0])).toEqual([])
    // the student's own semester-result slot has no live copy: it is listed once, in the Other block
    expect(linkIds(block)).toEqual(['allow-more-link-semester_result'])
  })

  it('an officer_3 live copy carries its own request\'s link and is not listed again in the Other block', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served(
      { doc_type: 'salary_slip', household_member: 'father' },
      { doc_type: 'salary_slip', household_member: 'father', request_code: 'officer_3', prompt: 'The March payslip' }))
    drawer({ income_route: 'str', income_earner: 'mother',
      documents: [doc(31, { doc_type: 'salary_slip', household_member: 'father', request_code: 'officer_3' })] })
    const block = await screen.findByTestId('allow-more-other')
    const rows = docRows()
    expect(rows).toHaveLength(1)
    expect(linkIds(rows[0])).toEqual(['allow-more-link-salary_slip-father-officer_3'])
    expect(linkIds(block)).toEqual(['allow-more-link-salary_slip-father'])
    expect(screen.getAllByRole('button', { name: ALLOW })).toHaveLength(2)
  })

  it('a pre-consent STR copy with no member takes the earner\'s slot', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'str', household_member: 'mother' }))
    drawer({ income_route: 'str', income_earner: 'mother', profile_completed_at: null,
      documents: [doc(41, { doc_type: 'str', household_member: '', resolved_member: '' })] })
    await settled()
    await waitFor(() => expect(screen.getAllByRole('button', { name: ALLOW })).toHaveLength(1))
    const rows = docRows()
    expect(rows).toHaveLength(1)
    expect(linkIds(rows[0])).toEqual(['allow-more-link-str-mother'])
    expect(screen.queryByTestId('allow-more-other')).toBeNull()
  })
})

describe('slotForDoc copies the server\'s fold (document_replace.earner_tag)', () => {
  const data = served({ doc_type: 'str', household_member: 'mother' }, { doc_type: 'str' },
    { doc_type: 'parent_ic', household_member: 'father' }, { doc_type: 'parent_ic', household_member: 'mother' },
    { doc_type: 'str', household_member: 'mother', request_code: 'officer_2' })
  const STR = { income_route: 'str', income_earner: 'mother', profile_completed_at: null }
  const of = (over: Record<string, unknown>, app: Record<string, unknown> = STR) => {
    const s = slotForDoc(data, doc(1, over) as unknown as AdminApplicantDocument, app)
    return s ? `${s.doc_type}|${s.household_member}|${s.request_code}` : null
  }
  it.each([
    ['pre-consent STR blank copy: the earner\'s', { doc_type: 'str' }, STR, 'str|mother|'],
    ['after consent the blank copy keeps the blank slot', { doc_type: 'str' }, { ...STR, profile_completed_at: CONSENTED }, 'str||'],
    ['on the salary route no fold', { doc_type: 'str' }, { ...STR, income_route: 'salary' }, 'str||'],
    ['an officer request\'s copy takes its own request slot', { doc_type: 'str', household_member: 'mother', request_code: 'officer_2' }, STR, 'str|mother|officer_2'],
    ['an officer request\'s copy with no member never folds into the earner\'s', { doc_type: 'str', request_code: 'officer_2' }, STR, null],
    ['a parent IC tagged to someone else keeps its tag', { doc_type: 'parent_ic', household_member: 'father' }, STR, 'parent_ic|father|'],
    ['a parent IC tagged to the earner is the earner\'s', { doc_type: 'parent_ic', household_member: 'mother' }, STR, 'parent_ic|mother|'],
    ['an older api with no request code counts as blank', { doc_type: 'str', request_code: undefined }, STR, 'str|mother|'],
    ['the name-resolved member is never used', { doc_type: 'parent_ic', resolved_member: 'father' }, { ...STR, profile_completed_at: CONSENTED }, null],
  ])('%s', (_label, over, app, want) => {
    expect(of(over, app)).toBe(want)
  })
})
