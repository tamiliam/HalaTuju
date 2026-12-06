"""TD-NEW-SEM320 (owner, 2026-12-06): in the semester slot only a university semester or year result
counts. A final result from another body (an STPM final, an SPM slip, a Matriculation result) is the
wrong document: red, with the existing "not_semester_result" words, whatever kind the AI gave it and
whatever CGPA it holds (``semester_read.exam_board_result``, SEMESTER_READER_VERSION 1.2.0). The body is
read off the institution (the issuer); a programme counts only when it IS the full title.

Review r1: a stored 'ok' on such a read neither clears the semester ask nor accepts the request
(``semester_status.stored_verdict``); entry-route mentions, colleges, IPG boards and abbreviated
universities stay green; an STPM final with a penggal word in its CGPA term is red.

Review r2: the document payload (student and officer) serves such a read's verdict as 'wrong_doc'; the
full title followed by its exam year is still the title; ``stored_verdict`` is a semester_reader pin.

No AI. Every value is invented; the shapes follow the live reference reads (an STPM final read as a stage
or year result with the exam board as its institution; two university slips read the same kind with a
SEMESTER and a CGPA)."""
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings

from apps.scholarship import doc_chips as O
from apps.scholarship.academic_engine import semester_check
from apps.scholarship.help_verdict import verdict_for_document
from apps.scholarship.income_engine import semester_result_gap
from apps.scholarship.income_engine.occupation import _has_read_doc
from apps.scholarship.resolution_doc_match import DOC_MATCH_CHECKS
from apps.scholarship.semester_status import stored_verdict
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
from apps.scholarship.tests.factories import (TEST_JWT_SECRET, authed_client, create_document, make_application,
                                              make_student)
from apps.scholarship.tests.test_semester_read import full
from apps.scholarship.tests.test_semester_status import doc_of, facts, new_vf, student_facts
from apps.scholarship.tests.test_semester_status_doors import sem_doc
from apps.scholarship.tests.test_third_route_higher_owed import FORM_SIX, _submitted
from apps.scholarship.tests.test_third_route_s4 import POLY, _fresh
from apps.scholarship.vision.judge import doc_student_verdict
from apps.scholarship.vision.semester_read import exam_board_result, guard_fields, wrong_document

NAME = 'TEST STUDENT ONE'
IC = '030303-14-0001'
MPM = 'MAJLIS PEPERIKSAAN MALAYSIA'
WRONG = 'not_semester_result'


def stored(**over):
    """The fields the reader stores for an invented answer (a university semester slip unless changed)."""
    return guard_fields(full(nric=IC, **over))


#: An STPM final as the reference read stored it: the exam board as the institution, a PNGK, no term.
STPM_FINAL = dict(institution=MPM, programme='', semester='', semester_cgpa_label='PNGK',
                  semester_cgpa_term='', semester_doc_kind='stage_or_year_result')
#: An STPM term (penggal) slip: the semester names the penggal, the label is not the cumulative PNGK.
STPM_TERM = {**STPM_FINAL, 'semester': 'PENGGAL 2 2025', 'semester_cgpa_label': 'PNG'}
#: A university slip as the two reference reads stored it: the same kind, a SEMESTER and a CGPA.
UNI_YEAR = dict(institution='UNIVERSITI TEST', programme='BACHELOR OF TESTING', semester='SEMESTER 2 2024/2025',
                semester_cgpa_label='CGPA', semester_cgpa_term='SEMESTER 2 2024/2025',
                semester_doc_kind='stage_or_year_result')
#: An SPM slip: no CGPA printed.
SPM = dict(programme='', semester='', cgpa='', semester_cgpa_state='not_printed', semester_doc_kind='exam_slip')


def payload(fields, verdict='ok'):
    vf = new_vf(fields, verdict)
    return {'doc_type': 'semester_result', 'vision_fields': vf,
            'semester_check': semester_check(doc_of(vf, name=NAME, nric=IC))}


