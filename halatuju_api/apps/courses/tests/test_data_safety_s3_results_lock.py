"""Data Safety S3 (F8): the one-higher-qualification clear never wipes results an application rests on.

`ProfileUpdateSerializer._one_higher_qualification` clears the STPM results when the third-route
(Matric / Asasi / Diploma) form is completed, and the third route's when the STPM form is. Now it asks
`results_switch.keep_locked_results` first: with an application in play (`held_results_locked`) a
page save or `PUT /profile/` is refused (400 ``held_results_locked``), and the sign-in resend or an
unmarked old bundle keeps the stored results by dropping the write's results completion. Without an
application, both clears run as before; and so does the deliberate, warned switch to SPM.
"""
from django.test import TestCase, override_settings

from apps.courses import public as eq
from apps.courses.models import StudentProfile
from apps.scholarship.tests.factories import (TEST_JWT_SECRET, authed_client, make_application,
                                              make_student)

SPM = {'bm': 'A', 'eng': 'A', 'math': 'A+', 'hist': 'A', 'moral': 'A'}
STPM = {'PA': 'A', 'MATH_T': 'A', 'PHYSICS': 'A'}
STPM_HOLDER = dict(exam_type='stpm', grades=SPM, stpm_grades=STPM, stpm_cgpa=3.5, stpm_koko=8,
                   results_exam_type='stpm', completed_qualifications=['spm', 'stpm'])
MATRIC_HOLDER = dict(exam_type='matric', grades=SPM, higher_cgpa=3.5, higher_koko=8,
                     higher_institution_type='public', results_exam_type='matric',
                     completed_qualifications=['spm', 'matric'])
#: What the third-route form sends when it is completed.
MATRIC_SAVE = {'exam_type': 'matric', 'results_exam_type': 'matric', 'higher_cgpa': 3.8,
               'higher_koko': 9, 'higher_institution_type': 'public',
               'completed_qualifications': ['spm', 'matric']}
#: What the STPM form sends when it is completed.
STPM_SAVE = {'exam_type': 'stpm', 'results_exam_type': 'stpm', 'stpm_grades': STPM,
             'stpm_cgpa': 3.5, 'completed_qualifications': ['spm', 'stpm']}
SPM_SWITCH = {'exam_type': 'spm', 'results_exam_type': 'spm', 'completed_qualifications': ['spm'],
              'grades': SPM, 'clear_held_results': True}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   THIRD_ROUTE_OPEN=True)
