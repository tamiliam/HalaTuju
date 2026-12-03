"""Income Check-1 (item 3) — pure engine: patronymic parse, relationship checks,
and the document requirement matrix. No DB, no live calls."""
from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.scholarship.income_engine import (
    father_name_from_ic, father_relationship, father_via_bc, father_link,
    mother_relationship, guardian_relationship, relationship_doc_for, income_requirements,
    working_members, effective_working_members, salary_member_blocks, member_relationship_status,
    student_income_ic_check, _str_currency,
)
from apps.scholarship.vision import relationship_name_match, name_match


class TestStrCurrency(SimpleTestCase):
    # Structured STR currency states (docs/scholarship/str-proof-spec.md): the format gate runs
    # first (not-a-recognised-STR → wrong_type), then status/date decide the rest.

    # ── wrong_type: NOT a genuine STR proof at all (→ RED, falls through to salary) ──
    def test_unknown_source_is_wrong_type(self):
        # A salary slip / SARA letter / SALINAN in the STR slot is classified source_type='unknown'
        # → wrong_type, EVEN if the AI read an "approved" word off it (#13 payslip, #63 SARA).
        self.assertEqual(_str_currency('approved', '2026', 2026, 'unknown'), 'wrong_type')
        self.assertEqual(_str_currency('', '', 2026, 'unknown'), 'wrong_type')

    # ── rejected: a recognised format showing Ditolak / Tidak Layak (→ RED) ──
    def test_rejected_status(self):
        self.assertEqual(_str_currency('permohonan ditolak', '2026', 2026, 'semakan_status'), 'rejected')

    def test_tidak_layak_is_rejected_not_approved(self):
        # 'layak' is an approval word, but 'tidak layak' (not eligible) is a REJECTION — the
        # rejection check runs first, so this must be 'rejected', never 'current'.
        self.assertEqual(_str_currency('Tidak Layak', '2026', 2026, 'semakan_status'), 'rejected')

    def test_rejected_beats_wrong_type(self):
        # A clear negative status wins even on an 'unknown' source.
        self.assertEqual(_str_currency('Ditolak', '', 2026, 'unknown'), 'rejected')

    # ── unreadable: a recognised format but NO readable approval status (cropped) → AMBER ──
    def test_recognised_no_status_is_unreadable(self):
        self.assertEqual(_str_currency('', '', 2026, 'semakan_status'), 'unreadable')
        self.assertEqual(_str_currency('', '2026', 2026, 'dashboard'), 'unreadable')

    def test_sara_layak_is_not_str_approval(self):
        # SARA 'Layak' is NOT an STR approval word; on a recognised format with only 'Layak' read,
        # the approval status didn't read → unreadable (a recognised STR slot, no STR approval).
        self.assertEqual(_str_currency('Layak', '2026', 2026, 'semakan_status'), 'unreadable')

    # ── unconfirmed: recognised + approved + NO date → BLUE (probably current) ──
    def test_approved_no_date_is_unconfirmed(self):
        # A dateless approved STR (dashboard / collapsed Semakan) can no longer be GREEN — a
        # year-old screenshot also reads "Lulus", so without a date we can't confirm the cycle.
        self.assertEqual(_str_currency('diluluskan', '', 2026, 'semakan_status'), 'unconfirmed')
        self.assertEqual(_str_currency('Lulus', '', 2026, 'dashboard'), 'unconfirmed')
        self.assertEqual(_str_currency('Lulus', '', 2026), 'unconfirmed')  # blank source falls through

    # ── current: recognised + approved + DATED current → GREEN ──
    def test_approved_dated_current_is_current(self):
        self.assertEqual(_str_currency('diluluskan', '2026', 2026, 'letter'), 'current')
        self.assertEqual(_str_currency('Lulus', '2026', 2026, 'semakan_status'), 'current')

    def test_legacy_blank_source_with_date_is_current(self):
        # Docs extracted before source_type existed (null/'') are tolerated — a dated approval
        # falls through to current rather than being forced to wrong_type.
        self.assertEqual(_str_currency('Lulus', '2026', 2026, ''), 'current')

    # ── stale: approved but a readable PRIOR-year date → AMBER ──
    def test_older_year_is_stale(self):
        self.assertEqual(_str_currency('diluluskan', '2024', 2026, 'letter'), 'stale')

    def test_approved_prior_year_still_stale(self):
        self.assertEqual(_str_currency('diluluskan', '2025', 2026, 'letter'), 'stale')

    # ── amount dropped entirely (owner 2026-07-07): approval requires a readable "Lulus", never a
    #    number; a misread status reads 'unreadable' regardless of any date or amount on the page ──
    def test_misread_status_is_always_unreadable(self):
        # #23: the model misread "Lulus" as the label "STR". The old paid-amount rescue is RETIRED —
        # a non-approval status is 'unreadable' whether or not a current-cycle date is present. A
        # genuine STR shows "Lulus" (dashboard/Semakan too), so a clean re-read settles it, never a number.
        self.assertEqual(_str_currency('STR', '', 2026, 'semakan_status'), 'unreadable')
        self.assertEqual(_str_currency('STR', '2026', 2026, 'dashboard'), 'unreadable')

    def test_lulus_alone_is_enough(self):
        # Approval is proven by "Lulus" on its own; dateless → unconfirmed (confirm the cycle).
        self.assertEqual(_str_currency('Lulus', '', 2026, 'dashboard'), 'unconfirmed')

    def test_no_status_stays_unreadable(self):
        # No readable approval word → approval can't be confirmed → unreadable (a date only answers
        # the Year question AMONG already-approved docs; it never proves approval on its own).
        self.assertEqual(_str_currency('', '', 2026, 'semakan_status'), 'unreadable')

    def test_rejected_and_wrong_type_still_win(self):
        # A clear Ditolak is rejected; a non-STR source is wrong_type — both decided before approval.
        self.assertEqual(_str_currency('Ditolak', '', 2026, 'semakan_status'), 'rejected')
        self.assertEqual(_str_currency('', '', 2026, 'unknown'), 'wrong_type')

    # ── surface ceiling (owner 2026-07-07): a dashboard maxes at Probable; letter/semakan can be Certain ──
    def test_dashboard_caps_at_unconfirmed_even_when_dated(self):
        # A DASHBOARD confirms approval but can't certify the cycle → capped at 'unconfirmed' (Probable),
        # even with a current-year date. Only the letter / Semakan reach 'current'.
        self.assertEqual(_str_currency('Lulus', '2026', 2026, 'dashboard'), 'unconfirmed')
        self.assertEqual(_str_currency('diluluskan', '2026', 2026, 'dashboard'), 'unconfirmed')

    def test_letter_and_semakan_reach_current_when_dated(self):
        self.assertEqual(_str_currency('diluluskan', '2026', 2026, 'letter'), 'current')
        self.assertEqual(_str_currency('Lulus', '2026', 2026, 'semakan_status'), 'current')


class TestFatherNameFromIc(SimpleTestCase):
    def test_a_p_connector(self):
        self.assertEqual(father_name_from_ic('DIVASHINI A/P MURUGAN'), 'MURUGAN')

    def test_a_l_connector(self):
        self.assertEqual(father_name_from_ic('SHARVIN A/L MARAN'), 'MARAN')

    def test_spaced_connector(self):
        self.assertEqual(father_name_from_ic('NIROSHA A / P BALASUBRAMANIAM'), 'BALASUBRAMANIAM')

    def test_bin_and_binti(self):
        self.assertEqual(father_name_from_ic('AHMAD BIN ALI'), 'ALI')
        self.assertEqual(father_name_from_ic('SITI BINTI YUSOF'), 'YUSOF')

    def test_s_o_d_o(self):
        self.assertEqual(father_name_from_ic('RAJ S/O KUMAR'), 'KUMAR')
        self.assertEqual(father_name_from_ic('PRIYA D/O RAMAN'), 'RAMAN')

    def test_multi_token_father(self):
        self.assertEqual(father_name_from_ic('MUTHU A/L SELVAM KUMAR'), 'SELVAM KUMAR')

    def test_no_connector_returns_blank(self):
        # A single name or a Chinese-style name has no patronymic → can't derive.
        self.assertEqual(father_name_from_ic('TAN WEI MING'), '')
        self.assertEqual(father_name_from_ic('MADHAVAN'), '')
        self.assertEqual(father_name_from_ic(''), '')


class TestRelationshipChecks(SimpleTestCase):
    def test_father_match_subset_of_full_name(self):
        # Father's given name from the student IC appears in the earner's fuller IC name.
        self.assertEqual(father_relationship('DIVASHINI A/P MURUGAN', 'MURUGAN A/L KESAVAN'), 'match')

    def test_father_exact_match(self):
        self.assertEqual(father_relationship('AHMAD BIN ALI', 'ALI BIN OSMAN'), 'match')

    def test_father_mismatch_disjoint(self):
        self.assertEqual(father_relationship('DIVASHINI A/P MURUGAN', 'RAJU A/L SAMY'), 'mismatch')

    def test_father_unknown_without_patronymic(self):
        self.assertEqual(father_relationship('TAN WEI MING', 'TAN AH KOW'), 'unknown')

    def test_father_pending_without_earner_name(self):
        self.assertEqual(father_relationship('DIVASHINI A/P MURUGAN', ''), 'pending')

    # ── #55: mononym student → father link via the birth certificate ──────────────
    def test_father_via_bc_match(self):
        # student NILAVENI (no patronymic); BC child=NILAVENI, BC father=KUMARESAN A/L PERUMAL;
        # earner IC = KUMARESAN A/L PERUMAL.
        self.assertEqual(
            father_via_bc('NILAVENI', 'KUMARESAN A/L PERUMAL', 'NILAVENI', 'KUMARESAN A/L PERUMAL'), 'match')

    def test_father_via_bc_mismatch_wrong_child_or_father(self):
        self.assertEqual(
            father_via_bc('SOMEONE A/P ELSE', 'KUMARESAN A/L PERUMAL', 'NILAVENI', 'KUMARESAN A/L PERUMAL'),
            'mismatch')
        self.assertEqual(
            father_via_bc('NILAVENI', 'OTHERMAN A/L X', 'NILAVENI', 'KUMARESAN A/L PERUMAL'), 'mismatch')

    def test_father_via_bc_pending_when_bc_not_read(self):
        self.assertEqual(father_via_bc('', '', 'NILAVENI', 'KUMARESAN A/L PERUMAL'), 'pending')

    def test_father_link_patronymic_wins_ignores_bc(self):
        # A normal applicant (has a patronymic) is unaffected — the BC is never consulted.
        self.assertEqual(
            father_link('THARANESH A/L SIVAKUMAR', 'SIWAKUMAR A/L MARIMUTHU'), 'match')

    def test_father_link_mononym_uses_bc(self):
        self.assertEqual(
            father_link('NILAVENI', 'KUMARESAN A/L PERUMAL', 'NILAVENI', 'KUMARESAN A/L PERUMAL'), 'match')

    def test_father_link_mononym_without_bc_stays_unknown(self):
        # No BC uploaded yet → still 'officer reviews', never a false match/mismatch.
        self.assertEqual(father_link('NILAVENI', 'KUMARESAN A/L PERUMAL'), 'unknown')

    def test_member_status_father_uses_bc_fallback(self):
        self.assertEqual(
            member_relationship_status('father', 'NILAVENI', 'KUMARESAN A/L PERUMAL',
                                       bc_child_name='NILAVENI', bc_father_name='KUMARESAN A/L PERUMAL'),
            'match')

    def test_member_status_sibling_does_not_use_bc(self):
        # A sibling earner is verified by the shared patronymic only; the BAPA field is the
        # father's, not the sibling's, so a mononym student's sibling stays 'unknown'.
        self.assertEqual(
            member_relationship_status('brother', 'NILAVENI', 'BROTHER A/L VENU',
                                       bc_child_name='NILAVENI', bc_father_name='VENU'),
            'unknown')

    def test_mother_match(self):
        self.assertEqual(
            mother_relationship('DIVASHINI A/P MURUGAN', 'KAMALA A/P RAMAN',
                                'DIVASHINI A/P MURUGAN', 'KAMALA A/P RAMAN'), 'match')

    def test_mother_mismatch_wrong_child(self):
        self.assertEqual(
            mother_relationship('SOMEONE ELSE', 'KAMALA A/P RAMAN',
                                'DIVASHINI A/P MURUGAN', 'KAMALA A/P RAMAN'), 'mismatch')

    def test_mother_mismatch_wrong_mother(self):
        self.assertEqual(
            mother_relationship('DIVASHINI A/P MURUGAN', 'STRANGER WOMAN',
                                'DIVASHINI A/P MURUGAN', 'KAMALA A/P RAMAN'), 'mismatch')

    def test_mother_pending_when_bc_blank(self):
        self.assertEqual(mother_relationship('', '', 'DIVASHINI A/P MURUGAN', 'KAMALA A/P RAMAN'),
                         'pending')

    def test_guardian_match_and_mismatch(self):
        self.assertEqual(guardian_relationship('RAJA A/L KUMAR', 'RAJA A/L KUMAR'), 'match')
        self.assertEqual(guardian_relationship('RAJA A/L KUMAR', 'STRANGER PERSON'), 'mismatch')
        self.assertEqual(guardian_relationship('', 'RAJA A/L KUMAR'), 'pending')


