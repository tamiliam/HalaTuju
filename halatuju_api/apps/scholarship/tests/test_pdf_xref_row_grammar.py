"""TD-948: one row grammar for every classic cross-reference table (`pdf_xref_rows.Walk._grammar`, `Walk._gap`).

The hole (found 2026-12-07): a row in an ordinary table ('xref 0 N') written as the 10-digit offset G, then the
digit '0' at byte 10, then a tab ('%010d0' then '\\t0000 n \\n'). The gate's model of pdfium read the offset from
the first 10 bytes (G); real pdfium reads digits on (atoi64) to 10*G; pypdf cannot split the row and finds the
object by its own header search, and the gate's model of pypdf skipped the row. So the readers drew different
objects while the gate passed the file. Now every row of every table on every route (the newest table, each
/Prev, a hybrid file's table, every subsection) must be, at pdfium's place (20 bytes a row from the subsection
start): 10 digits, a space, 5 digits, a space, 'n' or 'f', then ' LF', ' CR' or 'CR LF'. In such a row pypdf reads
the same 20 bytes and both read the same two numbers and the same kind. The bytes between the table's words are
spaces, CRs and LFs only. Anything else is refused, never skipped.
Every file is built here; no real document is read.
"""
import re
from unittest import mock

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw
from django.test import SimpleTestCase

from apps.scholarship import pdf_pages, pdf_render_check, pdf_xref_rows, pdfium_run

SEEN = b'BT /F1 12 Tf 20 150 Td (GENUINE LETTER TEXT HERE) Tj ET'
FAKE = b'BT /F1 12 Tf 20 100 Td (FAKEWORD LULUS) Tj ET'
FONT = b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'
ODD_ROW = 'OverBudget: ' + pdf_xref_rows.ODD_ROW
ODD_TABLE = 'OverBudget: ' + pdf_xref_rows.ODD_TABLE
TRICK = b'0\t0000 n \n'                      # after the 10-digit offset: a digit at byte 10, then a tab


def _content(data):
    return b'<< /Length %d >>\nstream\n' % len(data) + data + b'\nendstream'


def _page_dict(contents):
    return (b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Resources << /Font << /F1 4 0 R >> >> '
            b'/Contents ' + contents + b' >>')


def _letter(contents=b'5 0 R'):
    return {1: b'<< /Type /Catalog /Pages 2 0 R >>', 2: b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            3: _page_dict(contents), 4: FONT, 5: _content(SEEN)}


def _grammar_doc(objs, trick=None, decoy=None, decoy_num=None, after=TRICK, end=b' \n', gaps=(b'\n', b'\n', b'')):
    """``objs`` ({number: body}) and one table 'xref 0 N'. ``trick``: the object whose row is its offset G then
    ``after``; ``decoy`` (a body numbered ``decoy_num``) is put so that 10*G lands on the last digit(s) of its
    header, where pdfium then reads. ``end``: every other row's last two bytes (or one, or three). ``gaps``: the
    bytes after 'xref', after the count, after the last row."""
    out, pos = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n'), {}
    for n in sorted(objs):
        pos[n] = len(out)
        out += b'%d 0 obj\n' % n + objs[n] + b'\nendobj\n'
    target = 10 * pos[trick] if trick else 0
    if decoy is not None:
        start = target - (len(str(decoy_num)) - len(str(trick)))
        out += b' ' * (start - len(out)) + b'%d 0 obj\n' % decoy_num + decoy + b'\nendobj\n'
    elif trick:
        out += b' ' * (target + 50 - len(out)) + b'\n'
    size = max(objs) + 1
    rows = [b'0000000000 65535 f' + end]
    for n in range(1, size):
        if n == trick:
            rows.append(b'%010d' % pos[n] + after)
        else:
            rows.append(b'%010d 00000 n' % pos[n] + end if n in objs else b'0000000000 65535 f' + end)
    at = len(out)
    out += b'xref' + gaps[0] + b'0 %d' % size + gaps[1] + b''.join(rows) + gaps[2]
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (size, at)
    return bytes(out)


def _gate(pdf):
    return pdf_render_check.render_refusal(pdf, lambda n: range(min(n, 30)))


def _ungated():
    """The TD-948 grammar switched off: the hole as it was."""
    return mock.patch.multiple(pdf_xref_rows.Walk, _grammar=lambda walk, row, num: None,
                               _gap=lambda walk, start, end, needed: None)


