"""TD-801: a newer export's judged window ends no later than yesterday, and a future-dated file
judges nothing.

Batch 35 (lead ruling 2026-12-16) capped the window end at today. That left one hole: a file name
with a typo in its year (2062 for 2026) still counted as newer than every real export, so it judged
every held row from its first row date to yesterday. Batch 38 (lead ruling): a file whose name date
is later than today judges nothing, names no row, and the run reports it as "not checked"
(`coverage_future`), which raises the alert. A cut-short tail is still named
(`test_spending_direction`). Every value here is MADE UP: no real name, wallet or id.
"""
from datetime import date
from unittest import mock

from django.test import TestCase

from apps.scholarship import spending_coverage
from apps.scholarship import spending_import as si
from apps.scholarship.tests.test_spending_direction import NEW, WALLET, parse, shop_row
from apps.scholarship.tests.test_spending_import import make_app, make_cohort, make_org

TODAY = date(2026, 11, 24)
OLDER = '2026-11-16 Test Bursary_Bursary Usage Report_Table'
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

    def _report(self, *sources):
        # Patched where Django defines it, so the same test runs (and fails) on the older code.
        with mock.patch('django.utils.timezone.localdate', return_value=TODAY):
            return si.ingest(list(sources), apply=False)

    def test_a_FAR_FUTURE_file_judges_nothing_and_is_reported_not_checked(self):
        si.ingest([self._src(STORED, [('t10', 10), ('t20', 20), ('t22', 22)])], apply=True)
        si.ingest([self._src(STORED_TODAY, [('t23', 23), ('t24', 24)])], apply=True)
        report = self._report(self._src(TYPO_YEAR, [('x', 10), ('y', 12)]))
        # Before batch 38 it judged up to yesterday and named t20, t22 and t23.
        self.assertEqual(report.missing_from_newer, [])
        self.assertEqual(report.coverage_future, [(date(2062, 11, 23), [TYPO_YEAR])])
        self.assertTrue(report.needs_attention)
        text = '\n'.join(report.lines())
        self.assertIn('NOT CHECKED FOR MISSING ROWS (future-dated file', text)
        self.assertIn(TYPO_YEAR, text)

    def test_a_FAR_FUTURE_file_next_to_a_real_newer_export_judges_nothing(self):
        """The batch-35 limit: read next to real files, it judged every held row after them."""
        si.ingest([self._src(OLDER, [('t10', 10), ('t11', 11), ('t13', 13)])], apply=True)
        report = self._report(self._src(STORED, [('a', 10), ('t11', 11), ('t20', 20), ('t22', 22)]),
                              self._src(TYPO_YEAR, [('x', 10), ('y', 12)]))
        # The real 23 Nov export still names t13. Its own rows (t20, t22) are newer than every
        # real export, so nothing judges them; the 2062 file used to name both.
        self.assertEqual([m[0] for m in report.missing_from_newer], ['t13'])
        self.assertEqual(report.coverage_future, [(date(2062, 11, 23), [TYPO_YEAR])])

    def test_a_file_dated_TODAY_is_not_future_and_still_judges(self):
        si.ingest([self._src(OLDER, [('t10', 10), ('t13', 13)])], apply=True)
        report = self._report(self._src(STORED_TODAY, [('a', 10), ('b', 15)]))
        self.assertEqual([m[0] for m in report.missing_from_newer], ['t13'])
        self.assertEqual(report.coverage_future, [])

    def test_a_normally_dated_newer_export_is_unchanged(self):
        si.ingest([self._src(OLDER, [('t10', 10), ('t11', 11), ('t13', 13)])], apply=True)
        report = self._report(self._src(STORED, [('a', 10), ('t11', 11)]))
        self.assertEqual([m[0] for m in report.missing_from_newer], ['t13'])
        self.assertEqual(report.coverage_future, [])
        self.assertFalse(report.coverage_unchecked)

    def test_the_check_itself_caps_at_today(self):
        """The batch-35 cap at the function, not only through the import."""
        rows = parse([shop_row('t24', NEW, when='24 Nov 2026', wallet=WALLET)], STORED_TODAY)
        with mock.patch('django.utils.timezone.localdate', return_value=TODAY):
            exports = spending_coverage._exports([(TYPO_YEAR, rows, [])],
                                                 spending_coverage.Evidence(), {})
        self.assertEqual(exports[date(2062, 11, 23)].hi, date(2026, 11, 23))
