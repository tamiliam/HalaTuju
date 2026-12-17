"""TD-1457 Part 1 (salary_doc 1.7.0, narrowed in 1.8.0 by review round 1): a parent's income SELF-declaration in
the payslip slot names the STUDENT in its body, while the parent signs it and writes only an IC under the
signature. The reader takes the SIGNER as "name" / "nric" on a self-declaration only (the earner signs about their
own income, first person); a LETTER in which someone else confirms the earner's income (employer / HR, ketua
kampung / penghulu, a department, an EA form) is still read as the earner, never the signing official. The
signing date ("Tarikh") is read as "signed_date" and served as the point 'signedDate', but no chip, band or
freshness rule reads it (the document-age rule waits for the owner). A SELF-declaration (scored as a declaration,
with a signing date) that shows neither a name nor an IC holds the Action-Centre task (narrowed in review round 3:
any other nameless payslip or EPF read closes it, as on main). A normal payslip is read and chipped as before.

These are prompt-wording and rule tests: they cannot prove what Gemini answers (that needs a paid read, which
was not run). Every value here is invented (no real name, IC number or document text)."""
import datetime
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import doc_chips_income as V
from apps.scholarship import doc_chips_student as S
from apps.scholarship import resolution_doc_match as R
from apps.scholarship.genuineness import declaration_doc
from apps.scholarship.income_engine import freshness
from apps.scholarship.income_engine import identity_checks as ic
from apps.scholarship.model_table import MODELS
from apps.scholarship.vision import gemini_read, schemas

TODAY = datetime.date(2026, 12, 15)
NRIC = '700101-14-5000'          # invented (an agreed fake birth date, TD-843)
HINT = schemas.SALARY_SLIP_HINT

#: The first-person words that make a form a SELF-declaration (the signer rule). Each is also a
#: `declaration_doc.DECLARATION_MARKERS` phrase, so such a form is scored as a declaration too.
SELF_DECLARATION_WORDS = ('Saya ... mengaku', 'dengan ini mengaku', 'dengan ini mengisytiharkan', 'I hereby declare')

#: The letters in which SOMEONE ELSE confirms the earner's income: still read as the earner (review round 1).
THIRD_PARTY_LETTERS = ('employer or HR "Surat Pengesahan Gaji"',
                       'ketua kampung or penghulu "Surat Pengesahan Pendapatan"',
                       'government department "Borang Pengesahan Pendapatan" signed by an officer',
                       'an EA form')


def _today():
    return mock.patch('apps.scholarship.doc_chips._slip_today', return_value=TODAY)


