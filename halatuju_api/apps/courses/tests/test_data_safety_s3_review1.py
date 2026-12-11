"""Data Safety S3, review round 1 (docs/plans/data-safety-s3-plan.md, "Review round 1").

1. While the held-results lock holds, a blank never clears the locked results (any source).
2. The student results doors (spm-only, the two refiles) ask the PERSON-level lock.
3. The Django admin (delete page, bulk action) and a queryset delete cannot remove a protected student.
5. An unlocked switch or clear leaves the reviewer a note on a scored, not-yet-Submitted case.
8. The compulsory-document guard releases on an ended, unawarded case.
"""
from unittest.mock import patch

from django.contrib.admin.sites import AdminSite
from django.db import transaction
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone

from apps.courses.admin import StudentProfileAdmin
from apps.courses.models import StudentProfile
from apps.courses.student_delete_guard import StudentDeleteRefused
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.tests.doc_keys import issued_key as _key
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, create_document, make_application, make_student,
)

SPM = {'bm': 'A', 'eng': 'A', 'math': 'A+', 'hist': 'A', 'moral': 'A'}
STPM = {'PA': 'A', 'MATH_T': 'A', 'PHYSICS': 'A'}
STPM_HOLDER = dict(exam_type='stpm', grades=SPM, stpm_grades=STPM, stpm_cgpa=3.5, stpm_koko=8,
                   results_exam_type='stpm', completed_qualifications=['spm', 'stpm'])
MATRIC_HOLDER = dict(exam_type='matric', grades=SPM, higher_cgpa=3.5, higher_koko=8,
                     higher_institution_type='public', results_exam_type='matric',
                     completed_qualifications=['spm', 'matric'])
STPM_BLANK = {'stpm_grades': {}, 'stpm_cgpa': None}
MATRIC_BLANK = {'higher_cgpa': None, 'higher_koko': None}
SPM_SWITCH = {'exam_type': 'spm', 'results_exam_type': 'spm', 'completed_qualifications': ['spm'],
              'grades': SPM, 'clear_held_results': True}
MATRIC_SAVE = {'exam_type': 'matric', 'results_exam_type': 'matric', 'higher_cgpa': 3.8,
               'higher_koko': 9, 'higher_institution_type': 'public',
               'completed_qualifications': ['spm', 'matric']}


