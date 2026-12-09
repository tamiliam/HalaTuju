"""TD-807 (owner 2026-12-01, pick a): a two-month period written with month names reads as its
LATER end, each month with its own year. Before the fix 'Dis 2025 - Jan 2026' read as Jan 2025, so a
current document looked a year old. Single months, numeric dates and anything that is not one clear
range read exactly as before. All values here are invented.
"""
import datetime
from unittest import mock

from django.test import SimpleTestCase, TestCase

from apps.scholarship import doc_chips as O
from apps.scholarship import income_engine
from apps.scholarship.eval.td807_month_range_count import _old_parse
from apps.scholarship.fact_bands import SOFT_EVIDENCE, fact_band
from apps.scholarship.income_engine.freshness import _income_doc_recency, _salary_period_age_months
from apps.scholarship.income_engine.occupation import epf_confirms_unemployment
from apps.scholarship.income_engine.utilities import (
    _bill_age_months, _bill_as_of, _bill_month_label, _parse_billing_month, _utility_currency,
)
from apps.scholarship.tests.factories import create_document, make_application
from apps.scholarship.tests.test_income_engine import _app, _bill

FEB_2026 = datetime.date(2026, 2, 10)

# (text, expected) - the range reads as its later end, each month with its own year.
RANGES = [
    # Across the year end, Malay and English, every common joiner.
    ('Dis 2025 - Jan 2026', (2026, 1)),
    ('DIS 2025 - JAN 2026', (2026, 1)),
    ('Dec 2025 - Jan 2026', (2026, 1)),
    ('Dec 2025 – Jan 2026', (2026, 1)),                 # en dash
    ('Dec 2025 — Jan 2026', (2026, 1)),                 # em dash
    ('Disember 2025 hingga Januari 2026', (2026, 1)),
    ('Disember 2025 sehingga Januari 2026', (2026, 1)),
    ('December 2025 to January 2026', (2026, 1)),
    ('December 2025 until January 2026', (2026, 1)),
    ('Dis 2025/Jan 2026', (2026, 1)),
    ('Dis-2025 - Jan-2026', (2026, 1)),
    ('01 Dis 2025 - 31 Jan 2026', (2026, 1)),
    ('01-Dis-2025 - 31-Jan-2026', (2026, 1)),
    ('Tempoh Bil: Nov 2025 - Jan 2026 (62 hari)', (2026, 1)),   # span 2: the widest that counts
    # Review round 1: the Malay range word 'ke' ('dari ... ke ...'), the minus sign and the Unicode hyphen.
    ('Dis 2025 ke Jan 2026', (2026, 1)),
    ('Dari Dis 2025 ke Jan 2026', (2026, 1)),
    ('dari Disember 2025 ke Januari 2026', (2026, 1)),
    ('Nov ke Dis 2025', (2025, 12)),
    ('Dis 2025 − Jan 2026', (2026, 1)),            # minus sign U+2212
    ('Dis 2025 ‐ Jan 2026', (2026, 1)),            # hyphen U+2010
    ('Nov‐Dis 2025', (2025, 12)),
    # One year shared by both months: both take it.
    ('Nov-Dis 2025', (2025, 12)),
    ('Nov - Dec 2025', (2025, 12)),
    ('Mac - April 2026', (2026, 4)),
    ('Mei/Jun 2026', (2026, 6)),
    ('Okt - Dis 2025', (2025, 12)),
    # No year on the first month, which is later in the calendar: it is the year before.
    ('Dis - Jan 2026', (2026, 1)),
    ('Disember hingga Januari 2026', (2026, 1)),
    ('Nov - Jan 2026', (2026, 1)),
    # No year on the second month: it follows the first, across the year end when earlier.
    ('Dis 2025 - Jan', (2026, 1)),
    ('Nov 2025 - Dis', (2025, 12)),
    ('Okt 2025 - Dis', (2025, 12)),
    # Within one year, written in full.
    ('Jan 2026 - Feb 2026', (2026, 2)),
    ('Mei 2026 - Mei 2026', (2026, 5)),
]

# Review round 1: a span wider than 2 months never reads its end, so a range can never read a month
# far ahead and hide a stale document. These three read up to 11 months AHEAD with a 12-month cap; their
# start month is also the old reading.
WIDE = [
    ('Jan - Dis 2026', (2026, 1)),                      # was Dec 2026
    ('Jan 2026 - Dis 2026', (2026, 1)),                 # was Dec 2026
    ('Mac 2026 - Mac 2027', (2026, 3)),                 # was Mar 2027
    ('Jan 2024 - Dis 2025', (2024, 1)),
]

