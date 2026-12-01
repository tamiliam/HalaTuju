"""TD-REBUILD-HIDDEN (2 Dec): on a file pdfium REBUILDS, pdfium's own letters must be pypdf's (`pdf_rebuild_text`).

The hole (live on 2.9.0): a tail of more than 4096 bytes after %%EOF makes pdfium rebuild its cross-reference
table from the object headers it finds outside strings and stream data. A second /Contents stream, or a form run
with ``/Fm Do``, whose only header sits inside a top-level ``( ... )`` string or inside an unreferenced stream's
data (a classic row pointing straight at it) is then never drawn by pdfium, while pypdf extracts its text. The
fix compares, on any rebuild (pdfium's own word or the long-tail model), each judged page's letters and digits in
pdfium's text page and in pypdf's text; any difference hides the page. Crafted PDFs only, fictional words only.
"""
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import pdf_pages, pdf_pdfium_check, pdf_rebuild_text, pdf_xref_rows, pdfium_run
from apps.scholarship.tests._pdf_generations import gen_stream

SEEN = b'BT /F1 12 Tf 20 150 Td (GENUINE LETTER TEXT HERE) Tj ET'
FAKE = b'BT /F1 12 Tf 20 100 Td (FAKEWORD LULUS) Tj ET'
FONT = b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'
FORM = b'<< /Type /XObject /Subtype /Form /BBox [0 0 300 200] /Resources << /Font << /F1 4 0 R >> >>'
TAILS = {'spaces': b' ' * 5000 + b'\n', 'newlines': b'\n' * 5000, 'comments': (b'%' + b'x' * 70 + b'\n') * 70}


def _page(contents: bytes, form: bool) -> bytes:
    res = b'<< /Font << /F1 4 0 R >> ' + (b'/XObject << /Fm 6 0 R >> ' if form else b'') + b'>>'
    return b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Resources ' + res + b' /Contents ' + contents + b' >>'


