"""Request #88 Part 2, Rule 1 (salary_doc 1.4.0): a salary PAYMENT VOUCHER is an informal payslip — never a
formal family, never an EPF statement; other payment documents never become one. Synthetic text only, no PII."""
from django.test import SimpleTestCase, TestCase

from apps.scholarship.genuineness.salary_doc import MODEL_VERSION, salary_genuineness
from apps.scholarship.income_declaration import approval_missing, approval_unchecked, is_informal
from apps.scholarship.tests.factories import create_document, make_application
from apps.scholarship.vision.authenticity import _family_auth

_EN = ('PAYMENT VOUCHER\nNo. PV-0012\nPay to: Ali bin Abu\nBeing payment of salary for March 2026\n'
       'Amount: RM1,200.00\nApproved by: ______')
_MS = 'BAUCAR BAYARAN\nBayar kepada: Siti binti Ahmad\nGaji bulan Mac 2026\nJumlah RM 950.00'
_NUMERIC = 'PAYMENT VOUCHER\nPayee: Raju a/l Muthu\nWages 03/2026\nRM800.00'
_RECEIVED = ('CASH VOUCHER\nReceived from Kedai Contoh the sum of Ringgit Malaysia One Thousand\n'
             'being payment of salary for April 2026\nRM1,000.00')
_WITH_ALLOWANCE = 'BAUCAR GAJI\nDibayar kepada: Test Payee\nGaji bulan Mac 2026 RM1,200.00\nElaun makan RM50.00'
_DASH_MONTH = 'BAUCER BAYARAN\nDiterima oleh: Test Payee\nBayaran gaji 04-2026\nAmaun RM700.00'