class TestNameTransliterationTolerance(SimpleTestCase):
    """#2 (2026-06-11) — relationship / cross-document name matching tolerates Malaysian-
    Tamil/Indian romanisation + OCR variance, so a real family link is not falsely red-flagged
    (the 'Siwakumar A/L Marimuthu' example). It is STRICTLY more lenient than the exact identity
    matcher — it can only turn a mismatch into a match, never the reverse."""

    def test_father_v_w_transliteration_matches(self):
        # Student IC patronymic 'SIVAKUMAR' (v) vs the father's own IC 'SIWAKUMAR' (w) is ONE
        # name — it must NOT read as a mismatch.
        self.assertEqual(
            father_relationship('THARANESH A/L SIVAKUMAR', 'SIWAKUMAR A/L MARIMUTHU'),
            'match')

    def test_matcher_folds_w_v_doubles_and_trailing_h(self):
        self.assertNotEqual(relationship_name_match('SIVAKUMAR', 'SIWAKUMAR'), 'mismatch')     # v/w
        self.assertNotEqual(relationship_name_match('LETCHUMANAN', 'LECHUMANAN'), 'mismatch')  # 1-char
        self.assertNotEqual(relationship_name_match('VINOTH', 'VINOT'), 'mismatch')            # silent h

    def test_genuinely_different_people_still_mismatch(self):
        # The tolerance must NOT merge distinct names — a false family link is the real harm.
        for a, b in [('SUPPIAH', 'RAMASAMY'), ('RAMASAMY', 'RAMAKRISHNAN'),
                     ('MURUGAN', 'KESAVAN'), ('SIVA', 'SIRA'), ('VANI', 'RATHA')]:
            self.assertEqual(relationship_name_match(a, b), 'mismatch', f'{a} vs {b}')

    def test_strictly_more_lenient_than_identity_matcher(self):
        # Differential audit: wherever the EXACT identity matcher matches, the tolerant one must
        # too (it only ADDS matches) — so the untouched identity path is never weakened.
        pairs = [('MURUGAN', 'MURUGAN A/L KESAVAN'), ('AHMAD BIN ALI', 'ALI BIN OSMAN'),
                 ('KAMALA A/P RAMAN', 'KAMALA A/P RAMAN'), ('SARAVANAN', 'SUPPIAH'),
                 ('MALARVIZHI A/P SELLAIYAH', 'MALARVIZHI A/P SELLAIYAH')]
        for a, b in pairs:
            if name_match(a, b) != 'mismatch':
                self.assertNotEqual(relationship_name_match(a, b), 'mismatch', f'{a} vs {b}')


class TestBirthCertificateWiring(SimpleTestCase):
    """The BC reader must be registered so the mother-relationship check has fields."""

    def test_birth_certificate_is_extractable(self):
        from apps.scholarship import vision
        self.assertIn('birth_certificate', vision._FIELD_SCHEMAS)
        self.assertIn('birth_certificate', vision._DOC_HINTS)
        props = vision._FIELD_SCHEMAS['birth_certificate']['properties']
        for f in ('bc_child_name', 'bc_mother_name', 'bc_father_name'):
            self.assertIn(f, props)

    def test_child_nric_warning_is_dropped_as_expected_noise(self):
        # A Malaysian BC shows no IC for the child, so a 'child NRIC missing' warning is
        # expected noise — it must not reach the officer. Real problems are kept.
        from apps.scholarship.vision import _drop_expected_warnings
        kept = _drop_expected_warnings('birth_certificate', [
            "Child's NRIC not explicitly labelled as 'No. Kad Pengenalan' in the CHILD section.",
            "Mother's name was partially obscured.",
        ])
        self.assertEqual(kept, ["Mother's name was partially obscured."])
        # salary_slip: the NRIC / YTD-gross are OPTIONAL — a valid SME payslip (employee number +
        # name, current-month only) shows neither, so those "missing" notes are dropped; a REAL
        # problem is kept.
        kept_sal = _drop_expected_warnings('salary_slip', [
            'nric is missing', 'Gross income YTD not found', 'net pay exceeds gross — re-read',
            # a legit "pay period missing" note mentions month/year + pay date — must NOT be dropped
            'Pay period (month/year) is missing; only a specific pay date is provided.'])
        self.assertEqual(kept_sal, ['net pay exceeds gross — re-read',
                                    'Pay period (month/year) is missing; only a specific pay date is provided.'])
        # An unrelated doc type is untouched.
        self.assertEqual(_drop_expected_warnings('epf', ['nric is missing']), ['nric is missing'])
        # semester_result: CGPA is optional (a single-semester slip has none) — drop that note, keep
        # a real problem.
        self.assertEqual(
            _drop_expected_warnings('semester_result', [
                'CGPA not found, this appears to be a semester-only result.',
                'Institution name is missing or unclear.',   # only Name/NRIC/CGPA matter → noise
                'Document is not a results slip.']),
            ['Document is not a results slip.'])
        # offer_letter: supplementary data-point fields are optional — drop their "missing" notes,
        # but keep a CORE-field problem (a missing candidate name / programme).
        kept_offer = _drop_expected_warnings('offer_letter', [
            'offer_date is missing', 'intake is missing', 'candidate_address is missing',
            'stream is missing', 'reporting_date is missing',
            'offer_date is not explicitly stated in the document.',   # phrasing variant → dropped
            'candidate_name not found'])
        self.assertEqual(kept_offer, ['candidate_name not found'])
        # water/electricity bill: drop the extraction BOOKKEEPING (field-name register, which RM
        # figure was chosen, a credit "left empty as per instructions") — keep the SUBSTANTIVE notes
        # (a bill date / tariff that reads oddly) which are reviewer-worthy. Owner 2026-07-10.
        kept_bill = _drop_expected_warnings('electricity_bill', [
            "The 'amount' field uses 'Caj Penggunaan Bulan Semasa' (29.93) as it excludes the surcharge.",
            "'unpaid_balance' (Tunggakan) is a negative value (-64.90), indicating a credit, not arrears.",
            'Field left empty as per instructions.',
            "The bill date year '2826' was corrected to '2026' — the printed year looks wrong.",
            'The tariff is unclear on the bill.'])
        self.assertEqual(kept_bill, [
            "The bill date year '2826' was corrected to '2026' — the printed year looks wrong.",
            'The tariff is unclear on the bill.'])
        self.assertEqual(_drop_expected_warnings('water_bill', ['The address is partly cut off.']),
                         ['The address is partly cut off.'])

    def test_birth_certificate_is_in_the_upload_pipeline(self):
        # The schema existing is NOT enough — the upload handler only OCRs + field-extracts
        # doc types in these sets. A BC missing here was silently never read (child/mother
        # names always blank → relationship could never confirm). Guard against that regressing.
        from apps.scholarship import vision
        from apps.scholarship import views
        self.assertIn('birth_certificate', views.SUPPORTING_NAME_CHECK_TYPES)   # gets OCR'd
        self.assertIn('birth_certificate', vision.GEMINI_EXTRACT_DOC_TYPES)     # gets field-extracted
        self.assertIn('birth_certificate', views.RELATIONSHIP_DOC_TYPES)        # always-extract (cost knob can't skip)
        # V1 (#1): guardianship_letter was a DEAD LIMB — its schema/verdict/resolution branch
        # existed but the upload never triggered extraction, so guardian names were always
        # blank and the relationship could never confirm. Guard the wiring against regressing.
        self.assertIn('guardianship_letter', views.SUPPORTING_NAME_CHECK_TYPES)
        self.assertIn('guardianship_letter', vision.GEMINI_EXTRACT_DOC_TYPES)
        self.assertIn('guardianship_letter', views.RELATIONSHIP_DOC_TYPES)
        # V1 (#2): income_support_doc must be read (schema + extraction) so a blank image
        # can't prove a declared informal income.
        self.assertIn('income_support_doc', views.SUPPORTING_NAME_CHECK_TYPES)
        self.assertIn('income_support_doc', vision.GEMINI_EXTRACT_DOC_TYPES)
        self.assertIn('income_support_doc', vision._FIELD_SCHEMAS)


class TestRelationshipDoc(SimpleTestCase):
    def test_relationship_doc_for(self):
        self.assertEqual(relationship_doc_for('father'), '')
        self.assertEqual(relationship_doc_for('mother'), 'birth_certificate')
        self.assertEqual(relationship_doc_for('guardian'), 'guardianship_letter')
        self.assertEqual(relationship_doc_for(''), '')


class TestIncomeRequirements(SimpleTestCase):
    """STR route + the blank fallback. The salary route is per-member (below)."""
    @staticmethod
    def _app(route='', earner='', members=None):
        return SimpleNamespace(income_route=route, income_earner=earner,
                               income_working_members=members or [])

    def test_blank_wizard_only_earner_ic(self):
        r = income_requirements(self._app())
        self.assertEqual(r['compulsory'], ['parent_ic'])
        self.assertEqual(r['optional'], [])
        self.assertEqual(r['members'], [])

    def test_str_route_father(self):
        r = income_requirements(self._app(route='str', earner='father'))
        self.assertEqual(r['route'], 'str')
        self.assertEqual(r['compulsory'], ['parent_ic', 'str'])
        self.assertIn('water_bill', r['optional'])
        self.assertIn('epf', r['optional'])

    def test_str_route_mother_needs_birth_certificate(self):
        r = income_requirements(self._app(route='str', earner='mother'))
        self.assertEqual(r['compulsory'], ['parent_ic', 'birth_certificate', 'str'])

    def test_str_route_guardian_needs_letter(self):
        r = income_requirements(self._app(route='str', earner='guardian'))
        self.assertEqual(r['compulsory'], ['parent_ic', 'guardianship_letter', 'str'])

    def test_str_no_doc_is_both_compulsory_and_optional(self):
        # De-dup guard: a doc compulsory on the STR route must not also appear optional.
        r = income_requirements(self._app(route='str', earner='mother'))
        self.assertFalse(set(r['compulsory']) & set(r['optional']))


class TestSalaryRoute(SimpleTestCase):
    """Multi-earner salary route: working_members + per-member document blocks."""
    @staticmethod
    def _app(members):
        return SimpleNamespace(income_route='salary', income_earner='',
                               income_working_members=members)

    def test_working_members_orders_and_dedupes(self):
        app = self._app(['sister', 'father', 'father', 'guardian'])
        self.assertEqual(working_members(app), ['father', 'guardian', 'sister'])

    def test_working_members_tolerates_garbage(self):
        self.assertEqual(working_members(self._app(None)), [])
        self.assertEqual(working_members(self._app(['nope', 'father'])), ['father'])
        self.assertEqual(working_members(SimpleNamespace()), [])

    def test_father_block_ic_compulsory_income_optional(self):
        # Owner 2026-07-25: income is shown ANY ONE way, so the IC is the only compulsory doc;
        # the salary slip + EPF are optional (the gate enforces "any one" via member_income_evidenced).
        [block] = salary_member_blocks(['father'])
        self.assertEqual(block['member'], 'father')
        self.assertEqual(block['compulsory'], [('parent_ic', 'father')])
        self.assertEqual(block['optional'], [('salary_slip', 'father'), ('epf', 'father')])
        self.assertEqual(block['rel_doc'], '')

    def test_mother_block_adds_untagged_birth_cert(self):
        [block] = salary_member_blocks(['mother'])
        self.assertEqual(block['compulsory'],
                         [('parent_ic', 'mother'), ('birth_certificate', '')])
        self.assertEqual(block['optional'], [('salary_slip', 'mother'), ('epf', 'mother')])
        self.assertEqual(block['rel_doc'], 'birth_certificate')

    def test_guardian_block_adds_untagged_letter(self):
        [block] = salary_member_blocks(['guardian'])
        self.assertEqual(block['compulsory'],
                         [('parent_ic', 'guardian'), ('guardianship_letter', '')])

    def test_sibling_block_is_ic_income_optional(self):
        [block] = salary_member_blocks(['brother'])
        self.assertEqual(block['compulsory'], [('parent_ic', 'brother')])
        self.assertEqual(block['optional'], [('salary_slip', 'brother'), ('epf', 'brother')])
        self.assertEqual(block['rel_doc'], '')

    def test_income_requirements_salary_returns_blocks_in_order(self):
        r = income_requirements(self._app(['sister', 'father']))
        self.assertEqual(r['route'], 'salary')
        self.assertEqual([b['member'] for b in r['members']], ['father', 'sister'])
        self.assertEqual(r['compulsory'], [])
        self.assertEqual(r['optional'], ['water_bill', 'electricity_bill'])

    def test_income_requirements_salary_no_members(self):
        r = income_requirements(self._app([]))
        self.assertEqual(r['members'], [])

    def test_member_relationship_routes_to_patronymic_for_siblings(self):
        # A brother's IC carries the SAME father's name as the student → match.
        self.assertEqual(
            member_relationship_status('brother', 'DIVASHINI A/P MURUGAN',
                                       'RAJESH A/L MURUGAN'), 'match')

    def test_member_relationship_sister_mismatch(self):
        self.assertEqual(
            member_relationship_status('sister', 'DIVASHINI A/P MURUGAN',
                                       'PRIYA A/P STRANGER'), 'mismatch')

    def test_member_relationship_mother_uses_birth_cert(self):
        self.assertEqual(
            member_relationship_status('mother', 'DIVASHINI A/P MURUGAN', 'KAMALA A/P RAMAN',
                                       bc_child_name='DIVASHINI A/P MURUGAN',
                                       bc_mother_name='KAMALA A/P RAMAN'), 'match')

    def test_member_relationship_guardian_uses_letter(self):
        self.assertEqual(
            member_relationship_status('guardian', 'DIVASHINI A/P MURUGAN', 'RAJA A/L KUMAR',
                                       letter_name='RAJA A/L KUMAR'), 'match')


