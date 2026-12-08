/**
 * An admin's own profile, and a reviewer's own credentials and language fluency (F6).
 */
import { API_BASE, adminFetch, adminMutate } from './client'
import type { ApiOptions } from './client'

// ── Admin profile ───────────────────────────────────────────────────

export interface AdminProfile {
  id: number
  name: string
  email: string
  is_super_admin: boolean
  org_name: string | null
  org_contact_person: string | null
  org_phone: string | null
  /** TD-946 round 2: may this person change the organisation contact (a super, or the referral partner
   *  itself)? Served, never derived: the card is editable only when true. */
  may_edit_org_contact: boolean
}

export async function getAdminProfile(options?: ApiOptions) {
  return adminFetch<AdminProfile>('/api/v1/admin/profile/', options)
}

export async function updateAdminProfile(
  data: { name?: string; org_contact_person?: string; org_phone?: string },
  options?: ApiOptions
) {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (options?.token) headers['Authorization'] = `Bearer ${options.token}`
  const res = await fetch(`${API_BASE}/api/v1/admin/profile/`, {
    method: 'PUT',
    headers,
    body: JSON.stringify(data),
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    // The refusal's code rides along (TD-946 round 2), so the page can say it in words.
    throw Object.assign(new Error(body.error || `Update failed: ${res.status}`), { code: body.code })
  }
  return res.json()
}

// ── Own account, every role (common profile S1, 2026-10-31) ──────────
// `GET admin/me/` — opted in for a SOURCE user too (deny by default), so the shared Profile page
// may call it for every role. Read only; each card saves through its own endpoint.

export interface AdminMe {
  id: number
  name: string
  email: string
  role: string
  is_super: boolean
  /** The B40 tenant this person works within (null for a super or a referral partner). */
  organisation: { id: number; name: string } | null
  /** The referral source a source user signs in for; null for staff. */
  source: { id: number; name: string } | null
  /** A referral partner's own organisation (`PartnerAdmin.org`); null for everyone else. */
  referral_partner: { name: string } | null
  /** `'all'` = every gift the organisation runs; a list = narrowed to these. */
  programmes: { id: number; code: string; name: string }[] | 'all'
  /** The RESOLVED permission keys — the same list `admin/role/` serves. */
  permissions: string[]
  first_seen_at: string | null
  last_seen_at: string | null
  /** Common profile S2 — the person's own card. */
  job_title: string
  /** Request #69: the highest position ever held — a `HIGHEST_POSITIONS` key, '' = not given. */
  highest_position: HighestPosition | ''
  /** Request #69 review round: whether the person is asked it at all (false for a source user or a
   *  referral partner — no field, no banner, no completion item). Served, never derived. */
  asks_highest_position?: boolean
  about: string
  phone: string
  share_phone_with_team: boolean
  share_phone_with_students: boolean
  /** A ~1-hour signed URL of their photo, or null. */
  photo_url: string | null
  /** S7a: a MENTOR's own area of mentoring — served (and writable) for a mentor only. */
  mentoring_area?: string
  /** Staff nudges (2026-11-08): how complete the profile is — the server's ONE rule
   *  (`apps/scholarship/profile_completion.py`); null for a super. Read, never re-derived. */
  completion?: ProfileCompletion | null
}

/** A profile item the completion counts (`profile_completion.item_keys`). */
export type CompletionKey = 'photo' | 'name' | 'job_title' | 'highest_position' | 'about' | 'phone'
  | 'qualifications' | 'language' | 'address' | 'mentoring_area'

/** Request #69: the four levels, highest first (`StaffProfile.HIGHEST_POSITIONS`). No fifth. */
export const HIGHEST_POSITIONS = ['c_level', 'head', 'manager', 'individual'] as const
export type HighestPosition = (typeof HIGHEST_POSITIONS)[number]

/** `admin/me/` `completion`: the items in page order, done / total, the percent (rounded down) and
 *  the banner's "important missing" keys (photo, phone, and a mentor's area). */
export interface ProfileCompletion {
  items: { key: CompletionKey; done: boolean }[]
  done: number
  total: number
  percent: number
  important_missing: CompletionKey[]
}

/** What `PATCH admin/me/` may write (only the keys sent are written). */
export type AdminMeCard = Partial<Pick<AdminMe,
  'name' | 'job_title' | 'highest_position' | 'about' | 'phone' | 'share_phone_with_team'
  | 'share_phone_with_students' | 'mentoring_area'>>

export async function getAdminMe(lang: string, options?: ApiOptions) {
  return adminFetch<AdminMe>(`/api/v1/admin/me/?lang=${encodeURIComponent(lang)}`, options)
}

/** `PATCH admin/me/` — opted in for a source user. A refusal throws with `code` (and `body.fields`
 *  for `not_editable`): `name_required`, `phone_required`, `about_too_long`, … */
export async function updateAdminMe(data: AdminMeCard, options?: ApiOptions) {
  return adminMutate<AdminMe>('/api/v1/admin/me/', 'PATCH', data, options)
}

/** `POST admin/me/photo/` — one image, multipart. Refusals throw with `code`: `too_large`,
 *  `not_an_image`, `unsupported_type`, `storage_unavailable` (503), … Opted in for a source user. */
export async function uploadAdminPhoto(file: File, options?: ApiOptions) {
  const body = new FormData()
  body.append('photo', file)
  const headers: Record<string, string> = {}
  if (options?.token) headers['Authorization'] = `Bearer ${options.token}`
  const res = await fetch(`${API_BASE}/api/v1/admin/me/photo/`, { method: 'POST', headers, body })
  const b = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw Object.assign(new Error(b.error || `Upload failed: ${res.status}`),
      { status: res.status, code: b.code || b.error || '' })
  }
  return b as { photo_url: string | null; completion?: ProfileCompletion | null }
}

