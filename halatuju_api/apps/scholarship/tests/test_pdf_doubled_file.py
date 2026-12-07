"""Item 4 batch 3: a file written twice (`pdf_doubled_file`).

A genuine letter (case 1069) is one whole PDF, A, written twice: A + B, halves of equal length, B equal to A except
each in-use row's offset and the startxref number, which are A's plus len(A). The gate read the whole file and saw
two copies of each object, so it refused. The rule reads such a file as A, on BOTH readers, only when every
condition holds; any other file is read whole, exactly as before (`_today`: the gate with the rule switched off).
Every file is built here (`doubled`): one page with one word, CR LF line ends, one table, no /Prev.
"""
import io
from unittest import mock

import pypdfium2 as pdfium
from django.test import SimpleTestCase
from pypdf import PdfReader

from apps.scholarship import (pdf_doubled_file as doubled_file, pdf_layer_guards as guards, pdf_pages,
                              pdf_rebuild_text, pdf_render_check, pdf_rules_pages, pdf_xref_rows, pdfium_run,
                              spm_cert_parse)

WORD = b'Doubled'
ROW = b'%010d 00000 n\r\n'
NOT_ONE_COPY = 'OverBudget: object {} has a cross-reference row that is not its one copy'


def half(base=0, word=WORD, pad=1500, extra_obj=b'', extra_trailer=b'', row=ROW, nudge=None, sx_nudge=0, tail=b'\r\n',
         lead=b'', early=b'', rows=7, size=None, after=b'\r\n', head=(b'\r\n', b'\r\n'), ends=(b'\r\n', b'\r\n'),
         sx=b'%d', free=b'0000000000 65535 f\r\n', pin=None, first=b'0', head_n=None, tsep=b'\r\n', key0=b'',
         eof=b'%%EOF', gap=b''):
    """One whole PDF whose offsets count from ``base`` (the bytes written before it). ``pad`` keeps the startxref
    number at four digits in both halves. ``nudge``: {object: added to its row's offset}; ``sx_nudge``: added to
    the startxref number; ``row``: the in-use row's format; ``lead``: bytes before '%PDF-' (counted); ``early``:
    bytes written before object 1. Review round 1: ``rows`` (N), ``size`` (the trailer's /Size, bytes; N when
    None), ``after`` (between the trailer's '>>' and 'startxref'), ``head`` (the table head's line end), ``ends``
    (the line ends after 'startxref' and after its number), ``sx`` (the startxref number's format), ``free`` (row
    0), ``pin`` ({object: its row's offset counted from ``base``}). ``head``: the line ends after 'xref' and after
    '0 N'. Review round 2: ``first`` (the subsection's first object), ``head_n`` (N as written in the head; N when
    None), ``tsep`` (between 'trailer' and '<<'), ``key0`` (written first in the trailer's dictionary), ``eof``
    (the end marker), ``gap`` (between the last row and 'trailer')."""
    content = b'BT /F1 24 Tf 72 700 Td (%s) Tj ET' % word
    objects = {
        1: b'<< /Length %d >>\r\nstream\r\n' % len(content) + content + b'\r\nendstream',
        2: b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        3: b'<< /Type /Catalog /Pages 4 0 R >>',
        4: b'<< /Type /Pages /Kids [5 0 R] /Count 1 >>',
        5: b'<< /Type /Page /Parent 4 0 R /MediaBox [0 0 612 792] /Contents 1 0 R '
           b'/Resources << /Font << /F1 2 0 R >> >> >>',
        6: b'<< /Producer (%s) %s>>' % (b'x' * pad, extra_obj),
    }
    out = bytearray(lead + b'%PDF-1.4\r\n%\xe2\xe3\xcf\xd3\r\n' + early)
    offs = {}
    for num, body in sorted(objects.items()):
        offs[num] = base + len(out)
        out += b'%d 0 obj\r\n' % num + body + b'\r\nendobj\r\n'
    at = base + len(out)
    out += b'xref' + head[0] + first + b' ' + (b'%d' % rows if head_n is None else head_n) + head[1] + free
    out += b''.join(row % (base + pin[n] if n in (pin or {}) else offs[n] + (nudge or {}).get(n, 0))
                    for n in range(1, rows)) + gap
    out += b'trailer' + tsep + b'<< %s/Size %s /Info 6 0 R /Root 3 0 R %s>>' % (
        key0, b'%d' % rows if size is None else size, extra_trailer)
    out += after + b'startxref' + ends[0] + sx % (at + sx_nudge) + ends[1] + eof
    return bytes(out + tail)


