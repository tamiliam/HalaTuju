"""S-visible fix round 8: pdfium runs in a child process (`pdfium_run` -> `pdfium_worker`) with a hard time limit.

A crafted PDF that keeps pdfium busy, a child that crashes, prints garbage or hangs: each ends in the safe answer
(hidden -> the Vision route; no render -> "cannot read"), never the hidden text, within the (shortened) limit.
Real-shaped PDFs read and render exactly as pdfium does in-process. Fictional words only.
"""
import io
import json
import os
import sys
import tempfile
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from apps.scholarship import pdf_pages, pdf_render_check, pdfium_run, pdfium_worker, spm_cert_parse
from apps.scholarship.tests._timing import WALL_BACKSTOP_S, wall_backstop
from apps.scholarship.tests.test_ocr_visible import DRAWN, SPM_TEXT, _pdf, _show
from apps.scholarship.tests.test_ocr_visible_paths import _doc
from apps.scholarship.tests.test_ocr_visible_round6 import BOMB_GLYPH, _flate

TEXT = _show(SPM_TEXT)
SHORT = 1.0          # a short time limit, for the backstop tests
LARGE = 60.0         # fix round 11: the crafted files are refused by the pre-filter, never by the clock, so a
#                      generous limit gives the same answer on a fast machine and a slow one


def _fresh():
    pdf_pages._layer_memo_clear()            # clears the child-answer memo too


def roomy_budget(cls):
    """TD-703 / TD-941: a test class whose REAL children render one document several times (one test asks the same
    bytes three or four questions) gets limits no loaded machine spends. The per-document budget (20 s) is
    production's cap, and under `-n auto` a busy machine spent it inside one test, so a later question got the
    scraps ("pdfium child killed after 0.7 s"). `_fresh` already clears the budget between tests; this is for
    the questions inside one."""
    return patch.object(pdfium_run, 'DOC_BUDGET_S', LARGE)(patch.object(pdfium_run, 'TIMEOUT_S', LARGE)(cls))


def _assert_killed_at_the_limit(test, pdf):
    """TD-693: a child killed at the FULL time limit marks the document for good (`_SPENT`): the outcome pinned,
    where an elapsed-time limit failed on slow machines. A child that finished, or one stopped any other way,
    never marks it."""
    test.assertIn(pdfium_run.hashlib.sha256(pdf).digest(), pdfium_run._SPENT)


def _annotation(fills):
    """Round 8 finding 1: a square annotation whose appearance stream fills the page ``fills`` times."""
    return _doc(TEXT, {6: b'<< /Type /Annot /Subtype /Square /Rect [0 0 300 200] /AP << /N 7 0 R >> >>',
                       7: _flate(b'<< /Type /XObject /Subtype /Form /BBox [0 0 300 200]', b'0 0 300 200 re f ' * fills)},
                page_res=b'/Resources << /Font << /F1 3 0 R >> >> /Annots [6 0 R]', filtered=True)


def _huge_text(chars):
    """Finding 2: Helvetica at 3000 pt, -2166 Tc, render mode 2, three runs of ``chars`` '@'."""
    run = b'BT /F1 3000 Tf -2166 Tc 2 Tr 0 0 Td (' + b'@' * chars + b') Tj ET '
    return _doc(run * 3 + TEXT, filtered=True)


def _clips(count):
    """Finding 3, nested: ``count`` triangle clips, each filling a 1 x 1 square inside all the clips before it
    (under the render check's caps; 10,500 of them ran past 25 s; side by side, 10,500 took 2 s here)."""
    return _doc(b'q 0 0 m 300 0 l 150 200 l h W n 0 0 1 1 re f ' * count + b'Q ' * count + TEXT, filtered=True)


def _type3_spaces(glyphs):
    """Finding 4: a Type3 font mapping every code to a /space glyph of 2.8 MB (pypdf's text is blank)."""
    procs = b' '.join(b'/space%d %d 0 R' % (i, 7 + i) for i in range(glyphs))
    diff = b' '.join(b'%d /space%d' % (c, c) for c in range(glyphs))
    font = (b'<< /Type /Font /Subtype /Type3 /FontBBox [0 0 1000 1000] /FontMatrix [0.001 0 0 0.001 0 0] '
            b'/CharProcs << ' + procs + b' >> /Encoding << /Type /Encoding /Differences [' + diff + b'] >> '
            b'/FirstChar 0 /LastChar %d /Widths [' % (glyphs - 1) + b'500 ' * glyphs + b'] >>')
    glyph = _flate(b'<<', BOMB_GLYPH)
    shown = b'BT /T3 12 Tf 20 100 Td <' + b''.join(b'%02x' % c for c in range(glyphs)) + b'> Tj ET'
    return _doc(shown, {6: font, **{7 + i: glyph for i in range(glyphs)}},
                page_res=b'/Resources << /Font << /F1 3 0 R /T3 6 0 R >> >>', filtered=True)


