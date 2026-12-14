"""Audit fix sprint 1: an IC our PDF renderer was too busy to open is checked for a SAMPLE / CONTOH stamp once it opens.

The upload's sample check had no picture to look at. The late read asks the same question before the file may take
anybody's slot. The model is mocked throughout. Made-up files and people only.
"""
from unittest import mock

from django.test import override_settings

from apps.scholarship import upload_read
from apps.scholarship.genuineness import sample_stamp
from apps.scholarship.pdf_render_reason import PDF_GATE_REFUSED, PDF_PASSWORD, PDF_RENDER_BUSY
from apps.scholarship.read_errors import ic_busy_read_owed
from apps.scholarship.reextract import reextract_document
from apps.scholarship.resolution import doc_match_verdict
from apps.scholarship.tests.test_ic_busy_income import KINDS
from apps.scholarship.tests.test_ic_busy_promotion import BUSY, _Slot
from apps.scholarship.tests.test_ic_render_codes import GOOGLE, V
from apps.scholarship.tests.test_ocr15_parent_ic_text import _vision

GOOGLE_DOWN = {'page': b'PNG', 'text': '', 'error': GOOGLE}


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)
class ASampleThatWasBusy(_Slot):
    def setUp(self):
        super().setUp()
        self.is_sample = None                       # the model has no answer until a test gives it one
        for target, name, kw in (
                (sample_stamp, '_ask_model', {'side_effect': lambda *a, **k: self.is_sample}),
                (upload_read, '_check_sample', {'wraps': upload_read._check_sample})):
            patcher = mock.patch.object(target, name, **kw)
            setattr(self, name.strip('_'), patcher.start())
            self.addCleanup(patcher.stop)
        score = mock.patch(V + 'ic_genuineness', side_effect=lambda *a, **k: {'status': 'genuine', 'reason': 'ok'})
        score.start()
        self.addCleanup(score.stop)

    def _opens_as(self, is_sample):
        """From here on the model answers, and only the late read's calls are counted."""
        self.is_sample = is_sample
        self.ask_model.reset_mock()
        self.check_sample.reset_mock()

    def _counts(self):
        return self.check_sample.call_count, self.ask_model.call_count

    def _flagged(self, doc):
        doc.refresh_from_db()
        return sample_stamp.is_sample_flagged(doc)

    def test_a_kept_out_sample_is_flagged_and_stays_out(self):
        for kind in KINDS:
            with self.subTest(kind):
                self.is_sample = None
                app, good, busy = self._kept_out(kind, asked=True)
                before = self._questions(app)
                self._opens_as(True)
                self._sweep(**self._good(kind))
                self.assertTrue(self._flagged(busy))
                self.assertEqual(busy.vision_fields['authenticity']['status'], 'not_' + kind)
                self.assertEqual(doc_match_verdict(busy), 'mismatch')
                self.assertEqual((self._live(app, kind), busy.superseded_by_id), ([good.pk], good.pk))
                self.assertEqual(self._questions(app), before)
                self.assertEqual((self._counts(), self._picked()), ((1, 1), []))

    def test_the_upload_treats_the_same_sample_the_same_way(self):
        for kind in KINDS:
            with self.subTest(kind):
                self.is_sample = None
                app = self._app()
                good = self._upload(app, kind, **self._good(kind))
                self._opens_as(True)
                new = self._upload(app, kind, **self._good(kind))
                self.assertTrue(self._flagged(new))
                self.assertEqual((self._live(app, kind), self._counts()), ([good.pk], (1, 1)))

    def test_a_live_sample_is_flagged_and_answers_nothing(self):
        for kind in KINDS:
            with self.subTest(kind):
                self.is_sample = None
                app = self._app()
                ask = self._ask(app, kind)
                busy = self._upload(app, kind, request_code='officer_1', **BUSY)
                self._opens_as(True)
                self._sweep(**self._good(kind))
                self.assertTrue(self._flagged(busy))
                self.assertEqual((self._live(app, kind), self._counts()), ([busy.pk], (1, 1)))
                ask.refresh_from_db()
                self.assertEqual(ask.status, 'open')        # flagged BEFORE the questions were looked at

    def test_a_genuine_card_still_takes_the_slot(self):
        for kind in KINDS:
            with self.subTest(kind):
                self.is_sample = None
                app, _good, busy = self._kept_out(kind)
                self._opens_as(False)
                self._sweep(**self._good(kind))
                self.assertFalse(self._flagged(busy))
                self.assertEqual(busy.vision_fields['sample_check_version'], sample_stamp.SAMPLE_CHECK_VERSION)
                self.assertEqual((self._live(app, kind), self._counts()), ([busy.pk], (1, 1)))

    def test_it_runs_when_google_failed_on_the_opened_file(self):
        for kind in KINDS:
            for live in (True, False):
                with self.subTest(kind=kind, live=live):
                    self.is_sample = None
                    busy = self._upload(self._app(), kind, **BUSY) if live else self._kept_out(kind)[2]
                    self._opens_as(True)
                    self._reread(busy, **GOOGLE_DOWN)
                    self.assertTrue(self._flagged(busy))
                    self.assertEqual((busy.vision_error, self._counts()), (GOOGLE, (1, 1)))

    def test_it_does_not_run_on_a_file_that_did_not_open(self):
        for code in (PDF_RENDER_BUSY, PDF_GATE_REFUSED, PDF_PASSWORD):
            with self.subTest(code):
                self.is_sample = None
                busy = self._kept_out()[2]
                self._opens_as(True)
                self._reread(busy, code)
                self.assertFalse(self._flagged(busy))
                self.assertEqual((busy.vision_error, self._counts()), (code, (0, 0)))

    def test_it_does_not_run_on_a_file_that_was_never_busy(self):
        for how in (self._good('parent_ic'), GOOGLE_DOWN):
            with self.subTest(sorted(how)):
                self.is_sample = None
                doc = self._upload(self._app(), 'parent_ic', **how)
                self._opens_as(True)
                self._reread(doc, **self._good('parent_ic'))
                self.assertEqual(self._counts(), (0, 0))

    def test_an_officers_rerun_of_a_busy_card_runs_it_once(self):
        busy = self._upload(self._app(), 'parent_ic', **BUSY)
        self._opens_as(True)
        good = self._good('parent_ic')
        with mock.patch(V + '_fetch_image_bytes', return_value=b'%PDF-1.7'), \
                mock.patch(V + '_pdf_first_page_png', return_value=good['page']), _vision(text=good['text']):
            reextract_document(busy)
        self.assertEqual((self._flagged(busy), self._counts()), (True, (1, 1)))

    def test_an_upload_read_that_starts_again_runs_it_once(self):
        """The upload's first read stored "busy" and was then killed. The queue reads it again and checks it itself."""
        busy = self._upload(self._app(), 'parent_ic', **BUSY)
        type(busy).objects.filter(pk=busy.pk).update(read_state=upload_read.PENDING, read_claimed_at=None)
        self._opens_as(True)
        good = self._good('parent_ic')
        with mock.patch(V + '_fetch_image_bytes', return_value=b'%PDF-1.7'), \
                mock.patch(V + '_pdf_first_page_png', return_value=good['page']), _vision(text=good['text']):
            self.assertEqual(upload_read.run_read(busy.pk)[0], 'done')
        self.assertEqual((self._flagged(busy), self._counts()), (True, (1, 1)))

    def test_a_check_that_fails_never_breaks_the_read(self):
        for kind in KINDS:
            with self.subTest(kind):
                self.is_sample = None
                app, _good, busy = self._kept_out(kind)
                with mock.patch.object(upload_read, '_check_sample', side_effect=RuntimeError('made up')) as check, \
                        self.assertLogs('apps.scholarship.vision', 'ERROR') as logs:
                    self._sweep(**self._good(kind))
                check.assert_called_once()
                self.assertIn('sample check', ' '.join(logs.output))
                busy.refresh_from_db()
                self.assertTrue(busy.vision_name)
                self.assertFalse(ic_busy_read_owed(busy))
                self.assertEqual(self._live(app, kind), [busy.pk])
