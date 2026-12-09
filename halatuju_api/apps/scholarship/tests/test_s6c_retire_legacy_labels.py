"""S6c D3 (TD-663): `retire_legacy_labels` relabels the leftover `finance` / `qc` rows; it LEAVES the open
invitations as they are (review round 1, F2: relabelled, one would join with the successor's starting keys) and
only lists and counts them.

Dry run by default; `--apply` needs the three expected counts; the whole run refuses (nothing written, non-zero
exit) on a super, NULL or non-list keys, or a plan that moved; a second run changes nothing. Each changed person
gets one history row by 'migration'; what they hold is the same before and after, and D3 joins nobody to any
table and leaves nobody (lead's correction, S6c part 2b): the membership rows are untouched.
"""
import datetime
import io
import logging

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from apps.courses import staff_membership as sm
from apps.courses import staff_tables
from apps.courses.models import PartnerAdmin
from apps.courses.staff_permissions import LEGACY_PRESETS, resolve
from apps.scholarship.management.commands import retire_legacy_labels as d3
from apps.scholarship.models import Invitation, StaffPermissionChange
from apps.scholarship.staff_permissions_admin import history_held
from apps.scholarship.tests.factories import make_admin, make_org

CMD = 'retire_legacy_labels'


def _held(admin):
    admin = PartnerAdmin.objects.get(pk=admin.pk)
    return (sorted(resolve(admin)), sorted(history_held(admin)), sorted(staff_tables.page_keys(admin)))


