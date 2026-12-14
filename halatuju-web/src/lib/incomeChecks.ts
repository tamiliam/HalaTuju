/**
 * Income helpers: the served-point reader and the engine's date limit. The slip Date rule is the
 * server's (`doc_chips.slip_date_status`); the web copy of it was deleted (TD-910). The officer
 * income fact chips (`incomeFacts`) were deleted in chip Clean 2: the drawer and cards draw the chips the
 * server sends, and no profile tick reads a salary slip or an EPF statement. The student chips are in
 * `incomeStudentChips.ts` and the officer reason words in the drawer's `docChipRow.tsx`.
 */
import type { DocChipData } from '@/lib/docChips'

export type Status = DocChipData['status']
export type FactStatusFn = (s: string | undefined | null) => Status
type Point = { key: string; value: string }
export type IncomeCheck = {
  name_status?: string; display_name_status?: string | null; nric_status?: string; display_nric_status?: string | null
  nric?: string; points?: Point[] | unknown
}
/** The engine's own limit (`income_engine.freshness._INCOME_DOC_CURRENT_MONTHS`). The server reads it
 *  from the engine; this fallback copy must move with it (the server's tests guard the words). */
export const INCOME_DOC_CURRENT_MONTHS = 3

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

export const plain = (key: string, value: string, label?: string): DocChipData => ({
  key, status: 'unknown', state: 'grey', student_action: 'none', reason: 'read', kind: 'plain', value,
  ...(label ? { label } : {}),
})

export const INCOME_DOC_TYPES = ['salary_slip', 'epf', 'income_support_doc']
