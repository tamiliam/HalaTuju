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
    ('Tempoh Bil: Nov 2025 - Jan 2026 (62 hari)', (2026, 1)),
    ('Okt 2025 - Feb 2026', (2026, 2)),
    # One year shared by both months: both take it.
    ('Nov-Dis 2025', (2025, 12)),
    ('Nov - Dec 2025', (2025, 12)),
    ('Mac - April 2026', (2026, 4)),
    ('Mei/Jun 2026', (2026, 6)),
    # No year on the first month, which is later in the calendar: it is the year before.
    ('Dis - Jan 2026', (2026, 1)),
    ('Disember hingga Januari 2026', (2026, 1)),
    ('November to February 2026', (2026, 2)),
    # No year on the second month: it follows the first, across the year end when earlier.
    ('Dis 2025 - Jan', (2026, 1)),
    ('Nov 2025 - Dis', (2025, 12)),
    # Within one year, written in full.
    ('Jan 2026 - Feb 2026', (2026, 2)),
    ('Mei 2026 - Mei 2026', (2026, 5)),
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
    ('03.05.2026 02.06.2026', (2026, 5)),               # numeric ranges are not touched
    ('01.12.2025 - 31.01.2026', (2025, 12)),
    # Two month names but no range word between them: not a range.
    ('Mei 2026 dibayar 5 Jun 2026', (2026, 5)),
    # A span over 12 months, or a backwards range, is not read as a range.
    ('Jan 2024 - Dis 2025', (2024, 1)),
    ('Jan 2026 - Dis 2025', (2026, 1)),
    # A third month name, or a year before its month, is ambiguous.
    ('Okt, Nov, Dis 2025', (2025, 10)),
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
        for text, expected in UNCHANGED:
            with self.subTest(text):
                self.assertEqual(_parse_billing_month(text), expected)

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
