/**
 * @jest-environment jsdom
 *
 * Document chip standard S1: TODAY's student checklists against the SHARED parity fixture.
 *
 * The api's `doc_chips_student.chips_for` (halatuju_api/apps/scholarship/doc_chips_student.py) is
 * checked against the same `student_cases` by `test_doc_chips_student.py`. This half renders today's
 * student components (checklists.tsx, checklistsPathway.tsx) with a stub `t` that returns the i18n
 * key, and reads every badge off the DOM: its colour, its word, and the row it sits on. No component
 * change in the cases. So the server can only serve what the student sees today, or one side goes red.
 *
 * `checks` below renders the real `DocChecks` dispatch exported from `cards.tsx`; the identity card that
 * has been read takes `ICChecklist`. The lazy
 * higher-results components are not drawn here (the server does not port them either).
 *
 * Chip Sprint 5 Phase C: the four ACADEMIC documents (results slip, higher results, semester result,
 * school-leaving certificate) lost their web fallback rules; the card now draws only the chips the server
 * serves. So for those four the case hands the card the fixture doc PLUS its served `chips` (as the api
 * does), and this test checks the served drawing: every served chip drawn, in served order, with its
 * state, its label and its action line. It stays a real check: a chip dropped, re-ordered, re-coloured,
 * re-worded or given the wrong action still goes red. The other documents still get no chips here.
 */
import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import type { ApplicantDocument } from '@/lib/api'
import { readApi } from '@/test/apiSource'
import { ICChecklist } from '../checklists'
import { DocChecks } from '../cards'

type Chip = { key: string; status: string; state: string; student_action: string; kind: string; label: string; value?: string }
type Case = { name: string; doc: Record<string, unknown>; chips: Chip[] }

const RELATIONSHIP = ['birth_certificate', 'guardianship_letter', 'offer_letter']
const ACADEMIC = ['results_slip', 'higher_results', 'semester_result', 'school_leaving_cert']

/** The doc as the card gets it: an academic one carries its served chips (Phase C), the rest do not. */
function served(c: Case): ApplicantDocument {
  const d = c.doc as unknown as ApplicantDocument
  return (ACADEMIC.includes(d.doc_type) ? { ...d, chips: c.chips } : d) as ApplicantDocument
}

const t = (key: string) => key

/** The REAL dispatch from `cards.tsx` (not a copy): a read IC card gets `ICChecklist`; the lazy higher
 *  results are left out (`lazyHigher={false}`), as the server does not port them either. */
function checks(d: ApplicantDocument): ReactNode {
  if (d.doc_type === 'ic' && d.vision_run_at) return <ICChecklist doc={d} t={t} />
  return <DocChecks doc={d} t={t} token={null} lazyHigher={false} />
}

const STATUS: Record<string, string> = { green: 'verified', amber: 'partial', red: 'not', grey: 'unknown' }

function stateOf(el: Element): string {
  const c = el.className
  if (/text-positive-(700|800)/.test(c)) return 'green'
  if (/text-caution-(700|800)/.test(c)) return 'amber'
  if (/text-critical-700/.test(c)) return 'red'
  if (/text-ground-(500|600|700)/.test(c)) return 'grey'
  throw new Error(`student chip parity: unknown badge colour ${c}`)
}

function rowKey(badge: Element): string {
  const label = badge.parentElement?.querySelector('span.font-medium')?.textContent ?? ''
  const k = label.replace(/:\s*$/, '').replace(/\s*\(.*$/, '').split('.').pop() ?? ''
  return k === 'course' ? 'pathway' : k   // the offer's Pathway chip is labelled "Course" for the student
}

/** The action line a bill chip's row draws (`data-chip-action`), 'none' when the row has none. */
function actionOf(badge: Element): string {
  return badge.closest('div[class*="py-1.5"]')?.parentElement?.querySelector('[data-chip-action]')?.getAttribute('data-chip-action') ?? 'none'
}

/** Chip S7: the ONE fact chip that may carry a value (the offer's Reporting date read); any other must not. */
const VALUE_ON_FACT = 'reportingDate'

/** The value drawn on a fact chip's row, read off the DOM: only for the Reporting date chip, and only when one is drawn. */
function factValue(badge: Element, key: string): { value?: string } {
  if (key !== VALUE_ON_FACT) return {}
  const v = badge.parentElement?.querySelector('span.break-words')?.textContent ?? ''
  return v && v !== '—' ? { value: v } : {}
}

/** Every badge, in screen order, as the server's chip shape. */
function drawn(container: HTMLElement): Chip[] {
  const out: Chip[] = []
  container.querySelectorAll('span[data-chip], span.inline-flex.ring-1, p.text-caution-800').forEach((el) => {
    const state = el.getAttribute('data-chip') ?? stateOf(el)
    if (el.tagName === 'P') {
      out.push({ key: 'genuineness', status: STATUS[state], state, student_action: 'none', kind: 'note', label: el.textContent ?? '' })
    } else if (!el.hasAttribute('data-chip')) {            // SupportingDocChip: icon, then words
      const label = el.lastElementChild?.textContent ?? ''
      const key = label.startsWith('scholarship.docs.assist.') ? 'assist' : 'match'
      out.push({ key, status: STATUS[state], state, student_action: 'none', kind: 'fact', label })
    } else {
      const key = rowKey(el)
      out.push({ key, status: STATUS[state], state, student_action: actionOf(el), kind: 'fact',
        label: (el.textContent ?? '').replace(/^[✓!✕]/, ''), ...factValue(el, key) })
    }
  })
  return out
}

const cases: Case[] = JSON.parse(readApi('apps/scholarship/tests/fixtures/doc_chip_parity.json')).student_cases

describe("student chip parity (today's student checklists vs the shared fixture)", () => {
  test('the fixture is big enough to mean something', () => {
    expect(cases.length).toBeGreaterThanOrEqual(50)
  })

  test('only the Reporting date fact chip carries a value', () => {
    const withValue = cases.flatMap((c) => c.chips.filter((x) => x.kind === 'fact' && x.value !== undefined).map((x) => x.key))
    expect(withValue.length).toBeGreaterThan(0)
    expect([...new Set(withValue)]).toEqual([VALUE_ON_FACT])
  })

  test.each(cases.map((c) => [c.name, c] as const))('%s', (_name, c) => {
    const { container } = render(<>{checks(served(c))}</>)
    // Chip S6: the birth certificate and the guardianship letter are drawn BOTH ways, from the fallback rules
    // (no chips on the payload, above) and from the served chips (below); the two must agree with the server.
    if (RELATIONSHIP.includes((c.doc as { doc_type: string }).doc_type)) {
      const servedToo = render(<>{checks({ ...(c.doc as unknown as ApplicantDocument), chips: c.chips } as ApplicantDocument)}</>)
      expect(drawn(servedToo.container)).toEqual(c.chips.filter((x) => x.kind !== 'plain'))
    }
    // The approved look draws a plain copied value as the value only (no "from the document" tag), so the
    // plain chips are not drawn: every OTHER served chip is, in the same order, state and word.
    expect(drawn(container)).toEqual(c.chips.filter((x) => x.kind !== 'plain'))
    // ...but the value of every served plain chip is on the screen (the fallback reads the same value).
    for (const x of c.chips.filter((y) => y.kind === 'plain' && y.value)) expect(container.textContent).toContain(x.value)
  })
})
