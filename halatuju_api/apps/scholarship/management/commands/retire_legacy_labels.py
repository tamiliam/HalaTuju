"""D3 (ACCESS-BY-SWITCHES S6c, TD-663): the rows and open invitations still carrying a RETIRED label.

    python manage.py retire_legacy_labels                                   # dry run: report only
    python manage.py retire_legacy_labels --apply --expect-finance 1 --expect-qc 0 --expect-invitations 0

Brief `docs/plans/2026-12-06-s6-membership-brief.md` (D3); order `docs/plans/s6c-deploy-order.md`. Run it on the S6c
image only, after its phone check, and only on the owner's direct yes. Until it runs, the code reads a leftover row
as its successor (`staff_permissions.label_of`): an `admin` / `reviewer` with its STORED keys, never more.

WHAT IT CHANGES (`staff_permissions.LEGACY_LABELS`, the one home of the two spellings): LABELS ONLY.
  * a `finance` row -> label `admin`; a `qc` row -> label `reviewer`. Every row, archived and never signed in
    included (a Restore or a first sign-in must never meet a retired label). The KEYS ARE NOT TOUCHED.
  * NOT the invitations (review round 1, F2): an OPEN staff invitation carrying `finance` / `qc` is LEFT as it is.
    It joins under the successor label holding its OWN label's starting keys (`staff_tables.join_permissions`,
    what S6b gave on arrival); relabelled, it would join with the successor's, a change. The dry run lists and
    counts them; `--expect-invitations` is that count, a check only (nothing is written to an invitation).
WHAT IT NEVER CHANGES: the tables. Since S6b a person's tables ARE their open memberships, and D1 seated every
signed-in row by the derived rule; a `finance` member with no open Admins membership today was taken off it by
an organisation admin, so D3 joins nobody to any table and leaves nobody (lead's correction, S6c part 2b; Q5 /
Q8: a seat is the writers' to give). `test_s6c_d3_nobody_changes` pins it.
Each changed person gets ONE `StaffPermissionChange` (`staff_permissions_admin.record_relabel`, which a pure-relabel
switch writes too: kind 'role_change', `role` = the retired label, `before` =
`after` = what they hold, by the data-step actor 'migration', as D1 / D2). The AUDIT lines (ids only) are logged
only after the commit.

SAFETY. Dry run by default. The WHOLE run refuses, writing nothing, and ends in a `CommandError` (a non-zero exit, a
dry run too) when any row: is a super; has NULL keys (it reads `LEGACY_PRESETS`, so the relabel would change what
it holds: D1 wrote every team row out as a list, so production has none) or keys that are not a list; or would
hold different keys once relabelled. `--apply` needs `--expect-finance`, `--expect-qc` and `--expect-invitations`
matching the plan. The writes are ONE transaction: the rows, then the open invitations are locked (a retired-label
row is never an org admin, so Revoke's org-admin lock, `lock_org_admins_of`, would take nothing and is not taken),
every check is made again under the locks, and what each person
holds (`resolve`, the stored and page keys, the tables) is read again after the write: any difference, or any
change since the plan, rolls it all back. A second run finds no row and changes nothing.
"""
import logging
from dataclasses import dataclass, field

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.courses.public import PartnerAdmin, staff_tables
from apps.courses.public import staff_permissions as sp
from apps.scholarship import invitations, staff_permissions_admin
from apps.scholarship.models import Invitation

logger = logging.getLogger('apps.scholarship.retire_legacy_labels')

#: The history row's author (D1's `seed_role_memberships.BY_ROLE`: a data step, nobody pressed a button).
BY_ROLE = 'migration'
LEGACY = tuple(sp.LEGACY_LABELS)


@dataclass
class Row:
    admin: object
    refusals: list = field(default_factory=list)


def _legacy_rows():
    """Every row still carrying a retired label, archived and never signed in included, in id order."""
    return list(PartnerAdmin.objects.filter(role__in=LEGACY).order_by('id'))


def _open_invitations():
    return list(invitations.open_only(Invitation.objects.filter(audience='staff', role__in=LEGACY)).order_by('id'))


def holds(admin):
    """What ``admin`` holds, read every way a door reads it: the old keys, the history's set, the page keys,
    the tables."""
    return (tuple(sp.resolve(admin)), tuple(sorted(staff_permissions_admin.history_held(admin))),
            tuple(staff_tables.page_keys(admin)), tuple(staff_tables.tables(admin)))


def row_refusals(admin):
    """Every refusal for one row, at the plan and again under the lock. Words only, never a value."""
    if admin.is_super:
        return ['super']
    if admin.permissions is None:
        return ['keys NULL (would read the successor preset)']
    if not isinstance(admin.permissions, list):
        return ['keys not a list']
    relabelled = PartnerAdmin.objects.get(pk=admin.pk)
    relabelled.role = sp.label_of(admin.role)
    return [] if holds(relabelled) == holds(admin) else ['keys would change']


def plan_rows():
    rows = []
    for admin in _legacy_rows():
        rows.append(Row(admin, row_refusals(admin)))
    return rows


