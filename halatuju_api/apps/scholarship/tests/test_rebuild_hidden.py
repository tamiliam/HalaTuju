"""TD-REBUILD-HIDDEN (2 Dec): a file pdfium REBUILDS is read from pdfium's own saved copy (`pdf_rebuild_text`).

The hole (live on 2.9.0): a tail of more than 4096 bytes after %%EOF makes pdfium rebuild its cross-reference
table from the object headers it finds outside strings and stream data. An object whose only header sits inside a
top-level ``( ... )`` string or inside an unreferenced stream's data (a classic row pointing straight at it) is then
never seen by pdfium, while pypdf reads it: a second /Contents stream or a form run with ``/Fm Do`` (extra text), a
font that remaps glyphs (review round 1, attack A) or a stream holding only ``cm`` (attack B). The fix (option B):
pdfium saves its copy and the whole visible read runs on it, with pdfium's letters compared page by page. Crafted
PDFs only, fictional words only.
"""
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import pdf_pages, pdf_pdfium_check, pdf_rebuild_text, pdf_rules_pages, pdf_xref_rows, pdfium_run
from apps.scholarship.tests._pdf_generations import gen_stream

SEEN = b'BT /F1 12 Tf 20 150 Td (GENUINE LETTER TEXT HERE) Tj ET'
FAKE = b'BT /F1 12 Tf 20 100 Td (FAKEWORD LULUS) Tj ET'
FONT = b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'
FORM = b'<< /Type /XObject /Subtype /Form /BBox [0 0 300 200] /Resources << /Font << /F1 4 0 R >> >>'
TAILS = {'spaces': b' ' * 5000 + b'\n', 'newlines': b'\n' * 5000, 'comments': (b'%' + b'x' * 70 + b'\n') * 70}
TAIL = TAILS['spaces']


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


def _build(objs: dict, hidden: set, tail: bytes = TAIL) -> bytes:
    """Objects ``objs``, each in ``hidden`` written inside a top-level string (its classic row pointing at it)."""
    out, pos = bytearray(b'%PDF-1.4\n'), {}
    for n in sorted(objs):
        body = b'%d 0 obj\n' % n + objs[n] + b'\nendobj\n'
        if n in hidden:
            out += b'(\n'
            pos[n] = len(out)
            out += body + b')\n'
        else:
            pos[n] = len(out)
            out += body
    size, v = max(objs) + 1, len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % size + b''.join(b'%010d 00000 n \n' % pos[n] for n in range(1, size))
    return bytes(out + b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (size, v)) + tail


def _one_page(contents: bytes, fonts: bytes = b'/F1 4 0 R') -> dict:
    return {1: b'<< /Type /Catalog /Pages 2 0 R >>', 2: b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>', 4: FONT,
            3: b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Resources << /Font << ' + fonts +
               b' >> >> /Contents ' + contents + b' >>'}


def _attack_a() -> dict:
    """Review round 1, attack A: font F2 remaps 5<->3 and C<->A (/Differences). pypdf reads '3.85 A' as '5.83 C'
    (the same letters); pdfium, never finding the font, draws '3.85 A' with a stock font."""
    objs = _one_page(b'5 0 R', b'/F1 4 0 R /F2 7 0 R')
    objs[5] = gen_stream(b'BT /F1 12 Tf 20 150 Td (KOD MATA) Tj /F2 12 Tf 80 0 Td (3.85 A) Tj ET '
                         b'BT /F1 12 Tf 20 120 Td (KOD LAIN) Tj /F2 12 Tf 80 0 Td (C) Tj ET')
    objs[6] = b'<< >>'
    objs[7] = (b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Type /Encoding '
               b'/BaseEncoding /WinAnsiEncoding /Differences [51 /five 53 /three 65 /C 67 /A] >> >>')
    return objs


def _attack_b() -> dict:
    """Review round 1, attack B: the middle /Contents stream holds only a 'cm' that moves the grades a row down,
    so pypdf pairs KODLAIN with GREDAX; pdfium, never finding it, draws GREDAX beside KODMATA (the same letters)."""
    objs = _one_page(b'[5 0 R 6 0 R 7 0 R]')
    objs[5] = gen_stream(b'BT /F1 12 Tf 20 150 Td (KODMATA) Tj ET BT /F1 12 Tf 20 120 Td (KODLAIN) Tj ET')
    objs[6] = gen_stream(b'1 0 0 1 0 -30 cm')
    objs[7] = gen_stream(b'BT /F1 12 Tf 150 150 Td (GREDAX) Tj ET BT /F1 12 Tf 150 120 Td (GREDCX) Tj ET')
    return objs


