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
from apps.scholarship.tests.test_salary_voucher_multipage import on_today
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

    def test_the_pdf_page_of_each_text_read_is_served(self):
        out, _s, _c, _r = self._scan(page_reads=[_read(P1), _read(P2), _read(P3)])
        self.assertEqual(out['pages_at'], [1, 2, 3])
        out, _s, _c, _r = self._scan(page_reads=[_read(P1), _read(error='Vision down'), _read(P3)])
        self.assertEqual(out['pages_at'], [1, 3])          # a failed page 2: P3 is still PDF page 3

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


class AVoucherOnPageOne(_Scanned, SimpleTestCase):
    def test_its_later_pages_are_read_too(self):
        """n88a: the newest voucher page decides, so a voucher on page 1 no longer ends the read."""
        newer = P3.replace('March', 'April')
        for reader in ('full', 'text'):
            with self.subTest(reader=reader):
                out, seam, _c, _r = self._scan(page_reads=[_read(P3), _read(P2), _read(newer)], pages=5, reader=reader)
                self.assertEqual(seam.call_count, 3)                               # never more than 3 pages
                self.assertEqual(out['text'], P3)
                self.assertEqual(out['pages_text'], PAGE_BREAK.join([P3, P2, newer]))


class NoExtraCallAnywhereElse(_Scanned, SimpleTestCase):
    """The same Vision calls as before #88 v2a: exactly one, or none for a text layer."""

    def test_a_payslip_on_page_1_makes_one_call(self):
        """v3a: a later page is read only when it may decide: page 1 reads not_salary, or (1.6.0) is a voucher."""
        payslip = 'SLIP GAJI\nGaji Pokok 2,000.00\nKWSP 220.00\nPERKESO 9.75\nGaji Bersih 1,770.25\nBulan: Mac 2026'
        informal = 'SLIP GAJI\nGaji Pokok 1,500.00\nGaji Bersih 1,500.00\nBulan: Mac 2026'
        for page1 in (payslip, informal):                # a private payslip; an informal one (not a voucher)
            for reader in ('full', 'text'):
                with self.subTest(page1=page1[:12], reader=reader):
                    out, seam, count, render = self._scan(page_reads=[_read(page1)], reader=reader)
                    self.assertEqual(seam.call_count, 1)
                    count.assert_not_called()
                    render.assert_not_called()
                    self.assertEqual(out['text'], page1)
                    self.assertNotIn('pages_text', out)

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


