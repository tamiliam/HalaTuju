"""``capture_parent_ic_text --doc-type epf``: the same one-off Cloud Vision capture, on the live EPF statements.

Every Vision seam is mocked; no network, no live database. The text is made up. Pins: the default is still
the parent IC capture (rows, meter source, output); epf selects only live EPF rows with a file, no stored text
and not waiting in the read queue; its meter source is ``epf_capture``; the limit, the cost cap and the
in-a-row stops hold (a free text-layer read resets the fetch-failure count); the dry run reads nothing;
output names the doc type and carries ids and counts only.
"""
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import ocr_keep, usage
from apps.scholarship.management.commands import capture_parent_ic_text as cmd
from apps.scholarship.models import ApplicantDocumentOcrText, UsageEvent
from apps.scholarship.tests.factories import create_document, make_application, make_student

V = 'apps.scholarship.vision.'
STATEMENT_TEXT = 'PENYATA AHLI\nMADE UP MEMBER\nMADE UP EMPLOYER\n'
#: A made-up digital statement's text layer: long and word-like enough to be read in place of Vision.
PDF_LAYER_TEXT = ('KUMPULAN WANG SIMPANAN PEKERJA\nPENYATA AHLI TAHUNAN\nMADE UP MEMBER\n'
                  'MADE UP EMPLOYER SENDIRIAN BERHAD\nJUMLAH SIMPANAN\n')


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
        cls.app = make_application(student=make_student(name='MADE UP STUDENT'))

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

    def test_the_epf_progress_line_carries_the_epf_tag(self):
        self.doc(), self.doc()
        with mock.patch.object(cmd, 'PROGRESS_EVERY', 2):
            out, _, _ = self.run_capture('--doc-type', 'epf', '--limit', '10', '--max-cost-usd', '1')
        self.assertIn('capture_parent_ic_text (epf): progress 2 of 2: stored 2; units 2\n', out)

    def pdf_doc(self):
        return self.doc(content_type='application/pdf')

    def run_pdf_capture(self, *args):
        """A digital PDF: the fetched bytes are a PDF and its text layer is usable. Every Vision seam is a
        mock that must stay unused, and the MyKad read must not run."""
        with mock.patch(V + '_fetch_image_bytes', return_value=b'%PDF-1.4 made up'), \
                mock.patch(V + '_pdf_text_layer', return_value=PDF_LAYER_TEXT), \
                _vision() as seam, mock.patch(V + '_vision_words') as words, \
                mock.patch(V + 'extract_mykad') as mykad, \
                mock.patch('google.cloud.vision.ImageAnnotatorClient') as client, _now_on_commit():
            out = self.run_cmd('--doc-type', 'epf', '--run', *args)
        for unused in (seam, words, mykad, client):
            unused.assert_not_called()
        return out

    def test_a_digital_pdf_epf_is_free_and_makes_no_vision_call(self):
        doc = self.pdf_doc()
        out = self.run_pdf_capture('--limit', '10', '--max-cost-usd', '1')
        row = self.kept(doc)
        self.assertEqual((row.text, row.source, row.reader), (PDF_LAYER_TEXT, 'pdf_text_layer', cmd.READER))
        self.assertFalse(UsageEvent.objects.exists())
        self.assertIn('stored: 1\n', out)
        self.assertIn('Vision units charged (upper bound): 0; estimated cost for EPF statements up to US$0.0000', out)
        self.assertNotIn('MADE UP MEMBER', out)

    def test_the_cost_cap_counts_a_text_layer_read_as_free(self):
        """A cap of one unit lets every digital PDF through (each charges 0) but only one image."""
        pdfs = [self.pdf_doc() for _ in range(3)]
        out = self.run_pdf_capture('--limit', '10', '--max-cost-usd', '0.0015')
        self.assertNotIn('STOPPED', out)
        self.assertTrue(all(self.kept(d) for d in pdfs))
        images = [self.doc() for _ in range(3)]   # the PDFs now hold text, so only these are selected
        out, fetch, _ = self.run_capture('--doc-type', 'epf', '--limit', '10', '--max-cost-usd', '0.0015')
        self.assertEqual(fetch.call_count, 1)
        self.assertIn('STOPPED: cost cap', out)
        self.assertEqual([bool(self.kept(d)) for d in images], [True, False, False])

    def run_fetches(self, fetched):
        """One fetch answer per selected EPF, in id order (b'' = a failed fetch, a PDF = a free text-layer
        read). Every Vision seam must stay unused."""
        with mock.patch(V + '_fetch_image_bytes', side_effect=fetched) as fetch, \
                mock.patch(V + '_pdf_text_layer', return_value=PDF_LAYER_TEXT), \
                _vision() as seam, mock.patch('google.cloud.vision.ImageAnnotatorClient') as client, \
                _now_on_commit():
            out = self.run_cmd('--doc-type', 'epf', '--run', '--limit', '10', '--max-cost-usd', '1')
        seam.assert_not_called()
        client.assert_not_called()
        return out, fetch

    def test_five_fetch_failures_in_a_row_stop_an_epf_run(self):
        for _ in range(7):
            self.pdf_doc()
        out, fetch = self.run_fetches([b''] * 7)
        self.assertEqual(fetch.call_count, 5)
        self.assertIn('STOPPED: 5 fetches in a row failed', out)
        self.assertIn('fetch_failed: 5\n', out)
        self.assertIn('not reached: 2\n', out)

    def test_a_free_text_layer_read_resets_the_fetch_failure_count(self):
        """Four failed fetches, one digital PDF read from its text layer (0 units), four more failed
        fetches: never five in a row, so the run does not stop."""
        docs = [self.pdf_doc() for _ in range(9)]
        out, fetch = self.run_fetches([b''] * 4 + [b'%PDF-1.4 made up'] + [b''] * 4)
        self.assertEqual(fetch.call_count, 9)
        self.assertNotIn('STOPPED', out)
        self.assertIn('fetch_failed: 8\n', out)
        self.assertIn('stored: 1\n', out)
        self.assertIn('not reached: 0\n', out)
        self.assertIn('Vision units charged (upper bound): 0;', out)
        self.assertEqual([bool(self.kept(d)) for d in docs], [False] * 4 + [True] + [False] * 4)
        self.assertEqual(self.kept(docs[4]).source, 'pdf_text_layer')

    def test_an_image_epf_is_one_unit_and_no_mykad_read(self):
        doc = self.doc()
        with mock.patch(V + '_fetch_image_bytes', return_value=b'IMG'), _vision() as seam, \
                mock.patch(V + 'extract_mykad') as mykad, _now_on_commit():
            out = self.run_cmd('--doc-type', 'epf', '--run', '--limit', '10', '--max-cost-usd', '1')
        seam.assert_called_once()
        mykad.assert_not_called()
        self.assertEqual(self.kept(doc).source, 'vision_ocr')
        self.assertIn('Vision units charged (upper bound): 1; estimated cost for EPF statements up to US$0.0015', out)

    @override_settings(GOOGLE_CLOUD_VISION_API_KEY='')
    def test_the_parent_ic_run_output_is_unchanged_in_full(self):
        """The whole output of a parent-IC-only run, line for line, as before --doc-type existed. An EPF
        row is present and must not show anywhere."""
        self.doc('parent_ic'), self.doc()

        def mykad(image, content_type, text_out=None):
            text_out.append('MADE UP CARD TEXT')
            return {'nric': '', 'name': '', 'address': '', 'error': None}

        with mock.patch(V + '_fetch_image_bytes', return_value=b'IMG'), \
                mock.patch(V + 'extract_mykad', side_effect=mykad), _now_on_commit():
            dry = self.run_cmd()
            out = self.run_cmd('--run', '--limit', '10', '--max-cost-usd', '1')
        head = ('  live parent ICs: 1\n'
                '  already stored: 0\n'
                '  waiting in the read queue (skipped): 0\n'
                '  without stored text: 1\n'
                '{to_read}'
                '  estimated Vision units: 1 (1 per document, page 1 only)\n'
                '  estimated cost: up to US$0.0015 at US$1.50 per 1,000 units '
                '(US$0 while inside the monthly free 1,000)\n'
                '  vision key: not set (Vision uses the job service account)\n')
        self.assertEqual(dry, 'capture_parent_ic_text: DRY RUN (no download, no Vision call, no write)\n'
                         + head.format(to_read='  to read: 1\n'))
        self.assertEqual(out, 'capture_parent_ic_text: RUN\n'
                         + head.format(to_read='  to read (limit 10): 1\n')
                         + 'capture_parent_ic_text: done\n'
                           '  stored: 1\n'
                           '  already_stored: 0\n'
                           '  gone: 0\n'
                           '  fetch_failed: 0\n'
                           '  read_failed: 0\n'
                           '  service_error: 0\n'
                           '  render_busy: 0\n'
                           '  no_text: 0\n'
                           '  write_failed: 0\n'
                           '  error: 0\n'
                           '  not reached: 0\n'
                           '  Vision units charged (upper bound): 1; estimated cost up to US$0.0015\n')
