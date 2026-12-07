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
#: cleared the 3 name refusals (a stamp named '/#23...': the escape for '#', now allowed in a clean word). Part 3
#: cleared the 6 dictionary refusals (2 offer letters: a content stream naming '/Filter /FlateDecode' twice alike;
#: a birth certificate, an IC, a parent IC and a results slip: a trailer naming /Info twice, metadata only). Batch 2
#: cleared the 2 shifted-rows refusals (one offer letter exported twice: its one table starts at 'xref 1 13', so
#: every row sits one object above its copy; both readers read each object from its one header) and the object 5
#: refusal (a school leaving certificate with the same shape: its table starts at 'xref 1 7'). The 5 refusals left
#: are 4 real documents (1 is stored twice in the corpus). Each has its written reason here. With the fixtures root
#: set, the refusals must EQUAL this list: a fix that clears one must drop its entry here.
#: STAY REFUSED FOR GOOD (4 refusals, 3 documents). Each is an incremental update: a file saved again with a new
#: section added after the first. Owner decision 2026-12-07: the strict rule stays, with no exception for
#: incremental updates, because the gate cannot prove that pypdf and pdfium keep the same copy of each object.
#: The student must send the file again (the original, or a clear photo or scan); TD-926 covers the words.
#: - trailer root (2 refusals: one offer letter stored twice): its second trailer names another /Root.
#: - cross-reference row, object 16 (1: an offer letter): the added section gives the object a second row.
#: - cross-reference row, object 1 (1: an STPM results slip): the same shape.
#: OPEN, NOT YET NARROWED (1 refusal, 1 document). Not an incremental update, so the decision above does not
#: settle it. No rule is proven yet to read alike in the gate and pdfium:
#: - cross-reference row, object 4 (1: a salary slip): a file written twice, two sections and two trailers with
#:   no /Prev link. Planned as batch 3.
#: The empty file is refused too but is never counted here.
_XREF_ROW = 'OverBudget: object {} has a cross-reference row that is not its one copy'
KNOWN_GAPS = Counter({
    _XREF_ROW.format(1): 1, _XREF_ROW.format(4): 1, _XREF_ROW.format(16): 1,
    'OverBudget: a trailer names another document root': 2,
})


class TheFixtureCorpusThroughTheRenderGate(SimpleTestCase):
    def test_only_known_unreadable_files_are_refused(self):
        """With HALATUJU_FIXTURES_ROOT unset this measures an empty root and passes trivially: the real letters
        are gitignored, so only a run that sets the root measures anything. With the root set, the refusals must
        equal `KNOWN_GAPS` exactly: a gap that no longer refuses is a stale entry and fails too."""
        with tempfile.TemporaryDirectory() as empty:
            root = os.environ.get(render_check_corpus.ROOT_ENV) or empty
            census = render_check_corpus.census(root)
        if os.environ.get(render_check_corpus.ROOT_ENV):
            self.assertGreater(census['files'], 0, 'HALATUJU_FIXTURES_ROOT names no PDFs: nothing was measured')
            self.assertEqual(dict(census['refused_not_empty']), dict(KNOWN_GAPS),
                             f"{census['files']} PDFs; the refusals, by reason, are not the known gaps")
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
