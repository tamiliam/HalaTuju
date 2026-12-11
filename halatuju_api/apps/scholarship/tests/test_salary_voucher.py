"""Request #88 Part 2, Rule 1 (salary_doc 1.4.0): a salary PAYMENT VOUCHER is an informal payslip — never a
formal family, never an EPF statement; other payment documents never become one. Synthetic text only, no PII."""
from unittest import mock

from django.test import SimpleTestCase, TestCase

from apps.scholarship.genuineness.salary_doc import (MODEL_VERSION, PAGE_BREAK, salary_genuineness,
                                                     voucher_pay_month, voucher_period)
from apps.scholarship.income_declaration import approval_missing, approval_unchecked, is_informal
from apps.scholarship.income_shown import proof_flagged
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

    def test_version_is_1_5_0(self):
        self.assertEqual(MODEL_VERSION, '1.5.0')     # #88 v2a: multi-page vouchers, the latest month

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
        'bank_receipt_instant': ('Payment Voucher\nPay to: Test Payee\nSalary March 2026\nRM1,200.00\n'
                         'Transaction Successful\nInstant Transfer'),
        'jompay': _EN + '\nJomPAY',
        'payment_successful': _EN + '\nPayment Successful',
        'statement_of_account': _EN + '\nSTATEMENT OF ACCOUNT',
        'tuntutan': _MS + '\nTuntutan perjalanan',
        'pendahuluan': _MS + '\nPendahuluan gaji',
        'pinjaman': _MS + '\nPinjaman',
    }

    def test_no_case_key_is_lost(self):
        """Review round 2 (N3): a duplicated dict key silently dropped the DuitNow case."""
        self.assertIn('bank_receipt', self._CASES)
        self.assertIn('bank_receipt_instant', self._CASES)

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


# Review round 2 (B1): aid / allowance vouchers printing a wage label (ELAUN) take the wage-label path.
_AID_KPM = ('KEMENTERIAN PENDIDIKAN MALAYSIA\nBAUCAR BAYARAN\nBayar kepada: Test Payee\n'
            'Bantuan Awal Persekolahan elaun murid bulan Mac 2026\nRM150.00')
_AID_JKM = ('JABATAN KEBAJIKAN MASYARAKAT\nBAUCAR BAYARAN\nBayar kepada: Test Payee\n'
            'Bayaran Elaun Penjaga OKU bulan Mac 2026\nJumlah RM500.00')
_WAGE_WITH_OVERTIME = ('SYARIKAT CONTOH SDN BHD\nPAYMENT VOUCHER\nPay to: Test Payee\n'
                       'Being payment of salary for March 2026 RM1,200.00\nOvertime RM100.00\n'
                       'Elaun makan RM50.00\nTotal RM1,350.00')


