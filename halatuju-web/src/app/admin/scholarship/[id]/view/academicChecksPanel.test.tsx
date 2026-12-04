/**
 * @jest-environment jsdom
 */
/**
 * Chip Sprint 5, Phase D: a results slip, higher results, semester result or school-leaving certificate
 * shows what the document says beside what the application says ONLY in the opened document's Checks
 * panel, built inside the viewer's lazy chunk. The drawer row shows no names, IC numbers or schools. Presenting only:
 * every value is a field the API already serves, all invented.
 */
import { readFileSync } from 'fs'
import { join } from 'path'
import { render } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import DocChecksPanel from '@/components/DocChecksPanel'
import type { ViewerDoc } from '@/components/DocViewer'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'
import { STATE_COLOURS } from '@/lib/docChips'

const t = (key: string, params?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  let s = typeof v === 'string' ? v : key
  for (const [k, val] of Object.entries(params || {})) s = s.replace(`{${k}}`, val)
  return s
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t, locale: 'en' }) }))

const chip = (key: string, state: string, reason = 'x', extra: Record<string, unknown> = {}) =>
  ({ key, status: 'x', state, student_action: 'none', reason, kind: 'fact', ...extra })
const base = (doc_type: string, chips: unknown[], extra: Record<string, unknown>) => ({
  id: 5, doc_type, household_member: '', original_filename: 'x.pdf', storage_path: 'x',
  uploaded_at: '2026-10-30T00:00:00Z', read_at: '2026-10-31T00:00:00Z', superseded_at: null,
  download_url: 'https://example.test/x.pdf', content_type: 'application/pdf', chips, chip_pill: 'check',
  vision_fields: { fields: { any: 'x' }, student_verdict: 'ok' }, ...extra,
})
const slip = (chips: unknown[], c: Record<string, unknown> = {}) => base('results_slip', chips, {
  academic_check: { name: 'match', subjects: 'mismatch', results: 'mismatch', candidate_name: 'SAMPLE SLIP NAME',
    exam: 'SPM', exam_year: '2025', exam_year_status: 'current', missing: ['Sejarah'], extra: ['Biologi'],
    mismatched: [{ subject: 'Matematik', typed: 'A', slip: 'B' }], uncertain: [], slip_count: 9, ...c },
})
const higher = (chips: unknown[], c: Record<string, unknown> = {}) => base('higher_results', chips, {
  results_kind: 'stpm',
  higher_check: { name: 'match', candidate_name: 'SAMPLE HIGHER NAME', exam: 'STPM', kind_held: 'stpm',
    kind_detected: 'matric', kind_status: 'different', cgpa_slip: 3.5, cgpa_entered: 3.2, cgpa_status: 'mismatch',
    grades_status: 'pending', missing: [], mismatched: [], unrecognised: ['Pengajian Am X'], readable: true,
    note: '', note_kind: '', note_path: '', uncertain: [{ subject: 'Ekonomi', typed: 'A', slip: 'A-' }], ...c },
})
const semester = (chips: unknown[], c: Record<string, unknown> = {}) => base('semester_result', chips, {
  semester_check: { name: 'SAMPLE SEMESTER NAME', nric: '030303050005', cgpa: '3.71', name_status: 'match',
    nric_status: 'match', ...c },
})
const leaving = (chips: unknown[], c: Record<string, unknown> = {}) => base('school_leaving_cert', chips, {
  school_leaving_check: { school: 'SMK SAMPLE DOC SCHOOL', school_status: 'partial', name: 'SAMPLE LEAVING NAME',
    name_status: 'match', nric: '030303050005', nric_status: 'match', kelakuan: 'Baik', kelakuan_status: 'good',
    activities: '', ...c },
})
const app = (doc: unknown) => ({ name: 'SAMPLE STUDENT', nric: '030303050009', school: 'SMK SAMPLE APP SCHOOL',
  income_route: '', income_earner: '', documents: [doc], verdict: [] }) as unknown as AdminScholarshipDetail

function open(doc: unknown) {
  let viewer: ViewerDoc | null = null
  const r = render(<DocumentsDrawer app={app(doc)} t={t as never} busy="" canWrite={false}
    setViewerDoc={(v) => { viewer = v }} doReRunVision={() => {}} />)
  ;(r.container.querySelector('button[title]') as HTMLButtonElement).click()
  return { drawer: r.container.textContent || '', viewer: viewer as unknown as ViewerDoc }
}
async function panel(doc: { doc_type: string }) {
  return render(<DocChecksPanel checks={open(doc).viewer.checks!} />).container
}
const row = (c: HTMLElement, id: string) => c.querySelector(`[data-academic-row="${id}"]`)
const text = (c: HTMLElement, id: string) => row(c, id)?.querySelector('dd')?.textContent

