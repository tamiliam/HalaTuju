"""TD-923: the student's copy of a document carries none of the raw read keys; the officer keeps them, the
stored read is untouched, and no chip moves (the chips are worked out before the keys go)."""
import json

from django.test import TestCase

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer, _served_chips
from apps.scholarship.serializers.documents_student import _without_raw_read_keys
from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
from apps.scholarship.tests.factories import make_application, make_cohort, make_student

SENT = 'SENTINEL-RAW-923'
RAW = ('error', 'ic_second_opinion_error', 'approval_read_error', 'capture', 'ic_second_opinion',
       '_slip_ocr_diag', 'offer_reader_inputs', 'semester_reader_inputs')


def _vf():
    vf = {k: SENT for k in RAW}
    vf.update({'fields': {'name': 'X', '_slip_ocr_diag': {'capture': SENT}}, 'student_verdict': 'ok',
               'authenticity': {'status': 'genuine', 'reason': SENT, 'sample': False}})
    return vf


class StudentRawKeysTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.app = make_application('shortlisted', cohort=make_cohort(code='c', name='B40', year=2026),
                                   student=make_student(supabase_user_id='td923', nric='030303-14-1234'))

    def doc(self, doc_type):
        return ApplicantDocument.objects.create(application=self.app, doc_type=doc_type, storage_path='t/' + doc_type,
                                                content_type='image/jpeg', vision_fields=_vf())

    def test_student_copy_has_no_raw_keys_page_keys_stay(self):
        for doc_type in [c[0] for c in ApplicantDocument.DOC_TYPES]:
            with self.subTest(doc_type=doc_type):
                data = ApplicantDocumentSerializer(self.doc(doc_type)).data
                self.assertNotIn(SENT, json.dumps(data['vision_fields'], default=str))
                vf = data['vision_fields']
                self.assertEqual(vf['student_verdict'], 'ok')
                self.assertEqual(vf['fields']['name'], 'X')
                self.assertEqual(vf['authenticity']['status'], 'genuine')

    def test_officer_keeps_them_and_stored_read_is_untouched(self):
        doc = self.doc('ic')
        officer = AdminApplicantDocumentSerializer(doc).data['vision_fields']
        self.assertEqual(officer['capture'], SENT)
        ApplicantDocumentSerializer(doc).data
        doc.refresh_from_db()
        self.assertEqual(doc.vision_fields, _vf())

    def test_chips_are_worked_out_before_the_keys_go(self):
        doc = self.doc('ic')
        data = ApplicantDocumentSerializer(doc).data
        full = {**data, 'vision_fields': _vf()}
        self.assertEqual((data['chips'], data['chip_pill']), _served_chips(doc, full, 'student'))

    def test_helper_is_a_copy(self):
        vf = _vf()
        _without_raw_read_keys(vf)
        self.assertEqual(vf, _vf())
