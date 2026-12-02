"""TD-802: a 'close' name read is a reviewer-only hint; the student's payload never carries it.

The switch (`declaration_name.SHOW_CLOSE`) is off in code. These tests turn it on IN THE TEST ONLY, to
prove that the day it is turned on the student still gets the plain word ('mismatch') while the
officer's payload carries 'close'. All names are made up (the case 1048 shape from
test_declaration_name_close).
"""
import json
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import link_display
from apps.scholarship.income_engine import declaration_name
from apps.scholarship.income_engine.declaration_name import CLOSE
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
from apps.scholarship.tests.test_declaration_name_close import TYPED, _Patched, _doc, _ic


def _shown(serializer_cls, seen='declaration', show_close=True):
    extra = [mock.patch.object(link_display, '_member_ic_doc', return_value=_ic()),
             mock.patch.object(link_display, 'ic_second_opinion_deferred', return_value=False),
             mock.patch.object(link_display, '_anchor', return_value=None),
             mock.patch.object(declaration_name, 'SHOW_CLOSE', show_close)]
    with _Patched(extra):
        return serializer_cls().get_income_proof_check(_doc(seen=seen))


class StudentNeverSeesCloseTests(SimpleTestCase):
    def test_switch_on_officer_sees_close_student_sees_mismatch(self):
        officer = _shown(AdminApplicantDocumentSerializer)
        student = _shown(ApplicantDocumentSerializer)
        self.assertEqual(officer['display_name_status'], CLOSE)
        self.assertEqual(student['display_name_status'], 'mismatch')
        self.assertNotIn(CLOSE, student.values())
        self.assertNotIn('"close"', json.dumps(student, default=str))

    def test_only_the_shown_name_word_differs(self):
        officer = _shown(AdminApplicantDocumentSerializer)
        student = _shown(ApplicantDocumentSerializer)
        self.assertEqual({k: v for k, v in officer.items() if k != 'display_name_status'},
                         {k: v for k, v in student.items() if k != 'display_name_status'})
        self.assertEqual(student['name_status'], 'mismatch')      # the decision field never moves

    def test_switch_off_both_audiences_get_the_same_payload(self):
        self.assertEqual(_shown(AdminApplicantDocumentSerializer, show_close=False),
                         _shown(ApplicantDocumentSerializer, show_close=False))

    def test_a_typed_payslip_is_untouched_for_both(self):
        for cls in (AdminApplicantDocumentSerializer, ApplicantDocumentSerializer):
            self.assertEqual(_shown(cls, seen=TYPED)['display_name_status'], 'mismatch')

    def test_the_student_chips_built_from_the_payload_carry_no_close(self):
        from apps.scholarship import doc_chips_student
        student = _shown(ApplicantDocumentSerializer)
        payload = {'doc_type': 'salary_slip', 'income_proof_check': student,
                   'vision_fields': {'authenticity': {'doc_seen': 'declaration'}}}
        chips = doc_chips_student.chips_for(payload)
        self.assertNotIn('close', json.dumps(chips, default=str).lower())

    def test_for_student_passes_other_words_through(self):
        for st in ('match', 'mismatch', 'no_ref', 'not_read', 'unreadable', None):
            self.assertEqual(link_display.for_student({'display_name_status': st, 'x': 1}),
                             {'display_name_status': st, 'x': 1})
        self.assertEqual(link_display.for_student({'display_name_status': CLOSE})['display_name_status'],
                         'mismatch')
