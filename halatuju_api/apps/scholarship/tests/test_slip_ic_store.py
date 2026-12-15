"""TD-1044 part A2: the slip IC post-step on the live read (`field_extraction._compute_field_read` ->
`slip_ic.add_slip_ic`) and what reaches the stored record.

Synthetic data only: invented names, agreed fake ICs (birth date 000101 or 030303). Every paid seam is
patched (a call to the model fails the test); the genuineness check is off."""
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings

from apps.scholarship import vision
from apps.scholarship.ocr_keep import PDF_TEXT_LAYER, VISION_OCR
from apps.scholarship.slip_ic import (SLIP_IC_READER_VERSION, SOURCE_KEY, STAMP_KEY, TEXT_LAYER, VISION_READ,
                                      add_slip_ic, slip_page_text)
from apps.scholarship.slip_ic_match import GREEN, GREY, slip_ic_colour
from apps.scholarship.tests.factories import create_document, make_application
from apps.scholarship.vision.ocr import TEXT_SOURCE
from apps.scholarship.vision.judge import doc_student_verdict

NAME = 'ZORBEX A/L QUENTARO'
RESULTS = [{'subject': 'BAHASA MELAYU', 'grade': 'A', 'band': ''}]
SLIP_ROWS = ['LEMBAGA PEPERIKSAAN', 'NAMA : ZORBEX A/L QUENTARO', 'NO. KAD PENGENALAN : 000101-08-1234',
             'BAHASA MELAYU A']


