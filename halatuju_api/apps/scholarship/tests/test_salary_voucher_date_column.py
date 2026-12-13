"""TD-978 (request #88 n88a, salary_doc 1.6.0), adversarial review round 3. "Is it a wage voucher?" and "which month is
sure?" are two questions: a table with a DATE column, a date label or another month near the row makes the MONTH not
sure (none is served, the AI's period stays), but the page is still a wage voucher.

Made-up layouts and numbers, no PII, no call of any kind."""
import time

from django.test import SimpleTestCase

from apps.scholarship.genuineness.salary_doc import salary_genuineness, voucher_period
from apps.scholarship.tests.test_salary_voucher_multipage import TODAY, on_today
from apps.scholarship.tests.test_salary_voucher_two_paths import NO_MONTH, REFUSED, _page, _read

JULY, AUGUST = (True, 'July 2026'), (True, 'August 2026')
DATE_TABLES = ('Date Description Amount', 'Date|Description|Amount', 'Date Particulars Amount', 'Date|Particulars|Amount',
               'Tarikh Butiran Jumlah', 'Tarikh|Butiran|Jumlah', 'Cheque No Date Description Amount',
               'Cheque No|Date|Description|Amount', 'Description|Amount|Date')


class _Reads(SimpleTestCase):
    def reads(self, expected, *descs):
        for desc in descs:
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), expected)


@on_today
class ATableWithADateColumn(_Reads):
    def test_a_wage_row_is_a_wage_voucher_with_no_month(self):
        for head in DATE_TABLES:
            self.reads(NO_MONTH, *(f'{head}|{row}' for row in (
                '31/07/2026 SALARY 1,500.00', '31 July 2026 SALARY|1,500.00|05/08/2026', 'JULY 2026 SALARY',
                'SALARY 31/07/2026', '31/07/2026|SALARY', 'SALARY|31/07/2026', '31 July 2026|Staff salary',
                '000123 31/07/2026 SALARY 1,500.00', '31/07/2026 Rent 500.00|31/07/2026 GAJI 1,500.00')))

    def test_the_month_after_the_wage_word_is_served_as_before(self):
        for head in DATE_TABLES:
            self.reads(JULY, f'{head}|SALARY JULY 2026', f'{head}|05/08/2026 SALARY JULY 2026 1,500.00',
                       f'{head}|05/08/2026|Gaji bulan Julai 2026')

    def test_no_wage_paid_is_still_refused(self):
        for head in DATE_TABLES:
            self.reads(REFUSED, *(f'{head}|{row}' for row in (
                '31/07/2026 1,500.00', '31/07/2026 OFFICE ITEMS 1,500.00', '31/07/2026 SALARY REPORT 50.00',
                '31/07/2026 AUDIT FEE|31/07/2026 RENT', '31/07/2026 SALARY ADVANCE 500.00', '31/07/2026 SALARY CLAIM',
                '31/07/2026 Adv salary', '31/07/2026 Deposit for salary', '31/07/2026 BONUS SALARY')))

    def test_the_voucher_date_box_is_not_a_column(self):
        self.reads(JULY, 'Date|05/08/2026|TEST|31 July 2026 SALARY', 'Date:|TEST PAYEE|TEST ROAD|31 July 2026 SALARY',
                   'Tarikh 05/08/2026|Perkara|RM|31 July 2026 SALARY', 'Description|Amount|31 July 2026 SALARY')


