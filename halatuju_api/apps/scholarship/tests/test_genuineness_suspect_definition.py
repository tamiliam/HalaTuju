"""OCR-16 fix: what 'suspect' means in the IC and supporting-document prompts ON THE 3.8 PATH ONLY, the STR type
rule, and the closed `defect_code` stored beside `reason` there. With `GENUINENESS_MODEL` unset the prompt and
schema sent are the f14b3835a ones byte for byte. Gemini is mocked throughout (no network); synthetic bytes only."""
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from apps.scholarship.genuineness import ai_model, ic, supporting_doc
from apps.scholarship.profile_engine import FLASH_25_CASCADE

SEAM = 'apps.scholarship.vision._call_gemini_json'
IMG = 'apps.scholarship.vision._as_image_for_gemini'
M38 = 'gemini-3.8-flash'

IC_ANSWER = {**{m: True for m in ic._IC_GENUINENESS_MARKERS}, 'verdict': 'genuine', 'reason': 'ok'}
DOC_ANSWER = {'is_official': True, 'is_expected_type': True, 'doc_seen': 'STR', 'verdict': 'genuine', 'reason': 'ok'}

# --- f14b3835a, copied as literals (NOT built from the module): the default path must send exactly these ---------
_MARKERS = ('has_kad_pengenalan', 'has_malaysia', 'has_identity_card', 'has_mykad', 'has_warganegara',
            'has_face_photo', 'has_chip', 'looks_like_physical_card')
OLD_IC_SCHEMA = {'type': 'object', 'properties': {
    **{m: {'type': 'boolean'} for m in _MARKERS},
    'verdict': {'type': 'string'}, 'reason': {'type': 'string'}},
    'required': list(_MARKERS) + ['verdict', 'reason']}
OLD_IC_PROMPT = (
    'Inspect this image. It was uploaded as a Malaysian MyKad (national identity card). '
    'Decide if it is a genuine PHOTO or SCAN of a physical MyKad, NOT a typed document, a '
    'screenshot of text, or a printout. Report which standard MyKad features are present: the '
    "header text 'KAD PENGENALAN', 'MALAYSIA', 'IDENTITY CARD'; the 'MyKad' wordmark; the "
    "'WARGANEGARA' field; a portrait FACE PHOTO of a person; an embedded gold CHIP; and whether "
    'the overall image looks like a photograph/scan of a physical plastic card (colour, layout, '
    "design) rather than plain text on white. verdict = 'genuine' (clearly a real MyKad), "
    "'suspect' (missing key physical features - likely typed/printed/screenshot), or 'not_an_ic' "
    '(not an identity card at all). reason = one short sentence.')
OLD_DOC_SCHEMA = {'type': 'object', 'properties': {
    'is_official': {'type': 'boolean'}, 'is_expected_type': {'type': 'boolean'},
    'doc_seen': {'type': 'string'}, 'verdict': {'type': 'string'}, 'reason': {'type': 'string'}},
    'required': ['is_official', 'is_expected_type', 'doc_seen', 'verdict', 'reason']}
OLD_DESC = {
    'str': 'a Malaysian STR (Sumbangan Tunai Rahmah) cash-aid document — a MySTR app '
           'screenshot (Semakan Status / Dashboard) OR an official Kementerian Kewangan letter',
    'birth_certificate': "a Malaysian birth certificate (Sijil Kelahiran) from Jabatan "
                         "Pendaftaran Negara (JPN), with a registration number, the child "
                         "and both parents' details and an official seal",
    'epf': 'a Malaysian EPF/KWSP MEMBER STATEMENT (Penyata Ahli KWSP) — KWSP letterhead, a '
           'member number and a contribution/savings table (NOT a withdrawal/application form)',
}
OLD_SS_STR = ('A genuine SCREENSHOT of the official MySTR app/portal IS acceptable as official — only a '
              'typed or fabricated text version is not. ')
OLD_SS_OTHER = 'A typed sheet, a screenshot of typed text, or a hand-written/printed copy is NOT official. '