def _no_model(*_a, **_k):
    raise AssertionError('a paid model call was made')


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False)
class TheStoredRead(TestCase):

    def setUp(self):
        self.app = make_application('submitted')

    def _read(self, doc_type, *, text='', names=(NAME,), slip=None, cert=None, ai=None, exact=None, ocr=True):
        """Run the live read on a new document with the readers' answers given; return the stored record."""
        doc = create_document(application=self.app, doc_type=doc_type, storage_path='test/slip',
                              content_type='image/jpeg')
        patches = [mock.patch.object(vision, '_call_gemini_json', side_effect=_no_model),
                   mock.patch.object(vision, '_fetch_image_bytes', return_value=b'img'),
                   mock.patch.object(vision, 'ocr_document', return_value={'text': text, 'error': None}),
                   mock.patch('apps.scholarship.spm_cert_parse.parse_spm_cert', return_value=cert),
                   mock.patch.object(vision, '_extract_slip_deterministic',
                                     return_value=(slip, {'reason': 'ok' if slip else 'parse_none'})),
                   mock.patch.object(vision, 'extract_document_fields',
                                     side_effect=lambda *a, **k: dict(ai) if ai else _no_model()),
                   mock.patch('apps.scholarship.higher_results._exact_read',
                              return_value=(exact, 'stpm_parse 1.3.0') if exact else (None, ''))]
        for p in patches:
            p.start()
        try:
            vision.run_field_extraction_for_document(
                doc, names=list(names),
                ocr={'text': text, 'words': [], 'image': b'img', 'error': None} if ocr else None)
        finally:
            for p in patches:
                p.stop()
        doc.refresh_from_db()
        return doc.vision_fields

    # --- a parser's own IC is kept ---------------------------------------------------------------

    def test_a_certificate_ic_reaches_the_stored_field_with_the_stamp(self):
        cert = {'candidate_name': NAME, 'nric': '000101081234', 'exam': 'SIJIL PELAJARAN MALAYSIA', 'results': RESULTS}
        vf = self._read('results_slip', text='KAD PENGENALAN 030303-10-5678', cert=cert)
        self.assertEqual(vf['fields']['nric'], '000101081234')          # kept exactly as the parser read it
        self.assertEqual((vf[SOURCE_KEY], vf[STAMP_KEY]), ('parser', SLIP_IC_READER_VERSION))
        self.assertEqual(vf['student_verdict'], 'ok')

    def test_an_stpm_ic_reaches_the_stored_field_with_the_stamp(self):
        exact = {'candidate_name': NAME, 'exam': 'SIJIL TINGGI PERSEKOLAHAN MALAYSIA 2025', 'nric': '030303105678',
                 'cgpa': '3.50', 'results': [{'subject': 'BIOLOGI', 'grade': 'A'}]}
        vf = self._read('higher_results', text='STPM\nKAD PENGENALAN 000101-08-1234', exact=exact)
        self.assertEqual(vf['fields']['nric'], '030303105678')
        self.assertEqual((vf[SOURCE_KEY], vf[STAMP_KEY]), ('parser', SLIP_IC_READER_VERSION))
        self.assertEqual(vf['capture'], 'deterministic')

    # --- otherwise the page is read for its one IC -----------------------------------------------

    def test_an_spm_slip_read_by_rows_picks_the_labelled_ic(self):
        slip = {'fields': {'candidate_name': NAME, 'exam': 'SPM', 'results': RESULTS, '_debug_rows': SLIP_ROWS},
                'warnings': [], 'error': '', 'parser_version': 'spm_slip 1.5.0'}
        vf = self._read('results_slip', text='nothing here', slip=slip)
        self.assertEqual(vf['fields']['nric'], '000101-08-1234')
        self.assertEqual((vf[SOURCE_KEY], vf[STAMP_KEY]), ('label', SLIP_IC_READER_VERSION))
        self.assertEqual(vf['student_verdict'], 'ok')

    def test_an_ai_slip_read_picks_from_the_ocr_text(self):
        ai = {'fields': {'candidate_name': NAME, 'exam': 'SPM', 'results': RESULTS}, 'warnings': [], 'error': ''}
        vf = self._read('results_slip', text='SIJIL PELAJARAN MALAYSIA\n000101081234\nBAHASA MELAYU A', ai=ai)
        self.assertEqual(vf['fields']['nric'], '000101-08-1234')
        self.assertEqual((vf[SOURCE_KEY], vf[STAMP_KEY]), ('only', SLIP_IC_READER_VERSION))
        self.assertEqual(vf['capture'], 'ai')

    def test_an_ai_slip_read_with_no_shared_ocr_reads_the_text_it_fetched(self):
        ai = {'fields': {'candidate_name': NAME, 'exam': 'SPM', 'results': RESULTS}, 'warnings': [], 'error': ''}
        vf = self._read('results_slip', text='KAD PENGENALAN\n030303-10-5678', ai=ai, ocr=False)
        self.assertEqual((vf['fields']['nric'], vf[SOURCE_KEY]), ('030303-10-5678', 'label'))

    def test_an_ai_higher_read_picks_from_the_ocr_text(self):
        ai = {'fields': {'candidate_name': NAME, 'exam': 'DIPLOMA', 'cgpa': '3.10', 'results': []},
              'warnings': [], 'error': ''}
        vf = self._read('higher_results', text='TRANSKRIP\nNO. KAD PENGENALAN: 030303-10-5678', ai=ai)
        self.assertEqual((vf['fields']['nric'], vf[SOURCE_KEY]), ('030303-10-5678', 'label'))
        self.assertEqual(vf[STAMP_KEY], SLIP_IC_READER_VERSION)

    def test_two_ics_on_the_page_store_no_pick_but_the_stamp(self):
        ai = {'fields': {'candidate_name': NAME, 'exam': 'SPM', 'results': RESULTS}, 'warnings': [], 'error': ''}
        vf = self._read('results_slip', text='KAD PENGENALAN 000101-08-1234\nBAPA 030303-10-5678', ai=ai)
        self.assertNotIn('nric', vf['fields'])
        self.assertEqual((vf[SOURCE_KEY], vf[STAMP_KEY]), ('', SLIP_IC_READER_VERSION))

    def test_a_name_mismatch_read_is_stamped_and_keeps_its_verdict(self):
        ai = {'fields': {'candidate_name': 'QUILLON A/P VARNETH', 'exam': 'SPM', 'results': RESULTS},
              'warnings': [], 'error': ''}
        vf = self._read('results_slip', text='KAD PENGENALAN 000101-08-1234', ai=ai)
        self.assertEqual(vf['student_verdict'], 'name_mismatch')
        self.assertEqual((vf['fields']['nric'], vf[STAMP_KEY]), ('000101-08-1234', SLIP_IC_READER_VERSION))

    def test_the_pick_never_moves_the_verdict(self):
        ai = {'fields': {'candidate_name': NAME, 'exam': 'SPM', 'results': RESULTS}, 'warnings': [], 'error': ''}
        vf = self._read('results_slip', text='KAD PENGENALAN 000101-08-1234', ai=ai)
        self.assertEqual(doc_student_verdict('results_slip', vf['fields'], names=[NAME]), vf['student_verdict'])

    def test_the_page_text_is_never_stored(self):
        ai = {'fields': {'candidate_name': NAME, 'exam': 'SPM', 'results': RESULTS}, 'warnings': [], 'error': ''}
        vf = self._read('results_slip', text='KAD PENGENALAN 000101-08-1234', ai=ai)
        self.assertNotIn('_page_text', vf)
        self.assertNotIn('_page_text', vf['fields'])

    # --- no stamp ---------------------------------------------------------------------------------

    def test_an_error_read_carries_no_stamp(self):
        ai = {'fields': {}, 'warnings': [], 'error': 'something broke'}
        vf = self._read('results_slip', text='KAD PENGENALAN 000101-08-1234', ai=ai)
        self.assertTrue(vf['error'])
        self.assertNotIn(STAMP_KEY, vf)
        self.assertNotIn(SOURCE_KEY, vf)

    def test_an_empty_answer_carries_no_stamp(self):
        ai = {'fields': {'candidate_name': '', 'exam': '', 'results': []}, 'warnings': [], 'error': ''}
        vf = self._read('results_slip', text='KAD PENGENALAN 000101-08-1234', ai=ai)
        self.assertEqual(vf['student_verdict'], 'unreadable')
        self.assertNotIn(STAMP_KEY, vf)
        self.assertNotIn('nric', vf['fields'])

    def test_another_doc_type_carries_no_stamp(self):
        ai = {'fields': {'name': NAME, 'nric': '000101-08-1234'}, 'warnings': [], 'error': ''}
        vf = self._read('school_leaving_cert', text='KAD PENGENALAN 000101-08-1234', ai=ai)
        self.assertNotIn(STAMP_KEY, vf)

    # --- old reads -------------------------------------------------------------------------------

    def test_an_old_read_with_no_stamp_is_kept_unchanged_by_a_failed_rerun(self):
        doc = create_document(application=self.app, doc_type='results_slip', storage_path='test/old',
                              content_type='image/jpeg')
        old = {'fields': {'candidate_name': NAME, 'exam': 'SPM', 'results': RESULTS}, 'warnings': [],
               'student_verdict': 'ok', 'capture': 'ai', 'error': ''}
        doc.vision_fields = old
        doc.save(update_fields=['vision_fields'])
        with mock.patch.object(vision, '_call_gemini_json', side_effect=_no_model), \
             mock.patch('apps.scholarship.spm_cert_parse.parse_spm_cert', return_value=None), \
             mock.patch.object(vision, '_extract_slip_deterministic', return_value=(None, {'reason': 'parse_none'})), \
             mock.patch.object(vision, 'extract_document_fields',
                               return_value={'fields': {}, 'warnings': [], 'error': 'something broke'}):
            out = vision.run_field_extraction_for_document(
                doc, names=[NAME], ocr={'text': 'KAD PENGENALAN 000101-08-1234', 'words': [], 'image': b'img',
                                        'error': None})
        self.assertTrue(out.get('stale_kept'))
        doc.refresh_from_db()
        self.assertEqual(doc.vision_fields, old)


