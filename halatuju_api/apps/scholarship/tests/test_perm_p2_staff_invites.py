"""P2 (TD-964 core; owner 12 Dec 2026): the Admin and Reviewer (audience `staff`) invite, re-send and cancel answer
to Invitations Change (`invitations.edit`), not `manage_team`, keeping the same-organisation fence, and within the
inviter's CEILING (`apps.courses.staff_invite_ceiling`): never into keys the inviter does not hold
(`staff_permissions_admin.not_held`, reused), and an Admin only with Organisation admin powers. Re-send and cancel
are judged by the same ceiling on the invitation's role. The Team-page actions stay on `manage_team` (TD-965).

Every door is driven through the real endpoint, beside the flag the Invitations list serves for it.
example.test addresses only; every Supabase call is mocked."""
from unittest.mock import patch

from django.utils import timezone

from apps.courses import staff_invite_ceiling, staff_tables
from apps.courses.models import PartnerAdmin
from apps.courses.staff_permissions import ORG_ADMIN_KEY
from apps.scholarship.models import Invitation
from apps.scholarship.tests.factories import authed_client, make_admin
from apps.scholarship.tests.test_s1b_cancel_archives import NEW_LOGIN
from apps.scholarship.tests.test_s6b_invitation_row_rights import LIST, MAIL, _Rights

INVITE = '/api/v1/admin/invite/'


class _P2(_Rights):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        now = timezone.now()
        # Invitations View + Change only: holds no key an Admin starts with, no Organisation admin powers.
        cls.editor = make_admin('admin', owning_org=cls.org, permissions=['invitations.view', 'invitations.edit'],
                                first_seen_at=now)
        cls.foreign_editor = make_admin('admin', owning_org=cls.other,
                                        permissions=['invitations.view', 'invitations.edit'], first_seen_at=now)
        # Every key an Admin starts with, plus Invitations Change; still no Organisation admin powers.
        cls.admin_plus = make_admin('admin', owning_org=cls.org, first_seen_at=now)
        cls.admin_plus.permissions = [*staff_tables.join_permissions('admin'), 'invitations.edit']
        cls.admin_plus.save(update_fields=['permissions'])
        # An organisation admin whose stored list has lost Invitations Change: `manage_team` alone.
        cls.team_only = make_admin('org_admin', owning_org=cls.org, first_seen_at=now)
        cls.team_only.permissions = [k for k in cls.team_only.permissions if k != 'invitations.edit']
        cls.team_only.save(update_fields=['permissions'])

    def post_invite(self, caller, email, role, **extra):
        body = {'email': email, 'name': 'P2 Invitee', 'role': role, 'gift_scope': 'every', **extra}
        with patch(MAIL, return_value=True), patch(NEW_LOGIN, return_value=(f'u-{email}', False, None)):
            return authed_client(caller).post(INVITE, body, format='json')

    def invitable(self, caller, kind):
        r = authed_client(caller).get(f'{LIST}?kind={kind}')
        self.assertEqual(r.status_code, 200, r.content[:200])
        return r.json()['invitable_roles']


class TestTheCeiling(_P2):
    def test_the_callers_hold_what_the_cases_need(self):
        self.assertTrue(self.lead.has_perm('manage_team'))
        self.assertTrue(staff_tables.opens_door(self.lead, 'invitations'))   # an org admin keeps the invite
        self.assertTrue(self.team_only.has_perm('manage_team'))
        self.assertFalse(staff_tables.opens_door(self.team_only, 'invitations'))
        for caller in (self.editor, self.admin_plus):
            self.assertFalse(caller.has_perm('manage_team'))
            self.assertTrue(staff_tables.opens_door(caller, 'invitations'))

    def test_keys_over(self):
        self.assertEqual(staff_invite_ceiling.keys_over(self.super, 'admin'), [])
        self.assertEqual(staff_invite_ceiling.keys_over(self.lead, 'admin'), [])
        self.assertEqual(staff_invite_ceiling.keys_over(self.admin_plus, 'admin'), [ORG_ADMIN_KEY])
        over = staff_invite_ceiling.keys_over(self.editor, 'admin')
        self.assertIn('see_all', over)
        self.assertEqual(over[-1], ORG_ADMIN_KEY)
        # A Reviewer starts with `review` alone, which `not_held` never counts: no holder is over it.
        for caller in (self.editor, self.admin_plus, self.lead, self.colleague):
            self.assertEqual(staff_invite_ceiling.keys_over(caller, 'reviewer'), [])

    def test_the_served_role_lists_follow_the_ceiling(self):
        self.assertEqual(self.invitable(self.editor, 'reviewers'), ['reviewer'])
        self.assertEqual(self.invitable(self.editor, 'admins'), [])
        self.assertEqual(self.invitable(self.admin_plus, 'admins'), [])
        self.assertEqual(self.invitable(self.lead, 'admins'), ['admin'])
        self.assertEqual(self.invitable(self.super, 'admins'), ['admin'])
        self.assertEqual(self.invitable(self.team_only, 'reviewers'), [])


