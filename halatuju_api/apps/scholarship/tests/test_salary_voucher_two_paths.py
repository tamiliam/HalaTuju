"""TD-978 (request #88 n88a, salary_doc 1.6.0): the two paths of the payment-voucher rule side by side.

  * DATE AFTER the wage word is 1.5.0's path: everything it accepted is accepted, with the same month, also beside a word
    that names something else. The expected values below were read from the 1.5.0 code itself.
  * DATE FIRST is new and narrow: it never serves the document's date for the wage's own month, never reads the wage word
    of a voucher title, never takes a labelled date, and accepts only a wage paid.

Every sample goes through the public functions. Made-up layouts and numbers, no PII, no call of any kind."""
import time
from itertools import product

from django.test import SimpleTestCase

from apps.scholarship.genuineness.salary_doc import salary_genuineness, score_family, voucher_period, wage_line_month
from apps.scholarship.tests.test_salary_voucher_multipage import _join, on_today


def _page(desc, title='PAYMENT VOUCHER'):
    """``desc`` and ``title``: `|` is a line break."""
    return (f'TEST COMPANY\n{title}\nPV No: PV-0001\nDate: 05/08/2026\nPAY TO: TEST PAYEE\n{desc}\nRM1,500.00\n'
            f'Approved by').replace('|', '\n')


def _read(text):
    """(is it a voucher, the pay month served)"""
    r = salary_genuineness(text)
    voucher = bool(r['markers'].get('voucher'))
    assert (r['status'], r['family']) == (('suspect', 'informal') if voucher else ('not_salary', 'not_salary')), r
    return voucher, voucher_period(text)


REFUSED, NO_MONTH = (False, ''), (True, '')

#: What 1.5.0 reads of each: (description, month; '' = a voucher whose month stays the AI's).
AS_IN_1_5_0 = (
    ('Being payment of salary service crew for March 2026', 'March 2026'),
    ('Being payment of salary Account Assistant for March 2026', 'March 2026'),
    ('Description: Salary Account Executive March 2026', 'March 2026'),
    ('Bayaran gaji system operator Mac 2026', 'March 2026'),
    ('Payment of wages training assistant March 2026', 'March 2026'),
    ('Akaun: Gaji bulan Mac 2026', 'March 2026'),
    ('Kod Akaun Gaji bulan Mac 2026', 'March 2026'),
    ('Payment for salary acc no 12345 March 2026', ''),
    ('Salary Account Clerk March 2026|Salary Feb 2026', 'March 2026'),
    ('Payment for salary report July 2026', 'July 2026'),
    ('Bayaran akaun gaji Julai 2026', 'July 2026'),
    ('Yuran laporan gaji Julai 2026', 'July 2026'),
    ('Being payment of salary paid on 5 April 2026', ''),
    ('Payment of salary 21 Dec 2025 to 20 Feb 2026', 'February 2026'),
    ('Salary for March 2026 - 5 April 2026', 'March 2026'),
)
#: Words that name something else, or a job: on 1.5.0's path none of them changes the reading.
_CUES = ('Being payment of', 'Payment for', 'Bayaran', 'Description:')
_WAGES = ('salary', 'gaji', 'wages')
_BESIDE = ('report', 'processing', 'fee', 'survey', 'audit', 'tax', 'recovery', 'caruman', 'payroll', 'software',
           'insurance', 'account', 'system', 'service crew', 'account clerk', 'training assistant', 'office staff')


@on_today
class TheDateAfterPathIsAsIn150(SimpleTestCase):
    def test_each_sample_keeps_its_reading(self):
        for desc, month in AS_IN_1_5_0:
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), (True, month))

    def test_a_word_beside_the_wage_word_changes_nothing(self):
        for cue, wage, beside in product(_CUES, _WAGES, _BESIDE):
            for desc in (f'{cue} {wage} {beside} for March 2026', f'{cue} {wage} {beside} Mac 2026'):
                with self.subTest(desc=desc):
                    self.assertEqual(_read(_page(desc)), (True, 'March 2026'))


