"""TD-965 review round 2 (owner, 12 Dec 2026): Team Change "should be able to suspend/delete Members who do not hold
any role"; Invitations opens to nobody new. Both ways, through real requests.

- A Team Change holder WITHOUT Organisation admin powers (`staff_tables.team_edit_only`) suspends, restores and
  deletes ONLY a roleless member (`staff_fence.may_suspend_or_delete`): an Admin, a Reviewer, a member with a table
  seat, a leftover retired label, an invitee intended for a role and a mentor are refused (404, the doors' own
  "not yours" answer), and the served flags (`revocable`, `deletable`, `delete_never`) agree.
- Team Change's other actions keep the plain fence (adding a member to a table, removing a reviewer).
- An organisation admin is unchanged: still suspends and deletes an Admin and a Reviewer.
- Another organisation's Team Change holder: 404.
- Team View alone: `admin/admins/` and `admin/mentors/` carry no never-signed-in invitee and no invitation field;
  Team View + Invitations View still get them.
example.test addresses only; every Supabase call is mocked.
"""
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_fence
from apps.courses.models import PartnerAdmin
from apps.scholarship.models import Invitation
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_org, unique_suffix
from apps.scholarship.tests.test_mentoring import make_mentor

ADMINS = '/api/v1/admin/admins/'
STAFF = '/api/v1/admin/staff/'
MENTORS = '/api/v1/admin/mentors/'
TEAM_REVIEWERS = '/api/v1/admin/team/reviewers/'
KILL = 'apps.courses.supabase_admin.kill_temp_password'


def _set(by, who, keys):
    r = authed_client(by).patch(f'{ADMINS}{who.pk}/permissions/', {'permissions': list(keys), 'v2': True},
                                format='json')
    assert r.status_code == 200, r.content[:300]


