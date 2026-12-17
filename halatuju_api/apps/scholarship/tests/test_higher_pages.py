"""The later pages of a higher-results PDF (`vision/higher_pages.py`): the latest printed cumulative CGPA is
read when it falls after page 1; another student's or another document's figure never is; a one-page file is
read exactly as before. Gemini is never called (the seam is patched and counted). Every name, number and
figure is invented; the PDFs are synthetic (`test_offer_reader.text_pdf`)."""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, override_settings

from apps.scholarship.academic_document_rule import printed_cumulative_cgpa
from apps.scholarship.higher_results import student_higher_check
from apps.scholarship.read_errors import EMPTY_ANSWER
from apps.scholarship.tests.test_offer_reader import text_pdf
from apps.scholarship.vision import field_extraction as fx
from apps.scholarship.vision import higher_pages as hp
from apps.scholarship.vision.gemini_read import _call_gemini_json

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
         warnings=(), name=STUDENT, text='TRANSKRIP AKADEMIK DIPLOMA', retry=None, institution='', profile=None):
    """``(ex, calls)`` of `_read_higher_results`: page 1's read is the given one, the later call answers
    ``entries`` (a list of page entries, or the seam's raw answer); ``retry`` = what a second try answers;
    ``profile`` = the applicant's profile (``nric``, ``nric_verified``), none by default."""
    first = {'fields': {'candidate_name': name, 'exam': 'TRANSKRIP AKADEMIK', 'cgpa': cgpa,
                        'cgpa_label': label if cgpa else '', 'institution': institution, 'results': [{'subject': 'UJIAN REKAAN', 'grade': 'A'}]},
             'warnings': list(warnings), 'error': ''}
    answer, again = ({'pages': a, '_model': 'test-model'} if isinstance(a, list) else a for a in (entries, retry))
    data = data or (text_pdf([f'PAGE {n}' for n in range(1, pages + 1)]))
    doc = SimpleNamespace(doc_type='higher_results', content_type=content_type,
                          application=SimpleNamespace(profile=profile))
    fetch = mock.Mock(return_value=data)
    with mock.patch(_SEAM, side_effect=[answer, again or answer] if not isinstance(answer, Exception) else answer) as seam, \
            mock.patch('time.sleep'), \
            mock.patch('apps.scholarship.higher_results._exact_read', return_value=exact or (None, '')), \
            mock.patch('apps.scholarship.vision.extract_document_fields', return_value=first) as page1:
        ex = fx._read_higher_results(doc, {'text': text}, fetch)
    if exact is None:
        assert page1.call_count == 1 and fetch.call_count == 1      # page 1 read once, the file fetched once
    return ex, seam