@on_today
class TheWagesOwnMonthIsNeverReplaced(SimpleTestCase):
    def test_a_month_without_its_year_leaves_the_ai_month(self):
        for desc in ('5 Ogos 2026 Gaji bulan Julai', '5 Ogos 2026|Gaji bulan Julai', '5 Ogos 2026|Gaji|bulan Julai',
                     '5 August 2026 Salary for the month of July', '5 Ogos 2026 Gaji Julai',
                     '5 Ogos 2026 Gaji kakitangan bulan Julai', '5 August 2026 SALARY|(JULY)',
                     '5 August 2026 SALARY|JULY 2026', '5 August 2026|SALARY|JULY 2026',
                     '5 August 2026 SALARY|Month: July 2026', '5 Ogos 2026 GAJI|Bulan: Julai'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), NO_MONTH)

    def test_a_date_column_is_the_documents_date(self):
        for desc in ('DATE|PARTICULARS|AMOUNT|5 August 2026|Salary for the month of July',
                     'DATE|PARTICULARS|AMOUNT|5 August 2026|SALARY', 'DATE PARTICULARS AMOUNT|5 August 2026 SALARY',
                     'TARIKH|BUTIRAN|JUMLAH|5 Ogos 2026|GAJI'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), NO_MONTH)       # still a wage voucher (review round 3)
        self.assertEqual(_read(_page('PARTICULARS|AMOUNT|31 July 2026 SALARY')), (True, 'July 2026'))

    def test_the_page_choice_does_not_use_the_documents_date(self):
        august, july = _page('Gaji bulan Ogos 2026'), _page('5 September 2026 Gaji bulan Julai')
        self.assertEqual(voucher_period(_join(august, july)), 'August 2026')
        self.assertNotIn('September', voucher_period(_join(july, august)))


@on_today
class TheWageWordOfATitleTakesNoDate(SimpleTestCase):
    def test_no_month_from_the_title(self):
        for title, desc in (('BAUCAR GAJI|5 Ogos 2026', 'Gaji bulan Julai'),
                            ('5 August 2026|SALARY VOUCHER', 'Being payment of salary|Month: July 2026'),
                            ('5 Ogos 2026|BAUCAR GAJI', 'Bayaran gaji'), ('5 Ogos 2026 BAUCER GAJI', 'Bayaran gaji'),
                            ('BAUCAR|GAJI|5 Ogos 2026', 'Bayaran gaji'), ('5 August 2026|SALARY|VOUCHER', 'Payment of salary'),
                            ('5 August 2026 SALARY VOUCHER', 'Payment of salary')):
            with self.subTest(title=title):
                self.assertEqual(_read(_page(desc, title)), NO_MONTH)

    def test_a_title_alone_is_not_a_description(self):
        for title in ('5 August 2026|SALARY VOUCHER', '5 August 2026 SALARY VOUCHER', 'BAUCAR GAJI|5 Ogos 2026'):
            with self.subTest(title=title):
                self.assertIsNone(wage_line_month(_page('Office items', title)))


@on_today
class TheDateFirstPathIsNarrow(SimpleTestCase):
    def test_not_a_wage_paid(self):
        for desc in ('31 July 2026 Salary voucher book x 10', '31 July 2026 Salary payroll software',
                     'Account: Wages|5 July 2026|Petrol and toll', 'July 2026 salary audit', 'July 2026 salary tax',
                     'July 2026 salary bank charges', 'July 2026 salary overpayment', 'July 2026 salary recovery',
                     'Julai 2026 gaji caruman', '31 July 2026|Salary payroll software', '31 July 2026 SALARY|AUDIT FEE',
                     'Audit fee for July 2026 salary', '31 July 2026 salary widget'):      # the last: a word on no list
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), REFUSED)

    def test_a_labelled_date_is_not_the_pay_month(self):
        labels = ('Received', 'Issued', 'Payment', 'Diterima', 'Tarikh bayaran', 'Tarikh Baucar', 'Tarikh', 'Date',
                  'Payment date', 'Paid on', 'Dibayar', 'Cheque date', 'Printed on', 'Approved by', 'Due', 'Ref', 'PV No',
                  'Contract until', 'Contract ends', 'Kontrak hingga')
        for label, join, wage in product(labels, (' ', '|'), ('Salary', 'gaji')):
            desc = f'{label}{join}5 August 2026{join}{wage}'
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), REFUSED)
        for desc in ('PV No|07/2026|Salary', '1|2026 SALARY', '1. 2026 SALARY'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), REFUSED)

    def test_what_still_counts(self):
        for desc in ('31 July 2026 SALARY', '31 Julai 2026 GAJI', '31 July 2026 SALARY RM1,500.00',
                     '31 July 2026 SALARY 1,500.00', '31 July 2026|SALARY', 'SALARY|31 July 2026', 'July 2026|Staff salary',
                     '31 July 2026 salary for TEST PAYEE', '31 July 2026 SALARY|Voucher No: 12'):
            with self.subTest(desc=desc):
                self.assertEqual(_read(_page(desc)), (True, 'July 2026'))


@on_today
class OneLongLineIsReadInLinearTime(SimpleTestCase):
    def test_fifty_thousand_characters(self):
        """About 0.2 s of processor time each; the shape before this fix took 64 to 149 s. Processor time, not the clock,
        so a busy machine does not fail it."""
        for unit in ('SALARY ', 'GAJI 1 HINGGA 31 ', '31 July 2026 SALARY ', 'SALARY JULY 2026 - '):
            text = _page((unit * (50_000 // len(unit) + 1))[:50_000])
            with self.subTest(unit=unit):
                began = time.process_time()
                score_family(text)
                voucher_period(text)
                self.assertLess(time.process_time() - began, 8)