def line(row):
    a = row.admin
    return (f'id={a.pk} role={a.role} -> {sp.label_of(a.role)} active={"yes" if a.is_active else "no"} '
            f'archived={"yes" if a.archived_at else "no"} signed_in={"yes" if a.first_seen_at else "no"}'
            + (f' REFUSE({", ".join(row.refusals)})' if row.refusals else ''))


def totals(rows, invites):
    return {'finance': sum(r.admin.role == 'finance' for r in rows), 'qc': sum(r.admin.role == 'qc' for r in rows),
            'invitations': len(invites)}


class Refused(CommandError):
    """The whole run refused: nothing written. A `CommandError`, so the job exits non-zero."""


def _refuse_run(why):
    raise Refused(f'REFUSED: {why}. Nothing was written.')


def _relabel(admin):
    """One row under its lock: the label and one history row, nothing else (no table is joined or left).
    Refuses (rolling the whole run back) when what the person holds moved."""
    before_role, before = admin.role, holds(admin)
    held = staff_permissions_admin.history_held(admin)
    after_role = sp.label_of(before_role)
    if PartnerAdmin.objects.filter(pk=admin.pk, role=before_role).update(role=after_role) != 1:
        _refuse_run(f'row {admin.pk} changed since the plan')
    admin.role = after_role
    if holds(PartnerAdmin.objects.get(pk=admin.pk)) != before:
        _refuse_run(f'row {admin.pk} would hold different keys')
    staff_permissions_admin.record_relabel(admin, before_role, held, by_email='', by_role=BY_ROLE)
    return ('AUDIT d3_label_retired target=%s from=%s to=%s', (admin.pk, before_role, after_role))


def _apply_plan(rows, invites):
    """ONE transaction: the rows and the open invitations locked; every check made again; returns the AUDIT lines."""
    audit = []
    with transaction.atomic():
        pks = sorted(r.admin.pk for r in rows)
        locked = {a.pk: a for a in PartnerAdmin.objects.select_for_update().filter(pk__in=pks).order_by('pk')}
        open_now = list(invitations.open_only(Invitation.objects.select_for_update().filter(
            audience='staff', role__in=LEGACY)).order_by('id'))
        if sorted(i.pk for i in open_now) != sorted(i.pk for i in invites):
            _refuse_run('the open invitations changed since the plan')
        if sorted(a.pk for a in _legacy_rows()) != pks:
            _refuse_run('the rows carrying a retired label changed since the plan')
        for row in rows:
            admin = locked.get(row.admin.pk)
            if admin is None or admin.role != row.admin.role:
                _refuse_run(f'row {row.admin.pk} changed since the plan')
            if found := row_refusals(admin):
                _refuse_run(f'row {admin.pk} changed since the plan ({", ".join(found)})')
            audit.append(_relabel(admin))
        # the open invitations are locked and checked only, never relabelled (F2: see the module docstring)
    return audit


def retire(*, apply, expect=None, out=print):
    """Report, and with ``apply`` write. Returns the totals. Raises `Refused` (a `CommandError`) on any refusal,
    in a dry run too, so the job exits non-zero."""
    rows, invites = plan_rows(), _open_invitations()
    for row in rows:
        out(line(row))
    for inv in invites:
        out(f'invitation id={inv.pk} role={inv.role} left as it is '
            f'(signs in as {sp.label_of(inv.role)} with its own starting keys)')
    count = totals(rows, invites)
    out('totals: ' + ' '.join(f'{k}={n}' for k, n in count.items()))
    refused = [r for r in rows if r.refusals]
    if refused:
        raise Refused(('' if apply else 'dry run: ') + f'REFUSED: {len(refused)} row(s) may not be changed (ids '
                      f'{", ".join(str(r.admin.pk) for r in refused)}): show the owner. Nothing was written'
                      + ('.' if apply else ', and an --apply would write nothing.'))
    if not apply:
        out('dry run: nothing written. Re-run with --apply and the three --expect-* counts above.')
        return count
    if count != expect:
        _refuse_run(f'the plan is {count}, not the expected {expect}')
    for message, args in _apply_plan(rows, invites):   # logged only once the transaction has committed
        logger.info(message, *args)
    out('applied: ' + ' '.join(f'{k}={n}' for k, n in count.items()))
    return count


EXPECT = ('finance', 'qc', 'invitations')


class Command(BaseCommand):
    help = 'D3: relabel the finance / qc rows; report the open invitations, left as they are (dry run unless --apply).'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Write (default: a dry run).')
        for name in EXPECT:
            parser.add_argument(f'--expect-{name}', type=int, help=f'Required with --apply: the plan\'s {name}.')

    def handle(self, *args, **opts):
        expect = {name: opts[f'expect_{name}'] for name in EXPECT}
        if opts['apply'] and None in expect.values():
            raise CommandError('--apply needs ' + ', '.join(f'--expect-{n}' for n in EXPECT)
                               + '. Nothing was written.')
        retire(apply=opts['apply'], expect=expect, out=self.stdout.write)
