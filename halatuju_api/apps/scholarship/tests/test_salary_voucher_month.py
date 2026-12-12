"""Request #88 v3a (salary_doc 1.5.0, unreleased): the pay month is the wage word's OWN month, up to the first stop
word (a date / reference word, a payment word or a contract word). A day number, an ordinal, "hb", a day range or an
amount is not a month and never blocks one; two months in the span are a pay period (the TD-807 house rule: the END
month within the cap, the FIRST month past it). A multi-page read where a qualifying page names no month decides on
the earliest qualifying page. Synthetic text only, no PII, no call of any kind."""
import datetime

from django.test import SimpleTestCase

from apps.scholarship.genuineness.salary_doc import deciding_page, salary_genuineness, voucher_period, wage_line_month
from apps.scholarship.tests.test_salary_voucher_multipage import OFFICE, TODAY, _join, on_today

#: A payment or contract month after the wage month: always the wage month (fix 1).
PAYMENT_OR_CONTRACT = ('Gaji bulan Mac 2026 dibayar April 2026',
                       'Salary for March 2026 paid in April 2026',
                       'Gaji bulan Mac 2026, kontrak hingga Disember 2027')
#: Day-dated payment months after "dibayar" / "paid" (fix 1).
DAY_FORMS = ('5 hb April 2026', '5 th April 2026', '5hb bulan April 2026', '5 hari bulan April 2026',
             '5-hb April 2026')
#: Wage months the old day guard dropped (fix 2), with the month each must give.
DAY_IN_THE_WAGE_LINE = (('Gaji bulan 1hb hingga 31hb Mac 2026', (2026, 3)),
                        ('Salary for 1st to 31st March 2026', (2026, 3)),
                        ('Gaji 1 - 31 Mac 2026', (2026, 3)),
                        ('Salary for 21 March - 20 April 2026', (2026, 4)),     # a pay period: the END month
                        ('Gaji minggu 2 April 2026', (2026, 4)),
                        ('Gaji RM1,200.00 April 2026', (2026, 4)))
_NAMES = {3: 'March', 4: 'April'}


def _voucher(desc):
    """A one-page voucher whose payment description is ``desc`` (a desc cue first, so every form qualifies)."""
    return f'PAYMENT VOUCHER\nPay to: Test Payee\nBayaran {desc}\nAmount RM1,500.00'


@on_today
class APaymentOrContractMonthIsNeverThePayMonth(SimpleTestCase):
    def test_the_payment_or_contract_month_is_cut_off(self):
        for desc in PAYMENT_OR_CONTRACT:
            with self.subTest(desc=desc):
                self.assertEqual(wage_line_month(desc), (2026, 3))
                self.assertTrue(salary_genuineness(_voucher(desc))['markers'].get('voucher'))
                self.assertEqual(voucher_period(_voucher(desc)), 'March 2026')                 # single page
                self.assertEqual(voucher_period(_join(OFFICE, _voucher(desc))), 'March 2026')  # a later page

    def test_every_day_form_after_dibayar_or_paid(self):
        for lead in ('Gaji bulan Mac 2026 dibayar', 'Salary for March 2026 paid'):
            for day in DAY_FORMS:
                desc = f'{lead} {day}'
                with self.subTest(desc=desc):
                    self.assertEqual(wage_line_month(desc), (2026, 3))
                    self.assertEqual(voucher_period(_voucher(desc)), 'March 2026')
                    self.assertEqual(voucher_period(_join(OFFICE, _voucher(desc))), 'March 2026')

    def test_the_wage_phrase_itself_is_never_cut(self):
        for desc, month in (('Bayaran gaji bulan Mac 2026', (2026, 3)),       # BAYARAN is not BAYAR
                            ('Wages paid for March 2026', (2026, 3)),         # "paid for" names the wage
                            ('Gaji dibayar bagi bulan April 2026', (2026, 4)),
                            ('Salary payment for March 2026', (2026, 3))):
            with self.subTest(desc=desc):
                self.assertEqual(wage_line_month(desc), month)

    def test_more_payment_and_contract_words_stop_the_line(self):
        for desc in ('Gaji Mac 2026 dibayar bulan April 2026', 'Salary for March 2026 credited 30 April 2026',
                     'Gaji Mac 2026 bayar pada 5 April 2026', 'Salary March 2026 payment on 5 April 2026',
                     'Salary for March 2026 contract until December 2027', 'Gaji Mac 2026 tamat Disember 2027',
                     'Salary for March 2026 pay date 2 April 2026'):
            with self.subTest(desc=desc):
                self.assertEqual(wage_line_month(desc), (2026, 3))

    def test_a_far_month_with_no_contract_word_is_not_a_period_end(self):
        """The TD-807 cap: a span wider than two months reads its FIRST month, never a far end."""
        self.assertEqual(wage_line_month('Gaji bulan Mac 2026 hingga Disember 2027'), (2026, 3))
        self.assertEqual(wage_line_month('Gaji Mac 2026 Jan 2026'), (2026, 3))      # backwards: the first month