class ExamBoardFinalIsRedTests(SimpleTestCase):
    def assert_red(self, fields, kind):
        self.assertEqual(exam_board_result(fields), kind)
        self.assertTrue(wrong_document(fields))
        self.assertEqual(doc_student_verdict('semester_result', fields, names=[NAME]), 'wrong_doc')
        doc = payload(fields)
        self.assertEqual(doc['semester_check']['kind_status'], WRONG)
        self.assertEqual(facts(O.chips_for(doc)), [('type', 'red', WRONG), ('name', 'red', WRONG),
                                                   ('ic_no', 'red', WRONG)])
        self.assertEqual(student_facts(doc)[0], ('type', 'red', WRONG, 'reupload'))

    def test_stpm_final_read_as_a_year_result_with_a_pngk_is_red(self):   # the doc 3920 shape
        fields = stored(**STPM_FINAL)
        self.assertEqual(fields['cgpa'], '3.50')   # a CGPA read does not save it
        self.assert_red(fields, 'stpm')

    def test_stpm_final_named_by_its_title_or_english_board_is_red(self):
        self.assert_red(stored(**{**STPM_FINAL, 'institution': '',
                                  'programme': 'SIJIL TINGGI PERSEKOLAHAN MALAYSIA (STPM)'}), 'stpm')
        self.assert_red(stored(**{**STPM_FINAL, 'institution': 'MALAYSIAN EXAMINATIONS COUNCIL'}), 'stpm')
        self.assert_red(stored(**{**STPM_FINAL, 'institution': 'KOLEJ TINGKATAN ENAM TEST',
                                  'programme': 'SIJIL TINGGI PERSEKOLAHAN MALAYSIA'}), 'stpm')

    def test_r1_an_stpm_final_with_a_penggal_word_beside_its_pngk_is_red(self):   # review r1, finding 4
        self.assert_red(stored(**{**STPM_FINAL, 'semester_cgpa_term': 'PENGGAL 3'}), 'stpm')
        self.assert_red(stored(**{**STPM_FINAL, 'semester': 'PENGGAL 3 2025'}), 'stpm')

    def test_every_kind_the_ai_may_give_an_stpm_final_is_red(self):
        for kind in ('semester_result', 'stage_or_year_result', 'transcript', 'exam_slip', 'other_document'):
            with self.subTest(kind=kind):
                self.assert_red(stored(**{**STPM_FINAL, 'semester_doc_kind': kind}), 'stpm')

    def test_spm_slip_is_red(self):
        for institution in ('LEMBAGA PEPERIKSAAN KEMENTERIAN PENDIDIKAN MALAYSIA', 'LEMBAGA PEPERIKSAAN MALAYSIA',
                            'KEMENTERIAN PENDIDIKAN MALAYSIA - LEMBAGA PEPERIKSAAN'):
            with self.subTest(institution=institution):
                self.assert_red(stored(institution=institution, **SPM), 'spm')
        self.assert_red(stored(institution='', **{**SPM, 'programme': 'SIJIL PELAJARAN MALAYSIA'}), 'spm')

    def test_matriculation_final_is_red(self):
        self.assert_red(stored(institution='BAHAGIAN MATRIKULASI KEMENTERIAN PENDIDIKAN MALAYSIA',
                               programme='PROGRAM MATRIKULASI', semester='SESI 2024/2025',
                               semester_doc_kind='stage_or_year_result'), 'matric')

    def test_fork_a_matriculation_colleges_own_semester_slip_is_red_too(self):
        # Chosen (hand-back fork): a Matriculation result is a pre-university result, never a university
        # semester, and the semester ask never comes to a Matriculation student (epf_evidence: 10-month).
        self.assert_red(stored(institution='KOLEJ MATRIKULASI TEST', programme='SAINS MODUL 1',
                               semester='SEMESTER 1 SESI 2025/2026', semester_doc_kind='semester_result'),
                        'matric')

    def test_an_old_read_with_no_kind_from_the_exam_board_is_wrong_doc(self):
        fields = {'name': NAME, 'nric': IC, 'institution': MPM, 'cgpa': '3.50'}
        self.assertTrue(wrong_document(fields))
        self.assertEqual(doc_student_verdict('semester_result', fields, names=[NAME]), 'wrong_doc')

    def test_a_stored_1_1_0_read_turns_red_with_no_new_read(self):   # a free re-verdict on the chips
        fields = stored(**STPM_FINAL)
        vf = {**new_vf(fields, 'ok'), 'semester_reader_version': '1.1.0'}
        doc = {'doc_type': 'semester_result', 'vision_fields': vf,
               'semester_check': semester_check(doc_of(vf, name=NAME, nric=IC))}
        self.assertEqual(facts(O.chips_for(doc))[0], ('type', 'red', WRONG))


