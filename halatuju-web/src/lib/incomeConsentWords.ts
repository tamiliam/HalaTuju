/**
 * Request #90 P2f2d1c: the student's words for a red Income card at the sign step.
 *
 * The API sends the card code (`income_unverifiable`, `income_rule_not_met`) and, beside it, `income_reasons`
 * (`income_gate._reasons`): codes and the earner only. The words here are fixed sentences: no points, no money
 * figure and no limit figure ever reach a student, so nothing from a reason but its code, member and document
 * type is read. An unknown code or reason falls back to a general sentence, never an empty line or a raw key.
 * Pure (no React); every sentence is a key under `documentsTab.consentBlocker`.
 */
import { tOr } from '@/lib/i18n'
import type { IncomeReason } from '@/lib/api/documents'

type TFn = (key: string, params?: Record<string, string>) => string

const MEMBER = 'scholarship.docs.income.wizard.member'
const CARD_CODES = new Set(['income_unverifiable', 'income_rule_not_met'])

/** True for the two Income card codes this module words (the rest keep their own consent lines). */
export function isIncomeCardCode(raw: string): boolean {
  return CARD_CODES.has((raw || '').split(':')[0])
}

function reasonLine(r: IncomeReason, t: TFn, ns: string): string {
  const general = t(`${ns}.income_reason_generic`)
  if (!r || typeof r.code !== 'string') return general
  if (r.code === 'income_amount_unreadable') {
    const member = r.member ? tOr(t, `${MEMBER}.${r.member}`, t(`${ns}.income_member_fallback`)) : t(`${ns}.income_member_fallback`)
    return tOr(t, `${ns}.reason_${r.code}`, general, { member })
  }
  return tOr(t, `${ns}.reason_${r.code}`, general)
}

/** The lines (one `<li>` each) for an Income card code: one per reason, else the code's own sentence. */
export function incomeBlockerLines(raw: string, reasons: IncomeReason[] | null | undefined, t: TFn, ns: string): string[] {
  const code = (raw || '').split(':')[0]
  const lines: string[] = []
  for (const r of Array.isArray(reasons) ? reasons : []) {
    const line = reasonLine(r, t, ns)
    if (!lines.includes(line)) lines.push(line)
  }
  if (lines.length === 0) lines.push(t(`${ns}.${code}`))
  return lines
}
