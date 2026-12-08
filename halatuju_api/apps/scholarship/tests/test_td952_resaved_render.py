"""TD-952 (owner decision 8 Dec 2026, option A): a PDF refused only for being saved again is DRAWN, never refused.

The render gate keeps Job 1 (a text layer that can differ from what is drawn; every crash and cost guard). Job 2
(refusing a re-saved, incrementally updated or joined file) is replaced: such a file is drawn from pdfium's own
copy, which passes the whole gate first. Its text layer goes through the strict gate as before: hidden when the
update rewrote something the text walk reads, so no rules lane can lock a value from it (an update of only a
picture's soft mask keeps its text). Fix round 1: COPY only for the shape of a genuine re-save (no rebuild, plain
headers, each rewritten number's newest row on one plain copy, no other refusal behind a Job 2 one). Fix round 2:
that copy is the number's last header in the file, and no pdf.js repair trigger (an object 0 row in use, a row of
unknown type, a newest trailer with no /Root), so a repairing viewer draws what pdfium draws. Fix round 3: no number
whose newest row is in use in a lower generation than an older row of it (pdfium keeps the higher). Synthetic files only (filled rectangles and one invented line of text); the four real re-saved cases are
read in place from $HALATUJU_FIXTURES_ROOT when it is set (unset: nothing is measured), and only ids, counts and
yes/no answers are ever asserted, never a document's text.
"""
import os
import re
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import offer_exact, pdf_ink, pdf_object_identity, pdf_pages, pdf_render_check
from apps.scholarship import pdf_render_copy, pdf_rules_pages, pdfium_run
from apps.scholarship import spm_cert_parse
from apps.scholarship.eval import render_check_corpus
from apps.scholarship.pdf_render_check import AS_IS, COPY, REFUSED, render_route, resaved
from apps.scholarship.tests import _pdf_generations as gen
from apps.scholarship.tests.test_pdf_render_check import HOSTILE

PNG = b'\x89PNG'
ALL = (lambda n: range(min(n, 30)))
#: An invented line, drawn in a standard font (no personal data).
TEXT = b'BT /F1 18 Tf 72 700 Td (UNIVERSITI CONTOH SURAT TAWARAN 2026) Tj ET'
FONT_PAGE = gen.page(b'/Font << /F1 4 0 R >>')
FONT = b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'


def _text_file(update: bool, second: bytes = TEXT) -> bytes:
    """One page drawing ``TEXT``; with ``update`` the same file saved again (an incremental update rewriting
    the page's contents as ``second``, the shape of the corpus's re-saved letters)."""
    d = gen._base(gen.GenDoc(), FONT_PAGE).obj(4, 0, FONT).obj(5, 0, gen.gen_stream(TEXT))
    d.table(gen.ents(1, 2, 3, 4, 5))
    if update:
        d.obj(5, 0, gen.gen_stream(second)).table([(5, 'n', 0, (5, 0))])
    return d.bytes()


def _heavy_update() -> bytes:
    """A light page saved again with a page that fills itself 20,000 times (past the paint cap): the update is
    what pdfium (and the officer's viewer) draws."""
    d = gen._base(gen.GenDoc(), gen.page()).obj(5, 0, gen.gen_stream(gen.LIGHT)).table(gen.ents(1, 2, 3, 5))
    return d.obj(5, 0, gen.gen_stream(gen.HEAVY)).table([(5, 'n', 0, (5, 0))]).bytes()