class TheReaderTests(SimpleTestCase):
    def test_the_slot_reads_its_named_constants(self):
        self.assertIs(schemas._FIELD_SCHEMAS['salary_slip'], schemas.SALARY_SLIP_SCHEMA)
        self.assertIs(schemas._DOC_HINTS['salary_slip'], schemas.SALARY_SLIP_HINT)

    def test_the_schema_has_the_signing_date_and_gemini_takes_it(self):
        props = schemas.SALARY_SLIP_SCHEMA['properties']
        self.assertEqual(props['signed_date'], {'type': 'string'})
        for key in ('name', 'nric', 'employer', 'currency', 'gross_income', 'net_income', 'gross_income_ytd',
                    'period', 'warnings'):
            self.assertIn(key, props)
        self.assertEqual(schemas.gemini_schema_problems(schemas.SALARY_SLIP_SCHEMA), [])

    def test_a_self_declaration_reads_as_its_signer(self):
        for words in ('SELF-DECLARATION', 'the EARNER (the parent) signs', 'THEIR OWN income',
                      'Judge by WHO declares, not by the title', 'the person who SIGNS',
                      'NEVER the person the form is about', 'IC number written under the signature',
                      'leave "name" EMPTY', 'never a witness or Pesuruhjaya Sumpah', '"signed_date"', 'Tarikh'):
            self.assertIn(words, HINT)
        for words in SELF_DECLARATION_WORDS:
            self.assertIn(words, HINT)

    def test_a_letter_about_the_parent_still_reads_as_the_parent(self):
        self.assertIn('A LETTER or CERTIFICATE in which SOMEONE ELSE confirms the earner\'s income keeps the '
                      'payslip rule: "name" and "nric" = the person the letter is ABOUT (the earner), NEVER the '
                      'official who signs or stamps it.', HINT)
        for letter in THIRD_PARTY_LETTERS:
            self.assertIn(letter, HINT)

    def test_an_officials_first_person_letter_and_a_countersigner_are_not_the_signer(self):
        # Review round 3 (phase C): "Saya ... mengesahkan" from an official is a confirmation letter, and a
        # countersigning official (a ketua kampung) is never taken as the declaration's signer.
        self.assertIn('A first-person letter written BY an official ("Saya ... mengesahkan" from a ketua kampung, '
                      'penghulu, employer or officer) is such a confirmation letter, NOT a self-declaration.', HINT)
        self.assertIn('A COUNTERSIGNING official (for example a ketua kampung) is like the witness: never take their '
                      'name or IC as the signer\'s.', HINT)

    def test_the_signer_rule_is_not_triggered_by_a_confirmation_title(self):
        # Review round 1: 1.7.0 named "PENGESAHAN" / "confirmation form" / "statement of income" as declarations.
        for wide in ('PENGESAHAN / confirmation form', 'a statement of income', 'Borang Akuan Pengesahan'):
            self.assertNotIn(wide, HINT)

    def test_the_self_declaration_words_are_declaration_markers_too(self):
        # One meaning for "a self-declaration": the reader's first-person words also score it as a declaration.
        for words in SELF_DECLARATION_WORDS:
            self.assertTrue(declaration_doc.is_declaration_text(words.replace(' ... ', ' ')), words)
        # The confirmation-letter titles are markers too, for the genuineness question only (is it a
        # payslip?): scored as a declaration, unchanged; who the holder is is the prompt's question.
        self.assertTrue(declaration_doc.is_declaration_text('SURAT PENGESAHAN PENDAPATAN'))

    def test_a_normal_payslip_is_still_the_employee(self):
        self.assertIn('"name" = the EMPLOYEE\'s / recipient\'s full name', HINT)
        self.assertIn('"period" = the pay month/year', HINT)
        self.assertIn('leave "signed_date" empty', HINT)

    def test_the_prompt_template_moved_word_for_word(self):
        voice = gemini_read._WARNING_VOICE
        self.assertEqual(gemini_read.field_read_prompt('salary slip', '<H>'),
                         'This is an image of a Malaysian salary slip. Read it carefully and extract the listed '
                         'fields exactly as printed. If a field is missing or unclear, leave it empty and add a short '
                         f'note to "warnings". Do NOT invent values.{voice}<H>')
        self.assertEqual(gemini_read.field_read_prompt('epf', '<H>', 'TEXT ' * 2000),
                         'Here is the OCR text from a Malaysian epf. Extract the listed fields exactly as printed. If '
                         'a field is missing or unclear, leave it empty and add a short note to "warnings". Do NOT '
                         f'invent values.{voice}<H>\n\nOCR TEXT:\n' + ('TEXT ' * 2000)[:6000])

    def test_the_salary_model_pins_its_prompt_and_its_clean_up(self):
        pins = MODELS['salary_doc']['pins']
        for path, name in (('vision/schemas.py', 'SALARY_SLIP_SCHEMA'), ('vision/schemas.py', 'SALARY_SLIP_HINT'),
                           ('vision/warning_topics.py', 'PROMPT_LINE'), ('vision/warning_topics.py', 'keep_aligned'),
                           ('vision/gemini_read.py', '_WARNING_VOICE'),
                           ('vision/gemini_read.py', 'field_read_prompt'),
                           ('vision/sanitize.py', '_sanitize_extracted_fields'),
                           ('vision/sanitize.py', '_drop_expected_warnings'),
                           ('vision/sanitize.py', 'drop_expected_warnings_aligned')):
            self.assertIn((f'apps/scholarship/{path}', name), pins)


