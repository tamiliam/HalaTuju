/**
 * @jest-environment jsdom
 *
 * Document chip standard: the officer drawer's DRAWING against the SHARED parity fixture.
 *
 * The api's `doc_chips.chips_for` / `pill_for` (halatuju_api/apps/scholarship/doc_chips.py) is checked
 * against the same file by `test_doc_chips.py`. This half feeds every fixture doc plus its served `chips`
 * and pill through the drawer's real `ChipLine`, and every chip must come out in served order, with its
 * state and its words (a fact or year label that exists in en.json, or the plain value). The pill is the
 * served one. A chip dropped, re-ordered, re-coloured or left without English words goes red.
 *
 * Chip Sprint 9 B1 deleted the officer fallback rules (`documentPill`, `incomePlainChips`, the drawer's
 * old drawing). `relationshipChips` stays as the old reference; no profile tick reads birth-certificate or guardianship facts.
 */
import { createElement } from 'react'
import { render } from '@testing-library/react'
import { factStatus } from '@/lib/cockpitDocFacts'
import { relationshipChips } from '@/lib/relationshipChips'
import type { AdminApplicantDocument } from '@/lib/admin-api'
import type { DocChipData } from '@/lib/docChips'
import en from '@/messages/en.json'
import { servedPill } from '@/test/adminApplicationDetail'
import { readApi } from '@/test/apiSource'
import { CARD_CHIP_DOC_TYPES, ChipLine, NO_CHIPS_PILL, drawerChips, drawerPill } from '../../app/admin/scholarship/[id]/view/docChipRow'

type Chip = { key: string; status?: string; state: string; kind: string; value?: string; reason?: string }
type Case = { name: string; doc: Record<string, unknown>; chips: Chip[]; pill: string }
const cases: Case[] = JSON.parse(readApi('apps/scholarship/tests/fixtures/doc_chip_parity.json')).cases
const RELATIONSHIP = ['birth_certificate', 'guardianship_letter']

/** English for a key, or a throw: a served chip with no English words must fail here. */
function t(key: string): string {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  if (typeof v !== 'string') throw new Error(`no en.json words for ${key}`)
  return key
}

/** The served `chips` as drawn, read off the DOM (state + visible words). Request #90: the drawer draws an income
 *  document from `card_chips` (incomeCardChips.test.tsx); its `chips` are still served and still need their words here. */
function servedDrawing(c: Case): { state: string; words: string }[] {
  const doc = { ...c.doc, chips: c.chips, chip_pill: c.pill } as unknown as AdminApplicantDocument
  const { container } = render(createElement(ChipLine, { chips: CARD_CHIP_DOC_TYPES.includes(doc.doc_type) ? doc.chips! : drawerChips(doc), t }))
  return [...container.querySelectorAll('span[data-chip]')].map((el) => {
    const copy = el.cloneNode(true) as Element
    copy.querySelectorAll('.sr-only, [aria-hidden]').forEach((x) => x.remove())
    return { state: el.getAttribute('data-chip') ?? '', words: (copy.textContent ?? '').trim() }
  })
}

describe('document chip parity (today\'s web vs the shared fixture)', () => {
  test('the fixture is big enough to mean something', () => {
    expect(cases.length).toBeGreaterThanOrEqual(70)
  })

  test.each(cases.map((c) => [c.name, c] as const))('%s', (_name, c) => {
    const doc = c.doc as unknown as AdminApplicantDocument
    expect(servedDrawing(c)).toEqual(c.chips.map((ch) => ({
      state: ch.kind === 'plain' ? 'plain' : ch.state,
      words: ch.kind === 'plain'
        ? ((ch.key === 'amount' || ch.key === 'contribution') && !/^rm/i.test(String(ch.value)) ? `RM ${ch.value}` : String(ch.value))
        : ch.kind === 'year' ? `admin.scholarship.docsDrawer.${ch.key}` : `admin.scholarship.docsDrawer.fact.${ch.key}`,
    })))
    // The fixture pill is the old web pill; the server serves 'problem' where a fact chip is red (test_doc_chips.py).
    // Pin the helper to that rule, then feed the drawer the pill the server would serve.
    const hasRedChip = c.chips.some((ch) => ch.state === 'red' && ch.kind === 'fact')
    const pill = servedPill(c.chips as DocChipData[])
    expect(pill).toBe(hasRedChip ? 'problem' : c.pill)
    const served = { ...doc, chips: c.chips as DocChipData[], chip_pill: pill }
    if (!CARD_CHIP_DOC_TYPES.includes(doc.doc_type)) expect(drawerPill(served)).toBe(pill)
    // The profile ticks still read the old relationship rules (owner pick s9a = a): they must keep matching the served chips.
    if (RELATIONSHIP.includes(doc.doc_type)) {
      expect(relationshipChips(doc, factStatus).map(({ key, status, state, kind, reason }) => ({ key, status, state, kind, reason })))
        .toEqual(c.chips)
    }
  })

  test('a document with no chips draws the grey Unread pill and no chips (owner pick s9b = a)', () => {
    const bare = { id: 1, doc_type: 'ic' } as unknown as AdminApplicantDocument
    expect(drawerChips(bare)).toEqual([])
    expect(drawerPill(bare)).toBe(NO_CHIPS_PILL)
    expect(NO_CHIPS_PILL).toBe('unread')
    const { container } = render(createElement(ChipLine, { chips: drawerChips(bare), t }))
    expect(container.querySelectorAll('span[data-chip]')).toHaveLength(0)
  })
})
