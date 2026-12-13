"""TD-965 A2 follow-ups (owner, 12 Dec 2026): a page's actions answer to that page's own permission, split by
page on the server per endpoint (never by a client flag), and a Team Change holder's key changes are capped.

(a) Mentor Resend and Revoke on the Invitations page (`admin/mentors/<id>/resend/`, `/revoke/`,
    `AdminMentorInvitationActionView`) keep Invitations Change (`invitations.edit`); the Team page's mentor actions
    (`<id>/<action>/`, `<id>/`, `<id>/switches/`) are Team Change (`team.edit`). Each door both ways: the right key
    plus the same organisation passes; the other page's key alone is refused (403); another organisation 404;
    no key 403. The Invitations page's Mentor tab serves `manageable` by Invitations Change.
(b) Team -> Emails -> Admin emails (`GET admin/admin-emails/`) opens on Team View (`team.view`); Sources View
    (`sources.view`) alone no longer opens it.
(c) A Team Change holder who is not an org admin or a super adds OR removes only keys they hold themselves
    (403 `not_held`, the row unchanged): the permission editor, the Team table Remove, the Mentor switches. Org
    admins and supers are unaffected.
"""
from unittest.mock import patch

from django.test import TestCase, override_settings

from apps.courses import staff_permissions as sp
from apps.courses.models import PartnerAdmin
from apps.scholarship.models import Mentor
from apps.scholarship.staff_permissions_admin import not_held
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_org
from apps.scholarship.tests.test_mentoring import make_mentor

MENTORS = '/api/v1/admin/mentors/'
INVITE = '/api/v1/admin/invitations/'
NEW_LOGIN = 'apps.courses.staff_reinvite._new_login'
ISSUE = 'apps.courses.supabase_admin.issue_temp_password'
KILL = 'apps.courses.supabase_admin.kill_temp_password'
READ = 'apps.courses.supabase_admin.read_auth_user'
UNTOUCHED = {'id': 'x', 'last_sign_in_at': None, 'app_metadata': {}}
SUPABASE = dict(SUPABASE_SERVICE_ROLE_KEY='svc-key', SUPABASE_URL='https://x.supabase.co')


def _stored(a):
    return list(PartnerAdmin.objects.get(pk=a.pk).permissions or [])


def _give(lead, who, *keys):
    r = authed_client(lead).patch(f'/api/v1/admin/admins/{who.pk}/permissions/',
                                  {'permissions': [*_stored(who), *keys], 'v2': True}, format='json')
    assert r.status_code == 200, r.content[:300]


def _holds(who, key):
    """Whether ``key`` opens for ``who`` as the cap reads it (`not_held`)."""
    return not not_held([key], PartnerAdmin.objects.get(pk=who.pk))


def _set(by, who, keys):
    return authed_client(by).patch(f'/api/v1/admin/admins/{who.pk}/permissions/',
                                   {'permissions': list(keys), 'v2': True}, format='json')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, **SUPABASE)
