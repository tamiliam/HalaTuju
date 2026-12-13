"""The second adversarial review of `vision/higher_pages.py` (findings A to K, 2026-12-12) and what was found
beside it. The rule itself is tested over generated files in `test_higher_pages_sweep`; here is one named test
for each finding. Gemini is never called and every value is invented."""
import re
from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.scholarship.cgpa_labels import printed_label_kind, stored_label_is_cumulative
from apps.scholarship.tests.test_higher_pages import HPNM, OFFICER, OTHER, STUDENT, named, page, read
from apps.scholarship.tests.test_higher_pages_sweep import CUMULATIVE, MAYBE, NOT_MINE, ONE_SEMESTER
from apps.scholarship.vision import field_extraction as fx
from apps.scholarship.vision import higher_page_order as order
from apps.scholarship.vision import higher_pages as hp

FAILED = {'_error': 'All AI models failed: 503 UNAVAILABLE'}
REFUSED = {'_error': 'unparseable model response'}


class Base(SimpleTestCase):
    def clean(self, ex, cgpa, source):
        stamp = ex[hp.STAMP_KEY]
        self.assertEqual((ex['fields']['cgpa'], stamp['cgpa_from'], stamp['cgpa_may_not_be_latest'], stamp['doubts']),
                         (cgpa, source, False, []))
        self.assertFalse({hp.NOT_LATEST_NOTE, hp.LEFT_EMPTY_NOTE} & set(ex['warnings']))

    def flagged(self, entries, *why, **kw):
        """With page 1's figure, and with none: what page 1's read gave stands, with the flag and the reason."""
        for cgpa in ('3.55', ''):
            head = {**entries[0], **({} if cgpa else {'cgpa': '', 'cgpa_label': '', 'cgpa_state': 'not_printed'})}
            ex, _ = read([head, *entries[1:]], pages=len(entries), cgpa=cgpa, **kw)
            stamp = ex[hp.STAMP_KEY]
            self.assertEqual((ex['fields']['cgpa'], ex['fields']['cgpa_label']), (cgpa, HPNM if cgpa else ''), entries)
            self.assertEqual(ex['warnings'], [hp.NOT_LATEST_NOTE if cgpa else hp.LEFT_EMPTY_NOTE], entries)
            self.assertEqual(stamp['cgpa_may_not_be_latest'], bool(cgpa))
            for reason in why:
                self.assertIn(reason, stamp['doubts'] + [r['why'] for r in stamp['refused']])


