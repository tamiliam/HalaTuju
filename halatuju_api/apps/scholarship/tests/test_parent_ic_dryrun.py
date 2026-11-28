"""OCR-15 phase 2: the parent IC dry run (``eval/parent_ic_dryrun.py``) on synthetic records only.
Every number and name is made up; the real corpus is never read by a test."""
import json
import os
import tempfile
from datetime import date

from django.test import SimpleTestCase

from apps.scholarship.eval import parent_ic_dryrun as dr

STUDENT = '070315-10-1235'
FATHER = '750620-08-5671'


def _card(nric, name='KUMARAN A/L RAJU'):
    return f'KAD PENGENALAN\n{nric}\n{name}\nNO 1 JALAN MAWAR\n'


class TheScore(SimpleTestCase):

    def _score(self, *recs):
        return dr.score_parent_reads(list(recs), date(2026, 11, 29))['counts']

    def test_a_right_number_is_accepted_and_counted_right(self):
        c = self._score({'text': _card(FATHER), 'stored_nric': FATHER, 'second_nric': FATHER,
                         'stored_name': 'KUMARAN A/L RAJU', 'student_nric': STUDENT})
        self.assertEqual((c['accepted'], c['right_number'], c.get('wrong_number', 0)), (1, 1, 0))
        self.assertEqual(c['name_match'], 1)

    def test_a_free_number_that_differs_from_the_ai_reading_is_wrong(self):
        c = self._score({'text': _card(FATHER), 'stored_nric': FATHER, 'second_nric': '750620-08-5673',
                         'stored_name': '', 'student_nric': STUDENT})
        self.assertEqual(c['wrong_number'], 1)
        self.assertEqual(c['name_stored_blank'], 1)

    def test_the_stored_number_alone_is_never_the_truth(self):
        """Review 1: the stored vision_nric is the free read itself; with no AI reading, not compared."""
        c = self._score({'text': _card(FATHER), 'stored_nric': '750620-08-5673', 'stored_name': '',
                         'student_nric': STUDENT})
        self.assertEqual((c['accepted_no_second_reading'], c.get('right_number', 0),
                          c.get('wrong_number', 0)), (1, 0, 0))

    def test_a_failed_check_goes_to_the_ai(self):
        s = dr.score_parent_reads([{'text': _card(STUDENT), 'stored_nric': STUDENT, 'stored_name': '',
                       'student_nric': STUDENT}], date(2026, 11, 29))
        self.assertEqual(s['counts']['to_ai'], 1)
        self.assertEqual(s['to_ai_by_check'], {'same_as_student': 1})


class TheCorroboration(SimpleTestCase):
    """1.1.0: the dry run replays ``corroboration_failure`` with the corpus's other documents."""

    def _score(self, **rec):
        base = {'text': _card(FATHER), 'stored_nric': FATHER, 'second_nric': FATHER,
                'stored_name': '', 'student_nric': STUDENT}
        return dr.score_parent_reads([{**base, **rec}], date(2026, 11, 29))['counts']

    def test_a_bc_father_number_corroborates_both_bounds(self):
        c = self._score(bc={'father': [FATHER], 'mother': []}, proofs=[])
        self.assertEqual((c['corr_lower_accepted'], c['corr_upper_accepted']), (1, 1))
        self.assertEqual(c['corr_lower_right_number'], 1)

    def test_the_bc_mother_number_never_counts_for_an_odd_card(self):
        c = self._score(bc={'father': [], 'mother': [FATHER]}, proofs=[])
        self.assertEqual(c['corr_lower_no_corroboration'], 1)

    def test_a_matching_proof_counts_only_in_the_upper_bound(self):
        c = self._score(bc={'father': [], 'mother': []}, proofs=['750620085671', '780402145682'])
        self.assertEqual((c['corr_lower_no_corroboration'], c['corr_upper_accepted']), (1, 1))

    def test_a_bc_that_disagrees_goes_to_the_ai(self):
        c = self._score(bc={'father': ['760620-08-5671'], 'mother': []}, proofs=[FATHER])
        self.assertEqual((c['corr_lower_corroboration_mismatch'],
                          c['corr_upper_corroboration_mismatch']), (1, 1))

    def test_a_record_without_other_documents_has_no_source(self):
        c = self._score()
        self.assertEqual(c['corr_upper_no_corroboration'], 1)


class TheRecords(SimpleTestCase):

    def test_records_carry_the_other_documents_numbers(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, 'parent_ic__a7__d70.ocr.txt'), 'w', encoding='utf-8') as fh:
                fh.write(_card(FATHER))
            for key, fields in (('birth_certificate__a7__d72', {'bc_father_nric': FATHER,
                                                                'bc_mother_nric': 'M'}),
                                ('epf__a7__d73', {'nric': 'E'}), ('str__a8__d74', {'recipient_nric': 'S'})):
                with open(os.path.join(d, f'{key}.json'), 'w', encoding='utf-8') as fh:
                    json.dump({'vision_fields': {'fields': fields}}, fh)
            recs = dr.records(d)
        self.assertEqual(recs[0]['bc'], {'father': [FATHER], 'mother': ['M']})
        self.assertEqual(recs[0]['proofs'], ['E'])     # another application's STR is not read

    def test_records_pair_the_parent_card_with_the_students_own_card(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, 'parent_ic__a7__d70.ocr.txt'), 'w', encoding='utf-8') as fh:
                fh.write(_card(FATHER))
            for key, nric in (('parent_ic__a7__d70', FATHER), ('ic__a7__d71', STUDENT)):
                with open(os.path.join(d, f'{key}.json'), 'w', encoding='utf-8') as fh:
                    json.dump({'vision_nric': nric, 'vision_name': 'X',
                               'vision_fields': {'ic_second_reading': {'nric': nric, 'name': 'X'}}}, fh)
            recs = dr.records(d)
        self.assertEqual(len(recs), 1)
        self.assertEqual((recs[0]['student_nric'], recs[0]['stored_nric'], recs[0]['second_nric']),
                         (STUDENT, FATHER, FATHER))
