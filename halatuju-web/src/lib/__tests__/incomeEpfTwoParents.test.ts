/**
 * TD-1091 (monthly audit 14): when both parents have an EPF statement that was read but shows no monthly
 * amount, the server sends one `epf` / `show_amount` line per parent (father, mother), but the card showed the
 * same person-free sentence twice ("A paper that shows the monthly income."), because `need.epf` has no
 * `show_amount` words and the fallback named no one. Each line must name its own parent, and two parents with
 * the very same figures must still keep a line each (never merged). Invented data only.
 */
import * as fs from 'fs'
import * as path from 'path'

import { incomeNoteWords } from '@/lib/incomeNoteRows'
import type { CardNote, CardNoteFound } from '@/lib/api/cardNotes'

const NS = 'admin.scholarship.verdict.notes'
type Msgs = Record<string, unknown>
const load = (loc: string): Msgs =>
  JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'messages', `${loc}.json`), 'utf-8'))
const get = (m: unknown, key: string): unknown =>
  key.split('.').reduce((o: unknown, k) => (o == null ? o : (o as Msgs)[k]), m)
const tOf = (m: Msgs) => (key: string, p?: Record<string, string>): string => {
  const v = get(m, key)
  return typeof v !== 'string' ? key : v.replace(/\{(\w+)\}/g, (_x, n: string) => p?.[n] ?? '')
}

const noAmount = (member?: string): CardNoteFound => ({
  doc: 'within_limit', track: 'within_limit', chip: 'withinLimit', state: 'red', reason: 'no_amount',
  ...(member ? { member } : {}) })
const need = (member?: string, doc = 'epf') => ({ doc, action: 'show_amount' as const, ...(member ? { member } : {}) })
const note = (members: (string | undefined)[], doc = 'epf'): CardNote => ({
  card: 'income', band: 'unverifiable', waiting: false, blocks: false, blockCode: null, rules: [], kind: 'toCertain',
  route: 'salary', found: members.map(noAmount), needed: members.map((m) => need(m, doc)) } as CardNote)
const words = (loc: string, n: CardNote) => incomeNoteWords(NS, n, tOf(load(loc)))

describe('TD-1091: an EPF line per parent, each naming its parent', () => {
  it('en: father and mother each get their own line', () => {
    const w = words('en', note(['father', 'mother']))
    expect(w.needed).toEqual([
      "A paper that shows the father's monthly income.",
      "A paper that shows the mother's monthly income.",
    ])
  })

  it('en: two parents with the very same figures keep a line each, never merged', () => {
    const w = words('en', note(['father', 'mother']))
    expect(w.needed).toHaveLength(2)
    expect(new Set(w.needed).size).toBe(2)
    expect(w.found.map((s) => s.text)).toEqual([
      "The father's document shows no monthly amount",
      "The mother's document shows no monthly amount",
    ])
  })

  it('ms and ta: the two lines differ, name the parent, and leave no placeholder or key', () => {
    for (const loc of ['ms', 'ta']) {
      const t = tOf(load(loc))
      const w = words(loc, note(['father', 'mother']))
      expect(w.needed).toHaveLength(2)
      expect(new Set(w.needed).size).toBe(2)
      expect(w.needed[0]).toContain(t(`${NS}.income.who.father`))
      expect(w.needed[1]).toContain(t(`${NS}.income.who.mother`))
      for (const line of w.needed) {
        expect(line).not.toContain('{')
        expect(line).not.toContain(NS)
      }
    }
  })

  it('a single EPF line with no earner sent keeps the person-free words', () => {
    expect(words('en', note([undefined])).needed).toEqual(['A paper that shows the monthly income.'])
  })

  it('a payslip keeps its own words (unchanged)', () => {
    expect(words('en', note(['father', 'mother'], 'salary_slip')).needed).toEqual([
      "A paper that shows the father's monthly income.",
      "A paper that shows the mother's monthly income.",
    ])
  })

  it('a letter keeps its own words (unchanged)', () => {
    expect(words('en', note(['father'], 'income_support_doc')).needed).toEqual([
      "A letter that shows the father's monthly income: it must show the amount.",
    ])
  })
})
