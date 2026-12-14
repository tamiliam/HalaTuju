"""Audit fix 1.2 step 1: a busy renderer is 'not read yet' on the IC chips, never a red unreadable."""
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.pdf_render_reason import PDF_GATE_REFUSED, PDF_PASSWORD, PDF_RENDER_BUSY
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
from apps.scholarship.tests.factories import create_document, make_application


class BusyIcChip(TestCase):
    def _verdicts(self, err):
        app = make_application('shortlisted')
        doc = create_document(application=app, doc_type='ic', vision_error=err, vision_run_at=timezone.now())
        s = ApplicantDocumentSerializer()
        return s.get_vision_nric_verdict(doc), s.get_vision_name_verdict(doc)

    def test_busy_is_not_read_yet(self):
        self.assertEqual(self._verdicts(PDF_RENDER_BUSY), ('', ''))

    def test_file_faults_and_old_errors_stay_unreadable(self):
        for err in (PDF_PASSWORD, PDF_GATE_REFUSED, 'Bad image data.'):
            with self.subTest(err):
                self.assertEqual(self._verdicts(err), ('unreadable', 'unreadable'))
