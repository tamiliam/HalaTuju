"""Family list P2, review round 1 (doors): a filled family list cannot be emptied after submit.

A case's earner list is worked out from the family list only while the list is filled
(``family.has_structured_roster``). Before this fix a student could blank the list after submit (the
application PATCH, or a profile PUT that copies to the open application), the case went back to the
stored ticks, and the same PATCH could set those ticks. Now, once ``profile_completed_at`` is set, a
save that takes a FILLED list to an EMPTY one is refused with 400 ``FAMILY_EMPTY`` and nothing of it
is written. Before submit, and on a list never filled, an empty save is accepted as before. The
profile sync door never touches the application. All values are made up.
"""
import json

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import family, family_earners
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_application, make_cohort, make_student)

EDITABLE = ('shortlisted', 'profile_complete', 'interviewing', 'interviewed')
FATHER_ONLY = {'father_name': 'Sample Name A'}
BOTH = {'father_name': 'Sample Name A', 'father_occupation': 'factory',
        'mother_name': 'Sample Name B', 'mother_occupation': 'cleaner'}
REFUSED = {'other_family_members': [family.FAMILY_EMPTY]}


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestFamilyNotEmptied(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort()

    def _app(self, status='profile_complete', submitted=True, **fields):
        # The profile mirrors the application's family fields, as the two-way copy keeps them.
        prof = make_student(**{k: v for k, v in fields.items() if k in family.PROFILE_FAMILY_FIELDS})
        return make_application('profile_complete', cohort=self.cohort, student=prof, status=status,
                                profile_completed_at=timezone.now() if submitted else None, **fields)

    def _patch(self, app, body):
        r = authed_client(app.profile_id).patch(
            f'/api/v1/scholarship/applications/{app.pk}/', body, format='json')
        app.refresh_from_db()
        return r.status_code, r.content

    def _put(self, prof, body):
        r = authed_client(prof.supabase_user_id).put('/api/v1/profile/', body, format='json')
        prof.refresh_from_db()
        return r.status_code, r.content

    def test_the_smallest_blanking_patch_is_refused_at_every_editable_status(self):
        for status in EDITABLE:
            with self.subTest(status=status):
                app = self._app(status, **FATHER_ONLY)
                code, body = self._patch(app, {'father_name': ''})
                self.assertEqual(code, 400, body)
                self.assertEqual(json.loads(body), REFUSED)
                self.assertEqual(app.father_name, 'Sample Name A')
                self.assertEqual(app.status, status)

    def test_ticks_sent_with_the_blanking_are_not_written(self):
        for status in EDITABLE:
            with self.subTest(status=status):
                app = self._app(status, income_route='salary', income_working_members=['father'],
                                **BOTH)
                code, body = self._patch(app, {
                    'father_name': '', 'father_occupation': '', 'mother_name': '',
                    'mother_occupation': '', 'other_family_members': [],
                    'income_working_members': ['mother', 'brother'], 'income_route': 'str'})
                self.assertEqual(code, 400, body)
                self.assertEqual(json.loads(body), REFUSED)
                self.assertEqual(app.income_working_members, ['father'])
                self.assertEqual(app.income_route, 'salary')
                self.assertEqual((app.father_name, app.mother_occupation), ('Sample Name A', 'cleaner'))

    def test_a_version_2_row_with_the_finished_key_is_refused(self):
        app = self._app(family_roster_version=2, siblings_finished_tertiary=0,
                        siblings_finished_away=0,
                        other_family_members=[{'role': 'brother', 'occupation': 'factory',
                                               'name': 'Sample Name C'}])
        code, body = self._patch(app, {'siblings_finished_tertiary': 0, 'other_family_members': []})
        self.assertEqual(code, 400, body)
        self.assertEqual(json.loads(body), REFUSED)
        self.assertEqual(len(app.other_family_members), 1)

    def test_an_old_client_blanking_is_refused(self):
        # A version 1 row: the old web's member list still saves there, so it can empty the list.
        app = self._app(other_family_members=[{'role': 'sister', 'occupation': 'retail'}],
                        siblings_in_tertiary=0, **FATHER_ONLY)
        code, body = self._patch(app, {'father_name': '', 'other_family_members': [],
                                       'siblings_in_tertiary': 1})
        self.assertEqual(code, 400, body)
        self.assertEqual(json.loads(body), REFUSED)
        self.assertEqual((app.father_name, app.siblings_in_tertiary, len(app.other_family_members)),
                         ('Sample Name A', 0, 1))

    def test_an_old_client_on_a_version_2_row_keeps_the_stored_members(self):
        # The old web's member list is dropped on a version 2 row, so the stored member keeps the
        # list filled and the case stays worked out. Data Safety S2: the blank name never overwrites.
        app = self._app(income_route='salary', family_roster_version=2, siblings_finished_tertiary=0,
                        siblings_finished_away=0,
                        other_family_members=[{'role': 'brother', 'occupation': 'factory'}],
                        **FATHER_ONLY)
        code, body = self._patch(app, {'father_name': '', 'other_family_members': []})
        self.assertEqual(code, 200, body)
        self.assertEqual((app.father_name, len(app.other_family_members)), ('Sample Name A', 1))
        self.assertTrue(family_earners.derives(app))

    def test_a_cleaned_away_member_list_counts_as_empty(self):
        # The application door stores the list through the cleaner: an unknown role is dropped.
        app = self._app(**FATHER_ONLY)
        code, body = self._patch(app, {'father_name': '', 'other_family_members': [
            {'role': 'cousin', 'occupation': 'factory', 'name': 'Sample Name C'}]})
        self.assertEqual(code, 400, body)
        self.assertEqual(json.loads(body), REFUSED)

    def test_the_profile_put_is_refused_and_nothing_changes(self):
        app = self._app(siblings_in_school=0, **FATHER_ONLY)
        prof = app.profile
        city = prof.city
        code, body = self._put(prof, {'father_name': '', 'siblings_in_school': 2, 'city': 'Sample City'})
        self.assertEqual(code, 400, body)
        self.assertEqual(json.loads(body), REFUSED)
        self.assertEqual((prof.father_name, prof.siblings_in_school, prof.city),
                         ('Sample Name A', 0, city))
        app.refresh_from_db()
        self.assertEqual((app.father_name, app.siblings_in_school), ('Sample Name A', 0))

    def test_a_profile_put_that_would_copy_an_empty_profile_list_is_refused(self):
        # The copy writes every roster field, sent or not: an empty profile list would empty the
        # application's even when the PUT touches only a count.
        prof = make_student(siblings_in_school=0)
        app = make_application('profile_complete', cohort=self.cohort, student=prof,
                               profile_completed_at=timezone.now(), siblings_in_school=0,
                               **FATHER_ONLY)
        code, body = self._put(prof, {'siblings_in_school': 2})
        self.assertEqual(code, 400, body)
        self.assertEqual(json.loads(body), REFUSED)
        self.assertEqual(prof.siblings_in_school, 0)
        app.refresh_from_db()
        self.assertEqual((app.father_name, app.siblings_in_school), ('Sample Name A', 0))

    def test_before_submit_an_empty_save_is_accepted_at_both_doors(self):
        # Accepted (no refusal), and since Data Safety S2 the blank never overwrites the saved name.
        app = self._app('shortlisted', submitted=False, **FATHER_ONLY)
        code, body = self._patch(app, {'father_name': ''})
        self.assertEqual(code, 200, body)
        self.assertEqual(app.father_name, 'Sample Name A')
        app = self._app('shortlisted', submitted=False, **FATHER_ONLY)
        code, body = self._put(app.profile, {'father_name': ''})
        self.assertEqual(code, 200, body)
        app.refresh_from_db()
        self.assertEqual((app.profile.father_name, app.father_name), ('Sample Name A', 'Sample Name A'))

    def test_a_never_filled_list_may_stay_empty_after_submit(self):
        app = self._app()
        code, body = self._patch(app, {'father_name': '', 'other_family_members': [],
                                       'siblings_in_school': 1})
        self.assertEqual(code, 200, body)
        self.assertEqual(app.siblings_in_school, 1)
        code, body = self._put(app.profile, {'mother_name': '', 'siblings_in_school': 3})
        self.assertEqual(code, 200, body)
        app.refresh_from_db()
        self.assertEqual(app.siblings_in_school, 3)

    def test_a_partial_blanking_that_leaves_one_parent_name_is_accepted(self):
        app = self._app(income_route='salary', **BOTH)
        code, body = self._patch(app, {'father_name': '', 'father_occupation': '',
                                       'mother_occupation': ''})
        self.assertEqual(code, 200, body)
        self.assertEqual((app.father_name, app.mother_name), ('Sample Name A', 'Sample Name B'))
        self.assertTrue(family.has_structured_roster(app))
        self.assertTrue(family_earners.derives(app))

    def test_the_error_words_carry_no_name_and_no_value(self):
        app = self._app(**BOTH)
        _, body = self._patch(app, {'father_name': '', 'father_occupation': '', 'mother_name': '',
                                    'mother_occupation': ''})
        text = body.decode()
        for value in ('Sample Name', 'factory', 'cleaner', 'Factory', 'Cleaner'):
            with self.subTest(value=value):
                self.assertNotIn(value, text)
        self.assertEqual(json.loads(body), REFUSED)