def _row(response, pk, key):
    body = response.json()
    rows = next(v for v in body.values() if isinstance(v, list))
    return next(r for r in rows if r['id'] == pk)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class _Fence(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org, cls.other_org = make_org(), make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.other_lead = make_admin('org_admin', owning_org=cls.other_org)
        cls.editor = make_admin('reviewer', owning_org=cls.org)          # review + team.view + team.edit
        cls.viewer = make_admin('reviewer', owning_org=cls.org)          # review + team.view
        cls.inviter = make_admin('reviewer', owning_org=cls.org)         # review + team.view + invitations.view
        cls.other_editor = make_admin('reviewer', owning_org=cls.other_org)

    def setUp(self):
        _set(self.lead, self.editor, ['review', 'team.view', 'team.edit'])
        _set(self.lead, self.viewer, ['review', 'team.view'])
        _set(self.lead, self.inviter, ['review', 'team.view', 'invitations.view'])
        _set(self.other_lead, self.other_editor, ['review', 'team.view', 'team.edit'])
        self.admin = make_admin('admin', owning_org=self.org, joined=False)   # no group seat: Delete reaches it
        self.reviewer = make_admin('reviewer', owning_org=self.org, joined=False)
        self.member = make_admin('member', owning_org=self.org)
        self.seated = make_admin('member', owning_org=self.org)
        r = authed_client(self.lead).post(TEAM_REVIEWERS, {'admin_id': self.seated.pk, 'action': 'add'},
                                          format='json')
        assert r.status_code == 200, r.content[:300]

    def revoke(self, caller, target, action='revoke'):
        return authed_client(caller).patch(f'{ADMINS}{target.pk}/revoke/', {'action': action}, format='json')

    def delete(self, caller, target):
        return authed_client(caller).delete(f'{ADMINS}{target.pk}/')

    def invitee(self, role, email):
        """A bare never-signed-in row and its open staff invitation to ``role``."""
        account = make_admin('member', owning_org=self.org, first_seen_at=None, email=email)
        Invitation.objects.create(audience='staff', partner_admin=account, email=email, role=role,
                                  organisation=self.org, code=unique_suffix('td965r2'))
        return account


class TeamChangeRefusedOnRoleHolders(_Fence):
    def targets(self):
        return {'admin': self.admin, 'reviewer': self.reviewer, 'seated member': self.seated,
                'leftover finance': make_admin('finance', owning_org=self.org, joined=False),
                'reviewer invitee': self.invitee('reviewer', 'td965r2-inv1@example.test')}

    def test_suspend_is_refused_and_nothing_changes(self):
        for name, target in self.targets().items():
            with self.subTest(target=name):
                self.assertEqual(self.revoke(self.editor, target).status_code, 404)
                self.assertTrue(PartnerAdmin.objects.get(pk=target.pk).is_active)

    def test_restore_is_refused(self):
        for name, target in self.targets().items():
            with self.subTest(target=name):
                PartnerAdmin.objects.filter(pk=target.pk).update(is_active=False)
                self.assertEqual(self.revoke(self.editor, target, 'restore').status_code, 404)
                self.assertFalse(PartnerAdmin.objects.get(pk=target.pk).is_active)

    def test_delete_is_refused_and_the_row_stays(self):
        for name, target in self.targets().items():
            with self.subTest(target=name):
                self.assertEqual(self.delete(self.editor, target).status_code, 404)
                self.assertEqual(authed_client(self.editor).delete(f'{ADMINS}{target.pk}/', {'archive': True},
                                                                   format='json').status_code, 404)
                self.assertTrue(PartnerAdmin.objects.filter(pk=target.pk).exists())

    def test_the_served_flags_agree(self):
        admins, staff = authed_client(self.editor).get(ADMINS), authed_client(self.editor).get(STAFF)
        for target in (self.admin, self.reviewer, self.seated):
            with self.subTest(target=target.pk):
                row = _row(admins, target.pk, 'admins')
                self.assertFalse(row['revocable'])
                self.assertFalse(row['deletable'])
                self.assertTrue(row['delete_never'])
                self.assertTrue(row['manageable'])     # the fence itself is unchanged
                row = _row(staff, target.pk, 'staff')
                self.assertFalse(row['revocable'])
                self.assertFalse(row['deletable'])
                # Review round 3: a seated row reads `in_a_group` (greyed, with its hint) for Team Change.
                self.assertEqual(row['delete_never'], 'in_a_group' if target is self.seated else 'not_manageable')

    def test_the_rule_itself(self):
        self.assertFalse(staff_fence.holds_no_role(self.admin))
        self.assertFalse(staff_fence.holds_no_role(self.seated))
        self.assertFalse(staff_fence.holds_no_role(make_admin('qc', owning_org=self.org, joined=False)))
        self.assertTrue(staff_fence.holds_no_role(self.member))
        bare = make_admin('member', owning_org=self.org, first_seen_at=None, email='td965r2-bare@example.test')
        self.assertFalse(staff_fence.holds_no_role(bare))    # review round 3: never signed in is never roleless


class TeamChangeOnRoleless(_Fence):
    def test_suspends_restores_and_deletes_a_roleless_member(self):
        self.assertEqual(self.revoke(self.editor, self.member).status_code, 200)
        self.assertFalse(PartnerAdmin.objects.get(pk=self.member.pk).is_active)
        self.assertEqual(self.revoke(self.editor, self.member, 'restore').status_code, 200)
        self.assertTrue(PartnerAdmin.objects.get(pk=self.member.pk).is_active)
        self.assertEqual(self.delete(self.editor, self.member).status_code, 200)
        self.assertFalse(PartnerAdmin.objects.filter(pk=self.member.pk).exists())

    def test_the_served_flags_offer_it(self):
        row = _row(authed_client(self.editor).get(ADMINS), self.member.pk, 'admins')
        self.assertTrue(row['revocable'])
        self.assertTrue(row['deletable'])
        row = _row(authed_client(self.editor).get(STAFF), self.member.pk, 'staff')
        self.assertTrue(row['revocable'])
        self.assertTrue(row['deletable'])

    def test_the_other_team_change_actions_keep_the_plain_fence(self):
        c = authed_client(self.editor)
        r = c.post(TEAM_REVIEWERS, {'admin_id': self.member.pk, 'action': 'add'}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        r = c.post(TEAM_REVIEWERS, {'admin_id': self.seated.pk, 'action': 'remove', 'to_no_group': True},
                   format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        # Out of Reviewers, the seated member holds no role: now Team Change may suspend them.
        self.assertEqual(self.revoke(self.editor, self.seated).status_code, 200)


class TeamChangeOnMentors(_Fence):
    def setUp(self):
        super().setUp()
        self.mentor = make_mentor(self.org, 'R2 Mentor', email='td965r2-mentor@example.test')
        self.login = PartnerAdmin.objects.get(mentor=self.mentor)

    def test_deactivate_reactivate_and_delete_are_refused(self):
        c = authed_client(self.editor)
        with patch(KILL, return_value='killed') as killed:
            self.assertEqual(c.post(f'{MENTORS}{self.mentor.pk}/deactivate/', {}, format='json').status_code, 404)
        killed.assert_not_called()
        self.mentor.deactivated_at = timezone.now()
        self.mentor.save(update_fields=['deactivated_at'])
        self.assertEqual(c.post(f'{MENTORS}{self.mentor.pk}/reactivate/', {}, format='json').status_code, 404)
        self.assertEqual(c.delete(f'{MENTORS}{self.mentor.pk}/').status_code, 404)
        self.assertTrue(PartnerAdmin.objects.filter(pk=self.login.pk).exists())

    def test_the_served_flags_agree(self):
        row = _row(authed_client(self.editor).get(STAFF), self.login.pk, 'staff')
        self.assertFalse(row['revocable'])
        self.assertFalse(row['deletable'])
        row = _row(authed_client(self.editor).get(MENTORS), self.mentor.pk, 'mentors')
        self.assertTrue(row['delete_never'])
        self.assertTrue(row['manageable'])       # Remove (to "No group") stays Team Change's

    def test_the_organisation_admin_is_unchanged(self):
        row = _row(authed_client(self.lead).get(STAFF), self.login.pk, 'staff')
        self.assertTrue(row['revocable'])
        with patch(KILL, return_value='killed'):
            r = authed_client(self.lead).post(f'{MENTORS}{self.mentor.pk}/deactivate/', {}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])


class OrganisationAdminUnchanged(_Fence):
    def test_suspends_and_restores_an_admin_and_a_reviewer(self):
        for target in (self.admin, self.reviewer):
            with self.subTest(target=target.role):
                self.assertEqual(self.revoke(self.lead, target).status_code, 200)
                self.assertFalse(PartnerAdmin.objects.get(pk=target.pk).is_active)
                self.assertEqual(self.revoke(self.lead, target, 'restore').status_code, 200)

    def test_deletes_an_admin_and_a_reviewer(self):
        for target in (self.admin, self.reviewer):
            with self.subTest(target=target.role):
                self.assertTrue(_row(authed_client(self.lead).get(ADMINS), target.pk, 'admins')['deletable'])
                self.assertEqual(self.delete(self.lead, target).status_code, 200)
                self.assertFalse(PartnerAdmin.objects.filter(pk=target.pk).exists())


class AnotherOrganisation(_Fence):
    def test_refused_even_on_a_roleless_member(self):
        for action in ('revoke', 'restore'):
            with self.subTest(action=action):
                self.assertEqual(self.revoke(self.other_editor, self.member, action).status_code, 404)
        self.assertEqual(self.delete(self.other_editor, self.member).status_code, 404)
        self.assertEqual(self.revoke(self.other_lead, self.admin).status_code, 404)
        self.assertEqual(self.delete(self.other_lead, self.reviewer).status_code, 404)
        self.assertTrue(PartnerAdmin.objects.get(pk=self.member.pk).is_active)


class InviteesStayOnInvitations(_Fence):
    def setUp(self):
        super().setUp()
        self.pending = self.invitee('reviewer', 'td965r2-pending@example.test')
        self.mentor_invitee = make_mentor(self.org, 'R2 Invited Mentor', email='td965r2-minv@example.test',
                                          first_seen_at=None)
        PartnerAdmin.objects.filter(mentor=self.mentor_invitee).update(supabase_user_id=None)   # never used

    def test_team_view_alone_gets_no_invitee_and_no_invitation_field(self):
        r = authed_client(self.viewer).get(ADMINS)
        self.assertEqual(r.status_code, 200)
        rows = r.json()['admins']
        self.assertNotIn(self.pending.pk, {x['id'] for x in rows})
        self.assertIn(self.member.pk, {x['id'] for x in rows})
        for row in rows:
            self.assertNotIn('invitation', row)
            self.assertNotIn('intended_role', row)
        mentors = authed_client(self.viewer).get(MENTORS).json()['mentors']
        self.assertNotIn(self.mentor_invitee.pk, {x['id'] for x in mentors})

    def test_team_change_alone_gets_none_either(self):
        rows = authed_client(self.editor).get(ADMINS).json()['admins']
        self.assertNotIn(self.pending.pk, {x['id'] for x in rows})

    def test_team_view_and_invitations_view_still_get_them(self):
        for caller in (self.inviter, self.lead):
            with self.subTest(caller=caller.pk):
                rows = authed_client(caller).get(ADMINS).json()['admins']
                row = next(x for x in rows if x['id'] == self.pending.pk)
                self.assertEqual(row['intended_role'], 'reviewer')
                self.assertEqual(row['invitation']['status'], 'invited')
                mentors = authed_client(caller).get(MENTORS).json()['mentors']
                self.assertIn(self.mentor_invitee.pk, {x['id'] for x in mentors})
