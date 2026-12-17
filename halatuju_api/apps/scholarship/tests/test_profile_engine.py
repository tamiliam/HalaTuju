"""Tests for the AI sponsor-profile prompt builder (S5c rebuild, TD-060).

These exercise the *pure* prompt construction + language resolution — the Gemini
call itself is never made here. The key regression: `_build_prompt` must run
against the CURRENT (profile-canonical) data model without `AttributeError`.
"""
from types import SimpleNamespace
from unittest import mock

from django.test import TestCase

from apps.scholarship.models import ApplicantDocument, FundingNeed, Referee
from apps.scholarship.tests.factories import make_application, make_cohort, make_student
from apps.scholarship.profile_engine import (
    DEFAULT_LANGUAGE, _ABOVE_LINE_EMPHASIS, _BELOW_LINE_AFFIRM, _ASSISTANCE_NATURE,
    _DO_NOT_CLAIM, _build_prompt, _grades_summary, _income_above_line, _income_context,
    _resolve_language, generate_sponsor_profile, refine_sponsor_profile,
)
from apps.scholarship.profile_inputs import _quiz_interests


class TestProfilePrompt(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='c', name='B40', year=2026)
        cls.profile = make_student(
            supabase_user_id='pe-1', nric='030303-14-1234', name='Priya', school='SMK Taman',
            exam_type='SPM',
            # Realistic keys across groups, incl. a vernacular-language subject (b_tamil)
            # that must NOT surface by name (ethnicity) and must never leak as a raw key.
            grades={'bm': 'A+', 'eng': 'A', 'math': 'A+', 'addmath': 'A', 'phy': 'A',
                    'chem': 'A-', 'bio': 'A', 'hist': 'A', 'moral': 'A', 'b_tamil': 'A+'},
            household_income=1800, household_size=6, receives_str=True, receives_jkm=False,
            student_signals={
                'field_interest': {'field_business': 3, 'field_digital': 2},
                'work_preference_signals': {'problem_solving': 3, 'hands_on': 1},
            },
        )
        cls.app = make_application(
            'shortlisted', cohort=cls.cohort, student=cls.profile, locale='ms',
            aspirations='Saya mahu menjadi akauntan',  # Malay narrative
            plans='Belajar rajin setiap hari',
            family_context='என் தந்தை ஒரு லாரி ஓட்டுநர்',  # Tamil narrative
            daily_life='I help at my family stall after school',  # English narrative
            first_in_family=True, parents_occupation='Lorry driver', siblings_studying_count=2,
            field_of_study='Accounting', pathways_considered=['matriculation', 'stpm'],
            # Every other thing the student told us — must all reach the draft prompt.
            justification='Pendapatan keluarga tidak mencukupi untuk yuran',  # why assistance is needed
            fears='Saya takut tidak mampu membayar pengangkutan',  # worries
            anything_else='I volunteer teaching younger kids on weekends',  # anything else
            top_choices=[{'rank': 1, 'course_name': 'Ijazah Perakaunan', 'institution': 'UiTM'}],
            other_scholarships=['jpa'], other_scholarships_text='Yayasan Khazanah',
            help_university='yes', help_scholarship='yes',
            uncertainty_reasons=['financial'], uncertainty_note='Masih menunggu keputusan rayuan UPU',
        )
        FundingNeed.objects.create(
            application=cls.app, categories=['living', 'transport'],
            funding_note='Saya akan cuba PTPTN juga', programme_months=12,
        )
        Referee.objects.create(application=cls.app, name='Cikgu Devi', role='teacher')

    def test_build_prompt_runs_on_current_model(self):
        """TD-060 regression: no AttributeError against the profile-canonical model."""
        prompt = _build_prompt(self.app)
        self.assertIsInstance(prompt, str)
        self.assertGreater(len(prompt), 200)

    def test_prompt_includes_current_fields(self):
        prompt = _build_prompt(self.app)
        self.assertIn('SMK Taman', prompt)       # school is allowed under the redaction policy
        self.assertIn('SPM', prompt)
        self.assertIn('Merit score', prompt)     # merit is now fed
        self.assertIn('1800', prompt)            # household income from the profile
        self.assertIn('Accounting', prompt)      # pathway from field_of_study
        self.assertIn('living, transport', prompt)  # funding categories, not a total

    def test_prompt_redacts_pii_and_is_narrative(self):
        prompt = _build_prompt(self.app)
        # Single PII-redaction policy: refer to the student by alias, never the name.
        self.assertNotIn('Priya', prompt)            # the name must NOT be in the prompt
        self.assertIn('alias', prompt.lower())
        self.assertIn('NEVER include', prompt)       # the redaction instruction
        # Narrative style, not the old headed sections.
        self.assertIn('three short paragraphs', prompt)
        self.assertNotIn('## Background', prompt)

    def test_prompt_carries_the_three_sponsor_areas(self):
        """S5: the draft prompt must instruct the model to cover the sponsor's three
        'need to know' areas, woven into the prose (no headings)."""
        prompt = _build_prompt(self.app)
        for token in ('WHAT A SPONSOR NEEDS TO KNOW', 'FINANCIAL NEED',
                      'ACADEMIC COMMITMENT & RESILIENCE', 'PATHWAY & ENROLMENT CONFIDENCE'):
            self.assertIn(token, prompt)
        # still narrative, not a headed/listed layout
        self.assertIn('NO headings and NO lists', prompt)

    def test_prompt_feeds_reporting_date(self):
        """S5.2: the offer's reporting date is fed into the pathway block so it can appear
        in the enrolment-confidence part of the profile."""
        import datetime
        self.app.reporting_date = datetime.date(2026, 5, 13)
        self.app.save(update_fields=['reporting_date'])
        prompt = _build_prompt(self.app)
        self.assertIn('Reporting / enrolment date', prompt)
        self.assertIn('13 May 2026', prompt)

    def test_prompt_reporting_date_blank_when_unset(self):
        self.app.reporting_date = None
        self.app.save(update_fields=['reporting_date'])
        prompt = _build_prompt(self.app)
        self.assertIn('Reporting / enrolment date', prompt)   # the line is present
        self.assertNotIn('13 May 2026', prompt)               # value renders as not-provided

    def test_prompt_is_evergreen_and_time_aware(self):
        """Owner 2026-07-21: the prompt gives the model a sense of NOW and requires date-proof
        phrasing so a profile doesn't age between reads (Gemini read mid-2026 as the future)."""
        from apps.scholarship.profile_engine import _today_str
        prompt = _build_prompt(self.app)
        self.assertIn('TIME & DATES', prompt)                 # the evergreen rule
        self.assertIn('does NOT age', prompt)
        self.assertIn("Today's date is", prompt)              # a sense of now
        self.assertIn(_today_str(), prompt)                   # …the actual current date

    def test_style_forbids_amount_and_advocacy(self):
        """S5.2: the shared style bans stating a monetary amount (shown separately) and
        any advocacy language — the sponsor skims many profiles."""
        prompt = _build_prompt(self.app)
        self.assertIn('Do NOT state any monetary amount', prompt)
        self.assertIn('Do NOT advocate', prompt)

    def test_prompt_includes_answered_queries(self):
        # An OLD answered item: utility_holder_unknown is no longer raised (TD-1458), but an answer
        # a student already gave still feeds the profile.
        from apps.scholarship.models import ResolutionItem
        ResolutionItem.objects.create(
            application=self.app, source='check2', code='utility_holder_unknown',
            fact='income', kind='clarify', status='resolved',
            resolution_text="The bill is in my brother's name.")
        prompt = _build_prompt(self.app)
        self.assertIn("The bill is in my brother's name.", prompt)

    def test_prompt_includes_story_narrative(self):
        prompt = _build_prompt(self.app)
        self.assertIn('Saya mahu menjadi akauntan', prompt)   # Malay aspirations
        self.assertIn('என் தந்தை ஒரு லாரி ஓட்டுநர்', prompt)  # Tamil family context
        self.assertIn('Lorry driver', prompt)

    def test_prompt_distils_all_student_inputs(self):
        """Nothing the student filled in should be silently dropped from the draft prompt."""
        prompt = _build_prompt(self.app)
        # Free-text the student wrote (verbatim, any language)
        self.assertIn('Pendapatan keluarga tidak mencukupi', prompt)   # justification
        self.assertIn('Saya takut tidak mampu', prompt)                # fears
        self.assertIn('I volunteer teaching younger kids', prompt)     # anything_else
        self.assertIn('Masih menunggu keputusan rayuan', prompt)       # uncertainty_note
        # Structured plans/support the student gave us
        self.assertIn('Ijazah Perakaunan', prompt)                     # top choice course
        self.assertIn('UiTM', prompt)                                  # top choice institution
        self.assertIn('Yayasan Khazanah', prompt)                      # other scholarships text
        self.assertIn('university applications', prompt)               # help_university=yes
        self.assertIn('scholarship applications', prompt)              # help_scholarship=yes
        self.assertIn('financial', prompt)                             # uncertainty reason

    def test_prompt_marks_an_unanswered_question_not_provided_and_says_say_nothing(self):
        """Layer 0 Sprint 4 audit — absent means absent, not zero (the `_gated_str` shape).

        A question an organisation switches OFF is never answered, so its field arrives blank.
        The prompt's existing mechanism is what keeps it out of the sponsor profile: a blank
        renders as the 'not provided' sentinel AND the instruction tells the writer that a
        'not provided' field means say nothing about it. Pinned here because the questions
        catalogue now makes blank-by-configuration a normal state, not an edge case — if either
        half of this mechanism is reworded away, a switched-off question starts reading as a
        student who ignored the form.
        """
        self.app.aspirations = ''
        self.app.save()
        prompt = _build_prompt(self.app)
        self.assertIn("Aspirations (student's words): not provided", prompt)
        self.assertIn('means say nothing about it', prompt)

    def test_prompt_includes_statement_of_intent_text(self):
        """The OCR'd Statement of Intent letter (vision_fields['text']) feeds the draft."""
        ApplicantDocument.objects.create(
            application=self.app, doc_type='statement_of_intent', storage_path='soi.pdf',
            vision_fields={'text': 'I want to become a nurse to serve my rural community.'})
        prompt = _build_prompt(self.app)
        self.assertIn('serve my rural community', prompt)
        self.assertIn('Statement of Intent letter', prompt)

    def test_statement_of_intent_blank_when_not_uploaded(self):
        prompt = _build_prompt(self.app)   # fixture app has no SoI document
        self.assertIn('Statement of Intent letter (student\'s uploaded letter, OCR\'d', prompt)
        # the value renders as the not-provided marker, not a stray letter
        self.assertNotIn('serve my rural community', prompt)

    def test_grades_summarised_by_group_and_ethnicity_safe(self):
        """Grades are summarised by GROUP — never per-subject, never a vernacular-language
        subject by name, never a raw subject key."""
        s = _grades_summary(self.profile)
        self.assertIn('A-grade subjects', s)          # count summary
        self.assertIn('sciences', s)                   # phy/chem/bio
        self.assertIn('mathematics', s)                # math/addmath
        self.assertIn('languages', s)                  # bm/eng/b_tamil folded in
        self.assertIn('humanities', s)                 # hist/moral
        for forbidden in ('Tamil', 'Chinese', 'Cina', 'B_TAMIL', 'b_tamil'):
            self.assertNotIn(forbidden, s)             # no ethnicity reveal / raw key
        self.assertNotIn(':', s)                        # no "Subject: A+" enumeration

    def test_prompt_generalises_ethnicity_in_narrative(self):
        """The privacy block instructs the model to keep the meaning but drop the ethnic label
        even when the student's own words name it (e.g. 'her mother tongue', not 'Tamil')."""
        prompt = _build_prompt(self.app)
        self.assertIn('GENERALISE', prompt)
        self.assertIn('mother tongue', prompt)
        self.assertIn('ethnicity, race or religion', prompt)

    def test_generation_result_is_version_tagged(self):
        """A successful generation result carries PROMPT_VERSION (persisted for stale-draft
        detection); an error result is left untagged."""
        from apps.scholarship.profile_engine import PROMPT_VERSION, _with_version
        ok = _with_version({'markdown': 'x', 'model_used': 'gemini-2.5-flash'})
        self.assertEqual(ok['prompt_version'], PROMPT_VERSION)
        self.assertNotIn('prompt_version', _with_version({'error': 'boom'}))

    def test_grades_summary_unknown_key_never_leaks(self):
        """A subject key not in the group map falls back to 'other subjects', never the key."""
        self.profile.grades = {'some_new_subject': 'A+', 'math': 'A'}
        s = _grades_summary(self.profile)
        self.assertIn('other subjects', s)
        self.assertNotIn('some_new_subject', s)
        self.assertNotIn('SOME_NEW_SUBJECT', s)

    def test_prompt_includes_quiz_interests_accretively(self):
        """Idea 1: the interest-quiz result is fed as supportive context, with an
        explicit accretive-only instruction (never used to weaken the pathway)."""
        prompt = _build_prompt(self.app)
        self.assertIn('business', prompt)            # strongest field signal -> label
        self.assertIn('problem-solving', prompt)     # strongest work-style signal -> label
        self.assertIn('ACCRETIVE ONLY', prompt)      # the guard instruction is present
        self.assertIn('NEVER use the quiz', prompt)

    def test_prompt_siblings_uses_count_when_set(self):
        """S15: prompt prefers the integer count over the legacy boolean."""
        self.app.siblings_studying_count = 4
        self.app.save(update_fields=['siblings_studying_count'])
        prompt = _build_prompt(self.app)
        # The line is rendered "Siblings currently studying: 4"
        self.assertIn('Siblings currently studying: 4', prompt)

    def test_prompt_siblings_blank_when_count_unset(self):
        """TD-061: no count → blank (the legacy boolean fallback is gone)."""
        self.app.siblings_studying_count = None
        self.app.save(update_fields=['siblings_studying_count'])
        prompt = _build_prompt(self.app)
        self.assertIn('Siblings currently studying:', prompt)
        # Renders an empty value, not 'yes'.
        self.assertNotIn('Siblings currently studying: yes', prompt)

    def test_prompt_has_no_dead_total(self):
        """The dead FundingNeed `total` must not appear (TD-059)."""
        prompt = _build_prompt(self.app)
        self.assertNotIn('RM0 total', prompt)
        self.assertNotIn('total', prompt.lower().split('funding need')[0])

    def test_prompt_language_instructions(self):
        prompt = _build_prompt(self.app, target_language='Malay (Bahasa Melayu)')
        self.assertIn('Malay, English, or Tamil', prompt)            # multilingual input
        self.assertIn('write the profile in Malay', prompt)          # target-language output

    def test_resolve_language(self):
        self.assertEqual(_resolve_language(self.app, 'en'), 'English')
        self.assertEqual(_resolve_language(self.app, 'ms'), 'Malay (Bahasa Melayu)')
        # app.locale is 'ms' → defaults to Malay when no explicit language
        self.assertEqual(_resolve_language(self.app, None), 'Malay (Bahasa Melayu)')
        # an unknown locale falls back to English
        self.app.locale = 'zz'
        self.assertEqual(_resolve_language(self.app, None), DEFAULT_LANGUAGE)

    def test_generate_without_api_key_is_graceful(self):
        """No API key → error dict, never a 500 from the (now-current) builder."""
        with self.settings(GEMINI_API_KEY=''):
            result = generate_sponsor_profile(self.app)
        self.assertIn('error', result)

    def test_build_prompt_handles_missing_funding_and_referees(self):
        app2 = make_application(
            'shortlisted', cohort=make_cohort(code='c2', name='B40-2', year=2027),
            student=self.profile,
        )
        prompt = _build_prompt(app2)
        self.assertIn('not provided', prompt)     # funding categories/note render a fallback


