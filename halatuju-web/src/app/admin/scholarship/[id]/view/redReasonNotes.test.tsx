/**
 * @jest-environment jsdom
 */
/**
 * Request #90 (14 Dec 2026): every RED chip in the opened document's Checks panel says what is wrong.
 * Words only. Invented names only. Amber, grey and green chips are left as they were.
 */
import { render } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import DocChecksPanel from '@/components/DocChecksPanel'
import type { ViewerDoc } from '@/components/DocViewer'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'
import { mismatchNote } from '@/lib/academicChecks'
import { reasonKeyFor, reasonWordsFor } from '@/lib/reasonWords'
import baseline from '@/lib/__tests__/reasonWordsBaseline.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

const t = (key: string, params?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  let s = typeof v === 'string' ? v : key
  for (const [k, val] of Object.entries(params || {})) s = s.replace(`{${k}}`, val)
  return s
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t, locale: 'en' }) }))

const chip = (key: string, state: string, reason = 'x') =>
  ({ key, status: 'x', state, student_action: 'none', reason, kind: 'fact' })
const base = (doc_type: string, chips: unknown[], extra: Record<string, unknown>) => ({
  id: 5, doc_type, household_member: '', original_filename: 'x.pdf', storage_path: 'x',
  uploaded_at: '2026-10-30T00:00:00Z', read_at: '2026-10-31T00:00:00Z', superseded_at: null,
  download_url: 'https://example.test/x.pdf', content_type: 'application/pdf', chips, chip_pill: 'check',
  vision_fields: { fields: { any: 'x' }, student_verdict: 'ok' }, ...extra,
})
const slip = (chips: unknown[], c: Record<string, unknown> = {}) => base('results_slip', chips, {
  academic_check: { name: 'match', subjects: 'mismatch', results: 'match', candidate_name: 'SAMPLE SLIP NAME',
    exam: 'SPM', exam_year: '2025', exam_year_status: 'current', missing: [], extra: [], mismatched: [],
    uncertain: [], slip_count: 9, ...c },
})
const higher = (chips: unknown[], c: Record<string, unknown> = {}) => base('higher_results', chips, {
  results_kind: 'stpm',
  higher_check: { name: 'match', candidate_name: 'SAMPLE HIGHER NAME', exam: 'STPM', kind_held: 'stpm',
    kind_detected: 'stpm', kind_status: 'same', cgpa_slip: 3.5, cgpa_entered: 3.2, cgpa_status: 'mismatch',
    grades_status: 'match', missing: [], mismatched: [], unrecognised: [], readable: true,
    note: '', note_kind: '', note_path: '', uncertain: [], ...c },
})
const app = (doc: unknown) => ({ name: 'SAMPLE STUDENT', nric: '030303050009', school: 'SMK SAMPLE APP SCHOOL',
  income_route: '', income_earner: '', documents: [doc], verdict: [] }) as unknown as AdminScholarshipDetail

function open(doc: unknown) {
  let viewer: ViewerDoc | null = null
  const r = render(<DocumentsDrawer app={app(doc)} t={t as never} busy="" canWrite={false}
    setViewerDoc={(v) => { viewer = v }} doReRunVision={() => {}} />)
  ;(r.container.querySelector('button[title]') as HTMLButtonElement).click()
  r.unmount()
  return viewer as unknown as ViewerDoc
}
function reasons(doc: { doc_type: string }): string[] {
  const { container } = render(<DocChecksPanel checks={open(doc).checks!} />)
  return Array.from(container.querySelectorAll('[data-check-reason]')).map((e) => e.textContent || '')
}