def _old_doc_prompt(doc_type):
    ss = OLD_SS_STR if doc_type == 'str' else OLD_SS_OTHER
    return (f"This image was uploaded as {OLD_DESC[doc_type]}. {ss}Decide: is_official — is it a genuine "
            "official document of that kind (proper letterhead/format/seal/structure of the issuing "
            "authority)? is_expected_type — is it ACTUALLY that kind of document, or a DIFFERENT "
            "document (e.g. an identity card / MyKad, a payslip, the wrong form)? doc_seen — what the "
            "document actually appears to be (short). verdict — 'genuine' (a real official document of "
            "the expected type), 'suspect' (the right type but typed/printed/fabricated, not an official "
            "copy), or 'wrong_type' (a different document than expected). reason — one sentence.")


def _norm(text):
    return ' '.join(text.split()).lower()


def _ic(answer, **k):
    with patch(IMG, return_value=(b'i', 'image/jpeg')), patch(SEAM, return_value=answer) as m:
        return ic.ic_genuineness(b'img', 'image/jpeg', **k), m


def _doc(answer, doc_type='str', **k):
    with patch(IMG, return_value=(b'i', 'image/jpeg')), patch(SEAM, return_value=answer) as m:
        return supporting_doc.doc_genuineness(b'img', 'image/jpeg', doc_type, **k), m


def _ic38():
    return _norm(ic._IC_GENUINENESS_PROMPT_38)


def _doc38(doc_type):
    return _norm(supporting_doc.genuineness_prompt(doc_type, on38=True))


class TestTheDefaultPathIsByteForByte(SimpleTestCase):
    """MUST-FIX 1: with the setting unset (or refused), every live IC check and the STR fallback read send the
    f14b3835a prompt and schema exactly, and store no defect_code."""

    def _unset_cases(self):
        yield 'unset', override_settings()
        yield 'empty', override_settings(GENUINENESS_MODEL='')
        yield 'refused', override_settings(GENUINENESS_MODEL='gemini-2.5-flash')

    def test_the_ic_read_sends_the_old_prompt_and_schema(self):
        for label, ctx in self._unset_cases():
            with self.subTest(case=label), ctx, self.assertNoLogs(ai_model.logger, 'ERROR'):
                r, m = _ic(IC_ANSWER)
                self.assertEqual(m.call_count, 1)
                self.assertEqual(m.call_args.args[0], OLD_IC_PROMPT)
                self.assertEqual(m.call_args.args[1], OLD_IC_SCHEMA)
                self.assertEqual(m.call_args.kwargs['models'], FLASH_25_CASCADE)
                self.assertNotIn('defect_code', r)
                self.assertEqual(set(r), {'status', 'markers', 'reason', 'model_version'})

    def test_every_supporting_read_sends_the_old_prompt_and_schema(self):
        for doc_type in ('str', 'birth_certificate', 'epf'):
            for label, ctx in self._unset_cases():
                with self.subTest(doc_type=doc_type, case=label), ctx:
                    r, m = _doc({**DOC_ANSWER, 'defect_code': 'edited_values'}, doc_type)
                    self.assertEqual(m.call_count, 1)
                    self.assertEqual(m.call_args.args[0], _old_doc_prompt(doc_type))
                    self.assertEqual(m.call_args.args[1], OLD_DOC_SCHEMA)
                    self.assertEqual(m.call_args.kwargs['models'], FLASH_25_CASCADE)
                    self.assertEqual(set(r), {'status', 'doc_seen', 'reason', 'model_version'})

    def test_the_module_constants_and_helpers_are_the_old_ones(self):
        self.assertEqual(ic._IC_GENUINENESS_PROMPT, OLD_IC_PROMPT)
        self.assertEqual(ic._IC_GENUINENESS_SCHEMA, OLD_IC_SCHEMA)
        self.assertEqual(ic.prompt_and_schema(''), (OLD_IC_PROMPT, OLD_IC_SCHEMA))
        self.assertEqual(supporting_doc._DOC_GENUINENESS_SCHEMA, OLD_DOC_SCHEMA)
        for doc_type in OLD_DESC:
            self.assertEqual(supporting_doc.genuineness_prompt(doc_type), _old_doc_prompt(doc_type))
            self.assertEqual(supporting_doc.prompt_and_schema(doc_type, ''),
                             (_old_doc_prompt(doc_type), OLD_DOC_SCHEMA))

    def test_only_a_38_name_picks_the_new_wording(self):
        for model in ('', None, 'gemini-2.5-flash', 'gemini-3.8-flash-lite', 3):
            with self.subTest(model=model):
                self.assertFalse(ai_model.on_38(model))
        for model in (M38, ai_model.resolved_model('  Gemini-3.8-Flash ')):
            self.assertTrue(ai_model.on_38(model))
        self.assertEqual(ic.prompt_and_schema(M38), (ic._IC_GENUINENESS_PROMPT_38, ic._IC_GENUINENESS_SCHEMA_38))