def _fresh():
    pdf_pages._layer_memo_clear()
    pdfium_run.memo_clear()


def _read(pdf: bytes):
    _fresh()
    text = pdf_pages.pdf_text_layer(pdf)
    _fresh()
    drawn = pdf_pages.first_page_drawn(pdf)
    _fresh()
    return text, drawn, pdf_rules_pages.pdf_page1_layout(pdf)


def _paired(text: str, a: str, b: str) -> bool:
    return any(a in line and b in line for line in text.splitlines())


class LongTailHiddenObjectTests(SimpleTestCase):
    """The live route: every tail x array/form x string/stream; the hidden object's text is never trusted."""

    def test_hidden_object_is_never_trusted(self):
        for tail_name, tail in TAILS.items():
            for mode in ('array', 'form'):
                for wrap in ('string', 'stream'):
                    with self.subTest(tail=tail_name, mode=mode, wrap=wrap):
                        pdf = _doc(wrap, mode, tail)
                        self.assertIsNone(pdf_xref_rows.pdfium_startxref(pdf))     # pdfium rebuilds
                        text, drawn, layout = _read(pdf)
                        self.assertNotIn('FAKEWORD', text + layout)
                        if mode == 'array':      # the copy: pdfium's one stream, what it draws, is read
                            self.assertEqual(text, 'GENUINE LETTER TEXT HERE')
                            self.assertTrue(drawn)
                        else:                    # the copy's page runs a form pdfium never found: hidden
                            self.assertEqual(text, '')
                            self.assertFalse(drawn)

    def test_clean_rebuilt_file_keeps_its_text(self):
        """Control: the same long tail, object 6 written plainly (pdfium finds and draws it): the layer stays."""
        for tail_name, tail in TAILS.items():
            for mode in ('array', 'form'):
                with self.subTest(tail=tail_name, mode=mode):
                    text, drawn, layout = _read(_doc(None, mode, tail))
                    self.assertIn('GENUINE', text)
                    self.assertIn('FAKEWORD', text)
                    self.assertTrue(drawn)
                    # the layout is the one the same file with no tail gets: pypdf's layout mode skips a form
                    # XObject, so a form-drawn line leaves it unequal to the plain layer and it is '' either way
                    _fresh()
                    self.assertEqual(layout, pdf_rules_pages.pdf_page1_layout(_doc(None, mode)))
                    if mode == 'array':
                        self.assertIn('FAKEWORD', layout)

    def test_no_tail_is_not_rebuilt(self):
        """No rebuild: pdfium follows the row into the string too and draws it; the upload itself is read."""
        for mode in ('array', 'form'):
            for wrap in (None, 'string', 'stream'):
                with self.subTest(mode=mode, wrap=wrap):
                    text, drawn, _ = _read(_doc(wrap, mode))
                    self.assertIn('FAKEWORD', text)
                    self.assertTrue(drawn)