class _People(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org, cls.other_org = make_org(), make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.other_lead = make_admin('org_admin', owning_org=cls.other_org)
        cls.boss = make_admin('super', super_admin=True)
        cls.inviter = make_admin('admin', owning_org=cls.org)          # + invitations.edit
        cls.editor = make_admin('admin', owning_org=cls.org)           # + team.edit
        cls.plain = make_admin('admin', owning_org=cls.org)            # neither
        cls.other_inviter = make_admin('admin', owning_org=cls.other_org)
        cls.other_editor = make_admin('admin', owning_org=cls.other_org)

    def setUp(self):
        _give(self.lead, self.inviter, 'invitations.edit')
        _give(self.lead, self.editor, 'team.edit')
        _give(self.other_lead, self.other_inviter, 'invitations.edit')
        _give(self.other_lead, self.other_editor, 'team.edit')


class InvitationsPageMentorActions(_People):
    def setUp(self):
        super().setUp()
        with patch(NEW_LOGIN, return_value=('uid-new', False, None)):
            r = authed_client(self.lead).post(INVITE, {'audience': 'mentor', 'name': 'Test Mentor',
                                                       'email': 'a2-mentor@example.test'}, format='json')
        self.assertEqual(r.status_code, 201, r.content[:300])
        self.mentor = Mentor.objects.get()

    def act(self, who, action, mentor=None):
        with patch(ISSUE, return_value=True), patch(KILL, return_value='killed'), patch(READ, return_value=UNTOUCHED), \
                patch('apps.scholarship.staff_lifecycle.login_used_elsewhere', return_value=False):
            return authed_client(who).post(f'{MENTORS}{(mentor or self.mentor).pk}/{action}/', {}, format='json')

    def test_resend_and_revoke_ask_invitations_change(self):
        for action in ('resend', 'revoke'):
            for who, code in ((self.editor, 403), (self.plain, 403), (self.other_inviter, 404),
                              (self.other_editor, 403)):
                with self.subTest(action=action, who=who.pk):
                    self.assertEqual(self.act(who, action).status_code, code)
        self.assertEqual(Mentor.objects.get(pk=self.mentor.pk).deactivated_at, None)   # nothing moved
        self.assertEqual(self.act(self.inviter, 'resend').status_code, 200)
        self.assertEqual(self.act(self.inviter, 'revoke').status_code, 200)

    def test_the_org_admin_and_the_super_keep_both(self):
        self.assertEqual(self.act(self.lead, 'resend').status_code, 200)
        self.assertEqual(self.act(self.boss, 'resend').status_code, 200)

    def test_the_team_actions_ask_team_change(self):
        for who, code in ((self.inviter, 403), (self.plain, 403), (self.other_editor, 404),
                          (self.other_inviter, 403)):
            with self.subTest(who=who.pk):
                self.assertEqual(self.act(who, 'deactivate').status_code, code)
                r = authed_client(who).patch(f'{MENTORS}{self.mentor.pk}/', {'name': 'X'}, format='json')
                self.assertEqual(r.status_code, code)
        self.assertEqual(PartnerAdmin.objects.get(mentor=self.mentor).name, 'Test Mentor')
        # TD-965 R3 (owner 13 Dec): a never-signed-in mentor is edited only from Invitations; Team Change alone: 404.
        r = authed_client(self.editor).patch(f'{MENTORS}{self.mentor.pk}/', {'name': 'Renamed'}, format='json')
        self.assertEqual(r.status_code, 404, r.content[:300])
        self.assertEqual(PartnerAdmin.objects.get(mentor=self.mentor).name, 'Test Mentor')
        # TD-965 R2: a mentor holds a role, so Team Change without org-admin powers may not suspend one
        # (owner: Team Change suspends only members who hold no role); the org admin still may.
        self.assertEqual(self.act(self.editor, 'deactivate').status_code, 404)
        self.assertNotIn(self.act(self.lead, 'deactivate').status_code, (403, 404))

    def test_the_invitations_mentor_tab_says_manageable_by_invitations_change(self):
        for who, may in ((self.inviter, True), (self.lead, True)):
            with self.subTest(who=who.pk):
                body = authed_client(who).get(INVITE + '?kind=mentor').json()
                rows = body['mentor_kind']['mentors'] if 'mentor_kind' in body else body['mentors']
                self.assertEqual([r['manageable'] for r in rows if r['id'] == self.mentor.pk], [may])


class MentorSwitchesOnTeamChange(_People):
    def setUp(self):
        super().setUp()
        self.mentor = make_mentor(self.org, 'Switch Mentor', email='a2-switch@example.test')
        self.login = PartnerAdmin.objects.get(mentor=self.mentor)
        self.url = f'{MENTORS}{self.mentor.pk}/switches/'

    def put(self, who, keys):
        return authed_client(who).patch(self.url, {'mentor_switches': list(keys), 'dry_run': True}, format='json')

    def test_the_door_both_ways(self):
        for who, code in ((self.inviter, 403), (self.plain, 403), (self.other_editor, 404)):
            with self.subTest(who=who.pk):
                self.assertEqual(self.put(who, [sp.MENTOR_ASSIGNED, sp.MENTOR_SUPER]).status_code, code)
        self.assertEqual(self.put(self.lead, [sp.MENTOR_ASSIGNED, sp.MENTOR_SUPER]).status_code, 200)

    def test_a_team_change_holder_moves_no_switch_that_is_not_on_for_them(self):
        before = sp.mentor_switches_on_record(PartnerAdmin.objects.get(pk=self.login.pk))
        r = self.put(self.editor, [sp.MENTOR_ASSIGNED, sp.MENTOR_SUPER])
        self.assertEqual((r.status_code, r.json()['code']), (403, 'not_held'), r.content[:300])
        self.assertEqual(sp.mentor_switches_on_record(PartnerAdmin.objects.get(pk=self.login.pk)), before)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class AdminEmailsOnTeamView(TestCase):
    URL = '/api/v1/admin/admin-emails/'

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.viewer = make_admin('reviewer', owning_org=cls.org)    # + team.view
        cls.sourcer = make_admin('reviewer', owning_org=cls.org)   # + sources.view
        cls.plain = make_admin('reviewer', owning_org=cls.org)

    def setUp(self):
        _give(self.lead, self.viewer, 'team.view')
        _give(self.lead, self.sourcer, 'sources.view')

    def test_both_ways(self):
        self.assertFalse(_holds(self.viewer, 'sources.view'))
        self.assertFalse(_holds(self.sourcer, 'team.view'))
        for who, code in ((self.viewer, 200), (self.lead, 200), (self.sourcer, 403), (self.plain, 403)):
            with self.subTest(who=who.pk):
                self.assertEqual(authed_client(who).get(self.URL).status_code, code)


class RemovalsCapped(_People):
    """The permission editor: a Team Change holder removes only keys they hold; an org admin removes any."""

    def setUp(self):
        super().setUp()
        self.colleague = make_admin('reviewer', owning_org=self.org)
        _give(self.lead, self.colleague, 'team.view', 'billing.approve')
        self.assertTrue(_holds(self.editor, 'team.view'))
        self.assertFalse(_holds(self.editor, 'billing.approve'))

    def test_removing_a_held_key_passes(self):
        r = _set(self.editor, self.colleague, [k for k in _stored(self.colleague) if k != 'team.view'])
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertNotIn('team.view', _stored(self.colleague))

    def test_removing_an_unheld_key_is_refused_and_nothing_moves(self):
        before = _stored(self.colleague)
        r = _set(self.editor, self.colleague, [k for k in before if k != 'billing.approve'])
        self.assertEqual((r.status_code, r.json()['code']), (403, 'not_held'), r.content[:300])
        self.assertIn('billing.approve', r.json().get('keys', ['billing.approve']))
        self.assertEqual(_stored(self.colleague), before)

    def test_the_org_admin_and_the_super_are_unaffected(self):
        for who in (self.lead, self.boss):
            with self.subTest(who=who.pk):
                _give(self.lead, self.colleague, 'billing.approve')
                r = _set(who, self.colleague, [k for k in _stored(self.colleague) if k != 'billing.approve'])
                self.assertEqual(r.status_code, 200, r.content[:300])
                self.assertNotIn('billing.approve', _stored(self.colleague))

    def test_the_editor_is_told_removals_are_capped(self):
        url = f'/api/v1/admin/admins/{self.colleague.pk}/permissions/'
        self.assertTrue(authed_client(self.editor).get(url).json()['removals_capped'])
        self.assertFalse(authed_client(self.lead).get(url).json()['removals_capped'])


class TeamTableRemoveCapped(_People):
    """The Team table Remove takes the table's keys away: a Team Change holder may take only keys they hold."""

    def setUp(self):
        super().setUp()
        self.capped = make_admin('reviewer', owning_org=self.org)
        _give(self.lead, self.capped, 'team.edit')
        # On Admins AND Reviewers (keys seat both), so a Remove from Admins is not `last_table`.
        self.friend = make_admin('reviewer', owning_org=self.org, permissions=['review', 'see_all', 'spending'])
        self.assertFalse(_holds(self.capped, 'see_all'))

    def remove(self, who):
        return authed_client(who).post('/api/v1/admin/team/admins/',
                                       {'admin_id': self.friend.pk, 'action': 'remove', 'dry_run': True}, format='json')

    def test_both_ways(self):
        r = self.remove(self.capped)
        self.assertEqual((r.status_code, r.json()['code']), (403, 'not_held'), r.content[:300])
        self.assertEqual(self.remove(self.lead).status_code, 200)
