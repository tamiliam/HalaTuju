"""Request #88 v2a: a SCANNED multi-page salary slip PDF is read on up to 3 pages (one Cloud Vision call a page), the
pages joined in order and kept; ``text`` stays page 1's, so every other reader sees what it saw before (review round 1).
Other files and types make exactly the calls they made before. Vision, Gemini and the page render are mocked: no
network, no pdfium. Synthetic text only, no PII."""
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings

from apps.scholarship import vision
from apps.scholarship.genuineness.salary_doc import PAGE_BREAK
from apps.scholarship.tests.factories import create_document, make_application
from apps.scholarship.vision.field_extraction import _compute_field_read

_PAGE = 'PAYMENT VOUCHER\nPay to: Test Payee\nDescription {desc}\nMonth: {month}\nAmount RM1,000.00'
P1 = _PAGE.format(desc='OFFICE ITEMS', month='January 2026')
P2 = _PAGE.format(desc='ROAD TOLL', month='February 2026')
P3 = 'PAYMENT VOUCHER\nPay to: Test Payee\nBeing payment of salary for March 2026\nAmount RM1,000.00'
_WORDS = [{'text': 'PAYMENT', 'cx': 1, 'cy': 1, 'h': 1, 'angle': 0, 'wlen': 1, 'wh': 1}]
_PDF = b'%PDF-1.4 scanned bytes'


def _read(text='', error=None):
    return {'text': text, 'words': list(_WORDS) if text else [], 'error': error}


class _Scanned:
    """Patch the fetch, the (empty) text layer, the page count, the page renders and the Vision seam."""

    def _scan(self, *, page_reads, pages=3, pngs=None, doc_type='salary_slip', content_type='application/pdf',
            data=_PDF, layer='', reader='full'):
        doc = SimpleNamespace(storage_path='test/salary/1.pdf', content_type=content_type, application=None,
                              doc_type=doc_type, pk=None)
        pngs = [f'PNG{i}'.encode() for i in range(1, min(pages, 3) + 1)] if pngs is None else pngs
        vision_seam = 'apps.scholarship.vision._vision_words' if reader == 'full' else \
            'apps.scholarship.vision._vision_document_text'
        with patch('apps.scholarship.vision._fetch_image_bytes', return_value=data), \
             patch('apps.scholarship.vision._pdf_text_layer', return_value=layer), \
             patch('apps.scholarship.vision._pdf_first_page_png', return_value=b'PNG1'), \
             patch('apps.scholarship.pdf_pages.pdf_page_count', return_value=pages) as count, \
             patch('apps.scholarship.pdf_pages.pdf_page_pngs', return_value=pngs) as render, \
             patch(vision_seam, side_effect=list(page_reads)) as seam, \
             patch('apps.scholarship.ocr_keep.keep') as keep:
            out = vision.ocr_document_full(doc) if reader == 'full' else vision.ocr_document(doc)
        self.kept = keep.call_args.args[1] if keep.call_args else None
        return out, seam, count, render


class MultiPageScannedSalarySlip(_Scanned, SimpleTestCase):
    def test_three_pages_are_read_and_joined_in_order(self):
        out, seam, _c, render = self._scan(page_reads=[_read(P1), _read(P2), _read(P3)])
        self.assertEqual(seam.call_count, 3)
        self.assertEqual(out['text'], P1)                 # every other reader: page 1, as before
        self.assertEqual(out['pages_text'], PAGE_BREAK.join([P1, P2, P3]))
        self.assertEqual(self.kept, out['pages_text'])    # the kept text holds every page read
        self.assertEqual((out['pages_read'], out['pages_failed']), (3, 0))
        self.assertEqual([c.args for c in seam.call_args_list[1:]], [(b'PNG2', 'image/png'), (b'PNG3', 'image/png')])
        render.assert_called_once_with(_PDF, 3)
        self.assertEqual(out['words'], _WORDS)          # page 1's boxes only, never a mixed multi-page list
        self.assertIsNone(out['error'])

    def test_a_five_page_file_makes_at_most_three_calls(self):
        out, seam, _c, render = self._scan(page_reads=[_read(P1), _read(P2), _read(P3)], pages=5)
        self.assertEqual(seam.call_count, 3)
        self.assertEqual((out['pages_read'], out['pages_failed']), (3, 0))     # pages past 3 are not read, not failed
        render.assert_called_once_with(_PDF, 3)

    def test_a_failed_page_2_keeps_pages_1_and_3(self):
        for bad in (_read(error='Vision down'), _read('   ')):
            with self.subTest(bad=bad):
                out, seam, _c, _r = self._scan(page_reads=[_read(P1), bad, _read(P3)])
                self.assertEqual(seam.call_count, 3)
                self.assertEqual(out['text'], P1)
                self.assertEqual(out['pages_text'], PAGE_BREAK.join([P1, P3]))
                self.assertEqual((out['pages_read'], out['pages_failed']), (2, 1))
                self.assertIsNone(out['error'])

    def test_a_page_that_fails_to_render_keeps_the_pages_before_it(self):
        out, seam, _c, _r = self._scan(page_reads=[_read(P1), _read(P2)], pngs=[b'PNG1', b'PNG2'])
        self.assertEqual(seam.call_count, 2)
        self.assertEqual(out['pages_text'], PAGE_BREAK.join([P1, P2]))
        self.assertEqual((out['pages_read'], out['pages_failed']), (2, 1))

    def test_a_failed_page_1_is_todays_failure(self):
        for bad in (_read(error='Vision down'), {'words': [], 'text': '', 'error': 'no image'}):
            with self.subTest(bad=bad):
                out, seam, count, render = self._scan(page_reads=[bad])
                self.assertEqual(seam.call_count, 1)
                count.assert_not_called()
                render.assert_not_called()
                self.assertEqual((out['text'], out['error']), ('', bad['error']))
                self.assertNotIn('pages_text', out)

    def test_ocr_document_reads_the_later_pages_too(self):
        out, seam, _c, _r = self._scan(page_reads=[_read(P1), _read(P2), _read(P3)], reader='text')
        self.assertEqual(seam.call_count, 3)
        self.assertEqual(out['text'], P1)
        self.assertEqual(out['pages_text'], PAGE_BREAK.join([P1, P2, P3]))
        self.assertEqual(self.kept, out['pages_text'])