@patch.object(pdfium_run, 'TIMEOUT_S', LARGE)
class TheFourCraftedFiles(SimpleTestCase):
    """Fix round 11: each crafted file is refused by `pdf_render_check` before any child is spawned, so the answer
    does not depend on how fast the machine renders (Cloud Build's Linux runner rendered the huge text inside the
    1 s limit these tests once relied on). The time limit stays the backstop: the last test."""

    def setUp(self):
        _fresh()

    def _no_render(self, pdf, why):
        self.assertIn(why, pdf_render_check.render_refusal(pdf, lambda n: [0])[1])
        with wall_backstop(self), patch.object(pdfium_run, '_spawn', wraps=pdfium_run._spawn) as spawned:
            self.assertIsNone(pdf_pages.pdf_first_page_png(pdf))
            self.assertEqual(pdf_pages.pdf_page_pngs(pdf, 1), [])
            self.assertIsNone(pdf_pages.pdf_pages_png(pdf))
        self.assertEqual(spawned.call_count, 0)                    # the pre-filter refused it: no child at all

    def test_an_annotation_appearance_stream(self):
        self._no_render(_annotation(40_000), 'paint_px cap')       # its appearance is charged like a form

    def test_huge_spaced_text(self):
        self._no_render(_huge_text(6_000), 'size cap')

    def test_clip_paths(self):
        self._no_render(_clips(2_000), 'clipping paths nested')

    def test_type3_glyphs_behind_blank_text_are_load_checked(self):
        pdf = _type3_spaces(120)
        with wall_backstop(self), patch.object(pdfium_run, '_spawn', wraps=pdfium_run._spawn) as spawned:
            self.assertFalse(pdf_pages.first_page_drawn(pdf))    # the load check now judges a blank-text page
            self.assertIsNone(spm_cert_parse.parse_spm_cert('', pdf=pdf))
            self.assertIsNone(pdf_pages.pdf_first_page_png(pdf))
        self.assertEqual(spawned.call_count, 0)                    # the pre-filter refused it: no child at all

    def test_past_the_pre_filter_the_time_limit_is_the_backstop(self):
        """Each crafted file asked of a child directly (no pre-filter): a stand-in worker that never answers is
        killed at the limit, whatever the machine's speed."""
        with tempfile.TemporaryDirectory() as tmp:
            hang = _script(tmp, 'time.sleep(60)')
            for pdf in (_annotation(40_000), _huge_text(6_000), _clips(2_000), _type3_spaces(120)):
                _fresh()
                with patch.object(pdfium_run, '_WORKER', hang), patch.object(pdfium_run, 'TIMEOUT_S', 0.5):
                    with wall_backstop(self):
                        self.assertIsNone(pdfium_run.ask(pdf, [{'op': 'words'}]))
                    _assert_killed_at_the_limit(self, pdf)


class AChildThatFails(SimpleTestCase):
    """A stand-in worker script: each failure is the safe answer for every caller."""

    def setUp(self):
        _fresh()
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(_fresh)

    def _worker(self, body):
        path = os.path.join(self.dir.name, 'worker.py')
        with open(path, 'w') as fh:
            fh.write('import sys, time\n' + body + '\n')
        return patch.object(pdfium_run, '_WORKER', path)

    def _all_safe(self):
        self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))
        _fresh()
        self.assertEqual(pdf_pages.pdf_text_layer(DRAWN), '')            # hidden: never the text
        self.assertFalse(pdf_pages.first_page_drawn(DRAWN))
        self.assertIsNone(pdf_pages.pdf_first_page_png(DRAWN))
        self.assertEqual(pdf_pages.pdf_page_pngs(DRAWN, 3), [])
        self.assertEqual(pdf_pages.pdf_page_count(DRAWN), 0)
        self.assertIsNone(pdf_pages.pdf_pages_png(DRAWN))
        self.assertIsNone(spm_cert_parse._pdf_words(DRAWN))

    def test_a_crash(self):
        with self._worker('sys.exit(3)'):
            self._all_safe()

    def test_garbage_on_stdout(self):
        with self._worker('sys.stdout.write("not a header\\n%PNG garbage"); sys.exit(0)'):
            self._all_safe()

    def test_a_header_that_does_not_match_the_bytes(self):
        with self._worker('sys.stdin.buffer.read(); '
                          'sys.stdout.write(\'{"results": [{"count": 1}], "blobs": [99]}\\n\'); sys.exit(0)'):
            self._all_safe()

    def test_a_child_that_hangs_is_killed(self):
        with self._worker('time.sleep(60)'), patch.object(pdfium_run, 'TIMEOUT_S', 0.5):
            with wall_backstop(self):
                self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))
            _assert_killed_at_the_limit(self, DRAWN)

    def test_after_a_timeout_the_same_upload_spawns_nothing(self):
        with self._worker('time.sleep(60)'), patch.object(pdfium_run, 'TIMEOUT_S', 0.5), \
                patch.object(pdfium_run, '_spawn', wraps=pdfium_run._spawn) as spawned:
            self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))
            _assert_killed_at_the_limit(self, DRAWN)
            with wall_backstop(self):
                self.assertIsNone(pdf_pages.pdf_first_page_png(DRAWN))      # another question: answered at once
                self.assertIsNone(spm_cert_parse._pdf_words(DRAWN))
        self.assertEqual(spawned.call_count, 1)                         # TD-693: no second child, counted

    def test_pdfium_refusing_the_bytes(self):
        self.assertIsNone(pdfium_run.ask(b'%PDF-1.4 not a pdf', [{'op': 'count'}]))

    def test_a_failure_is_remembered(self):
        with self._worker('sys.exit(3)'), patch.object(pdfium_run, '_spawn', wraps=pdfium_run._spawn) as spawned:
            self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))
            self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))
        self.assertEqual(spawned.call_count, 1)