const SLIP = [chip('name', 'green'), chip('subjects', 'red', 'mismatch'), chip('results', 'red', 'mismatch'),
  chip('examYear', 'green', '', { kind: 'year', value: '2025' })]
const HIGHER = [chip('name', 'green'), chip('kind', 'red', 'different'), chip('cgpa', 'red', 'mismatch'),
  chip('results', 'amber', 'pending')]
const SEMESTER = [chip('name', 'green'), chip('ic_no', 'green'), chip('cgpa', 'grey', '', { kind: 'plain', value: '3.71' })]
const LEAVING = [chip('school', 'amber', 'partial'), chip('name', 'green'), chip('ic_no', 'green'), chip('behaviour', 'green')]

describe('the Checks panel for an academic document', () => {
  test.each([
    ['results slip', slip(SLIP), ['SAMPLE SLIP NAME', 'SAMPLE STUDENT']],
    ['higher results', higher(HIGHER), ['SAMPLE HIGHER NAME', 'SAMPLE STUDENT']],
    ['semester result', semester(SEMESTER), ['SAMPLE SEMESTER NAME', '030303', 'SAMPLE STUDENT']],
    ['school-leaving', leaving(LEAVING), ['SAMPLE LEAVING NAME', '030303', 'SMK SAMPLE', 'SAMPLE STUDENT']],
  ])('%s: names, IC numbers and schools are in the panel, never in the drawer row', async (_n, doc, secrets) => {
    const drawer = open(doc).drawer
    for (const s of secrets) expect(drawer).not.toContain(s)
    const c = await panel(doc)
    for (const s of secrets) expect(c.textContent).toContain(s)
  })

  test('results slip: Name beside the application, the compare lists, the year in the Year chip colour', async () => {
    const c = await panel(slip(SLIP))
    expect(row(c, 'checks.academic.onDoc.name')!.textContent).toBe('Name on the documentSAMPLE SLIP NAME')
    expect(row(c, 'checks.academic.onApp.name')!.textContent).toBe('Name on the applicationSAMPLE STUDENT')
    expect(text(c, 'checks.academic.subjectsRead')).toBe('9')
    expect(text(c, 'checks.academic.notEntered')).toBe('Sejarah')
    expect(text(c, 'checks.academic.notOnDoc')).toBe('Biologi')
    expect(text(c, 'checks.academic.gradesDiffer')).toBe('Matematik: A entered, B on the document')
    expect(row(c, 'checks.academic.checkByEye')).toBeNull()   // an empty list draws no row
    expect(text(c, 'fact.current')).toBe('2025')
    expect(row(c, 'fact.current')!.querySelector('dd span')!.className).toContain(STATE_COLOURS.green.text)
    // The chips themselves, the read time and the upload time stay as the panel draws them.
    expect(c.textContent).toContain('Read ')
    expect(c.textContent).toContain('Uploaded ')
    expect(c.querySelectorAll('[data-check]').length).toBe(SLIP.length)
  })

  test('no Rule line in the academic panel', async () => {
    const c = await panel(slip(SLIP))
    expect(c.textContent).not.toMatch(/Rule/)
  })

  test('higher results: Name, Kind declared vs detected, CGPA entered vs read, the Results rows', async () => {
    const c = await panel(higher([chip('type', 'amber', 'suspect'), ...HIGHER], { exam_year: '2025', }))
    expect(text(c, 'checks.academic.onDoc.name')).toBe('SAMPLE HIGHER NAME')
    expect(text(c, 'checks.academic.onDoc.kind')).toBe('Matriculation results')
    expect(text(c, 'checks.academic.onApp.kind')).toBe('STPM results')
    expect(row(c, 'checks.academic.onDoc.kind')!.querySelector('dd span')!.className).toContain(STATE_COLOURS.red.text)
    expect(text(c, 'checks.academic.onDoc.cgpa')).toBe('3.50')
    expect(text(c, 'checks.academic.onApp.cgpa')).toBe('3.20')
    expect(row(c, 'checks.academic.onDoc.cgpa')!.querySelector('dd span')!.className).toContain(STATE_COLOURS.red.text)
    expect(text(c, 'checks.academic.checkByEye')).toBe('Ekonomi: A entered, A- on the document')
    expect(text(c, 'checks.academic.notRecognised')).toBe('Pengajian Am X')
    expect(text(c, 'fact.current')).toBe('2025')
  })

  test('semester result: Name, IC No (formatted) and the CGPA as a plain value with no colour', async () => {
    const c = await panel(semester(SEMESTER))
    expect(text(c, 'checks.academic.onDoc.ic_no')).toBe('030303-05-0005')
    expect(text(c, 'checks.academic.onApp.ic_no')).toBe('030303-05-0009')
    expect(text(c, 'fact.cgpa')).toBe('3.71')
    expect(row(c, 'fact.cgpa')!.querySelector('dd span')!.className).toBe('')
  })

  test('review r4: the CGPA shows its term; a page-1 CGPA of a longer transcript takes the amber CGPA chip', async () => {
    const latest = [chip('name', 'green'), chip('ic_no', 'green'), chip('cgpa', 'amber', 'check_latest'),
      chip('cgpa', 'grey', '', { kind: 'plain', value: '3.71' })]
    const c = await panel(semester(latest, { kind_status: 'match', cgpa_status: 'check_latest', cgpa_term: 'SAMPLE TERM 1' }))
    expect(text(c, 'fact.cgpa')).toBe('3.71 (SAMPLE TERM 1)')
    expect(row(c, 'fact.cgpa')!.querySelector('dd span')!.className).toContain(STATE_COLOURS.amber.text)
    // A one-page read: the term beside the value, and no colour (today's plain value).
    const plain = await panel(semester(SEMESTER, { kind_status: 'match', cgpa_status: 'read', cgpa_term: 'SAMPLE TERM 2' }))
    expect(text(plain, 'fact.cgpa')).toBe('3.71 (SAMPLE TERM 2)')
    expect(row(plain, 'fact.cgpa')!.querySelector('dd span')!.className).toBe('')
    // No term served (an old read, or none printed): the value alone.
    expect(text(await panel(semester(SEMESTER)), 'fact.cgpa')).toBe('3.71')
  })

  test('semester method: the institution read is an officer row coloured by its chip; an old read has none', async () => {
    const read = { institution: 'SAMPLE UNIVERSITY', institution_status: 'shown', kind_status: 'match', cgpa_status: 'read' }
    const c = await panel(semester([...SEMESTER, chip('institution', 'amber', 'untied')], read))
    expect(text(c, 'fact.institution')).toBe('SAMPLE UNIVERSITY')
    expect(row(c, 'fact.institution')!.querySelector('dd span')!.className).toContain(STATE_COLOURS.amber.text)
    expect(row(await panel(semester(SEMESTER)), 'fact.institution')).toBeNull()
  })

  test('semester method Rule 2: a wrong document drops the name and IC reads (served kind_status or red Type)', async () => {
    const wrong = { kind_status: 'not_semester_result', cgpa: '' }
    for (const chips of [[chip('type', 'red', 'not_semester_result'), chip('name', 'red', 'not_semester_result')], SEMESTER.slice(0, 2)]) {
      const c = await panel(semester(chips, wrong))
      expect(text(c, 'checks.academic.onDoc.name')).toBe('Not shown')
      expect(text(c, 'checks.academic.onDoc.ic_no')).toBe('Not shown')
      expect(text(c, 'checks.academic.onApp.name')).toBe('SAMPLE STUDENT')
    }
  })

  test('semester method: a wrong document blanks the institution read too; a right kind still shows it', async () => {
    const inst = { institution: 'ZZ TEST COLLEGE', institution_status: 'shown', cgpa: '' }
    const redType = [chip('type', 'red', 'not_semester_result'), chip('institution', 'amber', 'untied')]
    for (const [chips, extra] of [[redType, { kind_status: '' }],
      [[chip('institution', 'amber', 'untied')], { kind_status: 'not_semester_result' }]] as const) {
      const c = await panel(semester([...chips], { ...inst, ...extra }))
      expect(c.textContent).not.toContain('ZZ TEST COLLEGE')
      expect(text(c, 'fact.institution')).toBe('Not shown')
    }
    const right = await panel(semester([chip('institution', 'amber', 'untied')], { ...inst, kind_status: 'match' }))
    expect(text(right, 'fact.institution')).toBe('ZZ TEST COLLEGE')
  })

  test('semester method (review r3): a wrong document blanks the CGPA read; the red Type row stays; a right kind shows it', async () => {
    const read = { cgpa: '9.87', institution: '' }
    const redType = [chip('type', 'red', 'not_semester_result'), chip('name', 'red', 'not_semester_result')]
    for (const [chips, extra] of [[redType, { kind_status: '' }],
      [SEMESTER.slice(0, 2), { kind_status: 'not_semester_result' }]] as const) {
      const c = await panel(semester([...chips], { ...read, ...extra }))
      expect(c.textContent).not.toContain('9.87')
      expect(text(c, 'fact.cgpa')).toBe('Not shown')
    }
    const red = await panel(semester(redType, { ...read, kind_status: 'not_semester_result' }))
    expect(red.querySelectorAll('[data-check="red"]').length).toBe(redType.length)   // Type and Name stay red
    const right = await panel(semester(SEMESTER.slice(0, 2), { ...read, kind_status: 'match' }))
    expect(text(right, 'fact.cgpa')).toBe('9.87')
  })

  test('school-leaving: School, Name, IC No and Behaviour in the Behaviour chip colour', async () => {
    const c = await panel(leaving([...LEAVING.slice(0, 3), chip('behaviour', 'amber', 'concern')], { kelakuan: 'Sederhana' }))
    expect(text(c, 'checks.academic.onDoc.school')).toBe('SMK SAMPLE DOC SCHOOL')
    expect(text(c, 'checks.academic.onApp.school')).toBe('SMK SAMPLE APP SCHOOL')
    expect(text(c, 'checks.academic.onDoc.name')).toBe('SAMPLE LEAVING NAME')
    expect(text(c, 'checks.academic.onDoc.ic_no')).toBe('030303-05-0005')
    expect(text(c, 'fact.behaviour')).toBe('Sederhana')
    expect(row(c, 'fact.behaviour')!.querySelector('dd span')!.className).toContain(STATE_COLOURS.amber.text)
  })

  test('a lone Type chip draws: a higher result on the SPM slot keeps its reads and names the kind', async () => {
    const c = await panel(slip([chip('type', 'red', 'higher_kind')], {
      higher_kind: 'stpm', subjects: 'not_spm', results: 'not_spm', missing: [], extra: [], mismatched: [], slip_count: 0 }))
    expect(c.querySelectorAll('[data-check]').length).toBe(1)
    expect(text(c, 'checks.academic.onDoc.name')).toBe('SAMPLE SLIP NAME')
    expect(text(c, 'checks.academic.onDoc.kind')).toBe('STPM results')
    expect(row(c, 'checks.academic.subjectsRead')).toBeNull()
  })

  test('a wrong type (red Type chip) drops the document reads but keeps the application side', async () => {
    const c = await panel(leaving([chip('type', 'red', 'not_school_leaving_cert'), chip('school', 'red', 'capped'),
      chip('name', 'red', 'capped'), chip('ic_no', 'red', 'capped'), chip('behaviour', 'red', 'capped')]))
    const all = c.textContent || ''
    for (const s of ['SMK SAMPLE DOC SCHOOL', 'SAMPLE LEAVING NAME', '030303-05-0005', 'Baik']) expect(all).not.toContain(s)
    expect(text(c, 'checks.academic.onDoc.name')).toBe('Not shown')
    expect(text(c, 'checks.academic.onApp.name')).toBe('SAMPLE STUDENT')
    expect(row(c, 'fact.behaviour')).toBeNull()
  })

  test('web review r1: Name, IC No and School take their chip colour; no year under a red Type', async () => {
    const colour = (c: HTMLElement, id: string) => row(c, id)!.querySelector('dd span')!.className
    const l = await panel(leaving([chip('school', 'amber', 'partial'), chip('name', 'red', 'mismatch'), chip('ic_no', 'green'),
      chip('behaviour', 'green')]))
    expect(colour(l, 'checks.academic.onDoc.school')).toContain(STATE_COLOURS.amber.text)
    expect(colour(l, 'checks.academic.onDoc.name')).toContain(STATE_COLOURS.red.text)
    expect(colour(l, 'checks.academic.onDoc.ic_no')).toContain(STATE_COLOURS.green.text)
    const s = await panel(semester([chip('name', 'amber', 'partial'), chip('ic_no', 'red', 'mismatch')]))
    expect(colour(s, 'checks.academic.onDoc.ic_no')).toContain(STATE_COLOURS.red.text)
    expect(colour(s, 'checks.academic.onDoc.name')).toContain(STATE_COLOURS.amber.text)
    const wrongSlip = await panel(slip([chip('type', 'red', 'not_results_slip'), chip('name', 'red', 'not_results_slip')]))
    expect(row(wrongSlip, 'fact.current')).toBeNull()
    const wrongHigher = await panel(higher([chip('type', 'red', 'not_higher_results')], { exam_year: '2025' }))
    expect(row(wrongHigher, 'fact.current')).toBeNull()
    const spmSlot = await panel(slip([chip('type', 'red', 'higher_kind')], { higher_kind: 'stpm', slip_count: 0 }))
    expect(text(spmSlot, 'fact.current')).toBe('2025')   // higher_kind caps nothing: the year stays
  })

  test('a deferred read draws fine: no chips, no academic block', async () => {
    const doc = { ...semester([]), vision_fields: { fields: {}, student_verdict: 'review_manually' } }
    const c = await panel(doc)
    expect(c.textContent).toContain('No checks on this document yet')
    expect(c.querySelector('[data-academic-checks]')).toBeNull()
  })

  test('a value the payload does not carry draws no row (never invented)', async () => {
    const c = await panel(semester(SEMESTER.slice(0, 2), { cgpa: '', nric: '' }))
    expect(row(c, 'fact.cgpa')).toBeNull()
    expect(text(c, 'checks.academic.onDoc.ic_no')).toBe('Not shown')   // the application side still has one
    const s = await panel(slip([chip('name', 'green')], { slip_count: undefined, exam_year: '', missing: undefined, extra: undefined, mismatched: undefined }))
    for (const id of ['checks.academic.subjectsRead', 'fact.current', 'checks.academic.notEntered', 'checks.academic.gradesDiffer']) {
      expect(row(s, id)).toBeNull()
    }
    const h = await panel(higher(HIGHER, { cgpa_slip: null, cgpa_entered: null, kind_detected: '', kind_held: '' }))
    for (const id of ['checks.academic.onDoc.cgpa', 'checks.academic.onApp.cgpa', 'checks.academic.onDoc.kind', 'checks.academic.onApp.kind']) {
      expect(row(h, id)).toBeNull()
    }
  })

  test('the drawer hands the document and its application; the block draws at once', () => {
    const doc = semester(SEMESTER)
    const { viewer } = open(doc)
    expect(viewer.checks!.academic?.doc).toBe(doc)
    expect(viewer.checks!.loadIncome).toBeUndefined()
    const r = render(<DocChecksPanel checks={viewer.checks!} />)
    expect(r.container.querySelector('[data-doc-type="semester_result"]')).not.toBeNull()
  })

  test('another document type gets no academic block', () => {
    const { viewer } = open(base('water_bill', [], {}))
    expect(viewer.checks!.academic).toBeUndefined()
  })

  test('the builder has no chunk of its own (a new chunk grows every route\'s runtime)', () => {
    const src = readFileSync(join(__dirname, 'DocumentsDrawer.tsx'), 'utf8')
    expect(src).not.toMatch(/import\(\s*['"]@\/lib\/academicChecks['"]\s*\)/)
    expect(src).not.toMatch(/from\s+['"]@\/lib\/academicChecks['"]/)
  })
})

describe('the new academic panel words', () => {
  const KEYS = ['onDoc', 'onApp', 'subjectsRead', 'notEntered', 'notOnDoc', 'gradesDiffer', 'checkByEye',
    'notChecked', 'notRecognised', 'gradePair']
  const words = (m: unknown) => (m as { admin: { scholarship: { docsDrawer: { checks: { academic: Record<string, string> } } } } })
    .admin.scholarship.docsDrawer.checks.academic
  const holes = (s: string) => (s.match(/\{\w+\}/g) || []).sort().join(',')
  test.each(KEYS)('%s is in en, ms and ta with the same placeholders', (k) => {
    for (const m of [en, ms, ta]) expect((words(m)[k] || '').trim()).not.toBe('')
    expect(holes(words(ms)[k])).toBe(holes(words(en)[k]))
    expect(holes(words(ta)[k])).toBe(holes(words(en)[k]))
  })
})
