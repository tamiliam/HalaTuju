"""Request #88 v2a (salary_doc 1.5.0), review round 1: a multi-page salary read is decided PAGE BY PAGE. Page 1 decides
as 1.4.0 did on page 1 alone, unless it reads not_salary or (1.6.0, n88a) is itself a payment voucher: then the newest
page that reads, on its own, as an informal payment voucher decides. The served month is the one named IN the deciding page's wage line. Synthetic text only,
no PII, no call of any kind."""
import datetime
from unittest import mock

from django.test import SimpleTestCase
from django.utils import timezone

from apps.scholarship.genuineness.salary_doc import (PAGE_BREAK, deciding_page, first_page, salary_genuineness,
                                                     voucher_period, wage_line_month)
from apps.scholarship.tests.test_salary_voucher import _DASH_MONTH, _EN, _MS, _NUMERIC, _RECEIVED

#: v5a: a pay month must make sense on TODAY, so every test that reads one fixes the date (shared by the voucher tests).
TODAY = datetime.date(2026, 12, 12)
on_today = mock.patch.object(timezone, 'localdate', new=mock.Mock(return_value=TODAY))


def _voucher(desc='Being payment of salary for March 2026', extra=''):
    return f'PAYMENT VOUCHER\nPay to: Test Payee\n{desc}\n{extra}Amount RM1,000.00'


OFFICE = _voucher('Being payment of office items for January 2026')          # no wage word: not a voucher
TRANSFER = 'DUITNOW TRANSFER SUCCESSFUL\nRecipient: Test Payee\nAmount RM1,000.00\n12 March 2026'
IC_PAGE = 'KAD PENGENALAN\nMALAYSIA\nWARGANEGARA\nJABATAN PENDAFTARAN NEGARA\nTest Payee'
BONUS = _voucher('Being payment of bonus for December 2025')
DECLARATION = 'AKUAN PENDAPATAN\nSaya dengan ini mengaku pendapatan saya RM900 sebulan\nTest Payee'
PAYSLIP = ('SLIP GAJI\nNama: Test Earner\nGaji Pokok 2,000.00\nKWSP 220.00\nPERKESO 9.75\nEIS 3.90\n'
           'Gaji Bersih 1,766.35\nBulan: Mac 2026')
INFORMAL = 'SLIP GAJI\nNama: Test Earner\nGaji Pokok 1,500.00\nGaji Bersih 1,500.00\nBulan: Mac 2026'
LHDN = 'LEMBAGA HASIL DALAM NEGERI LHDN\nKWSP 220.00\nPERKESO 9.75\nPCB 50.00\nEIS 3.90'
JANM = 'JABATAN AKAUNTAN NEGARA MALAYSIA\nE-PENYATA GAJI\nJANM\nGRED N19'
EPF = 'KUMPULAN WANG SIMPANAN PEKERJA\nPENYATA AHLI\nCaruman Ahli 2026\nNo. Ahli 00000000'


def _join(*pages):
    return PAGE_BREAK.join(pages)


def _fam(text):
    r = salary_genuineness(text)
    return r['status'], r['family']


@on_today
class PageOneDecidesAsBefore(SimpleTestCase):
    def test_a_later_voucher_page_decides_only_when_page_1_is_not_salary(self):
        text = _join(OFFICE, OFFICE, _voucher())
        self.assertEqual(_fam(OFFICE), ('not_salary', 'not_salary'))
        r = salary_genuineness(text)
        self.assertEqual((r['status'], r['family']), ('suspect', 'informal'), r['reason'])
        self.assertTrue(r['markers']['voucher'])
        self.assertEqual(r['markers']['page'], 3)          # the deciding page's own markers, and which page
        self.assertEqual(r['markers']['wage'], 0)
        self.assertEqual(voucher_period(text), 'March 2026')
        self.assertEqual(deciding_page(text), _voucher())

    def test_page_1_decided_leaves_no_deciding_later_page(self):
        for text in (_join(_voucher(), OFFICE), _join(PAYSLIP, _voucher()), _voucher()):
            with self.subTest(text=text[:20]):
                self.assertIsNone(deciding_page(text))
                self.assertNotIn('page', salary_genuineness(text)['markers'])

    def test_first_page(self):
        self.assertEqual(first_page(_join(PAYSLIP, EPF)), PAYSLIP)
        self.assertEqual(first_page(PAYSLIP), PAYSLIP)
        self.assertEqual(first_page(None), '')