def _pdfium_read(pdf):
    """(pdfium kept the table as written, the words it reads on page 1)."""
    doc = pdfium.PdfDocument(pdf)
    try:
        kept = pdfium_raw.FPDF_DocumentHasValidCrossReferenceTable(doc.raw) == 1
        page = doc[0]
        textpage = page.get_textpage()
        text = textpage.get_text_range()
        textpage.close()
        page.close()
        return kept, ' '.join(text.split())
    finally:
        doc.close()


def _gate_text(pdf):
    pdf_pages._layer_memo_clear()
    pdfium_run.memo_clear()
    try:
        return ' '.join(pdf_pages.pdf_text_layer(pdf).split())
    finally:
        pdf_pages._layer_memo_clear()


def _hole_docs():
    """The five constructions that passed the gate while pdfium read another object."""
    two = _letter(b'[6 0 R 5 0 R]')
    two[6] = _content(b'BT /F1 12 Tf 20 50 Td (ZZZ) Tj ET')
    swapped = _letter()
    swapped[6] = _content(FAKE)
    decoy = _grammar_doc(_letter(), 5, _content(FAKE), 15)
    return {
        'a decoy at 10*G': decoy,
        'nothing at 10*G, a second content stream': _grammar_doc(two, 5),
        'bytes 0-15 all digits': _grammar_doc(two, 5, after=b'000000 n \n'),
        'a two-part table (0 1 / 1 5)': decoy.replace(b'xref\n0 6\n0000000000 65535 f \n',
                                                      b'xref\n0 1\n0000000000 65535 f \n1 5\n'),
        'the page swapped': _grammar_doc(swapped, 3, _page_dict(b'6 0 R'), 13),
    }


class TheHoleIsClosed(SimpleTestCase):
    def test_the_five_constructions_are_refused(self):
        for name, pdf in _hole_docs().items():
            with self.subTest(name=name):
                self.assertEqual(_gate(pdf), (0, ODD_ROW))

    def test_without_the_grammar_each_passed_while_pdfium_kept_the_table(self):
        """Why the rule is there: the hole reopened, the gate passes each one, and pdfium keeps the table as written
        (it follows the row to 10*G, not to the object the gate checked)."""
        for name, pdf in _hole_docs().items():
            with self.subTest(name=name):
                with _ungated():
                    self.assertEqual(_gate(pdf), (1, None))
                self.assertTrue(_pdfium_read(pdf)[0])

    def test_the_decoy_is_what_pdfium_draws(self):
        kept, text = _pdfium_read(_hole_docs()['a decoy at 10*G'])
        self.assertIn('FAKEWORD', text)

    def test_a_shape_refused_before_stays_refused(self):
        """A digit at byte 10 then a space: pypdf splits it too, so the old models saw the far offset and refused."""
        pdf = _grammar_doc(_letter(), 5, _content(FAKE), 15, after=b'7 0000 n \n')
        with _ungated():
            self.assertEqual(_gate(pdf)[0], 0)
        self.assertEqual(_gate(pdf), (0, ODD_ROW))

    def test_leading_spaces_in_the_offset_are_refused_now(self):
        """'%10d': read alike before (pdfium rebuilt, both found the one copy); outside the grammar, so refused now."""
        pdf = _grammar_doc(_letter())
        at = pdf.index(b'5 0 obj')
        with _ungated():
            self.assertEqual(_gate(pdf.replace(b'%010d 00000 n \n' % at, b'%10d 00000 n \n' % at)), (1, None))
        self.assertEqual(_gate(pdf.replace(b'%010d 00000 n \n' % at, b'%10d 00000 n \n' % at)), (0, ODD_ROW))


class TheRowEndings(SimpleTestCase):
    def test_the_three_standard_ends_pass_and_read_alike(self):
        for end in (b' \n', b' \r', b'\r\n'):
            with self.subTest(end=end):
                pdf = _grammar_doc(_letter(), end=end)
                self.assertEqual(_gate(pdf), (1, None))
                kept, text = _pdfium_read(pdf)
                self.assertTrue(kept)
                self.assertEqual(_gate_text(pdf), text)
                self.assertIn('GENUINE LETTER TEXT HERE', text)

    def test_other_twenty_byte_ends_are_refused(self):
        """Both readers happen to read these alike; they are not the standard's ends, so they are refused."""
        for end in (b'  ', b'\n\n', b'\r\r', b'\n\r', b' \x00', b'\t\n'):
            with self.subTest(end=end):
                self.assertEqual(_gate(_grammar_doc(_letter(), end=end)), (0, ODD_ROW))

    def test_nineteen_and_twenty_one_byte_rows_are_refused(self):
        """LF or CR alone (pypdf steps back a byte, pdfium does not) and ' CR LF'."""
        for end in (b'\n', b'\r', b' \r\n'):
            with self.subTest(end=end):
                self.assertEqual(_gate(_grammar_doc(_letter(), end=end)), (0, ODD_ROW))

    def test_a_kind_byte_other_than_n_or_f_is_refused_at_the_walk(self):
        """Even for an object nothing looks up (object 6, unreferenced): the walk reads every row."""
        objs = _letter()
        objs[6] = b'<< /Spare true >>'
        pdf = _grammar_doc(objs)
        at = pdf.index(b'6 0 obj')
        for kind in (b'x', b' ', b'N'):
            with self.subTest(kind=kind):
                odd = pdf.replace(b'%010d 00000 n \n' % at, b'%010d 00000 ' % at + kind + b' \n')
                self.assertEqual(_gate(odd), (0, 'OverBudget: object 6 has a cross-reference row of an unknown type'))
        self.assertEqual(_gate(pdf), (1, None))