class TestThe38PathSendsTheNewWording(SimpleTestCase):
    def test_the_setting_on_sends_the_new_pair(self):
        with override_settings(GENUINENESS_MODEL=M38):
            _r, m = _ic(IC_ANSWER)
            self.assertEqual(m.call_args.args[0], ic._IC_GENUINENESS_PROMPT_38)
            self.assertEqual(m.call_args.args[1]['required'], ic._IC_GENUINENESS_SCHEMA_38['required'])
            _r, m = _doc(DOC_ANSWER, 'epf')
            self.assertEqual(m.call_args.args[0], supporting_doc.genuineness_prompt('epf', on38=True))
            self.assertIn('defect_code', m.call_args.args[1]['required'])

    def test_the_eval_forcing_38_sends_the_new_pair(self):
        _r, m = _ic(IC_ANSWER, model=M38)
        self.assertEqual(m.call_args.args[0], ic._IC_GENUINENESS_PROMPT_38)
        _r, m = _doc(DOC_ANSWER, 'str', model=' Gemini-3.8-Flash ')
        self.assertEqual(m.call_args.args[0], supporting_doc.genuineness_prompt('str', on38=True))
        self.assertEqual(m.call_args.kwargs['models'], [M38])

    def test_the_38_schemas_add_only_defect_code(self):
        for old, new in ((OLD_IC_SCHEMA, ic._IC_GENUINENESS_SCHEMA_38),
                         (OLD_DOC_SCHEMA, supporting_doc._DOC_GENUINENESS_SCHEMA_38)):
            self.assertEqual(new['properties'], {**old['properties'], 'defect_code': ai_model.DEFECT_CODE_SCHEMA})
            self.assertEqual(new['required'], old['required'] + ['defect_code'])
            self.assertIn('reason', new['required'])        # reason is kept
        self.assertEqual(ai_model.DEFECT_CODE_SCHEMA['enum'], list(ai_model.DEFECT_CODES))


class TestTheIcPrompt38(SimpleTestCase):
    def test_genuine_stays_clearly_and_unclear_is_suspect_unreadable(self):
        p = _ic38()
        self.assertIn("verdict = 'genuine' (clearly a real mykad)", p)
        self.assertIn("if the image is too unclear, blurred or low-resolution to judge, the verdict is 'suspect' "
                      "with defect_code 'unreadable'", p)

    def test_the_old_copy_stance_is_kept_and_no_copy_is_accepted(self):
        p = _ic38()
        self.assertIn('decide if it is a genuine photo or scan of a physical mykad, not a typed document, a '
                      'screenshot of text, or a printout', p)
        self.assertIn("'suspect' (missing key physical features", p)
        for widening in ('photocopy', 'black-and-white', 'black and white', 'being a copy',
                         'printed copy', 'a copy of the card', 'is fine'):
            self.assertNotIn(widening, p)

    def test_generic_doubt_on_a_clear_real_card_is_not_a_reason(self):
        p = _ic38()
        self.assertIn("generic doubt with no concrete sign (for example 'it cannot be verified' or 'it may not be "
                      "authentic') on a clear photo or scan of a real card is not a reason for 'suspect'", p)
        for sign in ('edited values', 'mismatched fonts or layout inside one field',
                     'a pasted or overlaid photo or block', 'a home-made imitation of the card'):
            self.assertIn(sign, p)
        self.assertIn(ai_model.DEFECT_CODE_PROMPT, ic._IC_GENUINENESS_PROMPT_38)