def _case(stage, holder, **update):
    app = make_application(stage, student=make_student(**holder))
    if update:
        type(app).objects.filter(pk=app.pk).update(**update)
    return app


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, THIRD_ROUTE_OPEN=True)
class TestABlankNeverClearsLockedResults(TestCase):
    """Finding 1."""

    def _send(self, student, how, body):
        client = authed_client(student)
        if how == 'put':
            return client.put('/api/v1/profile/', body, format='json')
        data = dict(body, sync_source='page') if how == 'page' else dict(body)
        return client.post('/api/v1/profile/sync/', data, format='json')

    def test_a_blank_stpm_result_is_dropped_on_every_source(self):
        for how in ('put', 'page', 'unmarked'):
            with self.subTest(how=how):
                student = _case('profile_complete', STPM_HOLDER).profile
                self.assertEqual(self._send(student, how, STPM_BLANK).status_code, 200)
                p = StudentProfile.objects.get(pk=student.pk)
                self.assertEqual((p.stpm_grades, p.stpm_cgpa, p.results_exam_type), (STPM, 3.5, 'stpm'))

    def test_a_blank_matric_result_is_dropped_on_every_source(self):
        for how in ('put', 'page', 'unmarked'):
            with self.subTest(how=how):
                student = _case('profile_complete', MATRIC_HOLDER).profile
                self.assertEqual(self._send(student, how, MATRIC_BLANK).status_code, 200)
                p = StudentProfile.objects.get(pk=student.pk)
                self.assertEqual((p.higher_cgpa, p.higher_koko), (3.5, 8))
                self.assertEqual(p.results_exam_type, 'matric')

    def test_removing_one_wrong_subject_still_saves(self):
        student = _case('profile_complete', STPM_HOLDER).profile
        body = {'stpm_grades': {'PA': 'A', 'MATH_T': 'A'},
                'clear_fields': ['stpm_grades:PHYSICS']}
        self.assertEqual(self._send(student, 'page', body).status_code, 200)
        self.assertEqual(StudentProfile.objects.get(pk=student.pk).stpm_grades, {'PA': 'A', 'MATH_T': 'A'})

    def test_an_unlocked_blank_is_not_held_by_this_rule(self):
        """A draft only: the lock does not hold, so this rule leaves the write alone."""
        from apps.courses.results_switch import keep_locked_on_blank
        student = _case('shortlisted', STPM_HOLDER).profile
        attrs = dict(STPM_BLANK)
        keep_locked_on_blank(student, attrs)
        self.assertEqual(attrs, STPM_BLANK)

    def test_the_deliberate_switch_is_still_refused(self):
        student = _case('profile_complete', STPM_HOLDER).profile
        r = self._send(student, 'page', SPM_SWITCH)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(StudentProfile.objects.get(pk=student.pk).stpm_grades, STPM)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheResultsDoorsAskThePerson(TestCase):
    """Finding 2: POST /scholarship/results/spm-only/ and the refiles read the held-results lock."""

    def _spm_only(self, app):
        return authed_client(app.profile).post('/api/v1/scholarship/results/spm-only/', {}, format='json')

    def _refused(self, app):
        r = self._spm_only(app)
        self.assertEqual(r.status_code, 409, r.content)
        self.assertEqual(StudentProfile.objects.get(pk=app.profile_id).stpm_grades, STPM)

    def test_a_sent_back_case_is_refused(self):
        self._refused(_case('shortlisted', STPM_HOLDER, first_submitted_at=timezone.now()))

    def test_a_legacy_interviewing_row_is_refused(self):
        self._refused(_case('interviewing', STPM_HOLDER, first_submitted_at=None, profile_completed_at=None))

    def test_a_recommended_or_awarded_case_beside_a_new_draft_is_refused(self):
        for stage in ('recommended', 'closed'):
            with self.subTest(stage=stage):
                old = _case(stage, STPM_HOLDER)
                draft = make_application('shortlisted', student=old.profile)
                self._refused(draft)

    def test_a_pure_draft_is_allowed(self):
        app = _case('shortlisted', STPM_HOLDER)
        self.assertEqual(self._spm_only(app).status_code, 200)
        self.assertEqual(StudentProfile.objects.get(pk=app.profile_id).stpm_grades, {})

    def test_the_refiles_read_the_same_lock(self):
        app = _case('shortlisted', STPM_HOLDER, first_submitted_at=timezone.now())
        client = authed_client(app.profile)
        for door in ('refile-to-spm', 'refile-to-higher'):
            with self.subTest(door=door):
                r = client.post(f'/api/v1/scholarship/results/{door}/', {'document_id': 1}, format='json')
                self.assertEqual(r.status_code, 409)


