"""Request #88 v2a: a SCANNED multi-page salary slip PDF is read on up to 3 pages (one Cloud Vision call a page), the
pages joined in order; other files and types make exactly the calls they made before. Vision and the page render are
mocked: no network, no pdfium. Synthetic text only, no PII."""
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
P3 = _PAGE.format(desc='SALARY', month='March 2026')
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
             patch(vision_seam, side_effect=list(page_reads)) as seam:
            out = vision.ocr_document_full(doc) if reader == 'full' else vision.ocr_document(doc)
        return out, seam, count, render


class MultiPageScannedSalarySlip(_Scanned, SimpleTestCase):
    def test_three_pages_are_read_and_joined_in_order(self):
        out, seam, _c, render = self._scan(page_reads=[_read(P1), _read(P2), _read(P3)])
        self.assertEqual(seam.call_count, 3)
        self.assertEqual(out['text'], PAGE_BREAK.join([P1, P2, P3]))
        self.assertEqual([c.args for c in seam.call_args_list[1:]], [(b'PNG2', 'image/png'), (b'PNG3', 'image/png')])
        render.assert_called_once_with(_PDF, 3)
        self.assertEqual(out['words'], _WORDS)          # page 1's boxes only, never a mixed multi-page list
        self.assertIsNone(out['error'])

    def test_a_five_page_file_makes_at_most_three_calls(self):
        out, seam, _c, render = self._scan(page_reads=[_read(P1), _read(P2), _read(P3)], pages=5)
        self.assertEqual(seam.call_count, 3)
        render.assert_called_once_with(_PDF, 3)

    def test_a_failed_page_2_keeps_pages_1_and_3(self):
        for bad in (_read(error='Vision down'), _read('   ')):
            with self.subTest(bad=bad):
                out, seam, _c, _r = self._scan(page_reads=[_read(P1), bad, _read(P3)])
                self.assertEqual(seam.call_count, 3)
                self.assertEqual(out['text'], PAGE_BREAK.join([P1, P3]))
                self.assertIsNone(out['error'])

    def test_a_page_that_fails_to_render_keeps_the_pages_before_it(self):
        out, seam, _c, _r = self._scan(page_reads=[_read(P1), _read(P2)], pngs=[b'PNG1', b'PNG2'])
        self.assertEqual(seam.call_count, 2)
        self.assertEqual(out['text'], PAGE_BREAK.join([P1, P2]))

    def test_a_failed_page_1_is_todays_failure(self):
        for bad in (_read(error='Vision down'), {'words': [], 'text': '', 'error': 'no image'}):
            with self.subTest(bad=bad):
                out, seam, count, render = self._scan(page_reads=[bad])
                self.assertEqual(seam.call_count, 1)
                count.assert_not_called()
                render.assert_not_called()
                self.assertEqual((out['text'], out['error']), ('', bad['error']))

    def test_ocr_document_reads_the_later_pages_too(self):
        out, seam, _c, _r = self._scan(page_reads=[_read(P1), _read(P2), _read(P3)], reader='text')
        self.assertEqual(seam.call_count, 3)
        self.assertEqual(out['text'], PAGE_BREAK.join([P1, P2, P3]))


class NoExtraCallAnywhereElse(_Scanned, SimpleTestCase):
    """The same Vision calls as before #88 v2a: exactly one, or none for a text layer."""

    def test_a_single_page_scan_makes_one_call(self):
        out, seam, _c, render = self._scan(page_reads=[_read(P3)], pages=1)
        self.assertEqual(seam.call_count, 1)
        render.assert_not_called()
        self.assertEqual(out['text'], P3)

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
    """The whole read on the joined text: Type informal (not red) and Date the newest qualifying month, whatever
    month the AI picked."""

    def _read(self, text, ai_period='January 2026'):
        doc = create_document(application=make_application('submitted'), doc_type='salary_slip',
                              household_member='father', storage_path='x/v2a', content_type='application/pdf')
        ai = {'fields': {'name': 'Test Payee', 'period': ai_period, 'gross_income': '1000'}, 'warnings': [],
              'error': None}
        with patch('apps.scholarship.vision.extract_document_fields', return_value=ai), \
             patch('apps.scholarship.vision.field_extraction._read_approval', side_effect=lambda d, ex, t, f: ex):
            return _compute_field_read(doc, names=['Test Payee'],
                                       ocr={'text': text, 'words': None, 'image': b'x', 'error': None})

    def test_a_three_page_voucher_reads_informal_with_the_newest_month(self):
        r = self._read(PAGE_BREAK.join([P1, P2, P3]))
        self.assertEqual((r['authenticity']['status'], r['authenticity']['doc_seen']), ('suspect', 'informal'))
        self.assertEqual(r['fields']['period'], 'March 2026')

    def test_page_1_alone_stays_not_salary_and_keeps_the_ai_month(self):
        r = self._read(P1)
        self.assertEqual(r['authenticity']['status'], 'not_salary')
        self.assertEqual(r['fields']['period'], 'January 2026')

    def test_a_payslip_keeps_the_ai_month(self):
        slip = 'SLIP GAJI\nGaji Pokok 2,000.00\nKWSP 220.00\nPERKESO 9.75\nGaji Bersih 1,770.25\nBulan: Mac 2026'
        r = self._read(slip, ai_period='Mac 2026')
        self.assertEqual(r['authenticity']['doc_seen'], 'private')
        self.assertEqual(r['fields']['period'], 'Mac 2026')