class TestTheSupportingDocPrompt38(SimpleTestCase):
    OFFICIAL = "a copy downloaded, printed or captured from the issuer's own system is an official copy"
    WET_STAMP = 'without a wet stamp or signature is not a sign of fabrication'

    def test_genuine_stays_clearly_and_unclear_is_suspect_unreadable(self):
        for doc_type in ('str', 'birth_certificate', 'epf'):
            p = _doc38(doc_type)
            with self.subTest(doc_type=doc_type):
                self.assertIn("'genuine' (clearly a real official document of the expected type)", p)
                self.assertIn("if the image is too unclear, blurred or low-resolution to judge, the verdict is "
                              "'suspect' with defect_code 'unreadable'", p)
                self.assertIn("generic doubt with no concrete sign", p)
                self.assertIn("is not a reason for 'suspect'", p)
                self.assertIn("'wrong_type' (a different document than expected)", p)
                self.assertNotIn('not an official copy', p)          # the old wording that read e-statements fake

    def test_the_official_copy_rule_is_for_str_and_epf_only(self):
        for doc_type in ('str', 'epf'):
            p = _doc38(doc_type)
            with self.subTest(doc_type=doc_type):
                for phrase in ('this document is issued from an official portal', self.OFFICIAL, 'an e-statement',
                               'a portal printout', 'a downloaded pdf',
                               "a screenshot of the issuer's official app or portal", self.WET_STAMP,
                               'a typed or hand-written imitation is still not official'):
                    self.assertIn(phrase, p)
        bc = _doc38('birth_certificate')
        for phrase in (self.OFFICIAL, self.WET_STAMP, 'e-statement', 'portal printout', 'official portal'):
            self.assertNotIn(phrase, bc)
        # the birth certificate keeps its old text (an official seal; a printed copy is not official)
        self.assertIn(_norm(OLD_SS_OTHER), bc)
        self.assertIn('and an official seal', bc)

    def test_the_str_type_rule(self):
        p = _doc38('str')
        self.assertIn("for str: a mystr app or portal page that shows the person's str status (a semakan status "
                      "page or a dashboard page) is the expected type, and so is a kementerian kewangan str letter",
                      p)
        self.assertIn("a page of a different aid scheme (for example sara or mykasih) is not str: that is "
                      "'wrong_type'", p)
        self.assertNotIn('another status page', p)
        for other in ('birth_certificate', 'epf'):
            self.assertNotIn('mystr', _doc38(other))
            self.assertNotIn('salinan', _doc38(other))

    def test_a_bank_document_is_not_str_proof_round_3_should_fix(self):
        """Owner rule 22 Jul 2026: a bank receipt is not STR proof. 3.8 STR only."""
        self.assertIn("a document issued by a bank (a bank statement, a bank app's payment or transfer screenshot, "
                      "or a bank receipt) is not str proof: that is 'wrong_type'.", _doc38('str'))
        for other in ('birth_certificate', 'epf'):
            with self.subTest(doc_type=other):
                self.assertNotIn('bank', _doc38(other))
        for doc_type in OLD_DESC:                       # the default path has no bank wording
            with self.subTest(default=doc_type):
                self.assertNotIn('bank', _norm(supporting_doc.genuineness_prompt(doc_type)))

    def test_an_str_document_that_mentions_a_bank_account_is_still_str_r4(self):
        """The bank exclusion must not turn a real MySTR page or STR letter that names a bank account into
        wrong_type. The sentence is on the 3.8 STR prompt only."""
        still = ('a mystr page or kementerian kewangan str letter that mentions a bank account is still str.')
        self.assertIn(still, _doc38('str'))
        for other in ('birth_certificate', 'epf'):
            with self.subTest(doc_type=other):
                self.assertNotIn(still, _doc38(other))
        for doc_type in OLD_DESC:
            with self.subTest(default=doc_type):
                self.assertNotIn(still, _norm(supporting_doc.genuineness_prompt(doc_type)))

    def test_the_wrong_form_example_is_gone_on_38_only_round_3_should_fix(self):
        """A SALINAN is a copy of the application FORM and IS STR, so the 3.8 type question must not offer
        'the wrong form' as an example of a different document. The default path keeps it exactly."""
        for doc_type in ('str', 'epf', 'birth_certificate'):
            with self.subTest(doc_type=doc_type):
                p38 = supporting_doc.genuineness_prompt(doc_type, on38=True)
                self.assertNotIn('the wrong form', p38)
                self.assertNotIn('wrong form', _norm(p38))
                self.assertIn("(e.g. an identity card / MyKad, a payslip, or a letter about a different matter)", p38)
                self.assertNotIn("a different agency's letter", p38)
                old = supporting_doc.genuineness_prompt(doc_type)
                self.assertIn('document (e.g. an identity card / MyKad, a payslip, the wrong form)? doc_seen', old)
                self.assertEqual(old, _old_doc_prompt(doc_type))

    def test_a_salinan_is_still_an_str_document_round_3(self):
        """Owner rule 25 Nov 2026: a real SALINAN shows no approval, but it is STR - never wrong_type (not_str),
        never suspect for lacking approval. Approval is the STATUS field's job."""
        p = _doc38('str')
        self.assertIn("an str application copy (salinan, a copy of the application form), or a mystr page that shows "
                      "only the applicant's details (maklumat pemohon: name, ic, age, address and the like) with no "
                      "status line, is still an str document of the expected type: it is not 'wrong_type', and "
                      "showing no status or approval is not a reason for 'suspect'. judge only whether it is "
                      "genuine; approval is checked elsewhere, not here.", p)
        self.assertNotIn('maklumat pemohon', _norm(supporting_doc.genuineness_prompt('str')))   # 3.8 path only
        for old in ('is not a status page', 'does not show approval'):     # the round-2 sentence is gone
            self.assertNotIn(old, p)
        # SARA / MyKasih are still wrong_type, and the named pages are still the expected type
        self.assertIn("(for example sara or mykasih) is not str: that is 'wrong_type'", p)
        self.assertIn('a semakan status page or a dashboard page) is the expected type', p)
        # 3.8 path only: the default STR prompt is the f14b3835a one, with no SALINAN wording
        self.assertEqual(supporting_doc.genuineness_prompt('str'), _old_doc_prompt('str'))
        self.assertNotIn('salinan', _norm(supporting_doc.genuineness_prompt('str')))

    def test_generic_doubt_is_narrowed_to_a_clearly_real_document_round_3(self):
        for doc_type in ('str', 'birth_certificate', 'epf'):
            with self.subTest(doc_type=doc_type):
                self.assertIn("generic doubt with no concrete sign (for example 'it cannot be verified' or 'it may "
                              "not be authentic') on a clear image of what is clearly a real document of the "
                              "expected type is not a reason for 'suspect'", _doc38(doc_type))
                self.assertNotIn("on a clear image is not a reason", _doc38(doc_type))

    def test_the_defect_code_is_asked_on_38_only(self):
        for doc_type in ('str', 'birth_certificate', 'epf'):
            self.assertIn(ai_model.DEFECT_CODE_PROMPT, supporting_doc.genuineness_prompt(doc_type, on38=True))
            self.assertNotIn('defect_code', supporting_doc.genuineness_prompt(doc_type))
        self.assertNotIn('defect_code', ic._IC_GENUINENESS_PROMPT)
        self.assertEqual(supporting_doc.genuineness_prompt('payslip', on38=True), '')
        self.assertEqual(supporting_doc.genuineness_prompt('payslip'), '')


