/**
 * @jest-environment jsdom
 *
 * Chip Sprint 4 (owner 2026-11-29): the STR chips. Name, IC No, Status and Year carry the field name
 * only (colour and symbol carry the state), on both screens. Status: approved green, a clear "no"
 * red, unreadable amber, another year's page grey (the engine says it claims no approval). Year:
 * dated this year green, anything else read amber, never red. A wrong type caps Name, IC No and
 * Status red; the Year keeps its own colour. `t` echoes its key. All values are invented.
 */
import { render } from '@testing-library/react'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'
import { StrChecklist } from './checklists'
import type { ApplicantDocument, StrCheck } from '@/lib/api'
import type { AdminApplicantDocument } from '@/lib/admin-api'
import type { DocChipData } from '@/lib/docChips'
import { factStatus, strFact } from '@/lib/cockpitDocFacts'
import { STR_REASON_WORDS, reasonWordsFor } from '@/lib/reasonWords'

const t = (key: string) => key
const lookup = (m: unknown, key: string): unknown =>
  key.split('.').reduce<unknown>((o, k) => (o && typeof o === 'object' ? (o as Record<string, unknown>)[k] : undefined), m)

function strDoc(current_status: StrCheck['current_status'], extra: Partial<StrCheck> = {}, auth?: string): ApplicantDocument {
  const str_check = {
    name: 'SAMPLE EARNER', nric: '000000000000', status: 'Lulus', year: '2099', member: 'father',
    name_status: 'match', nric_status: 'match', current_status, ic_present: true, ...extra,
  }
  return { id: 1, doc_type: 'str', str_check, authenticity: auth ? { status: auth, reason: '' } : null } as unknown as ApplicantDocument
}
const STATUS: Record<string, DocChipData['status']> = { green: 'verified', amber: 'partial', red: 'not', grey: 'unknown' }
const chip = (key: string, state: string, student_action: string, reason = ''): DocChipData => ({
  key, state: state as DocChipData['state'], status: STATUS[state], student_action, reason, kind: 'fact', label: `scholarship.docs.strCheck.${key}`,
})
const officer = (d: ApplicantDocument) => drawerChips(d as unknown as AdminApplicantDocument).map((c) => `${c.key}:${c.state}`)

describe('the STR chips, both screens', () => {
  test('approved and dated this year: all green', () => {
    expect(officer(strDoc('current'))).toEqual(['recipient:green', 'ic_no:green', 'status:green', 'current:green'])
  })

  test('approved with no date: Year amber, asks for this year\'s dated page', () => {
    expect(officer(strDoc('unconfirmed')).slice(2)).toEqual(['status:green', 'current:amber'])
  })

  test('another year\'s page: Status grey, Year amber, never red', () => {
    for (const w of ['stale', 'future'] as const) {
      expect(officer(strDoc(w)).slice(2)).toEqual(['status:grey', 'current:amber'])
    }
  })

  test('not an approval: Status red (show a payslip instead), Year grey', () => {
    for (const w of ['rejected', 'not_approved', 'wrong_type'] as const) {
      expect(officer(strDoc(w)).slice(2)).toEqual(['status:red', 'current:grey'])
    }
  })

  test('unreadable: Status and Year amber on both screens, re-upload', () => {
    expect(officer(strDoc('unreadable')).slice(2)).toEqual(['status:amber', 'current:amber'])
  })

  test('a real MySTR page with no approval gets no Type chip; Name and IC No stay matched', () => {
    expect(officer(strDoc('wrong_type', {}, 'genuine'))).toEqual(['recipient:green', 'ic_no:green', 'status:red', 'current:grey'])
  })

  test('a wrong type caps Name, IC No and Status red; the Year keeps its colour', () => {
    expect(officer(strDoc('current', {}, 'not_str'))).toEqual(['type:red', 'recipient:red', 'ic_no:red', 'status:red', 'current:green'])
  })

  test('no number read: no IC No chip', () => {
    expect(officer(strDoc('current', { nric: '' })).map((c) => c.split(':')[0])).toEqual(['recipient', 'status', 'current'])
  })

})