class TheClosedList(SimpleTestCase):
    """Question 1: Job 2 is a closed list of whole reasons; anything else is Job 1 and stays refused."""

    def test_the_resaved_reasons(self):
        for why in ('OverBudget: object 16 has a cross-reference row that is not its one copy',
                    'OverBudget: object 5 has more than one copy',
                    'OverBudget: object 5 is in use in more than one generation',
                    'OverBudget: object 5 is free in a newer cross-reference row',
                    'OverBudget: a trailer names another document root'):
            with self.subTest(why=why):
                self.assertTrue(resaved(why))

    def test_everything_else_is_job_1(self):
        for why in (None, '', 'OverBudget: a cross-reference row the gate and the renderer may read differently',
                    'OverBudget: object 3 has no cross-reference row',
                    'OverBudget: object 3 has a cross-reference row of an unknown type',
                    'OverBudget: object 5 exists but the gate did not read it',
                    'OverBudget: object 5 was read from bytes that are not its header',
                    'OverBudget: object 5 is not where the cross-reference packs it',
                    'OverBudget: a trailer names an encryption the gate did not read',
                    'OverBudget: an object stream the cross-reference does not name',
                    'OverBudget: an object number the gate and the renderer may read differently',
                    'OverBudget: an object header the gate cannot read',
                    'OverBudget: a name the renderer may read as /Root',
                    "Refused: an image filter outside the whitelist ('/LZWDecode')",
                    'ValueError: object 5 has more than one copy',            # another type: not the identity check
                    'OverBudget: object 5 has more than one copy, and more',  # whole reason only
                    'OverBudget: a page tree past the node cap'):
            with self.subTest(why=why):
                self.assertFalse(resaved(why))

    def test_a_job_1_refusal_asks_pdfium_for_nothing(self):
        for pdf in (HOSTILE['an image filter outside the whitelist'], gen.wrong_generation('contents')):
            with self.subTest(size=len(pdf)), mock.patch.object(pdfium_run, 'ask') as ask:
                route = render_route(pdf, ALL)
                self.assertEqual((route.kind, route.source), (REFUSED, None))
                ask.assert_not_called()
                self.assertIsNone(pdf_pages.pdf_first_page_png(pdf))


class AResavedFileIsDrawn(SimpleTestCase):
    def test_an_incremental_update_is_drawn_from_pdfiums_copy(self):
        pdf = gen.incremental()
        n, why = pdf_render_check.render_refusal(pdf, ALL)
        self.assertTrue(resaved(why))                     # the strict gate still says why
        route = render_route(pdf, ALL)
        self.assertEqual((route.kind, route.count, route.account, route.reason), (COPY, 1, pdf, why))
        self.assertNotEqual(route.source, pdf)
        self.assertEqual(pdf_render_check.render_refusal(route.source, ALL), (1, None))   # the copy passed it all
        self.assertTrue(pdf_pages.pdf_first_page_png(pdf).startswith(PNG))
        self.assertEqual([p[:4] for p in pdf_pages.pdf_page_pngs(pdf, 3)], [PNG])
        self.assertTrue(pdf_pages.pdf_pages_png(pdf).startswith(PNG))

    def test_each_resaved_shape_is_drawn(self):
        for name, pdf in (('generation bump', gen.incremental(bump=True, ref=b'5 1 R')),
                          ('text update', _text_file(True)),
                          ('the update draws more', gen.incremental(first=gen.LIGHT * 3))):
            with self.subTest(name=name):
                self.assertTrue(resaved(pdf_render_check.render_refusal(pdf, ALL)[1]))
                self.assertEqual(render_route(pdf, ALL).kind, COPY)
                self.assertTrue(pdf_pages.pdf_first_page_png(pdf).startswith(PNG))

    def test_the_copys_children_are_charged_to_the_upload(self):
        pdf = gen.incremental()
        with mock.patch.object(pdfium_run, 'ask', wraps=pdfium_run.ask) as ask:
            self.assertIsNotNone(pdf_pages.pdf_first_page_png(pdf))
        renders = [c for c in ask.call_args_list if c.args[1][0]['op'] == 'render']
        self.assertTrue(renders)
        for c in renders:
            self.assertEqual(c.kwargs.get('account'), pdf)
        saves = [c for c in ask.call_args_list if c.args[1][0]['op'] == 'letters']
        self.assertEqual([c.args[0] for c in saves], [pdf])            # the save runs on the upload, its own budget

    def test_no_copy_is_refused(self):
        pdf = gen.incremental()
        with mock.patch.object(pdf_render_copy, 'pdfium_copy', return_value=(b'', False)):
            route = render_route(pdf, ALL)
            self.assertEqual(route.kind, REFUSED)
            self.assertTrue(route.reason.endswith('(no pdfium copy)'))
            self.assertIsNone(pdf_pages.pdf_first_page_png(pdf))
        with mock.patch.object(pdfium_run, 'ask', return_value=None):      # the child failed or ran out of time
            self.assertEqual(render_route(pdf, ALL).kind, REFUSED)

    def test_a_copy_pdfium_rebuilt_is_refused(self):
        """Fix round 1 (a): pdfium's own word that it rebuilt the upload (the last copy of a number won) refuses."""
        pdf = gen.incremental()
        copy, own = pdf_render_check.pdfium_copy(pdf)
        self.assertTrue(copy)
        self.assertFalse(own)                                  # a genuine save: pdfium read its own table
        with mock.patch.object(pdf_render_copy, 'pdfium_copy', return_value=(copy, True)):
            route = render_route(pdf, ALL)
        self.assertEqual(route.kind, REFUSED)
        self.assertTrue(route.reason.endswith('(not a plain re-save: the renderer rebuilt it)'))