class AidVouchersAreNeverSalaryProof(TestCase):
    """Review round 2 (B1): a voucher-titled aid / allowance document is not_salary even with a wage label, so it
    never counts as salary proof, whatever its letterhead; a real wage voucher with an overtime line stays
    informal and takes the approval rule."""

    def _doc(self, text, fields):
        return create_document(application=make_application('submitted'), doc_type='salary_slip',
                               household_member='father', storage_path='x/a1', request_code='ra',
                               vision_fields={'authenticity': _family_auth(salary_genuineness(text)),
                                              'fields': fields})

    def test_an_aid_voucher_with_an_allowance_word_is_not_salary(self):
        for name, text, header in (('kpm', _AID_KPM, 'KEMENTERIAN PENDIDIKAN MALAYSIA'),
                                   ('jkm', _AID_JKM, 'JABATAN KEBAJIKAN MASYARAKAT')):
            with self.subTest(name):
                r = salary_genuineness(text)
                self.assertEqual((r['status'], r['family']), ('not_salary', 'not_salary'), r['reason'])
                self.assertGreaterEqual(r['markers']['wage'], 1)          # ELAUN: the wage-label path
                self.assertTrue(r['markers']['voucher_title'])
                doc = self._doc(text, {'issuer_header': header, 'has_stamp_or_signature': 'no'})
                self.assertTrue(proof_flagged(doc, 'salary_slip'))       # never salary proof

    def test_a_wage_voucher_with_an_overtime_line_stays_informal_and_needs_approval(self):
        r = salary_genuineness(_WAGE_WITH_OVERTIME)
        self.assertEqual((r['status'], r['family']), ('suspect', 'informal'), r['reason'])
        self.assertTrue(r['markers']['voucher_title'])
        doc = self._doc(_WAGE_WITH_OVERTIME, {'issuer_header': 'SYARIKAT CONTOH SDN BHD',
                                              'has_stamp_or_signature': 'no', 'approver_name': '',
                                              'approver_title': ''})
        self.assertTrue(is_informal(doc))
        self.assertEqual(approval_missing(doc), ('approver',))

    def test_a_voucher_titled_informal_read_keeps_the_approval_rule_under_a_government_letterhead(self):
        """The wage-label path's informal voucher carries `markers.voucher_title`, so a government letterhead
        never lifts it out of the approval rule (`is_informal` stays True)."""
        doc = self._doc(_WAGE_WITH_OVERTIME, {'issuer_header': 'KEMENTERIAN PENDIDIKAN MALAYSIA',
                                              'has_stamp_or_signature': 'no'})
        self.assertTrue(is_informal(doc))
        self.assertTrue(proof_flagged(doc, 'salary_slip'))

    def test_voucher_title_is_recorded_on_every_branch(self):
        for text in (_EN, _AID_KPM, _WAGE_WITH_OVERTIME, _EN + '\nKWSP 132.00 PERKESO 6.25', _EN + '\nWARGANEGARA',
                     'SLIP GAJI\nGaji Pokok 1,500.00'):
            with self.subTest(text[:30]):
                self.assertIn('voucher_title', salary_genuineness(text)['markers'])
        self.assertFalse(salary_genuineness('SLIP GAJI\nGaji Pokok 1,500.00')['markers']['voucher_title'])


class NonMonthlyWagePaymentsAreNotVouchers(SimpleTestCase):
    """Review round 2 (S2): on the no-wage-label path the voucher must pay a MONTHLY wage. Each sample read
    suspect/informal (`markers.voucher`) under the round-1 rule."""
    _CASES = {
        'bonus': 'PAYMENT VOUCHER\nPay to: Test Payee\nBeing payment of bonus gaji bulan Disember 2025\nRM500.00',
        'arrears': 'BAUCAR BAYARAN\nBayar kepada: Test Payee\nBayaran tunggakan gaji Jan 2026\nRM3000.00',
        'arrears_en': 'PAYMENT VOUCHER\nPay to: Test Payee\nBeing payment of salary arrears Jan 2026\nRM3000.00',
        'overtime': 'PAYMENT VOUCHER\nPay to: Test Payee\nPayment for overtime salary March 2026\nRM300.00',
        'lebih_masa': 'BAUCAR BAYARAN\nBayar kepada: Test Payee\nBayaran lebih masa gaji bulan Mac 2026\nRM300.00',
        'dividend': 'PAYMENT VOUCHER\nPay to: Test Payee\nPayment of dividend for salary March 2026\nRM300.00',
        'epf_withdrawal': ('KWSP\nBAUCAR BAYARAN\nBayar kepada: Test Payee\nPengeluaran Akaun 2 untuk gaji Mac 2026\n'
                           'RM2000.00'),
        'epf_full_name': ('KUMPULAN WANG SIMPANAN PEKERJA\nBAUCAR BAYARAN\nBayar kepada: Test Payee\n'
                          'Bayaran gaji bulan Mac 2026\nRM2000.00'),
        'zakat': 'BAUCAR BAYARAN\nBayar kepada: Test Payee\nBayaran zakat gaji bulan Mac 2026\nRM200.00',
        'gift': 'BAUCAR BAYARAN\nBayar kepada: Test Payee\nSumbangan hari raya bagi gaji bulan Mac 2026\nRM200.00',
        'derma': 'BAUCAR BAYARAN\nBayar kepada: Test Payee\nDerma bagi gaji bulan Mac 2026\nRM200.00',
        'incentive': 'BAUCAR BAYARAN\nBayar kepada: Test Payee\nBayaran insentif gaji bulan Mac 2026\nRM200.00',
        'commission': 'BAUCAR BAYARAN\nBayar kepada: Test Payee\nBayaran komisen gaji bulan Mac 2026\nRM200.00',
        'repair': 'BAUCAR BAYARAN\nBayar kepada: Test Payee\nBayaran upah membaiki bumbung Mac 2026\nRM800.00',
        'renovation': 'PAYMENT VOUCHER\nPay to: Test Payee\nPayment for wages renovation works March 2026\nRM800.00',
        'refund': 'BAUCAR BAYARAN\nBayar kepada: Test Payee\nPemulangan potongan gaji bulan Mac 2026\nRM80.00',
    }

    def test_none_is_an_informal_payslip(self):
        for name, text in self._CASES.items():
            with self.subTest(name):
                r = salary_genuineness(text)
                self.assertEqual((r['status'], r['family']), ('not_salary', 'not_salary'), r['reason'])
                self.assertFalse(r['markers'].get('voucher', False))

    def test_each_case_is_a_voucher_but_for_its_exclusion_word(self):
        """Guard on the samples themselves: under the round-1 NOT list each one read as a voucher."""
        from apps.scholarship.genuineness import salary_doc as sd
        from apps.scholarship.genuineness.results_doc import _norm_fold_upper_alnum
        with mock.patch.object(sd, '_VOUCHER_NOT_RE', sd._words_re(sd._VOUCHER_NOT)):
            for name, text in self._CASES.items():
                with self.subTest(name):
                    self.assertTrue(sd.voucher_markers(_norm_fold_upper_alnum(text)))

    def test_the_positive_vouchers_are_unchanged(self):
        for text in (_EN, _MS, _NUMERIC, _RECEIVED, _DASH_MONTH):
            with self.subTest(text[:30]):
                self.assertTrue(salary_genuineness(text)['markers']['voucher'])