class TestIncomeIcCheck(SimpleTestCase):
    """The per-document income IC check (father/sibling paths need no DB)."""
    @staticmethod
    def _doc(member, ic_name, *, run=True, error='', nric='030303-01-1234', address='KL'):
        # No income proof in this cluster (empty documents) → the proof-match check is a no-op;
        # these tests only exercise the father/sibling relationship (patronymic) path.
        _empty_qs = SimpleNamespace(order_by=lambda *a, **k: SimpleNamespace(first=lambda: None),
                                    first=lambda: None)
        app = SimpleNamespace(income_earner='', income_route='',
                              profile=SimpleNamespace(name='DIVASHINI A/P MURUGAN'),
                              documents=SimpleNamespace(filter=lambda **kw: _empty_qs))
        return SimpleNamespace(doc_type='parent_ic', household_member=member,
                               vision_nric=nric, vision_name=ic_name, vision_address=address,
                               vision_run_at=(object() if run else None), vision_error=error,
                               application=app)

    def test_non_parent_ic_returns_none(self):
        self.assertIsNone(student_income_ic_check(SimpleNamespace(doc_type='ic')))

    def test_father_match_surfaces_values_and_links(self):
        chk = student_income_ic_check(self._doc('father', 'MURUGAN A/L KESAVAN'))
        self.assertEqual(chk['member'], 'father')
        self.assertEqual(chk['name'], 'MURUGAN A/L KESAVAN')
        self.assertEqual(chk['nric'], '030303-01-1234')
        self.assertEqual(chk['name_status'], 'match')
        self.assertTrue(chk['readable'])

    def test_brother_shared_patronymic_matches(self):
        chk = student_income_ic_check(self._doc('brother', 'RAJESH A/L MURUGAN'))
        self.assertEqual(chk['name_status'], 'match')

    def test_sibling_disjoint_name_mismatches(self):
        chk = student_income_ic_check(self._doc('sister', 'PRIYA A/P STRANGER'))
        self.assertEqual(chk['name_status'], 'mismatch')

    def test_unreadable_ic(self):
        chk = student_income_ic_check(self._doc('father', '', error='blurry'))
        self.assertFalse(chk['readable'])
        self.assertEqual(chk['name_status'], 'pending')


# ── Utility-bill facts (current / reasonable / outstanding / name note) ────────
import datetime  # noqa: E402 — import kept beside the tests that use it

from apps.scholarship.income_engine import (  # noqa: E402 — import kept beside the tests that use it
    _parse_billing_month, _utility_currency, _bill_month_label, utility_reasonable, utility_check,
    _utility_name_unrelated, utility_holder_unknown, utility_address_mismatch,
    slip_epf_divergence, _reconciled_holder_name, _arrears_amount,
    earner_monthly_income, _epf_monthly_salary, _salary_monthly_amount,
    income_headroom, declared_amount, has_valid_str, has_income_support_doc,
    epf_confirms_unemployment, unemployment_status, unemployed_members,
    unemployment_detail_gap, unemployment_epf_gap, unemployment_corroborated_members,
    household_status_gaps, member_income_status, household_size_shortfall,
    _described_household_count,
    member_is_informal, informal_income_members, informal_income_detail_gap,
    employed_epf_members, sibling_school_detail_unknown, sibling_tertiary_funding_unknown,
    utility_bill_recheck, high_utility_expense_context, _utility_name_unrelated,
    informal_income_context,
)
import datetime as _dt


class _FakeQS(list):
    def order_by(self, *a, **k):
        return self

    def first(self):
        return self[0] if self else None

    def exists(self):
        return bool(self)


class _FakeDocs:
    def __init__(self, docs):
        self._docs = docs

    def filter(self, doc_type=None, **kw):
        return _FakeQS([d for d in self._docs if d.doc_type == doc_type])


def _bill(doc_type, fields=None, address_match='', name='', verdict='ok'):
    # `verdict` seeds vision_fields['student_verdict'] — V1: has_income_support_doc now
    # requires a REAL read ('ok'), so a genuine support doc defaults to 'ok'; pass
    # verdict='wrong_doc' to model a blank/unreadable image that must NOT clear the gap.
    if doc_type == 'income_support_doc':              # 2A (#374): a fixture letter is an approved one
        from apps.scholarship.tests.factories import APPROVED_INFORMAL_FIELDS
        fields = {**APPROVED_INFORMAL_FIELDS, **(fields or {})}
    return SimpleNamespace(doc_type=doc_type,
                           vision_fields={'fields': fields or {}, 'student_verdict': verdict},
                           vision_address_match=address_match, vision_name=name)


def _app(docs, household_size=4, student_name=''):
    app = SimpleNamespace(profile=SimpleNamespace(household_size=household_size, name=student_name))
    app.documents = _FakeDocs(docs)
    for d in docs:
        d.application = app
    return app


class TestEpfMonthlySalary(SimpleTestCase):
    def test_max_formula_agrees_below_5000(self):
        # n=5 months; salary RM1,700 → employer 13% = 1105 total, employee 11% = 935 total;
        # both terms reverse to 1700, max() = 1700.
        f = {'employer_contribution_total': 'RM1105.00', 'employee_contribution_total': 'RM935.00',
             'months_counted': '5'}
        self.assertAlmostEqual(_epf_monthly_salary(f), 1700.0, places=0)

    def test_max_picks_employee_term_above_5000(self):
        # Above RM5,000 the employer share is 12% (we hardcode 13%), so the employer term
        # UNDER-states; the employee-via-11% term stays exact and max() selects it. Salary 6000,
        # 1 month: employer 12% = 720, employee 11% = 660 → max(720/.13=5538, 660/.11=6000)=6000.
        f = {'employer_contribution_total': 'RM720.00', 'employee_contribution_total': 'RM660.00',
             'months_counted': '1'}
        self.assertAlmostEqual(_epf_monthly_salary(f), 6000.0, places=0)

    def test_unemployed_when_employer_number_all_zeros(self):
        self.assertEqual(_epf_monthly_salary({'employer_number': '000000000',
                                              'employee_contribution_total': 'RM935', 'months_counted': '5'}), 0.0)

    def test_legacy_fallback_uses_combined_contribution(self):
        # Records extracted before the split totals → old combined contribution ÷ 0.24.
        self.assertAlmostEqual(_epf_monthly_salary({'avg_monthly_contribution': 'RM434.00'}),
                               round(434.0 / 0.24, 2))
        self.assertAlmostEqual(_epf_monthly_salary({'monthly_contribution': 'RM460.00'}),
                               round(460.0 / 0.24, 2))

    def test_none_when_nothing_usable(self):
        self.assertIsNone(_epf_monthly_salary({'employee_contribution_total': '', 'monthly_contribution': ''}))

    def test_an_IN_HOUSE_parsed_statement_gets_the_exact_formula_td317(self):
        # The in-house KWSP parser now emits the split totals too. The fixture's rows are
        # Majikan 221 + 250 = 471 and Ahli 187 + 210 = 397 over 2 months, so the exact formula
        # is max(471 / 0.26, 397 / 0.22) = max(1811.54, 1804.55) = 1811.54 — NOT the legacy
        # combined (408 + 460) / 2 / 0.24 = 1808.33 the statement read before TD-317.
        from apps.scholarship.doc_parse import parse_by_labels
        from apps.scholarship.tests.test_doc_parse import _KWSP
        self.assertEqual(_epf_monthly_salary(parse_by_labels('epf', _KWSP)), 1811.54)
        # OCR-first S6 review round 2 (M1): total-only rows no longer lock (a lone figure could be a
        # share), so the rules read gives no estimate and the AI read decides.
        totals_only = _KWSP.replace('221.00 187.00 408.00', '408.00').replace(
            '250.00 210.00 460.00', '460.00')
        self.assertIsNone(_epf_monthly_salary(parse_by_labels('epf', totals_only)))

    def test_epf_estimate_uses_max_formula(self):
        app = _app([_bill('epf', {'employer_contribution_total': 'RM1105', 'months_counted': '5',
                                  'employee_contribution_total': 'RM935'})])
        amt, src = earner_monthly_income(app, 'father')
        self.assertEqual(src, 'epf_estimate')
        self.assertAlmostEqual(amt, 1700.0, places=0)


class TestSalaryMonthlyAmount(SimpleTestCase):
    def test_consistent_read_uses_gross(self):
        self.assertEqual(_salary_monthly_amount({'gross_income': 'RM5300.00',
                                                 'net_income': 'RM4856.75'}), 5300.0)

    def test_gross_only(self):
        self.assertEqual(_salary_monthly_amount({'gross_income': 'RM3000'}), 3000.0)

    def test_net_only_when_no_gross(self):
        self.assertEqual(_salary_monthly_amount({'net_income': 'RM2400'}), 2400.0)

    def test_ytd_annualised_preferred_over_single_month(self):
        # #13: a single month (RM3,800) under-states a job with variable O/T — YTD ÷ 12 is the
        # representative monthly (84,774.59 ÷ 12 ≈ 7,064.55).
        self.assertAlmostEqual(
            _salary_monthly_amount({'gross_income': 'RM3,800', 'gross_income_ytd': 'RM84,774.59'}),
            round(84774.59 / 12, 2), places=2)

    def test_ytd_not_used_when_it_would_deflate(self):
        # A mis-read / partial YTD lower than the single month must NOT deflate the figure.
        self.assertEqual(
            _salary_monthly_amount({'gross_income': 'RM3000', 'gross_income_ytd': 'RM12000'}), 3000.0)

    def test_ytd_alone_is_unusable(self):
        # Code-health S1 #3 regression: a YTD with NO readable monthly cell must return None
        # ('verify at interview'), never YTD ÷ 12 — a January slip's YTD is ~1 month of pay,
        # so dividing by 12 understates income up to 12× (RM3,800 actual → RM317 "monthly" →
        # a false B40 green on the per-capita gate).
        self.assertIsNone(_salary_monthly_amount({'gross_income_ytd': 'RM3,800'}))
        # Same with an unparseable (not merely absent) monthly cell.
        self.assertIsNone(_salary_monthly_amount(
            {'gross_income': 'illegible', 'gross_income_ytd': 'RM3,800'}))

    def test_net_over_gross_is_rejected(self):
        # #66: a hand-written voucher whose ruled ringgit|sen columns were concatenated —
        # the RM326.00 EPF deduction read as gross '32600', RM343.25 deductions as net
        # '34325'. net > gross is impossible on a real payslip → don't trust the amount.
        self.assertIsNone(_salary_monthly_amount({'gross_income': '32600', 'net_income': '34325'}))

    def test_garbled_slip_makes_income_unknown(self):
        # The knock-on: the per-capita driver returns unknown, so income → verify-at-interview
        # instead of asserting a false (100x-inflated) figure over the B40 line.
        app = _app([_bill('salary_slip', {'gross_income': '32600', 'net_income': '34325'})])
        amt, src = earner_monthly_income(app, 'father')
        self.assertIsNone(amt)
        self.assertEqual(src, 'unknown')


class TestIncomeHeadroom(SimpleTestCase):
    """Margin-graded B40 confidence for the salary route (str-proof-spec.md §7.1)."""
    def _hh(self, *, gross=None, ytd=None, size=4, members=('father',)):
        f = {}
        if gross is not None:
            f['gross_income'] = str(gross)
        if ytd is not None:
            f['gross_income_ytd'] = str(ytd)
        app = _app([_bill('salary_slip', f)], household_size=size)
        app.cohort = SimpleNamespace(income_ceiling=5860, per_capita_ceiling=1584)
        return income_headroom(app, list(members))

    def test_far_under_line_is_probable(self):
        # SARA-like: RM687.50/mo pension, household 6 → breach-room ≈ RM8,816 (an undeclared earner
        # would need an implausible wage to breach) → highly probable B40.
        band, ctx = self._hh(gross=687.50, size=6)
        self.assertEqual(band, 'probable')
        self.assertGreater(ctx['breach_room'], 1584)

    def test_near_line_thin_headroom_is_unsure(self):
        # #13-like: annualised ~RM7,064 (YTD 84,774.59 ÷ 12), household 5 → per-capita ~1,413 (under
        # the line) but breach-room ≈ RM856 — an undeclared earner could plausibly breach → unsure.
        band, ctx = self._hh(gross=3800, ytd=84774.59, size=5)
        self.assertEqual(band, 'unsure')
        self.assertEqual(ctx['per_capita'], round(84774.59 / 12 / 5))  # annualised drove it
        self.assertLess(ctx['breach_room'], 1584)

    def test_over_line_is_over(self):
        # per-capita 3,000 > 1,584 AND gross 12,000 > 5,860 → above B40 (never auto-rejected).
        band, _ = self._hh(gross=12000, size=4)
        self.assertEqual(band, 'over')

    def test_income_unreadable_is_unknown(self):
        band, _ = self._hh(gross=None, size=4)
        self.assertEqual(band, 'unknown')

    def test_no_household_size_is_unknown(self):
        band, _ = self._hh(gross=2000, size=None)
        self.assertEqual(band, 'unknown')