class TheCrashGuardsHold(SimpleTestCase):
    """Question 2: a Job 2 file cannot dodge a crash or cost guard. The whole gate runs on pdfium's copy, the very
    objects pdfium renders; a page only pdfium would draw is walked there and refused by the same caps."""

    def test_a_heavy_update_is_refused(self):
        """The recording gate (fix round 1) walks on past the Job 2 reason, into the update's heavy page: the cap
        refuses the upload itself, before any copy."""
        pdf = _heavy_update()
        self.assertTrue(resaved(pdf_render_check.render_refusal(pdf, ALL)[1]))
        with mock.patch.object(pdfium_run, 'ask', wraps=pdfium_run.ask) as ask:
            route = render_route(pdf, ALL)
        self.assertEqual((route.kind, route.reason), (REFUSED, 'OverBudget: past the render paint_px cap'))
        self.assertFalse([c for c in ask.call_args_list if c.args[1][0]['op'] == 'letters'])
        self.assertIsNone(pdf_pages.pdf_first_page_png(pdf))
        self.assertEqual(pdf_pages.pdf_page_pngs(pdf, 3), [])
        self.assertIsNone(pdf_pages.pdf_pages_png(pdf))

    def test_a_page_only_pdfium_draws_is_refused_before_any_copy(self):
        """Review round 3's hides: pypdf (the gate's own reader) reads a LIGHT page, pdfium a HEAVY one, after a
        rebuild. Fix round 1: not the shape of a genuine re-save, so refused with no copy asked for."""
        for name, pdf in (('second page header', gen.high_byte_header()),
                          ('second trailer root', gen.high_byte_trailer(b'/Root'))):
            with self.subTest(name=name), mock.patch.object(pdfium_run, 'ask', wraps=pdfium_run.ask) as ask:
                self.assertTrue(resaved(pdf_render_check.render_refusal(pdf, ALL)[1]))
                route = render_route(pdf, ALL)
                self.assertEqual(route.kind, REFUSED)
                self.assertIn('(not a plain re-save: ', route.reason)
                self.assertFalse([c for c in ask.call_args_list if c.args[1][0]['op'] == 'letters'])
                self.assertIsNone(pdf_pages.pdf_first_page_png(pdf))

    def test_a_heavy_copy_is_refused_on_the_copy(self):
        """Should a copy ever hold what the upload's gate did not walk, the whole gate on the copy still refuses."""
        pdf = gen.incremental()
        heavy = gen._base(gen.GenDoc(), gen.page()).obj(5, 0, gen.gen_stream(gen.HEAVY)).table(
            gen.ents(1, 2, 3, 5)).bytes()
        with mock.patch.object(pdf_render_copy, 'pdfium_copy', return_value=(heavy, False)):
            route = render_route(pdf, ALL)
        self.assertEqual(route.kind, REFUSED)
        self.assertIn('(pdfium copy: OverBudget: past the render paint_px cap)', route.reason)

    def test_the_copy_runs_the_whole_gate(self):
        pdf, seen = gen.incremental(), []
        real = pdf_render_check.render_refusal

        def spy(data, pick):
            seen.append(data)
            return real(data, pick)
        with mock.patch.object(pdf_render_check, 'render_refusal', spy):
            route = render_route(pdf, ALL)
        self.assertEqual(seen, [pdf, route.source])


def _amount(rm: bytes) -> bytes:
    """An invented amount line in the standard font (no personal data)."""
    return gen.gen_stream(b'BT /F1 18 Tf 72 700 Td (JUMLAH BIASISWA RM ' + rm + b') Tj ET')


