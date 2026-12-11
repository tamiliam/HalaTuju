"""Data Safety S3, review round 2 (docs/plans/data-safety-s3-plan.md, "Review round 2").

1. While the held-results lock holds, a blank never clears ANY results field the verdict reads: the
   SPM maps and MUET too, not only the STPM and third-route fields (PUT and the page sync).
2. A blank for ONE subject keeps its stored grade; a subject the page names as removed still goes,
   and a real new grade still wins.
3. The cards offer the results actions only when the door would take them (the person-level lock).
6. The reviewer's note is written in the profile save's own transaction.
7. The web's resend after a refused held route leaves `completed_qualifications` in step.
"""
from unittest.mock import patch

from django.test import TestCase, override_settings

from apps.courses.models import StudentProfile
from apps.scholarship import wrong_slip
from apps.scholarship.higher_results import student_higher_check
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, create_document, make_application, make_student,
)

SPM = {'bm': 'A', 'eng': 'A', 'math': 'A+', 'hist': 'A', 'moral': 'A', 'phy': 'B'}
PREREQ = {'bm': 'A', 'eng': 'A', 'math': 'A', 'hist': 'B', 'moral': 'A'}
STPM = {'PA': 'A', 'MATH_T': 'A', 'PHYSICS': 'A'}
SPM_HOLDER = dict(exam_type='spm', grades=SPM, results_exam_type='spm', muet_band=4, coq_score=8.0,
                  completed_qualifications=['spm'])
STPM_HOLDER = dict(exam_type='stpm', grades=SPM, spm_prereq_grades=PREREQ, muet_band=4,
                   stpm_grades=STPM, stpm_cgpa=3.5, stpm_koko=8, results_exam_type='stpm',
                   completed_qualifications=['spm', 'stpm'])
MATRIC_HOLDER = dict(exam_type='matric', grades=SPM, higher_cgpa=3.5, higher_koko=8,
                     higher_institution_type='public', results_exam_type='matric',
                     completed_qualifications=['spm', 'matric'])
HOWS = ('put', 'page')


def _case(stage, holder, **update):
    app = make_application(stage, student=make_student(**holder))
    if update:
        type(app).objects.filter(pk=app.pk).update(**update)
    return app


def _send(student, how, body):
    client = authed_client(student)
    if how == 'put':
        return client.put('/api/v1/profile/', body, format='json')
    data = dict(body, sync_source='page') if how == 'page' else dict(body)
    return client.post('/api/v1/profile/sync/', data, format='json')


def _fresh(student):
    return StudentProfile.objects.get(pk=student.pk)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, THIRD_ROUTE_OPEN=True)
class TestEveryLockedResultsFieldIsKept(TestCase):
    """Finding 1."""

    def test_a_blank_spm_resend_keeps_a_locked_spm_case(self):
        for how in HOWS + ('unmarked',):
            with self.subTest(how=how):
                student = _case('profile_complete', SPM_HOLDER).profile
                body = {'grades': {}, 'muet_band': None, 'coq_score': None,
                        'completed_qualifications': [], 'results_exam_type': ''}
                self.assertEqual(_send(student, how, body).status_code, 200)
                p = _fresh(student)
                self.assertEqual((p.grades, p.muet_band, p.coq_score), (SPM, 4, 8.0))
                self.assertEqual((p.completed_qualifications, p.results_exam_type, p.exam_type),
                                 (['spm'], 'spm', 'spm'))

    def test_a_blank_resend_keeps_a_locked_stpm_cases_spm_and_muet(self):
        for how in HOWS:
            with self.subTest(how=how):
                student = _case('profile_complete', STPM_HOLDER).profile
                body = {'spm_prereq_grades': {}, 'muet_band': None, 'grades': {}}
                self.assertEqual(_send(student, how, body).status_code, 200)
                p = _fresh(student)
                self.assertEqual((p.grades, p.spm_prereq_grades, p.muet_band), (SPM, PREREQ, 4))
                self.assertEqual((p.stpm_grades, p.completed_qualifications), (STPM, ['spm', 'stpm']))

    def test_a_draft_is_not_held_by_this_rule(self):
        student = _case('shortlisted', SPM_HOLDER).profile
        self.assertEqual(_send(student, 'put', {'muet_band': None}).status_code, 200)
        self.assertIsNone(_fresh(student).muet_band)

    def test_a_real_new_value_still_saves_on_a_locked_case(self):
        student = _case('profile_complete', SPM_HOLDER).profile
        self.assertEqual(_send(student, 'put', {'muet_band': 5, 'coq_score': 9.0}).status_code, 200)
        self.assertEqual((_fresh(student).muet_band, _fresh(student).coq_score), (5, 9.0))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, THIRD_ROUTE_OPEN=True)
