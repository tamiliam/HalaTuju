"""Request #88 — `voucher_marker_check`: per named stored salary-slip upload, the voucher rule's checks as
true/false only. Writes nothing, prints no document text. Synthetic rows and text only."""
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.genuineness.salary_doc import PAGE_BREAK
from apps.scholarship.models import ApplicantDocument, ApplicantDocumentOcrText
from apps.scholarship.tests.factories import create_document, make_application

_VOUCHER = 'PAYMENT VOUCHER\nPay to: Test Payee\nSalary for March 2026\nAmount: RM1,000.00'
_NO_PAYEE = 'PAYMENT VOUCHER\nSalary for March 2026\nAmount: RM1,000.00'
_BONUS = _VOUCHER + '\nBonus'


class VoucherMarkerCheckTest(TestCase):
    def setUp(self):
        self.app = make_application('submitted')
        self.n = 0

    def _doc(self, text=None, doc_type='salary_slip'):
        self.n += 1
        doc = create_document(application=self.app, doc_type=doc_type, household_member='father',
                              storage_path=f'x/{self.n}', request_code=f'r{self.n}',
                              vision_fields={'authenticity': {'status': 'not_salary'}})
        if text is not None:
            ApplicantDocumentOcrText.objects.create(document=doc, text=text, source='vision_ocr',
                                                    stored_at=timezone.now())
        return doc

    def _run(self, *ids):
        out = StringIO()
        call_command('voucher_marker_check', *[a for i in ids for a in ('--doc', str(i))], stdout=out)
        return out.getvalue()

    def test_a_full_voucher_passes_every_check(self):
        doc = self._doc(_VOUCHER)
        out = self._run(doc.id)
        for check in ('title', 'payee', 'wage_desc', 'month_year', 'amount', 'voucher_rule'):
            self.assertIn(f'{check}=True', out)
        self.assertIn('excluding_word=False', out)

    def test_shows_what_decides_the_branch_and_the_outcome(self):
        out = self._run(self._doc(_VOUCHER).id)
        for piece in ('declaration=False', 'mykad=False', 'wage_labels=0', 'statutory_words=0',
                      'voucher_aid=False', 'voucher_deduction=False', 'status=suspect', 'family=informal'):
            self.assertIn(piece, out)

    def test_a_wage_label_is_counted_so_the_voucher_branch_is_seen_skipped(self):
        out = self._run(self._doc(_VOUCHER + '\nGaji Pokok RM1,000.00').id)
        self.assertNotIn('wage_labels=0', out)
        self.assertNotIn('Gaji', out)

    def test_names_the_failing_check(self):
        out = self._run(self._doc(_NO_PAYEE).id)
        self.assertIn('payee=False', out)
        self.assertIn('voucher_rule=False', out)

    def test_names_the_excluding_keyword_only(self):
        out = self._run(self._doc(_BONUS).id)
        self.assertIn('excluding_word=True', out)
        self.assertIn('excluding_word_is=BONUS', out)

    def test_prints_no_document_text(self):
        out = self._run(self._doc(_VOUCHER).id)
        for piece in ('Test Payee', '1,000', 'March', 'PAYMENT VOUCHER', 'Pay to'):
            self.assertNotIn(piece, out)

    def test_every_page_is_checked_and_the_deciding_page_named(self):
        office = _VOUCHER.replace('Salary', 'Office items')
        out = self._run(self._doc(PAGE_BREAK.join([office, _VOUCHER, 'Surat iringan'])).id)
        lines = out.splitlines()
        self.assertIn('page 1: title=True payee=True wage_desc=False', lines[0])
        self.assertIn('page 2: title=True payee=True wage_desc=True', lines[1])
        self.assertIn('page 3: title=False', lines[2])
        self.assertIn('pages=3 decided_by_page=2 status=suspect family=informal', lines[3])
        self.assertNotIn('Test Payee', out)

    def test_missing_text_wrong_type_and_unknown_ids(self):
        out = self._run(self._doc().id, self._doc(_VOUCHER, doc_type='epf').id, 999999)
        self.assertIn('no stored text', out)
        self.assertIn('not a salary_slip upload', out)
        self.assertIn('999999: not found', out)

    def test_writes_nothing(self):
        doc = self._doc(_VOUCHER)
        before = ApplicantDocument.objects.get(id=doc.id).vision_fields
        self._run(doc.id)
        self.assertEqual(ApplicantDocument.objects.get(id=doc.id).vision_fields, before)
        self.assertEqual(ApplicantDocumentOcrText.objects.count(), 1)

    def test_caps_the_number_of_documents(self):
        with self.assertRaises(CommandError):
            self._run(*range(1, 12))