def _two_copies_rebuilt() -> bytes:
    """Attack A: the table names object 5 'RM 100'; after %%EOF an UNNAMED copy says 'RM 900', then more than
    4 KB of junk, so pdfium finds no startxref, rebuilds, and the last copy wins."""
    d = gen._base(gen.GenDoc(), FONT_PAGE).obj(4, 0, FONT).obj(5, 0, _amount(b'100')).table(gen.ents(1, 2, 3, 4, 5))
    return d.bytes() + b'5 0 obj\n' + _amount(b'900') + b'\nendobj\n' + gen.LONG_TAIL


def _odd_header_named(sep: bytes, clean_copy: bool = True) -> bytes:
    """Attack B: the table names a '5<sep>0<sep>obj' header saying 'RM 900'; with ``clean_copy`` a plain
    '5 0 obj' saying 'RM 100' follows it, unnamed. pdfium does not rebuild."""
    d = gen._base(gen.GenDoc(), FONT_PAGE).obj(4, 0, FONT)
    d.off[(5, 0)] = len(d.out)
    d.out += b'5' + sep + b'0' + sep + b'obj\n' + _amount(b'900') + b'\nendobj\n'
    if clean_copy:
        d.out += b'5 0 obj\n' + _amount(b'100') + b'\nendobj\n'
    return d.table(gen.ents(1, 2, 3, 4, 5)).bytes()


def _decoy_over_orphan() -> bytes:
    """A forgery (an object stream no row names packs a second page 3, which pdfium's rebuild reads) behind a
    decoy: a comment '%/Root 99 0 R' before it, which meets the Job 2 trailer reason first (`gen.orphan_object_stream`
    with the decoy in front)."""
    packed = b'3 0 ' + gen.page(contents=b'7 0 R')
    stm = gen.gen_stream(packed, b'<< /Type /ObjStm /N 1 /First 4')
    return gen._one_table([('c', b'%/Root 99 0 R\n'), ('p', gen._o(3, gen.page(contents=b'6 0 R'))),
                           ('l', gen._o(6, gen.gen_stream(gen.LIGHT))), ('h', gen._o(7, gen.gen_stream(gen.HEAVY))),
                           ('s', gen._o(9, stm))], [(3, 'p'), (6, 'l')])


def _smask_update() -> bytes:
    """A page of ``TEXT`` and a 1x1 picture whose soft mask (object 7) an incremental update rewrites; nothing the
    text layer reads is written twice."""
    res = b'/Font << /F1 4 0 R >> /XObject << /Im1 6 0 R >>'
    img = b'<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceRGB /BitsPerComponent 8 ' \
          b'/SMask 7 0 R'
    mask = b'<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceGray /BitsPerComponent 8'
    d = gen._base(gen.GenDoc(), gen.page(res)).obj(4, 0, FONT)
    d.obj(5, 0, gen.gen_stream(TEXT + b'\nq 50 0 0 50 72 500 cm /Im1 Do Q'))
    d.obj(6, 0, gen.gen_stream(b'\x00\x00\x00', img)).obj(7, 0, gen.gen_stream(b'\x00', mask))
    d.table(gen.ents(1, 2, 3, 4, 5, 6, 7))
    return d.obj(7, 0, gen.gen_stream(b'\xff', mask)).table([(7, 'n', 0, (7, 0))]).bytes()


#: The number of the type-3 row: nothing uses it, and it is the stream's LAST row. pypdf (not strict) does not read a
#: type-3 row's two fields, so every row after one is misread (pypdf 6.21.4): a looked-up number there is refused as
#: Job 1 ('read from bytes that are not its header'), which is not what these tests are for.
_UNUSED = 30


def _repair_form(pdf: bytes, form: str) -> bytes:
    """Fix round 2: the newest section given a pdf.js repair trigger, offsets unchanged. 'no_root': the newest
    trailer loses its /Root (pypdf takes the older one); 'object_0': the newest table's object 0 row is in use."""
    if form == 'no_root':
        i = pdf.rfind(b' /Root 1 0 R')
        return pdf[:i] + pdf[i + len(b' /Root 1 0 R'):]          # after the newest table: no offset moves
    if form == 'object_0':
        i = pdf.rfind(b'0000000000 65535 f \n') + 17
        return pdf[:i] + b'n' + pdf[i + 1:]
    return pdf