#: A photo's bytes and type: its OCR text is one page (`slip_ic.slip_page_text`).
PHOTO = {'data': b'img', 'content_type': 'image/jpeg'}


class ThePostStep(SimpleTestCase):
    """`add_slip_ic` on a built result, the cases the live read cannot easily reach."""

    def _result(self, verdict='ok', fields=None, error='', capture='ai'):
        return {'fields': {'candidate_name': NAME} if fields is None else fields, 'warnings': [],
                'student_verdict': verdict, 'capture': capture, 'error': error}

    def test_the_no_read_verdicts_carry_no_stamp(self):
        for verdict in ('wrong_doc', 'unreadable', 'review_manually'):
            with self.subTest(verdict):
                r = self._result(verdict)
                add_slip_ic('results_slip', r, 'KAD PENGENALAN 000101-08-1234', **PHOTO)
                self.assertEqual(r, self._result(verdict))

    def test_an_error_read_carries_no_stamp(self):
        r = self._result('ok', error='x')
        add_slip_ic('higher_results', r, 'KAD PENGENALAN 000101-08-1234', **PHOTO)
        self.assertEqual(r, self._result('ok', error='x'))

    def test_the_other_verdicts_are_stamped(self):
        for verdict in ('ok', 'name_mismatch', 'incomplete'):
            with self.subTest(verdict):
                r = self._result(verdict)
                add_slip_ic('results_slip', r, 'KAD PENGENALAN 000101-08-1234', **PHOTO)
                self.assertEqual((r['fields']['nric'], r[SOURCE_KEY], r[STAMP_KEY]),
                                 ('000101-08-1234', 'label', SLIP_IC_READER_VERSION))

    def test_only_the_two_results_types(self):
        for doc_type in ('offer_letter', 'semester_result', 'school_leaving_cert', 'ic'):
            with self.subTest(doc_type):
                r = self._result()
                add_slip_ic(doc_type, r, 'KAD PENGENALAN 000101-08-1234', **PHOTO)
                self.assertEqual(r, self._result())

    def test_nothing_to_look_at_is_not_stamped(self):
        for text in (None, '', '  \n '):
            with self.subTest(text=text):
                r = self._result()
                add_slip_ic('results_slip', r, text, **PHOTO)
                self.assertEqual(r, self._result())

    def test_no_bytes_no_pick(self):
        # Review 1.9 S1: with no upload bytes the page's bounds cannot be known (it may be a PDF).
        r = self._result()
        add_slip_ic('results_slip', r, 'KAD PENGENALAN 000101-08-1234', content_type='image/jpeg')
        self.assertEqual(r, self._result())

    def test_a_parser_ic_is_kept_even_with_nothing_else_to_read(self):
        r = self._result(fields={'candidate_name': NAME, 'nric': '000101081234'}, capture='deterministic')
        add_slip_ic('higher_results', r, None)
        self.assertEqual((r['fields']['nric'], r[SOURCE_KEY]), ('000101081234', 'parser'))

    def test_rows_come_before_the_text(self):
        r = self._result(fields={'candidate_name': NAME, '_debug_rows': ['NAMA', '030303-10-5678']})
        add_slip_ic('results_slip', r, 'KAD PENGENALAN 000101-08-1234', **PHOTO)
        self.assertEqual((r['fields']['nric'], r[SOURCE_KEY]), ('030303-10-5678', 'only'))

    def test_empty_rows_fall_back_to_the_text(self):
        r = self._result(fields={'candidate_name': NAME, '_debug_rows': []})
        add_slip_ic('results_slip', r, 'KAD PENGENALAN 000101-08-1234', **PHOTO)
        self.assertEqual((r['fields']['nric'], r[SOURCE_KEY]), ('000101-08-1234', 'label'))

    def test_an_ai_ic_is_not_a_parser_ic(self):
        # Review 1.9 round 2: only a deterministic parser's IC is stamped 'parser'; an AI read's page is read.
        r = self._result(fields={'candidate_name': NAME, 'nric': '030303105678'})
        add_slip_ic('results_slip', r, 'KAD PENGENALAN 000101-08-1234', **PHOTO)
        self.assertEqual((r['fields']['nric'], r[SOURCE_KEY]), ('000101-08-1234', 'label'))

    def test_an_ai_ic_with_no_pick_is_left_unstamped(self):
        r = self._result(fields={'candidate_name': NAME, 'nric': '030303105678'})
        add_slip_ic('higher_results', r, 'TRANSKRIP\nNAMA ZORBEX', **PHOTO)
        self.assertEqual(r, self._result(fields={'candidate_name': NAME, 'nric': '030303105678'}))
        add_slip_ic('higher_results', r, None)              # nothing to read: unstamped too, never 'parser'
        self.assertNotIn(SOURCE_KEY, r)

    def test_a_deterministic_ic_is_the_parser_s_even_with_a_page(self):
        r = self._result(fields={'candidate_name': NAME, 'nric': '030303105678'}, capture='deterministic')
        add_slip_ic('results_slip', r, 'KAD PENGENALAN 000101-08-1234', **PHOTO)
        self.assertEqual((r['fields']['nric'], r[SOURCE_KEY]), ('030303105678', 'parser'))

    def test_a_blank_parser_ic_is_read_from_the_page(self):
        r = self._result(fields={'candidate_name': NAME, 'nric': ' '})
        add_slip_ic('results_slip', r, 'KAD PENGENALAN 000101-08-1234', **PHOTO)
        self.assertEqual((r['fields']['nric'], r[SOURCE_KEY]), ('000101-08-1234', 'label'))


