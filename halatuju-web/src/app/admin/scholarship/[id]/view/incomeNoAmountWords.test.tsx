/**
 * @jest-environment jsdom
 */
/**
 * Request #90 (14 Dec 2026): an income paper that was read but shows no monthly amount (case 845), and
 * "the point system is internal": no card note shows a point. Invented names only.
 */
import * as fs from 'fs'
import * as path from 'path'
import { render } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import type { ViewerDoc } from '@/components/DocViewer'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { incomeNoteWords } from '@/lib/incomeNoteRows'
import { cardNoteLines } from '@/lib/cockpitVerdict'
import { cardNoteRowWords } from '@/lib/cardNoteRows'
import type { CardNote, CardNoteFound } from '@/lib/api/cardNotes'

type Msgs = Record<string, unknown>
const NS = 'admin.scholarship.verdict.notes'
const load = (loc: string): Msgs =>
  JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', '..', '..', '..', 'messages', `${loc}.json`), 'utf-8'))
const get = (m: unknown, key: string): unknown =>
  key.split('.').reduce((o: unknown, k) => (o == null ? o : (o as Msgs)[k]), m)
const tOf = (m: Msgs) => (key: string, p?: Record<string, string>): string => {
  const v = get(m, key)
  return typeof v !== 'string' ? key : v.replace(/\{(\w+)\}/g, (_x, n: string) => p?.[n] ?? '')
}
const en = tOf(load('en'))
jest.mock('@/lib/i18n', () => {
  const real = jest.requireActual('@/lib/i18n')
  const m = JSON.parse(require('fs').readFileSync(require('path').join(process.cwd(), 'src/messages/en.json'), 'utf-8'))
  const t = (key: string, p?: Record<string, string>) => {
    const v = key.split('.').reduce((o: unknown, k) => (o == null ? o : (o as Msgs)[k]), m)
    return typeof v !== 'string' ? key : v.replace(/\{(\w+)\}/g, (_x, n: string) => p?.[n] ?? '')
  }
  return { ...real, useT: () => ({ t, locale: 'en' }) }
})

const noAmount = (member?: string): CardNoteFound => ({
  doc: 'within_limit', track: 'within_limit', chip: 'withinLimit', state: 'red', reason: 'no_amount', points: 6, ...(member ? { member } : {}) })
const incomeNote = (member?: string): CardNote => ({
  card: 'income', band: 'unverifiable', points: 6, waiting: false, blocks: false, blockCode: null, rules: [],
  kind: 'toCertain', found: [noAmount(member)], route: 'salary',
  needed: [{ doc: 'salary_slip', action: 'show_amount', ...(member ? { member } : {}) }] } as CardNote)

describe('an income paper that shows no monthly amount', () => {
  it('en: names the father', () => {
    const w = incomeNoteWords(NS, incomeNote('father'), en)
    expect(w.found.map((s) => s.text)).toEqual(["The father's document shows no monthly amount"])
    expect(w.needed).toEqual(["A paper that shows the father's monthly income."])
  })
  it('en: no member sent gives person-free words', () => {
    const w = incomeNoteWords(NS, incomeNote(), en)
    expect(w.found.map((s) => s.text)).toEqual(['The document shows no monthly amount'])
    expect(w.needed).toEqual(['A paper that shows the monthly income.'])
  })
  it('ms and ta carry both rows, with the person in the member sentence', () => {
    for (const loc of ['ms', 'ta']) {
      const t = tOf(load(loc))
      const w = incomeNoteWords(NS, incomeNote('father'), t)
      expect(w.found[0].text).not.toContain('{')
      expect(w.found[0].text).not.toBe(t(`${NS}.income.chip.within_limit.withinLimit.red`))
      expect(w.needed[0]).not.toContain(`${NS}`)
      expect(incomeNoteWords(NS, incomeNote(), t).found[0].text).not.toContain(NS)
    }
  })
})

describe('the point system is internal: no card note shows a point', () => {
  const chips = (card: CardNote['card']): CardNoteFound[] => [
    { doc: 'ic', track: 'ic', chip: 'name', state: 'red', reason: 'unreadable', points: 3 },
    { doc: 'ic', track: 'ic', chip: 'ic_no', state: 'amber', reason: '', points: 2 },
    { doc: 'x', track: 'ic', chip: null, state: 'missing', reason: '', points: 4 },
  ].filter(() => card !== 'income') as CardNoteFound[]
  const cards: CardNote['card'][] = ['identity', 'academic', 'pathway', 'income']
  for (const loc of ['en', 'ms', 'ta']) {
    it(`${loc}: none of the four cards`, () => {
      const t = tOf(load(loc))
      for (const card of cards) {
        const note = card === 'income' ? incomeNote('mother')
          : ({ card, band: 'unverifiable', points: 9, waiting: true, blocks: true, blockCode: 'x', rules: [], kind: 'needed',
            found: chips(card), needed: [] } as CardNote)
        for (const w of [cardNoteLines(note, t), cardNoteRowWords(NS, note, t)]) {
          expect(JSON.stringify(w)).not.toMatch(/points|"points"/i)
          expect(w.found.map((s) => s.text).join(' ')).not.toMatch(/\bpoints?\b/i)
          expect(w.found.every((s) => Object.keys(s).join() === 'text')).toBe(true)
        }
      }
      expect(get(load(loc), `${NS}.points_one`)).toBeUndefined()
    })
  }
})

describe('the document title of a declaration in the payslip slot', () => {
  const doc = (extra: Record<string, unknown>) => ({
    id: 5, doc_type: 'salary_slip', household_member: 'father', original_filename: 'x.pdf', storage_path: 'x',
    uploaded_at: '2026-10-30T00:00:00Z', read_at: '2026-10-31T00:00:00Z', superseded_at: null,
    download_url: 'https://example.test/x.pdf', content_type: 'application/pdf', chips: [], chip_pill: 'check', ...extra })
  const app = (d: unknown) => ({ name: 'SAMPLE STUDENT', nric: '030303050009', school: 'SMK SAMPLE', income_route: 'salary',
    income_earner: 'father', documents: [d], verdict: [] }) as unknown as AdminScholarshipDetail
  function titles(d: unknown) {
    let viewer: ViewerDoc | null = null
    const t = en as never
    const r = render(<DocumentsDrawer app={app(d)} t={t} busy="" canWrite={false}
      setViewerDoc={(v) => { viewer = v }} doReRunVision={() => {}} />)
    const button = r.container.querySelector('button[title]') as HTMLButtonElement
    const panel = r.container.textContent || ''
    button.click()
    r.unmount()
    return { panel, label: (viewer as unknown as ViewerDoc).label }
  }
  it('on: income declaration or letter', () => {
    const x = titles(doc({ is_income_declaration: true }))
    expect(x.label).toBe("Father's income declaration or letter")
    expect(x.panel).toContain("Father's income declaration or letter")
    expect(x.panel).not.toMatch(/payslip|salary slip/i)
  })
  it('off or absent: the payslip title as before', () => {
    expect(titles(doc({ is_income_declaration: false })).label).toMatch(/Father's .*(payslip|salary)/i)
    expect(titles(doc({})).label).toMatch(/Father's .*(payslip|salary)/i)
  })
})
