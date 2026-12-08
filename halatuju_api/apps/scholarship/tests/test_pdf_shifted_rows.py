"""Item 4 batch 2 (TD-NEW-gate-genuine-refusals): the shifted-rows letter.

A genuine offer letter's maker wrote its one cross-reference table as 'xref 1 13' where 'xref 0 13' was meant:
object 0's free row comes first, so every row is labelled one number above its object. The gate refused it
('object 11 has a cross-reference row that is not its one copy'). Probe (pypdf 6.21.4, pypdfium2 4.30), pinned in
`TheReadersOnThisShape`: pypdf sees the table is not zero-indexed and moves each row down to the number whose
header sits at its offset; pdfium finds another number's header under its first row in use and rebuilds its
table from the object headers, keeping the LAST copy of each number. With one copy of every number, its header
outside strings and stream data, both read the same bytes; with a second copy they part (pdfium the last, pypdf the
row's). So the gate files the rows under the number below their label ONLY in that exact shape and only when EVERY
row in use sits on the ONE header of that number (`Walk.one_off_shape`, `Identity._shifted_rows`); anything else
is read as written and refused as before. A header inside a string or a stream's data is still one header to the
gate, so such a file passes the gate while pdfium's rebuild never finds that object: the copy read
(`pdf_rebuild_text`) is what keeps its text out (`HiddenHeaderTests`, review round 1).
Review round 2: the gate's row models read a row's offset from its first 10 bytes, pdfium reads digits on. A digit
at byte 10 moved pdfium's offset, so pdfium kept the table as written while the gate shifted it. The shape now asks
for a PLAIN table byte for byte (`PlainTableTests`), and a shifted file pdfium does not rebuild has every judged
page hidden (`PdfiumKeptTheTableTests`).
TD-948: every classic table on every route now meets one row grammar (`pdf_xref_rows.Walk._grammar`), which refuses
the odd rows below before the shape is weighed; the round 2 checks are shown with it off (`_grammar_off`).
Every file is built here (`twin`, the letter's structure: CR line ends, one table, no /Prev): rectangles only.
"""
import io
from unittest import mock

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw
from django.test import SimpleTestCase
from pypdf import PdfReader

from apps.scholarship import (pdf_layer_guards as guards, pdf_object_identity, pdf_pdfium_check, pdf_render_check,
                              pdf_xref_rows)
from apps.scholarship.tests import test_rebuild_hidden as hidden
from apps.scholarship.tests._pdf_generations import gen_stream

LIGHT = b'0 g 72 700 300 1 re f'
SECOND = b'0 g 72 700 300 1 re f\r0 g 72 600 300 1 re f'      # a second copy of the content: two rectangles
SPARE = 5                                                       # an object nothing refers to
SHIFTED_ROW = 'OverBudget: object {} has a cross-reference row that is not its one copy'
ODD_ROW = 'OverBudget: ' + pdf_xref_rows.ODD_ROW                # TD-948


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


def second_section(pdf, new_page=False):
    """Review round 1: an incremental update whose newer table is ALSO written one off ('xref 1 3': object 0's free
    row, then object 1's and object 2's rows), its trailer linked to the old 'xref 1 7' by /Prev. ``new_page``: a
    new copy of object 2 (the page) is written and its row points there (the reviewer's shape); else both rows
    point at the old headers again (no new copy: a section that only re-lists)."""
    old = int(pdf[pdf.rindex(b'startxref\r') + 10:pdf.rindex(b'\r%%EOF')])
    out = bytearray(pdf)
    one, two = pdf.index(b'\r1 0 obj') + 1, pdf.index(b'\r2 0 obj') + 1
    if new_page:
        two = len(out)
        out += (b'2 0 obj\r<< /Type /Page /Parent 3 0 R /MediaBox [0 0 595 842] /Resources << >> /Contents 1 0 R >>'
                b'\rendobj\r')
    at = len(out)
    out += b'xref\r1 3\r%010d 65535 f \r%010d 00000 n \r%010d 00000 n \r' % (0, one, two)
    out += b'trailer\r<<\r/Size 7\r/Root 4 0 R\r/Info 6 0 R\r/Prev %d\r>>\rstartxref\r%d\r%%%%EOF\r' % (old, at)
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
    contents = PdfReader(io.BytesIO(pdf)).pages[0].get_contents()
    return None if contents is None else contents.get_data()


