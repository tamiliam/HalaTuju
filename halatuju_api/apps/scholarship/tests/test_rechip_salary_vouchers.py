"""Request #88 Part 2, Rule 2 — `rechip_salary_vouchers`: stored not_salary payslips that 1.4.0 reads as a
payment voucher are re-chipped informal from stored OCR text. Count only / --dry-run / --apply; no AI call, no
email, no verdict, no asks. Synthetic rows and text only — no PII."""
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.genuineness.salary_doc import MODEL_VERSION
from apps.scholarship.models import ApplicantDocumentOcrText
from apps.scholarship.tests.factories import create_document, make_application

_NO_FIELDS = 'no recognisable payslip fields (wage/deduction labels absent)'
_VOUCHER = 'PAYMENT VOUCHER\nPay to: Test Payee\nSalary for March 2026\nAmount: RM1,000.00'
_RECEIPT = _VOUCHER + '\nOFFICIAL RECEIPT'
_BLANK = 'hello world'


class RechipSalaryVouchersTest(TestCase):
    def setUp(self):
        self.app = make_application('submitted')
        self.n = 0

    def _slip(self, text=None, version='1.3.0', status='not_salary', doc_type='salary_slip', **kw):
        self.n += 1
        auth = {'status': status, 'doc_seen': status, 'probability': 0.10, 'reason': _NO_FIELDS,
                'model_version': version, 'markers': {'statutory': 0, 'wage': 0, 'kwsp': False}}
        doc = create_document(application=self.app, doc_type=doc_type, household_member='father',
                              storage_path=f'x/{self.n}', request_code=f'r{self.n}',
                              vision_fields={'authenticity': auth, 'fields': {'period': 'Mac 2026'},
                                             'student_verdict': 'ok'}, **kw)
        if text is not None:
            ApplicantDocumentOcrText.objects.create(document=doc, text=text, source='vision_ocr',
                                                    stored_at=timezone.now())
        return doc

    def _run(self, *args):
        out = StringIO()
        call_command('rechip_salary_vouchers', *args, stdout=out)
        return out.getvalue()

    def _status(self, doc):
        doc.refresh_from_db()
        return doc.vision_fields['authenticity']['status']

    def _mixed(self):
        return {'voucher': self._slip(_VOUCHER), 'receipt': self._slip(_RECEIPT), 'blank': self._slip(_BLANK),
                'no_text': self._slip(), 'unknown': self._slip(_VOUCHER, version=''),
                'done': self._slip(_VOUCHER, version=MODEL_VERSION)}

    def test_count_only_by_default_writes_nothing_and_lists_no_ids(self):
        d = self._mixed()
        out = self._run()
        self.assertIn('COUNT ONLY', out)
        self.assertIn('selected=6 re-chip=1', out)
        self.assertIn('not_salary -> informal: 1', out)
        self.assertIn('not_salary -> not_salary: 3', out)        # receipt, blank text, already 1.4.0
        self.assertIn('not_salary -> no stored text: 1', out)
        self.assertIn('not_salary -> unknown model: 1', out)
        self.assertNotIn('document ', out)
        self.assertNotIn('Test Payee', out)
        self.assertNotIn('1,000', out)
        self.assertEqual(self._status(d['voucher']), 'not_salary')

    def test_dry_run_lists_ids_with_old_and_new_family_only(self):
        d = self._mixed()
        out = self._run('--dry-run')
        self.assertIn(f"document {d['voucher'].id}: not_salary -> informal (re-chip)", out)
        self.assertIn(f"document {d['receipt'].id}: not_salary -> not_salary (left as it is)", out)
        self.assertNotIn('Test Payee', out)
        self.assertNotIn('PAYMENT VOUCHER', out)
        self.assertEqual(self._status(d['voucher']), 'not_salary')

    def test_apply_writes_only_the_voucher_and_keeps_the_rest_of_the_read(self):
        d = self._mixed()
        out = self._run('--apply')
        self.assertIn('written=1', out)
        d['voucher'].refresh_from_db()
        vf = d['voucher'].vision_fields
        self.assertEqual((vf['authenticity']['status'], vf['authenticity']['doc_seen']), ('suspect', 'informal'))
        self.assertEqual(vf['authenticity']['model_version'], MODEL_VERSION)
        self.assertEqual(vf['authenticity']['rescored']['by'], 'rechip_salary_vouchers')
        self.assertEqual(vf['authenticity']['rescored']['from_model_version'], '1.3.0')
        self.assertEqual(vf['fields'], {'period': 'Mac 2026'})          # vision_fields kept
        self.assertEqual(vf['student_verdict'], 'ok')
        for key in ('receipt', 'blank', 'no_text', 'unknown', 'done'):
            self.assertEqual(self._status(d[key]), 'not_salary', key)

    def test_apply_is_idempotent(self):
        doc = self._slip(_VOUCHER)
        self._run('--apply')
        first = dict(self._reload(doc))
        out = self._run('--apply')
        self.assertIn('selected=0 re-chip=0', out)
        self.assertEqual(self._reload(doc), first)

    def _reload(self, doc):
        doc.refresh_from_db()
        return doc.vision_fields['authenticity']

    def test_only_live_not_salary_salary_slips_are_selected(self):
        self._slip(_VOUCHER, superseded_at=timezone.now())
        self._slip(_VOUCHER, status='suspect')
        self._slip(_VOUCHER, doc_type='income_support_doc')
        self.assertIn('selected=0', self._run('--apply'))

    def test_no_ai_no_storage_no_email_no_verdict_no_asks(self):
        doc = self._slip(_VOUCHER)
        with mock.patch('apps.scholarship.vision.gemini_read._call_gemini_json') as gem, \
                mock.patch('apps.scholarship.vision.ocr.ocr_document_full') as ocr, \
                mock.patch('apps.scholarship.verdict_engine.build_verdict') as verdict, \
                mock.patch('apps.scholarship.resolution.sync_resolution_items') as sync:
            self._run('--apply')
        for m in (gem, ocr, verdict, sync):
            m.assert_not_called()
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(self._status(doc), 'suspect')
