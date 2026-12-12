"""P2 (TD-964 core; owner 12 Dec 2026): the Admin and Reviewer (audience `staff`) invite, re-send and cancel answer
to Invitations Change (`invitations.edit`), not `manage_team`, keeping the same-organisation fence, and within the
inviter's CEILING (`apps.courses.staff_invite_ceiling`): never into keys the inviter does not hold
(`staff_permissions_admin.not_held`, reused), and an Admin only with Organisation admin powers. Re-send and cancel
are judged by the same ceiling on the invitation's role. The Team-page actions stay on `manage_team` (TD-965).

Review round 1: the role rules read the invitation's LABEL (`label_of`: an old open `finance` invitation is an
Admin's), and a Reviewer invitation needs every key a Reviewer starts with, `review` included, unless the inviter
holds Organisation admin powers (every organisation admin, migration 0100) or is a super.

Every door is driven through the real endpoint, beside the flag the Invitations list serves for it.
example.test addresses only; every Supabase call is mocked."""
from unittest.mock import patch

from django.utils import timezone

from apps.courses import staff_invite_ceiling, staff_tables
from apps.courses.staff_archive import may_restore
from apps.courses.staff_reinvite import may_reuse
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
        # Invitations View + Change only: holds no key an Admin or a Reviewer starts with, no Organisation admin
        # powers.
        cls.editor = make_admin('admin', owning_org=cls.org, permissions=['invitations.view', 'invitations.edit'],
                                first_seen_at=now)
        # A Reviewer given Invitations Change: holds `review`, every key a Reviewer starts with.
        held = ['review', 'invitations.view', 'invitations.edit']
        cls.reviewer_editor = make_admin('reviewer', owning_org=cls.org, permissions=held, first_seen_at=now)
        cls.foreign_editor = make_admin('reviewer', owning_org=cls.other, permissions=held, first_seen_at=now)
        # Every key a retired `finance` invitation starts with, plus Invitations Change; no Organisation admin powers.
        cls.finance_holder = make_admin('admin', owning_org=cls.org, first_seen_at=now)
        cls.finance_holder.permissions = [*staff_tables.join_permissions('finance'), *held[1:]]
        cls.finance_holder.save(update_fields=['permissions'])
        # Every key an Admin starts with, plus Invitations Change; still no Organisation admin powers.
        cls.admin_plus = make_admin('admin', owning_org=cls.org, first_seen_at=now)
        cls.admin_plus.permissions = [*staff_tables.join_permissions('admin'), 'invitations.edit']
        cls.admin_plus.save(update_fields=['permissions'])
        # An organisation admin whose stored list has lost Invitations Change: `manage_team` alone.
        cls.team_only = make_admin('org_admin', owning_org=cls.org, first_seen_at=now)
        cls.team_only.permissions = [k for k in cls.team_only.permissions if k != 'invitations.edit']
        cls.team_only.save(update_fields=['permissions'])
        # An organisation admin whose Organisation admin powers a super took away (Invitations Change kept).
        cls.powerless = make_admin('org_admin', owning_org=cls.org, first_seen_at=now)
        cls.powerless.permissions = [k for k in cls.powerless.permissions if k != ORG_ADMIN_KEY]
        cls.powerless.save(update_fields=['permissions'])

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
        for caller in (self.editor, self.admin_plus, self.reviewer_editor, self.finance_holder):
            self.assertFalse(caller.has_perm('manage_team'))
            self.assertTrue(staff_tables.opens_door(caller, 'invitations'))

    def test_keys_over(self):
        self.assertEqual(staff_invite_ceiling.keys_over(self.super, 'admin'), [])
        self.assertEqual(staff_invite_ceiling.keys_over(self.lead, 'admin'), [])
        self.assertEqual(staff_invite_ceiling.keys_over(self.admin_plus, 'admin'), [ORG_ADMIN_KEY])
        over = staff_invite_ceiling.keys_over(self.editor, 'admin')
        self.assertIn('see_all', over)
        self.assertEqual(over[-1], ORG_ADMIN_KEY)
        # A Reviewer starts with `review` alone: a holder who is not an organisation admin needs it (round 1).
        for caller in (self.editor, self.admin_plus):
            self.assertEqual(staff_invite_ceiling.keys_over(caller, 'reviewer'), ['review'])
        self.assertFalse(self.lead.has_perm('review'))   # an organisation admin needs no `review` of their own
        for caller in (self.reviewer_editor, self.lead, self.super):
            self.assertEqual(staff_invite_ceiling.keys_over(caller, 'reviewer'), [])
        # Without the powers an organisation admin's stored list decides, as any holder's (CHANGELOG round 1).
        self.assertTrue(staff_tables.opens_door(self.powerless, 'invitations'))
        self.assertEqual(staff_invite_ceiling.keys_over(self.powerless, 'admin'), [ORG_ADMIN_KEY])
        self.assertEqual(staff_invite_ceiling.keys_over(self.powerless, 'reviewer'), ['review'])

    def test_a_reviewer_starts_with_old_keys_only(self):
        # `keys_over` reads a Reviewer's start keys through `resolve` (old keys): a v2 start key needs its own read.
        from apps.courses.staff_permissions import CATALOGUE
        for role in staff_invite_ceiling.KEY_ROLES | {'qc'}:
            self.assertTrue(set(staff_tables.join_permissions(role)) <= set(CATALOGUE), role)

    def test_a_retired_label_is_weighed_as_its_successor(self):   # review round 1, MEDIUM-1
        # The finance holder holds every key a `finance` invitation starts with: only the powers rule refuses it.
        self.assertEqual(staff_invite_ceiling.keys_over(self.finance_holder, 'finance'), [ORG_ADMIN_KEY])
        self.assertEqual(staff_invite_ceiling.keys_over(self.lead, 'finance'), [])
        self.assertEqual(staff_invite_ceiling.keys_over(self.super, 'finance'), [])
        self.assertIn('qc', staff_invite_ceiling.keys_over(self.reviewer_editor, 'qc'))

    def test_the_served_role_lists_follow_the_ceiling(self):
        self.assertEqual(self.invitable(self.editor, 'reviewers'), [])
        self.assertEqual(self.invitable(self.reviewer_editor, 'reviewers'), ['reviewer'])
        self.assertEqual(self.invitable(self.reviewer_editor, 'admins'), [])
        self.assertEqual(self.invitable(self.lead, 'reviewers'), ['reviewer'])
        self.assertEqual(self.invitable(self.editor, 'admins'), [])
        self.assertEqual(self.invitable(self.admin_plus, 'admins'), [])
        self.assertEqual(self.invitable(self.lead, 'admins'), ['admin'])
        self.assertEqual(self.invitable(self.super, 'admins'), ['admin'])
        self.assertEqual(self.invitable(self.team_only, 'reviewers'), [])


    def refused(self, caller, kind):
        r = authed_client(caller).get(f'{LIST}?kind={kind}')
        self.assertEqual(r.status_code, 200, r.content[:200])
        return r.json()['refused_roles']

    def test_the_served_refusals_say_why(self):   # review round 3, LOW-B
        # An organisation admin with the powers whose stored list lost a key an Admin starts with.
        short = make_admin('org_admin', owning_org=self.org, first_seen_at=timezone.now())
        short.permissions = [k for k in short.permissions if k != 'scholars']   # not `see_all`: `qc` implies it
        short.save(update_fields=['permissions'])
        self.assertTrue(staff_tables.opens_door(short, 'invitations'))
        self.assertEqual(staff_invite_ceiling.keys_over(short, 'admin'), ['scholars'])
        self.assertEqual(self.refused(short, 'admins'), {'admin': 'keys'})
        self.assertEqual(self.refused(self.editor, 'admins'), {'admin': 'powers'})
        self.assertEqual(self.refused(self.admin_plus, 'admins'), {'admin': 'powers'})
        self.assertEqual(self.refused(self.editor, 'reviewers'), {'reviewer': 'keys'})
        for caller in (self.lead, self.super):
            self.assertEqual(self.refused(caller, 'admins'), {})
            self.assertEqual(self.refused(caller, 'reviewers'), {})
        self.assertEqual(self.refused(self.reviewer_editor, 'reviewers'), {})
        self.assertEqual(self.refused(self.team_only, 'reviewers'), {})   # no Invitations Change: view-only
        self.assertEqual(staff_invite_ceiling.refusal(self.finance_holder, 'finance'), 'powers')   # by its label


