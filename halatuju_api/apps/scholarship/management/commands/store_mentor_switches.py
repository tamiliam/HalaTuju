"""D4 (ACCESS-BY-SWITCHES S6d, owner Q6, TD-919): store the Mentor switches on every current mentor: "Mentor assigned students" ON
and, S6d 3c, "Super mentor" OFF (its default; it is not active yet).

    python manage.py store_mentor_switches                                          # dry run: report only
    python manage.py store_mentor_switches --apply --expect-mentor-logins 3 --expect-staff-mentors 0 \
        --expect-stored 0

Brief `docs/plans/2026-12-06-s6-membership-brief.md` (D4); order `docs/plans/s6d-deploy-order.md`. Run it on the
S6d image only, after its phone check, and only on the owner's direct yes.

WHAT IT CHANGES: for every CURRENT mentor (`PartnerAdmin.mentors_now`: an active, signed-in, non-archived login
whose mentor record is not deactivated) whose row does not hold the marker yet (`staff_permissions.MENTOR_STORED`),
it writes the Mentor part with the defaults (`staff_permissions.MENTOR_DEFAULT_ON`: `mentor.assigned` on,
`mentor.super` off, through `staff_permissions.stored_with_switches`): a mentor login's NULL
becomes the Mentor part alone; a staff mentor's list gets it appended. NOTHING ELSE MOVES: before D4 a row with no
marker already reads the defaults, so what every person can do is the same before and after (pinned by
`test_s6d_mentor_switches`, and checked here per row under the lock). After D4 "not stored" still reads on (a
later joiner), and "stored with a key missing" reads off, so a switch turned off stays off.

SAFETY. Dry run by default. The WHOLE run refuses, writing nothing, with a `CommandError` (a dry run too) when a
staff mentor's keys are NULL or not a list (D1 wrote every signed-in team row out as a list: a NULL one would
change its keys). `--apply` needs `--expect-mentor-logins`, `--expect-staff-mentors` and `--expect-stored` (the
rows already holding the marker) matching the plan. ONE transaction: the rows are locked, the plan is made again
under the lock and must be the same, and each row's keys, page keys, tables and switches are read again after the
write: any difference rolls it all back. A second run finds every row stored and writes nothing.
"""
import logging

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import prefetch_related_objects

from apps.courses.public import PartnerAdmin, staff_tables
from apps.courses.public import staff_permissions as sp
from apps.scholarship import staff_permissions_admin
from apps.scholarship.management.commands.seed_role_memberships import _member_rows

logger = logging.getLogger('apps.scholarship.views_admin')

EXPECT = ('mentor_logins', 'staff_mentors', 'stored')


class Refused(CommandError):
    """The whole run refuses; nothing is written."""


def _current_mentors(rows=None):
    """The current mentors (`mentors_now`) among ``rows``, in id order. By default the team members D1 reads
    (`seed_role_memberships._member_rows`: signed in, not archived), the census's own FILTERED reader: an archived
    row never mentors (`mentors_now` asks `may_hold_roles`), so nothing is lost. The mentor records ride along."""
    rows = list(_member_rows() if rows is None else rows)
    prefetch_related_objects(rows, 'mentor')
    return sorted((a for a in rows if a.mentors_now), key=lambda a: a.pk)


def _switches_stored(admin):
    return isinstance(admin.permissions, (list, tuple)) and sp.MENTOR_STORED in admin.permissions


def _d4_refusal(admin):
    if not admin.is_mentor and not isinstance(admin.permissions, list):
        return f'row {admin.pk}: a staff mentor whose keys are not a stored list'
    return None


def holds(admin):
    """What ``admin`` can do, as D4 must leave it: keys, page keys (the Mentor switches included), tables, Custom."""
    v2 = staff_permissions_admin._v2()
    return (tuple(sp.resolve(admin)), tuple(v2.effective_v2(admin)), tuple(staff_tables.tables(admin)),
            tuple(sp.mentor_switches_on_record(admin)), sp.is_custom(admin))


def plan_switches(rows=None):
    """``(totals, to_write, refusals)`` for the current mentors."""
    rows = _current_mentors() if rows is None else rows
    totals = {'mentor_logins': sum(1 for a in rows if a.is_mentor),
              'staff_mentors': sum(1 for a in rows if not a.is_mentor),
              'stored': sum(1 for a in rows if _switches_stored(a))}
    refusals = [r for r in (_d4_refusal(a) for a in rows if not _switches_stored(a)) if r]
    return totals, [a for a in rows if not _switches_stored(a)], refusals


def _write_switches(to_write):
    audit = []
    with transaction.atomic():
        pks = sorted(a.pk for a in to_write)
        locked = _current_mentors(PartnerAdmin.objects.select_for_update().filter(pk__in=pks))
        if sorted(a.pk for a in locked if not _switches_stored(a)) != pks:
            raise Refused('the mentors changed since the plan. Nothing was written.')
        for admin in locked:
            if (found := _d4_refusal(admin)) is not None:
                raise Refused(found + '. Nothing was written.')
            before = holds(admin)
            try:        # the ONE write value the Mentors door uses too; it fails closed on a NULL staff row
                on = sp.stored_with_switches(admin, sp.MENTOR_DEFAULT_ON)   # S6d 3c: Super mentor OFF
            except ValueError as refused:
                raise Refused(f'{refused}. Nothing was written.') from None
            PartnerAdmin.objects.filter(pk=admin.pk).update(permissions=on)
            after = PartnerAdmin.objects.select_related('mentor').get(pk=admin.pk)
            if holds(after) != before or not _switches_stored(after):
                raise Refused(f'row {admin.pk} would change what it can do. Nothing was written.')
            audit.append(('AUDIT d4_mentor_switches_stored target=%s role=%s', (admin.pk, admin.role)))
    return audit


def store(*, apply, expect=None, out=print):
    """Report, and with ``apply`` write. Returns the totals. Raises `Refused` on any refusal (a dry run too)."""
    totals, to_write, refusals = plan_switches()
    out('totals: ' + ' '.join(f'{k}={n}' for k, n in totals.items()) + f' to_write={len(to_write)}')
    if refusals:
        raise Refused(('' if apply else 'dry run: ') + 'REFUSED: ' + '; '.join(refusals)
                      + '. Show the owner. Nothing was written.')
    if not apply:
        out('dry run: nothing written. Re-run with --apply and the three --expect-* counts above.')
        return totals
    if totals != expect:
        raise Refused(f'the plan is {totals}, not the expected {expect}. Nothing was written.')
    for message, args in _write_switches(to_write):     # logged only once the transaction has committed
        logger.info(message, *args)
    out(f'applied: stored the Mentor switches on {len(to_write)} row(s)')
    return totals


class Command(BaseCommand):
    help = ('D4: store the Mentor switches for every current mentor, Mentor assigned students ON and Super '
            'mentor OFF (dry run unless --apply).')

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Write (default: a dry run).')
        for name in EXPECT:
            flag = name.replace('_', '-')
            parser.add_argument(f'--expect-{flag}', type=int, dest=f'expect_{name}',
                                help=f'Required with --apply: the plan\'s {name}.')

    def handle(self, *args, **opts):
        expect = {name: opts[f'expect_{name}'] for name in EXPECT}
        if opts['apply'] and None in expect.values():
            raise CommandError('--apply needs ' + ', '.join(f'--expect-{n.replace("_", "-")}' for n in EXPECT)
                               + '. Nothing was written.')
        store(apply=opts['apply'], expect=expect, out=self.stdout.write)
