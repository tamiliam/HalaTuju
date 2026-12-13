"""TD-965 Phase A (owner rulings 12 Dec 2026, decisions.md "TD-965"): Organisation Settings and Programme Settings
each get a View level (`settings.view`, `programmes.view`) beside their Change (`settings.edit`,
`programmes.edit`), so each row on the Permissions tab is "No access / View / View and change". Every holder of a
Change already READS the page's View (`with_implied_views` in the v2 permission module: a `.edit` implies its `.view`);
this data step only STORES that View beside the Change, so the editor's ticks (`v2_held`, the stored keys) show
what the person can do. It APPENDS the View to every row whose value is a JSON list holding the Change and not the
View, whatever its role among the staff roles (organisation admins stored by 0098, team rows, a leftover retired
label, a bare member row). It REMOVES NOTHING. Active, revoked, archived and pending alike.

THE MENTOR PART STAYS LAST AND UNTOUCHED (S6d). A View is INSERTED BEFORE the first Mentor entry, never after it,
and no entry moves; a list without one gets it at its end. A row holding both Changes gets both Views, in that
order (settings, then programmes).

Left alone: NULL or non-list rows (an organisation admin's NULL reads `ORG_ADMIN_V2`, which now holds both Views;
expect 0 written for them), supers, partners, mentors' and source users' logins, and a row already holding the
View.

SAFE FOR THE OLD IMAGE: it reads only its own `GRANTABLE_V2` (`stored_v2`) and `ORG_ADMIN_V2` (`org_admin_v2`)
keys, and neither holds a View written here, so the old image ignores them (as `clean` ignores an unknown key). No
door moves with this step, and NO RE-RUN is needed: under the new image a Change still implies its View on read,
so a row the old image gives a Change in the gap opens exactly the same; only its stored ticks lag until the next
save (`asked_set` stores the implied View).

THE AUDIT STAYS TRUTHFUL. Each row changed gets one `staff_permission_changes` row: kind 'edit', the list before
and after, `changed_by_email` '' and `changed_by_role` 'migration'. The constants are FROZEN here (a migration
never imports app code); `test_td965_givable_powers` proves they equal the live ones.

WRITTEN AND TESTED ONLY. Never applied anywhere but the test database until the owner's yes. Either `migrate`, or
by hand with the owner's yes: the PRE-CHECK (counts only, never names or emails), then the DATA block once,
before or after the publish (order does not matter: see SAFE above).

PRE-CHECK (read-only), counts only:
    BEGIN READ ONLY;
    SELECT role, is_active, permissions ? 'settings.edit' AND NOT permissions ? 'settings.view' AS settings,
           permissions ? 'programmes.edit' AND NOT permissions ? 'programmes.view' AS programmes, count(*)
      FROM partner_admins
     WHERE role IN ('org_admin','admin','reviewer','member','finance','qc') AND jsonb_typeof(permissions) = 'array'
       AND ((permissions ? 'settings.edit' AND NOT permissions ? 'settings.view')
         OR (permissions ? 'programmes.edit' AND NOT permissions ? 'programmes.view'))
     GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, 3, 4;
    SELECT name FROM django_migrations
     WHERE app = 'courses' AND name IN ('0106_grant_students_manage', '0107_store_settings_views');
    COMMIT;

DATA block: run the Python step (`migrate courses 0107`) — it writes each row and its audit row in one
transaction. A row already holding a View is not written again.

Reverse: only the audit rows this migration wrote (changed_by_role 'migration', no actor, one of the roles, kind
'edit' with `after` exactly `plan_row`'s answer for `before`) are read, and for each row only the NEWEST. A row
still holding exactly that `after` goes back to its `before`; a row changed since is left as it is, and so are its
audit rows. Only the audit rows of the rows put back go. Safe under either image (a Change still implies its
View on read under the new one).
"""
from django.db import migrations

#: FROZEN copies (`test_td965_givable_powers.Migration0107` holds them equal to the live code).
#: (the Change, the View it brings), in the order a row gets them.
PAIRS = (('settings.edit', 'settings.view'), ('programmes.edit', 'programmes.view'))
#: The staff roles whose list may hold a Change (as 0106).
ROLES = ('org_admin', 'admin', 'reviewer', 'member', 'finance', 'qc')
#: `staff_permissions.MENTOR_ENTRIES` (S6d): the marker and the Mentor keys, the part a list keeps last.
MENTOR_ENTRIES = ('mentor.stored', 'mentor.assigned', 'mentor.super')
BY_ROLE = 'migration'
KIND = 'edit'


def with_views(stored):
    """``stored`` with each missing View (of a held Change) inserted before its first Mentor entry, in `PAIRS`
    order (appended when it has none). Pure."""
    add = [view for change, view in PAIRS if change in stored and view not in stored]
    at = next((i for i, k in enumerate(stored) if k in MENTOR_ENTRIES), len(stored))
    return [*stored[:at], *add, *stored[at:]]


def plan_row(role, stored):
    """``(kind, before, after)`` for one row, or None when this migration leaves it alone. Pure."""
    if role not in ROLES or not isinstance(stored, list):
        return None
    after = with_views(stored)
    return None if after == stored else (KIND, list(stored), after)


def _ours(row):
    before, after = row.before, row.after
    if row.role not in ROLES or row.kind != KIND or not (isinstance(before, list) and isinstance(after, list)):
        return False
    plan = plan_row(row.role, before)
    return plan is not None and plan[2] == after


def store_settings_views(apps, schema_editor):
    """Forward: the writes the module docstring lists, one audit row per changed row. Idempotent. Returns the
    ids changed (for the test)."""
    PartnerAdmin = apps.get_model('courses', 'PartnerAdmin')
    StaffPermissionChange = apps.get_model('scholarship', 'StaffPermissionChange')
    changed = []
    for admin in (PartnerAdmin.objects.filter(role__in=ROLES)
                  .only('id', 'email', 'role', 'owning_organisation_id', 'permissions').order_by('id')):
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


def take_back_settings_views(apps, schema_editor):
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
        ('courses', '0106_grant_students_manage'),
    ]

    operations = [
        migrations.RunPython(store_settings_views, take_back_settings_views),
    ]
