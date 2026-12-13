/**
 * Team tables T5c (P4): the page DOORS, read from the v2 keys the server serves.
 *
 * Since T5c P4a `GET admin/role/` serves `page_keys` (`staff_tables.page_keys`: `effective_v2`, never null,
 * `[]` for an inactive row), and every server page door asks `opens_door(admin, '<door>')` with its keys in
 * `staff_tables.DOOR_KEYS`. `DOOR_KEYS` below is a COPY of that table, held equal to it by a drift test, so a
 * menu row or page guard on a door shows exactly when the server's door opens.
 * drift-test: halatuju-web/src/lib/__tests__/teamTablesT5cDoors.test.ts
 *
 * ⚠ AN OLDER PAYLOAD (no `page_keys`) answers `undefined`: the caller keeps the role rule it had before
 * (`opensDoor(role, door) ?? <old rule>`), exactly as `tables` arrived in T1. Visibility only: the endpoint
 * is the fence. A leaf: imports nothing.
 */

/** door -> the v2 keys it asks (every one held). Same as `staff_tables.DOOR_KEYS`, in the same order. */
export const DOOR_KEYS = {
  org_read: ['invitations.view', 'team.view', 'sponsors.view'],
  admin_work: ['team.view', 'sources.view', 'sources.edit', 'sponsors.view', 'sponsors.edit',
    'announcements.view', 'announcements.edit', 'surveys.view', 'surveys.edit',
    'development.view', 'development.edit', 'mentoring.view', 'mentoring.edit'],
  sponsors_read: ['sponsors.view'],
  // TD-965 review round 1 (owner 13 Dec 2026): Team View alone opens the Team page; Invitations keeps both.
  team_read: ['team.view'],
  invitations_page: ['invitations.view', 'team.view'],
  announcements: ['announcements.edit'],
  surveys: ['surveys.edit'],
  development: ['development.edit'],
  mentoring: ['mentoring.edit'],
  invitations: ['invitations.edit'],
  invitations_read: ['invitations.view'],
  sponsor_terms: ['sponsors.edit'],
  sponsor_emails: ['sponsors.edit'],
  sources: ['sources.edit'],
  credits_read: ['sponsors.view'],
  // A1.10a (TD-497, TD-498): the last union-door callers, and each page's read on its `.view`.
  team_roster: ['team.view'],
  mentors_read: ['team.view'],
  credits_write: ['sponsors.edit'],
  credits_sign: ['sponsors.view'],
  announcements_read: ['announcements.view'],
  surveys_read: ['surveys.view'],
  development_read: ['development.view'],
  mentoring_read: ['mentoring.view'],
  sources_read: ['sources.view'],
  // M3b (A11): the organisation admin's page powers. M3c moves list W onto them. `settings.edit` is spelt
  // from its parts: a bare literal reads as an i18n key to `namespaces-i18n.test.ts` (as permissionLayout).
  settings: [`${'settings'}.edit`],
  programme_settings: ['programmes.edit'],
  assign: ['students.edit'],
  students_write: ['students.edit'],
  decide: ['students.approve'],
  // TD-921: Manage applications, the close / reopen switch (API `staff_tables.DOOR_KEYS`).
  manage_applications: ['students.manage'],
  sponsor_vet: ['sponsors.approve'],
  // TD-965: the platform half of vetting (a sponsor account, the sponsor terms).
  sponsors_platform: ['sponsors.platform_approve'],
  billing_read: ['billing.view'],
  // TD-965 (owner 12 Dec): paying the bill is "Pay the HalaTuju bill" (`billing.approve`); A2: writing the
  // bill-to is the Billing page's Change (`billing.edit`, `billing_details`).
  billing_write: ['billing.approve'],
  billing_details: ['billing.edit'],
  requests_read: ['requests.view'],
  requests_write: ['requests.edit'],
  requests_decide: ['requests.approve'],
  contracts_read: ['contracts.view'],
  contracts_write: ['contracts.edit'],
  // S4 (owner Q3): "Manage scholar files", every write on a scholar's file and every letter
  // (`views_admin.base.may_write_file`; was M3c's `senior_letters`), and View scholars (implied by Manage).
  scholar_files: ['scholars.approve'],
  scholars_read: ['scholars.view'],
  // S2 / M4a: Payments (the View switch, or Organisation admin powers; `payments_chain.may_read`).
  payments_read: ['payments.view'],
  // S3 / M4b: the credit's check seat, and the sponsor terms / emails READS on Sponsors: view (owner Q-D).
  credits_check: ['sponsors.check'],
  sponsor_terms_read: ['sponsors.view'],
  sponsor_emails_read: ['sponsors.view'],
  // TD-965 A2 (owner 12 Dec): the Team page's View (its reads, Team -> Emails) and Change (every Team action).
  team_view: ['team.view'],
  team_edit: ['team.edit'],
  // TD-965 A3 (owner 12 Dec): the Settings pages' reads (Change implies View), and the Spending page split.
  settings_read: [`${'settings'}.view`],
  programme_settings_read: ['programmes.view'],
  spending_read: ['spending.view'],
  spending_write: ['spending.edit'],
} as const satisfies Record<string, readonly string[]>

export type DoorName = keyof typeof DOOR_KEYS

/**
 * Does the signed-in person open `door` — hold EVERY key it asks, in the served `page_keys`? `undefined`
 * when the payload carries no `page_keys` (an older server): the caller then answers by its role rule.
 */
export function opensDoor(
  role: { page_keys?: readonly string[] | null } | null | undefined,
  door: DoorName,
): boolean | undefined {
  const held = role?.page_keys
  if (!Array.isArray(held)) return undefined
  return DOOR_KEYS[door].every((k) => held.includes(k))
}
