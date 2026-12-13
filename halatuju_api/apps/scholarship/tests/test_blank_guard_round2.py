"""Data Safety S2, review round 2: the fixes pinned at the doors. Plan:
`docs/plans/data-safety-s2-plan.md` (Review round 2). All values are made up.

1. The changed-keys web sends the family marker (`family.NEW_CLIENT_KEY`), so a version 2 row takes
   a family edit that carries no "finished" count (PUT /profile/ and the details PATCH).
2. A new pathway only makes its dependants clearable: they clear when the save names them.
3. The PUT copy un-submits only a case that was complete before the save.
4. The apply-submit write-back (`sync_profile_fields`) keeps a saved answer against a blank.
6. The details PATCH copies the derived "other job" clear to the profile too.
7. A map whose every value is blank is a blank.
"""
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings

from apps.courses import blank_guard
from apps.courses.serializers_profile import ProfileUpdateSerializer
from apps.scholarship import family
from apps.scholarship.serializers.application import ApplicationDetailsUpdateSerializer
from apps.scholarship.services.profile_sync import sync_profile_fields
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_application, make_cohort, make_student)

MARK = {family.NEW_CLIENT_KEY: True}
BROTHER = {'role': 'brother', 'occupation': 'factory', 'name': 'Sample Brother'}
GUARDIAN = {'role': 'guardian', 'occupation': 'driver', 'name': 'Sample Uncle'}
V2 = {'family_roster_version': 2, 'siblings_in_tertiary': 1, 'siblings_finished_tertiary': 1,
      'siblings_finished_away': 0, 'other_family_members': [BROTHER]}
PLAN = {'pathway_certainty': 'certain', 'chosen_pathway': 'stpm', 'pre_u_track': 'science',
        'pre_u_institution': 'SMK CONTOH', 'chosen_programme': {'course_id': 'c1', 'course_name': 'A Course'}}
_COMPLETENESS = 'apps.scholarship.services.offer_sync.application_completeness'


