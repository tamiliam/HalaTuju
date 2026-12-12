/**
 * @jest-environment jsdom
 *
 * Request #90 P2f2e-2: the Income card matches mock v2, in the real English words, and an older api
 * (no Income note) keeps today's Income view.
 */
import { render } from '@testing-library/react'
import en from '@/messages/en.json'
import type { AdminScholarshipDetail, AiCardNote } from '@/lib/admin-api'
import { BlockersPanel } from './BlockersPanel'
import { VerificationVerdict } from './VerificationVerdict'
import type { AdminRole, T } from './shared'

const tEn = ((key: string, p?: Record<string, string>) => {
  const v = key.split('.').reduce((o: unknown, k) => (o == null ? o : (o as Record<string, unknown>)[k]), en)
  return typeof v === 'string' ? v.replace(/\{(\w+)\}/g, (m, k) => p?.[k] ?? m) : key
}) as unknown as T

type Found = AiCardNote['found'][number]
const item = (doc: string, track: string, chip: string | null, state: Found['state'], points: number, reason = '', member = 'father'): Found =>
  ({ doc, track, chip, state, points, reason, member })
const note = (over: Partial<AiCardNote>): AiCardNote => ({
  card: 'income', band: 'probable', points: 3, waiting: false, blocks: false, blockCode: null, found: [], rules: [],
  kind: 'toCertain', needed: [], route: 'str', held: [], ...over,
})
const NOT_CHOSEN = note({ band: 'unverifiable', points: 5, blocks: true, blockCode: 'income_unverifiable', kind: 'needed', route: '' })

function draw(notes: AiCardNote[] | undefined, band = 'probable', unresolved: unknown[] = [], evidence: unknown[] = []) {
  const app = {
    verdict: [{ fact: 'income', status: 'review', evidence, unresolved }], ai_fact_bands: { income: band },
    ai_card_notes: notes, documents: [], resolution_items: [],
  } as unknown as AdminScholarshipDetail
  const { container } = render(<VerificationVerdict app={app} t={tEn} caseSummary={null} />)
  const q = (id: string) => container.querySelector(`[data-testid="${id}"]`)
  return { tile: q('verdict-tile-income')!, detail: q('verdict-detail-income'), interview: q('verdict-interview'),
    lines: Array.from(q('verdict-row-income')?.querySelectorAll('p') ?? []).map((p) => p.textContent) }
}

test('mock Case 1: the income route is not chosen', () => {
  const { lines, tile } = draw([NOT_CHOSEN], 'unverifiable', [{ code: 'income_earner_undeclared', params: {} }])
  expect(lines).toEqual([
    'Found: The income route is not chosen yet: STR or salary, and whose income.',
    'Needed: An answer to the income question at the top of the Documents step: STR or salary, and whose income. The income documents follow from that answer.',
  ])
  expect(tile.textContent).toBe("IncomeCan't verify")
})

test('mock Case 2: an old STR does not block; the tile shows the band only', () => {
  const { lines, tile, detail } = draw([note({ found: [item('str', 'str', 'current', 'red', 3, 'stale')],
    needed: [{ doc: 'str', action: 'check', member: 'father' }] })], 'probable', [{ code: 'str_not_current', params: { status: 'stale' } }])
  expect(lines).toEqual(['Found: The STR is for an old year, not this year (Year, 3 points).', "To make it Certain: This year's STR."])
  expect(tile.textContent).toBe('IncomeProbable')
  expect(detail).toBeNull()
})

test.each([
  ['an old payslip', note({ route: 'salary', found: [item('salary_slip', 'income_proof', 'date', 'red', 3, 'stale')],
    needed: [{ doc: 'salary_slip', action: 'check', member: 'father' }] }),
  ["Found: The father's payslip is more than 12 months old (Date, 3 points).",
    "To make it Certain: The father's recent payslip, not more than 3 months old."]],
  ['a missing IC and an unreadable birth certificate, per document and earner', note({ found: [
    item('parent_ic', 'parent_ic', null, 'missing', 5, '', 'mother'),
    item('birth_certificate', 'relationship', null, 'unreadable', 5, 'unreadable', 'mother')],
  needed: [{ doc: 'parent_ic', action: 'upload', member: 'mother' }, { doc: 'birth_certificate', action: 'clearer', member: 'mother' }] }),
  ["Found: No mother's IC on file. The birth certificate cannot be read.",
    "To make it Certain: A clear photo of the mother's IC (front). A clearer copy of the birth certificate."]],
  ['the father is not in the name; a support letter Type', note({ found: [
    item('parent_ic', 'name_link', 'relationship', 'red', 3, 'mismatch'),
    item('income_support_doc', 'support_doc', 'type', 'red', 2, 'unsigned')],
  needed: [{ doc: 'income_support_doc', action: 'check', member: 'father' }] }),
  ["Found: The father's name is not part of the student's name (Relationship, 3 points). On the father's income support document, Type does not match (2 points).",
    "To make it Certain: A signed and stamped letter that confirms the father's income, or a bank statement."]],
  ['an amount that cannot be read', note({ found: [item('within_limit', 'within_limit', 'withinLimit', 'red', 6, 'unreadable', '')],
    needed: [{ doc: 'salary_slip', action: 'clearer', member: 'father' }] }),
  ['Found: The household income cannot be added up, because an amount cannot be read (Within limit, 6 points).',
    "To make it Certain: A clearer copy of the father's payslip."]],
  ['over the limit: the rule and the documents that show it', note({ band: 'ruleNotMet', kind: 'needed', rules: ['income_over_limit'],
    found: [item('within_limit', 'within_limit', 'withinLimit', 'red', 6, 'over_limit', '')],
    needed: [{ doc: 'salary_slip', action: 'check', member: 'father' }, { doc: 'epf', action: 'check', member: 'mother' }] }),
  ["Found: The household income is above this bursary's limit.",
    "Needed: Proof that the household income is within the limit, if an amount was read wrongly. The amounts come from: father's payslip and mother's EPF statement."]],
  ['held by a declared amount: a reason and no upload line', note({ points: 0, held: [{ code: 'income_declared_probable', params: { members: ['father'] } }] }),
    ['Found: The income (father) is a declared amount, so this card is Probable at best. Confirm it at the interview.']],
  ['held by a check that is not done: never an empty row', note({ points: 2, held: [{ code: 'income_not_compared', params: { members: ['guardian'] } }] }),
    ['Found: One check on the income papers (guardian) is not done yet, so this card is Probable at best. Check it at the interview.']],
  ["a brother's STR: a parent's is needed, not a better copy of it", note({ band: 'unverifiable', kind: 'needed', found: [
    item('str', 'relationship', 'relationship', 'red', 6, 'mismatch', 'brother')], needed: [{ doc: 'str', action: 'check', member: 'brother' }] }),
  ["Found: The STR does not show that the brother is the student's parent or guardian (Relationship, 6 points).",
    "Needed: This year's approved STR of a parent or guardian, or a parent's or guardian's payslip."]],
])('%s', (_name, n, want) => {
  expect(draw([n]).lines).toEqual(want)
})