class UniversitySlipStaysGreenTests(SimpleTestCase):
    def assert_green(self, fields):
        self.assertEqual(exam_board_result(fields), '')
        self.assertFalse(wrong_document(fields))
        self.assertEqual(doc_student_verdict('semester_result', fields, names=[NAME]), 'ok')
        doc = payload(fields)
        self.assertEqual(doc['semester_check']['kind_status'], 'match')
        # No Type chip; Name and IC green (a blank institution keeps its own grey row, as today).
        self.assertEqual(facts(O.chips_for(doc))[:2], [('name', 'green', 'match'), ('ic_no', 'green', 'match')])
        self.assertNotIn('type', [f[0] for f in facts(O.chips_for(doc))])

    def test_university_semester_year_and_transcript_stay_green(self):   # the docs 5110 / 8243 shape
        for kind in ('semester_result', 'stage_or_year_result', 'transcript'):
            with self.subTest(kind=kind):
                self.assert_green(stored(**{**UNI_YEAR, 'semester_doc_kind': kind}))

    def test_a_university_slip_that_mentions_spm_or_stpm_stays_green(self):
        for programme in ('DIPLOMA IN TESTING (KEMASUKAN SPM)', 'BACHELOR OF TESTING (LEPASAN STPM)',
                          'ASASI SAINS (MATRICULATION ENTRY)', 'SIJIL TINGGI PERSEKOLAHAN MALAYSIA'):
            with self.subTest(programme=programme):
                self.assert_green(stored(**{**UNI_YEAR, 'programme': programme}))
        self.assert_green(stored(**{**UNI_YEAR, 'institution': 'POLITEKNIK TEST', 'semester': 'SESI 1 SPM 2023'}))

    def test_r1_entry_routes_at_tertiary_places_stay_green(self):   # review r1, finding 2 and nit 7
        for institution, programme in (
                ('UM', 'DIPLOMA (SPM)'), ('UKM', 'IJAZAH SARJANA MUDA (LEPASAN STPM)'),
                ('UITM CAWANGAN TEST', 'DIPLOMA IN TESTING (SPM)'),
                ('KOLEJ KOMUNITI TEST', 'SIJIL TESTING (LEPASAN SPM)'),
                ('KOLEJ TEST SDN BHD', 'DIPLOMA IN TESTING (SPM)'),
                ('PUSAT ASASI SAINS TEST', 'PROGRAM MATRIKULASI SAINS'),
                ('INSTITUT PENDIDIKAN GURU KAMPUS TEST', 'PROGRAM PERSEDIAAN IJAZAH SARJANA MUDA (SPM)'),
                ('LEMBAGA PEPERIKSAAN INSTITUT PENDIDIKAN GURU', 'PROGRAM IJAZAH SARJANA MUDA PERGURUAN'),
                ('AKADEMI TEST', 'DIPLOMA (STPM)')):
            with self.subTest(institution=institution):
                self.assert_green(stored(**{**UNI_YEAR, 'institution': institution, 'programme': programme}))

    def test_r1_spm_and_matriculation_only_count_from_the_issuer(self):   # review r1, findings 2 and 3
        for over in ({'institution': '', 'programme': 'DIPLOMA (SPM)'}, {'institution': '', 'semester': 'SPM 2024'},
                     {'institution': 'KOD SPM1234'}, {'institution': '', 'programme': 'KOD SPM1234'},
                     {'institution': 'MATRICULATION NO 12345'}, {'institution': 'NO. MATRIK 12345'},
                     {'institution': 'LEMBAGA PEPERIKSAAN'}, {'institution': '', 'programme': 'PROGRAM MATRIKULASI'}):
            with self.subTest(**over):
                self.assert_green(stored(**{**UNI_YEAR, **over}))

    def test_a_slip_naming_no_exam_body_stays_green(self):
        self.assert_green(stored(**{**UNI_YEAR, 'institution': ''}))
        self.assert_green(stored(**{**UNI_YEAR, 'institution': 'KOLEJ TEST'}))

    def test_known_limit_a_final_with_a_school_as_institution_and_no_title_stays(self):   # review r1
        self.assert_green(stored(**{**STPM_FINAL, 'institution': 'SEKOLAH MENENGAH KEBANGSAAN TEST'}))

    def test_pinned_an_stpm_term_slip_stays_as_today(self):
        # Kept (hand-back fork): a Form Six student IS asked for a semester result (epf_evidence legacy arm,
        # "Form 6 runs in semesters"); the hint names an STPM semester slip a semester result.
        for semester in ('PENGGAL 2 2025', 'SEMESTER 1 2025', 'TERM 3'):
            with self.subTest(semester=semester):
                self.assert_green(stored(**{**STPM_TERM, 'semester': semester}))
        self.assert_green(stored(**{**STPM_TERM, 'semester_cgpa_label': ''}))
        self.assert_green(stored(**{**STPM_TERM, 'semester': '', 'programme': 'STPM PENGGAL 1'}))

    def test_two_bodies_at_once_cannot_tell_so_nothing_changes(self):
        self.assertEqual(exam_board_result(stored(**{**STPM_FINAL, 'institution': f'{MPM} MATRIKULASI'})), '')

    def test_a_muet_slip_is_not_on_the_owner_list(self):
        self.assertEqual(exam_board_result(stored(**{**STPM_FINAL, 'programme': 'MUET'})), '')

    def test_not_a_dict_is_nothing(self):
        for value in (None, '', [], 'MAJLIS PEPERIKSAAN MALAYSIA'):
            self.assertEqual(exam_board_result(value), '')
            self.assertFalse(wrong_document(value))


