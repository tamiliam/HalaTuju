"""S6b-2c (owner Q1, Q2, Q4): members-only Add, an invitee is DELETED on Cancel / Revoke, Waiting to reply.

Invite > Sign-in > Membership > Role: an invitee (never signed in) is not a member and holds no work.
Supabase is mocked; every test drives the real doors. Addresses use example.test.
"""
from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.courses.models import PartnerAdmin
from apps.scholarship import invitations, staff_mentor
from apps.scholarship.models import Invitation, ScholarshipApplication
from apps.scholarship.tests.factories import authed_client, make_admin, make_application
from apps.scholarship.tests.test_s1b_cancel_archives import DELETE, READ, _Base, _unused

WAITING = '/api/v1/admin/waiting-to-reply/'


class TestQ1MembersOnlyMentorPicker(_Base):
    def test_an_invitee_is_not_eligible_not_listed_and_refused(self):
        inv, account = self.invite()
        self.assertFalse(staff_mentor.eligible(account))
        self.assertNotIn(account.pk, {a.pk for a in staff_mentor.candidates([self.org.pk])})
        mentor, err = staff_mentor.add(self.lead, account)
        self.assertEqual((mentor, err), (None, 'not_eligible'))

    def test_a_member_of_the_same_kind_is_still_offered(self):
        self.assertTrue(staff_mentor.eligible(self.colleague))
        self.assertIn(self.colleague.pk, {a.pk for a in staff_mentor.candidates([self.org.pk])})


class TestQ2RevokeDeletesAnInvitee(_Base):
    def revoke(self, caller, account):
        with patch(READ, side_effect=_unused), patch(DELETE, return_value='deleted') as gone:
            r = authed_client(caller).patch(f'/api/v1/admin/admins/{account.pk}/revoke/',
                                            {'action': 'revoke'}, format='json')
        self.gone = gone
        return r

    def test_revoke_deletes_row_invitations_and_login(self):
        inv, account = self.invite()
        r = self.revoke(self.lead, account)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertTrue(r.json()['deleted'])
        self.assertEqual(r.json()['login'], 'deleted')
        self.assertFalse(PartnerAdmin.objects.filter(pk=account.pk).exists())
        self.assertFalse(Invitation.objects.filter(pk=inv.pk).exists())
        self.gone.assert_called_once_with('uid-s1b-1')

    def test_a_person_who_has_signed_in_is_suspended_as_before(self):
        inv, account = self.invite()
        PartnerAdmin.objects.filter(pk=account.pk).update(first_seen_at=timezone.now())
        r = self.revoke(self.lead, account)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertNotIn('deleted', r.json())
        row = PartnerAdmin.objects.get(pk=account.pk)
        self.assertFalse(row.is_active)
        self.assertIsNone(row.archived_at)
        self.gone.assert_not_called()

    def test_an_invitee_with_work_falls_back_to_the_old_revoke(self):
        inv, account = self.invite()
        app = make_application('submitted')
        ScholarshipApplication.objects.filter(pk=app.pk).update(assigned_to=account)
        r = self.revoke(self.lead, account)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertTrue(PartnerAdmin.objects.filter(pk=account.pk).exists())
        self.assertFalse(PartnerAdmin.objects.get(pk=account.pk).is_active)


