/**
 * Request #90 P2d1 review r1 (N2): two cockpit mirrors of backend rules, pinned to the backend.
 *
 * 1. INTERVIEW_SIGNALS is a SUBSET of fact_bands.SOFT_EVIDENCE: the utility lines that leave the
 *    Income list and go to the "For the interview" line. The rest of SOFT_EVIDENCE stays where it
 *    is on purpose (pathway_declared on the Pathway row; the EPF and household-size lines in the
 *    Income list until Sprint 3). A new soft code on the api side turns this test red, so someone
 *    decides where it shows.
 * 2. READ_CHIPS is card_points.WEIGHTS without the type chip and the zero-weight reporting date:
 *    the chips that make up "the whole document cannot be read".
 */
import { INTERVIEW_SIGNALS, READ_CHIPS } from '@/lib/officerCockpit'
import { pySeq, readApi } from '@/test/apiSource'

const KEPT_OUT: Record<string, string> = {
  pathway_declared: 'shows on the Pathway row as the declared course',
  unemployment_epf_corroborated: 'stays in the Income list until Sprint 3',
  household_size_confirm: 'stays in the Income list until Sprint 3',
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
})