class StoredOkIsNotDoneTests(SimpleTestCase):
    """Review r1, finding 1: an older read stored 'ok' that is now red is not taken as done anywhere."""

    def test_the_stored_verdict_reads_wrong_doc_for_a_stamped_exam_board_read_only(self):
        self.assertEqual(stored_verdict('semester_result', new_vf(stored(**STPM_FINAL))), 'wrong_doc')
        self.assertEqual(stored_verdict('semester_result', new_vf(stored(**UNI_YEAR))), 'ok')
        unstamped = {'student_verdict': 'ok', 'fields': {'institution': MPM, 'cgpa': '3.50'}}
        self.assertEqual(stored_verdict('semester_result', unstamped), 'ok')     # no chip moves either
        self.assertEqual(stored_verdict('school_leaving_cert', new_vf(stored(**STPM_FINAL))), 'ok')
        self.assertEqual(stored_verdict('semester_result', new_vf(stored(**STPM_FINAL), 'unreadable')), 'unreadable')
        self.assertEqual(stored_verdict('semester_result', None), '')

    def test_the_request_is_not_accepted(self):
        check = DOC_MATCH_CHECKS['semester_result']
        self.assertEqual(check(SimpleNamespace(vision_fields=new_vf(stored(**STPM_FINAL))), 'semester_result'),
                         'unreadable')
        self.assertIsNone(check(SimpleNamespace(vision_fields=new_vf(stored(**UNI_YEAR))), 'semester_result'))

    def test_the_help_coach_says_wrong_document(self):
        def coach(fields):
            return verdict_for_document(SimpleNamespace(
                doc_type='semester_result', vision_fields=new_vf(fields), vision_name_match='',
                vision_address_match='', storage_path='', vision_text=''))
        self.assertEqual(coach(stored(**STPM_FINAL)), 'wrong_doc')
        self.assertEqual(coach(stored(**UNI_YEAR)), '')


