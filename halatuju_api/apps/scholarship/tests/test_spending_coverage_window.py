"""TD-801 (lead ruling 2026-12-16): the judged window of a newer export ends no later than yesterday.

A file name with a typo in its year (2062 for 2026) used to stretch the window to the day before
22 Nov 2062, so every held row after its last row date, up to that wrong year, was judged against
it. The window end is now capped at today (today itself is not judged, as an export's own date is
not). Nothing else changed: a cut-short tail is still named (`test_spending_direction`).
Every value here is MADE UP: no real name, wallet or id.
"""
from datetime import date
from unittest import mock

from django.test import TestCase

from apps.scholarship import spending_coverage
from apps.scholarship import spending_import as si
from apps.scholarship.tests.test_spending_direction import NEW, WALLET, parse, shop_row
from apps.scholarship.tests.test_spending_import import make_app, make_cohort, make_org

TODAY = date(2026, 11, 24)
STORED = '2026-11-23 Test Bursary_Bursary Usage Report_Table'
STORED_TODAY = '2026-11-24 Test Bursary_Bursary Usage Report_Table'
TYPO_YEAR = '2062-11-23 Test Bursary_Bursary Usage Report_Table'    # 2062 typed for 2026


class TestTheWindowEndIsCappedAtToday(TestCase):

    def setUp(self):
        org = make_org(code='cov-window')
        make_app(make_cohort(org), org, WALLET)

    def _src(self, name, ids_and_days):
        return (name, parse([shop_row(t, NEW, when=f'{d} Nov 2026', wallet=WALLET)
                             for t, d in ids_and_days], name), [])

    def _missing(self, *sources):
        # Patched where Django defines it, so the same test runs (and fails) on the pre-cap code.
        with mock.patch('django.utils.timezone.localdate', return_value=TODAY):
            return si.ingest(list(sources), apply=False).missing_from_newer

    def test_a_FAR_FUTURE_file_year_judges_no_row_of_today_or_later(self):
        si.ingest([self._src(STORED, [('t10', 10), ('t20', 20), ('t22', 22)])], apply=True)
        si.ingest([self._src(STORED_TODAY, [('t23', 23), ('t24', 24)])], apply=True)
        named = self._missing(self._src(TYPO_YEAR, [('x', 10), ('y', 12)]))
        # Up to yesterday (23 Nov) is judged, as for any newer export with a cut-short tail.
        # Today's row (24 Nov) is not: before the cap the window ran to 22 Nov 2062 and named it.
        self.assertEqual([m[0] for m in named], ['t20', 't22', 't23'])

    def test_a_normally_dated_newer_export_is_unchanged(self):
        si.ingest([self._src('2026-11-16 Test Bursary_Bursary Usage Report_Table',
                             [('t10', 10), ('t11', 11), ('t13', 13)])], apply=True)
        named = self._missing(self._src(STORED, [('a', 10), ('t11', 11)]))
        self.assertEqual([m[0] for m in named], ['t13'])

    def test_the_check_itself_caps_at_today(self):
        """The rule at the function, not only through the import."""
        rows = parse([shop_row('t24', NEW, when='24 Nov 2026', wallet=WALLET)], STORED_TODAY)
        with mock.patch('django.utils.timezone.localdate', return_value=TODAY):
            exports = spending_coverage._exports([(TYPO_YEAR, rows, [])],
                                                 spending_coverage.Evidence(), {})
        self.assertEqual(exports[date(2062, 11, 23)].hi, date(2026, 11, 23))
