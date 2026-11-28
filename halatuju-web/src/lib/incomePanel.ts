/**
 * THE OPENED INCOME DOCUMENT'S "CHECKS" PANEL DATA (chip Sprint 3, Phase B) — what the salary slip, EPF
 * statement or support document says beside the IC on file.
 *
 * PRESENTING ONLY: built from fields the API already serves on the application detail the cockpit has
 * loaded (no new request, no new rule). Names and IC numbers live here and in the panel, never in the
 * drawer row (owner rule, 2026-11-26). Officer side only.
 */
import type { AdminApplicantDocument, AdminScholarshipDetail } from '@/lib/admin-api'
import { INCOME_DOC_CURRENT_MONTHS, INCOME_DOC_TYPES, incomePoint } from '@/lib/incomeChecks'
import { formatNric } from '@/lib/scholarship'

export interface IncomeValue {
  /** i18n key under admin.scholarship.docsDrawer. */
  labelKey: string
  value: string
}

export interface IncomeChecks {
  docType: string
  docName: string
  /** The name / IC number on the IC on file for the same member; '' when none was read. */
  icName: string
  docNric: string
  icNric: string
  /** A salary slip only: the pay period read, and the engine's limit in months (never hard-coded here). */
  period?: string
  limitMonths?: number
  values: IncomeValue[]
  /** The engine read the amount and refused it (officer-only). */
  figureRefused: boolean
}

const rm = (v: string) => (/^rm/i.test(v) ? v : `RM ${v}`)

/** The live IC read for one earner: the first non-replaced IC whose member matches. */
function memberIc(app: AdminScholarshipDetail, member: string): { name: string; nric: string } {
  if (!member) return { name: '', nric: '' }
  for (const d of app.documents ?? []) {
    if (d.superseded_at || (d.doc_type !== 'parent_ic' && d.doc_type !== 'ic')) continue
    const m = d.income_ic_check?.member || d.resolved_member || d.household_member || ''
    if (m !== member) continue
    const name = (d.income_ic_check?.name || d.vision_name || '').trim()
    const nric = (d.income_ic_check?.nric || d.vision_nric || '').trim()
    if (name || nric) return { name, nric }
  }
  return { name: '', nric: '' }
}

export function incomeChecksFor(d: AdminApplicantDocument, app: AdminScholarshipDetail): IncomeChecks | undefined {
  if (!INCOME_DOC_TYPES.includes(d.doc_type)) return undefined
  const values: IncomeValue[] = []
  const add = (labelKey: string, v: string | undefined, money = false) => {
    const s = (v || '').trim()
    if (s) values.push({ labelKey, value: money ? rm(s) : s })
  }
  if (d.doc_type === 'income_support_doc') {
    const c = d.support_doc_check
    if (!c) return undefined
    add('fact.amount', c.amount, true)
    return { docType: d.doc_type, docName: (c.name || '').trim(),
      icName: memberIc(app, d.resolved_member || d.household_member || '').name,
      docNric: '', icNric: '', values, figureRefused: false }
  }
  const c = d.income_proof_check
  if (!c) return undefined
  const ic = memberIc(app, c.member || d.resolved_member || d.household_member || '')
  const slip = d.doc_type === 'salary_slip'
  const period = incomePoint(c, 'period')
  if (slip) {
    add('fact.amount', incomePoint(c, 'amount', 'gross_income', 'net_income'), true)
    add('fact.period', period)
  } else {
    add('fact.contribution', incomePoint(c, 'avgContribution'), true)
    add('checks.income.monthsAveraged', incomePoint(c, 'monthsAveraged'))
    add('fact.balance', incomePoint(c, 'totalAccumulated'), true)
    add('fact.statementDate', incomePoint(c, 'statementDate'))
    add('fact.address', incomePoint(c, 'address'))
  }
  return {
    docType: d.doc_type, docName: (c.name || '').trim(), icName: ic.name,
    docNric: c.nric ? formatNric(c.nric) : '', icNric: ic.nric ? formatNric(ic.nric) : '',
    ...(slip ? { period, limitMonths: INCOME_DOC_CURRENT_MONTHS } : {}),
    values, figureRefused: !!d.figure_refused,
  }
}
