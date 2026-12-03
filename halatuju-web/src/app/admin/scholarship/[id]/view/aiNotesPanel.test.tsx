/**
 * @jest-environment jsdom
 */
/**
 * TD-817: the AI's free-text warnings and the school-leaving Notes show only in the opened document's
 * Checks panel. The drawer row shows chips only (plus the conduct value) and a grey note icon with a count.
 * All values are invented.
 */
import { render } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import DocChecksPanel from '@/components/DocChecksPanel'
import type { ViewerDoc } from '@/components/DocViewer'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'

const t = (key: string, params?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  let s = typeof v === 'string' ? v : key
  for (const [k, val] of Object.entries(params || {})) s = s.replace(`{${k}}`, val)
  return s
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t, locale: 'en' }) }))

const W1 = 'Sekolah Contoh ditulis tangan'
const W2 = 'Ali Contoh tidak jelas'
const base = (doc_type: string, extra: Record<string, unknown>, warnings: string[] | undefined = [W1, W2]) => ({
  id: 5, doc_type, household_member: '', original_filename: 'x.pdf', storage_path: 'x',
  uploaded_at: '2026-10-30T00:00:00Z', read_at: '2026-10-31T00:00:00Z', superseded_at: null,
  download_url: 'https://example.test/x.pdf', content_type: 'application/pdf', chips: [], chip_pill: 'check',
  vision_fields: { fields: { any: 'x' }, student_verdict: 'ok', ...(warnings ? { warnings } : {}) }, ...extra,
})
const slip = (w?: string[]) => base('results_slip', { academic_check: { name: 'match', subjects: 'match', results: 'match',
  candidate_name: 'Ali Contoh', exam: 'SPM', exam_year: '2025', exam_year_status: 'current', missing: [], extra: [],
  mismatched: [], uncertain: [], slip_count: 9 } }, w)
const higher = (w?: string[]) => base('higher_results', { results_kind: 'stpm', higher_check: { name: 'match',
  candidate_name: 'Ali Contoh', exam: 'STPM', kind_held: 'stpm', kind_detected: 'stpm', kind_status: 'match',
  cgpa_slip: 3.5, cgpa_entered: 3.5, cgpa_status: 'match', grades_status: 'match', missing: [], mismatched: [],
  unrecognised: [], readable: true, note: '', note_kind: '', note_path: '', uncertain: [] } }, w)
const semester = (w?: string[]) => base('semester_result', { semester_check: { name: 'Ali Contoh', nric: '030303050005', cgpa: '3.71', name_status: 'match', nric_status: 'match' } }, w)
const bill = (w?: string[]) => base('water_bill', {}, w)
const leaving = (activities: string, w?: string[]) => base('school_leaving_cert', { school_leaving_check: {
  school: 'Sekolah Contoh', school_status: 'match', name: 'Ali Contoh', name_status: 'match', nric: '030303050005',
  nric_status: 'match', kelakuan: 'Sederhana', kelakuan_status: 'concern', activities } }, w)
const app = (doc: unknown) => ({ name: 'Ali Contoh', nric: '030303050005', school: 'Sekolah Contoh', income_route: '',
  income_earner: '', documents: [doc], verdict: [] }) as unknown as AdminScholarshipDetail

function open(doc: unknown) {
  let viewer: ViewerDoc | null = null
  const r = render(<DocumentsDrawer app={app(doc)} t={t as never} busy="" canWrite={false}
    setViewerDoc={(v) => { viewer = v }} doReRunVision={() => {}} />)
  ;(r.container.querySelector('button[title]') as HTMLButtonElement).click()
  return { drawer: r.container, viewer: viewer as unknown as ViewerDoc }
}