class TestIncomeHeadroomMatchesTheGate(SimpleTestCase):
    """TD-771 (owner ruling, 26 Nov 2026): the officer band says 'over' exactly when the gate
    (`criteria.income_ok`) refuses - income passes on EITHER the gift's household line OR its
    per-person line. Ruling A (owner, 27 Nov 2026): ON either line passes; 1 sen above fails.
    The lines are each gift's own."""

    def _band(self, gross, size, cohort):
        app = _app([_bill('salary_slip', {'gross_income': str(gross)})], household_size=size)
        app.cohort = cohort
        return income_headroom(app, ['father'])[0]

    def _gate_ok(self, gross, size, cohort):
        from apps.scholarship import criteria
        profile = SimpleNamespace(receives_str=False, household_income=gross, household_size=size)
        return criteria.income_ok(profile, criteria.section(criteria.tree_of(cohort), 'income'))[0]

    def _check(self, cohort, cases):
        for gross, size, want in cases:
            with self.subTest(gross=gross, size=size):
                band = self._band(gross, size, cohort)
                self.assertEqual(band == 'over', want == 'over', band)
                self.assertEqual(band == 'over', not self._gate_ok(gross, size, cohort))
                if want != 'any':
                    self.assertEqual(band, want)

    def test_ruling_a_intake_1_five_people_on_7920_passes(self):
        # RM7,920 / 5 = RM1,584: exactly ON the per-person line (ruling A: met) and above RM5,860.
        # 1 sen per person above (RM7,920.05) is over.
        intake_1 = SimpleNamespace(income_ceiling=5860, per_capita_ceiling=1584)
        self._check(intake_1, [(7920, 5, 'unsure'), (7919, 5, 'unsure'), (7920.05, 5, 'over'),
                               (7921, 5, 'over')])

    def test_on_the_per_person_line_has_zero_headroom_not_negative(self):
        # Ruling A, the headroom side: ON the line is a pass with exactly RM0 of room left; 1 sen
        # per person above it is 'over'. Below the line the room is positive.
        intake_1 = SimpleNamespace(income_ceiling=5860, per_capita_ceiling=1584)
        for gross, size, band, room in ((7920, 5, 'unsure', 0), (7919, 5, 'unsure', 1), (6336, 4, 'unsure', 0)):
            with self.subTest(gross=gross, size=size):
                app = _app([_bill('salary_slip', {'gross_income': str(gross)})], household_size=size)
                app.cohort = intake_1
                got_band, ctx = income_headroom(app, ['father'])
                self.assertEqual((got_band, ctx['breach_room']), (band, room))
        self.assertEqual(self._band(7920.05, 5, intake_1), 'over')

    def test_household_line_passes_on_the_line(self):
        # Two people: the household line (RM5,860) is the more generous one.
        intake_1 = SimpleNamespace(income_ceiling=5860, per_capita_ceiling=1584)
        self._check(intake_1, [(5859, 2, 'unsure'), (5860, 2, 'unsure'), (5861, 2, 'over')])

    def test_per_person_line_passes_on_the_line(self):
        # Intake 5's own lines (RM5,860 / RM900): 7 people on RM6,300 is RM900 each, ON the line
        # (ruling A: passes); RM6,300.07 is 1 sen each above it.
        intake_5 = SimpleNamespace(income_ceiling=5860, per_capita_ceiling=900)
        self._check(intake_5, [(6299, 7, 'any'), (6300, 7, 'any'), (6300.07, 7, 'over'),
                               (6301, 7, 'over')])

    def test_a_gift_with_only_the_per_person_line(self):
        pc_only = SimpleNamespace(income_ceiling=None, per_capita_ceiling=1584)
        self._check(pc_only, [(6335, 4, 'unsure'), (6336, 4, 'unsure'), (6336.04, 4, 'over'),
                              (6337, 4, 'over'), (1000, 4, 'probable')])

    def test_a_gift_with_only_the_household_line_is_judged_on_that_line(self):
        # Criteria S3a (owner, 26 Nov 2026): no per-person line - the band is judged on the
        # household line alone (it used to read 'unknown'). ON the line passes, as the gate.
        # Thin yardstick = the line's share per person: RM5,860 / 4 = RM1,465.
        gross_only = SimpleNamespace(income_ceiling=5860, per_capita_ceiling=None)
        self._check(gross_only, [(5859, 4, 'unsure'), (5860, 4, 'unsure'), (5861, 4, 'over'),
                                 (4396, 4, 'unsure'), (4395, 4, 'probable'), (1000, 4, 'probable')])

    def test_a_one_line_gift_quotes_only_its_own_line(self):
        # The officer copy's per-person figure is never 0 / a line the gift lacks.
        gross_only = SimpleNamespace(income_ceiling=5860, per_capita_ceiling=None)
        app = _app([_bill('salary_slip', {'gross_income': '8000'})], household_size=4)
        app.cohort = gross_only
        band, ctx = income_headroom(app, ['father'])
        self.assertEqual((band, ctx['per_capita_ceiling'], ctx['gross_ceiling']), ('over', 1465, 5860))
        pc_only = SimpleNamespace(income_ceiling=None, per_capita_ceiling=1180)
        app.cohort = pc_only
        band, ctx = income_headroom(app, ['father'])
        self.assertEqual((band, ctx['per_capita_ceiling'], ctx['gross_ceiling']), ('over', 1180, 0))

    def test_no_line_at_all_is_still_unknown(self):
        nothing = SimpleNamespace(income_ceiling=None, per_capita_ceiling=None)
        self.assertEqual(self._band(2000, 4, nothing), 'unknown')

    def test_the_lines_are_read_from_the_stored_tree(self):
        # A stored tree wins over the columns: its per-person line RM1,000 makes 5 on RM5,001
        # (RM1,000.20 each, above the line) 'over' once the household line RM4,000 is also failed.
        # 5 on RM5,000 is ON that line, which passes (ruling A).
        import json
        from apps.scholarship import criteria
        columns = SimpleNamespace(income_ceiling=5860, per_capita_ceiling=1584)
        tree = criteria.from_legacy(SimpleNamespace(**dict(vars(cohort_defaults()), income_ceiling=4000,
                                                           per_capita_ceiling=1000)))
        stored = SimpleNamespace(**dict(vars(columns), criteria=json.loads(json.dumps(tree))))
        self.assertEqual(self._band(5000, 5, columns), 'probable')
        self.assertEqual(self._band(5001, 5, stored), 'over')
        self.assertFalse(self._gate_ok(5001, 5, stored))
        self.assertNotEqual(self._band(5000, 5, stored), 'over')
        self.assertTrue(self._gate_ok(5000, 5, stored))


class TestThinMarginIsTheGiftsOwnLine(SimpleTestCase):
    """Criteria S3a (owner, 26 Nov 2026): the 'thin' margin (breach room under which the band is
    'unsure', not 'probable') is the gift's own per-person line, not a universal RM1,584. Each
    live intake's line, at the boundary, for a household of 4: the breach room is the more
    generous line (RM5,860, or 4 x RM1,584 = RM6,336 on intake 1) less the household's income;
    thin exactly when it is under the intake's per-person line."""

    INTAKES = {1: 1584, 3: 1180, 4: 1000, 5: 900}

    def _band(self, gross, pc_line):
        app = _app([_bill('salary_slip', {'gross_income': str(gross)})], household_size=4)
        app.cohort = SimpleNamespace(income_ceiling=5860, per_capita_ceiling=pc_line)
        return income_headroom(app, ['father'])

    def test_each_intake_thin_margin_is_its_own_per_person_line(self):
        for intake, line in self.INTAKES.items():
            on_the_margin = max(5860, 4 * line) - line   # breach room == the line: not thin
            for gross, want in ((on_the_margin, 'probable'), (on_the_margin + 1, 'unsure'),
                                (on_the_margin - 1, 'probable')):
                with self.subTest(intake=intake, gross=gross):
                    band, ctx = self._band(gross, line)
                    self.assertEqual(band, want)
                    self.assertEqual(ctx['per_capita_ceiling'], line)

    def test_intake_5_no_longer_reads_thin_on_the_old_universal_yardstick(self):
        # Breach room RM1,000: under the old RM1,584 it was 'unsure'; intake 5's line is RM900.
        self.assertEqual(self._band(4860, 900)[0], 'probable')
        self.assertEqual(self._band(5336, 1584)[0], 'unsure')   # intake 1: room RM1,000 < RM1,584


def cohort_defaults():
    from apps.scholarship.tests.test_criteria import cohort
    return cohort()


class TestDeclaredIncome(SimpleTestCase):
    """Phase 2A — a working member's DECLARED informal income: accepted on a valid STR (the
    means-test) or a supporting doc, else UNPROVEN → income stays Unsure until evidence lands."""

    def _str_doc(self):
        # A valid (approved, dateless → 'unconfirmed') STR — enough for has_valid_str.
        return _bill('str', {'status': 'Lulus', 'recipient_name': '', 'recipient_nric': '',
                             'year': '', 'amount': '', 'source_type': ''})

    def _salary_app(self, *, declared=None, docs=(), earner=''):
        app = _app(list(docs))
        app.income_route = 'salary'
        app.income_earner = earner
        app.income_declared = declared or {}
        app.income_working_members = list((declared or {}).keys())
        app.cohort = SimpleNamespace(year=2026, income_ceiling=5860, per_capita_ceiling=1584)
        return app

    def test_declared_amount_reads_positive_int(self):
        self.assertEqual(declared_amount(self._salary_app(declared={'father': 1500}), 'father'), 1500)

    def test_declared_zero_or_garbage_is_none(self):
        self.assertIsNone(declared_amount(self._salary_app(declared={'father': 0}), 'father'))
        self.assertIsNone(declared_amount(self._salary_app(declared={'father': 'abc'}), 'father'))
        self.assertIsNone(declared_amount(self._salary_app(declared={}), 'father'))

    def test_valid_str_accepts_declared(self):
        app = self._salary_app(declared={'father': 1500}, docs=[self._str_doc()])
        self.assertTrue(has_valid_str(app))
        self.assertEqual(earner_monthly_income(app, 'father'), (1500.0, 'declared_str'))

    def test_support_doc_accepts_declared_when_no_str(self):
        app = self._salary_app(declared={'father': 1500}, docs=[_bill('income_support_doc', {})])
        self.assertFalse(has_valid_str(app))
        self.assertEqual(earner_monthly_income(app, 'father'), (1500.0, 'declared_evidenced'))

    def test_unproven_declared_returns_none(self):
        amt, src = earner_monthly_income(self._salary_app(declared={'father': 1500}), 'father')
        self.assertIsNone(amt)
        self.assertEqual(src, 'declared_unproven')

    def test_salary_slip_beats_declared(self):
        app = self._salary_app(declared={'father': 1500},
                               docs=[_bill('salary_slip', {'gross_income': 'RM3000'})])
        self.assertEqual(earner_monthly_income(app, 'father'), (3000.0, 'salary'))

    def test_rejected_str_is_not_valid_str(self):
        # A rejected STR is not a means-test → a declared amount still needs its own evidence.
        rejected = _bill('str', {'status': 'Ditolak', 'source_type': 'semakan_status', 'year': '2026'})
        app = self._salary_app(declared={'father': 1500}, docs=[rejected])
        self.assertFalse(has_valid_str(app))
        self.assertEqual(earner_monthly_income(app, 'father')[1], 'declared_unproven')

    # ⚠ THE FIVE ``declared_income_gaps`` ROWS THAT SAT HERE MOVED, they were not dropped
    # (TD-262 F2). The gap now asks ``income_shown`` whether the member's income is already
    # carried another way, and that question deserves REAL documents rather than the
    # ``SimpleNamespace`` stand-ins this file is built on. Every one has a named counterpart on
    # the H5 factory in ``test_income_declared_gaps.py``: a valid STR short-circuit, an
    # unproven declared amount, a gap cleared by a letter, a gap NOT cleared by a letter that
    # never read, and the non-salary route — beside the rows that pin the fix itself.

    def test_blank_support_doc_does_not_accept_declared(self):
        # V1 (finding #2): a blank/wrong image uploaded as income_support_doc read nothing
        # (student_verdict='wrong_doc') — it must NOT prove the declared informal income.
        app = self._salary_app(declared={'father': 1500},
                               docs=[_bill('income_support_doc', {}, verdict='wrong_doc')])
        self.assertFalse(has_income_support_doc(app, 'father'))
        self.assertEqual(earner_monthly_income(app, 'father'), (None, 'declared_unproven'))


class TestUnemploymentDetail(SimpleTestCase):
    """Phase 2B (P7) — unemployment corroboration (EPF) + reason/since detail gaps. Soft throughout."""

    def _app_unemployed(self, *, member='father', occ='unemployed', epf=None, nonearning=None):
        app = _app([_bill('epf', epf)] if epf is not None else [])
        app.income_route = 'salary'
        app.father_occupation = occ if member == 'father' else ''
        app.mother_occupation = occ if member == 'mother' else ''
        app.other_family_members = ([{'role': member, 'occupation': occ}]
                                    if member in ('guardian', 'brother', 'sister') else [])
        app.income_nonearning = nonearning or {}
        return app

    def test_all_zeros_employer_confirms(self):
        self.assertTrue(epf_confirms_unemployment(
            self._app_unemployed(epf={'employer_number': '000000000'}), 'father'))

    def test_recent_contribution_not_confirmed(self):
        app = self._app_unemployed(epf={'employer_number': '123456789', 'last_contribution': 'May 2026'})
        self.assertFalse(epf_confirms_unemployment(app, 'father', today=_dt.date(2026, 6, 1)))

    def test_lapsed_last_contribution_confirms(self):
        app = self._app_unemployed(epf={'employer_number': '123456789', 'last_contribution': 'Jan 2026'})
        self.assertTrue(epf_confirms_unemployment(app, 'father', today=_dt.date(2026, 6, 1)))

    def test_statement_date_not_used_for_age(self):
        # statement_date is the issue date, not a contribution date → must NOT confirm on its own.
        app = self._app_unemployed(epf={'employer_number': '123456789', 'statement_date': 'Jan 2020'})
        self.assertFalse(epf_confirms_unemployment(app, 'father', today=_dt.date(2026, 6, 1)))

    def test_no_epf_not_confirmed(self):
        self.assertFalse(epf_confirms_unemployment(self._app_unemployed(), 'father'))

    def test_unemployed_members_reads_roster(self):
        self.assertEqual(unemployed_members(self._app_unemployed(member='mother')), ['mother'])
        self.assertEqual(unemployed_members(self._app_unemployed(member='brother')), ['brother'])
        self.assertEqual(unemployed_members(self._app_unemployed(occ='gov')), [])

    def test_detail_gap_and_status(self):
        app = self._app_unemployed()
        self.assertTrue(unemployment_detail_gap(app))
        st = unemployment_status(app, 'father')
        self.assertTrue(st['unemployed'])
        self.assertFalse(st['has_detail'])
        app.income_nonearning = {'father': {'reason': 'retrenched', 'since': '2025-03'}}
        self.assertFalse(unemployment_detail_gap(app))
        self.assertTrue(unemployment_status(app, 'father')['has_detail'])

    def test_epf_gap_and_corroborated(self):
        self.assertTrue(unemployment_epf_gap(self._app_unemployed()))          # unemployed, no EPF
        app = self._app_unemployed(epf={'employer_number': '000000000'})
        self.assertFalse(unemployment_epf_gap(app))
        self.assertEqual(unemployment_corroborated_members(app), ['father'])

    def test_employed_member_has_no_gaps(self):
        app = self._app_unemployed(occ='gov')
        self.assertFalse(unemployment_detail_gap(app))
        self.assertFalse(unemployment_epf_gap(app))
        self.assertEqual(unemployment_corroborated_members(app), [])


