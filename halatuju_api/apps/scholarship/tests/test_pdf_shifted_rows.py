"""Item 4 batch 2 (TD-NEW-gate-genuine-refusals): the shifted-rows letter.

A genuine offer letter's maker wrote its one cross-reference table as 'xref 1 13' where 'xref 0 13' was meant:
object 0's free row comes first, so every row is labelled one number above its object. The gate refused it
('object 11 has a cross-reference row that is not its one copy'). Probe (pypdf 6.21.4, pypdfium2 4.30), pinned in
`TheReadersOnThisShape`: pypdf sees the table is not zero-indexed and moves each row down to the number whose
header sits at its offset; pdfium finds another number's header under its first row in use and rebuilds its
table from the object headers, keeping the LAST copy of each number. With one copy of every number both read the
same bytes; with a second copy they part (pdfium the last, pypdf the row's). So the gate files the rows under the
number below their label ONLY in that exact shape and only when EVERY row in use sits on the ONE header of that
number (`Walk.one_off_shape`, `Identity._shifted_rows`); anything else is read as written and refused as before.
Every file is built here (`twin`, the letter's structure: CR line ends, one table, no /Prev): rectangles only.
"""
import io
from unittest import mock

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw
from django.test import SimpleTestCase
from pypdf import PdfReader

from apps.scholarship import pdf_layer_guards as guards, pdf_render_check, pdf_xref_rows

LIGHT = b'0 g 72 700 300 1 re f'
SECOND = b'0 g 72 700 300 1 re f\r0 g 72 600 300 1 re f'      # a second copy of the content: two rectangles
SPARE = 5                                                       # an object nothing refers to
SHIFTED_ROW = 'OverBudget: object {} has a cross-reference row that is not its one copy'


def _stream(data):
    return b'<< /Length %d >>\rstream\r' % len(data) + data + b'\rendstream'


def _objects(content):
    """Objects 1-6 with the content stream numbered ``content`` (1 in the letter's shape)."""
    return {
        content: _stream(LIGHT),
        2: b'<< /Type /Page /Parent 3 0 R /MediaBox [0 0 595 842] /Resources << >> /Contents %d 0 R >>' % content,
        3: b'<< /Type /Pages /Kids [2 0 R] /Count 1 >>',
        4: b'<< /Type /Catalog /Pages 3 0 R >>',
        SPARE: b'<< /Spare true >>',
        6: b'<< /Producer (synthetic) >>',
    }


def twin(first=1, rows=None, copy=None, spare_gen=0, subsections=None):
    """The letter's shape: objects 1-6 (root 4, /Info 6), one table 'xref <first> 7' whose rows are object 0's free
    row then objects 1-6, so each sits one label above its object. ``rows(table, off)`` may change the rows (each
    (kind, offset, generation)); ``copy``: a second copy of object 1 ('start' or 'end'); ``spare_gen``: the spare
    object's generation (its header and its row); ``subsections``: split the rows (a list of first numbers, the
    last subsection one row long)."""
    objects = _objects(1)
    out = bytearray(b'%PDF-1.7\r%\xe2\xe3\xcf\xd3\r')
    second = b'1 0 obj\r' + _stream(SECOND) + b'\rendobj\r'
    if copy == 'start':
        out += second
    off = {}
    for num, body in sorted(objects.items()):
        off[num] = len(out)
        out += b'%d %d obj\r' % (num, spare_gen if num == SPARE else 0) + body + b'\rendobj\r'
    if copy == 'end':
        out += second
    table = [('f', 0, 65535)] + [('n', off[n], spare_gen if n == SPARE else 0) for n in sorted(objects)]
    if rows:
        table = rows(table, off)
    return _finish(out, table, subsections or [first])


def _finish(out, table, starts, size=7):
    lines = [b'%010d %05d %s \r' % (a, g, k.encode()) for k, a, g in table]
    cut = [0] + [len(lines) - (len(starts) - 1 - i) for i in range(len(starts) - 1)] + [len(lines)]
    at = len(out)
    out += b'xref\r'
    for i, start in enumerate(starts):
        part = lines[cut[i]:cut[i + 1]]
        out += b'%d %d\r' % (start, len(part)) + b''.join(part)
    out += b'trailer\r<<\r/Size %d\r/Root 4 0 R\r/Info 6 0 R\r>>\rstartxref\r%d\r%%%%EOF\r' % (size, at)
    return bytes(out)


def as_written():
    """'xref 1 7' that is right as written: object 1 free (row labelled 1), objects 2-7 each on its OWN header
    (the content is object 7). The same header words as the letter, but no row is one off."""
    objects = _objects(7)
    out = bytearray(b'%PDF-1.7\r%\xe2\xe3\xcf\xd3\r')
    off = {}
    for num, body in sorted(objects.items()):
        off[num] = len(out)
        out += b'%d 0 obj\r' % num + body + b'\rendobj\r'
    return _finish(out, [('f', 0, 65535)] + [('n', off[n], 0) for n in sorted(objects)], [1], size=8)


def update(pdf):
    """An incremental update: a new object 7 and a newer table, written with the same one-off labels ('xref 8 1'),
    its trailer linked to the old table by /Prev."""
    old = int(pdf[pdf.rindex(b'startxref\r') + 10:pdf.rindex(b'\r%%EOF')])
    out = bytearray(pdf)
    seven = len(out)
    out += b'7 0 obj\r<< /Spare 2 >>\rendobj\r'
    at = len(out)
    out += b'xref\r8 1\r%010d 00000 n \r' % seven
    out += b'trailer\r<<\r/Size 9\r/Root 4 0 R\r/Info 6 0 R\r/Prev %d\r>>\rstartxref\r%d\r%%%%EOF\r' % (old, at)
    return bytes(out)


