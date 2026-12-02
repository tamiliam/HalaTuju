/**
 * @jest-environment jsdom
 */
/**
 * Chip Sprint 3 (owner 2026-11-28): the salary slip, EPF and support-document chips.
 * - `close` reads amber in factStatus AND in documentPill;
 * - every income reason word exists in en, ms and ta, and carries no B40;
 * - the drawer draws Type, Name, IC No, the slip's Date, then plain values; a wrong type drops them;
 * - the slip's Date follows the engine's limit and is never red;
 * - the student fallback carries the owner's action table. All values are invented.
 */
import { readFileSync } from 'fs'
import { join } from 'path'
import { render } from '@testing-library/react'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'
import type { AdminApplicantDocument } from '@/lib/admin-api'
import { documentPill, factStatus } from '@/lib/cockpitDocFacts'
import { INCOME_DOC_CURRENT_MONTHS, parseBillingMonth, slipDateStatus } from '@/lib/incomeChecks'
import { incomeActionKey, incomeProofChips } from '@/lib/incomeStudentChips'
import { IncomeProofChecklist } from '@/components/ScholarshipDocuments/checklists'
import type { ApplicantDocument } from '@/lib/api'
import { INCOME_REASON_WORDS, reasonWordsFor, REASON_WORDS } from '@/lib/reasonWords'
import {
  ChipLine, drawerChips,
} from '../../app/admin/scholarship/[id]/view/docChipRow'

function lookup(messages: unknown, key: string): unknown {
  return key.split('.').reduce<unknown>((o, k) => (o && typeof o === 'object' ? (o as Record<string, unknown>)[k] : undefined), messages)
}

const t = (key: string) => key

const slip = (o: Record<string, unknown> = {}, auth?: string, extra: Record<string, unknown> = {}) => ({
  id: 1, doc_type: 'salary_slip',
  income_proof_check: { name: 'SAMPLE EARNER', nric: '', name_status: 'match', nric_status: 'no_ref',
    points: [{ key: 'amount', value: '1500' }, { key: 'period', value: '05/2099' }], ...o },
  authenticity: auth ? { status: auth, reason: '' } : null, ...extra,
}) as unknown as AdminApplicantDocument

const epf = (auth?: string) => ({
  id: 2, doc_type: 'epf', authenticity: auth ? { status: auth, reason: '' } : null,
  income_proof_check: { name: 'SAMPLE EARNER', nric: '', name_status: 'match', nric_status: 'no_ref',
    points: [{ key: 'avgContribution', value: '180' }, { key: 'monthsAveraged', value: '6' },
      { key: 'statementDate', value: '31/12/2001' }] },
}) as unknown as AdminApplicantDocument

const shape = (d: AdminApplicantDocument) => drawerChips(d).map((c) => `${c.key}:${c.state}`)

describe('close', () => {
  test('factStatus reads close amber', () => {
    expect(factStatus('close')).toBe('partial')
  })
  test('documentPill reads a close name as check', () => {
    expect(documentPill(slip({ name_status: 'mismatch', display_name_status: 'close' }))).toBe('check')
    expect(documentPill(slip())).toBe('verified')
  })
})

describe('income reason words', () => {
  test.each(Object.entries(INCOME_REASON_WORDS))('%s has words in en, ms and ta', (_k, key) => {
    for (const m of [en, ms, ta]) {
      const v = lookup(m, key)
      expect(typeof v).toBe('string')
      expect((v as string).length).toBeGreaterThan(0)
    }
    expect(String(lookup(en, key))).not.toMatch(/B40/)
  })

  test('the older words carry the engine limit', () => {
    expect(String(lookup(en, INCOME_REASON_WORDS['date.older']))).toContain(String(INCOME_DOC_CURRENT_MONTHS))
  })

  test('only an income document gets the income words', () => {
    expect(reasonWordsFor('salary_slip')['date.unknown']).toBe(INCOME_REASON_WORDS['date.unknown'])
    expect(reasonWordsFor('water_bill')['date.unknown']).toBe(REASON_WORDS['date.unknown'])
    expect(reasonWordsFor('ic')['name.mismatch']).toBeUndefined()
  })

  test('a served refused figure has its reason words (shown in the Checks panel), and the drawer row draws none', () => {
    const chips = [{ key: 'amount', status: 'partial', state: 'amber', student_action: 'none', reason: 'figure_refused', kind: 'fact' }] as never
    expect(reasonWordsFor('salary_slip')['amount.figure_refused']).toContain('incomeAmountMisread')
    const { container } = render(<ChipLine chips={chips} t={t} />)
    expect(container.querySelector('[data-reason-lines]')).toBeNull()
    expect(container.textContent).not.toContain('incomeAmountMisread')
  })
})

