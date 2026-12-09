"""D3 (ACCESS-BY-SWITCHES S6c, TD-663): the rows and open invitations still carrying a RETIRED label.

    python manage.py retire_legacy_labels                                   # dry run: report only
    python manage.py retire_legacy_labels --apply --expect-finance 1 --expect-qc 0 --expect-joins 0 \\
        --expect-invitations 0

Brief `docs/plans/2026-12-06-s6-membership-brief.md` (D3); order `docs/plans/s6c-deploy-order.md`. Run it on the S6c
image only, after its phone check, and only on the owner's direct yes. Until it runs, the code reads a leftover row
as its successor (`staff_permissions.label_of`): an `admin` / `reviewer` with its STORED keys, never more.

WHAT IT CHANGES (`staff_permissions.LEGACY_LABELS`, the one home of the two spellings):
  * a `finance` row -> label `admin`; a `qc` row -> label `reviewer`. Every row, archived and never signed in
    included (a Restore or a first sign-in must never meet a retired label). The KEYS ARE NOT TOUCHED.
  * a `finance` row that is a MEMBER (signed in, not archived: D1's rule) and holds no open Admins membership
    JOINS Admins (`staff_membership.join`, nobody's button); the dry run says so per row (`join_admins=yes`).
    A `qc` row joins nothing (D1 already gave it its Reviewers row; Q5 / Q8: a seat is the writers' to give).
  * an OPEN staff invitation carrying `finance` -> `admin`, `qc` -> `reviewer` (an accepted or lapsed one is
    history and stays as it was).
Each changed person gets ONE `StaffPermissionChange` (kind 'role_change', `role` = the retired label, `before` =
`after` = what they hold, by the data-step actor 'migration', as D1 / D2). The AUDIT lines (ids only) are logged
only after the commit.

SAFETY. Dry run by default. The WHOLE run refuses, writing nothing, and ends in a `CommandError` (a non-zero exit, a
dry run too) when any row: is a super; has NULL keys (it reads `LEGACY_PRESETS`, so the relabel would change what
it holds: D1 wrote every team row out as a list, so production has none) or keys that are not a list; or would
hold different keys once relabelled. `--apply` needs `--expect-finance`, `--expect-qc`, `--expect-joins` and
`--expect-invitations` matching the plan. The writes are ONE transaction: the organisations' org admins, then the
rows, then the invitations are locked (the order Revoke takes), every check is made again under the locks, and
what each person holds (`resolve`, the stored and page keys) is read again after the write: any difference, or any
change since the plan, rolls it all back. A second run finds nothing and changes nothing (0 / 0).
"""
import logging
from dataclasses import dataclass, field

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.courses.public import PartnerAdmin, lock_org_admins_of, staff_membership, staff_tables
from apps.courses.public import staff_permissions as sp
from apps.scholarship import invitations, staff_permissions_admin
from apps.scholarship.models import Invitation, StaffPermissionChange

logger = logging.getLogger('apps.scholarship.retire_legacy_labels')

#: The history row's author (D1's `seed_role_memberships.BY_ROLE`: a data step, nobody pressed a button).
BY_ROLE = 'migration'
LEGACY = tuple(sp.LEGACY_LABELS)


@dataclass
class Row:
    admin: object
    join: bool = False
    refusals: list = field(default_factory=list)


def _legacy_rows():
    """Every row still carrying a retired label, archived and never signed in included, in id order."""
    return list(PartnerAdmin.objects.filter(role__in=LEGACY).order_by('id'))


def _open_invitations():
    return list(invitations.open_only(Invitation.objects.filter(audience='staff', role__in=LEGACY)).order_by('id'))


def is_member(admin):
    """D1's member rule: signed in and not archived (owner 6 Dec: an invitee is not a member)."""
    return admin.first_seen_at is not None and admin.archived_at is None


def joins_admins(admin):
    """A `finance` member with no open Admins membership joins Admins; nobody else joins anything."""
    return (admin.role == 'finance' and is_member(admin)
            and staff_membership.ADMIN not in staff_membership.open_roles(admin))


def holds(admin):
    """What ``admin`` holds, read every way a door reads it: the old keys, the history's set, the page keys."""
    return (tuple(sp.resolve(admin)), tuple(sorted(staff_permissions_admin.history_held(admin))),
            tuple(staff_tables.page_keys(admin)))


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
        rows.append(Row(admin, joins_admins(admin), row_refusals(admin)))
    return rows


def line(row):
    a = row.admin
    return (f'id={a.pk} role={a.role} -> {sp.label_of(a.role)} active={"yes" if a.is_active else "no"} '
            f'archived={"yes" if a.archived_at else "no"} signed_in={"yes" if a.first_seen_at else "no"} '
            f'join_admins={"yes" if row.join else "no"}'
            + (f' REFUSE({", ".join(row.refusals)})' if row.refusals else ''))


