"""Sprint S6d part 3b (owner, 10 Dec 2026): ONE Mentor switch, "Mentor assigned students" (`mentor.assigned`), the
reviewer's "Review assigned students".

Switched OFF, everything a mentor does with their scholars stops, as for a reviewer with `review` off:
- EVERY mentor door refuses, through ONE gate (`mentor_desk.mentor_of`): the Scholars list, the module file, the
  scholar's file and each of its tabs the mentor role opens, a meeting, a concern, an activity note (S6e 1c: My
  students' own doors are gone; their Scholars equivalents are checked here instead). The
  answer is the reviewer's (403 `_deny_role`, before any lookup), the same for a scholar who does not exist.
- No new scholar (`mentoring.refusal_for_mentor`: `mentor_switched_off`; the picker leaves them out).
- The door never writes that state while scholars are held (409 `has_scholars`, `test_s6d_mentor_switches_door`);
  these tests write it directly to prove the gate holds anyway. Switching back on restores every door.
- An admin who is also a mentor keeps their admin Mentoring-tab powers whatever the switch.
"""
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_permissions as sp
from apps.courses.models import PartnerAdmin
from apps.scholarship import mentor_desk, mentoring, staff_mentor
from apps.scholarship.models import MentoringSession, StudentActivity
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor

LIST = '/api/v1/admin/scholarship/scholars/'   # S6e 1c: My students' list removed; the mentor's Scholars list
FILE = LIST + '{}/'
LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
REFUSED = {'error': 'Your admin role cannot perform this action.'}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Base(TestCase):
    def setUp(self):
        self.app = _scholar()
        self.org = self.app.owning_organisation
        self.org_admin = make_admin('org_admin', owning_org=self.org)
        self.mentor = make_mentor(self.org, 'Test Mentor', email='s6d3b-mentor@example.test')
        self.login = mentoring._login(self.mentor)
        mentoring.assign(self.org_admin, self.app, self.mentor, email_student=False)
        mail.outbox.clear()

    def set_switch(self, on, row=None):
        """Write the switch directly (`stored_with_switches`, the one write value) — the state the door refuses
        to write while scholars are held."""
        row = PartnerAdmin.objects.get(pk=(row or self.login).pk)
        PartnerAdmin.objects.filter(pk=row.pk).update(
            permissions=sp.stored_with_switches(row, sp.MENTOR_DEFAULT_ON if on else ()))

    def reads(self, pk):
        return {
            'list': LIST, 'module file': f'{FILE.format(pk)}development/1/file/',
            'file': FILE.format(pk), 'activity': f'{FILE.format(pk)}activity/',
            'development': f'{FILE.format(pk)}development/', 'letters': f'{FILE.format(pk)}letters/',
            'surveys': f'{FILE.format(pk)}surveys/', 'mentoring': f'{FILE.format(pk)}mentoring/',
        }

    def writes(self, pk):
        met = {'met_on': timezone.localdate().isoformat(), 'mode': 'video', 'minutes': 30, 'notes': 'Met.'}
        return {
            'meeting': (f'{FILE.format(pk)}mentoring/sessions/', met),
            'concern': (f'{FILE.format(pk)}mentoring/sessions/', {**met, 'concern': True}),
            'note': (f'{FILE.format(pk)}activity/', {'kind': 'note', 'body': 'S6d 3b'}),
        }


