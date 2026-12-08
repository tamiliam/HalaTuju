"""Request #88 Part 2, Rule 4: a slip or statement covering several months is dated by its LATEST month for the
"recent" check (one home: `income_engine.utilities._parse_billing_month`, read by the engine's freshness check
and the Date chip alike). Pins the behaviour TD-807 already gives; no code change. Synthetic periods only."""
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

    def test_a_single_month_is_unchanged(self):
        for period, ym in (('March 2026', (2026, 3)), ('Mac 2026', (2026, 3)), ('03/2026', (2026, 3)),
                           ('2026-03', (2026, 3))):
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
