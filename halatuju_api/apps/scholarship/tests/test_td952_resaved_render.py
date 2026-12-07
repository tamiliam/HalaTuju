"""TD-952 (owner decision 8 Dec 2026, option A): a PDF refused only for being saved again is DRAWN, never refused.

The render gate keeps Job 1 (a text layer that can differ from what is drawn; every crash and cost guard). Job 2
(refusing a re-saved, incrementally updated or joined file) is replaced: such a file is drawn from pdfium's own
copy, which passes the whole gate first, and its text layer is never read, so no rules lane can lock a value
from it. Synthetic files only (filled rectangles and one invented line of text); the four real re-saved cases are
read in place from $HALATUJU_FIXTURES_ROOT when it is set (unset: nothing is measured), and only ids, counts and
yes/no answers are ever asserted, never a document's text.
"""
import os
import re
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import offer_exact, pdf_ink, pdf_pages, pdf_render_check, pdf_rules_pages, pdfium_run
from apps.scholarship import spm_cert_parse
from apps.scholarship.eval import render_check_corpus
from apps.scholarship.pdf_render_check import AS_IS, COPY, REFUSED, render_route, resaved
from apps.scholarship.tests import _pdf_generations as gen
from apps.scholarship.tests.test_pdf_render_check import HOSTILE

PNG = b'\x89PNG'
ALL = (lambda n: range(min(n, 30)))
#: An invented line, drawn in a standard font (no personal data).
TEXT = b'BT /F1 18 Tf 72 700 Td (UNIVERSITI CONTOH SURAT TAWARAN 2026) Tj ET'
FONT_PAGE = gen.page(b'/Font << /F1 4 0 R >>')
FONT = b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'


def _text_file(update: bool, second: bytes = TEXT) -> bytes:
    """One page drawing ``TEXT``; with ``update`` the same file saved again (an incremental update rewriting
    the page's contents as ``second``, the shape of the corpus's re-saved letters)."""
    d = gen._base(gen.GenDoc(), FONT_PAGE).obj(4, 0, FONT).obj(5, 0, gen.gen_stream(TEXT))
    d.table(gen.ents(1, 2, 3, 4, 5))
    if update:
        d.obj(5, 0, gen.gen_stream(second)).table([(5, 'n', 0, (5, 0))])
    return d.bytes()


def _heavy_update() -> bytes:
    """A light page saved again with a page that fills itself 20,000 times (past the paint cap): the update is
    what pdfium (and the officer's viewer) draws."""
    d = gen._base(gen.GenDoc(), gen.page()).obj(5, 0, gen.gen_stream(gen.LIGHT)).table(gen.ents(1, 2, 3, 5))
    return d.obj(5, 0, gen.gen_stream(gen.HEAVY)).table([(5, 'n', 0, (5, 0))]).bytes()


class TheClosedList(SimpleTestCase):
    """Question 1: Job 2 is a closed list of whole reasons; anything else is Job 1 and stays refused."""

    def test_the_resaved_reasons(self):
        for why in ('OverBudget: object 16 has a cross-reference row that is not its one copy',
                    'OverBudget: object 5 has more than one copy',
                    'OverBudget: object 5 is in use in more than one generation',
                    'OverBudget: object 5 is free in a newer cross-reference row',
                    'OverBudget: a trailer names another document root'):
            with self.subTest(why=why):
                self.assertTrue(resaved(why))

    def test_everything_else_is_job_1(self):
        for why in (None, '', 'OverBudget: a cross-reference row the gate and the renderer may read differently',
                    'OverBudget: object 3 has no cross-reference row',
                    'OverBudget: object 3 has a cross-reference row of an unknown type',
                    'OverBudget: object 5 exists but the gate did not read it',
                    'OverBudget: object 5 was read from bytes that are not its header',
                    'OverBudget: object 5 is not where the cross-reference packs it',
                    'OverBudget: a trailer names an encryption the gate did not read',
                    'OverBudget: an object stream the cross-reference does not name',
                    'OverBudget: an object number the gate and the renderer may read differently',
                    'OverBudget: an object header the gate cannot read',
                    'OverBudget: a name the renderer may read as /Root',
                    "Refused: an image filter outside the whitelist ('/LZWDecode')",
                    'ValueError: object 5 has more than one copy',            # another type: not the identity check
                    'OverBudget: object 5 has more than one copy, and more',  # whole reason only
                    'OverBudget: a page tree past the node cap'):
            with self.subTest(why=why):
                self.assertFalse(resaved(why))

    def test_a_job_1_refusal_asks_pdfium_for_nothing(self):
        for pdf in (HOSTILE['an image filter outside the whitelist'], gen.wrong_generation('contents')):
            with self.subTest(size=len(pdf)), mock.patch.object(pdfium_run, 'ask') as ask:
                route = render_route(pdf, ALL)
                self.assertEqual((route.kind, route.source), (REFUSED, None))
                ask.assert_not_called()
                self.assertIsNone(pdf_pages.pdf_first_page_png(pdf))