class VoucherIsInformal(SimpleTestCase):
    def assertFamily(self, text, status, family):
        r = salary_genuineness(text)
        self.assertEqual((r['status'], r['family']), (status, family), r['reason'])
        return r

    def test_english_voucher_is_informal(self):
        r = self.assertFamily(_EN, 'suspect', 'informal')
        self.assertEqual(r['model_version'], MODEL_VERSION)
        self.assertTrue(r['markers']['voucher'])
        self.assertIn('payment voucher', r['reason'])

    def test_malay_voucher_is_informal(self):
        self.assertFamily(_MS, 'suspect', 'informal')

    def test_numeric_month_voucher_is_informal(self):
        self.assertFamily(_NUMERIC, 'suspect', 'informal')

    def test_received_from_the_sum_of_voucher_is_informal(self):
        self.assertFamily(_RECEIVED, 'suspect', 'informal')

    def test_a_wage_voucher_listing_an_allowance_is_informal(self):
        """ELAUN is a wage label, so the 1.3.0 wage path reads it informal (the same family) before the voucher
        rule: an allowance line never pushes a wage voucher out."""
        self.assertFamily(_WITH_ALLOWANCE, 'suspect', 'informal')

    def test_mm_dash_yyyy_voucher_is_informal(self):
        self.assertTrue(self.assertFamily(_DASH_MONTH, 'suspect', 'informal')['markers']['voucher'])

    def test_version_is_1_4_0(self):
        self.assertEqual(MODEL_VERSION, '1.4.0')

    def test_a_voucher_lacking_any_part_stays_not_salary(self):
        """Payee, month, amount and a wage word are each required."""
        for missing in ('Pay to: Ali bin Abu\n', ' for March 2026', 'Amount: RM1,200.00', 'salary'):
            text = _EN.replace(missing, '')
            with self.subTest(missing=missing):
                self.assertFamily(text, 'not_salary', 'not_salary')

    def test_a_non_salary_voucher_stays_not_salary(self):
        self.assertFamily('PAYMENT VOUCHER\nPay to: ABC Hardware\nCement, March 2026\nRM1,200.00',
                          'not_salary', 'not_salary')

    def test_a_bare_name_label_is_not_a_payee(self):
        """Review round 1: NAMA / NAME / PENERIMA is on almost every form."""
        for label in ('Nama', 'Name', 'Penerima', 'Nama Penerima'):
            with self.subTest(label=label):
                self.assertFamily(_EN.replace('Pay to', label), 'not_salary', 'not_salary')

    def test_a_wage_word_outside_the_payment_description_does_not_count(self):
        """Review round 1: an account name or a staff 'No. Gaji' is not the payment."""
        for text in ('PAYMENT VOUCHER\nPay to: Test Payee\nAccount: Salaries & Wages\nOffice chairs March 2026\n'
                     'RM900.00',
                     'BAUCAR BAYARAN\nBayar kepada: Test Payee\nBagi No. Gaji 12345\nKerusi bulan Mac 2026\n'
                     'Jumlah RM90.00'):
            with self.subTest(text=text[:40]):
                self.assertFamily(text, 'not_salary', 'not_salary')

    def test_a_full_date_is_not_a_pay_month(self):
        """Review round 1: 15/01/2026 is a date, not a month-year."""
        self.assertFamily('PAYMENT VOUCHER\nPay to: Test Payee\nBeing payment of salary\nDate 15/01/2026\nRM800.00',
                          'not_salary', 'not_salary')

    def test_a_salary_line_without_a_voucher_title_stays_not_salary(self):
        self.assertFamily('Pay to: Ali bin Abu\nSalary March 2026\nRM1,200.00', 'not_salary', 'not_salary')

    def test_the_voucher_is_never_a_formal_family(self):
        """A voucher never reads private/govt/singapore/gig through the voucher rule."""
        for text in (_EN, _MS, _NUMERIC, _RECEIVED, _WITH_ALLOWANCE, _DASH_MONTH):
            self.assertNotIn(salary_genuineness(text)['family'], ('private', 'govt', 'singapore', 'gig'))

    def test_the_mykad_reject_still_runs_first(self):
        self.assertFamily(_EN + '\nWARGANEGARA', 'not_salary', 'not_salary')

    def test_statutory_rule_is_read_before_the_voucher_rule(self):
        """Unchanged 1.3.0 behaviour: two whole-word statutory deductions are a private payslip on the no-wage
        path, voucher title or not (owner choice flagged in the hand-back)."""
        self.assertFamily(_EN + '\nKWSP 132.00 PERKESO 6.25', 'genuine', 'private')

    def test_a_slip_with_wage_labels_is_unchanged(self):
        self.assertFamily('SLIP GAJI\nGaji Pokok 1,500.00\nBulan Mac 2026', 'suspect', 'informal')
        self.assertNotIn('voucher', salary_genuineness('SLIP GAJI\nGaji Pokok 1,500.00')['markers'])


class OtherPaymentDocumentsAreNotVouchers(SimpleTestCase):
    """False-positive guard: other payment documents never become an informal payslip, even when they also
    print a voucher title, a payee, a month, an amount and a wage word."""
    _CASES = {
        'epf_statement': 'PENYATA AHLI\nKWSP\nNama: Ali bin Abu\nCaruman Mac 2026 RM132.00 gaji',
        'epf_with_voucher_words': _EN + '\nPENYATA AHLI',
        'str': _EN + '\nSUMBANGAN TUNAI RAHMAH',
        'bank_receipt': _EN + '\nDuitNow Transfer Successful',
        'bank_statement': 'BANK STATEMENT\nName: Ali\nSalary credit March 2026 RM1,200.00',
        'electricity_bill': _EN + '\nTENAGA NASIONAL BERHAD\nBil Elektrik 120 kWh',
        'water_bill': _EN + '\nBil Air',
        'invoice': _EN + '\nINVOICE No. 45',
        'official_receipt': _EN + '\nOFFICIAL RECEIPT',
        'receipt_ms': 'RESIT RASMI\nDiterima oleh: Ali\nGaji Mac 2026 RM100.00\nBaucar bayaran',
        # review round 1 (each read suspect/informal under the first 1.4.0 draft)
        'travel_claim': ('PAYMENT VOUCHER\nPay to: Test Payee\nAccount: 6100 Salaries & Wages\n'
                         'Travel claim Feb 2026\nAmount RM350.00'),
        'salary_advance_loan': ('PAYMENT VOUCHER\nPay to: Test Payee\nBeing payment of salary advance (loan)\n'
                                'June 2026\nRM500.00'),
        'aid_voucher': ('BAUCAR BAYARAN\nJABATAN PENDIDIKAN NEGERI\nNama Penerima: Test Payee\nNo. Gaji 12345\n'
                        'Bantuan Awal Persekolahan\nTarikh 15/01/2026\nJumlah RM150.00'),
        'aid_voucher_paid_to': ('BAUCAR BAYARAN\nJABATAN PENDIDIKAN NEGERI\nBayar kepada: Test Payee\n'
                                'Bayaran gaji bulan Jan 2026\nBantuan Awal Persekolahan\nJumlah RM150.00'),
        'bank_receipt': ('Payment Voucher\nPay to: Test Payee\nSalary March 2026\nRM1,200.00\n'
                         'Transaction Successful\nInstant Transfer'),
        'jompay': _EN + '\nJomPAY',
        'payment_successful': _EN + '\nPayment Successful',
        'statement_of_account': _EN + '\nSTATEMENT OF ACCOUNT',
        'tuntutan': _MS + '\nTuntutan perjalanan',
        'pendahuluan': _MS + '\nPendahuluan gaji',
        'pinjaman': _MS + '\nPinjaman',
    }

    def test_none_is_an_informal_payslip(self):
        for name, text in self._CASES.items():
            with self.subTest(name):
                r = salary_genuineness(text)
                self.assertNotEqual(r['family'], 'informal', r['reason'])
                self.assertFalse(r['markers'].get('voucher', False))