class TestHouseholdCompleteness(SimpleTestCase):
    """Phase 2C — income-proof gaps generalised to all roster earners (P2) + the household-size
    over-count consistency signal (P4) + the D4 guard (a studying sibling is never an earner)."""

    def _roster(self, *, father='', mother='', others=None, docs=(), size=4,
                siblings_school=0, siblings_tertiary=0):
        app = _app(list(docs), household_size=size)
        app.income_route = 'salary'
        app.father_occupation = father
        app.mother_occupation = mother
        app.other_family_members = others or []
        app.siblings_in_school = siblings_school
        app.siblings_in_tertiary = siblings_tertiary
        return app

    # ── P2: proof gaps across the whole household ──
    def test_working_guardian_surfaces_proof(self):
        # No income docs on file (the fake QS can't tell members apart, so we avoid a shared slip):
        # a working guardian with no evidence → a proof gap, alongside the earning parent's.
        app = self._roster(father='gov', mother='homemaker',
                           others=[{'role': 'guardian', 'occupation': 'driver'}])
        gaps = household_status_gaps(app)
        self.assertIn({'member': 'guardian', 'need': 'proof'}, gaps)
        self.assertIn({'member': 'father', 'need': 'proof'}, gaps)

    def test_non_earning_member_no_gap(self):
        app = self._roster(father='gov', mother='homemaker',
                           others=[{'role': 'guardian', 'occupation': 'retired'}],
                           docs=[_bill('salary_slip', {'gross_income': 'RM1500'})])
        self.assertEqual([g for g in household_status_gaps(app) if g['member'] == 'guardian'], [])

    def test_blank_parent_is_status_gap_only_parents(self):
        app = self._roster(father='', mother='homemaker',
                           others=[{'role': 'brother', 'occupation': 'hawker'}])
        gaps = household_status_gaps(app)
        self.assertIn({'member': 'father', 'need': 'status'}, gaps)     # blank parent → status
        self.assertIn({'member': 'brother', 'need': 'proof'}, gaps)     # other-member → proof only
        self.assertEqual(member_income_status(app, 'brother'), 'need_proof')

    # ── Request #864: a studying sibling on 'other' is not chased for a payslip ──
    def _member_gaps(self, app, member):
        return [g for g in household_status_gaps(app) if g['member'] == member]

    def test_864_sister_other_with_tertiary_sibling_no_proof_gap(self):
        app = self._roster(father='gov', mother='homemaker', siblings_tertiary=1,
                           others=[{'role': 'sister', 'occupation': 'other'}])
        self.assertEqual(self._member_gaps(app, 'sister'), [])

    def test_864_brother_other_with_school_siblings_no_proof_gap(self):
        app = self._roster(father='gov', mother='homemaker', siblings_school=2,
                           others=[{'role': 'brother', 'occupation': 'other'}])
        self.assertEqual(self._member_gaps(app, 'brother'), [])

    def test_864_brother_other_no_studying_sibling_still_asked(self):
        for count in (0, None):
            with self.subTest(count=count):
                app = self._roster(father='gov', mother='homemaker',
                                   siblings_school=count, siblings_tertiary=count,
                                   others=[{'role': 'brother', 'occupation': 'other'}])
                self.assertEqual(self._member_gaps(app, 'brother'),
                                 [{'member': 'brother', 'need': 'proof'}])

    def test_864_brother_other_double_without_counter_columns_still_asked(self):
        app = self._roster(father='gov', mother='homemaker',
                           others=[{'role': 'brother', 'occupation': 'other'}])
        del app.siblings_in_school, app.siblings_in_tertiary
        self.assertEqual(self._member_gaps(app, 'brother'),
                         [{'member': 'brother', 'need': 'proof'}])

    def test_864_brother_formal_job_with_tertiary_sibling_still_asked(self):
        app = self._roster(father='gov', mother='homemaker', siblings_tertiary=1,
                           others=[{'role': 'brother', 'occupation': 'factory'}])
        self.assertEqual(self._member_gaps(app, 'brother'),
                         [{'member': 'brother', 'need': 'proof'}])

    def test_864_parent_and_guardian_other_unchanged(self):
        app = self._roster(father='other', mother='homemaker', siblings_tertiary=1,
                           others=[{'role': 'guardian', 'occupation': 'other'}])
        self.assertEqual(member_income_status(app, 'father'), 'need_proof')
        self.assertEqual(member_income_status(app, 'guardian'), 'need_proof')
        self.assertIn({'member': 'father', 'need': 'proof'}, household_status_gaps(app))
        self.assertIn({'member': 'guardian', 'need': 'proof'}, household_status_gaps(app))

    def test_864_member_income_status_itself_unchanged(self):
        # The rule lives in household_status_gaps only; the shared status read stays as it was.
        app = self._roster(father='gov', mother='homemaker', siblings_tertiary=1,
                           others=[{'role': 'sister', 'occupation': 'other'}])
        self.assertEqual(member_income_status(app, 'sister'), 'need_proof')

    # #864 review (D1): the rule reads EVERY listed brother or sister of a role, not just the first.
    # One entry with a real earning job code keeps the ask, whatever the list order.
    def test_864_one_working_brother_still_asked_in_either_order(self):
        student = {'role': 'brother', 'occupation': 'other'}
        worker = {'role': 'brother', 'occupation': 'factory'}
        for others in ([student, worker], [worker, student]):
            with self.subTest(order=[m['occupation'] for m in others]):
                app = self._roster(father='gov', mother='homemaker', siblings_school=1,
                                   others=others)
                self.assertEqual(self._member_gaps(app, 'brother'),
                                 [{'member': 'brother', 'need': 'proof'}])

    def test_864_one_working_sister_still_asked_in_either_order(self):
        student = {'role': 'sister', 'occupation': 'other'}
        worker = {'role': 'sister', 'occupation': 'factory'}
        for others in ([student, worker], [worker, student]):
            with self.subTest(order=[m['occupation'] for m in others]):
                app = self._roster(father='gov', mother='homemaker', siblings_tertiary=1,
                                   others=others)
                self.assertEqual(self._member_gaps(app, 'sister'),
                                 [{'member': 'sister', 'need': 'proof'}])

    def test_864_every_listed_sibling_on_other_not_asked(self):
        for role in ('brother', 'sister'):
            with self.subTest(role=role):
                app = self._roster(father='gov', mother='homemaker', siblings_school=1,
                                   others=[{'role': role, 'occupation': 'other'},
                                           {'role': role, 'occupation': 'other'}])
                self.assertEqual(self._member_gaps(app, role), [])

    def test_864_other_beside_a_non_earning_sibling_not_asked_in_either_order(self):
        # The only possible earner is the 'other' entry, the one #864 reads as studying; the rest
        # are recorded as not earning. Before #864 the answer hung on the list order.
        for code in ('unemployed', 'homemaker', 'retired', 'unable', 'deceased', 'no_contact'):
            student = {'role': 'brother', 'occupation': 'other'}
            idle = {'role': 'brother', 'occupation': code}
            for others in ([student, idle], [idle, student]):
                with self.subTest(order=[m['occupation'] for m in others]):
                    app = self._roster(father='gov', mother='homemaker', siblings_school=1,
                                       others=others)
                    self.assertEqual(self._member_gaps(app, 'brother'), [])

    def test_864_other_beside_a_blank_sibling_still_asked(self):
        # A blank occupation is not known to be non-earning, so it never silences the ask.
        app = self._roster(father='gov', mother='homemaker', siblings_school=1,
                           others=[{'role': 'brother', 'occupation': 'other'},
                                   {'role': 'brother', 'occupation': ''}])
        self.assertEqual(self._member_gaps(app, 'brother'),
                         [{'member': 'brother', 'need': 'proof'}])

    # ── P4: household-size over-count signal ──
    def test_overcount_flags(self):
        app = self._roster(father='gov', mother='homemaker', size=4,
                           siblings_school=1, siblings_tertiary=1)  # 1+1+1+1+1 = 5 described > 4
        self.assertEqual(household_size_shortfall(app), {'described': 5, 'size': 4})

    def test_match_or_larger_no_flag(self):
        base = dict(father='gov', mother='homemaker', siblings_school=1, siblings_tertiary=1)  # 5
        self.assertIsNone(household_size_shortfall(self._roster(size=5, **base)))
        self.assertIsNone(household_size_shortfall(self._roster(size=8, **base)))  # bigger = benign

    def test_deceased_not_counted(self):
        # father deceased → not a household head; student+mother = 2, size 2 → no over-count.
        self.assertIsNone(household_size_shortfall(
            self._roster(father='deceased', mother='homemaker', size=2)))

    def test_no_size_no_flag(self):
        self.assertIsNone(household_size_shortfall(self._roster(father='gov', size=None)))

    # ── D4: a studying sibling is never an earner, always a denominator head ──
    def test_studying_sibling_never_earner(self):
        from apps.scholarship.family import earning_members
        app = self._roster(father='gov', siblings_tertiary=2)   # 2 siblings via the stepper
        self.assertNotIn('brother', earning_members(app))
        self.assertNotIn('sister', earning_members(app))
        # …but they DO count toward the described household size (student + father + 2 siblings).
        self.assertEqual(_described_household_count(app), 4)


class TestInformalEarners(SimpleTestCase):
    """Owner 2026-07-08 — informal / self-employed earners (fisherman, hawker, e-hailing…) have no
    payslip / EPF, so the engine must not demand one: employed_epf_members skips them, and an
    unevidenced informal earner surfaces informal_income_detail_gap (the ask-first clarify)."""

    def _app_occ(self, *, father='', mother='', others=None, docs=(), declared=None):
        app = _app(list(docs))
        app.father_occupation = father
        app.mother_occupation = mother
        app.other_family_members = others or []
        app.income_declared = declared or {}
        app.income_route = 'salary'
        return app

    def test_member_is_informal_reads_taxonomy(self):
        self.assertTrue(member_is_informal(self._app_occ(father='fisherman'), 'father'))
        self.assertTrue(member_is_informal(self._app_occ(father='ehailing'), 'father'))
        self.assertFalse(member_is_informal(self._app_occ(father='gov'), 'father'))
        self.assertFalse(member_is_informal(self._app_occ(father='factory'), 'father'))

    def test_employed_epf_skips_informal(self):
        # A fisherman with a salary slip but no EPF → NO EPF request (informal, no KWSP).
        app = self._app_occ(father='fisherman', docs=[_bill('salary_slip', {'gross_income': 'RM800'})])
        self.assertEqual(employed_epf_members(app), [])

    def test_employed_epf_still_fires_for_formal(self):
        # A factory operator with a slip but no EPF → the standard EPF corroboration ask.
        app = self._app_occ(father='factory', docs=[_bill('salary_slip', {'gross_income': 'RM1500'})])
        self.assertEqual(employed_epf_members(app), ['father'])

    def test_employed_epf_reaches_a_working_sibling(self):
        # #117 side-finding: the loop was ('father', 'mother') ONLY, so a working sister/brother/
        # guardian with a slip but no EPF was never asked (their _MEMBER_EPF_CODE entries were
        # unreachable). A blank-tagged slip counts for the member; expect the sister to be asked.
        app = self._app_occ(father='', mother='',
                            others=[{'role': 'sister', 'occupation': 'factory'}],
                            docs=[_bill('salary_slip', {'gross_income': 'RM1500'})])
        self.assertEqual(employed_epf_members(app), ['sister'])

    def test_informal_gap_fires_without_doc_or_amount(self):
        app = self._app_occ(father='fisherman')
        self.assertEqual(informal_income_members(app), ['father'])
        self.assertTrue(informal_income_detail_gap(app))

    def test_informal_gap_quiet_once_amount_declared(self):
        # A declared amount routes to informal_work_detail instead → the ask-first gap steps aside.
        app = self._app_occ(father='fisherman', declared={'father': 900})
        self.assertFalse(informal_income_detail_gap(app))

    def test_informal_gap_quiet_when_documented(self):
        app = self._app_occ(father='fisherman', docs=[_bill('salary_slip', {'gross_income': 'RM800'})])
        self.assertEqual(informal_income_members(app), [])
        self.assertFalse(informal_income_detail_gap(app))

    def test_formal_earner_never_informal_gap(self):
        self.assertFalse(informal_income_detail_gap(self._app_occ(father='gov')))

    def test_informal_guardian_surfaces(self):
        app = self._app_occ(father='gov', others=[{'role': 'guardian', 'occupation': 'hawker'}])
        self.assertIn('guardian', informal_income_members(app))

    def test_context_names_member_and_job(self):
        # Owner 2026-07-08: the ask-first clarify carries the member + declared occupation label.
        ctx = informal_income_context(self._app_occ(father='driver'))
        self.assertEqual(ctx['members'], ['father'])
        self.assertEqual(ctx['jobs'], 'Driver (taxi / bus / lorry)')

    def test_context_lists_multiple_informal_members(self):
        app = self._app_occ(father='fisherman', others=[{'role': 'brother', 'occupation': 'odd_jobs'}])
        ctx = informal_income_context(app)
        self.assertEqual(ctx['members'], ['father', 'brother'])
        self.assertEqual(ctx['jobs'], 'Fisherman; Odd jobs / daily wage')

    def test_context_excludes_member_with_declared_amount(self):
        # A member who already declared an amount is handled by informal_work_detail, not here.
        ctx = informal_income_context(self._app_occ(father='driver', declared={'father': 900}))
        self.assertEqual(ctx['members'], [])


