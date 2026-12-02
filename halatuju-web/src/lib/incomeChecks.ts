/**
 * Income helpers: the served-point reader and the support-document chip. The slip Date rule
 * (`slipDateStatus` and its date helpers) has no screen caller now; it is kept only for its pinned
 * tests (TD-875). The officer
 * income fact chips (`incomeFacts`) were deleted in chip Clean 2: the drawer and cards draw the chips the
 * server sends, and no profile tick reads a salary slip or an EPF statement. The student chips are in
 * `incomeStudentChips.ts` and the officer reason words in the drawer's `docChipRow.tsx`.
 */
import type { DocChipData } from '@/lib/docChips'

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