class TestClaimGating(TestCase):
    """Check 2 §6: the generator must not assert an UNVERIFIED first-to-university
    claim (the live 'first-generation' bug). Verification comes from the sibling split."""
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='cg', name='B40', year=2026)
        cls.profile = make_student(
            supabase_user_id='cg-1', nric='030303-14-1234', name='Priya', school='SMK',
            exam_type='SPM', household_income=1500, household_size=5)

    def _app(self, **kw):
        return make_application('shortlisted', cohort=self.cohort, student=self.profile, **kw)

    def test_unverified_first_in_family_is_not_claimed(self):
        # Claimed, but only a legacy combined count → split unknown → must NOT assert.
        app = self._app(first_in_family=True, siblings_studying_count=2)
        prompt = _build_prompt(app)
        self.assertIn(f'First in family to university: {_DO_NOT_CLAIM}', prompt)

    def test_verified_first_in_family_is_claimed(self):
        # Split says no sibling in tertiary → verified → assert it.
        app = self._app(first_in_family=True, siblings_in_tertiary=0)
        prompt = _build_prompt(app)
        self.assertIn('First in family to university: yes', prompt)

    def test_not_claimed_when_sibling_in_tertiary(self):
        app = self._app(first_in_family=True, siblings_in_tertiary=1)
        prompt = _build_prompt(app)
        self.assertIn(f'First in family to university: {_DO_NOT_CLAIM}', prompt)

    def test_not_first_in_family_says_no(self):
        app = self._app(first_in_family=False)
        prompt = _build_prompt(app)
        self.assertIn('First in family to university: no', prompt)

    def test_prompt_carries_verification_and_tone_rules(self):
        app = self._app(first_in_family=True, siblings_in_tertiary=0)
        prompt = _build_prompt(app)
        self.assertIn('VERIFICATION', prompt)
        self.assertIn('breaking the cycle', prompt)  # the banned-cliché instruction


