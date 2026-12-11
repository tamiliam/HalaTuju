"""TD-827 (2026-12-01): a text PDF that opens with a stray UTF-8 byte-order mark before '%PDF-'.

Probe (pypdf 6.21.4, pypdfium2 4.30): pypdf counts every offset from byte 0, pdfium from its header (byte 3), so
with a mark ONE reader always rebuilds its table. A mark put in front of a finished file ("R"): pdfium reads the
chain, pypdf rebuilds, and the gate passed it. A mark the writer counted in its offsets ("A", the TD-827 upload):
pypdf reads the chain, pdfium rebuilds, and the gate refused it ('a cross-reference link to where no section
starts'), so the text PDF went the paid Vision route. pdfium is now handed the mark cut (`cut_bom`), as a viewer
reads the stored file; pypdf reads the cut too, or its own frame (`bom_frame`: the header moved to byte 0) where
only that frame's startxref lands on a section, and the walk then takes pdfium as rebuilding (review r2). Exactly
one mark directly before '%PDF-' is the only prefix touched. Synthetic PDFs only, fictional words only.
"""
import hashlib
import re

from django.test import SimpleTestCase

from apps.scholarship import pdf_pages, pdf_xref_rows, pdfium_run, spm_cert_parse
from apps.scholarship.pdf_xref_rows import BOM, pdf_head, without_bom
from apps.scholarship.tests import _pdf_generations as gen
from apps.scholarship.tests import test_ocr20_annots as ocr20
from apps.scholarship.tests import test_td740_offpage as td740
from apps.scholarship.tests.test_ocr_visible import DRAWN, HIDDEN, SPM_TEXT
from apps.scholarship.tests.test_pdf_xref_rows import UNKNOWN, _verdict, type_row
from apps.scholarship.vision import ocr

TEXT = b'BT /F1 12 Tf 10 Tz 20 150 Td (SIJIL PELAJARAN MALAYSIA KEPUTUSAN PEPERIKSAAN CALON CONTOH) Tj ET'
PAGE = (b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Resources << /Font << /F1 4 0 R >> >> '
        b'/Contents 5 0 R >>')