class TestSiblingClarifyGaps(SimpleTestCase):
    """Owner 2026-07-08 — a sibling in SCHOOL fires its own detail clarify, independent of the
    tertiary funding clarify (the #130 gap: only the tertiary sibling was ever asked about)."""

    def _app_siblings(self, *, school=0, tertiary=0):
        app = _app([])
        app.siblings_in_school = school
        app.siblings_in_tertiary = tertiary
        return app

    def test_school_sibling_fires(self):
        self.assertTrue(sibling_school_detail_unknown(self._app_siblings(school=1)))
        self.assertFalse(sibling_school_detail_unknown(self._app_siblings(school=0)))

    def test_tertiary_and_school_independent(self):
        both = self._app_siblings(school=1, tertiary=1)
        self.assertTrue(sibling_school_detail_unknown(both))
        self.assertTrue(sibling_tertiary_funding_unknown(both))
        # A school-only household never triggers the tertiary funding ask.
        self.assertFalse(sibling_tertiary_funding_unknown(self._app_siblings(school=2)))


class TestUtilityBillRecheck(SimpleTestCase):
    """Owner 2026-07-08 — per-bill re-upload when a bill is missing, stale (>3mo / undated), or
    unreadable (no address / no amount). BOTH bills required; a HARD address mismatch is NOT here."""

    TODAY = _dt.date(2026, 7, 8)

    def _b(self, dt, *, period='07/2026', address='12 Jln Mawar', amount='RM90'):
        return _bill(dt, {'billing_period': period, 'address': address, 'amount': amount,
                          'name': 'Priya'})

    def test_missing_both_flagged(self):
        self.assertEqual(utility_bill_recheck(_app([]), today=self.TODAY),
                         {'water_bill': 'missing', 'electricity_bill': 'missing'})

    def test_clean_current_no_flag(self):
        app = _app([self._b('water_bill', period='06/2026'), self._b('electricity_bill')])
        self.assertEqual(utility_bill_recheck(app, today=self.TODAY), {})

    def test_stale_bill_flagged(self):
        # Older than the 6-month ACCEPT window → still re-asked ('11/2025' is 8 months before Jul 2026).
        app = _app([self._b('water_bill', period='11/2025'), self._b('electricity_bill')])
        rc = utility_bill_recheck(app, today=self.TODAY)
        self.assertEqual(rc.get('water_bill'), 'stale')
        self.assertNotIn('electricity_bill', rc)

    def test_undated_bill_re_asked_once_then_accepted(self):
        # Owner 2026-07-09 (#130): an undated but otherwise-clean bill is re-asked ONCE (a single
        # undated attempt on file) then ACCEPTED — a water bill with no parseable period must not loop.
        one = _app([self._b('water_bill', period=''), self._b('electricity_bill')])
        self.assertEqual(utility_bill_recheck(one, today=self.TODAY).get('water_bill'), 'undated')
        # A second undated-but-clean water bill on file → accepted (no longer re-asked).
        two = _app([self._b('water_bill', period=''), self._b('water_bill', period=''),
                    self._b('electricity_bill')])
        self.assertNotIn('water_bill', utility_bill_recheck(two, today=self.TODAY))

    def test_bill_within_accept_window_accepted_but_chip_ageing(self):
        # Owner 2026-07-09/-10: we ASK for a bill within 3 months, but a DATED bill within ~6 months is
        # ACCEPTED without re-looping — a student who can only produce a slightly older bill isn't
        # trapped. '02/2026' is ~5 months before Jul 2026: no re-ask, and the officer chip reads the
        # amber 'ageing' tier (freshness stays visible without a red flag or a re-ask).
        wb = self._b('water_bill', period='02/2026')
        app = _app([wb, self._b('electricity_bill')])
        self.assertNotIn('water_bill', utility_bill_recheck(app, today=self.TODAY))
        self.assertEqual(utility_check(wb, self.TODAY)['current_status'], 'ageing')

    def test_unreadable_address_flagged(self):
        app = _app([self._b('water_bill', address=''), self._b('electricity_bill')])
        self.assertEqual(utility_bill_recheck(app, today=self.TODAY).get('water_bill'),
                         'address_unreadable')

    def test_unreadable_amount_flagged(self):
        app = _app([self._b('water_bill', amount=''), self._b('electricity_bill')])
        self.assertEqual(utility_bill_recheck(app, today=self.TODAY).get('water_bill'),
                         'amount_unreadable')


class TestUtilityNameAgainstRoster(SimpleTestCase):
    """Owner 2026-07-08 — a bill in the DECLARED father/mother name is NOT a stranger, even with no
    parent IC on file (the SIVAKUMAR A/L KALIAPPAN over-ask)."""

    def test_declared_father_name_is_related(self):
        app = _app([], student_name='Anand')
        app.father_name = 'SIVAKUMAR A/L KALIAPPAN'
        app.mother_name = ''
        app.other_family_members = []
        self.assertFalse(_utility_name_unrelated(app, 'SIVAKUMAR A/L KALIAPPAN'))

    def test_true_stranger_still_flags(self):
        app = _app([], student_name='Anand')
        app.father_name = 'SIVAKUMAR A/L KALIAPPAN'
        app.mother_name = ''
        app.other_family_members = []
        self.assertTrue(_utility_name_unrelated(app, 'RANDOM STRANGER BIN NOBODY'))


class TestHighUtilityContext(SimpleTestCase):
    def _app_bills(self, amt, *, size=3, income=1200):
        app = _app([_bill('water_bill', {'amount': amt}), _bill('electricity_bill', {'amount': amt})],
                   household_size=size)
        app.profile.household_income = income
        app.income_route = 'salary'
        return app

    def test_high_returns_amount_and_income(self):
        ctx = high_utility_expense_context(self._app_bills('RM200'))
        self.assertEqual(ctx['amount'], 400)
        self.assertEqual(ctx['income'], 1200)
        self.assertFalse(ctx['on_str'])

    def test_reasonable_returns_none(self):
        self.assertIsNone(high_utility_expense_context(self._app_bills('RM20')))


class TestBillingMonthParse(SimpleTestCase):
    def test_malay_month_name(self):
        self.assertEqual(_parse_billing_month('Mei 2026'), (2026, 5))

    def test_english_month_name(self):
        self.assertEqual(_parse_billing_month('April 2026'), (2026, 4))

    def test_numeric_mm_yyyy(self):
        self.assertEqual(_parse_billing_month('05/2026'), (2026, 5))

    def test_iso_yyyy_mm(self):
        self.assertEqual(_parse_billing_month('2026-05'), (2026, 5))

    def test_full_date_dd_mm_yyyy(self):
        # An LAP bill has no Tarikh Bil — the extractor dates it from the latest METER-READING date,
        # a full dd-mm-yyyy (any separator). It must resolve to that month (owner 2026-07-10, #130).
        for d in ('15-05-2026', '15.05.2026', '15/05/2026'):
            self.assertEqual(_parse_billing_month(d), (2026, 5))

    def test_unparseable_returns_none(self):
        self.assertIsNone(_parse_billing_month(''))
        self.assertIsNone(_parse_billing_month('this month'))


class TestUtilityCurrency(SimpleTestCase):
    TODAY = datetime.date(2026, 6, 5)

    def test_within_three_months_is_current(self):
        self.assertEqual(_utility_currency({'billing_period': 'Mei 2026'}, self.TODAY), 'current')
        self.assertEqual(_utility_currency({'billing_period': 'Mac 2026'}, self.TODAY), 'current')

    def test_three_to_six_months_is_ageing(self):
        # 3–6 months old → amber 'ageing' (accepted but ageing; not re-asked). Owner 2026-07-10.
        self.assertEqual(_utility_currency({'billing_period': 'Jan 2026'}, self.TODAY), 'ageing')  # 5mo
        self.assertEqual(_utility_currency({'billing_period': '2025-12'}, self.TODAY), 'ageing')   # 6mo boundary

    def test_older_than_six_months_is_stale(self):
        # > 6 months old → red 'stale' (past the accept window → re-asked). Owner 2026-07-10.
        self.assertEqual(_utility_currency({'billing_period': '2025-11'}, self.TODAY), 'stale')    # 7mo
        self.assertEqual(_utility_currency({'billing_period': '2025-08'}, self.TODAY), 'stale')    # 10mo

    def test_no_date_is_unknown(self):
        self.assertEqual(_utility_currency({'billing_period': ''}, self.TODAY), 'unknown')
        self.assertEqual(_utility_currency({}, self.TODAY), 'unknown')

    def test_bill_month_label_standardises_to_mmm_yyyy(self):
        # However the raw date is printed, the officer sees one 'MMM YYYY' format (owner 2026-07-10).
        self.assertEqual(_bill_month_label({'billing_period': 'January 2026'}), 'Jan 2026')
        self.assertEqual(_bill_month_label({'billing_period': 'Mac 2026'}), 'Mar 2026')            # Malay
        self.assertEqual(_bill_month_label({'billing_period': '05/2026'}), 'May 2026')
        self.assertEqual(_bill_month_label({'billing_period': '2026-11'}), 'Nov 2026')
        # A dd.mm.yyyy range (Tempoh Bil) resolves to its month.
        self.assertEqual(_bill_month_label({'billing_period': '03.05.2026 02.06.2026'}), 'May 2026')
        # bill_date (Tarikh Bil) is preferred over the period, same as currency.
        self.assertEqual(_bill_month_label({'bill_date': '18.04.2026', 'billing_period': 'Jan 2026'}), 'Apr 2026')
        # Undated → '' (the cockpit falls back to the raw string).
        self.assertEqual(_bill_month_label({'billing_period': ''}), '')
        self.assertEqual(_bill_month_label({}), '')

    def test_future_dated_treated_current(self):
        self.assertEqual(_utility_currency({'billing_period': '07/2026'}, self.TODAY), 'current')

    def test_bill_date_preferred_over_period(self):
        # TARIKH BIL (a single point-in-time date) anchors currency over the TEMPOH BIL range (owner
        # 2026-07-09). Here the range reads Feb (its later end, TD-807; ageing from Jun) but the bill date is Apr → current.
        self.assertEqual(_utility_currency(
            {'bill_date': '18.04.2026', 'billing_period': 'Jan 2026 - Feb 2026'}, self.TODAY), 'current')
        # No bill_date → falls back to the period (backward-compatible with today's cohort). Jan reads
        # ~5 months from Jun → 'ageing' under the 3-tier chip.
        self.assertEqual(_utility_currency({'billing_period': 'Jan 2026'}, self.TODAY), 'ageing')


class TestUtilityReasonable(SimpleTestCase):
    def test_both_cheap_is_reasonable(self):
        app = _app([_bill('water_bill', {'amount': '40'}), _bill('electricity_bill', {'amount': '40'})], household_size=4)
        r = utility_reasonable(app)
        self.assertEqual(r['status'], 'reasonable')   # 80 / 4 = 20 → well under RM40/head
        self.assertEqual(r['detail'], 'both')

    def test_only_genuinely_high_flags(self):
        # > RM60/head is the only thing worth an officer's eye now.
        app = _app([_bill('water_bill', {'amount': '150'}), _bill('electricity_bill', {'amount': '150'})], household_size=4)
        self.assertEqual(utility_reasonable(app)['status'], 'high')   # 300 / 4 = 75 > 60

    def test_former_borderline_is_now_reasonable(self):
        # The old amber 'borderline' band is gone — a normal household reads 'reasonable',
        # so we never raise a spurious "explain your utility spend" query (e.g. #61's RM31/head).
        app = _app([_bill('water_bill', {'amount': '67'}), _bill('electricity_bill', {'amount': '89'})], household_size=5)
        self.assertEqual(utility_reasonable(app)['status'], 'reasonable')   # 156 / 5 = 31.25 ≤ 60

    def test_mid_fifties_is_reasonable_not_high(self):
        app = _app([_bill('water_bill', {'amount': '100'}), _bill('electricity_bill', {'amount': '120'})], household_size=4)
        self.assertEqual(utility_reasonable(app)['status'], 'reasonable')   # 220 / 4 = 55 ≤ 60

    def test_one_bill_only_is_partial(self):
        app = _app([_bill('water_bill', {'amount': '40'})], household_size=4)
        r = utility_reasonable(app)
        self.assertEqual(r['status'], 'partial')
        self.assertEqual(r['detail'], 'water_only')

    def test_no_household_size_is_unknown(self):
        app = _app([_bill('water_bill', {'amount': '40'}), _bill('electricity_bill', {'amount': '40'})], household_size=None)
        self.assertEqual(utility_reasonable(app)['status'], 'unknown')


# ── Cross-bill holder-name reconciliation (a wrinkled/cut bill dropped a letter) ──────

class TestHolderNameReconciliation(SimpleTestCase):
    def test_cut_letter_recovered_from_clean_bill(self):
        # The water bill was creased so the 'T' was cut → 'HANA BALAN'; the electricity
        # bill reads it cleanly → 'THANA BALAN'. Both rows should report the clean name.
        docs = [_bill('water_bill', {'amount': '89', 'name': 'HANA BALAN A/L NARAYANAN'}),
                _bill('electricity_bill', {'amount': '67', 'name': 'THANA BALAN A/L NARAYANAN'})]
        app = _app(docs, household_size=5, student_name='THARANESH A/L SIWAKUMAR')
        self.assertEqual(utility_check(docs[0])['name'], 'THANA BALAN A/L NARAYANAN')   # water row
        self.assertEqual(utility_check(docs[1])['name'], 'THANA BALAN A/L NARAYANAN')   # elec row

    def test_holder_unknown_flag_quotes_the_clean_name(self):
        docs = [_bill('water_bill', {'amount': '89', 'name': 'HANA BALAN A/L NARAYANAN'}),
                _bill('electricity_bill', {'amount': '67', 'name': 'THANA BALAN A/L NARAYANAN'})]
        app = _app(docs, household_size=5, student_name='THARANESH A/L SIWAKUMAR')
        self.assertEqual(utility_holder_unknown(app), 'THANA BALAN A/L NARAYANAN')

    def test_two_genuinely_different_holders_never_merge(self):
        # Father's bill vs a stranger's bill — different people, so neither is rewritten.
        docs = [_bill('water_bill', {'amount': '50', 'name': 'SIWAKUMAR A/L MARIMUTHU'}),
                _bill('electricity_bill', {'amount': '50', 'name': 'THANA BALAN A/L NARAYANAN'})]
        app = _app(docs, household_size=5, student_name='THARANESH A/L SIWAKUMAR')
        self.assertEqual(utility_check(docs[0])['name'], 'SIWAKUMAR A/L MARIMUTHU')
        self.assertEqual(utility_check(docs[1])['name'], 'THANA BALAN A/L NARAYANAN')

    def test_single_bill_unchanged(self):
        app = _app([_bill('water_bill', {'amount': '40', 'name': 'HANA BALAN A/L NARAYANAN'})], household_size=4)
        self.assertEqual(_reconciled_holder_name(app, 'HANA BALAN A/L NARAYANAN'), 'HANA BALAN A/L NARAYANAN')


