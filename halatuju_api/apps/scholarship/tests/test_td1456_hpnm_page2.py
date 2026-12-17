"""TD-1456: a two-page Malay-layout diploma transcript ("TRANSKRIP AKADEMIK (PROVISIONAL)"). Each semester ends
with PNM (that semester's figure) and HPNM (Himpunan Purata Nilaian Mata, the cumulative one). The last graded
semester's totals spill onto the top of page 2; the final semester is industrial training with no grades. Page 1
prints only the student's name, no IC and no institution. The CGPA (HPNM 3.41) must be read from page 2; the
semester PNM 3.62 never is. The applicant's VERIFIED profile IC may stand in for page 1's missing IC, and for
nothing else. Every name, number and figure is invented; Gemini is never called."""
from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.scholarship.higher_results import HINT
from apps.scholarship.tests.test_higher_pages import HPNM, OTHER, STUDENT, named, page, read
from apps.scholarship.vision import higher_pages as hp

MY_IC, OTHER_IC = '000000-00-0001', '000000-00-0002'
VERIFIED = SimpleNamespace(nric=MY_IC, nric_verified=True)


def transcript(**over):
    """Page 1 (name only, semesters 1 to 4) and page 2 (semester 5's totals at the top, then industrial training)."""
    first = named(1, '3.30', semester='SEMESTER 4', title='TRANSKRIP AKADEMIK (PROVISIONAL)')
    second = page(2, '3.41', semester='SEMESTER 5', **over)
    return [first, second]


class TheInstructionsNameHpnm(SimpleTestCase):
    def test_hpnm_is_the_cgpa_and_a_bare_pnm_never_is(self):
        flat = ' '.join(HINT.split())
        for words in ('HPNM', 'HIMPUNAN PURATA NILAIAN MATA', 'PNM / PURATA NILAIAN MATA without "HIMPUNAN"',
                      "one semester's figure, never the CGPA", 'take the LATEST semester that prints one'):
            self.assertIn(words, flat)


class TheMalayLayout(SimpleTestCase):
    def test_hpnm_at_the_top_of_page_2_is_the_cgpa(self):
        ex, _ = read(transcript(), cgpa='', text='TRANSKRIP AKADEMIK (PROVISIONAL)')
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['cgpa_from']), ('3.41', 'page_2'))
        self.assertEqual(ex['fields']['cgpa_label'], HPNM)
        self.assertEqual(ex[hp.STAMP_KEY]['refused'], [])

    def test_the_semester_pnm_is_never_taken(self):
        ex, _ = read([named(1, '3.30'), page(2, '3.62', label='PURATA NILAIAN MATA')], cgpa='3.30')
        self.assertEqual(ex['fields']['cgpa'], '3.30')
        ex, _ = read([named(1, '3.30'), page(2, '3.62', label='PNM')], cgpa='3.30')
        self.assertEqual(ex['fields']['cgpa'], '3.30')

    def test_the_latest_semester_wins(self):
        ex, _ = read([named(1, '3.30', semester='SEMESTER 4'), page(2, '3.41', semester='SEMESTER 5'),
                      page(3, printed_page='3')], pages=3, cgpa='3.30')
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['cgpa_from']), ('3.41', 'page_2'))


class TheVerifiedProfileIc(SimpleTestCase):
    def test_a_page_2_printing_my_verified_ic_links(self):
        ex, _ = read(transcript(nric=MY_IC), cgpa='', profile=VERIFIED)
        self.assertEqual((ex['fields']['cgpa'], ex[hp.STAMP_KEY]['cgpa_from']), ('3.41', 'page_2'))

    def test_without_a_profile_ic_that_page_is_still_refused(self):
        for profile in (None, SimpleNamespace(nric=MY_IC, nric_verified=False), SimpleNamespace(nric=MY_IC)):
            with self.subTest(profile=profile):
                ex, _ = read(transcript(nric=MY_IC), cgpa='', profile=profile)
                self.assertEqual(ex['fields']['cgpa'], '')
                self.assertEqual(ex[hp.STAMP_KEY]['refused'],
                                 [{'page': 2, 'why': 'nothing_to_compare', 'field': 'nric'}])

    def test_a_page_2_printing_another_ic_is_another_students(self):
        ex, _ = read(transcript(nric=OTHER_IC), cgpa='', profile=VERIFIED)
        self.assertEqual(ex['fields']['cgpa'], '')
        self.assertEqual(ex[hp.STAMP_KEY]['refused'], [{'page': 2, 'why': 'another_student', 'field': 'nric'}])

    def test_page_1s_own_ic_always_wins_over_the_profile(self):
        first = named(1, '3.30', nric=OTHER_IC)
        ex, _ = read([first, page(2, '3.41', nric=MY_IC)], cgpa='3.30', profile=VERIFIED)
        self.assertEqual(ex['fields']['cgpa'], '3.30')
        self.assertEqual(ex[hp.STAMP_KEY]['refused'], [{'page': 2, 'why': 'another_student', 'field': 'nric'}])

    def test_the_ic_vouches_for_nothing_else(self):
        """Institution, programme or student number that page 1 lacks is still refused; so is another name."""
        for over, field in ((dict(institution='POLITEKNIK REKAAN'), 'institution'),
                            (dict(programme='DIPLOMA UJIAN'), 'programme'),
                            (dict(student_no='T0001'), 'student_no')):
            with self.subTest(field):
                ex, _ = read(transcript(nric=MY_IC, **over), cgpa='', profile=VERIFIED)
                self.assertEqual(ex['fields']['cgpa'], '')
                self.assertEqual(ex[hp.STAMP_KEY]['refused'],
                                 [{'page': 2, 'why': 'nothing_to_compare', 'field': field}])
        ex, _ = read(transcript(nric=MY_IC, student_name=OTHER, student_name_state='read'), cgpa='', profile=VERIFIED)
        self.assertEqual(ex[hp.STAMP_KEY]['refused'], [{'page': 2, 'why': 'another_student', 'field': 'student_name'}])

    def test_the_stamp_names_the_field_never_its_value(self):
        ex, _ = read(transcript(nric=OTHER_IC), cgpa='', profile=VERIFIED)
        stamp = str(ex[hp.STAMP_KEY]['refused'])
        for value in (OTHER_IC, MY_IC, '000000000002', STUDENT):
            self.assertNotIn(value, stamp)
