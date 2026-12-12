"""Income declarations (#374, owner ruling 2026-10-27) — synthetic text only, no real applicant data.

"An informal income document counts ONLY if it carries a HEADER (issuing body) AND an APPROVER (signed or
stamped by someone). A self-declaration form with no approver does NOT count. Even when it counts, a
declared amount is never Certain."
"""
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import make_application, make_student
from apps.scholarship.tests.factories import create_document
from apps.scholarship.services.document_gate import document_codes


def _income_codes(app):
    """The income codes of the card gate before submit (#90 sprint 3; the gate is silent once submitted)."""
    app.profile_completed_at = None
    return [c for c in document_codes(app) if c.startswith(('income', 'ic_service'))]

# The #374 SHAPE — a self-filled parents' income form (synthetic: no real name, IC or amount).
FORM = ('BORANG PENGESAHAN PENDAPATAN IBU BAPA / PENJAGA\n'
        'Nama Bapa: PEMOHON CONTOH  No. K.P Baru: 000000-00-0000  No. K.P Lama: A000000\n'
        'Pekerjaan: NELAYAN   Sektor: Kerajaan / Swasta / Tentera/ Polis / Bekerja Sendiri\n'
        'Kumpulan Perkhidmatan: -\nPendapatan Bersih Sebulan: RM800\n'
        'Jumlah Pendapatan Isi Rumah: RM1,200\nTandatangan: ______')
UNTITLED = FORM.replace('BORANG PENGESAHAN PENDAPATAN IBU BAPA / PENJAGA', 'MAKLUMAT IBU BAPA')
GOVT_SLIP = ('JABATAN AKAUNTAN NEGARA MALAYSIA\nPENYATA GAJI BAGI BULAN MAC 2026\nGRED: N19\n'
             'GAJI POKOK 2,100.00  ELAUN 300.00  POTONGAN 150.00  GAJI BERSIH 2,250.00')
STUDENT, STUDENT_NRIC = 'THENMOZHI A/P KUMARAN', '030303-05-0132'
FATHER, FATHER_NRIC = 'KUMARAN A/L SUBRAMANIAM', '000101-05-5671'
#: What a clean paper of the father's prints, so that a red card comes from the approval and nothing else.
HIS = {'name': FATHER, 'nric': FATHER_NRIC}
APPROVED = {'issuer_header': 'JAWATANKUASA KEMAJUAN DAN KESELAMATAN KAMPUNG CONTOH',
            'approver_name': 'ENCIK CONTOH', 'approver_title': 'Ketua Kampung', 'has_stamp_or_signature': 'yes'}


class TheSalaryScorer(SimpleTestCase):

    def test_the_374_shape_matched_the_civil_service_marker_and_three_wage_labels(self):
        """What the old model saw: 'KUMPULAN PERKHIDMATAN' (the form's sector field) as a JANM slip, plus
        PENDAPATAN / PENDAPATAN BERSIH / JUMLAH PENDAPATAN — 0.70 + 3 × 0.03 = 0.79, the stored score."""
        from apps.scholarship.genuineness.salary_doc import score_family
        m = score_family(UNTITLED)
        self.assertEqual((m['wage'], m['statutory'], m['govt']), (3, 0, False))     # govt no longer

    def test_a_declaration_form_is_never_a_payslip_family(self):
        from apps.scholarship.genuineness.salary_doc import salary_genuineness
        for text in (FORM, UNTITLED + '\nSaya mengaku bahawa maklumat di atas adalah benar.'):
            with self.subTest(text[:20]):
                g = salary_genuineness(text)
                self.assertEqual((g['status'], g['family']), ('suspect', 'declaration'))

    def test_an_untitled_form_with_no_oath_is_informal_not_govt(self):
        from apps.scholarship.genuineness.salary_doc import salary_genuineness
        self.assertEqual(salary_genuineness(UNTITLED)['family'], 'informal')

    def test_a_real_government_payslip_is_still_govt(self):
        from apps.scholarship.genuineness.salary_doc import salary_genuineness
        for text in (GOVT_SLIP, 'PENYATA GAJI\nGAJI POKOK 1,800\nGAJI BERSIH 1,700',
                     'SLIP GAJI\nGRED DG 41\nGAJI POKOK 3,000', 'JANM\nGAJI POKOK 1,900'):
            with self.subTest(text[:12]):
                g = salary_genuineness(text)
                self.assertEqual((g['status'], g['family']), ('genuine', 'govt'))

    def test_a_government_pension_statement_is_govt(self):
        """Review of d0d5d079 / round 2: a JPA / PERKESO pension STATEMENT is computer-printed and never
        stamped, so it stays a formal family — a pension issuer word WITH a statement marker."""
        from apps.scholarship.genuineness.salary_doc import salary_genuineness
        for text in ('JABATAN PERKHIDMATAN AWAM MALAYSIA\nPENYATA BAYARAN BAGI TAHUN 2026\nPENCEN BULANAN 1,200.00\n'
                     'JUMLAH PENDAPATAN 1,200.00',
                     'JABATAN PERKHIDMATAN AWAM MALAYSIA\nwww.jpa.gov.my\nPENDAPATAN 1,200.00',
                     'KWAP\nNo. Akaun Pencen: 000000\nPENDAPATAN BERSIH 900.00',
                     'PERKESO\nPENYATA BAYARAN FAEDAH 2026\nPENCEN PENAKAT\nJUMLAH PENDAPATAN 687.50'):
            with self.subTest(text[:14]):
                g = salary_genuineness(text)
                self.assertEqual((g['status'], g['family']), ('genuine', 'govt'))

    def test_a_form_s_sector_field_or_a_lone_pension_word_is_not_govt(self):
        """Round 2: a self-written statement naming JPA in an occupation line, or "pencen KWAP" in a line,
        has no statement layout — not govt; nor half a pension title, nor the site alone."""
        from apps.scholarship.genuineness.salary_doc import score_family
        for text in (UNTITLED, 'MAKLUMAT\nSektor: Perkhidmatan Awam\nPENDAPATAN BERSIH 800',
                     'MAKLUMAT IBU BAPA\nPekerjaan: Jabatan Perkhidmatan Awam\nPENDAPATAN BERSIH 900',
                     'MAKLUMAT\nSumber: pencen KWAP\nPENDAPATAN BERSIH 900', 'www.jpa.gov.my\nPENDAPATAN 800',
                     'PENYATA BAYARAN\nPENDAPATAN 800', 'BAYARAN PENCEN\nPENDAPATAN 800'):
            with self.subTest(text[:14]):
                self.assertIs(score_family(text)['govt'], False)

    def test_a_bare_gred_label_or_janm_inside_a_word_is_not_govt(self):
        from apps.scholarship.genuineness.salary_doc import score_family
        for text in ('SLIP GAJI\nGRED JAWATAN\nGAJI POKOK 900', 'SLIP GAJI KEDAI XJANM JANMY\nGAJI POKOK 900'):
            with self.subTest(text[10:20]):
                self.assertIs(score_family(text)['govt'], False)

    def test_a_support_letter_is_scored_only_when_it_is_a_declaration(self):
        from apps.scholarship.genuineness.declaration_doc import income_doc_genuineness
        self.assertEqual(income_doc_genuineness('SURAT PENGESAHAN PENDAPATAN\nRM800', 'income_support_doc')['family'],
                         'declaration')
        self.assertEqual(income_doc_genuineness('Kepada sesiapa yang berkenaan, gaji RM800', 'income_support_doc'), {})