def _file_order(form: str = 'plain') -> bytes:
    """Fix round 2, attack 1: object 5 written twice, 'RM 900' then 'RM 100'. The first save's table names the
    LATER copy (RM 100); the update's names the EARLIER one (RM 900). pypdf and pdfium follow the newest row (RM
    900); pdf.js in repair mode keeps the last copy in the file (RM 100). Every header plain, no rebuild. ``form``
    'plain', 'no_root' or 'object_0' (`_repair_form`), or 'type_3': cross-reference streams, the update's holding a
    type-3 row for a number nothing uses."""
    d = gen._base(gen.GenDoc(), FONT_PAGE).obj(4, 0, FONT).obj(5, 0, _amount(b'900'))
    d.off[('early', 5)] = d.off[(5, 0)]
    d.obj(5, 0, _amount(b'100'))
    if form == 'type_3':
        d.xstm(20, gen.ents(1, 2, 3, 4, 5))
        return d.xstm(21, [(5, 'n', 0, ('early', 5)), (_UNUSED, 'u', 0, None)]).bytes()
    d.table(gen.ents(1, 2, 3, 4, 5)).table([(5, 'n', 0, ('early', 5))])
    return _repair_form(d.bytes(), form)


def _new_catalogue(form: str = 'plain') -> bytes:
    """Fix round 2, attack 2: the update adds a whole new catalogue (objects 7 to 10, 'RM 900') and leaves the old
    tree (1 to 5, 'RM 100') in the file. pypdf and pdfium follow the update's /Root; pdf.js in repair mode takes
    the first trailer's. ``form`` 'plain' or 'stream' (no repair trigger, tables or cross-reference streams: every
    viewer follows the update, a genuine shape), 'object_0' (`_repair_form`) or 'type_3' (cross-reference streams,
    a type-3 row for a number nothing uses)."""
    streams = form in ('stream', 'type_3')
    d = gen._base(gen.GenDoc(), FONT_PAGE).obj(4, 0, FONT).obj(5, 0, _amount(b'100'))
    if streams:
        d.xstm(20, gen.ents(1, 2, 3, 4, 5))
    else:
        d.table(gen.ents(1, 2, 3, 4, 5))
    d.obj(7, 0, b'<< /Type /Catalog /Pages 8 0 R >>').obj(8, 0, b'<< /Type /Pages /Kids [9 0 R] /Count 1 >>')
    d.obj(9, 0, gen.page(b'/Font << /F1 4 0 R >>', b'10 0 R').replace(b'/Parent 2 0 R', b'/Parent 8 0 R'))
    d.obj(10, 0, _amount(b'900'))
    if streams:
        odd = [(_UNUSED, 'u', 0, None)] if form == 'type_3' else []
        return d.xstm(21, gen.ents(7, 8, 9, 10) + odd, root=7).bytes()
    return _repair_form(d.table(gen.ents(7, 8, 9, 10), root=7).bytes(), form)


def _section(d, older: str, num: int, rows):
    """A section of ``rows``: a classic table ('table') or a cross-reference stream ('stream', object ``num``)."""
    return d.xstm(num, rows) if older == 'stream' else d.table(rows)


def _lower_generation(older: str, newer: str, high: int = 1) -> bytes:
    """Fix round 3, H1: object 5 'RM 900' in generation ``high`` in the older section; the newer section lists
    'RM 100', written last, in generation ``high`` - 1, which the page refers to. pdfium keeps the higher
    generation (RM 900, what the copy shows); pypdf and pdf.js read the newer row (RM 100)."""
    low = high - 1
    d = gen._base(gen.GenDoc(), gen.page(b'/Font << /F1 4 0 R >>', b'5 %d R' % low)).obj(4, 0, FONT)
    d.obj(5, high, _amount(b'900'))
    _section(d, older, 20, gen.ents(1, 2, 3, 4) + [(5, 'n', high, (5, high))])
    d.obj(5, low, _amount(b'100'))
    return _section(d, newer, 21, [(5, 'n', low, (5, low))]).bytes()


