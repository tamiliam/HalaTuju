/**
 * Chip Sprint 3 (owner 2026-11-28): the line a student reads under an amber / red salary slip or EPF chip.
 * Chip S9 B2: the web fallback rules that used to work the chips out here are deleted; the card draws
 * only the chips the server serves (`doc_chips_student._income_proof_checklist`).
 */
import type { DocChipData } from '@/lib/docChips'

const I = 'scholarship.docs.incomeProofCheck.'

/** The i18n key for a student action line on an income chip. Request #88 Part 1: a red Type chip whose
 *  served reason is `not_salary_slip` says WHY in plain words (any route); the salary route's income box
 *  also points to the cash card (`MemberIncomeGroup`). */
export function incomeActionKey(c: DocChipData): string {
  const a = c.student_action
  if (c.key === 'type' && c.reason === 'not_salary_slip') return 'documentsTab.income.notSalarySlip'
  if (a === 'fix_entry') return `${I}action.${c.key === 'icNo' ? 'fixIc' : 'fixName'}`
  return `${I}action.${a === 'add_doc' ? 'addDoc' : a === 'we_check' ? 'weCheck' : 'reupload'}`
}