# Request #88 Part 2 (review round 2): the cap holds on the REAL span, across a year end too. A span wider than
# the cap reads its START month with that month's own year (never the end, never a wrong-year pair). The old
# parser read some of these one month later (the second name, the calendar-first) or with the wrong year.
WIDE_START = [
    ('Feb 2026 - Jan', (2026, 2)),                      # old: Jan 2026
    ('Mac 2026 - Feb', (2026, 3)),                      # old: Feb 2026
    ('November to February 2026', (2025, 11)),          # span 3; old: Feb 2026 (read the end)
    ('Okt - Jan 2026', (2025, 10)),                     # span 3, no year on the start
    ('Okt 2025 - Feb 2026', (2025, 10)),                # span 4; old: Feb 2025 (wrong-year pair)
    ('Jul 2025 - Jan 2026', (2025, 7)),                 # span 6; round 1 leaked Jan 2026
    ('Nov 2025 - Feb 2026', (2025, 11)),                # span 3; round 1 leaked Feb 2026
    ('Jul 1, 2025 - Jan 31, 2026', (2025, 7)),          # a day between month and year: still capped
]

# Request #88 Part 2, Rule 4 (review round 1, `_parse_billing_month`): these read the old way under TD-807 and
# now read their LATER end, or pair a month with its OWN year; never an older month than before.
#   * a month is paired with the year that follows it, so a wide or day-bearing range no longer reads the second
#     month with the FIRST year (was Jan 2025 / Feb 2025);
#   * a list of month names sharing one year, in order, within the 2-month cap;
#   * a numeric pair, in order, within the 2-month cap (a dd.mm.yyyy billing period reads its end month).
REVIEW_88 = [
    ('Dec 1, 2025 - Jan 31, 2026', (2026, 1)),
    ('1hb Dis 2025 - 31hb Jan 2026', (2026, 1)),
    ('1 Dis 2025 - 31hb Jan 2026', (2026, 1)),
    ('1st Dec 2025 to 31st Jan 2026', (2026, 1)),
    ('Dis 2025 sehingga ke Jan 2026', (2026, 1)),
    ('Dis 2025 hingga ke Jan 2026', (2026, 1)),
    ('Dis 2025 \u2011 Jan 2026', (2026, 1)),   # non-breaking hyphen U+2011
    ('Dis 2025 -- Jan 2026', (2026, 1)),
    ('Okt, Nov, Dis 2025', (2025, 12)),
    ('01.12.2025 - 31.01.2026', (2026, 1)),
]

# (text, expected) - read exactly as before the fix (not a single clear named range).
UNCHANGED = [
    ('Mei 2026', (2026, 5)),
    ('April 2026', (2026, 4)),
    ('Disember 2025', (2025, 12)),
    ('January 2026', (2026, 1)),
    ('05/2026', (2026, 5)),
    ('2026-05', (2026, 5)),
    ('15.05.2026', (2026, 5)),
    # Review round 2 (N1): two numeric dates with no range word between them are not a range.
    ('03.05.2026 02.06.2026', (2026, 5)),
    ('03/2026 dibayar 05/04/2026', (2026, 3)),
    ('31.12.2025 printed 05.01.2026', (2025, 12)),        # an EPF line and its print date
    # Two month names but no range word between them: not a range.
    ('Mei 2026 dibayar 5 Jun 2026', (2026, 5)),
    # A backwards range is not read as a range (a wide span: see WIDE).
    ('Jan 2026 - Dis 2025', (2026, 1)),
    # A year before its month is ambiguous.
    ('2025 Dis - 2026 Jan', (2025, 1)),
    ('', None),
    ('this month', None),
    ('bulan lepas', None),
    ('Dis - Jan', None),                                # no year at all
    ('13/2030', None),
]


class TestRangeParse(SimpleTestCase):
    def test_ranges_read_their_later_end(self):
        for text, expected in RANGES:
            with self.subTest(text):
                self.assertEqual(_parse_billing_month(text), expected)

    def test_everything_else_reads_as_before(self):
        for text, expected in UNCHANGED + WIDE:
            with self.subTest(text):
                self.assertEqual(_parse_billing_month(text), expected)
                self.assertEqual(_old_parse(text), expected)     # the frozen pre-TD-807 parser agrees

    def test_request_88_a_wider_span_reads_its_start_month(self):
        for text, expected in WIDE_START:
            with self.subTest(text):
                self.assertEqual(_parse_billing_month(text), expected)

    def test_request_88_a_backwards_pair_reads_the_scan_with_each_months_own_year(self):
        # Pinned (review round 2): a bill month followed by an OLDER arrears month is a backwards span, so it
        # is not a range and the scan reads the calendar-first name, Jan, with ITS own year: Jan 2025. Main
        # read Jan 2026 (Jan with the bill's year); both miss the bill month. The fixed reading is the older
        # one, so at worst the bill reads stale and is asked again: it never hides a stale bill.
        self.assertEqual(_parse_billing_month('Bil Mac 2026 tunggakan Jan 2025'), (2025, 1))
        self.assertEqual(_old_parse('Bil Mac 2026 tunggakan Jan 2025'), (2026, 1))

    def test_request_88_reads_the_later_end_or_the_months_own_year(self):
        for text, expected in REVIEW_88:
            with self.subTest(text):
                self.assertEqual(_parse_billing_month(text), expected)
                self.assertGreater(expected, _old_parse(text))    # never an older month than before

    def test_a_range_reads_the_same_or_a_later_month_than_before(self):
        for text, _ in RANGES:
            with self.subTest(text):
                self.assertIsNotNone(_old_parse(text))
                self.assertGreaterEqual(_parse_billing_month(text), _old_parse(text))

    def test_text_outside_the_range_can_make_the_new_reading_older(self):
        # The old scan took the first 20xx anywhere, even inside a digit run; the range reads only its
        # own years. So 'older' in the dry run may be above 0 (an invented account number).
        text = 'No akaun 20301234 Nov-Dis 2025'
        self.assertEqual(_old_parse(text), (2030, 11))
        self.assertEqual(_parse_billing_month(text), (2025, 12))

    def test_non_string_is_tolerated(self):
        self.assertIsNone(_parse_billing_month(None))
        self.assertIsNone(_parse_billing_month(0))
        self.assertEqual(_parse_billing_month(202605), None)