class TheFindings(Base):
    def test_a_the_year_of_study_and_the_session_settle_the_order(self):
        ex, _ = read([named(1, '3.55', semester='SEMESTER 2 TAHUN 1', session='MAC 2030', printed_page=''),
                      named(2, '3.10', semester='SEMESTER 1 TAHUN 2', session='SEPTEMBER 2030', printed_page='')])
        self.clean(ex, '3.10', 'page_2')
        ex, _ = read([named(1, '3.55', semester='4', session='2033/2034'), named(2, '3.10', semester='6', session='2031/2032')])
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['doubts']), ('3.55', ['order']))

    def test_b_a_later_figure_that_cannot_be_used_is_a_doubt(self):
        poly = dict(programme='DIPLOMA UJIAN AWAM', institution='POLITEKNIK REKAAN')
        smudged = dict(student_name_state='not_legible', cgpa_state='not_legible')
        self.flagged([named(1, '3.55'), page(2, '3.40'), page(3, **smudged)], 'name_not_legible', 'later_figure_not_used')
        self.flagged([named(1, '3.55', **poly), page(2, cgpa_state='not_legible', programme='DIPLOMA IN CIVIL TESTING')],
                     'another_document', 'later_figure_not_used')
        for text in ('310', '3.1O', '3.10*', '3.10 (KEPUJIAN)', 'CGPA 3.10', '3 .10', '3.10/4.000', '3', 'TIADA', 3.1, ['3.10', '3.20']):
            with self.subTest(text):
                entries = [named(1, '3.55'), page(2, text, HPNM)]
                if isinstance(text, float):         # a number, not a text, is the same figure
                    self.clean(read(entries)[0], '3.1', 'page_2')
                else:
                    self.flagged(entries, 'later_figure_not_used')

    def test_c_a_label_is_clean_only_when_every_word_of_it_is_known(self):
        for label, value in NOT_MINE:
            with self.subTest(label):
                self.assertEqual(printed_label_kind(label), 'unclear')
                self.flagged([named(1, '3.55'), page(2, value, label)], 'later_figure_not_used')

    def test_d_a_matching_number_never_excuses_another_name(self):
        for key in ('nric', 'student_no'):
            for name in (OTHER, OFFICER, 'QUENTARO', 'ZORBEX'):
                entries = [named(1, '3.55', **{key: '000000000001'}),
                           named(2, '3.99', name=name, signatory_name=name, **{key: '000000000001'})]
                self.flagged(entries, 'another_student')

    def store(self, prior, again):
        doc = SimpleNamespace(id=1, doc_type='higher_results', vision_fields={**prior, 'student_verdict': 'ok'},
                              vision_fields_run_at=None, save=lambda **kw: None)
        fx._store_field_read(doc, {**again, 'student_verdict': 'ok'})
        return doc.vision_fields

    def test_e_a_re_read_never_wipes_a_figure_that_was_proved(self):
        from_1, _ = read([named(1, '3.10'), page(2)], cgpa='')
        from_2, _ = read([named(1, '3.55'), page(2, '3.10')])
        self.clean(from_1, '3.10', 'page_1')
        self.clean(self.store(from_1, read(FAILED, cgpa='')[0]), '3.10', 'page_1')       # e1
        missing = [named(1, '3.55')]                                                    # e2: page 2 is not answered
        for prior, source in ((from_1, 'page_1'), (from_2, 'page_2')):
            for answer in (FAILED, REFUSED, {'pages': []}, missing if source == 'page_2' else FAILED):
                kept = self.store(prior, read(answer, cgpa='' if source == 'page_1' else '3.55')[0])
                self.clean(kept, '3.10', source)
                self.assertTrue(kept[hp.STAMP_KEY]['kept_from_earlier_read'])
                self.clean(self.store(kept, read(answer, cgpa='')[0]), '3.10', source)  # and again
        self.clean(self.store(from_1, read([named(1, '3.10'), page(2)], cgpa='3.10')[0]), '3.10', 'page_1')

    def test_e_a_re_read_that_answers_and_does_not_confirm_is_flagged(self):
        prior, _ = read([named(1, '3.55'), page(2, '3.10')])
        for entries in ([named(1, '3.55'), page(2)], [named(1, '3.55'), page(2, '3.1O')], [named(1, '3.55'), named(2, '3.10', name=OTHER)]):
            kept = self.store(prior, read(entries)[0])
            self.assertEqual((kept['fields']['cgpa'], kept['warnings']), ('3.10', [hp.NOT_LATEST_NOTE]))
        self.clean(self.store(kept, read([named(1, '3.55'), page(2, '3.20')])[0]), '3.20', 'page_2')    # a proved one replaces it
        stranger = self.store(prior, read(FAILED, name=OTHER)[0])
        self.assertEqual(stranger['warnings'], [hp.NOT_LATEST_NOTE])
        old_rules = {**prior, hp.STAMP_KEY: {**prior[hp.STAMP_KEY], 'version': '0'}}
        self.assertEqual(self.store(old_rules, read([named(1, '3.55'), page(2, '3.10', 'MIN CGPA')])[0])['fields']['cgpa'], '3.55')

    def test_f_more_cumulative_words_and_the_ones_that_are_not_sure(self):
        for label in ('CUM GPA', 'CUM. GPA', 'ACCUMULATED GPA'):
            self.clean(read([named(1, '3.55'), page(2, '3.10', label)])[0], '3.10', 'page_2')
        for label in ('FINAL GPA', 'GPA (ALL SEMESTERS)', 'CGPA (TOTAL CREDIT HOURS 90)', 'PNGK / JAM KREDIT'):
            self.flagged([named(1, '3.55'), page(2, '3.10', label)], 'later_figure_not_used')

    def test_g_an_earlier_smudge_and_a_later_repeat_are_no_doubt(self):
        for entries in ([named(1, cgpa_state='not_legible'), page(2, '3.10')],
                        [named(1), page(2, cgpa_state='not_legible'), page(3, '3.10')]):
            self.clean(read(entries, pages=len(entries), cgpa='')[0], '3.10', f'page_{len(entries)}')
        for other in (named(3, '3.10', cgpa_label='CGPA', page_kind='other'), named(3, page_kind='other')):
            ex, _ = read([named(1), page(2, '3.10'), other], pages=3, cgpa='')
            self.clean(ex, '3.10', 'page_2')

    def test_h_only_a_service_error_is_tried_again(self):
        self.assertEqual([read(FAILED)[1].call_count, read(REFUSED)[1].call_count, read({'pages': []})[1].call_count], [2, 1, 1])

    def test_i_page_1_read_two_ways(self):
        for second in (named(1, '3.10', cgpa_label=''), named(1, '3.10'), named(1, cgpa_state='not_legible'), named(1), named(1, '310')):
            ex, _ = read([second, page(2)])
            self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['doubts']), ('3.55', ['page_1_read_two_ways']))
        ex, _ = read([named(1, '3.55', cgpa_label='PNGK MAKSIMUM'), page(2)])
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['doubts']), ('3.55', ['page_1_figure_not_clear']))
        ex, _ = read([named(1, '312'), page(2)], cgpa='')               # found by the sweep
        self.assertEqual((ex['fields']['cgpa'], ex['warnings']), ('', [hp.LEFT_EMPTY_NOTE]))

    def test_j_the_stored_label_list_matches_the_old_words_as_always(self):
        live = re.compile(r'PNGK|CGPA|KUMULATIF|CUMULATIVE|HIMPUNAN', re.I)
        labels = [*CUMULATIVE, *MAYBE, *(la for la, _ in NOT_MINE), *ONE_SEMESTER, 'HIMPUNAN MATA', 'JUMLAH HIMPUNAN', 'MIN CGPA',
                  'HIMPUNAN JAM KREDIT', 'cgpa semester 3', 'KUMULATIF']
        for label in labels:
            if live.search(label):
                self.assertTrue(stored_label_is_cumulative(label), label)
        for label in ('OVERALL SEMESTER GPA', 'GPA KESELURUHAN PENGGAL 2', 'OVERALL SEM GPA', 'PURATA KESELURUHAN SEMESTER INI',
                      *(la for la in ONE_SEMESTER if not live.search(la)), '', None, 'JUMLAH', 'JUMLAH KREDIT KESELURUHAN', 'HPNM LULUS'):
            self.assertFalse(stored_label_is_cumulative(label), label)
        for label in labels:
            if printed_label_kind(label) == 'cumulative':       # what the page reader stores, every later reader knows
                self.assertTrue(stored_label_is_cumulative(label), label)

    def test_k_a_header_page_1_does_not_print_cannot_be_compared(self):
        for key, value in (('programme', 'DIPLOMA REKAAN LAIN'), ('institution', 'KOLEJ KHAYALAN'), ('nric', '000000000002'),
                           ('student_no', 'T0002')):
            self.flagged([named(1, '3.55'), page(2, '3.10', **{key: value})], 'nothing_to_compare')