class TestWelfareClaimGating(TestCase):
    """STR/JKM must be asserted ONLY when a welfare DOCUMENT is on file — documented =
    certain, self-reported = a claim. Regression for #21: the profile asserted STR
    "affirming B40 status" off a self-declared tick while the student was on the salary
    route with NO STR document uploaded."""
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='wg', name='B40', year=2026)

    _seq = 0

    def _app(self, *, receives_str=False, receives_jkm=False, income_route='salary',
             household_income=1500, working_members=None):
        type(self)._seq += 1
        profile = make_student(
            supabase_user_id=f'wg-{self._seq}', nric='030303-14-1234', name='Priya',
            school='SMK', exam_type='SPM', household_income=household_income, household_size=5,
            receives_str=receives_str, receives_jkm=receives_jkm)
        return make_application(
            'shortlisted', cohort=self.cohort, student=profile,
            income_route=income_route, income_working_members=working_members or [])

    def _add_str_doc(self, app, *, status='Lulus', source_type='semakan_status', year=''):
        return ApplicantDocument.objects.create(
            application=app, doc_type='str', storage_path=f'str/{app.id}.jpg',
            vision_fields={'fields': {'status': status, 'source_type': source_type,
                                      'year': year}})

    def test_str_declared_but_no_document_is_not_claimed(self):
        # The #21 case: salary route, STR self-ticked, no STR doc on file.
        app = self._app(receives_str=True, income_route='salary')
        prompt = _build_prompt(app)
        self.assertIn(f'do not claim): {_DO_NOT_CLAIM}', prompt)

    def test_str_with_current_document_is_claimed(self):
        # A confirmed-CURRENT STR (approved + a current-cycle date) → claim. A dateless approved STR
        # is only 'unconfirmed' (probable) now, so the profile no longer asserts B40 on it — the
        # claim needs a date that pins the cycle (str-proof-spec.md; honesty: documented = certain).
        app = self._app(receives_str=True, income_route='str')
        self._add_str_doc(app, status='Lulus', year='2026')
        prompt = _build_prompt(app)
        self.assertIn('do not claim): yes', prompt)

    def test_str_approved_but_dateless_is_not_claimed(self):
        # Dateless approved STR → 'unconfirmed' (probable, not certain) → the profile must NOT
        # assert B40 as fact (a year-old screenshot also reads "Lulus").
        app = self._app(receives_str=True, income_route='str')
        self._add_str_doc(app, status='Lulus')
        prompt = _build_prompt(app)
        self.assertIn(f'do not claim): {_DO_NOT_CLAIM}', prompt)

    def test_str_with_stale_document_is_not_claimed(self):
        # Approved but a prior-year STR → stale → not current proof → don't claim.
        app = self._app(receives_str=True, income_route='str')
        self._add_str_doc(app, status='Lulus', year='2023')
        prompt = _build_prompt(app)
        self.assertIn(f'do not claim): {_DO_NOT_CLAIM}', prompt)

    def test_str_with_unapproved_document_is_not_claimed(self):
        # A SALINAN / application printout with no approval word → not proof.
        app = self._app(receives_str=True, income_route='str')
        self._add_str_doc(app, status='Permohonan Diterima')
        prompt = _build_prompt(app)
        self.assertIn(f'do not claim): {_DO_NOT_CLAIM}', prompt)

    def test_str_not_declared_says_no(self):
        app = self._app(receives_str=False)
        prompt = _build_prompt(app)
        self.assertIn('do not claim): no', prompt)

    def test_jkm_declared_is_not_claimed(self):
        # No JKM document is collected anywhere → a self-tick can never be documented.
        app = self._app(receives_jkm=True)
        prompt = _build_prompt(app)
        self.assertIn(f'Receives JKM (same rule): {_DO_NOT_CLAIM}', prompt)

    def test_jkm_not_declared_says_no(self):
        app = self._app(receives_jkm=False)
        prompt = _build_prompt(app)
        self.assertIn('Receives JKM (same rule): no', prompt)

    def test_documented_salary_reaches_prompt_authoritatively(self):
        # #10: a payslip gross must surface as documented income, not be buried behind
        # the softer reported household figure.
        app = self._app(income_route='salary', household_income=1700,
                        working_members=['mother'])
        ApplicantDocument.objects.create(
            application=app, doc_type='salary_slip', household_member='mother',
            storage_path=f'slip/{app.id}.jpg',
            vision_fields={'fields': {'name': 'Mother', 'gross_income': 'RM3048.58'}})
        prompt = _build_prompt(app)
        # The documented figure is presented to the model on the Documented-income line…
        self.assertIn("mother's salary slip shows about RM3049/month", prompt)
        # …and the rule now MANDATES stating it as documented (not "MAY").
        self.assertIn('you MUST state them AUTHORITATIVELY as the documented income', prompt)

    def test_no_income_document_falls_back_to_reported(self):
        app = self._app(income_route='salary', household_income=1700,
                        working_members=['mother'])
        prompt = _build_prompt(app)
        self.assertIn('Documented income', prompt)
        self.assertIn('none on file', prompt)