class TheLatestCumulativeIsRead(SimpleTestCase):
    def assertRead(self, ex, cgpa, source, unsure=False):  # unsure: the stored figure is flagged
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

    def test_the_officer_read_as_the_student_is_another_name(self):
        """The officer belongs in "signatory_name". Read as the student, nothing proves whose page it is."""
        ex, _ = read([named(1, '3.55'), named(2, '3.52', name=OFFICER, signatory_name=OFFICER)])
        self.assertRead(ex, '3.55', 'page_1', unsure=True)

    def test_a_semester_figure_or_credit_total_is_never_used(self):
        for label, value in (('PURATA NILAIAN MATA', '3.39'), ('PNG', '3.39'), ('GPA', '3.39'),
                             ('HIMPUNAN JAM KREDIT', '84.00')):
            with self.subTest(label):
                ex, _ = read([named(1, '3.55'), page(2, value, label)])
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
        missed = [named(1, printed_page='2'), named(2, '3.55', printed_page='1')]   # only the first call saw page 1's
        for entries in (by_page, by_year, missed):
            self.assertRead(read(entries, cgpa='3.52')[0], '3.52', 'page_1', unsure=True)

    def test_order_that_disagrees_with_itself_is_flagged(self):
        ex, _ = read([named(1, '3.55', semester='5'), named(2, '3.52', semester='4')])
        self.assertRead(ex, '3.55', 'page_1', unsure=True)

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

    def test_the_same_student_number_does_not_excuse_another_programme(self):
        ex, _ = read([named(1, '3.55', student_no='T0001', programme='DIPLOMA UJIAN AWAM'),
                      named(2, '3.52', student_no='T0001', programme='DIPLOMA IN CIVIL TESTING')])
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['cgpa_may_not_be_latest']), ('3.55', True))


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

    def test_a_long_file_shows_page_1_and_the_last_three(self):
        """The final figure of a long transcript is on its last pages, so those are shown, not pages 2 to 4."""
        entries = [named(1, '3.80'), page(2, '3.70', printed_page='18'), page(3, '3.60', printed_page='19'),
                   page(4, '3.50', printed_page='20')]
        with mock.patch('apps.scholarship.pdf_pages._render', return_value=[b'1', b'18', b'19', b'20']) as render:
            ex, seam = read(entries, pages=20)
        self.assertEqual(render.call_args.args[1], [0, 17, 18, 19])
        self.assertEqual((seam.call_count, len(seam.call_args.kwargs['images'])), (1, hp.MAX_PAGES))
        self.assertIn('page 1 and the last 3 pages', seam.call_args.args[0])
        stamp = ex[hp.STAMP_KEY]
        self.assertEqual((ex['fields']['cgpa'], stamp['cgpa_from'], stamp['pages_in_file']), ('3.50', 'page_20', 20))
        self.assertFalse(stamp['cgpa_may_not_be_latest'])

    def test_a_nameless_page_after_pages_that_were_not_shown(self):
        """Nothing links it to page 1's student: the hidden pages may have opened another person's document."""
        stray = [named(1, '3.55'), page(2, printed_page='1'), page(3, '3.99', printed_page='2'), page(4)]
        ex, _ = read(stray, pages=6)
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['cgpa_may_not_be_latest']), ('3.55', True))
        ex, _ = read([named(1, '3.55'), page(2), named(3, '3.52'), page(4, '3.50')], pages=6)
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['cgpa_from']), ('3.50', 'page_6'))

    def test_hidden_pages_flag_page_1_s_figure(self):
        ex, _ = read([named(1, '3.55'), *(page(n, printed_page=str(n + 2)) for n in (2, 3, 4))], pages=6)
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['cgpa_may_not_be_latest']), ('3.55', True))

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
        for answer in ({'_error': 'All AI models failed'}, {'pages': []}, {}, None, {'pages': 'x'}, [page(1), page(1)],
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


class ReviewRound1(SimpleTestCase):
    """One test for each finding of the adversarial review (2026-12-12)."""

    def check(self, ex, cgpa, source, flagged):
        stamp = ex[hp.STAMP_KEY]
        self.assertEqual((ex['fields']['cgpa'], stamp['cgpa_from'], stamp['cgpa_may_not_be_latest']),
                         (cgpa, source, flagged))

    def test_f1_an_unsure_figure_never_fills_an_empty_cgpa(self):
        long_file = [named(1), page(2, '3.50', printed_page='4'), page(3, printed_page='5'), None]
        refused = [named(1), page(2, '3.50'), named(3, '3.99', name=OTHER)]
        unanswered = [named(1), page(2, '3.50')]
        for entries, pages in ((long_file, 6), (refused, 3), (unanswered, 3)):
            with self.subTest(pages=pages):
                ex, _ = read([e for e in entries if e], pages=pages, cgpa='', warnings=['No CGPA is printed.'])
                self.check(ex, '', '', False)
                self.assertEqual(ex['fields']['cgpa_label'], '')
                self.assertEqual(ex['warnings'], ['No CGPA is printed.', hp.LEFT_EMPTY_NOTE])

    def test_f1_a_six_page_file_gives_its_last_figure(self):
        """On the old pages 1 to 4 this file stored page 4's running 3.50."""
        ex, _ = read([named(1), page(2, '3.50', printed_page='4'), page(3, printed_page='5'),
                      page(4, '3.42', printed_page='6')], pages=6, cgpa='')
        self.check(ex, '3.42', 'page_6', False)

    def test_f2_a_nameless_page_of_another_document_is_refused(self):
        other = page(2, '3.99', institution='KOLEJ KHAYALAN', programme='DIPLOMA REKAAN LAIN', printed_page='')
        poly = dict(institution='POLITEKNIK REKAAN', programme='DIPLOMA UJIAN')
        for first, stored in ((named(1, '3.55', **poly), ''), (named(1, '3.55'), 'POLITEKNIK REKAAN')):
            ex, _ = read([first, other], institution=stored)
            self.check(ex, '3.55', 'page_1', True)
            self.assertEqual(ex[hp.STAMP_KEY]['refused'], [{'page': 2, 'why': 'another_document', 'field': 'institution'}])

    def test_f3_a_failed_second_call_keeps_the_stored_later_figure(self):
        stored = {**read([named(1, '3.55'), page(2, '3.10')])[0], 'student_verdict': 'ok'}
        self.check(stored, '3.10', 'page_2', False)
        saved = []
        doc = SimpleNamespace(id=1, doc_type='higher_results', vision_fields=stored, vision_fields_run_at=None,
                              save=lambda **kw: saved.append(kw))
        for cgpa in ('3.55', ''):
            with self.subTest(cgpa):
                failed = {**read({'_error': 'All AI models failed: 503 UNAVAILABLE'}, cgpa=cgpa)[0],
                          'student_verdict': 'ok'}
                doc.vision_fields = stored
                fx._store_field_read(doc, failed)
                self.check(doc.vision_fields, '3.10', 'page_2', False)
                self.assertEqual(doc.vision_fields['fields']['cgpa_label'], HPNM)
                self.assertEqual(doc.vision_fields['warnings'], [])
                self.assertEqual(doc.vision_fields[hp.STAMP_KEY]['calls'][-1]['error'], 'service_error')
        self.assertEqual(len(saved), 2)
        fresh = {**read([named(1, '3.55'), page(2, '3.20')])[0], 'student_verdict': 'ok'}
        fx._store_field_read(doc, fresh)                      # a call that answered always replaces it
        self.check(doc.vision_fields, '3.20', 'page_2', False)

    def test_f4_a_pass_mark_or_a_target_is_never_the_cgpa(self):
        for label in ('MINIMUM CGPA', 'TARGET CGPA', 'PNGK MINIMUM UNTUK LULUS', 'HPNM LULUS', 'PNGK SASARAN',
                      'SYARAT PNGK', 'REQUIRED CGPA', 'PREDICTED CGPA'):
            with self.subTest(label):
                self.check(read([named(1, '3.55'), page(2, '2.00', label)])[0], '3.55', 'page_1', True)
        _, seam = read([named(1, '3.55'), page(2)])
        for word in ('minimum', 'pass mark', 'target', 'predicted'):
            self.assertIn(word, seam.call_args.args[0])

    def test_f5_a_muddled_answer_never_lets_another_student_in(self):
        both = [named(1, '3.55', name=OTHER, nric='000000000001'), named(2, '3.99', name=OTHER, nric='000000000001')]
        nameless = [named(1, '3.55', name=OTHER), page(2, '3.99')]
        wrong_state = [named(1, '3.55'), page(2, '3.99', student_name=OTHER)]        # state says not_printed
        for entries in (both, nameless, wrong_state):
            ex, _ = read(entries)
            self.check(ex, '3.55', 'page_1', True)
            self.assertEqual(ex[hp.STAMP_KEY]['refused'], [{'page': 2, 'why': 'another_student', 'field': 'student_name'}])

    def test_f6_a_later_figure_is_used_or_flagged_never_dropped(self):
        for label in ('C.G.P.A.', 'P.N.G.K.', 'P. N. G. K'):
            for cgpa in ('3.55', ''):
                self.check(read([named(1, cgpa), page(2, '3.10', label)], cgpa=cgpa)[0], '3.10', 'page_2', False)
        for label in ('', 'JUMLAH', 'NILAI'):
            self.check(read([named(1, '3.55'), page(2, '3.10', label)])[0], '3.55', 'page_1', True)
            ex, _ = read([named(1), page(2, '3.10', label)], cgpa='')
            self.check(ex, '', '', False)
            self.assertIn(hp.LEFT_EMPTY_NOTE, ex['warnings'])

    def test_f7_a_service_error_is_tried_once_more_and_then_noted(self):
        for said in ('503 UNAVAILABLE', '429 RESOURCE_EXHAUSTED', 'The read operation timed out'):
            ex, seam = read({'_error': f'All AI models failed: {said}'}, retry=[named(1), page(2, '3.10')], cgpa='')
            self.check(ex, '3.10', 'page_2', False)
            self.assertEqual([c['error'] for c in ex[hp.STAMP_KEY]['calls']], ['service_error', ''])
            tried = [c.kwargs['models'] for c in seam.call_args_list]
            self.assertEqual([len(m) for m in tried], [1, 1])
            self.assertNotEqual(*tried)
            self.assertLessEqual(sum(c.kwargs['timeout_ms'] for c in seam.call_args_list), 45000)
        ex, seam = read({'_error': 'All AI models failed: 503 secret provider text'}, cgpa='')
        self.assertEqual(seam.call_count, 2)
        self.check(ex, '', '', False)
        self.assertEqual(ex['warnings'], [hp.LEFT_EMPTY_NOTE])
        self.assertNotIn('secret', str(ex))
        self.assertEqual(read({'_error': 'AI service not configured (missing API key)'})[1].call_count, 1)

    def test_f8_every_reader_knows_the_same_cumulative_labels(self):
        """A printed 3.10 against a typed 3.90 is a mismatch under every cumulative label, not only under five."""
        profile = SimpleNamespace(results_exam_type='diploma', exam_type='diploma', higher_cgpa=3.90,
                                  completed_qualifications=['diploma'])

        def status(label, cgpa='3.10'):
            vf = {'fields': {'candidate_name': STUDENT, 'results_kind_detected': 'diploma', 'cgpa': cgpa,
                             'cgpa_label': label}, 'error': '', 'student_verdict': 'ok', 'capture': 'ai'}
            doc = SimpleNamespace(doc_type='higher_results', results_kind='diploma', vision_fields=vf,
                                  vision_fields_run_at='x', vision_run_at='x', vision_name_match='match',
                                  application=SimpleNamespace(profile=profile))
            return student_higher_check(doc)['cgpa_status'], printed_cumulative_cgpa(doc, 'diploma')
        for label in ('PNGK', 'HIMPUNAN MATA', 'HPNM', 'CPA', 'OVERALL GPA', 'PURATA KESELURUHAN', 'PURATA TERKUMPUL',
                      'C.G.P.A.', 'P.N.G.K.'):
            self.assertEqual(status(label), ('mismatch', 3.10), label)
            self.assertEqual(status(label, '3.90')[0], 'match', label)
        for label in ('', 'PNG', 'GPA', 'PNM', 'JUMLAH KREDIT KESELURUHAN', 'HPNM LULUS'):
            self.assertEqual(status(label), ('pending', None), label)
            self.assertEqual(status(label, '3.90')[0], 'match', label)      # a match never asks for a label

    def test_f9_an_order_the_pages_do_not_settle_is_flagged(self):
        repeated = [named(1, '3.55', printed_page=''), page(2, '3.10', printed_page=''),
                    named(3, '3.55', printed_page='')]
        self.assertTrue(read(repeated, pages=3)[0][hp.STAMP_KEY]['cgpa_may_not_be_latest'])
        years = ('SEMESTER 2 TAHUN 1', 'SEMESTER 1 TAHUN 2')
        for a, b in (years[::-1], ('SEMESTER V', 'SEMESTER IV'), years):
            ex, _ = read([named(1, '3.55', semester=a, printed_page=''),
                          named(2, '3.10', semester=b, printed_page='')])
            self.check(ex, *(('3.10', 'page_2', False) if (a, b) == years else ('3.55', 'page_1', True)))
        back_up = [named(1, '3.55', semester='4'), named(2, '3.50', semester='5'), named(3, '3.55', semester='6')]
        self.check(read(back_up, pages=3)[0], '3.55', 'page_3', False)     # the same figure again, a later semester

    def test_f10_two_reads_of_page_1_that_disagree_are_flagged(self):
        self.check(read([named(1, '3.10'), page(2)])[0], '3.55', 'page_1', True)
        self.check(read([named(1, '3.5'), page(2)], cgpa='3.50')[0], '3.50', 'page_1', False)


class TheClientTimeout(SimpleTestCase):
    """The later-pages call is the only one that sets a time limit; every other call's client is as before."""

    @override_settings(GEMINI_API_KEY='not-a-key')
    def test_only_a_call_that_asks_for_a_limit_gets_one(self):
        with mock.patch('google.genai.Client', side_effect=RuntimeError('no call')) as client:
            for extra in ({}, {'timeout_ms': 25000}):
                with self.assertRaises(RuntimeError):
                    _call_gemini_json('x', {}, **extra)
        plain, limited = client.call_args_list
        self.assertEqual(list(plain.kwargs), ['api_key'])
        self.assertEqual(limited.kwargs['http_options'].timeout, 25000)
