"""``capture_parent_ic_text --doc-type epf``: the same one-off Cloud Vision capture, on the live EPF statements.

Every Vision seam is mocked; no network, no live database. The text is made up. Pins: the default is still
the parent IC capture (rows, meter source, output); epf selects only live EPF rows with a file, no stored text
and not waiting in the read queue; its meter source is ``epf_capture``; the limit and the cost cap hold; the
dry run reads nothing; output names the doc type and carries ids and counts only.
"""
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase
from django.utils import timezone

from apps.scholarship import ocr_keep, usage
from apps.scholarship.management.commands import capture_parent_ic_text as cmd
from apps.scholarship.models import ApplicantDocumentOcrText, UsageEvent
from apps.scholarship.tests.factories import create_document, make_application, make_student

V = 'apps.scholarship.vision.'
STATEMENT_TEXT = 'PENYATA AHLI\nMADE UP MEMBER\nMADE UP EMPLOYER\n'


def _vision(text=STATEMENT_TEXT):
    return mock.patch(V + '_vision_document_text', return_value={'text': text, 'words': [], 'error': None})


def _now_on_commit():
    return mock.patch('apps.scholarship.ocr_keep.transaction.on_commit', side_effect=lambda fn, robust=False: fn())


def _google_client_response():
    resp = mock.MagicMock()
    resp.error.message = ''
    resp.full_text_annotation.text = STATEMENT_TEXT
    resp.text_annotations = []
    return resp


