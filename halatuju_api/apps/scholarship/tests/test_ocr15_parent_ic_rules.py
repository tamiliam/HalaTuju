"""OCR-15 phase 2 (part A): the free checks on a parent's MyKad read (``vision.parent_ic_checks``).

Each check can only REFUSE (send the card to the AI second opinion, today's path). Every number and
name here is made up. The wiring through ``run_vision_for_document`` is in
``test_ocr15_parent_ic_rules_wiring.py``."""
from datetime import date

from django.test import SimpleTestCase

from apps.scholarship.vision import parent_ic_checks as pc

TODAY = date(2026, 11, 29)
STUDENT = '070315-10-1235'              # born 15 Mar 2007
FATHER = '750620-08-5671'               # born 20 Jun 1975, odd: male
MOTHER = '780402-14-5682'               # born 2 Apr 1978, even: female
FATHER_NAME = 'KUMARAN A/L RAJU'
MOTHER_NAME = 'SARASWATHY A/P MUTHU'


def fail(nric=FATHER, name=FATHER_NAME, text=None, *, student=STUDENT, member='father',
         refs=('Kumaran A/L Raju',)):
    return pc.parent_ic_failure(nric, name, text, student_nric=student, member=member,
                                reference_names=list(refs), today=TODAY)


class AGoodReadStands(SimpleTestCase):

    def test_father_passes_every_check(self):
        self.assertEqual(fail(), '')

    def test_mother_passes_every_check(self):
        self.assertEqual(fail(MOTHER, MOTHER_NAME, member='mother', refs=['Saraswathy A/P Muthu']), '')

    def test_a_number_printed_twice_on_one_card_is_one_number(self):
        text = f'KAD PENGENALAN\n{FATHER}\n{FATHER_NAME}\n{FATHER.replace("-", "")}\n'
        self.assertEqual(fail(text=text), '')

    def test_a_chinese_name_without_a_marker_skips_only_the_marker_sex_check(self):
        self.assertEqual(fail(name='TAN AH KOW', refs=['Tan Ah Kow']), '')

    def test_a_reference_shorter_than_the_card_passes(self):
        self.assertEqual(fail(refs=['Kumaran']), '')


class TheNumberChecks(SimpleTestCase):

    def test_no_number(self):
        self.assertEqual(fail(nric=''), 'no_number')

    def test_eleven_digits(self):
        self.assertEqual(fail(nric='750620-08-567'), 'bad_digits')

    def test_thirteen_digits(self):
        self.assertEqual(fail(nric='750620-08-56711'), 'bad_digits')

    def test_ocr_noise_letters_in_the_digits_are_never_read_as_digits(self):
        for noisy in ('75O620-08-5671', '750620-O8-5671', '7506I0-08-5671', '750620-08-S671'):
            self.assertEqual(fail(nric=noisy), 'bad_digits', noisy)

    def test_a_valid_looking_number_with_a_bad_month(self):
        self.assertEqual(fail(nric='751320-08-5671'), 'bad_date')

    def test_a_valid_looking_number_with_a_bad_day(self):
        self.assertEqual(fail(nric='750631-08-5671'), 'bad_date')

    def test_29_february_only_in_a_leap_year(self):
        self.assertEqual(fail(nric='760229-08-5671'), '')            # 1976 is a leap year
        self.assertEqual(fail(nric='770229-08-5671'), 'bad_date')    # neither 1977 nor 2077

    def test_place_codes_the_jpn_never_issues(self):
        for code in ('00', '17', '20', '69', '70', '73', '80', '81', '94', '97'):
            self.assertEqual(fail(nric=f'750620-{code}-5671'), 'bad_place', code)

    def test_place_codes_the_jpn_issues(self):
        for code in ('01', '16', '21', '59', '60', '71', '75', '82', '93', '98', '99'):
            self.assertEqual(fail(nric=f'750620-{code}-5671'), '', code)

    def test_two_different_numbers_on_the_card_text(self):
        text = f'{FATHER}\n{FATHER_NAME}\n{MOTHER}\n'
        self.assertEqual(fail(text=text), 'several_numbers')

    def test_the_students_own_card_in_the_parent_slot(self):
        self.assertEqual(fail(nric=STUDENT, name='ARUN A/L KUMARAN'), 'same_as_student')

    def test_the_students_number_without_hyphens_is_still_the_same(self):
        self.assertEqual(fail(nric='070315101235'), 'same_as_student')