@on_today
class ADayOrAnAmountNeverBlocksAMonth(SimpleTestCase):
    def test_the_wage_month_is_read(self):
        for desc, month in DAY_IN_THE_WAGE_LINE:
            with self.subTest(desc=desc):
                self.assertEqual(wage_line_month(desc), month)
                self.assertTrue(salary_genuineness(_voucher(desc))['markers'].get('voucher'))
                self.assertEqual(voucher_period(_voucher(desc)), f'{_NAMES[month[1]]} 2026')
                self.assertEqual(voucher_period(_join(OFFICE, _voucher(desc))), f'{_NAMES[month[1]]} 2026')

    def test_a_two_month_period_takes_the_end_month(self):
        for desc, month in (('Gaji 21 Mac - 20 April 2026', (2026, 4)), ('Gaji Dis 2025 - Jan 2026', (2026, 1)),
                            ('Salary 21 Dec 2025 to 20 Feb 2026', (2026, 2))):
            with self.subTest(desc=desc):
                self.assertEqual(wage_line_month(desc), month)

    def test_still_no_year_means_no_month(self):
        for desc in ('Gaji bulan 1hb hingga 31hb Mac', 'Gaji RM1,200.00 April', 'salary paid 5 April 2026'):
            with self.subTest(desc=desc):
                self.assertIsNone(wage_line_month(desc))


@on_today
class TheNewestDatedPageNeverBeatsAnUndatedOne(SimpleTestCase):
    def test_the_lead_example_serves_march_and_its_amount_page(self):
        cover = 'Kepada sesiapa yang berkenaan\nSurat iringan\nTest Payee'
        march = 'PAYMENT VOUCHER\nPay to: Test Payee\nBayaran gaji bulan 1hb hingga 31hb Mac 2026\nAmount RM1,500.00'
        january = 'PAYMENT VOUCHER\nPay to: Test Payee\nBeing payment of salary for January 2026\nAmount RM900.00'
        text = _join(cover, march, january)
        self.assertEqual(voucher_period(text), 'March 2026')
        self.assertEqual(salary_genuineness(text)['markers']['page'], 2)

    def test_an_undated_qualifying_page_makes_the_earliest_page_decide(self):
        undated = _voucher('gaji bulan Mac')                     # a voucher, but its wage line names no year
        january = _voucher('gaji bulan Januari 2026')
        self.assertIsNone(wage_line_month(undated))
        self.assertTrue(salary_genuineness(undated)['markers'].get('voucher'))
        text = _join(OFFICE, undated, january)
        self.assertEqual(salary_genuineness(text)['markers']['page'], 2)   # never ranked below the older page
        self.assertEqual(voucher_period(text), '')                         # no month: the AI's period stays
        text = _join(OFFICE, january, undated)
        self.assertEqual(salary_genuineness(text)['markers']['page'], 2)   # the earliest decides, on order alone
        self.assertEqual(voucher_period(text), 'January 2026')

    def test_a_newer_page_beats_a_voucher_on_page_1(self):
        """n88a (owner, 13 Dec 2026): a January voucher on page 1 with March on page 2 serves March."""
        text = _join(_voucher('gaji bulan Januari 2026'), _voucher('gaji bulan Mac 2026'))
        self.assertEqual(voucher_period(text), 'March 2026')
        self.assertEqual(salary_genuineness(text)['markers']['page'], 2)