# Review round 3: a WAGE title skips the aid gate; PEMBAYARAN and a bare VOUCHER heading are voucher titles.
_WAGE_TITLE_LOAN = ('BAUCAR GAJI Bulan Mac 2026 Bayar kepada: Ali Gaji Pokok RM1800 Potongan Pinjaman RM100 '
                    'Gaji Bersih RM1700')
_WAGE_TITLE_ADVANCE = ('SALARY VOUCHER March 2026 Pay to: Ali Basic Salary 1800 Allowance 200 Deduction: Advance 100 '
                       'KWSP 198 Net Pay 1700')
_PEMBAYARAN_AID = ('BAUCAR PEMBAYARAN Jabatan Pendidikan Negeri Bayar kepada: Siti Bantuan Awal Persekolahan '
                   'Elaun RM150 Mac 2026')
_PEMBAYARAN_WAGE = 'BAUCER PEMBAYARAN\nBayar kepada: Ali\nBayaran gaji bulan Mac 2026\nJumlah RM1,200.00'
_GOVT_HEADER = 'KEMENTERIAN PENDIDIKAN MALAYSIA'


class WageTitlesAndNewVoucherTitles(TestCase):
    def _doc(self, text, fields):
        return create_document(application=make_application('submitted'), doc_type='salary_slip',
                               household_member='father', storage_path='x/w1', request_code='rw',
                               vision_fields={'authenticity': _family_auth(salary_genuineness(text)),
                                              'fields': fields})

    def test_a_wage_titled_voucher_with_a_loan_or_advance_deduction_is_informal(self):
        for name, text in (('baucar_gaji_pinjaman', _WAGE_TITLE_LOAN), ('salary_voucher_advance', _WAGE_TITLE_ADVANCE)):
            with self.subTest(name):
                r = salary_genuineness(text)
                self.assertEqual((r['status'], r['family']), ('suspect', 'informal'), r['reason'])
                self.assertTrue(r['markers']['voucher_title'])
                doc = self._doc(text, {'issuer_header': '', 'has_stamp_or_signature': 'no',
                                       'approver_name': '', 'approver_title': ''})
                self.assertTrue(is_informal(doc))
                self.assertEqual(approval_missing(doc), ('header', 'approver'))
                gov = self._doc(text, {'issuer_header': _GOVT_HEADER, 'has_stamp_or_signature': 'no'})
                self.assertTrue(is_informal(gov))             # a letterhead never lifts it out of the approval rule
                self.assertTrue(proof_flagged(gov, 'salary_slip'))

    def test_a_generic_voucher_title_with_the_same_deduction_line_is_still_not_salary(self):
        """Only a WAGE title skips the gate: the same loan line under BAUCAR BAYARAN reads not_salary, as before."""
        r = salary_genuineness(_WAGE_TITLE_LOAN.replace('BAUCAR GAJI', 'BAUCAR BAYARAN'))
        self.assertEqual((r['status'], r['family']), ('not_salary', 'not_salary'), r['reason'])

    def test_a_pembayaran_aid_voucher_is_not_salary_under_a_government_letterhead(self):
        r = salary_genuineness(_PEMBAYARAN_AID)
        self.assertEqual((r['status'], r['family']), ('not_salary', 'not_salary'), r['reason'])
        self.assertTrue(r['markers']['voucher_title'])
        doc = self._doc(_PEMBAYARAN_AID, {'issuer_header': 'JABATAN PENDIDIKAN NEGERI PUTRAJAYA',
                                          'has_stamp_or_signature': 'stamp'})
        self.assertTrue(proof_flagged(doc, 'salary_slip'))          # never salary proof

    def test_a_pembayaran_wage_voucher_is_informal_and_needs_approval_under_a_government_letterhead(self):
        r = salary_genuineness(_PEMBAYARAN_WAGE)
        self.assertEqual((r['status'], r['family']), ('suspect', 'informal'), r['reason'])
        self.assertTrue(r['markers']['voucher'])
        doc = self._doc(_PEMBAYARAN_WAGE, {'issuer_header': _GOVT_HEADER, 'has_stamp_or_signature': 'no'})
        self.assertTrue(is_informal(doc))
        self.assertTrue(proof_flagged(doc, 'salary_slip'))

    def test_a_bare_voucher_heading_is_a_voucher_title(self):
        r = salary_genuineness('VOUCHER\nPay to: Ali\nBeing payment of salary for March 2026\nRM1,200.00')
        self.assertEqual((r['status'], r['family']), ('suspect', 'informal'), r['reason'])
        self.assertTrue(r['markers']['voucher'])
        for word in ('VOUCHERS', 'EVOUCHER', 'PREVOUCHER'):
            with self.subTest(word):
                self.assertFalse(salary_genuineness(f'{word}\nGaji Pokok 1,500.00')['markers']['voucher_title'])


