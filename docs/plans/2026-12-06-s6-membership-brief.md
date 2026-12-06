# Sprints S6 + S6b brief (ACCESS-BY-SWITCHES): stored role membership, invite order, legacy roles retired

Branch `access-s6-membership`, cut from `main` `43ab1877a`. Written 6 Dec 2026. Programme plan:
`~/.claude/plans/tingly-snuggling-tiger.md`, sections "S6", "S6b scope widened (owner 6 Dec)", "Owner rulings",
"Shape". Templates: `docs/plans/2026-11-25-s5-mentor-notes-brief.md` (on `origin/land/s5-mentor-notes`) and
`docs/plans/2026-11-24-s4-scholars-split-brief.md`.

**Status: DRAFT, awaiting owner rulings (Q1 to Q8 below).** BRIEF ONLY: no code is changed on this branch.
**Freeze:** HalaTuju is in a release freeze. Every part below lands only when the lead allows, one part per
publish, each with the owner's direct yes and phone check.

**Services:** both (api + web). **Migrations:** yes (S6a schema; data steps in S6a, S6b, S6c, S6d, each
migrate-first, written by hand, run on the owner's yes, counted read-only before and after).

## Owner rulings that bind this work

- **Invite > Sign-in > Membership > Role (owner, 6 Dec, direct).** An invitee is NOT a member. A person becomes a
  team member only by signing in. "Member" means signed in; there is no "signed-in member" as a separate idea. Only
  a member can hold a role (Admin, Reviewer, Mentor, Org admin). A role is added after membership, never before.
- **Roles first, switches second (owner, 24 Nov).** A person is in a role because they JOINED it (invited into it,
  or added), and leaves it only by LEAVING. Switches are powers inside a role, default on; any may be off without
  leaving the role. No switch and no stored label decides membership. The label shown on a person is drawn from
  their roles.
- **No role is not removed (owner, 24 Nov).** A member in no role stays a team member with no access until deleted
  from the Team; a delete with past records archives them.
- **Canonical model (owner, corrected 25 Nov):** "There are NO permanent reviewers or admins. There are team
  members who could be added to admins, reviewers and mentors groups." A switch never places anyone in a role.
- **R6 (owner, 12 Nov):** no implicit powers, org admin included; every power is a key someone can see and change.
  Only the O15 three (`manage_team`, `billing.edit`, `requests.approve`) stay lead-only.
- **18 Nov (TD-663):** "Finance and view only admin are legacy roles … Today, there are only admins. And some of them
  have finance permissions."
- **Q1 (19 Nov):** org admins keep the switches they effectively hold; a super may untick them afterwards.
- **R1 to R5 (12 Nov), R5's edges (13 Nov):** suspend, remove, delete rules unchanged; leaving Reviewers ends sight of
  past students.

## The one principle

After this work, **one stored record answers "is this person in this role"**: a membership row, written only by a
JOIN (an accepted invitation at first sign-in, or Add by an org admin) and closed only by a LEAVE (Remove, Delete,
Revoke-and-archive). Every reader of "which roles is X in" (tables, chips, Add sheet, lists, plan add / remove,
lead tier) asks that record. Switches are read only for "what may X do inside a role". The `role` column is never
again read to decide membership or a power; it remains only as the ACCOUNT KIND (super, partner, source partner,
mentor login, team account) until its own clean-up (debt below).

## Verified facts (on `43ab1877a`). Re-check each before building on it

### Invite creates the seat before sign-in

- `staff_reinvite.provision` (`apps/courses/staff_reinvite.py:221`) creates ONE `PartnerAdmin` row at once
  (`PartnerAdmin.objects.create(... role=role, permissions=staff_tables.invite_permissions(role))`, `:250`), before
  any sign-in: `first_seen_at` NULL. Confirmed.
- `staff_tables.invite_permissions` (`apps/courses/staff_tables.py:270`): org admin -> the full stored set; `admin`
  -> `INVITE_START + ADMIN_PRESET_V2`; **every other role -> None**, which means "the preset of `role`"
  (`models_staff.py:222` comment: "NULL MEANS THE PRESET OF `role`"). So a reviewer invitee holds Review **by the
  label**, from the moment of invite.
- The `Invitation` row (`apps/scholarship/models/items.py:169`, table `invitations`) carries its own `role`
  (`:216`) and `partner_admin` (`:232`, CASCADE). Status is derived (`invitations.status_of`, `invitations.py:212`).
- `PartnerAdmin.role` defaults to `'reviewer'` (`models_staff.py:162-163`). `ROLE_CHOICES` (`:83-94`) still holds
  `finance` (`:90`) and `member` ("No group", M1a).
- Invitable roles: an org admin invites only `admin` or `reviewer` (`invitations.KIND_INVITABLE_ROLES`, `:105`); a
  super may still invite `finance` (`courses/views_staff.py:228`). Cancellable: `admin`, `finance`, `reviewer`,
  `qc` (`KIND_CANCELLABLE_ROLES`, `:116`).
- **Cancel archives (since S1b, 19 Nov, TD-615):** `AdminInvitationCancelView`
  (`views_admin/invitations.py` ~:262-287) archives the never-used account in the same step. So a REVOKED
  never-signed-in row today comes from People -> Revoke on a pending person, or from before 19 Nov.

### First sign-in

- `_touch_seen` (`apps/courses/views_admin.py:245`), called from `AdminRoleView.get`: a conditional UPDATE sets
  `first_seen_at` once (`:272-276`); that rowcount is the invitation-acceptance hook. **It is best-effort**
  (`except Exception: pass`). A role join must NOT ride on a swallowed error.
- **`first_seen_at` NULL is documented as "not recorded", not "never came"** (`models_staff.py:198-208`): rows
  older than courses 0069 may have signed in without a stamp. The seed must check (count 2).
- Since 2 Dec the queryset rule `staff_permissions.signed_in` (`staff_permissions.py:242`) is THE "has arrived"
  rule (first_seen_at set); its row twin is `staff_lifecycle.has_signed_in`.

### How a person's roles are worked out today (DERIVED, never stored)

`staff_tables.py:1-30` ("DERIVED, NEVER STORED"):
- **Admins** (`in_admins`, `:76`): a super, the lead tier (`role == 'org_admin'`), or a TEAM member holding an
  admin key (`ADMIN_KEYS`) or a stored v2 page key. **Decided by switches**, not by the label.
- **Reviewers** (`in_reviewers`, `:90-95`): the org admin added to Reviewers (`lead_reviews`), or a team member
  whose **label** is `reviewer` / `qc` (`REVIEWER_ROLES`, `:54`) **or** who holds `review` / `qc`.
- **Mentors** (`in_mentors`, `:98`): `PartnerAdmin.mentors_now` (`models_staff.py:291`) — the mentor record. This
  one is already a stored membership; it also reads the label (`role not in STAFF_MENTOR_ROLES` keeps a `finance`
  row from mentoring, `:298`).
- **Org admin**: the label `org_admin` (`staff_permissions.is_lead_tier`, `:154`).
- `tables()` (`:102`) feeds the served `tables` and the chips (`staff_tables_admin.row_fields`, `:462`).
- Web: `adminStaff.byCategory` (`halatuju-web/src/lib/adminStaff.ts:51`) still sorts People by the label
  (`categoryOf(a.role)`).

### The Add sheet, Remove, and the tables

- `staff_tables_admin.candidates` (`apps/scholarship/staff_tables_admin.py:540`) offers every ACTIVE non-super row
  of the organisation that an Add would accept, **never-signed-in invitees included**. Made deliberate on 2 Dec
  (`3a64b2754`: "Add sheet: a pending invitee stays addable; … labels a false one 'Not signed in yet'").
- An Add writes the label and the keys (`_plan_add`, `:187`: "No group" joins Admins with the `admin` preset,
  Reviewers with `reviewer`'s); leaving the last group writes `member`. The label is today's partial membership
  store.
- Remove of a never-signed-in person is refused `not_arrived`, or `not_arrived_revoked` for a revoked one
  (`_refuse_no_group` `:327-338`, `row_refusal` `:422`, tip in `row_fields` `:488-492`).
- Reviewers table (`views_admin/reviewers.py:241` `_reviewers`): `team_holding(('review','qc'), with_lead=True)`
  (`:265`); the LIST passes `include_revoked`, so it lists never-signed-in and revoked invitees; only the
  actionable read narrows by `signed_in` (`:273`).
- Admins table (web, `organisation/team/page.tsx`): since `3a64b2754` an ACTIVE never-signed-in person is hidden,
  a REVOKED row is kept.
- **The dead seat:** a revoked invite with a mistyped email that never signed in is listed on Reviewers (by label)
  and its Remove is refused `not_arrived_revoked`. It cannot be removed from the table.

### Re-invite and restore

- `bring_back` (`staff_reinvite.py:258`) reuses only a row with `is_active=False, first_seen_at NULL,
  archived_at NULL`, and writes the new role.
- `staff_archive.restore` (`courses/staff_archive.py:208`) writes the role, clears `first_seen_at` (`:238`) and
  writes fresh `invite_permissions(role)` (`:239`). A restored person must sign in again.

### Hard-coded label lists and the refusal that goes

- `REVIEWER_ROLES` (`staff_tables.py:54`), `REVIEWERS_TAB_ROLES` / `REVIEWERS_TAB_KEYS`
  (`apps/scholarship/staff_permissions_admin.py:229-230`), `_refuse_unlisted` raising `would_leave_people`
  (`:233-243`).
- `STAFF_MENTOR_ROLES`, `MENTOR_LINK_ROLES` (`models_staff.py:31,37`), `TEAM_ROLES` (`staff_permissions.py:80`).

### Finance and view-only admin (S6 proper)

- API label reads (tests and migrations left out): `staff_permissions.py:80,87` (`TEAM_ROLES`, `PRESETS`),
  `staff_permissions_v2.py:169` (`V2_PRESETS`), `models_staff.py` (choices, `MENTOR_LINK_ROLES`),
  `staff_fence.py:14,20,25`, `views_staff.py:93,228`, `staff_lifecycle.py:47,52,226,298` (`ROLE_PAIRS`,
  `RETIRED_LABELS`), `staff_tables_admin.py:278`, `invitations.py:84,117`, `emails/reviewer_mail.py:135`. The
  `payments.py:434-439` lines are the historical SIGNATURE slots (`admin_signed_*`, `finance_signed_*`,
  `org_admin_signed_*`), which stay.
- Web: `lib/staffRole.ts:11-12,35`, `lib/roleBadge.ts:27`, `lib/profileCards.ts:114`, `lib/adminAuthCore.ts:20`,
  `lib/navigation.ts:49,53,120`, `lib/admin-api/admins.ts:18,435`, `lib/staffPermissions.ts`, `lib/scholarship.ts`,
  `content/manual/{index.ts,types.ts,faq.tsx,role-finance.tsx}`, `sandbox/consoleM8Surfaces.tsx`.
- `qc` is a legacy label too (`RETIRED_LABELS = ('finance', 'qc')`; owner ruling 8: "a QC person is a Reviewer with
  qc").
- **TD-632 remainder is smaller than the plan says.** `surface_gates.may_approve_platform_sponsors` (`:115`) already
  reads `sponsors.approve` AND `holds_org_admin_powers` (S2). The only label left is `is_lead_tier` inside
  `holds_org_admin_powers` (`staff_permissions.py:164-171`): it goes when Org admin becomes a stored membership.

### Pins

- `courses/tests/test_role_is_display_only.py`: 64 DISPLAY, 42 OVERRIDE, 10 GATE-LEFT entries (all TARGET rules,
  `GATE_LEFT_PINNED` `:512`); `in_reviewers` is allowlisted DISPLAY (`:170`) and in `LEAD_READS` (`:452`).
- `scholarship/tests/test_access_matrix.py`, `test_team_tables_matrix.py` (`AccessMatrix` `:365`,
  `test_the_declared_changes_are_what_staff_tables_says` `:437`), `test_m3_nobody_changes.py`,
  `test_m1a_member_access.py`, `test_m1a_remove_rules.py`, `test_m2c_members_lifecycle.py`,
  `test_s1b_reinvite_as_new.py`, `test_td860_invite_leaks.py`.

### Mentors (TD-NEW-S5a)

- S5 (mentor notes) is NOT on main: it sits on `origin/land/s5-mentor-notes`. Its debt entry is
  `TD-NEW-S5a` ("the Mentor role has no switches"); no `TD-919` exists on any branch yet. The lead numbers it when
  S5 lands. S6d below depends on S5 being live.

## The design

### Where membership lives (schema, S6a)

New table **`team_role_memberships`** (model `TeamRoleMembership`, `apps/courses/models_staff.py`), one row per
person per role JOINED:

| Column | Meaning |
|---|---|
| `partner_admin` FK (PROTECT) | the member |
| `role` | `admin` / `reviewer` / `org_admin` (choices; `mentor` stays on the mentor record, see below) |
| `joined_at`, `joined_by` (FK null) | the join (first sign-in on an invitation, or Add) |
| `left_at`, `left_by` (FK null) | NULL while in the role |
| `invitation` FK null | the invitation that brought them in, when it did |

- Partial unique: one OPEN row per (`partner_admin`, `role`) where `left_at IS NULL`. Rows are never deleted
  (history: who was a reviewer when). An archived person has every row closed.
- **Mentor stays where it is.** The Mentor role's membership is the mentor record (`mentors_now`), already stored and
  joined / ended explicitly. The label read inside `mentors_now` (`STAFF_MENTOR_ROLES`) is replaced by "is a member"
  (S6b).
- **Team membership itself** (= signed in) is `first_seen_at IS NOT NULL` on an active or suspended, non-archived
  row: no new column. The seed makes that true for everyone who has in fact signed in (count 2, Q3).
- `db_default`s and nullable columns so the old image keeps running between migrate and deploy.

### Invite > sign-in > membership > role (S6b)

1. **Invite.** The account row is still created at invite (the sign-in machinery needs it: the Supabase login, the
   temporary password, linking by exact email in `get_admin`, Resend, Cancel -> delete (Q2), restore). But it is a
   **bare account**: `role = 'member'` (no role), `permissions = []` (explicit empty, never NULL). The INTENDED role
   lives only on the `Invitation` row (`role`). No membership row exists. Mentor and source invites are unchanged
   (their role is the account KIND, not a team role).
2. **First sign-in.** In `AdminRoleView.get`, the first-seen UPDATE and the join run in ONE transaction, outside the
   best-effort block: `first_seen_at` is stamped, the open staff `Invitation` is accepted, and
   `membership.join(admin, invitation.role, by=invitation.invited_by, invitation=inv)` writes the membership row
   and stores that role's default switches explicitly (Q-switch defaults as the Add writes them today). The reply is
   built after the join, so the first page load already shows the role. A join failure refuses the sign-in with a
   retryable error; it never leaves a member half-joined.
3. **Before sign-in** the account holds no role and no key: every door refuses it (as `member` does today); it sits
   on no table, no chip, no Add sheet, no picker. It appears only under **Waiting to reply** (Q4).
4. **Org admin invite (super only):** the same order; the join writes an `org_admin` membership and the full stored
   set (`ORG_ADMIN_FULL`, as `invite_permissions` does today).
5. **Re-invite / restore** (`bring_back`, `restore`): write `role = 'member'`, `permissions = []`, and refresh the
   Invitation's intended role; never a membership. `bring_back`'s `first_seen_at`-NULL rule stays (it is an
   account rule, not a role rule); restore keeps clearing `first_seen_at`, so the restored person joins again at
   sign-in. Neither reads the label to decide a role.

### Join and Leave

- **Join** (Team -> Admins / Reviewers -> Add): offers MEMBERS only (signed in, active, not archived, not already in
  that role). The 2 Dec "pending invitee stays addable" is reversed (Q1). Writes the membership row and the role's
  default switches; an existing switch the person already holds is kept.
- **Leave** (Remove): closes the membership row and takes that role's switches off (the existing `_plan_remove`
  work checks stay: open cases, payment runs, the org admin's own Admins seat). A member left in no role stays a
  member with no access ("No group") until deleted; Delete with past records archives (R2 unchanged).
- **Unticking every switch never removes anyone** from a role: `would_leave_people` / `_refuse_unlisted` go,
  with `REVIEWERS_TAB_ROLES`. A Reviewer with every switch off is still listed on Reviewers.
- **The org admin's Admins seat:** an org admin is in the Org admin role; their Admins-table seat is shown from that
  membership (as `in_admins` does by tier today). Their own Admins seat still cannot be removed (`LEAD_FIXED`).
- Revoke (suspend) does not close memberships (R3: a suspended person keeps their roles; Restore gives them back);
  Delete closes all.

### Labels and tables from membership

- `staff_tables.in_admins / in_reviewers / tables` read open membership rows (one prefetched query per page; the
  frozen query budgets must hold). `is_lead_tier` reads the `org_admin` membership (S6c).
- Chips, the served `tables`, `row_fields`, `groups_to_leave`, `may_act`, the Reviewers list
  (`_reviewers`: membership `reviewer`, not `team_holding`), the web Admins table and `byCategory` all draw from the
  served membership, never from `role`.
- Role tables list MEMBERS of that role only. A never-signed-in or revoked-never-signed-in account appears on no
  role table. `not_arrived` / `not_arrived_revoked` refusals become unreachable on the tables and go (kept only on
  Cancel invitation's own `400 not_open`).

### Data steps (each: migrate-first, by hand, owner yes, counted read-only before and after)

- **D1 (S6a) — seed today's seats so no signed-in person changes access.**
  - For every non-archived row with `first_seen_at` set (active or suspended), insert one open membership per role
    the DERIVED rule gives today: `in_admins` -> `admin` (not for the lead tier), `in_reviewers` -> `reviewer`,
    lead tier -> `org_admin`. `joined_at` = `first_seen_at`, `joined_by` NULL.
  - **Switches are copied as held**: every key the person resolves to today is stored explicitly. TD-921's
    "Manage applications" key does not exist yet when D1 runs (owner order, 6 Dec: TD-921 comes after S6c), so
    D1 neither expects nor writes it. Rows with `permissions` NULL (preset by label) are materialised to the
    explicit list `resolve()` gives today. Nobody gains or loses a key.
  - Rows with `first_seen_at` NULL but evidence of sign-in (count 2): handled by Q3.
  - Pinned by a nobody-changes test: for every row, `effective_v2` and `tables()` before == after.
- **D2 (S6b) — accounts that never signed in.**
  - ACTIVE, never signed in, open invitation (a pending invitee): `role -> 'member'`, `permissions -> []`; the
    Invitation keeps the intended role; they join at sign-in. No access changes (they have never used it).
  - **Scope, from the counts:** D2 deletes the **1** inactive, never-signed-in row with no open invitation (plus the 1 archived one, below: 2 in all).
    The **3** with a live open invitation are NOT deleted: they become bare invitees (the bullet above) and join
    at sign-in; the org still wants them (owner saw this choice, 6 Dec). **Owner ruling, 6 Dec: yes** — D2 also
    deletes the **1** ARCHIVED never-signed-in row (archived by Cancel under S1b): under Q2 it is a record that
    should not exist. D2 therefore deletes exactly 2 rows (with their unused logins and invitations).
  - REVOKED (or active with NO open invitation), never signed in, not archived (includes a revoked invite with a
    mistyped email): **delete** them (owner ruling Q2, 6 Dec): the account row, its unused login and its
    invitation go. Nothing is archived: a person who never signed in was never a member, so there is no record to
    keep. Count 4 is the safety proof that none holds a case (work needs a role, but the old code gave invitees a
    role at invite); if count 4 is not zero, the lead shows the owner those rows by id before anything is deleted.
  - **From S6b on, Cancel invitation deletes** the never-signed-in account (row, login, invitation) instead of
    archiving it (replaces the 19 Nov S1b behaviour, TD-615). An archive stays only for a person who did sign in.
- **D3 (S6c) — finance and view-only admin.** `role='finance'` rows -> Admin membership (they already sit at
  Admins by key) and label `admin`; their keys already stored (S2 / 0097). `qc` rows -> label `reviewer` (they
  already hold `qc` and a Reviewer membership from D1). Open invitations carrying `finance` -> `admin`, `qc` ->
  `reviewer`. Then `finance` leaves `ROLE_CHOICES`.
- **D4 (S6d) — mentor switches.** Store the Mentor switch set (Q6) on every current mentor, all on.

### Finance and view-only admin retirement (S6c)

- Remove `finance` from `TEAM_ROLES`, `PRESETS`, `V2_PRESETS`, `ROLE_PAIRS`, `RETIRED_LABELS`, `staff_fence`,
  `invitations`, `views_staff`, `staff_lifecycle` (the role-change steps that only existed to switch in and out of
  finance), `MENTOR_LINK_ROLES`, `reviewer_mail`.
- "View-only admin" wording goes everywhere (CLAUDE.md, `docs/scholarship/role-matrix.md`, the manual).
- `is_lead_tier` reads the `org_admin` membership: closes TD-632; `holds_org_admin_powers` then has no label read.
- Web: `staffRole`, `adminStaff`, `roleBadge`, `profileCards` (the money chip from keys only), `adminAuthCore`,
  `navigation`, `admin-api/admins.ts` types, the manual (the finance chapter `role-finance.tsx` folds into the
  Admin chapter's Payments section), FAQ, and en / ms / ta strings (ms / ta through Sol).
- **What stays:** the signature columns (`admin_signed_*`, `finance_signed_*`, `org_admin_signed_*`,
  `finance_checked_*`) and the `admin_signed` / `finance_checked` statuses are historical data, re-commented as
  maker, checker and approver.

### Mentor switches (S6d, TD-NEW-S5a)

- A v2 key family for the Mentor role (Q6), default on, shown in a Mentor box on the person's Permissions tab;
  `effective_v2` (`staff_permissions_v2.py:315`) taught to read a mentor login (today "anyone else -> nothing",
  `:328`);
  `note_rights` (S5) and `mentor_desk.log_own_session` ask the keys on top of the assignment. Data step D4. Only
  after S5 is live.

## Tests (how the existing pins change)

- **`test_role_is_display_only.py`:** the `role` column is read only as the account KIND. `in_reviewers` leaves the
  allowlist (`:170`) and `LEAD_READS` (`:452`); `is_lead_tier` becomes a membership read, so the LEAD scan counts
  calls to it but none of them reads `role`; no `finance` string remains outside the signature slots; a new
  assertion: no module reads `REVIEWER_ROLES`, `REVIEWERS_TAB_ROLES` or `TEAM_ROLES` to decide a table. The
  GATE-LEFT 10 (TARGET rules) may stay, or fall where they read membership; the count only falls.
- **`test_team_tables_matrix.py`:** `test_the_declared_changes_are_what_staff_tables_says` is rewritten: a role's
  table comes from membership; a person with every switch off is still in the table (declared flip); holding an
  admin key no longer seats anyone at Admins (declared flip: today a key seats; after, only a join does).
- **`test_access_matrix.py` / `access_world.py`:** new callers: `invitee_pending` (account, no sign-in),
  `member_no_role`, `reviewer_all_off` (in Reviewers, every switch off). Every door: the pending invitee and the
  no-role member are refused everywhere except profile / sign-in / role; `reviewer_all_off` is refused every
  Reviewer door but listed on Reviewers.
- **New `test_s6_nobody_changes.py`:** across D1 / D3, for every signed-in row: `effective_v2`, `page_keys`, the
  served `tables` equal a frozen copy; the ONLY differing rows are the never-signed-in ones, listed.
- **New invite-order tests:** invite writes no membership and no key; first sign-in writes exactly one membership
  (the invited role) and its defaults, in one transaction (a failure leaves nothing half-done); a second sign-in
  writes nothing; a cancelled or expired invitation joins nothing; restore and re-invite write no membership.
- **Add sheet:** offers members only (reverses `3a64b2754`'s pinned tests in `TeamTables` / `team/page.test.tsx`
  and the candidate tests; declared, never silent).
- **Remove / Leave:** closes the row, takes the switches off, keeps history; the dead seat case (revoked,
  never signed in) is not on any table after D2.
- **`test_m1a_*`, `test_m2c_members_lifecycle.py`, `test_s1b_reinvite_as_new.py`, `test_td860_invite_leaks.py`:**
  kept green; fixtures that relied on label seating move to `make_working_admin` + a join.
- **Web:** `adminStaff.byCategory`, the Team page, `TeamAddSheet`, `roleIsDisplayOnly`; `roleBadge` / `staffRole`
  without finance.

## Clashes with TD-921 (the Misc lane's "Manage applications" key)

TD-921 adds a new key (close before and after award, reopen, extra uploads; "Reject applications" stands alone), a
data step copying it to every `students.approve` holder, and named upload-limit constants.

| TD-921 file | Touched here? | Which part, and why |
|---|---|---|
| `courses/staff_permissions_v2.py` | yes | S6c: `V2_PRESETS` loses `finance`. S6d: the Mentor key family and `effective_v2` for a mentor login. S6b: the role defaults a join writes are read from here |
| `courses/staff_permissions.py` | yes | S6a: `resolve` / `_stored_set` stop treating NULL as "the preset of the label". S6c: `TEAM_ROLES`, `PRESETS` lose `finance`; `is_lead_tier` reads membership |
| `permissionLayout.ts` | S6d only | the Mentor box |
| en / ms / ta messages | S6b, S6c, S6d | Add sheet / Waiting wording, finance strings removed, Mentor switch names |
| Guide / FAQ | S6c, S6d | the finance chapter folds into Admin; Mentor switches |
| `lifecycle.py`, `verdict.py`, `resolution.py`, `document_replace.py` | no | |

**Sequencing (owner, 6 Dec 10:35, through the lead).** The order is **S6a -> S6b -> S6c -> TD-921**. S6d stays
after S5 and S6b are live and does not touch TD-921. Why: S6c rewrites the role defaults; TD-921 adds a new switch,
so building it after S6c sets its defaults once, on the new model.

- S6a does not wait for TD-921: it waits only for the owner's rulings and the yes for each data step.
- D1 copies switches as held, without TD-921's key (it does not exist yet).
- **S6c adds NO "Manage applications" switch.** Close, reopen and extra uploads stay under their current switches;
  TD-921 adds its key later, on the membership model, and its own data step reads the explicit lists S6a stored.
- TD-921's builder starts from main after S6c is live, so the two lanes never edit the key files at the same time.

## Build in four parts, each landable alone

| Part | What | Data step | Hours | Lands after |
|---|---|---|---|---|
| **S6a** | `team_role_memberships` table; D1 seed; join / leave write the row beside today's label (dual write); NULL-preset materialised; a drift test (membership == derived tables for every row). Readers unchanged: nobody sees a change | D1 | ~7 | owner rulings |
| **S6b** | Invite order (bare account, join at first sign-in, transaction); Add sheet members only; tables, chips, lists, plan add / remove, `groups_to_leave`, `mentors_now` from membership; `REVIEWER_ROLES`, `REVIEWERS_TAB_ROLES`, `would_leave_people` gone; re-invite / restore; Waiting to reply; D2 | D2 | ~14 | S6a live |
| **S6c** | Finance, QC label and view-only admin retired (S6 proper); `is_lead_tier` on membership (TD-632); manual, FAQ, strings | D3 | ~8 | S6b live |
| **S6d** | Mentor switches (TD-NEW-S5a) | D4 | ~6 | S5 live and S6b live |
| | **Total** | | **~35** (plan S6 ~8) | |

Each part includes its review round (auth: an Opus adversarial review on S6a, S6b, S6c). S6b is the large one; if
it passes 120k for its builder, split it at "server (invite order + membership readers)" / "web (Add sheet, tables,
Waiting) + D2".

**Freeze-safety:** S6a has no visible change (schema, seed, a dual write). S6b changes who appears where, and
reverses a 2 Dec ruling: a full publish with a phone check. S6c is auth-adjacent (lead tier). None touches money
gates (Payments switches are read as today; signature columns untouched).

## OWNER: questions (plain words, with a recommendation each)

**Rulings (owner, 6 Dec, direct):** Q1 = **yes**. Q2 = **delete, do not archive**: "Someone who has never signed in
would never become a member; so there is nothing to archive. And they would have no work assigned to them either.
Work can only be assigned to someone with a role. If the invited guest fails to sign in and the invite is
cancelled, the record should be deleted at that superficial level." Q3, Q4, Q5, Q6, Q7, Q8 = **yes, as recommended** (owner, 6 Dec, direct). All eight ruled: the build may start once the lead agrees the counts and each data step gets its own yes.

1. **The Add list.** On 2 Dec we decided that someone who has been invited but has not yet signed in can still be
   added to Admins or Reviewers (shown as "Not signed in yet"). Under your new rule they are not a team member yet,
   so they cannot be added to anything. Shall we take them off the Add list? *Recommended: yes.* They join the role
   they were invited to the moment they first sign in; after that they appear on the Add list for any other role.
2. **People who were invited, were then switched off, and never signed in** (for example a revoked invite with a
   mistyped email). Today some still sit on the Reviewers table and cannot be removed. Shall we archive them (keep
   the record, free the email address, off every table), the same as cancelling an invitation does now?
   *Recommended: yes, archive them,* except anyone who still has work waiting (the lead lists those for you first).
3. **People who used the system before we started recording sign-ins.** A few older accounts may have been used
   without a "first signed in" date. Shall we treat anyone with any record of using the system (a last-visit date, or
   work done) as signed in, so they keep their place? *Recommended: yes.* Anyone with no record at all is treated as
   not yet signed in, and the lead shows you the count first.
4. **What "Waiting to reply" shows.** *Recommended:* everyone invited who has not signed in yet, with the role they
   were invited to and whether the invitation is still open, has run out, or had no reply. A cancelled invitation
   leaves the list. Nobody waiting appears on Admins, Reviewers or the Add list.
5. **A reviewer with every switch off.** Today the system refuses to switch off both "Review assigned students"
   and "Quality check", because the person would vanish from the screen. Under your rule they stay a Reviewer with
   no powers. Shall we allow it? *Recommended: yes.* They stay listed on Reviewers, can do nothing there, and leave
   only when someone presses Remove.
6. **Mentors' switches.** Mentors have no switches today; everything comes from being assigned to a scholar.
   *Recommended:* reading their own scholars' files comes with the Mentor role (always), plus two switches, both on
   by default for every current mentor: "Log meetings and concerns" and "Add activity notes". Built after the
   mentor notes work (S5) is live.
7. **Finance and Quality control labels.** The few people still labelled "Finance" or "Quality control" become
   plain Admins and Reviewers, keeping exactly the switches they hold today. *Recommended: yes* (your 18 Nov rule);
   nobody gains or loses anything.
8. **Holding an Admin switch no longer makes someone an Admin.** Today a person who is given an Admin switch
   appears in the Admins table by that alone. Under your rule only joining puts them there. Everyone in Admins today
   stays there (we record them as joined). *Recommended: yes;* from then on, to give someone Admin powers you first
   add them to Admins.

## Production counts (read-only, lead fills; counts only, no PII)

```sql
BEGIN READ ONLY;
-- 1. accounts by role label and state (team kinds only)
SELECT role, is_active, archived_at IS NOT NULL AS archived, first_seen_at IS NOT NULL AS signed_in, count(*)
  FROM partner_admins WHERE role IN ('admin','finance','qc','reviewer','org_admin','member')
 GROUP BY 1,2,3,4 ORDER BY 1,2,3,4;
-- 2. Q3: no first-seen stamp but some sign of use
SELECT count(*) FROM partner_admins
 WHERE archived_at IS NULL AND first_seen_at IS NULL AND last_seen_at IS NOT NULL
   AND role IN ('admin','finance','qc','reviewer','org_admin','member');
-- 3. Q2 / D2: never signed in, not archived, by active state and whether an invitation is still open
SELECT pa.is_active, EXISTS (SELECT 1 FROM invitations i WHERE i.partner_admin_id = pa.id
         AND i.accepted_at IS NULL AND i.revoked_at IS NULL) AS open_invite, count(*)
  FROM partner_admins pa
 WHERE pa.archived_at IS NULL AND pa.first_seen_at IS NULL
   AND pa.role IN ('admin','finance','qc','reviewer','member') GROUP BY 1,2;
-- 4. of count 3, those holding any case (any status)
SELECT count(DISTINCT pa.id) FROM partner_admins pa JOIN scholarship_applications a ON a.assigned_to_id = pa.id
 WHERE pa.archived_at IS NULL AND pa.first_seen_at IS NULL;
-- 5. D1 / S6a: signed-in team rows whose permissions are NULL (held by label preset)
SELECT role, count(*) FROM partner_admins
 WHERE archived_at IS NULL AND first_seen_at IS NOT NULL AND permissions IS NULL
   AND role IN ('admin','finance','qc','reviewer','org_admin') GROUP BY 1;
-- 6. Q7 / D3: open invitations carrying a legacy role
SELECT role, count(*) FROM invitations WHERE audience = 'staff' AND accepted_at IS NULL AND revoked_at IS NULL
   AND role IN ('finance','qc') GROUP BY 1;
-- 7. Q6 / D4: active mentor records with a login
SELECT count(*) FROM partner_admins pa JOIN mentors m ON m.id = pa.mentor_id
 WHERE pa.is_active AND m.deactivated_at IS NULL;
COMMIT;
```

Count 8 (Q8, who sits at Admins by key alone and in which roles) is the D1 dry run's own report: the seed script
prints per-role totals from the derived rule before writing. Table names checked on `43ab1877a`:
`partner_admins`, `invitations`, `scholarship_applications`, `mentors`.

| # | Result (lead, live, read-only, 6 Dec) |
|---|---|
| 1 | admin active signed-in 2; finance active signed-in 1; org_admin active signed-in 2; reviewer active signed-in 39; reviewer active NOT signed-in 3; reviewer inactive NOT signed-in 1; reviewer inactive ARCHIVED NOT signed-in 1. No qc, no member rows |
| 2 | 0 (Q3 changes nobody) |
| 3 | inactive, no open invite: 1 (the stuck seat); active, open invite: 3 (pending invitees) |
| 4 | 0 (D2 safety passes) |
| 5 | reviewer 37 (D1 materialises these); no other role |
| 6 | 0 |
| 7 | 3 |

## Debt

- **Closes:** TD-663 (S6c), TD-632 (S6c), TD-NEW-S5a (S6d).
- **New, `TD-NEW-S6a` (low):** the `role` column survives as the account KIND (super, partner, source partner,
  mentor login, team account `member`) plus a legacy mirror of a team member's last-joined role. Replace it with a
  real `kind` column and drop the mirror; touches the 64 DISPLAY reads.
- **New, `TD-NEW-S6b` (low):** `first_seen_at` now means "member since"; its "NULL is not recorded" comment
  (`models_staff.py:198-208`) is rewritten by S6b, and the reports that read it as telemetry are checked.

## Out of scope

The thank-you `scan_result` (Q4, 19 Nov). Money gates (S2 / S3 done). TD-921 itself. TD-353, TD-591/592, TD-613
(stranded cases; unchanged by leaving). A student view of the activity log. Renaming the `role` column.

## Risks

- **Someone loses access at the seed.** D1 copies the derived rule exactly, and the nobody-changes pin compares
  every row; the seed runs as a dry run first with per-role totals.
- **A half-joined first sign-in.** The join runs in the first-seen transaction, not in the best-effort block; a
  failure refuses with a retryable error and writes nothing.
- **An invitee reaching a door before joining.** The bare account holds no key; the access matrix's
  `invitee_pending` caller proves every door refuses.
- **Query budgets.** Membership reads are one prefetched query per list; the frozen budgets (Reviewers list, staff
  list census) must hold without raising.
- **Two lanes in the key files.** S6a, S6b, S6c first; TD-921 after S6c is live (see Clashes).
- **The org admin's tier moving to membership (S6c).** Every `is_lead_tier` caller is unchanged; only the
  definition moves; the LEAD_READS scan counts stay; an Opus adversarial review.

## Build order

1. Owner rulings Q1 to Q8; the lead fills the counts.
2. S6a: model + migration (schema), dual write in Add / Remove / Delete, the materialising of NULL lists, the drift
   test, then D1 (dry run, owner yes, run, counts).
3. S6b: invite order and first-sign-in join; membership readers (server); Add sheet, tables, Waiting (web); label
   lists and `would_leave_people` gone; D2.
4. S6c: finance / QC label / view-only admin; `is_lead_tier`; manual, FAQ, strings (Sol); D3. No "Manage
   applications" switch.
5. TD-921 (Misc lane, after S6c is live): the "Manage applications" key on the new model.
6. S6d (after S5 and S6b live; independent of TD-921): Mentor switches; D4.
7. Each part: decisions entry (after the rulings), CHANGELOG, role matrix, debt; gates; fresh review plus an Opus
   adversarial review (auth).

## Gates

- api: full pytest on `/Users/elanjelian/.venvs/halatuju-py311` (`-n auto` through `test_queue`), `manage.py
  check`, `makemigrations --check`; `test_role_is_display_only`, `test_access_matrix`, `test_team_tables_matrix`,
  `test_m3_nobody_changes`, the new `test_s6_nobody_changes`, `test_technical_debt_register` green.
- web: `npm run gates`, `bundle-budget --gate`, `mobile-check` on Team (Admins, Reviewers, Add sheet) and
  Invitations (`.env.local` symlinked in the worktree).
- Production: read-only counts before and after each data step; Security Advisor 0 errors.
- No budget, floor or ledger raised.

## Phone check (proposed)

- **S6a:** nothing visible: Team -> Admins and Reviewers show the same people as before.
- **S6b:** invite a test address as a Reviewer: it shows only under Waiting to reply, not on Reviewers, not on the
  Add list. Sign in as it: it appears on Reviewers with Review on. Switch off every Reviewer switch for someone: they
  stay listed. The old dead seat is gone from Reviewers.
- **S6c:** no "Finance" anywhere on Team, the badge or the manual; an Admin with Payments switches still prepares /
  approves as before; an org admin still sees everything they did.
- **S6d:** a mentor's Permissions tab shows two Mentor switches, both on; switch "Add activity notes" off: they can
  no longer add a note but still read and log meetings.

## File budget

About 45 files across the four parts (S6a ~10: model, migration, data script, staff_tables_admin, staff_archive,
staff_reinvite, staff_permissions, 3 tests; S6b ~18: views_admin, staff_reinvite, staff_archive, staff_tables,
staff_tables_admin, staff_permissions_admin, reviewers, models_staff, invitations, Team page, TeamTables,
adminStaff, admins.ts, messages x3, tests; S6c ~14: the finance list above plus the manual; S6d ~8). Each part sits
well under the 40-file sprint cap.