describe('the student STR checklist', () => {
  test('field names only, an action line under each amber / red chip, values kept', () => {
    const doc = { ...strDoc('not_approved', { status: 'Permohonan Diterima' }), chips: [
      chip('status', 'red', 'add_doc'), chip('year', 'grey', 'none')] } as ApplicantDocument
    const { container } = render(<StrChecklist doc={doc} t={t} />)
    const lines = [...container.querySelectorAll('[data-chip-action]')].map((e) => e.textContent)
    expect(lines).toEqual(['scholarship.docs.strCheck.action.salary'])
    expect(container.textContent).toContain('Permohonan Diterima')
    expect(container.textContent).not.toContain('strCheck.not_approved')
  })

  test('a wrong type shows no values and asks for the MySTR page', () => {
    const doc = { ...strDoc('current', {}, 'not_str'), chips: [
      chip('type', 'red', 'reupload', 'not_str'), chip('recipient', 'red', 'reupload', 'not_str')] } as ApplicantDocument
    const { container } = render(<StrChecklist doc={doc} t={t} />)
    expect(container.textContent).not.toContain('SAMPLE EARNER')
    expect(container.textContent).toContain('scholarship.docs.strCheck.action.uploadStr')
  })

  test('every STR action line and field name has words in en, ms and ta', () => {
    const keys = ['reupload', 'uploadStr', 'salary', 'thisYear'].map((k) => `scholarship.docs.strCheck.action.${k}`)
      .concat(['type', 'recipient', 'icNo', 'status', 'year'].map((k) => `scholarship.docs.strCheck.${k}`))
    for (const k of keys) for (const m of [en, ms, ta]) expect(typeof lookup(m, k)).toBe('string')
  })
})

describe('the officer STR reason words', () => {
  test.each(Object.entries(STR_REASON_WORDS))('%s has words in en, ms and ta, no B40', (_k, key) => {
    for (const m of [en, ms, ta]) expect(String(lookup(m, key) ?? '').length).toBeGreaterThan(0)
    expect(String(lookup(en, key))).not.toMatch(/B40/)
  })

  test('a reason line for every amber or red STR chip (under a cap, the Type chip carries it)', () => {
    // The server serves the engine word as each chip's reason (the web fallback serves none).
    const words = reasonWordsFor('str')
    for (const w of ['current', 'unconfirmed', 'stale', 'future', 'rejected', 'not_approved', 'wrong_type', 'unreadable', 'unknown']) {
      for (const [key, table] of [['status', 'status'], ['current', 'year']] as const) {
        if (['partial', 'not'].includes(strFact(table, w))) expect([key, w, words[`${key}.${w}`]]).toEqual([key, w, expect.any(String)])
      }
    }
    // The server serves only match / mismatch / no_ref / not_read for the STR Name and IC No.
    for (const key of ['recipient', 'ic_no']) expect(words[`${key}.mismatch`]).toEqual(expect.any(String))
    expect(Object.keys(words).filter((k) => /\.(check|close)/.test(k))).toEqual([])
    expect(words['type.not_str']).toBeDefined()
  })

  test('the two year reasons say what the engine knows (review r1)', () => {
    expect(lookup(en, 'admin.scholarship.docsDrawer.reason.strYearUnreadable')).toBe('Year not confirmed: the status could not be read.')
    expect(lookup(en, 'admin.scholarship.docsDrawer.reason.strYearUnconfirmed')).toBe('Approved, but the page does not prove this year.')
  })

  test('strFact ignores inherited object keys and non-strings (review r1)', () => {
    for (const w of ['constructor', 'toString', '__proto__', 'hasOwnProperty', 7, null, undefined]) {
      expect(strFact('status', w)).toBe('unknown')
      expect(strFact('year', w)).toBe('unknown')
    }
  })

  test('the officer field names read Name and Year', () => {
    expect(lookup(en, 'admin.scholarship.docsDrawer.fact.recipient')).toBe('Name')
    expect(lookup(en, 'admin.scholarship.docsDrawer.fact.current')).toBe('Year')
  })
})