@roomy_budget
class TheSameAnswersAsInProcess(SimpleTestCase):
    """What the child returns is what pypdfium2 gives in this process (the tests may import it)."""

    def setUp(self):
        _fresh()

    def _in_process(self, pdf, indices):
        import pypdfium2
        doc = pypdfium2.PdfDocument(pdf)
        try:
            out = []
            for i in indices:
                page = doc[i]
                scale = pdf_pages.raster_scale(page.get_width(), page.get_height())
                out.append(pdfium_worker._png(page.render(scale=scale).to_pil()))
            pdfium_worker._DATA[0] = pdf              # as the child sets it (OCR-20 r2: the words op reads /OC flags)
            words = pdfium_worker._op_words(doc, {}, [])['words']
            return out, len(doc), words
        finally:
            doc.close()

    def test_renders_count_and_word_boxes(self):
        three = _pdf([_show(SPM_TEXT), _show('HALAMAN DUA'), _show('HALAMAN TIGA')])
        for pdf, n in ((DRAWN, 1), (three, 3)):
            with self.subTest(pages=n):
                pngs, count, words = self._in_process(pdf, range(n))
                self.assertEqual(pdf_pages.pdf_first_page_png(pdf), pngs[0])
                self.assertEqual(pdf_pages.pdf_page_pngs(pdf, 3), pngs)
                self.assertEqual(pdf_pages.pdf_page_count(pdf), count)
                self.assertEqual(spm_cert_parse._pdf_words(pdf), words)
                self.assertTrue(words)

    def test_the_stacked_render_is_one_png_of_all_pages(self):
        from PIL import Image
        three = _pdf([_show(SPM_TEXT), _show('HALAMAN DUA'), _show('HALAMAN TIGA')])
        sheet = Image.open(io.BytesIO(pdf_pages.pdf_pages_png(three)))
        first = Image.open(io.BytesIO(pdf_pages.pdf_first_page_png(three)))
        self.assertGreater(sheet.height, 2 * sheet.width * first.height / first.width)

    def test_the_text_check_keeps_a_drawn_layer(self):
        self.assertIn('SIJIL', pdf_pages.pdf_text_layer(DRAWN))
        self.assertTrue(pdf_pages.first_page_drawn(DRAWN))

    def test_the_ink_op_measures_each_character(self):
        from apps.scholarship import pdf_ink
        got = pdf_ink.page1_ink(DRAWN)
        self.assertEqual((got['modes_ok'], got['annots_ok'], got['stray_px'], got['optional'], got['xfa'],
                          got['type3_ok'], got['type3']), (True, True, 0, False, False, True, False))
        self.assertGreater(got['px_pt'], 0)
        self.assertTrue(any(r[6] > 0 and r[9] >= 0.5 and r[10] > 0 for r in got['chars'] if not r[1] and r[0] != 32))
        self.assertEqual(pdf_ink.ink_missing(got, [('p1', 'SIJIL')], []), [])
        white = _pdf([b'1 g ' + _show(SPM_TEXT)])                   # the same words, painted white
        self.assertEqual(pdf_ink.ink_missing(pdf_ink.page1_ink(white), [('p1', 'SIJIL')], []), ['p1'])
        wrong = dict(pdf_ink.ink_op(2))                             # pypdf's count disagrees: refused
        self.assertEqual(pdfium_run.ask(DRAWN, [wrong]), [{'error': 'page count'}])
        self.assertIn('error', pdfium_run.ask(DRAWN, [{**wrong, 'count': 1, 'page': 5}])[0])   # any failure

    def test_one_child_answers_the_render_and_the_count(self):
        three = _pdf([_show(SPM_TEXT), _show('HALAMAN DUA'), _show('HALAMAN TIGA')])
        with patch.object(pdfium_run, '_spawn', wraps=pdfium_run._spawn) as spawned:
            pdf_pages.pdf_page_pngs(three, 3)
            self.assertEqual(pdf_pages.pdf_page_count(three), 3)
            pdf_pages.pdf_first_page_png(three)     # page 1's question: answered by the first page's child
        self.assertEqual(spawned.call_count, 3)     # 2026-11-21: one child per page, the count with page 1


# ── Fix round 9: a per-document budget, a bounded slot wait, a capped output, a retry on spawn errors ──

TEXT_PDF = _pdf([_show('HALAMAN DUA')])


def _fake_child(spent_s, calls):
    """A stand-in for `_run_child` that reports ``spent_s`` of child time and answers every op with a count."""
    def run(payload, timeout, n_ops, max_blobs, used):
        calls.append(timeout)
        used[0] = spent_s
        return [{'count': 1} for _ in range(n_ops)]
    return run