class TestTheDefectCodeIsCarried(SimpleTestCase):
    """On the 3.8 path: stored beside `reason`; a missing, null or unknown code reads 'unspecified'; never moves
    the status. On the default path: never stored."""

    def test_a_listed_code_is_stored_on_38_and_never_on_the_default_path(self):
        r, _m = _doc({**DOC_ANSWER, 'verdict': 'suspect', 'defect_code': 'Edited_Values '}, model=M38)
        self.assertEqual((r['status'], r['defect_code'], r['reason']), ('suspect', 'edited_values', 'ok'))
        r, _m = _ic({**IC_ANSWER, 'verdict': 'suspect', 'defect_code': 'pasted_or_overlaid'}, model=M38)
        self.assertEqual((r['status'], r['defect_code']), ('suspect', 'pasted_or_overlaid'))
        r, _m = _doc({**DOC_ANSWER, 'verdict': 'suspect', 'defect_code': 'edited_values'})
        self.assertEqual(r['status'], 'suspect')
        self.assertNotIn('defect_code', r)
        r, _m = _ic({**IC_ANSWER, 'verdict': 'suspect', 'defect_code': 'edited_values'})
        self.assertNotIn('defect_code', r)

    def test_missing_null_or_outside_the_list_reads_unspecified_and_the_verdict_stands(self):
        for bad in ({}, {'defect_code': None}, {'defect_code': 'a name or free text'}, {'defect_code': 3}):
            with self.subTest(bad=bad):
                r, _m = _doc({**DOC_ANSWER, 'verdict': 'suspect', **bad}, model=M38)
                self.assertEqual((r['status'], r['defect_code']), ('suspect', 'unspecified'))
                r, _m = _ic({**IC_ANSWER, **bad}, model=M38)
                self.assertEqual((r['status'], r['defect_code']), ('genuine', 'unspecified'))

    def test_the_code_never_moves_the_status(self):
        for code in ai_model.DEFECT_CODES:
            with self.subTest(code=code):
                self.assertEqual(_doc({**DOC_ANSWER, 'defect_code': code}, model=M38)[0]['status'], 'genuine')
                self.assertEqual(_ic({**IC_ANSWER, 'verdict': 'suspect', 'defect_code': code},
                                     model=M38)[0]['status'], 'suspect')

    def test_a_wrong_type_answer_for_str_still_gives_not_str(self):
        for model in (None, M38):
            with self.subTest(model=model):
                r, _m = _doc({**DOC_ANSWER, 'is_expected_type': False, 'verdict': 'wrong_type',
                              'defect_code': 'wrong_document'}, model=model)
                self.assertEqual(r['status'], 'not_str')

    def test_no_signal_stays_no_signal(self):
        # an AI failure is still {} (never a penalty), on both paths
        for model in (None, M38):
            with self.subTest(model=model):
                self.assertEqual(_doc({'_error': 'CASCADE_FAILED: x'}, model=model)[0], {})
                self.assertEqual(_ic({'_error': 'CASCADE_FAILED: x'}, model=model)[0], {})

    def test_not_official_copy_is_listed_asked_and_read_round_3(self):
        self.assertIn('not_official_copy', ai_model.DEFECT_CODES)
        self.assertIn('not_official_copy', ai_model.DEFECT_CODE_SCHEMA['enum'])
        self.assertIn("'not_official_copy' (the right type, but not official under the rule above)",
                      ai_model.DEFECT_CODE_PROMPT)
        for doc_type in ('str', 'epf'):
            self.assertIn('not_official_copy', supporting_doc.genuineness_prompt(doc_type, on38=True))
            self.assertNotIn('not_official_copy', supporting_doc.genuineness_prompt(doc_type))   # default path
        self.assertEqual(ai_model.defect_code({'defect_code': ' Not_Official_Copy '}), 'not_official_copy')
        r, _m = _doc({**DOC_ANSWER, 'verdict': 'suspect', 'is_official': False, 'defect_code': 'not_official_copy'},
                     'epf', model=M38)
        self.assertEqual((r['status'], r['defect_code']), ('suspect', 'not_official_copy'))

    def test_the_stored_str_read_does_not_carry_it_round_3(self):
        """Item 4, the safer option: the STR read's stored shape (`_assessed_auth`) keeps no defect_code, so it
        cannot reach any payload through the STR path."""
        from apps.scholarship.vision.authenticity import _assessed_auth
        auth = {'status': 'suspect', 'reason': 'r', 'doc_seen': 'STR', 'model_version': '1.2.0',
                'defect_code': 'edited_values'}
        self.assertNotIn('defect_code', _assessed_auth(auth, 'suspect'))

    def test_the_reader(self):
        self.assertEqual(ai_model.defect_code({'defect_code': ' NONE '}), 'none')
        for bad in (None, 'x', [], {'defect_code': ['none']}, {'defect_code': 'unspecified'}):
            self.assertEqual(ai_model.defect_code(bad), ai_model.DEFECT_UNSPECIFIED)
        self.assertNotIn(ai_model.DEFECT_UNSPECIFIED, ai_model.DEFECT_CODES)