class TheTableGaps(SimpleTestCase):
    def test_after_xref(self):
        """Tab, form feed and NUL are refused (NUL: review round 1)."""
        for gap, want in ((b' ', (1, None)), (b'\r\n', (1, None)), (b'\r', (1, None)), (b'', (0, ODD_TABLE)),
                          (b' %c\n', (0, ODD_TABLE)), (b'\t', (0, ODD_TABLE)), (b'\x0c', (0, ODD_TABLE)),
                          (b'\x00', (0, ODD_TABLE))):
            with self.subTest(gap=gap):
                self.assertEqual(_gate(_grammar_doc(_letter(), gaps=(gap, b'\n', b''))), want)

    def test_after_the_count(self):
        """A comment there: pypdf's own read fails first (it does not skip it; pdfium does). NUL: review round 1."""
        for gap, want in ((b'\r\n', (1, None)), (b' \n', (1, None)), (b'\r', (1, None)),
                          (b' %c\n', (0, 'PdfReadError: Could not read Null object')),
                          (b'\x0c', (0, ODD_TABLE)), (b'\t\n', (0, ODD_TABLE)), (b'\x00', (0, ODD_TABLE)),
                          (b'\n\x80', (0, ODD_ROW))):
            with self.subTest(gap=gap):
                self.assertEqual(_gate(_grammar_doc(_letter(), gaps=(b'\n', gap, b''))), want)

    def test_no_gap_after_the_count(self):
        """Review round 1: rows straight after the count. Through the gate pypdf reads the count and the first
        offset as one number and its declared-size limit refuses first; the walk's own refusal is pinned in
        `TheWalkDirectly.test_no_gap_after_the_count`."""
        plain = _grammar_doc(_letter(), gaps=(b'\n', b'', b''))
        self.assertIn(b'xref\n0 60000000000 65535 f \n', plain)
        padded = plain.replace(b'xref\n0 6', b'xref\n0 0000000006')
        for name, pdf in (('0 6<rows>', plain), ('0 0000000006<rows>', padded)):
            with self.subTest(name=name):
                self.assertEqual(_gate(pdf),
                                 (0, 'LimitReachedError: Declared size 60000000000 exceeds allowed limit of 30!'))

    def test_after_the_last_row(self):
        """NUL: review round 1."""
        for gap, want in ((b'\n', (1, None)), (b'\r\n', (1, None)), (b'%c\n', (0, ODD_TABLE)),
                          (b'\x0c', (0, ODD_TABLE)), (b'\x00', (0, ODD_TABLE))):
            with self.subTest(gap=gap):
                self.assertEqual(_gate(_grammar_doc(_letter(), gaps=(b'\n', b'\n', gap))), want)

    def test_the_head_words_apart(self):
        """'0 6' with one or two spaces, a tab or a NUL between: white space to both readers alike (left as it was)."""
        pdf = _grammar_doc(_letter())
        for sep in (b' ', b'  ', b'\t', b'\x00'):
            with self.subTest(sep=sep):
                self.assertEqual(_gate(pdf.replace(b'xref\n0 6\n', b'xref\n0' + sep + b'6\n')), (1, None))


def _update(pdf, rows, odd_new=False):
    """``pdf`` with an incremental update: a newer table re-listing object 1 (as 'xref 1 1'), linked by /Prev.
    ``odd_new``: that newer row is the trick row instead."""
    old = int(re.search(rb'startxref\n(\d+)', pdf).group(1))
    one = pdf.index(b'1 0 obj')
    row = b'%010d' % one + TRICK if odd_new else b'%010d 00000 n \n' % one
    at = len(pdf)
    tail = b'xref\n1 1\n' + row + rows
    tail += b'trailer\n<< /Size 6 /Root 1 0 R /Prev %d >>\nstartxref\n%d\n%%%%EOF\n' % (old, at)
    return pdf + tail