class TestTheOneHigherClearIsLocked(TestCase):
    def _sync(self, student, data, source=None):
        body = dict(data, sync_source=source) if source else dict(data)
        return authed_client(student).post('/api/v1/profile/sync/', body, format='json')

    def _put(self, student, data):
        return authed_client(student).put('/api/v1/profile/', data, format='json')

    @staticmethod
    def _reload(student):
        return StudentProfile.objects.get(pk=student.pk)

    def _locked(self, **holder):
        return make_application('submitted', student=make_student(**holder)).profile

    # ── An application rests on the stored results ────────────────────────────────────────
    def test_a_locked_matric_page_save_is_refused_and_keeps_the_stpm_results(self):
        student = self._locked(**STPM_HOLDER)
        r = self._sync(student, MATRIC_SAVE, 'page')
        self.assertEqual(r.status_code, 400, r.content[:300])
        self.assertEqual(r.json()['results_exam_type'][0],
                         'Your application uses the results you hold; contact us to change them.')
        p = self._reload(student)
        self.assertEqual((p.stpm_grades, p.stpm_cgpa, p.stpm_koko), (STPM, 3.5, 8))
        self.assertEqual((eq.results_held(p), p.higher_cgpa), ('stpm', None))

    def test_a_locked_matric_put_is_refused(self):
        student = self._locked(**STPM_HOLDER)
        self.assertEqual(self._put(student, MATRIC_SAVE).status_code, 400)
        self.assertEqual(self._reload(student).stpm_grades, STPM)

    def test_an_unmarked_or_signin_matric_resend_keeps_the_stpm_results_quietly(self):
        for source in (None, 'signin'):
            with self.subTest(source=source):
                student = self._locked(**STPM_HOLDER)
                r = self._sync(student, {**MATRIC_SAVE, 'gender': 'female'}, source)
                self.assertEqual(r.status_code, 200, r.content[:300])
                p = self._reload(student)
                self.assertEqual((p.stpm_grades, p.stpm_cgpa, p.stpm_koko), (STPM, 3.5, 8))
                self.assertEqual((eq.results_held(p), p.results_exam_type), ('stpm', 'stpm'))
                self.assertIsNone(p.higher_cgpa)                  # the Matric completion is dropped
                self.assertEqual(p.gender, 'female')               # the rest of the sync still lands

    def test_a_locked_stpm_page_save_keeps_the_third_route_results(self):
        student = self._locked(**MATRIC_HOLDER)
        self.assertEqual(self._sync(student, STPM_SAVE, 'page').status_code, 400)
        p = self._reload(student)
        self.assertEqual((p.higher_cgpa, p.higher_koko, p.higher_institution_type), (3.5, 8, 'public'))

    def test_a_locked_stpm_resend_keeps_the_third_route_results(self):
        student = self._locked(**MATRIC_HOLDER)
        self.assertEqual(self._sync(student, STPM_SAVE).status_code, 200)
        p = self._reload(student)
        self.assertEqual((p.higher_cgpa, eq.results_held(p)), (3.5, 'matric'))

    def test_a_locked_student_may_still_save_her_own_route_again(self):
        """Nothing of the other route is on file, so nothing is wiped and nothing is refused."""
        student = self._locked(**MATRIC_HOLDER)
        self.assertEqual(self._sync(student, MATRIC_SAVE, 'page').status_code, 200)
        self.assertEqual(float(self._reload(student).higher_cgpa), 3.8)

    # ── No application in play: the deliberate switches work as before ────────────────────
    def test_an_unlocked_matric_save_still_clears_the_stpm_results(self):
        student = make_student(**STPM_HOLDER)
        self.assertEqual(self._sync(student, MATRIC_SAVE, 'page').status_code, 200)
        p = self._reload(student)
        self.assertEqual((p.stpm_grades, p.stpm_cgpa, p.stpm_koko), ({}, None, None))
        self.assertEqual(eq.results_held(p), 'matric')

    def test_an_unlocked_stpm_save_still_clears_the_third_route_results(self):
        student = make_student(**MATRIC_HOLDER)
        self.assertEqual(self._sync(student, STPM_SAVE, 'page').status_code, 200)
        p = self._reload(student)
        self.assertEqual((p.higher_cgpa, p.higher_koko, p.higher_institution_type), (None, None, ''))

    def test_an_ended_application_unlocks_the_clear(self):
        app = make_application('submitted', student=make_student(**STPM_HOLDER))
        type(app).objects.filter(pk=app.pk).update(status='withdrawn')
        self.assertEqual(self._sync(app.profile, MATRIC_SAVE, 'page').status_code, 200)
        self.assertEqual(self._reload(app.profile).stpm_grades, {})

    def test_the_warned_switch_to_spm_still_clears_when_unlocked(self):
        student = make_student(**STPM_HOLDER)
        self.assertEqual(self._sync(student, SPM_SWITCH, 'page').status_code, 200)
        p = self._reload(student)
        self.assertEqual((p.stpm_grades, eq.results_held(p)), ({}, 'spm'))
        self.assertIsNotNone(p.held_results_cleared_at)

    def test_the_warned_switch_to_spm_is_still_refused_when_locked(self):
        student = self._locked(**STPM_HOLDER)
        r = self._sync(student, SPM_SWITCH, 'page')
        self.assertEqual(r.status_code, 400)
        self.assertIn('clear_held_results', r.json())
        self.assertEqual(self._reload(student).stpm_grades, STPM)
