/**
 * @jest-environment jsdom
 */
/**
 * Chip Sprint 3, Phase B (owner 2026-11-28): a salary slip's, EPF statement's or support document's names,
 * IC numbers, date rule and values live ONLY in the opened document's Checks panel; the drawer row shows
 * none of the names. Presenting only: every value below is a field the API already serves, all invented.
 */
import { render } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import DocChecksPanel from '@/components/DocChecksPanel'
import type { ViewerDoc } from '@/components/DocViewer'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { INCOME_DOC_CURRENT_MONTHS } from '@/lib/incomeChecks'
import en from '@/messages/en.json'

const t = (key: string, params?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  let s = typeof v === 'string' ? v : key
  for (const [k, val] of Object.entries(params || {})) s = s.replace(`{${k}}`, val)
  return s
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t, locale: 'en' }) }))

const base = { household_member: 'father', original_filename: 'x.pdf', storage_path: 'x', uploaded_at: '2026-10-30T00:00:00Z',
  superseded_at: null, download_url: 'https://example.test/x.pdf', content_type: 'application/pdf' }

const slip = (extra: Record<string, unknown> = {}) => ({
  ...base, id: 5, doc_type: 'salary_slip', figure_refused: false,
  chips: [
    { key: 'name', status: 'partial', state: 'amber', student_action: 'none', reason: 'close', kind: 'fact' },
    { key: 'date', status: 'partial', state: 'amber', student_action: 'none', reason: 'older', kind: 'fact' },
    { key: 'amount', status: 'unknown', state: 'grey', student_action: 'none', reason: 'read', kind: 'plain', value: '1500' },
  ], chip_pill: 'check',
  income_proof_check: { name: 'SAMPLE EARNER SLIP', nric: '700101010001', member: 'father', ic_present: true,
    name_status: 'close', nric_status: 'match',
    points: [{ key: 'amount', value: '1500' }, { key: 'period', value: 'Jan 2001' }] },
  ...extra,
})

const epf = () => ({
  ...base, id: 6, doc_type: 'epf', household_member: 'father',
  chips: [
    { key: 'name', status: 'verified', state: 'green', student_action: 'none', reason: 'match', kind: 'fact' },
    { key: 'contribution', status: 'unknown', state: 'grey', student_action: 'none', reason: 'read', kind: 'plain', value: '180' },
    { key: 'statementDate', status: 'unknown', state: 'grey', student_action: 'none', reason: 'read', kind: 'plain', value: '31/12/2001' },
  ], chip_pill: 'verified',
  income_proof_check: { name: 'SAMPLE EARNER EPF', nric: '', member: 'father', ic_present: true, name_status: 'match', nric_status: 'no_ref',
    points: [{ key: 'avgContribution', value: '180' }, { key: 'monthsAveraged', value: '6' },
      { key: 'totalAccumulated', value: '25000.50' }, { key: 'statementDate', value: '31/12/2001' },
      { key: 'address', value: '9 JALAN CONTOH' }] },
})

const support = () => ({
  ...base, id: 7, doc_type: 'income_support_doc',
  chips: [{ key: 'evidence', status: 'verified', state: 'green', student_action: 'none', reason: 'read', kind: 'fact' }],
  chip_pill: 'verified', support_doc_check: { name: 'SAMPLE EARNER SUPPORT', amount: '900', issuer: 'x', kind: 'letter', read_status: 'read' },
})

const app = (doc: unknown) => ({
  name: 'SAMPLE STUDENT', father_name: 'SAMPLE FATHER', mother_name: '', other_family_members: [],
  documents: [doc,
    { id: 9, doc_type: 'parent_ic', household_member: 'father', vision_name: 'SAMPLE FATHER IC', vision_nric: '700101010009',
      superseded_at: null, income_ic_check: { member: 'father', name: 'SAMPLE FATHER IC', nric: '700101010009' } },
    { id: 10, doc_type: 'parent_ic', household_member: 'father', vision_name: 'SAMPLE OLD IC', vision_nric: '700101010010',
      superseded_at: '2026-10-01T00:00:00Z' }],
  verdict: [],
}) as unknown as AdminScholarshipDetail

