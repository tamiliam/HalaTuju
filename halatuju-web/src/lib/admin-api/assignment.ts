/**
 * Assignment and asking for more information on a bursary application: who holds the case, the
 * "request more info" call, and the list of admins a case may be handed to. Split out of
 * `applications.ts` to keep it under the 600-line file rule (TD-788); it re-exports from there,
 * so `from './applications'` still works and no import path changes.
 */
import { adminFetch, adminMutate, type ApiOptions } from './client'
import type { AdminScholarshipDetail } from './applications'

/** The assign reply (A2.3, TD-519): who holds the case now, not the whole case. A page that shows
 *  the case reloads it (`getScholarshipApplication`). */
export interface AssignResult {
  id: number
  status: string
  assigned_to_id: number | null
  assigned_to_name: string | null
  assigned_at: string | null
}

/** Assign (or unassign with null) a reviewer to an application. F7: super-only,
 *  audited, gated on readiness for the first assignment. Throws with the server's
 *  `code` (not_ready / not_reviewer / bad_assignee) on a 400. */
export async function assignApplication(id: number, adminId: number | null, options?: ApiOptions) {
  return adminMutate<AssignResult>(
    `/api/v1/admin/scholarship/applications/${id}/assign/`, 'POST', { reviewer_id: adminId }, options)
}

export async function requestMoreInfo(id: number, note: string, options?: ApiOptions) {
  return adminMutate<AdminScholarshipDetail>(
    `/api/v1/admin/scholarship/applications/${id}/request-info/`, 'POST', { note }, options)
}

/** Active admins (for the assignment dropdown). With `application` (TD-634), `assignable` asks that case's organisation.
 *  `languages` = the codes (en/ms/ta) the reviewer is conversational+ in, for matching.
 *  `past_assignees` = anyone still on record as an application's assignee (org-fenced,
 *  independent of is_active/role) — the list filter's "Past reviewers" group. */
export async function getAssignableAdmins(options?: ApiOptions, application?: number) {
  return adminFetch<{
    /** ⚠ A PAUSED reviewer is in this list, flagged — never filtered out here. The pickers
     *  (`listAssignees`) keep a paused HOLDER (else their case reads "Unassigned", bug #66) and hide a
     *  paused non-holder. */
    admins: Array<{
      id: number; name: string; email: string; role: string
      languages: string[]; other_language?: string; corrections: number; paused: boolean
      assignable?: boolean   // #39 S3: may THIS caller hand them a case (`may_assign_to`)
      /** Which gifts they cover (multi-gift, 2026-11-06). **`[]` = every gift** — the permissive
       *  default all org-scoped staff still carry, so an empty list must never hide anybody.
       *  The pickers hide a non-holder who does not cover the case's gift (`listAssignees`). */
      gifts: Array<{ id: number; code: string; name: string }>
    }>
    past_assignees?: Array<{ id: number; name: string }>
  }>(
    `/api/v1/admin/scholarship/assignable-admins/${application ? `?application=${application}` : ''}`, options)
}
