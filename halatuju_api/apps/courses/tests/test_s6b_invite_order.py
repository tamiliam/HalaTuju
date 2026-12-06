"""ACCESS-BY-SWITCHES S6b (owner, 6 Dec 2026): Invite > Sign-in > Membership > Role.

An invite writes a BARE account (`role='member'`, `permissions=[]`, no membership row); the Invitation keeps
the intended role. The first sign-in stamps `first_seen_at`, accepts the invitation and JOINS that role in
ONE transaction (`invitations.arrive`); a failure refuses the sign-in (503, retryable) and writes nothing.
A re-invite and a restore join nothing either.
"""
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from apps.courses import staff_tables
from apps.courses.models import PartnerAdmin
from apps.courses.models_staff import TeamRoleMembership
from apps.courses.tests.test_m1a_archive_restore import SUPABASE, _Base
from apps.scholarship.models import Invitation
from apps.scholarship.tests.factories import authed_client, unjoined

JOIN = 'apps.courses.staff_membership.join_invited'


def _rows(admin):
    return TeamRoleMembership.objects.filter(partner_admin=admin)


@override_settings(**SUPABASE)
class InviteWritesABareAccountTest(_Base):
    def _invited(self, email, role='reviewer'):
        r = self.invite(self.lead, email, role=role, name='Test Invitee', new_login=(f'uid-{role}', False, None))
        self.assertIn(r.status_code, (200, 201), r.content[:300])
        return PartnerAdmin.objects.get(email=email)

    def test_an_invitee_holds_no_role_no_key_and_no_membership(self):
        for role in ('reviewer', 'admin'):
            acct = self._invited(f'bare-{role}@example.com', role)
            self.assertEqual((acct.role, acct.permissions), ('member', []))
            self.assertFalse(_rows(acct).exists())
            self.assertEqual(Invitation.objects.get(partner_admin=acct).role, role)   # the INTENDED role
            self.assertEqual(staff_tables.tables(acct), ())

    def test_invite_account_leaves_a_mentor_or_source_kind_alone(self):
        self.assertEqual(staff_tables.invite_account('reviewer'), ('member', []))
        self.assertEqual(staff_tables.invite_account('org_admin'), ('member', []))
        self.assertEqual(staff_tables.invite_account('mentor')[0], 'mentor')
        self.assertEqual(staff_tables.invite_account('source_partner')[0], 'source_partner')


@override_settings(**SUPABASE)
class FirstSignInJoinsTest(_Base):
    def _invitee(self, email='join@example.com', role='reviewer'):
        r = self.invite(self.lead, email, role=role, name='Test Invitee')
        self.assertIn(r.status_code, (200, 201), r.content[:300])
        return PartnerAdmin.objects.get(email=email)

    def test_the_first_sign_in_joins_the_invited_role_once(self):
        acct = self._invitee()
        r = authed_client(acct).get('/api/v1/admin/role/')
        self.assertEqual(r.status_code, 200)
        self.assertIn('reviewers', r.json()['tables'])              # the first page load shows the role
        acct.refresh_from_db()
        self.assertIsNotNone(acct.first_seen_at)
        self.assertEqual(acct.role, 'reviewer')
        self.assertEqual(sorted(acct.permissions), sorted(staff_tables.invite_permissions('reviewer')))
        row = _rows(acct).get()
        self.assertEqual((row.role, row.joined_by_id, row.left_at), ('reviewer', self.lead.pk, None))
        self.assertIsNotNone(Invitation.objects.get(partner_admin=acct).accepted_at)
        authed_client(acct).get('/api/v1/admin/role/')              # a second sign-in writes nothing
        self.assertEqual(_rows(acct).count(), 1)

    def test_an_admin_invitee_joins_admins_with_the_admin_start(self):
        acct = self._invitee('admin-join@example.com', role='admin')
        authed_client(acct).get('/api/v1/admin/role/')
        acct.refresh_from_db()
        self.assertEqual(acct.role, 'admin')
        self.assertEqual(sorted(acct.permissions), sorted(staff_tables.invite_permissions('admin')))
        self.assertEqual(list(_rows(acct).values_list('role', flat=True)), ['admin'])

    def test_a_join_failure_refuses_retryably_and_writes_nothing(self):
        acct = self._invitee()
        with patch(JOIN, side_effect=RuntimeError('boom')):
            r = authed_client(acct).get('/api/v1/admin/role/')
        self.assertEqual((r.status_code, r.json()['code']), (503, 'sign_in_retry'))
        acct.refresh_from_db()
        self.assertIsNone(acct.first_seen_at)
        self.assertEqual((acct.role, acct.permissions), ('member', []))
        self.assertFalse(_rows(acct).exists())
        self.assertIsNone(Invitation.objects.get(partner_admin=acct).accepted_at)
        r = authed_client(acct).get('/api/v1/admin/role/')           # the retry joins
        self.assertEqual(r.status_code, 200)
        self.assertEqual(_rows(acct).count(), 1)

    def test_an_expired_credential_joins_nothing(self):
        acct = self._invitee()
        Invitation.objects.filter(partner_admin=acct).update(
            expires_at=timezone.now() - timezone.timedelta(days=1), credential_issued=True)
        authed_client(acct).get('/api/v1/admin/role/')
        acct.refresh_from_db()
        self.assertEqual((acct.role, acct.permissions), ('member', []))
        self.assertFalse(_rows(acct).exists())

    def test_a_cancelled_invitation_joins_nothing(self):
        acct = self._invitee()
        Invitation.objects.filter(partner_admin=acct).update(revoked_at=timezone.now())
        authed_client(acct).get('/api/v1/admin/role/')
        acct.refresh_from_db()
        self.assertEqual(acct.role, 'member')
        self.assertFalse(_rows(acct).exists())

    def test_a_resend_keeps_the_intended_role(self):
        acct = self._invitee()
        with patch('apps.courses.staff_reinvite.reissue_credential', return_value=('pw', None)), \
                patch('apps.courses.views_staff.send_partner_welcome_email', return_value=True) as sent:
            r = authed_client(self.lead).post(f'/api/v1/admin/admins/{acct.pk}/resend/')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(sent.call_args.args[2], 'reviewer')
        self.assertEqual(Invitation.objects.get(partner_admin=acct).role, 'reviewer')


