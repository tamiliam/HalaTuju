"""OCR-15 phase 1: the IC / parent IC read keeps the Vision text it already has (``ocr_keep``), and the one-off
``capture_parent_ic_text`` command fills the store for the live parent ICs read before that.

Every Vision and Gemini seam is mocked; no network. The card text and the IC number are made up
(000000-00-0000). Pins:
  * the IC read (``run_vision_for_document``) stores its text, for ``ic`` and ``parent_ic``, with no extra
    Vision call; a read with no text stores nothing and does not fail; a storage error never changes the
    read; the read's answer and ``vision_fields`` never carry the text;
  * the command's dry run makes no download, no Vision call and no write; ``--run`` needs ``--limit`` and
    ``--max-cost-usd``, stores only through ``ocr_keep.keep``, skips stored, superseded and queued
    documents, stops at the limit and the cost cap, counts a failing document and carries on, never calls
    Gemini, and changes nothing else in the database; its output carries ids and counts only;
  * it stops on 5 Vision service errors, 5 failed fetches or 5 failed saves (write_failed or error) IN A ROW,
    never on bad files; a stored document resets the save count; it prints and logs a
    progress line every 50; its meter row is a platform row (no organisation, no application).
"""
import re
from io import StringIO
from unittest import mock

from django.apps import apps as django_apps
from django.core.management import CommandError, call_command
from django.db import DatabaseError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import ocr_keep, vision
from apps.scholarship.management.commands import capture_parent_ic_text as cmd
from apps.scholarship.models import ApplicantDocument, ApplicantDocumentOcrText
from apps.scholarship.serializers import ApplicantDocumentSerializer
from apps.scholarship.tests.factories import create_document, make_application, make_student

V = 'apps.scholarship.vision.'
FAKE_NRIC = '000000-00-0000'
FAKE_NAME = 'MADE UP PARENT NAME'
CARD_TEXT = f'KAD PENGENALAN\nMyKad\n{FAKE_NRIC}\n{FAKE_NAME}\nNO 1 JALAN MADE UP\n'
CMD = 'capture_parent_ic_text'


def _vision(text=CARD_TEXT, error=None):
    return mock.patch(V + '_vision_document_text', return_value={'text': text, 'words': [], 'error': error})


def _now_on_commit():
    """A management command runs outside a transaction, so ``ocr_keep``'s on_commit write runs at once;
    a TestCase holds one open, so run it at once here too."""
    return mock.patch('apps.scholarship.ocr_keep.transaction.on_commit', side_effect=lambda fn, robust=False: fn())


