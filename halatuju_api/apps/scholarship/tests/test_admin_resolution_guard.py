"""The officer resolve action accepts only an open ask or a student's answer (and re-stamps an
officer's own accept). A waived ask, or one the machine closed (resolved_by 'system' / ''), is
refused with nothing changed, so a resolve can never turn it into an accepted ask: the
household-size tick (household_size_confirmed_now) stays off. Waive and reopen are unchanged.
Fake data only."""
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.scholarship import optional_asks
from apps.scholarship.check2_confirms import household_size_confirmed_now
from apps.scholarship.check2_queries import _sync_household_size_confirm
from apps.scholarship.models import ResolutionItem, ScholarshipApplication
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, auth_token, make_admin, make_application, make_cohort, make_student,
)

OFFICER = 'zz-officer@example.test'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestOfficerResolveGuard(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(name='ZZ Guard')
        cls.admin = make_admin(super_admin=True, email=OFFICER)

    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(self.admin)}')

    def _ask(self):
        """A household_size_confirm ask whose numbers match today's (described 5, size 2)."""
        student = make_student(name='ZZ Student', household_income=2000, household_size=2,
                               receives_str=False, receives_jkm=False)
        app = make_application(
            'profile_complete', cohort=self.cohort, student=student,
            father_occupation='driver', mother_occupation='homemaker',
            siblings_in_school=2, siblings_in_tertiary=0, other_family_members=[])
        existing = {r.code: r for r in app.resolution_items.filter(source='check2')}
        _sync_household_size_confirm(app, existing, timezone.now())
        return app.resolution_items.get(code='household_size_confirm')

    def _closed(self, status, by):
        item = self._ask()
        item.status, item.resolved_by, item.resolved_at = status, by, timezone.now()
        item.save(update_fields=['status', 'resolved_by', 'resolved_at'])
        return item

    def _post(self, item, action):
        return self.client.post(f'/api/v1/admin/scholarship/resolution-items/{item.id}/{action}/')

    @staticmethod
    def _tick(item):
        return household_size_confirmed_now(ScholarshipApplication.objects.get(pk=item.application_id))

    def _assert_refused_unchanged(self, item):
        before = (item.status, item.resolved_by, item.resolved_at)
        r = self._post(item, 'resolve')
        self.assertEqual(r.status_code, 400, r.content[:300])
        self.assertEqual(r.json(), {'error': 'not_resolvable'})
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by, item.resolved_at), before)
        self.assertFalse(self._tick(item))

    def test_resolve_on_a_waived_ask_is_refused(self):
        self._assert_refused_unchanged(self._closed('waived', 'zz-other@example.test'))

    def test_resolve_on_a_machine_closed_ask_is_refused(self):
        for by in ('system', ''):
            with self.subTest(resolved_by=by):
                self._assert_refused_unchanged(self._closed('resolved', by))

    def test_resolve_on_an_open_ask_accepts_and_ticks(self):
        item = self._ask()
        self.assertEqual(self._post(item, 'resolve').status_code, 200)
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by), ('resolved', OFFICER))
        self.assertTrue(self._tick(item))

    def test_resolve_on_a_student_answer_restamps_to_the_officer(self):
        item = self._closed('resolved', 'student')
        self.assertEqual(self._post(item, 'resolve').status_code, 200)
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by), ('resolved', OFFICER))
        self.assertTrue(self._tick(item))

    def test_resolve_again_on_an_officer_accept_restamps(self):
        """Kept as today: an already officer-accepted ask already ticks, so a re-stamp adds none."""
        item = self._closed('resolved', 'zz-first@example.test')
        self.assertTrue(self._tick(item))
        self.assertEqual(self._post(item, 'resolve').status_code, 200)
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by), ('resolved', OFFICER))

    def test_waive_behaves_as_before(self):
        for status, by in (('open', ''), ('resolved', 'student')):
            with self.subTest(status=status, resolved_by=by):
                item = self._ask() if status == 'open' else self._closed(status, by)
                self.assertEqual(self._post(item, 'waive').status_code, 200)
                item.refresh_from_db()
                self.assertEqual((item.status, item.resolved_by), ('waived', OFFICER))
                self.assertFalse(self._tick(item))

    def test_reopen_behaves_as_before(self):
        for status, by in (('waived', 'zz-other@example.test'), ('resolved', 'system'), ('resolved', '')):
            with self.subTest(status=status, resolved_by=by):
                item = self._closed(status, by)
                self.assertEqual(self._post(item, 'reopen').status_code, 200)
                item.refresh_from_db()
                self.assertEqual((item.status, item.resolved_by, item.resolved_at), ('open', '', None))

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
    def test_a_student_declined_ask_takes_resolve_and_ask_again(self):
        """The resolve guard next to the decline reopen (merge of live, 2026-12-04). A student's
        "I don't have this" closes the ask as resolved by 'student', so it is an answer the officer
        can accept: resolve re-stamps it to the officer and keeps the reason for the reviewer.
        "Ask again" opens it and clears the decline."""
        app = make_application('profile_complete', cohort=self.cohort, student=make_student(name='ZZ Decliner'))
        item = ResolutionItem.objects.create(
            application=app, source='system', code='offer_letter_missing', fact='pathway', kind='doc',
            doc_type='offer_letter', params={})
        self.assertIsNone(optional_asks.decline(item, 'cannot_get_now'))
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by), ('resolved', 'student'))
        self.assertTrue(optional_asks.is_declined(item))
        self.assertEqual(self._post(item, 'resolve').status_code, 200)
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by), ('resolved', OFFICER))
        self.assertEqual(item.params.get('declined_reason'), 'cannot_get_now')
        self.assertEqual(self._post(item, 'reopen').status_code, 200)
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by, item.resolved_at), ('open', '', None))
        self.assertFalse(optional_asks.is_declined(item))
        self.assertFalse(set(optional_asks.DECLINE_KEYS) & set(item.params))