class TestQ4WaitingToReply(_Base):
    def test_super_sees_all_an_org_admin_only_their_own(self):
        self.invite(self.lead, email='a@example.test', uid='u-a')
        self.invite(self.foreign_lead, email='b@example.test', uid='u-b')
        mine = {r['email'] for r in authed_client(self.lead).get(WAITING).json()['waiting']}
        self.assertEqual(mine, {'a@example.test'})
        everyone = {r['email'] for r in authed_client(self.super).get(WAITING).json()['waiting']}
        self.assertEqual(everyone, {'a@example.test', 'b@example.test'})

    def test_rows_carry_the_intended_role_status_and_dates(self):
        inv, account = self.invite(role='admin', email='c@example.test', uid='u-c')
        row, = authed_client(self.lead).get(WAITING).json()['waiting']
        self.assertEqual(row['intended_role'], 'admin')          # never the bare 'member' label
        self.assertEqual(row['invitation']['status'], invitations.status_of(inv))
        self.assertTrue(row['invitation']['sent_at'] or row['invitation']['expires_at'])
        self.assertTrue(row['manageable'])

    def test_members_and_archived_are_not_waiting(self):
        self.invite(email='d@example.test', uid='u-d')
        gone = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        PartnerAdmin.objects.filter(pk=gone.pk).update(archived_at=timezone.now())
        ids = {r['id'] for r in authed_client(self.lead).get(WAITING).json()['waiting']}
        self.assertNotIn(self.colleague.pk, ids)
        self.assertNotIn(gone.pk, ids)

    def test_an_org_admin_does_not_get_a_supers_org_admin_invitee_as_manageable(self):
        account = make_admin('member', owning_org=self.org, uid='u-oa', first_seen_at=None)
        invitations.create_or_refresh(
            audience='staff', email=account.email, role='org_admin', organisation=self.org,
            invited_by=self.super, partner_admin=account, credential_issued=True, ttl_days=7)
        by_id = {r['id']: r for r in authed_client(self.lead).get(WAITING).json()['waiting']}
        self.assertFalse(by_id[account.pk]['manageable'])
        self.assertEqual(by_id[account.pk]['intended_role'], 'org_admin')
        sup = {r['id']: r for r in authed_client(self.super).get(WAITING).json()['waiting']}
        self.assertTrue(sup[account.pk]['manageable'])

    def test_a_reviewer_is_refused(self):
        self.assertEqual(authed_client(self.colleague).get(WAITING).status_code, 403)

    def test_the_query_count_is_flat(self):
        client = authed_client(self.lead)
        self.invite(email='e1@example.test', uid='u-e1')
        client.get(WAITING)   # warm any per-process caches
        with CaptureQueriesContext(connection) as few:
            client.get(WAITING)
        for i in range(2, 7):
            self.invite(email=f'e{i}@example.test', uid=f'u-e{i}')
        with CaptureQueriesContext(connection) as many:
            self.assertEqual(len(client.get(WAITING).json()['waiting']), 6)
        self.assertEqual(len(many), len(few))


class TestRecordInvitationIsTransactional(_Base):
    def test_a_failed_record_rolls_the_invite_back_whole(self):
        body = {'email': 'r@example.test', 'name': 'Rollback Person', 'role': 'reviewer', 'gift_scope': 'every'}
        with patch('apps.courses.staff_reinvite._new_login', return_value=('uid-rb', False, None)), \
                patch('apps.scholarship.invitations.create_or_refresh', side_effect=RuntimeError('boom')), \
                patch('apps.courses.views_staff.send_partner_welcome_email') as sent:
            r = authed_client(self.lead).post('/api/v1/admin/invite/', body, format='json')
        self.assertEqual((r.status_code, r.json()['code']), (502, 'invite_record_failed'))
        self.assertFalse(PartnerAdmin.objects.filter(email__iexact='r@example.test').exists())   # no half state
        self.assertFalse(Invitation.objects.filter(email__iexact='r@example.test').exists())
        sent.assert_not_called()

    def test_a_failed_record_on_resend_is_a_502_before_any_email(self):
        inv, account = self.invite()
        with patch('apps.scholarship.invitations.create_or_refresh', side_effect=RuntimeError('boom')), \
                patch('apps.courses.staff_reinvite.reissue_credential', return_value=('pw', None)), \
                patch('apps.courses.views_staff.send_partner_welcome_email') as sent:
            r = authed_client(self.lead).post(f'/api/v1/admin/admins/{account.pk}/resend/', {}, format='json')
        self.assertEqual((r.status_code, r.json()['code']), (502, 'invite_record_failed'))
        sent.assert_not_called()