#: v4a (H1): a month on the wage line, then a payment date or a received / issued / settled month with no range word
#: JOINING the two: always the wage word's own month, March 2026.
NOT_A_PERIOD = ('Bayaran gaji Mac 2026 pada 5 April 2026', 'Bayaran gaji Mac 2026, 5 April 2026',
                'Gaji bulan Mac 2026 sebanyak RM1,500.00 pada 5 April 2026',
                'Gaji bulan Mac 2026 (bayaran 5 April 2026)',
                'Gaji Mac 2026 bayaran 5 April 2026', 'Gaji Mac 2026 bertarikh 5 April 2026',
                'Gaji Mac 2026 dimasukkan ke akaun pada 5 April 2026', 'Gaji Mac 2026 diterima 5 April 2026',
                'Gaji Mac 2026 Cheque 123456 5 April 2026', 'Gaji Mac 2026 RM1,500 5 April 2026',
                'Gaji Mac 2026 05 Apr 2026', 'Salary for March 2026 5 April 2026',
                'Salary for March 2026 on 5 April 2026',
                'Salary March 2026 transferred 5 April 2026', 'Salary March 2026 disbursed on 5 April 2026',
                'Salary March 2026 released on 5 April 2026', 'Salary March 2026 remitted 5 April 2026',
                'Salary March 2026 received on 5 April 2026', 'Salary March 2026 issued 5 April 2026',
                'Salary March 2026 due 5 April 2026', 'Salary March 2026 Pay on 5 April 2026',
                'Salary March 2026 settled April 2026', 'Gaji Mac 2026 dikeluarkan April 2026',
                'Gaji Mac 2026 diserahkan April 2026', 'Gaji Mac 2026 diproses April 2026')
#: v4a traps: a sign or a range word on the line that does NOT join the two months. "Gaji Mac 2026 - 5 April 2026"
#: is a month, then a full payment date: a dash before a day counts only when the first month has a day too.
JOIN_TRAPS = ('Gaji Mac 2026 - 5 April 2026', 'Gaji Mac 2026 dibayar 05-04-2026', 'Gaji Mac 2026 5/4/2026',
              'Gaji Mac 2026 dimasukkan ke akaun 5 April 2026')
#: v4a: a range word joining two months, and the month each gives (the TD-807 house rule).
JOINED = (('Gaji Mac 2026 - Jan 2027', (2026, 3)),                 # wider than 2 months: the first
          ('Gaji 21 March - 20 April 2026', (2026, 4)), ('Gaji Dis 2025 - Jan 2026', (2026, 1)),
          ('Gaji Disember 2025 hingga Februari 2026', (2026, 2)), ('Gaji Disember 2025 hingga Mac 2026', (2025, 12)),
          ('Gaji 1hb Mac hingga 31hb Mac 2026', (2026, 3)), ('Gaji 1hb Dis 2025 hingga 31hb Jan 2026', (2026, 1)),
          ('Gaji March to April 2026', (2026, 4)), ('Gaji Dis 2025 – Jan 2026', (2026, 1)),
          ('Gaji Dis 2025/Jan 2026', (2026, 1)), ('Gaji Dis 2025 sehingga Jan 2026', (2026, 1)),
          ('Gaji Dis 2025 sampai Jan 2026', (2026, 1)), ('Gaji Dis 2025 ke Jan 2026', (2026, 1)),
          ('Gaji Dis 2025 dan Jan 2026', (2026, 1)), ('Gaji Dis 2025 & Jan 2026', (2026, 1)),
          ('Salary Dec 2025 until Jan 2026', (2026, 1)), ('Salary 21 Dec 2025 to 20 Feb 2026', (2026, 2)))


