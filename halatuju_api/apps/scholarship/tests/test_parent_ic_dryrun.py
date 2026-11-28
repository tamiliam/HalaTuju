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


class TheRecords(SimpleTestCase):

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
