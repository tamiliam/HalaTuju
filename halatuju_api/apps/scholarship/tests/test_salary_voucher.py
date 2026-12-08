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

    def test_version_is_1_4_0(self):
        self.assertEqual(MODEL_VERSION, '1.4.0')

    def test_a_voucher_lacking_any_part_stays_not_salary(self):
        """Payee, month, amount and a wage word are each required."""
        for missing in ('Pay to: Ali bin Abu\n', 'March 2026', 'Amount: RM1,200.00', 'salary'):
            text = _EN.replace(missing, '')
            with self.subTest(missing=missing):
                self.assertFamily(text, 'not_salary', 'not_salary')

    def test_a_non_salary_voucher_stays_not_salary(self):
        self.assertFamily('PAYMENT VOUCHER\nPay to: ABC Hardware\nCement, March 2026\nRM1,200.00',
                          'not_salary', 'not_salary')

    def test_a_salary_line_without_a_voucher_title_stays_not_salary(self):
        self.assertFamily('Pay to: Ali bin Abu\nSalary March 2026\nRM1,200.00', 'not_salary', 'not_salary')

    def test_the_voucher_is_never_a_formal_family(self):
        """A voucher never reads private/govt/singapore/gig through the voucher rule."""
        for text in (_EN, _MS, _NUMERIC):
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
