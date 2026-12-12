"""Request #88 n88a (salary_doc 1.6.0): the owner's finding on a live upload. Its voucher describes the payment as
"31 July 2026 SALARY": the date comes BEFORE the wage word and there is no cue word, so 1.5.0 refused every page of it.
Gaji or Salary now counts with its date before or after the word, and the NEWEST voucher page decides the month, page 1
included. Aid, loans, claims and bonuses still do not count, nor does a date before "salary report" (1.5.0's own
date-after path is unchanged: `test_salary_voucher_two_paths`). The layout is the live one; every
name, number and amount is made up. No PII, no call of any kind."""
from django.test import SimpleTestCase

from apps.scholarship.genuineness.salary_doc import deciding_page, salary_genuineness, voucher_period, wage_line_month
from apps.scholarship.tests.test_salary_voucher_multipage import OFFICE, PAYSLIP, _join, on_today


def _page(desc='31 July 2026 SALARY', date='31/07/2026'):
    """One page of the live layout: the heading, the payee, the sum in words, then the table."""
    return (f'TEST COMPANY SDN BHD\nPAYMENT VOUCHER\nPV No: PV-0001\nDate: {date}\nPAY TO: TEST PAYEE\n'
            f'RINGGIT MALAYSIA: ONE THOUSAND FIVE HUNDRED ONLY\nAcc. No\nAcc. Type\nDescription\nAmount\n'
            f'600-000\nEXPENSES\n{desc}\n1,500.00\nTOTAL 1,500.00\nApproved by\nReceived by')


JULY, AUGUST, SEPTEMBER = _page(), _page('31 August 2026 SALARY', '31/08/2026'), _page('30 September 2026 SALARY',
                                                                                       '30/09/2026')


def _voucher(text):
    return bool(salary_genuineness(text)['markers'].get('voucher'))


@on_today
class TheOwnersSlip(SimpleTestCase):
    def test_page_1_alone_is_a_salary_voucher(self):
        r = salary_genuineness(JULY)
        self.assertEqual((r['status'], r['family']), ('suspect', 'informal'), r['reason'])
        self.assertTrue(r['markers']['voucher'])
        self.assertEqual(voucher_period(JULY), 'July 2026')

    def test_the_newest_of_three_pages_decides_in_any_order(self):
        for at, pages in ((3, (JULY, AUGUST, SEPTEMBER)), (2, (JULY, SEPTEMBER, AUGUST)), (3, (OFFICE, JULY, SEPTEMBER))):
            with self.subTest(at=at):
                text = _join(*pages)
                self.assertEqual(voucher_period(text), 'September 2026')
                self.assertEqual(salary_genuineness(text)['markers']['page'], at)
                self.assertEqual(deciding_page(text), SEPTEMBER)

    def test_page_1_decides_when_it_is_the_newest_or_ties(self):
        for text in (_join(SEPTEMBER, JULY, AUGUST), _join(SEPTEMBER, SEPTEMBER), _join(SEPTEMBER, OFFICE)):
            self.assertEqual(voucher_period(text), 'September 2026')
            self.assertIsNone(deciding_page(text))
            self.assertNotIn('page', salary_genuineness(text)['markers'])

    def test_an_undated_voucher_page_makes_the_earliest_voucher_page_decide(self):
        undated = _page('Payment of salary', 'Dated 31 July 2026')      # its wage line names no month
        self.assertTrue(_voucher(undated))
        self.assertEqual(voucher_period(_join(JULY, undated, SEPTEMBER)), 'July 2026')

    def test_a_payslip_on_page_1_still_decides(self):
        text = _join(PAYSLIP, SEPTEMBER)
        self.assertEqual(salary_genuineness(text), salary_genuineness(PAYSLIP))