class _Meter:
    """The walk's meter, for direct tests of `Walk` (no budget; a refusal fails the test)."""

    def charge(self, units):
        pass

    def _refuse(self, why):
        raise AssertionError(why)


def _walk(pdf):
    """Every row of ``pdf`` as the gate's walk reads it, nothing shifted yet."""
    walk = pdf_xref_rows.Walk(pdf, _Meter())
    walk.run(pdf_xref_rows.pdfium_startxref(pdf))
    return walk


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

    def test_object_0s_free_row_in_generation_0_parts_them(self):
        """Review round 1: the first row free but in generation 0. pypdf finds no content (object 1 is null to it);
        pdfium rebuilds and draws it. Why the rule asks for generation 65535 (`HostileNeighboursStayRefused`)."""
        pdf = twin(rows=_row(1, gen=0))
        self.assertEqual((_pypdf_contents(pdf), _pdfium_rects(pdf)), (None, 1))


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

    def test_object_0s_free_row_with_an_offset(self):
        """Review round 1, mutant a: the free first row's offset is object 1's header, not 0. The readers still
        agree here (pdfium rebuilds either way, both read the light page), so this condition only keeps the rule
        narrow to the letter's shape; without it this file would pass. Pinned: refused, rows read as written."""
        self.assertEqual(_verdict(twin(rows=_row(1, at=lambda off: off[1]))), (0, SHIFTED_ROW.format(4)))

    def test_object_0s_free_row_in_generation_0(self):
        """Review round 1, mutant b: the free first row in generation 0. The readers part (pinned in
        `TheReadersOnThisShape`). The rule's own refusal (rows read as written, object 4 not on its one copy) is
        pinned exactly: without the generation condition the file is still refused, but only later and by another
        guard ('object 1 exists but the gate did not read it'), so this assertion fails under that mutant."""
        self.assertEqual(_verdict(twin(rows=_row(1, gen=0))), (0, SHIFTED_ROW.format(4)))

    def test_two_sections_both_written_one_off(self):
        """Review round 1, mutant c: a newer table also written 'xref 1 3', /Prev to the old 'xref 1 7'. The rule
        asks for ONE section, so the rows are read as written and refused. With a new copy of the page (the
        reviewer's shape) a rule that judged only the newest (or only the oldest) section is still refused (the page's
        second copy stops the shift); a section that only re-lists the old headers would pass under such a rule, so that
        one kills it at the gate."""
        for new_page in (True, False):
            with self.subTest(new_page=new_page):
                self.assertEqual(_verdict(second_section(twin(), new_page)), (0, SHIFTED_ROW.format(4)))


class ShapeUnitTests(SimpleTestCase):
    """Review round 1: each condition of `Walk.one_off_shape` and the one-copy condition of `Identity._on_header`,
    tested directly (a condition another guard backs up in the whole gate dies here when it is removed)."""

    def test_the_letters_shape(self):
        self.assertTrue(_walk(twin()).one_off_shape())

    def test_the_free_row_must_be_at_offset_0(self):
        self.assertFalse(_walk(twin(rows=_row(1, at=lambda off: off[1]))).one_off_shape())

    def test_the_free_row_must_be_in_generation_65535(self):
        self.assertFalse(_walk(twin(rows=_row(1, gen=0))).one_off_shape())

    def test_one_section_only(self):
        """Every section is judged, not only the newest or the oldest one."""
        for new_page in (True, False):
            with self.subTest(new_page=new_page):
                walk = _walk(second_section(twin(), new_page))
                self.assertEqual(walk.sections, [[1], [1]])
                self.assertFalse(walk.one_off_shape())

    def test_a_row_sits_on_a_header_only_when_that_number_has_one_copy(self):
        """A backstop in the whole gate (`check` refuses a number with two copies, 'more than one copy', whenever
        pypdf looks it up), killed here: with two copies of object 1, no row sits on either."""
        pdf = twin(copy='end')
        first, last = pdf.index(b'\r1 0 obj') + 1, pdf.rindex(b'\r1 0 obj') + 1
        identity = pdf_object_identity.Identity(None)
        identity.data = pdf
        identity.headers = {1: {first: 0}}
        self.assertTrue(identity._on_header(1, first, 0))                  # control: one copy
        identity.headers = {1: {first: 0, last: 0}}
        self.assertEqual((identity._on_header(1, first, 0), identity._on_header(1, last, 0)), (False, False))


