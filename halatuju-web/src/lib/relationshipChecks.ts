/**
 * THE OPENED BIRTH CERTIFICATE'S / GUARDIANSHIP LETTER'S "CHECKS" PANEL DATA (chip S6) — the names the
 * document says beside the names the application says.
 *
 * PRESENTING ONLY: built from fields the API already serves on the application detail the cockpit has
 * loaded (no new request, no new rule). Names live here and in the panel, never in the drawer row (owner
 * rule, 2026-11-26). Officer side only. The shape is the academic block's (`AcademicChecks`), so the same
 * block draws it, and it rides in the viewer's lazy chunk with `DocChecksPanel` (no chunk of its own).
 *
 * Child and Ward are read beside the application's name; Mother and Father beside the names the
 * application holds for them; Guardian beside the guardian among the family members. A pair draws when
 * either side has a value, and its blank side reads "Not shown". A red Type chip (a wrong type) drops the
 * document's reads, as the other panels do (TD-817); an unreadable document has none to show.
 */
import type { AdminApplicantDocument, AdminScholarshipDetail } from '@/lib/admin-api'
import type { DocChipData } from '@/lib/docChips'
import type { AcademicChecks, AcademicRow } from '@/lib/academicChecks'

export const RELATIONSHIP_DOC_TYPES = ['birth_certificate', 'guardianship_letter']

const str = (v: unknown) => (typeof v === 'string' ? v.trim() : '')

/** The guardian the application names: a guardian among the family members, else the first guardian listed. */
function appGuardian(app: AdminScholarshipDetail): string {
  const m = (app.other_family_members ?? []).find((x) => x?.role === 'guardian' && str(x?.name))
  return str(m?.name) || str(app.guardians?.[0]?.name)
}

/** `chips` = what the drawer row draws for `d`. */
export function relationshipChecksFor(d: AdminApplicantDocument, app: AdminScholarshipDetail,
  chips: DocChipData[] = d.chips ?? []): AcademicChecks | undefined {
  if (!RELATIONSHIP_DOC_TYPES.includes(d.doc_type)) return undefined
  const capped = chips.some((c) => c.key === 'type' && c.state === 'red')
  const doc = (v: unknown) => (capped ? '' : str(v))
  const groups: AcademicRow[][] = []
  const pair = (field: string, docValue: string, appValue: string) => {
    if (docValue || appValue) {
      groups.push([{ labelKey: 'checks.academic.onDoc', field, value: docValue, chipKey: field },
        { labelKey: 'checks.academic.onApp', field, value: appValue }])
    }
  }
  if (d.doc_type === 'birth_certificate') {
    const c = d.bc_check
    if (!c) return undefined
    pair('child', doc(c.child_name), str(app.name))
    pair('mother', doc(c.mother_name), str(app.mother_name))
    pair('father', doc(c.father_name), str(app.father_name))
  } else {
    const c = d.guardianship_check
    if (!c) return undefined
    pair('guardian', doc(c.guardian_name), appGuardian(app))
    pair('ward', doc(c.ward_name), str(app.name))
  }
  return { docType: d.doc_type, groups }
}