def pages_half(base=0, pages=40, pad=6000):
    """One whole PDF of ``pages`` pages sharing one content stream (objects 6 on are the pages, N = 6 + pages);
    ``pad`` keeps the startxref number at five digits in both halves."""
    content = b'BT /F1 24 Tf 72 700 Td (%s) Tj ET' % WORD
    objects = {
        1: b'<< /Length %d >>\r\nstream\r\n' % len(content) + content + b'\r\nendstream',
        2: b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        3: b'<< /Type /Catalog /Pages 4 0 R >>',
        4: b'<< /Type /Pages /Kids [%s] /Count %d >>' % (b' '.join(b'%d 0 R' % (6 + i) for i in range(pages)), pages),
        5: b'<< /Producer (%s) >>' % (b'x' * pad),
    }
    for i in range(pages):
        objects[6 + i] = (b'<< /Type /Page /Parent 4 0 R /MediaBox [0 0 612 792] /Contents 1 0 R '
                          b'/Resources << /Font << /F1 2 0 R >> >> >>')
    out, offs = bytearray(b'%PDF-1.4\r\n%\xe2\xe3\xcf\xd3\r\n'), {}
    for num, body in sorted(objects.items()):
        offs[num] = base + len(out)
        out += b'%d 0 obj\r\n' % num + body + b'\r\nendobj\r\n'
    n, at = 6 + pages, base + len(out)
    out += b'xref\r\n0 %d\r\n0000000000 65535 f\r\n' % n + b''.join(ROW % offs[k] for k in range(1, n))
    out += b'trailer\r\n<< /Size %d /Info 5 0 R /Root 3 0 R >>\r\nstartxref\r\n%d\r\n%%%%EOF\r\n' % (n, at)
    return bytes(out)


def rebuild_recipe(base=0):
    """The round 1 reviewer's file: A's table holds row 0 only (N = 1), a stray '( << >>' follows the trailer, and
    object 7's stream data holds ') 9 0 obj ... (Forged) Tj ... endobj'. On the whole file pdfium rebuilt and read
    the string from A's tail into B, then found object 9 ("Doubled" and "Forged")."""
    content, forged = b'BT /F1 24 Tf 72 700 Td (%s) Tj ET' % WORD, b'BT /F1 24 Tf 72 600 Td (Forged) Tj ET'
    hidden = (b'junk ) 9 0 obj\r\n<< /Length %d >>\r\nstream\r\n' % len(forged) + forged
              + b'\r\nendstream\r\nendobj\r\n')
    objects = {
        1: b'<< /Length %d >>\r\nstream\r\n' % len(content) + content + b'\r\nendstream',
        2: b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        3: b'<< /Type /Catalog /Pages 4 0 R >>',
        4: b'<< /Type /Pages /Kids [5 0 R] /Count 1 >>',
        5: b'<< /Type /Page /Parent 4 0 R /MediaBox [0 0 612 792] /Contents [1 0 R 9 0 R] '
           b'/Resources << /Font << /F1 2 0 R >> >> >>',
        6: b'<< /Producer (%s) >>' % (b'x' * 1500),
        7: b'<< /Length %d >>\r\nstream\r\n' % len(hidden) + hidden + b'\r\nendstream',
    }
    out = bytearray(b'%PDF-1.4\r\n%\xe2\xe3\xcf\xd3\r\n')
    for num, body in sorted(objects.items()):
        out += b'%d 0 obj\r\n' % num + body + b'\r\nendobj\r\n'
    at = base + len(out)
    out += b'xref\r\n0 1\r\n0000000000 65535 f\r\ntrailer\r\n<< /Size 10 /Root 3 0 R >>\r\n( << >>\r\n'
    out += b'startxref\r\n%d\r\n%%%%EOF\r\n' % at
    return bytes(out)


def doubled(second=None, **kw):
    """A + B: B is ``half`` counted from len(A) with the same arguments, then ``second``'s changes."""
    a = half(**kw)
    return a + half(len(a), **{**kw, **(second or {})})


def eighth(header):
    """``half`` arguments for N = 8: an eighth object, written with ``header``, first in the file (offset 17), and
    row 7 pointing at it. So A has exactly N-1 headers."""
    return {'rows': 8, 'pin': {7: 17}, 'early': header + b'\r\n<< >>\r\nendobj\r\n'}


def big_table(rows):
    """A whole PDF of no pages with a table of ``rows`` rows, every row in use pointing at offset 9; for the row
    cap only (`_one_table`, never the gate)."""
    a = bytearray(b'%PDF-1.4\n%\n')
    start = len(a)
    a += b'xref\n0 %d\n0000000000 65535 f\r\n' % rows + b'0000000009 00000 n\r\n' * (rows - 1)
    a += b'trailer\n<< /Size %d >>\nstartxref\n%d\n%%%%EOF\n' % (rows, start)
    return bytes(a)


