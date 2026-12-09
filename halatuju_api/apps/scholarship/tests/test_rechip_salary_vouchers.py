"""Request #88 Part 2, Rule 2 — `rechip_salary_vouchers`: stored not_salary payslips that 1.4.0 reads as a
payment voucher are re-chipped informal from stored OCR text, on open cases only. Count only / --dry-run are
read-only; --apply writes. The command itself makes no AI call, sends nothing and re-runs no verdict; the moved
row then takes one paid approval re-read in the hourly sweep (pinned below). Synthetic rows and text only."""
import re
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.scholarship.genuineness.salary_doc import MODEL_VERSION
from apps.scholarship.models import ApplicantDocument, ApplicantDocumentOcrText
from apps.scholarship.services.read_retry import approval_unchecked_documents
from apps.scholarship.tests.factories import create_document, make_application

_NO_FIELDS = 'no recognisable payslip fields (wage/deduction labels absent)'
_VOUCHER = 'PAYMENT VOUCHER\nPay to: Test Payee\nSalary for March 2026\nAmount: RM1,000.00'
_RECEIPT = _VOUCHER + '\nOFFICIAL RECEIPT'
_BLANK = 'hello world'


class RechipSalaryVouchersTest(TestCase):
    def setUp(self):
        self.app = make_application('submitted')
        self.n = 0

    def _slip(self, text=None, version='1.3.0', status='not_salary', doc_type='salary_slip', app=None, **kw):
        self.n += 1
        auth = {'status': status, 'doc_seen': status, 'probability': 0.10, 'reason': _NO_FIELDS,
                'model_version': version, 'markers': {'statutory': 0, 'wage': 0, 'kwsp': False}}
        doc = create_document(application=app or self.app, doc_type=doc_type, household_member='father',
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
        self.assertIn('not_salary -> not_salary: 2', out)        # receipt, blank text
        self.assertIn(f'already read by {MODEL_VERSION} (left as it is): 1', out)
        self.assertIn('no stored text: 1', out)
        self.assertIn('unknown model: 1', out)
        self.assertIn('1 documents on 1 open cases would move to informal; each then gets one paid approval '
                      're-read in the hourly sweep (about 1 Vision + 2 Gemini calls each)', out)
        self.assertIn('open cases affected (upper bound for knock-on ask emails', out)
        self.assertIn('vouchers on closed cases (never written): 0', out)
        self.assertNotIn('document ', out)
        self.assertNotIn('Test Payee', out)
        self.assertNotIn('1,000', out)
        self.assertEqual(self._status(d['voucher']), 'not_salary')

    def test_dry_run_lists_ids_with_old_and_new_family_only(self):
        d = self._mixed()
        out = self._run('--dry-run')
        self.assertIn(f"document {d['voucher'].id} (application {self.app.id}): not_salary -> informal (re-chip)",
                      out)
        self.assertIn(f"document {d['receipt'].id} (application {self.app.id}): not_salary -> not_salary "
                      "(left as it is)", out)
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

    def test_a_voucher_on_a_closed_case_is_counted_apart_and_never_written(self):
        closed = self._slip(_VOUCHER, app=make_application('submitted', status='rejected'))
        open_doc = self._slip(_VOUCHER)
        out = self._run('--dry-run')
        self.assertIn(f'document {closed.id} (application {closed.application_id}): not_salary -> informal '
                      '(closed case, never written)', out)
        self.assertIn('vouchers on closed cases (never written): 1', out)
        self.assertIn('1 documents on 1 open cases would move', out)
        out = self._run('--apply')
        self.assertIn('written=1', out)
        self.assertEqual(self._status(closed), 'not_salary')
        self.assertEqual(self._status(open_doc), 'suspect')

    def test_after_apply_the_hourly_sweep_selects_the_row_for_one_paid_approval_read(self):
        """B1: the cost the count line states is real: a moved row is an informal payslip never asked its
        approval fields, so `approval_unchecked_documents` (the sweep's selector) picks it."""
        doc = self._slip(_VOUCHER)
        self.assertNotIn(doc.id, [d.id for d in approval_unchecked_documents(50, use_cursor=False)])
        self._run('--apply')
        self.assertIn(doc.id, [d.id for d in approval_unchecked_documents(50, use_cursor=False)])

    def _assert_read_only(self, *args):
        self._mixed()
        self._slip(_VOUCHER, app=make_application('submitted', status='rejected'))
        with CaptureQueriesContext(connection) as ctx, \
                mock.patch.object(ApplicantDocument, 'save') as save, \
                mock.patch('apps.scholarship.services.reprocess_sweep.reprocess_unread_ic_documents') as sweep, \
                mock.patch('apps.scholarship.services.read_retry.approval_unchecked_documents') as selector, \
                mock.patch('apps.scholarship.resolution.sync_resolution_items') as sync, \
                mock.patch('django.core.mail.EmailMessage.send') as send, \
                mock.patch('django.core.mail.send_mail') as send_mail:
            out = self._run(*args)
        writes = [q['sql'] for q in ctx.captured_queries
                  if re.match(r'\s*(INSERT|UPDATE|DELETE)\b', q['sql'], re.IGNORECASE)]
        self.assertEqual(writes, [])
        for m in (save, sweep, selector, sync, send, send_mail):
            m.assert_not_called()
        self.assertEqual(len(mail.outbox), 0)
        self.assertIn('nothing written (read-only', out)

    def test_count_mode_is_read_only(self):
        self._assert_read_only()

    def test_dry_run_is_read_only(self):
        self._assert_read_only('--dry-run')

    def test_no_ai_no_storage_no_email_no_verdict_no_asks(self):
        doc = self._slip(_VOUCHER)
        # N4: patch every name the AI is reached through: `read_approval` calls `vision._call_gemini_json`,
        # the IC / slip reads call it through `gemini_read`'s module alias `_v`, which IS `vision`.
        with mock.patch('apps.scholarship.vision._call_gemini_json') as gem, \
                mock.patch('apps.scholarship.vision.gemini_read._call_gemini_json') as gem_def, \
                mock.patch('apps.scholarship.income_declaration.read_approval') as approval, \
                mock.patch('apps.scholarship.vision.ocr.ocr_document_full') as ocr, \
                mock.patch('apps.scholarship.vision.run_vision_for_document') as vision_run, \
                mock.patch('apps.scholarship.verdict_engine.build_verdict') as verdict, \
                mock.patch('apps.scholarship.resolution.sync_resolution_items') as sync:
            self._run('--apply')
        for m in (gem, gem_def, approval, ocr, vision_run, verdict, sync):
            m.assert_not_called()
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(self._status(doc), 'suspect')
