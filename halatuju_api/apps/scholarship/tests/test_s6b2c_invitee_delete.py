"""S6b-2c (owner Q1, Q2): members-only Add, an invitee is DELETED on Cancel / Revoke. (Q4's Waiting to reply
route was removed by owner decision A, S6b; its tests went with it.)

Invite > Sign-in > Membership > Role: an invitee (never signed in) is not a member and holds no work.
Supabase is mocked; every test drives the real doors. Addresses use example.test.
"""
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from apps.courses.models import PartnerAdmin
from apps.scholarship import invitations, staff_mentor
from apps.scholarship.models import Invitation, ScholarshipApplication
from apps.scholarship.tests.factories import authed_client, make_application
from apps.scholarship.tests.test_s1b_cancel_archives import DELETE, READ, _Base, _unused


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
