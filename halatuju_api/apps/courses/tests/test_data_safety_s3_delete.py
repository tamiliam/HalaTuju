"""Data Safety S3 (F6, D3 = refuse): a super admin cannot delete a student with a live submitted case.

`student_delete_guard.delete_refusal`: S1's "submitted" test (either stamp, or a submitted-only
status), minus the cases that have ended (closed, withdrawn, expired, and rejected while not
reopened). The message tells the admin to close or withdraw the case first.
"""
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses.models import StudentProfile
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_student,
)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestSuperAdminStudentDelete(TestCase):
    def setUp(self):
        self.client = authed_client(make_admin(super_admin=True))

    def _delete(self, student):
        return self.client.delete(f'/api/v1/admin/students/{student.supabase_user_id}/')

    def _student_with(self, stage, **overrides):
        student = make_student()
        app = make_application(stage, student=student, **overrides)
        return student, app

    def test_a_submitted_case_refuses_with_the_message(self):
        student, app = self._student_with('profile_complete')
        r = self._delete(student)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()['code'], 'student_has_submitted_case')
        self.assertIn('Close or withdraw the case first', r.json()['error'])
        self.assertTrue(StudentProfile.objects.filter(pk=student.pk).exists())
        app.refresh_from_db()
        self.assertEqual(app.profile_id, student.pk)            # the case keeps its student

    def test_every_later_live_stage_refuses(self):
        for stage, kw in (('interviewing', {}), ('recommended', {}), ('awarded', {}),
                          ('maintenance', {}), ('awaiting_qc', {'outcome': 'recommend'})):
            student, _ = self._student_with(stage, **kw)
            self.assertEqual(self._delete(student).status_code, 409, stage)

    def test_a_sent_back_case_refuses(self):
        student, _ = self._student_with('shortlisted', first_submitted_at=timezone.now())
        self.assertEqual(self._delete(student).status_code, 409)

    def test_a_reopened_rejection_refuses(self):
        student, _ = self._student_with('rejected', decision_reopened_at=timezone.now())
        self.assertEqual(self._delete(student).status_code, 409)

    def test_a_closed_or_withdrawn_case_lets_the_delete_through(self):
        for stage, kw in (('closed', {}), ('rejected', {}),
                          ('profile_complete', {'status': 'withdrawn'})):
            student, app = self._student_with(stage, **kw)
            self.assertEqual(self._delete(student).status_code, 200, stage)
            self.assertFalse(StudentProfile.objects.filter(pk=student.pk).exists())
            self.assertTrue(ScholarshipApplication.objects.filter(pk=app.pk).exists())   # SET_NULL

    def test_a_student_who_never_submitted_is_deleted(self):
        student, _ = self._student_with('shortlisted')
        self.assertEqual(self._delete(student).status_code, 200)
        bare = make_student()
        self.assertEqual(self._delete(bare).status_code, 200)

    def test_only_a_super_admin_reaches_the_delete(self):
        student, _ = self._student_with('shortlisted')
        r = authed_client(make_admin('org_admin')).delete(
            f'/api/v1/admin/students/{student.supabase_user_id}/')
        self.assertEqual(r.status_code, 403)
