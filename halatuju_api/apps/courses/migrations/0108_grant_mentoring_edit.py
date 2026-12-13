"""TD-965 Phase B2 (owner ruling 13 Dec 2026, decisions.md "TD-965"): Mentoring stops being its own page row on the
Permissions tab. It becomes ONE switch, "Mentoring", under Scholars: see the Mentoring tab on each scholar's file
and log meetings. The switch stores `mentoring.edit`, and `mentoring.edit` already implies `mentoring.view` (the
read door, `with_implied_views`), so every gate keeps its meaning for every current holder.

THE GENERIC RULE: every staff row whose value is a JSON list holding `mentoring.view` and NOT `mentoring.edit` gets
`mentoring.edit` (owner: a view-only holder's switch is ON). Whatever its role among the staff roles, active,
revoked, archived and pending alike. It REMOVES NOTHING. No row is named here.

THE MENTOR PART STAYS LAST AND UNTOUCHED (S6d, as 0107): the key is INSERTED BEFORE the first Mentor entry, never
after it, and no entry moves; a list without one gets it at its end.

Left alone: NULL or non-list rows (an organisation admin's NULL reads `ORG_ADMIN_V2`, which holds both keys),
supers, partners, mentors' and source users' logins, a row already holding `mentoring.edit`, and a row holding
neither key.

SAFE FOR THE OLD IMAGE: `mentoring.edit` is a key the old image already stores and reads (`GRANTABLE_V2`), so the
old image opens the Mentoring writes for these rows at once, which is the owner's ruling. No door moves with this
step.

THE AUDIT STAYS TRUTHFUL. Each row changed gets one `staff_permission_changes` row: kind 'edit', the list before
and after, `changed_by_email` '' and `changed_by_role` 'migration'. The constants are FROZEN here (a migration
never imports app code); `test_td965_b2_mentoring` proves they equal the live ones.

WRITTEN AND TESTED ONLY. Never applied anywhere but the test database until the owner's yes.

DRY RUN (read-only), counts only: `would_change(apps)` in a shell, or by SQL:
    BEGIN READ ONLY;
    SELECT role, is_active, count(*)
      FROM partner_admins
     WHERE role IN ('org_admin','admin','reviewer','member','finance','qc') AND jsonb_typeof(permissions) = 'array'
       AND permissions ? 'mentoring.view' AND NOT permissions ? 'mentoring.edit'
     GROUP BY 1, 2 ORDER BY 1, 2;
    SELECT name FROM django_migrations
     WHERE app = 'courses' AND name IN ('0107_store_settings_views', '0108_grant_mentoring_edit');
    COMMIT;

DATA block: `migrate courses 0108` writes each row and its audit row. Run twice, the second run writes nothing.

Reverse: only the audit rows this migration wrote (changed_by_role 'migration', no actor, one of the roles, kind
'edit' with `after` exactly `plan_row`'s answer for `before`) are read, and for each row only the NEWEST. A row
still holding exactly that `after` goes back to its `before`; a row changed since is left as it is, and so are its
audit rows. Only the audit rows of the rows put back go.
"""
from django.db import migrations

#: FROZEN copies (`test_td965_b2_mentoring.Migration0108` holds them equal to the live code).
VIEW, EDIT = 'mentoring.view', 'mentoring.edit'
#: The staff roles whose list may hold a page key (as 0106, 0107).
ROLES = ('org_admin', 'admin', 'reviewer', 'member', 'finance', 'qc')
#: `staff_permissions.MENTOR_ENTRIES` (S6d): the marker and the Mentor keys, the part a list keeps last.
MENTOR_ENTRIES = ('mentor.stored', 'mentor.assigned', 'mentor.super')
BY_ROLE = 'migration'
KIND = 'edit'


def with_edit(stored):
    """``stored`` with `mentoring.edit` inserted before its first Mentor entry (appended when it has none) when it
    holds `mentoring.view` without it. Pure."""
    if VIEW not in stored or EDIT in stored:
        return list(stored)
    at = next((i for i, k in enumerate(stored) if k in MENTOR_ENTRIES), len(stored))
    return [*stored[:at], EDIT, *stored[at:]]


def plan_row(role, stored):
    """``(kind, before, after)`` for one row, or None when this migration leaves it alone. Pure."""
    if role not in ROLES or not isinstance(stored, list):
        return None
    after = with_edit(stored)
    return None if after == stored else (KIND, list(stored), after)


def _rows(apps):
    PartnerAdmin = apps.get_model('courses', 'PartnerAdmin')
    return (PartnerAdmin.objects.filter(role__in=ROLES)
            .only('id', 'email', 'role', 'owning_organisation_id', 'permissions').order_by('id'))


def would_change(apps):
    """The DRY RUN: how many rows the forward step would write. A count only, never a name, email or id."""
    return sum(1 for admin in _rows(apps) if plan_row(admin.role, admin.permissions) is not None)


def _ours(row):
    before, after = row.before, row.after
    if row.role not in ROLES or row.kind != KIND or not (isinstance(before, list) and isinstance(after, list)):
        return False
    plan = plan_row(row.role, before)
    return plan is not None and plan[2] == after


def grant_mentoring_edit(apps, schema_editor):
    """Forward: the writes the module docstring lists, one audit row per changed row. Idempotent. Returns the
    ids changed (for the test)."""
    PartnerAdmin = apps.get_model('courses', 'PartnerAdmin')
    StaffPermissionChange = apps.get_model('scholarship', 'StaffPermissionChange')
    changed = []
    for admin in _rows(apps):
        plan = plan_row(admin.role, admin.permissions)
        if plan is None:
            continue
        kind, before, after = plan
        PartnerAdmin.objects.filter(pk=admin.pk).update(permissions=after)
        StaffPermissionChange.objects.create(
            target_id=admin.pk, target_email=admin.email or '', organisation_id=admin.owning_organisation_id,
            kind=kind, role=admin.role, before=before, after=after, changed_by_email='',
            changed_by_role=BY_ROLE)
        changed.append(admin.pk)
    return changed


def take_back_mentoring_edit(apps, schema_editor):
    """Reverse: put back each row this migration wrote that still holds what its NEWEST audit row here wrote,
    then delete this migration's audit rows OF THE ROWS PUT BACK only. Returns the ids changed."""
    PartnerAdmin = apps.get_model('courses', 'PartnerAdmin')
    StaffPermissionChange = apps.get_model('scholarship', 'StaffPermissionChange')
    candidates = StaffPermissionChange.objects.filter(
        changed_by_role=BY_ROLE, changed_by_email='', kind=KIND, role__in=ROLES)
    rows = [row for row in candidates.order_by('id') if _ours(row)]
    newest = {}
    for row in rows:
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
        ('courses', '0107_store_settings_views'),
    ]

    operations = [
        migrations.RunPython(grant_mentoring_edit, take_back_mentoring_edit),
    ]
