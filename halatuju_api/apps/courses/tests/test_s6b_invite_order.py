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


@override_settings(**SUPABASE)
class FixA3A4SignInGuardsTest(_Base):
    """S6b fix round A3 / A4: only an active, unarchived row arrives; an expired or absent invitation joins
    nothing, bare or labelled; the first admin/role answer reads the join fresh."""

    def _labelled(self, email, *, inv=True, **kw):
        from apps.scholarship.tests.factories import make_admin
        with unjoined():                     # a labelled invitee written before S6b: no row, never signed in
            acct = make_admin('reviewer', owning_org=self.org, email=email, **{'first_seen_at': None, **kw})
        if inv:
            Invitation.objects.create(audience='staff', email=email, role='reviewer', partner_admin=acct,
                                      organisation=self.org, invited_by=self.lead)
        return acct

    def _bare(self, email, **kw):
        r = self.invite(self.lead, email, name='Test Invitee')
        self.assertIn(r.status_code, (200, 201), r.content[:300])
        acct = PartnerAdmin.objects.get(email=email)
        if kw:
            PartnerAdmin.objects.filter(pk=acct.pk).update(**kw)
            acct.refresh_from_db()
        return acct

    def _arrive(self, acct):
        from apps.scholarship.invitations import arrive
        return arrive(acct)

    def test_an_archived_row_is_never_stamped_and_joins_nothing(self):
        acct = self._bare('a3-archived@example.com', archived_at=timezone.now())
        self.assertFalse(self._arrive(acct))
        acct.refresh_from_db()
        self.assertIsNone(acct.first_seen_at)
        self.assertEqual(acct.role, 'member')
        self.assertFalse(_rows(acct).exists())

    def test_a_revoked_row_is_never_stamped_and_joins_nothing(self):
        acct = self._bare('a3-revoked@example.com', is_active=False)
        self.assertFalse(self._arrive(acct))
        acct.refresh_from_db()
        self.assertIsNone(acct.first_seen_at)
        self.assertFalse(_rows(acct).exists())

    def test_join_invited_itself_refuses_a_revoked_row(self):
        from apps.courses import staff_membership
        acct = self._labelled('a3-revoked-join@example.com', is_active=False, first_seen_at=timezone.now())
        inv = Invitation.objects.get(partner_admin=acct)
        self.assertEqual(staff_membership.join_invited(acct, inv), ([], []))
        self.assertFalse(_rows(acct).exists())

    def test_a_labelled_row_with_an_expired_invitation_joins_nothing(self):
        acct = self._labelled('a3-expired@example.com')
        Invitation.objects.filter(partner_admin=acct).update(
            expires_at=timezone.now() - timezone.timedelta(days=1), credential_issued=True)
        self.assertTrue(self._arrive(acct))
        self.assertFalse(_rows(acct).exists())

    def test_a_labelled_row_with_no_invitation_joins_nothing(self):
        acct = self._labelled('a3-absent@example.com', inv=False)
        self.assertTrue(self._arrive(acct))
        self.assertFalse(_rows(acct).exists())

    def test_a_labelled_pre_s6b_invitee_first_answer_lists_their_tables(self):
        """A4: the sync path never updates the instance's flags; the answer re-reads them."""
        acct = self._labelled('a4-first@example.com')
        r = authed_client(acct).get('/api/v1/admin/role/')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertIn('reviewers', r.json()['tables'])
        self.assertEqual(list(_rows(acct).values_list('role', flat=True)), ['reviewer'])

    def test_a_lost_race_still_answers_fresh(self):
        """A4: `arrive` returning False (another request joined first, AFTER this one read the caller)
        still answers with the join."""
        from apps.courses import staff_membership
        acct = self._bare('a4-race@example.com')

        def racer_won(admin, now=None):
            PartnerAdmin.objects.filter(pk=admin.pk).update(role='reviewer', first_seen_at=timezone.now())
            staff_membership.join(PartnerAdmin.objects.get(pk=admin.pk), 'reviewer')
            return False

        with patch('apps.scholarship.invitations.arrive', side_effect=racer_won):
            r = authed_client(acct).get('/api/v1/admin/role/')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertIn('reviewers', r.json()['tables'])


@override_settings(**SUPABASE)
class FixA5ResendKeepsTheIntendedRoleTest(_Base):
    """S6b fix A5 + review R5: a bare invitee is re-sent with its OPEN invitation's intended role. A revoked (or
    accepted) invitation is never reissued; with none open, Resend refuses 409 `no_intended_role` before any
    password reset."""

    def _resend(self, acct, caller=None):
        with patch('apps.courses.staff_reinvite.reissue_credential', return_value=('pw', None)) as reset, \
                patch('apps.courses.views_staff.send_partner_welcome_email', return_value=True) as sent:
            r = authed_client(caller or self.lead).post(f'/api/v1/admin/admins/{acct.pk}/resend/')
        return r, reset, sent

    def test_a_revoked_higher_role_invitation_is_never_reissued(self):
        r = self.invite(self.lead, 'a5-fallback@example.com', role='admin', name='Test Invitee')
        self.assertIn(r.status_code, (200, 201), r.content[:300])
        acct = PartnerAdmin.objects.get(email='a5-fallback@example.com')
        Invitation.objects.filter(partner_admin=acct).update(revoked_at=timezone.now(), role='org_admin')
        r, reset, sent = self._resend(acct, self.super)    # a super passes the R1 fence; R5 still refuses
        self.assertEqual((r.status_code, r.json()['code']), (409, 'no_intended_role'))
        reset.assert_not_called()
        sent.assert_not_called()
        self.assertFalse(Invitation.objects.filter(partner_admin=acct, revoked_at__isnull=True).exists())

    def test_the_open_invitation_wins_over_a_newer_revoked_one(self):
        r = self.invite(self.lead, 'a5-open@example.com', role='reviewer', name='Test Invitee')
        self.assertIn(r.status_code, (200, 201), r.content[:300])
        acct = PartnerAdmin.objects.get(email='a5-open@example.com')
        Invitation.objects.create(audience='staff', email=acct.email, role='admin', partner_admin=acct,
                                  organisation=self.org, revoked_at=timezone.now())   # newer, cancelled
        r, _reset, sent = self._resend(acct)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(sent.call_args.args[2], 'reviewer')

    def test_no_recoverable_role_is_refused_409_before_any_reset(self):
        from apps.scholarship.tests.factories import make_admin
        acct = make_admin('member', owning_org=self.org, email='a5-none@example.com', first_seen_at=None)
        r, reset, sent = self._resend(acct)
        self.assertEqual((r.status_code, r.json()['code']), (409, 'no_intended_role'))
        reset.assert_not_called()
        sent.assert_not_called()
        self.assertFalse(Invitation.objects.filter(partner_admin=acct).exists())
