/**
 * @jest-environment jsdom
 *
 * Chip Fix 4 v2 (owner, 2 Dec 2026): on an offer-letter Name or IC mismatch the student SEES what was read
 * (the printed name and IC), with ONE helper line under the rows. Reworked on the landing base: the card
 * draws ONLY the served chips (B1), so the helper is keyed on the SERVED red Name / IC No chip, never on a
 * web-worked status. Fake values only. The officer drawer is not touched (its own tests stay in docChips.test.tsx).
 */
import { render } from '@testing-library/react'
import type { ApplicantDocument, PathwayCheck } from '@/lib/api'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

import { OfferLetterChecklist } from './checklistsPathway'

const tFor = (file: unknown) => (key: string): string =>
  String(key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown>)?.[k], file) ?? key)

const NAME = 'TEST STUDENT ONE'
const IC = '000000-00-0000'
const HELP_KEY = 'scholarship.docs.offerCheck.action.mismatchHelp'
const STATUS: Record<string, string> = { green: 'verified', amber: 'partial', red: 'not', grey: 'unknown' }

// A served fact chip, shaped as `doc_chips_student._offer_checklist` sends it.
const fact = (key: string, state: string, action = 'none', label = key) => ({
  key, status: STATUS[state], state, student_action: action, reason: state === 'red' ? 'mismatch' : '',
  kind: 'fact', label: `scholarship.docs.offerCheck.${label}`,
})
const nameChip = (state: string) => fact('name', state, state === 'red' ? 'fix_entry' : state === 'amber' ? 'we_check' : 'none')
const icChip = (state: string) => fact('icNo', state, state === 'red' ? 'fix_entry' : state === 'amber' ? 'we_check' : 'none')
const course = fact('pathway', 'green', 'none', 'course')
const typeRed = { ...fact('type', 'red', 'reupload'), reason: 'not_offer_letter' }

const served = (chips: unknown[], read: { name?: string; ic?: string } = {}): ApplicantDocument => ({
  id: 1, doc_type: 'offer_letter', chips,
  pathway_check: { name: read.name ?? '', ic: read.ic ?? '', candidate_name: NAME, candidate_nric: IC, programme: 'Diploma Contoh',
    institution: 'Institut Contoh', issuer: '', offer_date: '', intake: '2026', address: '' } as unknown as PathwayCheck,
} as unknown as ApplicantDocument)

const draw = (d: ApplicantDocument) => render(<OfferLetterChecklist doc={d} t={tFor(en)} />).container
const helpCount = (c: HTMLElement) => c.querySelectorAll('[data-offer-mismatch-help]').length
const fixCount = (c: HTMLElement) => c.querySelectorAll('[data-chip-action="fix_entry"]').length

describe('offer letter Name / IC mismatch on the student screen (served chips)', () => {
  it('a served red Name chip shows the name read, its fix line and the helper', () => {
    const c = draw(served([nameChip('red'), icChip('green'), course], { name: 'match', ic: 'match' }))
    expect(c.textContent).toContain(NAME)
    expect(fixCount(c)).toBe(1)
    expect(helpCount(c)).toBe(1)
  })

  it('a served red IC No chip shows the IC read, its fix line and the helper', () => {
    const c = draw(served([nameChip('green'), icChip('red'), course], { name: 'match', ic: 'match' }))
    expect(c.textContent).toContain(IC)
    expect(fixCount(c)).toBe(1)
    expect(helpCount(c)).toBe(1)
  })

  it('both red: 3 lines (the two fix lines + the helper once, with the owner wording)', () => {
    const c = draw(served([nameChip('red'), icChip('red'), course]))
    expect(c.textContent).toContain(NAME)
    expect(c.textContent).toContain(IC)
    expect(fixCount(c)).toBe(2)
    expect(helpCount(c)).toBe(1)
    expect(c.textContent).toContain('If we read it wrongly, upload a clearer copy. If it is not your letter, upload your own.')
  })

  it.each([['en', en], ['ms', ms], ['ta', ta]])('the helper key has words in %s', (_l, file) => {
    const v = tFor(file)(HELP_KEY)
    expect(v).not.toBe(HELP_KEY)
    expect(v.trim().length).toBeGreaterThan(10)
  })
})

describe('no helper line, and its position', () => {
  it('both green: none (even if pathway_check says mismatch: only served chips count)', () => {
    expect(helpCount(draw(served([nameChip('green'), icChip('green'), course], { name: 'mismatch', ic: 'mismatch' })))).toBe(0)
  })
  it('amber Name / grey IC No: none', () => { expect(helpCount(draw(served([nameChip('amber'), icChip('grey'), course])))).toBe(0) })
  it('a served amber Name chip alone: none', () => { expect(helpCount(draw(served([nameChip('amber')])))).toBe(0) })
  it('nothing served: no rows, no helper (B1: the web never works out a red chip)', () => {
    const c = draw(served([], { name: 'mismatch', ic: 'mismatch' }))
    expect(helpCount(c)).toBe(0)
    expect(fixCount(c)).toBe(0)
  })

  it('red Type plus red IC No: none (the values are hidden by the cap)', () => {
    const c = draw(served([typeRed, icChip('red')]))
    expect(helpCount(c)).toBe(0)
    expect(c.textContent).not.toContain(IC)
  })
  it('amber Type plus red Name: the helper shows', () => {
    const c = draw(served([fact('type', 'amber', 'we_check'), nameChip('red')]))
    expect(helpCount(c)).toBe(1)
    expect(c.textContent).toContain(NAME)
  })
  it('a red Type chip served with a kind other than fact still gives no helper', () => {
    const c = draw(served([{ ...typeRed, kind: 'note' }, nameChip('red')]))
    expect(helpCount(c)).toBe(0)
    expect(c.textContent).not.toContain(NAME)
  })
  it('a red Name row with no candidate_name shows the dash, not an empty value', () => {
    const d = served([nameChip('red')])
    delete (d.pathway_check as unknown as Record<string, unknown>).candidate_name
    const c = draw(d)
    expect(c.textContent).toContain('Name: —')
  })
  it('a red IC No row with no candidate_nric shows the dash, not an empty value', () => {
    const d = served([icChip('red')])
    delete (d.pathway_check as unknown as Record<string, unknown>).candidate_nric
    const c = draw(d)
    expect(c.textContent).toContain('IC No: —')
    expect(helpCount(c)).toBe(1)
  })

  it('red Type alone: none', () => { expect(helpCount(draw(served([typeRed])))).toBe(0) })
  it('red Type plus red Name: none (the cap hides the values)', () => {
    const c = draw(served([typeRed, nameChip('red')]))
    expect(helpCount(c)).toBe(0)
    expect(c.textContent).not.toContain(NAME)
    expect(c.querySelector('[data-chip-action="reupload"]')).not.toBeNull()
  })

  it('with no IC No chip it sits right after the Name row', () => {
    const c = draw(served([nameChip('red'), course]))
    expect(c.querySelector('[data-offer-mismatch-help]')?.previousElementSibling?.textContent).toContain('Name')
  })

  it('sits right after the IC No row and before Course', () => {
    const c = draw(served([nameChip('red'), icChip('red'), course]))
    const text = c.textContent ?? ''
    const help = text.indexOf('If we read it wrongly')
    expect(help).toBeGreaterThan(text.indexOf('IC No:'))
    expect(help).toBeLessThan(text.indexOf('Course:'))
    expect(c.querySelector('[data-offer-mismatch-help]')?.previousElementSibling?.textContent).toContain('IC No')
  })
})
