"""TD-848: the model's free-text ``vision_fields.warnings`` never reaches the student; the officer keeps it."""
import json

import jwt
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.scholarship import upload_read
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer, _served_chips
from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
from apps.scholarship.tests.factories import make_application, make_cohort, make_student

SECRET = 'test-supabase-jwt-secret'
USER = 'td848-student'
SENTINEL = 'SENTINEL-FREE-TEXT 000000-00-0000'
DOC_TYPES = [c[0] for c in ApplicantDocument.DOC_TYPES]


def _bytes(payload):
    return json.dumps(payload, default=str, ensure_ascii=False)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=SECRET)
class StudentIsServedNoFreeTextWarningsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.profile = make_student(supabase_user_id=USER, nric='030303-14-1234')
        cls.app = make_application('shortlisted', cohort=make_cohort(code='c', name='B40', year=2026),
                                   student=cls.profile)

    def make_doc(self, doc_type):
        vf = {'fields': {'name': 'X'}, 'warnings': [SENTINEL, 'second note'], 'student_verdict': 'ok'}
        return ApplicantDocument.objects.create(application=self.app, doc_type=doc_type, storage_path='t/' + doc_type,
                                                content_type='image/jpeg', vision_fields=vf)

    def api(self):
        c = APIClient()
        token = jwt.encode({'sub': USER, 'aud': 'authenticated', 'role': 'authenticated'}, SECRET, algorithm='HS256')
        c.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        return c

    def test_every_doc_type_student_serializer_has_no_sentinel_officer_keeps_it(self):
        for doc_type in DOC_TYPES:
            with self.subTest(doc_type=doc_type):
                doc = self.make_doc(doc_type)
                self.assertNotIn(SENTINEL, _bytes(ApplicantDocumentSerializer(doc).data))
                self.assertNotIn('warnings', ApplicantDocumentSerializer(doc).data['vision_fields'])
                officer = AdminApplicantDocumentSerializer(doc).data['vision_fields']
                self.assertIn(SENTINEL, officer['warnings'])
                self.assertEqual(officer['warnings'][1], 'second note')
                doc.refresh_from_db()
                self.assertEqual(doc.vision_fields['warnings'], [SENTINEL, 'second note'])   # stored read untouched

    def test_the_student_document_list_has_no_sentinel(self):
        for doc_type in DOC_TYPES:
            self.make_doc(doc_type)
        resp = self.api().get('/api/v1/scholarship/documents/')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['documents'])
        self.assertNotIn(SENTINEL, resp.content.decode())

    def test_the_read_endpoint_answer_has_no_sentinel(self):
        doc = self.make_doc('ic')
        resp = self.api().post(f'/api/v1/scholarship/documents/{doc.id}/read/')
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn(SENTINEL, resp.content.decode())

    def test_the_upload_pending_payload_has_no_sentinel(self):
        doc = self.make_doc('salary_slip')
        self.assertNotIn(SENTINEL, _bytes(upload_read.pending_payload(doc)))
        self.assertNotIn(SENTINEL, _bytes(upload_read.answer_for(doc)))

    def test_student_chips_and_pill_are_the_same_with_or_without_the_warnings(self):
        for doc_type in DOC_TYPES:
            with self.subTest(doc_type=doc_type):
                doc = self.make_doc(doc_type)
                data = ApplicantDocumentSerializer(doc).data
                # the same payload, but with the stored warnings put back: chips must not read them
                with_warnings = {**data, 'vision_fields': {**data['vision_fields'], 'warnings': [SENTINEL]}}
                self.assertEqual((data['chips'], data['chip_pill']), _served_chips(doc, with_warnings, 'student'))
