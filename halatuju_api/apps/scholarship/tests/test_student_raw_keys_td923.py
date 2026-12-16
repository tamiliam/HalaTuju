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
       '_slip_ocr_diag', 'offer_reader_inputs', 'semester_reader_inputs', 'text', 'offer_reader_version',
       'sample_check_version', 'slip_ic_reader', 'ic_second_reading', 'exam_year_read', 'service_retry_until',
       'parser_version', 'semester_reader_version', 'approval_read_until')


def _vf():
    vf = {k: SENT for k in RAW}
    vf.update({'fields': {'name': 'X', '_slip_ocr_diag': {'capture': SENT}, 'candidate_nric_source': SENT}, 'student_verdict': 'ok',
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
                self.assertNotIn(SENT, json.dumps(data, default=str))     # nor anywhere else in the payload
                vf = data['vision_fields']
                self.assertEqual(vf['student_verdict'], 'ok')
                self.assertEqual(vf['fields']['name'], 'X')
                self.assertEqual(vf['authenticity']['status'], 'genuine')

    def test_officer_keeps_them_and_stored_read_is_untouched(self):
        doc = self.doc('ic')
        officer = AdminApplicantDocumentSerializer(doc).data['vision_fields']
        self.assertEqual(officer['capture'], SENT)
        ApplicantDocumentSerializer(doc).data
        self.assertEqual(doc.vision_fields, _vf())     # the instance in memory, before the row is read again
        doc.refresh_from_db()
        self.assertEqual(doc.vision_fields, _vf())

    def test_chips_are_worked_out_before_the_keys_go(self):
        # Chip code reads some of these keys (doc_chips_identity.py reads ``error`` to spot a rate limit), so pin
        # the ORDER: the payload the chips are handed still holds every raw key; they go after.
        from unittest.mock import patch
        seen = {}

        def spy(instance, data, audience='student'):
            seen['vf'] = dict(data['vision_fields'])
            seen['reason'] = data['authenticity']['reason']
            return [], 'unread'
        doc = self.doc('ic')
        with patch('apps.scholarship.serializers.documents._served_chips', spy):
            data = ApplicantDocumentSerializer(doc).data
        self.assertEqual(seen['vf']['error'], SENT)
        self.assertEqual(seen['vf']['capture'], SENT)
        self.assertEqual(seen['reason'], SENT)
        self.assertNotIn('error', data['vision_fields'])
        self.assertEqual(data['authenticity']['reason'], '')

    def test_top_level_authenticity_reason_is_blank_for_student_only(self):
        doc = self.doc('ic')
        self.assertEqual(ApplicantDocumentSerializer(doc).data['authenticity']['reason'], '')
        self.assertEqual(AdminApplicantDocumentSerializer(doc).data['authenticity']['reason'], SENT)

    def test_helper_is_a_copy_and_returns_same_dict_when_clean(self):
        vf = _vf()
        _without_raw_read_keys(vf)
        self.assertEqual(vf, _vf())
        clean = {'student_verdict': 'ok'}
        self.assertIs(_without_raw_read_keys(clean), clean)
