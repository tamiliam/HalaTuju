"""TD-906: the student's copy of a semester result carries no free-text warnings and none of the three text values
(``fields.semester``, ``fields.programme``, ``fields.semester_cgpa_label``). The officer copy keeps them, the stored
read is untouched, the chips are worked out before they go, and every student door (the list, the upload answer
``pending_payload``, the read endpoint's ``answer_for``) serves the stripped copy. Other document types keep their
``programme`` (the offer letter's student chips read it)."""
import json
from unittest.mock import patch

import jwt
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
from apps.scholarship.serializers.documents_student import _without_semester_text
from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
from apps.scholarship.tests.factories import make_application, make_cohort, make_student

SENT = 'SENTINEL-906'
DROPPED = ('semester', 'programme', 'semester_cgpa_label')
SECRET = 'test-supabase-jwt-secret'
USER = 'td906-user'


def _vf():
    return {'student_verdict': 'ok',
            'warnings': [f'{SENT} the CGPA is for Semester 2 2025/2026'],
            'fields': {'name': 'ALI BIN ABU', 'nric': '030303-14-1234', 'cgpa': '3.50',
                       'semester': f'{SENT} SEM 2 2025/2026', 'programme': f'{SENT} DIPLOMA KEJURUTERAAN',
                       'semester_cgpa_label': f'{SENT} PNGK SEM 2', 'semester_cgpa_state': 'read'}}


def _app():
    return make_application('shortlisted', cohort=make_cohort(code='c', name='B40', year=2026),
                            student=make_student(supabase_user_id=USER, nric='030303-14-1234'))


def _doc(app, doc_type='semester_result'):
    return ApplicantDocument.objects.create(application=app, doc_type=doc_type, storage_path='t/' + doc_type,
                                            content_type='image/jpeg', vision_fields=_vf())


class StudentSemesterTextTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.app = _app()

    def test_student_copy_has_none_of_the_three_nor_the_warnings(self):
        data = ApplicantDocumentSerializer(_doc(self.app)).data
        self.assertNotIn(SENT, json.dumps(data, default=str))     # nowhere in the payload (semester_check too)
        vf = data['vision_fields']
        self.assertNotIn('warnings', vf)
        for key in DROPPED:
            self.assertNotIn(key, vf['fields'])
        # What a student page or check does read stays.
        self.assertEqual(vf['student_verdict'], 'ok')
        self.assertEqual(vf['fields']['cgpa'], '3.50')
        self.assertEqual(vf['fields']['name'], 'ALI BIN ABU')
        self.assertEqual(data['semester_check']['cgpa'], '3.50')

    def test_officer_copy_keeps_all_three_and_the_warnings(self):
        data = AdminApplicantDocumentSerializer(_doc(self.app)).data
        fields = data['vision_fields']['fields']
        for key in DROPPED:
            self.assertIn(SENT, fields[key])
        self.assertTrue(data['vision_fields']['warnings'])

    def test_stored_read_is_untouched(self):
        doc = _doc(self.app)
        ApplicantDocumentSerializer(doc).data
        self.assertEqual(doc.vision_fields, _vf())     # the instance in memory
        doc.refresh_from_db()
        self.assertEqual(doc.vision_fields, _vf())     # and the row

    def test_chips_are_worked_out_before_the_three_go(self):
        seen = {}

        def spy(instance, data, audience='student'):
            seen['fields'] = dict(data['vision_fields']['fields'])
            return [], 'unread'
        with patch('apps.scholarship.serializers.documents._served_chips', spy):
            data = ApplicantDocumentSerializer(_doc(self.app)).data
        for key in DROPPED:
            self.assertIn(key, seen['fields'])
            self.assertNotIn(key, data['vision_fields']['fields'])

    def test_chips_do_not_move(self):
        doc = _doc(self.app)
        data = ApplicantDocumentSerializer(doc).data
        with patch('apps.scholarship.serializers.documents_student._without_semester_text', lambda vf: vf):
            kept = ApplicantDocumentSerializer(doc).data
        self.assertIn('programme', kept['vision_fields']['fields'])     # the patch did keep them
        self.assertEqual((data['chips'], data['chip_pill']), (kept['chips'], kept['chip_pill']))

    def test_other_doc_types_keep_programme(self):
        # Only the semester result loses the three: the offer letter's student chips read ``programme``.
        data = ApplicantDocumentSerializer(_doc(self.app, 'offer_letter')).data
        self.assertIn('programme', data['vision_fields']['fields'])

    def test_helper_is_a_copy_and_returns_same_dict_when_clean(self):
        vf = _vf()
        out = _without_semester_text(vf)
        self.assertEqual(vf, _vf())
        self.assertEqual(set(out['fields']) & set(DROPPED), set())
        clean = {'fields': {'cgpa': '3.50'}}
        self.assertIs(_without_semester_text(clean), clean)
        empty = {}
        self.assertIs(_without_semester_text(empty), empty)

    def test_upload_read_doors(self):
        from apps.scholarship.upload_read import answer_for, pending_payload
        doc = _doc(self.app)
        with patch('apps.scholarship.storage.create_signed_download_url', return_value=None):
            for door in (pending_payload, answer_for):
                with self.subTest(door=door.__name__):
                    out = door(doc)
                    self.assertNotIn(SENT, json.dumps(out, default=str))
                    self.assertEqual(out['vision_fields']['fields']['cgpa'], '3.50')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=SECRET)
class StudentDocumentListDoorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.app = _app()

    @patch('apps.scholarship.storage.create_signed_download_url', return_value='https://signed.example/dl')
    def test_list_serves_no_semester_text(self, _dl):
        _doc(self.app)
        client = APIClient()
        token = jwt.encode({'sub': USER, 'aud': 'authenticated', 'role': 'authenticated'}, SECRET, algorithm='HS256')
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        resp = client.get('/api/v1/scholarship/documents/')
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn(SENT, resp.content.decode())
        docs = {d['doc_type']: d for d in resp.json()['documents']}
        self.assertEqual(docs['semester_result']['vision_fields']['fields']['cgpa'], '3.50')