class NoExtraCallAnywhereElse(_Scanned, SimpleTestCase):
    """The same Vision calls as before #88 v2a: exactly one, or none for a text layer."""

    def test_a_single_page_scan_makes_one_call(self):
        out, seam, _c, render = self._scan(page_reads=[_read(P3)], pages=1)
        self.assertEqual(seam.call_count, 1)
        render.assert_not_called()
        self.assertEqual(out['text'], P3)
        self.assertNotIn('pages_text', out)

    def test_an_image_upload_makes_one_call(self):
        out, seam, count, render = self._scan(page_reads=[_read(P3)], content_type='image/jpeg', data=b'\xff\xd8 jpeg')
        self.assertEqual(seam.call_count, 1)
        count.assert_not_called()
        render.assert_not_called()
        self.assertEqual(out['text'], P3)

    def test_a_text_layer_pdf_makes_no_call(self):
        layer = '\n'.join([P1, P2, P3])
        out, seam, count, _r = self._scan(page_reads=[], layer=layer)
        self.assertEqual(seam.call_count, 0)
        count.assert_not_called()
        self.assertEqual(out['text'], layer)

    def test_another_type_reads_page_1_only(self):
        for doc_type in ('epf', 'income_support_doc', 'results_slip', 'water_bill'):
            with self.subTest(doc_type=doc_type):
                out, seam, count, render = self._scan(page_reads=[_read(P1)], doc_type=doc_type)
                self.assertEqual(seam.call_count, 1)
                count.assert_not_called()
                render.assert_not_called()
                self.assertEqual(out['text'], P1)
                self.assertNotIn('pages_text', out)

    def test_ocr_document_single_page_and_other_types_make_one_call(self):
        for pages, doc_type in ((1, 'salary_slip'), (3, 'epf')):
            with self.subTest(pages=pages, doc_type=doc_type):
                out, seam, _c, render = self._scan(page_reads=[_read(P1)], pages=pages, doc_type=doc_type,
                                                 reader='text')
                self.assertEqual(seam.call_count, 1)
                render.assert_not_called()
                self.assertEqual(out['text'], P1)


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)
class TheReadServesTheLatestVoucherMonth(TestCase):
    """The whole read: page 1 for every other reader; a later voucher page that decided is the page Gemini and the
    approval rule read, so the amount and the served month come from one page."""

    def _read(self, pages, ai_period='January 2026', pages_failed=0, ai_fields=None):
        doc = create_document(application=make_application('submitted'), doc_type='salary_slip',
                              household_member='father', storage_path='x/v2a', content_type='application/pdf')
        ai = {'fields': ai_fields if ai_fields is not None else
              {'name': 'Test Payee', 'period': ai_period, 'gross_income': '1000'}, 'warnings': [], 'error': None}
        ocr = {'text': pages[0], 'words': None, 'image': b'x', 'error': None}
        if len(pages) > 1:
            ocr.update(pages_text=PAGE_BREAK.join(pages), pages_read=len(pages), pages_failed=pages_failed)
        with patch('apps.scholarship.vision.extract_document_fields', return_value=ai) as gemini, \
             patch('apps.scholarship.vision.field_extraction._read_approval',
                   side_effect=lambda d, ex, t, f: ex) as approval:
            r = _compute_field_read(doc, names=['Test Payee'], ocr=ocr)
        self.gemini_text = gemini.call_args.args[0] if gemini.call_args else None
        self.approval_text = approval.call_args.args[2] if approval.call_args else None
        return r

    def test_a_three_page_voucher_reads_informal_with_the_newest_month_from_the_deciding_page(self):
        r = self._read([P1, P2, P3], pages_failed=0)
        self.assertEqual((r['authenticity']['status'], r['authenticity']['doc_seen']), ('suspect', 'informal'))
        self.assertEqual(r['fields']['period'], 'March 2026')
        self.assertEqual(self.gemini_text, P3)            # one Gemini call, on the page that decided
        self.assertEqual(self.approval_text, P3)
        self.assertEqual((r['pages_read'], r['pages_failed']), (3, 0))

    def test_a_missing_page_is_visible(self):
        r = self._read([P1, P3], pages_failed=1)
        self.assertEqual((r['pages_read'], r['pages_failed']), (2, 1))

    def test_page_1_alone_stays_not_salary_and_keeps_the_ai_month(self):
        r = self._read([P1])
        self.assertEqual(r['authenticity']['status'], 'not_salary')
        self.assertEqual(r['fields']['period'], 'January 2026')
        self.assertEqual(self.gemini_text, P1)
        self.assertNotIn('pages_read', r)

    def test_a_payslip_plus_an_epf_page_reads_as_the_payslip_on_page_1(self):
        slip = 'SLIP GAJI\nGaji Pokok 2,000.00\nKWSP 220.00\nPERKESO 9.75\nGaji Bersih 1,770.25\nBulan: Mac 2026'
        epf = 'KUMPULAN WANG SIMPANAN PEKERJA\nPENYATA AHLI\nCaruman Ahli 2026'
        r = self._read([slip, epf], ai_period='Mac 2026')
        self.assertEqual(r['authenticity']['doc_seen'], 'private')
        self.assertEqual(r['fields']['period'], 'Mac 2026')
        self.assertEqual(self.gemini_text, slip)

    def test_no_period_is_served_on_a_wrong_document_read(self):
        from apps.scholarship.vision.field_extraction import _serve_voucher_period
        for verdict in ('wrong_doc', 'unreadable', 'review_manually'):
            with self.subTest(verdict=verdict):
                result = {'fields': {'period': 'January 2026'}, 'student_verdict': verdict, 'error': ''}
                _serve_voucher_period(result, {'text': P1, 'pages_text': PAGE_BREAK.join([P1, P3])})
                self.assertEqual(result['fields']['period'], 'January 2026')


