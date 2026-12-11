/**
 * People -> Change role (staff lifecycle, 2026-10-09), after S6c (TD-663): "Finance" and "QC" are retired
 * labels. The only switch left is OUT of a leftover one into its successor (Finance -> Admin, QC ->
 * Reviewer, keeping the person's keys), and D3 relabels every leftover row, so after it nobody is offered
 * a switch. Never to or from org_admin, super or partner. This map mirrors `ROLE_PAIRS` in
 * `apps/scholarship/staff_lifecycle.py`, the real gate: the screen only offers the ONE role the server
 * would accept.
 * drift-test: halatuju-web/src/lib/__tests__/staffRoleDrift.test.ts
 */
export const ROLE_PARTNER: Readonly<Record<string, string>> = {
  finance: 'admin',
  qc: 'reviewer',
}

/** The role this person could be switched to, or null when the row offers no switch at all. */
export function switchableTo(p: { role: string; is_active: boolean; is_super_admin?: boolean }) {
  if (!p.is_active || p.is_super_admin) return null
  return ROLE_PARTNER[p.role] ?? null
}

/** A one-line "how much work" summary of a served `work` footprint, for the tooltip that says why
 *  a row has no Delete. The keys are the server's own (`staff_footprint.footprint`), shown as
 *  words rather than translated: it is a detail on hover, and nine more strings on every route
 *  would cost more than it is worth (TD-360). */
export function workSummary(work: Record<string, number> | undefined): string {
  return Object.entries(work ?? {})
    .map(([k, n]) => `${k.replace(/_/g, ' ')}: ${n}`).join(', ')
}

/** S6c (TD-663): "Finance" and "QC" are no longer roles. A leftover row (before the D3 data step) is READ as
 *  the role it became: a Finance person is an Admin, a QC person a Reviewer, with their stored keys and
 *  no more (the server reads it the same way, `staff_permissions.label_of`). Only the WORD shown changes. */
const TEAM_LABEL: Readonly<Record<string, string>> = ROLE_PARTNER

/** The role whose label to show for a stored role (`admin.role.<this>`): a leftover retired label reads as
 *  its successor, everything else as itself. */
export function teamLabelRole(role: string): string {
  return TEAM_LABEL[role] ?? role
}
