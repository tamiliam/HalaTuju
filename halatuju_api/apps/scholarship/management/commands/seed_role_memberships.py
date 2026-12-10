"""D1 (ACCESS-BY-SWITCHES S6a, owner rulings 6 Dec 2026): seed today's seats so no signed-in person changes access.

    python manage.py seed_role_memberships --dry-run      # the report only; writes nothing
    python manage.py seed_role_memberships                # writes, in ONE transaction

Brief `docs/plans/2026-12-06-s6-membership-brief.md` (D1); order `docs/plans/s6a-deploy-order.md` (b). Run it
only after the S6a image is live and the phone check has passed, and only on the owner's direct yes.

(a) KEYS COPIED AS HELD. A team row (`staff_permissions.TEAM_ROLES`) whose `permissions` is NULL reads as its
    role's preset; it is stored as exactly that list, `list(preset_for(role))`. An organisation admin's NULL
    reads as the full set (fail-safe); it is stored as `ORG_ADMIN_FULL`, the list a
    NULL org admin row is written as everywhere else (`staff_tables.invite_permissions`). Every row, archived and suspended
    included (the S6a-flip changes how every row is read, and a Restore rewrites the keys anyway). A row
    whose value is neither NULL nor a list is LEFT ALONE and counted (a team member reads it as no keys:
    filling it would grant). Each written row gets one `staff_permission_changes` row: kind 'edit_null',
    `before` = what the NULL stood for, `after` = the list written, `changed_by_role` 'migration', no actor
    (the 0098 pattern). TD-921's "Manage applications" key does not exist yet: nothing here can write it.
(b) MEMBERSHIPS. For every non-archived row that has signed in (`first_seen_at` set), `staff_membership.sync`
    opens a row per role the DERIVED rule gives (`derived_roles`) and closes any extra; a seeded row's
    `joined_at` is the person's `first_seen_at`, `joined_by` NULL. An archived row, or one that never signed
    in, gets none.

⚠ S6b: ONCE ONLY (fix A1, made strict by review R3). From S6b the readers ask the stored rows, and they hold
what the S6b writers wrote (owner Q5: a Reviewer with every switch off keeps the seat; Q8: a key alone seats
nobody). A re-run of (b) would re-derive the seats from the label and keys and undo both. A marker cannot tell
a seed row from a writer's (an editor change or a Django-admin join leaves none, and the seed's own closes set
`left_at`), so the write REFUSES (`StaleSeed`, nothing written) whenever ANY membership row exists: D1 already
ran, and S6b keeps membership through its writers. The dry run still reports, and says a write would refuse.
The re-run advice in `docs/plans/s6a-deploy-order.md` held only on the S6a image, before S6b.

`--dry-run` prints the same report (per-role membership totals from the derived rule, by label: the brief's
"count 8"; the NULL rows to fill, per role) and writes nothing. Nobody gains or loses a key: `test_s6_nobody_changes` and `test_s6a_d1_seed` pin it.
"""
from collections import Counter, defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import JSONField, Q, Value

from apps.courses.public import PartnerAdmin, staff_membership, staff_tables
from apps.courses.public import staff_permissions as sp
from apps.scholarship.models import StaffPermissionChange

#: The audit row's author and kind (the 0098 / 0101 pattern: a data step, no actor; a NULL row filled).
BY_ROLE = 'migration'
NULL_KIND = 'edit_null'


def null_reads_as(admin):
    """The list a NULL ``permissions`` on ``admin`` reads as today, as a tuple, or None when D1 never fills
    this kind of row (a super, a partner, a source user, a mentor login, a "No group" member). Pure.

    THE ONE LABEL READ here (`test_role_is_display_only`): a data step writing a row's own preset out, not a
    gate. A team label reads as `preset_for(role)` (`staff_permissions.resolve`); an organisation admin as
    `ORG_ADMIN_FULL` (the fail-safe full set, the list `staff_tables.invite_permissions` gives a new
    organisation admin; this module may not import the permission catalogue's second version)."""
    if admin.is_super:
        return None
    if admin.role == sp.LEAD_ROLE:
        return tuple(staff_tables.invite_permissions(admin.role))     # `ORG_ADMIN_FULL`
    if admin.role in sp.LEGACY_LABELS:
        # S6c (TD-663): `finance` / `qc` left TEAM_ROLES and PRESETS; what D1 wrote for them is frozen in
        # `LEGACY_PRESETS` (what a leftover NULL row still reads), so this history step still does what it did.
        return tuple(sp.LEGACY_PRESETS[admin.role])
    return sp.preset_for(admin.role) if admin.role in sp.TEAM_ROLES else None


def fill_for(admin):
    """``(before, after)`` lists D1 writes for ``admin``, or None when it leaves the row alone. Pure.

    ``before`` is what the NULL stood for, in keys a row can store; ``after`` is the list written. Both are
    the same keys: D1 changes the SPELLING, never the access."""
    keys = null_reads_as(admin)
    if keys is None or admin.permissions is not None:
        return None
    return list(keys), list(keys)


def _odd_shape(admin):
    """A team or lead row whose value is neither NULL nor a list: left alone, counted."""
    return (null_reads_as(admin) is not None and admin.permissions is not None
            and not isinstance(admin.permissions, (list, tuple)))


