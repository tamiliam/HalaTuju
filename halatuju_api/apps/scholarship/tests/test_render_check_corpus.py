"""TD-692: the fixture corpus through the REAL render gate (`pdf_render_check.render_refusal`, pages up to 30).

The real letters are gitignored, and a committed test never reads them by default (`test_no_gitignored_corpus`):
the corpus test reads only the root $HALATUJU_FIXTURES_ROOT names (set it to the real fixtures to measure them;
`eval/render_check_corpus.py` is the hand-run census). Unset (CI, the deploy gate, the usual suite) the corpus
test measures an empty root and passes trivially (the skip budget is 0, so it cannot be a skip); the synthetic
corpus below pins the census itself everywhere. A failure names reasons and counts only, never a file.
"""
import os
import tempfile
from collections import Counter
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.scholarship.eval import render_check_corpus
from apps.scholarship.tests.test_pdf_render_check import HOSTILE, PHOTO
from apps.scholarship.tests.test_pdf_render_jpx import _jpx, _jpx_bytes, _jpx_page

#: Refusals of genuine (non-empty) fixture letters that are known and left for later, by exact reason. Each is a
#: real letter stored unreadable: lower the count (or drop the entry) when its fix lands. TD-697 cleared the JBIG2
#: gap TD-692 left (a JPX image with a /JBIG2Decode mask now passes and is NOT listed here). 17 genuine letters
#: were refused by older guards, measured 2026-12-07 on 1,058 fixture PDFs (TD-NEW-gate-genuine-refusals). Part 1
#: cleared the 3 name refusals (a stamp named '/#23...': the escape for '#', now allowed in a clean word). The 14
#: left, each with its reason, are NOT yet narrowed because no rule was yet proven to read alike in the gate and
#: pdfium (parts 2 to 4 of that item):
#: - dictionary (6: 2 offer letters, a birth certificate, an IC, a parent IC, a results slip): a dictionary the
#:   gate reads by pypdf's rules (first copy of a repeated key) where pdfium keeps the last copy; not yet shown
#:   which trigger fires or that the two values agree.
#: - cross-reference row (6: objects 16 and 11 twice in 3 offer letters; 1, 4 and 5 in an STPM slip, a salary slip
#:   and a school leaving certificate): a row that is not the object's one copy, likely an incremental update
#:   (a /Prev chain) whose newest copy pdfium also keeps; not yet proven.
#: - trailer root (2 offer letters): a second trailer names another /Root; pdfium merges trailers on rebuild, the
#:   last one wins; not yet proven to be the same root pypdf reads.
#: The empty file is refused too but is never counted here.
_XREF_ROW = 'OverBudget: object {} has a cross-reference row that is not its one copy'
KNOWN_GAPS = Counter({
    'OverBudget: a dictionary the gate and the renderer may read differently': 6,
    _XREF_ROW.format(1): 1, _XREF_ROW.format(4): 1, _XREF_ROW.format(5): 1, _XREF_ROW.format(11): 2,
    _XREF_ROW.format(16): 1,
    'OverBudget: a trailer names another document root': 2,
})


class TheFixtureCorpusThroughTheRenderGate(SimpleTestCase):
    def test_only_known_unreadable_files_are_refused(self):
        """With HALATUJU_FIXTURES_ROOT unset this measures an empty root and passes trivially: the real letters
        are gitignored, so only a run that sets the root measures anything."""
        with tempfile.TemporaryDirectory() as empty:
            root = os.environ.get(render_check_corpus.ROOT_ENV) or empty
            census = render_check_corpus.census(root)
        if os.environ.get(render_check_corpus.ROOT_ENV):
            self.assertGreater(census['files'], 0, 'HALATUJU_FIXTURES_ROOT names no PDFs: nothing was measured')
        unknown = census['refused_not_empty'] - KNOWN_GAPS
        self.assertFalse(unknown, f"{census['files']} PDFs; refused beyond the empty files and known gaps, by "
                                  f"reason: {dict(unknown)}")

    def test_the_census_on_a_synthetic_corpus(self):
        """Recursive, any case of .pdf, other files ignored; an empty file is refused but known unreadable; a
        refused letter is counted by its reason."""
        files = {'photo.pdf': PHOTO, os.path.join('sub', 'SCAN.PDF'): _jpx_page(_jpx(300, 200, _jpx_bytes(300, 200))),
                 os.path.join('sub', 'deeper', 'empty.pdf'): b'', 'notes.txt': b'not a pdf',
                 'refused.Pdf': HOSTILE['an image filter outside the whitelist']}
        with tempfile.TemporaryDirectory() as root:
            for name, data in files.items():
                os.makedirs(os.path.dirname(os.path.join(root, name)), exist_ok=True)
                with open(os.path.join(root, name), 'wb') as f:
                    f.write(data)
            census = render_check_corpus.census(root)
        self.assertEqual((census['files'], census['empty'], census['pages']), (4, 1, 2))
        self.assertEqual(sum(census['refused'].values()), 2)
        self.assertEqual(census['refused_not_empty'],
                         Counter({"Refused: an image filter outside the whitelist ('/ASCIIHexDecode')": 1}))

    def test_the_root_comes_from_the_environment(self):
        with patch.dict(os.environ, {render_check_corpus.ROOT_ENV: 'elsewhere'}):
            self.assertEqual(render_check_corpus.fixtures_root(), 'elsewhere')
        with patch.dict(os.environ):
            os.environ.pop(render_check_corpus.ROOT_ENV, None)
            self.assertEqual(render_check_corpus.fixtures_root(),
                             os.path.join(render_check_corpus.HERE, 'fixtures'))   # the hand-run default
