"""Request #88 Part 1, Fix 3: a tap never sets the STR route; an STR document must be on file.

The details PATCH (the wizard's save) refuses ``income_route='str'`` unless a LIVE STR document
is on file. An application already on 'str' is never touched (re-saving 'str' stays allowed),
and every other route saves as before. The Action Centre switch has its own tests in
``test_income_route_switch.py``.
"""
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.income_route_guard import (
    STR_NOT_ON_FILE, refuses_str_route, refuses_str_switch,
)
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import (
    authed_client, make_application, make_cohort, make_student,
)

TEST_JWT_SECRET = 'test-supabase-jwt-secret'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestDetailsPatchStrGuard(TestCase):
    def setUp(self):
        self.student = make_student()
        self.app = make_application('shortlisted', cohort=make_cohort(), student=self.student)
        self.client = authed_client(self.student.supabase_user_id)
        self.url = f'/api/v1/scholarship/applications/{self.app.id}/'

    def _str(self, **kw):
        return ApplicantDocument.objects.create(
            application=self.app, doc_type='str', storage_path='p/str.png', **kw)

    def _patch(self, body):
        return self.client.patch(self.url, body, format='json')

    def test_str_refused_with_no_str_on_file(self):
        r = self._patch({'income_route': 'str', 'income_earner': 'father'})
        self.assertEqual(r.status_code, 400, r.content)
        self.assertEqual(r.json().get('code'), STR_NOT_ON_FILE)
        self.app.refresh_from_db()
        self.assertEqual(self.app.income_route, '')
        self.assertEqual(self.app.income_earner, '')

    def test_str_refused_when_the_only_str_is_superseded(self):
        self._str(superseded_at=timezone.now())
        r = self._patch({'income_route': 'str'})
        self.assertEqual(r.status_code, 400, r.content)
        self.assertEqual(r.json().get('code'), STR_NOT_ON_FILE)

    def test_str_allowed_with_a_live_str_however_it_was_judged(self):
        # A live STR is one the read promoted; the guard does not ask how good it is (the gate and
        # the verdict judge that). A staged copy is not counted (see the superseded test above).
        self._str(vision_fields={'str_status': 'Ditolak'})
        r = self._patch({'income_route': 'str', 'income_earner': 'father'})
        self.assertEqual(r.status_code, 200, r.content)
        self.app.refresh_from_db()
        self.assertEqual(self.app.income_route, 'str')

    def test_an_existing_str_route_is_never_refused(self):
        # Existing 'str' families keep their state: re-saving 'str' with no STR stays allowed.
        self.app.income_route, self.app.income_earner = 'str', 'father'
        self.app.save(update_fields=['income_route', 'income_earner'])
        r = self._patch({'income_route': 'str', 'income_earner': 'mother'})
        self.assertEqual(r.status_code, 200, r.content)
        self.app.refresh_from_db()
        self.assertEqual(self.app.income_route, 'str')
        self.assertEqual(self.app.income_earner, 'mother')

    def test_salary_and_other_saves_are_untouched(self):
        r = self._patch({'income_route': 'salary', 'income_working_members': ['father']})
        self.assertEqual(r.status_code, 200, r.content)
        r = self._patch({'aspirations': 'Become an auditor'})
        self.assertEqual(r.status_code, 200, r.content)

    def test_moving_off_str_is_allowed(self):
        self.app.income_route, self.app.income_earner = 'str', 'father'
        self.app.save(update_fields=['income_route', 'income_earner'])
        r = self._patch({'income_route': 'salary', 'income_working_members': ['father']})
        self.assertEqual(r.status_code, 200, r.content)


class TestRefusesStrRoute(TestCase):
    def setUp(self):
        self.app = make_application('shortlisted', cohort=make_cohort(), student=make_student())

    def test_only_a_new_str_route_is_judged(self):
        self.assertFalse(refuses_str_route(self.app, None))
        self.assertFalse(refuses_str_route(self.app, ''))
        self.assertFalse(refuses_str_route(self.app, 'salary'))
        self.assertTrue(refuses_str_route(self.app, 'str'))

    def test_another_doc_type_does_not_count(self):
        ApplicantDocument.objects.create(
            application=self.app, doc_type='salary_slip', household_member='father',
            storage_path='p/slip.png')
        self.assertTrue(refuses_str_route(self.app, 'str'))

    def test_the_switch_is_judged_only_before_consent(self):
        # Before consent the wizard's upload door is open, so the switch refuses like the PATCH.
        self.assertTrue(refuses_str_switch(self.app, 'str'))
        # After consent the switch is the only way onto the STR route (its upload task opens there).
        for status in ('profile_complete', 'interviewing', 'interviewed'):
            self.app.status = status
            self.assertFalse(refuses_str_switch(self.app, 'str'), status)
