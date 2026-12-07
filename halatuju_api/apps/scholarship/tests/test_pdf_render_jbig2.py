"""TD-697: a JBIG2 image or mask is allowed by the render pre-filter in one narrow shape, charged by its segment
headers (`pdf_jbig2`), and refused in every other shape.

A genuine scanned letter (fixture f0450bfc: a JPX image whose /Mask is JBIG2, one page information segment and one
immediate generic region) was stored unreadable while every /JBIG2Decode image was refused. Synthetic PDFs only:
the JBIG2 streams are segment headers built here, never encoded (the check reads headers only).
"""
import io
import zlib
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import pdf_jbig2, pdf_pages, pdf_render_check
from apps.scholarship.tests._timing import wall_backstop
from apps.scholarship.tests.test_ocr_visible import _stream
from apps.scholarship.tests.test_pdf_render_check import FULL_PAGE, _a4, _annotated
from apps.scholarship.tests.test_pdf_render_jpx import (
    _cost, _gate, _generic, _jbig2, _jbig2_data, _jpx, _jpx_bytes, _jpx_page, _page_info, _refusal, _segment)

SEG = pdf_jbig2._SEGMENT_WORK
_PAGE_CAP = 'OverBudget: past the render jbig2_work cap'
_DOC_CAP = 'OverBudget: past the render JBIG2 document cap'
#: The fixture letter's shape (TD-697): an A4 page at 100 DPI in colour (JPX) under a 300 DPI JBIG2 mask.
_COLOUR, _MASK = (827, 1169), (2480, 3507)


def _with_globals(parms, globals_obj, w=800, h=600):
    """A page drawing a JBIG2 image whose /DecodeParms is ``parms`` (naming object 7) and object 7 ``globals_obj``."""
    return _jpx_page(_jbig2(w, h, b'/DecodeParms ' + parms), objs={7: globals_obj})


def _globals(data, extra=b''):
    return _stream(b'<< ' + extra, data)


_EOF = _segment(0, 51)


def _pages(*images):
    """A PDF whose page i draws ``images[i]`` (a JBIG2 image object) full page."""
    from pypdf import PdfReader, PdfWriter
    out, writer = io.BytesIO(), PdfWriter()
    for img in images:
        writer.add_page(PdfReader(io.BytesIO(_jpx_page(img))).pages[0])
    writer.write(out)
    return out.getvalue()


class TheFixtureLettersShape(SimpleTestCase):
    def test_a_jbig2_mask_on_a_jpx_image_passes_charged_and_renders(self):
        """The TD-697 regression: the letter's JPX image with its JBIG2 mask (page information, one generic region,
        no end of page) is no longer refused; the mask is charged its own size and pdfium renders the page."""
        mask = _jbig2(*_MASK, mask=True, data=_segment(0, 48, _page_info(*_MASK)) + _segment(1, 38, _generic(*_MASK)))
        img = _jpx(*_COLOUR, _jpx_bytes(*_COLOUR), extra=b'/Mask 7 0 R')
        pdf = _jpx_page(img, objs={7: mask})
        self.assertIsNone(_refusal(pdf))
        cost = _cost(pdf)
        self.assertEqual(cost['jbig2_work'], 2 * 2480 * 3507 + 2 * SEG)
        self.assertEqual(cost['max_image_px'], 2480 * 3507)
        self.assertTrue(pdf_pages.pdf_first_page_png(pdf).startswith(b'\x89PNG'))

    def test_a_plain_jbig2_scan_passes_and_renders(self):
        pdf = _jpx_page(_jbig2(*_MASK))
        self.assertIsNone(_refusal(pdf))
        self.assertEqual(_cost(pdf)['jbig2_work'], 2 * 2480 * 3507 + 3 * SEG)
        self.assertTrue(pdf_pages.pdf_first_page_png(pdf).startswith(b'\x89PNG'))

    def test_other_allowed_shapes_pass(self):
        stripes = (_segment(0, 48, _page_info(800, 600)) + _segment(1, 38, _generic(800, 300))
                   + _segment(2, 50, (299).to_bytes(4, 'big')) + _segment(3, 39, _generic(800, 300, 0, 300))
                   + _segment(4, 50, (599).to_bytes(4, 'big')) + _segment(5, 49) + _segment(6, 51))
        for name, data in (('striped, lossless, end of page then end of file', stripes),
                           ('templates 1 to 3', _jbig2_data(800, 600, [_generic(800, 600, template=t)
                                                                       for t in (1, 2, 3)])),
                           ('TPGDON', _jbig2_data(800, 600, [_generic(800, 600, flags=8)])),
                           ('a referred-to segment', _jbig2_data(800, 600)[:-11] + _segment(2, 49, refs=b'\x01')),
                           ('no region at all', _segment(0, 48, _page_info(800, 600)))):
            with self.subTest(name):
                self.assertIsNone(_refusal(_jpx_page(_jbig2(800, 600, data=data))))

    def test_a_region_with_real_coded_content_renders_its_ink(self):
        """Review round 1: the regression test above decodes 32 zero bytes. Here a 64 x 32 region is truly
        arithmetic coded (T.88 Annex E, template 0, encoded once by a reference MQ coder): its top half blank,
        its bottom half black. The gate passes it and pdfium draws the black half where the data puts it, with
        the nominal AT pixels (the fast path) and with odd ones (the generic path)."""
        for name, at, coded in (('nominal AT', None, _BAND_NOMINAL), ('odd AT', _ODD0, _BAND_ODD)):
            with self.subTest(name):
                data = _jbig2_data(64, 32, [_generic(64, 32, coded=coded, at=at)])
                pdf = _jpx_page(_jbig2(64, 32, data=data))
                self.assertIsNone(_refusal(pdf))
                png = pdf_pages.pdf_first_page_png(pdf)
                self.assertGreater(_grey(png, 0.25), 200)                  # top half: white
                self.assertLess(_grey(png, 0.75), 60)                      # bottom half: black