class TestAboveLineEmphasis(TestCase):
    """The FINAL profile foregrounds extenuating circumstances (grounded in the officer's
    conclusion + the student's account) when household income reads ABOVE the B40 line yet
    the officer recommends the student anyway (owner decision 2026-07-08)."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='al', name='B40', year=2026)
        cls.profile = make_student(
            supabase_user_id='al-1', nric='030303-14-0007', name='Priya', exam_type='SPM')
        cls.app = make_application(
            'awaiting_qc', outcome='recommend', cohort=cls.cohort, student=cls.profile,
            verdict_reason='Large household; father is the sole earner on irregular income.')

    def _fake_session(self):
        s = mock.Mock()
        s.findings, s.rubric, s.overall_note = {}, {}, ''
        return s

    def test_income_above_line_true_when_code_present(self):
        with mock.patch('apps.scholarship.verdict_engine.build_verdict', return_value=[
                {'fact': 'income', 'status': 'gap', 'evidence': [],
                 'unresolved': [{'code': 'income_above_b40_line'}]}]):
            self.assertTrue(_income_above_line(self.app))

    def test_income_above_line_false_when_absent(self):
        with mock.patch('apps.scholarship.verdict_engine.build_verdict', return_value=[
                {'fact': 'income', 'status': 'verified', 'evidence': [], 'unresolved': []}]):
            self.assertFalse(_income_above_line(self.app))

    def _capture_refine_prompt(self, above_line):
        captured = {}

        def fake_call(prompt, target_language, models=None):
            captured['prompt'] = prompt
            return {'markdown': 'ok'}

        with mock.patch('apps.scholarship.profile_engine._call_gemini_text', side_effect=fake_call), \
             mock.patch('apps.scholarship.profile_engine._income_above_line', return_value=above_line):
            refine_sponsor_profile(self.app, 'draft text', self._fake_session())
        return captured['prompt']

    def test_refine_includes_emphasis_when_above_line(self):
        prompt = self._capture_refine_prompt(above_line=True)
        self.assertIn(_ABOVE_LINE_EMPHASIS, prompt)
        # Criteria S3a (owner, 26 Nov 2026): the gift's own cut-off, never "B40".
        self.assertIn("ABOVE the programme's own income cut-off", prompt)
        self.assertNotIn('B40', prompt)

    def test_refine_affirms_b40_when_within_line(self):
        # Owner 2026-07-08 (#20): a below-line case gets a POSITIVE B40-verified note, not silence —
        # so the model can't invent an "above the B40 threshold" claim.
        prompt = self._capture_refine_prompt(above_line=False)
        self.assertNotIn(_ABOVE_LINE_EMPHASIS, prompt)
        self.assertIn(_BELOW_LINE_AFFIRM, prompt)
        self.assertIn("VERIFIED as within the programme's own income cut-off", prompt)
        self.assertNotIn('B40', prompt)

    def test_income_context_selects_by_line(self):
        with mock.patch('apps.scholarship.profile_engine._income_above_line', return_value=True):
            self.assertEqual(_income_context(self.app), _ABOVE_LINE_EMPHASIS)
        with mock.patch('apps.scholarship.profile_engine._income_above_line', return_value=False):
            self.assertEqual(_income_context(self.app), _BELOW_LINE_AFFIRM)

    def test_refine_carries_assistance_nature_guardrail(self):
        # #110: the profile must never imply our modest bursary buys a laptop / covers fees.
        prompt = self._capture_refine_prompt(above_line=False)
        self.assertIn(_ASSISTANCE_NATURE, prompt)
        self.assertIn('secure a laptop', prompt)         # the forbidden framing is named


class TestAssistanceNatureGuardrail(TestCase):
    """#110 — the DRAFT profile prompt also carries the 'what the assistance IS' guardrail so the
    laptop framing can't seed the draft that the refine folds in."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='an', name='B40', year=2026)
        cls.profile = make_student(
            supabase_user_id='an-1', nric='030303-14-0008', name='Priya', exam_type='SPM')
        cls.app = make_application('shortlisted', cohort=cls.cohort, student=cls.profile)

    def test_draft_prompt_carries_assistance_nature(self):
        prompt = _build_prompt(self.app)
        self.assertIn(_ASSISTANCE_NATURE, prompt)
        self.assertIn('WHAT THE ASSISTANCE IS', prompt)
        self.assertIn('never as funding a specific purchase in full', prompt)