@on_today
class AnotherMonthNearTheRow(_Reads):
    def test_a_compact_range_or_month_names_july(self):
        for tail in ('1-31/7/2026', '1/7/26-31/7/26', '01.07.26-31.07.26', '07-26', '1-31/7/26', '1/7-31/7'):
            self.reads(NO_MONTH, f'20/08/2026 SALARY {tail}', f'20/08/2026 SALARY|{tail}', f'20 August 2026 GAJI {tail}')

    def test_a_period_or_month_on_the_line_above(self):
        self.reads(NO_MONTH, *(f'{above}|{row}' for row in ('20 August 2026 SALARY', '20/08/2026 GAJI') for above in (
            'Period 01/07/2026 - 31/07/2026', 'Period: 1/7/26 - 31/7/26', '01/07/2026 - 31/07/2026', '1-31 July 2026',
            'JULY 2026', '(JULY)', 'Julai 2026')))

    def test_a_period_further_up_the_page(self):
        self.reads(NO_MONTH, 'Period 1 July 2026 - 31 July 2026|RENT|WATER|POWER|PHONE|20 August 2026 SALARY')

    def test_the_same_month_or_no_month_changes_nothing(self):
        self.reads(AUGUST, '31/08/2026 SALARY 1-31/8/2026', '31/08/2026 SALARY|1/8/26-31/8/26', '31/08/2026 SALARY 08-26',
                   'Period 01/08/2026 - 31/08/2026|31 August 2026 SALARY', 'AUGUST 2026|31 August 2026 SALARY')
        self.reads(JULY, '31 July 2026 SALARY|600-000', '31 July 2026 SALARY|012-3456789', '05/08/2026|31 July 2026 SALARY',
                   'Contract period 1/1/2026 - 31/12/2026|31 July 2026 SALARY', '31 July 2026 SALARY|Voucher No: 12')


@on_today
class LessUsualHeadingsAndLabels(_Reads):
    def test_headings(self):
        self.reads(NO_MONTH, *(f'{head}|{row}' for row in ('20 August 2026 SALARY', '31/08/2026 GAJI 1,500.00') for head in (
            'Tkh Perkara RM', 'Tkh|Perkara|RM', 'Date|Purpose|Total', 'Tarikh|Tujuan|Harga', 'Date|Remarks|Value',
            'Date|Some Heading|Figure')))

    def test_labels(self):
        self.reads(NO_MONTH, *(f'{label}{gap}20 August 2026 SALARY' for gap in ' |' for label in (
            'Tkh', 'Banked in', 'Transferred', 'Posted')), 'Tarikh Keluar 20 August 2026 SALARY',
            'Date (DD/MM/YYYY) 20 August 2026 SALARY')

    def test_a_name_is_not_a_label(self):
        self.reads(JULY, 'PAY TO: MOHAMED|31 July 2026 SALARY', 'TEST LIMITED|31 July 2026 SALARY',
                   'Paid to TEST PAYEE|31 July 2026 SALARY')


@on_today
class ShortFormsOfTheRefusedKinds(_Reads):
    def test_refused_before_the_date(self):
        self.reads(REFUSED, 'Adv for July 2026 salary', 'Adv July 2026 salary', 'Adv. 31 July 2026 salary',
                   'Deposit for July 2026 salary', 'EPF for July 2026 salary', 'KWSP bulan Julai 2026 gaji',
                   'Saguhati July 2026 gaji', 'Adv salary 31/07/2026')

    def test_a_per_cent_part_on_the_next_line_is_refused(self):
        self.reads(REFUSED, '31 July 2026 SALARY|50% ADV', '31 July 2026 SALARY|(50 %) Deposit')

    def test_a_deduction_on_another_line_never_refuses(self):
        self.reads(JULY, '31 July 2026 SALARY|EPF 165.00', 'EPF 165.00|31 July 2026 SALARY', '31 July 2026 SALARY|LESS EPF',
                   '31 July 2026 SALARY 1,500.00|KWSP 165.00', '31 July 2026 SALARY|2. Deposit 200.00')
        self.reads(NO_MONTH, 'Date Description Amount|31/07/2026 SALARY 1,500.00|31/07/2026 EPF 165.00')


@on_today
class ALongPageIsReadQuickly(SimpleTestCase):
    def test_twenty_thousand_characters(self):
        for unit in ('31/07/2026 salary ', 'Period 1/7/2026 - 31/7/2026|', 'SALARY|31/07/2026|', 'Date|Description|', 'Adv for ',
                     'JULY 2026|', '1-31/7/2026 ', 'posted '):
            text = _page('Date|Description|Amount|' + (unit * (20000 // len(unit) + 1))[:20000])
            with self.subTest(unit=unit):
                start = time.perf_counter()
                salary_genuineness(text, TODAY)
                voucher_period(text, TODAY)
                self.assertLess(time.perf_counter() - start, 8)