/** `DELETE admin/me/photo/` — the object, then the path. */
export async function deleteAdminPhoto(options?: ApiOptions) {
  return adminMutate<{ photo_url: null; completion?: ProfileCompletion | null }>('/api/v1/admin/me/photo/', 'DELETE', null, options)
}

/**
 * `POST admin/me/password/` — the signed-in person changes their OWN password; the current one is
 * the proof (checked by the server against Supabase). A refusal throws with `code`:
 * `wrong_current_password`, `password_too_short`, `same_password`, `weak_password`,
 * `no_password_sign_in`, `current_password_required`, `supabase_unavailable` (503), or a 429.
 * Opted in for a source user (common profile S1).
 */
export async function changeOwnPassword(currentPassword: string, newPassword: string, options?: ApiOptions) {
  // `others_signed_out`: false when Supabase could not end the person's OTHER sessions (review M2).
  return adminMutate<{ ok: true; others_signed_out?: boolean }>('/api/v1/admin/me/password/', 'POST',
    { current_password: currentPassword, new_password: newPassword }, options)
}

// ── My activity (common profile S5) ──────────────────────────────────
// `GET admin/me/activity/` — the caller's OWN rows, newest first (`staff_activity_read.items`).
// Opted in for a source user and a mentor. A subject's `label` is decided by the server when the
// list is read: a name or a reference when `state` is 'visible', else an English neutral word the
// card does NOT show (it translates its own, `lib/profileActivity.ts`).

export interface ActivitySubject {
  type: string
  state: 'visible' | 'hidden' | 'removed'
  /** null for a VISIBLE subject with no name (TD-445): the card uses its own translated word. */
  label: string | null
  /** The subject's id — only when it is visible. */
  id: number | null
}

export interface ActivityItem {
  id: number
  verb: string
  kind: 'students' | 'money' | 'profile' | 'other'
  created_at: string
  /** Rebuilt from an older record by the back-fill. Not shown per row since 2026-11-01 (owner). */
  backfilled: boolean
  subject: ActivitySubject | null
  /** Ids, short codes, numbers and booleans only (`staff_activity.META_KEYS`). */
  meta: Record<string, unknown>
}

export interface ActivityPage {
  results: ActivityItem[]
  /** The opaque cursor of the next page; null on the last. */
  next: string | null
}

/** `limit` is the page size (the server takes 1-100). Refusals (400) throw with `code`:
 *  `bad_kind`, `bad_cursor`, `bad_limit`. */
export async function getMyActivity(
  kind: 'all' | 'students' | 'money' | 'profile', cursor: string | null, limit: number, options?: ApiOptions,
) {
  const q = new URLSearchParams({ kind, limit: String(limit) })
  if (cursor) q.set('cursor', cursor)
  return adminFetch<ActivityPage>(`/api/v1/admin/me/activity/?${q.toString()}`, options)
}

// ── Reviewer profile (F6) ───────────────────────────────────────────
// A reviewer's own credentials + contact details. Self-scoped endpoint
// (always the calling admin's own row). phone/address are private staff
// PII — reviewer + super only, never exposed to students/sponsors.

export interface ReviewerProfile {
  highest_qualification: string
  university: string
  graduation_year: number | null
  field_of_study: string
  phone: string
  address: string
  street_address: string
  postcode: string
  city: string
  state: string
  english_fluency: LangFluency
  bm_fluency: LangFluency
  tamil_fluency: LangFluency
  /** Common profile S2 (owner, 2026-10-31): ONE optional fourth language, by NAME (Mandarin,
   *  Kadazandusun, Bajau…), and its fluency — both or neither (the server refuses half). It does not
   *  count for the onboarding hold, which still needs English, BM or Tamil. */
  other_language: string
  other_language_fluency: LangFluency
  share_phone_with_students: boolean
  /**
   * Whether this reviewer has stepped back from NEW work.
   *
   * ⚠ Stored on `PartnerAdmin`, NOT on the profile row — assignment reads the admin record, and a
   * second copy here would be a second truth to drift. It rides on this payload because one screen
   * owns "how I take part". `paused_at` is read-only; PATCH `paused` to change it.
   */
  paused: boolean
  paused_at?: string | null
}

export type LangFluency = '' | 'conversational' | 'fluent'

export async function getReviewerProfile(options?: ApiOptions) {
  return adminFetch<ReviewerProfile>('/api/v1/admin/reviewer-profile/', options)
}

export async function updateReviewerProfile(
  // TD-439: the phone and "share with students" are written by `admin/me/` only — never sent here.
  data: Partial<Omit<ReviewerProfile, 'phone' | 'share_phone_with_students'>>,
  options?: ApiOptions
) {
  // Request #58: through `adminMutate`, so a refusal carries its `code` for the page to word.
  return adminMutate<ReviewerProfile>('/api/v1/admin/reviewer-profile/', 'PATCH', data, options)
}

