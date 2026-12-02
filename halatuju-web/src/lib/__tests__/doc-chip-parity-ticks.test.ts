/**
 * Tick parity pin. The profile ticks (`fieldVerification.ts`) read `documentFacts`; the drawer and the student
 * screen draw the chips the SERVER serves. For every officer case in the shared parity fixture, each fact that
 * FEEDS A TICK must agree with the served chip of the same key on the ONE thing a tick reads: clean match
 * (fact `verified` exactly when the chip is green). A fact with no served chip, or a chip with no fact, counts
 * as not green. Amber / grey / red differences that cannot move a tick are not pinned here.
 * (The sibling `doc-chip-parity.test.ts` pins the drawing; this pins the tick feed.)
 */
import { documentFacts } from '@/lib/cockpitDocFacts'
import type { AdminApplicantDocument } from '@/lib/admin-api'
import { readApi } from '@/test/apiSource'

type Chip = { key: string; state: string; kind: string }
type Case = { name: string; doc: Record<string, unknown>; chips: Chip[] }
const cases: Case[] = JSON.parse(readApi('apps/scholarship/tests/fixtures/doc_chip_parity.json')).cases

/** NB: copied by hand from fieldVerification.ts; update both together.
 * The fact keys `fieldVerifications` reads, per document type (the tick sources in fieldVerification.ts). */
const TICK_KEYS: Record<string, string[]> = {
  ic: ['name', 'ic_no'],
  results_slip: ['subjects', 'results'],
  higher_results: ['cgpa'],
  parent_ic: ['name'],
  str: ['status', 'current'],
  water_bill: ['address'],
  electricity_bill: ['address'],
  school_leaving_cert: ['school'],
}

/**
 * Known disagreements, named so none is silent: `case name|key`. Each is a real difference today: a WRONG-TYPE
 * (`not_*`) higher-results slip or school-leaving certificate still has a green cgpa / school FACT (the
 * fact is not capped by genuineness; Name / IC No are not capped in documentFacts for these two types either, they just do not feed a tick), while the served chip is red. So a tick could show
 * on a document the server calls the wrong type. Reported to the lead; the fix is a code change, not made here.
 * TD-858 tracks the fix. Each skipped row asserts the disagreement, so a stale entry fails: remove it when the code is fixed.
 */
const KNOWN_DISAGREEMENTS = new Set<string>([
  'higher wrong type caps name, kind and cgpa|cgpa',
  'S5 higher wrong type caps results too|cgpa',
  'S5R higher wrong type caps a different kind|cgpa',
  'S5B leaving wrong type caps school name ic and behaviour|school',
  'S5R leaving wrong type caps a bad behaviour|school',
  'S5R2 leaving wrong type caps an unclassified behaviour|school',
])

const rows: [string, Case, string][] = []
for (const c of cases) {
  for (const key of TICK_KEYS[c.doc.doc_type as string] ?? []) rows.push([`${c.name} | ${key}`, c, key])
}

describe('tick parity: the facts that feed a profile tick agree with the served chips', () => {
  test('there are tick rows to check', () => {
    expect(rows.length).toBeGreaterThanOrEqual(40)
  })

  test.each(rows)('%s', (label, c, key) => {
    const fact = documentFacts(c.doc as unknown as AdminApplicantDocument).find((f) => f.key === key)
    const chip = c.chips.find((ch) => ch.key === key && ch.kind === 'fact')
    if (KNOWN_DISAGREEMENTS.has(label.replace(' | ', '|'))) {
      expect(fact?.status === 'verified').not.toBe(chip?.state === 'green')
      return
    }
    // A tick fires ONLY on a clean match, so the pin is: the fact is verified exactly when the served chip is green.
    expect(fact?.status === 'verified').toBe(chip?.state === 'green')
  })
})