class TestTheDefectCodeIsNeverServed(SimpleTestCase):
    """SHOULD-FIX: `authenticity.defect_code` names the sign that read as a fake, so it reaches no page: neither
    the student's payload nor the officer's. The stored read keeps it."""

    def _served(self, serializer_cls, doc):
        from rest_framework import serializers as drf
        with patch.object(drf.ModelSerializer, 'to_representation',
                          lambda self, inst: {'id': 1, 'vision_fields': inst.vision_fields}), \
                patch('apps.scholarship.serializers.documents._served_chips', return_value=([], None)):
            return serializer_cls().to_representation(doc)

    def test_student_and_officer_payloads_drop_it(self):
        from apps.scholarship.models import ApplicantDocument
        from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
        from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
        auth = {'status': 'suspect', 'reason': 'r', 'markers': {}, 'defect_code': 'edited_values',
                'model_version': ic.MODEL_VERSION}
        for cls in (ApplicantDocumentSerializer, AdminApplicantDocumentSerializer):
            for doc_type in ('ic', 'str'):
                with self.subTest(serializer=cls.__name__, doc_type=doc_type):
                    doc = ApplicantDocument(doc_type=doc_type, vision_fields={'capture': 'ai', 'authenticity': auth})
                    data = self._served(cls, doc)
                    self.assertNotIn('defect_code', data['vision_fields']['authenticity'])
                    # TD-923: the student's copy also loses the reason; the officer's keeps it
                    gone = {'defect_code'} | ({'reason'} if cls is ApplicantDocumentSerializer else set())
                    self.assertEqual(data['vision_fields']['authenticity'],
                                     {k: v for k, v in auth.items() if k not in gone})
                    self.assertNotIn('defect_code', repr(data))
                    self.assertEqual(doc.vision_fields['authenticity']['defect_code'], 'edited_values')   # kept

    def test_a_read_without_it_is_served_as_is(self):
        from apps.scholarship.models import ApplicantDocument
        from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
        from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
        vf = {'student_verdict': 'ok', 'authenticity': {'status': 'genuine'}}    # TD-923: no raw key to strip
        doc = ApplicantDocument(doc_type='ic', vision_fields=vf)
        self.assertIs(self._served(ApplicantDocumentSerializer, doc)['vision_fields'], vf)
        old = {'capture': 'ai', 'authenticity': {'status': 'genuine', 'reason': 'r'}}    # the officer: as before
        self.assertIs(self._served(AdminApplicantDocumentSerializer,
                                   ApplicantDocument(doc_type='ic', vision_fields=old))['vision_fields'], old)