def _slip_doc(**fields):
    return SimpleNamespace(doc_type='salary_slip', application=object(), vision_fields={'fields': fields})


def _check(doc):
    with mock.patch.object(ic, '_proof_member', return_value='father'), \
            mock.patch.object(ic, '_member_ic_doc', return_value=None), \
            mock.patch.object(ic, 'chain_verified_earner', return_value=False), \
            mock.patch('apps.scholarship.income_declaration.approval_missing', return_value=[]):
        return ic.student_income_proof_check(doc)


class TheIdentityCheckTests(SimpleTestCase):
    def test_the_signing_date_is_a_point(self):
        got = _check(_slip_doc(nric=NRIC, gross_income='RM900', signed_date='12/11/2026'))
        self.assertEqual(got['points'], [{'key': 'amount', 'value': 'RM900'},
                                         {'key': 'signedDate', 'value': '12/11/2026'}])
        self.assertEqual(got['name'], '')

    def test_a_normal_payslip_serves_what_it_did(self):
        got = _check(_slip_doc(name='SAMPLE EARNER', gross_income='RM2,000', period='Nov 2026'))
        self.assertEqual(got['points'], [{'key': 'amount', 'value': 'RM2,000'},
                                         {'key': 'period', 'value': 'Nov 2026'}])


def _slip(points, **check):
    c = {'name_status': 'no_ref', 'nric': NRIC, 'nric_status': 'match', 'points': points}
    c.update(check)
    return {'doc_type': 'salary_slip', 'income_proof_check': c}


class TheSigningDateIsNotUsedTests(SimpleTestCase):
    """Review round 1: a self-written Tarikh must not date the paper. No chip, band or freshness reads it."""

    def test_the_card_points_date_chip_ignores_the_signing_date(self):
        with _today():
            rows = V.v11_income_proof_rows(_slip([{'key': 'signedDate', 'value': '12/11/2026'}]))
        self.assertEqual(rows[-1], ('date', 'partial', 'unknown', False))

    def test_a_printed_period_still_dates_it(self):
        points = [{'key': 'period', 'value': 'May 2025'}, {'key': 'signedDate', 'value': '12/11/2026'}]
        with _today():
            self.assertEqual(V.v11_income_proof_rows(_slip(points))[-1], ('date', 'not', 'stale', False))

    def test_a_normal_payslip_is_unchanged(self):
        with _today():
            self.assertEqual(V.v11_income_proof_rows(_slip([{'key': 'period', 'value': 'Nov 2026'}]))[-1],
                             ('date', 'verified', 'current', False))
            self.assertEqual(V.v11_income_proof_rows(_slip([]))[-1], ('date', 'partial', 'unknown', False))

    def test_the_epf_statement_never_reads_a_signing_date(self):
        doc = {'doc_type': 'epf', 'income_proof_check': {
            'name_status': 'match', 'nric': NRIC, 'nric_status': 'match',
            'points': [{'key': 'signedDate', 'value': '12/11/2026'}]}}
        with _today():
            self.assertEqual(V.v11_income_proof_rows(doc)[-1], ('date', 'partial', 'unknown', False))

    def test_the_student_screen_shows_no_signing_date_chip(self):
        doc = _slip([{'key': 'amount', 'value': 'RM900'}, {'key': 'signedDate', 'value': '12/11/2026'}])
        with _today():
            chips = S.chips_for(doc)
        keys = [chip['key'] for chip in chips]
        self.assertNotIn('signedDate', keys)
        self.assertIn('amount', keys)
        self.assertEqual([chip['status'] for chip in chips if chip['key'] == 'date'], ['partial'])

    def test_freshness_reads_the_pay_period_only(self):
        self.assertIsNone(freshness._salary_period_age_months({'signed_date': '12/11/2026'}, TODAY))