class EveryRoute(SimpleTestCase):
    def test_an_odd_row_in_an_older_table_behind_prev(self):
        pdf = _update(_hole_docs()['a decoy at 10*G'], b'')
        self.assertEqual(_gate(pdf), (0, ODD_ROW))

    def test_an_odd_row_in_the_newest_table(self):
        pdf = _update(_grammar_doc(_letter()), b'', odd_new=True)
        self.assertEqual(_gate(pdf), (0, ODD_ROW))

    def test_a_plain_update_passes(self):
        self.assertEqual(_gate(_update(_grammar_doc(_letter()), b'')), (1, None))

    def test_a_hybrid_file_s_table(self):
        """A trailer naming an /XRefStm: its classic table is read first, and refused."""
        pdf = _hole_docs()['a decoy at 10*G'].replace(b'/Root 1 0 R >>', b'/Root 1 0 R /XRefStm 9 >>')
        self.assertEqual(_gate(pdf), (0, ODD_ROW))

    def test_every_subsection(self):
        """The trick row in the second of two subsections, and in the first."""
        pdf = _hole_docs()['a two-part table (0 1 / 1 5)']
        self.assertEqual(_gate(pdf), (0, ODD_ROW))
        plain = _grammar_doc(_letter())
        first = plain.replace(b'xref\n0 6\n0000000000 65535 f \n', b'xref\n0 1\n0000000000\t65535 f \n1 5\n')
        self.assertEqual(_gate(first), (0, ODD_ROW))
        split = plain.replace(b'xref\n0 6\n0000000000 65535 f \n', b'xref\n0 1\n0000000000 65535 f \n1 5\n')
        self.assertEqual(_gate(split), (1, None))


class TheWalkDirectly(SimpleTestCase):
    """`Walk._grammar` and `Walk._gap` on their own, with a meter that records the refusal."""

    class _Refusal(Exception):
        pass

    def _why(self, call, data=b'xref\n0 1\n0000000000 65535 f \ntrailer'):
        meter = mock.Mock()
        meter._refuse.side_effect = self._Refusal
        walk = pdf_xref_rows.Walk(data, meter)
        try:
            call(walk)
        except self._Refusal:
            return meter._refuse.call_args[0][0]
        return None

    def test_rows(self):
        cases = {b'0000000017 00000 n \n': None, b'0000000017 00000 f\r\n': None,
                 b'0000000017 00000 n \r': None, b'00000000170\t0000 n \n'[:20]: pdf_xref_rows.ODD_ROW,
                 b'0000000017 00000 n  ': pdf_xref_rows.ODD_ROW, b'0000000017 00000 n': pdf_xref_rows.ODD_ROW,
                 b'0000000017 00000 q \n': 'object 7 has a cross-reference row of an unknown type'}
        for row, want in cases.items():
            with self.subTest(row=row):
                self.assertEqual(self._why(lambda walk: walk._grammar(row, 7)), want)

    def test_gaps(self):
        data = b'xref\n0 1\n0000000000 65535 f \ntrailer'
        self.assertIsNone(self._why(lambda walk: walk._gap(4, 5, True)))         # '\n'
        self.assertEqual(self._why(lambda walk: walk._gap(4, 4, True)), pdf_xref_rows.ODD_TABLE)
        self.assertIsNone(self._why(lambda walk: walk._gap(4, 4, False)))
        self.assertEqual(self._why(lambda walk: walk._gap(3, 5, False)), pdf_xref_rows.ODD_TABLE)   # 'f\n'
        self.assertEqual(data[3:5], b'f\n')

    def test_no_gap_after_the_count(self):
        """Review round 1: the rows straight after the count ('0 1<row>', '0 0000000001<row>'). The walk refuses the
        table itself; with a line feed there it reads the table."""
        row, tail = b'0000000000 65535 f \n', b'trailer\n<< /Size 1 >>'
        for data in (b'xref\n0 1' + row + tail, b'xref\n0 0000000001' + row + tail):
            with self.subTest(data=data):
                self.assertEqual(self._why(lambda walk: walk._table(4, 0), data), pdf_xref_rows.ODD_TABLE)
        self.assertIsNone(self._why(lambda walk: walk._table(4, 0), b'xref\n0 1\n' + row + tail))
