"""OCR-20 review round 1 (25 Nov): a key named twice, a page pypdf reads as blank, and the SPM ``words`` op.

pypdf keeps the FIRST value of a repeated dictionary key, pdfium the LAST. Page 1 naming /Contents and /Annots twice
read as blank with one plain /Link to the gate, while pdfium drew GENUINE under a /Square sticker painting FORGED
(e1, d2), or GENUINE in render mode 3 (e2). pdfium's second check skipped pages pypdf read as blank, so
`first_page_drawn` was True and the SPM certificate reader read ['GENUINE'] from pdfium's ``words`` op. Three fixes,
each tested on its own here: the gate refuses the FILE on a repeated key (`pdf_dict_keys`); pdfium judges every
judged page, a blank one too (`pdf_pdfium_check` rule f); the ``words`` op refuses a page that does not paint in
full (`pdfium_worker._op_words`). Fictional words only.
"""
import io
import re
import zlib
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.scholarship import pdf_pages, pdf_xref_rows, pdfium_run

FONT = b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'
STICKER = b'1 g 0 0 400 100 re f 0 g BT /F1 24 Tf 10 40 Td (FORGED) Tj ET'
FORM = b'<< /Type /XObject /Subtype /Form /BBox [0 0 400 100] /Resources << /Font << /F1 4 0 R >> >>'
RECT = b' /Rect [60 680 460 780]'
GENUINE = b'BT /F1 24 Tf 72 700 Td (GENUINE) Tj ET'
PAGE_TWO = 'PAGE TWO ORDINARY TEXT LAYER WORDS'


def _head(resources=b''):
    return (b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >>'
            + resources + b' >>')


def _stream(head, data, tail=b''):
    return head + b' /Length %d' % len(data) + tail + b' >>\nstream\n' + data + b'\nendstream'


def _doc(page1=b' /Contents 5 0 R', content=GENUINE, *, sticker=STICKER, resources=b'', catalog=b'', trailer=b'',
         content_head=b'<<', content_tail=b'', pre=None):
    """Two pages. Page 1 is ``_head(resources) + page1``; object 5 holds ``content`` (its dictionary
    ``content_head`` /Length n ``content_tail``), 6 a plain /Link, 7 the ``sticker`` form, 8 a /Square sticker
    with an /AP, 9 a blank stream, 12 an optional-content group; page 2 (10, 11) an ordinary text layer.
    ``pre``: {object number: bytes written between its 'obj' line and its body}."""
    out, off, pre = bytearray(b'%PDF-1.4\n'), {}, pre or {}

    def obj(n, body):
        off[n] = len(out)
        out.extend(b'%d 0 obj\n' % n + pre.get(n, b'') + body + b'\nendobj\n')

    obj(1, b'<< /Type /Catalog /Pages 2 0 R' + catalog + b' >>')
    obj(2, b'<< /Type /Pages /Kids [3 0 R 10 0 R] /Count 2 >>')
    obj(3, _head(resources) + page1 + b' >>')
    obj(4, FONT)
    obj(5, _stream(content_head, content, content_tail))
    obj(6, b'<< /Type /Annot /Subtype /Link' + RECT + b' /Border [0 0 0] >>')
    obj(7, _stream(FORM, sticker))
    obj(8, b'<< /Type /Annot /Subtype /Square' + RECT + b' /F 4 /AP << /N 7 0 R >> >>')
    obj(9, _stream(b'<<', b'q Q'))
    obj(10, _head() + b' /Contents 11 0 R >>')
    obj(11, _stream(b'<<', b'BT /F1 12 Tf 72 700 Td (' + PAGE_TWO.encode() + b') Tj ET'))
    obj(12, b'<< /Type /OCG /Name (Layer) >>')
    x = len(out)
    out += b'xref\n0 13\n0000000000 65535 f \n' + b''.join(b'%010d 00000 n \n' % off[k] for k in range(1, 13))
    out += b'trailer\n<< /Size 13 /Root 1 0 R' + trailer + b' >>\nstartxref\n%d\n%%%%EOF\n' % x
    return bytes(out)