function open(doc: unknown) {
  let viewer: ViewerDoc | null = null
  const r = render(<DocumentsDrawer app={app(doc)} t={t as never} busy="" canWrite={false}
    setViewerDoc={(v) => { viewer = v }} doReRunVision={() => {}} />)
  const click = () => { (r.container.querySelector('button[title]') as HTMLButtonElement).click(); return viewer as ViewerDoc | null }
  return { r, click }
}

function panel(doc: unknown) {
  const v = open(doc).click()
  return render(<DocChecksPanel checks={v!.checks!} />).container.textContent || ''
}

describe('the drawer row for an income document', () => {
  test.each([['slip', slip], ['epf', epf], ['support', support]])('%s shows no name and no IC number', (_n, make) => {
    const text = open(make()).r.container.textContent || ''
    for (const s of ['SAMPLE EARNER', 'SAMPLE FATHER IC', '700101010001', '700101010009']) expect(text).not.toContain(s)
  })
})

describe('the Checks panel for a salary slip', () => {
  test('names and IC numbers side by side, the date rule with the engine limit, the values with field names', () => {
    const text = panel(slip())
    for (const s of ['Name on the document', 'SAMPLE EARNER SLIP', 'Name on the IC', 'SAMPLE FATHER IC',
      'IC No on the document', '700101-01-0001', 'IC No on the IC', '700101-01-0009',
      'Pay period', 'Jan 2001', `Must be within the last ${INCOME_DOC_CURRENT_MONTHS} months.`,
      'Amount', 'RM 1500', 'Period']) {
      expect(text).toContain(s)
    }
    expect(text).not.toContain('SAMPLE OLD IC')
  })
  test('the limit comes from the engine constant, not the words', () => {
    expect(en.admin.scholarship.docsDrawer.checks.income.dateRuleText).toContain('{n}')
  })
  test('a misread amount draws the officer line; an ordinary slip does not', () => {
    expect(panel(slip({ figure_refused: true }))).toContain('The amount looks misread.')
    expect(panel(slip())).not.toContain('looks misread')
  })
  test('a slip with nothing read says so, not a blank', () => {
    const text = panel(slip({ income_proof_check: { name: '', nric: '', member: '', ic_present: false, name_status: 'no_ref', nric_status: 'no_ref', points: [] } }))
    expect(text).toContain('Not shown')
  })
})

describe('the Checks panel for an EPF statement', () => {
  test('values with field names, and no date rule', () => {
    const text = panel(epf())
    for (const s of ['SAMPLE EARNER EPF', 'Contribution', 'RM 180', 'Months averaged', 'Balance', 'RM 25000.50',
      'Statement date', '31/12/2001', 'Address', '9 JALAN CONTOH']) expect(text).toContain(s)
    expect(text).not.toContain('Must be within')
  })
  test('the statement date chip names its field on screen (the panel shows it; the drawer hides it)', () => {
    const v = open(epf()).click()
    const { container } = render(<DocChecksPanel checks={v!.checks!} />)
    const chip = container.querySelector('[data-check="grey"]:last-of-type, li:last-child')
    expect(chip?.textContent).toContain('Statement date: 31/12/2001')
  })
})

describe('the Checks panel for a support document', () => {
  test('the name beside the IC name and the amount; no IC number rows', () => {
    const text = panel(support())
    expect(text).toContain('SAMPLE EARNER SUPPORT')
    expect(text).toContain('RM 900')
    expect(text).not.toContain('IC No on the document')
  })
})

describe('other documents', () => {
  test('draw no income block', () => {
    const { container } = render(<DocChecksPanel checks={{ chips: [], pill: 'unread', readAt: null }} />)
    expect(container.querySelector('[data-income-checks]')).toBeNull()
  })
})