#: Fix round 3, H2: a font /Encoding that draws every '1' as a '9' (invented, no personal data).
NINE = b'<< /Type /Encoding /Differences [49 /nine] >>'


def _freed_then_used(older: str, free_gen: int = 1, reuse_gen: int = 0) -> bytes:
    """Fix round 3, H2: the older section frees object 6 in generation ``free_gen``; a newer classic table brings
    6 back in use in generation ``reuse_gen`` (one header): the font's /Encoding, '1' drawn as '9'. The page's
    contents ('RM 100') are saved again unchanged (the Job 2 reason). Where ``reuse_gen`` is below ``free_gen``,
    pdfium reads 6 as null (RM 100) and pypdf reads it (RM 900); a reuse in the freed generation is genuine."""
    font = b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding 6 %d R >>' % reuse_gen
    d = gen._base(gen.GenDoc(), FONT_PAGE).obj(4, 0, font).obj(5, 0, _amount(b'100'))
    _section(d, older, 20, gen.ents(1, 2, 3, 4, 5) + [(6, 'f', free_gen, None)])
    d.obj(5, 0, _amount(b'100')).obj(6, reuse_gen, NINE)
    return d.table([(5, 'n', 0, (5, 0)), (6, 'n', reuse_gen, (6, reuse_gen))]).bytes()