def _script(tmp, body):
    path = os.path.join(tmp, 'worker.py')
    with open(path, 'w') as fh:
        fh.write('import json, sys, time\n' + body + '\n')
    return path


class ThePerDocumentBudget(SimpleTestCase):
    def setUp(self):
        _fresh()
        self.addCleanup(_fresh)

    def test_every_step_is_charged_and_a_spent_document_spawns_nothing(self):
        calls = []
        with patch.object(pdfium_run, '_run_child', _fake_child(6.0, calls)), \
                patch.object(pdfium_run, 'DOC_BUDGET_S', 15.0):
            for step in range(3):           # three different questions, each just under the child limit
                self.assertEqual(pdfium_run.ask(DRAWN, [{'op': 'count', 'step': step}]), [{'count': 1}])
            self.assertEqual(calls, [15.0, 9.0, 3.0])          # each child's limit is the budget left
            self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count', 'step': 3}]))
            self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'words'}]))
            self.assertEqual(len(calls), 3)
            self.assertEqual(pdfium_run.ask(TEXT_PDF, [{'op': 'count'}]), [{'count': 1}])   # another document
            pdfium_run._BUDGET[pdfium_run.hashlib.sha256(DRAWN).digest()][2] -= pdfium_run.BUDGET_WINDOW_S + 1
            self.assertEqual(pdfium_run.ask(DRAWN, [{'op': 'count', 'step': 4}]), [{'count': 1}])   # window over

    def test_a_real_child_tuned_to_finish_just_under_the_limit_pays_once(self):
        # TD-1123: no tuned sleep. The first child answers at once and its charge is pinned by the time `_run_child`
        # reported for it (counted, whatever the machine); the second child is killed at the budget left, and `ask`
        # books a killed child as having run its whole limit (TD-1130: the product's own booking, no test wrapper;
        # the clock's granularity could book it a hair short and leave the budget a hair unspent).
        with tempfile.TemporaryDirectory() as tmp:
            path = _script(tmp, 'req = json.loads(sys.stdin.buffer.readline())\n'
                                'time.sleep(0 if req["ops"][0]["op"] == "count" else 60)\n'
                                'print(json.dumps({"results": [{"count": 1}] * len(req["ops"]), "blobs": []}))')
            with patch.object(pdfium_run, '_WORKER', path), patch.object(pdfium_run, 'DOC_BUDGET_S', 5.0), \
                    patch.object(pdfium_run, '_spawn', wraps=pdfium_run._spawn) as spawned, \
                    patch.object(pdfium_run, '_run_child', wraps=pdfium_run._run_child) as run:
                self.assertEqual(pdfium_run.ask(DRAWN, [{'op': 'count'}]), [{'count': 1}])
                spent = pdfium_run._BUDGET[pdfium_run.hashlib.sha256(DRAWN).digest()][0]
                self.assertEqual(spent, run.call_args_list[0].args[4][0])   # charged once: its own time, no reserve
                with wall_backstop(self), self.assertLogs('apps.scholarship.pdfium_run', 'WARNING') as logs:
                    self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'words'}]))    # killed at the budget left
                self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'render'}]))   # spent: no child
            self.assertEqual(spawned.call_count, 2)
            # TD-693: pinned by the limit the second child was given (the budget left), and its kill, not by time
            self.assertAlmostEqual(run.call_args_list[1].args[1], 5.0 - spent)
            self.assertTrue(any('pdfium child killed after' in m for m in logs.output), logs.output)
            self.assertNotIn(pdfium_run.hashlib.sha256(DRAWN).digest(), pdfium_run._SPENT)   # a budget kill only

    def test_a_killed_child_is_booked_its_whole_limit_even_when_the_clock_reads_short(self):
        # TD-1130: fixed values, no clock. A kill the clock read a hair short still spends the budget it was given,
        # so the next question spawns nothing; a kill read past the limit keeps the longer time.
        digest = pdfium_run.hashlib.sha256(DRAWN).digest()
        for read, booked in ((4.999, 5.0), (5.5, 5.5)):
            with self.subTest(read=read):
                _fresh()
                calls = []

                def killed(payload, timeout, n_ops, max_blobs, used):
                    calls.append(timeout)
                    used[0] = read
                    raise pdfium_run._TimedOut

                with patch.object(pdfium_run, '_run_child', killed), patch.object(pdfium_run, 'DOC_BUDGET_S', 5.0):
                    self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'words'}]))
                    self.assertEqual(pdfium_run._BUDGET[digest][0], booked)
                    self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))     # spent: no child
                self.assertEqual(calls, [5.0])
                self.assertNotIn(digest, pdfium_run._SPENT)                          # a budget kill only

    def test_a_render_op_with_no_pages_is_refused_without_a_child(self):
        # TD-1129: a malformed op is the failed-child answer (None), not a KeyError out of `ask`; no child starts,
        # it is refused before the budget step (no budget row is opened) and the caller is not told it was our fault.
        digest = pdfium_run.hashlib.sha256(DRAWN).digest()
        for op in ({'op': 'render'}, {'op': 'render', 'scale': pdf_pages._scale_args()}):
            with self.subTest(op=op):
                _fresh()
                failed = []
                with patch.object(pdfium_run, '_run_child') as run, \
                        self.assertLogs('apps.scholarship.pdfium_run', 'WARNING') as logs:
                    self.assertIsNone(pdfium_run.ask(DRAWN, [op], failed=failed))
                run.assert_not_called()
                self.assertEqual(failed, [])
                self.assertNotIn(digest, pdfium_run._BUDGET)
                self.assertTrue(any('pdfium op malformed' in m for m in logs.output), logs.output)

    def test_a_malformed_op_beside_a_good_one_leaves_the_good_answer_unremembered(self):
        # TD-1129 review: one call with a good op and a malformed op is refused whole before the memo, so the good
        # op is never remembered as None for these bytes; asked again alone, it gets the child's real answer.
        good, bad = {'op': 'count'}, {'op': 'render'}
        calls = []
        with patch.object(pdfium_run, '_run_child', _fake_child(0.5, calls)):
            with self.assertLogs('apps.scholarship.pdfium_run', 'WARNING'):
                self.assertIsNone(pdfium_run.ask(DRAWN, [good, bad]))
            self.assertEqual(calls, [])
            key = pdfium_run._memo_key(pdfium_run.hashlib.sha256(DRAWN).digest(), good)
            self.assertNotIn(key, pdfium_run._MEMO)
            self.assertEqual(pdfium_run.ask(DRAWN, [good]), [{'count': 1}])
            self.assertEqual(len(calls), 1)
            self.assertEqual(pdfium_run._MEMO[key], ({'count': 1},))