class PlainTranscriptsAreStored(Base):
    def test_every_plain_label(self):
        for label in ('CGPA', 'PNGK', 'PNGK KESELURUHAN', 'CUMULATIVE GPA', 'PURATA NILAI GRED KUMULATIF (PNGK)', 'HPNM', HPNM):
            for cgpa in ('3.55', ''):
                ex, _ = read([named(1, cgpa, semester='1', session='2030/2031'), named(2, semester='2', session='2030/2031'),
                              page(3, '3.10', label, semester='3', session='2031/2032')], pages=3, cgpa=cgpa)
                self.clean(ex, '3.10', 'page_3')
                self.assertEqual(ex['fields']['cgpa_label'], label)

    def test_the_same_headers_on_every_page(self):
        head = dict(title='TRANSKRIP AKADEMIK', institution='POLITEKNIK REKAAN', programme='DIPLOMA UJIAN AWAM', nric='000000-00-0001',
                    student_no='T0001')
        again = {**head, 'title': 'TRANSKRIP AKADEMIK (SAMBUNGAN)', 'nric': '000000000001'}
        ex, _ = read([named(1, '3.55', printed_page='1/2', **head), named(2, '3.10', printed_page='2/2', **again)])
        self.clean(ex, '3.10', 'page_2')


class OwnAttacks(Base):
    """What the review did not list."""

    def test_a_page_the_answer_leaves_out_anywhere(self):
        ex, _ = read([named(1, '3.55'), page(3, '3.10')], pages=3)
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['doubts']), ('3.55', ['page_not_answered', 'later_figure_not_used']))

    def test_page_numbers_of_two_documents(self):
        self.flagged([named(1, '3.55', printed_page='1/2'), named(2, '3.10', printed_page='2/3')], 'order')
        self.flagged([named(1, '3.55', printed_page='1'), page(2, '3.10', printed_page='5')], 'nothing_to_compare')

    def test_an_earlier_pair_out_of_order_settles_nothing(self):
        self.flagged([named(1, '3.55', printed_page='3'), named(2, '3.40', printed_page='2'), page(3, '3.10', printed_page='')], 'order')

    def test_a_cgpa_read_under_the_credit_label(self):
        for value in ('3.39', '4', '310'):
            self.flagged([named(1, '3.55'), page(2, value, 'JUMLAH JAM KREDIT')], 'later_figure_not_used')

    def test_a_pass_mark_that_equals_the_running_figure(self):
        ex, _ = read([named(1, '2.00'), page(2, '2.00', 'CGPA TO PASS')], cgpa='2.00')
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['doubts']), ('2.00', ['later_figure_not_used']))

    def test_a_repeated_semester(self):
        ex, _ = read([named(1, '3.55', semester='4', printed_page=''), page(2, '3.10', semester='4', printed_page='')])
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['doubts']), ('3.55', ['order']))

    def test_two_diplomas_of_one_student(self):
        self.flagged([named(1, '3.55', programme='DIPLOMA UJIAN AWAM', semester='2'),
                      named(2, '3.10', programme='DIPLOMA UJIAN LAUT', semester='3')], 'another_document')

    def test_letters_of_another_script_and_odd_marks_in_a_label(self):
        for label in ('CGРA', 'CGPA <', 'CGPA %', 'PNGK*', 'CGPA 4.00', 'PNGKX', 'C6PA'):
            self.assertEqual(printed_label_kind(label), 'unclear', label)

    def test_a_file_whose_pages_cannot_be_counted_or_read_is_flagged(self):
        from unittest import mock
        for target, change in (('apps.scholarship.pdf_pages.pdf_page_count', dict(return_value=0)),
                               ('apps.scholarship.pdf_pages.pdf_page_pngs', dict(side_effect=RuntimeError('x')))):
            with mock.patch(target, **change):
                ex, seam = read([])
            self.assertEqual((seam.call_count, ex['fields']['cgpa'], ex['warnings']), (0, '3.55', [hp.NOT_LATEST_NOTE]))

    def test_the_order_words(self):
        def term(semester='', session='', printed=''):
            return order.term(semester, session, printed)
        self.assertEqual(term('SEMESTER KEDUA TAHUN PERTAMA')[:2], (1, 2))
        self.assertEqual(term('', 'SESI 2 2030/2031')[2:5], (2030, None, 2))
        self.assertEqual(term('', 'JULAI - DISEMBER 2030')[2:4], (2030, 7))
        self.assertEqual(term(printed='Muka Surat 2 daripada 3')[5:7], (2, 3))
        for bad in (('SEMESTER lV',), ('SEMESTER 45',), ('', '2030/2035'), ('', '', 'Page ?'), ('', '', '3/2'), ('TAHUN 1', 'TAHUN 2')):
            self.assertFalse(term(*bad).readable, bad)
        self.assertFalse(order.contradicts(term('SEMESTER 2 TAHUN 1'), term('SEMESTER 1 TAHUN 2'), True))
        self.assertTrue(order.contradicts(term('SEMESTER 6 TAHUN 3'), term('SEMESTER 1 TAHUN 4'), True))
        self.assertTrue(order.is_after(term('3'), term('4')))
        self.assertFalse(order.is_after(term(), term('4')))

    def test_the_stamp_names_every_doubt_and_no_figure(self):
        ex, _ = read([named(1, '3.55', semester='5'), named(2, '3.10', semester='4'), named(3, '3.99', name=OTHER)], pages=3)
        self.assertEqual(ex[hp.STAMP_KEY]['doubts'], ['later_figure_not_used', 'order'])
        for value in (STUDENT, OTHER, '3.55', '3.10', '3.99'):
            self.assertNotIn(value, str(ex[hp.STAMP_KEY]))
