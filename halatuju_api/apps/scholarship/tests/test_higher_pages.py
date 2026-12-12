"""The later pages of a higher-results PDF (`vision/higher_pages.py`): the latest printed cumulative CGPA is
read when it falls after page 1; another student's or another document's figure never is; a one-page file is
read exactly as before. Gemini is never called (the seam is patched and counted). Every name, number and
figure is invented; the PDFs are synthetic (`test_offer_reader.text_pdf`)."""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship.read_errors import EMPTY_ANSWER
from apps.scholarship.tests.test_offer_reader import text_pdf
from apps.scholarship.vision import field_extraction as fx
from apps.scholarship.vision import higher_pages as hp

_SEAM = 'apps.scholarship.vision._call_gemini_json'
_JPEG = b'\xff\xd8\xff\xe0 synthetic jpeg'
HPNM = 'HIMPUNAN PURATA NILAIAN MATA'
STUDENT, OTHER, OFFICER = 'ZORBEX A/L QUENTARO', 'PELLIN A/P DRUVANE', 'MORVANA BINTI KELDUR'


def page(number, cgpa='', label=HPNM, **over):
    entry = {'page': str(number), 'page_kind': 'results', 'title': '', 'institution': '', 'programme': '',
             'student_name': '', 'student_name_state': 'not_printed', 'nric': '', 'student_no': '',
             'signatory_name': '', 'printed_page': str(number), 'cgpa': cgpa, 'cgpa_label': label if cgpa else '',
             'cgpa_state': 'read' if cgpa else 'not_printed', 'semester': '', 'session': ''}
    return {**entry, **over}


def named(number, cgpa='', name=STUDENT, **over):
    return page(number, cgpa, **{'student_name': name, 'student_name_state': 'read', **over})


def read(entries, *, pages=2, cgpa='3.55', label=HPNM, data=None, content_type='application/pdf', exact=None,
         warnings=(), name=STUDENT, text='TRANSKRIP AKADEMIK DIPLOMA'):
    """``(ex, calls)`` of `_read_higher_results`: page 1's read is the given one, the later call answers
    ``entries`` (a list of page entries, or the seam's raw answer)."""
    first = {'fields': {'candidate_name': name, 'exam': 'TRANSKRIP AKADEMIK', 'cgpa': cgpa,
                        'cgpa_label': label if cgpa else '', 'results': [{'subject': 'UJIAN REKAAN', 'grade': 'A'}]},
             'warnings': list(warnings), 'error': ''}
    answer = {'pages': entries, '_model': 'test-model'} if isinstance(entries, list) else entries
    data = data or (text_pdf([f'PAGE {n}' for n in range(1, pages + 1)]))
    doc = SimpleNamespace(doc_type='higher_results', content_type=content_type)
    fetch = mock.Mock(return_value=data)
    with mock.patch(_SEAM, side_effect=[answer] if not isinstance(answer, Exception) else answer) as seam, \
            mock.patch('apps.scholarship.higher_results._exact_read', return_value=exact or (None, '')), \
            mock.patch('apps.scholarship.vision.extract_document_fields', return_value=first) as page1:
        ex = fx._read_higher_results(doc, {'text': text}, fetch)
    if exact is None:
        assert page1.call_count == 1 and fetch.call_count == 1      # page 1 read once, the file fetched once
    return ex, seam