class TheBudgetOnALoadedMachine(SimpleTestCase):
    """TD-703 / TD-941: the proof. A loaded machine makes each child slow (stood in for by a child that reports
    8 s); four questions about one document then spend the 20 s budget, and the fourth gets nothing. Under
    `roomy_budget` the same four are all answered."""

    def setUp(self):
        _fresh()
        self.addCleanup(_fresh)

    def _four(self):
        calls = []
        with patch.object(pdfium_run, '_run_child', _fake_child(8.0, calls)):
            return [pdfium_run.ask(DRAWN, [{'op': 'count', 'step': i}]) for i in range(4)]

    def test_the_default_budget_runs_out_on_the_fourth_question(self):
        self.assertEqual(self._four()[3], None)

    def test_the_roomy_budget_answers_all_four(self):
        with patch.object(pdfium_run, 'DOC_BUDGET_S', LARGE), patch.object(pdfium_run, 'TIMEOUT_S', LARGE):
            self.assertEqual(self._four(), [[{'count': 1}]] * 4)


class TheSlotWait(SimpleTestCase):
    def setUp(self):
        _fresh()
        self.addCleanup(_fresh)

    def test_the_wait_is_bounded_charged_and_not_remembered(self):
        slots = pdfium_run.threading.BoundedSemaphore(1)
        slots.acquire()                                         # every slot busy
        waited = Mock(wraps=slots)
        with patch.object(pdfium_run, '_SLOTS', waited), patch.object(pdfium_run, 'DOC_WAIT_S', 0.3):
            with wall_backstop(self):
                self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))
            # TD-693: the bound is the wait the slot was asked for (the wait budget), not the time it took
            self.assertEqual(waited.acquire.call_args.kwargs, {'timeout': 0.3})
            row = pdfium_run._BUDGET[pdfium_run.hashlib.sha256(DRAWN).digest()]
            self.assertGreaterEqual(row[1], 0.25)              # the wait is charged to the document
            self.assertEqual(row[0], 0.0)                       # but not to its pdfium budget
            slots.release()                                     # a slot frees: the same question is asked again
            self.assertEqual(pdfium_run.ask(DRAWN, [{'op': 'count'}]), [{'count': 1}])