@on_today
@override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)
class TheReadServesTheLatestVoucherMonth(TestCase):
    """The whole read: page 1 for every other reader; a later voucher page that decided is the page Gemini and the
    approval rule read, so the amount and the served month come from one page."""

    def _read(self, pages, ai_period='January 2026', pages_failed=0, ai_fields=None, pages_at=None, ai=None):
        """``ai``: optional stand-in for Gemini, called with the text it is given (v4a)."""
        doc = create_document(application=make_application('submitted'), doc_type='salary_slip',
                              household_member='father', storage_path='x/v2a', content_type='application/pdf')
        ai_result = {'fields': ai_fields if ai_fields is not None else
                     {'name': 'Test Payee', 'period': ai_period, 'gross_income': '1000'}, 'warnings': [], 'error': None}
        ocr = {'text': pages[0], 'words': None, 'image': b'x', 'error': None}
        if len(pages) > 1:
            ocr.update(pages_text=PAGE_BREAK.join(pages), pages_read=len(pages), pages_failed=pages_failed,
                       pages_at=pages_at or list(range(1, len(pages) + 1)))
        reads = {'side_effect': lambda text, *a, **k: ai(text)} if callable(ai) else {'return_value': ai_result}
        with patch('apps.scholarship.vision.extract_document_fields', **reads) as gemini, \
             patch('apps.scholarship.vision.field_extraction._read_approval',
                   side_effect=lambda d, ex, t, f, **kw: ex) as approval:
            r = _compute_field_read(doc, names=['Test Payee'], ocr=ocr)
        self.gemini_text = gemini.call_args.args[0] if gemini.call_args else None
        self.approval_text = approval.call_args.args[2] if approval.call_args else None
        self.approval_page = approval.call_args.kwargs.get('page') if approval.call_args else None
        return r

    def test_a_three_page_voucher_reads_informal_with_the_newest_month_from_the_deciding_page(self):
        r = self._read([P1, P2, P3], pages_failed=0)
        self.assertEqual((r['authenticity']['status'], r['authenticity']['doc_seen']), ('suspect', 'informal'))
        self.assertEqual(r['fields']['period'], 'March 2026')
        self.assertEqual(self.gemini_text, P3)            # one Gemini call, on the page that decided
        self.assertEqual(self.approval_text, P3)
        self.assertEqual(self.approval_page, 3)           # v3a: the approval image is the deciding page
        self.assertEqual((r['pages_read'], r['pages_failed']), (3, 0))

    def test_a_payment_date_on_page_2_never_outranks_the_newest_wage_month_on_page_3(self):
        """v4a (H1): "Feb 2026 pada 5 Mac 2026" is February, so page 3's March wins with page 3's own amount."""
        feb = 'PAYMENT VOUCHER\nPay to: Test Payee\nBayaran gaji Feb 2026 pada 5 Mac 2026\nAmount RM900.00'
        mar = 'PAYMENT VOUCHER\nPay to: Test Payee\nBayaran gaji Mac 2026\nAmount RM1,500.00'

        def gemini(text):     # the stand-in reads the amount off the page it is given
            amount = '1500' if 'RM1,500.00' in text else '900' if 'RM900.00' in text else ''
            return {'fields': {'name': 'Test Payee', 'period': 'April 2026', 'gross_income': amount},
                    'warnings': [], 'error': None}
        r = self._read([P1, feb, mar], ai=gemini)
        self.assertEqual((r['fields']['period'], r['fields']['gross_income']), ('March 2026', '1500'))
        self.assertEqual((self.gemini_text, self.approval_page), (mar, 3))

    def test_a_newer_voucher_behind_a_voucher_page_1_serves_its_own_month_amount_and_approval(self):
        """n88a (TD-978): page 1 is a voucher too; the NEWEST voucher page is the one Gemini and the approval read."""
        page = 'PAYMENT VOUCHER\nPay to: Test Payee\n{date} SALARY\nAmount RM{amount}'
        jul = page.format(date='31 July 2026', amount='900.00')
        sep = page.format(date='30 September 2026', amount='1,500.00')
        aug = page.format(date='31 August 2026', amount='1,200.00')

        def gemini(text):
            amount = '1500' if '1,500.00' in text else '900' if '900.00' in text else '1200'
            return {'fields': {'name': 'Test Payee', 'period': '', 'gross_income': amount}, 'warnings': [], 'error': None}
        r = self._read([jul, sep, aug], ai=gemini)
        self.assertEqual(r['authenticity']['doc_seen'], 'informal')
        self.assertEqual((r['fields']['period'], r['fields']['gross_income']), ('September 2026', '1500'))
        self.assertEqual((self.gemini_text, self.approval_text, self.approval_page), (sep, sep, 2))

    def test_a_voucher_page_1_that_is_the_newest_is_read_itself(self):
        page = 'PAYMENT VOUCHER\nPay to: Test Payee\n{} SALARY\nAmount RM1,000.00'
        sep, jul = page.format('30 September 2026'), page.format('31 July 2026')
        r = self._read([sep, jul])
        self.assertEqual(r['fields']['period'], 'September 2026')
        self.assertEqual((self.gemini_text, self.approval_page), (sep, None))

    def test_the_approval_page_is_the_pdf_page_when_an_earlier_page_failed(self):
        self._read([P1, P3], pages_failed=1, pages_at=[1, 3])
        self.assertEqual((self.approval_text, self.approval_page), (P3, 3))

    def test_page_1_deciding_sends_no_page(self):
        self._read([P3, P1])
        self.assertIsNone(self.approval_page)

    def test_a_payment_month_never_overwrites_a_single_page_voucher(self):
        """v3a fix 1 through the serve: the AI's pick is overwritten with the WAGE month, never the payment month."""
        for desc in ('Gaji bulan Mac 2026 dibayar April 2026', 'Salary for March 2026 paid in April 2026',
                     'Gaji bulan Mac 2026, kontrak hingga Disember 2027', 'Gaji bulan 1hb hingga 31hb Mac 2026'):
            with self.subTest(desc=desc):
                page = f'PAYMENT VOUCHER\nPay to: Test Payee\nBayaran {desc}\nAmount RM1,000.00'
                r = self._read([page], ai_period='April 2026')
                self.assertEqual(r['fields']['period'], 'March 2026')

    def test_a_month_that_makes_no_sense_leaves_the_ai_month(self):
        """v5a: an amount read as a year, or a month out of the window, never overwrites the AI's period."""
        for desc in ('Gaji Mac 2000.00', 'Gaji Mac 2026.00', 'Gaji Julai 1950/-', 'Gaji 10 2050.00', 'Gaji Januari 2027'):
            with self.subTest(desc=desc):
                r = self._read([f'PAYMENT VOUCHER\nPay to: Test Payee\nBayaran {desc}\nAmount RM1,000.00'],
                               ai_period='November 2026')
                self.assertEqual(r['authenticity']['doc_seen'], 'informal')
                self.assertEqual(r['fields']['period'], 'November 2026')

    def test_an_amount_on_page_3_never_beats_the_real_voucher_on_page_2(self):
        amount = 'PAYMENT VOUCHER\nPay to: Test Payee\nBayaran Gaji Januari 2090.00\nAmount RM2,090.00'
        r = self._read([P1, P3, amount])
        self.assertEqual(r['fields']['period'], 'March 2026')
        self.assertEqual((self.gemini_text, self.approval_page), (P3, 2))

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


