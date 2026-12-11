/**
 * @jest-environment jsdom
 *
 * Request #90 P2e: the Documents panel lists every required document (key document v1.2). A required
 * document not on file shows a Missing row under its card; the income row is Waiting until the income
 * route is chosen; the title counts "x of y uploaded"; with no rows served (an older api) nothing changes.
 */
import { render, screen } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import { groupRequiredRows } from '@/lib/officerCockpit'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'

const t = (key: string, vars?: Record<string, unknown>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  if (typeof v !== 'string') return key
  return v.replace(/\{(\w+)\}/g, (_, k) => String(vars?.[k] ?? ''))
}
const icDoc = { id: 5, doc_type: 'ic', original_filename: 'ic.pdf', content_type: 'application/pdf',
  download_url: null, verification_status: 'pending', vision_fields: null }
const ROWS = [
  { card: 'identity', doc_type: 'ic', state: 'missing' },
  { card: 'academic', doc_type: 'results_slip', state: 'missing' },
  { card: 'pathway', doc_type: 'offer_letter', state: 'missing' },
  { card: 'income', doc_type: 'income_proof', state: 'waiting' },
]

function drawer(extra: Record<string, unknown>) {
  const app = { documents: [], verdict: [], income_route: '', ...extra }
  render(<DocumentsDrawer app={app as unknown as AdminScholarshipDetail} t={t as never} busy=""
    setViewerDoc={() => {}} doReRunVision={() => {}} canWrite={false} />)
}