@override_settings(**SUPABASE)
class ReinviteAndRestoreJoinNothingTest(_Base):
    def test_a_restore_writes_a_bare_account(self):
        from apps.courses import staff_archive
        gone = PartnerAdmin.objects.create(
            email='restore@example.com', name='Test Invitee', role='reviewer', owning_organisation=self.org,
            first_seen_at=timezone.now(), archived_at=timezone.now(), is_active=False,
            permissions=['review'])
        with patch('apps.courses.staff_reinvite._new_login', return_value=('uid-r', False, None)):
            row, _, err = staff_archive.restore(gone, name='Test Invitee', role='reviewer', org=None,
                                                owning_org=self.org, temp_password='pw')
        self.assertIsNone(err)
        self.assertEqual((row.role, row.permissions, row.first_seen_at), ('member', [], None))
        self.assertFalse(_rows(row).filter(left_at__isnull=True).exists())

    def test_a_bring_back_writes_a_bare_account(self):
        """Q1 / invite order: a never-signed-in invitee holds no membership (the D1 seed gates on sign-in), so
        the fixture is made `unjoined()`; a bring-back writes a bare account and joins nothing."""
        from apps.courses import staff_reinvite
        with unjoined():
            off = PartnerAdmin.objects.create(
                email='back@example.com', name='Test Invitee', role='reviewer', owning_organisation=self.org,
                is_active=False, permissions=['review'])
        with patch('apps.courses.staff_reinvite._login_for', return_value=('uid-b', False, None)):
            row, _, err = staff_reinvite.bring_back(off, name='Test Invitee', role='admin', org=None,
                                                    owning_org=self.org, temp_password='pw')
        self.assertIsNone(err)
        self.assertEqual((row.role, row.permissions), ('member', []))
        self.assertFalse(_rows(row).exists())

    def test_a_bring_back_closes_a_stray_open_row(self):
        """S6b guard: an open row left on a switched-off account is closed; they return a member, no role."""
        from apps.courses import staff_reinvite
        with unjoined():
            off = PartnerAdmin.objects.create(
                email='stray@example.com', name='Test Invitee', role='reviewer', owning_organisation=self.org,
                is_active=False, permissions=['review'])
        TeamRoleMembership.objects.create(partner_admin_id=off.pk, role='reviewer')
        with patch('apps.courses.staff_reinvite._login_for', return_value=('uid-s', False, None)):
            row, _, err = staff_reinvite.bring_back(off, name='Test Invitee', role='reviewer', org=None,
                                                    owning_org=self.org, temp_password='pw')
        self.assertIsNone(err)
        self.assertFalse(_rows(row).filter(left_at__isnull=True).exists())
        self.assertEqual(_rows(row).count(), 1)   # kept as history, closed

    def test_a_restore_closes_a_stray_open_row(self):
        from apps.courses import staff_archive
        with unjoined():
            gone = PartnerAdmin.objects.create(
                email='stray2@example.com', name='Test Invitee', role='reviewer', owning_organisation=self.org,
                first_seen_at=timezone.now(), archived_at=timezone.now(), is_active=False)
        TeamRoleMembership.objects.create(partner_admin_id=gone.pk, role='admin')
        with patch('apps.courses.staff_reinvite._new_login', return_value=('uid-t', False, None)):
            row, _, err = staff_archive.restore(gone, name='Test Invitee', role='reviewer', org=None,
                                                owning_org=self.org, temp_password='pw')
        self.assertIsNone(err)
        self.assertFalse(_rows(row).filter(left_at__isnull=True).exists())
