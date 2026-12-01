"""Semester method Phase 1: where the semester reader's new shape meets the rest of the read. The
field-extraction branch (`field_extraction._read_semester_result`), the student verdict (`judge`), and the
request check (`resolution_doc_match._academic_doc`). An old read (no `semester_*` keys) must give the same
answers as before.

Gemini is never called: the seam is patched and every test counts its calls. Every value is invented."""
from contextlib import ExitStack
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings

from apps.scholarship import vision
from apps.scholarship.read_errors import EMPTY_ANSWER
from apps.scholarship.resolution_doc_match import DOC_MATCH_CHECKS
from apps.scholarship.tests.factories import create_document, make_application, make_student
from apps.scholarship.tests.test_semester_read import FAKE_IC, Seam, full
from apps.scholarship.vision import schemas
from apps.scholarship.vision.judge import BOOKKEEPING_FIELDS, _any_field_filled, doc_student_verdict
from apps.scholarship.vision.semester_read import SEMESTER_READER_VERSION, guard_fields

V = 'apps.scholarship.vision.'
NAME = 'TEST STUDENT ONE'
_JPEG = b'\xff\xd8\xff\xe0 synthetic jpeg'


def blank(**over):
    """A page-1 answer that read nothing, as Gemini sends one for a white page."""
    answer = {key: 'not_legible' for key in schemas.SEMESTER_STATE_OF.values()}
    answer.update({'semester_doc_kind': 'semester_result', 'semester_capture': 'photo', 'semester_cut_off': 'no',
                   'warnings': []}, **over)
    return answer


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False)
class ReadBranchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.app = make_application(student=make_student(name=NAME, nric=FAKE_IC))

    def read(self, *answers, image=_JPEG, text='SOME TEXT'):
        seam = Seam(*answers)
        doc = create_document(application=self.app, doc_type='semester_result', storage_path='blob',
                              content_type='image/jpeg')
        with ExitStack() as s:
            s.enter_context(mock.patch(V + '_fetch_image_bytes', return_value=image))
            s.enter_context(mock.patch(V + 'ocr_document', return_value={'text': text, 'error': None}))
            s.enter_context(mock.patch(V + '_call_gemini_json', side_effect=seam))
            result = vision.run_field_extraction_for_document(doc, names=[NAME])
        doc.refresh_from_db()
        return result, doc.vision_fields, seam

    def test_a_new_read_stores_the_new_shape_and_its_stamp(self):
        result, stored, seam = self.read(full(name=NAME))
        self.assertEqual(len(seam.calls), 1)
        self.assertEqual(stored['student_verdict'], 'ok')
        self.assertEqual(stored['capture'], 'ai')
        self.assertEqual(stored['semester_reader_version'], SEMESTER_READER_VERSION)
        self.assertEqual(stored['semester_reader_inputs']['calls'][0]['part'], 'page_1')
        self.assertEqual(set(stored['fields']), set(schemas.SEMESTER_SCHEMA['properties']) - {'warnings'})
        self.assertEqual(stored['fields']['semester_institution_state'], 'text')

    def test_an_empty_read_is_a_failed_read_with_its_stamp(self):
        _, stored, seam = self.read(blank())
        self.assertEqual(len(seam.calls), 1)
        self.assertEqual((stored['error'], stored['student_verdict']), (EMPTY_ANSWER, 'unreadable'))
        self.assertEqual(stored['fields'], {})
        self.assertEqual(stored['semester_reader_version'], SEMESTER_READER_VERSION)

    def test_a_wrong_kind_with_no_cgpa_keeps_its_kind_and_is_wrong_doc(self):
        _, stored, _ = self.read(blank(semester_doc_kind='exam_slip'))
        self.assertEqual((stored['error'], stored['student_verdict']), ('', 'wrong_doc'))
        self.assertEqual(stored['fields']['semester_doc_kind'], 'exam_slip')

    def test_a_wrong_kind_with_a_cgpa_is_not_wrong_doc(self):
        _, stored, _ = self.read(full(name=NAME, semester_doc_kind='registration_slip'))
        self.assertEqual(stored['student_verdict'], 'ok')

    def test_a_junk_cgpa_on_a_wrong_kind_is_still_wrong_doc(self):   # review round 1
        for kind, cgpa in (('exam_slip', '-'), ('offer_letter', 'N/A')):
            _, stored, _ = self.read(blank(semester_doc_kind=kind, cgpa=cgpa, semester_cgpa_state='not_printed'))
            self.assertEqual((stored['error'], stored['student_verdict']), ('', 'wrong_doc'), kind)
            self.assertEqual((stored['fields']['cgpa'], stored['fields']['semester_cgpa_state']), ('', 'not_legible'))

    def test_a_junk_cgpa_on_a_semester_result_is_not_wrong_doc(self):
        _, stored, _ = self.read(full(name=NAME, cgpa='-'))
        self.assertEqual(stored['student_verdict'], 'ok')
        self.assertEqual((stored['fields']['cgpa'], stored['fields']['semester_cgpa_state']), ('', 'not_legible'))

    def test_our_outage_is_review_manually_not_the_students_fault(self):
        _, stored, _ = self.read({'_error': 'All AI models failed: test'})
        self.assertEqual(stored['student_verdict'], 'review_manually')
        self.assertTrue(stored['service_error'])

    def test_no_file_to_show_reads_the_text_in_the_old_shape(self):
        text_answer = {k: v for k, v in full(name=NAME).items() if k != '_model'}   # the text read asks no model name
        _, stored, seam = self.read(text_answer, image=None)
        self.assertEqual(len(seam.calls), 1)
        self.assertNotIn('images', seam.calls[0])                  # the text read, as before
        self.assertFalse([k for k in stored['fields'] if k.startswith('semester_')])
        self.assertNotIn('semester_reader_version', stored)
        self.assertEqual(stored['student_verdict'], 'ok')


