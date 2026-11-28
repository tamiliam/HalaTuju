/**
 * @jest-environment jsdom
 *
 * REQUEST #62 — the STUDENT sees an entered subject the results slip does not show (rendered).
 *
 * Both readings come from the server: the checklist from `academic_check.extra`, the coach from
 * the help response's `extra_subjects` (`slip_coach.coach_detail`), so they cannot disagree. The
 * tone is "please check", never "you are wrong". `t` echoes its key.
 *
 * Chip Sprint 5 Phase C: the checklist draws the SERVED chips (`AcademicChecklist`); the old per-status
 * labels went with the fallback, so the cases below hand the card its served chips.
 */
import { render, screen, waitFor } from '@testing-library/react'

import { AcademicChecklist } from './checklists'
import DocumentHelpCoach from '../DocumentHelpCoach'
import type { AcademicCheck, ApplicantDocument } from '@/lib/api'
import type { DocChipData } from '@/lib/docChips'
import * as api from '@/lib/api'

jest.mock('@/lib/api', () => ({
  __esModule: true,
  ...jest.requireActual('@/lib/api'),
  getDocumentHelp: jest.fn(),
}))
const mockApi = api as jest.Mocked<typeof api>

const t = (k: string) => k
/** Echoes every key but the coach's per-subject line, so the NAMED subject can be asserted. */
const tSubject = (k: string) => (k === 'scholarship.docs.help.extraSubject' ? 'entered {subject}, please check' : k)

const check = (over: Partial<AcademicCheck>): AcademicCheck => ({
  name: 'match', subjects: 'match', results: 'match', candidate_name: 'PRIYA',
  exam: '', exam_year: '', missing: [], extra: [], mismatched: [], uncertain: [], slip_count: 2,
  ...over,
})

const chip = (key: string, state: DocChipData['state'], student_action: DocChipData['student_action'] = 'none'): DocChipData => ({
  key, status: 'unknown', state, student_action, reason: '', kind: 'fact', label: `scholarship.docs.slipCheck.${key}` })
const ALL_CHIPS = [chip('name', 'green'), chip('subjects', 'red', 'fix_entry'), chip('results', 'green')]

const slipDoc = (academic: AcademicCheck, id = 401, chips: DocChipData[] = ALL_CHIPS) => ({
  id, doc_type: 'results_slip', academic_check: academic, vision_run_at: null,
  vision_fields: { student_verdict: 'ok' }, chips,
}) as unknown as ApplicantDocument

describe('the results-slip checklist', () => {
  it('⚠ NAMES AN ENTERED SUBJECT THE SLIP DOES NOT SHOW, without a broken count', () => {
    render(<AcademicChecklist doc={slipDoc(check({ subjects: 'mismatch', extra: ['Fizik'] }))} t={t} />)
    expect(screen.getByText('documentsTab.slip.notOnSlip: Fizik')).toBeTruthy()
    expect(screen.queryByText(/\(2\/2\)/)).toBeNull()
    expect(document.querySelector('[data-chip-action]')?.getAttribute('data-chip-action')).toBe('fix_entry')
  })

  it('shows missing AND extra together when both are served', () => {
    render(<AcademicChecklist
      doc={slipDoc(check({ subjects: 'mismatch', missing: ['KIMIA'], extra: ['Fizik'] }))} t={t} />)
    expect(screen.getByText(
      'documentsTab.slip.missing: KIMIA; documentsTab.slip.notOnSlip: Fizik')).toBeTruthy()
  })
})

describe('the document coach', () => {
  beforeEach(() => {
    window.localStorage.clear()
    mockApi.getDocumentHelp.mockReset()
  })

  it('⚠ NAMES THE EXTRA SUBJECT AND LINKS TO THE GRADES PAGE', async () => {
    mockApi.getDocumentHelp.mockResolvedValue({
      message: '', source: 'fallback', verdict: 'slip_subjects_extra', extra_subjects: ['Fizik'] })
    render(<DocumentHelpCoach doc={slipDoc(check({ subjects: 'mismatch', extra: ['Fizik'] }), 402)}
                              token="tok" t={tSubject} lang="en" />)
    await waitFor(() => expect(screen.getByText('entered Fizik, please check')).toBeTruthy())
    expect(screen.getByText('scholarship.docs.help.fallback.slip_subjects_extra')).toBeTruthy()
    const link = screen.getByText('scholarship.docs.help.adjustGrades').closest('a')
    expect(link?.getAttribute('href')).toBe('/onboarding/grades')
  })
})

describe('request #62 review 2: nothing compared, nothing shown', () => {
  it('a not-compared slip (the server serves only Name) draws no Subjects or Results row and no badge key', () => {
    const { container } = render(<AcademicChecklist
      doc={slipDoc(check({ subjects: 'not_compared', results: 'not_compared' }), 401, [chip('name', 'green')])} t={t} />)
    expect(container.textContent).not.toContain('not_compared')
    expect(screen.queryByText(/scholarship\.docs\.slipCheck\.subjects/)).toBeNull()
    expect(screen.queryByText(/scholarship\.docs\.slipCheck\.results/)).toBeNull()
    expect(screen.getAllByText(/scholarship\.docs\.slipCheck\.name/).length).toBeGreaterThan(0)   // the row and its chip
  })
})