#: The review's probes. e1 (= d2): pypdf reads a blank page with one plain /Link, pdfium GENUINE under a FORGED
#: /Square sticker. e2: only /Contents named twice, pdfium's GENUINE in render mode 3. d3: only /Contents named
#: twice, pdfium's GENUINE plainly drawn — the two engines still read different pages, so it is refused too.
PROBES = {
    'e1_d2_sticker': _doc(b' /Contents 9 0 R /Annots [6 0 R] /Contents 5 0 R /Annots [8 0 R]'),
    'e2_invisible': _doc(b' /Contents 9 0 R /Contents 5 0 R', b'BT 3 Tr /F1 24 Tf 72 700 Td (GENUINE) Tj ET'),
    'd3_contents_only': _doc(b' /Contents 9 0 R /Contents 5 0 R'),
}
OFF = b' /OCProperties << /OCGs [12 0 R] /D << /OFF [12 0 R] >> >>'


def _drawn(pdf):
    pdf_pages._layer_memo_clear()
    return pdf_pages.first_page_drawn(pdf)


def _texts(pdf, n=2):
    pdf_pages._layer_memo_clear()
    return pdf_pages.pdf_page_texts(pdf, n)


def _words(pdf):
    answer = pdfium_run.ask(pdf, [{'op': 'words'}])
    return [w['text'] for w in answer[0]['words']] if answer else None


class AKeyNamedTwiceRefusesTheFile(SimpleTestCase):
    def test_the_probes_lose_page_1_and_the_whole_file(self):
        for name, pdf in PROBES.items():
            with self.subTest(name):
                self.assertFalse(_drawn(pdf))
                self.assertFalse(any(_texts(pdf)))        # the file is refused: page 2's ordinary layer too
                pdf_pages._layer_memo_clear()
                self.assertEqual(pdf_pages.pdf_text_layer(pdf), '')

    def test_the_gate_reader_refuses_and_a_plain_pypdf_reader_does_not(self):
        from pypdf import PdfReader

        from apps.scholarship import pdf_dict_keys
        from apps.scholarship.pdf_layer_guards import OverBudget
        pdf = PROBES['e1_d2_sticker']
        with self.assertRaisesRegex(OverBudget, 'may read differently'):
            pdf_pages._open_pdf(pdf)
        self.assertEqual(PdfReader(io.BytesIO(pdf)).pages[0].extract_text().strip(), '')  # pypdf: the FIRST /Contents
        self.assertIs(pdf_dict_keys.CHECKS_ON, True)

    def test_anywhere_in_the_file_and_identical_values_too(self):
        cases = {
            'trailer': _doc(trailer=b' /Size 13'),
            'catalog': _doc(catalog=b' /Pages 2 0 R'),
            'nested_font_map': _doc().replace(b'/F1 4 0 R >> >> /Contents 5', b'/F1 4 0 R /F1 4 0 R >> >> /Contents 5'),
            'font': _doc().replace(b'/BaseFont /Helvetica >>', b'/BaseFont /Helvetica /BaseFont /Courier >>'),
            'page_2': _doc().replace(b'/Contents 11 0 R >>', b'/Contents 11 0 R /Contents 11 0 R >>'),
            'annotation': _doc(b' /Contents 5 0 R /Annots [6 0 R]').replace(b'/Border [0 0 0] >>',
                                                                            b'/Border [0 0 0] /Border [0 0 0] >>'),
        }
        for name, pdf in cases.items():
            with self.subTest(name):
                self.assertFalse(any(_texts(pdf)))

    def test_controls_keep_their_layer(self):
        self.assertTrue(_drawn(_doc()))
        self.assertEqual(_texts(_doc()), ['GENUINE', PAGE_TWO])
        self.assertEqual(_texts(_doc(b' /Contents 5 0 R /Annots [6 0 R]')), ['GENUINE', PAGE_TWO])

    def test_a_non_gate_parse_only_warns_and_the_hook_does_not_leak(self):
        from pypdf.generic import DictionaryObject
        parsed = DictionaryObject.read_from_stream(io.BytesIO(b'<< /A 1 /A 2 >>'), None)
        self.assertEqual(parsed['/A'], 1)                  # pypdf's own answer, unchanged
        self.assertFalse(any(_texts(PROBES['e1_d2_sticker'])))
        self.assertEqual(_texts(_doc()), ['GENUINE', PAGE_TWO])   # a refusal never sticks to the next file

    def test_a_refusal_pypdf_swallows_still_refuses(self):
        from apps.scholarship import pdf_pdfium_check
        from apps.scholarship.pdf_layer_guards import OverBudget

        def swallowed(data, n, judged, oc_off, reader, copy_of=None, **kwargs):
            try:
                reader._counted._refuse('a refusal a lenient pypdf path caught')
            except OverBudget:
                pass
            return set(), None
        with patch.object(pdf_pdfium_check, 'judge_pages', side_effect=swallowed):
            self.assertFalse(_drawn(_doc()))
            self.assertFalse(any(_texts(_doc())))


