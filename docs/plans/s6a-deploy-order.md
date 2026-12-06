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
`org_admin` row is not part of this. Its NULL stays the fail-safe full set (`ORG_ADMIN_KEYS`). Mentor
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
- Rows that were NULL before S6a stay NULL until D1. An unchanged editor save writes nothing
  (#39 S4 fix 10), so it does not fill them either.

## (b) D1 fills the NULLs (on the owner's yes)

This runs after the S6a image is live and the phone check has passed, and only on the owner's direct
yes. It is a production write, so it follows `docs/deployment.md`: one transaction. It is idempotent:
it touches only rows that are still NULL, so a second run updates 0. It covers archived and suspended
rows too, because S6a-flip changes how every row is read and a Restore rewrites the keys anyway.
The preset lists are in catalogue order, exactly as `preset_for` returns them.

```sql
BEGIN;
UPDATE partner_admins SET permissions = '["review"]'::jsonb
 WHERE role = 'reviewer' AND (permissions IS NULL OR permissions = 'null'::jsonb);
UPDATE partner_admins SET permissions = '["see_all", "qc"]'::jsonb
 WHERE role = 'qc' AND (permissions IS NULL OR permissions = 'null'::jsonb);
UPDATE partner_admins SET permissions = '["see_all", "scholars", "spending", "payments_prepare"]'::jsonb
 WHERE role = 'admin' AND (permissions IS NULL OR permissions = 'null'::jsonb);
UPDATE partner_admins SET permissions = '["payments_approve"]'::jsonb
 WHERE role = 'finance' AND (permissions IS NULL OR permissions = 'null'::jsonb);
-- Read the four row counts. Each must match the counts from step (c) taken just before. COMMIT only then.
COMMIT;
```

Before any write, the builder of the D1 command (stage S6a-4) must check these lists against
`staff_permissions.PRESETS` in the code being deployed. A preset that changes later would make the
SQL out of date. `staff_permissions` stays unchanged by D1.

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