@on_today
class TwoMonthsAreAPeriodOnlyWhenARangeWordJoinsThem(SimpleTestCase):
    def test_a_payment_date_after_the_wage_month_is_never_the_pay_month(self):
        for desc in NOT_A_PERIOD + JOIN_TRAPS:
            with self.subTest(desc=desc):
                self.assertEqual(wage_line_month(desc), (2026, 3))
                self.assertEqual(voucher_period(_voucher(desc)), 'March 2026')
                self.assertEqual(voucher_period(_join(OFFICE, _voucher(desc))), 'March 2026')

    def test_a_joined_range_follows_the_house_rule(self):
        for desc, month in JOINED:
            with self.subTest(desc=desc):
                self.assertEqual(wage_line_month(desc), month)

    def test_the_join_must_sit_between_the_two_months(self):
        """A range word elsewhere on the line, or a word beside the join, is not a period."""
        for desc in ('Gaji Mac 2026 akaun - April 2026', 'Gaji Mac 2026 - akaun April 2026',
                     'Gaji Mac 2026 ke akaun April 2026', 'Gaji ke Mac 2026 akaun April 2026'):
            with self.subTest(desc=desc):
                self.assertEqual(wage_line_month(desc), (2026, 3))


@on_today
class ALaterPageWithAPaymentDateDoesNotOutrankTheNewestWageMonth(SimpleTestCase):
    def test_the_newest_wage_month_and_its_own_page_win(self):
        feb = 'PAYMENT VOUCHER\nPay to: Test Payee\nBayaran gaji Feb 2026 pada 5 Mac 2026\nAmount RM900.00'
        mar = 'PAYMENT VOUCHER\nPay to: Test Payee\nBayaran gaji Mac 2026\nAmount RM1,500.00'
        text = _join(OFFICE, feb, mar)
        self.assertEqual(wage_line_month(feb), (2026, 2))
        self.assertEqual(voucher_period(text), 'March 2026')
        self.assertEqual(salary_genuineness(text)['markers']['page'], 3)
        self.assertEqual(deciding_page(text), mar)                 # the amount is read from page 3: RM1,500.00


#: v5a: (wage line, the pay month it gives on TODAY, 12 December 2026). An amount is never a year, and a month after
#: the current one or more than 5 years before it is dropped before any choice between months.
MAKES_SENSE = (('Gaji Mac 2000.00', None), ('Gaji Mac 2085.50', None), ('Gaji Julai 1950/-', None),
               ('Gaji Julai 1950 /-', None), ('Gaji 10 2050.00', None), ('Gaji Mac 2026.00', None),
               ('Gaji Mac 2025/-', None), ('Gaji Mac 2025 /-', None), ('Gaji 10 2025.00', None),
               ('Gaji Mac 2025.00/-', None), ('Gaji Mac RM2026.00', None), ('Gaji Mac 2000', None),
               ('Gaji Mac 2025 .00', None), ('Gaji Mac 2025. 00', None), ('Gaji Mac 2025 . 00', None),    # v5b: spaced
               ('Gaji Mac 2025,00', None), ('Gaji Mac 2025-00', None), ('Gaji 10 2025 .00', None),
               ('Gaji Mac 2025 .00 April 2026', (2026, 4)),
               ('Gaji Mac 1900.00 April 2026', (2026, 4)), ('Gaji Mac 2025.00 April 2026', (2026, 4)),
               ('Gaji Mac 2026 2025.00', (2026, 3)), ('Gaji April 2026 Mac 2090', (2026, 4)),
               ('Gaji bulan Mac 2026, kontrak gaji hingga Disember 2027', (2026, 3)),
               ('Gaji Dis 2026 - Jan 2027', (2026, 12)),
               ('Gaji Mac 2090.00\nGaji Februari 2026', (2026, 2)))             # a sane month elsewhere on the page
#: Real dates the amount rule must never touch.
REAL_DATES = (('Gaji Mac 2026.', (2026, 3)), ('Gaji 03/2026', (2026, 3)), ('Gaji 03/2026.', (2026, 3)),
              ('Gaji Mac 2026/April 2026', (2026, 4)), ('Gaji Mac 2026 - April 2026', (2026, 4)),
              ('Gaji Mac 2026. RM2,000.00', (2026, 3)), ('Gaji Mac 2026.05/04/2026', (2026, 3)),
              ('Gaji Mac 2026 RM 1950/-', (2026, 3)), ('Gaji Mac 2026, 001234', (2026, 3)),
              ('Gaji Mac 2026 - 05/04/2026', (2026, 3)), ('Gaji Mac 2026, 00:30', (2026, 3)))