# ── Arrears: a CREDIT balance must read as zero owed, not positive arrears ────────────

class TestArrearsCredit(SimpleTestCase):
    TODAY = datetime.date(2026, 6, 5)

    def test_credit_balance_parses_as_zero(self):
        self.assertEqual(_arrears_amount('-1.29'), 0.0)
        self.assertEqual(_arrears_amount('RM -1.29'), 0.0)
        self.assertEqual(_arrears_amount('200.00 CR'), 0.0)

    def test_normal_arrears_still_parse(self):
        self.assertEqual(_arrears_amount('RM 145.92'), 145.92)
        self.assertEqual(_arrears_amount('1,234.50'), 1234.50)
        self.assertIsNone(_arrears_amount(''))

    def test_credit_does_not_show_outstanding(self):
        # A household IN CREDIT (-1.29) must not read as 'arrears' on the bill row.
        app = _app([_bill('water_bill', {'amount': '31', 'unpaid_balance': '-1.29'})], household_size=4)
        chk = utility_check(app.documents.filter(doc_type='water_bill').first(), today=self.TODAY)
        self.assertEqual(chk['outstanding_status'], '')

    def test_credit_does_not_count_as_hardship(self):
        from apps.scholarship.income_engine import utility_hardship
        # A large credit (e.g. a RM200 deposit refund) must NOT trip the hardship signal.
        app = _app([_bill('water_bill', {'amount': '31', 'unpaid_balance': '-200.00'}),
                    _bill('electricity_bill', {'amount': '50', 'unpaid_balance': '-200.00'})], household_size=4)
        self.assertFalse(utility_hardship(app))


# ── TD-261: the two figure shapes `doc_parse._first_rm_figure` can now store ──────────
# Before 2026-09-19 it dropped a minus sign and dropped the decimals of a one-decimal figure, so
# neither shape below could reach `vision_fields` from the deterministic parser (the Gemini path
# has always produced bare '-40.00'). These are the CONSUMER-side proofs the owner asked for: one
# test per reader of the stored string, saying what a credit and a one-decimal figure mean to it.

class TestTd261StoredFigureShapes(SimpleTestCase):
    TODAY = datetime.date(2026, 6, 5)

    # -- consumer 1: `_arrears_amount`, which decides arrears vs credit ---------------------
    def test_a_credit_in_the_new_rm_shape_reads_as_nothing_owed(self):
        """`RM-40.00` is the shape chosen precisely because this reader already handles it: it
        spots a credit by matching `-\\s*\\d`, which `-RM40.00` would NOT satisfy."""
        self.assertEqual(_arrears_amount('RM-40.00'), 0.0)
        self.assertEqual(_arrears_amount('RM-0.01'), 0.0)

    def test_a_one_decimal_figure_keeps_its_decimals(self):
        self.assertEqual(_arrears_amount('RM1234.5'), 1234.5)
        from apps.scholarship.income_engine import _parse_rm
        self.assertEqual(_parse_rm('RM1234.5'), 1234.5)

    # -- consumer 2: the officer's bill row ------------------------------------------------
    def test_a_credit_never_shows_as_arrears_on_the_bill_row(self):
        doc = _bill('electricity_bill', {'amount': 'RM88.20', 'unpaid_balance': 'RM-40.00'})
        _app([doc], household_size=4)
        chk = utility_check(doc, today=self.TODAY)
        self.assertEqual(chk['outstanding_status'], '')
        # …and the officer is shown what the bill says, sign and all.
        self.assertEqual(chk['unpaid_balance'], 'RM-40.00')

    # -- consumer 3: the hardship signal ---------------------------------------------------
    def test_a_credit_on_both_bills_is_not_hardship(self):
        from apps.scholarship.income_engine import utility_hardship
        app = _app([_bill('water_bill', {'amount': 'RM31.00', 'unpaid_balance': 'RM-200.00'}),
                    _bill('electricity_bill', {'amount': 'RM50.00',
                                               'unpaid_balance': 'RM-200.00'})],
                   household_size=4)
        self.assertFalse(utility_hardship(app))

    # -- consumer 4: the B40 proxy, which compares the CURRENT CHARGE to a threshold --------
    def test_a_negative_current_charge_is_neither_a_huge_bill_nor_a_missing_one(self):
        """⚠ DELIBERATE, AND UNCHANGED BY TD-261. `_parse_rm` reads the MAGNITUDE of a figure —
        it always has, for every income figure in the app, and the sign was already gone before
        it ever saw one. So a negative `amount` reads as a small positive charge: it does not
        read as a missing bill (which would re-ask the student for an upload), and it cannot
        read as a huge one (which is the only direction that costs an applicant anything — the
        'high per-capita' band is an officer's-eye signal). Keeping the sign in the stored
        string makes the officer's row honest; making `_parse_rm` signed would change what every
        payslip, EPF and STR figure in the engine means, which is not this fix."""
        from apps.scholarship.income_engine import _parse_rm, utility_per_capita
        self.assertEqual(_parse_rm('RM-40.00'), 40.0)
        app = _app([_bill('water_bill', {'amount': 'RM-40.00'}, address_match='found'),
                    _bill('electricity_bill', {'amount': 'RM-40.00'}, address_match='found')],
                   household_size=4)
        self.assertEqual(utility_reasonable(app)['status'], 'reasonable')
        self.assertEqual(utility_per_capita(app)['signal'], 'b40')

    def test_a_negative_current_charge_does_not_re_ask_the_student(self):
        """The one path where an unreadable amount costs the student something: it re-asks for
        the bill. A credited bill is READ, so it must not land in `amount_unreadable`."""
        app = _app([_bill('electricity_bill',
                          {'amount': 'RM-40.00', 'address': '1 Jalan Ujian',
                           'billing_period': 'Mei 2026'}, address_match='found')],
                   household_size=4)
        self.assertNotEqual(
            utility_bill_recheck(app, today=self.TODAY).get('electricity_bill'),
            'amount_unreadable')


class TestUtilityCheck(SimpleTestCase):
    TODAY = datetime.date(2026, 6, 5)

    def test_assembles_all_facts(self):
        docs = [_bill('water_bill', {'amount': '20', 'billing_period': 'Mei 2026'}, address_match='found'),
                _bill('electricity_bill', {'amount': '20'})]
        app = _app(docs, household_size=4)
        chk = utility_check(docs[0], today=self.TODAY)
        self.assertEqual(chk['address_status'], 'found')
        self.assertEqual(chk['current_status'], 'current')
        self.assertEqual(chk['reasonable_status'], 'reasonable')   # 40 / 4 = 10

    def test_outstanding_only_when_arrears_exceed_charge(self):
        app = _app([_bill('water_bill', {'amount': '30', 'unpaid_balance': '80'})], household_size=4)
        self.assertEqual(utility_check(app.documents.filter(doc_type='water_bill').first(), today=self.TODAY)['outstanding_status'], 'arrears')
        app2 = _app([_bill('water_bill', {'amount': '30', 'unpaid_balance': '10'})], household_size=4)
        self.assertEqual(utility_check(app2.documents.filter(doc_type='water_bill').first(), today=self.TODAY)['outstanding_status'], '')

    def test_name_note_unrelated_when_stranger(self):
        docs = [_bill('water_bill', {'amount': '20', 'name': 'RAJESWARI A/P RAMALINGAM'}),
                _bill('parent_ic', name='MURUGAN A/L KESAVAN')]
        app = _app(docs, household_size=4, student_name='DIVASHINI A/P MURUGAN')
        self.assertEqual(utility_check(docs[0], today=self.TODAY)['name_note'], 'unrelated')

    def test_name_note_blank_when_matches_parent_ic(self):
        docs = [_bill('water_bill', {'amount': '20', 'name': 'MURUGAN A/L KESAVAN'}),
                _bill('parent_ic', name='MURUGAN A/L KESAVAN')]
        app = _app(docs, household_size=4, student_name='DIVASHINI A/P MURUGAN')
        self.assertEqual(utility_check(docs[0], today=self.TODAY)['name_note'], '')

    def test_name_note_blank_when_blank_name(self):
        app = _app([_bill('water_bill', {'amount': '20'}, name='')], household_size=4)
        self.assertFalse(_utility_name_unrelated(app, ''))

    def test_non_utility_doc_returns_none(self):
        app = _app([_bill('ic')], household_size=4)
        self.assertIsNone(utility_check(app.documents.filter(doc_type='ic').first(), today=self.TODAY))


# ── #8 utility holder / address → query helpers ──────────────────────────────

class TestUtilityHolderUnknown(SimpleTestCase):
    def test_returns_name_when_stranger(self):
        docs = [_bill('water_bill', {'amount': '20', 'name': 'RAJESWARI A/P RAMALINGAM'}),
                _bill('parent_ic', name='MURUGAN A/L KESAVAN')]
        app = _app(docs, student_name='DIVASHINI A/P MURUGAN')
        self.assertEqual(utility_holder_unknown(app), 'RAJESWARI A/P RAMALINGAM')

    def test_none_when_holder_is_a_parent(self):
        docs = [_bill('electricity_bill', {'amount': '20', 'name': 'MURUGAN A/L KESAVAN'}),
                _bill('parent_ic', name='MURUGAN A/L KESAVAN')]
        app = _app(docs, student_name='DIVASHINI A/P MURUGAN')
        self.assertIsNone(utility_holder_unknown(app))

    def test_none_when_no_utility_bill(self):
        app = _app([_bill('ic')], student_name='DIVASHINI A/P MURUGAN')
        self.assertIsNone(utility_holder_unknown(app))


class TestUtilityAddressMismatch(SimpleTestCase):
    def test_true_only_on_hard_mismatch(self):
        app = _app([_bill('water_bill', {'amount': '20'}, address_match='mismatch')])
        self.assertTrue(utility_address_mismatch(app))

    def test_partial_stays_silent(self):
        # A missing postcode / shortened street reads as 'partial' — NOT a query.
        app = _app([_bill('water_bill', {'amount': '20'}, address_match='partial')])
        self.assertFalse(utility_address_mismatch(app))

    def test_found_is_not_a_mismatch(self):
        app = _app([_bill('electricity_bill', {'amount': '20'}, address_match='found')])
        self.assertFalse(utility_address_mismatch(app))


# ── #9 payslip vs EPF divergence ─────────────────────────────────────────────

class TestSlipEpfDivergence(SimpleTestCase):
    def test_agree_within_tolerance_returns_none(self):
        # gross 3000 vs epf 720/0.24 = 3000 → ratio 1.0 → no flag.
        app = _app([_bill('salary_slip', {'gross_income': 'RM 3000'}),
                    _bill('epf', {'monthly_contribution': 'RM 720'})])
        self.assertIsNone(slip_epf_divergence(app, 'father'))

    def test_diverge_flags_with_both_figures(self):
        # gross 3000 vs epf 200/0.24 ≈ 833 → ratio ≈ 3.6 → flag.
        app = _app([_bill('salary_slip', {'gross_income': 'RM 3000'}),
                    _bill('epf', {'monthly_contribution': 'RM 200'})])
        out = slip_epf_divergence(app, 'father')
        self.assertIsNotNone(out)
        self.assertEqual(out['slip'], 3000.0)
        self.assertEqual(out['epf_implied'], round(200 / 0.24, 2))

    def test_only_payslip_returns_none(self):
        app = _app([_bill('salary_slip', {'gross_income': 'RM 3000'})])
        self.assertIsNone(slip_epf_divergence(app, 'father'))

    def test_only_epf_returns_none(self):
        app = _app([_bill('epf', {'monthly_contribution': 'RM 200'})])
        self.assertIsNone(slip_epf_divergence(app, 'father'))

    def test_unreadable_figures_return_none(self):
        app = _app([_bill('salary_slip', {'gross_income': ''}),
                    _bill('epf', {'monthly_contribution': ''})])
        self.assertIsNone(slip_epf_divergence(app, 'father'))

    def test_modest_overtime_within_band_stays_quiet(self):
        # gross 3300 vs epf 720/0.24 = 3000 → ratio 1.1 → within band, no flag.
        app = _app([_bill('salary_slip', {'gross_income': 'RM 3300'}),
                    _bill('epf', {'monthly_contribution': 'RM 720'})])
        self.assertIsNone(slip_epf_divergence(app, 'father'))