class _World(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        now = timezone.now()
        keys = {r: list(held) for r, held in LEGACY_PRESETS.items()}
        # a finance member with no open Admins membership (an organisation admin took them off): stays off
        cls.finance = make_admin('finance', owning_org=cls.org, permissions=keys['finance'], joined=False)
        # a finance member already in Admins: no join
        cls.finance_in = make_admin('finance', owning_org=cls.org, permissions=keys['finance'])
        sm.join(cls.finance_in, sm.ADMIN)
        # a qc member, an archived finance row and a never-signed-in qc row: relabelled, nobody joins
        cls.qc = make_admin('qc', owning_org=cls.org, permissions=keys['qc'])
        cls.archived = make_admin('finance', owning_org=cls.org, permissions=keys['finance'], joined=False,
                                  is_active=False, archived_at=now)
        cls.invitee = make_admin('qc', owning_org=cls.org, permissions=keys['qc'], first_seen_at=None,
                                 joined=False)
        cls.untouched = make_admin('reviewer', owning_org=cls.org)
        cls.open_inv = cls.invite('finance', 'open')
        cls.lapsed_inv = cls.invite('qc', 'lapsed', revoked_at=now)

    @classmethod
    def invite(cls, role, tag, **kw):
        return Invitation.objects.create(
            audience='staff', email=f'{tag}@example.test', name='Invitee', role=role, organisation=cls.org,
            code=f'd3-{tag}', expires_at=timezone.now() + datetime.timedelta(days=7), **kw)

    def run_cmd(self, *args, refused=False):
        out = io.StringIO()
        if not refused:
            call_command(CMD, *args, stdout=out)
            return out.getvalue()
        with self.assertRaisesMessage(CommandError, 'REFUSED') as caught:
            call_command(CMD, *args, stdout=out)
        return out.getvalue() + str(caught.exception)

    def apply(self, finance=3, qc=2, invitations=1, **kw):
        return self.run_cmd('--apply', '--expect-finance', str(finance), '--expect-qc', str(qc),
                            '--expect-invitations', str(invitations), **kw)

    def snapshot(self):
        return (list(PartnerAdmin.objects.order_by('pk').values_list('pk', 'role', 'permissions')),
                list(Invitation.objects.order_by('pk').values_list('pk', 'role')),
                list(sm._model().objects.order_by('pk').values_list('pk', 'partner_admin_id', 'role', 'left_at')),
                StaffPermissionChange.objects.count())


class DryRun(_World):
    def test_reports_every_row_by_id_and_writes_nothing(self):
        before = self.snapshot()
        out = self.run_cmd()
        self.assertEqual(self.snapshot(), before)
        for a in (self.finance, self.finance_in, self.qc, self.archived, self.invitee):
            self.assertIn(f'id={a.pk} ', out)
        self.assertNotIn(f'id={self.untouched.pk} ', out)
        self.assertIn(f'id={self.finance.pk} role=finance -> admin', out)
        self.assertNotIn('join', out)                    # D3 joins nobody: there is nothing to report
        self.assertIn(f'invitation id={self.open_inv.pk} role=finance left as it is', out)
        self.assertNotIn(f'invitation id={self.lapsed_inv.pk}', out)
        self.assertIn('totals: finance=3 qc=2 invitations=1', out)
        self.assertNotIn('@', out)   # ids only


class Apply(_World):
    def test_relabels_only_and_keeps_what_everyone_holds(self):
        rows = (self.finance, self.finance_in, self.qc, self.archived, self.invitee)
        held = {a.pk: _held(a) for a in rows}
        seats = list(sm._model().objects.order_by('pk').values_list('pk', 'partner_admin_id', 'role', 'left_at'))
        with self.assertLogs('apps.scholarship.retire_legacy_labels', logging.INFO) as logs:
            self.apply()
        for a in rows:
            a.refresh_from_db()
            self.assertEqual(a.role, {'finance': 'admin', 'qc': 'reviewer'}[
                'finance' if a.pk in (self.finance.pk, self.finance_in.pk, self.archived.pk) else 'qc'])
            self.assertEqual(_held(a), held[a.pk], a.pk)
            change = StaffPermissionChange.objects.get(target=a)
            self.assertEqual((change.kind, change.changed_by_role, change.before, change.after),
                             ('role_change', 'migration', change.before, change.before))
        # the tables stay exactly as they are: no membership row is opened, closed or moved
        self.assertEqual(list(sm._model().objects.order_by('pk').values_list('pk', 'partner_admin_id', 'role', 'left_at')),
                         seats)
        self.assertNotIn(sm.ADMIN, sm.open_roles(self.finance))
        self.assertIn(sm.ADMIN, sm.open_roles(self.finance_in))
        self.assertNotIn(sm.ADMIN, sm.open_roles(self.archived))
        self.assertNotIn(sm.ADMIN, sm.open_roles(self.invitee))
        self.open_inv.refresh_from_db()
        self.lapsed_inv.refresh_from_db()
        self.assertEqual((self.open_inv.role, self.lapsed_inv.role), ('finance', 'qc'))   # F2: left as they are
        self.assertEqual(sum('d3_label_retired' in m for m in logs.output), 5)
        self.assertFalse(any('invitation' in m for m in logs.output))
        self.assertFalse(any('@' in m for m in logs.output))
        self.assertFalse(StaffPermissionChange.objects.filter(target=self.untouched).exists())

    def test_a_second_run_changes_nothing(self):
        self.apply()
        before = self.snapshot()
        out = self.run_cmd()
        self.assertIn('totals: finance=0 qc=0 invitations=1', out)   # the open invitation is left: still counted
        self.apply(0, 0, 1)
        self.assertEqual(self.snapshot(), before)


class Refusals(_World):
    def assert_refused(self, **counts):
        before = self.snapshot()
        out = self.apply(refused=True, **counts)
        self.assertEqual(self.snapshot(), before)
        return out

    def test_apply_without_the_counts_is_refused(self):
        before = self.snapshot()
        with self.assertRaisesMessage(CommandError, '--apply needs'):
            call_command(CMD, '--apply', '--expect-finance', '3', stdout=io.StringIO())
        self.assertEqual(self.snapshot(), before)

    def test_counts_that_do_not_match_the_plan_are_refused(self):
        self.assertIn('not the expected', self.assert_refused(invitations=0))

    def test_the_join_count_is_gone(self):
        # D3 joins nobody, so the old --expect-joins is no option: an operator who passes it is stopped.
        before = self.snapshot()
        with self.assertRaises(CommandError):
            call_command(CMD, '--apply', '--expect-finance', '3', '--expect-qc', '2', '--expect-joins', '1',
                         '--expect-invitations', '1', stdout=io.StringIO())
        self.assertEqual(self.snapshot(), before)

    def test_null_keys_refuse_the_whole_run_a_dry_run_too(self):
        PartnerAdmin.objects.filter(pk=self.qc.pk).update(permissions=None)
        before = self.snapshot()
        out = self.run_cmd(refused=True)                 # the dry run refuses too: a non-zero exit
        self.assertIn('keys NULL', out)
        self.assertEqual(self.snapshot(), before)
        self.assertIn(f'ids {self.qc.pk}', self.assert_refused())

    def test_keys_that_are_not_a_list_are_refused(self):
        PartnerAdmin.objects.filter(pk=self.finance.pk).update(permissions={'payments_approve': True})
        self.assertIn('keys not a list', self.assert_refused())

    def test_a_super_is_refused(self):
        # `is_super` reads the role, so a row found by a retired label is never a super; the guard is kept
        # against a future marker and proved on the predicate itself.
        row = PartnerAdmin.objects.get(pk=self.qc.pk)
        row.role = 'super'
        self.assertEqual(d3.row_refusals(row), ['super'])

    def test_a_plan_that_moved_under_the_lock_is_refused(self):
        rows, invites = d3.plan_rows(), d3._open_invitations()
        PartnerAdmin.objects.filter(pk=self.qc.pk).update(role='reviewer')
        before = self.snapshot()
        with self.assertRaisesMessage(CommandError, 'changed since the plan'):
            d3._apply_plan(rows, invites)
        self.assertEqual(self.snapshot(), before)

    def test_an_invitation_opened_after_the_plan_is_refused(self):
        rows, invites = d3.plan_rows(), d3._open_invitations()
        self.invite('qc', 'late')
        with self.assertRaisesMessage(CommandError, 'open invitations changed'):
            d3._apply_plan(rows, invites)
        self.assertEqual(PartnerAdmin.objects.filter(role__in=('finance', 'qc')).count(), 5)
