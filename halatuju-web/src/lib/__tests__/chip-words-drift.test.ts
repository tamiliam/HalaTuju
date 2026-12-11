/**
 * CHIP WORDS DRIFT (chip standard Sprint 9 Phase C): every word the server can serve on a chip has a
 * word on the screen, in English, Malay and Tamil.
 *
 * The server's side is the generated catalog `halatuju_api/apps/scholarship/tests/fixtures/chip_words.json`
 * (the python drift test keeps it equal to what the chip modules can serve). This test reads that catalog
 * and checks the web side: the officer chip labels, the officer reason words, the student labels and the
 * student action lines. A new server word with no web word, or a mapped word missing from en / ms / ta,
 * turns this RED. Display only: no state, pill or action is decided here.
 */
import * as fs from 'fs'
import * as path from 'path'

import { API_ROOT } from '@/test/apiSource'
import {
  REASON_WORDS, INCOME_REASON_WORDS, STR_REASON_WORDS, ACADEMIC_REASON_WORDS, REL_REASON_WORDS, OFFER_REASON_WORDS,
  IC_REASON_WORDS, PARENT_IC_REASON_WORDS,
} from '@/lib/reasonWords'

import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

type Catalog = {
  families: Record<string, { officer_keys: string[]; reasons: string[]; student_keys: string[]; student_labels: string[] }>
  kinds: string[]; pills: string[]; states: string[]; statuses: string[]; student_actions: string[]
}
const CATALOG: Catalog = JSON.parse(fs.readFileSync(
  path.join(API_ROOT, 'apps', 'scholarship', 'tests', 'fixtures', 'chip_words.json'), 'utf-8'))
const LOCALES: Record<string, unknown> = { en, ms, ta }

function has(tree: unknown, key: string): boolean {
  let cur: unknown = tree
  for (const part of key.split('.')) {
    if (cur === null || typeof cur !== 'object' || !(part in (cur as Record<string, unknown>))) return false
    cur = (cur as Record<string, unknown>)[part]
  }
  return typeof cur === 'string' && cur.trim() !== ''
}
/** The locales a key is missing from (empty = present in all three). */
const missing = (key: string) => Object.keys(LOCALES).filter((l) => !has(LOCALES[l], key))

const F = 'admin.scholarship.docsDrawer.'
const YEAR_KEYS = ['examYear', 'stpmExamYear', 'intakeYear']
const allKeys = (pick: (f: Catalog['families'][string]) => string[]) =>
  Array.from(new Set(Object.values(CATALOG.families).flatMap(pick))).sort()

/** The drawer label key of an officer chip key (a year chip has its own sentence). */
const officerLabelKey = (k: string) => (YEAR_KEYS.includes(k) ? `${F}${k}` : `${F}fact.${k}`)

/** The student action lines the web draws, per document family. Mirrors `checklists.tsx`,
 *  `incomeStudentChips.ts` and `offerStudentChips.ts` (the action-key functions; the IC's is `icActionKey`). */
