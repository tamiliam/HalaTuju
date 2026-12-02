/**
 * Chip Sprint 3 (owner 2026-11-28): the salary slip, EPF statement and support-document chips.
 *
 * These are the web FALLBACK for a payload with no served `chips` (an old cache, a server that has not
 * shipped). The rules are the server's (`doc_chips._income_proof` / `_support_doc` and
 * `doc_chips_student._income_proof_checklist`); the shared parity fixture keeps them in step. The
 * fallback is deleted with the others in Sprint 9. The student chips are in `incomeStudentChips.ts` and
 * the officer reason words in the drawer's `docChipRow.tsx`, so neither screen reaches the other's keys.
 *
 * Officer and student see Type, Name, IC No, then the slip's Date. The amount (slip) and contribution
 * (EPF) are plain values; the EPF statement date is a plain value too, because the engine never checks
 * it. A wrong type caps Name and IC No red and drops the values. The Date is never red.
 */
import type { ChipState, DocChipData } from '@/lib/docChips'

export type Status = DocChipData['status']
type Fact = { key: string; status: Status }
export type FactStatusFn = (s: string | undefined | null) => Status
type Point = { key: string; value: string }
export type IncomeCheck = {
  name_status?: string; display_name_status?: string | null; nric_status?: string; display_nric_status?: string | null
  nric?: string; points?: Point[] | unknown
}
type IncomeDoc = {
  doc_type: string; chips?: DocChipData[]; figure_refused?: unknown; uploaded_at?: unknown
  authenticity?: { status?: string } | null; vision_fields?: { student_verdict?: string } | null
  income_proof_check?: IncomeCheck | null; support_doc_check?: { read_status?: string; amount?: string } | null
}

/** The engine's own limit (`income_engine.freshness._INCOME_DOC_CURRENT_MONTHS`). The server reads it
 *  from the engine; this fallback copy must move with it (the server's tests guard the words). */
export const INCOME_DOC_CURRENT_MONTHS = 3

/** Month names in the engine's search order, and the month each means (`mac`/`mar`, `ogo`/`aug`, ...). */
const MONTH_NAMES = 'jan feb mac mar apr apl mei may jun jul ogo aug sep okt oct nov dis dec'.split(' ')
const MONTH_NUMS = [1, 2, 3, 3, 4, 4, 5, 5, 6, 7, 8, 8, 9, 10, 10, 11, 12, 12]

/** `income_engine.utilities._parse_billing_month`, line for line: [year, month] or null. */
export function parseBillingMonth(period: unknown): [number, number] | null {
  if (typeof period !== 'string' || !period) return null
  const t = period.toLowerCase()
  const ym = t.match(/(20\d{2})/)
  let year = ym ? Number(ym[1]) : 0
  let month = MONTH_NUMS[MONTH_NAMES.findIndex((name) => t.includes(name))] ?? 0
  if (!month) {
    const a = t.match(/\b(\d{1,2})[/\-.](20\d{2})\b/)
    const b = a ? null : t.match(/\b(20\d{2})[/\-.](\d{1,2})\b/)
    if (a) { month = Number(a[1]); year = Number(a[2]) } else if (b) { year = Number(b[1]); month = Number(b[2]) }
  }
  return year && month && month >= 1 && month <= 12 ? [year, month] : null
}

/** TD-806 (`doc_chips.SLIP_FUTURE_MONTHS`): a pay period more than this many months after the upload
 *  month reads amber, reason 'future'. */
export const SLIP_FUTURE_MONTHS = 1

/** [year, month] of the served `uploaded_at` (`doc_chips._upload_month`), or null when missing or junk. */
function uploadMonth(uploaded: unknown): [number, number] | null {
  const m = typeof uploaded === 'string' ? uploaded.match(/^(\d{4})-(\d{2})/) : null
  return m && Number(m[2]) >= 1 && Number(m[2]) <= 12 ? [Number(m[1]), Number(m[2])] : null
}