class OrdinaryPayslipsPrintingVoucherStayAsTheyWere(SimpleTestCase):
    """Review round 3: a bare VOUCHER word on an ordinary payslip (a footer "Voucher No", a "Meal Voucher" line)
    never makes it a voucher, so the aid gate cannot turn a normal slip into not_salary."""

    def test_a_payslip_with_statutory_lines_and_a_voucher_word_stays_private(self):
        text = ('SLIP GAJI Syarikat Contoh\nGaji Pokok 1800\nElaun 200\nPotongan: Pendahuluan 100\n'
                'KWSP 198 PERKESO 9 EIS 3\nGaji Bersih 1500\nVoucher No: PV-12')
        r = salary_genuineness(text)
        self.assertEqual((r['status'], r['family']), ('genuine', 'private'), r['reason'])
        self.assertFalse(r['markers']['voucher_title'])
        # even if the footer were read as a title, the statutory scaffold keeps the aid gate shut
        r = salary_genuineness(text.replace('Voucher No: PV-12', 'VOUCHER'))
        self.assertEqual((r['status'], r['family']), ('genuine', 'private'), r['reason'])

    def test_an_informal_payslip_with_a_voucher_reference_or_benefit_line_stays_informal(self):
        for text in ('SLIP GAJI\nGaji Pokok 1800\nTravel Claim 100\nGaji Bersih 1900\nVoucher No: PV-12',
                     'SLIP GAJI\nGaji Pokok 1800\nPendahuluan 100\nGaji Bersih 1700\nVoucher Date 31/03/2026',
                     'SLIP GAJI\nGaji Pokok 1800\nMeal Voucher 50\nPendahuluan 100\nGaji Bersih 1750'):
            with self.subTest(text[-20:]):
                r = salary_genuineness(text)
                self.assertEqual((r['status'], r['family']), ('suspect', 'informal'), r['reason'])
                self.assertFalse(r['markers']['voucher_title'])


