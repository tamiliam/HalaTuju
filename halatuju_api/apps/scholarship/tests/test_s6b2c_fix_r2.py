"""S6b-2c fix round 2 (G1): an invitee is deleted only with POSITIVE PROOF its login was never used.

`staff_lifecycle.login_plan_and_use` gives ``used`` False only for a row with no UID at all (no login ever
existed) or a successful read of an existing account with an empty `last_sign_in_at`. A read that FAILED
(Supabase down), found the account GONE (removed by hand) or was INERT (no Supabase settings) proves
nothing: Revoke suspends and Cancel archives as before S6b-2c, and Cancel's archive still refuses on FAILED.
Supabase is mocked (INERT uses the real no-settings path); every test drives the real doors.
"""
from unittest.mock import patch

from django.test import override_settings

from apps.courses.models import PartnerAdmin
from apps.scholarship.models import Invitation
from apps.scholarship.staff_lifecycle import login_plan_and_use, plan_login_retirement
from apps.scholarship.tests.factories import authed_client
from apps.scholarship.tests.test_s1b_cancel_archives import DELETE, KILL, READ
from apps.scholarship.tests.test_s6b2c_fix_r1 import _Doors

NO_SUPABASE = dict(SUPABASE_URL='', SUPABASE_SERVICE_ROLE_KEY='')


def _answer(word):
    return lambda uid: word


class TestG1AFailedReadProvesNothing(_Doors):
    def test_revoke_suspends_with_200_as_before(self):
        inv, account = self.invite()
        self.assert_revoked_not_deleted(self.revoke(self.lead, account, read=_answer('failed')), account)
        self.assertEqual(self.read.call_count, 1)

    def test_cancel_still_refuses_502_and_nothing_is_deleted_or_archived(self):
        inv, account = self.invite()
        r = self.cancel_with(self.lead, inv, read=_answer('failed'))
        self.assertEqual(r.status_code, 502, r.content[:300])
        row = PartnerAdmin.objects.get(pk=account.pk)
        self.assertIsNone(row.archived_at)
        self.assertIsNone(Invitation.objects.get(pk=inv.pk).revoked_at)   # the whole cancel rolled back
        self.gone.assert_not_called()


class TestG1AGoneLoginIsNotDeleted(_Doors):
    def test_revoke_suspends(self):
        inv, account = self.invite()
        self.assert_revoked_not_deleted(self.revoke(self.lead, account, read=_answer('gone')), account)

    def test_cancel_archives(self):
        inv, account = self.invite()
        self.assert_archived_not_deleted(self.cancel_with(self.lead, inv, read=_answer('gone')), account)
        self.gone.assert_not_called()


class TestG1AnInertReadIsNotDeleted(_Doors):
    def test_revoke_suspends(self):
        inv, account = self.invite()
        with override_settings(**NO_SUPABASE), patch(DELETE, return_value='deleted') as self.gone:
            r = authed_client(self.lead).patch(f'/api/v1/admin/admins/{account.pk}/revoke/',
                                               {'action': 'revoke'}, format='json')
        self.assert_revoked_not_deleted(r, account)

    def test_cancel_archives(self):
        inv, account = self.invite()
        with override_settings(**NO_SUPABASE), patch(DELETE, return_value='deleted') as gone, \
                patch(KILL, return_value='rotated'):
            r = authed_client(self.lead).post(f'/api/v1/admin/invitations/{inv.pk}/cancel/', {}, format='json')
        self.assert_archived_not_deleted(r, account)
        gone.assert_not_called()


class TestG1PositiveProofStillDeletes(_Doors):
    def test_no_uid_revoke_still_deletes(self):
        inv, account = self.invite()
        PartnerAdmin.objects.filter(pk=account.pk).update(supabase_user_id=None)
        r = self.revoke(self.lead, account)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertTrue(r.json()['deleted'])
        self.assertFalse(PartnerAdmin.objects.filter(pk=account.pk).exists())
        self.read.assert_not_called()
        self.gone.assert_not_called()

    def test_no_uid_cancel_still_deletes(self):
        inv, account = self.invite()
        PartnerAdmin.objects.filter(pk=account.pk).update(supabase_user_id=None)
        r = self.cancel_with(self.lead, inv)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertFalse(PartnerAdmin.objects.filter(pk=account.pk).exists())

    def test_a_read_with_an_empty_last_sign_in_still_deletes(self):
        inv, account = self.invite()
        r = self.revoke(self.lead, account)
        self.assertTrue(r.json()['deleted'])
        self.assertFalse(PartnerAdmin.objects.filter(pk=account.pk).exists())
        self.gone.assert_called_once_with('uid-s1b-1')


class TestG1PlanLoginRetirementIsUnchanged(_Doors):
    def test_the_word_and_account_pair_is_what_it_was(self):
        inv, account = self.invite()
        for word in ('failed', 'gone', 'inert'):
            with patch(READ, side_effect=_answer(word)):
                self.assertEqual(plan_login_retirement(account), (word, None))
                self.assertEqual(login_plan_and_use(account), (word, None, None))
        PartnerAdmin.objects.filter(pk=account.pk).update(supabase_user_id=None)
        account.refresh_from_db()
        self.assertEqual(login_plan_and_use(account), ('none', None, False))