class TestInvite(_P2):
    def test_a_holder_invites_a_reviewer_into_their_own_organisation(self):
        r = self.post_invite(self.reviewer_editor, 'p2r1@example.test', 'reviewer')
        self.assertEqual(r.status_code, 201, r.content[:200])
        account = PartnerAdmin.objects.get(email='p2r1@example.test')
        self.assertEqual(account.owning_organisation_id, self.org.pk)
        self.assertTrue(Invitation.objects.filter(partner_admin=account, role='reviewer',
                                                  invited_by=self.reviewer_editor).exists())

    def test_a_reviewer_needs_the_keys_a_reviewer_starts_with(self):   # review round 1, LOW-2
        for caller in (self.editor, self.admin_plus):
            r = self.post_invite(caller, 'p2r7@example.test', 'reviewer')
            self.assertEqual((r.status_code, r.json()['code']), (403, 'role_not_allowed'))
        self.assertFalse(PartnerAdmin.objects.filter(email='p2r7@example.test').exists())
        self.assertEqual(self.post_invite(self.lead, 'p2r8@example.test', 'reviewer').status_code, 201)

    def test_an_admin_needs_organisation_admin_powers(self):
        for caller in (self.editor, self.admin_plus, self.reviewer_editor, self.finance_holder):
            r = self.post_invite(caller, 'p2a1@example.test', 'admin')
            self.assertEqual((r.status_code, r.json()['code']), (403, 'role_not_allowed'))
        self.assertFalse(PartnerAdmin.objects.filter(email='p2a1@example.test').exists())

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
        self.assertEqual(self.flags(self.reviewer_editor, inv, 'reviewers'), (True, True))
        self.assertEqual(self.resend(self.reviewer_editor, account).status_code, 200)
        self.assertEqual(self.cancel(self.reviewer_editor, inv).status_code, 200)
        self.assertFalse(Invitation.objects.filter(pk=inv.pk, revoked_at__isnull=True).exists())

    def test_a_reviewer_invitation_past_the_ceiling_is_neither_resent_nor_cancelled(self):   # round 1, LOW-2
        inv, account = self.invite(email='p2s6@example.test', uid='u-p2s6')
        for caller in (self.editor, self.admin_plus):
            self.assertEqual(self.flags(caller, inv, 'reviewers'), (False, False))
            self.assertEqual(self.resend(caller, account).status_code, 404)
            self.assertEqual(self.cancel(caller, inv).status_code, 404)
        self.assertIsNone(Invitation.objects.get(pk=inv.pk).revoked_at)

    def test_a_retired_finance_invitation_needs_organisation_admin_powers(self):   # round 1, MEDIUM-1
        account = self.bare('p2f1@example.test')
        inv = self.staff_inv(account, 'finance')
        for caller in (self.finance_holder, self.reviewer_editor, self.editor):
            self.assertEqual(self.flags(caller, inv, 'admins'), (False, False))
            self.assertEqual(self.resend(caller, account).status_code, 404)
            self.assertEqual(self.cancel(caller, inv).status_code, 404)
        self.assertIsNone(Invitation.objects.get(pk=inv.pk).revoked_at)
        self.assertTrue(PartnerAdmin.objects.filter(pk=account.pk).exists())
        self.assertEqual(self.flags(self.lead, inv, 'admins'), (True, True))   # the organisation admin may
        self.assertEqual(self.resend(self.lead, account).status_code, 200)
        self.assertEqual(self.cancel(self.lead, inv).status_code, 200)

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


