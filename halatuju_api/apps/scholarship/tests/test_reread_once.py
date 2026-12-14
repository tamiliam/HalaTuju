"""The hourly sweep reads a document's stamp field ONCE (a paid read), even when the read cannot write it.
A landed re-read rebuilds `vision_fields` and drops `APPROVAL_TRIED`; `read_approval` returns early for a government
payslip and for a known bank's statement in the support slot, so the sweep picked the same documents every hour.
The REAL re-read pipeline runs; only Vision OCR, Gemini and Storage are mocked. Invented people only."""
import io
from unittest import mock

from django.test import override_settings
from django.utils import timezone

from apps.scholarship.income_declaration import APPROVAL_TRIED
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.services import reprocess_unread_ic_documents
from apps.scholarship.tests.factories import clean_card_documents
from apps.scholarship.tests.test_req90_p2f2c_income_switch import FATHER, IncomeSwitchBase

_GOVT = ('KERAJAAN MALAYSIA\nJABATAN AKAUNTAN NEGARA MALAYSIA\nPENYATA GAJI\nTest Worker\nGRED N19\n'
         'GAJI POKOK 1,150.00\nIMBUHAN TETAP 50.00\nGAJI BERSIH 1,150.00')
_LETTER = ('KEDAI CONTOH\nTo whom it may concern\nTest Worker works with us as a cleaner.\n'
           'His monthly salary is RM1,150.00')
_BANK = 'MAYBANK\nACCOUNT STATEMENT\nTest Worker\nSalary 1,150.00'
_NO_STAMP = {'issuer_header': 'KEDAI CONTOH', 'approver_name': '', 'approver_title': '',
             'has_stamp_or_signature': 'no', 'has_stamp': 'no', 'has_signature': 'no'}


def _page():
    from PIL import Image
    out = io.BytesIO()
    Image.new('RGB', (200, 200), (90, 90, 90)).save(out, 'PNG')
    return out.getvalue()


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)
class SweepReadsOnceTests(IncomeSwitchBase):
    def stored(self, doc_type, seen=None, fields=None):
        app = self.app()
        clean_card_documents(app)
        auth = {'status': 'suspect', 'doc_seen': seen, 'markers': {}, 'model_version': '1.2.0'}
        return self.doc(app, doc_type, fields={'name': FATHER, 'net_income': 'RM1,150.00', **(fields or {})},
                        more={'authenticity': auth} if seen else {}, content_type='image/png')

    def sweeps(self, doc, text, fields, runs=3, stamp_fails=False):
        """(OCR calls, text-read calls, stamp-read calls) over ``runs`` hourly runs of the real sweep."""
        text = text.replace('Test Worker', FATHER)
        calls = {'ocr': 0, 'text': 0, 'stamp': 0}

        def ocr(d, **_kw):
            calls['ocr'] += d.pk == doc.pk
            return {'text': text, 'error': '', 'image': _page(), 'words': []}

        def gemini(*_a, image=None, **_kw):
            if image is not None:
                calls['stamp'] += 1
                return {'_error': 'service_error: gemini 503'} if stamp_fails else dict(_NO_STAMP)
            calls['text'] += 1
            return {'name': FATHER, 'net_income': 'RM1,150.00', 'period': 'March 2026', 'warnings': [], **fields}
        with mock.patch('apps.scholarship.vision.ocr_document_full', side_effect=ocr), \
                mock.patch('apps.scholarship.vision._call_gemini_json', side_effect=gemini), \
                mock.patch('apps.scholarship.vision._fetch_image_bytes', return_value=_page()), \
                mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False):
            for _ in range(runs):
                reprocess_unread_ic_documents()
        doc.refresh_from_db()
        return calls

    def test_government_payslip_is_read_once(self):
        doc = self.stored('salary_slip', seen='govt')
        calls = self.sweeps(doc, _GOVT, {})
        self.assertEqual(calls['ocr'], 1)
        self.assertIn(APPROVAL_TRIED, doc.vision_fields)
        self.assertNotIn('has_stamp_or_signature', doc.vision_fields['fields'])

    def test_bank_statement_in_the_support_slot_is_read_once(self):
        doc = self.stored('income_support_doc', fields={'amount': 'RM1,150.00'})
        calls = self.sweeps(doc, _BANK, {'amount': 'RM1,150.00', 'kind': 'bank_statement', 'issuer': 'MAYBANK'})
        self.assertEqual(calls['ocr'], 1)
        self.assertIn(APPROVAL_TRIED, doc.vision_fields)

    def test_support_letter_that_gets_its_stamp_field_is_done(self):
        doc = self.stored('income_support_doc', fields={'amount': 'RM1,150.00'})
        calls = self.sweeps(doc, _LETTER, {'amount': 'RM1,150.00', 'kind': 'employer_letter', 'issuer': 'KEDAI CONTOH'})
        self.assertEqual((calls['ocr'], calls['stamp']), (1, 1))
        self.assertIn('has_stamp_or_signature', doc.vision_fields['fields'])

    def test_a_failed_read_is_still_retried(self):
        doc = self.stored('income_support_doc', fields={'amount': 'RM1,150.00'})
        calls = self.sweeps(doc, _LETTER, {'amount': 'RM1,150.00', 'kind': 'employer_letter', 'issuer': 'KEDAI CONTOH'},
                            stamp_fails=True)
        self.assertEqual(calls['ocr'], 3)
        self.assertNotIn(APPROVAL_TRIED, doc.vision_fields)

    def test_marker_write_changes_only_its_own_key(self):
        doc = self.stored('salary_slip', seen='govt')
        self.sweeps(doc, _GOVT, {}, runs=1)
        landed = dict(doc.vision_fields)
        self.assertIn(APPROVAL_TRIED, landed)
        # Take the marker off, as a landed re-read leaves it, and run only the marker step.
        from apps.scholarship.services.read_retry import _keep_approval_tried
        bare = {k: v for k, v in landed.items() if k != APPROVAL_TRIED}
        ApplicantDocument.objects.filter(pk=doc.pk).update(vision_fields=bare)
        _keep_approval_tried(doc, 12345)
        doc.refresh_from_db()
        self.assertEqual(doc.vision_fields, {**bare, APPROVAL_TRIED: 12345})

    def test_a_newer_read_is_not_overwritten(self):
        doc = self.stored('salary_slip', seen='govt')
        self.sweeps(doc, _GOVT, {}, runs=1)
        from apps.scholarship.services import read_retry
        bare = {k: v for k, v in doc.vision_fields.items() if k != APPROVAL_TRIED}
        ApplicantDocument.objects.filter(pk=doc.pk).update(vision_fields=bare)
        real = ApplicantDocument.objects.filter

        def racing(*a, **kw):
            qs = real(*a, **kw)
            if 'vision_fields_run_at' in kw:     # a newer read lands between the refresh and the write
                real(pk=doc.pk).update(vision_fields_run_at=timezone.now())
            return qs
        with mock.patch.object(read_retry.ApplicantDocument.objects, 'filter', side_effect=racing):
            read_retry._keep_approval_tried(doc, 12345)
        doc.refresh_from_db()
        self.assertNotIn(APPROVAL_TRIED, doc.vision_fields)
