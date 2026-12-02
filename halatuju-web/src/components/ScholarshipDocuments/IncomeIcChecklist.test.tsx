/**
 * @jest-environment jsdom
 *
 * The earner's IC card the student sees (chip Doc 7; was TD-742 linkage Phase 1). The server serves the
 * chips (`doc_chips_student`, shared parity fixture student_cases): IC No and Name compared with that person's
 * income document. A match is green; a clash is red with "check this is the same person as on their income
 * document"; a possible wrong card is amber, "we will check this for you"; no income document yet is grey with
 * no line. `t` echoes its key, so the assertions read against i18n keys. Fake values only.
 */
import { render, screen } from '@testing-library/react'
import { IncomeIcChecklist } from './checklists'
import type { ApplicantDocument, IncomeIcCheck } from '@/lib/api'

const t = (key: string) => key

const I = 'scholarship.docs.icCheck.'
const chip = (key: string, state: string, student_action: string, reason = '') => ({
  key, status: ({ green: 'verified', amber: 'partial', red: 'not', grey: 'unknown' } as Record<string, string>)[state],
  state, student_action, reason, kind: 'fact', label: I + key,
})
const WRONG_CARD = [chip('icNo', 'amber', 'we_check', 'wrong_card'), chip('name', 'amber', 'we_check', 'wrong_card')]
const CLASH = [chip('icNo', 'red', 'fix_entry', 'mismatch'), chip('name', 'red', 'fix_entry', 'mismatch')]
const NO_PROOF = [chip('icNo', 'grey', 'none', 'no_ref'), chip('name', 'grey', 'none', 'no_ref')]

function icDoc(extra: Partial<IncomeIcCheck>, chips: object[]): ApplicantDocument {
  const income_ic_check = {
    member: 'mother', name: 'TEST PARENT ONE', nric: '030303-14-0002', address: '',
    name_status: 'match', readable: true, proof_kind: 'str',
    proof_name_status: 'mismatch', proof_nric_status: 'mismatch', chain_verified: true, wrong_card: true,
    ...extra,
  } as IncomeIcCheck
  return { id: 1, doc_type: 'parent_ic', vision_run_at: '2026-11-25T00:00:00Z', income_ic_check, chips } as unknown as ApplicantDocument
}

describe('IncomeIcChecklist draws the served chips', () => {
  test('a possible wrong card: both rows amber, "we will check this for you"', () => {
    const { container } = render(<IncomeIcChecklist doc={icDoc({ display_wrong_card: true }, WRONG_CARD)} t={t} />)
    expect([...container.querySelectorAll('[data-chip]')].map((e) => e.getAttribute('data-chip'))).toEqual(['amber', 'amber'])
    expect(screen.getAllByText(I + 'action.weCheck')).toHaveLength(2)
  })

  test('a clash with the income document: red, check it is the same person', () => {
    render(<IncomeIcChecklist doc={icDoc({ display_wrong_card: false }, CLASH)} t={t} />)
    expect(screen.getAllByText(I + 'action.fixProof')).toHaveLength(2)
  })

  test('no income document yet: grey, no action line, the values read still shown', () => {
    const { container } = render(<IncomeIcChecklist doc={icDoc({ display_proof_name_status: 'no_ref',
      display_proof_nric_status: 'no_ref' }, NO_PROOF)} t={t} />)
    expect(container.querySelectorAll('[data-chip-action]')).toHaveLength(0)
    expect(container.textContent).toContain('TEST PARENT ONE')
    expect(container.textContent).toContain('030303-14-0002')
  })

  test('a non-text IC number does not break the card (chip S9 B2 round 2)', () => {
    const d = icDoc({ nric: 12345 as unknown as string }, NO_PROOF)
    expect(() => render(<IncomeIcChecklist doc={d} t={t} />)).not.toThrow()
  })
})