test('the soft income lines of the old list move to "For the interview"', () => {
  const soft = [{ code: 'household_size_confirm', params: {} }]
  expect(draw([NOT_CHOSEN], 'unverifiable', [], soft).interview).not.toBeNull()
  expect(draw(undefined, 'unverifiable', [], soft).interview).toBeNull()
})

test.each([['no notes at all', undefined], ['notes without Income', []]])('older api, %s: today\'s Income view', (_n, notes) => {
  const { tile, detail, lines } = draw(notes as AiCardNote[] | undefined, 'probable',
    [{ code: 'str_not_current', params: { status: 'stale' } }, { code: 'birth_cert_missing', params: {} }])
  expect(lines).toEqual([])
  expect(tile.textContent!.length).toBeGreaterThan('IncomeProbable'.length)
  expect(detail?.textContent).toContain('•')
})

describe('the Blockers box', () => {
  const box = (codes: string[], notes?: AiCardNote[]) => render(
    <BlockersPanel app={{ status: 'shortlisted', consent_blockers: codes, completeness: {}, ai_card_notes: notes } as unknown as AdminScholarshipDetail}
      t={tEn} busy="" isSuper={false} role={null as unknown as AdminRole} nudgeMsg="" doNudge={() => {}} />).container.textContent
  const RED = ['identity_unverifiable', 'academic_unverifiable', 'pathway_unverifiable']
  test('mock Case 1: Income is one of the 4 cards', () => {
    expect(box([...RED, 'income_incomplete'], [NOT_CHOSEN]))
      .toContain("4 cards are in Can't verify state: Identity, Academic, Pathway, Income. See the cards.")
  })
  test('older api, or a document the gate asks for: the gate\'s own line stays', () => {
    const line = en.admin.scholarship.blockers.item.income_incomplete
    expect(box([...RED, 'income_incomplete'])).toContain(line)
    expect(box(['str_missing'], [note({})])).not.toContain('Income.')
  })
})

test('#90 P2f2d1c: the father\'s name marker out of place (Relationship, amber, 2 points) has its own sentence', () => {
  const { lines } = draw([note({ route: 'salary', found: [item('parent_ic', 'name_link', 'relationship', 'amber', 2, 'uncertain')],
    needed: [{ doc: 'parent_ic', action: 'check', member: 'father' }] })])
  expect(lines[0]).toBe("Found: The father's name may not be part of the student's name: the family-name marker is out of place. Please check (Relationship, 2 points).")
})

describe('#90 P2f2d1c: the Blockers box labels every code the gate can send', () => {
  const box = (codes: string[]) => render(
    <BlockersPanel app={{ status: 'shortlisted', consent_blockers: codes, completeness: {} } as unknown as AdminScholarshipDetail}
      t={tEn} busy="" isSuper={false} role={null as unknown as AdminRole} nudgeMsg="" doNudge={() => {}} />).container.textContent || ''
  test('income_unverifiable and income_rule_not_met are counted as the Income card, in their band', () => {
    expect(box(['income_unverifiable'])).toContain("1 card is in Can't verify state: Income.")
    expect(box(['income_rule_not_met'])).toContain('1 card is in Rule not met state: Income.')
  })
  test('income_incomplete, ic_service_down and checks_unavailable have their own line', () => {
    const item = en.admin.scholarship.blockers.item
    const text = box(['income_incomplete', 'ic_service_down', 'checks_unavailable'])
    for (const line of [item.income_incomplete, item.ic_service_down, item.checks_unavailable]) expect(text).toContain(line)
  })
  test('a code with no label reads the general line, never a raw key', () => {
    const text = box(['brand_new_code'])
    expect(text).toContain(en.admin.scholarship.blockers.item.generic)
    expect(text).not.toContain('admin.scholarship')
  })
})
