"""TD-921 (owner "921 ok", 6 Dec 2026): the new switch "Manage applications" (`students.manage`) takes over
from `students.approve` (now "Reject applications", reject only) every close (before and after the award),
reopen and cancel-reopen, and the writes on a case that ended before the award. Nobody loses close: this data
step APPENDS `students.manage` to every row whose value is a JSON list holding `students.approve` and not the
key, whatever its role among the staff roles (organisation admins stored by 0098, team rows, a leftover retired
label, a bare member row). It REMOVES NOTHING. Active, revoked, archived and pending alike.

THE MENTOR PART STAYS LAST AND UNTOUCHED (S6d). A list may end with a Mentor part (`mentor.stored` and the
`mentor.*` keys). The key is INSERTED BEFORE the first Mentor entry, never after it, and no entry moves; a list
without one gets the key at its end.

Left alone: NULL or non-list rows (an organisation admin's NULL reads `ORG_ADMIN_V2`, which now holds the key;
expect 0 written for them), supers, partners, mentors' and source users' logins, and a row already holding the
key. A REVIEWER-ONLY row holding `students.approve` (the API lets one be stored) gains the key too: known and
accepted at "921 ok", NOT a stop.

INVISIBLE TO THE OLD IMAGE: it reads only `GRANTABLE_V2` (`stored_v2`) and `ORG_ADMIN_V2` (`org_admin_v2`)
keys, and the old image's sets do not hold `students.manage`. So the first run can go straight BEFORE the
publish. Re-run the DATA block ONCE after the new image carries all traffic, bounded by the cutover, to catch a
row the old image gave `students.approve` in the gap; then never again (an org admin may switch Manage off).

THE RE-RUN IS BOUNDED BY THE CUTOVER (0101's rule). The first run sets `cut` to NULL (every row). The re-run sets
it to the CUTOVER, and then a row touched since is SKIPPED: created since, not signed in before it, or with any
`staff_permission_changes` row since. Under the new image those rows mean what an org admin chose, and a re-run
must not undo that. The RE-RUN PRE-CHECK lists them first.

THE AUDIT STAYS TRUTHFUL. Each row changed gets one `staff_permission_changes` row: kind 'edit', the list before
and after, `changed_by_email` '' and `changed_by_role` 'migration'. The constants are FROZEN here (a migration
never imports app code); `test_td921_migration_0106` proves they equal the live ones and pins the SQL's text to
`plan_row` (the test database cannot run jsonb).

WRITTEN AND TESTED ONLY. Never applied anywhere but the test database until the owner's yes. SQL, by hand, with
the owner's yes: the PRE-CHECK (the lead reports counts only, never names or emails), then the DATA block with
`cut` NULL (it writes the ledger row in the same transaction), straight before the publish; after the new image
carries all the traffic, the RE-RUN PRE-CHECK and the DATA block once more with `cut` set to the cutover, then
the POST-DEPLOY CHECK with the same cutover.

PRE-CHECK (read-only), counts only, BY SEAT (open `team_role_memberships` rows): the rows the DATA block will
write, by role, whether active and seats; the REVIEWER-ONLY ones among them (accepted, not a stop); how many of
them carry a Mentor part; the organisation admin rows that are NULL or not a list (read the key, written 0);
the ledger (0105 listed, 0106 not).
    BEGIN READ ONLY;
    SELECT a.role, a.is_active,
           COALESCE((SELECT string_agg(m.role, '+' ORDER BY m.role) FROM team_role_memberships m
                      WHERE m.partner_admin_id = a.id AND m.left_at IS NULL), '(none)') AS seats, count(*)
      FROM partner_admins a
     WHERE role IN ('org_admin','admin','reviewer','member','finance','qc') AND jsonb_typeof(permissions) = 'array'
       AND permissions ? 'students.approve' AND NOT permissions ? 'students.manage'
     GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;
    SELECT 'reviewer_only' AS seat, a.is_active, count(*) FROM partner_admins a
     WHERE role IN ('org_admin','admin','reviewer','member','finance','qc') AND jsonb_typeof(permissions) = 'array'
       AND permissions ? 'students.approve' AND NOT permissions ? 'students.manage'
       AND EXISTS (SELECT 1 FROM team_role_memberships m
                    WHERE m.partner_admin_id = a.id AND m.left_at IS NULL AND m.role = 'reviewer')
       AND NOT EXISTS (SELECT 1 FROM team_role_memberships m
                        WHERE m.partner_admin_id = a.id AND m.left_at IS NULL AND m.role <> 'reviewer')
     GROUP BY 1, 2;
    SELECT 'with_mentor_part' AS shape, count(*) FROM partner_admins
     WHERE role IN ('org_admin','admin','reviewer','member','finance','qc') AND jsonb_typeof(permissions) = 'array'
       AND permissions ? 'students.approve' AND NOT permissions ? 'students.manage'
       AND permissions ?| ARRAY['mentor.stored','mentor.assigned','mentor.super'];
    SELECT 'org_admin_not_a_list' AS shape, is_active, count(*) FROM partner_admins
     WHERE role = 'org_admin' AND (permissions IS NULL OR jsonb_typeof(permissions) <> 'array') GROUP BY 1, 2;
    SELECT name FROM django_migrations
     WHERE app = 'courses' AND name IN ('0105_retire_finance_qc_labels', '0106_grant_students_manage');
    COMMIT;

DATA block (one transaction, the ledger row included; a row holding the key is not written again and gets no
audit row, and the ledger row is written once). `cut`: NULL on the first run; on the re-run the cutover, e.g.
`TIMESTAMPTZ '2026-12-11 11:00:00+08'`. `holders` is MATERIALIZED so the element walk only ever reads a list;
`at` is the 0-based index of the first Mentor entry (NULL: none, append):
    BEGIN;
    WITH cut AS (SELECT NULL::timestamptz AS at),
    eligible AS (
      SELECT a.* FROM partner_admins a, cut
       WHERE cut.at IS NULL
          OR (a.created_at < cut.at AND a.first_seen_at < cut.at
              AND NOT EXISTS (SELECT 1 FROM staff_permission_changes c
                               WHERE c.target_id = a.id AND c.created_at >= cut.at))
    ), holders AS MATERIALIZED (
      SELECT id, email, owning_organisation_id, role, permissions FROM eligible
     WHERE role IN ('org_admin','admin','reviewer','member','finance','qc') AND jsonb_typeof(permissions) = 'array'
       AND permissions ? 'students.approve' AND NOT permissions ? 'students.manage'
    ), plan AS (
      SELECT h.id, h.email, h.owning_organisation_id, h.role, 'edit' AS kind, h.permissions AS base,
             CASE WHEN m.at IS NULL THEN h.permissions || '["students.manage"]'::jsonb
                  ELSE jsonb_insert(h.permissions, ARRAY[m.at::text], '"students.manage"'::jsonb) END AS after
        FROM holders h
        LEFT JOIN LATERAL (SELECT min(x.n) - 1 AS at
                             FROM jsonb_array_elements_text(h.permissions) WITH ORDINALITY x(k, n)
                            WHERE x.k IN ('mentor.stored','mentor.assigned','mentor.super')) m ON true
    ), audit AS (
      INSERT INTO staff_permission_changes (target_id, target_email, organisation_id, kind, role, before,
                                            after, changed_by_email, changed_by_role, created_at)
      SELECT id, COALESCE(email, ''), owning_organisation_id, kind, role, base, after, '', 'migration', now()
        FROM plan
    )
    UPDATE partner_admins p SET permissions = g.after FROM plan g WHERE p.id = g.id;
    INSERT INTO django_migrations (app, name, applied)
    SELECT 'courses', '0106_grant_students_manage', now()
     WHERE NOT EXISTS (SELECT 1 FROM django_migrations
                        WHERE app = 'courses' AND name = '0106_grant_students_manage');
    COMMIT;

RE-RUN PRE-CHECK (read-only, before the re-run; `cut` = the cutover). The rows touched since the cutover, by id
(no name), each EXPECTED TO BE SKIPPED: they keep what an org admin chose.
    BEGIN READ ONLY;
    WITH cut AS (SELECT TIMESTAMPTZ '2026-12-11 11:00:00+08' AS at)
    SELECT a.id, a.role, a.is_active,
           a.created_at >= cut.at AS created_since,
           a.first_seen_at IS NULL OR a.first_seen_at >= cut.at AS not_seen_before,
           EXISTS (SELECT 1 FROM staff_permission_changes c
                    WHERE c.target_id = a.id AND c.created_at >= cut.at) AS changed_since
      FROM partner_admins a, cut
     WHERE role IN ('org_admin','admin','reviewer','member','finance','qc') AND jsonb_typeof(permissions) = 'array'
       AND permissions ? 'students.approve' AND NOT permissions ? 'students.manage'
       AND NOT (a.created_at < cut.at AND a.first_seen_at < cut.at
                AND NOT EXISTS (SELECT 1 FROM staff_permission_changes c
                                 WHERE c.target_id = a.id AND c.created_at >= cut.at))
     ORDER BY a.id;
    COMMIT;

POST-DEPLOY CHECK (read-only, after the re-run; `cut` = the same cutover). Queries 1 and 2 must each return ZERO:
(1) a row holding approve without manage, not touched since the cutover (the skipped rows are the RE-RUN
PRE-CHECK's list); (2) a list where the key sits AFTER a Mentor entry. Query 3 is INFORMATIONAL: the
organisation admin rows that are NULL or not a list (they read the key).
    BEGIN READ ONLY;
    WITH cut AS (SELECT TIMESTAMPTZ '2026-12-11 11:00:00+08' AS at)
    SELECT count(*) FROM partner_admins a, cut
     WHERE role IN ('org_admin','admin','reviewer','member','finance','qc') AND jsonb_typeof(permissions) = 'array'
       AND permissions ? 'students.approve' AND NOT permissions ? 'students.manage'
       AND a.created_at < cut.at AND a.first_seen_at < cut.at
       AND NOT EXISTS (SELECT 1 FROM staff_permission_changes c
                        WHERE c.target_id = a.id AND c.created_at >= cut.at);
    WITH lists AS MATERIALIZED (
      SELECT id, permissions FROM partner_admins
       WHERE jsonb_typeof(permissions) = 'array' AND permissions ? 'students.manage')
    SELECT count(*) FROM lists l
     WHERE (SELECT min(x.n) FROM jsonb_array_elements_text(l.permissions) WITH ORDINALITY x(k, n)
             WHERE x.k IN ('mentor.stored','mentor.assigned','mentor.super'))
         < (SELECT min(y.n) FROM jsonb_array_elements_text(l.permissions) WITH ORDINALITY y(k, n)
             WHERE y.k = 'students.manage');
    SELECT 'informational' AS note, is_active, count(*) FROM partner_admins
     WHERE role = 'org_admin' AND (permissions IS NULL OR jsonb_typeof(permissions) <> 'array') GROUP BY 1, 2;
    COMMIT;

Reverse: only the audit rows this migration wrote (changed_by_role 'migration', no actor, one of the roles,
kind 'edit' with `after` exactly `before` with the key inserted before its Mentor part, and `students.approve`
in `before`) are read, and for each row only the NEWEST of them. A row still holding exactly that row's `after`
goes back to its `before`; a row changed since is left as it is, and so are its audit rows. Only the audit rows
of the rows put back go. ⚠ Reverse only under the OLD image: under the new one a list without the key loses
every close and reopen.
"""
from django.db import migrations