class TitleWithYearTests(SimpleTestCase):
    """Review r2, nit 4: the full title with its exam year after it is still the title."""

    def test_the_title_with_a_trailing_year_is_red_with_a_blank_institution(self):
        for programme in ('SIJIL TINGGI PERSEKOLAHAN MALAYSIA 2024', 'SIJIL TINGGI PERSEKOLAHAN MALAYSIA, 2024.',
                          'SIJIL TINGGI PERSEKOLAHAN MALAYSIA (STPM) 2024',
                          'SIJIL TINGGI PERSEKOLAHAN MALAYSIA 2024 (STPM)', 'MALAYSIA HIGHER SCHOOL CERTIFICATE - 2023'):
            with self.subTest(programme=programme):
                self.assertEqual(exam_board_result(stored(**{**STPM_FINAL, 'institution': '',
                                                             'programme': programme})), 'stpm')
        self.assertEqual(exam_board_result(stored(**{**SPM, 'institution': '',
                                                     'programme': 'SIJIL PELAJARAN MALAYSIA 2022'})), 'spm')

    def test_a_number_that_is_no_year_or_a_longer_name_is_no_title(self):
        for programme in ('SIJIL TINGGI PERSEKOLAHAN MALAYSIA 12345', 'SIJIL TINGGI PERSEKOLAHAN MALAYSIA 2024 SAINS',
                          'SIJIL TINGGI PERSEKOLAHAN MALAYSIA 20245', 'DIPLOMA SIJIL TINGGI PERSEKOLAHAN MALAYSIA 2024'):
            with self.subTest(programme=programme):
                self.assertEqual(exam_board_result(stored(**{**STPM_FINAL, 'institution': '',
                                                             'programme': programme})), '')

    def test_a_university_with_the_title_and_a_year_as_programme_is_not_an_exam_board(self):
        for institution in ('UNIVERSITI MALAYA', 'UNIVERSITI TEST'):
            with self.subTest(institution=institution):
                self.assertEqual(exam_board_result(stored(**{
                    **STPM_FINAL, 'institution': institution,
                    'programme': 'SIJIL TINGGI PERSEKOLAHAN MALAYSIA 2024'})), '')


class StoredVerdictIsPinnedTests(SimpleTestCase):
    def test_stored_verdict_is_a_pin_of_the_semester_reader_model(self):   # review r2, nit 3
        from apps.scholarship import model_registry
        self.assertIn(('apps/scholarship/semester_status.py', 'stored_verdict'),
                      model_registry.MODELS['semester_reader']['pins'])