class TestEpfCapture(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.app = make_application(student=make_student(name='MADE UP STUDENT', nric='010101-01-0101'))

    def doc(self, doc_type='epf', **kw):
        kw.setdefault('storage_path', 'blob')
        kw.setdefault('content_type', 'image/jpeg')
        return create_document(application=self.app, doc_type=doc_type, **kw)

    def kept(self, doc):
        return ApplicantDocumentOcrText.objects.filter(document_id=doc.pk).first()

    def run_cmd(self, *args):
        out = StringIO()
        call_command('capture_parent_ic_text', *args, stdout=out)
        return out.getvalue()

    def run_capture(self, *args):
        with mock.patch(V + '_fetch_image_bytes', return_value=b'IMG') as fetch, _vision() as seam, \
                _now_on_commit():
            out = self.run_cmd('--run', *args)
        return out, fetch, seam

    def test_the_choices_and_the_default(self):
        self.assertEqual(cmd.DEFAULT_DOC_TYPE, 'parent_ic')
        self.assertEqual(set(cmd.DOC_TYPES), {'parent_ic', 'epf'})
        with self.assertRaises(CommandError):
            self.run_cmd('--doc-type', 'salary_slip')

    def test_selection_is_live_epf_with_a_file_no_text_and_not_queued(self):
        live = self.doc()
        self.doc(superseded_at=timezone.now())
        self.doc(read_state='pending')
        self.doc(storage_path='')
        stored = self.doc()
        ApplicantDocumentOcrText.objects.create(document=stored, text='EARLIER MADE UP', source='vision_ocr',
                                                reader='run_vision_for_document', stored_at=timezone.now())
        parent_ic = self.doc('parent_ic')
        self.assertEqual(cmd.capture_ids('epf'), [live.pk])
        self.assertEqual(cmd.capture_ids(), [parent_ic.pk])   # the default is still the parent IC list
        self.assertEqual(cmd.parent_ic_capture_ids(), [parent_ic.pk])

    def test_dry_run_names_the_doc_type_and_reads_nothing(self):
        self.doc(), self.doc(), self.doc('parent_ic')
        with mock.patch(V + '_fetch_image_bytes') as fetch, _vision() as seam, \
                mock.patch.object(ocr_keep, 'keep') as keep:
            out = self.run_cmd('--doc-type', 'epf')
        fetch.assert_not_called()
        seam.assert_not_called()
        keep.assert_not_called()
        self.assertIn('capture_parent_ic_text (epf): DRY RUN', out)
        self.assertIn('live EPF statements: 2', out)
        self.assertIn('to read: 2', out)
        self.assertIn('estimated cost for EPF statements: up to US$0.0030', out)
        self.assertNotIn('parent ICs', out)

    def test_the_default_output_is_unchanged(self):
        self.doc('parent_ic'), self.doc()
        out = self.run_cmd()
        self.assertIn('capture_parent_ic_text: DRY RUN', out)
        self.assertIn('  live parent ICs: 1', out)
        self.assertIn('  estimated cost: up to US$0.0015 at', out)
        self.assertNotIn('epf', out.lower())

    def test_run_keeps_text_only_for_epf_and_uses_the_epf_meter_source(self):
        epf, parent_ic = self.doc(), self.doc('parent_ic')
        with mock.patch(V + '_fetch_image_bytes', return_value=b'IMG'), \
                mock.patch('google.cloud.vision.ImageAnnotatorClient') as client, _now_on_commit():
            client.return_value.document_text_detection.return_value = _google_client_response()
            out = self.run_cmd('--doc-type', 'epf', '--run', '--limit', '10', '--max-cost-usd', '1')
        row = self.kept(epf)
        self.assertEqual((row.text, row.source, row.reader), (STATEMENT_TEXT, 'vision_ocr', cmd.READER))
        self.assertIsNone(self.kept(parent_ic))
        event = UsageEvent.objects.get()
        self.assertEqual((event.service, event.source), (usage.VISION_OCR, 'epf_capture'))
        self.assertIsNone(event.organisation_id)
        self.assertIsNone(event.application_id)
        self.assertIn('capture_parent_ic_text (epf): done', out)
        self.assertIn('stored: 1', out)
        self.assertIn('estimated cost for EPF statements up to US$0.0015', out)
        for private in ('MADE UP MEMBER', 'PENYATA', 'blob'):
            self.assertNotIn(private, out)

    def test_the_default_run_still_uses_the_parent_ic_meter_source(self):
        self.doc('parent_ic'), self.doc()
        with mock.patch(V + '_fetch_image_bytes', return_value=b'IMG'), \
                mock.patch('google.cloud.vision.ImageAnnotatorClient') as client, _now_on_commit():
            client.return_value.document_text_detection.return_value = _google_client_response()
            self.run_cmd('--run', '--limit', '10', '--max-cost-usd', '1')
        self.assertEqual(UsageEvent.objects.get().source, 'ocr15_parent_ic_capture')

    def test_the_limit_holds_for_epf(self):
        docs = [self.doc() for _ in range(3)]
        _, fetch, _ = self.run_capture('--doc-type', 'epf', '--limit', '2', '--max-cost-usd', '1')
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual([bool(self.kept(d)) for d in docs], [True, True, False])

    def test_the_cost_cap_holds_for_epf(self):
        docs = [self.doc() for _ in range(3)]
        out, fetch, _ = self.run_capture('--doc-type', 'epf', '--limit', '10', '--max-cost-usd', '0.003')
        self.assertEqual(fetch.call_count, 2)
        self.assertIn('STOPPED: cost cap', out)
        self.assertIn('not reached: 1', out)
        self.assertEqual([bool(self.kept(d)) for d in docs], [True, True, False])

    def test_run_still_needs_a_limit_and_a_cap(self):
        self.doc()
        for args in (['--run'], ['--run', '--limit', '5'], ['--run', '--max-cost-usd', '1']):
            with self.subTest(args=args), self.assertRaises(CommandError):
                self.run_cmd('--doc-type', 'epf', *args)

    def test_five_failed_saves_in_a_row_still_stop_an_epf_run(self):
        for _ in range(7):
            self.doc()
        with mock.patch(V + '_fetch_image_bytes', return_value=b'IMG'), _vision(), \
                mock.patch.object(ocr_keep, 'keep'):
            out = self.run_cmd('--doc-type', 'epf', '--run', '--limit', '10', '--max-cost-usd', '1')
        self.assertIn('STOPPED: 5 saves in a row failed', out)
        self.assertIn('write_failed: 5', out)