class TestEveryDoorRefusesWhenOff(_Base):
    def test_on_every_door_opens(self):
        client = authed_client(self.login)
        for name, url in self.reads(self.app.id).items():
            if name in ('module file',):
                continue                                         # no module is seeded: a 404 after the gate
            with self.subTest(door=name):
                # S6e part 1 (owner Q1, a DECLARED flip): Activity and Letters are hidden from a mentor —
                # 404 when on, still 403 when off (the switch gate is first).
                expected = 404 if name in ('activity', 'letters') else 200
                self.assertEqual(client.get(url).status_code, expected, url)
        for name, (url, body) in self.writes(self.app.id).items():
            with self.subTest(door=name):
                self.assertEqual(client.post(url, body, format='json').status_code, 201, url)

    def test_off_every_door_refuses_as_for_a_reviewer_and_names_nobody(self):
        self.set_switch(False)
        client = authed_client(self.login)
        for pk in (self.app.id, 999999):                          # a real scholar and none: one answer
            for name, url in self.reads(pk).items():
                with self.subTest(door=name, pk=pk):
                    r = client.get(url)
                    self.assertEqual((r.status_code, r.json()), (403, REFUSED), url)
            for name, (url, body) in self.writes(pk).items():
                with self.subTest(door=name, pk=pk):
                    r = client.post(url, body, format='json')
                    self.assertEqual((r.status_code, r.json()), (403, REFUSED), url)
        self.assertEqual(MentoringSession.objects.count(), 0)
        self.assertFalse(StudentActivity.objects.filter(body='S6d 3b').exists())
        # The assignment is kept, as a reviewer's cases are: nothing moved.
        self.assertEqual(mentoring.scholars_now([self.mentor.pk]), {self.mentor.pk: 1})

    def test_back_on_restores_every_door(self):
        self.set_switch(False)
        self.set_switch(True)
        self.test_on_every_door_opens()


class TestNoNewScholarsWhenOff(_Base):
    def test_assign_refuses_and_the_picker_leaves_them_out(self):
        other = _scholar(cohort=self.app.cohort)
        self.assertIn(self.mentor.pk, [m['id'] for m in mentoring.assignable_mentors(other)])
        self.set_switch(False)
        self.assertEqual(mentoring.refusal_for_mentor(other, self.mentor), 'mentor_switched_off')
        self.assertNotIn(self.mentor.pk, [m['id'] for m in mentoring.assignable_mentors(other)])
        with self.assertRaises(mentoring.MentoringError) as caught:
            mentoring.assign(self.org_admin, other, self.mentor, email_student=False)
        self.assertEqual(caught.exception.code, 'mentor_switched_off')
        self.set_switch(True)
        mentoring.assign(self.org_admin, other, self.mentor, email_student=False)
        self.assertEqual(mentoring.scholars_now([self.mentor.pk]), {self.mentor.pk: 2})

    def test_the_mentoring_tab_answers_the_code(self):
        other = _scholar(cohort=self.app.cohort)
        self.set_switch(False)
        r = authed_client(self.org_admin).post(f'{FILE.format(other.id)}mentoring/assign/',
                                               {'mentor_id': self.mentor.pk}, format='json')
        self.assertEqual(r.status_code, 400, r.content)                     # as mentor_inactive
        self.assertEqual(r.json().get('code'), 'mentor_switched_off', r.content)


class TestAnAdminWhoAlsoMentors(_Base):
    def test_admin_mentoring_tab_powers_stay_whatever_the_switch(self):
        row = make_admin('admin', owning_org=self.org, first_seen_at=timezone.now(), pre_s4=True)   # the preset
        _, err = staff_mentor.add(None, row)
        self.assertIsNone(err)
        self.set_switch(False, row)
        row = PartnerAdmin.objects.get(pk=row.pk)
        self.assertFalse(sp.mentor_assigned_on(row))
        client = authed_client(row)
        self.assertEqual(client.get(FILE.format(self.app.id)).status_code, 200)
        self.assertEqual(client.get(f'{FILE.format(self.app.id)}mentoring/').status_code, 200)
        other = _scholar(cohort=self.app.cohort)
        mentoring.assign(row, other, self.mentor, email_student=False)        # the Mentoring tab's own power
        self.assertEqual(mentoring.scholars_now([self.mentor.pk]), {self.mentor.pk: 2})
        # …but not the mentor path (My students' 403 until S6e 1c): the gate is shut, the list names no mentee.
        self.assertIsNone(mentor_desk.mentor_of(row))
        listed = client.get(LIST).json()
        self.assertEqual((listed['acts_as_mentor'], listed['mentee_ids']), (False, []))
