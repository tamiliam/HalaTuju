/**
 * The referral organisations a student arrives through, and the witness assignment that
 * belongs to the same go-live transition.
 *
 * ⚠ TWO SPANS of the old `admin-api.ts` (442-513 and 812-820).
 */
import { adminFetch, adminMutate } from './client'
import type { ApiOptions } from './client'
import type { SourceSignIn } from './invitations'

// ── Invite / Orgs ───────────────────────────────────────────────────

export interface OrgItem {
  id: number
  code: string
  name: string
  contact_person: string
  phone: string
}

export async function getOrgs(options?: ApiOptions) {
  return adminFetch<{ orgs: OrgItem[] }>('/api/v1/admin/orgs/', options)
}

// ── Sources (referral organisations) + witness assignment (go-live transition) ──
// The Sources registry reuses PartnerOrganisation.phone / contact_person / contact_email
// (NOT a separate contact_phone column). super/org_admin only.

/** The source's ACTIVE person on its Sources row (Invitations I2, 2026-11-08: one person per
 *  source). `joined_at` is their first sign-in, null while still waiting. `manageable` is the
 *  server's `source_invite.manageable_on_sources` (Sources Change + the same organisation; P1, 12 Dec
 *  2026) — the same check `revokeSourceUser` enforces. */
export interface SourcePerson {
  id: number
  name: string
  email: string
  joined_at: string | null
  manageable: boolean
  /** Their OWN phone (their Profile), which the inviting organisation sees (owner, 2026-10-31). */
  phone?: string | null
}

export interface SourceItem {
  id: number
  code: string
  name: string
  contact_person: string
  contact_email: string
  phone: string
  show_in_apply: boolean
  /**
   * How many of the caller's ACTIVE gifts list this source, of `gift_total` (per-gift referral
   * sources, 2026-10-08). Each gift chooses its sources in its own Configuration; a source newly
   * switched on joins no gift. COUNTED server-side.
   *
   * The count IS what students see (Sprint 2, 2026-10-08): each linked gift's apply form lists the
   * source while it stays switched on here.
   */
  gift_count: number
  gift_total: number
  is_active: boolean
  student_count: number | null
  /** Source sign-in S2: has anybody signed in for this source? Once `joined`, its details are its
   *  own — a PATCH that changes them is refused 409 `managed_by_source`. A source is no longer
   *  ADDED here (POST is 410): it is created by inviting its person on Invitations → Source. */
  sign_in?: SourceSignIn
  user_count?: number
  /** Invitations I2: who signs in for it (or is invited and waiting); null when nobody. Remove on
   *  this row calls `revokeSourceUser(person.id)`. Absent from an older server. */
  person?: SourcePerson | null
}

export async function getSources(options?: ApiOptions) {
  return adminFetch<{ sources: SourceItem[] }>('/api/v1/admin/scholarship/sources/', options)
}

/**
 * Source NAMES for the Applications list's Source filter, column and tooltips (sources Sprint C):
 * every list role may call it — reviewer and QC too, who get 403 on `getSources` — and it serves
 * `{code, name}` only, fenced to the caller's organisation (a super: every organisation's).
 *
 * `programme` (request #41) — the gift CODE the list sends — narrows to that gift's sources: its
 * linked ones plus any its applicants answered on their application. Omitted = every source the caller may see, as before.
 */
export async function getSourceNames(filters: { programme?: string } = {}, options?: ApiOptions) {
  const q = filters.programme ? `?programme=${encodeURIComponent(filters.programme)}` : ''
  return adminFetch<{ sources: { code: string; name: string }[] }>(
    `/api/v1/admin/scholarship/source-names/${q}`, options)
}

export async function updateSource(
  id: number,
  data: Partial<{
    name: string; contact_person: string; contact_email: string; phone: string
    show_in_apply: boolean; is_active: boolean
  }>,
  options?: ApiOptions,
) {
  return adminMutate<SourceItem>(`/api/v1/admin/scholarship/sources/${id}/`, 'PATCH', data, options)
}

/** A witness choice on the application's Witness card: one of its OWN organisation's switched-on sources. */
export interface WitnessChoice {
  id: number
  code: string
  name: string
}

/**
 * The Witness card's choices (P1, TD-967, 12 Dec 2026): served by the witness route itself, behind the
 * same door as `assignWitness` (Applications Change + the organisation fence), so the card needs no
 * Sources read. Only the application's own organisation's active, switched-on sources.
 */
export async function getWitnessChoices(applicationId: number, options?: ApiOptions) {
  return adminFetch<{ sources: WitnessChoice[] }>(
    `/api/v1/admin/scholarship/applications/${applicationId}/witness/`, options)
}

/** Assign (code/id) or clear (null) the witness-organisation override for an application. */
export async function assignWitness(
  applicationId: number, witnessOrg: string | number | null, options?: ApiOptions,
) {
  return adminMutate<{ id: number; witness_org: string | null; witness_org_name: string | null }>(
    `/api/v1/admin/scholarship/applications/${applicationId}/witness/`, 'PATCH',
    { witness_org: witnessOrg }, options)
}

