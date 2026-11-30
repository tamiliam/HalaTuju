/**
 * THE OPENED BIRTH CERTIFICATE'S / GUARDIANSHIP LETTER'S "CHECKS" PANEL DATA (chip S6) — the names the
 * document says, and what each was compared with.
 *
 * PRESENTING ONLY: built from the document's own payload (no new request, no new rule). The engine's
 * reference for each row is NOT in the payload (Mother and Guardian are scored against the IC as read; Father
 * against the patronymic of the student's name; Child and Ward against the student's name), so the second row
 * says what it was compared with in words and shows NO typed value that could disagree with the chip. Names
 * live here and in the panel, never in the drawer row (owner rule, 2026-11-26). Officer side only. The shape
 * is the academic block's (`AcademicChecks`), so the same block draws it, in the viewer's lazy chunk.
 *
 * A red Type chip (a wrong type) drops the document's reads, as the other panels do (TD-817); an unreadable
 * document has none to show. A blank read draws "Not shown".
 */
import type { AdminApplicantDocument } from '@/lib/admin-api'
import type { DocChipData } from '@/lib/docChips'
import type { AcademicChecks, AcademicRow } from '@/lib/academicChecks'

export const RELATIONSHIP_DOC_TYPES = ['birth_certificate', 'guardianship_letter']

const str = (v: unknown) => (typeof v === 'string' ? v.trim() : '')
const IC = 'checks.academic.theIc'
const STUDENT = 'checks.academic.theStudentName'
const STUDENT_IC = 'checks.academic.theStudentNameIc'

/** `chips` = what the drawer row draws for `d`. */
export function relationshipChecksFor(d: AdminApplicantDocument,
  chips: DocChipData[] = d.chips ?? []): AcademicChecks | undefined {
  if (!RELATIONSHIP_DOC_TYPES.includes(d.doc_type)) return undefined
  const capped = chips.some((c) => c.key === 'type' && c.state === 'red')
  const doc = (v: unknown) => (capped ? '' : str(v))
  const groups: AcademicRow[][] = []
  const pair = (field: string, docValue: string, comparedWith: string) => {
    groups.push([{ labelKey: 'checks.academic.onDoc', field, value: docValue, chipKey: field },
      { labelKey: 'checks.academic.comparedWith', field, value: '', valueKey: comparedWith }])
  }
  if (d.doc_type === 'birth_certificate') {
    const c = d.bc_check
    if (!c) return undefined
    pair('child', doc(c.child_name), STUDENT_IC)
    pair('mother', doc(c.mother_name), IC)
    pair('father', doc(c.father_name), STUDENT)
  } else {
    const c = d.guardianship_check
    if (!c) return undefined
    pair('guardian', doc(c.guardian_name), IC)
    pair('ward', doc(c.ward_name), STUDENT)
  }
  return { docType: d.doc_type, groups }
}
