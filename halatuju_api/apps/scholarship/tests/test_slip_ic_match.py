"""TD-1044 part B: the slip / STPM IC chip colour from a stamped read only (``slip_ic_match``).

One test per lead ruling, plus the guard cases. Fake ICs only (birth dates 000101 / 030303).
"""
from django.test import SimpleTestCase

from apps.scholarship.slip_ic_match import slip_ic_colour, slip_ic_status

HERS = '030303-14-5671'
HERS_DIGITS = '030303145671'
ONE_OFF = '030303-14-5672'        # one digit substituted
TWO_OFF = '030303-14-5682'        # two digits substituted
STRANGER = '000101-14-5682'


def read(nric='', source='parser', stamp='slip_ic 1.0.0'):
    vf = {'fields': {'candidate_name': 'X', 'nric': nric}}
    if stamp is not None:
        vf['slip_ic_reader'] = stamp
    if source is not None:
        vf['slip_ic_source'] = source
    return vf


class RulingOneUnstampedTests(SimpleTestCase):
    """Ruling 1: only a stamped read is trusted; old reads stay grey even with an nric."""

    def test_old_read_with_matching_nric_stays_grey(self):
        self.assertEqual(slip_ic_colour(read(HERS, source=None, stamp=None), HERS), ('grey', 'not_stamped'))

    def test_old_read_with_wrong_nric_stays_grey(self):
        self.assertEqual(slip_ic_colour(read(STRANGER, source=None, stamp=None), HERS), ('grey', 'not_stamped'))

    def test_foreign_stamp_is_not_trusted(self):
        self.assertEqual(slip_ic_colour(read(HERS, stamp='other 1.0'), HERS)[0], 'grey')

    def test_unknown_source_is_not_trusted(self):
        self.assertEqual(slip_ic_colour(read(HERS, source='guess'), HERS), ('grey', 'not_stamped'))

    def test_not_a_dict(self):
        self.assertEqual(slip_ic_colour(None, HERS), ('grey', 'not_stamped'))


class RulingTwoLabelledTests(SimpleTestCase):
    """Ruling 2: parser or label source - match green, 2+ digits off red."""

    def test_parser_match_green(self):
        self.assertEqual(slip_ic_colour(read(HERS_DIGITS, 'parser'), HERS), ('green', 'match'))

    def test_label_match_green(self):
        self.assertEqual(slip_ic_colour(read(HERS, 'label'), HERS_DIGITS), ('green', 'match'))

    def test_parser_two_digits_red(self):
        self.assertEqual(slip_ic_colour(read(TWO_OFF, 'parser'), HERS), ('red', 'mismatch'))

    def test_label_stranger_red(self):
        self.assertEqual(slip_ic_colour(read(STRANGER, 'label'), HERS), ('red', 'mismatch'))


class RulingThreeOnlyTests(SimpleTestCase):
    """Ruling 3: source 'only' - match green, any mismatch grey (never red)."""

    def test_only_match_green(self):
        self.assertEqual(slip_ic_colour(read(HERS, 'only'), HERS), ('green', 'match'))

    def test_only_stranger_grey(self):
        self.assertEqual(slip_ic_colour(read(STRANGER, 'only'), HERS), ('grey', 'only_differs'))

    def test_empty_source_stranger_grey(self):
        self.assertEqual(slip_ic_colour(read(STRANGER, ''), HERS)[0], 'grey')


class RulingFourOneDigitTests(SimpleTestCase):
    """Ruling 4: exactly one digit different is grey on every source."""

    def test_one_digit_grey_each_source(self):
        for source in ('parser', 'label', 'only', ''):
            with self.subTest(source=source):
                self.assertEqual(slip_ic_colour(read(ONE_OFF, source), HERS), ('grey', 'one_digit'))


class RulingFiveNoIcTests(SimpleTestCase):
    """Ruling 5: stamped but no IC read is grey; so is a missing or partial reference."""

    def test_stamped_no_ic(self):
        self.assertEqual(slip_ic_colour(read('', 'parser'), HERS), ('grey', 'no_ic'))

    def test_no_profile_ic(self):
        self.assertEqual(slip_ic_colour(read(HERS, 'parser'), ''), ('grey', 'no_ref'))

    def test_partial_ic_is_not_judged(self):
        self.assertEqual(slip_ic_colour(read('030303-14', 'parser'), HERS), ('grey', 'not_whole'))


class StatusWordTests(SimpleTestCase):
    def test_engine_words(self):
        self.assertEqual(slip_ic_status(read(HERS, 'parser'), HERS)['nric_status'], 'match')
        self.assertEqual(slip_ic_status(read(STRANGER, 'parser'), HERS)['nric_status'], 'mismatch')
        self.assertEqual(slip_ic_status(read(STRANGER, 'only'), HERS)['nric_status'], '')
        self.assertEqual(slip_ic_status(read(HERS, None, None), HERS),
                         {'nric_status': '', 'nric_reason': 'not_stamped'})
