"""Data Safety S3 (F7): after Submit a compulsory document can be REPLACED, never REMOVED.

`views/document_lock.compulsory_remove_refusal`: the classes the submitted completeness bar holds
(IC, parent IC, the results upload) refuse a Remove once the case is submitted (S1's test: either
stamp, or a submitted-only status). Optional classes and every Remove before Submit stay open, and the
replace (a re-upload that supersedes) is untouched.
"""
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.doc_keys import issued_key as _key
from apps.scholarship.tests.doc_upload import post_doc
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, create_document, make_application, make_student,
)

DOCS = '/api/v1/scholarship/documents/'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@patch('apps.scholarship.storage.delete_objects', return_value=True)
class TestCompulsoryRemoveAfterSubmit(TestCase):
    def _case(self, stage='profile_complete', **overrides):
        student = make_student()
        app = make_application(stage, student=student, **overrides)
        return app, authed_client(student)

    def _remove(self, client, doc):
        return client.delete(f'{DOCS}{doc.id}/')

    def test_a_submitted_cases_ic_is_refused(self, _blob):
        app, client = self._case()
        ic = create_document(app, 'ic', storage_path=_key(app, 'ic', 'a'))
        r = self._remove(client, ic)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()['code'], 'compulsory_document_kept')
        self.assertIn('replaced but not removed', r.json()['message'])
        self.assertTrue(ApplicantDocument.objects.filter(pk=ic.pk).exists())
        app.refresh_from_db()
        self.assertEqual(app.status, 'profile_complete')

    def test_a_submitted_cases_parent_ic_and_results_are_refused(self, _blob):
        app, client = self._case()
        for doc_type in ('parent_ic', 'results_slip', 'higher_results'):
            doc = create_document(app, doc_type, storage_path=_key(app, doc_type, 'a'))
            self.assertEqual(self._remove(client, doc).status_code, 409, doc_type)
            self.assertTrue(ApplicantDocument.objects.filter(pk=doc.pk).exists())

    def test_an_optional_document_is_still_removed_after_submit(self, _blob):
        app, client = self._case()
        photo = create_document(app, 'photo', storage_path=_key(app, 'photo', 'a'))
        self.assertEqual(self._remove(client, photo).status_code, 200)
        self.assertFalse(ApplicantDocument.objects.filter(pk=photo.pk).exists())

    def test_before_submit_the_ic_is_still_removed(self, _blob):
        app, client = self._case('shortlisted')
        ic = create_document(app, 'ic', storage_path=_key(app, 'ic', 'a'))
        self.assertEqual(self._remove(client, ic).status_code, 200)
        self.assertFalse(ApplicantDocument.objects.filter(pk=ic.pk).exists())

    def test_a_sent_back_case_is_still_protected(self, _blob):
        # Sent back: profile_completed_at cleared and status shortlisted, the first stamp kept.
        app, client = self._case('shortlisted', first_submitted_at=timezone.now())
        ic = create_document(app, 'ic', storage_path=_key(app, 'ic', 'a'))
        self.assertEqual(self._remove(client, ic).status_code, 409)

    def test_the_interview_lock_still_answers_first(self, _blob):
        # The existing lock is unchanged and stays the more specific answer once it applies.
        app, client = self._case('awarded')
        ic = create_document(app, 'ic', storage_path=_key(app, 'ic', 'a'))
        self.assertEqual(self._remove(client, ic).json()['code'], 'documents_locked')

    @patch('apps.scholarship.vision.run_vision_for_document', return_value=None)
    def test_a_replace_still_works_after_submit(self, _vision, _blob):
        app, client = self._case()
        old = create_document(app, 'ic', storage_path=_key(app, 'ic', 'old'))
        r = post_doc(client, {'doc_type': 'ic', 'storage_path': _key(app, 'ic', 'new'),
                              'original_filename': 'ic.jpeg', 'size': 200_000})
        self.assertEqual(r.status_code, 201, r.content[:200])
        live = ApplicantDocument.objects.filter(application=app, doc_type='ic',
                                                superseded_at__isnull=True)
        self.assertEqual([d.storage_path for d in live], [_key(app, 'ic', 'new')])
        old.refresh_from_db()
        self.assertIsNotNone(old.superseded_at)     # kept as history, not removed