@on_today
class AnotherPageNeverRefusesRaisesOrLowers(SimpleTestCase):
    def test_a_voucher_plus_a_transfer_page(self):
        for text in (_join(_voucher(), TRANSFER), _join(TRANSFER, _voucher())):
            with self.subTest(first=text[:8]):
                self.assertEqual(_fam(text), ('suspect', 'informal'))
                self.assertEqual(voucher_period(text), 'March 2026')

    def test_a_voucher_plus_an_ic_page(self):
        for text in (_join(_voucher(), IC_PAGE), _join(IC_PAGE, _voucher())):
            with self.subTest(first=text[:8]):
                self.assertEqual(_fam(text), ('suspect', 'informal'))

    def test_a_voucher_plus_a_bonus_page(self):
        self.assertEqual(_fam(BONUS), ('not_salary', 'not_salary'))
        for text in (_join(_voucher(), BONUS), _join(BONUS, _voucher())):
            with self.subTest(first=text[:30]):
                self.assertEqual(_fam(text), ('suspect', 'informal'))
                self.assertEqual(voucher_period(text), 'March 2026')     # never the bonus page's month

    def test_a_payslip_plus_an_epf_page_stays_the_payslip(self):
        self.assertEqual(_fam(_join(PAYSLIP, EPF)), ('genuine', 'private'))

    def test_a_private_payslip_plus_a_declaration_page_stays_genuine_private(self):
        self.assertEqual(_fam('\n'.join([PAYSLIP, DECLARATION])), ('suspect', 'declaration'))   # one page: as 1.4.0
        self.assertEqual(_fam(_join(PAYSLIP, DECLARATION)), ('genuine', 'private'))

    def test_an_informal_slip_is_not_raised_by_an_lhdn_or_janm_page(self):
        for other, whole in ((LHDN, 'private'), (JANM, 'govt')):
            with self.subTest(other=other[:10]):
                self.assertEqual(_fam('\n'.join([INFORMAL, other]))[1], whole)     # as ONE page it would be
                self.assertEqual(_fam(_join(INFORMAL, other)), ('suspect', 'informal'))
                self.assertEqual(voucher_period(_join(INFORMAL, other)), '')

    def test_a_not_a_voucher_marker_counts_only_on_its_own_page(self):
        """The NOT clause is per page: on the voucher page it refuses; on another page it does not."""
        refused = _voucher(extra='Overtime RM100.00\n')       # a not-wage word: only the voucher NOT clause reads it
        self.assertEqual(_fam(refused), ('not_salary', 'not_salary'))
        self.assertEqual(_fam(_join(OFFICE, refused)), ('not_salary', 'not_salary'))
        self.assertEqual(_fam(_join(OFFICE, _voucher(), 'Overtime claim sheet\nOvertime RM100.00')),
                         ('suspect', 'informal'))

    def test_no_page_may_borrow_a_part_from_another(self):
        text = _join('PAYMENT VOUCHER\nPay to: Test Payee\nAmount RM1,000.00',
                     'PAYMENT VOUCHER\nBeing payment of salary for March 2026')
        self.assertEqual(_fam(text), ('not_salary', 'not_salary'))
        self.assertEqual(voucher_period(text), '')

    def test_a_statutory_payslip_is_unchanged_and_gets_no_voucher_period(self):
        for text in (PAYSLIP, _join(PAYSLIP, PAYSLIP.replace('Mac', 'April'))):
            with self.subTest(pages=text.count('\f') + 1):
                self.assertEqual(_fam(text), ('genuine', 'private'))
                self.assertEqual(voucher_period(text), '')