#: (description, the pay month it must serve)
ACCEPTED = (
    ('31 July 2026 SALARY', (2026, 7)), ('31 JULAI 2026 GAJI', (2026, 7)), ('July 2026 Salary', (2026, 7)),
    ('Julai 2026 Gaji', (2026, 7)), ('31st July 2026 staff salary', (2026, 7)),
    ('1 July 2026 - 31 July 2026 SALARY', (2026, 7)), ('Julai 2026 bayaran gaji', (2026, 7)),
    ('07/2026 SALARY', (2026, 7)), ('Bulan 07/2026 gaji', (2026, 7)), ('Contract staff July 2026 salary', (2026, 7)),
    ('SALARY July 2026', (2026, 7)), ('GAJI Julai 2026', (2026, 7)), ('Gaji bulan Julai 2026', (2026, 7)),
    ('Salary 31 July 2026', (2026, 7)), ('Gaji 31 Julai 2026', (2026, 7)), ('Gaji 1-31 Julai 2026', (2026, 7)),
    ('31 July 2026\nSALARY', (2026, 7)), ('31 July\n2026 SALARY', (2026, 7)), ('31\nJulai 2026\nGAJI', (2026, 7)),
    ('31/07/2026 SALARY', (2026, 7)), ('31/7/2026 Gaji', (2026, 7)), ('31-07-2026 GAJI', (2026, 7)),
    ('31.07.2026 staff salary 1,500.00', (2026, 7)), ('Bagi 31/07/2026 gaji', (2026, 7)),
    ('SALARY\n31 July 2026', (2026, 7)), ('GAJI\nJulai 2026', (2026, 7)),
)
#: Not a wage paid: each has a voucher title, a payee, a month and an amount.
REFUSED = (
    '31 July 2026 SALARY ADVANCE', '31 July 2026 SALARY LOAN', '31 July 2026 SALARY CLAIM', '31 July 2026 SALARY BONUS',
    'Julai 2026 pinjaman gaji', 'Julai 2026 bantuan gaji', 'Julai 2026 bonus gaji', 'Julai 2026 tunggakan gaji',
    '31 July 2026 SALARY REPORT', 'July 2026 salary processing fee', 'July 2026 salary survey',
    '31 July 2026 OFFICE ITEMS', '31 July 2026 TRANSPORT', 'No. Gaji 12345', '31 July 2026 No. Gaji 12345',
    'Date 31 July 2026 salary', 'Ref 07/2026 SALARY', 'PV-07/2026 SALARY', '31/13/2026 SALARY',
    'PV-31/07/2026 SALARY', 'Ref 31/07/2026 SALARY', 'Date 31/07/2026 SALARY', 'Paid on 31/07/2026 SALARY',
    '1 07/2026 SALARY', '31/07/2026 SALARY REPORT', '31/07/2026 SALARY ADVANCE', '31/07/2026 OFFICE ITEMS',
    'Kontrak hingga 31 Julai 2026 gaji', 'Contract Jan 2026 to July 2026 salary',
)


@on_today
class TheDateMayComeBeforeOrAfterTheWageWord(SimpleTestCase):
    def test_accepted_with_its_own_month(self):
        for desc, month in ACCEPTED:
            with self.subTest(desc=desc):
                self.assertTrue(_voucher(_page(desc)))
                self.assertEqual(wage_line_month(_page(desc)), month)

    def test_refused(self):
        for desc in REFUSED:
            with self.subTest(desc=desc):
                r = salary_genuineness(_page(desc))
                self.assertEqual((r['status'], r['family']), ('not_salary', 'not_salary'))

    def test_a_month_after_the_word_always_wins_over_one_before(self):
        for desc in ('5 August 2026 Salary for July 2026', '05/08/2026 Salary for July 2026', 'PV-11/2026 Gaji bulan Julai 2026',
                     'August 2026\nGaji bulan Julai 2026'):
            with self.subTest(desc=desc):
                self.assertEqual(wage_line_month(_page(desc)), (2026, 7))

    def test_a_labelled_date_is_never_the_pay_month(self):
        for text in ('Date 31 July 2026 salary', 'Tarikh\n31 Julai 2026\nGaji', 'Dibayar 5 Ogos 2026 gaji',
                     'Paid on 5 August 2026 salary', 'Kontrak hingga Disember 2026 gaji', 'Tarikh 15/01/2026 gaji',
                     'Tarikh\n15/01/2026 gaji', 'DATE\nPARTICULARS\nAMOUNT\n15/01/2026 gaji', '15/01/2026\ngaji',
                     'SB/07/2026 gaji', 'salary paid 5 April 2026'):
            with self.subTest(text=text):
                self.assertIsNone(wage_line_month(text))

    def test_a_month_that_makes_no_sense_is_not_served(self):
        for desc in ('31 July 2031 SALARY', 'July 1999 SALARY'):
            with self.subTest(desc=desc):
                self.assertIsNone(wage_line_month(_page(desc)))