class VoucherTakesTheApprovalRule(TestCase):
    """The existing approval rule (income_declaration) reads a stored voucher as an informal document."""

    def _doc(self, fields):
        auth = _family_auth(salary_genuineness(_EN))
        return create_document(application=make_application('submitted'), doc_type='salary_slip',
                               household_member='father', storage_path='x/v1', request_code='rv',
                               vision_fields={'authenticity': auth, 'fields': fields})

    def test_unchecked_until_the_approval_is_read(self):
        doc = self._doc({'amount': '1200'})
        self.assertTrue(is_informal(doc))
        self.assertTrue(approval_unchecked(doc))

    def test_letterhead_and_stamp_approve_it(self):
        doc = self._doc({'issuer_header': 'Kedai Runcit Contoh', 'has_stamp_or_signature': 'stamp',
                         'approver_name': '', 'approver_title': ''})
        self.assertEqual(approval_missing(doc), ())

    def test_without_header_or_approver_the_reviewer_judges(self):
        doc = self._doc({'issuer_header': '', 'has_stamp_or_signature': 'no',
                         'approver_name': '', 'approver_title': ''})
        self.assertEqual(approval_missing(doc), ('header', 'approver'))

    def test_a_government_letterhead_never_makes_a_voucher_formal(self):
        """Review round 1 (belt and braces): a payslip read informal with a government letterhead is an
        official statement (`is_informal` False), but a VOUCHER read informal keeps the approval rule."""
        doc = self._doc({'issuer_header': 'KEMENTERIAN PENDIDIKAN MALAYSIA', 'has_stamp_or_signature': 'stamp',
                         'approver_name': '', 'approver_title': ''})
        self.assertTrue(is_informal(doc))
        slip = _family_auth(salary_genuineness('SLIP GAJI\nGaji Pokok 1,500.00\nBulan Mac 2026'))
        plain = create_document(application=make_application('submitted'), doc_type='salary_slip',
                                household_member='father', storage_path='x/p1', request_code='rp',
                                vision_fields={'authenticity': slip,
                                               'fields': {'issuer_header': 'KEMENTERIAN PENDIDIKAN MALAYSIA'}})
        self.assertFalse(is_informal(plain))        # unchanged hotfix 2026-10-28 behaviour

    def test_an_allowance_only_voucher_is_not_read_by_the_voucher_rule(self):
        r = salary_genuineness('BAUCAR BAYARAN\nBayar kepada: Test Payee\nBayaran elaun bulan Mac 2026\n'
                               'Jumlah RM200.00')
        self.assertFalse(r['markers'].get('voucher', False))   # ELAUN is a wage label: the 1.3.0 path decides