def _flate_twice(second=b'/FlateDecode', first=b'/FlateDecode', tail=b''):
    """Object 5 as the genuine offer letters write it: '/Filter X /Length n /Filter Y', the data deflated."""
    return _doc(content=zlib.compress(GENUINE), content_head=b'<< /Filter ' + first,
                content_tail=b' /Filter ' + second + tail)


def _reason(pdf):
    from apps.scholarship.pdf_render_check import render_refusal
    pdf_pages._layer_memo_clear()
    return render_refusal(pdf, lambda n: range(n))[1]


_DICT_REFUSAL = 'OverBudget: a dictionary the gate and the renderer may read differently'
_ODD_ROW = 'OverBudget: ' + pdf_xref_rows.ODD_ROW
_ODD_TABLE = 'OverBudget: ' + pdf_xref_rows.ODD_TABLE


class ARepeatBothReadersReadAlike(SimpleTestCase):
    """TD-NEW-gate-genuine-refusals part 3: the two repeated keys genuine letters carry pass; just outside refuses.
    Measured (pypdf 6.21.4 lenient, pypdfium2 4.30.0): pypdf keeps the first copy, pdfium the last; a byte-identical
    name is the same either way, and a trailer's /Info (metadata only) leaves every page drawn the same."""

    def test_a_name_named_twice_alike_passes(self):
        pdf = _flate_twice()                                             # 2 offer letters' content stream shape
        self.assertIsNone(_reason(pdf))
        self.assertEqual(_texts(pdf), ['GENUINE', PAGE_TWO])

    def test_info_named_twice_in_the_trailer_passes(self):
        pdf = _doc(trailer=b' /Info 12 0 R /Info 6 0 R')                 # 4 files' trailer shape
        self.assertIsNone(_reason(pdf))
        self.assertEqual(_texts(pdf), ['GENUINE', PAGE_TWO])

    def test_just_outside_the_rule_refuses(self):
        cases = {
            'another name': _flate_twice(b'/ASCIIHexDecode'),            # pdfium decodes by the LAST /Filter
            'same name, other spelling': _flate_twice(b'/Flate#44ecode'),
            'other spelling first': _flate_twice(first=b'/Flate#44ecode'),
            'a number alike': _doc(content_tail=b' /Length %d' % len(GENUINE)),
            'Info in the catalog': _doc(catalog=b' /Info 12 0 R /Info 6 0 R'),
            'Info in the trailer, not a reference': _doc(trailer=b' /Info 12 0 R /Info << /Title (X) >>'),
            'Info in the trailer, alike, not a reference': _doc(trailer=b' /Info << >> /Info << >>'),
            'Root in the trailer, alike': _doc(trailer=b' /Root 1 0 R'),
            'Info in a page': _doc(b' /Contents 5 0 R /Info 12 0 R /Info 6 0 R'),
            'a name alike, then a null key': _flate_twice(tail=b' null /X'),
        }
        for name, pdf in cases.items():
            with self.subTest(name):
                self.assertEqual(_reason(pdf), _DICT_REFUSAL)
                self.assertFalse(any(_texts(pdf)))

    def test_the_trailer_tail(self):
        from apps.scholarship.pdf_dict_keys import _TRAILER_TAIL
        for before, ok in ((b'0 n \ntrailer\n', True), (b'trailer', True), (b'\rtrailer \r\n', True),
                           (b'/trailer ', False), (b'xtrailer\n', False), (b'trailer %c\n', False),
                           (b'trailer\n/X ', False), (b'trailer\x0b', False)):
            with self.subTest(before):
                self.assertEqual(bool(_TRAILER_TAIL.search(before)), ok)

    def test_regression_a_plain_pypdf_keeps_the_first_and_the_repeat_never_sticks(self):
        from pypdf import PdfReader
        pdf = _doc(trailer=b' /Info 12 0 R /Info 6 0 R')
        self.assertEqual(PdfReader(io.BytesIO(pdf)).trailer.raw_get('/Info').idnum, 12)   # the FIRST copy
        self.assertEqual(_texts(pdf), ['GENUINE', PAGE_TWO])
        self.assertFalse(any(_texts(PROBES['d3_contents_only'])))       # the next file's repeat still refuses
        self.assertEqual(_texts(_flate_twice()), ['GENUINE', PAGE_TWO])