class TestUtilityBillCallers(SimpleTestCase):
    """A bill whose Tempoh Bil is 'Dis 2025 - Jan 2026', seen in Feb 2026, is current, not stale."""

    def test_currency_is_current(self):
        f = {'billing_period': 'Dis 2025 - Jan 2026'}
        self.assertEqual(_bill_as_of(f), (2026, 1))
        self.assertEqual(_bill_age_months(f, FEB_2026), 1)
        self.assertEqual(_utility_currency(f, FEB_2026), 'current')
        self.assertEqual(_bill_month_label(f), 'Jan 2026')

    def test_english_en_dash_bill_is_current(self):
        self.assertEqual(_utility_currency({'billing_period': 'Dec 2025 – Jan 2026'}, FEB_2026), 'current')

    def test_bill_date_still_wins(self):
        f = {'bill_date': '18.12.2025', 'billing_period': 'Jan 2026 - Feb 2026'}
        self.assertEqual(_bill_as_of(f), (2025, 12))

    def test_dedup_recency_reads_the_later_end(self):
        bill = _bill('water_bill', {'billing_period': 'Dis 2025 - Jan 2026'})
        self.assertEqual(_income_doc_recency(bill), (2026, 1))
        slip = _bill('salary_slip', {'period': 'Disember 2025 hingga Januari 2026'})
        self.assertEqual(_income_doc_recency(slip), (2026, 1))


class TestSlipAndEpfCallers(SimpleTestCase):
    def test_slip_age_reads_the_later_end(self):
        self.assertEqual(_salary_period_age_months({'period': 'Dis 2025 - Jan 2026'}, FEB_2026), 1)

    def test_slip_date_chip_is_current(self):
        with mock.patch.object(O, '_slip_today', return_value=datetime.date(2026, 4, 20)):
            self.assertEqual(O._slip_date_status('Dis 2025 - Jan 2026'), ('verified', 'current'))
            self.assertEqual(O._slip_date_status('Dis 2025'), ('partial', 'older'))

    def test_epf_recent_contribution_does_not_confirm_unemployment(self):
        app = _app([_bill('epf', {'employer_number': '123456789', 'last_contribution': 'Dis 2025 - Jan 2026'})])
        app.income_route = 'salary'
        app.father_occupation, app.mother_occupation = 'unemployed', ''
        app.other_family_members, app.income_nonearning = [], {}
        self.assertFalse(epf_confirms_unemployment(app, 'father', today=FEB_2026))


class TestEpfSoftItemDoesNotMoveTheBand(SimpleTestCase):
    """A later last-contribution month can drop 'unemployment_epf_corroborated' from the income
    evidence (verdict_engine._utility_context). It is SOFT evidence only: with or without it, the
    income band is the same, whatever the status and the other evidence."""

    def test_band_is_the_same_with_or_without_the_soft_item(self):
        code = 'unemployment_epf_corroborated'
        self.assertIn(code, SOFT_EVIDENCE)
        for status in ('verified', 'review', 'recommend', 'gap'):
            for others in ([], ['utility_hardship'], ['str_verified'], ['income_proof_present']):
                for unresolved in ([], ['income_above_b40_line']):
                    with self.subTest(status=status, others=others, unresolved=unresolved):
                        def fact(evidence):
                            return {'fact': 'income', 'status': status,
                                    'evidence': [{'code': c} for c in evidence],
                                    'unresolved': [{'code': c} for c in unresolved]}
                        self.assertEqual(fact_band(fact(others + [code])), fact_band(fact(others)))


class TestStaleIncomeProofOnARange(TestCase):
    def _app_with_slip(self, period):
        app = make_application()
        create_document(application=app, doc_type='salary_slip', household_member='father',
                        storage_path='x/td807', vision_fields={'fields': {'period': period}})
        return app

    def test_year_end_slip_is_current(self):
        # Seen in Apr 2026: Jan 2026 is 3 months old (current); the old reading (Jan 2025) was stale.
        app = self._app_with_slip('Dis 2025 - Jan 2026')
        self.assertFalse(income_engine.stale_income_proof(app, today=datetime.date(2026, 4, 20)))

    def test_an_old_range_is_still_stale(self):
        app = self._app_with_slip('Ogo 2025 - Sep 2025')                   # 7 months before Apr 2026
        self.assertTrue(income_engine.stale_income_proof(app, today=datetime.date(2026, 4, 20)))
