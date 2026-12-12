/**
 * Request #90 P2f2e follow-up (mock v2): the Income note names the year read off an out-of-date STR
 * ("The STR is for 2025, not this year"). No year read, or an older api that sends none, keeps the plain words.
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

const item = (extra: Partial<CardNoteFound> = {}): CardNoteFound => ({
  doc: 'str', track: 'str', chip: 'current', state: 'red', reason: 'stale', points: 3, member: 'father', ...extra })
const note = (found: CardNoteFound[]): CardNote => ({
  card: 'income', band: 'probable', points: 3, waiting: false, blocks: false, blockCode: null, rules: [],
  kind: 'toCertain', found, needed: [], route: 'str' } as CardNote)
const first = (loc: string, found: CardNoteFound[]) => incomeNoteWords(NS, note(found), tOf(load(loc))).found[0].text

describe('Income note names the STR year', () => {
  it('en: year present', () => {
    expect(first('en', [item({ year: '2025' })])).toBe('The STR is for 2025, not this year')
  })
  it('en: year absent or an older api keeps today\'s words', () => {
    expect(first('en', [item()])).toBe('The STR is for an old year, not this year')
    expect(first('en', [item({ year: '' })])).toBe('The STR is for an old year, not this year')
  })
  it('never shows a year that is not four digits', () => {
    expect(first('en', [item({ year: 'last year' })])).toBe('The STR is for an old year, not this year')
  })
  it('ms and ta carry the year and the same placeholder', () => {
    expect(first('ms', [item({ year: '2025' })])).toContain('2025')
    expect(first('ta', [item({ year: '2025' })])).toContain('2025')
    for (const l of ['en', 'ms', 'ta']) {
      const v = get(load(l), `${NS}.income.chip.str.current.redYear`) as string
      expect(v.match(/\{\w+\}/g)).toEqual(['{year}'])
    }
  })
  it('an amber year keeps its own words even when a year is sent', () => {
    expect(first('en', [item({ state: 'amber', reason: 'unconfirmed', year: '2025' })]))
      .toBe('The STR does not clearly show this year')
  })
})
