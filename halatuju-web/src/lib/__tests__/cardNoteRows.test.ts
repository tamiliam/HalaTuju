/**
 * Request #90 P2d2: the student's card rows use the same found / needed words as the cockpit
 * (key doc v1.2, "The Blockers box"). `cardNoteRowWords` is the same logic as P2d1's
 * `cardNoteLines` with the message namespace passed in; these tests pin the two together, and pin
 * the student's copy of the words (`documentsTab.consentNotes`) to the officer's
 * (`admin.scholarship.verdict.notes`) in every language.
 */
import * as fs from 'fs'
import * as path from 'path'

import { cardNoteRowWords, READ_CHIPS } from '@/lib/cardNoteRows'
import { cardNoteLines, READ_CHIPS as COCKPIT_READ_CHIPS } from '@/lib/cockpitVerdict'
import type { CardNote } from '@/lib/api/cardNotes'

const ADMIN = 'admin.scholarship.verdict.notes'
const STUDENT = 'documentsTab.consentNotes'
/** Officer-only words: the student page shows no points, no title and no declared course. */
const OFFICER_ONLY = ['title', 'forInterview', 'points_one', 'points_other', 'toCertain', 'declared', 'income']

type Msgs = Record<string, unknown>
const load = (loc: string): Msgs =>
  JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'messages', `${loc}.json`), 'utf-8'))
const get = (m: unknown, key: string): unknown =>
  key.split('.').reduce((o: unknown, k) => (o == null ? o : (o as Msgs)[k]), m)
const tOf = (m: Msgs) => (key: string, p?: Record<string, string>): string => {
  const v = get(m, key)
  return typeof v !== 'string' ? key : v.replace(/\{(\w+)\}/g, (_x, n: string) => p?.[n] ?? '')
}

const base = {
  points: 0, waiting: false, blocks: true, rules: [], kind: 'needed', found: [], needed: [],
}
const NOTES: CardNote[] = [
  { ...base, card: 'identity', band: 'unverifiable', blockCode: 'identity_unverifiable',
    found: [
      { doc: 'ic', track: 'ic', chip: 'name', state: 'red', reason: 'mismatch', points: 30 },
      { doc: 'ic', track: 'ic', chip: 'ic_no', state: 'red', reason: 'mismatch', points: 30 },
      { doc: 'ic', track: 'ic', chip: 'type', state: 'amber', reason: '', points: 10 },
    ],
    needed: [{ doc: 'ic', action: 'check' }] },
  { ...base, card: 'academic', band: 'unverifiable', blockCode: 'academic_unverifiable', waiting: true,
    found: [
      { doc: 'results_slip', track: 'spm_slip', chip: null, state: 'missing', reason: '', points: 60 },
      { doc: 'higher_results', track: 'higher', chip: 'cgpa', state: 'amber', reason: 'unreadable', points: 20 },
    ],
    needed: [{ doc: 'results_slip', action: 'upload' }, { doc: 'higher_results', action: 'clearer' }] },
  { ...base, card: 'pathway', band: 'ruleNotMet', blockCode: 'pathway_rule_not_met',
    rules: ['pathway_offer_private'],
    found: [{ doc: 'offer_letter', track: 'offer', chip: 'pathway', state: 'red', reason: 'private', points: 80 }],
    needed: [{ doc: 'offer_letter', action: 'check' }] },
  { ...base, card: 'academic', band: 'ruleNotMet', blockCode: 'academic_rule_not_met',
    rules: ['academic_rule_not_met'],
    found: [{ doc: 'results_slip', track: 'spm_slip', chip: 'grades', state: 'green', reason: '', points: 60 }],
    needed: [{ doc: 'results_slip', action: 'check' }] },
  { ...base, card: 'pathway', band: 'unverifiable', blockCode: 'pathway_unverifiable',
    found: [{ doc: 'offer_letter', track: 'offer', chip: null, state: 'missing', reason: '', points: 80 }],
    needed: [{ doc: 'offer_letter', action: 'upload' }] },
  { ...base, card: 'identity', band: 'probable', blockCode: null, blocks: false, kind: 'toCertain',
    found: [{ doc: 'ic', track: 'ic', chip: 'type', state: 'amber', reason: '', points: 10 }],
    needed: [{ doc: 'ic', action: 'clearer' }] },
  { ...base, card: 'identity', band: 'unverifiable', blockCode: 'identity_unverifiable',
    found: [
      { doc: 'ic', track: 'ic', chip: 'name', state: 'red', reason: 'unreadable', points: 30 },
      { doc: 'ic', track: 'ic', chip: 'ic_no', state: 'red', reason: 'not_readable', points: 30 },
    ],
    needed: [{ doc: 'ic', action: 'clearer' }] },
] as unknown as CardNote[]

it('READ_CHIPS is the same table as the cockpit\'s', () => {
  expect(READ_CHIPS).toEqual(COCKPIT_READ_CHIPS)
})

describe('cardNoteRowWords matches the cockpit row (cardNoteLines)', () => {
  const echo = (key: string, p?: Record<string, string>) => (p ? `${key}${JSON.stringify(p)}` : key)

  it.each(NOTES.map((n, i) => [i, n] as const))('note %s: identical with the admin words', (_i, note) => {
    expect(cardNoteRowWords(ADMIN, note, echo)).toEqual(cardNoteLines(note, echo))
    expect(cardNoteRowWords(ADMIN, note, echo, { declaredCourse: 'Diploma X' }))
      .toEqual(cardNoteLines(note, echo, { declaredCourse: 'Diploma X' }))
  })

  it.each(['en', 'ms', 'ta'])('%s: the student row reads the officer words, without the points', (loc) => {
    const t = tOf(load(loc))
    for (const note of NOTES.filter((n) => n.blocks)) {
      const officer = cardNoteLines(note, t)
      const student = cardNoteRowWords(STUDENT, note, t, { points: false })
      expect(student.found).toEqual(officer.found.map((s) => ({ text: s.text })))
      expect(student.needed).toEqual(officer.needed)
      expect(student.needLabel && t(student.needLabel)).toBe(officer.needLabel && t(officer.needLabel))
      for (const s of student.found) expect(s.text).not.toMatch(/^(admin|scholarship)\./)
    }
  })
})

describe('the student copy of the note words equals the officer words', () => {
  it.each(['en', 'ms', 'ta'])('%s', (loc) => {
    const m = load(loc)
    const officer = JSON.parse(JSON.stringify(get(m, ADMIN))) as Msgs
    for (const k of OFFICER_ONLY) delete officer[k]
    delete ((officer.need as Msgs).offer_letter as Msgs).uploadForCourse
    const student = JSON.parse(JSON.stringify(get(m, STUDENT))) as Msgs
    const cards = student.card as Msgs
    delete student.card
    expect(student).toEqual(officer)
    for (const c of ['identity', 'academic', 'pathway']) {
      expect(cards[c]).toBe(get(m, `admin.scholarship.verdict.fact.${c}`))
    }
  })
})
