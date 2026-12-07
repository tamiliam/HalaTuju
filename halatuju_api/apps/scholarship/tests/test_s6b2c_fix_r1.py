"""S6b-2c fix round 1: deletion of an invitee is the NARROW exception (F1, F2), and three honest answers (F3-F5).

F1: an empty `first_seen_at` is "not recorded", not "never signed in". Revoke and Cancel delete ONLY a bare
(`staff_tables.BARE_ROLE`) row whose Supabase login the same read shows never signed in; anyone else keeps
the old revoke / archive. F2: Revoke never deletes a role Delete refuses. F3: a failed login removal after a
Revoke erase is said. F4: a Resend whose record fails after the password was reissued says the old letter
is dead. F5: an organisation admin with no organisation sees no invitee on Waiting to reply.
Supabase is mocked; every test drives the real doors. Addresses use example.test.
"""
from unittest.mock import patch

from apps.courses.models import PartnerAdmin
from apps.scholarship import invitations
from apps.scholarship.models import Invitation
from apps.scholarship.tests.factories import authed_client, make_admin
from apps.scholarship.tests.test_s1b_cancel_archives import DELETE, KILL, READ, _Base, _unused

WAITING = '/api/v1/admin/waiting-to-reply/'


def _used(uid):
    """The same login, but it HAS signed in (a temporary password still owed)."""
    return {**_unused(uid), 'last_sign_in_at': '2026-12-01T09:00:00Z'}


class _Doors(_Base):
    def labelled(self, role='admin', email='labelled@example.test', uid='uid-lab'):
        """A pre-S6b labelled row with `first_seen_at` NULL ("not recorded") and an open invitation."""
        account = make_admin(role, owning_org=self.org, uid=uid, first_seen_at=None, email=email)
        inv = invitations.create_or_refresh(
            audience='staff', email=account.email, role=role, organisation=self.org,
            invited_by=self.lead, partner_admin=account, credential_issued=True, ttl_days=7)
        return inv, account

    def revoke(self, caller, account, read=_unused, deleted='deleted'):
        with patch(READ, side_effect=read) as self.read, patch(DELETE, return_value=deleted) as self.gone:
            return authed_client(caller).patch(f'/api/v1/admin/admins/{account.pk}/revoke/',
                                               {'action': 'revoke'}, format='json')

    def cancel_with(self, caller, inv, read=_unused):
        with patch(READ, side_effect=read) as self.read, patch(DELETE, return_value='deleted') as self.gone, \
                patch(KILL, return_value='rotated'):
            return authed_client(caller).post(f'/api/v1/admin/invitations/{inv.pk}/cancel/', {}, format='json')

    def assert_revoked_not_deleted(self, r, account):
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertNotIn('deleted', r.json())
        row = PartnerAdmin.objects.get(pk=account.pk)        # the row survives ...
        self.assertFalse(row.is_active)                      # ... and the old suspend ran
        self.gone.assert_not_called()

    def assert_archived_not_deleted(self, r, account):
        self.assertEqual(r.status_code, 200, r.content[:300])
        row = PartnerAdmin.objects.get(pk=account.pk)        # the row survives ...
        self.assertIsNotNone(row.archived_at)                # ... and the old archive ran
        self.assertTrue(Invitation.objects.filter(partner_admin=row).exists())


class TestF1RevokeDeletesOnlyABareUnusedInvitee(_Doors):
    def test_a_labelled_admin_with_no_first_seen_is_suspended_not_deleted(self):
        inv, account = self.labelled()
        self.assert_revoked_not_deleted(self.revoke(self.lead, account), account)

    def test_the_same_row_already_revoked_and_revoked_again_survives(self):
        inv, account = self.labelled()
        PartnerAdmin.objects.filter(pk=account.pk).update(is_active=False)
        self.assert_revoked_not_deleted(self.revoke(self.lead, account), account)

    def test_a_bare_row_whose_login_has_signed_in_is_suspended_not_deleted(self):
        inv, account = self.invite()
        self.assertEqual(account.role, 'member')
        self.assert_revoked_not_deleted(self.revoke(self.lead, account, read=_used), account)
        self.assertEqual(self.read.call_count, 1)

    def test_control_a_bare_never_used_invitee_is_still_deleted(self):
        inv, account = self.invite()
        r = self.revoke(self.lead, account)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertTrue(r.json()['deleted'])
        self.assertFalse(PartnerAdmin.objects.filter(pk=account.pk).exists())
        self.gone.assert_called_once_with('uid-s1b-1')