class AResavedFileIsDrawn(SimpleTestCase):
    def test_an_incremental_update_is_drawn_from_pdfiums_copy(self):
        pdf = gen.incremental()
        n, why = pdf_render_check.render_refusal(pdf, ALL)
        self.assertTrue(resaved(why))                     # the strict gate still says why
        route = render_route(pdf, ALL)
        self.assertEqual((route.kind, route.count, route.account, route.reason), (COPY, 1, pdf, why))
        self.assertNotEqual(route.source, pdf)
        self.assertEqual(pdf_render_check.render_refusal(route.source, ALL), (1, None))   # the copy passed it all
        self.assertTrue(pdf_pages.pdf_first_page_png(pdf).startswith(PNG))
        self.assertEqual([p[:4] for p in pdf_pages.pdf_page_pngs(pdf, 3)], [PNG])
        self.assertTrue(pdf_pages.pdf_pages_png(pdf).startswith(PNG))

    def test_each_resaved_shape_is_drawn(self):
        for name, pdf in (('generation bump', gen.incremental(bump=True, ref=b'5 1 R')),
                          ('text update', _text_file(True)),
                          ('the update draws more', gen.incremental(first=gen.LIGHT * 3))):
            with self.subTest(name=name):
                self.assertTrue(resaved(pdf_render_check.render_refusal(pdf, ALL)[1]))
                self.assertEqual(render_route(pdf, ALL).kind, COPY)
                self.assertTrue(pdf_pages.pdf_first_page_png(pdf).startswith(PNG))

    def test_the_copys_children_are_charged_to_the_upload(self):
        pdf = gen.incremental()
        with mock.patch.object(pdfium_run, 'ask', wraps=pdfium_run.ask) as ask:
            self.assertIsNotNone(pdf_pages.pdf_first_page_png(pdf))
        renders = [c for c in ask.call_args_list if c.args[1][0]['op'] == 'render']
        self.assertTrue(renders)
        for c in renders:
            self.assertEqual(c.kwargs.get('account'), pdf)
        saves = [c for c in ask.call_args_list if c.args[1][0]['op'] == 'letters']
        self.assertEqual([c.args[0] for c in saves], [pdf])            # the save runs on the upload, its own budget

    def test_no_copy_is_refused(self):
        pdf = gen.incremental()
        with mock.patch.object(pdf_render_check, 'pdfium_copy', return_value=b''):
            route = render_route(pdf, ALL)
            self.assertEqual(route.kind, REFUSED)
            self.assertTrue(route.reason.endswith('(no pdfium copy)'))
            self.assertIsNone(pdf_pages.pdf_first_page_png(pdf))
        with mock.patch.object(pdfium_run, 'ask', return_value=None):      # the child failed or ran out of time
            self.assertEqual(render_route(pdf, ALL).kind, REFUSED)


class TheCrashGuardsHold(SimpleTestCase):
    """Question 2: a Job 2 file cannot dodge a crash or cost guard. The whole gate runs on pdfium's copy, the very
    objects pdfium renders; a page only pdfium would draw is walked there and refused by the same caps."""

    def test_a_heavy_update_is_refused_on_the_copy(self):
        pdf = _heavy_update()
        self.assertTrue(resaved(pdf_render_check.render_refusal(pdf, ALL)[1]))
        route = render_route(pdf, ALL)
        self.assertEqual(route.kind, REFUSED)
        self.assertIn('(pdfium copy: ', route.reason)
        self.assertIsNone(pdf_pages.pdf_first_page_png(pdf))
        self.assertEqual(pdf_pages.pdf_page_pngs(pdf, 3), [])
        self.assertIsNone(pdf_pages.pdf_pages_png(pdf))

    def test_a_page_only_pdfium_draws_is_walked_on_the_copy(self):
        """Review round 3's hides: pypdf (the gate's own reader) reads a LIGHT page, pdfium a HEAVY one. The upload
        is refused for a Job 2 reason, but the copy holds pdfium's heavy page, so the copy is refused by a cap."""
        for name, pdf in (('second page header', gen.high_byte_header()),
                          ('second trailer root', gen.high_byte_trailer(b'/Root'))):
            with self.subTest(name=name):
                self.assertTrue(resaved(pdf_render_check.render_refusal(pdf, ALL)[1]))
                route = render_route(pdf, ALL)
                self.assertEqual(route.kind, REFUSED)
                self.assertIn('(pdfium copy: ', route.reason)
                self.assertIsNone(pdf_pages.pdf_first_page_png(pdf))

    def test_the_copy_runs_the_whole_gate(self):
        pdf, seen = gen.incremental(), []
        real = pdf_render_check.render_refusal

        def spy(data, pick):
            seen.append(data)
            return real(data, pick)
        with mock.patch.object(pdf_render_check, 'render_refusal', spy):
            route = render_route(pdf, ALL)
        self.assertEqual(seen, [pdf, route.source])


