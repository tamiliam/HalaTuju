/**
 * #804 (owner 2026-11-18): a red Pathway tile read "No pathway chosen yet" while the reason it was
 * red was the course start year. A confident disqualifier now leads the tile's subtitle, and the
 * FE list is pinned to the backend `award.CONFIDENT_DISQUALIFIERS` in both directions. (Since F2 the
 * band itself is served; the FE set stays only for a tile with no served note, an older api. #90 P2d1: the Pathway reason
 * is the row under the tiles.)
 */
import { CONFIDENT_DISQUALIFIERS, cardNoteLines, factDetailItems, factSubtitleItem } from '@/lib/officerCockpit'
import type { AdminVerdictFact, AiCardNote } from '@/lib/admin-api'
import { pySeq, readApi } from '@/test/apiSource'
import { tEn } from '@/test/tEn'

const AWARD = 'apps/scholarship/award.py'

function backendDisqualifiers(): string[] {
  return pySeq(readApi(AWARD), 'CONFIDENT_DISQUALIFIERS')
}

const items = (codes: string[]) => codes.map((code) => ({ code, params: {} }))
function income(status: AdminVerdictFact['status'], evidence: string[], unresolved: string[]): AdminVerdictFact {
  return { fact: 'income', status, evidence: items(evidence), unresolved: items(unresolved) }
}

describe('CONFIDENT_DISQUALIFIERS mirror', () => {
  test('the FE set equals the backend tuple', () => {
    const be = backendDisqualifiers()
    // Request #90 P2b2 (key document card-points-system.html v1.2): offer_not_official left the set
    // (a not-official offer is a red Type chip, so Can't verify), so the backend now holds exactly 4.
    expect(be.length).toBe(4)
    expect([...CONFIDENT_DISQUALIFIERS].sort()).toEqual([...be].sort())
  })
  test('#90 P2b2: offer_not_official is no longer a confident disqualifier on either side', () => {
    expect(CONFIDENT_DISQUALIFIERS.has('offer_not_official')).toBe(false)
    expect(backendDisqualifiers()).not.toContain('offer_not_official')
  })
  test('IPTS offers (2026-11-18): an IPTS / private-wing offer is a confident disqualifier on both sides', () => {
    expect(CONFIDENT_DISQUALIFIERS.has('pathway_offer_private')).toBe(true)
    expect(backendDisqualifiers()).toContain('pathway_offer_private')
  })
})

// Request #90 P2d1 (mock v2): the Pathway tile shows its band only; its reason is the row under the
// tiles, and a broken rule's sentence leads that row. Only a tile with no served note
// (an older api) keeps a subtitle, and there the confident disqualifier still leads.
describe('Pathway row - the broken rule leads', () => {
  const note = (rules: string[]): AiCardNote => ({
    card: 'pathway', band: 'ruleNotMet', points: 6, waiting: false, blocks: true, blockCode: 'pathway_rule_not_met',
    found: [{ doc: 'offer_letter', track: 'offer', chip: 'pathway', state: 'red', reason: 'private', points: 6 }],
    rules, kind: 'needed', needed: [{ doc: 'offer_letter', action: 'check' }],
  })
  test('#804: the start-year rule is the first thing the row says', () => {
    const l = cardNoteLines(note(['pathway_start_year_outside']), tEn)
    expect(l.found[0].text).toBe('The course started outside the years this bursary accepts')
  })
  test('IPTS offers: the private-offer rule leads, its own Course chip is not repeated', () => {
    const l = cardNoteLines(note(['pathway_offer_private']), tEn)
    expect(l.found.map((s) => s.text)).toEqual(['The offer letter is from a private institution. Only public institutions count: public university, polytechnic, community college, matriculation, Form 6, IKBN, IKM or ILP'])
    expect(l.needed).toEqual(['An offer letter from a public institution (public university, polytechnic, community college, matriculation, Form 6, IKBN, IKM or ILP), if the student has one.'])
  })
  test('every rule code the row can name is a backend confident disqualifier', () => {
    for (const code of ['pathway_funded_or_abroad', 'pathway_start_year_outside', 'pathway_offer_private']) {
      expect(CONFIDENT_DISQUALIFIERS.has(code)).toBe(true)
    }
  })
})

describe('Income tile subtitle with no served note (an older api) - a confident disqualifier leads', () => {
  test('the B40-line disqualifier leads an earlier unresolved line', () => {
    const f = income('gap', ['str_found'], ['str_not_current', 'income_above_b40_line'])
    expect(factSubtitleItem(f, 'ruleNotMet')?.code).toBe('income_above_b40_line')
    const d = factDetailItems(f, 'ruleNotMet')
    expect(d.unresolved.map((i) => i.code)).toEqual(['str_not_current'])
    expect(d.evidence.map((i) => i.code)).toEqual(['str_found'])
  })
  test('no disqualifier: the first unresolved line leads as before', () => {
    const f = income('review', ['str_found'], ['str_not_current', 'x_other'])
    expect(factSubtitleItem(f, 'probable')?.code).toBe('str_not_current')
  })
})
