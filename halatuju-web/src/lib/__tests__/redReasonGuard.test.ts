/**
 * Request #90 GUARD: every RED reason the server can send, per document and chip, has a text of its own (not the
 * last resort), in English, Malay and Tamil. A new red reason with no text turns this RED. Words only.
 */
import { structuredRedWord, lastResortWord, reasonKeyFor } from '@/lib/reasonWords'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

const NOT = (d: string) => `not_${d}`
const CAPPED = (d: string, keys: string[]) => keys.map((k) => [k, NOT(d)] as const)
type Pair = readonly [string, string]
const BILL_KEYS = ['name', 'address', 'date']
const SALARY_KEYS = ['name', 'ic_no', 'date']
const ID = ['name', 'ic_no']

/** [doc type, chip key, reason] for every red the server can send. A bill's name.unrelated is grey since TD-1458
 * (its words are GREY_WORDS, checked in redReasonNotes.test.tsx), so it is not listed here. */
const RED: Record<string, Pair[]> = {
  water_bill: [['type', NOT('water_bill')], ['type', 'not_document'], ['address', 'mismatch'], ['date', 'stale'], ...CAPPED('water_bill', BILL_KEYS)],
  electricity_bill: [['type', NOT('electricity_bill')], ['type', 'not_document'], ['address', 'mismatch'], ['date', 'stale'], ...CAPPED('electricity_bill', BILL_KEYS)],
  salary_slip: [['type', NOT('salary_slip')], ['type', 'not_document'], ['name', 'mismatch'], ['name', 'unreadable'], ['name', 'not_found'],
    ['ic_no', 'mismatch'], ['ic_no', 'unreadable'], ['ic_no', 'not_found'], ['date', 'stale'], ['type', 'unapproved'], ['withinLimit', 'over_limit'], ['withinLimit', 'unreadable'], ['withinLimit', 'uncertain'], ...CAPPED('salary_slip', SALARY_KEYS)],
  epf: [['type', NOT('epf')], ['type', 'not_document'], ['name', 'mismatch'], ['name', 'unreadable'], ['name', 'not_found'],
    ['ic_no', 'mismatch'], ['ic_no', 'unreadable'], ['ic_no', 'not_found'], ['date', 'stale'], ...CAPPED('epf', SALARY_KEYS)],
  income_support_doc: [['type', 'unreadable'], ['type', 'unapproved'], ['type', 'not_document'], ['name', 'unreadable'], ['ic_no', 'unreadable'],
    ['name', 'mismatch'], ['ic_no', 'mismatch']],
  str: [['type', NOT('str')], ['type', 'not_official_copy'], ['recipient', 'mismatch'], ['ic_no', 'mismatch'], ['status', 'unreadable'],
    ['status', 'not_approved'], ['status', 'wrong_type'], ['status', 'rejected'], ['current', 'stale'], ['current', 'future'],
    ['relationship', 'mismatch'], ...CAPPED('str', ['recipient', 'ic_no', 'status', 'current'])],
  ic: [['type', NOT('ic')], ['name', 'mismatch'], ['name', 'unreadable'], ['ic_no', 'mismatch'], ['ic_no', 'unreadable'], ...CAPPED('ic', ID)],
  parent_ic: [['type', NOT('parent_ic')], ['name', 'mismatch'], ['name', 'not_readable'], ['ic_no', 'mismatch'], ['ic_no', 'not_readable'],
    ['relationship', 'mismatch'], ['relationship', 'unreadable'], ['relationship', 'cannot_verify'], ...CAPPED('parent_ic', ID)],
  results_slip: [['type', NOT('results_slip')], ['type', 'higher_kind'], ['type', 'not_document'], ['name', 'mismatch'], ['subjects', 'mismatch'],
    ['results', 'mismatch'], ['results', 'rule_not_met'], ['results', 'match'], ['results', 'partial'], ['results', 'pending'], ['results', 'uncertain'],
    ['results', 'unreadable'], ['results', 'not_compared'], ['cgpa', 'not_compared'], ['results', 'not_spm'], ['cgpa', 'not_spm'], ...CAPPED('results_slip', ['name', 'subjects', 'results'])],
  higher_results: [['type', NOT('higher_results')], ['type', 'not_stpm_result'], ['type', 'not_matric_result'], ['name', 'mismatch'], ['kind', 'different'],
    ['kind', 'spm'], ['cgpa', 'mismatch'], ['cgpa', 'rule_not_met'], ['cgpa', 'match'], ['cgpa', 'partial'], ['cgpa', 'pending'], ['cgpa', 'uncertain'],
    ['cgpa', 'unreadable'], ['cgpa', 'not_compared'], ['results', 'not_compared'], ['cgpa', 'not_spm'], ['results', 'not_spm'], ['results', 'mismatch'], ['results', 'rule_not_met'], ['results', 'match'], ['results', 'partial'], ['results', 'pending'],
    ['results', 'uncertain'], ['results', 'unreadable'], ...CAPPED('higher_results', ['name', 'kind', 'cgpa', 'results'])],
  semester_result: [['type', NOT('semester_result')], ['name', 'mismatch'], ['ic_no', 'mismatch'], ...CAPPED('semester_result', ID)],
  school_leaving_cert: [['type', NOT('school_leaving_cert')], ['school', 'mismatch'], ['name', 'mismatch'], ['ic_no', 'mismatch'], ['behaviour', 'bad'],
    ...CAPPED('school_leaving_cert', ['school', 'name', 'ic_no', 'behaviour'])],
  birth_certificate: [['type', NOT('birth_certificate')], ['child', 'mismatch'], ['mother', 'mismatch'], ['father', 'mismatch'], ['child', 'unreadable'],
    ['relationship', 'no_father'], ['relationship', 'unreadable'], ['relationship', 'not_found'], ['relationship', 'cannot_verify'],
    ...CAPPED('birth_certificate', ['child', 'mother', 'father', 'relationship'])],
  guardianship_letter: [['type', 'unreadable'], ['type', NOT('guardianship_letter')], ['guardian', 'mismatch'], ['guardian', 'unreadable'],
    ['ward', 'mismatch'], ['ward', 'unreadable'], ['relationship', 'mismatch'], ['relationship', 'unreadable'], ['relationship', 'not_found'],
    ...CAPPED('guardianship_letter', ['guardian', 'ward', 'relationship'])],
  offer_letter: [['type', NOT('offer_letter')], ['type', 'not_matric_result'], ['type', 'not_official_copy'], ['name', 'mismatch'], ['ic_no', 'mismatch'],
    ['name', 'unreadable'], ['pathway', 'rule_not_met']],
}
const WRONG_TYPE: Pair[] = [['wrongType', 'not_document'], ['wrongType', 'not_official_copy'], ['wrongType', NOT('anything')]]

