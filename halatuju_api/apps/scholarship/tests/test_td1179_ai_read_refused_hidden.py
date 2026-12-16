"""TD-1179: the top-level ``ai_read_refused`` key (a machine code) is not served to the student; the
officer's payload keeps it. Test data is made up."""
from django.test import TestCase

from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
from apps.scholarship.tests.factories import create_document, make_application, make_student


class AiReadRefusedHiddenTests(TestCase):
    def _doc(self):
        app = make_application('profile_complete', student=make_student(nric='030303-14-1234', name='Test A/L Test'))
        return create_document(application=app, doc_type='epf_statement', storage_path='test/epf/1',
                               content_type='image/jpeg',
                               vision_fields={'ai_read_refused': 'epf_average_refused', 'fields': {}})

    def test_student_payload_lacks_the_key(self):
        data = ApplicantDocumentSerializer(self._doc()).data
        self.assertNotIn('ai_read_refused', data['vision_fields'])

    def test_officer_payload_keeps_the_key(self):
        data = AdminApplicantDocumentSerializer(self._doc()).data
        self.assertEqual(data['vision_fields']['ai_read_refused'], 'epf_average_refused')

    def test_stored_read_is_not_edited(self):
        doc = self._doc()
        ApplicantDocumentSerializer(doc).data
        self.assertIn('ai_read_refused', doc.vision_fields)
