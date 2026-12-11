/**
 * /profile Save payload (Data Safety S2, F16). `buildProfilePayload` is the PUT body the page always
 * built (moved here from `useProfileEditor.ts`, unchanged). `changedPayload` keeps only what this
 * edit changed against the snapshot taken when the section opened, so a tab left open never resends
 * old values over newer ones, and a field the student emptied on purpose is named in `clear_fields`
 * (the server clears it only if it is optional; a required answer is never cleared).
 *
 * Only the changed keys travel, inside the family list and the pathway too (review round 1); the
 * server falls back to the stored values for the rest. The sibling split travels as a pair.
 */
import { isMalaysian } from '@/lib/bumiputera'
import { changedPayload as changedKeys, isBlank } from '@/lib/changedPayload'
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

/** Review round 1: only the changed keys travel, inside the family and pathway too, so an old tab
 *  never resends a filled-in answer over a newer one. The ONE exception is the sibling split pair:
 *  the server reads them together (`family.apply_split_marker` sets "moved out" to 0 when "finished"
 *  comes alone), so they always travel as a pair. */
const SPLIT_KEYS = ['siblings_finished_tertiary', 'siblings_finished_away']

export { isBlank }

/* Review round 2: the write-only marker `family_split_client` (`family.NEW_CLIENT_KEY` on the server)
 * goes on every save that carries a family field. Changed-keys saves no longer always carry the
 * "finished" count, which alone used to prove a new client; without the marker a version 2 row read the
 * save as an old page's echo and dropped the members and counts. Never stored. The story page sends it
 * on every save (`changedDetailsPayload`); here it goes only with a family field, because a save with
 * nothing else in it must stay empty (`useProfileEditor` reads an empty rest as "nothing saved"). */
const FAMILY_KEYS = [
  'father_name', 'father_occupation', 'father_occupation_other', 'mother_name', 'mother_occupation',
  'mother_occupation_other', 'other_family_members', 'siblings_in_school', 'siblings_in_tertiary',
  ...SPLIT_KEYS,
]

/** Only the keys this edit changed (the sibling split as a pair), plus `clear_fields` naming every
 * sent key the student took from an answer to blank (`lib/changedPayload.ts`), and the family marker
 * when a family field goes. */
export function changedPayload(
  full: Record<string, unknown>, base: Record<string, unknown>,
): Record<string, unknown> {
  const out = changedKeys(full, base, [SPLIT_KEYS])
  return FAMILY_KEYS.some((k) => k in out) ? { ...out, family_split_client: true } : out
}