# Review round 3 follow-up (owner): the wage-title exception is for DEDUCTION words only, tied to the HEADING, and
# returns the informal read directly (never govt / private).
_JANM = 'JABATAN AKAUNTAN NEGARA'
_WAGE_TITLE_AID = 'BAUCAR GAJI\nBayar kepada: Siti\nBantuan Awal Persekolahan Elaun RM150 Mac 2026'
_REF_WAGE_TITLE_AID = 'BAUCAR BAYARAN\nBayar kepada: Siti\nBantuan Awal Persekolahan\nKod: Baucar Gaji\nElaun RM150'
_REF_WAGE_TITLE_LOAN = ('BAUCAR BAYARAN\nBayar kepada: Ali\nKod: Baucar Gaji\nGaji Pokok RM1800\nPotongan Pinjaman '
                        'RM100\nGaji Bersih RM1700')


class WageTitleExceptionIsForDeductionsInTheHeading(TestCase):
    def _doc(self, text, fields):
        return create_document(application=make_application('submitted'), doc_type='salary_slip',
                               household_member='father', storage_path='x/w2', request_code='rw',
                               vision_fields={'authenticity': _family_auth(salary_genuineness(text)),
                                              'fields': fields})

    def assertStatus(self, text, status, family):
        r = salary_genuineness(text)
        self.assertEqual((r['status'], r['family']), (status, family), r['reason'])
        return r

    def test_a_true_aid_word_is_not_salary_under_a_wage_title_and_a_government_header(self):
        for name, text in (('wage_title', _WAGE_TITLE_AID),
                           ('janm', f'{_JANM}\n{_WAGE_TITLE_AID}'),
                           ('janm_gred', f'{_JANM}\n{_WAGE_TITLE_AID}\nGRED N19')):
            with self.subTest(name):
                self.assertStatus(text, 'not_salary', 'not_salary')

    def test_a_deduction_line_under_a_heading_wage_title_is_informal_never_govt(self):
        for name, text in (('plain', _WAGE_TITLE_LOAN), ('janm', f'{_JANM}\n{_WAGE_TITLE_LOAN}'),
                           ('janm_gred_penyata', f'{_JANM}\n{_WAGE_TITLE_LOAN}\nGRED N19 PENYATA GAJI')):
            with self.subTest(name):
                r = self.assertStatus(text, 'suspect', 'informal')
                self.assertTrue(r['markers']['voucher_title'])
                gov = self._doc(text, {'issuer_header': _JANM, 'has_stamp_or_signature': 'no'})
                self.assertTrue(is_informal(gov))                   # the letterhead never makes it formal
                self.assertTrue(proof_flagged(gov, 'salary_slip'))
                plain = self._doc(text, {'issuer_header': '', 'has_stamp_or_signature': 'no',
                                         'approver_name': '', 'approver_title': ''})
                self.assertEqual(approval_missing(plain), ('header', 'approver'))

    def test_salary_voucher_with_an_advance_deduction_is_informal(self):
        r = self.assertStatus(_WAGE_TITLE_ADVANCE, 'suspect', 'informal')
        self.assertTrue(r['markers']['voucher_title'])

    def test_a_wage_title_on_a_reference_line_does_not_count(self):
        self.assertStatus(f'{_JANM}\n{_REF_WAGE_TITLE_AID}', 'not_salary', 'not_salary')
        self.assertStatus(_REF_WAGE_TITLE_LOAN, 'not_salary', 'not_salary')
        self.assertStatus(f'{_JANM}\n{_REF_WAGE_TITLE_LOAN}', 'not_salary', 'not_salary')
        self.assertStatus(_REF_WAGE_TITLE_LOAN.replace('\n', ' '), 'not_salary', 'not_salary')   # one-line OCR

    def test_the_heading_rule(self):
        from apps.scholarship.genuineness.salary_doc import voucher_wage_heading
        self.assertTrue(voucher_wage_heading(_WAGE_TITLE_LOAN))
        self.assertTrue(voucher_wage_heading(f'{_JANM}\nNo 1 Jalan Contoh\n\n*** Baucar Gaji ***\nBayar kepada: Ali'))
        self.assertFalse(voucher_wage_heading('Kod: Baucar Gaji'))
        self.assertFalse(voucher_wage_heading('BAUCAR BAYARAN\nBayar kepada: Ali\nBAUCAR GAJI'))
        self.assertFalse(voucher_wage_heading('\n'.join(['Baris'] * 6 + ['BAUCAR GAJI'])))