#: FROZEN copies (`test_td921_migration_0106.FrozenConstants` holds them equal to the live code).
KEY = 'students.manage'
SOURCE = 'students.approve'
#: The staff roles whose list may hold the source key: the organisation admin, the two team roles, a bare member
#: and the two retired labels a leftover row may still carry (S6c, `staff_permissions.LEGACY_LABELS`).
ROLES = ('org_admin', 'admin', 'reviewer', 'member', 'finance', 'qc')
#: `staff_permissions.MENTOR_ENTRIES` (S6d): the marker and the Mentor keys, the part a list keeps last.
MENTOR_ENTRIES = ('mentor.stored', 'mentor.assigned', 'mentor.super')
BY_ROLE = 'migration'
KIND = 'edit'


def with_key(stored):
    """``stored`` with the key inserted before its first Mentor entry (appended when it has none). Pure."""
    at = next((i for i, k in enumerate(stored) if k in MENTOR_ENTRIES), len(stored))
    return [*stored[:at], KEY, *stored[at:]]


def plan_row(role, stored):
    """``(kind, before, after)`` for one row, or None when this migration leaves it alone. Pure: the forward
    step and the tests both read it."""
    if role not in ROLES or not isinstance(stored, list) or SOURCE not in stored or KEY in stored:
        return None
    return KIND, list(stored), with_key(stored)