class TheLatestCumulativeIsRead(SimpleTestCase):
    def assertRead(self, ex, cgpa, source, unsure=False):
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['cgpa_from']), (cgpa, source))
        self.assertEqual(ex[hp.STAMP_KEY]['cgpa_may_not_be_latest'], unsure)
        self.assertEqual(hp.NOT_LATEST_NOTE in ex['warnings'], unsure)

    def test_page_2_has_no_name_and_a_lower_final_figure(self):
        """The reported shape: semester 5 runs over to page 2, which prints its totals and the signature only,
        and the final figure is LOWER than page 1's. Semester 6 is industrial training with no totals."""
        entries = [named(1, '3.55', semester='SEMESTER 4', session='2 2030/2031'),
                   page(2, '3.52', signatory_name=OFFICER)]
        ex, seam = read(entries)
        self.assertRead(ex, '3.52', 'page_2')
        self.assertEqual(ex['fields']['cgpa_label'], HPNM)
        self.assertEqual(seam.call_count, 1)
        self.assertEqual(len(seam.call_args.kwargs['images']), 2)
        self.assertEqual(ex['fields']['candidate_name'], STUDENT)
        self.assertEqual(ex[hp.STAMP_KEY]['pages'], 2)

    def test_page_1_gave_no_cgpa(self):
        ex, _ = read([named(1), page(2, '3.10')], cgpa='',
                     warnings=['No cumulative CGPA is printed on the page.', 'The stamp is faint.'])
        self.assertRead(ex, '3.10', 'page_2')
        self.assertEqual(ex['warnings'], ['The stamp is faint.'])

    def test_the_officer_is_not_the_student(self):
        ex, _ = read([named(1, '3.55'), named(2, '3.52', name=OFFICER, signatory_name=OFFICER)])
        self.assertRead(ex, '3.52', 'page_2')

    def test_a_semester_figure_or_credit_total_is_never_used(self):
        for label in ('PURATA NILAIAN MATA', 'PNG', 'GPA', 'HIMPUNAN JAM KREDIT', ''):
            with self.subTest(label):
                ex, _ = read([named(1, '3.55'), page(2, '3.39', label)])
                self.assertRead(ex, '3.55', 'page_1')
        ex, _ = read([named(1), page(2, '84.00')], cgpa='')
        self.assertRead(ex, '', '')

    def test_a_later_page_without_totals_keeps_page_1(self):
        self.assertRead(read([named(1, '3.55'), page(2)])[0], '3.55', 'page_1')

    def test_three_pages_the_last_one_wins(self):
        ex, _ = read([named(1, '3.80'), named(2, '3.60'), page(3, '3.40')], pages=3)
        self.assertRead(ex, '3.40', 'page_3')

    def test_pages_in_the_wrong_order(self):
        by_page = [named(1, '3.52', printed_page='2'), named(2, '3.55', printed_page='1')]
        by_year = [named(1, '3.52', printed_page='', session='2031/2032', semester='1'),
                   named(2, '3.55', printed_page='', session='2030/2031', semester='2')]
        by_semester = [named(1, '3.52', printed_page='1', semester='SEMESTER V'),
                       named(2, '3.55', printed_page='1', semester='SEMESTER IV')]
        missed = [named(1, printed_page='2'), named(2, '3.55', printed_page='1')]   # only the first call saw page 1's
        for entries in (by_page, by_year, by_semester, missed):
            self.assertRead(read(entries, cgpa='3.52')[0], '3.52', 'page_1')

    def test_order_that_disagrees_with_itself_is_flagged(self):
        ex, _ = read([named(1, '3.55', semester='5'), named(2, '3.52', semester='4')])
        self.assertRead(ex, '3.52', 'page_2', unsure=True)

    def test_a_blank_page_is_skipped(self):
        ex, _ = read([named(1, '3.55'), page(2, page_kind='blank'), page(3, '3.52')], pages=3)
        self.assertRead(ex, '3.52', 'page_3')


class AnotherStudentOrDocumentIsRefused(SimpleTestCase):
    def assertRefused(self, entries, *why, pages=2, unsure=True, **kw):
        ex, _ = read(entries, pages=pages, **kw)
        self.assertEqual(ex['fields']['cgpa'], kw.get('cgpa', '3.55'))
        self.assertEqual([r['why'] for r in ex[hp.STAMP_KEY]['refused']], list(why))
        self.assertEqual(ex[hp.STAMP_KEY]['cgpa_may_not_be_latest'], unsure)
        self.assertEqual(ex['fields']['candidate_name'], kw.get('name', STUDENT))

    def test_another_student(self):
        self.assertRefused([named(1, '3.55'), named(2, '3.99', name=OTHER)], 'another_student')
        self.assertRefused([named(1), named(2, '3.99', name=OTHER)], 'another_student', cgpa='', unsure=False)
        for key in ('nric', 'student_no'):
            self.assertRefused([named(1, '3.55', **{key: '000000000001'}),
                                page(2, '3.99', **{key: '000000000002'})], 'another_student')

    def test_the_nameless_page_after_another_student_is_theirs(self):
        self.assertRefused([named(1, '3.55'), named(2, '3.90', name=OTHER), page(3, '3.99')],
                           'another_student', 'another_student', pages=3)

    def test_the_student_again_after_another_student(self):
        ex, _ = read([named(1, '3.55'), named(2, '3.90', name=OTHER), named(3, '3.52')], pages=3)
        self.assertEqual(ex['fields']['cgpa'], '3.52')

    def test_a_named_page_when_page_1_names_nobody(self):
        self.assertRefused([page(1, '3.55'), named(2, '3.99')], 'another_student', name='')

    def test_a_name_that_is_there_but_not_legible(self):
        self.assertRefused([named(1, '3.55'), page(2, '3.99', student_name_state='not_legible')], 'name_not_legible')

    def test_an_spm_slip_or_an_offer_letter_in_the_same_file(self):
        self.assertRefused([named(1, '3.55'), named(2, title='SIJIL PELAJARAN MALAYSIA')],
                           'another_document', unsure=False)
        self.assertRefused([named(1, '3.55'), named(2, '3.99', page_kind='other')], 'another_document')

    def test_the_same_student_s_other_transcript(self):
        first = dict(institution='POLITEKNIK REKAAN', programme='DIPLOMA UJIAN')
        self.assertRefused([named(1, '3.55', **first), named(2, '3.99', institution='KOLEJ KHAYALAN')],
                           'another_document')
        self.assertRefused([named(1, '3.55', **first), named(2, '3.99', title='MATRICULATION PROGRAMME',
                                                             programme='PROGRAM MATRIKULASI')], 'another_document')
        self.assertRefused([named(1, '3.55'), page(2, '3.99', printed_page='1')], 'another_document')

    def test_the_same_student_number_is_the_same_transcript(self):
        ex, _ = read([named(1, '3.55', student_no='T0001', programme='DIPLOMA UJIAN AWAM'),
                      named(2, '3.52', student_no='T0001', programme='DIPLOMA IN CIVIL TESTING')])
        self.assertEqual(ex['fields']['cgpa'], '3.52')