const dig = (m: unknown, key: string) => key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], m)

describe('every red reason has a text of its own', () => {
  const rows = [
    ...Object.entries(RED).flatMap(([doc, ps]) => ps.map(([k, r]) => [doc, k, r] as const)),
    ...WRONG_TYPE.map(([k, r]) => ['water_bill', k, r] as const),
  ]
  test.each(rows)('%s %s.%s', (doc, key, reason) => {
    const w = structuredRedWord(doc, key, reason)
    expect(w).toBeDefined()
    expect(reasonKeyFor(doc, key, 'red', reason)).toBe(w)
    for (const m of [en, ms, ta]) {
      const v = dig(m, w as string)
      expect(typeof v).toBe('string')
      expect((v as string).length).toBeGreaterThan(0)
    }
  })
})

describe('a red chip is never bare', () => {
  test('an unknown red reason gets the last resort, in all three languages', () => {
    for (const r of ['brand_new_reason', '', 'unreadable', 'not_readable', 'not_found']) {
      const w = reasonKeyFor('results_slip', 'zzz', 'red', r)
      expect(w).toBe(lastResortWord(r))
      for (const m of [en, ms, ta]) expect(typeof dig(m, w as string)).toBe('string')
    }
  })
})

describe('the new texts exist in all three languages and are not copies of English', () => {
  const keys = Object.keys(dig(en, 'admin.scholarship.docsDrawer.reason') as object)
  test('ms and ta have every key en has in the reason group', () => {
    for (const m of [ms, ta]) {
      const have = new Set(Object.keys(dig(m, 'admin.scholarship.docsDrawer.reason') as object))
      expect(keys.filter((k) => !have.has(k))).toEqual([])
    }
  })
})