const ACTION_KEYS: Record<string, string[]> = {
  we_check: ['scholarship.docs.utilityCheck.action.weCheck', 'scholarship.docs.incomeProofCheck.action.weCheck',
    'scholarship.docs.offerCheck.action.weCheck', 'scholarship.docs.icCheck.action.weCheck'],
  reupload: ['scholarship.docs.utilityCheck.action.reupload', 'scholarship.docs.incomeProofCheck.action.reupload',
    'scholarship.docs.strCheck.action.reupload', 'scholarship.docs.strCheck.action.uploadStr',
    'scholarship.docs.relCheck.action.reupload', 'scholarship.docs.relCheck.action.reuploadBc',
    'scholarship.docs.offerCheck.action.reupload', 'scholarship.docs.icCheck.action.reupload',
    'scholarship.docs.icCheck.action.reuploadTheirs', 'documentsTab.income.notSalarySlip'],
  add_doc: ['scholarship.docs.utilityCheck.action.addDoc', 'scholarship.docs.incomeProofCheck.action.addDoc',
    'scholarship.docs.strCheck.action.salary', 'scholarship.docs.strCheck.action.thisYear',
    'documentsTab.slip.action.addDoc', 'scholarship.docs.offerCheck.action.addDoc'],
  fix_entry: ['scholarship.docs.utilityCheck.action.fixName', 'scholarship.docs.utilityCheck.action.fixAddress',
    'scholarship.docs.incomeProofCheck.action.fixName', 'scholarship.docs.incomeProofCheck.action.fixIc',
    'scholarship.docs.relCheck.action.fixEntry', 'documentsTab.slip.action.fixEntry',
    'scholarship.docs.offerCheck.action.fixName', 'scholarship.docs.offerCheck.action.fixIc',
    'scholarship.docs.icCheck.action.fixName', 'scholarship.docs.icCheck.action.fixIc', 'scholarship.docs.icCheck.action.fixProof'],
  none: [],
}

/** Officer keys the catalog lists that are never an officer chip: `genuineness` is the student's note key
 *  (the officer's genuineness chips are `genuine`, `wrongType` and `finalOwed`). */
const NOT_OFFICER_CHIPS = new Set(['genuineness'])

/** Student labels the catalog lists by crossing every label family with every key, which the server never
 *  serves together: the slip (and higher results) serve no School, Behaviour or IC No chip, the semester
 *  result serves only Name, IC No (CGPA is a plain value), and the offer chips are labelled
 *  `offerCheck.*`. Anything else missing is a real gap. */
const NEVER_SERVED_LABELS = new Set([
  'scholarship.docs.slipCheck.school', 'scholarship.docs.slipCheck.behaviour', 'scholarship.docs.slipCheck.icNo',
  'scholarship.docs.semesterCheck.type', 'scholarship.docs.semesterCheck.subjects',
  'scholarship.docs.semesterCheck.results', 'scholarship.docs.semesterCheck.kind',
  'scholarship.docs.semesterCheck.school', 'scholarship.docs.semesterCheck.behaviour',
  'scholarship.docs.schoolLeavingCheck.subjects', 'scholarship.docs.schoolLeavingCheck.results',
  'scholarship.docs.schoolLeavingCheck.kind', 'scholarship.docs.schoolLeavingCheck.cgpa',
])

/** Real gaps owed by Sol (the translation workbench), pinned EXACTLY: a new gap fails the test and a filled one
 *  must be removed from here. The two supporting-document verdict labels (`assist.incomplete`, `assist.read`)
 *  were the last; chip Doc 7 gave them words in en, ms and ta (ms / ta drafted, for Sol to confirm). */
const PENDING_TRANSLATION: Record<string, string[]> = {}

/** Reason words that never draw a line: only an amber or red officer chip shows one (in the Checks panel),
 *  so these are the words a green or grey chip (or a pill) carries. */
const NO_LINE_WORDS = new Set([
  '', 'ok', 'match', 'read', 'found', 'current', 'genuine', 'likely_genuine', 'none',
  'not_read', 'not_compared', 'family', 'differs', 'no_name', 'no_ref', 'official', 'set_by_offer',
])

/** Server reason words that have no officer reason line today: the chip's label and colour carry them. The
 *  catalog lists reasons per family, not per chip key, so this is a baseline, not a claim that each is
 *  wanted. Three groups: the student's supporting-document verdicts (the student sees them as a label, not
 *  an officer reason); the wrong-document words (the wrongType / Type chip names the problem); and a few
 *  family words (no_father, off; chip Doc 7 worded wrong_card, not_readable, not_ic and not_parent_ic, and retired readable). A NEW server word fails the test until it is mapped or listed
 *  here on purpose; a word later mapped must be removed from here. */
