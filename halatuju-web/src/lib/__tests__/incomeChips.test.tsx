/**
 * @jest-environment jsdom
 */
/**
 * Chip Sprint 3 (owner 2026-11-28): the salary slip, EPF and support-document chips.
 * - `close` reads amber in factStatus;
 * - every income reason word exists in en, ms and ta, and carries no B40;
 * - the drawer draws the SERVED chips (Chip Sprint 9 B1: it has no fallback rules left), and the plain values;
 * - the slip's Date follows the engine's limit and is never red;
 * - every student action line has words (the chips themselves are served: student-chip-parity). All values are invented.
 */
import { render } from '@testing-library/react'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'
import type { AdminApplicantDocument } from '@/lib/admin-api'
import { factStatus } from '@/lib/cockpitDocFacts'
import { INCOME_DOC_CURRENT_MONTHS, parseBillingMonth, slipDateStatus } from '@/lib/incomeChecks'
import { incomeActionKey } from '@/lib/incomeStudentChips'
import { IncomeProofChecklist } from '@/components/ScholarshipDocuments/checklists'
import type { ApplicantDocument } from '@/lib/api'
import type { DocChipData } from '@/lib/docChips'
import { INCOME_REASON_WORDS, reasonWordsFor, REASON_WORDS } from '@/lib/reasonWords'
import {
  ChipLine,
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

describe('close', () => {
  test('factStatus reads close amber', () => {
    expect(factStatus('close')).toBe('partial')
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
  const served = [
    { key: 'name', status: 'verified', state: 'green', student_action: 'none', reason: '', kind: 'fact' },
    { key: 'date', status: 'verified', state: 'green', student_action: 'none', reason: '', kind: 'fact' },
    { key: 'amount', status: 'unknown', state: 'grey', student_action: 'none', reason: 'read', kind: 'plain', value: '1500' },
  ] as DocChipData[]

  test('slip: Name, Date, then the amount as a plain value', () => {
    const { container } = render(<ChipLine chips={served} t={t} />)
    const chips = [...container.querySelectorAll('[data-chip]')]
    expect(chips.map((c) => c.getAttribute('data-chip'))).toEqual(['green', 'green', 'plain'])
    expect(chips[2].textContent).toBe('RM 1500')
  })

  test('a value that already says RM is not prefixed twice', () => {
    const { container } = render(<ChipLine chips={[{ ...served[2], value: 'RM 1,800.00' }]} t={t} />)
    expect(container.querySelector('[data-chip="plain"]')!.textContent).toBe('RM 1,800.00')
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
  test('TD-806: more than a month after the upload is amber future; no upload stamp = age alone', () => {
    const up = '2030-06-10T09:00:00+08:00'
    expect(slipDateStatus('Ogo 2030', today, up)).toEqual(['partial', 'future'])
    expect(slipDateStatus('Okt 2099', today, up)).toEqual(['partial', 'future'])
    expect(slipDateStatus('Jul 2030', today, up)).toEqual(['verified', 'current'])
    expect(slipDateStatus('Feb 2031', today, '2030-12-01')).toEqual(['partial', 'future'])
    expect(slipDateStatus('Jan 2001', today, up)).toEqual(['partial', 'older'])
    for (const u of [undefined, null, '', 'yesterday', 20300610, '2030-13-01']) {
      expect(slipDateStatus('Okt 2099', today, u)).toEqual(['verified', 'current'])
    }
    // The student screen draws the served future-date chip (amber, we-check line); the server rule is
    // pinned by the Python student chip tests (`slip_date_status`, reason 'future').
    const d = { id: 3, doc_type: 'salary_slip', uploaded_at: up, income_proof_check: { name_status: 'match', nric_status: 'no_ref',
      points: [{ key: 'period', value: 'Okt 2099' }] },
      chips: [{ key: 'date', status: 'partial', state: 'amber', student_action: 'we_check', reason: 'future', kind: 'fact',
        label: 'scholarship.docs.incomeProofCheck.date' }] }
    const { container } = render(<IncomeProofChecklist doc={d as unknown as ApplicantDocument} t={t} />)
    expect(container.querySelector('[data-chip="amber"]')).not.toBeNull()
    expect(container.querySelector('[data-chip-action="we_check"]')).not.toBeNull()
  })
  test('the month parser follows the engine', () => {
    expect(parseBillingMonth('Okt 2026')).toEqual([2026, 10])
    expect(parseBillingMonth('5/2026')).toEqual([2026, 5])
    expect(parseBillingMonth('2026.11')).toEqual([2026, 11])
    expect(parseBillingMonth('2026')).toBeNull()
  })
})

describe('the student action table', () => {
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
    const stated = [{ key: 'statementDate', status: 'unknown', state: 'grey', student_action: 'none', reason: 'read', kind: 'plain', value: '31/12/2001' }] as DocChipData[]
    const { container } = render(<ChipLine chips={stated} t={t} />)
    const hidden = container.querySelector('.sr-only')
    expect(hidden?.textContent).toContain('admin.scholarship.docsDrawer.fact.statementDate')
  })
})
