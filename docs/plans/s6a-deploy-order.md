# S6a deploy order: explicit key lists, and when NULL changes meaning

ACCESS-BY-SWITCHES S6a (6 Dec 2026). Brief: `docs/plans/2026-12-06-s6-membership-brief.md`.
This note covers the design change the lead made on 6 Dec for stage S6a-3. It sets the order in which
NULL `partner_admins.permissions` rows stop meaning "the role's preset".

**Migration:** S6a's migration is `courses/0103` (the `team_role_memberships` table). Renumber against origin/main just before push.

## The rule in one line

In S6a every writer stores a team role's keys as an explicit list, the preset included. NULL still
reads as the role's preset. NULL changes meaning only in the later small step "S6a-flip", and only
after the old NULL rows are filled (D1) and a read-only check counts 0 of them.

Team roles are `admin`, `finance`, `qc` and `reviewer` (`staff_permissions.TEAM_ROLES`). An
`org_admin` row is not part of the flip: its NULL stays the fail-safe full set when read. D1 still writes
a NULL `org_admin` row out as that full set (`staff_permissions_v2.ORG_ADMIN_FULL`; live count 0). Mentor
logins, "No group" members, partners and source users hold no key and keep NULL.

## (a) S6a ships with NULL still meaning the default (no hazard)

- `staff_permissions.resolve` still turns NULL into `preset_for(role)` for a team member.
- `staff_permissions.team_holding` keeps its NULL half (the SQL filter by role).
- The pin test `apps/courses/tests/test_s6a_explicit_lists.py::NullStillMeansThePresetTest` proves both.
- The writers changed in S6a-3 now store `list(preset_for(role))` (with any v2 keys) where they used to
  store NULL. Those writers are:
  - `staff_tables_admin` (`_stored_set`, `_plan_add`, `_v2_part`)
  - `staff_permissions_admin.plan_change`
  - `staff_lifecycle.change_role`
  - `staff_tables.invite_permissions`, which covers a new invitation, `staff_reinvite` and
    `staff_archive.restore`
  - the Django admin's `save_model`

  An explicit preset list resolves exactly as NULL does (`test_the_written_preset_reads_exactly_as_null`),
  so nobody gains or loses a key.
- `is_custom` now treats a stored list holding exactly the role's preset (in any order) as NOT custom.
- ⚠ **Old image, display only:** the image before S6a reads any non-NULL list as "custom". In the
  window between the S6a deploy and any rollback, a preset row written by the new image would show
  the Custom badge on the old image. Access does not change. This is why D1 runs only after the S6a
  image is live, and never while a rollback to the old image is being considered.
- **Owner's phone check: the Custom badge disappears on rows whose switches equal the role preset.** A row
  already stored as a list exactly equal to its role's preset (for example a finance row holding only
  `payments_approve`) showed the Custom badge before S6a, because any non-NULL list did. From S6a it shows no
  badge. This is an intended correction (the switches are the preset), not a regression: nobody's keys
  change. Pinned by `test_s6a_explicit_lists::IsCustomTest::test_a_stored_list_equal_to_its_preset_loses_the_custom_badge`.