class NothingElseChanges(SimpleTestCase):
    def test_a_photo_and_a_one_page_pdf_make_no_second_call(self):
        for data, kind in ((_JPEG, 'image/jpeg'), (text_pdf(['ONLY PAGE']), 'application/pdf')):
            ex, seam = read([], data=data, content_type=kind)
            self.assertEqual(seam.call_count, 0)
            self.assertNotIn(hp.STAMP_KEY, ex)
            self.assertEqual((ex['fields']['cgpa'], ex['warnings'], ex['capture']), ('3.55', [], 'ai'))

    def test_an_exact_read_is_untouched(self):
        ex, seam = read([], exact=({'candidate_name': STUDENT, 'cgpa': '3.00'}, 'poly_diploma_parse 9'))
        self.assertEqual((seam.call_count, ex['fields']['cgpa'], ex['capture']), (0, '3.00', 'deterministic'))
        self.assertNotIn(hp.STAMP_KEY, ex)

    def test_a_long_file_is_capped_and_flagged(self):
        entries = [named(1, '3.80'), page(2, '3.70'), page(3, '3.60'), page(4, '3.50')]
        ex, seam = read(entries, pages=20)
        self.assertEqual((seam.call_count, len(seam.call_args.kwargs['images'])), (1, hp.MAX_PAGES))
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['pages_in_file']), ('3.50', 20))
        self.assertTrue(ex[hp.STAMP_KEY]['cgpa_may_not_be_latest'])

    def test_later_pages_that_do_not_render_keep_page_1_without_a_call(self):
        with mock.patch('apps.scholarship.pdf_pages.pdf_page_pngs', return_value=[b'one']):
            ex, seam = read([])
        self.assertEqual((seam.call_count, ex['fields']['cgpa']), (0, '3.55'))
        self.assertTrue(ex[hp.STAMP_KEY]['cgpa_may_not_be_latest'])

    def test_a_file_that_cannot_be_opened_or_a_renderer_that_raises_keeps_page_1(self):
        ex, seam = read([], data=b'%PDF-1.4 not a pdf at all')
        self.assertEqual((seam.call_count, ex['fields']['cgpa']), (0, '3.55'))
        with mock.patch('apps.scholarship.pdf_pages.pdf_page_pngs', side_effect=RuntimeError('x')):
            self.assertEqual(read([])[0]['fields']['cgpa'], '3.55')

    def test_a_failed_or_malformed_answer_keeps_page_1_and_is_flagged(self):
        for answer in ({'error': 'busy'}, {'pages': []}, {}, None, {'pages': 'x'}, [page(1), page(1)],
                       [page(1), page(7, '3.99')], [named(1, '3.55')]):
            with self.subTest(answer):
                ex, _ = read(answer)
                self.assertEqual((ex['error'], ex['fields']['cgpa']), ('', '3.55'))
                self.assertTrue(ex[hp.STAMP_KEY]['cgpa_may_not_be_latest'])
        self.assertEqual(read(RuntimeError('x'))[0]['fields']['cgpa'], '3.55')

    def test_an_empty_page_1_is_still_a_failed_read_with_no_second_call(self):
        doc = SimpleNamespace(doc_type='higher_results', content_type='application/pdf')
        empty = {'fields': {'candidate_name': '', 'results': []}, 'warnings': [], 'error': ''}
        with mock.patch(_SEAM) as seam, mock.patch('apps.scholarship.vision.extract_document_fields',
                                                   return_value=empty):
            ex = fx._read_higher_results(doc, {'text': ''}, lambda: text_pdf(['A', 'B']))
        self.assertEqual((seam.call_count, ex['error']), (0, EMPTY_ANSWER))

    def test_the_stamp_is_kept_beside_the_fields_and_holds_no_name_or_figure(self):
        ex, _ = read([named(1, '3.55'), named(2, '3.99', name=OTHER)])
        self.assertIn(hp.STAMP_KEY, fx._EX_KEPT)
        self.assertNotIn(hp.STAMP_KEY, ex['fields'])
        for value in (STUDENT, OTHER, '3.55', '3.99'):
            self.assertNotIn(value, str(ex[hp.STAMP_KEY]))
