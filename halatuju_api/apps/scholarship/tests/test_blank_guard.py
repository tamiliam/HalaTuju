"""Data Safety S2: a blank save never wipes a saved answer.

The rule is `apps/courses/blank_guard.py` (`keep_unless_blank`), used at every normal save the audit
found: PUT /profile/ (F5, F16), the application PATCH story and funding need (F2, F4), and the
roster / pathway copies both ways (F3, F10). Owner ruling D2: only an optional field can be cleared,
and only when the save names it in ``clear_fields``. The two owner cases (removing the last elective;
switching back to SPM) are pinned at the bottom. Plan: `docs/plans/data-safety-s2-plan.md`. All values
are made up.
"""
from unittest.mock import patch

from django.http import QueryDict
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from apps.courses import blank_guard
from apps.courses.models import StudentProfile
from apps.courses.serializers_profile import ProfileUpdateSerializer
from apps.courses.views import ProfileSyncView
from apps.scholarship.models import FundingNeed
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_application, make_cohort, make_student)

CORE = {'bm': 'A', 'eng': 'B+', 'hist': 'B', 'math': 'A-'}
EIGHT = {**CORE, 'phy': 'A', 'chem': 'B', 'bio': 'B+', 'addmath': 'C'}


class TestTheHelper(SimpleTestCase):
    def test_a_blank_keeps_the_saved_answer(self):
        for blank in ('', None, [], {}):
            with self.subTest(blank=blank):
                self.assertEqual(blank_guard.keep_unless_blank('saved', blank), 'saved')

    def test_a_real_value_wins_and_zero_or_false_is_an_answer(self):
        self.assertEqual(blank_guard.keep_unless_blank('old', 'new'), 'new')
        self.assertEqual(blank_guard.keep_unless_blank(5, 0), 0)
        self.assertIs(blank_guard.keep_unless_blank(True, False), False)
        self.assertEqual(blank_guard.keep_unless_blank('', ''), '')       # nothing saved to keep

    def test_drop_refuses_only_blank_overwrites_and_honours_an_allowed_clear(self):
        stored = type('S', (), {'a': 'x', 'b': 'y', 'c': 'z', 'd': ''})()
        data = {'a': '', 'b': '', 'c': 'new', 'd': ''}
        refused = blank_guard.drop_blank_overwrites(stored, data, ('a', 'b', 'c', 'd'),
                                                    clearable={'b'}, clear={'a', 'b'})
        self.assertEqual(refused, ('a',))                 # 'a' named but not clearable: refused
        self.assertEqual(data, {'b': '', 'c': 'new', 'd': ''})

    def test_requested_clears_reads_a_list_or_a_form(self):
        self.assertEqual(blank_guard.requested_clears({'clear_fields': ['x', 'y']}), {'x', 'y'})
        self.assertEqual(blank_guard.requested_clears({'clear_fields': 'x'}), {'x'})
        self.assertEqual(blank_guard.requested_clears({}), frozenset())
        self.assertEqual(blank_guard.requested_clears(QueryDict('clear_fields=x&clear_fields=y')),
                         {'x', 'y'})


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheDoors(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort()

    def _put(self, prof, body):
        r = authed_client(prof.supabase_user_id).put('/api/v1/profile/', body, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        prof.refresh_from_db()
        return prof

    def _patch(self, app, body):
        r = authed_client(app.profile_id).patch(
            f'/api/v1/scholarship/applications/{app.pk}/', body, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        return app

    def _open_app(self, **fields):
        prof = make_student(**{k: v for k, v in fields.items() if not k.startswith('app_')})
        return make_application('profile_complete', cohort=self.cohort, student=prof,
                                status='shortlisted', profile_completed_at=None,
                                **{k[4:]: v for k, v in fields.items() if k.startswith('app_')})

    # F5 / F16: PUT /profile/ -------------------------------------------------------------------
    def test_put_a_blank_never_wipes_a_required_field_even_when_named(self):
        prof = make_student(city='Sample Town', household_size=5)
        self._put(prof, {'city': '', 'household_size': None, 'clear_fields': ['city', 'household_size']})
        self.assertEqual((prof.city, prof.household_size), ('Sample Town', 5))
        self._put(prof, {'city': 'Other Town'})
        self.assertEqual(prof.city, 'Other Town')

    def test_put_an_optional_field_clears_only_when_named(self):
        prof = make_student(contact_email='sample@example.com')
        self._put(prof, {'contact_email': ''})
        self.assertEqual(prof.contact_email, 'sample@example.com')
        self._put(prof, {'contact_email': '', 'clear_fields': ['contact_email']})
        self.assertEqual(prof.contact_email, '')

    def test_school_guard_unchanged_on_the_shared_helper(self):
        prof = make_student(school='SMK CONTOH')
        self._put(prof, {'school': ''})
        self.assertEqual(prof.school, 'SMK CONTOH')
        self._put(prof, {'school': 'SMK LAIN'})
        self.assertEqual(prof.school, 'SMK LAIN')

    # F2 / F4: the application PATCH -------------------------------------------------------------
    def test_story_blank_refused_new_value_wins_optional_clear_allowed(self):
        app = self._open_app(app_aspirations='To teach', app_justification='Because')
        self._patch(app, {'aspirations': '', 'justification': '', 'clear_fields': ['aspirations']})
        self.assertEqual((app.aspirations, app.justification), ('To teach', 'Because'))
        self._patch(app, {'aspirations': 'To heal', 'justification': '', 'clear_fields': ['justification']})
        self.assertEqual((app.aspirations, app.justification), ('To heal', ''))

    def test_story_page_diff_clears_the_emptied_field_and_leaves_the_rest(self):
        # The story page's own body (`changedDetailsPayload`): only the emptied field, named.
        app = self._open_app(app_family_context='We live with our grandmother', app_aspirations='To teach')
        self._patch(app, {'family_context': ''})            # an old tab's stale blank: kept
        self.assertEqual(app.family_context, 'We live with our grandmother')
        self._patch(app, {'family_context': '', 'clear_fields': ['family_context']})
        self.assertEqual((app.family_context, app.aspirations), ('', 'To teach'))

    def test_funding_note_clears_only_when_named(self):
        app = self._open_app()
        self._patch(app, {'funding_need': {'categories': ['fees'], 'funding_note': 'A note'}})
        self._patch(app, {'funding_need': {'funding_note': ''}})
        self.assertEqual(FundingNeed.objects.get(application=app).funding_note, 'A note')
        self._patch(app, {'funding_need': {'funding_note': ''}, 'clear_fields': ['funding_note']})
        self.assertEqual(FundingNeed.objects.get(application=app).funding_note, '')

    # F3: the copies, one test per direction ---------------------------------------------------------
    def test_copy_profile_to_application_keeps_saved_answers(self):
        app = self._open_app(father_name='Sample Name A', pre_u_institution='KOLEJ CONTOH',
                             app_father_name='Sample Name A', app_pre_u_institution='KOLEJ CONTOH')
        StudentProfile.objects.filter(pk=app.profile_id).update(father_name='', pre_u_institution='')
        # A roster and a pathway field are sent, so both copies run; the old copy took the holes across.
        self._put(app.profile, {'mother_name': 'Sample Name B', 'uncertainty_note': 'A note'})
        app.refresh_from_db()
        self.assertEqual((app.father_name, app.pre_u_institution), ('Sample Name A', 'KOLEJ CONTOH'))
        self.assertEqual((app.mother_name, app.uncertainty_note), ('Sample Name B', 'A note'))

    def test_copy_application_to_profile_keeps_saved_answers(self):
        app = self._open_app(father_name='Sample Name A', app_father_name='Sample Name A')
        self._patch(app, {'father_name': ''})
        app.profile.refresh_from_db()
        self.assertEqual((app.father_name, app.profile.father_name), ('Sample Name A', 'Sample Name A'))
        self._patch(app, {'father_name': 'Sample Name C'})
        app.profile.refresh_from_db()
        self.assertEqual(app.profile.father_name, 'Sample Name C')

    def test_copy_honours_an_optional_clear_both_ways(self):
        app = self._open_app(uncertainty_note='Unsure', app_uncertainty_note='Unsure')
        self._put(app.profile, {'uncertainty_note': '', 'clear_fields': ['uncertainty_note']})
        app.refresh_from_db()
        self.assertEqual((app.profile.uncertainty_note, app.uncertainty_note), ('', ''))

    # F10: the PUT copy now runs the honest-funnel guard, as the details door does ------------------
    def test_put_copy_reverts_an_incomplete_profile_complete_application(self):
        # Review round 2: only a case that was complete BEFORE this save (the completeness read is
        # stubbed: complete before the copy, incomplete after; `test_blank_guard_round2` has the rest).
        app = make_application('profile_complete', cohort=self.cohort, status='profile_complete')
        with patch('apps.scholarship.services.offer_sync.application_completeness',
                   side_effect=[{'complete': True}, {'complete': False}]):
            self._put(app.profile, {'uncertainty_note': 'A note'})     # a pathway field: the copy runs
        app.refresh_from_db()
        self.assertEqual((app.uncertainty_note, app.status), ('A note', 'shortlisted'))

    # Review round 1 -------------------------------------------------------------------------------
    def test_a_blank_job_keeps_the_other_text_on_both_homes(self):
        app = self._open_app(father_occupation='other', father_occupation_other='Fisherman',
                             app_father_occupation='other', app_father_occupation_other='Fisherman')
        self._put(app.profile, {'father_occupation': '', 'father_occupation_other': ''})
        app.profile.refresh_from_db()
        self.assertEqual(app.profile.father_occupation_other, 'Fisherman')
        self._patch(app, {'father_occupation': '', 'father_occupation_other': ''})
        app.profile.refresh_from_db()
        self.assertEqual((app.father_occupation_other, app.profile.father_occupation_other),
                         ('Fisherman', 'Fisherman'))

    def test_a_new_pathway_lets_its_old_dependants_go(self):
        prof = make_student(pathway_certainty='certain', chosen_pathway='stpm', pre_u_track='science',
                            pre_u_institution='SMK CONTOH')
        self._put(prof, {'pre_u_track': '', 'pre_u_institution': ''})            # stale blanks: kept
        self.assertEqual((prof.pre_u_track, prof.pre_u_institution), ('science', 'SMK CONTOH'))
        # Review round 2: the new web names the dependants it emptied; only then do they clear.
        self._put(prof, {'chosen_pathway': 'matric', 'pre_u_track': '', 'pre_u_institution': '',
                         'clear_fields': ['pre_u_track', 'pre_u_institution']})
        self.assertEqual((prof.chosen_pathway, prof.pre_u_track, prof.pre_u_institution), ('matric', '', ''))
        self._put(prof, {'pathway_certainty': 'uncertain', 'chosen_pathway': '',
                         'clear_fields': ['chosen_pathway']})
        self.assertEqual((prof.pathway_certainty, prof.chosen_pathway), ('uncertain', ''))

    def test_put_copy_never_reverts_for_a_hole_it_did_not_touch(self):
        app = make_application('profile_complete', cohort=self.cohort, status='profile_complete',
                               uncertainty_note='A note')
        self._put(app.profile, {'uncertainty_note': 'A note'})     # the copy changes nothing
        app.refresh_from_db()
        self.assertEqual(app.status, 'profile_complete')


def _sync(prof, data, source):
    request = RequestFactory().post('/api/v1/profile/sync/', data=data, content_type='application/json')
    request.user_id, request.data = prof.pk, dict(data, sync_source=source)
    assert ProfileSyncView().post(request).status_code == 200
    return StudentProfile.objects.get(pk=prof.pk)


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheOwnerCases(TestCase):
    """D2 (a): removing the last elective is a named clear the S1 backstop honours (never on the
    sign-in resend). D2 (b): switching back to SPM still deletes the STPM results and stamps it."""

    def _put(self, prof, body):
        r = authed_client(prof.supabase_user_id).put('/api/v1/profile/', body, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        return StudentProfile.objects.get(pk=prof.pk)

    def test_removing_the_last_elective_reaches_the_server(self):
        prof = make_student(exam_type='spm', grades={**CORE, 'addmath': 'C'})
        self.assertEqual(self._put(prof, {'grades': dict(CORE)}).grades, {**CORE, 'addmath': 'C'})   # S1
        self.assertEqual(self._put(prof, {'grades': dict(CORE), 'clear_fields': ['grades:addmath']}).grades,
                         CORE)

    def test_a_named_subject_drops_alone_and_a_whole_map_name_drops_nothing(self):
        # Review round 1: a marker that outlives its page never wipes the other electives.
        prof = make_student(exam_type='spm', grades=dict(EIGHT))
        no_addmath = {k: v for k, v in EIGHT.items() if k != 'addmath'}
        self.assertEqual(self._put(prof, {'grades': dict(CORE), 'clear_fields': ['grades:addmath']}).grades,
                         no_addmath)
        self.assertEqual(self._put(prof, {'grades': dict(CORE), 'clear_fields': ['grades']}).grades,
                         no_addmath)

    def test_the_page_sync_honours_the_clear_and_the_signin_resend_does_not(self):
        prof = make_student(exam_type='spm', grades={**CORE, 'addmath': 'C'})
        body = {'grades': dict(CORE), 'clear_fields': ['grades:addmath']}
        self.assertEqual(_sync(prof, body, 'signin').grades, {**CORE, 'addmath': 'C'})
        self.assertEqual(_sync(prof, body, 'page').grades, CORE)

    def test_a_page_or_unmarked_sync_never_blanks_a_saved_answer(self):
        prof = make_student(preferred_state='Selangor', gender='male')
        for source in ('page', 'unmarked'):
            prof = _sync(prof, {'gender': 'female', 'preferred_state': ''}, source)
            self.assertEqual((prof.gender, prof.preferred_state), ('female', 'Selangor'))

    def test_switching_back_to_spm_still_deletes_the_stpm_results(self):
        prof = make_student(exam_type='stpm', results_exam_type='stpm', grades=dict(EIGHT),
                            stpm_grades={'PA': 'A', 'MATH_T': 'A'}, stpm_cgpa=3.5,
                            completed_qualifications=['spm', 'stpm'])
        s = ProfileUpdateSerializer(prof, data={'exam_type': 'spm', 'results_exam_type': 'spm',
                                                'completed_qualifications': ['spm'], 'grades': dict(EIGHT),
                                                'clear_held_results': True}, partial=True)
        self.assertTrue(s.is_valid(), s.errors)
        prof = s.save()
        prof.refresh_from_db()
        self.assertFalse(prof.stpm_grades)
        self.assertIsNone(prof.stpm_cgpa)
        self.assertIsNotNone(prof.held_results_cleared_at)
