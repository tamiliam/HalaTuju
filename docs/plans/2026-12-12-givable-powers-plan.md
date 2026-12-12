# TD-965 — Givable powers and No access / View / View and change (plan, 12 Dec 2026)

Owner rulings of 12 Dec 2026 are in `docs/decisions.md` ("The organisation admin's powers become givable"). This
plan splits the work into phases. Phase B (the web, `halatuju-web`) is a separate builder and uses the key names
below exactly.

## The key map (the contract with the web)

| Page | View | Change | Extra switches |
|------|------|--------|----------------|
| Organisation Overview | `overview.view` (A3) | `overview.edit` (A3) | |
| Team | `team.view` | `team.edit` (new, A1; doors A2) | |
| Usage & Billing | `billing.view` | `billing.edit` (general; no door today) | `billing.approve` (new: pay the bill) |
| Requests | `requests.view` | `requests.edit` | `requests.approve` (now givable) |
| Sponsors | `sponsors.view` | `sponsors.edit` | `sponsors.approve`, `sponsors.check`, `sponsors.platform_approve` (new) |
| Organisation Settings | `settings.view` (new) | `settings.edit` | |
| Programme Overview | `programme_overview.view` (A3) | `programme_overview.edit` (A3) | |
| Applications | `see_all` | `students.edit` | `students.approve`, `students.manage` |
| Scholars | `scholars` | `scholars.approve` | `award_withdraw_request`, `award_withdraw_approve` |
| Payments | `payments.view` | `payments_prepare` | `payments_check`, `payments_approve` |
| Spending | `spending.view` (A3) | `spending.edit` (A3) | |
| Programme Settings | `programmes.view` (new) | `programmes.edit` | |

Powers -> switches (`staff_permissions_v2.POWER_GIVEN_AS`): `manage_team` -> `team.edit`; `pay_bill` ->
`billing.approve`; `approve_requests` -> `requests.approve`; `payment_runs` -> `payments.view` + `payments_prepare`
(givable already: `payments_chain.may_read` / `may_prepare`); `platform_sponsors` -> `sponsors.platform_approve`;
`credit_approve`, `vircle_id` -> `payments_approve`; `payment_fallback` -> stays. Inviting an Admin stays.

## Phase A1 — done (branch perm-powers)

- Catalogue: the five new keys (lead-only), tier `platform_approve`, `NEVER_GRANTABLE` empty, `POWER_KEYS_V2`
  (held through the powers, never stored on an org admin row), `POWER_GIVEN_AS` (served as `given_as`).
- Ceiling (`not_held`): an org admin gives any power key; anybody else only what they hold.
- Doors: `billing_write` -> `billing.approve`; `may_approve_platform_sponsors` also opens on `sponsors_platform`.
- Migration `courses/0107_store_settings_views` (additive data).

## Phase A2 — Team Change doors (done, branch perm-powers)

Built 12 Dec 2026: door `team_edit` / `team_view`, `staff_tables.may_manage_team` and `team_edit_only`; every
caller below moved; Team table Add capped by `not_held` (`staff_permissions_admin.refuse_not_held`); the read
fence's fellow-org-admin clause stays on the powers; bill-to back on `billing.edit` (door `billing_details`).
Tests `test_td965_a2_team_edit.py`.

Follow-up (12 Dec 2026, owner rulings): split by page on the server, per route. Mentor Resend / Revoke on the
Invitations page: `admin/mentors/<pk>/resend/` and `revoke/` (`AdminMentorInvitationActionView`) on Invitations
Change; the Team page's mentor actions and `mentors/<pk>/switches/` on Team Change. Admin emails
(`AdminTeamAdminEmailsView`): `sources_read` -> `team_view`. Removals capped: a Team Change holder who is not an
org admin or super adds or removes only keys they hold (`refuse_capped_change`: editor, Team table, Mentor
switches; 403 `not_held`). Web: `pageDoors.ts` synced; Emails tab on `team_view`; bill-to on `billing_details`;
the editor honours the served `removals_capped`. Tests `test_td965_a2_page_split.py`, `team_matrix_a2.py`.

The brief as written:


Each gate becomes `holds_org_admin_powers OR opens_door('team_edit')` (a new door on `team.edit`), the
same-organisation fence intact, tests both ways (key + same org allowed; without refused; other org refused; org
admin allowed; super unchanged), and `ORG_ADMIN_POWERS['manage_team']` gates updated (drift test in `test_m4a`).
Callers of `manage_team` to move (leave the invitation doors `AdminInviteView`, `AdminResendView` alone):
`courses/views_staff.py` `AdminDeleteView.delete`, `AdminRevokeView.patch`; `scholarship/views_admin/staff.py`
`AdminStaffRoleView.patch`, `AdminStaffPermissionsView._target`, `AdminTeamTableView.post`,
`AdminTeamCandidatesView.get`; `reviewers.py` `AdminReviewerPauseView.post`, `AdminReviewerProgrammeView.post`;
`staff_tables_admin.py`; `staff_person.py`; `prediction_metrics.py`; mentor management (`mentors.py`
`_MentorsBase._target`, `AdminStaffMentorsView`, `mentor_gifts.py`, today on Invitations Change). Team -> Emails
(the reviewer wording, `AdminReviewerSystemEmailsView`) moves from `sources.*` to `team.view` / `team.edit`.
Design point: a `team.edit` holder opening the Permissions editor is capped by `not_held` (only what they hold).

## Phase A3 — Overview keys, Spending split, Settings reads

- `overview.*` and `programme_overview.*`: no v2 gate exists today (the org Overview is "always"; the programme
  Overview reads per-section keys). Storing keys for reviewers would change `is_custom` and the reviewer presets,
  so this needs its own design and its own data migration (a second migration; owner to confirm).
- Spending: split the `spending` alias into `spending.view` / `spending.edit` (flag a shop, clear a flag), keeping
  flagging for everyone who holds `spending` today (data step).
- Read doors for `settings.view` / `programmes.view` (the Settings pages' GETs), keeping today's readers.

## Phase A4 — docs and the guide

Reviewer Guide / FAQ in the same change as any visible switch; role matrix; the web's `permissionLayout.ts`
rows (Phase B).

## Open questions

1. Writing the bill-to moved with paying the bill to `billing.approve`. Is writing where the bill goes a "general
   change" (`billing.edit`) instead?
2. `sponsors.platform_approve` lets a team member vet any sponsor ACCOUNT platform-wide (a sponsor belongs to no
   organisation, D6), as an organisation admin can. It still needs `sponsors.approve` beside it.
3. The Overview keys need a second data migration (A3), against the "one migration" rule of this phase.