- Rows that were NULL before S6a stay NULL until D1. An unchanged editor save writes nothing
  (#39 S4 fix 10), so it does not fill them either.

## (b) D1 fills the NULLs and seeds the memberships (on the owner's yes)

This runs after the S6a image is live and the phone check has passed, and only on the owner's direct
yes. It is a production write, so it follows `docs/deployment.md`: one transaction.

**The route is the management command** `seed_role_memberships` (stage S6a-4), through the
`release-decisions` job with an args override (the recipe in `docs/deployment.md`):

1. `python manage.py seed_role_memberships --dry-run` writes nothing. It prints the membership totals per
   role by the derived rule, by label (the brief's count 8), the NULL rows it would fill per role, any row
   whose keys are neither NULL nor a list (left alone; expect none) and the memberships it would open.
   Expect reviewer 37 to fill and nothing else (count 5, 6 Dec). The membership totals are count 8: the lead
   reads them against count 1 (signed-in, not archived: admin 2, finance 1, org_admin 2, reviewer 39).
2. On the owner's yes, `python manage.py seed_role_memberships`. One transaction:
   - (a) every row whose `permissions` is NULL (SQL NULL or JSON null), archived and suspended included:
     a team role gets `list(preset_for(role))`, an `org_admin` gets `ORG_ADMIN_FULL`. One
     `staff_permission_changes` row each: kind `edit_null`, `before` = `after` = that list,
     `changed_by_email` '', `changed_by_role` 'migration' (the 0098 pattern). The write requires the row
     still NULL at that moment (`STILL_NULL`), so a permission edit saved since the read stands, with no
     audit row and no count for it. These rows change no key, so the person page's Changes list does not
     show them (`_permission_history` skips a row with nothing added or removed, before its limit).
   - (b) for every non-archived row with `first_seen_at` set: `staff_membership.sync`, then each seeded
     membership's `joined_at` set to the person's `first_seen_at` (`joined_by` NULL).
   It is idempotent: a second run fills 0 rows and opens 0 memberships. Its dry run after the write must
   show "to fill: none" and "to open: none".

TD-921's "Manage applications" key does not exist yet: the command never writes it. Nobody gains or loses a
key (`test_s6_nobody_changes`, `test_s6a_d1_seed`).

**The SQL equivalent of part (a)**, for the record or a by-hand run. It fills the keys only; the memberships
need the command. The preset lists are in catalogue order, exactly as `preset_for` returns them, and
`test_s6a_d1_seed::DeployOrderSqlTest` pins every list below to the code (a preset that changes later turns
that test red, so the SQL cannot go stale silently).

```sql
BEGIN;
WITH plan AS (
  SELECT id, email, owning_organisation_id, role,
         CASE role
           WHEN 'reviewer'  THEN '["review"]'::jsonb
           WHEN 'qc'        THEN '["see_all", "qc"]'::jsonb
           WHEN 'admin'     THEN '["see_all", "scholars", "spending", "payments_prepare"]'::jsonb
           WHEN 'finance'   THEN '["payments_approve"]'::jsonb
           WHEN 'org_admin' THEN '["see_all", "scholars", "qc", "spending", "award_withdraw_approve", "invitations.view", "invitations.edit", "team.view", "sources.view", "sources.edit", "sponsors.view", "sponsors.edit", "sponsors.approve", "billing.view", "requests.view", "requests.edit", "settings.edit", "scholars.approve", "students.edit", "students.approve", "contracts.view", "contracts.edit", "programmes.edit", "announcements.view", "announcements.edit", "surveys.view", "surveys.edit", "development.view", "development.edit", "mentoring.view", "mentoring.edit", "organisation.admin"]'::jsonb
         END AS after
    FROM partner_admins
   WHERE role IN ('admin', 'finance', 'qc', 'reviewer', 'org_admin')
     AND (permissions IS NULL OR permissions = 'null'::jsonb)
), filled AS (
  UPDATE partner_admins p SET permissions = g.after
    FROM plan g
   WHERE p.id = g.id
     AND (p.permissions IS NULL OR p.permissions = 'null'::jsonb)
  RETURNING p.id, p.email, p.owning_organisation_id, p.role, g.after
)
INSERT INTO staff_permission_changes (target_id, target_email, organisation_id, kind, role, before,
                                      after, changed_by_email, changed_by_role, created_at)
SELECT id, COALESCE(email, ''), owning_organisation_id, 'edit_null', role, after, after, '', 'migration', now()
  FROM filled;
-- Read the row count. It must match the counts from step (c) taken just before. COMMIT only then.
COMMIT;
```

The UPDATE re-checks that the row is still NULL, exactly as the command does (`STILL_NULL`, S6a review F2):
a permission edit saved between the read and the write is never overwritten, and the audit row is written
only for a row the UPDATE actually changed (`RETURNING`). `DeployOrderSqlTest` pins the condition.

`staff_permissions` stays unchanged by D1.

**Before D1 (read-only, S6a re-review):** the Changes list now hides any audit row that changes no key. Confirm
no such row is already live, so nobody's list shrinks: `BEGIN READ ONLY; SELECT count(*) FROM
staff_permission_changes WHERE kind <> 'role_change' AND before @> after AND after @> before; COMMIT;`, expect 0.
If it is not 0, tell the owner those blank lines will disappear and add it to the phone check.

**If D1 errors:** a sign-in racing D1 for the same person can hit the one-open-row index and roll the whole
run back. Nothing is half-written (one transaction) and D1 is idempotent: run it again.

## (c) The lead checks, read-only, that 0 team NULLs are left

This runs before D1 (for the counts) and again after it. Read-only probe only: `BEGIN READ ONLY`,
counts only, from a scratchpad script. Never `set_session(readonly=True)` through the pooler.

```sql
BEGIN READ ONLY;
SELECT role, count(*) AS left_null
  FROM partner_admins
 WHERE role IN ('admin', 'finance', 'qc', 'reviewer')
   AND (permissions IS NULL OR jsonb_typeof(permissions) <> 'array')
 GROUP BY role
 ORDER BY role;
ROLLBACK;
```

S6a-flip may start only when this returns no rows (0 for every team role).

## (d) Later: S6a-flip (described here, not built in S6a)

S6a-flip is a small step of its own, after (c) reads 0. It does three things:

1. **NULL means no switches.** In `resolve`, a team member's NULL returns `()`, not `preset_for(role)`.
   The `org_admin` fail-safe is unchanged. `team_holding` loses its NULL half and reads the stored
   lists only. `is_custom` keeps the S6a list comparison.
2. **A DB guard,** so a NULL can never come back for a team role. Use an additive check constraint,
   as a migration, applied migrate-first:

   ```sql
   ALTER TABLE partner_admins ADD CONSTRAINT partner_admin_team_keys_listed
     CHECK (role NOT IN ('admin', 'finance', 'qc', 'reviewer')
            OR (permissions IS NOT NULL AND jsonb_typeof(permissions) = 'array')) NOT VALID;
   ALTER TABLE partner_admins VALIDATE CONSTRAINT partner_admin_team_keys_listed;
   ```

   A plain NOT NULL on the column would not work, because mentor, member, partner, source and
   org_admin rows keep NULL.
3. **Tests.** Replace the S6a pin (`NullStillMeansThePresetTest`) with its flipped twin, so a NULL
   team row resolves to nothing. Move the test fixtures that still write NULL for a team role
   (`make_admin(..., permissions=None)` and the `pre_m2b` shapes) to explicit lists.

The flip needs the owner's phone check, because it is an access change.
