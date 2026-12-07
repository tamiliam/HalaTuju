"""S6b-2d (D2, owner rulings 6 Dec 2026): `prune_never_signed_in`, the team accounts that never signed in.

Bucket 1 (active, open invitation) is bared to `member` with no keys and no open membership; bucket 2 (revoked,
or active with no open invitation) and bucket 3 (archived) are deleted as People -> Delete does. Dry run by
default; the whole run refuses on any footprint, group or login not PROVEN unused; `--apply` needs the expected
counts. Supabase is mocked as `test_s1b_cancel_archives` does.
"""
import datetime
import io
import logging
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_membership as sm
from apps.courses.models import PartnerAdmin
from apps.scholarship.management.commands import prune_never_signed_in as d2
from apps.scholarship.models import (Invitation, Mentor, MentorAssignment, ReviewerNote, ScholarshipApplication,
                                     StaffActivity, StaffPermissionChange, StaffProfile)
from apps.scholarship.staff_permissions_admin import history_held
from apps.scholarship.tests.factories import make_admin, make_application, make_org, make_student
from apps.scholarship.tests.test_s1b_cancel_archives import DELETE, KILL, READ, SUPABASE

CMD = 'prune_never_signed_in'


def _unused(uid):
    row = PartnerAdmin.objects.filter(supabase_user_id=uid).first()
    return {'id': uid, 'email': row.email if row else 'nobody@example.test', 'last_sign_in_at': None,
            'identities': [{'provider': 'email'}], 'app_metadata': {'must_change_password': True}}