class TestTheHelpers(SimpleTestCase):
    def test_a_map_of_blanks_is_a_blank_and_zero_still_answers(self):
        self.assertTrue(blank_guard.is_empty({'course_name': '', 'institution': None}))
        self.assertFalse(blank_guard.is_empty({'x': 0}))
        self.assertEqual(blank_guard.keep_unless_blank({'course_name': 'A'}, {'course_name': ''}),
                         {'course_name': 'A'})

    def test_the_marker_is_a_new_client_and_only_when_true(self):
        self.assertTrue(family.is_new_family_client(MARK))
        self.assertFalse(family.is_new_family_client({family.NEW_CLIENT_KEY: 'yes'}))
        self.assertFalse(family.is_new_family_client({'siblings_in_tertiary': 2}))

    def test_both_serializers_take_the_marker_write_only(self):
        for serializer in (ProfileUpdateSerializer, ApplicationDetailsUpdateSerializer):
            with self.subTest(serializer=serializer.__name__):
                self.assertTrue(serializer().fields[family.NEW_CLIENT_KEY].write_only)


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheDoors(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort()

    def _put(self, prof, body, code=200):
        r = authed_client(prof.supabase_user_id).put('/api/v1/profile/', body, format='json')
        self.assertEqual(r.status_code, code, r.content)
        prof.refresh_from_db()
        return prof

    def _patch(self, app, body):
        r = authed_client(app.profile_id).patch(
            f'/api/v1/scholarship/applications/{app.pk}/', body, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        return app

    def _app(self, **fields):
        return make_application('profile_complete', cohort=self.cohort, student=make_student(**fields),
                                status='shortlisted', profile_completed_at=None, **fields)

    # 1. The changed-keys payload on a version 2 row ------------------------------------------------
    def test_put_saves_an_added_member_and_a_count_on_a_version_2_profile(self):
        prof = make_student(**V2)
        self._put(prof, {'other_family_members': [BROTHER, GUARDIAN], **MARK})
        self._put(prof, {'siblings_in_tertiary': 2, **MARK})
        self.assertEqual((len(prof.other_family_members), prof.siblings_in_tertiary), (2, 2))
        self.assertEqual((prof.siblings_finished_tertiary, prof.family_roster_version), (1, 2))

    def test_put_without_the_marker_is_still_an_old_echo(self):
        prof = make_student(**V2)
        self._put(prof, {'other_family_members': [BROTHER, GUARDIAN], 'siblings_in_tertiary': 3})
        self.assertEqual((len(prof.other_family_members), prof.siblings_in_tertiary), (1, 1))

    def test_put_with_the_marker_runs_the_member_name_rule(self):
        prof = make_student(**V2)
        nameless = {'role': 'guardian', 'occupation': 'driver', 'name': ''}
        self._put(prof, {'other_family_members': [BROTHER, nameless], **MARK}, code=400)

    def test_details_patch_saves_an_added_member_and_a_count_on_a_version_2_application(self):
        app = self._app(**V2)
        self._patch(app, {'other_family_members': [BROTHER, GUARDIAN], **MARK})
        self._patch(app, {'siblings_in_tertiary': 2, **MARK})
        app.profile.refresh_from_db()
        for row in (app, app.profile):
            with self.subTest(row=type(row).__name__):
                self.assertEqual((len(row.other_family_members), row.siblings_in_tertiary), (2, 2))

    # 2. A pathway change clears its dependants only when it names them -----------------------------
    def test_an_old_bundle_whole_form_changes_no_saved_pathway(self):
        prof = make_student(**PLAN)
        self._put(prof, {'pathway_certainty': 'uncertain', 'chosen_pathway': '', 'chosen_programme': {}})
        self.assertEqual((prof.chosen_pathway, prof.chosen_programme), ('stpm', PLAN['chosen_programme']))
        self._put(prof, {'chosen_pathway': 'matric', 'pre_u_track': '', 'pre_u_institution': ''})
        self.assertEqual((prof.pre_u_track, prof.pre_u_institution), ('science', 'SMK CONTOH'))

    def test_the_new_web_pathway_change_names_and_clears_its_dependants(self):
        prof = make_student(**PLAN)
        gone = ['pre_u_track', 'pre_u_institution', 'chosen_programme']
        self._put(prof, {'chosen_pathway': 'matric', 'pre_u_track': '', 'pre_u_institution': '',
                         'chosen_programme': {}, 'clear_fields': gone})
        self.assertEqual((prof.chosen_pathway, prof.pre_u_track, prof.pre_u_institution,
                          prof.chosen_programme), ('matric', '', '', {}))

    def test_a_named_dependant_never_clears_without_the_pathway_change(self):
        prof = make_student(**PLAN)
        self._put(prof, {'pre_u_track': '', 'clear_fields': ['pre_u_track']})
        self.assertEqual(prof.pre_u_track, 'science')

    # 3. The PUT copy un-submits only a case it took from complete to incomplete ---------------------
    def test_put_copy_reverts_a_case_this_save_left_incomplete(self):
        app = make_application('profile_complete', cohort=self.cohort, status='profile_complete')
        with patch(_COMPLETENESS, side_effect=[{'complete': True}, {'complete': False}]):
            self._put(app.profile, {'uncertainty_note': 'A note'})
        app.refresh_from_db()
        self.assertEqual((app.uncertainty_note, app.status), ('A note', 'shortlisted'))

    def test_an_unrelated_edit_never_unsubmits_an_already_gappy_case(self):
        app = make_application('profile_complete', cohort=self.cohort, status='profile_complete')
        self._put(app.profile, {'uncertainty_note': 'A new note'})     # gaps were already there
        app.refresh_from_db()
        self.assertEqual((app.uncertainty_note, app.status), ('A new note', 'profile_complete'))

    # 6. The derived "other job" clear reaches both homes ------------------------------------------
    def test_details_patch_clears_the_other_job_text_on_both_homes(self):
        app = self._app(father_occupation='other', father_occupation_other='Fisherman')
        self._patch(app, {'father_occupation': 'driver', 'father_occupation_other': ''})
        app.profile.refresh_from_db()
        self.assertEqual((app.father_occupation_other, app.profile.father_occupation_other), ('', ''))
        self.assertEqual(app.profile.father_occupation, 'driver')


class TestTheApplySubmitDoor(TestCase):
    """4. `sync_profile_fields` (`services/intake.py`): a blank keeps the saved answer."""

    def test_a_blank_never_overwrites_and_a_real_value_wins(self):
        prof = make_student(name='Sample Student', contact_phone='0120000000', preferred_state='Selangor',
                            preferred_call_language='ta', contact_phone_verified=True)
        name = prof.name                                    # as the model stores it
        blanks = {'name': '', 'contact_phone': '', 'preferred_state': ' ', 'preferred_call_language': ''}
        self.assertEqual(sync_profile_fields(prof, blanks), [])
        prof.refresh_from_db()
        self.assertEqual((prof.name, prof.contact_phone, prof.preferred_state, prof.preferred_call_language,
                          prof.contact_phone_verified),
                         (name, '0120000000', 'Selangor', 'ta', True))
        sync_profile_fields(prof, {'contact_phone': '0130000000', 'preferred_state': 'Johor'})
        prof.refresh_from_db()
        self.assertEqual((prof.contact_phone, prof.preferred_state), ('0130000000', 'Johor'))
