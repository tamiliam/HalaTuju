/**
 * Owner rulings 2026-11-17 kept the "not checked yet" line on the Academic tile. Request #90 P2d1
 * (mock v2, owner "mock ok"): an Academic tile WITH a served card note shows its band only, and its
 * reasons are the Academic row under the tiles. A tile with NO served note (review r1 B1: the card
 * was not scored by points, or the notes are missing) keeps today's subtitle, so the not-checked
 * promotion stays for that case. The tile's band is computed on the server (F2; `tests/test_fact_bands.py`).
 */
import { NOTE_CARDS, cardNoteLines, factDetailItems, factSubtitleItem } from '@/lib/officerCockpit'
import type { AdminVerdictFact, AiCardNote } from '@/lib/admin-api'
import enMessages from '@/messages/en.json'
import { tEn } from '@/test/tEn'

const items = (codes: string[]) => codes.map((code) => ({ code, params: {} }))
function academic(status: AdminVerdictFact['status'], evidence: string[], unresolved: string[] = []): AdminVerdictFact {
  return { fact: 'academic', status, evidence: items(evidence), unresolved: items(unresolved) }
}

describe('Academic tile - band only (#90 P2d1)', () => {
  test('the Academic card is one of the band-only cards (Income is not, until Sprint 3)', () => {
    expect(NOTE_CARDS).toContain('academic')
    expect(NOTE_CARDS).not.toContain('income')
  })
  test('no served note: a non-Certain tile still promotes the not-checked note (#745/#257)', () => {
    expect(factSubtitleItem(academic('review', ['name_ok', 'higher_results_not_checked']), 'unsure')?.code)
      .toBe('higher_results_not_checked')
    expect(factSubtitleItem(academic('review', ['name_ok', 'higher_results_not_checked'], ['higher_results_kind_differs']), 'unsure')?.code)
      .toBe('higher_results_kind_differs')
    expect(factSubtitleItem(academic('review', []), 'unsure')).toBeNull()
  })
  test('a Certain tile does not promote the not-checked note', () => {
    expect(factSubtitleItem(academic('verified', ['name_ok', 'higher_results_not_checked']), 'certain')?.code).toBe('name_ok')
  })
  test('the not-checked sentence stays in en (other screens still show it)', () => {
    const t = (enMessages as any).admin.scholarship.verdict.item.higher_results_not_checked
    expect(t).toBe('Genuineness of higher results is NOT checked yet.')
  })
  test('detail list: everything but the subtitle line', () => {
    const f = academic('review', ['name_ok', 'cgpa_ok'], ['higher_results_kind_differs', 'x_other'])
    const d = factDetailItems(f, 'unsure')
    expect(d.unresolved.map((i) => i.code)).toEqual(['x_other'])
    expect(d.evidence.map((i) => i.code)).toEqual(['name_ok', 'cgpa_ok'])
  })
})

describe('Academic row - from the card note', () => {
  const note = (over: Partial<AiCardNote>): AiCardNote => ({
    card: 'academic', band: 'unsure', points: 4, waiting: false, blocks: false, blockCode: null,
    found: [], rules: [], kind: 'toCertain', needed: [], ...over,
  })
  test('a red Qualification chip on the higher results names the document and the points', () => {
    const l = cardNoteLines(note({
      found: [{ doc: 'higher_results', track: 'higher', chip: 'kind', state: 'red', reason: '', points: 3 }],
      needed: [{ doc: 'higher_results', action: 'check' }],
    }), tEn)
    expect(l.found).toEqual([{ text: 'On the results slip, Qualification does not match', points: '3 points' }])
    expect(l.needLabel).toBe('admin.scholarship.verdict.notes.toCertain')
    expect(l.needed).toEqual(["The final results slip in the student's name, or the entries corrected to match it."])
  })
  test('Rule not met: the results rule leads and its own Grades chip is not repeated', () => {
    const l = cardNoteLines(note({
      band: 'ruleNotMet', blocks: true, blockCode: 'academic_rule_not_met', kind: 'needed', rules: ['academic_rule_not_met'],
      found: [{ doc: 'results_slip', track: 'spm_slip', chip: 'results', state: 'red', reason: '', points: 6 }],
      needed: [{ doc: 'results_slip', action: 'check' }],
    }), tEn)
    expect(l.found.map((s) => s.text)).toEqual(["The results on file do not meet this bursary's results rule"])
    expect(l.needed).toEqual(['The latest, final results slip, if it shows results that meet the rule.'])
    expect(l.needLabel).toBe('admin.scholarship.verdict.notes.needed')
  })
})
