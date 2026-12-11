/**
 * /profile Save payload (Data Safety S2, F16). `buildProfilePayload` is the PUT body the page always
 * built (moved here from `useProfileEditor.ts`, unchanged). `changedPayload` keeps only what this
 * edit changed against the snapshot taken when the section opened, so a tab left open never resends
 * old values over newer ones, and a field the student emptied on purpose is named in `clear_fields`
 * (the server clears it only if it is optional; a required answer is never cleared).
 *
 * The family list and the pathway travel as whole groups when any of their fields changed: the
 * server's copy to an open application, its family-list rules and the programme guard read them
 * together, exactly as before.
 */
import { isMalaysian } from '@/lib/bumiputera'
import { chosenProgrammeToApi } from '@/lib/scholarship'
import { siblingSplitPayload, withMemberNames } from '@/lib/familyRosterSave'
import type { FamilyRosterForm } from '@/components/FamilyRosterFields'
import type { PathwayForm } from '@/components/PathwayPicker'

export interface ProfileValues {
  name: string; gender: string; nationality: string; bumiputera: boolean | null; state: string
  address: string; postalCode: string; city: string; email: string; householdIncome: string
  householdSize: string; colorblind: boolean; disability: boolean; angkaGiliran: string
  school: string; preUStudiedAt: string; contactEmail: string; contactPhone: string
  whatsappOptIn: boolean; family: FamilyRosterForm; pathwayForm: PathwayForm
}

export function buildProfilePayload(
  v: ProfileValues, opts: { nameEditable: boolean; application: boolean },
): Record<string, unknown> {
  const { family, pathwayForm } = v
  return {
    // #67 scope 3: a locked name is held to the IC — not sent, so no other edit is refused over it.
    ...(opts.nameEditable ? { name: v.name } : {}),
    // nric is read-only on PUT — only the claim path can change it.
    ...(v.gender ? { gender: v.gender } : {}),
    nationality: v.nationality,
    // a Foreign student is never Bumiputera: null (the server agrees)
    bumiputera: isMalaysian(v.nationality) ? v.bumiputera : null,
    preferred_state: v.state,
    address: v.address,
    postal_code: v.postalCode,
    city: v.city,
    email: v.email,
    contact_email: v.contactEmail,
    contact_phone: v.contactPhone,
    whatsapp_opt_in: v.whatsappOptIn,
    household_income: v.householdIncome ? parseInt(v.householdIncome, 10) : null,
    household_size: v.householdSize ? parseInt(v.householdSize, 10) : null,
    colorblind: v.colorblind,
    disability: v.disability,
    angka_giliran: v.angkaGiliran,
    school: v.school,
    // Pre-U sprint: sent ONLY from the Application section, so another section's save never
    // writes the shown STPM prefill (TD-734) the student has not confirmed.
    ...(opts.application ? { pre_u_studied_at: v.preUStudiedAt.trim() } : {}),
    // Structured family roster (the backend copies it onto an open application).
    father_name: family.fatherName.trim(),
    father_occupation: family.fatherOccupation,
    father_occupation_other: family.fatherOccupation === 'other' ? family.fatherOccupationOther.trim() : '',
    mother_name: family.motherName.trim(),
    mother_occupation: family.motherOccupation,
    mother_occupation_other: family.motherOccupation === 'other' ? family.motherOccupationOther.trim() : '',
    other_family_members: withMemberNames(family.otherFamilyMembers),
    siblings_in_school: family.siblingsInSchool,
    siblings_in_tertiary: family.siblingsInTertiary,
    // Family list contract: the stored "finished" (null until answered, never 0) and moved out.
    ...siblingSplitPayload(family.siblingsFinishedTertiary, family.siblingsFinishedAway),
    // Pathway / "Your Plans" (the backend copies it onto an open application).
    pathway_certainty: pathwayForm.pathwayCertainty,
    chosen_pathway: pathwayForm.chosenPathway,
    pre_u_track: pathwayForm.preUTrack,
    pre_u_institution: pathwayForm.preUInstitution,
    // Write back the SNAKE shape /apply uses + the cockpit/verdict read (course_name /
    // institution), so a /profile edit can't drift the stored programme's keys.
    chosen_programme: chosenProgrammeToApi(pathwayForm.chosenProgramme),
    pathways_considered: pathwayForm.pathwaysConsidered,
    uncertainty_reasons: pathwayForm.uncertaintyReasons,
    uncertainty_note: pathwayForm.uncertaintyNote,
  }
}

const FAMILY_KEYS = [
  'father_name', 'father_occupation', 'father_occupation_other', 'mother_name', 'mother_occupation',
  'mother_occupation_other', 'other_family_members', 'siblings_in_school', 'siblings_in_tertiary',
  'siblings_finished_tertiary', 'siblings_finished_away',
]
const PATHWAY_KEYS = [
  'pathway_certainty', 'chosen_pathway', 'pre_u_track', 'pre_u_institution', 'chosen_programme',
  'pathways_considered', 'uncertainty_reasons', 'uncertainty_note',
]

const same = (a: unknown, b: unknown) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null)

/** The server's `is_empty`: null, a blank string, an empty list or an empty object (0 and false are answers). */
export function isBlank(v: unknown): boolean {
  if (v == null) return true
  if (typeof v === 'string') return v.trim() === ''
  if (Array.isArray(v)) return v.length === 0
  return typeof v === 'object' && Object.keys(v as object).length === 0
}

/** Only the keys this edit changed (the family and pathway groups whole), plus `clear_fields`
 * naming every sent key the student took from an answer to blank. */
export function changedPayload(
  full: Record<string, unknown>, base: Record<string, unknown>,
): Record<string, unknown> {
  const differs = (k: string) => (k in full || k in base) && !same(full[k], base[k])
  const out: Record<string, unknown> = {}
  const clear: string[] = []
  for (const [k, value] of Object.entries(full)) {
    const group = FAMILY_KEYS.includes(k) ? FAMILY_KEYS : PATHWAY_KEYS.includes(k) ? PATHWAY_KEYS : null
    if (!(group ? group.some(differs) : differs(k))) continue
    out[k] = value
    if (isBlank(value) && !isBlank(base[k])) clear.push(k)
  }
  if (clear.length) out.clear_fields = clear
  return out
}