def _ours(row):
    """An audit row this migration wrote: a list holding the source key, with the key inserted."""
    before, after = row.before, row.after
    if row.role not in ROLES or row.kind != KIND or not (isinstance(before, list) and isinstance(after, list)):
        return False
    return SOURCE in before and KEY not in before and after == with_key(before)


def touched_since(admin, cutover, changed_since):
    """The re-run's bound (the DATA block's `eligible`): created at or after the cutover, not signed in before
    it, or holding an audit row since (``changed_since``: those target ids). Pure."""
    seen = admin.first_seen_at
    return (admin.created_at >= cutover or seen is None or seen >= cutover or admin.pk in changed_since)


def grant_students_manage(apps, schema_editor, cutover=None):
    """Forward: the writes the module docstring lists, one audit row per changed row. Idempotent.
    ``cutover`` None is the first run (`migrate`); a time is the bounded re-run, which skips every row
    `touched_since` it. Returns the ids changed (for the test)."""
    PartnerAdmin = apps.get_model('courses', 'PartnerAdmin')
    StaffPermissionChange = apps.get_model('scholarship', 'StaffPermissionChange')
    changed_since = (set() if cutover is None else set(
        StaffPermissionChange.objects.filter(created_at__gte=cutover).values_list('target_id', flat=True)))
    changed = []
    for admin in (PartnerAdmin.objects.filter(role__in=ROLES)
                  .only('id', 'email', 'role', 'owning_organisation_id', 'permissions', 'created_at',
                        'first_seen_at').order_by('id')):
        plan = plan_row(admin.role, admin.permissions)
        if plan is None or (cutover is not None and touched_since(admin, cutover, changed_since)):
            continue
        kind, before, after = plan
        PartnerAdmin.objects.filter(pk=admin.pk).update(permissions=after)
        StaffPermissionChange.objects.create(
            target_id=admin.pk, target_email=admin.email or '', organisation_id=admin.owning_organisation_id,
            kind=kind, role=admin.role, before=before, after=after, changed_by_email='',
            changed_by_role=BY_ROLE)
        changed.append(admin.pk)
    return changed