describe('P2e: the Documents panel lists every required document', () => {
  it('shows Missing rows for IC, results and offer letter, and Waiting for income', () => {
    drawer({ required_doc_rows: ROWS })
    for (const id of ['ic', 'results_slip', 'offer_letter']) {
      expect(screen.getByTestId(`required-missing-${id}`).textContent).toContain('Missing')
    }
    expect(screen.getByTestId('required-waiting-income_proof').textContent).toContain('Waiting')
    expect(screen.getByTestId('required-waiting-income_proof').textContent).toContain('Depends on the income route')
    expect(screen.getByTestId('uploaded-count').textContent).toBe('(0 of 3 uploaded)')
    expect(screen.queryByText('None yet.')).toBeNull()
  })
  it('an uploaded document has no Missing row and is counted', () => {
    drawer({ documents: [icDoc], required_doc_rows: [{ ...ROWS[0], state: 'uploaded' }, ...ROWS.slice(1)] })
    expect(screen.queryByTestId('required-missing-ic')).toBeNull()
    expect(screen.getByTestId('uploaded-count').textContent).toBe('(1 of 3 uploaded)')
  })
  it('no rows served (older api): no extra rows, the title keeps the document count', () => {
    drawer({})
    expect(screen.queryByTestId(/^required-/)).toBeNull()
    expect(screen.queryByTestId('uploaded-count')).toBeNull()
    expect(screen.getByText('None yet.')).toBeTruthy()
  })
  it('groupRequiredRows counts uploaded of total and leaves waiting rows out of the count', () => {
    const g = groupRequiredRows([{ ...ROWS[0], state: 'uploaded' } as never, ROWS[1] as never, ROWS[3] as never])
    expect([g.uploaded, g.total]).toEqual([1, 2])
    expect(g.by.income).toHaveLength(1)
    expect(groupRequiredRows(null).total).toBe(0)
  })
  it('groupRequiredRows counts the served income slots like any row', () => {
    const rows = [{ ...ROWS[0], state: 'uploaded' }, { card: 'income', doc_type: 'str', state: 'missing' },
      { card: 'income', doc_type: 'parent_ic', state: 'uploaded', member: 'father' }] as never[]
    const g = groupRequiredRows(rows)
    expect([g.uploaded, g.total]).toEqual([2, 3])
  })
  const THREE_UP = [{ ...ROWS[0], state: 'uploaded' }, { ...ROWS[1], state: 'uploaded' }, { ...ROWS[2], state: 'uploaded' }]
  const fatherIc = { id: 8, doc_type: 'parent_ic', original_filename: 'f.pdf', content_type: 'application/pdf',
    download_url: null, verification_status: 'pending', vision_fields: null, household_member: 'father' }
  const strDoc = { id: 7, doc_type: 'str', original_filename: 'str.pdf', content_type: 'application/pdf',
    download_url: null, verification_status: 'pending', vision_fields: null, household_member: 'father' }
  it('STR route, no STR on file: a Missing STR row shows and the count is not "all uploaded"', () => {
    drawer({
      income_route: 'str', income_earner: 'father', documents: [icDoc, fatherIc],
      required_doc_rows: [...THREE_UP,
        { card: 'income', doc_type: 'str', state: 'missing' },
        { card: 'income', doc_type: 'parent_ic', state: 'uploaded', member: 'father' }],
    })
    expect(screen.getByTestId('required-missing-str').textContent).toContain('Missing')
    expect(screen.getByTestId('uploaded-count').textContent).toBe('(4 of 5 uploaded)')
  })
  it('salary route, no member declared: a Missing row shows and the count is not "all uploaded"', () => {
    drawer({
      income_route: 'salary', documents: [icDoc],
      required_doc_rows: [...THREE_UP, { card: 'income', doc_type: 'income_incomplete', state: 'missing' }],
    })
    expect(screen.getByTestId('required-missing-income_incomplete').textContent).toContain('Missing')
    expect(screen.getByTestId('uploaded-count').textContent).toBe('(3 of 4 uploaded)')
  })
  it('mock v2 case 2 with a supporting payslip still reads 5 of 5', () => {
    const payslip = { id: 9, doc_type: 'salary_slip', original_filename: 'p.pdf', content_type: 'application/pdf',
      download_url: null, verification_status: 'pending', vision_fields: null, household_member: 'father' }
    drawer({
      income_route: 'str', income_earner: 'father', documents: [icDoc, strDoc, fatherIc, payslip],
      required_doc_rows: [...THREE_UP,
        { card: 'income', doc_type: 'str', state: 'uploaded' },
        { card: 'income', doc_type: 'parent_ic', state: 'uploaded', member: 'father' }],
    })
    expect(screen.getByTestId('uploaded-count').textContent).toBe('(5 of 5 uploaded)')
  })
  it('a required reference letter is labelled, not shown as its raw code', () => {
    drawer({ required_doc_rows: [{ card: 'other', doc_type: 'reference_letter', state: 'missing' }] })
    expect(screen.getByTestId('required-missing-reference_letter').textContent).toContain('Reference letter')
  })
  it('a required utility bill not on file is a Missing income row', () => {
    drawer({ income_route: 'str', required_doc_rows: [{ card: 'income', doc_type: 'water_bill', state: 'missing' }] })
    expect(screen.getByTestId('required-missing-water_bill').textContent).toContain('Missing')
  })
  it('every gate code is drawn: another member IC, the recipient IC page, an unreadable document', () => {
    drawer({
      income_route: 'salary', income_working_members: ['father'],
      required_doc_rows: [...THREE_UP,
        { card: 'income', doc_type: 'parent_ic', state: 'uploaded', member: 'father' },
        { card: 'income', doc_type: 'parent_ic', state: 'missing', member: 'mother' },
        { card: 'income', doc_type: 'str_needs_recipient_ic', state: 'missing', member: 'mother' },
        { card: 'income', doc_type: 'income_document_unreadable', state: 'missing' }],
    })
    expect(screen.getByTestId('required-missing-parent_ic-mother').textContent).toContain("Mother's IC")
    expect(screen.getByTestId('required-missing-str_needs_recipient_ic-mother').textContent).toContain("STR page with Mother's IC number")
    expect(screen.getByTestId('required-missing-income_document_unreadable').textContent).toContain('clearer income document')
    expect(screen.getByTestId('uploaded-count').textContent).toBe('(4 of 7 uploaded)')
  })
  it('a still-checking row is neutral, says so, and is never counted as uploaded', () => {
    drawer({
      income_route: 'str', income_earner: 'father',
      required_doc_rows: [...THREE_UP, { card: 'income', doc_type: 'str', state: 'checking' }],
    })
    const row = screen.getByTestId('required-checking-str')
    expect(row.textContent).toContain('Checking')
    expect(row.textContent).toContain('still checking')
    expect(row.textContent).not.toContain('Missing')
    expect(screen.getByTestId('uploaded-count').textContent).toBe('(3 of 4 uploaded)')
  })
  it('an unapproved letter says it needs signing, not "not uploaded yet"', () => {
    drawer({
      income_route: 'salary', income_working_members: ['father'],
      required_doc_rows: [{ card: 'income', doc_type: 'income_evidence', state: 'missing', member: 'father', reason: 'unapproved' }],
    })
    const row = screen.getByTestId('required-missing-income_evidence-father')
    expect(row.textContent).toContain('needs signing and stamping')
    expect(row.textContent).not.toContain('not uploaded yet')
  })
  // Review round 4.
  const higherFact = [{ fact: 'academic', unresolved: [{ code: 'higher_results_missing', params: {} }] }]
  it('B1: a degree-bound SPM-only student missing both: the SPM slip row stays, the higher results is drawn once', () => {
    drawer({
      verdict: higherFact,
      required_doc_rows: [{ card: 'identity', doc_type: 'ic', state: 'uploaded' },
        { card: 'academic', doc_type: 'results_slip', state: 'missing' },
        { card: 'academic', doc_type: 'higher_results', state: 'missing' }],
    })
    expect(screen.getByTestId('required-missing-results_slip').textContent).toContain('SPM results slip')
    expect(screen.getByTestId('higher-missing')).toBeTruthy()
    expect(screen.queryByTestId('required-missing-higher_results')).toBeNull()
    expect(screen.getByTestId('uploaded-count').textContent).toBe('(1 of 3 uploaded)')
  })
  it('B2/S1: a refused copy is Missing with its reason, never "not uploaded yet", and is not counted', () => {
    drawer({
      income_route: 'str', income_earner: 'father', documents: [icDoc, fatherIc, strDoc],
      required_doc_rows: [...THREE_UP,
        { card: 'income', doc_type: 'str', state: 'missing', reason: 'not_household' },
        { card: 'income', doc_type: 'parent_ic', state: 'missing', member: 'father', reason: 'unreadable' },
        { card: 'income', doc_type: 'birth_certificate', state: 'missing', reason: 'stale_unknown_reason' }],
    })
    const str = screen.getByTestId('required-missing-str')
    expect(str.textContent).toContain("not the family's own STR")
    expect(str.textContent).not.toContain('not uploaded yet')
    expect(screen.getByTestId('required-missing-parent_ic-father').textContent).toContain("can't be read")
    expect(screen.getByTestId('required-missing-birth_certificate').textContent).toContain('not accepted')
    expect(screen.getByTestId('uploaded-count').textContent).toBe('(3 of 6 uploaded)')
  })
  it('B2: each refused-copy reason has an English label', () => {
    for (const reason of ['unreadable', 'not_household', 'str_wrong', 'not_approved', 'stale', 'not_this_year', 'wrong_person', 'link', 'refused']) {
      expect(t(`admin.scholarship.docsDrawer.refused.${reason}`)).not.toContain('admin.scholarship')
    }
  })
  it('S2: the applicant IC still being read by our service is a neutral Checking row, not uploaded', () => {
    drawer({ documents: [icDoc], required_doc_rows: [{ card: 'identity', doc_type: 'ic', state: 'checking' }, ...ROWS.slice(1, 3)] })
    const row = screen.getByTestId('required-checking-ic')
    expect(row.textContent).toContain('Checking')
    expect(row.textContent).not.toContain('Missing')
    expect(screen.getByTestId('uploaded-count').textContent).toBe('(0 of 3 uploaded)')
  })
  it('#90 integration S2: our card check could not run (checks_unavailable) - a neutral Checking row, not Missing', () => {
    drawer({ documents: [icDoc], required_doc_rows: [{ card: 'identity', doc_type: 'ic', state: 'uploaded' },
      { card: 'identity', doc_type: 'checks_unavailable', state: 'checking' }] })
    const row = screen.getByTestId('required-checking-checks_unavailable')
    expect(row.textContent).toContain('Our document checks')
    expect(row.textContent).toContain('Checking')
    expect(row.textContent).toContain('still checking')
    expect(row.textContent).not.toContain('Missing')
    expect(row.textContent).not.toContain('Another required document')
    expect(screen.getByTestId('uploaded-count').textContent).toBe('(1 of 2 uploaded)')
  })
  it('an unknown code shows a generic label, never the raw code', () => {
    drawer({ required_doc_rows: [{ card: 'other', doc_type: 'some_new_code', state: 'missing' },
      { card: 'income', doc_type: 'some_new_income_code', state: 'missing', member: 'father' }] })
    expect(screen.getByTestId('required-missing-some_new_code').textContent).toContain('Another required document')
    expect(screen.getByTestId('required-missing-some_new_code').textContent).not.toContain('some_new_code')
    expect(screen.getByTestId('required-missing-some_new_income_code-father').textContent).not.toContain('some_new_income_code')
  })
  it('rows served as null (the api failed) are treated as not served: the placeholders come back', () => {
    drawer({ income_route: 'salary', income_working_members: ['father'], required_doc_rows: null })
    expect(screen.queryByTestId('uploaded-count')).toBeNull()
    expect(screen.getAllByText('Missing').length).toBeGreaterThan(0)
  })
})
