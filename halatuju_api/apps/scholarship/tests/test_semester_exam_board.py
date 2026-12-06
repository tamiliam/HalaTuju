"""TD-NEW-SEM320 (owner, 2026-12-06): in the semester slot only a university semester or year result
counts. A final result from another body (an STPM final, an SPM slip, a Matriculation result) is the
wrong document: red, with the existing "not_semester_result" words, whatever kind the AI gave it and
whatever CGPA it holds (``semester_read.exam_board_result``, SEMESTER_READER_VERSION 1.2.0).

Pure: no database, no AI. Every value is invented; the shapes follow the live reference reads (an STPM
final read as a stage or year result with the exam board as its institution; two university slips read
the same kind with a SEMESTER and a CGPA)."""
from django.test import SimpleTestCase

from apps.scholarship import doc_chips as O
from apps.scholarship.tests.test_semester_read import full
from apps.scholarship.tests.test_semester_status import doc_of, facts, new_vf, student_facts
from apps.scholarship.academic_engine import semester_check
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
#: A university slip as the two reference reads stored it: the same kind, a SEMESTER and a CGPA.
UNI_YEAR = dict(institution='UNIVERSITI TEST', programme='BACHELOR OF TESTING', semester='SEMESTER 2 2024/2025',
                semester_cgpa_label='CGPA', semester_cgpa_term='SEMESTER 2 2024/2025',
                semester_doc_kind='stage_or_year_result')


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
                                  'programme': 'SIJIL TINGGI PERSEKOLAHAN MALAYSIA'}), 'stpm')
        self.assert_red(stored(**{**STPM_FINAL, 'institution': 'MALAYSIAN EXAMINATIONS COUNCIL'}), 'stpm')
        self.assert_red(stored(**{**STPM_FINAL, 'semester': 'STPM 2025'}), 'stpm')

    def test_every_kind_the_ai_may_give_an_stpm_final_is_red(self):
        for kind in ('semester_result', 'stage_or_year_result', 'transcript', 'exam_slip', 'other_document'):
            with self.subTest(kind=kind):
                self.assert_red(stored(**{**STPM_FINAL, 'semester_doc_kind': kind}), 'stpm')

    def test_spm_slip_is_red(self):
        spm = dict(programme='', semester='', cgpa='', semester_cgpa_state='not_printed',
                   semester_doc_kind='stage_or_year_result')
        self.assert_red(stored(institution='LEMBAGA PEPERIKSAAN KEMENTERIAN PENDIDIKAN MALAYSIA', **spm), 'spm')
        self.assert_red(stored(institution='', **{**spm, 'programme': 'SIJIL PELAJARAN MALAYSIA'}), 'spm')
        self.assert_red(stored(institution='', **{**spm, 'semester': 'SPM 2024'}), 'spm')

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

    def test_a_slip_naming_no_exam_body_stays_green(self):
        self.assert_green(stored(**{**UNI_YEAR, 'institution': ''}))
        self.assert_green(stored(**{**UNI_YEAR, 'institution': 'KOLEJ TEST'}))

    def test_pinned_an_stpm_term_slip_stays_as_today(self):
        # Kept (hand-back fork): a Form Six student IS asked for a semester result (epf_evidence legacy arm,
        # "Form 6 runs in semesters"); the hint names an STPM semester slip a semester result.
        for semester in ('PENGGAL 2 2025', 'SEMESTER 1 2025', 'TERM 3'):
            with self.subTest(semester=semester):
                self.assert_green(stored(**{**STPM_FINAL, 'semester': semester}))
        self.assert_green(stored(**{**STPM_FINAL, 'semester_cgpa_term': 'PENGGAL 3'}))

    def test_two_bodies_at_once_cannot_tell_so_nothing_changes(self):
        self.assertEqual(exam_board_result(stored(**{**STPM_FINAL, 'programme': 'PROGRAM MATRIKULASI'})), '')

    def test_a_muet_slip_is_not_on_the_owner_list(self):
        self.assertEqual(exam_board_result(stored(**{**STPM_FINAL, 'programme': 'MUET'})), '')

    def test_not_a_dict_is_nothing(self):
        for value in (None, '', [], 'MAJLIS PEPERIKSAAN MALAYSIA'):
            self.assertEqual(exam_board_result(value), '')
            self.assertFalse(wrong_document(value))
