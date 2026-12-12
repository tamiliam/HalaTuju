/**
 * #804 (owner 2026-11-18): a red Pathway tile read "No pathway chosen yet" while the reason it was
 * red was the course start year. A confident disqualifier now leads the tile's subtitle, and the
 * FE list is pinned to the backend `award.CONFIDENT_DISQUALIFIERS` in both directions. (Since F2 the
 * band itself is served; the FE set stays for the subtitle only.)
 */
import { CONFIDENT_DISQUALIFIERS, factDetailItems, factSubtitleItem } from '@/lib/officerCockpit'
import type { AdminVerdictFact } from '@/lib/admin-api'
import { pySeq, readApi } from '@/test/apiSource'

const AWARD = 'apps/scholarship/award.py'

function backendDisqualifiers(): string[] {
  return pySeq(readApi(AWARD), 'CONFIDENT_DISQUALIFIERS')
}

const items = (codes: string[]) => codes.map((code) => ({ code, params: {} }))
function pathway(status: AdminVerdictFact['status'], evidence: string[], unresolved: string[]): AdminVerdictFact {
  return { fact: 'pathway', status, evidence: items(evidence), unresolved: items(unresolved) }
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

describe('tile subtitle - a confident disqualifier leads', () => {
  test('#804: the start year leads an earlier undeclared line', () => {
    const f = pathway('gap', ['offer_programme'], ['pathway_undeclared', 'pathway_start_year_outside'])
    expect(factSubtitleItem(f, 'ruleNotMet')?.code).toBe('pathway_start_year_outside')
    const d = factDetailItems(f, 'ruleNotMet')
    expect(d.unresolved.map((i) => i.code)).toEqual(['pathway_undeclared'])
    expect(d.evidence.map((i) => i.code)).toEqual(['offer_programme'])
  })
  test('the first disqualifier leads when there are two', () => {
    const f = pathway('gap', [], ['pathway_undeclared', 'pathway_funded_or_abroad', 'pathway_start_year_outside'])
    expect(factSubtitleItem(f, 'ruleNotMet')?.code).toBe('pathway_funded_or_abroad')
  })
  test('IPTS offers: the IPTS line leads an earlier undeclared line', () => {
    const f = pathway('gap', ['offer_programme'], ['pathway_undeclared', 'pathway_offer_private'])
    expect(factSubtitleItem(f, 'ruleNotMet')?.code).toBe('pathway_offer_private')
  })
  test('no disqualifier: the first unresolved line leads as before', () => {
    const f = pathway('review', ['offer_programme'], ['pathway_undeclared', 'offer_issuer_not_checked'])
    expect(factSubtitleItem(f, 'probable')?.code).toBe('pathway_undeclared')
  })
})