SIGNED = '12/11/2026'


def _task(dt='salary_slip', seen='declaration', **fields):
    """The Action-Centre check on a read file, through the real identity check (``_check``'s patches)."""
    vf = {'fields': fields, 'student_verdict': 'ok'}
    if seen:
        vf['authenticity'] = {'doc_seen': seen}
    doc = SimpleNamespace(doc_type=dt, application=object(), vision_fields=vf)
    with mock.patch.object(ic, '_proof_member', return_value='father'), \
            mock.patch.object(ic, '_member_ic_doc', return_value=None), \
            mock.patch.object(ic, 'chain_verified_earner', return_value=False), \
            mock.patch('apps.scholarship.income_declaration.approval_missing', return_value=[]):
        return R._income_proof(doc, dt)


class TheTaskHoldTests(SimpleTestCase):
    """Review round 3: only a nameless SELF-declaration holds the task (payslip slot, scored as a declaration,
    a signing date read, no name and no IC). Every other nameless read closes it, as on main."""

    def test_a_nameless_self_declaration_holds_the_task(self):
        self.assertEqual(_task(gross_income='RM900', signed_date=SIGNED), 'unreadable')
        self.assertEqual(_task(name='  ', nric=' ', signed_date=SIGNED), 'unreadable')

    def test_a_self_declaration_with_an_ic_or_a_name_closes_it(self):
        self.assertIsNone(_task(nric=NRIC, signed_date=SIGNED))          # the signer's IC under the signature
        self.assertIsNone(_task(name='SAMPLE EARNER', signed_date=SIGNED))

    def test_a_nameless_payslip_is_as_on_main(self):
        self.assertIsNone(_task(seen='', gross_income='RM2,000', period='Nov 2026'))
        self.assertIsNone(_task(seen='payslip', gross_income='RM2,000'))
        self.assertIsNone(_task(seen='informal', gross_income='RM900'))

    def test_a_nameless_epf_or_kwsp_read_is_as_on_main(self):
        self.assertIsNone(_task('epf', seen='', avg_monthly_contribution='RM110.00', statement_date='31/10/2026'))
        self.assertIsNone(_task('epf', seen='', latest_balance='RM5,000.00'))      # a KWSP app screenshot
        # Even a stray signing date and a declaration score never hold an EPF read: payslip slot only.
        self.assertIsNone(_task('epf', seen='declaration', signed_date=SIGNED))

    def test_a_nameless_declaration_without_a_signing_date_is_as_on_main(self):
        self.assertIsNone(_task(gross_income='RM900'))

    def test_a_signing_date_on_a_non_declaration_is_as_on_main(self):
        self.assertIsNone(_task(seen='payslip', signed_date=SIGNED))
        self.assertIsNone(_task(seen='', signed_date=SIGNED))

    def test_no_income_context_is_unchanged(self):
        doc = SimpleNamespace(doc_type='salary_slip', vision_fields={'student_verdict': 'ok'})
        with mock.patch('apps.scholarship.income_engine.student_income_proof_check', return_value=None):
            self.assertIsNone(R._income_proof(doc, 'salary_slip'))

    def test_an_unread_file_still_waits(self):
        doc = SimpleNamespace(doc_type='salary_slip', vision_fields={'student_verdict': ''})
        with mock.patch('apps.scholarship.income_engine.student_income_proof_check', return_value=None):
            self.assertEqual(R._income_proof(doc, 'salary_slip'), 'pending')


#: Review round 3 phase B: the held declaration's own coach code (never the "blurry, re-upload" words).
CODE = 'declaration_signer_missing'


def _decl(dt='salary_slip', seen='declaration', sv='ok', **fields):
    vf = {'fields': fields, 'student_verdict': sv}
    if seen:
        vf['authenticity'] = {'doc_seen': seen}
    return SimpleNamespace(doc_type=dt, application=SimpleNamespace(income_route='salary', income_earner=''),
                           household_member='father', vision_fields=vf)