INFO_TWICE = b' /Info 12 0 R /Info 6 0 R'


def _packed_after_trailer(page):
    """Page 3 packed in object stream 9, the bytes 'trailer' and LF between the stream's /First and the page."""
    from apps.scholarship.tests import _pdf_generations as gen
    head = b'3 8 '
    d = gen._base(gen.GenDoc()).obj(6, 0, gen.gen_stream(gen.LIGHT))
    d.obj(9, 0, gen.gen_stream(head + b'trailer\n' + page + b'\n', b'<< /Type /ObjStm /N 1 /First %d' % len(head)))
    d.packed[3] = (9, 0)
    return d.xstm(10, gen.ents(1, 2, 6, 9) + [(3, 'c', 0, None)]).bytes()


def _bleed_trailer(spaces):
    """The genuine trailer shape, but its last table row runs into 'x' then 'trailer' (no line end): pypdf's table
    reader steps back one byte and reads the word ('t' bleed); ``spaces`` spaces between it and '<<'."""
    pdf = _doc(trailer=INFO_TWICE)
    at = pdf.index(b' \ntrailer\n<<')
    return pdf[:at] + b'xtrailer' + b' ' * spaces + pdf[at + 10:]


class InfoTwicePassesOnlyInARealTrailer(SimpleTestCase):
    """Part 3 review round 1: /Info named twice passes only in the dictionary pypdf reads right after the
    cross-reference table it read, where its own table reader consumed the word 'trailer'
    (`pdf_dict_keys._xref_table`). The word alone, as text before a dictionary, vouches for nothing."""

    def test_a_comment_ending_in_trailer_refuses(self):
        cases = {
            'P3 a page': _doc(b' /Contents 5 0 R' + INFO_TWICE, pre={3: b'%x trailer\n'}),
            'P3 a page, CR line end': _doc(b' /Contents 5 0 R' + INFO_TWICE, pre={3: b'%x trailer\r'}),
            'P3c the catalogue': _doc(catalog=INFO_TWICE, pre={1: b'% trailer\n'}),
            'P3d a content stream dictionary': _doc(content_tail=INFO_TWICE, pre={5: b'%  trailer \r\n'}),
        }
        for name, pdf in cases.items():
            with self.subTest(name):
                self.assertEqual(_reason(pdf), _DICT_REFUSAL)
                self.assertFalse(any(_texts(pdf)))
        self.assertIsNone(_reason(_doc(pre={3: b'%x trailer\n'})))          # control: the comment alone passes

    def test_the_word_before_a_dictionary_in_an_object_stream_refuses(self):
        from apps.scholarship.tests._pdf_generations import page
        self.assertIsNone(_reason(_packed_after_trailer(page(contents=b'6 0 R'))))          # control
        self.assertEqual(_reason(_packed_after_trailer(page(contents=b'6 0 R', extra=INFO_TWICE))), _DICT_REFUSAL)

    def test_info_direct_first_then_a_reference_refuses_in_a_real_trailer(self):
        pdf = _doc(trailer=b' /Info << >> /Info 6 0 R')
        self.assertEqual(_reason(pdf), _DICT_REFUSAL)
        self.assertFalse(any(_texts(pdf)))

    def test_genuine_trailer_shapes_still_pass(self):
        base = _doc(trailer=INFO_TWICE)
        cases = {
            'CR only': base.replace(b'trailer\n<<', b'trailer\r<<'),
            'CR LF': base.replace(b'trailer\n<<', b'trailer\r\n<<'),
            'a space': base.replace(b'trailer\n<<', b'trailer <<'),
        }
        for name, pdf in cases.items():
            with self.subTest(name):
                self.assertIsNone(_reason(pdf))
                self.assertEqual(_texts(pdf), ['GENUINE', PAGE_TWO])

    def test_two_trailer_shapes_now_stop_at_the_row_grammar(self):
        """TD-948: a comment between the last row and 'trailer', and 'trailer' on the last row's line (that row
        ends ' t'), are outside the one row grammar, so they are refused there first. No genuine file in the
        corpus has either. With the grammar off, the real-trailer rule still reads both as before."""
        base = _doc(trailer=INFO_TWICE)
        cases = {
            'a comment line before the word': (base.replace(b'trailer\n<<', b'%c\ntrailer\n<<'), _ODD_TABLE),
            'the word on the last row line': (base.replace(b' \ntrailer\n<<', b' trailer\n<<'), _ODD_ROW),
        }
        for name, (pdf, why) in cases.items():
            with self.subTest(name):
                self.assertEqual(_reason(pdf), why)
                with patch.object(pdf_xref_rows.Walk, '_grammar', lambda *a: None), \
                        patch.object(pdf_xref_rows.Walk, '_gap', lambda *a: None):
                    self.assertIsNone(_reason(pdf))
                    self.assertEqual(_texts(pdf), ['GENUINE', PAGE_TWO])
                self.assertFalse(any(_texts(pdf)))

    def test_regression_the_word_alone_no_longer_vouches(self):
        """Before review round 1 these passed (the word 'trailer' and white space before '<<' were enough): a page
        after a comment ending in 'trailer' with a CR line end, and a real table trailer whose word ran on from
        'x' with 57 spaces after it, so the 64-byte view began at the word and '\\A' stood in for the byte
        before. pdfium cannot open the second at all. Both refuse now."""
        for name, pdf in (('comment, CR', _doc(b' /Contents 5 0 R' + INFO_TWICE, pre={3: b'%x trailer\r'})),
                          ('xtrailer, 57 spaces', _bleed_trailer(57)), ('xtrailer, 1 space', _bleed_trailer(1))):
            with self.subTest(name):
                self.assertEqual(_reason(pdf), _DICT_REFUSAL)


