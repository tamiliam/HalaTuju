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
  it('groupRequiredRows adds the chosen route slots to the count; an unusable one is not uploaded', () => {
    const rows = [{ ...ROWS[0], state: 'uploaded' } as never, ROWS[1] as never]
    const g = groupRequiredRows(rows, [{ doc: { id: 1 } }, { doc: null }, { doc: { id: 2 }, unusable: 'x' }])
    expect([g.uploaded, g.total]).toEqual([2, 5])
    // an older api (no rows) keeps no count whatever the slots
    expect(groupRequiredRows(null, [{ doc: null }]).total).toBe(0)
  })
  it('with the route chosen, the route compulsory slots are in the count (mock v2: STR and the father IC)', () => {
    const strDoc = { id: 7, doc_type: 'str', original_filename: 'str.pdf', content_type: 'application/pdf',
      download_url: null, verification_status: 'pending', vision_fields: null, household_member: 'father' }
    drawer({
      income_route: 'str', income_earner: 'father', documents: [icDoc, strDoc],
      required_doc_rows: [{ ...ROWS[0], state: 'uploaded' }, { ...ROWS[1], state: 'uploaded' }, { ...ROWS[2], state: 'uploaded' }],
    })
    // 3 required rows + STR (filled) + father IC (Missing)
    expect(screen.getByTestId('uploaded-count').textContent).toBe('(4 of 5 uploaded)')
  })
  it('a required utility bill not on file is a Missing income row', () => {
    drawer({ income_route: 'str', required_doc_rows: [{ card: 'income', doc_type: 'water_bill', state: 'missing' }] })
    expect(screen.getByTestId('required-missing-water_bill').textContent).toContain('Missing')
  })
})