class TheOutputCap(SimpleTestCase):
    def test_the_cap_is_the_largest_render_asked_for(self):
        side = pdf_pages.MAX_RASTER_SIDE_PX
        ops = [{'op': 'render', 'pages': [0, 1, 2], 'scale': pdf_pages._scale_args()}, {'op': 'count'},
               {'op': 'stack', 'pages': [0, 1], 'scale': pdf_pages._scale_args()}]
        self.assertEqual(pdfium_run.max_output_bytes(ops), 4 * (side * side * 3 + side + (1 << 20)))
        self.assertEqual(pdfium_run.max_output_bytes([{'op': 'words'}, {'op': 'count'}]), 0)

    def test_output_past_the_cap_or_the_header_is_refused(self):
        ok = b'{"results": [{"png": 0}], "blobs": [4]}\nPNG!'
        self.assertEqual(pdfium_run._read_output(io.BytesIO(ok), 1, 4), [{'png': b'PNG!'}])
        for name, out, cap in (('past the cap', ok, 3), ('bytes after the last PNG', ok + b'x', 4),
                               ('a short PNG', ok[:-1], 4), ('no header line', ok.replace(b'\n', b' '), 4)):
            with self.subTest(name), self.assertRaises(ValueError):
                pdfium_run._read_output(io.BytesIO(out), 1, cap)
        with patch.object(pdfium_run, 'MAX_HEADER_BYTES', 16), self.assertRaises(ValueError):
            pdfium_run._read_output(io.BytesIO(ok), 1, 4)

    def test_a_child_that_claims_more_than_the_cap_is_stopped(self):
        _fresh()
        self.addCleanup(_fresh)
        with tempfile.TemporaryDirectory() as tmp:
            path = _script(tmp, 'sys.stdin.buffer.read()\n'
                                'print(\'{"results": [{"count": 1}], "blobs": [999999999]}\', flush=True)\n'
                                'time.sleep(30)')
            with patch.object(pdfium_run, '_WORKER', path),                     patch.object(pdfium_run, '_spawn', wraps=pdfium_run._spawn) as spawned:
                with wall_backstop(self), self.assertLogs('apps.scholarship.pdfium_run', 'WARNING') as logs:
                    self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))
                self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))   # killed by us: the bytes' failure
            self.assertEqual(spawned.call_count, 1)
            # TD-693: stopped on the header, not at the time limit: counted by what ended it, not by the clock
            self.assertTrue(any('output unreadable' in m for m in logs.output), logs.output)
            self.assertFalse(any('killed after' in m for m in logs.output), logs.output)
            self.assertNotIn(pdfium_run.hashlib.sha256(DRAWN).digest(), pdfium_run._SPENT)


class TheSpawnRetry(SimpleTestCase):
    def setUp(self):
        _fresh()
        self.addCleanup(_fresh)

    def test_one_spawn_error_is_retried(self):
        real, calls = pdfium_run.subprocess.Popen, []

        def flaky(*a, **k):
            calls.append(1)
            if len(calls) == 1:
                raise OSError('no memory to fork')
            return real(*a, **k)
        with patch.object(pdfium_run.subprocess, 'Popen', flaky):
            self.assertEqual(pdfium_run.ask(DRAWN, [{'op': 'count'}]), [{'count': 1}])
        self.assertEqual(len(calls), 2)

    def test_two_spawn_errors_are_the_safe_answer_and_not_remembered(self):
        with patch.object(pdfium_run.subprocess, 'Popen', side_effect=OSError('no memory to fork')) as popen:
            self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))
        self.assertEqual(popen.call_count, 2)
        self.assertEqual(pdfium_run.ask(DRAWN, [{'op': 'count'}]), [{'count': 1}])   # the next ask spawns again


class TheLinuxLimits(SimpleTestCase):
    """Wiring only: the limits themselves act on Linux (the post-deploy smoke check in CLAUDE.md)."""

    def setUp(self):
        _fresh()
        self.addCleanup(_fresh)

    def test_the_parent_asks_for_the_memory_cpu_and_parent_limits(self):
        seen = []

        def run(payload, timeout, n_ops, max_blobs, used):
            seen.append(json.loads(payload.partition(b'\n')[0]))
            return [{'count': 1}]
        with patch.object(pdfium_run, '_run_child', run), patch.object(pdfium_run.sys, 'platform', 'linux'):
            pdfium_run.ask(DRAWN, [{'op': 'count'}])
        self.assertEqual(seen[0]['memory'], pdfium_run.MEMORY_LIMIT_BYTES)
        limit = min(pdfium_run.TIMEOUT_S, pdfium_run.DOC_BUDGET_S)       # a fresh document's child limit
        self.assertEqual(seen[0]['cpu'], int(limit) + pdfium_run.CPU_GRACE_S)
        self.assertEqual(seen[0]['parent'], os.getpid())

    def test_the_child_sets_its_cpu_limit_and_follows_its_parent(self):
        fake = type(sys)('resource')
        fake.RLIMIT_CPU, fake.setrlimit = 'cpu', Mock()
        libc = Mock()
        with patch.dict(sys.modules, {'resource': fake}), patch.object(pdfium_worker.sys, 'platform', 'linux'), \
                patch.object(pdfium_worker.ctypes, 'CDLL', return_value=libc), patch('os.getppid', return_value=42):
            pdfium_worker._limit_cpu(25)
            pdfium_worker._die_with_parent(42)
            with self.assertRaises(SystemExit):
                pdfium_worker._die_with_parent(41)                  # the parent is already gone
        fake.setrlimit.assert_called_once_with('cpu', (25, 26))
        libc.prctl.assert_called_with(1, 9)

    def test_four_children_and_two_web_processes_fit_the_instance(self):
        mib = 1 << 20
        loaded, web = 45 * mib, 350 * mib                       # a loaded child; a gunicorn worker (estimates)
        self.assertLessEqual(2 * pdfium_run.MAX_CHILDREN * (loaded + pdfium_run.MEMORY_LIMIT_BYTES) + 2 * web,
                             2048 * mib)


# ── Fix round 10: outside signals checked first, budget-shrunk kills, thread start errors, reservations ──

