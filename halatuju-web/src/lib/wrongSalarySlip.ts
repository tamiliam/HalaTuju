/**
 * Request #88 Part 1 (fix 2): is one earner's salary slip a document the server read as NOT a salary slip?
 *
 * It reads the SERVED student Type chip (reason `not_salary_slip`, built by
 * `doc_chips_student._income_proof_checklist`); it never works the type out here. Only the salary route's
 * income box (`MemberIncomeGroup`) asks it, because that is where the "Paid in cash or works informally?"
 * card lives; the STR route has no cash card (owner 2026-09-20). Display only: no gate reads it.
 */
import type { ApplicantDocument } from '@/lib/api'

/** The served reason on a salary slip's Type chip when the page is not a salary slip. */
export const NOT_SALARY_SLIP = 'not_salary_slip'

export function hasWrongSalarySlip(docs: readonly ApplicantDocument[] | undefined, member: string): boolean {
  return (docs ?? []).some((d) => d.doc_type === 'salary_slip' && (d.household_member || '') === member
    && (d.chips ?? []).some((c) => c.key === 'type' && c.reason === NOT_SALARY_SLIP))
}
