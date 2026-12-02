"""TD-REBUILD-HIDDEN review round 2: the copy's own page count, a failed copy child, the upload's budget, the
`max_copy` cap, and every rules lane reading the copy (L-A: page-1 ink; L-B: the page tree). Crafted PDFs only,
fictional words only. Helpers from `test_rebuild_hidden`."""
import hashlib
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import offer_exact, pdf_ink, pdf_pages, pdf_pdfium_check, pdf_rebuild_text, pdf_rules_pages
from apps.scholarship import pdfium_run
from apps.scholarship.tests._pdf_generations import gen_stream
from apps.scholarship.tests.test_rebuild_hidden import TAIL, _build, _doc, _fresh, _one_page, _read


def _page(contents: bytes) -> bytes:
    return (b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Resources << /Font << /F1 4 0 R >> >> '
            b'/Contents ' + contents + b' >>')


def _clean(pages: int) -> bytes:
    """A clean (not rebuilt) PDF of ``pages`` pages, each with its own plain words: a stand-in for pdfium's copy."""
    objs = _one_page(b'5 0 R')
    objs[5] = gen_stream(b'BT /F1 12 Tf 20 150 Td (COPY PAGE ONE) Tj ET')
    if pages == 2:
        objs[2] = b'<< /Type /Pages /Kids [3 0 R 6 0 R] /Count 2 >>'
        objs[6] = _page(b'7 0 R')
        objs[7] = gen_stream(b'BT /F1 12 Tf 20 150 Td (COPY PAGE TWO) Tj ET')
    return _build(objs, set(), b'')