const UNWORDED_BASELINE = new Set([
  'address_mismatch', 'good', 'incomplete', 'name_mismatch', 'review_manually',
  'not_bank_statement', 'not_document', 'not_guardianship_letter', 'not_income_support_doc',
  'not_other', 'not_photo', 'not_reference_letter', 'not_spm', 'not_statement_of_intent',
  'no_father', 'off',
  // shadow, request #90 P2f1; P2f2 gives them officer lines when they go live
  'over_limit', 'cannot_verify', 'unapproved',
])

describe('chip words drift (server catalog vs the web words)', () => {
  it('the catalog parsed and is not trivially small', () => {
    expect(Object.keys(CATALOG.families).length).toBeGreaterThanOrEqual(10)
    expect(allKeys((f) => f.officer_keys).length).toBeGreaterThanOrEqual(30)
    expect(allKeys((f) => f.reasons).length).toBeGreaterThanOrEqual(50)
  })

  it('every officer chip key has its label in en, ms and ta', () => {
    const gaps = allKeys((f) => f.officer_keys).filter((k) => !NOT_OFFICER_CHIPS.has(k)).map((k) => [k, missing(officerLabelKey(k))] as const).filter(([, m]) => m.length)
    expect(gaps).toEqual([])
  })

  it('every student label the server can serve is in en, ms and ta', () => {
    const gaps = allKeys((f) => f.student_labels).filter((k) => !NEVER_SERVED_LABELS.has(k))
      .map((k) => [k, missing(k)] as const).filter(([, m]) => m.length)
    expect(Object.fromEntries(gaps)).toEqual(PENDING_TRANSLATION)
  })

  it('every student action the server can serve has its action lines in en, ms and ta', () => {
    expect(CATALOG.student_actions.filter((a) => !(a in ACTION_KEYS))).toEqual([])
    const gaps = Object.values(ACTION_KEYS).flat().map((k) => [k, missing(k)] as const).filter(([, m]) => m.length)
    expect(gaps).toEqual([])
  })

  it('every officer reason word on the web is in en, ms and ta', () => {
    const maps = [REASON_WORDS, INCOME_REASON_WORDS, STR_REASON_WORDS, ACADEMIC_REASON_WORDS, REL_REASON_WORDS, OFFER_REASON_WORDS,
      IC_REASON_WORDS, PARENT_IC_REASON_WORDS]
    const gaps = maps.flatMap((m) => Object.entries(m)).map(([w, k]) => [w, missing(k)] as const).filter(([, m]) => m.length)
    expect(gaps).toEqual([])
  })

  it('every reason word the server can serve is mapped on the web, or is a no-line word', () => {
    const mapped = new Set([REASON_WORDS, INCOME_REASON_WORDS, STR_REASON_WORDS, ACADEMIC_REASON_WORDS, REL_REASON_WORDS, OFFER_REASON_WORDS,
      IC_REASON_WORDS, PARENT_IC_REASON_WORDS]
      .flatMap((m) => Object.keys(m).map((k) => k.slice(k.indexOf('.') + 1))))
    const served = allKeys((f) => f.reasons)
    const unmapped = served.filter((w) => !mapped.has(w) && !NO_LINE_WORDS.has(w) && !UNWORDED_BASELINE.has(w))
    expect(unmapped).toEqual([])
    // a baseline word the server no longer serves, or the web now maps, is stale: take it out
    expect([...UNWORDED_BASELINE].filter((w) => !served.includes(w) || mapped.has(w))).toEqual([])
    // a no-line word the server no longer serves, or the web now maps to a line, is stale: take it out
    expect([...NO_LINE_WORDS].filter((w) => !served.includes(w) || mapped.has(w))).toEqual([])
  })

  it('the pills the server can serve each have a word in en, ms and ta', () => {
    const gaps = CATALOG.pills.map((p) => [p, missing(`${F}pill.${p}`)] as const).filter(([, m]) => m.length)
    expect(gaps).toEqual([])
  })
})