# --- Review 1.9 S1: a digital PDF's text layer holds every page; only the slip page is read --------

SLIP_PAGE = ['LEMBAGA PEPERIKSAAN', 'SIJIL PELAJARAN MALAYSIA', 'NAMA : ZORBEX A/L QUENTARO',
             'BAHASA MELAYU A', 'SEJARAH B']


def _pdf(pages):
    """A digital PDF, built by hand: one page per list of lines, each line its own text run (a real layer)."""
    objs = {1: b'<< /Type /Catalog /Pages 2 0 R >>',
            3: b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'}
    kids = []
    for n, lines in enumerate(pages):
        page_id, content_id = 4 + 2 * n, 5 + 2 * n
        kids.append(b'%d 0 R' % page_id)
        stream = b'BT /F1 12 Tf 72 760 Td ' + b' 0 -24 Td '.join(b'(%s) Tj' % ln.encode() for ln in lines) + b' ET'
        objs[page_id] = (b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] '
                         b'/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>' % content_id)
        objs[content_id] = b'<< /Length %d >>\nstream\n' % len(stream) + stream + b'\nendstream'
    objs[2] = b'<< /Type /Pages /Kids [' + b' '.join(kids) + b'] /Count %d >>' % len(pages)
    out, offsets = b'%PDF-1.4\n', {}
    for i in sorted(objs):
        offsets[i] = len(out)
        out += b'%d 0 obj\n' % i + objs[i] + b'\nendobj\n'
    xref, size = len(out), max(objs) + 1
    out += b'xref\n0 %d\n0000000000 65535 f \n' % size + b''.join(b'%010d 00000 n \n' % offsets[i] for i in range(1, size))
    return out + b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF' % (size, xref)


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False)
class TheSlipPageOnly(TestCase):
    """The live read of a 3-page digital PDF (slip on page 1), its OCR text the real whole text layer."""

    def setUp(self):
        self.app = make_application('submitted')

    def _read(self, pages, *, text=None, doc_type='results_slip'):
        from apps.scholarship.pdf_pages import pdf_text_layer, usable_text_layer
        pdf = _pdf(pages)
        layer = usable_text_layer(pdf_text_layer(pdf))
        self.assertIn('BAHASA MELAYU', layer)                 # the fixture IS a digital PDF with a layer
        doc = create_document(application=self.app, doc_type=doc_type, storage_path='test/slip.pdf',
                              content_type='application/pdf')
        ai = {'fields': {'candidate_name': NAME, 'exam': 'SPM', 'cgpa': '3.10', 'results': RESULTS},
              'warnings': [], 'error': ''}
        with mock.patch.object(vision, '_call_gemini_json', side_effect=_no_model), \
             mock.patch.object(vision, '_fetch_image_bytes', return_value=pdf), \
             mock.patch('apps.scholarship.spm_cert_parse.parse_spm_cert', return_value=None), \
             mock.patch.object(vision, '_extract_slip_deterministic', return_value=(None, {'reason': 'parse_none'})), \
             mock.patch.object(vision, 'extract_document_fields', side_effect=lambda *a, **k: dict(ai)), \
             mock.patch('apps.scholarship.higher_results._exact_read', return_value=(None, '')):
            vision.run_field_extraction_for_document(
                doc, names=[NAME], ocr={'text': layer if text is None else text, 'words': None, 'image': pdf,
                                        'error': None, TEXT_SOURCE: PDF_TEXT_LAYER})
        doc.refresh_from_db()
        return doc.vision_fields

    def test_a_parent_ic_on_page_two_is_not_picked(self):
        vf = self._read([SLIP_PAGE, ['KAD PENGENALAN', '030303-10-5678', 'NAMA : QUILLON A/L VARNETH'],
                         ['LAMPIRAN', 'TANDATANGAN IBU BAPA']])
        self.assertNotIn('nric', vf['fields'])
        self.assertEqual(vf[SOURCE_KEY], '')                   # page 1 was read and printed no IC: no pick
        self.assertEqual(slip_ic_colour(vf, '000101-08-1234'), (GREY, 'no_ic'))

    def test_her_own_ic_on_page_two_only_is_not_picked(self):
        vf = self._read([SLIP_PAGE, ['KAD PENGENALAN', '000101-08-1234', 'NAMA : ZORBEX A/L QUENTARO'],
                         ['LAMPIRAN', 'TANDATANGAN IBU BAPA']])
        self.assertNotIn('nric', vf['fields'])
        self.assertEqual(slip_ic_colour(vf, '000101-08-1234')[0], GREY)    # never green from page 2

    def test_the_ic_on_the_slip_page_is_still_picked(self):
        page1 = SLIP_PAGE[:3] + ['NO. KAD PENGENALAN : 000101-08-1234'] + SLIP_PAGE[3:]
        vf = self._read([page1, ['KAD PENGENALAN', '030303-10-5678'], ['LAMPIRAN', 'TANDATANGAN IBU BAPA']])
        self.assertEqual((vf['fields']['nric'], vf[SOURCE_KEY], vf[STAMP_KEY]),
                         ('000101-08-1234', 'label', SLIP_IC_READER_VERSION))
        self.assertEqual(slip_ic_colour(vf, '000101-08-1234'), (GREEN, 'match'))

    def test_a_higher_result_reads_its_first_page_only(self):
        vf = self._read([SLIP_PAGE, ['KAD PENGENALAN', '030303-10-5678'], ['LAMPIRAN', 'TANDATANGAN IBU BAPA']],
                        doc_type='higher_results')
        self.assertNotIn('nric', vf['fields'])
        self.assertEqual(vf[SOURCE_KEY], '')                   # its first page was read: no IC there
        self.assertEqual(slip_ic_colour(vf, '000101-08-1234'), (GREY, 'no_ic'))

    def test_text_that_is_not_the_layer_is_not_picked(self):
        # The page bounds cannot be known: the read's text is not the PDF's own layer.
        vf = self._read([SLIP_PAGE, ['LAMPIRAN', 'TANDATANGAN IBU BAPA']],
                        text='SIJIL PELAJARAN MALAYSIA\nKAD PENGENALAN 000101-08-1234\nBAHASA MELAYU A')
        self.assertNotIn('nric', vf['fields'])
        self.assertNotIn(STAMP_KEY, vf)