def totals(rows, invites):
    return {'finance': sum(r.admin.role == 'finance' for r in rows), 'qc': sum(r.admin.role == 'qc' for r in rows),
            'joins': sum(r.join for r in rows), 'invitations': len(invites)}


class Refused(CommandError):
    """The whole run refused: nothing written. A `CommandError`, so the job exits non-zero."""


def _refuse_run(why):
    raise Refused(f'REFUSED: {why}. Nothing was written.')


def _relabel(admin, row):
    """One row under its lock: the label, the Admins join when planned, one history row. Refuses (rolling the
    whole run back) when what the person holds moved."""
    before_role, before = admin.role, holds(admin)
    held = staff_permissions_admin.history_held(admin)
    after_role = sp.label_of(before_role)
    if PartnerAdmin.objects.filter(pk=admin.pk, role=before_role).update(role=after_role) != 1:
        _refuse_run(f'row {admin.pk} changed since the plan')
    admin.role = after_role
    if row.join:
        staff_membership.join(admin, staff_membership.ADMIN)
    if holds(PartnerAdmin.objects.get(pk=admin.pk)) != before:
        _refuse_run(f'row {admin.pk} would hold different keys')
    StaffPermissionChange.objects.create(
        target=admin, target_email=admin.email or '', organisation_id=admin.owning_organisation_id,
        kind='role_change', role=before_role, before=list(held), after=list(held), changed_by_email='',
        changed_by_role=BY_ROLE)
    return ('AUDIT d3_label_retired target=%s from=%s to=%s joined_admins=%s',
            (admin.pk, before_role, after_role, 'yes' if row.join else 'no'))


def _apply_plan(rows, invites):
    """ONE transaction: org admins, rows, invitations locked; every check made again; returns the AUDIT lines."""
    audit = []
    with transaction.atomic():
        pks = sorted(r.admin.pk for r in rows)
        for pk in pks:
            lock_org_admins_of(pk)
        locked = {a.pk: a for a in PartnerAdmin.objects.select_for_update().filter(pk__in=pks).order_by('pk')}
        open_now = list(invitations.open_only(Invitation.objects.select_for_update().filter(
            audience='staff', role__in=LEGACY)).order_by('id'))
        if sorted(i.pk for i in open_now) != sorted(i.pk for i in invites):
            _refuse_run('the open invitations changed since the plan')
        if sorted(a.pk for a in _legacy_rows()) != pks:
            _refuse_run('the rows carrying a retired label changed since the plan')
        for row in rows:
            admin = locked.get(row.admin.pk)
            if admin is None or admin.role != row.admin.role or joins_admins(admin) != row.join:
                _refuse_run(f'row {row.admin.pk} changed since the plan')
            if found := row_refusals(admin):
                _refuse_run(f'row {admin.pk} changed since the plan ({", ".join(found)})')
            audit.append(_relabel(admin, row))
        for inv in open_now:
            Invitation.objects.filter(pk=inv.pk).update(role=sp.label_of(inv.role))
            audit.append(('AUDIT d3_invitation_relabelled invitation=%s from=%s to=%s',
                          (inv.pk, inv.role, sp.label_of(inv.role))))
    return audit


def retire(*, apply, expect=None, out=print):
    """Report, and with ``apply`` write. Returns the totals. Raises `Refused` (a `CommandError`) on any refusal,
    in a dry run too, so the job exits non-zero."""
    rows, invites = plan_rows(), _open_invitations()
    for row in rows:
        out(line(row))
    for inv in invites:
        out(f'invitation id={inv.pk} role={inv.role} -> {sp.label_of(inv.role)}')
    count = totals(rows, invites)
    out('totals: ' + ' '.join(f'{k}={n}' for k, n in count.items()))
    refused = [r for r in rows if r.refusals]
    if refused:
        raise Refused(('' if apply else 'dry run: ') + f'REFUSED: {len(refused)} row(s) may not be changed (ids '
                      f'{", ".join(str(r.admin.pk) for r in refused)}): show the owner. Nothing was written'
                      + ('.' if apply else ', and an --apply would write nothing.'))
    if not apply:
        out('dry run: nothing written. Re-run with --apply and the four --expect-* counts above.')
        return count
    if count != expect:
        _refuse_run(f'the plan is {count}, not the expected {expect}')
    for message, args in _apply_plan(rows, invites):   # logged only once the transaction has committed
        logger.info(message, *args)
    out('applied: ' + ' '.join(f'{k}={n}' for k, n in count.items()))
    return count


EXPECT = ('finance', 'qc', 'joins', 'invitations')


class Command(BaseCommand):
    help = 'D3: relabel the finance / qc rows and open invitations (dry run unless --apply).'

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