def _digest(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


class CopyChildTests(SimpleTestCase):
    """L-E: the copy's S-visible read (`pdf_pages._layer_read` with ``copy_of``)."""

    def setUp(self):
        self.upload = _doc(None, 'array', TAIL)             # 1 page, rebuilt, clean: its copy keeps the text

    def test_the_judge_sees_the_copys_own_page_count(self):
        for pages, kept in ((2, False), (1, True)):
            with self.subTest(pages=pages), mock.patch.object(pdf_rebuild_text, 'copy_of', lambda a: _clean(pages)), \
                    mock.patch.object(pdf_pdfium_check, 'judge', wraps=pdf_pdfium_check.judge) as judge:
                _fresh()
                text = pdf_pages.pdf_text_layer(self.upload)
                _fresh()
                drawn = pdf_pages.first_page_drawn(self.upload)
            on_copy = [c for c in judge.call_args_list if c.args[5] == self.upload]
            self.assertTrue(on_copy)
            self.assertTrue(all(c.args[0] == _clean(pages) and c.args[1] == pages for c in on_copy))
            self.assertEqual(('COPY PAGE ONE' in text, drawn), (kept, kept))
            self.assertNotIn('GENUINE', text)               # the copy is what is read, never the upload

    def test_a_failed_copy_child_hides_the_pages(self):
        real = pdfium_run._spawn

        def failing(how):
            def spawn(data, ops, *args, **kwargs):
                if data == self.upload:
                    return real(data, ops, *args, **kwargs)
                if how == 'crash':
                    return None
                raise how
            return spawn
        for name, how in (('crash', 'crash'), ('timeout', pdfium_run._TimedOut()), ('no slot', pdfium_run._Transient())):
            with self.subTest(name), mock.patch.object(pdfium_run, '_spawn', failing(how)):
                self.assertEqual(_read(self.upload), ('', False, ''))

    def test_the_copys_child_is_charged_to_the_upload_once(self):
        _fresh()
        with mock.patch.object(pdfium_run, '_spawn', wraps=pdfium_run._spawn) as spawned:
            self.assertIn('GENUINE', pdf_pages.pdf_text_layer(self.upload))
        copy = pdf_rebuild_text.copy_source(self.upload)
        self.assertTrue(copy.startswith(b'%PDF'))
        self.assertEqual([c.args[0] for c in spawned.call_args_list], [self.upload, copy])   # one child each
        self.assertTrue(all(c.args[2] == _digest(self.upload) for c in spawned.call_args_list))
        self.assertEqual(set(pdfium_run._BUDGET), {_digest(self.upload)})                  # no row for the copy

    def test_a_copy_past_max_copy_is_not_taken_and_hides_the_pages(self):
        with mock.patch.object(pdf_rebuild_text, 'max_copy', lambda size: 10):
            _fresh()
            answer = pdfium_run.ask(self.upload, [pdf_rebuild_text.save_op(self.upload)])[0]
            self.assertEqual((answer['rebuilt'], answer['copy']), (True, None))
            self.assertIsNone(pdf_rebuild_text.copy_source(self.upload))
            self.assertEqual(_read(self.upload), ('', False, ''))
            _fresh()
            self.assertFalse(any(pdf_rules_pages.pdf_rules_page_texts(self.upload, 3)))


LANE = SimpleNamespace(LANE='testlane', ink_targets=lambda fields, layout: ([('phrase', 'GENUINE')], []))


@mock.patch.object(offer_exact, '_lane_module', lambda family: LANE)
class RulesLaneInkReadsTheCopyTests(SimpleTestCase):
    """L-A: `offer_exact._not_inked` reads page-1 ink from pdfium's copy, charged to the upload."""

    def _not_inked(self, image, source):
        with mock.patch.object(pdf_rebuild_text, 'copy_source', lambda data: source), \
                mock.patch.object(pdf_ink, 'page1_ink', return_value={'ink': 1}) as ink, \
                mock.patch.object(pdf_ink, 'ink_missing', return_value=[]):
            got = offer_exact._not_inked({'fields': {}}, image, 'layout', 'testlane')
        return got, ink

    def test_the_copy_is_inked_on_the_uploads_account(self):
        got, ink = self._not_inked(b'%PDF upload', b'%PDF copy')
        self.assertEqual(got, [])
        ink.assert_called_once_with(b'%PDF copy', account=b'%PDF upload')

    def test_no_copy_is_no_ink_answer(self):
        with mock.patch.object(pdf_rebuild_text, 'copy_source', lambda data: None), \
                mock.patch.object(pdf_ink, 'page1_ink') as ink:
            got = offer_exact._not_inked({'fields': {}}, b'%PDF upload', 'layout', 'testlane')
        ink.assert_not_called()
        self.assertEqual(got, ['no_answer'])                # the lane refuses

    def test_not_rebuilt_reads_the_upload_itself(self):
        image = b'%PDF upload'
        got, ink = self._not_inked(image, image)
        self.assertEqual(got, [])
        ink.assert_called_once_with(image)

    def test_a_real_rebuilt_file(self):
        upload = _doc(None, 'array', TAIL)
        _fresh()
        copy = pdf_rebuild_text.copy_source(upload)
        with mock.patch.object(pdf_ink, 'page1_ink', wraps=pdf_ink.page1_ink) as ink, \
                mock.patch.object(pdf_ink, 'ink_missing', return_value=[]):
            self.assertEqual(offer_exact._not_inked({'fields': {}}, upload, 'layout', 'testlane'), [])
        ink.assert_called_once_with(copy, account=upload)
        self.assertEqual(set(pdfium_run._BUDGET), {_digest(upload)})


class RulesLanePageTreeReadsTheCopyTests(SimpleTestCase):
    """L-B: `pdf_rules_pages.pdf_rules_page_texts` refuses when the copy's page tree refuses, or no copy came."""

    def test_the_copys_page_tree_must_pass(self):
        upload = _doc(None, 'array', TAIL)
        bad = _clean(1).replace(b'/Count 1', b'/Count 2')
        real = pdf_rebuild_text.copy_source
        for name, source, kept in (('real copy', real, True), ('bad count', lambda data: bad, False),
                                   ('no copy', lambda data: None, False)):
            with self.subTest(name), mock.patch.object(pdf_rebuild_text, 'copy_source', source):
                _fresh()
                self.assertEqual(any(pdf_rules_pages.pdf_rules_page_texts(upload, 3)), kept)

    def test_not_rebuilt_checks_the_upload_only(self):
        pdf = _doc(None, 'array')
        _fresh()
        with mock.patch.object(pdf_rules_pages, '_tree_refusal', wraps=pdf_rules_pages._tree_refusal) as tree:
            self.assertIn('GENUINE', ''.join(pdf_rules_pages.pdf_rules_page_texts(pdf, 3)))
        self.assertEqual([c.args[0] for c in tree.call_args_list], [pdf])