def take_back_students_manage(apps, schema_editor):
    """Reverse: put back each row this migration wrote that still holds what its NEWEST audit row here
    wrote, then delete this migration's audit rows OF THE ROWS PUT BACK only (a row left alone keeps its
    history). Returns the ids changed."""
    PartnerAdmin = apps.get_model('courses', 'PartnerAdmin')
    StaffPermissionChange = apps.get_model('scholarship', 'StaffPermissionChange')
    candidates = StaffPermissionChange.objects.filter(
        changed_by_role=BY_ROLE, changed_by_email='', kind=KIND, role__in=ROLES)
    rows = [row for row in candidates.order_by('id') if _ours(row)]
    newest = {}
    for row in rows:                       # ascending ids: the last one seen per row is the newest
        newest[row.target_id] = row
    changed = []
    for row in newest.values():
        admin = PartnerAdmin.objects.filter(pk=row.target_id).only('id', 'role', 'permissions').first()
        if admin is None or admin.role != row.role or admin.permissions != row.after:
            continue
        PartnerAdmin.objects.filter(pk=admin.pk).update(permissions=list(row.before))
        changed.append(admin.pk)
    put_back = set(changed)
    StaffPermissionChange.objects.filter(pk__in=[row.pk for row in rows if row.target_id in put_back]).delete()
    return changed


class Migration(migrations.Migration):

    dependencies = [
        ('courses', '0105_retire_finance_qc_labels'),
    ]

    operations = [
        migrations.RunPython(grant_students_manage, take_back_students_manage),
    ]
