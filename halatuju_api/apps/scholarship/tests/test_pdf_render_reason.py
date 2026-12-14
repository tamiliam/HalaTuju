"""Audit fix sprint 1, part 1.1a: a PDF page that cannot be drawn says why, as a closed code (`pdf_render_reason`).

The answer itself (None) and the stored "Bad image data." do not change. Made-up PDFs only; pdfium's real child runs
wherever the file reaches it.
"""
import io
import os
import tempfile
from unittest import mock

import pypdf
from django.test import SimpleTestCase, override_settings

from apps.scholarship import pdf_pages, pdf_render_copy, pdfium_run, vision
from apps.scholarship.pdf_render_reason import (CODES, NO_COPY, PDF_GATE_REFUSED, PDF_PASSWORD, PDF_RENDER_BUSY,
                                                refusal_code)
from apps.scholarship.tests import _pdf_generations as gen
from apps.scholarship.tests.test_ocr15_parent_ic_text import _Base

PNG = b'\x89PNG'
V = 'apps.scholarship.vision.'


def _good(text=gen.LIGHT) -> bytes:
    return gen._base(gen.GenDoc(), gen.page()).obj(5, 0, gen.gen_stream(text)).table(gen.ents(1, 2, 3, 5)).bytes()


def _locked(user='rahsia', owner='pemilik') -> bytes:
    writer, out = pypdf.PdfWriter(clone_from=io.BytesIO(_good())), io.BytesIO()
    writer.encrypt(user, owner, algorithm='RC4-128')
    writer.write(out)
    return out.getvalue()


def _case_1225() -> bytes:
    """A genuine-looking page whose cross-reference stream holds a row of an unknown type: pypdf misreads the rows
    after it, so a number is looked up where its header is not."""
    d = gen._base(gen.GenDoc(), gen.page()).obj(5, 0, gen.gen_stream(gen.LIGHT))
    return d.xstm(9, gen.ents(1, 2, 3, 5) + [(7, 'u', 0, None)]).bytes()