class TestOneBlankSubjectIsKept(TestCase):
    """Finding 2 (S2 rule 4 kept: a named removal goes, a new grade wins)."""

    def test_a_blank_stpm_subject_keeps_its_grade(self):
        for how in HOWS:
            with self.subTest(how=how):
                student = _case('profile_complete', STPM_HOLDER).profile
                self.assertEqual(_send(student, how, {'stpm_grades': {'PA': ''}}).status_code, 200)
                self.assertEqual(_fresh(student).stpm_grades, STPM)

    def test_a_blank_spm_subject_keeps_its_grade(self):
        for how in HOWS:
            for field, stored in (('grades', SPM), ('spm_prereq_grades', PREREQ)):
                with self.subTest(how=how, field=field):
                    student = _case('profile_complete', STPM_HOLDER).profile
                    body = {field: {**stored, 'moral': ''}}
                    self.assertEqual(_send(student, how, body).status_code, 200)
                    self.assertEqual(getattr(_fresh(student), field), stored)

    def test_a_named_removal_still_goes(self):
        for how in HOWS:
            with self.subTest(how=how, field='stpm_grades'):
                student = _case('profile_complete', STPM_HOLDER).profile
                body = {'stpm_grades': {'PA': 'A', 'MATH_T': 'A', 'PHYSICS': ''},
                        'clear_fields': ['stpm_grades:PHYSICS']}
                self.assertEqual(_send(student, how, body).status_code, 200)
                self.assertNotEqual(_fresh(student).stpm_grades.get('PHYSICS'), 'A')
            with self.subTest(how=how, field='grades'):
                student = _case('profile_complete', SPM_HOLDER).profile
                kept = {k: v for k, v in SPM.items() if k != 'phy'}
                body = {'grades': kept, 'clear_fields': ['grades:phy']}
                self.assertEqual(_send(student, how, body).status_code, 200)
                self.assertEqual(_fresh(student).grades, kept)

    def test_a_new_grade_still_wins(self):
        for how in HOWS:
            with self.subTest(how=how):
                student = _case('profile_complete', STPM_HOLDER).profile
                body = {'stpm_grades': {**STPM, 'PA': 'B', 'MATH_T': ''},
                        'grades': {**SPM, 'moral': 'B'}}
                self.assertEqual(_send(student, how, body).status_code, 200)
                p = _fresh(student)
                self.assertEqual(p.stpm_grades, {**STPM, 'PA': 'B'})
                self.assertEqual(p.grades, {**SPM, 'moral': 'B'})


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheCardsAgreeWithTheDoor(TestCase):
    """Finding 3: a closed-and-awarded case beside a new draft shuts the draft's actions on the card
    AND at the door."""

    def _beside_an_award(self):
        old = _case('closed', STPM_HOLDER)                       # ever awarded
        return make_application('shortlisted', student=old.profile)

    def test_the_cards_show_the_actions_shut(self):
        draft = self._beside_an_award()
        self.assertTrue(wrong_slip.actions_locked(draft))
        doc = create_document(draft, 'higher_results')
        self.assertFalse(student_higher_check(doc)['actions_open'])
        self.assertFalse(wrong_slip.move_offered(draft))
        with patch('apps.scholarship.wrong_slip.higher_kind', return_value='stpm'):
            chk = wrong_slip.slip_check(create_document(draft, 'results_slip'), 'match')
        self.assertEqual((chk['actions_open'], chk['move_offered']), (False, False))
        r = authed_client(draft.profile).post('/api/v1/scholarship/results/spm-only/', {}, format='json')
        self.assertEqual(r.status_code, 409)

    def test_a_pure_draft_shows_them_open(self):
        draft = _case('shortlisted', STPM_HOLDER)
        self.assertFalse(wrong_slip.actions_locked(draft))
        self.assertTrue(student_higher_check(create_document(draft, 'higher_results'))['actions_open'])


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, THIRD_ROUTE_OPEN=True)
class TestTheNoteIsOneUnitWithTheSave(TestCase):
    """Item 6: a failing note rolls the switch back with it."""

    def test_a_failed_note_leaves_the_results_in_place(self):
        app = _case('shortlisted', STPM_HOLDER)
        body = {'exam_type': 'spm', 'results_exam_type': 'spm', 'completed_qualifications': ['spm'],
                'grades': SPM, 'clear_held_results': True, 'sync_source': 'page'}
        client = authed_client(app.profile)
        client.raise_request_exception = False
        with patch('apps.scholarship.results_route._note', side_effect=RuntimeError('boom')):
            r = client.post('/api/v1/profile/sync/', body, format='json')
        self.assertEqual(r.status_code, 500)
        self.assertEqual(_fresh(app.profile).stpm_grades, STPM)
        self.assertEqual(ScholarshipApplication.objects.get(pk=app.pk).results_change_notes or [], [])


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, THIRD_ROUTE_OPEN=True)
class TestTheResendAfterARefusedRouteStaysInStep(TestCase):
    """Item 7: `resultsSync.syncProfileSafely` resends the save less `HELD_ROUTE_FIELDS` (which
    include `completed_qualifications`) and less a tertiary `exam_type`."""

    def test_the_held_list_stands(self):
        for holder, refused, kept in ((STPM_HOLDER, 'matric', ['spm', 'stpm']),
                                      (MATRIC_HOLDER, 'stpm', ['spm', 'matric'])):
            with self.subTest(refused=refused):
                student = _case('profile_complete', holder).profile
                full = {'exam_type': refused, 'results_exam_type': refused, 'grades': SPM,
                        'completed_qualifications': ['spm', refused], 'higher_cgpa': 3.9,
                        'stpm_grades': STPM if refused == 'stpm' else {}}
                if refused == 'stpm':
                    full.pop('higher_cgpa')
                self.assertEqual(_send(student, 'page', full).status_code, 400)
                resend = {'grades': SPM, 'muet_band': 5}
                self.assertEqual(_send(student, 'page', resend).status_code, 200)
                p = _fresh(student)
                self.assertEqual((p.completed_qualifications, p.results_exam_type), (kept, holder['results_exam_type']))
                self.assertEqual(p.muet_band, 5)
