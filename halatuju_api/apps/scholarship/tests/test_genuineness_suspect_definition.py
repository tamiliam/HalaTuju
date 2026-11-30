"""OCR-16 fix: what 'suspect' means in the IC and supporting-document prompts, the STR type rule, and the closed
`defect_code` stored beside `reason`. Gemini is mocked throughout (no network); synthetic bytes only."""
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.scholarship.genuineness import ai_model, ic, supporting_doc

SEAM = 'apps.scholarship.vision._call_gemini_json'
IMG = 'apps.scholarship.vision._as_image_for_gemini'
M38 = 'gemini-3.8-flash'

IC_ANSWER = {**{m: True for m in ic._IC_GENUINENESS_MARKERS}, 'verdict': 'genuine', 'reason': 'ok'}
DOC_ANSWER = {'is_official': True, 'is_expected_type': True, 'doc_seen': 'STR', 'verdict': 'genuine', 'reason': 'ok'}


def _norm(text):
    return ' '.join(text.split()).lower()


def _ic(answer, **k):
    with patch(IMG, return_value=(b'i', 'image/jpeg')), patch(SEAM, return_value=answer):
        return ic.ic_genuineness(b'img', 'image/jpeg', **k)


def _doc(answer, doc_type='str', **k):
    with patch(IMG, return_value=(b'i', 'image/jpeg')), patch(SEAM, return_value=answer):
        return supporting_doc.doc_genuineness(b'img', 'image/jpeg', doc_type, **k)


class TestTheSupportingDocPrompt(SimpleTestCase):
    def test_an_issuer_system_copy_is_official_for_every_type(self):
        for doc_type in ('str', 'birth_certificate', 'epf'):
            p = _norm(supporting_doc.genuineness_prompt(doc_type))
            with self.subTest(doc_type=doc_type):
                for phrase in ("downloaded, printed or captured from the issuer's own system is an official copy",
                               'an e-statement', 'a portal printout', 'a downloaded pdf',
                               "a screenshot of the issuer's official app or portal",
                               'is not a sign of fabrication'):
                    self.assertIn(phrase, p)

    def test_suspect_needs_a_concrete_sign_and_generic_doubt_is_not_one(self):
        p = _norm(supporting_doc.genuineness_prompt('epf'))
        for phrase in ("'suspect' only when you can point to a concrete sign of tampering or fabrication",
                       'edited values', 'mismatched fonts or layout inside one field', 'a pasted or overlaid block',
                       'imitating the issuer', "generic doubt", "is not a reason for 'suspect'",
                       "'wrong_type' (a different document than expected)"):
            self.assertIn(phrase, p)
        # the old wording that read an e-statement as fake is gone
        self.assertNotIn('not an official copy', p)
        self.assertNotIn('typed/printed/fabricated', p)

    def test_the_str_type_rule(self):
        p = _norm(supporting_doc.genuineness_prompt('str'))
        self.assertIn("a page of the mystr app or portal (semakan status, dashboard or another status page) that "
                      "shows the person's str status is the expected type", p)
        self.assertIn("a page of a different aid scheme (for example sara or mykasih) is not str: that is "
                      "'wrong_type'", p)
        self.assertNotIn('bank', p)                     # a bank payment screenshot: the type is not widened
        for other in ('birth_certificate', 'epf'):
            self.assertNotIn('mystr', _norm(supporting_doc.genuineness_prompt(other)))

    def test_the_defect_code_is_asked_and_a_closed_list(self):
        p = supporting_doc.genuineness_prompt('str')
        self.assertIn(ai_model.DEFECT_CODE_PROMPT, p)
        schema = supporting_doc._DOC_GENUINENESS_SCHEMA
        self.assertEqual(schema['properties']['defect_code']['enum'], list(ai_model.DEFECT_CODES))
        self.assertIn('defect_code', schema['required'])
        self.assertIn('reason', schema['required'])     # reason is kept
        self.assertEqual(supporting_doc.genuineness_prompt('payslip'), '')