class NotAPlainResave(SimpleTestCase):
    """Fix round 1: COPY only for the shape of a genuine re-save, where the AI and the officer see the same thing.
    Each crafted file carries ordinary text; each is refused, and pdfium is never asked for a copy. Fix round 2:
    each is refused for the reason it was built to meet (`_refused_without_copy` asserts it), not another."""

    def _refused(self, pdf):
        self.assertTrue(resaved(pdf_render_check.render_refusal(pdf, ALL)[1]))    # before round 1: on to a copy
        with mock.patch.object(pdfium_run, 'ask', wraps=pdfium_run.ask) as ask:
            route = render_route(pdf, ALL)
        self.assertEqual((route.kind, route.source, route.account), (REFUSED, None, None))
        self.assertFalse([c for c in ask.call_args_list if c.args[1][0]['op'] == 'letters'])
        self.assertIsNone(pdf_pages.pdf_first_page_png(pdf))
        return route

    def _refused_without_copy(self, pdf, shape: str):
        """Refused as NOT a plain re-save, for ``shape`` (`Identity.resave_shape`'s reason)."""
        route = self._refused(pdf)
        self.assertTrue(route.reason.endswith('(not a plain re-save: %s)' % shape), route.reason)
        return route

    def test_attack_a_two_copies_and_a_rebuild(self):
        self._refused_without_copy(_two_copies_rebuilt(), 'the renderer rebuilds its table')

    def test_attack_b_the_row_names_an_odd_header(self):
        for sep in (b'\x80', b'\xff'):
            with self.subTest(sep=sep):
                self._refused_without_copy(_odd_header_named(sep), 'an object header not in the plain form')

    def test_a_single_odd_header(self):
        self._refused_without_copy(_odd_header_named(b'\x80', clean_copy=False),
                                   'an object header not in the plain form')

    def test_a_decoy_cannot_hide_a_forgery(self):
        route = self._refused(_decoy_over_orphan())      # the strict gate meets the decoy first
        self.assertEqual(route.reason, 'OverBudget: an object stream the cross-reference does not name')

    def test_the_newest_row_names_an_earlier_copy(self):
        """Fix round 2, finding 1: the newest row's copy must be the LAST header of its number in the file."""
        for form, shape in (('plain', 'object 5 has a later copy than its newest row names'),
                            ('no_root', 'the newest trailer names no document root'),
                            ('object_0', 'object 0 is not free in a cross-reference row'),
                            ('type_3', 'a cross-reference row of an unknown type')):
            with self.subTest(form=form):
                self._refused_without_copy(_file_order(form), shape)

    def test_the_file_order_alone_refuses_each_form(self):
        """Finding 1 holds without finding 2: with no repair trigger checked, every form is still refused."""
        with mock.patch.object(pdf_object_identity.Identity, '_repair_trigger', return_value=None):
            for form in ('plain', 'no_root', 'object_0', 'type_3'):
                with self.subTest(form=form):
                    self._refused_without_copy(_file_order(form),
                                               'object 5 has a later copy than its newest row names')

    def test_a_new_catalogue_with_a_repair_trigger(self):
        """Fix round 2, finding 2: a recorded 'a trailer names another document root' copies only where no viewer
        repairs (pdf.js would take the first trailer's catalogue)."""
        for form, shape in (('object_0', 'object 0 is not free in a cross-reference row'),
                            ('type_3', 'a cross-reference row of an unknown type')):
            with self.subTest(form=form):
                self._refused_without_copy(_new_catalogue(form), shape)

    def test_a_new_catalogue_alone_is_drawn(self):
        """The genuine shape (fixture 3754's reason): every viewer follows the update's /Root."""
        for form in ('plain', 'stream'):
            with self.subTest(form=form):
                pdf = _new_catalogue(form)
                self.assertEqual(pdf_render_check.render_refusal(pdf, ALL)[1],
                                 'OverBudget: a trailer names another document root')
                route = render_route(pdf, ALL)
                self.assertEqual((route.kind, route.count, route.account), (COPY, 1, pdf))
                self.assertTrue(pdf_pages.pdf_first_page_png(pdf).startswith(PNG))

    def test_a_genuine_plain_save_is_still_drawn(self):
        pdf = _text_file(True, second=b'BT /F1 18 Tf 72 700 Td (JUMLAH BIASISWA RM 100) Tj ET')
        self.assertTrue(resaved(pdf_render_check.render_refusal(pdf, ALL)[1]))
        route = render_route(pdf, ALL)
        self.assertEqual((route.kind, route.count, route.account), (COPY, 1, pdf))
        self.assertTrue(pdf_pages.pdf_first_page_png(pdf).startswith(PNG))

    def test_a_newer_row_with_a_lower_generation(self):
        """Fix round 3, H1: a newer row drops object 5's generation (1 to 0, 2 to 1); pdfium keeps the older,
        higher one. Before round 3 every form went to COPY (on 'object 5 is in use in more than one generation')."""
        for older, newer, high in _H1:
            with self.subTest(older=older, newer=newer, high=high):
                self._refused_without_copy(_lower_generation(older, newer, high),
                                           'object 5 has a newer row with a lower generation')

    def test_a_newer_row_brings_back_a_number_freed_in_a_higher_generation(self):
        """Fix round 3, H2: object 6 (the font's /Encoding) freed in generation 1 or 65535, brought back in
        generation 0 by a newer table; pdfium reads it as null. Before round 3 each form went to COPY (on the
        page contents' 'more than one copy'), as object 6 has one header and no Job 2 reason."""
        for older, free_gen in _H2:
            with self.subTest(older=older, free_gen=free_gen):
                self._refused_without_copy(_freed_then_used(older, free_gen),
                                           'object 6 has a newer row with a lower generation')

    def test_a_reuse_in_the_freed_generation_is_still_drawn(self):
        """The genuine shape of H2's: a number freed in generation 1 and reused in generation 1. With the plain
        re-saves of `test_each_resaved_shape_is_drawn` (generation kept at 0, or raised to 1), still COPY."""
        for older in ('table', 'stream'):
            with self.subTest(older=older):
                pdf = _freed_then_used(older, 1, 1)
                self.assertTrue(resaved(pdf_render_check.render_refusal(pdf, ALL)[1]))
                route = render_route(pdf, ALL)
                self.assertEqual((route.kind, route.count, route.account), (COPY, 1, pdf))
                self.assertTrue(pdf_pages.pdf_first_page_png(pdf).startswith(PNG))


#: Fix round 3: the H1 and H2 forms (older section, newer section, generation) that went to COPY before the fix.
_H1 = [(o, n, h) for o in ('table', 'stream') for n in ('table', 'stream') for h in (1, 2)]
_H2 = [(o, g) for o in ('table', 'stream') for g in (1, 65535)]


