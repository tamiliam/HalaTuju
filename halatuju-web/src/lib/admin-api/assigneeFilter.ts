/**
 * Reviewer Fix B (2026-12-02): the Applications list's "Assigned to" FILTER, served on its own
 * (`assignable-admins/?for=filter`) so the per-case assign picker (`getAssignableAdmins`, the only
 * reader of the plain reply) stays exactly as it was.
 *
 * `reviewers` = the CURRENT reviewers who may work the gift (a member of its organisation, covering it,
 * holding a reviewing role, active, signed in). `past_assignees` = everyone else who still holds one of
 * its cases, of their own organisation; `signed_in` false = invited but never signed in, labelled on
 * screen so they stay findable. With no gift: every gift the caller may see. An unknown gift is a 404.
 */
import { adminFetch } from './client'
import type { ApiOptions } from './client'

export interface AssigneeFilterPerson { id: number; name: string }
export interface AssigneeFilterPast extends AssigneeFilterPerson { signed_in: boolean }

export interface AssigneeFilterLists {
  reviewers: AssigneeFilterPerson[]
  past_assignees: AssigneeFilterPast[]
}

export async function getAssigneeFilter(programme: string | undefined, options?: ApiOptions) {
  const gift = programme ? `&programme=${encodeURIComponent(programme)}` : ''
  return adminFetch<AssigneeFilterLists>(`/api/v1/admin/scholarship/assignable-admins/?for=filter${gift}`, options)
}