class TestTheIcPrompt(SimpleTestCase):
    def test_a_copy_is_not_suspect_and_generic_doubt_is_not_a_reason(self):
        p = _norm(ic._IC_GENUINENESS_PROMPT)
        for phrase in ('including a photocopy or a printed or black-and-white copy of the card',
                       'being a copy is not a sign of fabrication',
                       "'suspect' only when you can point to a concrete sign of tampering or fabrication",
                       "generic doubt", "is not a reason for 'suspect'", "'not_an_ic' = not an identity card"):
            self.assertIn(phrase, p)
        self.assertNotIn('likely typed/printed/screenshot', p)
        self.assertIn(ai_model.DEFECT_CODE_PROMPT, ic._IC_GENUINENESS_PROMPT)
        self.assertIn('defect_code', ic._IC_GENUINENESS_SCHEMA['required'])


class TestTheDefectCodeIsCarried(SimpleTestCase):
    """Stored beside `reason`; a missing, null or unknown code reads 'unspecified'; never moves the status."""

    def test_a_listed_code_is_stored_on_both_paths(self):
        for model in (None, M38):
            with self.subTest(model=model):
                r = _doc({**DOC_ANSWER, 'verdict': 'suspect', 'defect_code': 'Edited_Values '}, model=model)
                self.assertEqual((r['status'], r['defect_code'], r['reason']), ('suspect', 'edited_values', 'ok'))
                r = _ic({**IC_ANSWER, 'verdict': 'suspect', 'defect_code': 'pasted_or_overlaid'}, model=model)
                self.assertEqual((r['status'], r['defect_code']), ('suspect', 'pasted_or_overlaid'))

    def test_missing_null_or_outside_the_list_reads_unspecified_and_the_verdict_stands(self):
        for model in (None, M38):
            for bad in ({}, {'defect_code': None}, {'defect_code': 'a name or free text'}, {'defect_code': 3}):
                with self.subTest(model=model, bad=bad):
                    r = _doc({**DOC_ANSWER, 'verdict': 'suspect', **bad}, model=model)
                    self.assertEqual((r['status'], r['defect_code']), ('suspect', 'unspecified'))
                    r = _ic({**IC_ANSWER, **bad}, model=model)
                    self.assertEqual((r['status'], r['defect_code']), ('genuine', 'unspecified'))

    def test_the_code_never_moves_the_status(self):
        for code in ai_model.DEFECT_CODES:
            with self.subTest(code=code):
                self.assertEqual(_doc({**DOC_ANSWER, 'defect_code': code}, model=M38)['status'], 'genuine')
                self.assertEqual(_ic({**IC_ANSWER, 'verdict': 'suspect', 'defect_code': code},
                                     model=M38)['status'], 'suspect')

    def test_a_wrong_type_answer_for_str_still_gives_not_str(self):
        for model in (None, M38):
            with self.subTest(model=model):
                r = _doc({**DOC_ANSWER, 'is_expected_type': False, 'verdict': 'wrong_type',
                          'defect_code': 'wrong_document'}, model=model)
                self.assertEqual((r['status'], r['defect_code']), ('not_str', 'wrong_document'))

    def test_no_signal_stays_no_signal(self):
        # an AI failure is still {} (never a penalty), with or without a code
        self.assertEqual(_doc({'_error': 'CASCADE_FAILED: x'}), {})
        self.assertEqual(_ic({'_error': 'CASCADE_FAILED: x'}), {})

    def test_the_reader(self):
        self.assertEqual(ai_model.defect_code({'defect_code': ' NONE '}), 'none')
        for bad in (None, 'x', [], {'defect_code': ['none']}, {'defect_code': 'unspecified'}):
            self.assertEqual(ai_model.defect_code(bad), ai_model.DEFECT_UNSPECIFIED)
        self.assertNotIn(ai_model.DEFECT_UNSPECIFIED, ai_model.DEFECT_CODES)
