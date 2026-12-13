/**
 * @jest-environment jsdom
 *
 * REQUEST #62 — a subject the student ENTERED that the results slip does not show, in the cockpit.
 *
 * The server decides (`academic_engine.student_slip_check`: `subjects` = 'mismatch' when a slip
 * subject was not entered OR an entered one is not on a fully read slip, with the `extra` list) and
 * the verdict carries `academic_extra_subjects`. The browser never derives the rule; this file
 * asserts the officer SEES it: the drawer's Subjects chip goes red on an extra-only check (the
 * control: green on a clean one) and the Academic card names the new item.
 */
import { screen } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit, cockpitLoaded } from '@/test/renderCockpit'
import { buildServedDocument, buildVerdict, fakeServedChip } from '@/test/adminApplicationDetail'
import type { AcademicCheck } from '@/lib/api'

installCockpitConsoleGuard()

const loaded = () => cockpitLoaded()
const SUBJECTS_CHIP = 'admin.scholarship.docsDrawer.fact.subjects'

const check = (over: Partial<AcademicCheck>): AcademicCheck => ({
  name: 'match', subjects: 'match', results: 'match', candidate_name: 'TEST STUDENT 07',
  exam: '', exam_year: '', missing: [], extra: [], mismatched: [], uncertain: [], slip_count: 2,
  ...over,
})

const mount = async (academic: AcademicCheck, subjects: 'red' | 'green', verdict = buildVerdict()) => {
  // What the server serves (doc_chip_parity: slip subjects mismatch = red, a clean slip = green).
  const chips = [fakeServedChip('name', 'green', 'match'), fakeServedChip('subjects', subjects, subjects === 'red' ? 'mismatch' : 'match'),
    fakeServedChip('results', 'green', 'match')]
  renderCockpit({ role: 'super', writes: true, stage: 'interviewing', build: {
    documents: [buildServedDocument('results_slip', chips, { id: 320, academic_check: academic })], verdict } })
  await loaded()
}

describe('an entered subject the slip does not show', () => {
  it('⚠ REDS THE SUBJECTS CHIP when the server serves an extra-only mismatch', async () => {
    await mount(check({ subjects: 'mismatch', extra: ['Fizik'] }), 'red')
    expect(screen.getByText(SUBJECTS_CHIP).className).toContain('text-critical-700')
  })

  it('and the control: a clean slip check keeps the chip green', async () => {
    await mount(check({}), 'green')
    expect(screen.getByText(SUBJECTS_CHIP).className).toContain('text-positive-700')
  })

  // Request #90 P2d1 (mock v2): the Academic tile shows its band only; the reason is the Academic
  // row under the tiles, from the served card note (the red Subjects chip, with its points).
  it('the Academic row names the red Subjects chip', async () => {
    const verdict = buildVerdict({ academic: 'review' }).map((f) => f.fact === 'academic'
      ? { ...f, unresolved: [{ code: 'academic_extra_subjects', params: { subjects: 'Fizik' } }] } : f)
    const notes = [{
      card: 'academic' as const, band: 'unsure', points: 3, waiting: false, blocks: false, blockCode: null,
      found: [{ doc: 'results_slip', track: 'spm_slip', chip: 'subjects', state: 'red' as const, reason: 'mismatch', points: 3 }],
      rules: [], kind: 'toCertain' as const, needed: [{ doc: 'results_slip', action: 'check' as const }],
    }]
    renderCockpit({ role: 'super', writes: true, stage: 'interviewing', build: {
      documents: [buildServedDocument('results_slip', [fakeServedChip('subjects', 'red', 'mismatch')],
        { id: 320, academic_check: check({ subjects: 'mismatch', extra: ['Fizik'] }) })],
      verdict, ai_card_notes: notes } })
    await loaded()
    const row = screen.getByTestId('verdict-row-academic')
    expect(row.textContent).toContain('admin.scholarship.verdict.notes.red_one')
    expect(row.textContent).toContain('admin.scholarship.verdict.notes.need.results_slip.check')
  })
})