OBJS = {1: b'<< /Type /Catalog /Pages 2 0 R >>', 2: b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>', 3: PAGE,
        4: b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'}
#: Prefixes that are NOT the one mark: never touched, so they keep today's verdict.
OTHER_PREFIXES = {'two marks': BOM * 2, 'mark and space': BOM + b' ', 'mark and newline': BOM + b'\n',
                  'space and mark': b' ' + BOM, 'half a mark': BOM[:2], 'utf-16 be': b'\xfe\xff',
                  'utf-16 le': b'\xff\xfe', 'junk': b'xyz'}


def counted(pdf, prefix):
    """``prefix`` + a classic-table ``pdf``, every row and the startxref counted from byte 0 of the new file (the
    writer counted the prefix: flavour A)."""
    body = re.sub(rb'(\d{10}) (\d{5} n)', lambda m: b'%010d %s' % (int(m.group(1)) + len(prefix), m.group(2)), pdf)
    at = body.rindex(b'startxref') + 10
    end = at + len(re.match(rb'\d+', body[at:]).group(0))
    return prefix + body[:at] + b'%d' % (int(body[at:end]) + len(prefix)) + body[end:]


def build(kind, prefix=b'', second=b'%\xe2\xe3\xcf\xd3\n'):
    """A one-page SPM-text PDF (kind: table / xstm / objstm) whose writer wrote ``prefix`` first and counted it."""
    d = gen.GenDoc()
    d.out = bytearray(prefix + b'%PDF-1.5\n' + second)
    d.obj(5, 0, gen.gen_stream(TEXT))
    if kind == 'objstm':
        head, body = b'', b''
        for i, (n, o) in enumerate(OBJS.items()):
            head += b'%d %d ' % (n, len(body))
            body += o + b'\n'
            d.packed[n] = (10, i)
        d.obj(10, 0, gen.gen_stream(head + body, b'<< /Type /ObjStm /N %d /First %d' % (len(OBJS), len(head))))
        return d.xstm(20, [(n, 'c', 0, None) for n in OBJS] + gen.ents(5, 10)).bytes()
    for n, o in OBJS.items():
        d.obj(n, 0, o)
    return (d.table(gen.ents(1, 2, 3, 4, 5)) if kind == 'table' else d.xstm(20, gen.ents(1, 2, 3, 4, 5))).bytes()


def _read(pdf):
    pdf_pages._layer_memo_clear()
    r = pdf_pages._layer_read(pdf)
    return r.visible, r.seen


def _keeps_text(pdf):
    pdf_pages._layer_memo_clear()
    layer = pdf_pages.pdf_text_layer(pdf)
    pdf_pages._layer_memo_clear()
    return SPM_TEXT in ' '.join(layer.split()) and pdf_pages.first_page_drawn(pdf) and _verdict(pdf) == (1, None)


class AMarkBeforeAValidTextPdfKeepsItsText(SimpleTestCase):
    def test_regression_td827_the_writer_counted_the_mark(self):
        """The TD-827 shape: before the fix pdfium rebuilt, the walk refused, and the text layer was lost."""
        pdf = build('table', BOM)
        start = pdf_xref_rows.pdfium_startxref(pdf)               # pdfium on the raw bytes: 3 past 'xref'
        self.assertEqual(pdf[start - 3:start + 1], b'xref')
        self.assertTrue(_keeps_text(pdf))

    def test_both_flavours_and_every_cross_reference_kind(self):
        for kind in ('table', 'xstm', 'objstm'):
            plain = build(kind)
            for name, pdf in (('plain', plain), ('mark in front', BOM + plain), ('mark counted', build(kind, BOM))):
                with self.subTest(kind=kind, flavour=name):
                    self.assertTrue(_keeps_text(pdf))

    def test_the_hand_built_text_pdf_both_flavours(self):
        for pdf in (BOM + DRAWN, counted(DRAWN, BOM)):
            self.assertTrue(_keeps_text(pdf))

    def test_pdfium_words_and_the_spm_reader_see_the_mark_too(self):
        pdf = counted(DRAWN, BOM)
        words = pdfium_run.ask(pdf, [{'op': 'words'}])[0]['words']
        self.assertEqual(' '.join(w['text'] for w in words), SPM_TEXT)
        self.assertTrue(pdf_head(pdf))
        self.assertTrue(ocr._is_pdf('application/octet-stream', pdf))
        spm_cert_parse.parse_spm_cert('', pdf=pdf)                # no error; the mark no longer skips the words

    def test_a_hidden_page_with_a_mark_is_still_hidden(self):
        for pdf in (BOM + HIDDEN, counted(HIDDEN, BOM)):
            pdf_pages._layer_memo_clear()
            self.assertEqual(pdf_pages.pdf_text_layer(pdf), '')
            pdf_pages._layer_memo_clear()
            self.assertFalse(pdf_pages.first_page_drawn(pdf))


class WithoutBom(SimpleTestCase):
    def test_only_one_mark_directly_before_the_header_is_taken(self):
        plain = build('table')
        self.assertIs(without_bom(plain), plain)
        self.assertEqual(without_bom(BOM + plain), plain)                      # pdfium's frame: the mark cut
        moved = without_bom(build('table', BOM))                               # pypdf's frame: the header moved
        self.assertEqual(len(moved), len(plain) + 3)
        self.assertTrue(moved.startswith(b'%PDF-1.5   \n'))
        self.assertEqual(moved[12:], build('table', BOM)[12:])                 # every later byte where it was
        for name, prefix in OTHER_PREFIXES.items():
            with self.subTest(name):
                for pdf in (prefix + plain, counted(plain, prefix)):
                    self.assertIs(without_bom(pdf), pdf)
        short = BOM + b'%PDF'                                                  # no '-': not a header
        self.assertIs(without_bom(short), short)
        self.assertIsNone(without_bom(None))

    def test_pdf_head(self):
        self.assertTrue(pdf_head(b'%PDF-1.4'))
        self.assertTrue(pdf_head(BOM + b'%PDF-1.4'))
        for name, prefix in OTHER_PREFIXES.items():
            with self.subTest(name):
                self.assertFalse(pdf_head(prefix + b'%PDF-1.4'))
                self.assertFalse(ocr._is_pdf('', prefix + b'%PDF-1.4'))
        self.assertFalse(pdf_head(None))


def frame_attack(white):
    """Review r1 attack: a mark the writer counted (pypdf's frame). Its startxref V lands on a COMMENT line in
    pypdf's frame; in pdfium's frame (V+3) it lands on ``white`` and then a one-line table that marks the text
    object free. Same /Root, no second header."""
    out, pos = bytearray(BOM + b'%PDF-1.4\n'), {}
    for n, body in {**OBJS, 5: gen.gen_stream(TEXT)}.items():
        pos[n] = len(out)
        out += b'%d 0 obj\n' % n + body + b'\nendobj\n'
    v = len(out)
    out += b'%  ' + white + b'xref 0 6 0000000000 65535 f  '
    out += b''.join(b'%010d 00000 n  ' % (pos[n] - 3) for n in range(1, 5)) + b'0000000000 00001 f  '
    out += b'trailer << /Size 6 /Root 1 0 R >>\nxref\n0 6\n0000000000 65535 f \n'
    out += b''.join(b'%010d 00000 n \n' % pos[n] for n in range(1, 6))
    return bytes(out + b'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % v)


class TheFrameChoiceUsesPdfiumsOwnWhiteSpace(SimpleTestCase):
    """Review r1, must-fix 1: pdfium also skips 0x80 and 0xff. Its frame must not be judged 'no section' by the
    narrower rules, or the gate keeps text that a pdfium viewer of the stored file shows blank."""

    def test_regression_r1_a_hidden_table_behind_pdfium_white_space(self):
        for white in (b'\x80', b'\xff'):
            with self.subTest(white=white):
                pdf = frame_attack(white)
                self.assertEqual(without_bom(pdf), pdf[3:])            # pdfium's frame is kept
                self.assertFalse(_keeps_text(pdf))

    def test_the_control_with_a_plain_space_keeps_pdfiums_frame_too(self):
        pdf = frame_attack(b' ')
        self.assertEqual(without_bom(pdf), pdf[3:])

    def test_a_linearized_file_keeps_pdfiums_frame(self):
        """Should-fix: a viewer's progressive loader may use the first-page table in pdfium's frame."""
        pdf = build('table', BOM, second=b'%/Linearized\n')
        self.assertEqual(without_bom(pdf), pdf[3:])
        self.assertNotEqual(without_bom(build('table', BOM)), build('table', BOM)[3:])   # control: moved


def hide_attack(wrap, prefix=BOM):
    """Review r2 attack: ``prefix`` + a file whose writer counted it (pypdf's frame is chosen). The text object 5
    sits where pdfium's REBUILD scan never looks: inside a top-level string ('string'), or inside the data of an
    unreferenced stream object 6 ('stream'); the chain's row points straight at it. ``wrap`` None: no hiding."""
    out, pos = bytearray(prefix + b'%PDF-1.4\n'), {}
    for n, body in OBJS.items():
        pos[n] = len(out)
        out += b'%d 0 obj\n' % n + body + b'\nendobj\n'
    obj5 = b'5 0 obj\n' + gen.gen_stream(TEXT) + b'\nendobj\n'
    if wrap == 'string':
        out += b'(\n'
        pos[5] = len(out)
        out += obj5 + b')\n'
    elif wrap == 'stream':
        out += b'6 0 obj\n<< /Length %d >>\nstream\n' % (len(obj5) + 1)
        pos[5] = len(out) + 1
        out += b'\n' + obj5 + b'\nendstream\nendobj\n'
    else:
        pos[5] = len(out)
        out += obj5
    v = len(out)
    out += b'xref\n0 6\n0000000000 65535 f \n' + b''.join(b'%010d 00000 n \n' % pos[n] for n in range(1, 6))
    return bytes(out + b'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % v)


class PdfiumIsNeverHandedTheMovedFrame(SimpleTestCase):
    """Review r2, must-fix: pdfium on the MOVED bytes followed the chain to an object a viewer of the stored file
    (pdfium rebuilding from the cut bytes) never finds, so the gate kept text the viewer shows blank. pdfium now
    always reads the cut bytes; with pypdf's frame chosen the walk takes pdfium as rebuilding (round 3 path)."""

    def test_regression_r2_text_hidden_from_pdfiums_rebuild(self):
        for wrap in ('string', 'stream'):
            with self.subTest(wrap=wrap):
                pdf = hide_attack(wrap)
                self.assertTrue(without_bom(pdf).startswith(b'%PDF-1.4   \n'))       # pypdf's frame chosen
                self.assertFalse(_keeps_text(pdf))
                pdf_pages._layer_memo_clear()
                self.assertNotIn('SIJIL', pdf_pages.pdf_text_layer(pdf))
                pdf_pages._layer_memo_clear()
                self.assertFalse(pdf_pages.first_page_drawn(pdf))

    def test_controls_the_same_shapes_without_hiding_or_without_the_mark_keep_their_text(self):
        self.assertTrue(_keeps_text(hide_attack(None)))
        for wrap in ('string', 'stream'):
            with self.subTest(wrap=wrap):
                self.assertTrue(_keeps_text(hide_attack(wrap, prefix=b'')))

    def test_pdfium_gets_the_cut_and_the_walk_rebuilds_only_for_pypdfs_frame(self):
        from apps.scholarship.pdf_layer_guards import GateReader
        counted_pdf, front = build('table', BOM), BOM + build('table')
        self.assertEqual(pdf_xref_rows.cut_bom(counted_pdf), counted_pdf[3:])
        self.assertEqual(pdf_xref_rows.cut_bom(front), front[3:])
        for name, prefix in OTHER_PREFIXES.items():
            with self.subTest(name):
                pdf = prefix + build('table')
                self.assertIs(pdf_xref_rows.cut_bom(pdf), pdf)
        self.assertEqual(pdf_xref_rows.bom_frame(counted_pdf)[1], True)
        self.assertEqual(pdf_xref_rows.bom_frame(front), (front[3:], False))
        for pdf, rebuilt in ((counted_pdf, True), (front, False), (build('table'), False)):
            reader = GateReader(pdf)
            reader.get_object(5)
            self.assertIs(reader._identity.walk.rebuilt, rebuilt)
        pdfium_run.memo_clear()
        op = {'op': 'words'}
        pdfium_run.ask(counted_pdf, [op])                                   # the child is handed the cut bytes
        self.assertIn(pdfium_run._memo_key(hashlib.sha256(counted_pdf[3:]).digest(), op), pdfium_run._MEMO)
        pdfium_run.memo_clear()


class EveryOtherPrefixKeepsTodaysVerdict(SimpleTestCase):
    def test_a_counted_prefix_that_is_not_the_one_mark_is_refused(self):
        for name, prefix in OTHER_PREFIXES.items():
            with self.subTest(name):
                pdf = counted(DRAWN, prefix)
                self.assertEqual(_read(pdf)[0], False)
                self.assertEqual(_verdict(pdf)[0], 0)


class AMarkDoesNotHideAHostileShape(SimpleTestCase):
    """Each shape is refused without the mark; with the mark (either flavour) it gets the same verdict."""

    def _same(self, plain, flavours):
        refused = _verdict(plain)
        self.assertEqual(refused[0], 0)
        seen = _read(plain)
        self.assertFalse(seen[0])
        for pdf in flavours:
            self.assertEqual(_verdict(pdf), refused)
            self.assertEqual(_read(pdf), seen)

    def test_ocr12_rows_and_generations(self):
        self.assertEqual(_verdict(type_row('x')), (0, UNKNOWN))
        for name, plain in (('unknown row', type_row('x')), ('wrong generation', gen.wrong_generation('contents')),
                            ('xobject generation', gen.wrong_generation('xobject'))):
            with self.subTest(name):
                self._same(plain, (BOM + plain, counted(plain, BOM)))
        for name, plain in (('page node', gen.page_node()), ('object stream', gen.object_stream())):
            with self.subTest(name):
                self._same(plain, (BOM + plain,))

    def test_ocr20_an_annotation_sticker(self):
        for name in ('square_with_ap', 'freetext_no_ap'):
            plain = ocr20._pdf(**ocr20.HOSTILE[name])
            for pdf in (plain, BOM + plain, counted(plain, BOM)):
                with self.subTest(name, size=len(pdf)):
                    self.assertEqual(ocr20._layer(pdf), '')
                    pdf_pages._layer_memo_clear()
                    self.assertFalse(pdf_pages.first_page_drawn(pdf))
        link = ocr20._pdf(annot=ocr20.LINK)                       # the control: a plain link still reads
        self.assertEqual(ocr20._layer(counted(link, BOM)).strip(), 'GENUINE')

    def test_td740_text_off_the_page(self):
        plain = td740._pdf(td740.G + b'BT /F1 24 Tf 72 -400 Td (LULUS) Tj ET')
        for pdf in (plain, BOM + plain, counted(plain, BOM)):
            with self.subTest(size=len(pdf)):
                self.assertTrue(td740._page1_lost(pdf))
        ok = td740._pdf(td740.G + b'BT /F1 24 Tf 72 600 Td (LULUS) Tj ET')
        self.assertTrue(td740._reads(counted(ok, BOM), 'GENUINE LULUS'))
