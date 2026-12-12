# TD-965 — Givable powers and No access / View / View and change (plan, 12 Dec 2026)

Owner rulings of 12 Dec 2026 are in `docs/decisions.md` ("The organisation admin's powers become givable"). This
plan splits the work into phases. Phase B (the web, `halatuju-web`) is a separate builder and uses the key names
below exactly.

## The key map (the contract with the web)

| Page | View | Change | Extra switches |
|------|------|--------|----------------|
| Organisation Overview | none: open to every staff login (owner, 13 Dec 2026) | layout: `settings.edit` | |
| Team | `team.view` | `team.edit` (new, A1; doors A2) | |
| Usage & Billing | `billing.view` | `billing.edit` (general; no door today) | `billing.approve` (new: pay the bill) |
| Requests | `requests.view` | `requests.edit` | `requests.approve` (now givable) |
| Sponsors | `sponsors.view` | `sponsors.edit` | `sponsors.approve`, `sponsors.check`, `sponsors.platform_approve` (new) |
| Organisation Settings | `settings.view` (new) | `settings.edit` | |
| Programme Overview | none: per-section gates (owner, 13 Dec 2026) | | |
| Applications | `see_all` | `students.edit` | `students.approve`, `students.manage` |
| Scholars | `scholars` | `scholars.approve` | `award_withdraw_request`, `award_withdraw_approve` |
| Payments | `payments.view` | `payments_prepare` | `payments_check`, `payments_approve` |
| Spending | `spending.view` (A3) | `spending.edit` (A3) | |
| Programme Settings | `programmes.view` (new) | `programmes.edit` | |

Powers -> switches (`staff_permissions_v2.POWER_GIVEN_AS`): `manage_team` -> `team.edit`; `pay_bill` ->
`billing.approve`; `approve_requests` -> `requests.approve`; `payment_runs` -> `payments.view` + `payments_prepare`
(givable already: `payments_chain.may_read` / `may_prepare`); `platform_sponsors` -> `sponsors.platform_approve`;
`credit_approve`, `vircle_id` -> `payments_approve`; `payment_fallback` -> stays. Inviting an Admin stays.
Owner's final list (13 Dec 2026): the payment fallback and inviting an Admin are the ONLY org-admin powers that
are not givable; every other power is givable (`POWER_GIVEN_AS`, pinned by `test_td965_givable_powers`).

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

## Phase A3 — Spending split, Settings reads (done, branch perm-powers); Overview keys designed, not built

**Spending (built).** Two doors: `spending_read` (`spending.view`) on every Spending GET (the page, the flag log,
the scholar page's Spending link, `surface_gates.may_read_spending`) and `spending_write` (`spending.edit`) on every
write (correct a category, flag / note / clear a shop), split by HTTP method in `surface_gates.spending_door`.
The old key `spending` stays the compatibility path and still stands for both (`ALIASES`): it sits in
`PRESETS['admin']`, the lead tier, `staff_tables.ADMIN_KEYS` (the Admins seat) and the old image reads
`has_perm('spending')`, so retiring it would change presets / `is_custom` and the Admins table. **No data step:**
everyone holding `spending` keeps View and Change with zero row writes. The editor stores `spending.view` alone
when no `spending` is held (like `payments.view`, `VIEW_ALONE`), and asking `spending.edit` stores the old key
(`EDIT_ALIAS_OLD`). Organisation admins are set to Spending View only.

**Settings reads (built).** Organisation Settings (org config, theme, the org Overview layout) and Programme Settings
(programme list / detail, intake years, criteria, apply copy) GETs ask `settings_read` (`settings.view`) /
`programme_settings_read` (`programmes.view`); writes keep `settings.edit` / `programmes.edit`. Change implies View
(`with_implied_views`), so nobody loses a read; 0107 already stores the views. No data step.

**A2 carry-overs (built).** A capped Team Change holder cannot turn off a mentor switch they do not hold (403
`not_held`); the switches box serves `locked` and `may_change` is false when every switch is locked
(`mentor_switches_admin.switches_not_held`).

**Overview keys: dropped (owner, 13 Dec 2026, `docs/decisions.md`).** No Overview keys. The organisation
Overview stays open to every staff login (no row, no migration). The programme Overview keeps its per-section gates
(`SECTION_KEYS`: funnel on `see_all`, money on `MONEY_KEYS`, scholars, qc, mine). `overview.*` and
`programme_overview.*` are dropped from this plan; neither was ever added to the catalogue. Owner question 5 (money
on Spending View) was answered yes and built in B1.

## Phase B1 — the web gates follow the split doors (done, branch perm-powers, 13 Dec 2026)

- Spending: menu row on `spending_read`; the page guard passes `page_keys`; category correction and the shop
  flag's note / Clear / Save only for `spending_write` (View sees categories as text and the flag log read-only).
- Team: Add, mentor management and the person page's manage actions on `team_edit`; the Emails tab reads on
  `team_view` and its switches / Edit need `team_edit`.
- Organisation Settings / Programme Settings: menu rows on `settings_read` / `programme_settings_read`; a View-only
  holder sees the tabs read-only (a disabled fieldset); edit needs `settings` / `programme_settings`. The apply
  copy's language tabs stay pressable.
- Programme Overview money section (server, `programme_overview._opens`): also opens on Spending View
  (`surface_gates.may_read_spending`; `spending.edit` and the old `spending` key imply it). Same-organisation fence
  unchanged. Tests `test_td965_b1_overview_money.py`.
- Left on purpose: `profileCards.ts` money / named perms keep the old `spending` key (they mean the money power,
  i.e. Change); `staffPermissions.ts` mirrors the server catalogue, which keeps the old key.

## Phase A4 — docs and the guide

Reviewer Guide / FAQ in the same change as any visible switch; role matrix; the web's `permissionLayout.ts`
rows (Phase B).

## Open questions

1. Writing the bill-to moved with paying the bill to `billing.approve`. Is writing where the bill goes a "general
   change" (`billing.edit`) instead?
2. `sponsors.platform_approve` lets a team member vet any sponsor ACCOUNT platform-wide (a sponsor belongs to no
   organisation, D6), as an organisation admin can. It still needs `sponsors.approve` beside it.
3. (Closed 13 Dec 2026: no Overview keys, so no second migration.)
