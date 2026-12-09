"""Sprint S6d part 1c (lead ruling (b), 9 Dec 2026): a MENTOR-ONLY login's two switches on the Mentors door.

- READ: `GET admin/mentors/<id>/` serves `switches` `{keys, held, may_change}` for a mentor-only login (null for a
  staff mentor: theirs are on the Team Permissions tab); `may_change` only where `_MentorsBase._target` passes.
- WRITE: `PATCH admin/mentors/<id>/switches/` `{mentor_switches: [the keys ON], dry_run?}` behind `_target`
  (`invitations.edit`: a super, or the mentor's own organisation's admin; another organisation's 404; no power
  403), through the ONE write helper (`staff_permissions_admin.change_mentor_switches`).
- The switch really gates: log off stops `log_own_session` (403 `mentor_switched_off`); notes off stops a note.
- The staff fence (`apps/courses/staff_fence.py`) is untouched: a staff mentor answers 400 `staff_mentor` here.
"""
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_permissions as sp
from apps.courses.models import PartnerAdmin
from apps.scholarship import mentoring, staff_mentor
from apps.scholarship.models import MentoringSession
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_org
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor

DESK = '/api/v1/admin/mentor/students/'
ACTIVITY = '/api/v1/admin/scholarship/scholars/{}/activity/'
LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Door(TestCase):
    def setUp(self):
        self.app = _scholar()
        self.org = self.app.owning_organisation
        self.org_admin = make_admin('org_admin', owning_org=self.org)
        self.mentor = make_mentor(self.org, 'Test Mentor', email='door-mentor@example.test')
        self.login = mentoring._login(self.mentor)
        mentoring.assign(self.org_admin, self.app, self.mentor, email_student=False)
        mail.outbox.clear()

    def url(self, mentor=None):
        return f'/api/v1/admin/mentors/{(mentor or self.mentor).pk}/switches/'

    def detail(self, mentor=None):
        return f'/api/v1/admin/mentors/{(mentor or self.mentor).pk}/'

    def put(self, keys, by=None, mentor=None, **extra):
        return authed_client(by or self.org_admin).patch(self.url(mentor), {'mentor_switches': keys, **extra},
                                                         format='json')

    def held(self, row=None):
        return sp.mentor_switches_on_record(PartnerAdmin.objects.get(pk=(row or self.login).pk))

    def log(self):
        return authed_client(self.login).post(f'{DESK}{self.app.id}/sessions/', {
            'met_on': timezone.localdate().isoformat(), 'mode': 'video', 'minutes': 30, 'notes': 'Met.'},
            format='json')

    def note(self):
        return authed_client(self.login).post(ACTIVITY.format(self.app.id), {'kind': 'note', 'body': 'S6d door'},
                                              format='json')


class TestWhoMayChange(_Door):
    def test_own_org_admin_changes_them(self):
        r = self.put([sp.MENTOR_LOG])
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json(), {'id': self.mentor.pk, 'admin_id': self.login.pk, 'dry_run': False,
                                    'changed': True, 'mentor_switches': [sp.MENTOR_LOG]})
        self.assertEqual(self.held(), (sp.MENTOR_LOG,))

    def test_a_super_changes_them(self):
        r = self.put([], by=make_admin('super', super_admin=True))
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.held(), ())

    def test_another_organisations_admin_is_404(self):
        other = make_admin('org_admin', owning_org=make_org())
        r = self.put([], by=other)
        self.assertEqual((r.status_code, r.json()['code']), (404, 'not_found'))
        self.assertEqual(self.held(), sp.MENTOR_KEYS)

    def test_an_admin_label_without_invitations_edit_is_403(self):
        admin = make_admin('admin', owning_org=self.org)
        self.assertEqual(self.put([], by=admin).status_code, 403)
        self.assertEqual(self.held(), sp.MENTOR_KEYS)

    def test_a_reviewer_is_403(self):
        self.assertEqual(self.put([], by=make_admin('reviewer', owning_org=self.org)).status_code, 403)
        self.assertEqual(self.held(), sp.MENTOR_KEYS)

    def test_a_mentor_holds_no_door_even_for_themselves(self):
        r = self.put([], by=self.login)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.held(), sp.MENTOR_KEYS)
        self.assertEqual(authed_client(self.login).get(self.detail()).status_code, 403)