# ── #88 v2a (salary_doc 1.5.0): a multi-page scanned voucher, read per page; the LATEST qualifying month ──────────
_PAGE = 'PAYMENT VOUCHER\nPay to: Test Payee\nDescription {desc}\nMonth: {month}\nAmount RM1,000.00'


def _pages(*pairs):
    return PAGE_BREAK.join(_PAGE.format(desc=d, month=m) for d, m in pairs)


class MultiPageVoucherReadsPerPage(SimpleTestCase):
    def test_only_the_last_page_carries_the_wage_word_and_the_newest_month(self):
        text = _pages(('OFFICE ITEMS', 'January 2026'), ('ROAD TOLL', 'February 2026'), ('SALARY', 'March 2026'))
        self.assertEqual(salary_genuineness(_PAGE.format(desc='OFFICE ITEMS', month='January 2026'))['family'],
                         'not_salary')                                  # page 1 alone: as stored today
        r = salary_genuineness(text)
        self.assertEqual((r['status'], r['family']), ('suspect', 'informal'), r['reason'])
        self.assertTrue(r['markers']['voucher'])
        self.assertEqual(voucher_pay_month(text), (2026, 3))
        self.assertEqual(voucher_period(text), 'March 2026')

    def test_a_latest_month_without_a_wage_word_is_never_picked(self):
        text = _pages(('SALARY', 'January 2026'), ('SALARY', 'February 2026'), ('OFFICE ITEMS', 'March 2026'))
        self.assertEqual(voucher_period(text), 'February 2026')

    def test_the_latest_qualifying_month_wins_whatever_the_page_order(self):
        text = _pages(('SALARY', 'March 2026'), ('SALARY', 'January 2026'))
        self.assertEqual(voucher_period(text), 'March 2026')

    def test_no_page_may_borrow_a_part_from_another(self):
        """The payee on page 1, the wage word on page 2: no ONE page is a voucher, so neither is the file."""
        text = PAGE_BREAK.join(['PAYMENT VOUCHER\nPay to: Test Payee\nAmount RM1,000.00',
                                'PAYMENT VOUCHER\nDescription SALARY\nMonth: March 2026'])
        self.assertEqual(salary_genuineness(text)['family'], 'not_salary')
        self.assertEqual(voucher_period(text), '')

    def test_a_not_a_voucher_marker_on_any_page_still_refuses(self):
        text = PAGE_BREAK.join([_PAGE.format(desc='SALARY', month='March 2026'), 'BANK STATEMENT\nDUITNOW'])
        self.assertEqual(salary_genuineness(text)['family'], 'not_salary')

    def test_the_month_the_wage_word_names_beats_a_dated_month(self):
        text = 'BAUCAR BAYARAN\nBayar kepada: Test Payee\nGaji bulan Mac 2026\nTarikh 5 April 2026\nJumlah RM 950.00'
        self.assertEqual(voucher_period(text), 'March 2026')
        self.assertEqual(voucher_period(_NUMERIC), 'March 2026')

    def test_a_single_page_reads_as_in_1_4_0(self):
        for text in (_EN, _MS, _NUMERIC, _RECEIVED, _DASH_MONTH):
            with self.subTest(text=text[:20]):
                self.assertTrue(salary_genuineness(text)['markers']['voucher'])
                self.assertTrue(voucher_period(text))

    def test_a_statutory_payslip_is_unchanged_and_gets_no_voucher_period(self):
        slip = ('SLIP GAJI\nNama: Test Earner\nGaji Pokok 2,000.00\nKWSP 220.00\nPERKESO 9.75\nEIS 3.90\n'
                'Gaji Bersih 1,766.35\nBulan: Mac 2026')
        for text in (slip, PAGE_BREAK.join([slip, slip.replace('Mac', 'April')])):
            with self.subTest(pages=text.count('\f') + 1):
                r = salary_genuineness(text)
                self.assertEqual((r['status'], r['family']), ('genuine', 'private'))
                self.assertEqual(voucher_period(text), '')
