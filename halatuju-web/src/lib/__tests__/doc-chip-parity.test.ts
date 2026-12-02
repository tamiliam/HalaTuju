/**
 * @jest-environment jsdom
 *
 * Document chip standard S0: today's officer-drawer chips against the SHARED parity fixture.
 *
 * The api's `doc_chips.chips_for` / `pill_for` (halatuju_api/apps/scholarship/doc_chips.py) is checked
 * against the same file by `test_doc_chips.py`. This half runs TODAY's web: `documentFacts` /
 * `documentPill` (cockpitDocFacts.ts, which calls offerFacts.ts and higherResultsFacts.ts), and the
 * drawer's fallback `drawerChips` (docChipRow.tsx). So the server can only serve what the drawer draws today, or one side
 * goes red. Sprint 1+ moves the screens onto the served chips; this test then retires with them.
 *
 * Chip Sprint 5 Phase C: the four ACADEMIC documents (results slip, higher results, semester result,
 * school-leaving certificate) follow the server's newer academic rules, which the old web fallback does
 * not know (porting them would grow the admin page past its bundle budget; the fallback goes in Sprint 9).
 * So for those four this test checks the SERVED drawing instead: the fixture doc plus its served `chips`
 * and pill go through the drawer's real `ChipLine`, and every chip must come out in served order, with
 * its state and its words (a fact or year label that exists in en.json, or the plain value). The pill is
 * the served one. A chip dropped, re-ordered, re-coloured or left without English words still goes red.
 */
import { createElement } from 'react'
import { render } from '@testing-library/react'
import { documentPill, factStatus } from '@/lib/cockpitDocFacts'
import { relationshipChips } from '@/lib/relationshipChips'
import type { AdminApplicantDocument } from '@/lib/admin-api'
import type { ChipPillWord, DocChipData } from '@/lib/docChips'
import en from '@/messages/en.json'
import { readApi } from '@/test/apiSource'
// The drawer's FALLBACK drawing (today's functions, for a payload with no `chips`): deleted in Sprint 9.
import { ChipLine, drawerChips, drawerPill } from '../../app/admin/scholarship/[id]/view/docChipRow'

type Chip = { key: string; status?: string; state: string; kind: string; value?: string; reason?: string }
type Case = { name: string; doc: Record<string, unknown>; chips: Chip[]; pill: string }
const cases: Case[] = JSON.parse(readApi('apps/scholarship/tests/fixtures/doc_chip_parity.json')).cases
const RELATIONSHIP = ['birth_certificate', 'guardianship_letter']
const ACADEMIC = ['results_slip', 'higher_results', 'semester_result', 'school_leaving_cert']

/** English for a key, or a throw: a served chip with no English words must fail here. */
function t(key: string): string {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  if (typeof v !== 'string') throw new Error(`no en.json words for ${key}`)
  return key
}

/** The chips the drawer draws for a served academic doc, read off the DOM (state + visible words). */
function servedDrawing(c: Case): { state: string; words: string }[] {
  const doc = { ...c.doc, chips: c.chips, chip_pill: c.pill } as unknown as AdminApplicantDocument
  const { container } = render(createElement(ChipLine, { chips: drawerChips(doc), t }))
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
    if (ACADEMIC.includes(doc.doc_type)) {
      expect(servedDrawing(c)).toEqual(c.chips.map((ch) => ({
        state: ch.kind === 'plain' ? 'plain' : ch.state,
        words: ch.kind === 'plain' ? String(ch.value)
          : ch.kind === 'year' ? `admin.scholarship.docsDrawer.${ch.key}` : `admin.scholarship.docsDrawer.fact.${ch.key}`,
      })))
      const served = { ...doc, chips: c.chips as DocChipData[], chip_pill: c.pill as ChipPillWord }
      expect(drawerPill(served)).toBe(c.pill)
      return
    }
    if (RELATIONSHIP.includes(doc.doc_type)) {
      // Chip S6: the fallback (`relationshipChips`) must reproduce the served chips, reasons included; the
      // drawer's own fallback drawing carries no reason, so it is compared on key, status and state.
      expect(relationshipChips(doc, factStatus).map(({ key, status, state, kind, reason }) => ({ key, status, state, kind, reason })))
        .toEqual(c.chips)
      expect(drawerChips(doc).map(({ key, status, state, kind }) => ({ key, status, state, kind })))
        .toEqual(c.chips.map(({ reason: _r, ...rest }) => rest))
      expect(documentPill(doc)).toBe(c.pill)
      return
    }
    if (doc.doc_type === 'offer_letter') {
      // Chip S7: the fallback must reproduce the served offer chips, reasons and copied values included.
      const got = drawerChips(doc).map((x) => ({ key: x.key, ...(x.kind === 'year' ? {} : { status: x.status }), state: x.state,
        kind: x.kind, ...(x.value !== undefined ? { value: String(x.value) } : {}), reason: x.reason }))
      expect(got).toEqual(c.chips.map((ch) => ({ key: ch.key, ...(ch.kind === 'year' ? {} : { status: ch.status }), state: ch.state,
        kind: ch.kind, ...(ch.value !== undefined ? { value: ch.value } : {}), reason: ch.reason })))
      expect(documentPill(doc)).toBe(c.pill)
      return
    }
    const web: Chip[] = drawerChips(doc).map((c) => (c.kind === 'year'
      ? { key: c.key, state: c.state, kind: 'year', value: String(c.value) }
      : c.kind === 'plain'
        ? { key: c.key, status: c.status, state: c.state, kind: 'plain', value: String(c.value) }
        : { key: c.key, status: c.status, state: c.state, kind: 'fact' }))
    // The year chip's status word is the server's own (the web keeps the raw 'current' / 'off').
    const want = c.chips.map((ch) => (ch.kind === 'year' ? { key: ch.key, state: ch.state, kind: ch.kind, value: ch.value } : ch))
    expect(web).toEqual(want)
    expect(documentPill(doc)).toBe(c.pill)   // today's web: no Problem pill (the server's 'problem' is the one change)
  })
})