def _shifted_doc(wrap, mode):
    """`test_rebuild_hidden`'s file (object 6 plain, in a string or in another stream's data) with its table
    written 'xref 1 7': no long tail, so pdfium rebuilds only because the rows are one off."""
    pdf = hidden._doc(wrap, mode)
    assert pdf.count(b'xref\n0 7\n') == 1
    return pdf.replace(b'xref\n0 7\n', b'xref\n1 7\n')


class HiddenHeaderTests(SimpleTestCase):
    """Review round 1: the shifted route's mirror of `test_rebuild_hidden.LongTailHiddenObjectTests`. Object 6's
    only header sits inside a string or a stream's data. The gate's scan still counts it as object 6's one header, so
    the rows shift and the gate passes; pypdf reads object 6 (FAKEWORD) and pdfium, rebuilt, never finds it. The copy
    read (`pdf_rebuild_text`, pdfium's own word that it rebuilt) must keep FAKEWORD out of everything read."""

    def test_hidden_object_is_never_trusted(self):
        for mode in ('array', 'form'):
            for wrap in ('string', 'stream'):
                with self.subTest(mode=mode, wrap=wrap):
                    pdf = _shifted_doc(wrap, mode)
                    self.assertIsNotNone(pdf_xref_rows.pdfium_startxref(pdf))      # not the long-tail route
                    self.assertTrue(_walk(pdf).one_off_shape())
                    hidden._fresh()
                    self.assertEqual(_verdict(pdf), (1, None))                     # the gate passes it
                    text, drawn, layout = hidden._read(pdf)
                    self.assertNotIn('FAKEWORD', text + layout)
                    if mode == 'array':          # the copy: pdfium's one stream, what it draws, is read
                        self.assertEqual(text, 'GENUINE LETTER TEXT HERE')
                        self.assertTrue(drawn)
                    else:                        # the copy's page runs a form pdfium never found: hidden
                        self.assertEqual(text, '')
                        self.assertFalse(drawn)

    def test_plain_shifted_file_keeps_its_text(self):
        """Control: object 6 written plainly; pdfium's rebuild finds it, so both words are read."""
        for mode in ('array', 'form'):
            with self.subTest(mode=mode):
                pdf = _shifted_doc(None, mode)
                hidden._fresh()
                self.assertEqual(_verdict(pdf), (1, None))
                text, drawn, _ = hidden._read(pdf)
                self.assertIn('GENUINE', text)
                self.assertIn('FAKEWORD', text)
                self.assertTrue(drawn)