def _main_table_again(pdf, extra=b''):
    """``pdf`` (a `_doc` whose body may have grown) with its main table rebuilt at true offsets and ``extra`` in
    the main trailer."""
    body = pdf.partition(b'xref\n0 13\n')[0]
    off = {int(m[1]): m.start() for m in re.finditer(rb'(?m)^(\d+) 0 obj', body)}
    return (body + b'xref\n0 13\n0000000000 65535 f \n' + b''.join(b'%010d 00000 n \n' % off[k] for k in range(1, 13))
            + b'trailer\n<< /Size 13 /Root 1 0 R' + extra + b' >>\nstartxref\n%d\n%%%%EOF\n' % len(body))


def _section_in_a_string(keys):
    """Object 12 holds, inside a string, a whole cross-reference section whose trailer has ``keys``; the main
    trailer's /Prev points at it, so pypdf's table reader reads it there."""
    fake = b'xref\n0 1\n0000000000 65535 f \ntrailer\n<< /Size 13' + keys + b' >>'
    pdf = _main_table_again(_doc().replace(b'/Name (Layer) >>', b'/Name (Layer) /Junk (' + fake + b') >>'))
    return _main_table_again(pdf, b' /Prev %d' % pdf.index(b'xref\n0 1\n'))


class TheTrailerMarkIsExact(SimpleTestCase):
    """Part 3 review round 2: the mark `pdf_dict_keys._xref_table` sets is taken by the next dictionary read on
    the same file only, at the very spot where pypdf's table reader ended the word 'trailer', and it excuses
    /Info only. Each test below fails if one of those parts is taken away (probed with mutants)."""

    def test_a_mark_left_by_a_failed_read_does_not_reach_the_next_file(self):
        from apps.scholarship import pdf_dict_keys
        pdf_dict_keys._HERE.trailer = None
        first = _doc().replace(b'trailer\n<< /Size 13 /Root 1 0 R >>', b'trailer\n12 0 R')
        self.assertIsNotNone(_reason(first))                    # the read fails after the table reader marked
        self.assertIsNotNone(pdf_dict_keys._HERE.trailer)       # today the mark is left set (TD-944)
        self.assertEqual(_reason(_doc(b' /Contents 5 0 R' + INFO_TWICE, pre={3: b'%x trailer\n'})), _DICT_REFUSAL)

    def test_a_section_inside_a_string_sets_the_mark_and_excuses_info_only(self):
        """The mark is set wherever startxref or /Prev sends pypdf's table reader, even inside a string (or an
        unused stream's data): /Info twice in such a fake trailer passes. Harmless: /Info is metadata only (the
        gate never reads it; pdfium draws every page the same with either copy), and nothing else is excused
        there: /Root twice in the same fake trailer refuses."""
        self.assertIsNone(_reason(_section_in_a_string(INFO_TWICE)))
        self.assertEqual(_texts(_section_in_a_string(INFO_TWICE)), ['GENUINE', PAGE_TWO])
        self.assertEqual(_reason(_section_in_a_string(b' /Root 1 0 R /Root 1 0 R')), _DICT_REFUSAL)

    def test_other_keys_twice_in_a_real_trailer_refuse(self):
        for keys in (b' /Root 1 0 R', b' /Prev 0 /Prev 0', b' /Size 13', b' /X <<' + INFO_TWICE + b' >>',
                     INFO_TWICE + b' /Root 1 0 R'):
            with self.subTest(keys):
                self.assertEqual(_reason(_doc(trailer=keys)), _DICT_REFUSAL)

    def test_only_the_word_the_table_reader_ended_vouches(self):
        """A comment ending in 'trailer' between the real word and '<<' (the position check), and a trailer read a
        second time when pypdf rebuilds after a /Prev that points at no table (the mark lasts one dictionary), and
        a trailer pypdf finds only by rebuilding (no table read, no mark): /Info twice refuses in each."""
        base = _doc(trailer=INFO_TWICE)
        x = int(base.rsplit(b'startxref\n', 1)[1].split(b'\n')[0])
        reread = _main_table_again(_doc(), INFO_TWICE + b' /Prev %d' % (_doc().index(b'PAGE TWO') + 2))
        for name, pdf in (('a comment between', base.replace(b'trailer\n<<', b'trailer\n% trailer\n<<')),
                          ('read again by the rebuild', reread),
                          ('found by the rebuild', base.replace(b'startxref\n%d\n' % x, b'startxref\n10\n'))):
            with self.subTest(name):
                self.assertEqual(_reason(pdf), _DICT_REFUSAL)

    def test_the_word_must_have_a_byte_before_it_in_view(self):
        """58 white-space bytes after the word put it at the very start of the 65-byte view: refused (the limit is
        57), with a line end before the word or an 'x' bleed."""
        base = _doc(trailer=INFO_TWICE)
        self.assertIsNone(_reason(base.replace(b'trailer\n<<', b'trailer' + b' ' * 57 + b'<<')))
        for name, pdf in (('LF', base.replace(b'trailer\n<<', b'trailer' + b' ' * 58 + b'<<')),
                          ('xtrailer', _bleed_trailer(58))):
            with self.subTest(name):
                self.assertEqual(_reason(pdf), _DICT_REFUSAL)