#: A row still NULL: SQL NULL or JSON null (both read as None). The write requires it, so a permission edit
#: saved between D1's read and its write is never overwritten (S6a review F2); the by-hand SQL in
#: `docs/plans/s6a-deploy-order.md` carries the same condition.
STILL_NULL = Q(permissions__isnull=True) | Q(permissions=Value(None, JSONField()))


def _fill_rows():
    """Every row, archived included on purpose (see (a)); `fill_for` picks the team and lead rows. Read
    unlocked: the write re-checks `STILL_NULL`, and on Postgres an UPDATE re-reads its WHERE on the newest
    row after any concurrent writer commits. The rows D1 fills stay locked until its one transaction commits,
    so a sign-in touching one of them waits that long (about 40 rows: a moment)."""
    return list(PartnerAdmin.objects.order_by('id'))


def _write_if_still_null(admin, after):
    """Write ``after`` on ``admin`` only while its keys are still NULL. True when exactly one row changed."""
    return PartnerAdmin.objects.filter(STILL_NULL, pk=admin.pk).update(permissions=after) == 1


def _member_rows():
    """The rows that are team members: signed in, not archived (owner 6 Dec: an invitee is not a member)."""
    return list(PartnerAdmin.objects.filter(archived_at__isnull=True, first_seen_at__isnull=False).order_by('id'))


class StaleSeed(Exception):
    """The write refused: membership rows from a non-seed writer exist (S6b fix A1)."""


REFUSE_MESSAGE = ('REFUSED: {n} membership row(s) already exist. D1 runs once, on the S6a image, before S6b; '
                  'it has already run, and S6b keeps membership through its own writers (Add, Remove, the first '
                  'sign-in). A re-run would re-derive seats from labels and keys and undo owner rulings Q5 and Q8. '
                  'Nothing was written.')


def existing_rows():
    """How many membership rows exist at all: any one means D1 already ran (S6b review R3)."""
    return staff_membership.membership_count()


def seed(*, apply):
    """The D1 report, and when ``apply`` the writes, in one transaction. Returns a dict of counts.
    Raises `StaleSeed` (nothing written) when ``apply`` and ANY membership row exists (`existing_rows`)."""
    stale = existing_rows()
    if apply and stale:
        raise StaleSeed(REFUSE_MESSAGE.format(n=stale))
    report = {'stale': stale, 'filled': Counter(), 'odd': Counter(), 'derived': defaultdict(Counter), 'opened': Counter(),
              'closed': Counter()}
    with transaction.atomic():
        filled = {}
        for admin in _fill_rows():
            label = admin.role                            # a report key only
            if _odd_shape(admin):
                report['odd'][label] += 1
            plan = fill_for(admin)
            if plan is None:
                continue
            before, after = plan
            if apply:
                if not _write_if_still_null(admin, after):
                    continue                              # edited since the read: theirs stands, no audit row
                StaffPermissionChange.objects.create(
                    target_id=admin.pk, target_email=admin.email or '',
                    organisation_id=admin.owning_organisation_id, kind=NULL_KIND, role=label,
                    before=before, after=after, changed_by_email='', changed_by_role=BY_ROLE)
            report['filled'][label] += 1
            filled[admin.pk] = after
        for admin in _member_rows():
            if admin.pk in filled:
                admin.permissions = filled[admin.pk]      # read as written (the dry run writes nothing)
            want = staff_membership.derived_roles(admin)
            for role in want:
                report['derived'][role][admin.role] += 1      # a report key only
            have = staff_membership.open_roles(admin)
            if apply:
                joined, _left = staff_membership.sync(admin)
                if joined:
                    admin.role_memberships.filter(role__in=joined, left_at__isnull=True).update(
                        joined_at=admin.first_seen_at)
            for role in want - have:
                report['opened'][role] += 1
            for role in have - want:
                report['closed'][role] += 1
    return report


def _line(counter):
    return ', '.join(f'{k} {n}' for k, n in sorted(counter.items())) or 'none'


class Command(BaseCommand):
    help = 'D1 (S6a): fill NULL team keys with the preset they read as, and seed role memberships.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Report only; write nothing.')

    def handle(self, *args, **opts):
        apply = not opts['dry_run']
        try:
            report = seed(apply=apply)
        except StaleSeed as exc:
            raise CommandError(str(exc)) from exc
        out = self.stdout.write
        out('D1 seed_role_memberships: ' + ('WRITTEN (one transaction)' if apply else 'DRY RUN, nothing written'))
        out('Memberships by the derived rule (signed in, not archived), by label (count 8):')
        for role in (staff_membership.ADMIN, staff_membership.REVIEWER, staff_membership.ORG_ADMIN):
            labels = report['derived'].get(role, Counter())
            out(f'  {role}: {sum(labels.values())} ({_line(labels)})')
        out(f'NULL keys {"filled" if apply else "to fill"}, by role: {_line(report["filled"])}')
        out(f'Keys neither NULL nor a list (left alone): {_line(report["odd"])}')
        out(f'Memberships {"opened" if apply else "to open"}: {_line(report["opened"])}')
        out(f'Memberships {"closed" if apply else "to close"}: {_line(report["closed"])}')
        if report['stale'] and not apply:
            out(REFUSE_MESSAGE.format(n=report['stale']).replace('Nothing was written.',
                                                                 'A write (without --dry-run) would refuse.'))