class VerdictTests(SimpleTestCase):
    def verdict(self, fields):
        return doc_student_verdict('semester_result', fields, names=[NAME])

    def test_every_semester_key_is_bookkeeping(self):
        keys = {k for schema in (schemas.SEMESTER_SCHEMA, schemas.SEMESTER_LATER_SCHEMA)
                for k in schema['properties'] if k.startswith('semester_')}
        self.assertEqual(keys - BOOKKEEPING_FIELDS, set())
        self.assertEqual(len(keys), 10)

    def test_a_semester_key_alone_never_makes_an_empty_read_count_as_read(self):
        fields = guard_fields(blank(semester_cgpa_label='CGPA', semester_cgpa_term='SEM 1'))
        fields.update(semester_cgpa_label='CGPA', semester_cgpa_term='SEM 1')   # even past the guard
        self.assertFalse(_any_field_filled(fields))
        self.assertTrue(_any_field_filled({**fields, 'cgpa': '3.00'}))

    def test_wrong_kind_and_cgpa(self):
        self.assertEqual(self.verdict({'name': NAME, 'cgpa': '3.10', 'semester_doc_kind': 'exam_slip'}), 'ok')
        self.assertEqual(self.verdict({'name': NAME, 'cgpa': '', 'semester_doc_kind': 'exam_slip'}), 'wrong_doc')
        self.assertEqual(self.verdict({'name': NAME, 'cgpa': '', 'semester_doc_kind': 'semester_result'}), 'ok')

    def test_an_old_read_gives_the_same_answer(self):
        self.assertEqual(self.verdict({'name': NAME, 'nric': FAKE_IC, 'cgpa': '3.50'}), 'ok')
        self.assertEqual(self.verdict({'name': NAME, 'nric': '', 'cgpa': ''}), 'ok')
        self.assertEqual(self.verdict({'name': 'ANOTHER PERSON ENTIRELY', 'cgpa': '3.50'}), 'name_mismatch')
        self.assertEqual(self.verdict({'name': '', 'cgpa': ''}), 'wrong_doc')

    def test_other_types_ignore_the_semester_kind(self):
        fields = {'name': '', 'semester_doc_kind': 'exam_slip'}
        self.assertEqual(doc_student_verdict('school_leaving_cert', fields, names=[NAME]), 'wrong_doc')
        fields = {'name': NAME, 'semester_doc_kind': 'exam_slip'}
        self.assertEqual(doc_student_verdict('school_leaving_cert', fields, names=[NAME]), 'ok')


class RequestCheckTests(SimpleTestCase):
    def check(self, doc_type, verdict):
        doc = SimpleNamespace(vision_fields={'student_verdict': verdict} if verdict is not None else {})
        return DOC_MATCH_CHECKS[doc_type](doc, doc_type)

    def test_a_semester_result_read_as_unreadable_is_held(self):
        self.assertEqual(self.check('semester_result', 'unreadable'), 'unreadable')

    def test_the_school_leaving_certificate_does_not_move(self):
        self.assertIsNone(self.check('school_leaving_cert', 'unreadable'))
        self.assertEqual(self.check('school_leaving_cert', 'wrong_doc'), 'unreadable')
        self.assertEqual(self.check('school_leaving_cert', 'review_manually'), 'pending')
        self.assertIsNone(self.check('school_leaving_cert', 'ok'))

    def test_the_rest_of_the_semester_rule_is_unchanged(self):
        self.assertEqual(self.check('semester_result', 'wrong_doc'), 'unreadable')
        self.assertEqual(self.check('semester_result', 'review_manually'), 'pending')
        self.assertEqual(self.check('semester_result', None), 'pending')
        self.assertIsNone(self.check('semester_result', 'ok'))
        self.assertIsNone(self.check('semester_result', 'name_mismatch'))