class TheAgeCheck(SimpleTestCase):

    def test_no_student_number_cannot_run(self):
        self.assertEqual(fail(student=''), 'no_student_date')

    def test_a_student_number_with_a_bad_date_cannot_run(self):
        self.assertEqual(fail(student='071315-10-1235'), 'no_student_date')

    def test_a_parent_born_less_than_15_years_before_the_student(self):
        self.assertEqual(fail(nric='920620-08-5671'), 'parent_age')    # 14 years

    def test_exactly_15_years_passes_and_a_day_short_fails(self):
        self.assertEqual(fail(nric='920315-08-5671'), '')              # 15 years to the day
        self.assertEqual(fail(nric='920316-08-5671'), 'parent_age')

    def test_a_siblings_card_with_the_same_marker_is_too_young(self):
        self.assertEqual(fail(nric='040105-10-1233', name='VIJAY A/L KUMARAN',
                              refs=['Vijay A/L Kumaran'], member='brother'), 'parent_age')

    def test_a_card_born_after_the_student(self):
        self.assertEqual(fail(nric='100101-10-1231'), 'parent_age')

    def test_more_than_75_years_older_fails(self):
        self.assertEqual(fail(nric='300101-10-1231'), 'parent_age')   # 1930: 77 years; 2030: future

    def test_a_student_born_in_the_1990s_reads_the_right_century(self):
        self.assertEqual(fail(student='990101-10-1235', nric='700101-10-1231'), '')


class TheSexChecks(SimpleTestCase):

    def test_a_male_marker_with_an_even_last_digit(self):
        self.assertEqual(fail(nric='750620-08-5672', member=''), 'sex_vs_marker')

    def test_a_female_marker_with_an_odd_last_digit(self):
        self.assertEqual(fail(nric='780402-14-5681', name=MOTHER_NAME, member='',
                              refs=['Saraswathy A/P Muthu']), 'sex_vs_marker')

    def test_bin_and_binti(self):
        self.assertEqual(fail(nric='750620-08-5672', name='AHMAD BIN ALI', member='',
                              refs=['Ahmad bin Ali']), 'sex_vs_marker')
        self.assertEqual(fail(nric='750620-08-5671', name='AISYAH BINTI ALI', member='',
                              refs=['Aisyah binti Ali']), 'sex_vs_marker')

    def test_a_slash_less_trailing_marker_is_read(self):
        self.assertEqual(pc.marker_sex('KUMARAN AL'), 'M')
        self.assertEqual(pc.marker_sex('SARASWATHY AP'), 'F')

    def test_a_father_tag_with_an_even_number(self):
        self.assertEqual(fail(nric='750620-08-5672', name='TAN AH KOW', refs=['Tan Ah Kow']),
                         'sex_vs_member')

    def test_a_mother_tag_with_an_odd_number(self):
        self.assertEqual(fail(nric='780402-14-5681', name='LIM MEI LING', member='mother',
                              refs=['Lim Mei Ling']), 'sex_vs_member')

    def test_a_guardian_has_no_expected_sex(self):
        self.assertEqual(fail(name='TAN AH KOW', member='guardian', refs=['Tan Ah Kow']), '')


class TheNameChecks(SimpleTestCase):

    def test_no_name(self):
        self.assertEqual(fail(name=''), 'no_name')

    def test_no_reference_name_cannot_run(self):
        self.assertEqual(fail(refs=[]), 'no_reference')
        self.assertEqual(fail(refs=['', '  ']), 'no_reference')

    def test_a_different_family_with_the_same_common_marker(self):
        self.assertEqual(fail(name='SUBRAMANIAM A/L VELU'), 'name_mismatch')

    def test_an_ocr_slip_in_the_name_goes_to_the_ai(self):
        self.assertEqual(fail(name='KUMARAN A/L RAJV'), 'name_mismatch')

    def test_a_read_that_lost_a_name_line_goes_to_the_ai(self):
        self.assertEqual(fail(name='KUMARAN A/L'), 'name_short')

    def test_any_agreeing_reference_is_enough_but_a_short_read_against_one_refuses(self):
        self.assertEqual(fail(refs=['Somebody Else', 'Kumaran A/L Raju']), '')
        self.assertEqual(fail(name='KUMARAN', refs=['Kumaran', 'Kumaran A/L Raju']), 'name_short')


class Helpers(SimpleTestCase):

    def test_birth_dates_both_centuries(self):
        self.assertEqual(pc.birth_dates('050101101231'), [date(1905, 1, 1), date(2005, 1, 1)])

    def test_a_check_fault_is_never_a_pass(self):
        self.assertEqual(pc.parent_ic_failure(FATHER, FATHER_NAME, None, student_nric=STUDENT,
                                              member='father', reference_names=[object()],
                                              today=TODAY), 'error')