def _corrupt() -> dict:
    good = _good()
    return {'cut in half': good[:len(good) // 2], 'end missing': good[:-30], 'not a PDF inside': b'%PDF-1.4\n' + b'x' * 99,
            'no catalogue': good.replace(b'/Root', b'/Rxxt')}


def _drawn(data: bytes) -> tuple:
    why = []
    return pdf_pages.pdf_first_page_png(data, why), why


class _Fresh(SimpleTestCase):
    def setUp(self):
        pdf_pages._layer_memo_clear()                # the child-answer memo and the budgets too
        self.addCleanup(pdf_pages._layer_memo_clear)


class OneCodeEach(_Fresh):
    def test_a_good_pdf_renders_with_no_code(self):
        png, why = _drawn(_good())
        self.assertTrue(png.startswith(PNG))
        self.assertEqual(why, [])

    def test_a_password_pdf(self):
        self.assertEqual(_drawn(_locked()), (None, [PDF_PASSWORD]))

    def test_a_pdf_that_opens_without_its_owner_password_renders(self):
        png, why = _drawn(_locked(user=''))
        self.assertTrue(png.startswith(PNG))
        self.assertEqual(why, [])

    def test_the_case_1225_shape_is_the_gate(self):
        with self.assertLogs('apps.scholarship.pdf_pages', 'WARNING') as logs:
            self.assertEqual(_drawn(_case_1225()), (None, [PDF_GATE_REFUSED]))
        # the raw reason stays in the server log
        self.assertIn('OverBudget: object 9 was read from bytes that are not its header', '\n'.join(logs.output))

    def test_a_page_past_a_cost_cap_is_the_gate(self):
        self.assertEqual(_drawn(_good(gen.HEAVY)), (None, [PDF_GATE_REFUSED]))

    def test_a_corrupt_pdf_gives_no_code(self):
        for name, data in _corrupt().items():
            with self.subTest(name):
                self.assertEqual(_drawn(data), (None, []))

    def test_the_same_answers_without_the_list(self):
        self.assertTrue(pdf_pages.pdf_first_page_png(_good()).startswith(PNG))
        for data in (_locked(), _case_1225(), *_corrupt().values()):
            self.assertIsNone(pdf_pages.pdf_first_page_png(data))


class OurRendererBusy(_Fresh):
    def test_no_free_slot(self):
        slots = pdfium_run.threading.BoundedSemaphore(1)
        slots.acquire()
        with mock.patch.object(pdfium_run, '_SLOTS', slots), mock.patch.object(pdfium_run, 'DOC_WAIT_S', 0.05):
            self.assertEqual(_drawn(_good()), (None, [PDF_RENDER_BUSY]))
            # a file saved again needs pdfium's copy first: our busy renderer, not the gate, stopped it
            self.assertEqual(_drawn(gen.incremental()), (None, [PDF_RENDER_BUSY]))
        self.assertEqual(_drawn(_good())[1], [])             # not remembered against the document

    def test_the_child_cannot_start(self):
        with mock.patch.object(pdfium_run.subprocess, 'Popen', side_effect=OSError):
            self.assertEqual(_drawn(_good()), (None, [PDF_RENDER_BUSY]))

    def test_out_of_time_now_and_when_asked_again(self):
        with mock.patch.object(pdfium_run, '_run_child', side_effect=pdfium_run._TimedOut) as run:
            self.assertEqual(_drawn(_good()), (None, [PDF_RENDER_BUSY]))
            self.assertEqual(_drawn(_good()), (None, [PDF_RENDER_BUSY]))
        self.assertEqual(run.call_count, 1)

    def test_the_time_budget_is_spent(self):
        with mock.patch.object(pdfium_run, 'DOC_BUDGET_S', 0.0):
            self.assertEqual(_drawn(_good()), (None, [PDF_RENDER_BUSY]))


class EitherKindGivesNoCode(_Fresh):
    def _child(self, returncode):
        real = pdfium_run.subprocess.Popen

        class Popen(real):                                   # Windows has no signals: the exit code stands in
            def wait(self, timeout=None):
                super().wait(timeout)
                self.returncode = returncode
                return returncode
        with mock.patch.object(pdfium_run.subprocess, 'Popen', Popen):
            return _drawn(_good())

    def test_how_the_child_ended(self):
        for returncode, codes in ((-9, [PDF_RENDER_BUSY]),   # SIGKILL: the instance, never a crash on the file
                                  (-11, []), (-5, []),       # a crash: the file or our memory cap
                                  (1, []), (pdfium_run.pdfium_worker.OUT_OF_MEMORY, [])):
            with self.subTest(returncode):
                pdf_pages._layer_memo_clear()
                self.assertEqual(self._child(returncode), (None, codes))

    def test_a_failure_that_is_remembered_stays_without_a_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'worker.py')
            with open(path, 'w') as fh:
                fh.write('import sys\nsys.stdin.buffer.read()\nsys.exit(3)\n')
            with mock.patch.object(pdfium_run, '_WORKER', path):
                self.assertEqual(_drawn(_good()), (None, []))
        self.assertEqual(_drawn(_good()), (None, []))        # from the memo

    def test_no_copy_of_a_file_saved_again(self):
        with mock.patch.object(pdf_render_copy, 'pdfium_copy', return_value=(b'', False)):
            self.assertEqual(_drawn(gen.incremental()), (None, []))

    def test_the_closed_list(self):
        for reason, code in (
                ('OverBudget: object 23 was read from bytes that are not its header', PDF_GATE_REFUSED),
                ('ValueError: a font outside the whitelist', PDF_GATE_REFUSED),
                ("Refused: an image filter outside the whitelist ('/X')", PDF_GATE_REFUSED),
                ('Refused: a page box outside the render bounds', PDF_GATE_REFUSED),
                ('FileNotDecryptedError: File has not been decrypted', PDF_PASSWORD),
                (f'OverBudget: object 5 has two rows {NO_COPY}', None),
                ('Refused: an unterminated string', None), ('ValueError: not a stream', None),
                ("ValueError: could not convert string to float: 'OverBudget: x'", None),
                ('PdfStreamError: Stream has ended unexpectedly', None), ("KeyError: '/Root'", None), ('', None),
                (None, None)):
            with self.subTest(reason):
                self.assertEqual(refusal_code(reason), code)
        self.assertEqual(CODES, ('pdf_password', 'pdf_gate_refused', 'pdf_render_busy'))


class NothingIsShared(_Fresh):
    def test_one_document_after_another(self):
        files = ((_case_1225(), [PDF_GATE_REFUSED]), (_corrupt()['cut in half'], []), (_locked(), [PDF_PASSWORD]),
                 (_good(), []), (_case_1225(), [PDF_GATE_REFUSED]))
        self.assertEqual([_drawn(data)[1] for data, _ in files], [codes for _, codes in files])


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=False)
class TheStoredValueIsUnchanged(_Base):
    def test_an_ic_that_cannot_be_drawn_still_stores_bad_image_data(self):
        for name, data in (('gate', _case_1225()), ('password', _locked()), ('corrupt', _corrupt()['cut in half'])):
            with self.subTest(name):
                doc = self.doc('ic')
                with mock.patch(V + '_fetch_image_bytes', return_value=data), \
                        mock.patch(V + '_vision_document_text') as seam:
                    answer = vision.run_vision_for_document(doc)
                seam.assert_not_called()
                doc.refresh_from_db()
                self.assertEqual((answer['error'], doc.vision_error), ('Bad image data.', 'Bad image data.'))
                self.assertFalse(any(code in str(answer) + str(doc.vision_fields) for code in CODES))

    def test_a_generic_read_still_answers_bad_image_data(self):
        self.assertEqual(vision.extract_text(_case_1225(), 'application/pdf'), {'text': '', 'error': 'Bad image data.'})
