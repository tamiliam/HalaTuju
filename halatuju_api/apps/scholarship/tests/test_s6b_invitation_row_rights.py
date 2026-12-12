"""S6b (owner): every Invitations row serves `may_resend` and `may_cancel`, decided by the SAME fence its endpoint
enforces (`staff_invitee.resend_refusal`, `invitations.may_cancel`), so the page shows Resend / Cancel exactly where
the endpoint would act. Each refusal arm is driven through the real endpoint beside the served flag; the list's
query count stays flat as rows grow. example.test addresses only; every Supabase call is mocked."""
from unittest.mock import patch

from datetime import timedelta

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.courses import staff_invitee
from apps.courses.models import PartnerAdmin
from apps.scholarship.models import Invitation
from apps.scholarship.tests.factories import authed_client, make_admin, make_source, unique_suffix
from apps.scholarship.tests.test_s1b_cancel_archives import NEW_LOGIN, _Base

LIST = '/api/v1/admin/invitations/'
RESET = 'apps.courses.staff_reinvite.reissue_credential'
MAIL = 'apps.courses.views_staff.send_partner_welcome_email'


class _Rights(_Base):
    def flags(self, caller, inv, kind):
        r = authed_client(caller).get(f'{LIST}?kind={kind}')
        self.assertEqual(r.status_code, 200, r.content[:200])
        row, = [x for x in r.json()['invitations'] if x['id'] == inv.pk]
        return row['may_resend'], row['may_cancel']

    def resend(self, caller, account):
        with patch(RESET, return_value=('pw', None)), patch(MAIL, return_value=True):
            return authed_client(caller).post(f'/api/v1/admin/admins/{account.pk}/resend/')

    def bare(self, email):
        return make_admin('member', owning_org=self.org, first_seen_at=None, email=email)

    def staff_inv(self, account, role, **kw):
        kw.setdefault('organisation', self.org)
        return Invitation.objects.create(audience='staff', partner_admin=account, email=account.email, role=role,
                                         code=unique_suffix('s6bR'), **kw)

    def source_inv(self, email, org=None):
        org = org or self.org
        person = make_admin('source_partner', owning_org=org, source=make_source(organisation=org), email=email,
                            first_seen_at=None)
        return Invitation.objects.create(audience='source_partner', partner_admin=person, email=person.email,
                                         role='source_partner', organisation=self.org, code=unique_suffix('s6bQ')), person


class TestAllowedRows(_Rights):
    def test_an_org_admins_own_reviewer_invitee_may_be_resent_and_cancelled(self):
        inv, account = self.invite(email='ok1@example.test', uid='u-ok1')
        self.assertEqual(self.flags(self.lead, inv, 'reviewers'), (True, True))
        self.assertEqual(self.resend(self.lead, account).status_code, 200)
        self.assertEqual(self.cancel(self.lead, inv).status_code, 200)

    def test_a_super_sees_both_true_where_the_endpoints_act(self):
        inv, account = self.invite(email='ok2@example.test', uid='u-ok2')
        self.assertEqual(self.flags(self.super, inv, 'reviewers'), (True, True))
        self.assertEqual(self.resend(self.super, account).status_code, 200)
        self.assertEqual(self.cancel(self.super, inv).status_code, 200)

    def test_a_sponsor_row_follows_the_invitations_key(self):
        inv = Invitation.objects.create(audience='sponsor', email='sp1@example.test', organisation=self.org,
                                        code=unique_suffix('s6bS'))
        self.assertEqual(self.flags(self.lead, inv, 'sponsors'), (True, True))
        self.assertEqual(self.cancel(self.lead, inv).status_code, 200)

    def test_an_own_source_user_may_be_resent_and_cancelled(self):
        inv, person = self.source_inv('ok3@example.test')
        self.assertEqual(self.flags(self.lead, inv, 'source'), (True, True))
        r = self.cancel(self.lead, inv)
        self.assertEqual(r.status_code, 200, r.content[:200])
        self.assertTrue(Invitation.objects.get(pk=inv.pk).revoked_at)
        self.assertFalse(PartnerAdmin.objects.get(pk=person.pk).is_active)   # switched off, never archived

    def test_an_older_open_invitation_behind_a_newer_revoked_one_serves_its_open_role(self):
        # The list's preloaded rows (newest first) and the endpoint's own read must give the same answer:
        # the OPEN reviewer invitation decides, not the newer withdrawn org_admin one.
        account = self.bare('ok4@example.test')
        inv = self.staff_inv(account, 'reviewer')
        later = self.staff_inv(account, 'org_admin', revoked_at=timezone.now())
        Invitation.objects.filter(pk=later.pk).update(created_at=timezone.now() + timedelta(seconds=5))
        self.assertEqual(self.flags(self.lead, inv, 'reviewers'), (True, True))
        self.assertEqual(self.cancel(self.lead, inv).status_code, 200)


