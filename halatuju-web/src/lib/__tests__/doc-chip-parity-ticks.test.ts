/**
 * Tick parity pin. The switched profile ticks (`fieldVerification.ts`) read the chips the SERVER serves; only
 * `parentName` still reads `documentFacts`. The drawer and the student screen draw the same served chips. For
 * every officer case in the shared parity fixture, each fact that FEEDS A TICK must still agree with the served
 * chip of the same key on the ONE thing a tick reads: clean match (fact `verified` exactly when the chip is
 * green). This stays useful after the switch: the web's fact reader is still the old rule for parentName and
 * still draws the cockpit's document facts, so a drift there would show as a tick that disagrees with a chip.
 * A fact with no served chip, or a chip with no fact, counts as not green. Amber / grey / red differences that cannot move a tick are not pinned here.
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

const rows: [string, Case, string][] = []
for (const c of cases) {
  for (const key of TICK_KEYS[c.doc.doc_type as string] ?? []) rows.push([`${c.name} | ${key}`, c, key])
}

describe('tick parity: the facts that feed a profile tick agree with the served chips', () => {
  test('there are tick rows to check', () => {
    expect(rows.length).toBeGreaterThanOrEqual(40)
  })

  test.each(rows)('%s', (_label, c, key) => {
    const fact = documentFacts(c.doc as unknown as AdminApplicantDocument).find((f) => f.key === key)
    const chip = c.chips.find((ch) => ch.key === key && ch.kind === 'fact')
    // A tick fires ONLY on a clean match, so the pin is: the fact is verified exactly when the served chip is green.
    // ONE WAY for the earner's IC name (chip Doc 7): the chip now compares the card with that person's income
    // document, while the parentName profile tick stays on its old rule (guardian_ic_name_match, the card read).
    // So a card with no income document yet is a grey chip beside a verified fact; only a green chip on a fact
    // that is not verified would mean a tick the chip contradicts.
    if (c.doc.doc_type === 'parent_ic' && key === 'name') {
      if (chip?.state === 'green') expect(fact?.status).toBe('verified')
      return
    }
    expect(fact?.status === 'verified').toBe(chip?.state === 'green')
  })
})
