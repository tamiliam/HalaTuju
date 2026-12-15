/**
 * The apply form's submit body. Split from `lib/scholarship.ts` (audit fix 2.1c, page weight): only the
 * submit handler calls it, so the page now loads it with `import()` at the moment of sending, not in the
 * first load of /scholarship/apply.
 */
import { chosenProgrammeToApi, toIntOrNull, type ApplyFormState, type TopChoice } from './scholarship'

export interface ApplicationPayload {
  // About Me + My Family profile fields (write-only; synced to the profile
  // server-side). NRIC is NOT here — it goes through the claim path on submit.
  name: string
  school: string
  pre_u_studied_at: string   // synced to the profile only (never the pathway fields)
  preferred_state: string
  contact_phone: string
  preferred_call_language: string
  referral_source: string
  guardians: { name: string; phone: string }[]
  household_income: number | null
  household_size: number | null
  receives_str: boolean
  intends_tertiary_2026: boolean
  consent_to_contact: boolean
  // My Plans + My Support (Sprint 10; Plans redesign adds certainty + chosen pathway)
  pathway_certainty: string
  chosen_pathway: string
  chosen_programme: Record<string, unknown>
  pre_u_track: string
  pre_u_institution: string
  uncertainty_reasons: string[]
  uncertainty_note: string
  pathways_considered: string[]
  top_choices: { rank: number; course_id: string; course_name: string; institution: string }[]
  upu_status: string
  field_of_study: string
  other_scholarships: string[]
  other_scholarships_text: string
  help_university: string
  help_scholarship: string
  anything_else: string
  declaration_name: string   // typed signature; declared_at is stamped server-side
  form_data: Record<string, unknown>
}

export function buildApplicationPayload(form: ApplyFormState): ApplicationPayload {
  // Academic fields are intentionally absent — the backend reads them from the
  // profile. The About Me + My Family fields are synced to the profile
  // server-side. NRIC is committed separately via the validated claim path.
  // Conflict policy for shared profile fields (preferred_state, contact_phone,
  // referral_source, name, school): last write wins. Apply submit overwrites
  // any value the student set earlier via /profile or /onboarding/profile.
  const guardians = form.parentName.trim() || form.parentPhone.trim()
    ? [{ name: form.parentName.trim(), phone: form.parentPhone.trim() }]
    : []
  return {
    name: form.name.trim(),
    school: form.school.trim(),
    pre_u_studied_at: form.preUStudiedAt.trim(),
    preferred_state: form.homeState,
    contact_phone: form.phone.trim(),
    preferred_call_language: form.callLanguage,
    referral_source: form.referringOrg,
    guardians,
    household_income: toIntOrNull(form.householdIncome),
    household_size: toIntOrNull(form.householdSize),
    receives_str: form.receivesStr,
    intends_tertiary_2026: form.intendsTertiary2026,
    consent_to_contact: form.consentToContact,
    // My Plans + My Support — rank is derived from the top-3 selection order.
    pathway_certainty: form.pathwayCertainty,
    chosen_pathway: form.chosenPathway,
    chosen_programme: chosenProgrammeToApi(form.chosenProgramme),
    pre_u_track: form.preUTrack,
    pre_u_institution: form.preUInstitution,
    uncertainty_reasons: form.uncertaintyReasons,
    uncertainty_note: form.uncertaintyNote.trim(),
    pathways_considered: form.pathwaysConsidered,
    // Drop empty slots; rank by surviving order (1st/2nd/3rd).
    top_choices: form.topChoices
      .filter((c): c is TopChoice => !!c && !!c.courseId)
      .map((c, i) => ({
        rank: i + 1, course_id: c.courseId, course_name: c.courseName, institution: c.institution,
      })),
    upu_status: form.upuStatus,
    field_of_study: form.fieldOfStudy,
    other_scholarships: form.otherScholarships,
    other_scholarships_text: form.otherScholarshipsText.trim(),
    help_university: form.helpUniversity,
    help_scholarship: form.helpScholarship,
    anything_else: form.anythingElse.trim(),
    declaration_name: form.declarationName.trim(),
    form_data: {},
  }
}