class TestRefusedRows(_Rights):
    def test_a_role_this_page_never_sent_is_neither(self):   # an org_admin invitation: a super appoints
        account = self.bare('na1@example.test')
        inv = self.staff_inv(account, 'org_admin')
        self.assertEqual(self.flags(self.lead, inv, 'admins'), (False, False))
        self.assertEqual(self.cancel(self.lead, inv).status_code, 404)
        self.assertEqual(self.resend(self.lead, account).status_code, 404)

    def test_an_invitee_since_promoted_to_org_admin_is_neither(self):   # the phone check's row
        inv, account = self.invite(email='na2@example.test', uid='u-na2')
        type(account).objects.filter(pk=account.pk).update(role='org_admin')   # a super promoted the account
        self.assertEqual(self.flags(self.lead, inv, 'reviewers'), (False, False))
        self.assertEqual(self.cancel(self.lead, inv).status_code, 404)
        self.assertEqual(self.resend(self.lead, account).status_code, 404)

    def test_a_super_account_is_never_cancelled_here(self):
        account = make_admin('super', super_admin=True, email='na3@example.test', first_seen_at=timezone.now())
        inv = self.staff_inv(account, 'admin')
        self.assertEqual(self.flags(self.super, inv, 'admins'), (False, False))
        self.assertEqual(self.cancel(self.super, inv).status_code, 404)
        self.assertEqual(self.resend(self.super, account).status_code, 400)   # already_joined
        self.assertEqual(self.flags(self.lead, inv, 'admins'), (False, False))
        self.assertEqual(self.cancel(self.lead, inv).status_code, 404)

    def test_a_source_user_the_caller_may_not_manage_is_neither(self):
        person = make_admin('source_partner', owning_org=self.other, source=make_source(organisation=self.other),
                            email='na4@example.test', first_seen_at=None)
        inv = Invitation.objects.create(audience='source_partner', partner_admin=person, email=person.email,
                                        role='source_partner', organisation=self.org, code=unique_suffix('s6bQ'))
        self.assertEqual(self.flags(self.lead, inv, 'source'), (False, False))
        self.assertEqual(self.cancel(self.lead, inv).status_code, 404)

    def test_a_mentor_invitation_is_never_cancelled_here(self):
        login = make_admin('mentor', owning_org=self.org, email='na5@example.test', first_seen_at=None)
        inv = Invitation.objects.create(audience='mentor', partner_admin=login, email=login.email, role='mentor',
                                        organisation=self.org, mentor=login.mentor, code=unique_suffix('s6bM'))
        resend, cancel = self.flags(self.lead, inv, 'mentor')
        self.assertFalse(cancel)
        self.assertTrue(resend)   # the Mentors page's own Resend (`mentor_invite.manageable`)
        self.assertEqual(self.cancel(self.lead, inv).status_code, 404)

    def test_resend_with_no_open_invitation_is_refused_by_the_same_fence(self):
        inv, account = self.invite(email='na6@example.test', uid='u-na6')
        Invitation.objects.filter(pk=inv.pk).update(revoked_at=timezone.now())
        self.assertEqual(staff_invitee.resend_refusal(self.lead, account), 'no_intended_role')
        r = self.resend(self.lead, account)
        self.assertEqual((r.status_code, r.json()['code']), (409, 'no_intended_role'))

    def test_a_listed_row_with_no_role_serves_no_resend(self):   # its open invitation names no role
        account = self.bare('na7@example.test')
        inv = self.staff_inv(account, 'admin')
        Invitation.objects.filter(pk=inv.pk).update(role='')
        self.assertEqual(staff_invitee.resend_refusal(self.lead, account), 'no_intended_role')
        self.assertEqual(self.resend(self.lead, account).status_code, 409)

    def test_a_caller_without_the_key_is_refused_with_403(self):
        inv, account = self.invite(email='na8@example.test', uid='u-na8')
        self.assertEqual(staff_invitee.resend_refusal(self.colleague, account), 'forbidden')
        self.assertEqual(self.resend(self.colleague, account).status_code, 403)
        viewer = make_admin('admin', owning_org=self.org, permissions=['invitations.view'],
                            first_seen_at=timezone.now())   # reads the list, holds no invitations.edit (P2)
        self.assertFalse(viewer.has_perm('manage_team'))
        self.assertEqual(self.flags(viewer, inv, 'reviewers'), (False, False))
        self.assertEqual(self.resend(viewer, account).status_code, 403)

    def editor(self):
        """Owner rulings 8 and 12 Dec 2026 (TD-964, P2): a team member holding Invitations View and Change, but NOT
        the hidden manage_team key (org admin). P2 moved the staff invite, re-send and cancel onto Invitations
        Change, within the inviter's ceiling: a Reviewer is theirs, an Admin is not (`test_perm_p2_staff_invites`).
        P2 review round 1: they hold `review`, every key a Reviewer starts with, as the ceiling asks."""
        editor = make_admin('admin', owning_org=self.org, first_seen_at=timezone.now(),
                            permissions=['review', 'invitations.view', 'invitations.edit'])
        self.assertFalse(editor.has_perm('manage_team'))
        return editor

    def test_invitations_change_without_manage_team_serves_cancel_and_resend_on_a_reviewer_row(self):   # P2
        inv, account = self.invite(email='na10@example.test', uid='u-na10')
        editor = self.editor()
        self.assertEqual(self.flags(editor, inv, 'reviewers'), (True, True))
        self.assertEqual(self.resend(editor, account).status_code, 200)   # the endpoint itself, not only the flag

    def test_invitations_change_without_manage_team_invites_a_reviewer_but_never_an_admin(self):   # P2
        editor = self.editor()
        with patch(MAIL, return_value=True), patch(NEW_LOGIN, return_value=('u-na12', False, None)):
            r = authed_client(editor).post('/api/v1/admin/invite/', {
                'email': 'na12reviewer@example.test', 'name': 'N', 'role': 'reviewer', 'gift_scope': 'every'},
                format='json')
            self.assertEqual(r.status_code, 201, r.content[:200])
            r = authed_client(editor).post('/api/v1/admin/invite/', {
                'email': 'na12admin@example.test', 'name': 'N', 'role': 'admin'}, format='json')
        self.assertEqual((r.status_code, r.json()['code']), (403, 'role_not_allowed'))
        self.assertTrue(PartnerAdmin.objects.filter(email='na12reviewer@example.test', owning_organisation=self.org)
                        .exists())
        self.assertFalse(PartnerAdmin.objects.filter(email='na12admin@example.test').exists())
        self.assertFalse(Invitation.objects.filter(email='na12admin@example.test').exists())

    def test_invitations_change_without_manage_team_cancels_a_reviewer_invitation(self):   # P2
        inv, account = self.invite(email='na11@example.test', uid='u-na11')
        r = self.cancel(self.editor(), inv)
        self.assertEqual(r.status_code, 200, r.content[:200])
        self.assertFalse(Invitation.objects.filter(pk=inv.pk, revoked_at__isnull=True).exists())   # gone or revoked

    def test_invitations_change_without_manage_team_still_cancels_a_sponsor_invitation(self):
        inv = Invitation.objects.create(audience='sponsor', email='sp2@example.test', organisation=self.org,
                                        code=unique_suffix('s6bS'))
        editor = self.editor()
        self.assertEqual(self.flags(editor, inv, 'sponsors'), (True, True))
        r = self.cancel(editor, inv)
        self.assertEqual(r.status_code, 200, r.content[:200])
        self.assertFalse(Invitation.objects.filter(pk=inv.pk, revoked_at__isnull=True).exists())

    def test_another_organisations_account_under_an_own_invitation_is_never_cancelled(self):
        # S6b review: the fence judges the INVITATION's organisation; the ACCOUNT behind it is org B's, so org A's
        # admin may neither re-send nor cancel it, and the cancel never erases it.
        account = make_admin('member', owning_org=self.other, first_seen_at=None, email='na9@example.test',
                             uid='u-na9')
        inv = self.staff_inv(account, 'reviewer')
        self.assertEqual(self.flags(self.lead, inv, 'reviewers'), (False, False))
        r = self.cancel(self.lead, inv)
        self.assertEqual((r.status_code, r.json()), (404, {'error': 'not_found', 'code': 'not_found'}))
        self.assertTrue(PartnerAdmin.objects.filter(pk=account.pk).exists())
        self.assertIsNone(Invitation.objects.get(pk=inv.pk).revoked_at)
        self.gone.assert_not_called()
        self.assertEqual(self.flags(self.super, inv, 'reviewers')[1], True)   # a super is unchanged