def _row(label, kind=None, at=None, gen=None):
    """A rows hook changing the row LABELLED ``label`` (in the letter's shape, the row for object label - 1)."""
    def change(table, off):
        k, a, g = table[label - 1]
        table[label - 1] = (kind or k, a if at is None else at(off), g if gen is None else gen)
        return table
    return change


def _verdict(pdf):
    return pdf_render_check.render_refusal(pdf, lambda n: range(min(n, 30)))


def _pdfium_rects(pdf):
    doc = pdfium.PdfDocument(pdf)
    try:
        page = doc[0]
        try:
            return pdfium_raw.FPDFPage_CountObjects(page.raw)
        finally:
            page.close()
    finally:
        doc.close()


def _pypdf_contents(pdf):
    return PdfReader(io.BytesIO(pdf)).pages[0].get_contents().get_data()


class TheReadersOnThisShape(SimpleTestCase):
    """The probe, pinned: what each reader does with a table labelled one above its objects."""

    def test_both_readers_read_each_object_from_its_one_header(self):
        pdf = twin()
        reader = PdfReader(io.BytesIO(pdf))
        self.assertEqual(reader.xref_index, 1)                       # pypdf saw a table not zero-indexed
        heads = {n: pdf.index(b'\r%d 0 obj' % n) + 1 for n in range(1, 7)}
        self.assertEqual(dict(reader.xref[0]), heads)                 # and moved every row down to its object
        self.assertEqual((_pypdf_contents(pdf), _pdfium_rects(pdf)), (LIGHT, 1))

    def test_with_a_second_copy_the_readers_part(self):
        """pdfium rebuilds (the last copy wins: two rectangles); pypdf follows its moved row (the first copy). The
        control: a table written 'xref 0 7' is followed as written by pdfium too, so both read the first copy."""
        self.assertEqual((_pypdf_contents(twin(copy='end')), _pdfium_rects(twin(copy='end'))), (LIGHT, 2))
        self.assertEqual((_pypdf_contents(twin(first=0, copy='end')), _pdfium_rects(twin(first=0, copy='end'))),
                         (LIGHT, 1))

    def test_a_table_right_as_written_is_followed_by_both(self):
        pdf = as_written()
        self.assertEqual((_pypdf_contents(pdf), _pdfium_rects(pdf)), (LIGHT, 1))


class TheGenuineShapePasses(SimpleTestCase):

    def test_the_letters_shape_passes(self):
        self.assertEqual(_verdict(twin()), (1, None))

    def test_the_rows_are_filed_under_their_objects(self):
        reader = guards.GateReader(twin())
        reader.pages[0].get_contents()                                # the rows are read at the first check
        identity = reader._identity
        self.assertEqual(sorted(identity.walk.rows), [0, 1, 2, 3, 4, 5, 6])
        self.assertEqual({kind for _, kind, _, _ in identity.walk.rows[0]}, {'f'})

    def test_without_the_shift_the_letter_is_refused(self):
        """The rule is what lets it through (mutant: no shift)."""
        with mock.patch.object(pdf_xref_rows.Walk, 'shift_down'):
            self.assertEqual(_verdict(twin())[0], 0)

    def test_control_a_zero_indexed_table_passes_as_before(self):
        self.assertEqual(_verdict(twin(first=0)), (1, None))

    def test_control_a_table_right_as_written_passes(self):
        """Not shifted: no row sits on the header below its label. Kills a rule without the every-row-on-the-header-
        below condition (it would move these rows off their own headers)."""
        self.assertEqual(_verdict(as_written()), (1, None))


class HostileNeighboursStayRefused(SimpleTestCase):

    def test_a_second_copy_of_an_object(self):
        """The readers part here (pinned above), so the gate must refuse, wherever the second copy sits."""
        for where in ('start', 'end'):
            with self.subTest(where=where):
                self.assertEqual(_verdict(twin(copy=where))[0], 0)

    def test_one_row_on_its_own_header_among_shifted_rows(self):
        """A partial shift: the row labelled 5 sits on object 5's own header; the rows are read as written."""
        self.assertEqual(_verdict(twin(rows=_row(5, at=lambda off: off[5])))[0], 0)

    def test_a_row_on_another_objects_body(self):
        """The row labelled 6 (object 5's) points at object 4's header, two objects away."""
        self.assertEqual(_verdict(twin(rows=_row(6, at=lambda off: off[4])))[0], 0)

    def test_a_shift_by_two(self):
        self.assertEqual(_verdict(twin(first=2))[0], 0)

    def test_shifted_rows_plus_an_incremental_update(self):
        self.assertEqual(_verdict(update(twin()))[0], 0)

    def test_two_subsections(self):
        """The same rows split '1 6' and '7 1'. Kills a rule that does not ask for ONE table of ONE subsection."""
        self.assertEqual(_verdict(twin(subsections=[1, 7]))[0], 0)

    def test_object_0s_row_in_use(self):
        """The first row in use, on object 1's header: once filed under 0 nothing would check it, and pdfium (its
        first row in use checks out) follows the rows as written. Kills a rule without the free-first-row
        condition."""
        self.assertEqual(_verdict(twin(rows=_row(1, kind='n', at=lambda off: off[1], gen=0)))[0], 0)

    def test_a_free_row_on_the_header_below(self):
        """The spare object's row free (its offset still on the spare header). Kills a rule that takes any row type."""
        self.assertEqual(_verdict(twin(rows=_row(SPARE + 1, kind='f')))[0], 0)

    def test_rows_in_another_generation(self):
        """The spare object and its row in generation 1. Kills a rule that takes any generation."""
        self.assertEqual(_verdict(twin(spare_gen=1))[0], 0)
