"""TD-1355: the student's copy of a document serves ``vision_error`` only as one of our own short codes; any other
text (Vision's message, an exception) is served as one generic code. The officer copy and the stored value keep the
raw text, and the chips are worked out before the swap."""
import json
from unittest.mock import patch

import jwt
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.pdf_render_reason import CODES as PDF_CODES
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
from apps.scholarship.serializers.documents_student import (
    GENERIC_VISION_ERROR, STUDENT_VISION_ERRORS, student_vision_error)
from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
from apps.scholarship.tests.factories import make_application, make_cohort, make_student

RAW = 'SENTINEL-1355 403 Cloud Vision API has not been used in project 1234 before'
SECRET = 'test-supabase-jwt-secret'
USER = 'td1355-user'


class StudentVisionErrorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.app = make_application('shortlisted', cohort=make_cohort(code='c', name='B40', year=2026),
                                   student=make_student(supabase_user_id=USER, nric='030303-14-1234'))

    def doc(self, err, doc_type='ic'):
        return ApplicantDocument.objects.create(application=self.app, doc_type=doc_type, storage_path='t/' + doc_type,
                                                content_type='image/jpeg', vision_error=err)

    def test_raw_text_is_not_served_to_the_student_on_any_doc_type(self):
        for doc_type in [c[0] for c in ApplicantDocument.DOC_TYPES]:
            with self.subTest(doc_type=doc_type):
                data = ApplicantDocumentSerializer(self.doc(RAW, doc_type)).data
                self.assertEqual(data['vision_error'], GENERIC_VISION_ERROR)
                self.assertNotIn('SENTINEL-1355', json.dumps(data, default=str))

    def test_each_known_code_is_served_as_stored(self):
        doc = self.doc('')     # one live slot per type, so the code is set on the instance
        for code in sorted(STUDENT_VISION_ERRORS) + ['']:
            with self.subTest(code=code):
                doc.vision_error = code
                self.assertEqual(ApplicantDocumentSerializer(doc).data['vision_error'], code)

    def test_officer_copy_and_stored_value_are_unchanged(self):
        doc = self.doc(RAW)
        self.assertEqual(AdminApplicantDocumentSerializer(doc).data['vision_error'], RAW)
        ApplicantDocumentSerializer(doc).data
        self.assertEqual(doc.vision_error, RAW)     # the instance in memory
        doc.refresh_from_db()
        self.assertEqual(doc.vision_error, RAW)     # and the row

    def test_chips_are_worked_out_before_the_swap(self):
        seen = {}

        def spy(instance, data, audience='student'):
            seen['err'] = data['vision_error']
            return [], 'unread'
        with patch('apps.scholarship.serializers.documents._served_chips', spy):
            data = ApplicantDocumentSerializer(self.doc(RAW)).data
        self.assertEqual(seen['err'], RAW)
        self.assertEqual(data['vision_error'], GENERIC_VISION_ERROR)

    def test_the_pdf_codes_the_student_page_reads_pass_and_the_generic_code_is_none_of_them(self):
        # The web's ``icPdfCodeOf`` reads only these three; the generic code must never read as one.
        self.assertTrue(set(PDF_CODES) <= STUDENT_VISION_ERRORS)
        self.assertNotIn(GENERIC_VISION_ERROR, PDF_CODES)
        self.assertNotIn(GENERIC_VISION_ERROR, STUDENT_VISION_ERRORS)

    def test_helper_keeps_empty_values(self):
        self.assertIsNone(student_vision_error(None))
        self.assertEqual(student_vision_error(''), '')
        self.assertEqual(student_vision_error(' pdf_password'), GENERIC_VISION_ERROR)   # exact codes only

    def test_upload_read_doors(self):
        from apps.scholarship.upload_read import answer_for, pending_payload
        doc = self.doc(RAW)
        with patch('apps.scholarship.storage.create_signed_download_url', return_value=None):
            for door in (pending_payload, answer_for):
                with self.subTest(door=door.__name__):
                    doc.vision_error = RAW
                    self.assertEqual(door(doc)['vision_error'], GENERIC_VISION_ERROR)
                    doc.vision_error = 'pdf_password'
                    self.assertEqual(door(doc)['vision_error'], 'pdf_password')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=SECRET)
class StudentDocumentListDoorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.app = make_application('shortlisted', cohort=make_cohort(code='c', name='B40', year=2026),
                                   student=make_student(supabase_user_id=USER, nric='030303-14-1234'))

    @patch('apps.scholarship.storage.create_signed_download_url', return_value='https://signed.example/dl')
    def test_list_serves_codes_not_raw_text(self, _dl):
        ApplicantDocument.objects.create(application=self.app, doc_type='ic', storage_path='t/ic',
                                         content_type='image/jpeg', vision_error=RAW)
        ApplicantDocument.objects.create(application=self.app, doc_type='parent_ic', household_member='father',
                                         storage_path='t/pic', content_type='application/pdf',
                                         vision_error='pdf_gate_refused')
        client = APIClient()
        token = jwt.encode({'sub': USER, 'aud': 'authenticated', 'role': 'authenticated'}, SECRET, algorithm='HS256')
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        resp = client.get('/api/v1/scholarship/documents/')
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn('SENTINEL-1355', resp.content.decode())
        errors = {d['doc_type']: d['vision_error'] for d in resp.json()['documents']}
        self.assertEqual(errors, {'ic': GENERIC_VISION_ERROR, 'parent_ic': 'pdf_gate_refused'})