describe('TD-817: AI notes leave the drawer row', () => {
  test.each([['results slip', slip()], ['higher results', higher()], ['semester result', semester()], ['bill', bill()]])(
    '%s: no warning text in the drawer, the icon counts them, the panel lists each on its own line', (_n, doc) => {
      const { drawer, viewer } = open(doc)
      expect(drawer.textContent).not.toContain('Sekolah Contoh')
      expect(drawer.textContent).not.toContain('Ali Contoh')
      expect(drawer.querySelector('[data-notes-icon]')!.textContent).toBe('2')
      expect(drawer.querySelector('[data-notes-icon]')!.getAttribute('title')).toBe('AI notes: 2 - open the document')
      expect(drawer.querySelector('[data-notes-icon]')!.getAttribute('aria-label')).toBe('AI notes: 2 - open the document')
      const c = render(<DocChecksPanel checks={viewer.checks!} />).container
      const lines = Array.from(c.querySelectorAll('[data-ai-notes] li')).map((l) => l.textContent)
      expect(lines).toEqual([W1, W2])
      expect(c.querySelector('[data-ai-notes] h4')!.textContent).toBe('AI notes')
    })

  test('no warnings: no icon and no AI notes section', () => {
    const { drawer, viewer } = open(slip([]))
    expect(drawer.querySelector('[data-notes-icon]')).toBeNull()
    expect(render(<DocChecksPanel checks={viewer.checks!} />).container.querySelector('[data-ai-notes]')).toBeNull()
  })
})

describe('TD-817: school-leaving notes', () => {
  test('the Notes are in the panel, not the drawer; the conduct value stays in the drawer; the icon counts warnings only', () => {
    const { drawer, viewer } = open(leaving('Ketua Kelab Contoh', [W1]))
    expect(drawer.textContent).not.toContain('Ketua Kelab Contoh')
    expect(drawer.textContent).not.toContain(W1)
    expect(drawer.textContent).toContain('Behaviour')
    expect(drawer.textContent).toContain('Sederhana')
    expect(drawer.querySelector('[data-notes-icon]')!.textContent).toBe('1')
    const c = render(<DocChecksPanel checks={viewer.checks!} />).container
    expect(c.querySelector('[data-academic-row="certValue.notes"]')!.textContent).toBe('NotesKetua Kelab Contoh')
  })

  test('no Notes row when there are none, and no icon without warnings', () => {
    const { drawer, viewer } = open(leaving('', []))
    expect(drawer.querySelector('[data-notes-icon]')).toBeNull()
    expect(render(<DocChecksPanel checks={viewer.checks!} />).container.querySelector('[data-academic-row="certValue.notes"]')).toBeNull()
  })
})

describe('TD-817 review fixes', () => {
  test('a slip recognised as a higher result: no icon, no AI notes section', () => {
    const d = slip()
    ;((d as Record<string, unknown>).academic_check as Record<string, unknown>).higher_kind = 'stpm'
    const { drawer, viewer } = open(d)
    expect(drawer.querySelector('[data-notes-icon]')).toBeNull()
    expect(render(<DocChecksPanel checks={viewer.checks!} />).container.querySelector('[data-ai-notes]')).toBeNull()
  })

  test('a row with no file link shows no icon', () => {
    const d = { ...slip(), download_url: '' }
    const r = render(<DocumentsDrawer app={app(d)} t={t as never} busy="" canWrite={false}
      setViewerDoc={() => {}} doReRunVision={() => {}} />)
    expect(r.container.querySelector('[data-notes-icon]')).toBeNull()
  })

  test('a wrong-type school-leaving certificate hides the Notes', () => {
    const d = leaving('Ketua Kelab Contoh', [])
    d.chips = [{ key: 'type', status: 'x', state: 'red', student_action: 'none', reason: 'wrong_type', kind: 'fact' }] as never
    const { viewer } = open(d)
    const c = render(<DocChecksPanel checks={viewer.checks!} />).container
    expect(c.querySelector('[data-academic-checks]')).not.toBeNull()
    expect(c.querySelector('[data-academic-row="certValue.notes"]')).toBeNull()
  })
})
