/**
 * @jest-environment jsdom
 *
 * Document chip standard, chip S9 B2: the student screens draw ONLY the chips and pill the server serves.
 *
 * The api's `doc_chips_student.chips_for` (halatuju_api/apps/scholarship/doc_chips_student.py) is checked
 * against the same `student_cases` by `test_doc_chips_student.py`. This half hands the real student cards
 * (`DocChecks` from cards.tsx, `ICChecklist` for a read identity card) each fixture document PLUS its served
 * `chips`, as the api does, with a stub `t` that returns the i18n key, and reads every badge off the DOM:
 * its colour, its word, the row it sits on and the action line under it. A chip dropped, re-ordered,
 * re-coloured, re-worded or given the wrong action goes red. There are no web fallback rules any more: a
 * document with no chips draws no chips and no pill (the student card never drew a pill; chip S9 B2).
 */
import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import type { ApplicantDocument } from '@/lib/api'
import { readApi } from '@/test/apiSource'
import { ICChecklist } from '../checklists'
import { DocChecks } from '../cards'

type Chip = { key: string; status: string; state: string; student_action: string; kind: string; label: string; value?: string }
type Case = { name: string; doc: Record<string, unknown>; chips: Chip[] }

/** The doc as the card gets it from the server: the fixture document plus its served chips. */
function served(c: Case): ApplicantDocument {
  return { ...(c.doc as unknown as ApplicantDocument), chips: c.chips } as ApplicantDocument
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
    } else if (!el.hasAttribute('data-chip')) {            // the served soft chip: icon, then words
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

describe('student screens draw the served chips (the shared parity fixture)', () => {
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
    // The approved look draws a plain copied value as the value only (no "from the document" tag), so the
    // plain chips are not drawn as badges: every OTHER served chip is, in the same order, state, word and action.
    expect(drawn(container)).toEqual(c.chips.filter((x) => x.kind !== 'plain'))
    expect(container.querySelector('[data-pill]')).toBeNull()
    // ...but the value of every served plain chip is on the screen.
    for (const x of c.chips.filter((y) => y.kind === 'plain' && y.value)) expect(container.textContent).toContain(x.value)
  })
})

// The types that have a checklist (the soft chip is drawn only for a document with none).
const CHECKLIST_TYPES = ['offer_letter', 'parent_ic', 'salary_slip', 'epf', 'str', 'water_bill', 'electricity_bill', 'birth_certificate', 'guardianship_letter']

describe('a student document with no served chips draws no chips and no pill', () => {
  const noChips = cases.filter((c) => c.chips.length > 0 && CHECKLIST_TYPES.includes(c.doc.doc_type as string))
    .map((c) => [c.name, c] as const)

  test('the no-chips check has checklist cases to run on', () => {
    expect(noChips.length).toBeGreaterThanOrEqual(20)
  })

  test.each(noChips)('%s: nothing drawn, no status, no pill', (_name, c) => {
    const doc = { ...(c.doc as unknown as ApplicantDocument), chips: [] } as ApplicantDocument
    const { container } = render(<>{checks(doc)}</>)
    expect(drawn(container)).toEqual([])
    expect(container.querySelectorAll('[data-chip-action]')).toHaveLength(0)
    expect(container.querySelectorAll('[data-pill]')).toHaveLength(0)
  })

  test('a checklist type with a vision verdict but no served chips still draws nothing', () => {
    const doc = { id: 1, doc_type: 'water_bill', chips: [], vision_name_match: 'found', vision_fields: { student_verdict: 'ok' } } as unknown as ApplicantDocument
    const { container } = render(<>{checks(doc)}</>)
    expect(drawn(container)).toEqual([])
  })

  test('an old payload with no chips key at all is the same', () => {
    const { container } = render(<>{checks({ id: 1, doc_type: 'str', str_check: { name: 'SAMPLE' } } as unknown as ApplicantDocument)}</>)
    expect(drawn(container)).toEqual([])
    expect(container.querySelectorAll('[data-chip-action]')).toHaveLength(0)
    expect(container.querySelector('[data-pill]')).toBeNull()
  })
})

// Finish 5 round 2 (B2, parked, TD-856): a second read IC (doc_type ic, not drawn by ICChecklist) keeps its
// web-computed soft chip and the genuineness note, as before Finish 5. Other types with no checklist draw only served chips.
describe('a second read identity card keeps the parked web chip and note', () => {
  const ic = { id: 1, doc_type: 'ic', chips: [], vision_name_match: 'not_found', authenticity: { status: 'suspect', doc_seen: 'ic' } } as unknown as ApplicantDocument
  test('the chip and the note are drawn though the server sent nothing', () => {
    const { container } = render(<DocChecks doc={ic} t={t} token={null} lazyHigher={false} />)
    expect(container.textContent).toContain('scholarship.docs.match.name-missing')
    expect(container.textContent).toContain('scholarship.docs.genuineness')
  })
  test('another type with no chips served draws nothing', () => {
    const { container } = render(<DocChecks doc={{ ...ic, doc_type: 'other' } as ApplicantDocument} t={t} token={null} lazyHigher={false} />)
    expect(container.textContent).toBe('')
  })
})