class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.app = make_application(student=make_student(name='MADE UP STUDENT', nric='030303-01-0101'))

    def doc(self, doc_type='parent_ic', **kw):
        kw.setdefault('storage_path', 'blob')
        kw.setdefault('content_type', 'image/jpeg')
        return create_document(application=self.app, doc_type=doc_type, **kw)

    def kept(self, doc):
        return ApplicantDocumentOcrText.objects.filter(document_id=doc.pk).first()


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=False)
class TestTheIcReadKeepsItsText(_Base):
    def _read(self, doc, **vision_kw):
        with mock.patch(V + '_fetch_image_bytes', return_value=b'IMG'), _vision(**vision_kw) as seam, \
                self.captureOnCommitCallbacks(execute=True):
            r = vision.run_vision_for_document(doc)
        return r, seam

    def test_a_parent_ic_read_keeps_the_vision_text(self):
        doc = self.doc()
        r, seam = self._read(doc)
        seam.assert_called_once()   # the read's own call: none added to fill the store
        row = self.kept(doc)
        self.assertEqual((row.text, row.source, row.reader), (CARD_TEXT, 'vision_ocr', 'run_vision_for_document'))
        self.assertEqual(r['nric'], FAKE_NRIC)

    def test_the_students_own_ic_read_keeps_it_too(self):
        doc = self.doc('ic')
        self._read(doc)
        self.assertEqual(self.kept(doc).text, CARD_TEXT)

    def test_the_answer_and_vision_fields_never_carry_the_text(self):
        doc = self.doc()
        r, _ = self._read(doc)
        self.assertEqual(set(r), {'nric', 'name', 'address', 'error'})
        self.assertNotIn('KAD PENGENALAN', str(r))
        doc.refresh_from_db()
        self.assertNotIn('KAD PENGENALAN', str(doc.vision_fields))
        data = ApplicantDocumentSerializer(doc).data
        self.assertNotIn('KAD PENGENALAN', str(data))
        self.assertNotIn('ocr', ' '.join(data).lower())

    def test_a_read_with_no_text_stores_nothing_and_does_not_fail(self):
        doc = self.doc()
        r, _ = self._read(doc, text='', error='Bad image data.')
        self.assertEqual(r['error'], 'Bad image data.')
        self.assertIsNone(self.kept(doc))
        doc.refresh_from_db()
        self.assertEqual(doc.vision_error, 'Bad image data.')

    def test_a_blank_vision_text_stores_nothing(self):
        doc = self.doc()
        self._read(doc, text='   ')
        self.assertIsNone(self.kept(doc))

    def test_a_failed_fetch_stores_nothing(self):
        doc = self.doc()
        with mock.patch(V + '_fetch_image_bytes', return_value=None), _vision() as seam, \
                self.captureOnCommitCallbacks(execute=True):
            vision.run_vision_for_document(doc)
        seam.assert_not_called()
        self.assertIsNone(self.kept(doc))

    def test_a_storage_error_never_changes_the_read(self):
        doc = self.doc()
        boom = mock.patch.object(ApplicantDocumentOcrText.objects, 'update_or_create',
                                 side_effect=DatabaseError('made up failure'))
        with boom, self.assertLogs('apps.scholarship.ocr_keep', level='WARNING') as logs:
            r, _ = self._read(doc)
        self.assertEqual(r['nric'], FAKE_NRIC)
        self.assertIsNone(self.kept(doc))
        self.assertNotIn(FAKE_NRIC, ' '.join(logs.output))
        doc.refresh_from_db()
        self.assertEqual(doc.vision_nric, FAKE_NRIC)

    def test_extract_mykad_answers_the_same_with_or_without_the_text_list(self):
        seen = []
        with _vision():
            with_list = vision.extract_mykad(b'IMG', 'image/jpeg', text_out=seen)
            without = vision.extract_mykad(b'IMG', 'image/jpeg')
        self.assertEqual(with_list, without)
        self.assertEqual(seen, [CARD_TEXT])


class _CommandBase(_Base):
    def run_cmd(self, *args):
        out = StringIO()
        call_command(CMD, *args, stdout=out)
        return out.getvalue()

    def snapshot(self):
        """Every scholarship and courses table's row count but the text store, and every document's row."""
        counts = {}
        for label in ('scholarship', 'courses'):
            for m in django_apps.get_app_config(label).get_models():
                if m._meta.managed and not m._meta.proxy and m is not ApplicantDocumentOcrText:
                    counts[m._meta.label] = m.objects.count()
        return counts, list(ApplicantDocument.objects.order_by('pk').values())


