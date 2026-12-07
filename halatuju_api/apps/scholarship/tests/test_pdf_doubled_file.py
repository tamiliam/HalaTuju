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
         lead=b'', early=b''):
    """One whole PDF whose offsets count from ``base`` (the bytes written before it). ``pad`` keeps the startxref
    number at four digits in both halves. ``nudge``: {object: added to its row's offset}; ``sx_nudge``: added to
    the startxref number; ``row``: the in-use row's format; ``lead``: bytes before '%PDF-' (counted); ``early``:
    bytes written before object 1."""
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
    out += b'xref\r\n0 7\r\n0000000000 65535 f\r\n'
    out += b''.join(row % (offs[n] + (nudge or {}).get(n, 0)) for n in range(1, 7))
    out += b'trailer\r\n<< /Size 7 /Info 6 0 R /Root 3 0 R %s>>\r\nstartxref\r\n%d\r\n%%%%EOF' % (extra_trailer,
                                                                                               at + sx_nudge)
    return bytes(out + tail)


def doubled(second=None, **kw):
    """A + B: B is ``half`` counted from len(A) with the same arguments, then ``second``'s changes."""
    a = half(**kw)
    return a + half(len(a), **{**kw, **(second or {})})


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


class StillRefusedTests(_Clean):
    """Any condition broken: first_half is None and the gate's verdict is exactly today's, a refusal."""

    def assert_as_today(self, data):
        self.assertIsNone(doubled_file.first_half(data))
        before = _today(data)
        doubled_file.memo_clear()
        self.assertIsNotNone(before)
        self.assertEqual(_verdict(data), before)

    def _cases(self, cases):
        for name, data in cases:
            with self.subTest(name):
                self.assert_as_today(data)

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
        """Conditions 1-3 hold, but A alone is refused (a second copy of object 1): read whole, as before."""
        data = doubled(early=b'1 0 obj\r\n<< /Spare true >>\r\nendobj\r\n')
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


class MemoTests(_Clean):
    def test_same_bytes_same_answer_and_a_normal_file_pays_nothing(self):
        data = doubled()
        with mock.patch.object(doubled_file, '_passes_alone', wraps=doubled_file._passes_alone) as alone:
            self.assertIsNotNone(doubled_file.first_half(data))
            self.assertIsNotNone(doubled_file.first_half(bytearray(data)))
            self.assertEqual(alone.call_count, 1)
            plain = half()
            self.assertIs(doubled_file.frame(plain), plain)
            self.assertEqual(alone.call_count, 1)