def _app_with_signals(signals):
    """`_quiz_interests` reads only `application.profile.student_signals` — a stand-in will do."""
    return SimpleNamespace(profile=SimpleNamespace(student_signals=signals))


# A full main-quiz (SPM-leaver) result: all six categories, as `quiz_engine` saves it.
_MAIN_QUIZ_SIGNALS = {
    'field_interest': {'field_mechanical': 4, 'field_digital': 2, 'field_health': 2,
                       'field_business': 1, 'field_oil_gas': 0},
    'work_preference_signals': {'hands_on': 3, 'problem_solving': 2, 'people_helping': 1,
                                'creative': 1},
    'learning_tolerance_signals': {'learning_by_doing': 2},
    'environment_signals': {'workshop_environment': 2},
    'value_tradeoff_signals': {'stability_priority': 1},
    'energy_sensitivity_signals': {'high_stamina': 1},
}

# A full STPM-quiz result: all nine categories, as `stpm_quiz_engine` saves it (TD-706).
_STPM_QUIZ_SIGNALS = {
    'riasec_seed': {'riasec_I': 3, 'riasec_R': 2},
    'field_interest': {'field_engineering': 3, 'field_tech': 1},
    'field_key': {'field_key_mekanikal': 3},
    'cross_domain': {'cross_I': 1},
    'efficacy': {'efficacy_confident': 1},
    'resilience': {'resilience_high': 1},
    'motivation': {'motivation_career': 1},
    'career_goal': {'goal_professional': 1},
    'context': {'family_influence_moderate': 1},
}