describe('the income chip line in the drawer', () => {
  test('slip: Name, Date, then the amount as a plain value', () => {
    const { container } = render(<ChipLine chips={drawerChips(slip())} t={t} />)
    const chips = [...container.querySelectorAll('[data-chip]')]
    expect(chips.map((c) => c.getAttribute('data-chip'))).toEqual(['green', 'green', 'plain'])
    expect(chips[2].textContent).toBe('RM 1500')
    expect(container.textContent).not.toContain('SAMPLE EARNER')
  })

  test('a value that already says RM is not prefixed twice', () => {
    const d = slip({ points: [{ key: 'amount', value: 'RM 1,800.00' }, { key: 'period', value: '05/2099' }] })
    const { container } = render(<ChipLine chips={drawerChips(d)} t={t} />)
    expect(container.querySelector('[data-chip="plain"]')!.textContent).toBe('RM 1,800.00')
  })

  test('EPF: no Date chip; the contribution and the statement date are plain', () => {
    expect(shape(epf())).toEqual(['name:green', 'contribution:grey', 'statementDate:grey'])
    expect(drawerChips(epf()).slice(1).map((c) => c.kind)).toEqual(['plain', 'plain'])
  })

  test('a wrong type caps Name and IC No red and drops the values', () => {
    expect(shape(slip({ nric: '700101010001', nric_status: 'match' }, 'not_salary_slip')))
      .toEqual(['type:red', 'name:red', 'ic_no:red', 'date:green'])
    expect(shape(epf('not_epf'))).toEqual(['type:red', 'name:red'])
  })

  test('IC No: mismatch red, unreadable amber, one key', () => {
    expect(shape(slip({ nric: '700101010001', nric_status: 'mismatch' }))).toContain('ic_no:red')
    expect(shape(slip({}, undefined, { vision_fields: { student_verdict: 'unreadable' } }))).toContain('ic_no:amber')
  })

  test('the support doc: Evidence amber when unread; the amount plain', () => {
    const d = { id: 3, doc_type: 'income_support_doc', support_doc_check: { read_status: 'unread', amount: '650' } } as unknown as AdminApplicantDocument
    expect(shape(d)).toEqual(['evidence:amber', 'amount:grey'])
  })
})

describe('the slip Date', () => {
  const today = new Date(2030, 5, 15)
  test('follows the engine limit and is never red', () => {
    expect(slipDateStatus('06/2030', today)[0]).toBe('verified')
    expect(slipDateStatus('Mac 2030', today)[0]).toBe('verified')
    expect(slipDateStatus('Feb 2030', today)).toEqual(['partial', 'older'])
    expect(slipDateStatus('2030-07', today)[0]).toBe('verified')
    for (const p of ['Jan 2001', '', 'bulan lepas', '13/2030']) expect(slipDateStatus(p, today)[0]).toBe('partial')
  })
  test('the month parser follows the engine', () => {
    expect(parseBillingMonth('Okt 2026')).toEqual([2026, 10])
    expect(parseBillingMonth('5/2026')).toEqual([2026, 5])
    expect(parseBillingMonth('2026.11')).toEqual([2026, 11])
    expect(parseBillingMonth('2026')).toBeNull()
  })
})

describe('the student action table', () => {
  const act = (d: AdminApplicantDocument) =>
    Object.fromEntries(incomeProofChips(d as never, factStatus).map((c) => [c.key, c.student_action]))
  test('the owner table', () => {
    expect(act(slip({ name_status: 'mismatch' })).name).toBe('fix_entry')
    expect(act(slip({ name_status: 'close' })).name).toBe('we_check')
    expect(act(slip({ nric: '7', nric_status: 'mismatch' })).icNo).toBe('fix_entry')
    expect(act(slip({ nric: '7', nric_status: 'check_both' })).icNo).toBe('reupload')
    expect(act(slip({}, 'not_salary_slip')).type).toBe('reupload')
    expect(act(slip({ points: [{ key: 'period', value: 'Jan 2001' }] })).date).toBe('add_doc')
    expect(act(slip({ points: [] })).date).toBe('reupload')
  })
  test('every action line has words in en, ms and ta', () => {
    const keys = ['reupload', 'fix_entry', 'add_doc', 'we_check'].flatMap((a) => ['name', 'icNo'].map((key) =>
      incomeActionKey({ key, student_action: a } as never)))
    for (const k of keys) for (const m of [en, ms, ta]) expect(typeof lookup(m, k)).toBe('string')
  })
})