class TestInvite(_P2):
    def test_a_holder_invites_a_reviewer_into_their_own_organisation(self):
        r = self.post_invite(self.editor, 'p2r1@example.test', 'reviewer')
        self.assertEqual(r.status_code, 201, r.content[:200])
        account = PartnerAdmin.objects.get(email='p2r1@example.test')
        self.assertEqual(account.owning_organisation_id, self.org.pk)
        self.assertTrue(Invitation.objects.filter(partner_admin=account, role='reviewer', invited_by=self.editor)
                        .exists())

    def test_an_admin_needs_organisation_admin_powers(self):
        for caller in (self.editor, self.admin_plus):
            r = self.post_invite(caller, 'p2a1@example.test', 'admin')
            self.assertEqual((r.status_code, r.json()['code']), (403, 'role_not_allowed'))
        self.assertFalse(PartnerAdmin.objects.filter(email='p2a1@example.test').exists())
        self.assertEqual(self.post_invite(self.admin_plus, 'p2r2@example.test', 'reviewer').status_code, 201)

    def test_an_organisation_admin_and_a_super_still_invite_an_admin(self):
        self.assertEqual(self.post_invite(self.lead, 'p2a2@example.test', 'admin').status_code, 201)
        self.assertEqual(self.post_invite(self.super, 'p2a3@example.test', 'admin').status_code, 201)

    def test_manage_team_without_invitations_change_is_refused(self):
        r = self.post_invite(self.team_only, 'p2r3@example.test', 'reviewer')
        self.assertEqual(r.status_code, 403, r.content[:200])
        self.assertFalse(PartnerAdmin.objects.filter(email='p2r3@example.test').exists())

    def test_no_key_is_refused(self):
        self.assertEqual(self.post_invite(self.colleague, 'p2r4@example.test', 'reviewer').status_code, 403)
        self.assertFalse(PartnerAdmin.objects.filter(email='p2r4@example.test').exists())

    def test_another_organisation_is_never_reached(self):
        # An org input is ignored: the invite lands in the caller's own organisation.
        r = self.post_invite(self.foreign_editor, 'p2r5@example.test', 'reviewer', org_id=self.org.pk)
        self.assertEqual(r.status_code, 201, r.content[:200])
        self.assertEqual(PartnerAdmin.objects.get(email='p2r5@example.test').owning_organisation_id, self.other.pk)
        # Another organisation's invitee's address is never re-invited from here.
        _inv, account = self.invite(email='p2r6@example.test', uid='u-p2r6')
        r = self.post_invite(self.foreign_editor, 'p2r6@example.test', 'reviewer')
        self.assertEqual((r.status_code, r.json()['code']), (409, 'not_invitable'))
        self.assertEqual(PartnerAdmin.objects.get(pk=account.pk).owning_organisation_id, self.org.pk)


class TestResendAndCancel(_P2):
    def test_a_holder_resends_and_cancels_a_reviewer_invitation(self):
        inv, account = self.invite(email='p2s1@example.test', uid='u-p2s1')
        self.assertEqual(self.flags(self.editor, inv, 'reviewers'), (True, True))
        self.assertEqual(self.resend(self.editor, account).status_code, 200)
        self.assertEqual(self.cancel(self.editor, inv).status_code, 200)
        self.assertFalse(Invitation.objects.filter(pk=inv.pk, revoked_at__isnull=True).exists())

    def test_an_admin_invitation_past_the_ceiling_is_neither_resent_nor_cancelled(self):
        inv, account = self.invite(email='p2s2@example.test', role='admin', uid='u-p2s2')
        for caller in (self.editor, self.admin_plus):
            self.assertEqual(self.flags(caller, inv, 'admins'), (False, False))
            self.assertEqual(self.resend(caller, account).status_code, 404)
            self.assertEqual(self.cancel(caller, inv).status_code, 404)
        self.assertIsNone(Invitation.objects.get(pk=inv.pk).revoked_at)
        self.assertTrue(PartnerAdmin.objects.filter(pk=account.pk).exists())
        self.assertEqual(self.flags(self.lead, inv, 'admins'), (True, True))   # the organisation admin may

    def test_another_organisations_holder_is_refused(self):
        inv, account = self.invite(email='p2s3@example.test', uid='u-p2s3')
        self.assertEqual(self.resend(self.foreign_editor, account).status_code, 404)
        self.assertEqual(self.cancel(self.foreign_editor, inv).status_code, 404)
        self.assertIsNone(Invitation.objects.get(pk=inv.pk).revoked_at)

    def test_manage_team_without_invitations_change_is_refused(self):
        inv, account = self.invite(email='p2s4@example.test', uid='u-p2s4')
        self.assertEqual(self.resend(self.team_only, account).status_code, 403)
        self.assertEqual(self.cancel(self.team_only, inv).status_code, 403)   # the Invitations door
        self.assertIsNone(Invitation.objects.get(pk=inv.pk).revoked_at)

    def test_no_key_is_refused(self):
        inv, account = self.invite(email='p2s5@example.test', uid='u-p2s5')
        self.assertEqual(self.resend(self.colleague, account).status_code, 403)
        self.assertEqual(self.cancel(self.colleague, inv).status_code, 403)
        self.assertIsNone(Invitation.objects.get(pk=inv.pk).revoked_at)