/** The slip's Date: green within the engine's limit, amber older, amber when not shown, amber 'future'
 *  when the period is more than a month after the upload (TD-806; no upload stamp = age alone). Never red. */
export function slipDateStatus(period: unknown, today: Date = new Date(), uploaded?: unknown): [Status, string] {
  const ym = parseBillingMonth(period)
  if (!ym) return ['partial', 'unknown']
  const up = uploadMonth(uploaded)
  if (up && (ym[0] - up[0]) * 12 + (ym[1] - up[1]) > SLIP_FUTURE_MONTHS) return ['partial', 'future']
  const age = (today.getFullYear() - ym[0]) * 12 + (today.getMonth() + 1 - ym[1])
  return age <= INCOME_DOC_CURRENT_MONTHS ? ['verified', 'current'] : ['partial', 'older']
}

/** The first served point value (trimmed) under any of `keys`, or ''. */
export function incomePoint(c: IncomeCheck, ...keys: string[]): string {
  const points = Array.isArray(c.points) ? (c.points as Point[]) : []
  for (const k of keys) {
    for (const p of points) {
      const v = typeof p?.value === 'string' ? p.value.trim() : ''
      if (p?.key === k && v) return v
    }
  }
  return ''
}

const INCOME_VALUE: Record<string, [string, string[]]> = {
  salary_slip: ['amount', ['amount', 'gross_income', 'net_income']],
  epf: ['contribution', ['avgContribution']],
}

/** The IC No chip's [status, reason], or null for no chip. */
function incomeIcStatus(doc: IncomeDoc, c: IncomeCheck, cap: boolean, fs: FactStatusFn): [Status, string] | null {
  const nr = c.display_nric_status ?? c.nric_status
  if (typeof c.nric === 'string' && c.nric.trim()) return [fs(nr), String(nr ?? '')]
  const verdict = doc.vision_fields?.student_verdict || ''
  if (!cap && (verdict === 'unreadable' || verdict === 'wrong_doc')) return ['partial', verdict]
  return null
}

/** The officer's income fact chips (Type, Name, IC No, the slip's Date, an amber refused figure). */
export function incomeFacts(doc: IncomeDoc, gf: Fact | null, cap: boolean, fs: FactStatusFn): Fact[] {
  const tf: Fact[] = gf ? [{ ...gf, key: 'type' }] : []
  const c = doc.income_proof_check
  if (!c) return tf
  const capIt = (f: Fact): Fact => (cap ? { key: f.key, status: 'not' } : f)
  const out: Fact[] = [...tf, capIt({ key: 'name', status: fs(c.display_name_status ?? c.name_status) })]
  const ic = incomeIcStatus(doc, c, cap, fs)
  if (ic) out.push(capIt({ key: 'ic_no', status: ic[0] }))
  if (doc.doc_type === 'salary_slip') {
    out.push({ key: 'date', status: slipDateStatus(incomePoint(c, 'period'), undefined, doc.uploaded_at)[0] })
  }
  // `figure_refused` is served on the officer payload only: the same key, amber.
  if (!cap && doc.figure_refused && INCOME_VALUE[doc.doc_type]) out.push({ key: INCOME_VALUE[doc.doc_type][0], status: 'partial' })
  return out
}

/** The support document's fact chip: Evidence green when read, amber when not. */
export function supportFacts(doc: IncomeDoc): Fact[] {
  const c = doc.support_doc_check
  return c ? [{ key: 'evidence', status: c.read_status === 'read' ? 'verified' : 'partial' }] : []
}

export const plain = (key: string, value: string, label?: string): DocChipData => ({
  key, status: 'unknown', state: 'grey', student_action: 'none', reason: 'read', kind: 'plain', value,
  ...(label ? { label } : {}),
})

export const INCOME_DOC_TYPES = ['salary_slip', 'epf', 'income_support_doc']