class TestQuizInterestsShapes(TestCase):
    """TD-706 (option A): `_quiz_interests` reads both saved quiz shapes. The main-quiz output is
    PINNED to what it was before the STPM labels were added — it must not move."""

    def test_main_quiz_output_is_pinned(self):
        self.assertEqual(
            _quiz_interests(_app_with_signals(_MAIN_QUIZ_SIGNALS)),
            'building & fixing, technology & digital, health & care, '
            'hands-on work, problem-solving, helping people')

    def test_stpm_quiz_gives_its_field_labels(self):
        """Before TD-706 these keys had no label, so an STPM student read 'not provided'."""
        self.assertEqual(_quiz_interests(_app_with_signals(_STPM_QUIZ_SIGNALS)),
                         'engineering, technology & computing')

    def test_every_stpm_field_signal_has_a_label(self):
        from apps.courses.stpm_quiz_data import STPM_SIGNAL_TAXONOMY
        for sig in STPM_SIGNAL_TAXONOMY['field_interest']:
            out = _quiz_interests(_app_with_signals({'field_interest': {sig: 3}}))
            self.assertNotEqual(out, 'not provided', sig)

    def test_stpm_interests_reach_the_profile_prompt(self):
        cohort = make_cohort(code='td706', name='B40', year=2026)
        profile = make_student(supabase_user_id='td706-1', nric='030303-14-0706',
                               exam_type='STPM', student_signals=_STPM_QUIZ_SIGNALS)
        app = make_application('shortlisted', cohort=cohort, student=profile)
        self.assertIn('engineering, technology & computing', _build_prompt(app))

    def test_no_signals_is_not_provided(self):
        self.assertEqual(_quiz_interests(_app_with_signals({})), 'not provided')
        self.assertEqual(_quiz_interests(SimpleNamespace(profile=None)), 'not provided')