class _Spawns:
    """`subprocess.Popen` counting real children; ``returncode`` forced after a real exit when given (Windows has
    no signals, so a child's death by SIGKILL is stood in for by its exit code; the child itself is real)."""

    def __init__(self, returncode=None):
        self.procs, self.returncode, real = [], returncode, pdfium_run.subprocess.Popen
        outer = self

        class Popen(real):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                outer.procs.append(self)

            def wait(self, timeout=None):
                code = super().wait(timeout)
                if outer.returncode is not None:
                    self.returncode = code = outer.returncode
                return code
        self.Popen = Popen


class AnOutsideSignal(SimpleTestCase):
    def setUp(self):
        _fresh()
        self.addCleanup(_fresh)
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def _twice(self, body, returncode=None):
        spawns = _Spawns(returncode)
        with patch.object(pdfium_run, '_WORKER', _script(self.dir.name, body)), \
                patch.object(pdfium_run.subprocess, 'Popen', spawns.Popen), \
                self.assertLogs('apps.scholarship.pdfium_run', 'WARNING') as logs:
            first = pdfium_run.ask(DRAWN, [{'op': 'count'}])
            second = pdfium_run.ask(DRAWN, [{'op': 'count'}])
        return first, second, len(spawns.procs), '\n'.join(logs.output)

    def test_a_child_killed_with_no_output_is_not_remembered(self):
        # The OOM killer's SIGKILL: the child wrote nothing, so its output does not parse; the signal comes first.
        first, second, spawned, logs = self._twice('sys.stdin.buffer.read()', returncode=-9)
        self.assertIsNone(first)
        self.assertIsNone(second)
        self.assertEqual(spawned, 2)                    # the next ask spawned again
        self.assertIn('killed by signal 9', logs)
        self.assertNotIn('unreadable', logs)
        self.assertEqual(len(pdfium_run._MEMO), 0)

    def test_a_child_killed_after_part_of_its_output_is_not_remembered(self):
        first, _second, spawned, _logs = self._twice(
            'sys.stdin.buffer.read(); sys.stdout.write(\'{"results": [{"cou\')',      # cut mid-header
            returncode=-9)
        self.assertIsNone(first)
        self.assertEqual(spawned, 2)

    def test_running_out_of_memory_has_its_own_reason_and_is_remembered(self):
        # The real worker's main(), its count operation raising MemoryError as it would under the Linux cap.
        body = ('import importlib.util\n'
                'spec = importlib.util.spec_from_file_location("w", %r)\n'
                'w = importlib.util.module_from_spec(spec); spec.loader.exec_module(w)\n'
                'def oom(*a):\n    raise MemoryError\n'
                'w._OPS["count"] = oom\n'
                'sys.exit(w.main())' % os.path.abspath(pdfium_worker.__file__))
        first, _second, spawned, logs = self._twice(body)
        self.assertIsNone(first)
        self.assertEqual(spawned, 1)
        self.assertIn('out of memory', logs)
        self.assertNotIn('failed: exit', logs)

    def test_paints_stops_the_whole_child_on_memory_error(self):
        with patch.object(pdfium_worker, '_paints', side_effect=MemoryError), self.assertRaises(MemoryError):
            pdfium_worker._op_paints([0], {'pages': [[0, True]], 'count': 1, 'max_objects': 10, 'plain': [],
                                           'oc_off': False}, [])


class ABudgetShrunkKill(SimpleTestCase):
    def setUp(self):
        _fresh()
        self.addCleanup(_fresh)
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.hang = _script(self.dir.name, 'time.sleep(60)')
        self.digest = pdfium_run.hashlib.sha256(DRAWN).digest()

    def _window_over(self):
        pdfium_run._BUDGET[self.digest][2] -= pdfium_run.BUDGET_WINDOW_S + 1

    def test_a_kill_at_a_shrunk_limit_spends_the_budget_only(self):
        with patch.object(pdfium_run, '_WORKER', self.hang), patch.object(pdfium_run, 'TIMEOUT_S', 20.0), \
                patch.object(pdfium_run, 'DOC_BUDGET_S', 0.6):
            self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))   # killed at 0.6 s, not at 20 s
            self.assertNotIn(self.digest, pdfium_run._SPENT)
            with patch.object(pdfium_run, '_spawn', wraps=pdfium_run._spawn) as spawned:
                self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'words'}]))   # the budget is spent: no child
                self.assertEqual(spawned.call_count, 0)
        self._window_over()
        with patch.object(pdfium_run, '_spawn', wraps=pdfium_run._spawn) as spawned:
            self.assertEqual(pdfium_run.ask(DRAWN, [{'op': 'count'}]), [{'count': 1}])   # a genuine read later
        self.assertEqual(spawned.call_count, 1)

    def test_a_kill_at_the_full_limit_marks_the_document_for_good(self):
        with patch.object(pdfium_run, '_WORKER', self.hang), patch.object(pdfium_run, 'TIMEOUT_S', 0.6), \
                patch.object(pdfium_run, 'DOC_BUDGET_S', 20.0):
            self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))
        self.assertIn(self.digest, pdfium_run._SPENT)
        self._window_over()
        with patch.object(pdfium_run, '_spawn', wraps=pdfium_run._spawn) as spawned:
            self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))
        self.assertEqual(spawned.call_count, 0)