class TheExtraction(SimpleTestCase):

    """Review round 2: the approval is read off the IMAGE (one multimodal call), never the OCR text — a form
    prints "Cop dan tandatangan" whether its box is stamped or EMPTY, and a hand signature has no text."""

    def _doc(self, doc_type='income_support_doc'):
        return ApplicantDocument(doc_type=doc_type, content_type='image/jpeg', vision_fields={})

    def _read(self, doc, answer, *, text='SURAT PENGESAHAN\nRM800', image=b'img', ex=None):
        from unittest import mock
        from apps.scholarship.income_declaration import read_approval
        ex = ex if ex is not None else {'fields': {'amount': 'RM800'}, 'warnings': [], 'error': ''}
        with mock.patch('apps.scholarship.vision._call_gemini_json', return_value=answer) as gem:
            out = read_approval(doc, ex, text, lambda: image)
        return out, gem

    def test_the_text_read_no_longer_asks_for_the_approval(self):
        from apps.scholarship import vision
        from apps.scholarship.income_declaration import APPROVAL_FIELDS, APPROVAL_PROMPT
        for slot in ('salary_slip', 'income_support_doc'):
            with self.subTest(slot):
                self.assertFalse(set(APPROVAL_FIELDS) & set(vision._FIELD_SCHEMAS[slot]['properties']))
        for words in ('EMPTY signature or stamp boxes', 'HANDWRITTEN', 'ink or rubber-stamp impression',
                      'never from a printed label'):
            self.assertIn(words, APPROVAL_PROMPT)

    def test_an_empty_labelled_box_is_not_approval(self):
        """The model's answer for an empty "Cop dan tandatangan" box ("no") is checked — and not approved."""
        from apps.scholarship.income_declaration import approval_counts, approval_missing
        out, gem = self._read(self._doc(), {'issuer_header': 'JKKK KAMPUNG CONTOH', 'approver_name': '',
                                            'approver_title': '', 'has_stamp_or_signature': 'no'})
        self.assertEqual(gem.call_count, 1)
        self.assertEqual(gem.call_args.kwargs['image'], b'img')
        doc = self._doc()
        doc.vision_fields = {'fields': out['fields']}
        self.assertEqual(approval_missing(doc), ('approver',))
        self.assertIs(approval_counts(doc), False)

    def test_a_stamp_impression_approves_a_payslip_only(self):
        """3A: a chop alone approves an informal PAYSLIP. Owner ruling 2026-11-03 (#53): any other informal
        document needs a hand signature — the same stamp alone on a support letter is no approver."""
        from apps.scholarship.income_declaration import approval_counts, approval_missing
        answer = {'issuer_header': 'KEDAI CONTOH', 'approver_name': '', 'approver_title': '',
                  'has_stamp_or_signature': 'stamp', 'has_signature': 'no', 'has_stamp': 'yes'}
        for slot, missing in (('salary_slip', ()), ('income_support_doc', ('approver',))):
            with self.subTest(slot):
                out, _gem = self._read(self._doc(slot), answer, text=UNTITLED)
                doc = self._doc(slot)
                doc.vision_fields = {'fields': out['fields'],
                                     'authenticity': {'status': 'suspect', 'doc_seen': 'informal'}}
                self.assertEqual(approval_missing(doc), missing)
                self.assertIs(approval_counts(doc), not missing)
                self.assertEqual(out['fields']['amount'], 'RM800')         # the money fields stay the text read's

    def test_ruling_2026_11_03_a_support_document_needs_a_signature(self):
        """"We cannot accept a document without a signature. Pay slips are different." — and "they need
        ketua kampung etc who needs to sign": a hand signature by a KNOWN signer (a name or title). Stamp only:
        refused; stamp + signature + title: counts; stamp + signature nobody is named for: refused; a named
        signer with no stamp: counts. When `has_signature` was asked it alone decides: a contradictory mark
        ("signature" / "both" with "no") never makes it signed."""
        from apps.scholarship.income_declaration import approval_counts, approval_missing, approval_unchecked
        hdr = {'issuer_header': 'JKKK KAMPUNG CONTOH', 'approver_name': '', 'approver_title': ''}
        titled = {**hdr, 'approver_title': 'KETUA KAMPUNG'}
        for answer, missing in (({**hdr, 'has_stamp_or_signature': 'stamp', 'has_signature': 'no'}, ('approver',)),
                                ({**titled, 'has_stamp_or_signature': 'stamp', 'has_signature': 'no'}, ('approver',)),
                                ({**titled, 'has_stamp_or_signature': 'stamp', 'has_signature': 'yes'}, ()),
                                ({**hdr, 'has_stamp_or_signature': 'stamp', 'has_signature': 'yes'}, ('approver',)),
                                ({**hdr, 'approver_name': 'ENCIK CONTOH', 'has_stamp_or_signature': 'signature',
                                  'has_signature': 'yes'}, ()),
                                ({**hdr, 'has_stamp_or_signature': 'signature', 'has_signature': 'yes'},
                                 ('approver',)),
                                ({**titled, 'has_stamp_or_signature': 'signature', 'has_signature': 'no'},
                                 ('approver',)),                                       # contradictory: "no" wins
                                ({**titled, 'has_stamp_or_signature': 'both', 'has_signature': 'no'},
                                 ('approver',))):
            with self.subTest(answer):
                out, _gem = self._read(self._doc(), answer)
                self.assertEqual(out['fields']['has_signature'], answer['has_signature'])
                doc = self._doc()
                doc.vision_fields = {'fields': out['fields']}
                self.assertIs(approval_unchecked(doc), False)
                self.assertEqual(approval_missing(doc), missing)
                self.assertIs(approval_counts(doc), not missing)

    def test_ruling_2026_11_03_the_prompt_asks_for_a_hand_signature_on_its_own(self):
        from apps.scholarship.income_declaration import _APPROVAL_SCHEMA, APPROVAL_FIELDS, APPROVAL_PROMPT
        self.assertEqual(APPROVAL_FIELDS['has_signature'], {'type': 'string', 'enum': ['yes', 'no']})
        self.assertIn('has_signature', _APPROVAL_SCHEMA['required'])
        self.assertEqual(APPROVAL_FIELDS['has_stamp_or_signature']['enum'], ['stamp', 'signature', 'no'])  # kept
        for words in ('"has_signature" = "yes" ONLY if a HANDWRITTEN signature',
                      'whether or not there is also a stamp',
                      'A stamped name block, a rubber stamp, a printed or typed name, a name written out by hand '
                      'in block capitals and an empty signature line are NOT a signature'):
            with self.subTest(words):
                self.assertIn(words, APPROVAL_PROMPT)

    def test_request_53_the_prompt_takes_a_stamped_name_block_but_never_the_forms_own_print(self):
        """#53: a Ketua Kampung's borderless blue NAME stamp was read "signature" (no header), so the form
        was refused. The prompt now names a stamped name block as a stamp, bordered or not — and keeps
        printed / typed text in the form's own print, and handwriting alone, out of it (a false stamp
        would let an unapproved form count)."""
        from apps.scholarship.income_declaration import APPROVAL_PROMPT
        for words in ('rubber-stamped NAME BLOCK IS a stamp', 'WITH OR WITHOUT a border, round seal or crest',
                      'stamp ink (often blue or purple', 'a stamp may be black or grey',
                      'Printed, typed or computer-filled text anywhere on the document',
                      'only ink visibly impressed by a rubber stamp is',
                      'Handwriting, even in block capitals or blue ink, is NOT a stamp',
                      'Only a pen-drawn signature or initials is a signature: a name written out by hand in '
                      'block capitals is not',
                      'Printed labels such as "Cop dan tandatangan"', 'EMPTY signature or stamp boxes',
                      'never from a printed label'):
            with self.subTest(words):
                self.assertIn(words, APPROVAL_PROMPT)

    def test_request_53_a_signed_name_stamp_with_its_title_and_no_letterhead_counts(self):
        """The answer the fixed prompt should give for #53's form — the Ketua Kampung's signature beside his
        name stamp, the title off it, no letterhead — counts. The same form read as a bare signature (the
        defect) still lacks a header; and (owner ruling 2026-11-03) the name stamp with NO signature is no
        approver on a support document."""
        from apps.scholarship.income_declaration import approval_counts, approval_missing
        for mark, signed, missing in (('stamp', 'yes', ()), ('signature', 'yes', ('header',)),
                                      ('stamp', 'no', ('approver',))):
            with self.subTest(mark=mark, signed=signed):
                out, _gem = self._read(self._doc(), {'issuer_header': '', 'approver_name': 'CONTOH BIN CONTOH',
                                                     'approver_title': 'KETUA KAMPUNG',
                                                     'has_stamp_or_signature': mark, 'has_signature': signed,
                                                     'has_stamp': 'yes' if mark == 'stamp' else 'no'})
                doc = self._doc()
                doc.vision_fields = {'fields': out['fields']}
                self.assertIs(approval_counts(doc), not missing)
                self.assertEqual(approval_missing(doc), missing)

    def test_our_failure_leaves_it_unchecked_never_no(self):
        from apps.scholarship.income_declaration import APPROVAL_FIELDS, approval_unchecked
        for answer, image in (({'_error': 'Gemini error: 402 credit'}, b'img'), ({'has_stamp_or_signature': 'stamp'}, None)):
            with self.subTest(image=image):
                out, _gem = self._read(self._doc(), answer, image=image)
                self.assertFalse(set(APPROVAL_FIELDS) & set(out['fields']))
                doc = self._doc()
                doc.vision_fields = {'fields': out['fields'], **{k: out[k] for k in out if k.startswith('approval_read')}}
                self.assertIs(approval_unchecked(doc), True)

    def test_a_failed_image_read_is_retried_for_72_hours_then_checked_by_eye(self):
        """Round 3, TD-390's shape: the window is stamped at the FIRST failure and kept on the next; after it
        the officer checks by eye ("approval_unreadable") and the family is asked again (the normal ask)."""
        import time
        from apps.scholarship.income_declaration import (APPROVAL_ERROR, APPROVAL_UNTIL, approval_counts,
                                                         approval_expired, approval_missing, approval_unchecked,
                                                         missing_reason)
        out, _gem = self._read(self._doc(), {'_error': 'Gemini error: 503'})
        self.assertAlmostEqual(out[APPROVAL_UNTIL], time.time() + 72 * 3600, delta=60)
        again = self._doc()
        again.vision_fields = {APPROVAL_ERROR: 'x', APPROVAL_UNTIL: 1234}
        out2, _gem = self._read(again, {'_error': 'Gemini error: 503'})
        self.assertEqual(out2[APPROVAL_UNTIL], 1234)                         # never pushed forward
        doc = self._doc()
        doc.vision_fields = {'fields': {'amount': 'RM800'}, APPROVAL_ERROR: 'x', APPROVAL_UNTIL: int(time.time()) + 600}
        self.assertEqual((approval_unchecked(doc), approval_expired(doc), missing_reason(doc)),
                         (True, False, 'approval_unchecked'))
        doc.vision_fields[APPROVAL_UNTIL] = int(time.time()) - 1
        self.assertEqual((approval_unchecked(doc), approval_expired(doc), missing_reason(doc)),
                         (False, True, 'approval_unreadable'))
        self.assertEqual(approval_missing(doc), ('header', 'approver'))
        self.assertIs(approval_counts(doc), False)

    def test_a_two_page_form_is_read_with_its_last_page(self):
        """Round 3: the stamp is on page 2 — the one image call sees it (pages stacked, page 1 first)."""
        import io
        from PIL import Image
        from apps.scholarship.pdf_pages import pdf_pages_png
        white = Image.new('RGB', (200, 280), 'white')
        stamped = Image.new('RGB', (200, 280), 'white')
        stamped.paste(Image.new('RGB', (80, 80), (255, 0, 0)), (60, 100))     # the "stamp", page 2 only
        buf = io.BytesIO()
        white.save(buf, format='PDF', save_all=True, append_images=[stamped])
        pdf = buf.getvalue()
        doc = ApplicantDocument(doc_type='income_support_doc', content_type='application/pdf', vision_fields={})
        out, gem = self._read(doc, {'issuer_header': 'KEDAI CONTOH', 'approver_name': '', 'approver_title': '',
                                    'has_stamp_or_signature': 'stamp'}, image=pdf)
        self.assertEqual(gem.call_count, 1)
        self.assertEqual(gem.call_args.kwargs['mime_type'], 'image/png')
        sheet = Image.open(io.BytesIO(gem.call_args.kwargs['image'])).convert('RGB')

        def red(px):
            return px[0] > 180 and px[1] < 90 and px[2] < 90
        reds = [y for y in range(sheet.height) if red(sheet.getpixel((sheet.width // 2, y)))]
        self.assertTrue(reds and min(reds) > sheet.height // 2)                # the stamp, in the lower page
        self.assertEqual(out['fields']['has_stamp_or_signature'], 'stamp')
        five = io.BytesIO()                                                    # a long form: first two + last
        white.save(five, format='PDF', save_all=True, append_images=[white, white, white, stamped])
        sheet5 = Image.open(io.BytesIO(pdf_pages_png(five.getvalue()))).convert('RGB')
        self.assertAlmostEqual(sheet5.height / sheet.height, 1.5, delta=0.1)   # 3 pages, not 5
        self.assertTrue(any(red(sheet5.getpixel((sheet5.width // 2, y)))
                            for y in range(2 * sheet5.height // 3, sheet5.height)))

    def test_the_read_path_adds_the_image_approval(self):
        """Wired: a support letter's field read ends with the image approval read (one image call)."""
        from unittest import mock
        from apps.scholarship import vision
        doc = ApplicantDocument(doc_type='income_support_doc', content_type='image/jpeg', storage_path='x',
                                vision_fields={})
        doc.save = lambda *a, **k: None
        answer = {'name': 'AHMAD', 'amount': 'RM800', 'issuer': 'JKKK', 'kind': 'community_letter',
                  'issuer_header': 'JKKK KAMPUNG CONTOH', 'approver_name': 'ENCIK CONTOH',
                  'approver_title': 'Ketua Kampung', 'has_stamp_or_signature': 'stamp', 'warnings': []}
        ocr = {'text': 'SURAT PENGESAHAN PENDAPATAN\nRM800', 'words': None, 'image': b'img', 'error': None}
        with mock.patch('apps.scholarship.vision._call_gemini_json', return_value=dict(answer)) as gem:
            vision._run_field_extraction_impl(doc, names=['AHMAD'], ocr=ocr)
        self.assertEqual(doc.vision_fields['fields']['has_stamp_or_signature'], 'stamp')
        self.assertTrue(any(c.kwargs.get('image') == b'img' for c in gem.call_args_list))

    def test_the_read_path_stores_a_failed_image_read_for_the_retry(self):
        from unittest import mock
        from apps.scholarship import vision
        from apps.scholarship.income_declaration import APPROVAL_ERROR, APPROVAL_UNTIL, approval_unchecked
        doc = ApplicantDocument(doc_type='income_support_doc', content_type='image/jpeg', storage_path='x',
                                vision_fields={})
        doc.save = lambda *a, **k: None
        text_read = {'name': 'AHMAD', 'amount': 'RM800', 'issuer': 'JKKK', 'kind': 'community_letter', 'warnings': []}
        ocr = {'text': 'SURAT PENGESAHAN PENDAPATAN\nRM800', 'words': None, 'image': b'img', 'error': None}
        with mock.patch('apps.scholarship.vision._call_gemini_json',
                        side_effect=[text_read, {'_error': 'Gemini error: 503'}]):
            vision._run_field_extraction_impl(doc, names=['AHMAD'], ocr=ocr)
        self.assertIn(APPROVAL_ERROR, doc.vision_fields)
        self.assertIn(APPROVAL_UNTIL, doc.vision_fields)
        self.assertIs(approval_unchecked(doc), True)

    def test_only_informal_income_documents_cost_the_extra_call(self):
        _out, gem = self._read(self._doc('salary_slip'), {}, text=GOVT_SLIP)            # a formal payslip
        gem.assert_not_called()
        _out, gem = self._read(self._doc('salary_slip'), {}, text=UNTITLED)             # an informal one
        self.assertEqual(gem.call_count, 1)
        _out, gem = self._read(self._doc('epf'), {})
        gem.assert_not_called()
        bank = {'fields': {'kind': 'bank_statement', 'issuer': 'Malayan Banking Berhad (Maybank)', 'amount': 'RM800'},
                'warnings': [], 'error': ''}
        _out, gem = self._read(self._doc(), {}, text='MAYBANK\nPENYATA AKAUN\nBAKI', ex=bank)   # 4A: no call
        gem.assert_not_called()
        _out, gem = self._read(self._doc(), {}, text=FORM, ex=dict(bank))   # a declaration labelled "bank": call
        self.assertEqual(gem.call_count, 1)
        typed = {'fields': {'kind': 'bank_statement', 'issuer': 'PENYATA BANK', 'amount': 'RM800'},
                 'warnings': [], 'error': ''}
        _out, gem = self._read(self._doc(), {}, text='PENYATA BANK\nBAKI RM800', ex=typed)   # names no bank: call
        self.assertEqual(gem.call_count, 1)
        _out, gem = self._read(self._doc(), {}, ex={'fields': {}, 'warnings': [], 'error': 'Gemini error: 503'})
        gem.assert_not_called()                                                          # a failed read: no call


#: What a read since the rule stores when the document shows no header or approver at all.
CHECKED = {'issuer_header': '', 'approver_name': '', 'approver_title': '', 'has_stamp_or_signature': 'no'}


def _doc(app, doc_type, *, member='father', fields=None, seen='declaration', status='suspect', verdict='ok'):
    vf = {'fields': fields or {}, 'student_verdict': verdict, 'error': ''}
    if seen is not None:
        vf['authenticity'] = {'status': status, 'doc_seen': seen, 'probability': 0.5}
    return create_document(
        application=app, doc_type=doc_type, household_member=member, vision_fields=vf,
        storage_path=f'test/{doc_type}/{ApplicantDocument.objects.count()}', vision_run_at=timezone.now())


class TheApproverRule(SimpleTestCase):

    def _doc(self, doc_type='salary_slip', seen='declaration', **fields):
        vf = {'fields': fields}
        if seen:
            vf['authenticity'] = {'status': 'suspect', 'doc_seen': seen}
        return ApplicantDocument(doc_type=doc_type, vision_fields=vf)

    def test_what_an_informal_document_lacks(self):
        from apps.scholarship.income_declaration import approval_counts, approval_missing, missing_reason
        cases = [(CHECKED, ('header', 'approver'), 'approval_no_header_approver'),
                 ({**CHECKED, 'issuer_header': 'SK CONTOH'}, ('approver',), 'approval_no_approver'),
                 ({**CHECKED, 'approver_title': 'Guru Besar', 'has_stamp_or_signature': 'yes'}, ('header',),
                  'approval_no_header'),
                 ({**CHECKED, 'issuer_header': 'SK CONTOH', 'approver_name': 'CIKGU CONTOH'},
                  ('approver',), 'approval_no_approver'),          # a name with no mark is no approver
                 ({**CHECKED, 'issuer_header': 'SK CONTOH', 'has_stamp_or_signature': 'signature'}, ('approver',),
                  'approval_no_approver'),                          # a signature nobody owns is no approver
                 ({**CHECKED, 'issuer_header': 'SK CONTOH', 'has_stamp_or_signature': 'yes'}, ('approver',),
                  'approval_no_approver'),                          # an older "yes" reads as a signature
                 ({**CHECKED, 'issuer_header': 'SK CONTOH', 'approver_title': 'Guru Besar',
                   'has_stamp_or_signature': 'signature'}, (), ''),    # a titled signer
                 (APPROVED, (), '')]
        # Owner ruling 2026-11-03 (#53): a support document's stamp needs a hand signature with it.
        # The signer must be KNOWN (a name or title), and only a slip read as a PAYSLIP keeps 3A — a declaration
        # form in the payslip slot is judged like a support document.
        signed = {**CHECKED, 'has_signature': 'yes'}
        support = [({**CHECKED, 'has_signature': 'no', 'issuer_header': 'KEDAI CONTOH',
                     'has_stamp_or_signature': 'stamp'}, ('approver',), 'approval_no_approver'),   # stamp only
                   ({**signed, 'issuer_header': 'KEDAI CONTOH', 'has_stamp_or_signature': 'stamp'}, ('approver',),
                    'approval_no_approver'),                                          # signed, nobody named
                   ({**signed, 'issuer_header': 'KEDAI CONTOH', 'approver_name': 'AH CONTOH',
                     'has_stamp_or_signature': 'stamp'}, (), ''),
                   ({**CHECKED, 'has_signature': 'no', 'has_stamp_or_signature': 'stamp'}, ('header', 'approver'),
                    'approval_no_header_approver'),
                   ({**signed, 'has_stamp_or_signature': 'stamp'}, ('header', 'approver'), 'approval_no_header_approver'),
                   ({**signed, 'approver_title': 'KETUA KAMPUNG', 'has_stamp_or_signature': 'stamp'}, (), ''),
                   ({**CHECKED, 'issuer_header': 'KEDAI CONTOH', 'has_stamp_or_signature': 'both'}, ('approver',),
                    'approval_no_approver'),                                          # legacy "both", nobody named
                   ({**CHECKED, 'issuer_header': 'KEDAI CONTOH', 'approver_title': 'Pengurus',
                     'has_stamp_or_signature': 'both'}, (), '')]
        payslip = [({**CHECKED, 'issuer_header': 'KEDAI CONTOH', 'has_stamp_or_signature': 'stamp'}, (), ''),  # 3A
                   ({**CHECKED, 'has_signature': 'no', 'issuer_header': 'KEDAI CONTOH',
                     'has_stamp_or_signature': 'stamp'}, (), ''),                                  # 3A, read today
                   ({**CHECKED, 'has_stamp_or_signature': 'stamp'}, ('header',), 'approval_no_header'),
                   ({**CHECKED, 'issuer_header': 'KEDAI CONTOH', 'approver_name': 'AH CONTOH',
                     'has_signature': 'yes'}, (), ''),     # #53 follow-up: has_signature decides on a payslip too
                   ({**CHECKED, 'issuer_header': 'KEDAI CONTOH', 'approver_name': 'AH CONTOH',
                     'has_stamp_or_signature': 'signature', 'has_signature': 'no'}, ('approver',),
                    'approval_no_approver')]                                    # contradictory mark: "no" wins
        for slot, seen in (('salary_slip', 'declaration'), ('salary_slip', 'informal'), ('income_support_doc', None)):
            extra = payslip if (slot, seen) == ('salary_slip', 'informal') else support
            for fields, missing, reason in cases + extra:
                with self.subTest(slot=slot, seen=seen, fields=fields):
                    doc = self._doc(slot, seen, **fields)
                    self.assertEqual(approval_missing(doc), missing)
                    self.assertEqual(missing_reason(doc), reason)
                    self.assertIs(approval_counts(doc), not missing)

    def test_ruling_2026_11_03_a_stamped_support_read_from_before_has_signature_is_unchecked(self):
        """A stamped support document read before `has_signature` existed: whether it is ALSO signed was never
        asked — "still checking" (never passed, never refused) until it is re-read; so is a declaration form in
        the payslip slot (judged by what it IS). A payslip's stamp, and a legacy signature / "no" mark, are
        judged as before."""
        from apps.scholarship.income_declaration import (approval_counts, approval_missing, approval_unchecked,
                                                         missing_reason)
        legacy = {**CHECKED, 'issuer_header': 'JKKK KAMPUNG CONTOH', 'approver_title': 'KETUA KAMPUNG',
                  'has_stamp_or_signature': 'stamp'}
        for slot, seen, fields, unchecked, counts in (
                ('income_support_doc', None, legacy, True, False),
                ('income_support_doc', 'declaration', {**legacy, 'has_stamp_or_signature': 'cop'}, True, False),
                ('income_support_doc', None, {**legacy, 'has_stamp_or_signature': ' Stamp '}, True, False),
                ('salary_slip', 'informal', legacy, False, True),
                ('salary_slip', 'declaration', legacy, True, False),
                ('income_support_doc', None, {**legacy, 'has_stamp_or_signature': 'signature'}, False, True),
                ('income_support_doc', None, {**legacy, 'has_stamp_or_signature': 'no'}, False, False)):
            with self.subTest(slot=slot, seen=seen, mark=fields['has_stamp_or_signature']):
                doc = self._doc(slot, seen, **fields)
                self.assertIs(approval_unchecked(doc), unchecked)
                self.assertIs(approval_counts(doc), counts)
                if unchecked:
                    self.assertEqual(approval_missing(doc), ())               # never "get it signed"
                    self.assertEqual(missing_reason(doc), 'approval_unchecked')

    def test_ruling_2026_11_03_a_legacy_stamp_whose_one_re_read_never_landed_gives_up_after_the_window(self):
        """The sweep tries a legacy stamped read ONCE (`APPROVAL_TRIED`); if that re-read kept the old read, it
        is "still checking" for the retry window, then falls to the unreadable path (the officer checks it by
        eye, the family asked again) — never held for ever."""
        import time
        from apps.scholarship.income_declaration import (APPROVAL_TRIED, approval_counts, approval_expired,
                                                         approval_missing, approval_unchecked, missing_reason)
        legacy = {**CHECKED, 'issuer_header': 'JKKK KAMPUNG CONTOH', 'approver_title': 'KETUA KAMPUNG',
                  'has_stamp_or_signature': 'stamp'}
        doc = self._doc('income_support_doc', None, **legacy)
        doc.vision_fields[APPROVAL_TRIED] = int(time.time()) - 3600
        self.assertEqual((approval_unchecked(doc), approval_expired(doc), missing_reason(doc)),
                         (True, False, 'approval_unchecked'))
        doc.vision_fields[APPROVAL_TRIED] = int(time.time()) - 73 * 3600
        self.assertEqual((approval_unchecked(doc), approval_expired(doc), missing_reason(doc)),
                         (False, True, 'approval_unreadable'))
        self.assertEqual(approval_missing(doc), ('header', 'approver'))
        self.assertIs(approval_counts(doc), False)
        payslip = self._doc('salary_slip', 'informal', **legacy)               # 3A: judged, never expired
        payslip.vision_fields[APPROVAL_TRIED] = int(time.time()) - 73 * 3600
        self.assertEqual((approval_expired(payslip), approval_counts(payslip)), (False, True))

    def test_a_document_read_before_the_rule_is_unchecked_not_missing(self):
        from apps.scholarship.income_declaration import (approval_counts, approval_missing, approval_unchecked,
                                                         missing_reason)
        for slot, seen in (('income_support_doc', None), ('salary_slip', 'informal')):
            with self.subTest(slot):
                doc = self._doc(slot, seen, amount='RM800')        # no approval key at all
                self.assertIs(approval_unchecked(doc), True)
                self.assertEqual(approval_missing(doc), ())         # never "get it signed"
                self.assertIs(approval_counts(doc), False)          # TD-394: never pass on what nobody read
                self.assertEqual(missing_reason(doc), 'approval_unchecked')

    def test_a_formal_or_unscored_payslip_is_not_informal(self):
        from apps.scholarship.income_declaration import approval_counts, is_informal
        for seen in ('private', 'govt', None):
            with self.subTest(seen):
                slip = self._doc('salary_slip', seen)
                self.assertIs(is_informal(slip), False)
                self.assertIs(approval_counts(slip), True)


class TheStampIsItsOwnQuestion(SimpleTestCase):

    """#53 follow-up (2026-11-03, owner option A): docs 3023 / 3235 / 4185 / 4204 — a village form SIGNED over a
    rubber-stamped name block — came back mark "signature" (one word for two marks), `has_signature` "yes", the
    title read off the stamp, no letterhead: not stamped, so "no issuing body". The stamp is now asked on its own
    (`has_stamp`) and, when present, alone decides `stamped`. The rules themselves are unchanged."""

    #: The live answer's SHAPE (synthetic name / place).
    LIVE = {'issuer_header': '', 'approver_name': 'CONTOH BIN CONTOH', 'approver_title': 'PENGERUSI JKKK KG CONTOH',
            'has_stamp_or_signature': 'signature', 'has_signature': 'yes', 'has_stamp': 'yes'}
    SLOTS = (('salary_slip', 'declaration'), ('income_support_doc', None))

    def _doc(self, doc_type, seen, fields):
        vf = {'fields': dict(fields)}
        if seen:
            vf['authenticity'] = {'status': 'suspect', 'doc_seen': seen}
        return ApplicantDocument(doc_type=doc_type, vision_fields=vf)

    def _check(self, cases):
        from apps.scholarship.income_declaration import approval_counts, approval_missing, approval_unchecked
        for slot, seen, fields, missing in cases:
            with self.subTest(slot=slot, seen=seen, fields=fields):
                doc = self._doc(slot, seen, fields)
                self.assertIs(approval_unchecked(doc), False)
                self.assertEqual(approval_missing(doc), missing)
                self.assertIs(approval_counts(doc), not missing)

    def test_the_live_answer_counts_through_the_read(self):
        """The exact live answer, through `read_approval`: the new key is stored and the form counts."""
        from unittest import mock
        from apps.scholarship.income_declaration import approval_counts, read_approval
        for slot, seen in self.SLOTS:
            with self.subTest(slot):
                doc = self._doc(slot, seen, {})
                ex = {'fields': {'amount': 'RM800'}, 'warnings': [], 'error': ''}
                with mock.patch('apps.scholarship.vision._call_gemini_json', return_value=dict(self.LIVE)):
                    out = read_approval(doc, ex, FORM, lambda: b'img')
                self.assertEqual(out['fields']['has_stamp'], 'yes')
                doc.vision_fields['fields'] = out['fields']
                self.assertIs(approval_counts(doc), True)

    def test_has_stamp_alone_decides_the_stamp(self):
        no_stamp = {**self.LIVE, 'has_stamp': 'no'}
        mark_no = {**self.LIVE, 'has_stamp_or_signature': 'no'}
        mark_stamp_but_no = {**self.LIVE, 'has_stamp_or_signature': 'stamp', 'has_stamp': 'no'}
        cases = []
        for slot, seen in self.SLOTS:
            cases += [(slot, seen, self.LIVE, ()),                      # signed + stamped name block: counts
                      (slot, seen, no_stamp, ('header',)),              # no stamp, no letterhead: refused
                      (slot, seen, mark_no, ()),                        # has_stamp "yes" wins over mark "no"
                      (slot, seen, mark_stamp_but_no, ('header',))]     # has_stamp "no" wins over mark "stamp"
        self._check(cases)

    def test_a_payslip_keeps_3a_with_has_stamp(self):
        """3A: on an informal PAYSLIP a stamp alone approves — `has_stamp` "yes" is that stamp, whatever the mark;
        `has_stamp` "no" is no stamp, whatever the mark."""
        hdr = {'issuer_header': 'KEDAI CONTOH', 'approver_name': '', 'approver_title': '', 'has_signature': 'no'}
        self._check([('salary_slip', 'informal', {**hdr, 'has_stamp_or_signature': 'signature', 'has_stamp': 'yes'}, ()),
                     ('salary_slip', 'informal', {**hdr, 'has_stamp_or_signature': 'no', 'has_stamp': 'yes'}, ()),
                     ('salary_slip', 'informal', {**hdr, 'has_stamp_or_signature': 'stamp', 'has_stamp': 'no'},
                      ('approver',)),
                     ('salary_slip', 'informal', self.LIVE, ()),
                     ('salary_slip', 'informal', {**self.LIVE, 'has_stamp': 'no'}, ('header',))])

    def test_a_payslip_without_a_stamp_counts_by_a_named_signature(self):
        """Review: on a payslip `has_signature` decides `signed` too — no stamp (whatever the mark), signed,
        named, a header: counts by the signature route; unsigned: no approver."""
        signed = {'issuer_header': 'KEDAI CONTOH', 'approver_name': 'AH CONTOH', 'approver_title': '',
                  'has_stamp': 'no', 'has_signature': 'yes'}
        self._check([('salary_slip', 'informal', {**signed, 'has_stamp_or_signature': 'stamp'}, ()),
                     ('salary_slip', 'informal', {**signed, 'has_stamp_or_signature': 'signature'}, ()),
                     ('salary_slip', 'informal', {**signed, 'has_stamp_or_signature': 'signature',
                                                  'has_signature': 'no'}, ('approver',))])

    def test_a_read_without_has_stamp_is_judged_as_before(self):
        """Legacy reads (no `has_stamp`): the mark decides the stamp, exactly as before — the live defect stays
        refused until re-read; a stamp mark with `has_signature` counts."""
        legacy = {k: v for k, v in self.LIVE.items() if k != 'has_stamp'}
        cases = []
        for slot, seen in self.SLOTS:
            cases += [(slot, seen, legacy, ('header',)),
                      (slot, seen, {**legacy, 'has_stamp_or_signature': 'stamp'}, ())]
        cases.append(('salary_slip', 'informal', {**legacy, 'has_stamp_or_signature': 'stamp', 'has_signature': 'no',
                                                  'approver_name': '', 'approver_title': '',
                                                  'issuer_header': 'KEDAI CONTOH'}, ()))
        self._check(cases)

    def test_the_unchecked_and_expiry_paths_are_unchanged(self):
        """`_signature_unknown`, the sweep's once-only re-read and its 72h exit key on `has_signature` only: a
        read with both new keys, or with `has_signature` only, is judged; a legacy stamp with neither is still
        "checking" until its window closes."""
        import time
        from apps.scholarship.income_declaration import (APPROVAL_TRIED, _signature_unknown, approval_expired,
                                                         approval_unchecked)
        stamp = {**CHECKED, 'issuer_header': 'JKKK KAMPUNG CONTOH', 'approver_title': 'KETUA KAMPUNG',
                 'has_stamp_or_signature': 'stamp'}
        for fields, unknown in (({**stamp, 'has_signature': 'yes', 'has_stamp': 'yes'}, False),
                                ({**stamp, 'has_signature': 'yes'}, False), (stamp, True)):
            for ago, expired in ((3600, False), (73 * 3600, unknown)):
                with self.subTest(fields=sorted(fields), ago=ago):
                    doc = self._doc('income_support_doc', None, fields)
                    doc.vision_fields[APPROVAL_TRIED] = int(time.time()) - ago
                    self.assertIs(_signature_unknown(doc), unknown)
                    self.assertIs(approval_expired(doc), expired)
                    self.assertIs(approval_unchecked(doc), unknown and not expired)

    def test_the_prompt_and_schema_ask_has_stamp(self):
        from apps.scholarship.income_declaration import _APPROVAL_SCHEMA, APPROVAL_FIELDS, APPROVAL_PROMPT
        self.assertEqual(APPROVAL_FIELDS['has_stamp'], {'type': 'string', 'enum': ['yes', 'no']})
        self.assertIn('has_stamp', _APPROVAL_SCHEMA['required'])
        self.assertIn('has_stamp_or_signature', _APPROVAL_SCHEMA['required'])           # kept, back-compat
        for words in ('Answer the two deciding questions SEPARATELY',
                      '"has_stamp" = "yes" ONLY if the stamp / chop of the APPROVER or the ISSUING BODY is visible',
                      'the official\'s name-block stamp, or an office / company seal or chop by the signature or in '
                      'the approval box',
                      'whether or not there is also a signature',
                      'A copy-certification stamp ("SALINAN DIAKUI SAH", a true-copy stamp), a received / date stamp '
                      '("DITERIMA"), a postal stamp and similar stamps are NOT a stamp for this question',
                      '"has_stamp_or_signature" is only a secondary summary',
                      '"stamp" if "has_stamp" is "yes" (even when there is also a signature)'):
            with self.subTest(words):
                self.assertIn(words, APPROVAL_PROMPT)
        # Review: the block-capital-handwriting rule sits under the has_signature question.
        self.assertLess(APPROVAL_PROMPT.index('"has_signature" = "yes" ONLY'),
                        APPROVAL_PROMPT.index('Only a pen-drawn signature or initials is a signature'))

    def test_has_stamp_is_normalised_and_a_blank_or_missing_answer_is_no_stamp(self):
        """" YES " / "Yes" are yes; a new read whose answer lacks `has_stamp`, or gives a non-string, stores ''
        (the key present) — not stamped, the mark no longer consulted."""
        from unittest import mock
        from apps.scholarship.income_declaration import approval_missing, read_approval
        base = {**self.LIVE, 'has_stamp_or_signature': 'stamp'}
        for answer, missing in (({**base, 'has_stamp': ' YES '}, ()), ({**base, 'has_stamp': 'Yes'}, ()),
                                ({k: v for k, v in base.items() if k != 'has_stamp'}, ('header',)),
                                ({**base, 'has_stamp': True}, ('header',)), ({**base, 'has_stamp': None}, ('header',))):
            for slot, seen in self.SLOTS:
                with self.subTest(slot=slot, has_stamp=answer.get('has_stamp', '<missing>')):
                    doc = self._doc(slot, seen, {})
                    ex = {'fields': {'amount': 'RM800'}, 'warnings': [], 'error': ''}
                    with mock.patch('apps.scholarship.vision._call_gemini_json', return_value=dict(answer)):
                        out = read_approval(doc, ex, FORM, lambda: b'img')
                    if not isinstance(answer.get('has_stamp'), str):
                        self.assertEqual(out['fields']['has_stamp'], '')
                    doc.vision_fields['fields'] = out['fields']
                    self.assertEqual(approval_missing(doc), missing)


class _Case(TestCase):

    def _app(self, **kw):
        kw.setdefault('income_route', 'salary')
        kw.setdefault('income_working_members', ['father'])
        kw.setdefault('mother_occupation', 'homemaker')
        return make_application(
            'profile_complete', income_earner='', father_name='Kumaran', father_occupation='fisherman',
            other_family_members=[], student=make_student(name=STUDENT, nric=STUDENT_NRIC), **kw)

    def _father_ic(self, app):
        create_document(
            application=app, doc_type='parent_ic', household_member='father', vision_name=FATHER,
            vision_nric=FATHER_NRIC, storage_path=f'test/pic/{app.id}', vision_run_at=timezone.now())


class ThePerEarnerAnswerAndTheGate(_Case):

    def test_an_unapproved_form_in_the_payslip_slot_shows_nothing_and_asks_for_it_signed(self):
        from apps.scholarship.income_shown import income_shown
        app = self._app()
        self._father_ic(app)
        form = _doc(app, 'salary_slip', fields={'gross_income': 'RM800', **HIS, **CHECKED})
        a = income_shown(app, 'father')
        self.assertIs(a.shown, False)
        self.assertEqual([u.as_dict() for u in a.unusable], [{'doc_id': form.id, 'doc_type': 'salary_slip',
                                                             'reason': 'approval_no_header_approver'}])
        # Key doc, Type: no stamp and no signature is red, 6 points, so the Income card is Can't verify.
        self.assertIn('income_unverifiable', _income_codes(app))

    def test_an_informal_payslip_needs_its_approver_too(self):
        """Ruling 2A: an informal employer's slip counts only signed and stamped (a real payslip as before)."""
        from apps.scholarship.income_shown import income_shown
        for fields, shown in ((CHECKED, False), (APPROVED, True)):
            with self.subTest(shown):
                app = self._app()
                _doc(app, 'salary_slip', seen='informal', fields={'gross_income': '900', **fields})
                a = income_shown(app, 'father')
                self.assertEqual((a.shown, a.declared), (shown, False))   # a payslip, not a declared amount

    def test_owner_ruling_3a_a_company_chop_alone_approves(self):
        """3A (2026-10-28): a small shop's payslip with its chop counts, no named signer needed; a letter
        with only a header, or a signature nobody is named for, or a QR code only, does not."""
        from apps.scholarship.income_shown import income_shown
        for fields, shown in (({'issuer_header': 'KEDAI RUNCIT CONTOH', 'has_stamp_or_signature': 'stamp'}, True),
                              ({'issuer_header': 'KEDAI RUNCIT CONTOH', 'has_stamp_or_signature': 'no'}, False),
                              ({'issuer_header': 'KEDAI RUNCIT CONTOH', 'has_stamp_or_signature': 'signature'}, False),
                              ({'issuer_header': 'KEDAI RUNCIT CONTOH', 'approver_name': 'AH CONTOH',
                                'has_stamp_or_signature': 'signature'}, True)):
            with self.subTest(fields):
                app = self._app()
                _doc(app, 'salary_slip', seen='informal', fields={'gross_income': '900', **CHECKED, **fields})
                self.assertIs(income_shown(app, 'father').shown, shown)

    def test_an_approved_form_counts_but_as_a_declared_amount(self):
        from apps.scholarship.income_shown import income_shown
        app = self._app()
        self._father_ic(app)
        _doc(app, 'salary_slip', fields={'gross_income': 'RM800', **HIS, **APPROVED,
                                         'period': timezone.localdate().strftime('%B %Y')})
        a = income_shown(app, 'father')
        self.assertEqual((a.shown, a.way, a.declared), (True, 'salary_slip', True))
        self.assertEqual(_income_codes(app), [])

    def test_a_real_payslip_or_epf_outranks_an_approved_form(self):
        from apps.scholarship.income_shown import income_shown
        for other, way in (('salary_slip', 'salary_slip'), ('epf', 'epf')):
            with self.subTest(other):
                app = self._app()
                _doc(app, 'salary_slip', fields={'gross_income': 'RM800', **APPROVED})
                _doc(app, other, seen='private' if other == 'salary_slip' else None, status='genuine',
                     fields={'gross_income': '1,450.00', 'monthly_contribution': '300.00'})
                a = income_shown(app, 'father')
                self.assertEqual((a.shown, a.way, a.declared), (True, way, False))

    def test_any_support_letter_backs_a_declared_amount_only_when_approved(self):
        """Ruling 2A: a plain penghulu / employer letter too — not only a declaration form."""
        from apps.scholarship.income_engine import has_income_support_doc
        for seen in ('declaration', None):
            for fields, counts in (({'amount': 'RM800', **CHECKED}, False), ({'amount': 'RM800', **APPROVED}, True)):
                with self.subTest(seen=seen, counts=counts):
                    app = self._app(income_declared={'father': 800})
                    self._father_ic(app)
                    _doc(app, 'income_support_doc', seen=seen, fields={**HIS, **fields})
                    self.assertIs(has_income_support_doc(app, 'father'), counts)
                    # Key doc, Route 3 Type: no stamp or no signature is red (Can't verify); approved clears.
                    self.assertEqual(_income_codes(app), [] if counts else ['income_unverifiable'])

    def test_hotfix_live_shapes_a_village_stamp_with_its_approver_needs_no_letterhead(self):
        """Hotfix 2026-10-28, from the live re-read's field shapes: a stamp + a named/titled approver counts
        with NO header (a village form has none); #374 / #133 (mark 'no', no approver) and a header-only letter
        still fail. Owner ruling 2026-11-03 (#53): the stamp must come WITH a hand signature on a support
        document — the same stamped form, unsigned, does not count."""
        from apps.scholarship.income_engine import has_income_support_doc
        blank = {'issuer_header': '', 'approver_name': '', 'approver_title': '', 'has_stamp_or_signature': 'no',
                 'has_signature': 'no'}
        signed = {'has_signature': 'yes'}
        cases = (({'approver_title': 'KETUA KAMPUNG', 'has_stamp_or_signature': 'stamp', **signed}, True),
                 ({'approver_title': 'Pengerusi JKKK', 'has_stamp_or_signature': 'stamp', **signed}, True),
                 ({'approver_name': 'ENCIK CONTOH', 'approver_title': 'Pesuruhjaya Sumpah',
                   'has_stamp_or_signature': 'stamp', **signed}, True),
                 ({'approver_name': 'ENCIK CONTOH', 'has_stamp_or_signature': 'stamp', **signed}, True),
                 ({'approver_title': 'KETUA KAMPUNG', 'has_stamp_or_signature': 'stamp'}, False),  # 11-03: unsigned
                 ({'has_stamp_or_signature': 'stamp', **signed}, False),           # a stamp nobody is named for
                 ({'approver_title': 'KETUA KAMPUNG', 'has_stamp_or_signature': 'signature'}, False),  # no header
                 ({}, False),                                                      # #374 / #133: mark 'no'
                 ({'issuer_header': 'JKKK KAMPUNG CONTOH'}, False))               # header only
        for fields, counts in cases:
            with self.subTest(fields):
                app = self._app(income_declared={'father': 800})
                _doc(app, 'income_support_doc', fields={'amount': 'RM800', **blank, **fields})
                self.assertIs(has_income_support_doc(app, 'father'), counts)

    def test_hotfix_a_government_payslip_or_pension_statement_is_not_informal(self):
        """JHEV veteran pension statements and a Dewan Bahasa dan Pustaka payslip (scored 'informal', mark 'no')
        are official statements; a DECLARATION form on a ministry's form keeps the approver rule."""
        from apps.scholarship.income_shown import income_shown
        blank = {'approver_name': '', 'approver_title': '', 'has_stamp_or_signature': 'no'}
        for seen, header, shown in (('informal', 'JABATAN HAL EHWAL VETERAN ATM KEMENTERIAN PERTAHANAN', True),
                                    ('informal', 'DEWAN BAHASA DAN PUSTAKA', True),
                                    ('informal', 'KEDAI RUNCIT CONTOH', False),
                                    ('informal', 'JABATAN KERJA SENDIRI', False),          # review: bare word
                                    ('informal', 'MAJLIS BELIA KAMPUNG', False),
                                    ('informal', 'JABATAN PERTANIAN, PUTRAJAYA', True),    # + a second marker
                                    ('informal', 'KEMENTERIAN KESIHATAN MALAYSIA', True),  # a ministry by name
                                    ('declaration', 'KEMENTERIAN PENDIDIKAN BAHAGIAN MATRIKULASI', False)):
            with self.subTest(header):
                app = self._app()
                _doc(app, 'salary_slip', seen=seen, fields={'gross_income': '1,800.00', 'issuer_header': header, **blank})
                self.assertIs(income_shown(app, 'father').shown, shown)

    def test_hotfix_a_bank_named_on_the_letterhead_counts(self):
        """A live statement's text read named no issuer; its letterhead (the image read) did."""
        from apps.scholarship.income_engine import has_income_support_doc
        for header, counts in (('MAYBANK ISLAMIC BERHAD', True), ('', False)):
            with self.subTest(header):
                app = self._app(income_declared={'father': 800})
                _doc(app, 'income_support_doc', seen=None,
                     fields={'kind': 'bank_statement', 'issuer': '', 'amount': 'RM800', **CHECKED,
                             'issuer_header': header})
                self.assertIs(has_income_support_doc(app, 'father'), counts)

    def test_owner_ruling_4a_a_bank_statement_needs_no_approver(self):
        """4A (2026-10-28): the bank's header is enough — a statement whose issuer NAMES a known Malaysian bank
        counts with no approver (and is not "still checking"); a self-typed "PENYATA BANK" naming no bank, or
        one the scorer reads as a DECLARATION form, still needs its approver."""
        from apps.scholarship.income_engine import has_income_support_doc
        from apps.scholarship.income_declaration import is_informal
        cases = ((None, 'Malayan Banking Berhad', {}, False, True), (None, 'CIMB BANK BERHAD', {}, False, True),
                 (None, 'bank islam malaysia', {}, False, True),
                 (None, 'PENYATA BANK', {}, True, False), (None, 'PENYATA BANK', CHECKED, True, False),
                 (None, 'Kedai RHBX', {}, True, False),                       # whole words only
                 ('declaration', 'Maybank', {}, True, False), ('declaration', 'Maybank', APPROVED, True, True))
        for seen, issuer, fields, informal, counts in cases:
            with self.subTest(seen=seen, issuer=issuer, fields=fields):
                app = self._app(income_declared={'father': 800})
                d = _doc(app, 'income_support_doc', seen=seen,
                         fields={'kind': 'bank_statement', 'issuer': issuer, 'amount': 'RM800', **fields})
                self.assertIs(is_informal(d), informal)
                self.assertIs(has_income_support_doc(app, 'father'), counts)

    def test_an_unchecked_letter_does_not_count_and_the_family_is_told_we_are_still_checking(self):
        """TD-394 + never blame: no "get it signed", no "show their income" — the existing "try later"."""
        from apps.scholarship.income_engine import has_income_support_doc
        app = self._app(income_declared={'father': 800})
        self._father_ic(app)
        _doc(app, 'income_support_doc', seen=None, fields={**HIS, 'amount': 'RM800'})     # read before the rule
        self.assertIs(has_income_support_doc(app, 'father'), False)
        # Key doc: Waiting never blocks. Our check of the letter is not finished, so nothing holds her.
        self.assertEqual(_income_codes(app), [])


class TheCoachAndCheckTwo(_Case):

    def test_the_coach_asks_for_it_signed(self):
        from apps.scholarship.help_engine import verdict_for_document
        from apps.scholarship.income_engine import student_income_proof_check
        app = self._app()
        self._father_ic(app)
        form = _doc(app, 'salary_slip', fields={'gross_income': 'RM800', **CHECKED, 'issuer_header': 'SK CONTOH'})
        self.assertEqual(student_income_proof_check(form)['approval_missing'], ['approver'])
        self.assertEqual(verdict_for_document(form), 'income_doc_needs_approver')
        approved = _doc(app, 'salary_slip', fields={'gross_income': 'RM800', **APPROVED})
        self.assertEqual(verdict_for_document(approved), '')
        unchecked = _doc(app, 'salary_slip', seen='informal', fields={'gross_income': '900'})
        self.assertEqual(verdict_for_document(unchecked), '')          # ours to finish, no coach

    def test_check_two_asks_again_for_a_member_whose_only_proof_is_an_unapproved_form(self):
        from apps.scholarship.check2_queries import sync_check2_queries
        app = self._app(income_working_members=['father', 'mother'], mother_occupation='private',
                        mother_name='Lakshmi')
        self._father_ic(app)
        _doc(app, 'salary_slip', seen='private', status='genuine', fields={'gross_income': '1,450.00'})
        _doc(app, 'salary_slip', member='mother', fields={'gross_income': 'RM400', **CHECKED})
        sync_check2_queries(app)
        self.assertTrue(app.resolution_items.filter(code='mother_income_proof_missing', status='open').exists())

    def test_the_hourly_sweep_re_reads_each_unchecked_document_once(self):
        """Review of d0d5d079: the self-heal sweep re-reads a live unchecked income document on an open
        case — a support letter, an informal / declaration / govt payslip — once, gated like read_retry."""
        from unittest import mock
        from apps.scholarship.services import reprocess_unread_ic_documents
        from apps.scholarship.services.read_retry import approval_unchecked_documents
        app = self._app()
        letter = _doc(app, 'income_support_doc', seen=None, fields={'amount': 'RM800'})
        govt = _doc(app, 'salary_slip', seen='govt', status='genuine', fields={'gross_income': '800'})
        _doc(app, 'salary_slip', seen='private', status='genuine', fields={'gross_income': '1,450'})   # formal
        _doc(app, 'income_support_doc', seen=None, fields={'amount': 'RM800', **APPROVED})              # checked
        _doc(app, 'income_support_doc', seen=None, fields={}, verdict='')                              # never read
        closed = self._app()
        closed.status = 'closed'
        closed.save(update_fields=['status'])
        _doc(closed, 'income_support_doc', seen=None, fields={'amount': 'RM800'})
        self.assertEqual({d.id for d in approval_unchecked_documents(50)}, {letter.id, govt.id})

        def reread(doc):
            doc.vision_fields = {'fields': {**doc.vision_fields['fields'], **CHECKED}, 'student_verdict': 'ok'}
            doc.save(update_fields=['vision_fields'])
        with mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False), \
                mock.patch('apps.scholarship.reextract.reextract_document', side_effect=reread) as rx:
            reprocess_unread_ic_documents()
            self.assertLessEqual({letter.id, govt.id}, {c.args[0].id for c in rx.call_args_list})
            rx.reset_mock()
            reprocess_unread_ic_documents()                       # read now: never picked again
            self.assertFalse({letter.id, govt.id} & {c.args[0].id for c in rx.call_args_list})

    def test_the_sweep_waits_while_gemini_is_down_and_tries_a_failing_read_only_once(self):
        from unittest import mock
        from apps.scholarship.services import reprocess_unread_ic_documents
        from apps.scholarship.services.read_retry import approval_unchecked_documents
        app = self._app()
        letter = _doc(app, 'income_support_doc', seen=None, fields={'amount': 'RM800'})
        with mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=True), \
                mock.patch('apps.scholarship.reextract.reextract_document') as rx:
            reprocess_unread_ic_documents()
            rx.assert_not_called()
        with mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False), \
                mock.patch('apps.scholarship.reextract.reextract_document') as rx:    # a read that lands nothing
            reprocess_unread_ic_documents()
        self.assertNotIn(letter.id, {d.id for d in approval_unchecked_documents(50)})   # tried: officer's now

    def test_the_sweep_retries_a_failed_image_read_inside_its_window_only(self):
        import time
        from apps.scholarship.services.read_retry import APPROVAL_TRIED, approval_unchecked_documents
        app = self._app()
        now = int(time.time())
        live = _doc(app, 'income_support_doc', seen=None, fields={'amount': 'RM800'})
        live.vision_fields = {**live.vision_fields, APPROVAL_TRIED: now, 'approval_read_error': 'x',
                              'approval_read_until': now + 3600}
        live.save(update_fields=['vision_fields'])
        gone = _doc(app, 'income_support_doc', seen=None, fields={'amount': 'RM900'})
        gone.vision_fields = {**gone.vision_fields, 'approval_read_error': 'x', 'approval_read_until': now - 1}
        gone.save(update_fields=['vision_fields'])
        self.assertEqual({d.id for d in approval_unchecked_documents(50)}, {live.id})

    def test_ruling_2026_11_03_the_sweep_re_reads_a_stamped_support_read_from_before_has_signature(self):
        """A stamped support document read before `has_signature` is unchecked again, so the sweep picks it
        (once, like every unchecked read); a stamped PAYSLIP, a support read that already asked, and a legacy
        signature mark are not picked."""
        from apps.scholarship.income_declaration import approval_unchecked
        from apps.scholarship.services.read_retry import approval_unchecked_documents
        app = self._app()
        stamp = {**CHECKED, 'approver_title': 'KETUA KAMPUNG', 'has_stamp_or_signature': 'stamp'}
        legacy = _doc(app, 'income_support_doc', seen=None, fields={'amount': 'RM800', **stamp})
        cased = _doc(app, 'income_support_doc', seen=None,                    # matched as Python reads it
                     fields={'amount': 'RM800', **stamp, 'has_stamp_or_signature': ' Stamp '})
        form = _doc(app, 'salary_slip', seen='declaration', fields={'gross_income': '900', **stamp})  # judged as IS
        _doc(app, 'income_support_doc', seen=None, fields={'amount': 'RM800', **stamp, 'has_signature': 'no'})
        _doc(app, 'income_support_doc', seen=None, fields={'amount': 'RM800', **APPROVED})        # a "yes" mark
        _doc(app, 'salary_slip', seen='informal', fields={'gross_income': '900', **stamp})        # a payslip: 3A
        bank = _doc(app, 'income_support_doc', seen=None,                     # 4A: not informal — never swept
                    fields={'kind': 'bank_statement', 'issuer': '', 'amount': 'RM800', **stamp,
                            'issuer_header': 'MAYBANK ISLAMIC BERHAD'})
        self.assertIs(approval_unchecked(legacy), True)
        self.assertIs(approval_unchecked(bank), False)
        self.assertEqual({d.id for d in approval_unchecked_documents(50)}, {legacy.id, cased.id, form.id})

    def test_ruling_2026_11_03_a_case_at_or_past_award_keeps_its_legacy_judgement(self):
        """NIT of the review: an awarded / funded case's legacy stamped support read is judged as it was when
        awarded (3A: the stamp counts) — never flipped to "still checking", refused or re-read."""
        from apps.scholarship.income_declaration import approval_counts, approval_unchecked
        from apps.scholarship.services.read_retry import approval_unchecked_documents
        stamp = {**CHECKED, 'issuer_header': 'JKKK KAMPUNG CONTOH', 'approver_title': 'KETUA KAMPUNG',
                 'has_stamp_or_signature': 'stamp'}
        for status, active, kept in (('awarded', False, True), ('active', True, True), ('maintenance', True, True),
                                     ('closed', True, True), ('recommended', False, False)):
            with self.subTest(status):
                app = self._app()
                app.status = status
                app.active_at = timezone.now() if active else None
                app.save(update_fields=['status', 'active_at'])
                legacy = _doc(app, 'income_support_doc', seen=None, fields={'amount': 'RM800', **stamp})
                legacy = ApplicantDocument.objects.get(pk=legacy.pk)
                self.assertIs(approval_unchecked(legacy), not kept)
                self.assertIs(approval_counts(legacy), kept)
                self.assertEqual(legacy.id in {d.id for d in approval_unchecked_documents(50)}, not kept)
                new = _doc(app, 'income_support_doc', seen=None,                # a read today: the new rule
                           fields={'amount': 'RM800', **stamp, 'has_signature': 'no'})
                self.assertIs(approval_counts(ApplicantDocument.objects.get(pk=new.pk)), False)

    def test_check_two_waits_while_her_document_is_unchecked(self):
        """Not asked again for what she sent: the re-read decides (`check2_deferred`)."""
        from apps.scholarship.check2_queries import sync_check2_queries
        app = self._app(income_working_members=['father', 'mother'], mother_occupation='private',
                        mother_name='Lakshmi')
        self._father_ic(app)
        _doc(app, 'salary_slip', seen='private', status='genuine', fields={'gross_income': '1,450.00'})
        _doc(app, 'salary_slip', member='mother', seen='informal', fields={'gross_income': 'RM400'})
        sync_check2_queries(app)
        self.assertFalse(app.resolution_items.filter(code='mother_income_proof_missing').exists())


class TheApproverStampAnywhereInItsSection(SimpleTestCase):

    """Student help H1 (2026-11-15, application #552; the same shape on 4 documents in 2 applications): a Ketua
    Kampung's form, SIGNED, his name stamp sitting on the approver's Nama / Alamat lines, the printed "Cop Rasmi"
    box EMPTY, no letterhead. The read said `has_stamp` "no" (the box is empty) and no header, so the form was
    refused "no issuing body". The prompt now looks for the approver's stamp in the WHOLE approver's section; an
    empty box never cancels a stamp found there. The rules (`approval_missing`) are unchanged. Synthetic only."""

    #: The answer the fixed prompt should give for #552's form (synthetic name).
    FIXED = {'issuer_header': '', 'approver_name': 'CONTOH BIN CONTOH', 'approver_title': 'KETUA KAMPUNG',
             'has_stamp_or_signature': 'stamp', 'has_signature': 'yes', 'has_stamp': 'yes'}
    SLOTS = (('income_support_doc', None), ('salary_slip', 'declaration'))

    def _doc(self, doc_type, seen, fields):
        vf = {'fields': dict(fields)}
        if seen:
            vf['authenticity'] = {'status': 'suspect', 'doc_seen': seen}
        return ApplicantDocument(doc_type=doc_type, vision_fields=vf)

    def _check(self, fields, missing):
        from apps.scholarship.income_declaration import approval_counts, approval_missing, approval_unchecked
        for slot, seen in self.SLOTS:
            with self.subTest(slot=slot, fields=fields):
                doc = self._doc(slot, seen, fields)
                self.assertIs(approval_unchecked(doc), False)
                self.assertEqual(approval_missing(doc), missing)
                self.assertIs(approval_counts(doc), not missing)

    def test_the_prompt_takes_a_stamp_anywhere_in_the_approvers_section(self):
        from apps.scholarship.income_declaration import APPROVAL_PROMPT
        for words in ('or ANYWHERE ELSE IN THE APPROVER\'S SECTION (beside or over the signature, on or over the '
                      'approver\'s Nama / Jawatan / Alamat lines)',
                      'Look at the WHOLE approver\'s section, not only inside the box',
                      'a printed stamp box (e.g. "Cop Rasmi") left EMPTY does NOT cancel a stamp impressed '
                      'elsewhere in that section',
                      'a stamp OUTSIDE the approver\'s section (e.g. in the applicant\'s or declarant\'s own part of '
                      'the form) is NOT the approver\'s stamp',
                      'an empty box only says that the box itself holds nothing, so answer "has_stamp" from the '
                      'whole approver\'s section'):
            with self.subTest(words):
                self.assertIn(words, APPROVAL_PROMPT)
        # The new clause sits under the has_stamp question, before the has_signature one.
        self.assertLess(APPROVAL_PROMPT.index('"has_stamp" = "yes" ONLY'),
                        APPROVAL_PROMPT.index('left EMPTY does NOT cancel'))
        self.assertLess(APPROVAL_PROMPT.index('left EMPTY does NOT cancel'),
                        APPROVAL_PROMPT.index('"has_signature" = "yes" ONLY'))

    def test_the_outside_the_section_rule_is_scoped_to_forms_with_an_approvers_section(self):
        """H1 review (Low): the "outside the approver's section" rule must not reach an informal payslip, which has
        no approver's section — there the issuer's chop still counts anywhere on the page, as before H1."""
        from apps.scholarship.income_declaration import APPROVAL_PROMPT
        rule = 'a stamp OUTSIDE the approver\'s section'
        scope = 'ONLY on a form that HAS an approver\'s section (an income declaration or a village head\'s form), '
        self.assertIn(scope + rule, APPROVAL_PROMPT)
        self.assertEqual(APPROVAL_PROMPT.lower().count('outside the approver\'s section'), 1)  # never unscoped
        for words in ('A document with NO approver\'s section (e.g. an informal payslip) has no such limit: the '
                      'issuing body\'s stamp / chop counts wherever it is visible on the page',
                      'so answer "has_stamp" from the whole approver\'s section (on a document with no approver\'s '
                      'section, from the whole page)'):
            with self.subTest(words):
                self.assertIn(words, APPROVAL_PROMPT)
        # The payslip carve-out sits before the copy-stamp exclusion, so that exclusion still applies to it.
        self.assertLess(APPROVAL_PROMPT.index('has no such limit'), APPROVAL_PROMPT.index('A copy-certification'))

    def test_a_declaration_or_village_head_form_always_has_an_approvers_section(self):
        """H1 rebase hardening (Opus review): a blank approver's section is still a section, so a declaration or
        village head's form never falls into the payslip carve-out (stamp counts anywhere on the page)."""
        from apps.scholarship.income_declaration import APPROVAL_PROMPT
        line = ('A declaration or village head\'s form ALWAYS has an approver\'s section, even if it is left '
                'blank. ')
        self.assertIn(line, APPROVAL_PROMPT)
        # It sits between the scoped outside-the-section rule and the no-section carve-out it guards.
        self.assertLess(APPROVAL_PROMPT.index('is NOT the approver\'s stamp'), APPROVAL_PROMPT.index(line))
        self.assertLess(APPROVAL_PROMPT.index(line), APPROVAL_PROMPT.index('A document with NO approver\'s section'))

    def test_the_prompt_keeps_its_guards(self):
        """Not undone (#53 and its follow-up): printed text is not a stamp, an empty box alone is not a stamp,
        handwriting is not a stamp, a title never comes from a printed label, copy / received stamps never count."""
        from apps.scholarship.income_declaration import APPROVAL_PROMPT
        for words in ('rubber-stamped NAME BLOCK IS a stamp',
                      'the official\'s name-block stamp, or an office / company seal or chop by the signature or in '
                      'the approval box',
                      'Printed, typed or computer-filled text anywhere on the document',
                      'only ink visibly impressed by a rubber stamp is',
                      'Handwriting, even in block capitals or blue ink, is NOT a stamp',
                      'EMPTY signature or stamp boxes are NOT a stamp and NOT a signature',
                      'never from a printed label',
                      'A copy-certification stamp ("SALINAN DIAKUI SAH", a true-copy stamp)'):
            with self.subTest(words):
                self.assertIn(words, APPROVAL_PROMPT)

    def test_the_doc_recognition_version_is_bumped(self):
        from apps.scholarship.genuineness.results_doc import MODEL_VERSION
        # H1 bumped it to 1.28.0; help H2 (merged after H1) to 1.29.0.
        self.assertGreaterEqual(tuple(map(int, MODEL_VERSION.split('.'))), (1, 28, 0))

    def test_stamped_and_named_with_an_empty_box_is_approved(self):
        """The fixed answer: signed, stamped (on the Nama / Alamat lines), named, no letterhead — counts, whatever
        the secondary one-word mark says."""
        self._check(self.FIXED, ())
        self._check({**self.FIXED, 'has_stamp_or_signature': 'signature'}, ())

    def test_the_stored_defect_stays_refused_until_re_read(self):
        """The stored #552 answer (`has_stamp` "no", no header) is judged as before: only a re-read moves it."""
        self._check({**self.FIXED, 'has_stamp': 'no', 'has_stamp_or_signature': 'signature'}, ('header',))

    def test_an_empty_box_no_stamp_and_a_handwritten_title_still_fails(self):
        """No stamp anywhere (the box empty) and the title only in handwriting: no issuing body — signed or not."""
        bare = {'issuer_header': '', 'approver_name': '', 'approver_title': 'Ketua Kampung',
                'has_stamp_or_signature': 'signature', 'has_signature': 'yes', 'has_stamp': 'no'}
        self._check(bare, ('header',))
        self._check({**bare, 'has_signature': 'no', 'has_stamp_or_signature': 'no'}, ('header', 'approver'))

    def test_the_issuer_header_path_is_unchanged(self):
        hdr = {'issuer_header': 'JAWATANKUASA KEMAJUAN DAN KESELAMATAN KAMPUNG CONTOH', 'approver_name': 'ENCIK CONTOH',
               'approver_title': '', 'has_stamp_or_signature': 'signature', 'has_signature': 'yes', 'has_stamp': 'no'}
        self._check(hdr, ())                                                   # header + named signature
        self._check({**hdr, 'has_signature': 'no', 'has_stamp': 'yes',
                     'has_stamp_or_signature': 'stamp'}, ('approver',))        # a stamp alone: no signature
        self._check({**hdr, 'approver_name': ''}, ('approver',))               # a signature nobody is named for

    def test_the_fixed_answer_counts_through_the_read(self):
        from unittest import mock
        from apps.scholarship.income_declaration import approval_counts, read_approval
        for slot, seen in self.SLOTS:
            with self.subTest(slot):
                doc = self._doc(slot, seen, {})
                ex = {'fields': {'amount': 'RM800'}, 'warnings': [], 'error': ''}
                with mock.patch('apps.scholarship.vision._call_gemini_json', return_value=dict(self.FIXED)):
                    out = read_approval(doc, ex, FORM, lambda: b'img')
                self.assertEqual(out['fields']['has_stamp'], 'yes')
                doc.vision_fields['fields'] = out['fields']
                self.assertIs(approval_counts(doc), True)


