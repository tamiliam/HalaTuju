/**
 * @jest-environment jsdom
 *
 * Chip S6: the student's birth certificate and guardianship checklists draw the chips (the field name only)
 * with the line saying what to do next. `t` echoes its key, so the assertions read against i18n keys.
 * (#78 history: a far name beside a one-digit-off number is `check_both`, amber, never red.)
 */
import { render, screen } from '@testing-library/react'
import { BcChecklist, GuardianshipChecklist } from './checklists'
import type { ApplicantDocument } from '@/lib/api'

const t = (key: string) => key

// A chip as the server serves it (`doc_chips_relationship`, shared parity fixture student_cases).
const STATUS: Record<string, string> = { green: 'verified', amber: 'partial', red: 'not', grey: 'unknown' }
const chip = (key: string, state: string, student_action = 'none', reason = '') =>
  ({ key, status: STATUS[state], state, student_action, reason, kind: 'fact', label: `scholarship.docs.relCheck.${key}` })
const FATHER_NONE = chip('father', 'grey', 'none', 'no_father')

const bcDoc = (mother_status: string, extra: object = {}) => ({
  id: 1, doc_type: 'birth_certificate',
  bc_check: { child_name: 'A CHILD', child_status: 'match', mother_name: 'A MOTHER', mother_nric: '000000-00-0000',
              mother_status, father_name: '', father_status: 'no_ref', bc_number: '', link: 'amber' },
  ...extra,
}) as unknown as ApplicantDocument

describe('BcChecklist (chip S6)', () => {
  test('check_both: an amber Mother chip with the we-check line, the old words gone', () => {
    const chips = [chip('child', 'green'), chip('mother', 'amber', 'we_check', 'check_both'), FATHER_NONE]
    const { container } = render(<BcChecklist doc={bcDoc('check_both', { chips })} t={t} />)
    expect(screen.getAllByText('scholarship.docs.relCheck.mother').length).toBeGreaterThan(0)
    expect(container.querySelector('[data-chip="amber"]')).toBeTruthy()
    expect(container.querySelector('[data-chip-action="we_check"]')).toBeTruthy()
    expect(container.querySelector('[data-chip="red"]')).toBeNull()
    expect(screen.queryByText('scholarship.docs.relCheck.reviewing')).toBeNull()
  })

  test('a mismatch is red and tells the student to check what they entered', () => {
    const chips = [chip('child', 'green'), chip('mother', 'red', 'fix_entry', 'mismatch'), FATHER_NONE]
    const { container } = render(<BcChecklist doc={bcDoc('mismatch', { chips })} t={t} />)
    expect(container.querySelector('[data-chip="red"]')).toBeTruthy()
    expect(screen.getByText('scholarship.docs.relCheck.action.fixEntry')).toBeTruthy()
  })

  test('a certificate naming no father shows Father grey, no action', () => {
    const chips = [chip('child', 'green'), chip('mother', 'green', 'none', 'match'), FATHER_NONE]
    const { container } = render(<BcChecklist doc={bcDoc('match', { chips })} t={t} />)
    expect(screen.getAllByText('scholarship.docs.relCheck.father').length).toBeGreaterThan(0)
    expect(container.querySelectorAll('[data-chip="grey"]').length).toBe(1)
    expect(container.querySelector('[data-chip-action]')).toBeNull()
  })

  test('a wrong type: red Type first, every name chip red, no values, upload again', () => {
    const chips = [chip('type', 'red', 'reupload', 'not_birth_certificate'),
      ...['child', 'mother', 'father'].map((k) => chip(k, 'red', 'reupload', 'not_birth_certificate'))]
    const doc = bcDoc('match', { authenticity: { status: 'not_birth_certificate', reason: '' }, chips })
    const { container } = render(<BcChecklist doc={doc} t={t} />)
    expect(container.querySelectorAll('[data-chip="red"]').length).toBe(4)
    expect(container.textContent).not.toContain('A MOTHER')
    expect(container.querySelector('[data-chip-action="reupload"]')).toBeTruthy()
    expect(screen.getAllByText('scholarship.docs.relCheck.action.reuploadBc').length).toBeGreaterThan(0)
  })

  test('an older wrong-type word on a served capped chip still asks for the birth certificate', () => {
    const chips = [{ key: 'child', status: 'not', state: 'red', student_action: 'reupload', reason: 'not_document', kind: 'fact' }]
    render(<BcChecklist doc={bcDoc('match', { chips })} t={t} />)
    expect(screen.getAllByText('scholarship.docs.relCheck.action.reuploadBc').length).toBeGreaterThan(0)
  })

  test('the guardianship letter has no Type chip', () => {
    const chips = [chip('guardian', 'green', 'none', 'match'), chip('ward', 'amber', 'we_check', 'check')]
    const doc = { id: 2, doc_type: 'guardianship_letter', chips, authenticity: { status: 'suspect', reason: '' },
      guardianship_check: { guardian_name: 'G', guardian_nric: '', guardian_status: 'match', ward_name: 'W', ward_status: 'check', link: 'amber' } } as unknown as ApplicantDocument
    render(<GuardianshipChecklist doc={doc} t={t} />)
    expect(screen.queryByText('scholarship.docs.relCheck.type')).toBeNull()
    expect(screen.getAllByText('scholarship.docs.relCheck.guardian').length).toBeGreaterThan(0)
    expect(screen.getAllByText('scholarship.docs.relCheck.ward').length).toBeGreaterThan(0)
  })
})