class TestTheDryRun(_CommandBase):
    def test_counts_only_no_download_no_vision_no_write(self):
        docs = [self.doc(), self.doc(), self.doc()]
        before = self.snapshot()
        with mock.patch(V + '_fetch_image_bytes') as fetch, _vision() as seam, \
                mock.patch.object(ocr_keep, 'keep') as keep:
            out = self.run_cmd()
        fetch.assert_not_called()
        seam.assert_not_called()
        keep.assert_not_called()
        self.assertFalse(ApplicantDocumentOcrText.objects.exists())
        self.assertEqual(self.snapshot(), before)
        self.assertIn('DRY RUN', out)
        self.assertIn('to read: 3', out)
        self.assertIn('estimated Vision units: 3', out)
        self.assertIn('US$0.0045', out)
        self.assertNotIn('ids:', out)
        self.assertEqual(len(docs), 3)

    def test_the_dry_run_honours_the_limit(self):
        self.doc(), self.doc(), self.doc()
        self.assertIn('to read (limit 2): 2', self.run_cmd('--limit', '2'))


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=True)
class TestTheRun(_CommandBase):
    def _run(self, *args, fetch=b'IMG', **vision_kw):
        keep_spy = mock.patch.object(ocr_keep, 'keep', wraps=ocr_keep.keep)
        with mock.patch(V + '_fetch_image_bytes', return_value=fetch) as f, _vision(**vision_kw) as seam, \
                mock.patch(V + '_gemini_ic_second_opinion') as gemini, \
                mock.patch(V + 'ic_genuineness') as genuineness, keep_spy as keep, _now_on_commit():
            out = self.run_cmd('--run', *args)
        gemini.assert_not_called()
        genuineness.assert_not_called()
        return out, f, seam, keep

    def test_run_needs_a_limit_and_a_cost_cap(self):
        for args in (['--run'], ['--run', '--limit', '5'], ['--run', '--max-cost-usd', '1']):
            with self.subTest(args=args), self.assertRaises(CommandError):
                self.run_cmd(*args)

    def test_the_limit_and_the_cap_have_ceilings(self):
        for args in (['--limit', '0', '--max-cost-usd', '1'], ['--limit', str(cmd.MAX_LIMIT + 1), '--max-cost-usd', '1'],
                     ['--limit', '5', '--max-cost-usd', '0'], ['--limit', '5', '--max-cost-usd', '5.01'],
                     ['--limit', '5', '--max-cost-usd', 'lots'], ['--limit', '5', '--max-cost-usd', 'NaN']):
            with self.subTest(args=args), self.assertRaises(CommandError):
                self.run_cmd('--run', *args)

    def test_it_stores_the_text_through_ocr_keep_only_and_changes_nothing_else(self):
        docs = [self.doc(), self.doc()]
        before = self.snapshot()
        out, fetch, seam, keep = self._run('--limit', '10', '--max-cost-usd', '1')
        self.assertEqual(seam.call_count, 2)
        self.assertEqual(keep.call_count, 2)
        for d in docs:
            row = self.kept(d)
            self.assertEqual((row.text, row.source, row.reader), (CARD_TEXT, 'vision_ocr', 'capture_parent_ic_text'))
        self.assertEqual(self.snapshot(), before)   # no document field, verdict, status or other row moved
        self.assertIn('stored: 2', out)
        for private in (FAKE_NRIC, FAKE_NAME, 'KAD PENGENALAN', 'blob'):
            self.assertNotIn(private, out)

    def test_a_re_run_skips_what_is_stored(self):
        first, second = self.doc(), self.doc()
        ApplicantDocumentOcrText.objects.create(document=first, text='EARLIER MADE UP', source='vision_ocr',
                                                reader='run_vision_for_document', stored_at=timezone.now())
        out, fetch, seam, _ = self._run('--limit', '10', '--max-cost-usd', '1')
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(self.kept(first).text, 'EARLIER MADE UP')
        self.assertEqual(self.kept(second).reader, 'capture_parent_ic_text')
        out, fetch, seam, _ = self._run('--limit', '10', '--max-cost-usd', '1')
        fetch.assert_not_called()
        self.assertIn('to read (limit 10): 0', out)

    def test_superseded_queued_and_other_documents_are_not_read(self):
        old = self.doc(superseded_at=timezone.now())
        queued = self.doc(read_state='pending')
        student_ic = self.doc('ic')
        live = self.doc()
        self.assertEqual(cmd.parent_ic_capture_ids(), [live.pk])
        self._run('--limit', '10', '--max-cost-usd', '1')
        for d in (old, queued, student_ic):
            self.assertIsNone(self.kept(d))
        self.assertIsNotNone(self.kept(live))

    def test_the_limit_stops_it(self):
        docs = [self.doc() for _ in range(3)]
        out, fetch, _, _ = self._run('--limit', '2', '--max-cost-usd', '1')
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual([bool(self.kept(d)) for d in docs], [True, True, False])

    def test_the_cost_cap_stops_it_before_the_read_that_would_pass_it(self):
        docs = [self.doc() for _ in range(3)]
        out, fetch, _, _ = self._run('--limit', '10', '--max-cost-usd', '0.003')   # 2 units at US$0.0015
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual([bool(self.kept(d)) for d in docs], [True, True, False])
        self.assertIn('STOPPED: cost cap', out)
        self.assertIn('not reached: 1', out)

    def test_a_failing_document_is_counted_and_the_run_carries_on(self):
        bad, good = self.doc(), self.doc()
        real = vision.extract_mykad

        def read(image, content_type='', *, text_out=None):
            if image == b'BAD':
                raise RuntimeError('made up failure with ' + FAKE_NRIC)
            return real(image, content_type, text_out=text_out)
        with mock.patch(V + 'extract_mykad', side_effect=read), \
                self.assertLogs('apps.scholarship.management.commands.capture_parent_ic_text', 'WARNING') as logs:
            with mock.patch(V + '_fetch_image_bytes', side_effect=lambda p: b'BAD' if p == 'bad' else b'IMG'):
                ApplicantDocument.objects.filter(pk=bad.pk).update(storage_path='bad')
                with _vision(), _now_on_commit():
                    out = self.run_cmd('--run', '--limit', '10', '--max-cost-usd', '1')
        self.assertIn('error: 1', out)
        self.assertIn(f'error ids: {bad.pk}', out)
        self.assertIn('stored: 1', out)
        self.assertIsNotNone(self.kept(good))
        self.assertNotIn(FAKE_NRIC, ' '.join(logs.output) + out)

    def test_reason_codes_for_a_failed_fetch_a_failed_read_and_no_text(self):
        d = self.doc()
        out, _, seam, _ = self._run('--limit', '10', '--max-cost-usd', '1', fetch=None)
        seam.assert_not_called()
        self.assertIn(f'fetch_failed ids: {d.pk}', out)
        out, _, _, _ = self._run('--limit', '10', '--max-cost-usd', '1', text='', error='Bad image data.')
        self.assertIn(f'read_failed ids: {d.pk}', out)
        out, _, _, _ = self._run('--limit', '10', '--max-cost-usd', '1', text='  ')
        self.assertIn(f'no_text ids: {d.pk}', out)
        self.assertIsNone(self.kept(d))

    def test_it_stops_on_five_vision_service_errors_in_a_row(self):
        for _ in range(cmd.FAIL_FAST + 2):
            self.doc()
        out, fetch, _, _ = self._run('--limit', '50', '--max-cost-usd', '1', text='', error='403 made up denied')
        self.assertEqual(fetch.call_count, cmd.FAIL_FAST)
        self.assertIn('STOPPED: 5 reads in a row failed with a Vision service error', out)
        self.assertIn(f'service_error: {cmd.FAIL_FAST}', out)
        self.assertIn('not reached: 2', out)

    def test_bad_files_never_stop_it_even_at_the_start(self):
        docs = [self.doc() for _ in range(cmd.FAIL_FAST + 2)]
        out, fetch, _, _ = self._run('--limit', '50', '--max-cost-usd', '1', text='', error='Bad image data.')
        self.assertEqual(fetch.call_count, len(docs))
        self.assertNotIn('STOPPED', out)
        self.assertIn(f'read_failed: {len(docs)}', out)
        self.assertIn('not reached: 0', out)

    def test_a_good_read_between_service_errors_resets_the_streak(self):
        docs = [self.doc() for _ in range(2 * cmd.FAIL_FAST)]
        good = docs[cmd.FAIL_FAST - 1]
        ApplicantDocument.objects.filter(pk=good.pk).update(storage_path='good')

        def seam(image):
            ok = image == b'GOOD'
            return {'text': CARD_TEXT if ok else '', 'words': [], 'error': None if ok else '429 made up quota'}
        with mock.patch(V + '_fetch_image_bytes', side_effect=lambda p: b'GOOD' if p == 'good' else b'IMG'), \
                mock.patch(V + '_vision_document_text', side_effect=seam), _now_on_commit():
            out = self.run_cmd('--run', '--limit', '50', '--max-cost-usd', '1')
        # 4 service errors, 1 good read (reset), then 5 more errors: the stop falls on the 10th, not the 5th
        self.assertIn('STOPPED: 5 reads in a row', out)
        self.assertIn('stored: 1', out)
        self.assertIn(f'service_error: {2 * cmd.FAIL_FAST - 1}', out)
        self.assertIn('not reached: 0', out)

    def _run_files(self, *files):
        """One capture of ``files`` in order: 'busy' (the renderer had no room), 'down' (Vision fails) or 'good'."""
        for f in files:
            self.doc(storage_path=f, content_type='application/pdf' if f == 'busy' else 'image/jpeg')

        def page(data, reason_out=None):
            reason_out.append('pdf_render_busy')

        def seam(image):
            down = image == b'down'
            return {'text': '' if down else CARD_TEXT, 'words': [], 'error': '429 made up quota' if down else None}
        with mock.patch(V + '_fetch_image_bytes', side_effect=lambda p: b'%PDF-1.7' if p == 'busy' else p.encode()), \
                mock.patch(V + '_pdf_first_page_png', side_effect=page) as drawn, \
                mock.patch(V + '_vision_document_text', side_effect=seam), _now_on_commit():
            return self.run_cmd('--run', '--limit', '50', '--max-cost-usd', '1'), drawn.call_count

    def test_a_busy_renderer_never_stops_it_and_each_file_is_tried_once(self):
        n = cmd.FAIL_FAST + 2
        out, drawn = self._run_files(*['busy'] * n, 'good')
        self.assertNotIn('STOPPED', out)
        for line in (f'render_busy: {n}\n', 'service_error: 0\n', 'stored: 1\n', 'not reached: 0\n'):
            self.assertIn(line, out)
        self.assertEqual(drawn, n)
        self.assertEqual(len(cmd.parent_ic_capture_ids()), n)      # the next run tries them again

    def test_a_busy_renderer_does_not_hide_a_vision_outage(self):
        out, _ = self._run_files(*['down'] * (cmd.FAIL_FAST - 1), 'busy', 'down', 'good')
        self.assertIn('STOPPED: 5 reads in a row', out)
        self.assertIn('not reached: 1', out)

    def test_it_stops_on_five_failed_fetches_in_a_row(self):
        for _ in range(cmd.FAIL_FAST + 2):
            self.doc()
        out, fetch, seam, _ = self._run('--limit', '50', '--max-cost-usd', '1', fetch=None)
        self.assertEqual(fetch.call_count, cmd.FAIL_FAST)
        seam.assert_not_called()
        self.assertIn('STOPPED: 5 fetches in a row failed', out)
        self.assertIn('not reached: 2', out)

    def test_a_good_fetch_resets_the_fetch_streak(self):
        docs = [self.doc() for _ in range(cmd.FAIL_FAST + 3)]
        ApplicantDocument.objects.filter(pk=docs[cmd.FAIL_FAST - 1].pk).update(storage_path='good')
        with mock.patch(V + '_fetch_image_bytes', side_effect=lambda p: b'IMG' if p == 'good' else None), \
                _vision(), _now_on_commit():
            out = self.run_cmd('--run', '--limit', '50', '--max-cost-usd', '1')
        self.assertNotIn('STOPPED', out)   # 4 failed, 1 good, then only 3 more failed
        self.assertIn(f'fetch_failed: {len(docs) - 1}', out)


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=False)
class TestTheFailedSaveStop(_CommandBase):
    """A broken private store (``ocr_keep.keep`` never raises) turns every billed read into write_failed or
    error: 5 in a row stop the run, so it cannot spend the whole cap and keep nothing."""
    STOP_LINE = 'capture_parent_ic_text: done - STOPPED: 5 saves in a row failed (check the private text store)'

    def _run_with_broken_store(self, keep_effect):
        def seam(image):
            ok = image != b'BAD'
            return {'text': CARD_TEXT if ok else '', 'words': [], 'error': None if ok else 'Bad image data.'}
        with mock.patch(V + '_fetch_image_bytes', side_effect=lambda p: b'BAD' if p == 'bad' else b'IMG') as f, \
                mock.patch(V + '_vision_document_text', side_effect=seam), \
                mock.patch.object(ocr_keep, 'keep', side_effect=keep_effect), _now_on_commit(), \
                self.assertLogs('apps.scholarship.management.commands.capture_parent_ic_text', 'INFO') as logs:
            out = self.run_cmd('--run', '--limit', '50', '--max-cost-usd', '1')
        return out, f, ' '.join(logs.output)

    def test_it_stops_after_five_failed_saves_in_a_row(self):
        for _ in range(cmd.FAIL_FAST + 2):
            self.doc()
        calls = []

        def broken(doc, text, **kw):   # nothing kept; every other call raises, so error counts as well
            calls.append(doc.pk)
            if len(calls) % 2 == 0:
                raise RuntimeError('made up store failure')
        out, fetch, _ = self._run_with_broken_store(broken)
        self.assertEqual(fetch.call_count, cmd.FAIL_FAST)
        self.assertIn(self.STOP_LINE, out)
        self.assertIn('write_failed: 3', out)
        self.assertIn('error: 2', out)
        self.assertIn('not reached: 2', out)
        self.assertFalse(ApplicantDocumentOcrText.objects.exists())

    def test_a_stored_doc_resets_the_count_and_a_bad_file_neither_counts_nor_resets(self):
        docs = [self.doc() for _ in range(2 * cmd.FAIL_FAST + 1)]
        good, bad = docs[cmd.FAIL_FAST - 1], docs[cmd.FAIL_FAST + 1]
        ApplicantDocument.objects.filter(pk=bad.pk).update(storage_path='bad')
        real = ocr_keep.keep
        out, fetch, _ = self._run_with_broken_store(
            lambda doc, text, **kw: real(doc, text, **kw) if doc.pk == good.pk else None)
        # 4 failed, 1 stored (reset), 1 failed, 1 bad file (no change), 4 failed: the stop falls on the 11th
        self.assertEqual(fetch.call_count, len(docs))
        self.assertIn(self.STOP_LINE, out)
        self.assertIn('stored: 1', out)
        self.assertIn('read_failed: 1', out)
        self.assertIn(f'write_failed: {2 * cmd.FAIL_FAST - 1}', out)
        self.assertIn('not reached: 0', out)
        self.assertIsNotNone(self.kept(good))

    def test_the_stop_line_has_counts_only(self):
        docs = [self.doc() for _ in range(cmd.FAIL_FAST)]
        out, _, logged = self._run_with_broken_store(lambda doc, text, **kw: None)
        stop = [ln for ln in out.splitlines() if 'STOPPED' in ln]
        self.assertEqual(stop, [self.STOP_LINE])
        self.assertEqual(re.findall(r'\d+', stop[0]), [str(cmd.FAIL_FAST)])   # the count, never an id
        self.assertIn(f'write_failed ids: {", ".join(str(d.pk) for d in docs)}', out)   # ids only in their list
        for private in (FAKE_NRIC, FAKE_NAME, 'KAD PENGENALAN', 'blob'):
            self.assertNotIn(private, out + logged)


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=False)
class TestProgressAndMetering(_CommandBase):
    def test_a_progress_line_every_50_documents_with_counts_only(self):
        for _ in range(cmd.PROGRESS_EVERY * 2 + 3):
            self.doc()
        with mock.patch(V + '_fetch_image_bytes', return_value=b'IMG'), _vision(), _now_on_commit(), \
                self.assertLogs('apps.scholarship.management.commands.capture_parent_ic_text', 'INFO') as logs:
            out = self.run_cmd('--run', '--limit', '200', '--max-cost-usd', '1')
        lines = [ln for ln in out.splitlines() if 'progress' in ln]
        self.assertEqual(lines, [f'capture_parent_ic_text: progress {n} of 103: stored {n}; units {n}'
                                 for n in (50, 100)])
        logged = ' '.join(logs.output)
        self.assertIn('progress 50 of 103', logged)
        self.assertIn('progress 100 of 103', logged)
        for private in (FAKE_NRIC, FAKE_NAME, 'KAD PENGENALAN', 'blob'):
            self.assertNotIn(private, out + logged)

    def test_the_meter_row_is_a_platform_row(self):
        """The real meter write (``usage.record_usage`` inside the Vision seam) runs; only the Google
        client below it is a stand-in, so nothing reaches the network."""
        from apps.scholarship import usage
        from apps.scholarship.models import UsageEvent
        doc = self.doc()
        self.assertIsNotNone(self.app.owning_organisation_id)   # the row would have had an org to inherit
        resp = mock.MagicMock()
        resp.error.message = ''
        resp.full_text_annotation.text = CARD_TEXT
        resp.text_annotations = []
        with mock.patch(V + '_fetch_image_bytes', return_value=b'IMG'), \
                mock.patch('google.cloud.vision.ImageAnnotatorClient') as client, _now_on_commit():
            client.return_value.document_text_detection.return_value = resp
            self.run_cmd('--run', '--limit', '5', '--max-cost-usd', '1')
        client.return_value.document_text_detection.assert_called_once()
        row = UsageEvent.objects.get()
        self.assertEqual((row.service, row.source), (usage.VISION_OCR, 'ocr15_parent_ic_capture'))
        self.assertIsNone(row.organisation_id)
        self.assertIsNone(row.application_id)
        self.assertEqual(self.kept(doc).reader, 'capture_parent_ic_text')
        month = timezone.localtime(row.created_at).strftime('%Y-%m')
        org_view = usage.monthly_usage(month, restrict_org_id=self.app.owning_organisation_id)
        self.assertEqual(org_view['organisations'][0]['totals']['events'], 0)   # the tenant sees none of it