#: Template 0 AT bytes with every pixel moved one step out: (4,-1) (-4,-1) (3,-2) (-3,-2).
_ODD0 = bytes([4, 0xFF, 0xFC, 0xFF, 3, 0xFE, 0xFD, 0xFE])
#: A 64 x 32 template 0 region, rows 0-15 white and 16-31 black, MQ coded with the nominal and with `_ODD0` AT pixels.
_BAND_NOMINAL = bytes.fromhex('ab1289be97201ce23fffac')
_BAND_ODD = bytes.fromhex('ab1289be989910008fff7fffac')


def _grey(png, down):
    """The grey level of a PNG at its centre column, ``down`` of the way from the top."""
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert('L')
    return im.getpixel((im.width // 2, int(im.height * down)))


class TheAdaptiveTemplatePixels(SimpleTestCase):
    """Review round 1: pdfium decodes a generic region on its fast path only when its AT pixels are the nominal ones
    of its template; any other AT pixels take its generic path (about 2.5 times slower), so they are charged 5/2."""

    def test_the_nominal_at_bytes(self):
        self.assertEqual(pdf_jbig2.NOMINAL_AT, {0: bytes([3, 0xFF, 0xFD, 0xFF, 2, 0xFE, 0xFE, 0xFE]),
                                                1: bytes([3, 0xFF]), 2: bytes([2, 0xFF]), 3: bytes([2, 0xFF])})

    def test_each_template_nominal_and_with_one_pixel_moved(self):
        px = 800 * 600
        for template, nominal in pdf_jbig2.NOMINAL_AT.items():
            for i in range(len(nominal)):
                odd = bytearray(nominal)
                odd[i] = (odd[i] + 1) & 0xFF
                for name, at, region in (('nominal', nominal, px), (f'byte {i} moved', bytes(odd), px * 5 // 2)):
                    if name == 'nominal' and i:
                        continue
                    with self.subTest(template=template, at=name):
                        data = _jbig2_data(800, 600, [_generic(800, 600, template=template, at=at)])
                        pdf = _jpx_page(_jbig2(800, 600, data=data))
                        self.assertIsNone(_refusal(pdf))
                        self.assertEqual(_cost(pdf)['jbig2_work'], px + region + 3 * SEG)

    def test_odd_at_is_refused_where_nominal_passes_just_under_the_page_cap(self):
        """Dictionary 5000 x 7000 + its full region + 3 segments: 70,060,000 with the nominal AT pixels, under the
        75,000,000 cap; 35,000,000 + 87,500,000 + 60,000 with odd ones, past it."""
        nominal = _jpx_page(_jbig2(5000, 7000))
        self.assertIsNone(_refusal(nominal))
        self.assertEqual(_cost(nominal)['jbig2_work'], 2 * 35_000_000 + 3 * SEG)
        odd = _jbig2_data(5000, 7000, [_generic(5000, 7000, at=_ODD0)])
        self.assertEqual(_refusal(_jpx_page(_jbig2(5000, 7000, data=odd))), _PAGE_CAP)

    def test_odd_at_on_a_document_is_charged_5_2(self):
        """One gate call: 3 pages of (20M fill + 50M odd region + 3 segments) = 210,180,000 pass; a fourth page
        (the 4-page semester read) is past the document cap. With nominal AT (40,060,000 a page) 5 pages pass."""
        odd = _jbig2(4000, 5000, data=_jbig2_data(4000, 5000, [_generic(4000, 5000, at=_ODD0)]))
        self.assertIsNone(_gate(_pages(odd, odd, odd)))
        self.assertEqual(_gate(_pages(odd, odd, odd, odd)), _DOC_CAP)
        nominal = _jbig2(4000, 5000)
        self.assertIsNone(_gate(_pages(*[nominal] * 5)))


class TheDictionarySize(SimpleTestCase):
    """Review round 1: the page fill was charged at the dictionary's size, so a 1 x 1 dictionary over a full page
    halved the charge. It is now the largest size the image claims, whatever the dictionary says."""

    def test_a_1_by_1_dictionary_is_charged_as_a_full_one(self):
        for side in ((5000, 7000), (2480, 3507), (800, 600)):
            with self.subTest(side=side):
                data = _jbig2_data(*side)
                small, full = _jpx_page(_jbig2(1, 1, data=data)), _jpx_page(_jbig2(*side, data=data))
                self.assertEqual(_cost(small)['jbig2_work'], _cost(full)['jbig2_work'])
                self.assertEqual(_cost(small)['jbig2_work'], 2 * side[0] * side[1] + 3 * SEG)

    def test_the_1_by_1_trick_is_refused_at_the_same_work(self):
        """One 8480 x 8480 region (71.9 million, under the image pixel cap) passed under a 1 x 1 dictionary at
        71,970,401; it is now charged 143,880,800 like a full dictionary and refused at the page cap."""
        data = _jbig2_data(8480, 8480)
        for name, w, h in (('1 x 1', 1, 1), ('full', 8480, 8480)):
            with self.subTest(name):
                pdf = _jpx_page(_jbig2(w, h, data=data))
                self.assertEqual(_refusal(pdf), _PAGE_CAP)
                reader = pdf_pages._open_pdf(pdf)
                cost = pdf_render_check.page_cost(reader.pages[0], reader, limits=False)
                self.assertEqual(cost['jbig2_work'], 2 * 8480 * 8480 + 3 * SEG)

    def test_a_1_by_1_mask_is_charged_as_a_full_one(self):
        mask = _jbig2(1, 1, mask=True, data=_jbig2_data(*_MASK))
        img = _jpx(*_COLOUR, _jpx_bytes(*_COLOUR), extra=b'/Mask 7 0 R')
        self.assertEqual(_cost(_jpx_page(img, objs={7: mask}))['jbig2_work'], 2 * 2480 * 3507 + 3 * SEG)


class JbigGlobals(SimpleTestCase):
    def test_globals_in_a_dictionary_pass(self):
        self.assertIsNone(_refusal(_with_globals(b'<< /JBIG2Globals 7 0 R >>', _globals(_EOF))))

    def test_globals_in_a_one_entry_array_pass(self):
        self.assertIsNone(_refusal(_with_globals(b'[<< /JBIG2Globals 7 0 R >>]', _globals(_EOF))))

    def test_flate_globals_pass(self):
        self.assertIsNone(_refusal(_with_globals(b'<< /JBIG2Globals 7 0 R >>',
                                                 _globals(zlib.compress(_EOF * 3), b'/Filter /FlateDecode'))))
        self.assertIsNone(_refusal(_with_globals(b'<< /JBIG2Globals 7 0 R >>',
                                                 _globals(zlib.compress(_EOF), b'/Filter [/FlateDecode]'))))

    def test_a_globals_flate_bomb_is_refused_fast(self):
        """Pinned by the work (TD-693): the check asks zlib ONCE, for the cap plus one byte, whatever the bomb holds
        (a second bounded call on the tail would inflate the bomb piece by piece). Time is only the backstop."""
        pdf = _with_globals(b'<< /JBIG2Globals 7 0 R >>',
                            _globals(zlib.compress(b'\x00' * 50_000_000), b'/Filter /FlateDecode'))
        asked, real = [], zlib.decompressobj

        class Counted:
            def __init__(self, *args, **kwargs):
                self._inner = real(*args, **kwargs)

            def decompress(self, data, max_length=0):
                asked.append(max_length)
                return self._inner.decompress(data, max_length)

            def __getattr__(self, name):
                return getattr(self._inner, name)

        only_jbig2 = SimpleNamespace(decompressobj=Counted, error=zlib.error)    # pdf_jbig2's zlib, no other module's
        with wall_backstop(self), mock.patch.object(pdf_jbig2, 'zlib', only_jbig2):
            reason = _refusal(pdf)
        self.assertEqual(reason, 'OverBudget: JBIG2 globals past the render cap')
        self.assertEqual(asked, [65_536 + 1])                # one call, bounded (0 would mean no limit)
        self.assertEqual(pdf_jbig2.MAX_GLOBALS_BYTES, 65_536)

    def test_other_globals_shapes_are_refused(self):
        eof = _globals(_EOF)
        for name, parms, obj, reason in (
                ('a predictor', b'<< /JBIG2Globals 7 0 R >>',
                 _globals(zlib.compress(_EOF), b'/Filter /FlateDecode /DecodeParms << /Predictor 12 >>'),
                 'JBIG2 globals with a filter other than one plain FlateDecode'),
                ('a two-entry /DecodeParms array', b'[<< /JBIG2Globals 7 0 R >> null]', eof,
                 'a JBIG2 image whose /DecodeParms array is not one entry'),
                ('an empty /DecodeParms array', b'[]', eof, 'a JBIG2 image whose /DecodeParms array is not one entry'),
                ('/DecodeParms not a dictionary', b'7', eof, 'a JBIG2 image whose /DecodeParms is not a dictionary'),
                ('globals not a stream', b'<< /JBIG2Globals 7 0 R >>', b'<< >>', 'JBIG2 globals that are not a stream'),
                ('two filters', b'<< /JBIG2Globals 7 0 R >>',
                 _globals(zlib.compress(_EOF).hex().encode() + b'>', b'/Filter [/ASCIIHexDecode /FlateDecode]'),
                 'JBIG2 globals with a filter other than one plain FlateDecode'),
                ('not Flate', b'<< /JBIG2Globals 7 0 R >>', _globals(_EOF, b'/Filter /RunLengthDecode'),
                 'JBIG2 globals with a filter other than one plain FlateDecode'),
                ('Flate that does not inflate', b'<< /JBIG2Globals 7 0 R >>',
                 _globals(b'not zlib', b'/Filter /FlateDecode'), 'JBIG2 globals that do not inflate'),
                ('a page in the globals', b'<< /JBIG2Globals 7 0 R >>',
                 _globals(_segment(0, 48, _page_info(60000, 60000))), 'a JBIG2 segment type outside the whitelist (48)'),
                ('a symbol dictionary in the globals', b'<< /JBIG2Globals 7 0 R >>',
                 _globals(_segment(0, 0, b'\x00' * 20)), 'a JBIG2 segment type outside the whitelist (0)')):
            with self.subTest(name):
                self.assertEqual(_refusal(_with_globals(parms, obj)), 'Refused: ' + reason)


class ARefusedJbig2Stream(SimpleTestCase):
    def _reason(self, data, w=800, h=600):
        return _refusal(_jpx_page(_jbig2(w, h, data=data)))

    def test_a_1_mb_flood_of_empty_segments_is_refused_fast(self):
        """About 95,000 end-of-file segments (11 bytes each): the walk stops at `MAX_SEGMENTS`. Pinned by the work
        (TD-693): the segment headers read, never the seconds. Time is only the backstop."""
        flood = b''.join(_segment(i, 51) for i in range(95_000))
        self.assertGreater(len(flood), 1_000_000)
        with wall_backstop(self), mock.patch.object(
                pdf_jbig2, '_segment_header', wraps=pdf_jbig2._segment_header) as headers:
            self.assertEqual(self._reason(flood), 'Refused: a JBIG2 image with too many segments')
        self.assertLessEqual(headers.call_count, 256)        # the literal, so a raised MAX_SEGMENTS fails here
        flood = _segment(0, 48, _page_info(800, 600)) + b''.join(_segment(i, 50, bytes(4)) for i in range(1, 300))
        self.assertEqual(self._reason(flood), 'Refused: a JBIG2 image with too many segments')

    def test_at_most_max_segments(self):
        ok = _segment(0, 48, _page_info(800, 600)) + b''.join(_segment(i, 51) for i in range(1, 256))
        self.assertIsNone(self._reason(ok))
        self.assertEqual(self._reason(ok + _segment(256, 51)), 'Refused: a JBIG2 image with too many segments')

    def test_lengths_that_do_not_fit(self):
        page = _segment(0, 48, _page_info(800, 600))
        region = _segment(1, 38, _generic(800, 600))
        unknown = region[:7] + b'\xff\xff\xff\xff' + region[11:]
        fits = 'Refused: a JBIG2 segment whose length does not fit the stream'
        for name, data, reason in (('an unknown length', page + unknown, fits),
                                   ('past the stream end', page + region[:-1], fits),
                                   ('a byte left after the last segment', page + region + b'\x00',
                                    'Refused: a JBIG2 segment header cut off'),
                                   ('ten bytes left', page + region + b'\x00' * 10,
                                    'Refused: a JBIG2 segment header cut off')):
            with self.subTest(name):
                self.assertEqual(self._reason(data), reason)

    def test_a_dictionary_size_lie_is_charged_the_page_information(self):
        """A 10 x 10 dictionary over page information claiming 9000 x 9000: charged 81 million pixels, refused."""
        self.assertEqual(self._reason(_jbig2_data(9000, 9000, []), 10, 10),
                         'OverBudget: an image past the render pixel cap')
        small = _jpx_page(_jbig2(10, 10, data=_jbig2_data(4000, 3000, [])))
        self.assertEqual(_cost(small)['max_image_px'], 4000 * 3000)

    def test_a_region_outside_its_page_is_refused(self):
        outside = 'Refused: a JBIG2 region outside its page'
        for name, region in (('wider', _generic(801, 600)), ('lower', _generic(800, 10, 0, 591)),
                             ('a negative x (int32)', _generic(10, 10, 0xFFFFFFF6, 0)),
                             ('no width', _generic(0, 600)), ('a huge height', _generic(1, 0xFFFFFFFF))):
            with self.subTest(name):
                self.assertEqual(self._reason(_jbig2_data(800, 600, [region])), outside)

    def test_page_information_lies_are_refused(self):
        for name, data, reason in (
                ('an unknown height', _segment(0, 48, _page_info(800, 0xFFFFFFFF)),
                 'a JBIG2 page of no size or of unknown height'),
                ('no width', _segment(0, 48, _page_info(0, 600)), 'a JBIG2 page of no size or of unknown height'),
                ('two pages', _segment(0, 48, _page_info(800, 600)) + _segment(1, 48, _page_info(800, 600)),
                 'a JBIG2 page information segment the check cannot follow'),
                ('a short page information', _segment(0, 48, _page_info(800, 600)[:18]),
                 'a JBIG2 page information segment the check cannot follow'),
                ('a region first', _segment(0, 38, _generic(800, 600)), 'a JBIG2 region before the page information'),
                ('a region cut before its AT pixels', _segment(0, 48, _page_info(800, 600))
                 + _segment(1, 38, _generic(800, 600, coded=b'')[:20]), 'a JBIG2 region the check cannot follow'),
                ('a region after the end of page', _jbig2_data(800, 600) + _segment(3, 38, _generic(8, 8)),
                 'a JBIG2 segment after the end of the page'),
                ('an end of page with data', _segment(0, 49, b'\x00'), 'a JBIG2 end segment with data'),
                ('an end of stripe without a page', _segment(0, 50, bytes(4)),
                 'a JBIG2 end of stripe the check cannot follow')):
            with self.subTest(name):
                self.assertEqual(self._reason(data), 'Refused: ' + reason)

    def test_an_mmr_region_is_refused(self):
        """Review round 1: pdfium drew MMR-coded regions blank in the reviewer's probe, so a genuine MMR letter would
        reach the reader as an empty page, and the MMR worst case was never measured. Refused, in a mask too."""
        mmr = 'Refused: a JBIG2 region coded with MMR'
        for name, region in (('MMR', _generic(800, 600, mmr=True)),
                             ('MMR with AT bytes after it', _generic(800, 600, mmr=True, at=pdf_jbig2.NOMINAL_AT[0])),
                             ('MMR, template 2, TPGDON', _generic(800, 600, mmr=True, template=2, flags=8))):
            with self.subTest(name):
                self.assertEqual(self._reason(_jbig2_data(800, 600, [region])), mmr)
        mask = _jbig2(400, 300, mask=True, data=_jbig2_data(400, 300, [_generic(400, 300, mmr=True)]))
        img = _jpx(40, 30, _jpx_bytes(40, 30), extra=b'/Mask 7 0 R')
        self.assertEqual(_refusal(_jpx_page(img, objs={7: mask})), mmr)

    def test_region_flags_past_tpgdon_are_refused(self):
        """Bit 4 (EXTTEMPLATE: pdfium ignores it and reads 8 AT bytes) and the reserved bits 5-7."""
        for bit in (0x10, 0x20, 0x40, 0x80):
            with self.subTest(bit=bit):
                self.assertEqual(self._reason(_jbig2_data(800, 600, [_generic(800, 600, flags=bit)])),
                                 'Refused: a JBIG2 region with flags the check cannot follow')

    def test_a_region_too_short_for_its_flags_or_at_bytes_is_refused(self):
        cut = 'Refused: a JBIG2 region the check cannot follow'
        for name, template, keep in (('region info only, no flags', 0, 17), ('template 0, 7 of 8 AT bytes', 0, 25),
                                     ('template 0, no AT bytes', 0, 18), ('template 1, 1 of 2 AT bytes', 1, 19),
                                     ('template 3, no AT bytes', 3, 18)):
            with self.subTest(name):
                region = _generic(800, 600, template=template, coded=b'')[:keep]
                self.assertEqual(self._reason(_jbig2_data(800, 600, [region])), cut)
        for template, keep in ((0, 26), (1, 20), (2, 20), (3, 20)):              # exactly its AT bytes, no data
            with self.subTest(template=template, keep=keep):
                region = _generic(800, 600, template=template, coded=b'')
                self.assertEqual(len(region), keep)
                self.assertIsNone(self._reason(_jbig2_data(800, 600, [region])))

    def test_an_unlisted_segment_type_is_refused(self):
        page = _segment(0, 48, _page_info(800, 600))
        for kind in (0, 4, 6, 7, 16, 20, 22, 23, 36, 40, 42, 43, 52, 53, 62, 63):
            with self.subTest(kind=kind):
                self.assertEqual(self._reason(page + _segment(1, kind, _generic(800, 600))),
                                 f'Refused: a JBIG2 segment type outside the whitelist ({kind})')

    def test_referred_to_segments_are_bounded(self):
        page = _segment(0, 48, _page_info(800, 600))
        for name, seg, reason in (
                ('five', _segment(9, 49, refs=bytes(range(5))), 'a JBIG2 segment referring to too many segments'),
                ('the long form', (9).to_bytes(4, 'big') + bytes([49, 0xE0, 0, 0, 1, 0]) + b'\x01' + bytes(4),
                 'a JBIG2 segment referring to too many segments'),
                ('a later one', _segment(1, 49, refs=b'\x02'), 'a JBIG2 segment referring to a later one'),
                ('itself', _segment(1, 49, refs=b'\x01'), 'a JBIG2 segment referring to a later one')):
            with self.subTest(name):
                self.assertEqual(self._reason(page + seg), 'Refused: ' + reason)
        wide = (300).to_bytes(4, 'big') + bytes([49, 0x20]) + (299).to_bytes(2, 'big') + b'\x01' + bytes(4)
        self.assertIsNone(self._reason(page + wide))                     # a 2-byte number past segment 256

    def test_a_header_cut_off(self):
        self.assertEqual(self._reason(_segment(0, 48, _page_info(800, 600))[:9]),
                         'Refused: a JBIG2 segment header cut off')

    def test_another_filter_or_more_bits_are_refused(self):
        img = _jbig2(800, 600)
        for name, obj, reason in (
                ('Flate before JBIG2', _jbig2(800, 600).replace(b'/Filter /JBIG2Decode',
                                                                b'/Filter [/FlateDecode /JBIG2Decode]'),
                 'Refused: a JBIG2 image with another filter'),
                ('8 bits', img.replace(b'/BitsPerComponent 1', b'/BitsPerComponent 8'),
                 'Refused: a JBIG2 image that is not 1 bit a pixel'),
                ('RGB', img.replace(b'/DeviceGray', b'/DeviceRGB'), 'Refused: a JBIG2 image that is not 1 bit a pixel')):
            with self.subTest(name):
                self.assertEqual(_refusal(_jpx_page(obj)), reason)


class TheJbig2WorkCaps(SimpleTestCase):
    def test_the_page_cap_boundary(self):
        """Dictionary 5000 x 7000 (35 million) + its full region (35 million) + 4 segments: 70,080,000; a second
        region of 4,920,000 pixels reaches the 75,000,000 cap exactly, one row more is past it."""
        self.assertEqual(pdf_jbig2.MAX_PAGE_JBIG2_WORK, 75_000_000)
        for rows, reason in ((4920, None), (4921, _PAGE_CAP)):
            data = _jbig2_data(5000, 7000, [_generic(5000, 7000), _generic(1000, rows)])
            with self.subTest(rows=rows):
                self.assertEqual(_refusal(_jpx_page(_jbig2(5000, 7000, data=data))), reason)

    def test_regions_are_charged_each(self):
        """pdfium decodes every region at its own size: six full-page regions of 12 million are past the cap."""
        data = _jbig2_data(3000, 4000, [_generic(3000, 4000)] * 6)
        self.assertEqual(_refusal(_jpx_page(_jbig2(3000, 4000, data=data))), _PAGE_CAP)
        data = _jbig2_data(2480, 3507, [_generic(2480, 3507)] * 4)
        self.assertEqual(_cost(_jpx_page(_jbig2(2480, 3507, data=data)))['jbig2_work'], 5 * 2480 * 3507 + 6 * SEG)

    def test_drawn_twice_is_charged_twice(self):
        pdf = _jpx_page(_jbig2(5000, 7000), draws=2)
        self.assertEqual(_refusal(pdf), _PAGE_CAP)

    def test_the_document_cap(self):
        """Three A4 600 DPI pages (69.6 million each) pass; a fourth is past the 215,000,000 cap of one gate call."""
        page = _jbig2(4960, 7014)
        self.assertIsNone(_gate(_pages(page, page, page)))
        self.assertEqual(_gate(_pages(page, page, page, page)), _DOC_CAP)


class TheSameRuleEverywhere(SimpleTestCase):
    """An image, its /SMask or /Mask, a form, an annotation's appearance: one rule."""
    FLOOD = b''.join(_segment(i, 51) for i in range(300))

    def _places(self, img):
        colour = _jpx(40, 30, _jpx_bytes(40, 30), extra=b'/SMask 7 0 R')
        masked = _jpx(40, 30, _jpx_bytes(40, 30), extra=b'/Mask 7 0 R')
        form = _stream(b'<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Resources << /XObject << '
                       b'/Im1 7 0 R >> >>', b'/Im1 Do')
        annot = {6: b'<< /Type /Annot /Subtype /Stamp /Rect [0 0 595 842] /AP << /N 7 0 R >> >>',
                 7: _stream(b'<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Resources << /XObject << '
                            b'/Im0 8 0 R >> >>', FULL_PAGE + b'/Im0 Do'), 8: img}
        return (('an image', _jpx_page(img)),
                ('an /SMask', _jpx_page(colour, objs={7: img.replace(b'/ImageMask true', b'/ColorSpace /DeviceGray')})),
                ('a /Mask', _jpx_page(masked, objs={7: img})),
                ('a form', _a4(b'q ' + FULL_PAGE + b'/Fm0 Do Q', b'/XObject << /Fm0 6 0 R >>', {6: form, 7: img})),
                ('an annotation', _annotated(b'', b'6 0 R', annot)))

    def test_allowed_everywhere(self):
        for name, pdf in self._places(_jbig2(800, 600, mask=True)):
            with self.subTest(name):
                self.assertIsNone(_refusal(pdf))

    def test_refused_everywhere(self):
        for name, pdf in self._places(_jbig2(800, 600, mask=True, data=self.FLOOD)):
            with self.subTest(name):
                self.assertEqual(_refusal(pdf), 'Refused: a JBIG2 image with too many segments')
