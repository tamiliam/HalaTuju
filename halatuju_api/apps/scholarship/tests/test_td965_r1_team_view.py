"""TD-965 review round 1 (owner ruling 13 Dec 2026): the Team page, both ways, through real requests.

- Team View (`team.view`) ALONE opens the Team page and its six tabs, read-only: Members (`admin/staff/`), Admins
  (`admin/admins/`), Reviewers (`admin/reviewers/`, a reviewer's page), Mentors (`admin/mentors/`, a mentor's page),
  Emails (`admin/admin-emails/`, `admin/reviewers/system-emails/`, the reviewer wording `partner-emails/?family=
  reviewer`). Terms is a web tab with no read of its own here. Without `team.view` each read is refused.
- Team View changes nothing: suspend, delete, a Team table Add / Remove, a mentor Add / Remove, the mentor
  invite and its revoke, the reviewer wording PATCH are all refused.
- Team Change (`team.edit`), same organisation: suspends and deletes a roleless member, adds and removes a
  reviewer, adds and removes a mentor, edits the reviewer wording.
- Another organisation's holder: a person page 404, a list never shows this organisation's people, and every
  write 404.
- The Invitations page keeps its own door (`invitations_page` = `invitations.view` + `team.view`): Team View alone
  is refused there.

Note: the mentor invite (`POST admin/invitations/`, audience mentor) and the mentor revoke
(`admin/mentors/<id>/revoke/`) are Invitations-page actions on `invitations.edit` (TD-965 A2 follow-up), not
Team Change; Team View alone is refused on both either way.
"""
import io

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_tables as st
from apps.courses.models import PartnerAdmin
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_org
from apps.scholarship.tests.test_mentoring import make_mentor

STAFF = '/api/v1/admin/staff/'
ADMINS = '/api/v1/admin/admins/'
REVIEWERS = '/api/v1/admin/reviewers/'
MENTORS = '/api/v1/admin/mentors/'
ADMIN_EMAILS = '/api/v1/admin/admin-emails/'
SYSTEM_EMAILS = '/api/v1/admin/reviewers/system-emails/'
WORDING = '/api/v1/admin/scholarship/partner-emails/'
INVITATIONS = '/api/v1/admin/invitations/'
WORDING_KIND = 'reviewer_assigned'


def _stored(a):
    return list(PartnerAdmin.objects.get(pk=a.pk).permissions or [])


def _set(by, who, keys):
    r = authed_client(by).patch(f'/api/v1/admin/admins/{who.pk}/permissions/',
                                {'permissions': list(keys), 'v2': True}, format='json')
    assert r.status_code == 200, r.content[:300]


def _member(org, **kw):
    """A roleless member ("No group"), signed in."""
    return make_admin('member', owning_org=org, first_seen_at=timezone.now(), **kw)


