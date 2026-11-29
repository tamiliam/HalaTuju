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
         refs=('Kumaran A/L Raju',), corr=None, veto=()):
    """``corr`` None: a separate document carries the read's own number (so the other checks are
    what is tested); pass a list for the corroboration cases."""
    corr = [nric] if corr is None else corr
    return pc.parent_ic_failure(nric, name, text, student_nric=student, member=member,
                                reference_names=list(refs), corroborating_numbers=corr,
                                veto_numbers=list(veto), today=TODAY)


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


class TheNumberMustBeCorroborated(SimpleTestCase):
    """1.1.0 (the 29 Nov census: one accepted card had one misread birth-year digit). Each misread
    below passes every other check; only a separate document's number can catch it."""

    #: one digit wrong in each part; every one is still a real date, a valid place code, inside the
    #: age window and odd (male), so the part A checks alone accepted it.
    MISREADS = {'YY': '760620-08-5671', 'MM': '750720-08-5671', 'place': '750620-09-5671',
                'last4': '750620-08-5673'}

    def test_each_misread_passes_the_other_checks(self):
        for part, wrong in self.MISREADS.items():
            self.assertEqual(fail(nric=wrong, corr=[wrong]), '', part)

    def test_each_misread_without_a_source_goes_to_the_ai(self):
        for part, wrong in self.MISREADS.items():
            self.assertEqual(fail(nric=wrong, corr=[]), 'no_corroboration', part)

    def test_each_misread_against_the_true_number_on_a_source_goes_to_the_ai(self):
        for part, wrong in self.MISREADS.items():
            self.assertEqual(fail(nric=wrong, corr=[FATHER]), 'corroboration_mismatch', part)

    def test_the_right_read_with_a_source_stands_without_the_ai(self):
        self.assertEqual(fail(corr=[FATHER]), '')
        self.assertEqual(fail(corr=['750620085671']), '')            # hyphens are not digits

    def test_the_right_read_without_a_source_goes_to_the_ai(self):
        self.assertEqual(fail(corr=[]), 'no_corroboration')
        self.assertEqual(fail(corr=['', '  ']), 'no_corroboration')

    def test_a_partial_source_number_is_not_evidence(self):
        self.assertEqual(fail(corr=['750620-08-567']), 'no_corroboration')
        self.assertEqual(fail(corr=['750620-08-567', FATHER]), '')

    def test_two_sources_that_disagree_go_to_the_ai(self):
        self.assertEqual(fail(corr=[FATHER, '760620-08-5671']), 'corroboration_mismatch')
        self.assertEqual(fail(corr=['760620-08-5671', FATHER]), 'corroboration_mismatch')

    def test_two_sources_that_agree_with_the_read_stand(self):
        self.assertEqual(fail(corr=[FATHER, '750620085671']), '')

    def test_another_members_number_never_corroborates(self):
        self.assertEqual(fail(corr=[MOTHER]), 'corroboration_mismatch')

    def test_no_near_match(self):
        self.assertEqual(pc.corroboration_failure(FATHER, ['750620-08-5670']),
                         'corroboration_mismatch')

    def test_no_read_number_cannot_be_corroborated(self):
        self.assertEqual(pc.corroboration_failure('', [FATHER]), 'no_corroboration')

    def test_the_card_face_markers_are_the_payslip_scorers_own(self):
        """1.2.0: the words that mark a MyKad photo filed as a proof are the ones the salary slip
        scorer already rejects a card photo by (never 'KAD PENGENALAN' or 'MYKAD': payslip labels)."""
        from apps.scholarship.genuineness import salary_doc
        self.assertEqual(list(pc.CARD_FACE_MARKERS), list(salary_doc._MYKAD))
        self.assertEqual(pc.PARENT_IC_RULES_VERSION, '1.2.2')   # 1.2.2: punctuation-only kept text = none

    def test_a_slip_or_epf_must_have_kept_text(self):
        """1.2.1: only the income proofs need kept text; a BC or STR type check rejects a MyKad."""
        self.assertEqual(pc.KEPT_TEXT_REQUIRED, frozenset({'salary_slip', 'epf'}))
        for doc_type, want in (('salary_slip', True), ('epf', True), ('birth_certificate', False),
                               ('str', False), ('', False), (None, False)):
            with self.subTest(doc_type=doc_type):
                self.assertIs(pc.needs_kept_text(doc_type), want)

    def test_text_like_the_same_page_or_a_card_face(self):
        """1.2.0: folded equality with the card's text, or a face word as a whole word only."""
        m = pc.CARD_FACE_MARKERS
        self.assertTrue(pc.text_like('Kad  pengenalan, 750620', same_as='KAD PENGENALAN 750620'))
        self.assertTrue(pc.text_like('SLIP GAJI\nWarganegara\n', markers=m))
        self.assertFalse(pc.text_like('KEWARGANEGARAAN MALAYSIA', markers=m))
        self.assertFalse(pc.text_like('', same_as=''))
        self.assertFalse(pc.text_like('SLIP GAJI', same_as='', markers=()))

    def test_a_veto_number_can_only_refuse(self):
        """1.2.1: a slip or EPF dropped for no kept text: one that differs refuses, even beside an
        agreeing source; one that agrees never corroborates alone; a partial one is no evidence."""
        other = '760620-08-5671'
        self.assertEqual(fail(corr=[FATHER], veto=[other]), 'corroboration_mismatch')
        self.assertEqual(fail(corr=[], veto=[other]), 'corroboration_mismatch')
        self.assertEqual(fail(corr=[], veto=[FATHER]), 'no_corroboration')
        self.assertEqual(fail(corr=[FATHER], veto=[FATHER]), '')
        self.assertEqual(fail(corr=[FATHER], veto=['760620-08-567']), '')
        self.assertEqual(pc.corroboration_failure(FATHER, [FATHER]), '')

    def test_the_corroboration_is_required_by_every_caller(self):
        for missing in ('corroborating_numbers', 'veto_numbers'):
            kw = {'corroborating_numbers': [FATHER], 'veto_numbers': []}
            del kw[missing]
            with self.subTest(missing=missing), self.assertRaises(TypeError):
                pc.parent_ic_failure(FATHER, FATHER_NAME, None, student_nric=STUDENT, member='father',
                                     reference_names=['Kumaran A/L Raju'], today=TODAY, **kw)


class Helpers(SimpleTestCase):

    def test_birth_dates_both_centuries(self):
        self.assertEqual(pc.birth_dates('050101101231'), [date(1905, 1, 1), date(2005, 1, 1)])

    def test_a_check_fault_is_never_a_pass(self):
        self.assertEqual(pc.parent_ic_failure(FATHER, FATHER_NAME, None, student_nric=STUDENT,
                                              member='father', reference_names=[object()],
                                              corroborating_numbers=[FATHER], veto_numbers=[],
                                              today=TODAY), 'error')

    def test_a_fault_in_the_sources_is_never_a_pass(self):
        self.assertEqual(pc.parent_ic_failure(FATHER, FATHER_NAME, None, student_nric=STUDENT,
                                              member='father', reference_names=['Kumaran A/L Raju'],
                                              corroborating_numbers=object(), veto_numbers=[],
                                              today=TODAY), 'error')
        self.assertEqual(pc.parent_ic_failure(FATHER, FATHER_NAME, None, student_nric=STUDENT,
                                              member='father', reference_names=['Kumaran A/L Raju'],
                                              corroborating_numbers=[FATHER], veto_numbers=object(),
                                              today=TODAY), 'error')
