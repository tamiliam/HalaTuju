/**
 * @jest-environment jsdom
 */
/**
 * Request #90 P2f2e-3: the drawer's income documents draw `card_chips` (the chips the Income card reads), against
 * the approved mock v2, Case 2 (STR route, the father is the STR holder, last year's STR). All values invented.
 */
import { render } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import { chipText, drawerChips, drawerPill } from './docChipRow'
import DocChecksPanel from '@/components/DocChecksPanel'
import type { AdminApplicantDocument, AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'

const t = (key: string, params?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  let s = typeof v === 'string' ? v : key
  for (const [k, val] of Object.entries(params || {})) s = s.replace(`{${k}}`, val)
  return s
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t, locale: 'en' }) }))

type Row = [key: string, status: string, reason: string, extra?: Record<string, unknown>]
const doc = (id: number, doc_type: string, rows: Row[] | null, pill = 'verified', extra: Record<string, unknown> = {}) => ({
  id, doc_type, household_member: 'father', original_filename: `${doc_type}.pdf`, storage_path: 'x',
  uploaded_at: '2026-10-30T00:00:00Z', superseded_at: null,
  // the older chips say something else on purpose: an income document must never draw them
  chips: [{ key: 'evidence', status: 'not', state: 'red', student_action: 'none', reason: 'unread', kind: 'fact' }], chip_pill: 'problem',
  card_chips: rows && { track: 'x', missing: false, waiting: false, pill,
    rows: rows.map(([key, status, reason, more]) => ({ key, status, reason, note: false, ...more })) },
  ...extra,
}) as unknown as AdminApplicantDocument

const STR = () => doc(1, 'str', [['recipient', 'verified', 'match'], ['ic_no', 'verified', 'match'], ['status', 'verified', 'read'],
  ['current', 'not', 'stale'], ['type', 'verified', 'genuine']], 'problem')
const FATHER_IC = () => doc(2, 'parent_ic', [['type', 'verified', 'genuine'], ['name', 'verified', 'match'], ['ic_no', 'verified', 'match'],
  ['relationship', 'verified', 'match']])

const drawn = (d: AdminApplicantDocument) => drawerChips(d).map((c) => `${chipText(c, t as never)}:${c.state}`)
const panel = (d: AdminApplicantDocument) => render(
  <DocChecksPanel checks={{ chips: drawerChips(d), pill: drawerPill(d), docType: d.doc_type }} />).container

describe('mock v2, Case 2: the Income documents', () => {
  it('draws the STR and the father\'s IC exactly as approved', () => {
    const { container } = render(<DocumentsDrawer t={t as never} busy="" setViewerDoc={() => {}} doReRunVision={() => {}} canWrite={false}
      app={{ income_route: 'str', income_earner: 'father', documents: [STR(), FATHER_IC()], verdict: [] } as unknown as AdminScholarshipDetail} />)
    const lines = Array.from(container.querySelectorAll('[data-chip-line]')).map((l) => l.textContent)
    expect(lines).toHaveLength(2)
    expect(lines.join(' ')).not.toContain('Evidence')
    expect(drawn(STR())).toEqual(['Name:green', 'IC No:green', 'Status:green', 'Year:red', 'Type:green'])
    expect(drawn(FATHER_IC())).toEqual(['Name:green', 'IC No:green', 'Relationship:green', 'Type:green'])
    expect([drawerPill(STR()), drawerPill(FATHER_IC())]).toEqual(['problem', 'verified'])
  })
})

describe("a brother's or sister's STR", () => {
  it('draws the red Relationship chip and says it does not count', () => {
    const d = doc(20, 'str', [['recipient', 'verified', 'match'], ['current', 'verified', 'read'], ['type', 'verified', 'genuine'],
      ['relationship', 'not', 'mismatch']], 'problem', { household_member: 'brother' })
    expect(drawn(d)).toEqual(['Name:green', 'Year:green', 'Relationship:red', 'Type:green'])
    expect(panel(d).textContent).toContain("A brother's or sister's STR does not count.")
  })
})

describe('which chips a document draws', () => {
  it('identity, academic and offer documents keep the older chips', () => {
    for (const type of ['ic', 'results_slip', 'higher_results', 'offer_letter']) {
      const d = doc(3, type, [['name', 'verified', 'match']])
      expect(drawn(d)).toEqual(['Evidence:red'])
      expect(drawerPill(d)).toBe('problem')
    }
  })
  it('an income document with no card chips draws none, with the Unread pill', () => {
    const d = doc(4, 'epf', null)
    expect(drawn(d)).toEqual([])
    expect(drawerPill(d)).toBe('unread')
  })
  it('the copied figures stay, after the chips', () => {
    const d = doc(5, 'salary_slip', [['type', 'verified', 'genuine'], ['date', 'verified', 'current']], 'verified', {
      chips: [{ key: 'date', status: 'not', state: 'red', student_action: 'none', reason: 'x', kind: 'fact' },
        { key: 'amount', status: 'unknown', state: 'grey', student_action: 'none', reason: 'read', kind: 'plain', value: '900' }] })
    expect(drawn(d)).toEqual(['Date:green', 'Type:green', 'RM 900:grey'])
  })
  it('a refused figure keeps its amber warning and turns a green pill to check, never a problem pill', () => {
    const refused = { chips: [{ key: 'amount', status: 'partial', state: 'amber', student_action: 'none', reason: 'figure_refused', kind: 'fact' }] }
    const d = doc(5, 'salary_slip', [['type', 'verified', 'genuine']], 'verified', refused)
    expect(drawn(d)).toEqual(['Type:green', 'Amount:amber'])
    expect(drawerPill(d)).toBe('check')
    expect(drawerPill(doc(5, 'salary_slip', [['type', 'not', 'wrong_type']], 'problem', refused))).toBe('problem')
  })
  it('a certificate that proves two earners names each Relationship chip', () => {
    const d = doc(6, 'birth_certificate', [['relationship', 'verified', 'match', { earner: 'mother' }],
      ['relationship', 'not', 'cannot_verify', { earner: 'father' }]])
    expect(drawn(d)).toEqual(['Relationship (Mother):green', 'Relationship (Father):red'])
  })
})

describe('the Checks panel words', () => {
  it('a green chip with a note says why it is not a clean match', () => {
    const c = panel(doc(7, 'birth_certificate', [['relationship', 'verified', 'close', { note: true }], ['child', 'verified', 'match']]))
    expect(Array.from(c.querySelectorAll('[data-check-note]')).map((n) => n.textContent))
      .toEqual(['Accepted, with a note: A near match. Check it by eye.'])
  })
  it('an unsigned letter, an old slip and a relationship we cannot prove each say so', () => {
    const word = (d: AdminApplicantDocument) => panel(d).querySelector('[data-check-reason]')?.textContent
    expect(word(doc(8, 'income_support_doc', [['type', 'not', 'unapproved']]))).toBe('The letter has no signature or stamp.')
    expect(word(doc(9, 'salary_slip', [['date', 'not', 'stale']]))).toBe('Older than 12 months.')
    expect(word(doc(10, 'guardianship_letter', [['relationship', 'not', 'cannot_verify']]))).toBe('The name and IC No do not prove this relationship.')
  })
})