class RoundOneAttackTests(SimpleTestCase):
    """H1 (review round 1): the same letters, swapped or moved, so a letter count alone passes both."""

    def test_attack_a_hidden_font_is_not_trusted(self):
        pdf = _build(_attack_a(), {7})
        self.assertIsNone(pdf_xref_rows.pdfium_startxref(pdf))
        text, drawn, layout = _read(pdf)
        self.assertNotIn('5.83', text + layout)
        self.assertEqual((text, drawn, layout), ('', False, ''))

    def test_attack_a_controls_keep_their_text(self):
        for name, pdf in (('no tail', _build(_attack_a(), {7}, b'')), ('plain font, tail', _build(_attack_a(), set()))):
            with self.subTest(name):
                text, drawn, layout = _read(pdf)
                self.assertEqual(text, 'KOD MATA 5.83 C\nKOD LAIN A')
                self.assertTrue(drawn)
                self.assertIn('5.83 C', layout)

    def test_attack_b_hidden_cm_is_not_trusted(self):
        pdf = _build(_attack_b(), {6})
        self.assertIsNone(pdf_xref_rows.pdfium_startxref(pdf))
        text, drawn, layout = _read(pdf)
        self.assertFalse(_paired(text, 'KODLAIN', 'GREDAX'))        # pypdf's reading of the upload
        self.assertFalse(_paired(layout, 'KODLAIN', 'GREDAX'))
        self.assertEqual(text, 'KODMATA\nKODLAIN\nGREDAX\nGREDCX')   # the copy: what pdfium draws
        self.assertTrue(drawn)
        self.assertTrue(_paired(layout, 'KODMATA', 'GREDAX'))

    def test_attack_b_controls_keep_their_text(self):
        for name, pdf in (('no tail', _build(_attack_b(), {6}, b'')), ('plain cm, tail', _build(_attack_b(), set()))):
            with self.subTest(name):
                text, drawn, _ = _read(pdf)
                self.assertEqual(text, 'KODMATA\nKODLAIN GREDAX\nGREDCX')
                self.assertTrue(drawn)


class ChildOpTests(SimpleTestCase):
    """The child's ``letters`` op (L1: the save and the text pages run only on a rebuild)."""

    def test_not_rebuilt_is_one_flag_read(self):
        pdfium_run.memo_clear()
        pdf = _doc(None, 'array')
        got = pdfium_run.ask(pdf, [pdf_rebuild_text.save_op(pdf)])
        self.assertEqual(got[0], {'rebuilt': False, 'own': False})
        self.assertIs(pdf_rebuild_text.copy_source(pdf), pdf)

    def test_rebuilt_gives_pdfiums_copy(self):
        pdfium_run.memo_clear()
        pdf = _doc('string', 'array', TAIL)
        got = pdfium_run.ask(pdf, [pdf_rebuild_text.save_op(pdf)])
        self.assertTrue(got[0]['rebuilt'])
        self.assertTrue(got[0]['own'])                                    # pdfium's own word, not only the model
        copy = got[0]['copy']
        self.assertTrue(copy.startswith(b'%PDF'))
        self.assertNotIn(b'FAKEWORD', copy)
        self.assertEqual(pdf_rebuild_text.copy_source(pdf), copy)
        again = pdfium_run.ask(copy, [pdf_rebuild_text.save_op(copy)])[0]
        self.assertEqual(again, {'rebuilt': False, 'own': False})           # the copy is not rebuilt again

    def test_the_models_word_alone_saves_a_copy(self):
        """The parent's long-tail model (``rebuilt`` in the request) is enough, whatever pdfium says."""
        pdfium_run.memo_clear()
        pdf = _doc(None, 'array')
        got = pdfium_run.ask(pdf, [dict(pdf_rebuild_text.save_op(pdf), rebuilt=True)])[0]
        self.assertEqual((got['rebuilt'], got['own']), (True, False))
        self.assertIsInstance(got['copy'], bytes)

    def test_compare_reads_pdfiums_letters(self):
        pdfium_run.memo_clear()
        got = pdfium_run.ask(_doc(None, 'array', TAIL), [pdf_rebuild_text.compare_op([0], 1)])[0]
        self.assertEqual(got['pages']['0'], pdf_rebuild_text.letters('GENUINE LETTER TEXT HERE FAKEWORD LULUS'))