def digit_at_10(eol=b'\n', trick=(2, 4, 6, 8, 10)):
    """Review round 2, the reviewer's file. A table 'xref 1 12' whose row labelled k sits on object k-1's header to
    the gate. Each row in ``trick`` is written '%010d' % G, then '0', a tab and '0000': offset G and generation 0 to
    the gate's row models, but offset 10*G to pdfium (atoi64 reads the 11 digits), and 10*G is object k's OWN header.
    So pdfium's first row in use checks out and it keeps the table as written. Objects 1, 3, 5, 7 and 9 are fillers
    (each after a run of spaces, where G falls); 2 is the catalogue, 4 the pages, 6 the page, 8 the seen text, 10 the
    font, 11 FAKEWORD (a second /Contents stream). pypdf files the plain rows one down and reads every object."""
    out = bytearray(b'%PDF-1.4' + eol)
    off, runs = {}, {}
    for f in (1, 3, 5, 7, 9):
        runs[f] = len(out)
        out += b' ' * 40
        off[f] = len(out)
        out += b'%d 0 obj' % f + eol + b'<< /F %d >>' % f + eol + b'endobj' + eol
    needed = {
        2: b'<< /Type /Catalog /Pages 4 0 R >>',
        4: b'<< /Type /Pages /Kids [6 0 R] /Count 1 >>',
        6: (b'<< /Type /Page /Parent 4 0 R /MediaBox [0 0 300 200] /Resources << /Font << /F1 10 0 R >> >> '
            b'/Contents [8 0 R 11 0 R] >>'),
        8: gen_stream(hidden.SEEN),
        10: hidden.FONT,
    }
    g = {}
    for k in (2, 4, 6, 8, 10):
        here = len(out)
        if k in trick:
            g[k] = max(runs[k - 1], -(-here // 10))
            assert g[k] <= off[k - 1]
            out += b' ' * (10 * g[k] - here)
        off[k] = len(out)
        out += b'%d 0 obj' % k + eol + needed[k] + eol + b'endobj' + eol
    off[11] = len(out)
    out += b'11 0 obj' + eol + gen_stream(hidden.FAKE) + eol + b'endobj' + eol
    tail = b' ' + eol if len(eol) == 1 else eol
    rows = [b'%010d 65535 f' % 0 + tail]
    for label in range(2, 13):
        rows.append(b'%010d0\t0000 n' % g[label] + tail if label in g else b'%010d 00000 n' % off[label - 1] + tail)
    assert all(len(r) == 20 for r in rows)
    at = len(out)
    out += b'xref' + eol + b'1 %d' % len(rows) + eol + b''.join(rows)
    out += b'trailer' + eol + b'<< /Size 12 /Root 2 0 R >>' + eol
    out += b'startxref' + eol + b'%d' % at + eol + b'%%EOF' + eol
    return bytes(out)


def _swap_row(pdf, label, row):
    """``pdf`` (a `twin`) with the row LABELLED ``label`` replaced by the raw bytes ``row`` (20 bytes)."""
    assert len(row) == 20
    head = pdf.index(b'\rxref\r1 7\r')                                  # not 'startxref'
    at = head + len(b'\rxref\r1 7\r') + 20 * (label - 1)
    assert pdf[at:at + 20].endswith(b' \r')
    return pdf[:at] + row + pdf[at + 20:]


def _head(pdf, n):
    """Object ``n``'s header offset in a `twin`."""
    return pdf.index(b'\r%d 0 obj' % n) + 1


def _checks_off():
    """The round 2 checks switched off (the hole reopened): every table plain, no row ever skipped; the TD-948 row
    grammar off too (it would refuse these rows first)."""
    never = property(lambda walk: False, lambda walk, value: None)
    return mock.patch.multiple(pdf_xref_rows.Walk, create=True, _plain_table=lambda walk: True, skipped=never,
                               _grammar=lambda walk, row, num: None, _gap=lambda walk, start, end, needed: None)


def _grammar_off():
    """TD-948's row grammar switched off, the round 2 checks left on: what they still refuse on their own."""
    return mock.patch.multiple(pdf_xref_rows.Walk, _grammar=lambda walk, row, num: None,
                               _gap=lambda walk, start, end, needed: None)


def _pdfium_kept_the_table(pdf):
    doc = pdfium.PdfDocument(pdf)
    try:
        return pdfium_raw.FPDF_DocumentHasValidCrossReferenceTable(doc.raw) == 1
    finally:
        doc.close()


class PlainTableTests(SimpleTestCase):
    """Review round 2: the shape asks for a plain table, read from its raw bytes (`Walk._plain_table`)."""

    def test_the_digit_at_byte_10_file_is_refused(self):
        """LF, CR and CRLF row ends. The probe pinned: pdfium keeps the table as written, and every other condition
        of the shape holds (the hole: with the round 2 checks off the shape fired). Each check alone refuses it: the
        table is not plain, and the tricked rows are ones the gate's model of pypdf cannot split."""
        for eol in (b'\n', b'\r', b'\r\n'):
            with self.subTest(eol=eol):
                pdf = digit_at_10(eol)
                self.assertTrue(_pdfium_kept_the_table(pdf))
                self.assertEqual(_verdict(pdf), (0, ODD_ROW))           # TD-948: the row grammar refuses it first
                with _grammar_off():
                    walk = _walk(pdf)
                    self.assertEqual((walk.one_off_shape(), walk._plain_table(), walk.skipped), (False, False, True))
                    walk.skipped = False
                    self.assertFalse(walk.one_off_shape())
                    self.assertEqual(_verdict(pdf)[0], 0)
                with _checks_off():
                    self.assertTrue(_walk(pdf).one_off_shape())

    def test_control_the_same_file_with_plain_rows_passes(self):
        """No row tricked: pdfium rebuilds, both read every object (FAKEWORD is a plain second stream here)."""
        pdf = digit_at_10(trick=())
        self.assertFalse(_pdfium_kept_the_table(pdf))
        self.assertTrue(_walk(pdf).one_off_shape())
        self.assertEqual(_verdict(pdf), (1, None))

    def _refused(self, pdf, first=ODD_ROW):
        """Refused for ``first`` (TD-948: most of these rows are outside the row grammar). With the grammar off: not
        plain (pinned on its own: most such rows are also ones pypdf's model skips), not the shape, and the rows read
        as written are refused."""
        self.assertEqual(_verdict(pdf), (0, first))
        with _grammar_off():
            walk = _walk(pdf)
            self.assertEqual((walk._plain_table(), walk.one_off_shape()), (False, False))
            self.assertEqual(_verdict(pdf), (0, SHIFTED_ROW.format(4)))

    def test_byte_10_must_be_a_space(self):
        """A tab, a digit (11 digits, the 5-digit generation cut to 4) and a NUL at byte 10 of the row for object 4."""
        pdf = twin()
        at = _head(pdf, 4)
        for row in (b'%010d\t00000 n \r' % at, b'%011d 0000 n \r' % at, b'%010d\x0000000 n \r' % at):
            with self.subTest(row=row):
                self._refused(_swap_row(pdf, 5, row))

    def test_byte_16_must_be_a_space(self):
        pdf = twin()
        at = _head(pdf, 4)
        for row in (b'%010d 00000\tn \r' % at, b'%010d 000000n \r' % at):
            with self.subTest(row=row):
                self._refused(_swap_row(pdf, 5, row))

    def test_the_generation_is_five_plain_digits(self):
        """'+0000' is generation 0 to the gate's model of pdfium and a row pypdf's model cannot split."""
        pdf = twin()
        at = _head(pdf, 4)
        for row in (b'%010d +0000 n \r' % at, b'%010d 0000a n \r' % at, b'%010d  0000 n \r' % at):
            with self.subTest(row=row):
                self._refused(_swap_row(pdf, 5, row))

    def test_the_offset_is_ten_plain_digits(self):
        pdf = twin()
        at = _head(pdf, 4)
        for row in (b'+%09d 00000 n \r' % at, b' %09d 00000 n \r' % at):
            with self.subTest(row=row):
                self._refused(_swap_row(pdf, 5, row))

    def test_one_line_end_throughout(self):
        """The genuine files end every line with CR ('n \\r'); a row ending ' \\n' or '\\r\\n' among them, or the
        kind byte not 'n' or 'f', is not the shape."""
        pdf = twin()
        at = _head(pdf, 4)
        unknown = 'OverBudget: object 5 has a cross-reference row of an unknown type'      # TD-948, at the walk
        for row, first in ((b'%010d 00000 n \n' % at, SHIFTED_ROW.format(4)),
                           (b'%010d 00000 n\r\n' % at, SHIFTED_ROW.format(4)), (b'%010d 00000 N \r' % at, unknown)):
            with self.subTest(row=row):
                self._refused(_swap_row(pdf, 5, row), first)

    def test_the_header_lines_are_plain(self):
        pdf = twin()
        heads = (b'xref\r01 7\r', b'xref\r1  7\r', b'xref \r1 7\r', b'xref\r1 7 \r', b'xref\n1 7\r', b'xref\r\n1 7\r')
        for head in heads:
            with self.subTest(head=head):
                self.assertFalse(_walk(pdf.replace(b'xref\r1 7\r', head)).one_off_shape())

    def test_the_count_line_ends_as_the_xref_line_does(self):
        """Review round 3: LF rows under a head whose count line ends in CR. The rows agree with the first line end,
        so only the head's own second line end refuses it (the CR-rows case above is refused by its rows too)."""
        pdf = _shifted_doc(None, 'array')
        self.assertTrue(_walk(pdf).one_off_shape())
        self.assertEqual(pdf.count(b'xref\n1 7\n'), 1)
        walk = _walk(pdf.replace(b'xref\n1 7\n', b'xref\n1 7\r'))
        self.assertEqual((walk._plain_table(), walk.one_off_shape()), (False, False))

    def test_trailer_right_after_the_last_row(self):
        pdf = twin()
        self._refused(pdf.replace(b'trailer\r', b' \rtrailer\r'), SHIFTED_ROW.format(4))

    def test_the_genuine_line_ends_are_plain(self):
        """CR throughout (the genuine files, `twin`) and LF throughout (the PDF standard's other one-byte end)."""
        self.assertTrue(_walk(twin()).one_off_shape())
        self.assertTrue(_walk(_shifted_doc(None, 'array')).one_off_shape())

    def test_a_row_pypdfs_model_cannot_split_is_not_the_shape(self):
        """The walk marks it (`skipped`); the shape then fails on that alone (a direct test: in a plain table no row
        is skipped, so the plain-table check would refuse first)."""
        with _grammar_off():                                            # TD-948 refuses this row first
            walk = _walk(_swap_row(twin(), 5, b'%010d\t00000 n \r' % _head(twin(), 4)))
        self.assertTrue(walk.skipped)
        walk = _walk(twin())
        self.assertFalse(walk.skipped)
        walk.skipped = True
        self.assertFalse(walk.one_off_shape())

    def test_one_table_only(self):
        walk = _walk(twin())
        walk.tables.append(walk.tables[0])
        self.assertFalse(walk._plain_table())


class GenerationTests(SimpleTestCase):
    """Review round 2: the mutant '`_on_header` ignores the generation' survived. A header in generation 1 under a
    row in generation 0 must not take the row."""

    def test_a_header_in_another_generation_under_a_row_in_generation_0(self):
        """The spare object's header is '5 1 obj', its row (labelled 6) in generation 0: every row is in generation
        0, so the shape holds, but the row is not on the header below in its generation. Rows read as written."""
        pdf = twin(spare_gen=1, rows=_row(SPARE + 1, gen=0))
        self.assertTrue(_walk(pdf).one_off_shape())
        self.assertEqual(_verdict(pdf), (0, SHIFTED_ROW.format(4)))

    def test_on_header_needs_the_same_generation(self):
        pdf = twin(spare_gen=1)
        at = pdf.index(b'\r%d 1 obj' % SPARE) + 1
        identity = pdf_object_identity.Identity(None)
        identity.data = pdf
        identity.headers = {SPARE: {at: 1}}
        self.assertEqual((identity._on_header(SPARE, at, 1), identity._on_header(SPARE, at, 0)), (True, False))


class PdfiumKeptTheTableTests(SimpleTestCase):
    """Review round 2, belt and braces: the gate shifted the rows (`Walk.shifted`) but pdfium says it kept the table
    as written (its valid-table word, 'own' False): `pdf_pdfium_check.judge_pages` hides every judged page. Shown
    with the round 2 checks of the shape switched off (`_checks_off`: the hole they close reopened)."""

    def test_every_page_is_hidden(self):
        pdf = digit_at_10()
        with _checks_off():
            self.assertEqual(_verdict(pdf), (1, None))                    # the gate alone would pass it
            text, drawn, layout = hidden._read(pdf)
        self.assertNotIn('FAKEWORD', text + layout)
        self.assertEqual((text, drawn, layout), ('', False, ''))

    def test_control_without_the_check_fakeword_is_read(self):
        """Why the check is there: with it off too, pypdf's FAKEWORD reaches the text pdfium never draws."""
        pdf = digit_at_10()
        with _checks_off(), mock.patch.object(pdf_pdfium_check, '_shifted', return_value=False):
            text, _, _ = hidden._read(pdf)
        self.assertIn('FAKEWORD', text)

    def test_a_shifted_file_pdfium_rebuilds_is_not_hidden(self):
        """pdfium's own word that it rebuilt: the check stays quiet (the plain shifted file keeps its text)."""
        pdf = _shifted_doc(None, 'array')
        self.assertFalse(_pdfium_kept_the_table(pdf))
        text, drawn, _ = hidden._read(pdf)
        self.assertIn('GENUINE', text)
        self.assertTrue(drawn)