def _identity_patches(ic_present=True):
    """The real identity check reads the proof's own fields; its member and the earner's IC are patched."""
    from contextlib import ExitStack
    from apps.scholarship import income_engine
    stack = ExitStack()
    for target in (ic, income_engine):
        stack.enter_context(mock.patch.object(target, '_proof_member', return_value='father'))
    stack.enter_context(mock.patch.object(ic, '_member_ic_doc', return_value=None))
    stack.enter_context(mock.patch.object(income_engine, '_member_ic_doc',
                                          return_value=object() if ic_present else None))
    stack.enter_context(mock.patch.object(ic, 'chain_verified_earner', return_value=False))
    stack.enter_context(mock.patch('apps.scholarship.income_declaration.approval_missing', return_value=[]))
    return stack


HELD = dict(gross_income='RM900', signed_date=SIGNED)
NAMELESS_PAYSLIP = dict(gross_income='RM2,000', period='Nov 2026')


class TheHeldDeclarationSaysWhyTests(SimpleTestCase):
    """Phase B: the held nameless self-declaration asks for the signer's name or IC; nothing else changes."""

    def test_the_check_names_only_the_held_declaration(self):
        with _identity_patches():
            self.assertTrue(R.declaration_signer_missing(_decl(**HELD)))
            self.assertFalse(R.declaration_signer_missing(_decl(seen='', **NAMELESS_PAYSLIP)))
            self.assertFalse(R.declaration_signer_missing(_decl(nric=NRIC, signed_date=SIGNED)))
            self.assertFalse(R.declaration_signer_missing(_decl('epf', **HELD)))
            # A failed read keeps its own words (a clearer copy), and an unread one waits.
            for sv in ('unreadable', 'incomplete', 'wrong_doc', '', 'review_manually'):
                self.assertFalse(R.declaration_signer_missing(_decl(sv=sv, **HELD)), sv)

    def test_the_document_coach_says_it_ahead_of_the_approval_and_ic_nudges(self):
        from apps.scholarship.help_verdict import _help_income_proof
        for ic_present, old in ((True, ''), (False, 'income_ic_needed')):
            with _identity_patches(ic_present), \
                    mock.patch('apps.scholarship.help_verdict.approval_coach', return_value=''):
                self.assertEqual(_help_income_proof(_decl(**HELD)), CODE)
                self.assertEqual(_help_income_proof(_decl(seen='', **NAMELESS_PAYSLIP)), old)

    def test_the_cluster_coach_says_it(self):
        from apps.scholarship.income_engine import advice
        app = SimpleNamespace(income_route='salary')

        def run(doc):
            with _identity_patches(), \
                    mock.patch.object(advice, '_cluster_docs',
                                      side_effect=lambda a, m, dt: [doc] if dt == 'salary_slip' else []), \
                    mock.patch.object(advice, '_member_ic_doc', return_value=SimpleNamespace(vision_run_at=None)), \
                    mock.patch.object(advice, 'student_income_ic_check',
                                      return_value={'name_status': 'match', 'readable': True}), \
                    mock.patch('apps.scholarship.income_engine.freshness.slip_too_old_for_member',
                               return_value=False):
                return advice.income_cluster_advice(app, 'father')
        self.assertEqual(run(_decl(**HELD)), CODE)
        self.assertEqual(run(_decl(seen='', **NAMELESS_PAYSLIP)), '')        # as before: nothing to say

    def test_the_code_has_guidance_a_fix_hint_and_a_vocabulary_entry(self):
        from apps.scholarship import help_engine
        from apps.scholarship.eval.replay import scrub, vocab  # noqa: F401 - registers the vocabulary
        self.assertIn(CODE, help_engine.VERDICT_GUIDANCE)
        hint = help_engine.VERDICT_FIX_HINT[CODE]
        self.assertIn('name or IC number', hint)
        self.assertIn('Never say the paper is blurry', hint)
        self.assertTrue(scrub.is_code(CODE))