describe('the red Subjects chip says what differs', () => {
  const red = [chip('subjects', 'red', 'mismatch')]
  test('one subject entered but not on the slip (the approved example)', () => {
    expect(reasons(slip(red, { extra: ['Matematik Tambahan'] }))).toEqual(
      ['The student entered Matematik Tambahan, but it is not on this slip.'])
  })
  test('several subjects entered but not on the slip', () => {
    expect(reasons(slip(red, { extra: ['Biologi', 'Kimia'] }))).toEqual(
      ['The student entered Biologi, Kimia, but they are not on this slip.'])
  })
  test('a long list stays short', () => {
    const out = reasons(slip(red, { extra: ['A1', 'B2', 'C3', 'D4', 'E5'] }))
    expect(out).toEqual(['The student entered A1, B2, C3 and 2 more, but they are not on this slip.'])
  })
  test('on the slip but not entered', () => {
    expect(reasons(slip(red, { missing: ['Sejarah'] }))).toEqual(['Sejarah is on this slip, but the student did not enter it.'])
  })
  test('both lists give two sentences', () => {
    expect(reasons(slip(red, { extra: ['Biologi'], missing: ['Sejarah'] }))).toEqual([
      'The student entered Biologi, but it is not on this slip. Sejarah is on this slip, but the student did not enter it.'])
  })
  test('empty lists fall back to the plain sentence', () => {
    expect(reasons(slip(red))).toEqual(['The subjects entered do not match this slip.'])
  })
})

describe('the red Results chip says which grades differ', () => {
  const red = [chip('results', 'red', 'mismatch')]
  test('one grade', () => {
    expect(reasons(slip(red, { mismatched: [{ subject: 'Fizik', typed: 'A', slip: 'B+' }] }))).toEqual(
      ['For Fizik, the student entered A, but the slip shows B+.'])
  })
  test('several grades', () => {
    expect(reasons(slip(red, { mismatched: [{ subject: 'Fizik', typed: 'A', slip: 'B' }, { subject: 'Kimia', typed: 'A', slip: 'C' }] }))).toEqual(
      ['The grades entered differ from the slip for Fizik, Kimia.'])
  })
  test('no lists: plain sentence', () => {
    expect(reasons(slip(red))).toEqual(['The grades entered do not match this slip.'])
  })
})

describe('the red CGPA chip', () => {
  test('gives both figures', () => {
    expect(reasons(higher([chip('cgpa', 'red', 'mismatch')]))).toEqual(
      ['The student entered a CGPA of 3.20, but the document shows 3.50.'])
  })
  test('no figures: plain sentence', () => {
    expect(reasons(higher([chip('cgpa', 'red', 'mismatch')], { cgpa_slip: null, cgpa_entered: null }))).toEqual(
      ['The CGPA entered does not match the document.'])
  })
})

describe('mismatchNote', () => {
  test('no check served gives null', () => {
    expect(mismatchNote({ doc_type: 'water_bill' } as never, 'subjects', t)).toBeNull()
  })
})

describe('red notes for the other mismatches never print an IC number', () => {
  test.each([
    ['results_slip', 'name', 'mismatch'], ['results_slip', 'ic_no', 'mismatch'], ['ic', 'name', 'mismatch'],
    ['ic', 'ic_no', 'mismatch'], ['parent_ic', 'relationship', 'mismatch'], ['birth_certificate', 'child', 'mismatch'],
    ['birth_certificate', 'mother', 'mismatch'], ['guardianship_letter', 'guardian', 'mismatch'],
    ['guardianship_letter', 'ward', 'mismatch'], ['school_leaving_cert', 'school', 'mismatch'],
  ])('%s %s.%s', (doc, key, reason) => {
    const w = reasonKeyFor(doc, key, 'red', reason)
    expect(w).toBeTruthy()
    const text = t(w as string)
    expect(text).not.toMatch(/\d{6}/)
    expect(text.length).toBeGreaterThan(15)
  })
  test('the name sentences say which two things disagree', () => {
    expect(t(reasonKeyFor('ic', 'name', 'red', 'mismatch') as string)).toBe('The name on the IC differs from the name the student entered.')
    expect(t(reasonKeyFor('ic', 'ic_no', 'red', 'mismatch') as string)).toBe('The IC No on the card differs from the IC No the student entered.')
    expect(t(reasonKeyFor('birth_certificate', 'mother', 'red', 'mismatch') as string)).toBe("The mother on the certificate does not match the student's records.")
  })
})