class TestEffectiveWorkingMembers(SimpleTestCase):
    """The salary-route fallback for the prefill-not-saved gap (#90): the income wizard
    pre-ticks the roster earners + tags uploads, but only persists income_working_members on
    an explicit toggle — so an accepted prefill leaves tagged docs + an EMPTY list. The
    requirement engine must reconstruct the earners, never read income as undeclared."""

    class _Docs:
        """Minimal documents-manager stub: .filter(...).exclude(...).values_list('x', flat=True)."""
        def __init__(self, tagged):
            self._tagged = list(tagged)
        def filter(self, **kw):
            return self
        def exclude(self, **kw):
            return self
        def values_list(self, *a, **kw):
            return list(self._tagged)

    @staticmethod
    def _app(members=None, route='salary', tagged=None, mother='', father='', others=None):
        return SimpleNamespace(
            income_route=route, income_earner='', income_working_members=members or [],
            documents=TestEffectiveWorkingMembers._Docs(tagged or []),
            mother_occupation=mother, father_occupation=father,
            other_family_members=others or [])

    def test_explicit_selection_always_wins(self):
        # A real saved selection is never overridden by the fallback.
        app = self._app(members=['father'], tagged=['mother'], mother='clerk')
        self.assertEqual(effective_working_members(app), ['father'])

    def test_empty_falls_back_to_tagged_income_docs(self):
        # #90 exactly: salary route, empty list, but mother's income docs are tagged → mother.
        app = self._app(members=[], tagged=['mother', 'mother'], mother='clerk')
        self.assertEqual(effective_working_members(app), ['mother'])

    def test_empty_with_no_tags_falls_back_to_roster(self):
        # No tagged docs yet → reconstruct from the family roster's earners (mother clerk works,
        # father non-earner). Order follows _MEMBER_ORDER.
        app = self._app(members=[], tagged=[], mother='clerk', father='no_contact')
        self.assertEqual(effective_working_members(app), ['mother'])

    def test_tagged_docs_take_priority_over_roster(self):
        # The student actually uploaded the father's docs → trust that over the roster.
        app = self._app(members=[], tagged=['father'], mother='clerk', father='no_contact')
        self.assertEqual(effective_working_members(app), ['father'])

    def test_str_route_never_falls_back(self):
        app = self._app(members=[], route='str', tagged=['mother'], mother='clerk')
        self.assertEqual(effective_working_members(app), [])

    def test_blank_route_never_falls_back(self):
        app = self._app(members=[], route='', tagged=['mother'], mother='clerk')
        self.assertEqual(effective_working_members(app), [])

    def test_income_requirements_uses_the_fallback(self):
        # The headline fix: with an empty list but mother's docs tagged, income_requirements
        # now yields mother's block. Compulsory = IC + birth cert (income is any-one-way optional).
        app = self._app(members=[], tagged=['mother'], mother='clerk')
        req = income_requirements(app)
        self.assertEqual([b['member'] for b in req['members']], ['mother'])
        compulsory = {dt for dt, _ in req['members'][0]['compulsory']}
        self.assertEqual(compulsory, {'parent_ic', 'birth_certificate'})


# ── IC-NUMBER chain (Item A) ───────────────────────────────────────────────────
# The Birth Certificate carries the parents' IC NUMBERS; the income proof (STR / salary / EPF)
# carries the recipient's NRIC. When the two NUMBERS match, the earner is confirmed as that parent
# even when the IC physically uploaded in their slot is the wrong card or absent (#9: father's IC
# in the mother slot, but BC-mother / STR / EPF all carry the mother's number).
from apps.scholarship.income_engine import (  # noqa: E402 — import kept beside the tests that use it
    chain_verified_earner, student_str_check, student_bc_check, student_income_proof_check,
)
from apps.scholarship.resolution import doc_match_verdict  # noqa: E402 — import kept beside the tests that use it

_STUDENT = 'ANGELINE D/O RAJAN'
_MOTHER = 'MARY THOMAS'
_FATHER = 'RAJAN KUMAR'
_MOTHER_NRIC = '030303-04-5130'
_FATHER_NRIC = '000101-04-1122'


class _ChainQS(list):
    def order_by(self, *a, **k):
        return self

    def first(self):
        return self[0] if self else None


class _ChainDocs:
    def __init__(self, docs):
        self._docs = docs

    def filter(self, doc_type=None, household_member=None, household_member__in=None, **kw):
        out = []
        for d in self._docs:
            if doc_type is not None and d.doc_type != doc_type:
                continue
            hm = getattr(d, 'household_member', '')
            if household_member is not None and hm != household_member:
                continue
            if household_member__in is not None and hm not in household_member__in:
                continue
            out.append(d)
        return _ChainQS(out)


def _bc_doc(*, child=_STUDENT, mother_nric=_MOTHER_NRIC, status='genuine'):
    return SimpleNamespace(
        doc_type='birth_certificate', household_member='', vision_run_at=object(), vision_error='',
        vision_fields={'fields': {'bc_child_name': child, 'bc_mother_name': _MOTHER,
                                  'bc_mother_nric': mother_nric, 'bc_father_name': _FATHER,
                                  'bc_father_nric': _FATHER_NRIC},
                       'student_verdict': 'ok',   # a genuinely READ BC (V2: pending/unreadable holds otherwise)
                       'authenticity': {'status': status}})


def _wrong_card_ic():
    """The father's IC physically uploaded in the MOTHER slot (#9)."""
    return SimpleNamespace(doc_type='parent_ic', household_member='mother', vision_name=_FATHER,
                           vision_nric=_FATHER_NRIC, vision_address='KL',
                           vision_run_at=object(), vision_error='')


def _str_doc(*, nric=_MOTHER_NRIC, name=_MOTHER):
    return SimpleNamespace(doc_type='str', household_member='',
                           vision_fields={'fields': {'recipient_name': name, 'recipient_nric': nric,
                                                      'status': 'lulus', 'year': '2026'}})


def _epf_doc(*, nric=_MOTHER_NRIC, name=_MOTHER):
    return SimpleNamespace(doc_type='epf', household_member='mother',
                           vision_fields={'fields': {'name': name, 'nric': nric,
                                                      'monthly_contribution': '300.00'},
                                          'student_verdict': 'ok'})   # a READ EPF (V2 hold otherwise)


def _chain_app(docs, *, route='str', earner='mother'):
    app = SimpleNamespace(income_route=route, income_earner=earner,
                          income_working_members=['mother'] if route == 'salary' else [],
                          profile=SimpleNamespace(name=_STUDENT, nric='030303-04-9999'),
                          cohort=SimpleNamespace(year=2026))
    app.documents = _ChainDocs(docs)
    for d in docs:
        d.application = app
    return app


class TestIcNumberChain(SimpleTestCase):
    # ── The chain fires (STR route) ──────────────────────────────────────────
    def test_chain_verified_when_bc_mother_nric_matches_str(self):
        app = _chain_app([_wrong_card_ic(), _bc_doc(), _str_doc()])
        self.assertTrue(chain_verified_earner(app, 'mother'))

    def test_wrong_card_ic_no_longer_blocks(self):
        ic = _wrong_card_ic()
        _chain_app([ic, _bc_doc(), _str_doc()])
        chk = student_income_ic_check(ic)
        self.assertTrue(chk['chain_verified'])
        self.assertTrue(chk['wrong_card'])             # the card IS a different person's
        self.assertEqual(chk['name_status'], 'match')  # but the earner relationship is confirmed
        self.assertEqual(doc_match_verdict(ic), 'ok')  # so it does NOT red-block

    def test_str_recipient_reanchored_to_bc_mother(self):
        str_doc = _str_doc()
        _chain_app([_wrong_card_ic(), _bc_doc(), str_doc])
        sc = student_str_check(str_doc)
        self.assertEqual(sc['name_status'], 'match')
        self.assertEqual(sc['nric_status'], 'match')

    def test_bc_mother_row_reanchored_to_proof(self):
        bc = _bc_doc()
        _chain_app([_wrong_card_ic(), bc, _str_doc()])
        bcc = student_bc_check(bc)
        self.assertEqual(bcc['mother_status'], 'match')
        self.assertEqual(doc_match_verdict(bc), 'ok')

    # ── The chain fires (salary route, EPF) ───────────────────────────────────
    def test_epf_reanchored_to_bc_mother_on_salary_route(self):
        epf = _epf_doc()
        _chain_app([_wrong_card_ic(), _bc_doc(), epf], route='salary')
        pc = student_income_proof_check(epf)
        self.assertEqual(pc['name_status'], 'match')
        self.assertEqual(pc['nric_status'], 'match')
        self.assertEqual(doc_match_verdict(epf), 'ok')

    # ── One-digit OCR drift still chains WHEN the name corroborates ────────────
    def test_one_digit_drift_with_name_corroboration_chains(self):
        app = _chain_app([_wrong_card_ic(), _bc_doc(mother_nric='030303-04-5131'), _str_doc()])
        self.assertTrue(chain_verified_earner(app, 'mother'))

    # ── The chain does NOT fire — reds preserved ──────────────────────────────
    def test_suspect_bc_cannot_anchor(self):
        ic = _wrong_card_ic()
        _chain_app([ic, _bc_doc(status='suspect'), _str_doc()])
        chk = student_income_ic_check(ic)
        self.assertFalse(chk['chain_verified'])
        self.assertEqual(chk['name_status'], 'mismatch')
        self.assertEqual(doc_match_verdict(ic), 'mismatch')   # hard block preserved

    def test_bc_for_a_different_child_cannot_anchor(self):
        # #5-style true catch: the BC is genuine but its child is NOT this student.
        app = _chain_app([_wrong_card_ic(), _bc_doc(child='SOMEONE ELSE'), _str_doc()])
        self.assertFalse(chain_verified_earner(app, 'mother'))

    def test_different_number_no_corroboration_stays_blocked(self):
        # Wrong person entirely: BC mother number != STR number, and the card disagrees too.
        ic = _wrong_card_ic()
        _chain_app([ic, _bc_doc(mother_nric='000101-14-7777'), _str_doc()])
        chk = student_income_ic_check(ic)
        self.assertFalse(chk['chain_verified'])
        self.assertEqual(doc_match_verdict(ic), 'mismatch')

    def test_genuine_mother_card_is_unaffected(self):
        # A CORRECT mother IC (right card) still verifies the ordinary way — chain is a bonus path.
        ic = SimpleNamespace(doc_type='parent_ic', household_member='mother', vision_name=_MOTHER,
                             vision_nric=_MOTHER_NRIC, vision_address='KL',
                             vision_run_at=object(), vision_error='')
        _chain_app([ic, _bc_doc(), _str_doc()])
        chk = student_income_ic_check(ic)
        self.assertEqual(chk['name_status'], 'match')
        self.assertFalse(chk['wrong_card'])            # the right card -> no wrong-card note
        self.assertEqual(doc_match_verdict(ic), 'ok')


class TestSgdSalaryConversion(SimpleTestCase):
    """A Singapore (SGD) payslip is converted to MYR for the B40 means-test — but only while the
    application is still in review; a decided case keeps its as-recorded figure."""
    from django.test import override_settings

    @override_settings(SGD_TO_MYR_RATE=3.15)
    def test_sgd_detected_structurally_and_converted_only_in_review(self):
        from apps.scholarship.income_engine import _to_myr
        pte = {'employer': 'Eezee Pte Ltd'}                    # STRUCTURAL Singapore suffix → SGD
        review = SimpleNamespace(status='profile_complete')
        decided = SimpleNamespace(status='recommended')
        # a Pte Ltd employer converts (in review) and is grandfathered once decided
        self.assertAlmostEqual(_to_myr(3114.32, pte, review), 3114.32 * 3.15, places=2)
        self.assertEqual(_to_myr(3114.32, pte, decided), 3114.32)
        # spacing / dot variants of the suffix still match ("PTE.LTD", "Pte. Ltd.")
        self.assertAlmostEqual(_to_myr(2000.0, {'employer': 'SOSS ASIA PTE.LTD'}, review),
                               2000.0 * 3.15, places=2)
        self.assertAlmostEqual(_to_myr(2000.0, {'employer': 'The Valspar (Singapore) Corp Pte. Ltd.'},
                               review), 2000.0 * 3.15, places=2)
        # a non-Pte-Ltd Singapore issuer (co-operative / statutory board) is caught via currency=SGD
        self.assertAlmostEqual(_to_myr(3114.32, {'employer': 'NTUC FairPrice Co-operative Limited',
                               'currency': 'SGD'}, review), 3114.32 * 3.15, places=2)
        # a company NAME alone (no Pte Ltd, no SGD currency) is NOT enough — no hard-coded names
        self.assertEqual(_to_myr(3114.32, {'employer': 'NTUC FairPrice Co-operative Limited'}, review),
                         3114.32)
        # a Malaysian Sdn Bhd is never converted
        self.assertEqual(_to_myr(2000.0, {'employer': 'Kilang ABC Sdn Bhd'}, review), 2000.0)
        self.assertIsNone(_to_myr(None, pte, review))          # no amount → no-op


class TestFilledChildNricCanOnlyHelp(SimpleTestCase):
    """⚠ Reading the child's IC gives the child row a SECOND cell, and the safety property is
    that filling it can never newly BLOCK a student. The row score (`income_engine.match_bands`,
    #78) treats a filled number as corroboration: a disagreement is amber, and a matching number
    RESCUES a name that is merely spelt differently (request #19). Only a row that was already
    red — name wrong AND number wrong — stays red."""

    def _child_status(self, *, child, child_nric):
        bc = _bc_doc(child=child)
        bc.vision_fields['fields']['bc_child_nric'] = child_nric
        _chain_app([bc])
        return student_bc_check(bc)['child_status']

    def test_both_agree_is_green(self):
        self.assertEqual(self._child_status(child=_STUDENT, child_nric='030303-04-9999'), 'match')

    def test_name_agrees_but_number_does_not_is_amber_not_red(self):
        self.assertEqual(self._child_status(child=_STUDENT, child_nric='000101-05-1234'), 'check')

    def test_a_matching_number_rescues_a_differently_spelt_name(self):
        # Request #19, on the child row: exact number, tolerable spelling → amber, never red.
        self.assertEqual(
            self._child_status(child='KALAISELVI A/P MANIMARAN', child_nric='030303-04-9999'),
            'check_name')

    def test_a_row_that_was_already_red_stays_red(self):
        self.assertEqual(
            self._child_status(child='KALAISELVI A/P MANIMARAN', child_nric='000101-05-1234'),
            'mismatch')

    def test_a_name_with_no_number_is_decided_by_the_name(self):
        # ⚠ This assertion was 'match' when step 1 shipped, 'check_one' from step 3 (#23), and is
        # 'match' again by the owner's #78 ruling (23 Nov 2026): NO NUMBER ON THE DOCUMENT = THE
        # NAME ALONE. A far name with no number is still red.
        self.assertEqual(self._child_status(child=_STUDENT, child_nric=''), 'match')
        self.assertEqual(
            self._child_status(child='KALAISELVI A/P MANIMARAN', child_nric=''), 'mismatch')