class TheIncomeSlotMoveReadsPage1Only(TestCase):
    """`_reslot_income_doc` (salary slip -> EPF) reads ``ocr['text']``, page 1: an EPF statement on page 2 of a
    payslip never moves the payslip."""

    def test_a_payslip_plus_an_epf_page_is_not_reslotted(self):
        from apps.scholarship.views.document_rules import _reslot_income_doc
        doc = create_document(application=make_application('submitted'), doc_type='salary_slip',
                              household_member='father', storage_path='x/v2a-epf', content_type='application/pdf')
        slip, epf = 'SLIP GAJI\nGaji Pokok 2,000.00\nKWSP 220.00', 'KWSP\nPENYATA AHLI'
        seen = []

        def parse(doc_type, text):
            seen.append(text)
            return {'kind': 'epf'} if 'PENYATA AHLI' in text else None
        with patch('apps.scholarship.doc_parse.parse_by_labels', side_effect=parse):
            moved = _reslot_income_doc(doc, {'text': slip, 'pages_text': PAGE_BREAK.join([slip, epf])})
        self.assertFalse(moved)
        self.assertEqual(seen, [slip])
        doc.refresh_from_db()
        self.assertEqual(doc.doc_type, 'salary_slip')


class TheEpfKeptTextReparseReadsPage1Only(TestCase):
    """`reparse_epf_kept_text` re-reads page 1 of a kept multi-page salary read (the text the reader saw), so an
    EPF table on page 2 is never reparsed."""

    def test_an_epf_page_2_is_never_reparsed(self):
        from django.utils import timezone

        from apps.scholarship.management.commands.reparse_epf_kept_text import Command
        from apps.scholarship.models import ApplicantDocumentOcrText
        doc = create_document(application=make_application('submitted'), doc_type='epf',
                              household_member='father', storage_path='x/v2a-kept', content_type='application/pdf')
        slip, epf = 'PAYMENT VOUCHER\nPay to: Test Payee', 'KWSP PENYATA AHLI\nCaruman Ahli 2026'
        ApplicantDocumentOcrText.objects.create(document=doc, text=PAGE_BREAK.join([slip, epf]),
                                                source='vision_ocr', stored_at=timezone.now())
        cmd = 'apps.scholarship.management.commands.reparse_epf_kept_text.'
        with patch(cmd + 'supporting_read_context', return_value={}), \
             patch(cmd + 'read_fields_offline', return_value={'error': 'stop'}) as read:
            Command._plan(doc)
        self.assertEqual(read.call_args.kwargs['text'], slip)