class TheApprovalSeesTheDecidingPage(SimpleTestCase):
    """#88 v3a: when a later voucher page decided, the ONE approval call sees that PDF page alone, so a stamp on
    another page never approves it; page 1 deciding keeps the stacked pages as before. Gemini and the render are
    mocked."""

    def _approve(self, page=None, pngs=(b'PNG1', b'PNG2', b'PNG3')):
        from apps.scholarship.income_declaration import read_approval
        doc = SimpleNamespace(doc_type='salary_slip', content_type='application/pdf', vision_fields={})
        ex = {'fields': {'gross_income': '1000'}, 'warnings': [], 'error': ''}
        answer = {'issuer_header': 'KEDAI CONTOH', 'approver_name': '', 'approver_title': '',
                  'has_stamp_or_signature': 'stamp', 'has_signature': 'no', 'has_stamp': 'yes'}
        kw = {} if page is None else {'page': page}
        with patch('apps.scholarship.pdf_pages.pdf_page_pngs', return_value=list(pngs)) as one, \
             patch('apps.scholarship.pdf_pages.pdf_pages_png', return_value=b'STACKED') as stacked, \
             patch('apps.scholarship.income_declaration.approval_page_white', return_value=False), \
             patch('apps.scholarship.vision._call_gemini_json', return_value=answer) as gemini:
            out = read_approval(doc, ex, P3, lambda: _PDF, **kw)
        return out, one, stacked, gemini

    def test_a_later_deciding_page_is_shown_alone_in_one_call(self):
        for page in (2, 3):
            with self.subTest(page=page):
                out, one, stacked, gemini = self._approve(page)
                self.assertEqual(gemini.call_count, 1)
                self.assertEqual(gemini.call_args.kwargs['image'], f'PNG{page}'.encode())
                one.assert_called_once_with(_PDF, page)
                stacked.assert_not_called()
                self.assertEqual(out['fields']['has_stamp'], 'yes')

    def test_page_1_deciding_keeps_the_stacked_pages(self):
        for page in (None, 1):
            with self.subTest(page=page):
                _out, one, stacked, gemini = self._approve(page)
                self.assertEqual(gemini.call_args.kwargs['image'], b'STACKED')
                one.assert_not_called()

    def test_a_deciding_page_that_does_not_render_is_our_failure_with_no_call(self):
        from apps.scholarship.income_declaration import APPROVAL_ERROR
        out, _one, _stacked, gemini = self._approve(3, pngs=(b'PNG1', b'PNG2'))
        gemini.assert_not_called()
        self.assertEqual(out[APPROVAL_ERROR], 'no image')
