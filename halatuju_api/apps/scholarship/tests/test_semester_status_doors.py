"""Semester method Phase 2a: the doors a semester read passes through, with the new statuses in place.

- the serializer serves the new keys on a semester-reader read, and the old five on an old read;
- ``reread_academic_ocr`` never picks up a semester result, new shape or old (``_NOT_READ`` unchanged);
- choice 5a: a wrong document (``wrong_doc``) does NOT clear the "semester result missing" ask
  (``occupation._has_read_doc`` -> ``epf_evidence.semester_result_gap`` -> ``check2_queries``); a good read does;
- ``promotion._slip_completeness`` still counts the name, IC and CGPA values, not their states.

Every value is invented. No AI call, no live database."""
import json
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.income_engine import semester_result_gap
from apps.scholarship.income_engine.occupation import _has_read_doc
from apps.scholarship.management.commands.reread_academic_ocr import _NOT_READ, _acad_reread_kind
from apps.scholarship.models import ResolutionItem
from apps.scholarship.promotion import _slip_completeness
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
from apps.scholarship.tests.factories import create_document, make_application, make_student
from apps.scholarship.tests.test_semester_read import FAKE_IC
from apps.scholarship.tests.test_semester_status import (NAME, NEW_KEYS, OLD_KEYS, STUDENT_KEYS, multi_page_vf,
                                                         new_vf, stored)
from apps.scholarship.tests.test_third_route_higher_owed import FORM_SIX, _submitted
from apps.scholarship.tests.test_third_route_s4 import POLY, _fresh
from apps.scholarship.vision.judge import doc_student_verdict

WRONG = stored(semester_doc_kind='exam_slip', cgpa='', semester_cgpa_state='not_printed')
OLD = {'student_verdict': 'ok', 'error': '', 'fields': {'name': NAME, 'nric': FAKE_IC, 'cgpa': '3.20'}}


def sem_doc(app, vf, path):
    return create_document(application=app, doc_type='semester_result', storage_path=path,
                           content_type='image/jpeg', vision_fields=vf)


class SerializerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.app = make_application(student=make_student(name=NAME, nric=FAKE_IC))

    def served(self, vf, path, serializer=ApplicantDocumentSerializer):
        return serializer().get_semester_check(sem_doc(self.app, vf, path))

    def test_a_new_read_serves_the_new_keys_to_the_officer(self):
        c = self.served(new_vf(stored(nric='', semester_nric_state='not_printed', institution='UMT')), 'sem-new',
                        AdminApplicantDocumentSerializer)
        self.assertEqual(set(c), NEW_KEYS)
        self.assertEqual((c['nric_status'], c['institution_status'], c['kind_status'], c['cgpa_status']),
                         ('not_printed', 'shown', 'match', 'read'))

    def test_the_student_is_not_served_the_institution(self):
        c = self.served(new_vf(stored(nric='', semester_nric_state='not_printed', institution='UMT')), 'sem-stu')
        self.assertEqual(set(c), STUDENT_KEYS)
        self.assertEqual(STUDENT_KEYS, OLD_KEYS | {'kind_status', 'cgpa_status'})
        self.assertEqual((c['nric_status'], c['kind_status'], c['cgpa_status']), ('not_printed', 'match', 'read'))

    def test_a_multi_page_transcript_serves_check_latest_and_the_term_to_the_officer_only(self):   # review r4
        vf = multi_page_vf(stored(semester_doc_kind='transcript', semester_cgpa_term='TEST TERM ONE'), 3)
        officer = self.served(vf, 'sem-many-o', AdminApplicantDocumentSerializer)
        self.assertEqual((officer['cgpa'], officer['cgpa_status'], officer['cgpa_term']),
                         ('3.50', 'check_latest', 'TEST TERM ONE'))
        student = self.served(vf, 'sem-many-s')
        self.assertEqual(set(student), STUDENT_KEYS)                    # today's shape: no term, no new ask
        self.assertEqual((student['cgpa'], student['cgpa_status']), ('3.50', 'read'))
        doc = sem_doc(self.app, vf, 'sem-many-json')
        with patch.object(ApplicantDocumentSerializer, 'get_download_url', lambda self, obj: None):
            served = ApplicantDocumentSerializer(doc).data
        self.assertNotIn('check_latest', json.dumps(served, default=str))

    def test_the_read_institution_text_is_nowhere_in_the_student_document(self):
        doc = sem_doc(self.app, new_vf(stored(institution='ZZ TEST COLLEGE')), 'sem-zz')
        with patch.object(ApplicantDocumentSerializer, 'get_download_url', lambda self, obj: None):
            student = json.dumps(ApplicantDocumentSerializer(doc).data, default=str)
            officer = json.dumps(AdminApplicantDocumentSerializer(doc).data, default=str)
        self.assertNotIn('ZZ TEST COLLEGE', student)
        self.assertIn('ZZ TEST COLLEGE', officer)

    def test_the_cgpa_term_and_the_page_stamp_are_nowhere_in_the_student_document(self):   # review r6
        vf = multi_page_vf(stored(semester_doc_kind='transcript', semester_cgpa_term='ZZ TEST TERM NINE'), 3)
        doc = sem_doc(self.app, vf, 'sem-term-zz')
        with patch.object(ApplicantDocumentSerializer, 'get_download_url', lambda self, obj: None):
            student = ApplicantDocumentSerializer(doc).data
            officer = AdminApplicantDocumentSerializer(doc).data
        self.assertNotIn('ZZ TEST TERM NINE', json.dumps(student, default=str))
        self.assertNotIn('semester_reader_inputs', student['vision_fields'])     # the whole stamp is the officer's
        self.assertNotIn('semester_cgpa_term', student['vision_fields']['fields'])
        # The officer door still serves the term and the stamp (the cockpit needs them).
        self.assertIn('ZZ TEST TERM NINE', json.dumps(officer, default=str))
        self.assertEqual(officer['vision_fields']['fields']['semester_cgpa_term'], 'ZZ TEST TERM NINE')
        self.assertEqual(officer['vision_fields']['semester_reader_inputs']['cgpa_from'], 'page_1')
        self.assertEqual(officer['vision_fields']['semester_reader_inputs']['pages_in_file'], 3)
        self.assertEqual(officer['vision_fields']['semester_reader_inputs']['pages'], 3)
        self.assertIn('calls', officer['vision_fields']['semester_reader_inputs'])
        doc.refresh_from_db()                                 # serve-time only: the stored row is untouched
        self.assertEqual(doc.vision_fields['fields']['semester_cgpa_term'], 'ZZ TEST TERM NINE')
        self.assertEqual(doc.vision_fields['semester_reader_inputs']['cgpa_from'], 'page_1')

    def test_the_higher_results_page_stamp_is_the_officers_only(self):
        doc = sem_doc(self.app, {**new_vf(stored()), 'higher_pages_read': {'cgpa_from': 'page_2'}}, 'higher-stamp')
        with patch.object(ApplicantDocumentSerializer, 'get_download_url', lambda self, obj: None):
            student, officer = ApplicantDocumentSerializer(doc).data, AdminApplicantDocumentSerializer(doc).data
        self.assertNotIn('higher_pages_read', student['vision_fields'])
        self.assertEqual(officer['vision_fields']['higher_pages_read'], {'cgpa_from': 'page_2'})

    def test_one_semester_result_with_a_note_goes_through_both_doors(self):   # merge check: r6 + TD-861
        vf = new_vf(stored(institution='ZZ TEST COLLEGE'))
        vf['warnings'] = ['candidate_nric is missing']
        doc = sem_doc(self.app, vf, 'sem-both-doors')
        with patch.object(ApplicantDocumentSerializer, 'get_download_url', lambda self, obj: None):
            student = ApplicantDocumentSerializer(doc).data
            officer = AdminApplicantDocumentSerializer(doc).data
        # The student door: the officer-only read is gone, and so is the note (TD-848: no free text).
        self.assertNotIn('institution', student['vision_fields']['fields'])
        self.assertNotIn('warnings', student['vision_fields'])
        # The officer door: the read stays, and the note is in plain words.
        self.assertEqual(officer['vision_fields']['fields']['institution'], 'ZZ TEST COLLEGE')
        self.assertEqual(officer['vision_fields']['warnings'], ['IC number is missing'])
        doc.refresh_from_db()                                 # serve-time only: the stored row is untouched
        self.assertEqual(doc.vision_fields['warnings'], ['candidate_nric is missing'])

    def test_an_old_read_serves_the_same_five_to_both_doors(self):
        for ser in (ApplicantDocumentSerializer, AdminApplicantDocumentSerializer):
            self.assertEqual(set(self.served(OLD, f'sem-old-{ser.__name__}', ser)), OLD_KEYS)

    def test_an_old_read_serves_the_old_five(self):
        c = self.served(OLD, 'sem-old')
        self.assertEqual(c, {'name': NAME, 'nric': FAKE_IC, 'cgpa': '3.20', 'name_status': 'match',
                             'nric_status': 'match'})
        self.assertEqual(set(c), OLD_KEYS)