class TestF1CancelDeletesOnlyABareUnusedInvitee(_Doors):
    def test_a_labelled_admin_with_no_first_seen_is_archived_not_deleted(self):
        inv, account = self.labelled()
        self.assert_archived_not_deleted(self.cancel_with(self.lead, inv), account)

    def test_the_same_row_already_revoked_is_archived_not_deleted(self):
        inv, account = self.labelled()
        PartnerAdmin.objects.filter(pk=account.pk).update(is_active=False)
        self.assert_archived_not_deleted(self.cancel_with(self.lead, inv), account)

    def test_a_bare_row_whose_login_has_signed_in_is_archived_with_one_read(self):
        inv, account = self.invite()
        self.assert_archived_not_deleted(self.cancel_with(self.lead, inv, read=_used), account)
        self.assertEqual(self.read.call_count, 1)    # the archive reuses the erase's read

    def test_control_a_bare_never_used_invitee_is_still_deleted(self):
        inv, account = self.invite()
        r = self.cancel_with(self.lead, inv)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertFalse(PartnerAdmin.objects.filter(pk=account.pk).exists())
        self.assertFalse(Invitation.objects.filter(pk=inv.pk).exists())


class TestF2RevokeNeverDeletesARoleDeleteRefuses(_Doors):
    def test_a_super_revoking_a_never_signed_in_partner_does_not_delete_it(self):
        account = make_admin('partner', owning_org=self.org, uid='uid-partner', first_seen_at=None,
                             email='partner@example.test')
        self.assert_revoked_not_deleted(self.revoke(self.super, account), account)


class TestF3RevokeSaysAFailedLoginRemoval(_Doors):
    def test_the_reply_tells_support_as_delete_does(self):
        inv, account = self.invite()
        r = self.revoke(self.lead, account, deleted='failed')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual((r.json()['deleted'], r.json()['login']), (True, 'failed'))
        self.assertIn('could not be removed — tell support.', r.json()['message'])

    def test_a_clean_removal_carries_no_warning(self):
        inv, account = self.invite()
        r = self.revoke(self.lead, account)
        self.assertNotIn('tell support', r.json()['message'])


class TestF4ResendRecordFailureAfterARotation(_Doors):
    def test_the_password_is_reissued_before_the_record_and_the_502_says_the_letter_is_dead(self):
        inv, account = self.invite()
        order = []

        def issued(*a, **k):
            order.append('reissue')
            return True

        def record(*a, **k):
            order.append('record')
            raise RuntimeError('boom')

        with patch(READ, side_effect=_unused), \
                patch('apps.courses.supabase_admin.issue_temp_password', side_effect=issued), \
                patch('apps.scholarship.invitations.create_or_refresh', side_effect=record), \
                patch('apps.courses.views_staff.send_partner_welcome_email') as sent:
            r = authed_client(self.lead).post(f'/api/v1/admin/admins/{account.pk}/resend/', {}, format='json')
        self.assertEqual(order, ['reissue', 'record'])
        self.assertEqual((r.status_code, r.json()['code']), (502, 'invite_record_failed'))
        self.assertIn('no longer works', r.json()['error'])
        self.assertIn('Resend again', r.json()['error'])
        self.assertNotIn('Nothing was sent', r.json()['error'])
        sent.assert_not_called()

    def test_with_no_password_reissued_nothing_was_sent_is_still_true(self):
        inv, account = self.invite()
        PartnerAdmin.objects.filter(pk=account.pk).update(supabase_user_id=None)
        with patch('apps.scholarship.invitations.create_or_refresh', side_effect=RuntimeError('boom')), \
                patch('apps.courses.views_staff.send_partner_welcome_email') as sent:
            r = authed_client(self.lead).post(f'/api/v1/admin/admins/{account.pk}/resend/', {}, format='json')
        self.assertEqual((r.status_code, r.json()['code']), (502, 'invite_record_failed'))
        self.assertIn('Nothing was sent', r.json()['error'])
        sent.assert_not_called()


class TestF5WaitingToReplyNoOrganisation(_Doors):
    def test_an_org_admin_with_no_organisation_sees_no_org_less_invitee(self):
        orphan = make_admin('member', owning_org=None, uid='uid-orphan', first_seen_at=None,
                            email='orphan@example.test')
        lost_lead = make_admin('org_admin', owning_org=None, email='lost-lead@example.test')
        r = authed_client(lost_lead).get(WAITING)
        if r.status_code == 200:
            self.assertNotIn(orphan.pk, {row['id'] for row in r.json()['waiting']})
            self.assertEqual(r.json()['waiting'], [])
        else:
            self.assertEqual(r.status_code, 403)
        self.assertIn(orphan.pk, {row['id'] for row in authed_client(self.super).get(WAITING).json()['waiting']})