class TestRefusals(_Door):
    def test_a_staff_mentor_keeps_the_staff_editor(self):
        row = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now(), permissions=['review'])
        mentor, err = staff_mentor.add(None, row)
        self.assertIsNone(err)
        r = self.put([], mentor=mentor)
        self.assertEqual((r.status_code, r.json()['code']), (400, 'staff_mentor'))
        self.assertEqual(self.held(row), sp.MENTOR_KEYS)
        self.assertIsNone(authed_client(self.org_admin).get(self.detail(mentor)).json()['switches'])

    def test_bad_bodies_and_unknown_keys(self):
        for body in ({}, {'mentor_switches': [sp.MENTOR_LOG], 'permissions': []}):
            with self.subTest(body=body):
                r = authed_client(self.org_admin).patch(self.url(), body, format='json')
                self.assertEqual((r.status_code, r.json()['code']), (400, 'bad_request'))
        self.assertEqual(self.put('mentor.log').json()['code'], 'bad_request')
        r = self.put(['mentor.everything'])
        self.assertEqual((r.status_code, r.json()['code']), (400, 'unknown_permission'))
        self.assertEqual(self.held(), sp.MENTOR_KEYS)

    def test_a_revoked_login_is_not_active(self):
        PartnerAdmin.objects.filter(pk=self.login.pk).update(is_active=False)
        r = self.put([])
        self.assertEqual((r.status_code, r.json()['code']), (400, 'not_active'))
        self.assertEqual(self.held(), sp.MENTOR_KEYS)

    def test_an_archived_login_is_out_of_reach(self):
        PartnerAdmin.objects.filter(pk=self.login.pk).update(is_active=False, archived_at=timezone.now())
        self.assertEqual(self.put([]).status_code, 404)

    def test_a_stopped_mentor_is_not_on_mentors(self):
        type(self.mentor).objects.filter(pk=self.mentor.pk).update(deactivated_at=timezone.now())
        r = self.put([])
        self.assertEqual((r.status_code, r.json()['code']), (400, 'not_a_mentor'))

    def test_a_dry_run_writes_nothing(self):
        r = self.put([], dry_run=True)
        self.assertEqual((r.status_code, r.json()['changed'], r.json()['dry_run']), (200, True, True))
        self.assertEqual(self.held(), sp.MENTOR_KEYS)
        self.assertIsNone(PartnerAdmin.objects.get(pk=self.login.pk).permissions)


class TestTheSwitchBites(_Door):
    def test_log_off_stops_the_log_only(self):
        self.assertEqual(self.put([sp.MENTOR_NOTES]).status_code, 200)
        r = self.log()
        self.assertEqual((r.status_code, r.json()['code']), (403, 'mentor_switched_off'))
        self.assertEqual(MentoringSession.objects.count(), 0)
        self.assertEqual(self.note().status_code, 201)

    def test_notes_off_stops_a_note_only(self):
        self.assertEqual(self.put([sp.MENTOR_LOG]).status_code, 200)
        self.assertIn(self.note().status_code, {403, 404})
        self.assertEqual(self.log().status_code, 201)
        self.assertEqual(authed_client(self.login).get(f'{DESK}{self.app.id}/').status_code, 200)

    def test_back_on_restores_both(self):
        self.put([])
        self.assertEqual(self.put(list(sp.MENTOR_KEYS)).json()['mentor_switches'], list(sp.MENTOR_KEYS))
        self.assertEqual(self.log().status_code, 201)
        self.assertEqual(self.note().status_code, 201)

    def test_the_audit_line_carries_ids_only(self):
        with self.assertLogs('apps.scholarship.views_admin', level='INFO') as logs:
            self.put([sp.MENTOR_LOG])
        line = next(m for m in logs.output if 'mentor_switches_changed' in m)
        self.assertIn(f'mentor={self.mentor.pk} target={self.login.pk}', line)
        self.assertIn(f'by={self.org_admin.pk}', line)
        self.assertNotIn('@', line)
        self.assertNotIn('Test Mentor', line)


class TestTheDetailRead(_Door):
    def switches(self, by):
        r = authed_client(by).get(self.detail())
        self.assertEqual(r.status_code, 200, r.content[:200])
        return r.json()['switches']

    def test_the_lead_may_change(self):
        self.put([sp.MENTOR_LOG])
        self.assertEqual(self.switches(self.org_admin),
                         {'keys': list(sp.MENTOR_KEYS), 'held': [sp.MENTOR_LOG], 'may_change': True})
        self.assertTrue(self.switches(make_admin('super', super_admin=True))['may_change'])

    def test_a_reader_without_the_door_sees_them_read_only(self):
        box = self.switches(make_admin('admin', owning_org=self.org))
        self.assertEqual(box, {'keys': list(sp.MENTOR_KEYS), 'held': list(sp.MENTOR_KEYS), 'may_change': False})

    def test_a_revoked_login_shows_no_box(self):
        PartnerAdmin.objects.filter(pk=self.login.pk).update(is_active=False)
        self.assertIsNone(self.switches(self.org_admin))   # off Mentors while revoked (`mentors_now`)