class TestQuizLineWorkStyle(TestCase):
    """TD-706 review round 1: the STPM quiz saves no work-style signals, so for an STPM-shaped
    result the prompts' quiz line names interests only. Any other shape keeps its words exactly."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='td706w', name='B40', year=2026)

    def _app(self, uid, signals, exam_type):
        profile = make_student(supabase_user_id=uid, exam_type=exam_type, student_signals=signals)
        return make_application('shortlisted', cohort=self.cohort, student=profile)

    def test_main_quiz_line_is_unchanged(self):
        from apps.scholarship.gap_engine import _build_gap_prompt
        app = self._app('td706-w1', _MAIN_QUIZ_SIGNALS, 'SPM')
        self.assertIn("Interest-quiz signals (the student's strongest interests + work style): "
                      'building & fixing, technology & digital, health & care, '
                      'hands-on work, problem-solving, helping people', _build_prompt(app))
        self.assertIn('Interest-quiz signals (strongest interests + work style): building & fixing',
                      _build_gap_prompt(app))

    def test_no_quiz_line_is_unchanged(self):
        from apps.scholarship.gap_engine import _build_gap_prompt
        app = self._app('td706-w2', {}, 'SPM')
        self.assertIn("Interest-quiz signals (the student's strongest interests + work style): "
                      'not provided', _build_prompt(app))
        self.assertIn('Interest-quiz signals (strongest interests + work style): not provided',
                      _build_gap_prompt(app))

    def test_stpm_quiz_line_drops_work_style(self):
        from apps.scholarship.gap_engine import _build_gap_prompt
        app = self._app('td706-w3', _STPM_QUIZ_SIGNALS, 'STPM')
        prompt, gap = _build_prompt(app), _build_gap_prompt(app)
        self.assertIn("Interest-quiz signals (the student's strongest interests): "
                      'engineering, technology & computing', prompt)
        self.assertIn('Interest-quiz signals (strongest interests): engineering, technology & computing',
                      gap)
        self.assertNotIn('work style', prompt)
        self.assertNotIn('work style', gap)