class TheSlipPage(SimpleTestCase):
    """`slip_page_text` on its own."""

    def test_the_source_words_are_the_ocr_keeper_s(self):
        self.assertEqual((TEXT_LAYER, VISION_READ), (PDF_TEXT_LAYER, VISION_OCR))

    def test_a_photo_is_one_page(self):
        self.assertEqual(slip_page_text('A\nB', b'img', 'image/jpeg'), 'A\nB')

    def test_no_bytes_or_no_text_is_unknown(self):
        self.assertIsNone(slip_page_text('A', None, 'image/jpeg'))
        self.assertIsNone(slip_page_text(None, b'img', 'image/jpeg'))

    def test_a_digital_pdf_is_cut_to_page_one(self):
        from apps.scholarship.pdf_pages import pdf_text_layer, usable_text_layer
        pdf = _pdf([SLIP_PAGE, ['KAD PENGENALAN', '030303-10-5678']])
        page = slip_page_text(usable_text_layer(pdf_text_layer(pdf)), pdf, 'application/pdf', PDF_TEXT_LAYER)
        self.assertIn('BAHASA MELAYU', page)
        self.assertNotIn('PENGENALAN', page)

    def test_a_pdf_of_unknown_text_source_is_not_cut(self):
        pdf = _pdf([SLIP_PAGE, ['KAD PENGENALAN', '030303-10-5678']])
        self.assertIsNone(slip_page_text('KAD PENGENALAN 030303-10-5678', pdf, 'application/pdf'))

    def test_a_failed_second_layer_read_is_no_cut(self):
        # Review 1.9 round 2 (MUST-FIX): the OCR read the whole layer (page 2's parent IC in it); the cut reads
        # the layer again and the PDF worker answers nothing (its budget spent). Never "no layer, keep it all".
        from apps.scholarship import pdf_pages
        from apps.scholarship.offer_exact import pdf_layers
        pdf = _pdf([SLIP_PAGE, ['KAD PENGENALAN', '030303-10-5678', 'NAMA : QUILLON A/L VARNETH']])
        whole = pdf_pages.usable_text_layer(pdf_pages.pdf_text_layer(pdf))
        self.assertIn('030303-10-5678', whole)
        pdf_pages._layer_memo_clear()
        with mock.patch('apps.scholarship.pdfium_run.ask', return_value=None):
            self.assertEqual(pdf_layers(pdf, 'application/pdf'), ('', ''))      # the second read gives nothing
            self.assertIsNone(slip_page_text(whole, pdf, 'application/pdf', PDF_TEXT_LAYER))
            r = {'fields': {'candidate_name': NAME}, 'warnings': [], 'student_verdict': 'ok', 'capture': 'ai',
                 'error': ''}
            add_slip_ic('results_slip', r, whole, pdf, 'application/pdf', PDF_TEXT_LAYER)
        pdf_pages._layer_memo_clear()
        self.assertEqual(r['fields'], {'candidate_name': NAME})               # no pick, no stamp
        self.assertNotIn(STAMP_KEY, r)

    def test_a_pdf_with_no_usable_layer_keeps_the_vision_page(self):
        pdf = _pdf([['A'], ['B']])                     # too little text: the OCR read page 1 by Vision
        self.assertEqual(slip_page_text('VISION PAGE 1', pdf, 'application/pdf', VISION_OCR), 'VISION PAGE 1')