@override_settings(**SUPABASE)
class _World(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        now = timezone.now()
        # bucket 1: a pre-S6b pending invitee (labelled, keys, joined) with an open invitation
        cls.pending = make_admin('reviewer', owning_org=cls.org, first_seen_at=None)
        cls.invite(cls.pending, 'reviewer')
        # bucket 2: revoked, never signed in, no open invitation
        cls.revoked = make_admin('reviewer', owning_org=cls.org, first_seen_at=None, joined=False,
                                 is_active=False)
        cls.invite(cls.revoked, 'reviewer', revoked_at=now)
        # bucket 3: archived by Cancel under S1b
        cls.archived = make_admin('reviewer', owning_org=cls.org, first_seen_at=None, joined=False,
                                  is_active=False, archived_at=now)
        # untouched: signed in (live and archived), a super, a mentor, a source and a partner never signed in
        cls.signed_in = make_admin('reviewer', owning_org=cls.org)
        cls.archived_signed_in = make_admin('reviewer', owning_org=cls.org, joined=False, archived_at=now)
        cls.others = [make_admin('super', super_admin=True, first_seen_at=None),
                      make_admin('mentor', owning_org=cls.org, first_seen_at=None),
                      make_admin('source_partner', owning_org=cls.org, first_seen_at=None),
                      make_admin('partner', owning_org=cls.org, first_seen_at=None)]

    @staticmethod
    def invite(admin, role, **kw):
        return Invitation.objects.create(
            audience='staff', email=admin.email, name='Invitee', role=role, partner_admin=admin,
            code=f'd2-{admin.pk}', expires_at=timezone.now() + datetime.timedelta(days=7), **kw)

    def run_cmd(self, *args, read=_unused, delete='deleted', refused=False):
        """The command's output. ``refused``: it must end in a `CommandError` (a non-zero exit), output kept."""
        out = io.StringIO()
        with patch(READ, side_effect=read) as self.read, patch(DELETE, return_value=delete) as self.gone, \
                patch(KILL, return_value='rotated'):
            if not refused:
                call_command(CMD, *args, stdout=out)
                return out.getvalue()
            with self.assertRaisesMessage(CommandError, 'REFUSED') as caught:
                call_command(CMD, *args, stdout=out)
        return out.getvalue() + str(caught.exception)

    def apply(self, update=1, delete=2, **kw):
        return self.run_cmd('--apply', '--expect-update', str(update), '--expect-delete', str(delete), **kw)

    def assert_nothing_written(self):
        self.assertEqual(PartnerAdmin.objects.get(pk=self.pending.pk).role, 'reviewer')
        self.assertTrue(PartnerAdmin.objects.filter(pk__in=[self.revoked.pk, self.archived.pk]).count() == 2)
        self.gone.assert_not_called()

    def refuses(self, reason, **kw):
        """The dry run names it and exits non-zero; an apply refuses and writes nothing (no AUDIT line either)."""
        out = self.run_cmd(refused=True, **kw)
        self.assertIn(reason, out)
        self.assertIn('dry run: REFUSED', out)
        with self.assertNoLogs('apps.scholarship.prune_never_signed_in', logging.INFO):
            with self.assertRaisesMessage(CommandError, 'REFUSED'):
                self.apply(**kw)
        self.assert_nothing_written()
        self.assertFalse(StaffPermissionChange.objects.exists())
        return out

    def snapshot(self):
        return {a.pk: (a.role, a.is_active, a.archived_at, a.permissions, a.first_seen_at)
                for a in PartnerAdmin.objects.exclude(pk__in=[self.pending.pk, self.revoked.pk, self.archived.pk])}


class TestDryRun(_World):
    def test_reports_each_bucket_and_writes_nothing(self):
        before = self.snapshot()
        out = self.run_cmd()
        self.assertIn(f'id={self.pending.pk} bucket=1 role=reviewer active=yes archived=no open_invitation=yes '
                      'intended_role=reviewer login_plan=- login_used=- mentor=no', out)
        self.assertIn(f'id={self.revoked.pk} bucket=2 role=reviewer active=no archived=no open_invitation=no '
                      'intended_role=- login_plan=delete login_used=no', out)
        self.assertIn(f'id={self.archived.pk} bucket=3 ', out)
        self.assertIn('updates=1 deletes=2', out)
        self.assertIn('dry run: nothing written', out)   # a clean dry run exits 0 (no CommandError)
        self.assertNotIn('example.test', out)   # ids only, never an email
        self.assert_nothing_written()
        self.assertEqual(self.snapshot(), before)

    def test_apply_needs_both_expected_counts(self):
        with self.assertRaises(CommandError):
            self.run_cmd('--apply', '--expect-update', '1')
        self.assert_nothing_written()


class TestApply(_World):
    def test_each_bucket_and_only_those_rows(self):
        before = self.snapshot()
        with self.assertLogs('apps.scholarship.prune_never_signed_in', logging.INFO) as logs:
            out = self.apply()
        row = PartnerAdmin.objects.get(pk=self.pending.pk)
        self.assertEqual((row.role, row.permissions, row.first_seen_at), ('member', [], None))
        self.assertEqual(sm.open_roles(row), set())
        inv = Invitation.objects.get(partner_admin=row)
        self.assertEqual((inv.role, inv.accepted_at, inv.revoked_at), ('reviewer', None, None))  # joins at sign-in
        self.assertFalse(PartnerAdmin.objects.filter(pk__in=[self.revoked.pk, self.archived.pk]).exists())
        self.assertFalse(Invitation.objects.filter(partner_admin_id=self.revoked.pk).exists())
        self.assertEqual(self.gone.call_count, 2)
        self.assertEqual(self.snapshot(), before)   # signed-in, archived signed-in, super, mentor, source, partner
        self.assertIn('applied: updates=1 deletes=2', out)
        text = '\n'.join(logs.output)
        self.assertIn(f'AUDIT d2_invitee_bared target={self.pending.pk}', text)
        self.assertIn(f'AUDIT d2_never_signed_in_deleted target={self.archived.pk} bucket=3', text)
        self.assertNotIn('@', text)

    def test_active_with_no_open_invitation_is_bucket_2(self):
        Invitation.objects.filter(partner_admin=self.pending).update(revoked_at=timezone.now())
        PartnerAdmin.objects.filter(pk=self.pending.pk).update(permissions=[])
        sm.close_all(self.pending, None)
        self.apply(update=0, delete=3)
        self.assertFalse(PartnerAdmin.objects.filter(pk=self.pending.pk).exists())

    def test_no_uid_is_proof_and_is_never_read(self):
        PartnerAdmin.objects.filter(pk__in=[self.revoked.pk, self.archived.pk]).update(supabase_user_id=None)
        self.apply()
        self.read.assert_not_called()
        self.gone.assert_not_called()
        self.assertFalse(PartnerAdmin.objects.filter(pk=self.revoked.pk).exists())

    def test_a_second_run_is_a_no_op(self):
        self.apply()
        out = self.apply(update=0, delete=0)
        self.assertIn('updates=0 deletes=0', out)
        self.read.assert_not_called()

    def test_expect_count_mismatch_writes_nothing(self):
        with self.assertRaisesMessage(CommandError, 'not the expected 3 and 2'):
            self.apply(update=3, delete=2)
        self.assert_nothing_written()

    def test_login_retired_only_after_commit_and_a_failure_is_reported(self):
        seen = []

        def gone(uid):
            seen.append(PartnerAdmin.objects.filter(supabase_user_id=uid).exists())
            return 'failed'

        out = io.StringIO()
        with patch(READ, side_effect=_unused), patch(DELETE, side_effect=gone), \
                patch(KILL, return_value='rotated'), self.captureOnCommitCallbacks(execute=True):
            call_command(CMD, '--apply', '--expect-update', '1', '--expect-delete', '2', stdout=out)
        self.assertEqual(seen, [False, False])   # the rows were already gone when the logins were removed
        self.assertIn('login=failed (could not be removed', out.getvalue())
        self.assertFalse(PartnerAdmin.objects.filter(pk__in=[self.revoked.pk, self.archived.pk]).exists())


class TestRefusals(_World):
    def test_footprint(self):
        app = make_application('submitted')
        ScholarshipApplication.objects.filter(pk=app.pk).update(assigned_to=self.revoked)
        out = self.refuses('REFUSE(footprint)')
        self.assertIn(f'id={self.revoked.pk} bucket=2', out)

    def test_holds_a_group(self):
        sm.join(self.archived, sm.REVIEWER)
        self.refuses('REFUSE(holds a group)')

    def test_used_login(self):
        self.refuses('login_used=yes mentor=no REFUSE(login yes)', read=lambda uid: {**_unused(uid), 'last_sign_in_at': '2026-11-01T00:00:00Z'})

    def test_failed_read(self):
        self.refuses('login_used=unknown: failed', read=lambda uid: 'failed')

    def test_gone_login(self):
        self.refuses('login_used=unknown: gone', read=lambda uid: 'gone')

    def test_id_mismatch(self):
        self.refuses('unknown: id mismatch', read=lambda uid: {**_unused(uid), 'id': 'someone-else'})

    def test_email_mismatch(self):
        self.refuses('unknown: email mismatch', read=lambda uid: {**_unused(uid), 'email': 'other@example.test'})

    def test_a_note_is_a_footprint(self):   # N7: a footprint other than assigned_to
        ReviewerNote.objects.create(application=make_application('submitted'), body='x',
                                    author_email=self.archived.email)
        self.refuses('REFUSE(footprint)')

    def test_an_assignment_event_is_a_footprint(self):   # N7: an audit row naming them
        from apps.scholarship.models import AssignmentEvent
        AssignmentEvent.objects.create(application=make_application('submitted'), by_email=self.revoked.email)
        self.refuses('REFUSE(footprint)')

    def test_every_login_is_read_before_any_write(self):
        calls = []

        def read(uid):
            calls.append(uid)
            return 'failed' if uid == self.archived.supabase_user_id else _unused(uid)

        with self.assertRaisesMessage(CommandError, 'REFUSED'):
            self.apply(read=read)
        self.assert_nothing_written()
        # both bucket-2/3 logins read; the archived one refused before any write, the revoked one not deleted
        self.assertEqual(set(calls), {self.revoked.supabase_user_id, self.archived.supabase_user_id})


class TestSignsOfUse(_World):
    """N3 (owner Q3: any sign of use counts as signed in): a stored sign refuses the whole run, in every bucket."""

    def test_last_seen_at(self):
        PartnerAdmin.objects.filter(pk=self.pending.pk).update(last_seen_at=timezone.now())
        out = self.refuses('REFUSE(sign of use: last_seen_at)')
        self.assertIn(f'ids {self.pending.pk}):', out)

    def test_a_first_sign_in_activity_row(self):
        StaffActivity.objects.create(actor=self.revoked, verb='first_sign_in')
        self.refuses('sign of use: activity first_sign_in')

    def test_an_invitation_accepted_activity_row(self):
        StaffActivity.objects.create(actor=self.pending, verb='invitation_accepted')
        self.refuses('sign of use: activity invitation_accepted')

    def test_an_accepted_invitation(self):
        Invitation.objects.filter(partner_admin=self.revoked).update(revoked_at=None, accepted_at=timezone.now())
        self.refuses('sign of use: accepted invitation')

    def test_their_own_profile(self):
        StaffProfile.objects.create(partner_admin=self.archived)
        self.refuses('sign of use: own profile')


class TestMentorAndOrgAdmin(_World):
    def mentor(self, admin, scholars):
        mentor = Mentor.objects.create(organisation=self.org)
        PartnerAdmin.objects.filter(pk=admin.pk).update(mentor=mentor)
        for _ in range(scholars):
            MentorAssignment.objects.create(application=make_application('submitted'), mentor=mentor)

    def test_a_pending_invitee_who_mentors_refuses_with_the_count(self):   # N4
        self.mentor(self.pending, 2)
        out = self.refuses('mentor=yes scholars=2 REFUSE(mentors 2 scholar(s), active mentor record)')
        self.assertEqual(MentorAssignment.objects.filter(ended_at__isnull=True).count(), 2)   # nothing ended

    def test_a_pending_invitee_with_an_active_mentor_record_and_no_scholars_refuses(self):   # round 3
        self.mentor(self.pending, 0)
        self.refuses('mentor=yes scholars=0 REFUSE(active mentor record)')   # no AUDIT line, nothing written
        mentor = Mentor.objects.get(pk=PartnerAdmin.objects.get(pk=self.pending.pk).mentor_id)
        self.assertIsNone(mentor.deactivated_at)

    def test_a_pending_invitee_with_a_deactivated_mentor_record_is_bared(self):
        self.mentor(self.pending, 0)
        Mentor.objects.filter(pk=PartnerAdmin.objects.get(pk=self.pending.pk).mentor_id).update(
            deactivated_at=timezone.now())
        self.assertIn('mentor=yes scholars=0', self.run_cmd())
        self.apply()
        self.assertEqual(PartnerAdmin.objects.get(pk=self.pending.pk).role, 'member')

    def test_the_sole_org_admin_rule_never_counts_a_never_signed_in_invitee(self):   # N5: why D2 needs no check
        from apps.courses.staff_delete_rules import is_sole_org_admin
        org = make_org()
        invitee = make_admin('org_admin', owning_org=org, first_seen_at=None)
        self.assertFalse(is_sole_org_admin(invitee))            # the ONLY org admin of its organisation
        with transaction.atomic():
            self.assertFalse(is_sole_org_admin(invitee, lock=True))
        invitee.first_seen_at = timezone.now()                  # control: once signed in, the rule counts them
        self.assertTrue(is_sole_org_admin(invitee))

    def test_an_invitee_org_admin_never_counts_as_the_org_admin(self):
        # Owner 25 Nov: an invitee is never an organisation's admin, so `is_sole_org_admin` is False for every
        # never-signed-in row; the organisation's real (signed-in) org admin is not a candidate at all.
        org = make_org()
        invitee = make_admin('org_admin', owning_org=org, first_seen_at=None)
        self.invite(invitee, 'org_admin')
        out = self.apply(update=2, delete=2)
        self.assertIn('applied: updates=2', out)
        self.assertEqual(PartnerAdmin.objects.get(pk=invitee.pk).role, 'member')


class TestUnderTheLock(_World):
    def test_a_change_since_the_plan_rolls_back_with_no_audit_line_and_no_history(self):   # N7, N2, N1
        real = d2.plan_rows

        def plan_then_sign_in():
            rows = real()
            PartnerAdmin.objects.filter(pk=self.archived.pk).update(first_seen_at=timezone.now())
            return rows

        with patch.object(d2, 'plan_rows', side_effect=plan_then_sign_in), \
                self.assertNoLogs('apps.scholarship.prune_never_signed_in', logging.INFO):
            with self.assertRaisesMessage(CommandError, f'row {self.archived.pk} changed since the plan'):
                self.apply()
        self.assert_nothing_written()   # the bare of the earlier row rolled back too
        self.assertFalse(StaffPermissionChange.objects.exists())

    def test_a_sign_of_use_since_the_plan_refuses(self):
        real = d2.plan_rows

        def plan_then_activity():
            rows = real()
            StaffActivity.objects.create(actor=self.revoked, verb='first_sign_in')
            return rows

        with patch.object(d2, 'plan_rows', side_effect=plan_then_activity):
            with self.assertRaisesMessage(CommandError, 'sign of use: activity first_sign_in'):
                self.apply()
        self.assert_nothing_written()


class TestHistoryAndSharedLogin(_World):
    def test_each_bared_invitee_gets_one_history_row_with_what_they_held(self):   # N1
        more = [make_admin(role, owning_org=self.org, first_seen_at=None) for role in ('qc', 'org_admin')]
        for admin in more:
            self.invite(admin, admin.role)
        people = [PartnerAdmin.objects.get(pk=self.pending.pk), *more]
        held = {a.pk: (a.role, history_held(a)) for a in people}
        self.assertTrue(all(keys for _role, keys in held.values()))
        self.apply(update=3, delete=2)
        rows = StaffPermissionChange.objects.filter(target_id__in=held)
        self.assertEqual(rows.count(), 3)
        for row in rows:
            self.assertEqual((row.kind, row.role, row.before, row.after, row.changed_by_role, row.changed_by_email),
                             ('role_change', held[row.target_id][0], list(held[row.target_id][1]), [],
                              'migration', ''))

    def test_a_login_shared_with_a_student_keeps_the_login_and_says_so(self):   # N7
        make_student(supabase_user_id=self.revoked.supabase_user_id)
        self.assertIn(f'id={self.revoked.pk} bucket=2 role=reviewer active=no archived=no open_invitation=no '
                      'intended_role=- login_plan=kept login_used=no', self.run_cmd())
        out = self.apply()
        self.assertFalse(PartnerAdmin.objects.filter(pk=self.revoked.pk).exists())   # the row goes
        self.assertIn(f'id={self.revoked.pk} login=kept (shared with a student, alias or sponsor: the login stays)',
                      out)
        self.assertEqual(self.gone.call_count, 1)   # only the archived row's own login is removed
        self.assertNotIn(self.revoked.supabase_user_id, [c.args[0] for c in self.gone.call_args_list])