describe('other states are left alone', () => {
  test('grey and green chips get no word; an unknown red gets the last resort', () => {
    expect(reasonKeyFor('results_slip', 'subjects', 'green', 'match')).toBeUndefined()
    expect(reasonKeyFor('results_slip', 'subjects', 'grey', 'unreadable')).toBeUndefined()
    expect(reasonKeyFor('water_bill', 'name', 'red', 'something_new')).toBe('admin.scholarship.docsDrawer.reason.redGeneric')
  })
  test('TD-1458: the one grey word, a bill in another person\'s name, is neutral and never red', () => {
    for (const doc of ['water_bill', 'electricity_bill', undefined]) {
      expect(t(reasonKeyFor(doc, 'name', 'grey', 'unrelated') as string)).toBe("In another person's name.")
      expect(reasonKeyFor(doc, 'name', 'amber', 'unrelated')).toBeUndefined()
    }
    expect(reasonKeyFor('water_bill', 'name', 'grey', 'no_name')).toBeUndefined()
  })
  test('an amber results mismatch keeps its old word', () => {
    expect(reasonKeyFor('results_slip', 'results', 'amber', 'mismatch')).toBe('admin.scholarship.docsDrawer.reason.acadMismatch')
  })
})

describe('review round 1', () => {
  const RULE = "This result does not meet the gift's results rule."
  test('a red Results or CGPA chip that is not a wrong document says the rule, one sentence for both', () => {
    for (const reason of ['not_compared', 'not_spm', 'match', 'partial']) {
      expect(t(reasonKeyFor('results_slip', 'results', 'red', reason, false) as string)).toBe(RULE)
      expect(t(reasonKeyFor('higher_results', 'cgpa', 'red', reason, false) as string)).toBe(RULE)
    }
    expect(t(reasonKeyFor('results_slip', 'results', 'red', 'not_compared') as string)).toBe(RULE)
  })
  test('a red Results chip capped by a red Type says wrong document; with the Type not red it does not', () => {
    expect(reasonKeyFor('results_slip', 'results', 'red', 'not_results_slip', true)).toBe('admin.scholarship.docsDrawer.reason.acadCapped')
    expect(t(reasonKeyFor('results_slip', 'results', 'red', 'not_results_slip', false) as string)).toBe(RULE)
  })
  test('in the panel, a red CGPA with a green Type and not_spm says the rule', () => {
    expect(reasons(higher([chip('type', 'green', 'match'), chip('cgpa', 'red', 'not_spm')]))).toEqual([RULE])
  })
  test('the new sentences', () => {
    const w = (d: string, k: string) => t(reasonKeyFor(d, k, 'red', 'mismatch') as string)
    expect(w('parent_ic', 'relationship')).toBe("The father's name in the student's name does not match this IC.")
    expect(w('birth_certificate', 'father')).toBe("The father's name on the certificate differs from the father's name in the student's name.")
    expect(w('birth_certificate', 'child')).toBe('The child on the certificate does not match the student.')
    expect(w('birth_certificate', 'relationship')).toBe("This paper does not match the student's IC or the earner's IC.")
    expect(t(reasonKeyFor('water_bill', 'type', 'red', 'not_document') as string)).toBe('Not the document asked for.')
  })
  test('an earner IC with a name or number that could not be read has its own words', () => {
    const w = (k: string) => t(reasonKeyFor('parent_ic', k, 'red', 'unreadable') as string)
    expect(w('name')).toBe('The name on this IC could not be read. A clearer photo is needed.')
    expect(w('ic_no')).toBe('The IC No on this IC could not be read. A clearer photo is needed.')
  })
  test('every amber and grey word is the same as at e2c20095f (key, English, Malay, Tamil)', () => {
    const locales: Record<string, unknown> = { en, ms, ta }
    const look = (l: string, k: string) => k.split('.').reduce<unknown>((o, x) => (o as Record<string, unknown> | undefined)?.[x], locales[l])
    for (const [doc, words] of Object.entries(baseline.words as Record<string, Record<string, string>>)) {
      for (const [ck, key] of Object.entries(words)) {
        const [chipKey, ...rest] = ck.split('.')
        expect(reasonKeyFor(doc, chipKey, 'amber', rest.join('.'))).toBe(key)
        expect(reasonKeyFor(doc, chipKey, 'grey', rest.join('.'))).toBeUndefined()
      }
      // the reverse: nothing in the shared tables that the baseline did not have (new words are red-only)
      const now = reasonWordsFor(doc)
      for (const [ck, key] of Object.entries(now)) expect([doc, ck, key]).toEqual([doc, ck, words[ck]])
    }
    for (const l of ['en', 'ms', 'ta']) {
      for (const [k, text] of Object.entries((baseline.texts as Record<string, Record<string, string>>)[l])) expect([l, k, look(l, k)]).toEqual([l, k, text])
    }
  })
})