class RereadTests(SimpleTestCase):
    """Decision: ``_NOT_READ`` stays as it is. The command reads only the results slip and the higher
    results, so a semester result (a ``wrong_doc`` new read included) never reaches it."""

    def kind(self, vf):
        return _acad_reread_kind(SimpleNamespace(doc_type='semester_result', vision_fields=vf, application=None))

    def test_not_read_is_unchanged(self):
        self.assertEqual(_NOT_READ, ('', 'review_manually', 'unreadable', 'wrong_doc'))

    def test_no_semester_read_is_picked_up(self):
        for vf in (new_vf(stored()), new_vf(WRONG, verdict='wrong_doc'), new_vf({}, verdict='unreadable'), OLD):
            with self.subTest(vf['student_verdict']):
                self.assertIsNone(self.kind(vf))


class SemesterAskTests(TestCase):
    """Choice 5a, pinned: a wrong document is stored ``wrong_doc`` and the ask stays (or comes back)."""

    def asked(self, app):
        return ResolutionItem.objects.filter(application=app, source='check2', code='semester_result_missing',
                                             status='open').exists()

    def test_the_wrong_document_is_judged_wrong_doc(self):
        self.assertEqual(doc_student_verdict('semester_result', WRONG, names=[NAME]), 'wrong_doc')

    def test_a_wrong_document_does_not_clear_the_ask(self):
        app = _submitted(profile=FORM_SIX, plan=POLY)
        sem_doc(app, new_vf(WRONG, verdict='wrong_doc'), 'sem-wrong')
        self.assertFalse(_has_read_doc(_fresh(app), 'semester_result'))
        self.assertTrue(semester_result_gap(_fresh(app)))
        sync_check2_queries(_fresh(app))
        self.assertTrue(self.asked(app))

    def test_a_good_new_read_still_clears_it(self):
        app = _submitted(profile=FORM_SIX, plan=POLY)
        sem_doc(app, new_vf(stored(name='PRIYA')), 'sem-good')
        self.assertTrue(_has_read_doc(_fresh(app), 'semester_result'))
        self.assertFalse(semester_result_gap(_fresh(app)))
        sync_check2_queries(_fresh(app))
        self.assertFalse(self.asked(app))

    def test_a_grey_ic_read_clears_it(self):   # UMPSA / UMT: nothing asked
        app = _submitted(profile=FORM_SIX, plan=POLY)
        sem_doc(app, new_vf(stored(name='PRIYA', nric='', semester_nric_state='not_printed', institution='UMT')),
                'sem-umt')
        self.assertFalse(semester_result_gap(_fresh(app)))


class CompletenessTests(SimpleTestCase):
    """``_slip_completeness`` counts values, never states: unchanged by the new keys."""

    def count(self, vf):
        profile = SimpleNamespace(name=NAME, nric=FAKE_IC)
        return _slip_completeness(SimpleNamespace(doc_type='semester_result', vision_fields=vf,
                                                  application=SimpleNamespace(profile=profile)))

    def test_counts(self):
        self.assertEqual(self.count(new_vf(stored())), (3,))
        self.assertEqual(self.count(new_vf(stored(nric='', semester_nric_state='not_printed', institution='UMT'))),
                         (2,))
        self.assertEqual(self.count(new_vf(WRONG, verdict='wrong_doc')), (2,))
        self.assertEqual(self.count(OLD), (3,))