def _doc(wrap, mode: str, tail: bytes = b'') -> bytes:
    """Page 1 draws object 5 (SEEN). ``mode`` 'array': /Contents [5 0 R 6 0 R], 6 a stream showing FAKE; 'form':
    5 runs '/Fm Do', 6 a form showing FAKE. ``wrap``: object 6 written plainly (None), inside a top-level string
    ('string') or inside another stream's data ('stream'), its classic row pointing straight at it."""
    out, pos = bytearray(b'%PDF-1.4\n'), {}
    form = mode == 'form'
    objs = {1: b'<< /Type /Catalog /Pages 2 0 R >>', 2: b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            3: _page(b'5 0 R' if form else b'[5 0 R 6 0 R]', form), 4: FONT,
            5: gen_stream(SEEN + (b' q /Fm Do Q' if form else b''))}
    for n, body in objs.items():
        pos[n] = len(out)
        out += b'%d 0 obj\n' % n + body + b'\nendobj\n'
    six = b'6 0 obj\n' + (gen_stream(FAKE, FORM) if form else gen_stream(FAKE)) + b'\nendobj\n'
    if wrap == 'string':
        out += b'(\n'
        pos[6] = len(out)
        out += six + b')\n'
    elif wrap == 'stream':
        out += b'7 0 obj\n<< /Length %d >>\nstream\n' % (len(six) + 1)
        pos[6] = len(out) + 1
        out += b'\n' + six + b'\nendstream\nendobj\n'
    else:
        pos[6] = len(out)
        out += six
    v = len(out)
    out += b'xref\n0 7\n0000000000 65535 f \n' + b''.join(b'%010d 00000 n \n' % pos[n] for n in range(1, 7))
    return bytes(out + b'trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % v) + tail


def _fresh():
    pdf_pages._layer_memo_clear()
    pdfium_run.memo_clear()


def _read(pdf: bytes):
    _fresh()
    text = pdf_pages.pdf_text_layer(pdf)
    _fresh()
    return text, pdf_pages.first_page_drawn(pdf)


class LongTailHiddenObjectTests(SimpleTestCase):
    """The live route: every tail x array/form x string/stream is refused; nothing of the page is trusted."""

    def test_hidden_object_is_refused(self):
        for tail_name, tail in TAILS.items():
            for mode in ('array', 'form'):
                for wrap in ('string', 'stream'):
                    with self.subTest(tail=tail_name, mode=mode, wrap=wrap):
                        pdf = _doc(wrap, mode, tail)
                        self.assertIsNone(pdf_xref_rows.pdfium_startxref(pdf))     # pdfium rebuilds
                        text, drawn = _read(pdf)
                        self.assertNotIn('FAKEWORD', text)
                        self.assertFalse(drawn)

    def test_clean_rebuilt_file_keeps_its_text(self):
        """Control: the same long tail, object 6 written plainly (pdfium finds and draws it): the layer stays."""
        for tail_name, tail in TAILS.items():
            for mode in ('array', 'form'):
                with self.subTest(tail=tail_name, mode=mode):
                    text, drawn = _read(_doc(None, mode, tail))
                    self.assertIn('GENUINE', text)
                    self.assertIn('FAKEWORD', text)
                    self.assertTrue(drawn)

    def test_no_tail_is_not_compared(self):
        """No rebuild: pdfium follows the row into the string too and draws it; the check does not run."""
        for mode in ('array', 'form'):
            for wrap in (None, 'string', 'stream'):
                with self.subTest(mode=mode, wrap=wrap):
                    text, drawn = _read(_doc(wrap, mode))
                    self.assertIn('FAKEWORD', text)
                    self.assertTrue(drawn)

    def test_pdfium_says_itself_when_it_rebuilt(self):
        for tail in (b'', TAILS['spaces']):
            with self.subTest(tail=bool(tail)):
                pdfium_run.memo_clear()
                got = pdfium_run.ask(_doc(None, 'array', tail), [{'op': 'letters', 'pages': [0], 'count': 1}])
                self.assertIs(got[0]['rebuilt'], bool(tail))
                self.assertEqual(got[0]['pages']['0'], pdf_rebuild_text.letters('GENUINE LETTER TEXT HERE FAKEWORD LULUS'))


class AnyRebuildTests(SimpleTestCase):
    """Any other route into a rebuild (TD-827's byte-order mark, or a cause not yet known) is judged on pdfium's
    OWN word that it rebuilt, not on the long-tail model: simulated by flipping that word in the child's answer."""

    def _hidden(self, pdf: bytes, judged_text: str, rebuilt: bool):
        real = pdfium_run.ask

        def ask(data, ops):
            got = real(data, ops)
            if got and len(got) > 1 and isinstance(got[1], dict):
                got = [got[0], dict(got[1], rebuilt=rebuilt)]
            return got
        pdfium_run.memo_clear()
        with mock.patch.object(pdfium_run, 'ask', ask):
            return pdf_pdfium_check.hidden_pages(pdf, 1, {0: judged_text}, False)

    def test_pdfium_rebuild_for_another_reason_is_compared(self):
        pdf = _doc(None, 'array')
        self.assertIsNotNone(pdf_xref_rows.pdfium_startxref(pdf))           # the long-tail model sees no rebuild
        extra = 'GENUINE LETTER TEXT HERE FAKEWORD LULUS TIDAK'               # pypdf would read a word pdfium does not
        self.assertEqual(self._hidden(pdf, extra, rebuilt=True), {0})
        self.assertEqual(self._hidden(pdf, extra, rebuilt=False), set())    # rebuild only
        same = 'GENUINE LETTER  TEXT HERE\nfakeword lulus'                   # spacing and case aside: the same
        self.assertEqual(self._hidden(pdf, same, rebuilt=True), set())

    def test_pdfium_reading_more_is_refused_too(self):
        self.assertEqual(self._hidden(_doc(None, 'array'), 'GENUINE LETTER TEXT HERE', rebuilt=True), {0})


class LettersTests(SimpleTestCase):
    def test_letters_and_digits_only(self):
        self.assertEqual(pdf_rebuild_text.letters('Lulus, 2026!\nﬁ A'), pdf_rebuild_text.letters('lulus2026fia'))
        self.assertEqual(pdf_rebuild_text.letters(''), {})

    def test_hidden_rules(self):
        h = pdf_rebuild_text.hidden
        page = {'0': pdf_rebuild_text.letters('AB')}
        self.assertEqual(h({'rebuilt': True, 'pages': page}, {0: 'a b'}, False), set())
        self.assertEqual(h({'rebuilt': True, 'pages': page}, {0: 'ABC'}, False), {0})
        self.assertEqual(h({'rebuilt': False, 'pages': page}, {0: 'ABC'}, False), set())
        self.assertEqual(h({'rebuilt': False, 'pages': page}, {0: 'ABC'}, True), {0})       # the long-tail model
        self.assertEqual(h({'rebuilt': True, 'pages': {'0': None}}, {0: 'AB'}, False), {0})  # pdfium could not read
        self.assertEqual(h(None, {0: 'AB'}, False), {0})