describe('TD-1053: a refused birth certificate says so plainly (red only)', () => {
  const REFUSED = "The system could not accept this as the student's birth certificate."
  test.each(['not_birth_certificate', 'wrong_type', 'not_an_ic'])('a red birth-certificate Type %s', (reason) => {
    expect(reasonKeyFor('birth_certificate', 'type', 'red', reason)).toBe('admin.scholarship.docsDrawer.reason.relBcRefused')
    expect(t(reasonKeyFor('birth_certificate', 'type', 'red', reason) as string)).toBe(REFUSED)
  })
  test('the guardianship letter and the amber chip keep the old word', () => {
    for (const reason of ['wrong_type', 'not_an_ic']) {
      expect(reasonKeyFor('guardianship_letter', 'type', 'red', reason)).toBe('admin.scholarship.docsDrawer.reason.relNotBc')
    }
    expect(reasonKeyFor('birth_certificate', 'type', 'amber', 'not_birth_certificate')).toBe('admin.scholarship.docsDrawer.reason.relNotBc')
  })
  test('a name chip capped by the refused Type still says wrong document', () => {
    expect(reasonKeyFor('birth_certificate', 'mother', 'red', 'not_birth_certificate')).toBe('admin.scholarship.docsDrawer.reason.acadCapped')
  })
  test('the Malay and Tamil words exist', () => {
    for (const m of [ms, ta]) {
      const words = (m as unknown as { admin: { scholarship: { docsDrawer: { reason: Record<string, string> } } } })
        .admin.scholarship.docsDrawer.reason
      expect(words.relBcRefused?.length).toBeGreaterThan(15)
    }
  })
})

describe('review round 2: a red mismatch under a broken results rule', () => {
  const RULE = "This result does not meet the gift's results rule."
  const cardRow = (key: string, reason: string) => ({ card_chips: { track: 'academic', missing: false, waiting: false,
    rows: [{ key, status: 'not', reason }] } })
  test('the card row says rule_not_met: the rule first, then the difference', () => {
    const doc = slip([chip('results', 'red', 'mismatch')], { mismatched: [{ subject: 'Fizik', typed: 'A', slip: 'B' }] })
    expect(reasons({ ...doc, ...cardRow('results', 'rule_not_met') })).toEqual([`${RULE} For Fizik, the student entered A, but the slip shows B.`])
  })
  test('no card row (the officer own red): the difference only', () => {
    const doc = slip([chip('results', 'red', 'mismatch')], { mismatched: [{ subject: 'Fizik', typed: 'A', slip: 'B' }] })
    expect(reasons(doc)).toEqual(['For Fizik, the student entered A, but the slip shows B.'])
    expect(reasons({ ...doc, ...cardRow('cgpa', 'rule_not_met') })).toEqual(['For Fizik, the student entered A, but the slip shows B.'])
    expect(reasons({ ...doc, ...cardRow('results', 'mismatch') })).toEqual(['For Fizik, the student entered A, but the slip shows B.'])
  })
  test('CGPA the same way', () => {
    const doc = higher([chip('cgpa', 'red', 'mismatch')])
    expect(reasons({ ...doc, ...cardRow('cgpa', 'rule_not_met') })).toEqual([`${RULE} The student entered a CGPA of 3.20, but the document shows 3.50.`])
  })
})