def _verdict(data):
    return pdf_render_check.render_refusal(data, lambda n: range(min(n, 30)))[1]


def _today(data):
    """The gate's verdict with the rule switched off (before batch 3)."""
    doubled_file.memo_clear()
    with mock.patch.object(guards, 'gate_bytes', pdf_xref_rows.bom_frame):
        return _verdict(data)


class _Clean(SimpleTestCase):
    def setUp(self):
        doubled_file.memo_clear()
        self.addCleanup(doubled_file.memo_clear)


class GenuineShapeTests(_Clean):
    def test_built_like_the_letter(self):
        """Equal halves, B differs from A in the six offsets and the startxref number only; refused before."""
        data = doubled()
        a, b = data[:len(data) // 2], data[len(data) // 2:]
        self.assertEqual(len(a), len(b))
        diff = sum(x != y for x, y in zip(a, b))
        self.assertGreater(diff, 0)
        self.assertLessEqual(diff, 7 * 10)
        self.assertIn(_today(data), [NOT_ONE_COPY.format(i) for i in range(1, 7)])

    def test_read_as_its_first_half(self):
        data = doubled()
        a = data[:len(data) // 2]
        self.assertEqual(doubled_file.first_half(data), a)
        self.assertIsNone(_verdict(data))
        self.assertEqual(doubled_file.gate_bytes(data), (a, False))
        self.assertEqual(doubled_file.pdfium_bytes(data), a)

    def test_the_readers_agree(self):
        """pypdf of the whole file (it follows table B) == pypdf of A == pdfium of A == the gate's text layer."""
        data = doubled()
        a = data[:len(data) // 2]
        whole = PdfReader(io.BytesIO(data)).pages[0].extract_text().strip()
        first = PdfReader(io.BytesIO(a)).pages[0].extract_text().strip()
        doc = pdfium.PdfDocument(a)
        try:
            page = doc[0]
            tp = page.get_textpage()
            drawn = tp.get_text_range().strip()
            tp.close()
            page.close()
        finally:
            doc.close()
        self.assertEqual(whole, WORD.decode())
        self.assertEqual(first, whole)
        self.assertEqual(drawn, whole)
        pdfium_run.memo_clear()
        pdf_pages._layer_memo_clear()
        self.assertEqual(pdf_pages.pdf_text_layer(data).strip(), whole)

    def test_every_entry_point_reads_the_first_half(self):
        """The gate's reader and every pdfium child see len(A) bytes only, and the rebuild model is A's."""
        data = doubled()
        n = len(data) // 2
        seen, spawned, real_spawn = [], [], pdfium_run._spawn

        class Counted(guards._CountedBytes):
            def __init__(self, raw, *args, **kwargs):
                seen.append(len(raw))
                super().__init__(raw, *args, **kwargs)

        def spawn(raw, ops, *args, **kwargs):
            spawned.append((len(raw), [op.get('max_copy') for op in ops if op.get('op') == 'letters']))
            return real_spawn(raw, ops, *args, **kwargs)

        pdfium_run.memo_clear()
        pdf_pages._layer_memo_clear()
        with mock.patch.object(guards, '_CountedBytes', Counted), mock.patch.object(pdfium_run, '_spawn', spawn):
            self.assertTrue(pdf_pages.first_page_drawn(data))
            self.assertIn(WORD.decode(), pdf_pages.pdf_text_layer(data))
            self.assertIn(WORD.decode(), pdf_rules_pages.pdf_page1_layout(data))
            words = spm_cert_parse._pdf_words(data)
            self.assertIs(pdf_rebuild_text.copy_source(data), data)
        self.assertTrue(words)
        self.assertEqual(pdf_rebuild_text.save_op(data)['max_copy'], pdf_rebuild_text.max_copy(n))
        self.assertTrue(seen)
        self.assertEqual(set(seen), {n})
        self.assertTrue(spawned)
        self.assertEqual({size for size, _ in spawned}, {n})
        self.assertEqual({m for _, caps in spawned for m in caps if m is not None}, {pdf_rebuild_text.max_copy(n)})


def _pdfium_text(data):
    doc = pdfium.PdfDocument(data)
    try:
        page = doc[0]
        tp = page.get_textpage()
        text = tp.get_text_range().strip()
        tp.close()
        page.close()
        return text
    finally:
        doc.close()


class _AsToday(_Clean):
    def assert_as_today(self, data):
        """Not read as a first half, and the gate's verdict is exactly today's, a refusal."""
        self.assertIsNone(doubled_file.first_half(data))
        before = _today(data)
        doubled_file.memo_clear()
        self.assertIsNotNone(before)
        self.assertEqual(_verdict(data), before)

    def _cases(self, cases):
        for name, data in cases:
            with self.subTest(name):
                self.assert_as_today(data)

    def _not_one_table(self, cases):
        """Each case: A is not one plain table (`_one_table` is None) and the file is judged as today."""
        for name, kw in cases:
            with self.subTest(name):
                data = doubled(**kw)
                self.assertIsNone(doubled_file._one_table(data[:len(data) // 2]))
                self.assert_as_today(data)


class StillRefusedTests(_AsToday):
    """Any condition broken: first_half is None and the gate's verdict is exactly today's, a refusal."""

    def test_any_other_byte_differs(self):
        data = doubled()
        n = len(data) // 2
        b = data[n:]
        self._cases([
            ('content stream', doubled(second={'word': b'Doublex'})),
            ('trailer', data[:n] + b.replace(b'/Size 7 ', b'/Size 7\n')),
            ('object', data[:n] + b.replace(b'(xx', b'(yx', 1)),
            ('free row', data[:n] + b.replace(b'0000000000 65535 f', b'0000000000 65534 f')),
            ('header', data[:n] + b.replace(b'%PDF-1.4', b'%PDF-1.5')),
        ])

    def test_rows_and_startxref_not_moved_by_exactly_len_a(self):
        a = half()
        self._cases([
            ('row + 1', doubled(second={'nudge': {4: 1}})),
            ('row - 1', doubled(second={'nudge': {4: -1}})),
            ('row back into A', doubled(second={'nudge': {4: -len(a)}})),
            ('startxref into A', doubled(second={'sx_nudge': -len(a)})),
            ('startxref + 1', doubled(second={'sx_nudge': 1})),
        ])

    def test_not_two_equal_halves(self):
        data = doubled()
        a = half()
        three = a + half(len(a)) + half(2 * len(a))
        self._cases([
            ('three copies', three),
            ('four copies', three + half(3 * len(a))),
            ('unequal halves', a + half(len(a), pad=1502)),
            ('one tail byte', data + b'\n'),
            ('two tail bytes', data + b'\r\n'),
            ('a tail after B', data + b'%%EOF\r\n'),
            ('bytes between the halves', a + b'\r\n' + half(len(a) + 2)),
            ('a tail after each copy', doubled(tail=b'\r\n% x\r\n')),
        ])

    def test_byte_order_marks(self):
        """A mark before a doubled file, or before each copy: not the shape (each half must start '%PDF-')."""
        mark = b'\xef\xbb\xbf'
        a = half(lead=mark)
        self._cases([
            ('a mark before the file', mark + doubled()),
            ('a mark before each copy', a + half(len(a), lead=mark)),
        ])

    def test_more_than_one_plain_table(self):
        for name, kw in [('/Prev', {'extra_trailer': b'/Prev 9 '}), ('/XRefStm', {'extra_trailer': b'/XRefStm 9 '}),
                         ('/Encrypt in the trailer', {'extra_trailer': b'/Encrypt 6 0 R '}),
                         ('an escaped name in the trailer', {'extra_trailer': b'/Pr#65v 9 '}),
                         ('an xref stream', {'extra_obj': b'/Type /XRef '}),
                         ('an object stream', {'extra_obj': b'/Type /ObjStm '}),
                         ('linearised', {'extra_obj': b'/Linearized 1 '}),
                         ('linearised, escaped', {'extra_obj': b'/Line#61rized 1 '}),
                         ('linearised, a lower-case hex escape', {'extra_obj': b'/#4cinearized 1 '}),
                         ('an object stream, lower-case hex escapes', {'extra_obj': b'/Type /Obj#53t#6d '}),
                         ('/Encrypt in an object', {'extra_obj': b'/Encrypt 1 '}),
                         ('a second table word', {'extra_obj': b'(xref) '})]:
            with self.subTest(name):
                data = doubled(**kw)
                self.assertIsNone(doubled_file._one_table(data[:len(data) // 2]))
                self.assert_as_today(data)

    def test_rows_off_the_strict_grammar(self):
        """Each row exactly 20 bytes: 10 digits, space, 5 digits, space, n or f, a two-byte end."""
        for name, row in [('digit at byte 10 then a tab', b'%011d\t0000 n\r\n'), ('a plus sign', b'+%09d 00000 n\r\n'),
                          ('a tab at byte 10', b'%010d\t00000 n\r\n'), ('a tab at byte 16', b'%010d 00000\tn\r\n'),
                          ('a one-byte end', b'%010d 00000 n\n'), ('a free row in use', b'%010d 00000 f\r\n')]:
            with self.subTest(name):
                data = doubled(row=row)
                self.assertIsNone(doubled_file._one_table(data[:len(data) // 2]))
                self.assert_as_today(data)

    def test_first_half_refused_alone(self):
        """Conditions 1-3 hold, but A alone is refused (row 4 one byte off its header, in both halves): read whole,
        as before. (Round 2: a second copy of object 1 is now refused by condition 2c, more than N-1 headers.)"""
        data = doubled(nudge={4: 1})
        a, b = data[:len(data) // 2], data[len(data) // 2:]
        table = doubled_file._one_table(a)
        self.assertIsNotNone(table)
        self.assertTrue(doubled_file._moved_copy(a, b, table))
        self.assertIsNotNone(_verdict(a))
        self.assert_as_today(data)

    def test_the_examiners_twin(self):
        """The copies differ and table B's row 1 is off its header."""
        self.assert_as_today(doubled(second={'word': b'Doublex', 'nudge': {1: 3}}))
        self.assert_as_today(doubled(second={'nudge': {1: 3}}))


class RoundOneTests(_AsToday):
    """Review round 1: conditions 2a, 2b, 2c, and the checks the round's mutants showed untested."""

    def test_the_reviewers_rebuild_file(self):
        """A stray '(' after A's trailer ran on into B when pdfium rebuilt the whole file (N = 1, /Size 10)."""
        a = rebuild_recipe()
        data = a + rebuild_recipe(len(a))
        self.assertIsNone(doubled_file._one_table(a))
        self.assert_as_today(data)

    def test_the_trailer_is_one_flat_dictionary(self):
        """2a: 'trailer', white space, one dictionary, white space; nothing else up to 'startxref'."""
        self._not_one_table([
            ('an unclosed string after the dictionary', {'after': b'\r\n( << >>\r\n'}),
            ('a closed string after the dictionary', {'after': b'\r\n(x)\r\n'}),
            ('a comment after the dictionary', {'after': b'\r\n% x\r\n'}),
            ('a word after the dictionary', {'after': b'\r\nnull\r\n'}),
            ('a second dictionary', {'after': b'\r\n<< >>\r\n'}),
            ('a literal string inside', {'extra_trailer': b'/X (s) '}),
            ('an inner dictionary', {'extra_trailer': b'/X << /Y 1 >> '}),
            ('a comment inside', {'extra_trailer': b'% x\r\n'}),
            ('a number run into R', {'extra_trailer': b'/X 6 0R '}),
            ('a name with a dot', {'extra_trailer': b'/X.Y 1 '}),
            ('a key with no value', {'extra_trailer': b'/X '}),
            ('a value with no key', {'extra_trailer': b'1 '}),
            ('a key given twice', {'extra_trailer': b'/Root 3 0 R '}),
            ('a nested array', {'extra_trailer': b'/ID [[<00>]] '}),
            ('an unclosed nested array', {'extra_trailer': b'/ID [[<00>] '}),
            ('an unclosed array', {'extra_trailer': b'/ID [<00> '}),
            ('a stray R', {'extra_trailer': b'/X R '}),
        ])

    def test_a_flat_array_and_hex_strings_pass(self):
        """The narrowing keeps a plain /ID: the rule still fires."""
        data = doubled(extra_trailer=b'/ID [<00AB><00ab>] ')
        self.assertEqual(doubled_file.first_half(data), data[:len(data) // 2])
        self.assertIsNone(_verdict(data))

    def test_the_size_is_n(self):
        """2b: the trailer's /Size is N, written plainly."""
        self._not_one_table([('one more', {'size': b'8'}), ('one less', {'size': b'6'}),
                             ('a leading zero', {'size': b'07'}), ('a reference', {'size': b'7 0 R'}),
                             ('given twice', {'size': b'7 /Size 7'})])

    def test_every_object_header_has_its_row(self):
        """2c: every 'k g obj' in A, anywhere, has 0 < k < N. Round 2: each case below but the last two keeps exactly
        N-1 headers (an eighth object written first, row 7 pointing at it), so only the number is wrong; the control
        with the number right is read as A."""
        self.assertEqual(doubled_file.first_half(doubled(**eighth(b'7 0 obj'))), half(**eighth(b'7 0 obj')))
        self._not_one_table([
            ('a header past the table', eighth(b'9 0 obj')),
            ('a header for N itself', eighth(b'8 0 obj')),
            ('a header for object 0', eighth(b'0 0 obj')),
            ('a zero-padded header (8 digits)', eighth(b'00000007 0 obj')),
            ('a header inside a content string', {'word': b'9 0 obj'}),
            ('an object with no row (N = 6)', {'rows': 6}),
        ])

    def test_no_more_headers_than_rows_in_use(self):
        """Round 2: more than N-1 headers (a second copy of object 1, its number in range) is refused at once."""
        self._not_one_table([('a second object 1', {'early': b'1 0 obj\r\n<< /Spare true >>\r\nendobj\r\n'})])

    def test_row_bounds_and_the_free_row(self):
        """Every row in use points inside A before the table; row 0 is (0, 65535, f)."""
        end = len(half()) - 10
        self._not_one_table([
            ('a row at offset 0', {'pin': {4: 0}}),
            ('a row past the table', {'pin': {4: end}}),
            ('row 0 generation 65534', {'free': b'0000000000 65534 f\r\n'}),
            ('row 0 offset 1', {'free': b'0000000001 65535 f\r\n'}),
            ('row 0 in use', {'free': b'0000000000 65535 n\r\n'}),
        ])

    def test_each_structure_word_once(self):
        """'trailer' and '%%EOF' once each, 'xref' twice (the table and 'startxref'), 'startxref' once."""
        self._not_one_table([(w, {'extra_obj': b'/K (%s) ' % w}) for w in (b'trailer', b'%%EOF', b'xref',
                                                                            b'startxref')])

    def test_the_tail_grammar(self):
        """At most one line end after '%%EOF'; a startxref number with a leading zero changes width when moved."""
        self._not_one_table([('two line ends', {'tail': b'\r\n\r\n'}), ('a space', {'tail': b' '}),
                             ('a leading zero', {'sx': b'%05d'}),
                             ('no line end after startxref',{'ends': (b' ', b'\r\n')})])
        for name, tail in [('no line end', b''), ('CR', b'\r'), ('LF', b'\n')]:
            with self.subTest(name):
                data = doubled(tail=tail)
                self.assertEqual(doubled_file.first_half(data), data[:len(data) // 2])

    def test_line_ends_in_the_head_and_tail(self):
        """CR only or LF only throughout: read as A, both readers agree. Mixed in the table head: as today."""
        for name, kw in [('CR only', {'head': (b'\r', b'\r'), 'ends': (b'\r', b'\r'), 'tail': b'\r'}),
                         ('LF only', {'head': (b'\n', b'\n'), 'ends': (b'\n', b'\n'), 'tail': b'\n'}),
                         ('mixed tail', {'ends': (b'\r', b'\n')})]:
            with self.subTest(name):
                doubled_file.memo_clear()
                data = doubled(**kw)
                a = data[:len(data) // 2]
                self.assertEqual(doubled_file.first_half(data), a)
                self.assertEqual(PdfReader(io.BytesIO(data)).pages[0].extract_text().strip(), WORD.decode())
                self.assertEqual(_pdfium_text(a), WORD.decode())
        self._not_one_table([('mixed head CR LF, CR', {'head': (b'\r\n', b'\r')}),
                             ('mixed head CR, LF', {'head': (b'\r', b'\n')}),
                             ('a space in the head', {'head': (b' ', b'\r\n')})])


class BoundedCostTests(_Clean):
    """The rule's own check of A (condition 4) judges a bounded set of pages, never every page of A."""

    def test_condition_4_judges_at_most_five_pages(self):
        a = pages_half()
        data = a + pages_half(len(a))
        asked, real = [], pdf_render_check.render_refusal

        def spy(raw, pick):
            asked.append(list(pick(46)))
            return real(raw, pick)

        with mock.patch.object(pdf_render_check, 'render_refusal', spy), \
                mock.patch.object(pdf_render_check, 'page_cost', wraps=pdf_render_check.page_cost) as cost:
            self.assertEqual(doubled_file.first_half(data), a)
        self.assertEqual(asked, [[0, 1, 2, 3, 45]])
        self.assertEqual(cost.call_count, 5)
        self.assertIsNone(_verdict(data))

    def test_the_pages_picked(self):
        self.assertEqual(doubled_file._alone_pages(0), [])
        self.assertEqual(doubled_file._alone_pages(1), [0])
        self.assertEqual(doubled_file._alone_pages(3), [0, 1, 2])
        self.assertEqual(doubled_file._alone_pages(5), [0, 1, 2, 3, 4])
        self.assertEqual(doubled_file._alone_pages(500), [0, 1, 2, 3, 499])

    def test_a_file_not_the_shape_pays_nothing(self):
        """The cheap test first (`_maybe`): B not starting '%PDF-', or an odd length, never reaches `_judge`."""
        a = half()
        with mock.patch.object(doubled_file, '_judge', wraps=doubled_file._judge) as judge:
            self.assertIsNone(doubled_file.first_half(a + bytes(len(a))))
            self.assertIsNone(doubled_file.first_half(a + half(len(a)) + b'\n'))
            self.assertIsNone(doubled_file.first_half(a))
        self.assertEqual(judge.call_count, 0)


class RoundTwoTests(_AsToday):
    """Review round 2: the belt conditions its mutants showed untested. Each case is not read as a first half and
    gives today's whole-file verdict."""

    def test_more_of_the_trailer_grammar(self):
        self._not_one_table([
            ('R runs into a digit', {'extra_trailer': b'/X 3 0 R0 '}),
            ('R runs into a digit, in an array', {'extra_trailer': b'/X [3 0 R0] '}),
            ('a hex string with a space', {'extra_trailer': b'/X <41 42> '}),
            ('a hex string with letters past F', {'extra_trailer': b'/X <zz> '}),
            ('an empty inner dictionary', {'extra_trailer': b'/X <<>> '}),
            ('an inner dictionary in an array', {'extra_trailer': b'/X [<<>>] '}),
            ('an unclosed array of numbers', {'extra_trailer': b'/X [1 2 '}),
            ('a key that is not a name', {'key0': b'1 2 '}),
            ("'trailer<<', no white space", {'tsep': b''}),
        ])

    def test_the_table_head(self):
        """'0 N': the first object is 0, N has no leading zero and at most 6 digits."""
        self._not_one_table([('a leading zero in N', {'head_n': b'07'}), ('first object 3', {'first': b'3'}),
                             ('N with 7 digits', {'head_n': b'1000000'})])

    def test_the_rows_run_up_to_the_trailer(self):
        """Nothing between the last row and 'trailer' (checked before any row is read)."""
        self._not_one_table([('a comment', {'gap': b'% x\r\n'}), ('a line end', {'gap': b'\r\n'})])

    def test_eof_only_in_a_comment(self):
        """'%%EOF' once, but earlier in a comment, and none at A's tail."""
        self._not_one_table([('no end marker', {'early': b'% %%EOF\r\n', 'eof': b'', 'tail': b''})])

    def test_never_raises(self):
        """Anything unexpected in the checks: not read as a first half, judged whole as today."""
        with mock.patch.object(doubled_file, '_one_table', side_effect=RuntimeError('boom')):
            self.assert_as_today(doubled())


class CapTests(_AsToday):
    """Review round 2: each cap is checked before the work it bounds (counted in calls, not seconds); a file at the
    cap is still read."""

    def test_the_trailer_region_cap(self):
        a = half()
        region = a.find(b'startxref') - a.find(b'trailer')
        for extra, expect in [(doubled_file.MAX_TRAILER - region, 1), (doubled_file.MAX_TRAILER - region + 1, 0)]:
            with self.subTest(extra=extra), mock.patch.object(doubled_file, '_trailer_entries',
                                                              wraps=doubled_file._trailer_entries) as entries:
                table = doubled_file._one_table(half(extra_trailer=b' ' * extra))
                self.assertEqual(table is not None, bool(expect))
                self.assertEqual(entries.call_count, expect)

    def test_the_row_cap(self):
        for rows, expect in [(doubled_file.MAX_ROWS, 1), (doubled_file.MAX_ROWS + 1, 0)]:
            with self.subTest(rows=rows), mock.patch.object(doubled_file, '_table_rows',
                                                            wraps=doubled_file._table_rows) as read:
                table = doubled_file._one_table(big_table(rows))
                self.assertEqual(table is not None, bool(expect))
                self.assertEqual(read.call_count, expect)

    def test_the_escaped_name_cap(self):
        """At most MAX_ESCAPED_NAMES '#' names are decoded; one more is refused before it is decoded."""
        cap = doubled_file.MAX_ESCAPED_NAMES
        for count, refused in [(cap, False), (cap + 1, True), (100_000, True)]:
            with self.subTest(count=count), mock.patch.object(doubled_file, '_decode',
                                                              wraps=doubled_file._decode) as decode:
                self.assertIs(doubled_file._escaped_structure(b'/#41 ' * count), refused)
                self.assertEqual(decode.call_count, cap)
        self._not_one_table([('one name too many', {'extra_obj': b'/K [%s] ' % (b'/#41 ' * (cap + 1))})])
        self.assertIsNotNone(doubled_file._one_table(half(extra_obj=b'/K [%s] ' % (b'/#41 ' * cap))))

    def test_the_name_length_cap(self):
        """A '#' name longer than MAX_NAME as written is refused without being decoded; '#' bytes outside names
        decode nothing."""
        longest = doubled_file.MAX_NAME
        for name, refused, decoded in [(b'/#41' + b'a' * (longest - 4), False, 1),
                                       (b'/#41' + b'a' * (longest - 3), True, 0),
                                       (b'/' + b'#41' * 400_000, True, 0),
                                       (b'(' + b'#' * 400_000 + b')', False, 0)]:
            with self.subTest(len(name)), mock.patch.object(doubled_file, '_decode',
                                                            wraps=doubled_file._decode) as decode:
                self.assertIs(doubled_file._escaped_structure(name + b' '), refused)
                self.assertEqual(decode.call_count, decoded)


class RoundThreeTests(_AsToday):
    """Review round 3: the memo key and the '#' name cases its mutants showed untested."""

    def test_two_files_sharing_their_first_megabyte(self):
        """Review round 3: the memo key is the whole file, not its first 1 MB. Two files of just over 1 MB share
        all but their last 40 bytes: the first is a doubled file the rule reads; the second is the same with one
        byte changed in B's trailer, so B is not a moved copy and the file is judged whole, as today. Halves of
        about 500 KB keep the startxref number at six digits in both halves."""
        one = doubled(pad=500_080 - len(half(pad=0)))
        two = bytearray(one)
        two[-40] ^= 1
        two = bytes(two)
        self.assertGreater(len(one) - 40, 1_000_000)
        self.assertEqual(one[:1_000_000], two[:1_000_000])
        self.assertEqual(doubled_file.first_half(one), one[:len(one) // 2])
        self.assert_as_today(two)                   # judged after the first: a key on a prefix would answer A

    def test_a_watched_word_inside_a_longer_name(self):
        """Review round 3: the '#' name check is 'contains', not 'equals': an ordinary object holding /#58RefStm
        (decodes to /XRefStm) or /#4Cinearized2 (decodes to /Linearized2) is not one plain table."""
        self._not_one_table([('/#58RefStm', {'extra_obj': b'/K /#58RefStm '}),
                             ('/#4Cinearized2', {'extra_obj': b'/K /#4Cinearized2 '})])

    def test_a_name_runs_through_0x0b_0x80_and_0xff(self):
        """Review round 3: the rule's '#' name scan ends a name only at PDF white space or a delimiter, so it runs
        on through 0x0b, 0x80 and 0xff (a reader that stops there sees less, never more). '/X<byte>#2FLinearized'
        decodes to '/X<byte>/Linearized', which holds /Linearized: not one plain table, judged as today.
        '/Encry#7<byte>t' holds no strict '#' escape, so it is pinned as the real code reads it today."""
        for byte in (b'\x0b', b'\x80', b'\xff'):
            with self.subTest(byte=byte):
                self._not_one_table([('#2F', {'extra_obj': b'/K /X%s#2FLinearized ' % byte})])
                data = doubled(extra_obj=b'/K /Encry#7%st ' % byte)
                a = data[:len(data) // 2]
                self.assertIsNotNone(doubled_file._one_table(a))
                if byte == b'\x0b':
                    # The gate refuses A alone (a name the renderer may read as /Encrypt), so the rule does not
                    # fire and the whole file gets that same refusal, as today.
                    self.assertIn('/Encry', _verdict(a))
                    self.assert_as_today(data)
                else:
                    # A alone passes the gate, so the rule fires: exactly as if A alone had been uploaded.
                    self.assertEqual(doubled_file.first_half(data), a)
                    self.assertIsNone(_verdict(a))
                    self.assertEqual(_verdict(data), _verdict(a))


class MemoTests(_Clean):
    def test_two_files_two_entries(self):
        """The memo key is the sha256 of the whole file: two different doubled files each get their own A."""
        one, two = doubled(), doubled(word=b'Doublez')
        self.assertEqual(doubled_file.first_half(one), one[:len(one) // 2])
        self.assertEqual(doubled_file.first_half(two), two[:len(two) // 2])
        self.assertEqual(doubled_file.first_half(one), one[:len(one) // 2])

    def test_same_bytes_same_answer_and_a_normal_file_pays_nothing(self):
        data = doubled()
        with mock.patch.object(doubled_file, '_passes_alone', wraps=doubled_file._passes_alone) as alone:
            self.assertIsNotNone(doubled_file.first_half(data))
            self.assertIsNotNone(doubled_file.first_half(bytearray(data)))
            self.assertEqual(alone.call_count, 1)
            plain = half()
            self.assertIs(doubled_file.frame(plain), plain)
            self.assertEqual(alone.call_count, 1)
