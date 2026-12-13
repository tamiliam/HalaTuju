"""TD-978 (request #88 n88a, salary_doc 1.6.0), adversarial review round 2: a date that stands BEFORE the wage word makes
the page a wage voucher, but its month is served only when it is sure. A date early in a month is most likely the day the
month before was paid ("5 August 2026 SALARY"), so no month is served and the AI's period stays.

Made-up layouts and numbers, no PII, no call of any kind."""
import datetime

from django.test import SimpleTestCase

from apps.scholarship.genuineness.salary_doc import salary_genuineness, voucher_period, wage_line_month
from apps.scholarship.tests.test_salary_voucher_multipage import TODAY, _join, on_today
from apps.scholarship.tests.test_salary_voucher_two_paths import NO_MONTH, REFUSED, _page, _read

JULY = (True, 'July 2026')


def _under(heading, rows):
    """A voucher whose table has this heading; `|` is a line break."""
    return _page(f'{heading}|{rows}')


@on_today
class AnEarlyDateIsNotServed(SimpleTestCase):
    def test_the_voucher_names_july_and_august_is_never_served(self):
        for desc in ('5/8/2026 GAJI 01.07.2026 - 31.07.2026', '5 August 2026 SALARY 1/7/2026 - 31/7/2026',
                     '5 August 2026 SALARY|1/7/2026 - 31/7/2026', '5 Aug 2026 SALARY|Period: 1/7/2026 - 31/7/2026',
                     '05/08/2026 Gaji 07/26', '5 Aug 2026 SALARY 1,500.00|JULY 2026', '5 August 2026 SALARY|07/2026',
                     '05/08/2026 SALARY|RM1,500.00|FOR JULY 2026', 'Bayaran gaji|5/8/2026 SALARY 1,500.00|July 2026',
                     '05/08/2026 GAJI 1/7-31/7', '5 August 2026 SALARY|TEST PAYEE|July 2026'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), NO_MONTH)

    def test_the_day_decides_when_nothing_else_does(self):
        for day, month in ((1, ''), (5, ''), (15, ''), (16, 'July 2026'), (25, 'July 2026'), (31, 'July 2026')):
            for desc in (f'{day} July 2026 SALARY', f'{day:02}/07/2026 GAJI', f'{day} July 2026|SALARY',
                         f'SALARY|{day} July 2026', f'GAJI {day:02}/07/2026'):
                with self.subTest(desc=desc):
                    self.assertEqual(_read(_page(desc)), (True, month))

    def test_a_late_date_gives_way_to_another_month_near_it(self):
        for desc in ('28 August 2026 SALARY|for July', '28/08/2026 GAJI 1,500.00|Julai 2026',
                     '31 August 2026 SALARY 1/7/2026 - 31/7/2026', '28 August 2026 SALARY 07/26'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), NO_MONTH)

    def test_a_labelled_date_near_it_changes_nothing(self):
        for desc in ('31 July 2026 SALARY|Approved by 5/8/2026', '31 July 2026 SALARY 1,500.00|Date: 5 August 2026',
                     '31/07/2026 GAJI|Tarikh bayaran|05/08/2026', '31 July 2026 SALARY|30 June 2026 SALARY'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), JULY)


@on_today
class ALabelOrADateColumnAbove(SimpleTestCase):
    def test_a_label_on_the_line_above(self):
        for label in ('Dibayar', 'Diterima', 'Received', 'Paid', 'Issued', 'Approved', 'Ref', 'Cheque No', 'Kontrak hingga',
                      'Contract ends', 'Tarikh dibayar', 'Tarikh Keluar', 'Date (DD/MM/YYYY)', 'Tarikh', 'Payment date'):
            for date in ('31/08/2026', '31 August 2026', '5 August 2026'):
                desc = f'{label}|{date} GAJI'
                with self.subTest(desc=desc):
                    self.assertEqual(voucher_period(_page(desc)), '')

    def test_a_date_column_however_it_is_written(self):
        for heading in ('Date Account Description Amount', 'Date|Chq No|Description|Amount', 'Date Description Debit Credit',
                        'Tarikh Butiran Bayaran Jumlah (RM)', 'Date Details of Payment Amount', 'Date Particulars Amount RM sen'):
            for rows in ('28/08/2026 GAJI 1,500.00', '27/08/2026 Sewa 500.00|28/08/2026 Gaji 1,500.00',
                         '600-000|28 August 2026 Salary 1,500.00'):
                with self.subTest(heading=heading, rows=rows):
                    self.assertEqual(voucher_period(_under(heading, rows)), '')

    def test_a_document_date_is_not_a_column(self):
        self.assertEqual(_read(_under('Acc. No|Acc. Type|Description|Amount|600-000|EXPENSES', '31 July 2026 SALARY')), JULY)


@on_today
class AFullDateAfterTheWageWord(SimpleTestCase):
    def test_it_is_read(self):
        for desc in ('GAJI 31/07/2026', 'Salary - 31/7/2026', 'Gaji bulan 31/07/2026', 'Salary for 31/07/2026',
                     'Gaji 1/7/2026 - 31/7/2026', 'SALARY 31-07-2026 RM1,500.00', 'SALARY 31.07.2026'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), JULY)

    def test_not_a_wage_paid(self):
        for desc in ('Audit fee for salary 31/07/2026', 'Salary software 31/07/2026', 'Salary 31/07/2026 software',
                     'Salary 31/07/2026|AUDIT FEE'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), REFUSED)

    def test_under_a_date_column_it_is_a_wage_paid_with_no_sure_month(self):
        self.assertEqual(_read(_page('DATE PARTICULARS AMOUNT|Salary 31/07/2026')), NO_MONTH)


