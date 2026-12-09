"""Request #88 Part 2, Rule 4: a slip or statement covering several months is dated by its LATEST month for the
"recent" check (one home: `income_engine.utilities._parse_billing_month`, read by the engine's freshness check
and the Date chip alike), within TD-807's two-month span cap (`_RANGE_MAX_SPAN`). TD-807 gave the named ranges;
review round 1 adds the cross-year pairing, numeric ranges and a list of month names. A wider span keeps the old
reading (a follow-up TD), but a month is always paired with its OWN year. Review round 2: the cap holds on the REAL
span, across a year end too: a wider span reads its START month, with its own year. Synthetic periods only."""
import datetime

from django.test import SimpleTestCase

from apps.scholarship.income_engine.freshness import _salary_period_age_months
from apps.scholarship.income_engine.utilities import _parse_billing_month


class MultiMonthPeriodIsDatedByItsLatestMonth(SimpleTestCase):
    def test_jan_to_mar_is_dated_march(self):
        for period in ('Jan - Mar 2026', 'Januari - Mac 2026', 'Jan 2026 - Mar 2026', 'January 2026 to March 2026'):
            with self.subTest(period):
                self.assertEqual(_parse_billing_month(period), (2026, 3))

    def test_a_range_across_a_year_end_is_dated_by_its_end(self):
        for period in ('Nov 2025 - Jan 2026', 'Nov - Jan 2026', 'Disember 2025 - Januari 2026'):
            with self.subTest(period):
                self.assertEqual(_parse_billing_month(period), (2026, 1))

    def test_nov_to_jan_is_dated_january(self):
        self.assertEqual(_parse_billing_month('Nov-Jan 2026'), (2026, 1))

    def test_a_wider_span_reads_its_start_month_with_its_own_year(self):
        """Review round 1: 'Oct 2025 - Mar 2026' (5 months, wider than the cap) read Mar 2025 (Mar with 2025).
        Review round 2: 5 months is over the TD-807 cap, so the compliant reading is its START month with the
        start's own year, Oct 2025 (never Mar 2026, the end; never a wrong-year pair)."""
        self.assertEqual(_parse_billing_month('Oct 2025 - Mar 2026'), (2025, 10))
        self.assertEqual(_parse_billing_month('Jul 2025 - Jan 2026'), (2025, 7))
        self.assertEqual(_parse_billing_month('Nov 2025 - Feb 2026'), (2025, 11))
        self.assertEqual(_parse_billing_month('2025 Dis - Jan 2026'), (2026, 1))
        self.assertEqual(_parse_billing_month('Mar 2025 - Aug 2025'), (2025, 3))     # wider span: as before

    def test_a_cross_year_range_within_the_cap_reads_its_end_with_its_own_year(self):
        for period in ('Nov 2025 - Jan 2026', 'Dec 1, 2025 - Jan 31, 2026', 'Dis 2025 hingga Feb 2026'):
            with self.subTest(period):
                self.assertEqual(_parse_billing_month(period)[0], 2026)
        self.assertEqual(_parse_billing_month('Dis 2025 hingga Feb 2026'), (2026, 2))

    def test_a_numeric_range_within_the_cap_is_dated_by_its_end(self):
        for period in ('01/2026 - 03/2026', '2026-01 to 2026-03', '15/01/2026 - 14/03/2026'):
            with self.subTest(period):
                self.assertEqual(_parse_billing_month(period), (2026, 3))
        self.assertEqual(_parse_billing_month('11/2025 - 01/2026'), (2026, 1))
        self.assertEqual(_parse_billing_month('01/2026 - 06/2026'), (2026, 1))      # wider than the cap: as before
        self.assertEqual(_parse_billing_month('03/2026 - 01/2026'), (2026, 3))      # backwards: as before

    def test_two_numeric_dates_without_a_range_word_keep_the_first(self):
        """Review round 2 (N1): a pay date or a print date after the period is not a range end."""
        self.assertEqual(_parse_billing_month('03/2026 dibayar 05/04/2026'), (2026, 3))
        self.assertEqual(_parse_billing_month('31.12.2025 printed 05.01.2026'), (2025, 12))

    def test_a_list_of_month_names_sharing_a_year_is_dated_by_the_last(self):
        for period in ('Jan, Feb, Mar 2026', 'Jan dan Feb 2026', 'Jan & Feb 2026'):
            with self.subTest(period):
                self.assertEqual(_parse_billing_month(period)[0], 2026)
        self.assertEqual(_parse_billing_month('Jan, Feb, Mar 2026'), (2026, 3))
        self.assertEqual(_parse_billing_month('Jan dan Feb 2026'), (2026, 2))
        self.assertEqual(_parse_billing_month('Jan, Feb, Mar, Apr 2026'), (2026, 1))   # wider than the cap

    def test_a_single_month_is_unchanged(self):
        for period, ym in (('March 2026', (2026, 3)), ('Mac 2026', (2026, 3)), ('03/2026', (2026, 3)),
                           ('2026-03', (2026, 3)), ('Dec 1, 2025', (2025, 12)), ('2026 Mei', (2026, 5))):
            with self.subTest(period):
                self.assertEqual(_parse_billing_month(period), ym)

    def test_an_unparseable_period_is_unchanged(self):
        for period in ('', None, 'junk', 'Mac'):
            with self.subTest(period):
                self.assertIsNone(_parse_billing_month(period))

    def test_the_recent_check_reads_the_latest_month(self):
        today = datetime.date(2026, 4, 15)
        self.assertEqual(_salary_period_age_months({'period': 'Jan - Mar 2026'}, today), 1)
        self.assertEqual(_salary_period_age_months({'period': 'Nov 2025 - Jan 2026'}, today), 3)
        self.assertIsNone(_salary_period_age_months({'period': 'junk'}, today))