DOCS = '/api/v1/scholarship/documents/'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class ServedVerdictTests(TestCase):
    """Review r2, finding 1: the document payload serves an older stored-'ok' exam-body read as wrong_doc
    (the web's help coach and "returned" card read it there); a university read is served 'ok'. The
    stored read is never written."""

    @classmethod
    def setUpTestData(cls):
        cls.student = make_student(name=NAME, nric=IC)
        cls.app = make_application('interviewing', student=cls.student)   # a stage the student list serves

    def served(self, serializer, fields, path):
        doc = sem_doc(self.app, new_vf(stored(**fields), 'ok'), path)
        with patch.object(ApplicantDocumentSerializer, 'get_download_url', lambda self, obj: None):
            data = serializer(doc).data
        doc.refresh_from_db()
        self.assertEqual(doc.vision_fields['student_verdict'], 'ok')    # nothing written
        return data['vision_fields']

    def test_the_student_payload(self):
        board = self.served(ApplicantDocumentSerializer, STPM_FINAL, 'sem-board-student')
        self.assertEqual(board['student_verdict'], 'wrong_doc')
        self.assertNotIn('institution', board['fields'])      # the student copy still drops the institution
        self.assertEqual(self.served(ApplicantDocumentSerializer, UNI_YEAR, 'sem-uni-student')['student_verdict'],
                         'ok')

    def test_the_officer_payload(self):
        board = self.served(AdminApplicantDocumentSerializer, STPM_FINAL, 'sem-board-officer')
        self.assertEqual(board['student_verdict'], 'wrong_doc')
        self.assertEqual(board['fields']['institution'], MPM)  # the officer keeps the read
        self.assertEqual(self.served(AdminApplicantDocumentSerializer, UNI_YEAR, 'sem-uni-officer')['student_verdict'],
                         'ok')

    def test_other_verdicts_and_document_types_are_served_as_stored(self):
        unread = sem_doc(self.app, new_vf(stored(**STPM_FINAL), 'unreadable'), 'sem-board-unreadable')
        with patch.object(ApplicantDocumentSerializer, 'get_download_url', lambda self, obj: None):
            self.assertEqual(ApplicantDocumentSerializer(unread).data['vision_fields']['student_verdict'],
                             'unreadable')
            other = create_document(application=self.app, doc_type='school_leaving_cert', storage_path='slc-ok',
                                    content_type='image/jpeg', vision_fields=new_vf(stored(**STPM_FINAL), 'ok'))
            self.assertEqual(ApplicantDocumentSerializer(other).data['vision_fields']['student_verdict'], 'ok')

    def test_a_read_with_no_fields_key_is_served_as_stored(self):
        doc = sem_doc(self.app, {'student_verdict': 'ok'}, 'sem-no-fields')
        with patch.object(ApplicantDocumentSerializer, 'get_download_url', lambda self, obj: None):
            data = ApplicantDocumentSerializer(doc).data
        self.assertEqual(data['vision_fields']['student_verdict'], 'ok')

    def test_the_student_documents_endpoint(self):
        sem_doc(self.app, new_vf(stored(**STPM_FINAL), 'ok'), 'sem-board-api')
        resp = authed_client(self.student.supabase_user_id).get(DOCS)
        self.assertEqual(resp.status_code, 200)
        sem = [d for d in resp.json()['documents'] if d['doc_type'] == 'semester_result']
        self.assertEqual([d['vision_fields']['student_verdict'] for d in sem], ['wrong_doc'])


class SemesterAskStaysTests(TestCase):
    """Review r1, finding 1: the semester ask stays open on an older stored-'ok' exam-board read."""

    def test_an_exam_board_read_stored_ok_does_not_clear_the_ask(self):
        app = _submitted(profile=FORM_SIX, plan=POLY)
        sem_doc(app, new_vf(stored(**STPM_FINAL), 'ok'), 'sem-board-ok')
        self.assertFalse(_has_read_doc(_fresh(app), 'semester_result'))
        self.assertTrue(semester_result_gap(_fresh(app)))

    def test_a_university_read_still_clears_it(self):
        app = _submitted(profile=FORM_SIX, plan=POLY)
        sem_doc(app, new_vf(stored(**UNI_YEAR), 'ok'), 'sem-uni-ok')
        self.assertTrue(_has_read_doc(_fresh(app), 'semester_result'))
        self.assertFalse(semester_result_gap(_fresh(app)))