class TestFlatQueries(_Rights):
    def test_the_list_query_count_is_flat_as_invitees_grow(self):
        client = authed_client(self.lead)
        self.invite(email='q1@example.test', uid='u-q1')
        client.get(f'{LIST}?kind=reviewers')
        with CaptureQueriesContext(connection) as few:
            client.get(f'{LIST}?kind=reviewers')
        for i in range(2, 7):
            self.invite(email=f'q{i}@example.test', uid=f'u-q{i}')   # bare invitees: ONE preload for all
        with CaptureQueriesContext(connection) as many:
            rows = client.get(f'{LIST}?kind=reviewers').json()['invitations']
        self.assertEqual(len(rows), 6)
        self.assertEqual(len(many), len(few))

    def test_the_source_list_query_count_is_flat_as_source_users_grow(self):
        client = authed_client(self.lead)
        self.source_inv('qs1@example.test')
        client.get(f'{LIST}?kind=source')
        with CaptureQueriesContext(connection) as few:
            client.get(f'{LIST}?kind=source')
        for i in range(2, 7):
            self.source_inv(f'qs{i}@example.test')
        with CaptureQueriesContext(connection) as many:
            rows = client.get(f'{LIST}?kind=source').json()['invitations']
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(r['may_resend'] and r['may_cancel'] for r in rows))
        self.assertEqual(len(many), len(few))