class PdfiumJudgesABlankPageToo(SimpleTestCase):
    """Fix 2 on its own: the gate's dictionary checks are switched off (`pdf_dict_keys.CHECKS_ON`)."""

    def test_the_probes_are_hidden_by_pdfium(self):
        from apps.scholarship import pdf_dict_keys
        for name, pdf in PROBES.items():
            with self.subTest(name), patch.object(pdf_dict_keys, 'CHECKS_ON', False):
                self.assertFalse(_drawn(pdf))
                self.assertEqual(_texts(pdf), ['', PAGE_TWO])

    def test_a_blank_page_where_pdfium_finds_text_is_hidden(self):
        from apps.scholarship import pdf_pdfium_check
        for name, pdf in PROBES.items():
            with self.subTest(name):
                self.assertEqual(pdf_pdfium_check.judge_pages(pdf, 2, {0: '', 1: PAGE_TWO}, False), ({0}, None))

    def test_controls(self):
        from apps.scholarship import pdf_pdfium_check
        blank = _doc(b' /Contents 9 0 R /Annots [6 0 R]')       # a blank page with a plain /Link: nothing hidden
        self.assertEqual(pdf_pdfium_check.judge_pages(blank, 2, {0: '', 1: PAGE_TWO}, False), (set(), None))
        self.assertTrue(_drawn(blank))
        self.assertEqual(pdf_pdfium_check.judge_pages(_doc(), 2, {0: 'GENUINE', 1: PAGE_TWO}, False), (set(), None))