def _ids(response):
    """Every row id a Team list serves, whatever its envelope."""
    body = response.json()
    rows = body if isinstance(body, list) else next(v for v in body.values() if isinstance(v, list))
    return {r['id'] for r in rows}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class _Team(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_partner_email_templates', stdout=io.StringIO())   # the reviewer wording's defaults
        cls.org, cls.other_org = make_org(), make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.other_lead = make_admin('org_admin', owning_org=cls.other_org)
        cls.viewer = make_admin('reviewer', owning_org=cls.org)          # review + team.view
        cls.editor = make_admin('reviewer', owning_org=cls.org)          # review + team.edit
        cls.plain = make_admin('reviewer', owning_org=cls.org)           # review only
        cls.other_viewer = make_admin('reviewer', owning_org=cls.other_org)
        cls.other_editor = make_admin('reviewer', owning_org=cls.other_org)
        cls.colleague = make_admin('reviewer', owning_org=cls.org)       # a reviewer to read and act on

    def setUp(self):
        _set(self.lead, self.viewer, ['review', 'team.view'])
        _set(self.lead, self.editor, ['review', 'team.edit'])
        _set(self.lead, self.plain, ['review'])
        _set(self.other_lead, self.other_viewer, ['review', 'team.view'])
        _set(self.other_lead, self.other_editor, ['review', 'team.edit'])
        self.mentor = make_mentor(self.org, 'R1 Team Mentor', email='r1-team-mentor@example.test')
        self.member = _member(self.org)

    def reads(self):
        return (STAFF, ADMINS, REVIEWERS, f'{REVIEWERS}{self.colleague.pk}/', MENTORS, f'{MENTORS}{self.mentor.pk}/',
                ADMIN_EMAILS, SYSTEM_EMAILS, f'{WORDING}?family=reviewer')


class TeamViewReads(_Team):
    def test_the_doors(self):
        self.assertEqual(st.DOOR_KEYS['team_read'], ('team.view',))
        self.assertEqual(st.DOOR_KEYS['team_roster'], ('team.view',))
        self.assertEqual(st.DOOR_KEYS['mentors_read'], ('team.view',))
        self.assertEqual(st.DOOR_KEYS['team_view'], ('team.view',))
        self.assertEqual(st.DOOR_KEYS['invitations_page'], ('invitations.view', 'team.view'))
        self.assertEqual(st.DOOR_KEYS['team_edit'], ('team.edit',))

    def test_team_view_alone_reads_every_tab(self):
        for url in self.reads():
            with self.subTest(url=url):
                r = authed_client(self.viewer).get(url)
                self.assertEqual(r.status_code, 200, r.content[:300])

    def test_the_lists_carry_the_team(self):
        self.assertIn(self.member.pk, _ids(authed_client(self.viewer).get(STAFF)))
        self.assertIn(self.colleague.pk, _ids(authed_client(self.viewer).get(ADMINS)))
        self.assertIn(self.colleague.pk, _ids(authed_client(self.viewer).get(REVIEWERS)))
        self.assertIn(self.mentor.pk, _ids(authed_client(self.viewer).get(MENTORS)))

    def test_team_change_reads_too(self):
        for url in self.reads():
            with self.subTest(url=url):
                self.assertEqual(authed_client(self.editor).get(url).status_code, 200)

    def test_without_team_view_every_read_is_refused(self):
        for url in self.reads():
            with self.subTest(url=url):
                self.assertEqual(authed_client(self.plain).get(url).status_code, 403)

    def test_the_invitations_page_refuses_team_view_alone(self):
        self.assertEqual(authed_client(self.viewer).get(INVITATIONS).status_code, 403)
        self.assertEqual(authed_client(self.lead).get(INVITATIONS).status_code, 200)


class TeamViewWritesNothing(_Team):
    def test_suspend_and_delete_are_refused(self):
        c = authed_client(self.viewer)
        self.assertEqual(c.patch(f'{ADMINS}{self.member.pk}/revoke/', {'action': 'revoke'}, format='json')
                         .status_code, 403)
        self.assertEqual(c.delete(f'{ADMINS}{self.member.pk}/').status_code, 403)
        member = PartnerAdmin.objects.get(pk=self.member.pk)
        self.assertTrue(member.is_active)

    def test_team_table_add_and_remove_are_refused(self):
        c = authed_client(self.viewer)
        for target, action in ((self.member, 'add'), (self.colleague, 'remove')):
            with self.subTest(action=action):
                r = c.post('/api/v1/admin/team/reviewers/', {'admin_id': target.pk, 'action': action},
                           format='json')
                self.assertEqual(r.status_code, 403)

    def test_mentor_add_remove_invite_and_revoke_are_refused(self):
        c = authed_client(self.viewer)
        self.assertEqual(c.post(f'{MENTORS}staff/', {'admin_id': self.member.pk}, format='json').status_code, 403)
        self.assertEqual(c.post(f'{MENTORS}{self.mentor.pk}/remove/', {'to_no_group': True}, format='json')
                         .status_code, 403)
        self.assertEqual(c.post(f'{MENTORS}{self.mentor.pk}/deactivate/', {}, format='json').status_code, 403)
        self.assertEqual(c.delete(f'{MENTORS}{self.mentor.pk}/').status_code, 403)
        self.assertEqual(c.post(f'{MENTORS}{self.mentor.pk}/revoke/', {}, format='json').status_code, 403)
        r = c.post(INVITATIONS, {'audience': 'mentor', 'name': 'R1 Invitee', 'email': 'r1-invitee@example.test'},
                   format='json')
        self.assertEqual(r.status_code, 403)

    def test_the_reviewer_wording_write_is_refused(self):
        r = authed_client(self.viewer).patch(f'{WORDING}{WORDING_KIND}/', {'enabled': False}, format='json')
        self.assertEqual(r.status_code, 403)


class TeamChangeWrites(_Team):
    def test_suspends_a_roleless_member(self):
        r = authed_client(self.editor).patch(f'{ADMINS}{self.member.pk}/revoke/', {'action': 'revoke'},
                                             format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertFalse(PartnerAdmin.objects.get(pk=self.member.pk).is_active)

    def test_deletes_a_roleless_member(self):
        r = authed_client(self.editor).delete(f'{ADMINS}{self.member.pk}/')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertFalse(PartnerAdmin.objects.filter(pk=self.member.pk).exists())

    def test_adds_and_removes_a_reviewer(self):
        c = authed_client(self.editor)
        r = c.post('/api/v1/admin/team/reviewers/', {'admin_id': self.member.pk, 'action': 'add'}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertIn(self.member.pk, _ids(c.get(REVIEWERS)))
        r = c.post('/api/v1/admin/team/reviewers/', {'admin_id': self.member.pk, 'action': 'remove',
                                                     'to_no_group': True}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertNotIn(self.member.pk, _ids(c.get(REVIEWERS)))

    def test_adds_and_removes_a_mentor(self):
        c = authed_client(self.editor)
        r = c.post(f'{MENTORS}staff/', {'admin_id': self.member.pk}, format='json')
        self.assertEqual(r.status_code, 201, r.content[:300])
        mentor_id = r.json()['id']
        self.assertIn(mentor_id, _ids(c.get(MENTORS)))
        self.assertEqual(PartnerAdmin.objects.get(pk=self.member.pk).role, PartnerAdmin.MENTOR_ROLE)
        r = c.post(f'{MENTORS}{mentor_id}/remove/', {'to_no_group': True}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertIs(r.json()['becomes_member'], True)
        self.assertEqual(PartnerAdmin.objects.get(pk=self.member.pk).role, 'member')

    def test_edits_the_reviewer_wording(self):
        r = authed_client(self.editor).patch(f'{WORDING}{WORDING_KIND}/', {'enabled': False}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])


class AnotherOrganisation(_Team):
    def test_person_pages_are_refused(self):
        for url in (f'{REVIEWERS}{self.colleague.pk}/', f'{MENTORS}{self.mentor.pk}/'):
            with self.subTest(url=url):
                self.assertEqual(authed_client(self.other_viewer).get(url).status_code, 404)

    def test_the_lists_never_show_this_organisation(self):
        ours = {self.member.pk, self.colleague.pk, self.viewer.pk, self.editor.pk, self.lead.pk}
        for url in (STAFF, ADMINS, REVIEWERS):
            with self.subTest(url=url):
                r = authed_client(self.other_viewer).get(url)
                self.assertEqual(r.status_code, 200)
                self.assertFalse(_ids(r) & ours)
        self.assertNotIn(self.mentor.pk, _ids(authed_client(self.other_viewer).get(MENTORS)))

    def test_every_write_is_refused(self):
        c = authed_client(self.other_editor)
        self.assertEqual(c.patch(f'{ADMINS}{self.member.pk}/revoke/', {'action': 'revoke'}, format='json')
                         .status_code, 404)
        self.assertEqual(c.delete(f'{ADMINS}{self.member.pk}/').status_code, 404)
        for target, action in ((self.member, 'add'), (self.colleague, 'remove')):
            with self.subTest(action=action):
                r = c.post('/api/v1/admin/team/reviewers/', {'admin_id': target.pk, 'action': action},
                           format='json')
                self.assertEqual(r.status_code, 404)
        self.assertEqual(c.post(f'{MENTORS}staff/', {'admin_id': self.member.pk}, format='json').status_code, 404)
        self.assertEqual(c.post(f'{MENTORS}{self.mentor.pk}/remove/', {'to_no_group': True}, format='json')
                         .status_code, 404)
        member = PartnerAdmin.objects.get(pk=self.member.pk)
        self.assertTrue(member.is_active)
        self.assertFalse(member.is_mentor)
