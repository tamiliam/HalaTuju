/**
 * Request #90 P2d1 review r1 (N2): two cockpit mirrors of backend rules, pinned to the backend.
 *
 * 1. INTERVIEW_SIGNALS is a SUBSET of fact_bands.SOFT_EVIDENCE: the utility lines that leave the
 *    Income list and go to the "For the interview" line. The rest of SOFT_EVIDENCE stays where it
 *    is on purpose (pathway_declared on the Pathway row; the EPF and household-size lines in the
 *    Income list, or with them once the Income row is served). A new soft code on the api side turns this test red, so someone
 *    decides where it shows.
 * 2. READ_CHIPS is card_points.WEIGHTS without the type chip and the zero-weight reporting date:
 *    the chips that make up "the whole document cannot be read".
 */
import { INTERVIEW_SIGNALS, READ_CHIPS } from '@/lib/officerCockpit'
import { CARD_BLOCK_CODES } from '@/lib/blockers'
import { pySeq, readApi } from '@/test/apiSource'

const KEPT_OUT: Record<string, string> = {
  pathway_declared: 'shows on the Pathway row as the declared course',
  unemployment_epf_corroborated: 'For the interview line once Income has a note (INCOME_NOTED_SIGNALS); the old list before',
  household_size_confirm: 'For the interview line once Income has a note (INCOME_NOTED_SIGNALS); the old list before',
}

describe('cockpit mirrors of the card-notes backend rules', () => {
  it('INTERVIEW_SIGNALS is SOFT_EVIDENCE less the codes kept out on purpose', () => {
    const soft = pySeq(readApi('apps/scholarship/fact_bands.py'), 'SOFT_EVIDENCE')
    expect(soft.length).toBeGreaterThanOrEqual(4)
    for (const code of Array.from(INTERVIEW_SIGNALS)) expect(soft).toContain(code)
    const rest = soft.filter((c) => !INTERVIEW_SIGNALS.has(c)).sort()
    expect(rest).toEqual(Object.keys(KEPT_OUT).sort())
  })

  it('READ_CHIPS matches card_points.WEIGHTS less type and reportingDate', () => {
    const src = readApi('apps/scholarship/card_points.py')
    const block = src.match(/^WEIGHTS = \{\n([\s\S]*?)\n\}/m)
    if (!block) throw new Error('drift test: WEIGHTS = {...} not found in card_points.py')
    const tracks: Record<string, string[]> = {}
    for (const line of block[1].split('\n')) {
      const m = line.match(/^\s*'(\w+)': \{([^}]*)\}/)
      if (!m) continue
      tracks[m[1]] = Array.from(m[2].matchAll(/'(\w+)':/g), (x) => x[1])
        .filter((k) => k !== 'type' && k !== 'reportingDate')
    }
    expect(Object.keys(tracks).length).toBeGreaterThanOrEqual(5)
    expect(Object.fromEntries(Object.entries(READ_CHIPS).map(([k, v]) => [k, [...v]]))).toEqual(tracks)
  })

  it('CARD_BLOCK_CODES (blockers.ts) is card_blocks._CODE and _INCOME_CODE: same codes, same card and band', () => {
    const src = readApi('apps/scholarship/card_blocks.py')
    const consts: Record<string, string> = {}
    for (const s of [src, readApi('apps/scholarship/fact_bands.py')]) {
      for (const m of Array.from(s.matchAll(/^([A-Z_]+) = '(\w+)'/gm))) consts[m[1]] = m[2]
    }
    const block = src.match(/^_CODE = \{([\s\S]*?)\}\n/m)
    if (!block) throw new Error('drift test: _CODE = {...} not found in card_blocks.py')
    const server: Record<string, { card: string; band: string }> = {}
    for (const m of Array.from(block[1].matchAll(/\('(\w+)', (\w+)\): (\w+)/g))) {
      const band = consts[m[2]] ?? ''
      const code = consts[m[3]]
      if (!code || !band) throw new Error(`drift test: cannot resolve ${m[0]} in card_blocks._CODE`)
      // Identity has no rules, so its rule-not-met entry maps to the unverifiable code ("never reached").
      if (!(code in server)) server[code] = { card: m[1], band }
    }
    const income = src.match(/^_INCOME_CODE = \{(.*?)\}/m)
    if (!income) throw new Error('drift test: _INCOME_CODE = {...} not found in card_blocks.py')
    for (const m of Array.from(income[1].matchAll(/(\w+): (\w+)/g))) {
      const band = consts[m[1]] ?? ''
      const code = consts[m[2]]
      if (!code || !band) throw new Error(`drift test: cannot resolve ${m[0]} in card_blocks._INCOME_CODE`)
      server[code] = { card: 'income', band }
    }
    expect(Object.keys(server).length).toBeGreaterThanOrEqual(7)
    expect(CARD_BLOCK_CODES).toEqual(server)
  })
})