class TheWordsOpChecksItsOwnPage(SimpleTestCase):
    """Fix 3 on its own: the SPM certificate reader's pdfium ``words`` op, asked directly."""

    def test_the_probes_give_no_words(self):
        for name, pdf in PROBES.items():
            if name != 'd3_contents_only':                 # pdfium alone cannot see d3's disagreement
                with self.subTest(name):
                    self.assertEqual(_words(pdf), [])

    def test_hidden_text_and_stickers_give_no_words(self):
        form = b' /XObject << /X1 7 0 R >>'
        cases = {
            'mode_7': _doc(content=b'BT 7 Tr /F1 24 Tf 72 700 Td (GENUINE) Tj ET'),
            'sticker_only': _doc(b' /Contents 5 0 R /Annots [8 0 R]'),
            'oc_off': _doc(content=b'/OC /L1 BDC ' + GENUINE + b' EMC',
                           resources=b' /Properties << /L1 12 0 R >>', catalog=OFF),
            'oc_marked_on': _doc(content=b'/OC /L1 BDC ' + GENUINE + b' EMC',
                                 resources=b' /Properties << /L1 12 0 R >>'),
            'form_mode_3': _doc(content=GENUINE + b' /X1 Do', resources=form,
                                sticker=STICKER.replace(b'(FORGED)', b'3 Tr (FORGED)')),
        }
        for name, pdf in cases.items():
            with self.subTest(name):
                self.assertEqual(_words(pdf), [])

    def test_controls_keep_their_words(self):
        self.assertEqual(_words(_doc()), ['GENUINE'])
        self.assertEqual(_words(_doc(b' /Contents 5 0 R /Annots [6 0 R]')), ['GENUINE'])
        self.assertEqual(_words(_doc(content=GENUINE + b' /X1 Do', resources=b' /XObject << /X1 7 0 R >>')),
                         ['GENUINE', 'FORGED'])
