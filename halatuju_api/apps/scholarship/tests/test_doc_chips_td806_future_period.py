"""TD-806: a salary slip whose pay period is far after its upload date reads amber, not green.

DISPLAY ONLY: the chip ladder (`doc_chips._slip_date_status`) changes; the engine
(`income_engine.freshness`, `utilities`) still counts the slip current, so no verdict moves. A period more
than one month after the upload month is amber, reason 'future'; the student is told we will check it.
With no upload stamp the chip is judged by age alone, as before. All values are invented.
"""
import datetime
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import doc_chips as O, doc_chips_student as S
from apps.scholarship.tests.test_doc_chips_income import proof

TODAY = datetime.date(2030, 6, 15)


def _chip(module, period, uploaded, key='date'):
    doc = proof(period=period, extra={} if uploaded is None else {'uploaded_at': uploaded})
    with mock.patch.object(O, '_slip_today', lambda: TODAY):
        return next(c for c in module.chips_for(doc) if c['key'] == key)


class FuturePeriodTests(SimpleTestCase):
    def test_more_than_one_month_after_the_upload_is_amber_future(self):
        for period in ('Ogo 2030', '08/2030', '2030-08', 'Jun 2031', 'Okt 2099'):
            with self.subTest(period):
                self.assertEqual(O._slip_date_status(period, '2030-06-10T09:00:00+08:00'), ('partial', 'future'))

    def test_the_upload_month_and_the_next_one_stay_current(self):
        with mock.patch.object(O, '_slip_today', lambda: TODAY):
            for period in ('Jun 2030', 'Jul 2030', 'Mei 2030', 'Mac 2030'):
                with self.subTest(period):
                    self.assertEqual(O._slip_date_status(period, '2030-06-30T23:00:00+08:00'),
                                     ('verified', 'current'))

    def test_across_a_year_end(self):
        up = '2030-12-01T10:00:00+08:00'
        self.assertEqual(O._slip_date_status('Jan 2031', up)[1], 'current')
        self.assertEqual(O._slip_date_status('Feb 2031', up), ('partial', 'future'))

    def test_older_still_wins_its_own_rows_and_unknown_is_unchanged(self):
        with mock.patch.object(O, '_slip_today', lambda: TODAY):
            self.assertEqual(O._slip_date_status('Jan 2001', '2030-06-10'), ('partial', 'older'))
        self.assertEqual(O._slip_date_status('bulan lepas', '2030-06-10'), ('partial', 'unknown'))
        self.assertEqual(O._slip_date_status(None, '2030-06-10'), ('partial', 'unknown'))

    def test_no_or_junk_upload_stamp_judges_by_age_alone(self):
        with mock.patch.object(O, '_slip_today', lambda: TODAY):
            for up in (None, '', 'yesterday', 20300610, '2030-13-01', [], {}):
                with self.subTest(up=up):
                    self.assertEqual(O._slip_date_status('Okt 2099', up), ('verified', 'current'))

    def test_a_date_object_is_read_too(self):
        self.assertEqual(O._slip_date_status('Ogo 2030', datetime.date(2030, 6, 1)), ('partial', 'future'))
        self.assertEqual(O._slip_date_status('Ogo 2030', datetime.datetime(2030, 7, 1, 8)), ('verified', 'current'))

    def test_officer_chip_is_amber_with_reason_future_never_red(self):
        chip = _chip(O, 'Ogo 2030', '2030-06-10T09:00:00+08:00')
        self.assertEqual((chip['state'], chip['reason']), ('amber', 'future'))

    def test_student_chip_is_amber_and_we_check(self):
        chip = _chip(S, 'Ogo 2030', '2030-06-10T09:00:00+08:00')
        self.assertEqual((chip['state'], chip['reason'], chip['student_action']), ('amber', 'future', 'we_check'))

    def test_the_student_action_for_the_other_date_reasons_is_unchanged(self):
        self.assertEqual(_chip(S, 'Jan 2001', '2030-06-10')['student_action'], 'add_doc')
        self.assertEqual(_chip(S, 'bulan lepas', '2030-06-10')['student_action'], 'reupload')
        self.assertEqual(_chip(S, 'Jun 2030', '2030-06-10')['student_action'], 'none')

    def test_the_pill_reads_check(self):
        doc = proof(period='Okt 2099', extra={'uploaded_at': '2030-06-10T09:00:00+08:00'})
        self.assertEqual(O.pill_for(O.chips_for(doc)), 'check')

    def test_the_engine_still_counts_a_future_slip_current(self):
        # The digest-covered engine is not touched: its age sum still reads a future period as current.
        from apps.scholarship.income_engine.utilities import _parse_billing_month
        ym = _parse_billing_month('Okt 2099')
        self.assertEqual(ym, (2099, 10))
        self.assertLess((TODAY.year - ym[0]) * 12 + (TODAY.month - ym[1]), 0)