class TestReinviteAndTheTeamPage(_P2):
    """Review round 1, LOW-4: the re-invite of an archived address (`may_restore`) and of a switched-off row that
    never signed in (`may_reuse`) asked as the inviter, both ways and across organisations; and a holder of
    Invitations Change is still refused the Team page's Revoke, Delete and Role change (TD-965)."""

    def archived(self, email, org=None, role='reviewer'):
        return make_admin(role, owning_org=org or self.org, email=email, first_seen_at=timezone.now(),
                          is_active=False, archived_at=timezone.now())

    def switched_off(self, email, org=None):
        return make_admin('reviewer', owning_org=org or self.org, email=email, first_seen_at=None, is_active=False)

    def test_an_archived_address_is_restored_by_an_own_organisation_holder(self):
        row = self.archived('p2x1@example.test')
        self.assertTrue(row.is_archived)
        for caller in (self.reviewer_editor, self.lead, self.super):
            self.assertTrue(may_restore(caller, row, as_inviter=True))
        self.assertTrue(may_reuse(self.reviewer_editor, row, as_inviter=True))

    def test_an_archived_address_is_refused_without_the_key_or_across_organisations(self):
        row = self.archived('p2x2@example.test')
        for caller in (self.foreign_editor, self.colleague, self.team_only):
            self.assertFalse(may_restore(caller, row, as_inviter=True))
            self.assertFalse(may_reuse(caller, row, as_inviter=True))
        self.assertTrue(may_restore(self.team_only, row))   # the Team page's Restore keeps `manage_team`
        self.assertFalse(may_restore(self.reviewer_editor, row))
        self.assertFalse(may_restore(self.reviewer_editor, self.archived('p2x3@example.test', org=self.other),
                                     as_inviter=True))

    def test_an_archived_address_is_restored_only_within_the_ceiling(self):   # review round 3, LOW-A
        ex_admin = self.archived('p2x7@example.test', role='admin')
        for caller in (self.reviewer_editor, self.editor, self.admin_plus, self.powerless):
            self.assertFalse(may_restore(caller, ex_admin, as_inviter=True))
            self.assertFalse(may_reuse(caller, ex_admin, as_inviter=True))
        for caller in (self.lead, self.super):   # an organisation admin with the powers, a super
            self.assertTrue(may_restore(caller, ex_admin, as_inviter=True))
        ex_reviewer = self.archived('p2x8@example.test')
        self.assertTrue(may_restore(self.reviewer_editor, ex_reviewer, as_inviter=True))   # every Reviewer key
        self.assertFalse(may_restore(self.editor, ex_reviewer, as_inviter=True))   # no `review`
        # Through the real endpoint: the ex-Admin's address re-invited as a Reviewer by the Reviewer holder.
        PartnerAdmin.objects.filter(pk=ex_admin.pk).update(supabase_user_id=None)
        r = self.post_invite(self.reviewer_editor, 'p2x7@example.test', 'reviewer')
        self.assertEqual(r.status_code, 409, r.content[:200])
        self.assertTrue(PartnerAdmin.objects.get(pk=ex_admin.pk).is_archived)

    def test_a_switched_off_row_that_never_signed_in_is_reused_within_the_ceiling(self):
        row = self.switched_off('p2x4@example.test')
        for caller in (self.reviewer_editor, self.lead, self.super):
            self.assertTrue(may_reuse(caller, row, as_inviter=True))
        # Over the ceiling (no `review`), without Invitations Change, or another organisation's holder: refused.
        for caller in (self.editor, self.colleague, self.team_only, self.foreign_editor):
            self.assertFalse(may_reuse(caller, row, as_inviter=True))
        self.assertFalse(may_reuse(self.reviewer_editor, self.switched_off('p2x5@example.test', org=self.other),
                                   as_inviter=True))

    def test_a_switched_off_row_is_invited_again_through_the_real_endpoint(self):
        row = self.switched_off('p2x6@example.test')
        PartnerAdmin.objects.filter(pk=row.pk).update(supabase_user_id=None)   # no old login to read
        r = self.post_invite(self.foreign_editor, 'p2x6@example.test', 'reviewer')
        self.assertEqual((r.status_code, r.json()['code']), (409, 'not_invitable'))
        self.assertFalse(PartnerAdmin.objects.get(pk=row.pk).is_active)
        r = self.post_invite(self.reviewer_editor, 'p2x6@example.test', 'reviewer')
        self.assertEqual(r.status_code, 201, r.content[:200])
        fresh = PartnerAdmin.objects.get(pk=row.pk)
        self.assertEqual((fresh.is_active, fresh.owning_organisation_id), (True, self.org.pk))
        self.assertTrue(Invitation.objects.filter(partner_admin_id=row.pk, revoked_at__isnull=True).exists())

    def test_a_holder_is_still_refused_the_team_page_actions(self):
        target = self.colleague
        for caller in (self.reviewer_editor, self.editor, self.finance_holder):
            client = authed_client(caller)
            base = f'/api/v1/admin/admins/{target.pk}/'
            self.assertEqual(client.patch(f'{base}revoke/', {}, format='json').status_code, 403)
            self.assertEqual(client.delete(base).status_code, 403)
            self.assertEqual(client.patch(f'{base}role/', {'role': 'admin'}, format='json').status_code, 403)
        fresh = PartnerAdmin.objects.get(pk=target.pk)
        self.assertEqual((fresh.role, fresh.is_active, fresh.archived_at), ('reviewer', True, None))