@on_today
class TheMonthIsTheWageLines(SimpleTestCase):
    def test_a_reference_number_is_never_the_month(self):
        for text in ('BAUCAR BAYARAN\nNo. PV/12/2026\nBayar kepada: Test Payee\nGaji bulan Mac 2026\nJumlah RM 950.00',
                     'BAUCAR BAYARAN\nBayar kepada: Test Payee\nGaji bulan Mac 2026 PV/12/2026\nJumlah RM 950.00',
                     'BAUCAR BAYARAN\nBayar kepada: Test Payee\nPV-11/2026 Gaji bulan Mac 2026\nJumlah RM 950.00'):
            with self.subTest(text=text[15:50]):
                self.assertEqual(_fam(text), ('suspect', 'informal'))
                self.assertEqual(voucher_period(text), 'March 2026')

    def test_a_wage_line_without_a_year_serves_no_month_and_a_date_line_never_does(self):
        text = 'BAUCAR BAYARAN\nBayar kepada: Test Payee\nGaji bulan Mac\nTarikh April 2026\nJumlah RM 950.00'
        self.assertEqual(_fam(text), ('suspect', 'informal'))
        self.assertEqual(voucher_period(text), '')            # the AI's period stays
        same_line = 'BAUCAR BAYARAN\nBayar kepada: Test Payee\nGaji bulan Mac Tarikh 5 April 2026\nRM 950.00'
        self.assertEqual(voucher_period(same_line), '')

    def test_a_day_dated_month_in_the_wage_line_is_a_payment_date_never_the_pay_month(self):
        for desc in ('Being payment of salary for March 2026 paid on 5 April 2026',
                     'Salary for March 2026 credited 30 April 2026',
                     'Being payment of salary for March 2026 paid on 5th April 2026',
                     'Bayaran gaji bulan Mac 2026 dibayar pada 5hb April 2026',
                     'Bayaran gaji bulan Mac 2026 dibayar 5 haribulan April 2026'):
            with self.subTest(desc=desc):
                self.assertEqual(wage_line_month(desc), (2026, 3))
                self.assertEqual(voucher_period(_join(OFFICE, _voucher(desc))), 'March 2026')
        for only_a_date in ('salary paid 5 April 2026', 'gaji dibayar 5hb April 2026', 'salary paid 21st April 2026',
                            'gaji dibayar 5 haribulan April 2026'):
            with self.subTest(only_a_date=only_a_date):
                self.assertIsNone(wage_line_month(only_a_date))      # its only month is day-dated: no override

    def test_two_months_in_one_wage_line_take_the_latest(self):
        self.assertEqual(wage_line_month('Gaji bulan Mac 2026 dan April 2026'), (2026, 4))
        self.assertEqual(wage_line_month('Bayaran gaji Dis 2025 - Jan 2026'), (2026, 1))

    def test_december_to_january_rolls_over_by_year_then_month(self):
        text = _join(OFFICE, _voucher('Gaji bulan Jan 2026'), _voucher('Gaji bulan Dis 2025'))
        self.assertEqual(voucher_period(text), 'January 2026')
        self.assertEqual(deciding_page(text), _voucher('Gaji bulan Jan 2026'))

    def test_a_tie_keeps_the_earlier_page(self):
        first, second = _voucher('Gaji bulan Mac 2026'), _voucher('Being payment of salary for March 2026')
        text = _join(OFFICE, first, second)
        self.assertEqual(salary_genuineness(text)['markers']['page'], 2)
        self.assertEqual(deciding_page(text), first)

    def test_the_latest_qualifying_page_wins_whatever_the_order(self):
        text = _join(OFFICE, _voucher('Being payment of salary for April 2026'), _voucher('Gaji bulan Feb 2026'))
        self.assertEqual(voucher_period(text), 'April 2026')
        later_office = _join(OFFICE, _voucher('Gaji bulan Feb 2026'),
                             _voucher('Being payment of office items for May 2026'))
        self.assertEqual(voucher_period(later_office), 'February 2026')   # no wage word: its month never counts

    def test_a_numeric_month_only_right_after_the_wage_word(self):
        self.assertEqual(wage_line_month('Wages 03/2026'), (2026, 3))
        self.assertEqual(wage_line_month('Bayaran gaji bulan 04-2026'), (2026, 4))
        self.assertIsNone(wage_line_month('Gaji RM800.00 03/2026'))
        self.assertIsNone(wage_line_month('Gaji 15/01/2026'))
        self.assertIsNone(wage_line_month('No. Gaji 03/2026 Mac 2026'))

    def test_every_single_page_voucher_serves_its_wage_line_month(self):
        for text, month in ((_EN, 'March 2026'), (_MS, 'March 2026'), (_NUMERIC, 'March 2026'),
                            (_RECEIVED, 'April 2026'), (_DASH_MONTH, 'April 2026')):
            with self.subTest(text=text[:20]):
                self.assertTrue(salary_genuineness(text)['markers']['voucher'])
                self.assertEqual(voucher_period(text), month)
