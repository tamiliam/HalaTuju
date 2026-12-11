/**
 * @jest-environment jsdom
 *
 * Request #90 P2d1: the AI Prediction tiles and the "Why the cards are not Certain" rows match mock
 * v2 (owner "mock ok"). The Identity, Academic and Pathway tiles show the band only (or Waiting), and
 * each card that is not Certain gets one row from the served `ai_card_notes`: Found, then Needed
 * (or "To make it Certain" for a card that does not block). Income keeps today's look (Sprint 3).
 * The words are the real English, so a change to the mock words fails here.
 */
import { render } from '@testing-library/react'

import type { AdminScholarshipDetail, AdminVerdictFact, AiCardNote } from '@/lib/admin-api'
import { tEn } from '@/test/tEn'
import type { T } from './shared'
import { VerificationVerdict } from './VerificationVerdict'

type Fact = AdminVerdictFact
const fact = (f: string, band: string, over: Partial<Fact> = {}): Fact =>
  ({ fact: f, status: band === 'certain' ? 'verified' : 'gap', evidence: [], unresolved: [], band, points: 0, waiting: false, ...over }) as Fact

function draw(verdict: Fact[], notes: AiCardNote[] | undefined) {
  const app = {
    verdict,
    ai_fact_bands: Object.fromEntries(verdict.map((f) => [f.fact, String(f.band)])),
    ai_card_notes: notes,
    documents: [],
    resolution_items: [],
  } as unknown as AdminScholarshipDetail
  return render(<VerificationVerdict app={app} t={tEn as unknown as T} caseSummary={null} />)
}
const tile = (c: HTMLElement, f: string) => c.querySelector(`[data-testid="verdict-tile-${f}"]`) as HTMLElement
const row = (c: HTMLElement, f: string) => c.querySelector(`[data-testid="verdict-row-${f}"]`) as HTMLElement | null
const lines = (r: HTMLElement) => Array.from(r.querySelectorAll('p')).map((p) => p.textContent)

const missing = (card: AiCardNote['card'], doc: string, track: string, points: number): AiCardNote => ({
  card, band: 'unverifiable', points, waiting: false, blocks: true, blockCode: `${card}_unverifiable`,
  found: [{ doc, track, chip: null, state: 'missing', reason: '', points }],
  rules: [], kind: 'needed', needed: [{ doc, action: 'upload' }],
})

describe('mock v2, Case 1: nothing uploaded', () => {
  const declared = { code: 'pathway_declared', params: { pathway: 'Bachelor of Electrical Engineering at a public university (example)' } }
  const verdict = [
    fact('identity', 'unverifiable'), fact('academic', 'unverifiable'),
    fact('pathway', 'unverifiable', { evidence: [declared] }),
    fact('income', 'unverifiable', { unresolved: [{ code: 'income_route_unset', params: {} }] }),
  ]
  const notes = [
    missing('identity', 'ic', 'ic', 6), missing('academic', 'higher_results', 'higher', 6),
    missing('pathway', 'offer_letter', 'offer', 6),
  ]

  test('the Identity, Academic and Pathway tiles show the band only', () => {
    const { container } = draw(verdict, notes)
    for (const f of ['identity', 'academic', 'pathway']) {
      const el = tile(container, f)
      expect(el.querySelectorAll('p')).toHaveLength(1)
      expect(el.querySelector('p')?.textContent).toBe("Can't verify")
    }
  })

  test('the rows read as in the mock', () => {
    const { container } = draw(verdict, notes)
    expect(container.textContent).toContain('Why the cards are not Certain')
    expect(lines(row(container, 'identity')!)).toEqual([
      'Found: No IC on file.',
      "Needed: A clear photo of the student's own IC (front).",
    ])
    expect(lines(row(container, 'academic')!)).toEqual([
      'Found: No STPM / Matriculation / Asasi / Diploma results on file.',
      "Needed: The final results slip, in the student's name.",
    ])
    expect(lines(row(container, 'pathway')!)).toEqual([
      'Found: No offer letter on file. Declared course: Bachelor of Electrical Engineering at a public university (example).',
      "Needed: The offer letter for that course, in the student's name.",
    ])
  })

  test('a declared pathway CODE is shown in words', () => {
    const v = [fact('pathway', 'unverifiable', { evidence: [{ code: 'pathway_declared', params: { pathway: 'stpm' } }] })]
    const { container } = draw(v, [missing('pathway', 'offer_letter', 'offer', 6)])
    expect(lines(row(container, 'pathway')!)[0]).toBe('Found: No offer letter on file. Declared course: STPM.')
  })
})