class NoTextLayerIsTrusted(SimpleTestCase):
    """Question 3: on the new path every page is hidden; only the picture goes on (the Vision / AI read). No rules
    lane locks from text: no page texts, no layout, no ink, no words."""

    def test_the_control_file_has_a_text_layer(self):
        pdf = _text_file(False)
        self.assertEqual(render_route(pdf, ALL).kind, AS_IS)
        self.assertIn('CONTOH', pdf_pages.pdf_text_layer(pdf))
        self.assertTrue(pdf_pages.first_page_drawn(pdf))

    def test_a_resaved_file_has_none(self):
        for name, pdf in (('text update', _text_file(True)), ('incremental', gen.incremental())):
            with self.subTest(name=name):
                self.assertEqual(render_route(pdf, ALL).kind, COPY)
                self.assertEqual(pdf_pages.pdf_text_layer(pdf), '')
                self.assertFalse(any(pdf_pages.pdf_page_texts(pdf, 30)))
                self.assertFalse(pdf_pages.first_page_drawn(pdf))
                self.assertFalse(any(pdf_rules_pages.pdf_rules_page_texts(pdf, 30)))
                self.assertEqual(pdf_rules_pages.pdf_page1_layout(pdf), '')
                self.assertEqual(pdf_ink.ink_ops(pdf), [])
                self.assertIsNone(pdf_ink.page1_ink(pdf))
                self.assertEqual(offer_exact.pdf_layers(pdf, 'application/pdf'), ('', ''))

    def test_no_rules_lane_reads_it(self):
        pdf = _text_file(True)
        with mock.patch.object(pdf_rules_pages, 'pdf_page1_layout') as layout, \
                mock.patch.object(pdf_rules_pages, 'pdf_rules_page_texts') as texts:
            got = offer_exact.exact_offer_read('UNIVERSITI CONTOH SURAT TAWARAN 2026', image=pdf,
                                               content_type='application/pdf')
        layout.assert_not_called()
        texts.assert_not_called()
        self.assertFalse((got or {}).get('rules_lane'))
        with mock.patch.object(spm_cert_parse, '_pdf_words') as words:
            spm_cert_parse.parse_spm_cert('SIJIL PELAJARAN MALAYSIA', pdf=pdf)
        words.assert_not_called()


_IDS = {'3754': COPY, '7650': COPY, '2803': COPY, '1069': AS_IS}


class TheRealResavedCases(SimpleTestCase):
    """The four genuine files refused before (3 saved again, 1 salary slip written twice, cleared earlier by
    `pdf_doubled_file`), read in place from $HALATUJU_FIXTURES_ROOT. Unset (CI, the deploy gate, the usual suite)
    nothing is measured. Only ids and yes/no answers are asserted; no text is ever shown."""

    def test_each_is_drawn_and_none_gives_text(self):
        root = os.environ.get(render_check_corpus.ROOT_ENV)
        if not root:
            return
        found = {}
        for path in render_check_corpus.pdf_paths(root):
            m = re.search(r'__d(\d+)\.pdf$', os.path.basename(path), re.I)
            if m and m.group(1) in _IDS:
                found.setdefault(m.group(1), path)
        self.assertEqual(sorted(found), sorted(_IDS), 'a named case is missing from the fixtures root')
        for did, path in sorted(found.items()):
            with open(path, 'rb') as f:
                data = f.read()
            with self.subTest(doc=did):
                route = render_route(data, ALL)
                self.assertEqual(route.kind, _IDS[did])
                png = pdf_pages.pdf_first_page_png(data)
                self.assertTrue(png is not None and png.startswith(PNG))
                if route.kind == COPY:
                    self.assertEqual(pdf_pages.pdf_text_layer(data), '')
                    self.assertFalse(any(pdf_pages.pdf_page_texts(data, 30)))
                    self.assertFalse(any(pdf_rules_pages.pdf_rules_page_texts(data, 30)))