class NoTextLayerIsTrusted(SimpleTestCase):
    """Question 3: the picture goes on (the Vision / AI read). A re-saved file's text layer is read only through the
    strict gate: when the update rewrites something the text walk reads (the page's contents), every page is hidden
    and no rules lane locks from text (no page texts, no layout, no ink, no words). Fix round 1: this is NOT 'a
    re-saved file has no text layer'. An update that rewrites only a picture's soft mask leaves the text objects
    written once, and their text still reads (the same text pdfium draws)."""

    def test_the_control_file_has_a_text_layer(self):
        pdf = _text_file(False)
        self.assertEqual(render_route(pdf, ALL).kind, AS_IS)
        self.assertIn('CONTOH', pdf_pages.pdf_text_layer(pdf))
        self.assertTrue(pdf_pages.first_page_drawn(pdf))

    def test_an_update_of_only_a_soft_mask_keeps_its_text(self):
        pdf = _smask_update()
        self.assertTrue(resaved(pdf_render_check.render_refusal(pdf, ALL)[1]))
        self.assertEqual(render_route(pdf, ALL).kind, COPY)
        self.assertIn('CONTOH', pdf_pages.pdf_text_layer(pdf))
        self.assertTrue(pdf_pages.first_page_drawn(pdf))

    def test_an_update_of_the_page_contents_has_none(self):
        for name, pdf in (('text update', _text_file(True)), ('incremental', gen.incremental())):
            with self.subTest(name=name):
                self.assertEqual(render_route(pdf, ALL).kind, COPY)
                self.assertEqual(pdf_pages.pdf_text_layer(pdf), '')
                self.assertFalse(any(pdf_pages.pdf_page_texts(pdf, 30)))
                self.assertFalse(pdf_pages.first_page_drawn(pdf))
                self.assertFalse(any(pdf_rules_pages.pdf_rules_page_texts(pdf, 30)))
                self.assertEqual(pdf_rules_pages.pdf_page1_layout(pdf), '')
                self.assertEqual(pdf_ink.ink_ops(pdf), [])
                self.assertIsNone(pdf_ink.page1_ink(pdf))
                self.assertEqual(offer_exact.pdf_layers(pdf, 'application/pdf'), ('', ''))

    def test_no_rules_lane_reads_it(self):
        pdf = _text_file(True)
        with mock.patch.object(pdf_rules_pages, 'pdf_page1_layout') as layout, \
                mock.patch.object(pdf_rules_pages, 'pdf_rules_page_texts') as texts:
            got = offer_exact.exact_offer_read('UNIVERSITI CONTOH SURAT TAWARAN 2026', image=pdf,
                                               content_type='application/pdf')
        layout.assert_not_called()
        texts.assert_not_called()
        self.assertFalse((got or {}).get('rules_lane'))
        with mock.patch.object(spm_cert_parse, '_pdf_words') as words:
            spm_cert_parse.parse_spm_cert('SIJIL PELAJARAN MALAYSIA', pdf=pdf)
        words.assert_not_called()


_IDS = {'3754': COPY, '7650': COPY, '2803': COPY, '1069': AS_IS}


class TheRealResavedCases(SimpleTestCase):
    """The four genuine files refused before (3 saved again, 1 salary slip written twice, cleared earlier by
    `pdf_doubled_file`), read in place from $HALATUJU_FIXTURES_ROOT. Unset (CI, the deploy gate, the usual suite)
    nothing is measured. Only ids and yes/no answers are asserted; no text is ever shown."""

    def test_each_is_drawn_and_none_gives_text(self):
        root = os.environ.get(render_check_corpus.ROOT_ENV)
        if not root:
            return
        found = {}
        for path in render_check_corpus.pdf_paths(root):
            m = re.search(r'__d(\d+)\.pdf$', os.path.basename(path), re.I)
            if m and m.group(1) in _IDS:
                found.setdefault(m.group(1), path)
        self.assertEqual(sorted(found), sorted(_IDS), 'a named case is missing from the fixtures root')
        for did, path in sorted(found.items()):
            with open(path, 'rb') as f:
                data = f.read()
            with self.subTest(doc=did):
                route = render_route(data, ALL)
                self.assertEqual(route.kind, _IDS[did])
                png = pdf_pages.pdf_first_page_png(data)
                self.assertTrue(png is not None and png.startswith(PNG))
                if route.kind == COPY:
                    self.assertEqual(pdf_pages.pdf_text_layer(data), '')
                    self.assertFalse(any(pdf_pages.pdf_page_texts(data, 30)))
                    self.assertFalse(any(pdf_rules_pages.pdf_rules_page_texts(data, 30)))