describe('mock v2, Case 2: some documents uploaded', () => {
  const verdict = [
    fact('identity', 'unverifiable'), fact('academic', 'certain'), fact('pathway', 'ruleNotMet'),
    fact('income', 'probable', { status: 'review' }),
  ]
  const notes: AiCardNote[] = [
    {
      card: 'identity', band: 'unverifiable', points: 6, waiting: false, blocks: true, blockCode: 'identity_unverifiable',
      found: [
        { doc: 'ic', track: 'ic', chip: 'name', state: 'red', reason: 'unreadable', points: 3 },
        { doc: 'ic', track: 'ic', chip: 'ic_no', state: 'red', reason: 'unreadable', points: 3 },
      ],
      rules: [], kind: 'needed', needed: [{ doc: 'ic', action: 'clearer' }],
    },
    {
      card: 'pathway', band: 'ruleNotMet', points: 6, waiting: false, blocks: true, blockCode: 'pathway_rule_not_met',
      found: [{ doc: 'offer_letter', track: 'offer', chip: 'pathway', state: 'red', reason: 'private', points: 6 }],
      rules: ['pathway_offer_private'], kind: 'needed', needed: [{ doc: 'offer_letter', action: 'check' }],
    },
  ]

  test('tiles: Can\'t verify, Certain with its tick, Rule not met', () => {
    const { container } = draw(verdict, notes)
    expect(tile(container, 'identity').textContent).toBe("IdentityCan't verify")
    expect(tile(container, 'academic').textContent).toBe('Academic✓Certain')
    expect(tile(container, 'pathway').textContent).toBe('PathwayRule not met')
  })

  test('the rows read as in the mock; a Certain card gets no row', () => {
    const { container } = draw(verdict, notes)
    expect(lines(row(container, 'identity')!)).toEqual([
      'Found: The IC photo cannot be read. Name and IC No are unreadable (6 points).',
      'Needed: A clearer photo of the same IC: flat, in good light, all four corners showing.',
    ])
    expect(row(container, 'academic')).toBeNull()
    expect(lines(row(container, 'pathway')!)).toEqual([
      'Found: The offer letter is from a private institution. Only public-university courses qualify.',
      'Needed: An offer letter from a public university, if the student has one.',
    ])
  })

  test('a card that does not block says what would make it Certain', () => {
    const v = [fact('academic', 'probable')]
    const n: AiCardNote = {
      card: 'academic', band: 'probable', points: 3, waiting: false, blocks: false, blockCode: null,
      found: [{ doc: 'higher_results', track: 'higher', chip: 'cgpa', state: 'amber', reason: '', points: 2 }],
      rules: [], kind: 'toCertain', needed: [{ doc: 'higher_results', action: 'check' }],
    }
    const { container } = draw(v, [n])
    expect(lines(row(container, 'academic')!)).toEqual([
      'Found: On the results slip, CGPA only partly matches (2 points).',
      "To make it Certain: The final results slip in the student's name, or the entries corrected to match it.",
    ])
  })
})

describe('Waiting tile', () => {
  test('a card still being read is a grey Waiting tile, and its row says so', () => {
    const v = [fact('identity', 'unsure', { waiting: true })]
    const n: AiCardNote = {
      card: 'identity', band: 'unsure', points: 4, waiting: true, blocks: false, blockCode: null,
      found: [{ doc: 'ic', track: 'ic', chip: 'type', state: 'amber', reason: '', points: 2 },
        { doc: 'ic', track: 'ic', chip: 'name', state: 'amber', reason: '', points: 1 },
        { doc: 'ic', track: 'ic', chip: 'ic_no', state: 'amber', reason: '', points: 1 }],
      rules: [], kind: 'toCertain', needed: [{ doc: 'ic', action: 'check' }],
    }
    const { container } = draw(v, [n])
    expect(tile(container, 'identity').textContent).toBe('IdentityWaiting')
    expect(lines(row(container, 'identity')!)[0]).toBe(
      'Found: On the IC, Type, Name and IC No only partly match (4 points). A document is still being read.')
  })
  test('a waiting Certain card shows Waiting, not a tick', () => {
    const { container } = draw([fact('academic', 'certain', { waiting: true })], [])
    expect(tile(container, 'academic').textContent).toBe('AcademicWaiting')
  })
  test('a red card still shows red while it waits (it blocks)', () => {
    const { container } = draw([fact('pathway', 'unverifiable', { waiting: true })], [])
    expect(tile(container, 'pathway').textContent).toBe("PathwayCan't verify")
  })
})

describe('Income keeps today\'s look; For the interview', () => {
  test('the Income tile keeps its subtitle; no I/A/P rows when the API sends no notes', () => {
    const v = [fact('identity', 'unsure'), fact('income', 'unsure', { status: 'review', unresolved: [{ code: 'payslip_stale', params: { months: '5' } }] })]
    const { container } = draw(v, undefined)
    expect(tile(container, 'income').querySelectorAll('p')).toHaveLength(2)
    expect(row(container, 'identity')).toBeNull()
  })
  test('a soft signal is one line marked For the interview', () => {
    const soft = { code: 'utility_percapita_high', params: { amount: '310' } }
    const v = [fact('income', 'probable', { status: 'review', evidence: [{ code: 'str_approved', params: {} }, soft] })]
    const { container } = draw(v, [])
    const line = container.querySelector('[data-testid="verdict-interview"]')
    expect(line?.textContent).toBe(`For the interview: ${tEn('admin.scholarship.verdict.item.utility_percapita_high', { amount: '310' })}`)
    expect(container.textContent?.split('RM310')).toHaveLength(2)
  })
})