class AnyRebuildTests(SimpleTestCase):
    """Any other route into a rebuild (TD-827's byte-order mark, or a cause not yet known) is judged on pdfium's
    OWN word that it rebuilt, not on the long-tail model: simulated by setting that word in the save request."""

    def _forced(self):
        real = pdf_rebuild_text.save_op
        return mock.patch.object(pdf_rebuild_text, 'save_op', lambda data: dict(real(data), rebuilt=True))

    def test_any_rebuild_reads_the_copy(self):
        pdf = _doc(None, 'array')
        self.assertIsNotNone(pdf_xref_rows.pdfium_startxref(pdf))          # the long-tail model sees no rebuild
        with self._forced(), mock.patch.object(pdf_pages, '_layer_read', wraps=pdf_pages._layer_read) as read:
            text, drawn, _ = _read(pdf)
        self.assertIn('FAKEWORD', text)                                    # pdfium found object 6: the copy has it
        self.assertTrue(drawn)
        self.assertTrue(any(c.args[3:] == (pdf,) or c.kwargs.get('copy_of') == pdf for c in read.call_args_list))

    def test_copy_letters_must_match(self):
        """On the copy (``copy_of`` set) each judged page's letters in pdfium's text page must be pypdf's."""
        upload = _doc(None, 'array', TAIL)
        pdfium_run.memo_clear()
        copy = pdf_rebuild_text.copy_source(upload)          # judged on pdfium's copy: the upload itself is rebuilt
        self.assertIsInstance(copy, bytes)
        judge = pdf_pdfium_check.judge_pages
        for words, want in (('GENUINE LETTER TEXT HERE FAKEWORD LULUS TIDAK', {0}),   # pypdf reads a word more
                            ('GENUINE LETTER TEXT HERE', {0}),                        # pdfium reads more
                            ('GENUINE LETTER  TEXT HERE\nfakeword lulus', set())):    # spacing and case aside
            with self.subTest(words=words):
                pdfium_run.memo_clear()
                self.assertEqual(judge(copy, 1, {0: words}, False, None, upload), (want, None))
        pdfium_run.memo_clear()                              # the upload passed as the copy: pdfium rebuilds it again
        self.assertEqual(judge(upload, 1, {0: 'GENUINE LETTER TEXT HERE FAKEWORD LULUS'}, False, None, b'upload'),
                         ({0}, None))

    def test_the_upload_judge_hands_back_the_copy(self):
        """On the upload ``judge_pages`` hides nothing itself; it hands back pdfium's copy, which the caller must read."""
        pdfium_run.memo_clear()
        hidden, copy = pdf_pdfium_check.judge_pages(_doc(None, 'array', TAIL), 1, {0: 'GENUINE'}, False)
        self.assertEqual(hidden, set())
        self.assertTrue(copy.startswith(b'%PDF'))

    def test_no_copy_hides_every_page(self):
        """The save failed or the child failed: no page of the upload is trusted, nothing is refused."""
        pdf = _doc(None, 'array', TAIL)
        for answer in ([{'rebuilt': True, 'own': True, 'copy': None}, {'hidden': []}], None):
            with self.subTest(answer=bool(answer)), mock.patch.object(pdfium_run, 'ask', lambda d, o, **k: answer):
                _fresh()
                self.assertEqual(pdf_pages.pdf_text_layer(pdf), '')
                _fresh()
                self.assertFalse(pdf_pages.first_page_drawn(pdf))


class LettersTests(SimpleTestCase):
    def test_letters_and_digits_only(self):
        self.assertEqual(pdf_rebuild_text.letters('Lulus, 2026!\nﬁ A'), pdf_rebuild_text.letters('lulus2026fia'))
        self.assertEqual(pdf_rebuild_text.letters(''), {})

    def test_hidden_rules(self):
        h = pdf_rebuild_text.hidden
        page = {'0': pdf_rebuild_text.letters('AB')}
        self.assertEqual(h({'rebuilt': True, 'own': False, 'pages': page}, {0: 'a b'}), set())
        self.assertEqual(h({'rebuilt': True, 'own': False, 'pages': page}, {0: 'ABC'}), {0})
        self.assertEqual(h({'rebuilt': True, 'own': True, 'pages': page}, {0: 'a b'}), {0})   # the copy rebuilt again
        self.assertEqual(h({'rebuilt': True, 'own': False, 'pages': {'0': None}}, {0: 'AB'}), {0})  # unreadable
        self.assertEqual(h({'rebuilt': True, 'own': False}, {0: 'AB'}), {0})                   # no pages
        self.assertEqual(h(None, {0: 'AB'}), {0})

    def test_copy_of_rules(self):
        c = pdf_rebuild_text.copy_of
        self.assertIsNone(c({'rebuilt': False, 'own': False}))
        self.assertEqual(c({'rebuilt': True, 'copy': b'%PDF'}), b'%PDF')
        self.assertEqual(c({'rebuilt': True, 'copy': None}), b'')
        self.assertEqual(c(None), b'')
        self.assertEqual(pdf_rebuild_text.max_copy(1000), 2000 + (1 << 20))