describe('the student screen with SERVED chips (the production path)', () => {
  const served = (key: string, value: string) => ({
    key, status: 'unknown', state: 'grey', student_action: 'none', reason: '', kind: 'plain', value,
    label: `scholarship.docs.incomeProofCheck.${key}`,
  })
  test('the plain values are drawn, not a dash', () => {
    const doc = {
      id: 5, doc_type: 'salary_slip',
      income_proof_check: { name: 'SAMPLE EARNER', nric: '', name_status: 'match', nric_status: 'no_ref',
        points: [{ key: 'amount', value: 'RM 1500' }, { key: 'period', value: '05/2099' }] },
      chips: [
        { key: 'name', status: 'verified', state: 'green', student_action: 'none', reason: 'match', kind: 'fact',
          label: 'scholarship.docs.incomeProofCheck.name' },
        served('amount', 'RM 1500'), served('gross_income', '1800'),
      ],
    } as unknown as ApplicantDocument
    const { container } = render(<IncomeProofChecklist doc={doc} t={t} />)
    expect(container.textContent).toContain('RM 1500')
    expect(container.textContent).toContain('1800')
  })
  test('the student action line carries the engine limit in every language', () => {
    for (const m of [en, ms, ta]) {
      expect(String(lookup(m, 'scholarship.docs.incomeProofCheck.action.addDoc'))).toContain(String(INCOME_DOC_CURRENT_MONTHS))
    }
  })
})

describe('the officer statement date', () => {
  test('its hidden field name and the IC near-match reason exist in every language', () => {
    for (const m of [en, ms, ta]) {
      expect(typeof lookup(m, 'admin.scholarship.docsDrawer.fact.statementDate')).toBe('string')
      expect(typeof lookup(m, INCOME_REASON_WORDS['ic_no.check_near'])).toBe('string')
    }
    for (const w of ['check', 'check_near', 'check_one', 'check_both']) expect(INCOME_REASON_WORDS[`ic_no.${w}`]).toBeDefined()
  })
  test('the chip line names the field for screen readers only', () => {
    const { container } = render(<ChipLine chips={drawerChips(epf())} t={t} />)
    const hidden = container.querySelector('.sr-only')
    expect(hidden?.textContent).toContain('admin.scholarship.docsDrawer.fact.statementDate')
  })
})

describe('the student fallback against the parity fixture (income cases)', () => {
  type Chip = Record<string, unknown>
  const file = join(__dirname, '..', '..', '..', '..', 'halatuju_api', 'apps', 'scholarship', 'tests', 'fixtures', 'doc_chip_parity.json')
  const cases = (JSON.parse(readFileSync(file, 'utf8')).student_cases as { name: string; doc: Record<string, unknown>; chips: Chip[] }[])
    .filter((c) => c.doc.doc_type === 'salary_slip' || c.doc.doc_type === 'epf')
  const FIELDS = ['key', 'status', 'state', 'student_action', 'kind', 'label', 'value', 'reason']
  // The student payload serves no `reason`, so the fixture has none; every other field is compared.
  const pick = (c: Chip, from: Chip) => Object.fromEntries(FIELDS.filter((k) => k in from).map((k) => [k, c[k]]))

  test('the fixture has income cases', () => {
    expect(cases.length).toBeGreaterThanOrEqual(5)
  })
  test.each(cases.map((c) => [c.name, c] as const))('%s', (_n, c) => {
    const got = incomeProofChips(c.doc as never, factStatus) as unknown as Chip[]
    expect(got).toHaveLength(c.chips.length)
    expect(got.map((g, i) => pick(g, c.chips[i]))).toEqual(c.chips.map((x) => pick(x, x)))
  })
})