class TestEveryDeletePathAsksTheGuard(TestCase):
    """Finding 3: the model's pre_delete guard, and the Django admin's delete page and bulk action."""

    def setUp(self):
        self.admin = StudentProfileAdmin(StudentProfile, AdminSite())
        self.request = RequestFactory().post('/')

    def test_a_queryset_delete_of_a_protected_student_is_refused(self):
        app = _case('profile_complete', STPM_HOLDER)
        # The guard raises inside the delete's own transaction, so the delete is rolled back with it.
        with self.assertRaises(StudentDeleteRefused), transaction.atomic():
            StudentProfile.objects.filter(pk=app.profile_id).delete()
        with self.assertRaises(StudentDeleteRefused), transaction.atomic():
            app.profile.delete()
        self.assertTrue(StudentProfile.objects.filter(pk=app.profile_id).exists())

    def test_an_unprotected_student_is_deleted(self):
        app = _case('shortlisted', STPM_HOLDER)                 # a draft
        StudentProfile.objects.filter(pk=app.profile_id).delete()
        self.assertFalse(StudentProfile.objects.filter(pk=app.profile_id).exists())
        self.assertIsNone(ScholarshipApplication.objects.get(pk=app.pk).profile_id)

    def test_the_admin_lists_a_protected_student_as_protected(self):
        protected = _case('closed', STPM_HOLDER).profile          # ever awarded
        free = make_student()
        *_, refused = self.admin.get_deleted_objects([protected], self.request)
        self.assertEqual(len(refused), 1)
        self.assertIn('awarded', refused[0])
        *_, refused = self.admin.get_deleted_objects(
            StudentProfile.objects.filter(pk__in=[protected.pk, free.pk]), self.request)
        self.assertEqual(len(refused), 1)                         # the bulk action refuses the lot
        *_, refused = self.admin.get_deleted_objects([free], self.request)
        self.assertEqual(refused, [])


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, THIRD_ROUTE_OPEN=True)
class TestAnUnlockedSwitchLeavesTheReviewerANote(TestCase):
    """Finding 5."""

    def _sync(self, student, body):
        return authed_client(student).post('/api/v1/profile/sync/', dict(body, sync_source='page'),
                                           format='json')

    def test_the_switch_to_spm_notes_a_scored_draft(self):
        app = _case('shortlisted', STPM_HOLDER)
        self.assertEqual(self._sync(app.profile, SPM_SWITCH).status_code, 200)
        notes = ScholarshipApplication.objects.get(pk=app.pk).results_change_notes
        self.assertEqual([(n['kind'], n['cleared'], n['by']) for n in notes], [('only_spm', 'stpm', 'student')])
        self.assertEqual(notes[0]['cgpa'], 3.5)

    def test_the_route_clear_notes_a_scored_draft(self):
        app = _case('submitted', STPM_HOLDER)
        self.assertEqual(self._sync(app.profile, MATRIC_SAVE).status_code, 200)
        notes = ScholarshipApplication.objects.get(pk=app.pk).results_change_notes
        self.assertEqual([(n['kind'], n['cleared']) for n in notes], [('switched_route', 'stpm')])

    def test_no_note_without_a_clear_or_on_an_ended_case(self):
        app = _case('shortlisted', dict(exam_type='spm', grades=SPM, results_exam_type='spm'))
        self.assertEqual(self._sync(app.profile, MATRIC_SAVE).status_code, 200)     # moving up
        self.assertEqual(ScholarshipApplication.objects.get(pk=app.pk).results_change_notes or [], [])
        ended = _case('profile_complete', STPM_HOLDER, status='withdrawn')
        self.assertEqual(self._sync(ended.profile, SPM_SWITCH).status_code, 200)
        self.assertEqual(ScholarshipApplication.objects.get(pk=ended.pk).results_change_notes or [], [])


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@patch('apps.scholarship.storage.delete_objects', return_value=True)
class TestTheCompulsoryGuardReleasesAnEndedCase(TestCase):
    """Finding 8: the same test as the switch lock (open submitted, or closed and ever awarded)."""

    def _remove(self, app, doc_type):
        doc = create_document(app, doc_type, storage_path=_key(app, doc_type, 'a'))
        r = authed_client(app.profile).delete(f'/api/v1/scholarship/documents/{doc.id}/')
        return r, ApplicantDocument.objects.filter(pk=doc.pk).exists()

    def test_an_ended_unawarded_case_releases_the_ic(self, _blob):
        for status in ('withdrawn', 'expired', 'rejected'):
            with self.subTest(status=status):
                app = _case('profile_complete', STPM_HOLDER, status=status)
                r, _kept = self._remove(app, 'ic')
                self.assertNotEqual(r.json().get('code') if r.content else None, 'compulsory_document_kept')

    def test_a_reopened_rejection_keeps_the_ic(self, _blob):
        app = _case('profile_complete', STPM_HOLDER, status='rejected', decision_reopened_at=timezone.now())
        r, kept = self._remove(app, 'ic')
        self.assertEqual(r.status_code, 409)
        self.assertTrue(kept)