class ThePayMonthMustMakeSense(SimpleTestCase):
    def test_an_amount_or_a_senseless_month_is_never_the_pay_month(self):
        for desc, month in MAKES_SENSE + REAL_DATES:
            with self.subTest(desc=desc):
                self.assertEqual(wage_line_month(desc, today=TODAY), month)

    def test_the_window_is_the_current_month_and_five_years_back(self):
        for desc, month in (('Gaji Disember 2026', (2026, 12)), ('Gaji 12/2026', (2026, 12)),      # the current month
                            ('Gaji Januari 2027', None), ('Gaji 01/2027', None),                   # next month
                            ('Gaji Disember 2021', (2021, 12)), ('Gaji November 2021', None)):     # 5 years, and past it
            with self.subTest(desc=desc):
                self.assertEqual(wage_line_month(desc, today=TODAY), month)
        self.assertEqual(wage_line_month('Gaji Januari 2027', today=datetime.date(2027, 1, 1)), (2027, 1))

    def test_the_default_date_is_read_at_the_call(self):
        with on_today:
            self.assertIsNone(wage_line_month('Gaji Januari 2027'))
            self.assertEqual(wage_line_month('Gaji Disember 2026'), (2026, 12))

    def test_an_amount_never_wins_the_page_choice(self):
        march, amount = _voucher('gaji bulan Mac 2026'), _voucher('Gaji Januari 2090.00')
        self.assertTrue(salary_genuineness(amount, today=TODAY)['markers'].get('voucher'))     # still a voucher page
        text = _join(OFFICE, march, amount)
        self.assertEqual(deciding_page(text, today=TODAY), march)
        self.assertEqual(salary_genuineness(text, today=TODAY)['markers']['page'], 2)
        self.assertEqual(voucher_period(text, today=TODAY), 'March 2026')

    def test_a_rejected_month_serves_no_period(self):
        for desc in ('Gaji Mac 2000.00', 'Gaji Julai 1950/-', 'Gaji Januari 2027'):
            with self.subTest(desc=desc):
                self.assertEqual(voucher_period(_voucher(desc), today=TODAY), '')


#: v5b: (wage lines of pages 2, 3, ..., the page that decides on TODAY, the month served). A too-old month ranks its
#: page as the oldest and is never served; a page with only a future month, or an amount as the year, stays undated.
PAGE_SETS = ((('Gaji Mac 2019', 'Gaji Mac 2026'), 3, 'March 2026'),              # the old page first
             (('Gaji Mac 2026', 'Gaji Mac 2019'), 2, 'March 2026'),              # the old page last
             (('Gaji Oktober 2021', 'Gaji Mac 2026'), 3, 'March 2026'),          # just past the 5 years
             (('Gaji Mac 2018', 'Gaji Mac 2019'), 3, ''),                        # all too old: the newest, none served
             (('Gaji Mac 2019', 'Gaji Mac 2018'), 2, ''),
             (('Gaji Mac 2019', 'Gaji bulan Mac', 'Gaji Mac 2026'), 2, ''),      # an undated page: the earliest
             (('Gaji Januari 2027', 'Gaji Mac 2026'), 2, ''),                    # only a future month: undated
             (('Gaji Mac 2019.00', 'Gaji Mac 2026'), 2, ''),                     # an amount: undated
             (('Gaji Mac 2019 .00', 'Gaji Mac 2026'), 2, ''))


class ATooOldPageRanksOldestNotUndated(SimpleTestCase):
    def test_the_page_that_decides_and_the_month_served(self):
        for descs, page, period in PAGE_SETS:
            with self.subTest(descs=descs):
                pages = [_voucher(d) for d in descs]
                text = _join(OFFICE, *pages)
                self.assertEqual(salary_genuineness(text, today=TODAY)['markers']['page'], page)
                self.assertEqual(deciding_page(text, today=TODAY), pages[page - 2])
                self.assertEqual(voucher_period(text, today=TODAY), period)