class AThreadThatWillNotStart(SimpleTestCase):
    def setUp(self):
        _fresh()
        self.addCleanup(_fresh)

    def test_the_child_is_killed_and_the_failure_not_remembered(self):
        real, starts = pdfium_run.threading.Thread, []

        class Thread(real):
            def start(self):
                starts.append(1)
                if len(starts) == 2:            # the second thread (the output reader) will not start
                    raise RuntimeError("can't start new thread")
                super().start()
        spawns = _Spawns()
        with patch.object(pdfium_run.threading, 'Thread', Thread), \
                patch.object(pdfium_run.subprocess, 'Popen', spawns.Popen):
            self.assertIsNone(pdfium_run.ask(DRAWN, [{'op': 'count'}]))
        self.assertEqual(len(spawns.procs), 1)
        self.assertIsNotNone(spawns.procs[0].poll())    # killed and reaped, not left running
        self.assertTrue(spawns.procs[0].stdout.closed)
        self.assertEqual(len(pdfium_run._MEMO), 0)
        self.assertEqual(pdfium_run.ask(DRAWN, [{'op': 'count'}]), [{'count': 1}])   # the next ask spawns again
        self.assertEqual(pdfium_run._BUDGET[pdfium_run.hashlib.sha256(DRAWN).digest()][3], 0)


class ConcurrentQuestionsAboutTheSameBytes(SimpleTestCase):
    def setUp(self):
        _fresh()
        self.addCleanup(_fresh)
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def _at_once(self, n):
        import threading
        out, threads = {}, []
        for i in range(n):
            threads.append(threading.Thread(
                target=lambda i=i: out.__setitem__(i, pdfium_run.ask(DRAWN, [{'op': 'count', 'step': i}]))))
        with wall_backstop(self):
            for t in threads:
                t.start()
            for t in threads:
                t.join(30)
        return out

    def test_a_hostile_upload_asked_three_times_at_once_spends_its_limit_once(self):
        spawns = _Spawns()
        with patch.object(pdfium_run, '_WORKER', _script(self.dir.name, 'time.sleep(60)')), \
                patch.object(pdfium_run, 'TIMEOUT_S', 1.0), patch.object(pdfium_run, 'DOC_BUDGET_S', 1.0), \
                patch.object(pdfium_run.subprocess, 'Popen', spawns.Popen):
            out = self._at_once(3)
        self.assertEqual(out, {0: None, 1: None, 2: None})
        self.assertEqual(len(spawns.procs), 1)          # one child: the other two waited, then found it spent
        self.assertIn(pdfium_run.hashlib.sha256(DRAWN).digest(), pdfium_run._SPENT)

    def test_a_genuine_upload_asked_three_times_at_once_answers_all(self):
        path = _script(self.dir.name, 'req = json.loads(sys.stdin.buffer.readline())\ntime.sleep(0.3)\n'
                                      'print(json.dumps({"results": [{"count": 1}] * len(req["ops"]), "blobs": []}))')
        used = []
        real = pdfium_run._run_child

        def run(payload, timeout, n_ops, max_blobs, spent):
            try:
                return real(payload, timeout, n_ops, max_blobs, spent)
            finally:
                used.append(spent[0])
        # TD-693: limits no slow machine reaches (3 children of 0.3 s each could pass 5 s on a slow runner)
        with patch.object(pdfium_run, '_WORKER', path), patch.object(pdfium_run, 'TIMEOUT_S', WALL_BACKSTOP_S), \
                patch.object(pdfium_run, 'DOC_BUDGET_S', WALL_BACKSTOP_S), patch.object(pdfium_run, '_run_child', run):
            out = self._at_once(3)
        self.assertEqual(out, {i: [{'count': 1}] for i in range(3)})
        row = pdfium_run._BUDGET[pdfium_run.hashlib.sha256(DRAWN).digest()]
        self.assertEqual(row[3], 0)                     # nothing still reserved
        self.assertEqual(len(used), 3)
        self.assertAlmostEqual(row[0], sum(used))       # the unused part of each reservation came back, exactly

    def test_the_reservation_is_taken_before_the_child_and_refunded_after(self):
        seen = []

        def run(payload, timeout, n_ops, max_blobs, used):
            row = pdfium_run._BUDGET[pdfium_run.hashlib.sha256(DRAWN).digest()]
            seen.append((timeout, row[0], row[3]))
            used[0] = 0.25
            return [{'count': 1}]
        with patch.object(pdfium_run, '_run_child', run), patch.object(pdfium_run, 'DOC_BUDGET_S', 20.0):
            pdfium_run.ask(DRAWN, [{'op': 'count'}])
        self.assertEqual(seen, [(20.0, 20.0, 1)])        # the whole limit held while the child runs
        row = pdfium_run._BUDGET[pdfium_run.hashlib.sha256(DRAWN).digest()]
        self.assertEqual((row[0], row[3]), (0.25, 0))