@on_today
class ANamedDateAfterTheWageWord(SimpleTestCase):
    """Round 4: "SALARY 5 AUGUST 2026" follows the same rules as "5 AUGUST 2026 SALARY" and "SALARY 05/08/2026"."""

    def test_the_day_decides(self):
        for day, month in ((1, ''), (5, ''), (15, ''), (16, 'July 2026'), (31, 'July 2026')):
            for desc in (f'SALARY {day} JULY 2026|RM1200', f'Gaji {day} Julai 2026', f'Wages for {day} July 2026',
                         f'GAJI {day}HB JULAI 2026 RM1,500.00'):
                with self.subTest(desc=desc):
                    self.assertEqual(_read(_page(desc)), (True, month))

    def test_another_month_on_the_page_is_never_overruled(self):
        for desc in ('SALARY 5 AUGUST 2026 FOR JULY 2026', 'SALARY 28 AUGUST 2026 FOR JULY 2026',
                     'SALARY 5 AUGUST 2026|Period: 1/7/2026 - 31/7/2026', 'SALARY 28 AUGUST 2026|Period: 1/7/2026 - 31/7/2026',
                     'Bulan: Julai 2026|Gaji 5 Ogos 2026', 'Bulan: Julai 2026|Gaji 28 Ogos 2026',
                     'SALARY 1 JANUARY 2026 TO 31 AUGUST 2026', 'JULY 2026 SALARY 5 AUGUST 2026', 'JULY 2026 SALARY 28 AUGUST 2026'):
            with self.subTest(desc=desc):
                self.assertIn(voucher_period(_page(desc)), ('', 'July 2026'))
                self.assertNotEqual(wage_line_month(_page(desc)), (2026, 8))

    def test_under_a_date_column(self):
        for day in (5, 28):
            page = _under('Perkara Tarikh Jumlah (RM)', f'Julai 2026 Gaji Pekerja {day} Ogos 2026 1200.00|Jumlah RM1200')
            with self.subTest(day=day):
                self.assertIn(voucher_period(page), ('', 'July 2026'))
        self.assertEqual(_read(_page('DATE ITEM AMOUNT|Salary 31 July 2026')), NO_MONTH)

    def test_a_range_is_read_by_its_end(self):
        for desc in ('Salary 1 July 2026 - 31 July 2026', 'Gaji 1-31 Julai 2026', 'Gaji 1hb hingga 31hb Julai 2026',
                     'Salary 26 June - 25 July 2026', 'Salary 26 June 2026 to 25 July 2026'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), JULY)

    def test_not_a_wage_paid(self):
        for desc in ('SALARY 31 JULY 2026 ADV|RM500', 'SALARY 31 JULY 2026|50% ADV|RM500', 'SALARY 31 JULY 2026|ADV',
                     'Salary 31 July 2026 - deposit', 'Salary 31 July 2026 EPF', 'Salary 31 July 2026 for EPF',
                     'Salary for EPF 31 July 2026', 'Upah 31 Julai 2026 potong rumput RM50', 'Wages 31 July 2026 petrol|RM50',
                     'GAJI 31/07/2026|50% ADV', 'GAJI 31/07/2026 for EPF', 'Duit muka gaji 31 Julai 2026',
                     'Duit muka Julai 2026 gaji RM50', 'Pinjam Julai 2026 gaji RM50', 'Salary 31 July 2026 loan'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), REFUSED)

    def test_a_page_1_5_0_accepted_keeps_its_month(self):
        for desc in ('Being payment of salary 5 August 2026', 'Payment of salary 5 August 2026', 'Bayaran gaji 5 Ogos 2026'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), (True, 'August 2026'))

    def test_the_newest_page_still_decides(self):
        pages = [_page(f'SALARY 5 {m} 2026') for m in ('August', 'September', 'October')]
        text = _join(pages[1], pages[2], pages[0])
        self.assertEqual(salary_genuineness(text)['markers'].get('page', 1), 2)
        self.assertEqual(voucher_period(text), '')


@on_today
class WaysToWriteTheRow(SimpleTestCase):
    def test_a_row_number_a_short_year_a_range_or_two_wage_words(self):
        for desc in ('1 31/07/2026 GAJI', '1. 31/07/2026 Gaji', '31/07/26 GAJI', '1/7/2026 - 31/7/2026 GAJI',
                     '31 July 2026 SALARY/WAGES', '31 July 2026 staff salary'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), JULY)

    def test_the_next_line_names_something_else(self):
        for after in ('ADV', 'DEPOSIT', 'SAGUHATI', 'TAX', 'CUKAI', 'LETTER', 'CERTIFICATE', 'REVIEW'):
            with self.subTest(after=after):
                self.assertEqual(_read(_page(f'31 July 2026 SALARY|{after}')), REFUSED)


@on_today
class PagesAreRankedByTheirDates(SimpleTestCase):
    """Three vouchers, each dated the day it was paid: the newest page still decides, and no month is served."""

    def test_the_newest_page_decides(self):
        pages = [_page(f'5 {m} 2026 SALARY') for m in ('August', 'September', 'October')]
        for order in (pages, pages[::-1], [pages[1], pages[2], pages[0]]):
            text = _join(*order)
            with self.subTest(order=[p.split('5 ')[1][:3] for p in order]):
                self.assertEqual(salary_genuineness(text)['markers'].get('page', 1), order.index(pages[2]) + 1)
                self.assertEqual(voucher_period(text), '')

    def test_ranking_never_serves(self):
        page = _page('5 August 2026 SALARY')
        today = TODAY if isinstance(TODAY, datetime.date) else None
        self.assertIsNone(wage_line_month(page, today))
        self.assertEqual(wage_line_month(page, today, ranking=True), (2026, 8))
        self.assertIsNone(wage_line_month(_page('5 August 2026 SALARY|JULY 2026'), today, ranking=True))
