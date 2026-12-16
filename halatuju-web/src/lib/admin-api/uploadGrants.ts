/**
 * TD-921 [H]: "Allow more uploads" on a document slot. One api route, two verbs: GET the case's slots and
 * POST a grant. Every number (the most per grant, the most in all, what a slot still takes) is SERVED; the
 * browser derives no rule. The route is `urls_upload_grants.py`'s, spelt out in full below.
 */
import { adminFetch, adminMutate } from './client'
import type { ApiOptions } from './client'

/** One grant in a slot's trail: the admin's NAME only (never an email), when, and how many. */
export interface UploadGrantLine { when: string; by_name: string; extra: number }

export interface UploadSlot {
  doc_type: string
  household_member: string
  request_code: string
  uploads: number
  granted: number
  allowed_left: number
  /** A grant would be taken now (the case not closed, this type's documents open): served, never derived. */
  grant_open: boolean
  /** `grant_open` and room left under the cap. */
  can_grant: boolean
  grants: UploadGrantLine[]
  /** A request slot's own officer words ('' for any other slot): served, because an accepted request leaves the
   *  case detail's `resolution_items` (TD-1315 review M1). Optional: a server image older than this serves none. */
  prompt?: string
}

export interface AllowMoreSlots { grant_max_each: number; grant_max_total: number; slots: UploadSlot[] }

export interface AllowMoreGrant { granted: number; extra: number; uploads: number; allowed_left: number; grant_max_each: number; grant_max_total: number }

export interface AllowMoreBody { doc_type: string; household_member?: string; request_code?: string; extra: number; reason: string }

const path = (id: number) => `/api/v1/admin/scholarship/applications/${id}/documents/allow-more/`

/** The case's slots and the two limits. Fetched only when the case serves `can_grant_uploads`. */
export function getAllowMoreSlots(id: number, options?: ApiOptions) {
  return adminFetch<AllowMoreSlots>(path(id), options)
}

/** Grant `extra` more uploads. A refusal throws with `.code` (`bad_extra` / `reason_required` / `bad_slot` /
 *  `case_closed` / `documents_locked` / `grant_cap_reached`) and, for the cap, `.body.left`. */
export function allowMoreUploads(id: number, body: AllowMoreBody, options?: ApiOptions) {
  return adminMutate<AllowMoreGrant>(path(id), 'POST', body, options)
}
