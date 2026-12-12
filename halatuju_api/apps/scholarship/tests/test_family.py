"""Tests for the structured family roster (redesign 2026-06).

Covers the pure taxonomy/derivation module (`family.py`) + the derive-on-save
behaviour in `services.save_application_details` (the structured roster is the
INPUT; first_in_family + parents_occupation become OUTPUTS).
"""
from types import SimpleNamespace

from django.test import SimpleTestCase, TestCase

from apps.scholarship import family
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.services import save_application_details
from apps.scholarship.services.document_gate import document_codes
from apps.scholarship.tests.factories import make_application, make_cohort, make_student
from apps.scholarship.tests.test_req90_p2f2d_income_gate import GateBase


class CopyPathwayGuardTests(SimpleTestCase):
    """copy_pathway's chosen_programme provenance guard — a /profile edit must never wipe an
    offer/officer-confirmed programme on the open application (#117 clobber)."""

    @staticmethod
    def _obj(cp, **extra):
        base = dict(pathway_certainty='', chosen_pathway='', pre_u_track='', pre_u_institution='',
                    chosen_programme=cp, pathways_considered=[], uncertainty_reasons=[],
                    uncertainty_note='')
        base.update(extra)
        return SimpleNamespace(**base)

    def test_empty_profile_value_does_not_clobber_confirmed_app_value(self):
        # #117: the profile carries {} and a pre-U-track edit fires the sync.
        profile = self._obj({}, pre_u_track='sains_sosial')
        app = self._obj({'course_name': 'Tingkatan Enam',
                         'institution': 'Kolej Tingkatan Enam Gombak',
                         'source': 'officer_interview'})
        family.copy_pathway(profile, app)
        # The confirmed programme survives; the other pathway fields still sync.
        self.assertEqual(app.chosen_programme['institution'], 'Kolej Tingkatan Enam Gombak')
        self.assertEqual(app.pre_u_track, 'sains_sosial')

    def test_student_pick_does_not_override_offer_confirmed(self):
        profile = self._obj({'course_name': 'Some Other Course'})   # no confirmed source
        app = self._obj({'course_name': 'Diploma A', 'source': 'offer_letter_confirmed'})
        family.copy_pathway(profile, app)
        self.assertEqual(app.chosen_programme['course_name'], 'Diploma A')

    def test_populates_a_blank_destination(self):
        profile = self._obj({'course_name': 'Diploma A', 'source': 'offer_letter_auto'})
        app = self._obj({})
        family.copy_pathway(profile, app)
        self.assertEqual(app.chosen_programme['course_name'], 'Diploma A')

    def test_like_for_like_student_value_still_syncs(self):
        # Neither side confirmed → a student's new pick propagates normally.
        profile = self._obj({'course_name': 'New Pick'})
        app = self._obj({'course_name': 'Old Pick'})
        family.copy_pathway(profile, app)
        self.assertEqual(app.chosen_programme['course_name'], 'New Pick')

    # ── the same course keeps a catalogue-filled institution (owner 2026-10-31, app #408) ──
    # ``sync_institution_from_catalogue`` fills a blank institution on the APPLICATION only (no
    # ``source``); the profile still names the same course with no institution, and an unrelated
    # /profile save used to copy that over and erase it.

    _PICK = {'course_id': 'US6525001', 'course_name': 'Sarjana Muda Sains', 'field_key': ''}

    def test_same_course_keeps_the_destinations_institution_and_id(self):
        profile = self._obj(dict(self._PICK))
        app = self._obj({**self._PICK, 'institution': 'Universiti Sains Malaysia',
                         'institution_id': 'USM'})
        family.copy_pathway(profile, app)
        self.assertEqual(app.chosen_programme['institution'], 'Universiti Sains Malaysia')
        self.assertEqual(app.chosen_programme['institution_id'], 'USM')
        self.assertEqual(app.chosen_programme['course_id'], 'US6525001')
        self.assertNotIn('institution', profile.chosen_programme)    # src is never mutated

    def test_same_course_matches_on_a_whitespace_padded_course_id(self):
        profile = self._obj({**self._PICK, 'course_id': ' US6525001 ', 'institution': '  '})
        app = self._obj({**self._PICK, 'institution': 'Universiti Sains Malaysia'})
        family.copy_pathway(profile, app)
        self.assertEqual(app.chosen_programme['institution'], 'Universiti Sains Malaysia')

    def test_a_different_course_drops_the_old_institution(self):
        # The old institution belonged to the old course — keeping it would be a wrong pairing.
        profile = self._obj({'course_id': 'UM6214001', 'course_name': 'Sarjana Muda Undang-Undang'})
        app = self._obj({**self._PICK, 'institution': 'Universiti Sains Malaysia',
                         'institution_id': 'USM'})
        family.copy_pathway(profile, app)
        self.assertEqual(app.chosen_programme, profile.chosen_programme)
        self.assertNotIn('institution', app.chosen_programme)

    def test_the_sources_own_institution_still_wins_on_the_same_course(self):
        # She picked a place herself — that is a real edit, not a blank.
        profile = self._obj({**self._PICK, 'institution': 'Universiti Malaya',
                             'institution_id': 'UM'})
        app = self._obj({**self._PICK, 'institution': 'Universiti Sains Malaysia',
                         'institution_id': 'USM'})
        family.copy_pathway(profile, app)
        self.assertEqual(app.chosen_programme['institution'], 'Universiti Malaya')
        self.assertEqual(app.chosen_programme['institution_id'], 'UM')

    def test_course_name_alone_is_not_the_same_course(self):
        # Match on course_id only: two blank ids naming the same course are not a match.
        profile = self._obj({'course_name': 'Sarjana Muda Sains'})
        app = self._obj({'course_name': 'Sarjana Muda Sains',
                         'institution': 'Universiti Sains Malaysia'})
        family.copy_pathway(profile, app)
        self.assertNotIn('institution', app.chosen_programme)


class FamilyTaxonomyTests(TestCase):
    def test_codes_unique_and_other_present(self):
        codes = [c for c, _ in family.PROFESSION_CHOICES]
        self.assertEqual(len(codes), len(set(codes)), 'duplicate profession code')
        self.assertIn('other', family.PROFESSION_CODES)
        # The B60-focused additions the owner asked for are present.
        for code in ('technician', 'tuition', 'caregiver', 'fnb', 'maintenance',
                     'storekeeper', 'hairdresser', 'factory', 'retail', 'cleaner', 'clerk'):
            self.assertIn(code, family.PROFESSION_CODES)

    def test_occupation_label(self):
        self.assertEqual(family.occupation_label('homemaker'), 'Homemaker')
        self.assertEqual(family.occupation_label('other', 'Puppeteer'), 'Puppeteer')
        self.assertEqual(family.occupation_label('other', ''), 'Other')
        self.assertEqual(family.occupation_label(''), '')

    def test_clean_other_members(self):
        raw = [
            {'role': 'brother', 'occupation': 'odd_jobs'},
            {'role': 'sister', 'occupation': 'other', 'occupation_other': 'Model'},
            {'role': 'cousin', 'occupation': 'gov'},          # bad role → dropped
            {'role': 'guardian', 'occupation': 'nope'},        # bad occupation → dropped
            'garbage',                                          # non-dict → dropped
        ]
        out = family.clean_other_members(raw)
        self.assertEqual(out, [
            {'role': 'brother', 'occupation': 'odd_jobs'},
            {'role': 'sister', 'occupation': 'other', 'occupation_other': 'Model'},
        ])
        self.assertEqual(family.clean_other_members('not a list'), [])
        # Cap is enforced.
        many = [{'role': 'brother', 'occupation': 'gov'}] * 10
        self.assertEqual(len(family.clean_other_members(many)), family.MAX_OTHER_MEMBERS)


class _AppBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='fam', name='B40', year=2026)

    def _app(self):
        profile = make_student(
            supabase_user_id=f'fam-{self.id()}', name='Priya Devi', nric='030303-14-1234')
        return make_application('submitted', cohort=self.cohort, student=profile)


class DeriveFirstInFamilyTests(_AppBase):
    def test_derived_true_when_no_tertiary_sibling(self):
        app = self._app()
        app.siblings_in_tertiary = 0
        self.assertTrue(family.derive_first_in_family(app))
        app.siblings_in_tertiary = None
        self.assertTrue(family.derive_first_in_family(app))

    def test_derived_false_when_a_sibling_in_tertiary(self):
        app = self._app()
        app.siblings_in_tertiary = 1
        self.assertFalse(family.derive_first_in_family(app))


class SaveDerivesLegacyColumnsTests(_AppBase):
    def test_structured_roster_derives_first_in_family_and_summary(self):
        app = self._app()
        save_application_details(app, {
            'father_name': 'MOHD RIZAL BIN ABDULLAH', 'father_occupation': 'self_employed',
            'mother_name': 'SITI AMINAH', 'mother_occupation': 'homemaker',
            'other_family_members': [{'role': 'brother', 'occupation': 'odd_jobs'}],
            'siblings_in_tertiary': 0, 'siblings_in_school': 2,
        })
        app.refresh_from_db()
        # first_in_family DERIVED from the (zero) tertiary count.
        self.assertTrue(app.first_in_family)
        # parents_occupation DERIVED as a summary of the roster.
        self.assertIn('Father: Self-employed / freelance', app.parents_occupation)
        self.assertIn('Mother: Homemaker', app.parents_occupation)
        self.assertIn('Brother: Odd jobs / daily wage', app.parents_occupation)
        # The member pool was cleaned + stored.
        self.assertEqual(app.other_family_members, [{'role': 'brother', 'occupation': 'odd_jobs'}])

    def test_tertiary_sibling_flips_first_in_family_off(self):
        app = self._app()
        save_application_details(app, {
            'father_occupation': 'driver', 'siblings_in_tertiary': 1})
        app.refresh_from_db()
        self.assertFalse(app.first_in_family)

    def test_earning_members_prefill(self):
        app = self._app()
        save_application_details(app, {
            'father_occupation': 'driver',          # earns
            'mother_occupation': 'homemaker',         # does NOT earn
            'other_family_members': [
                {'role': 'brother', 'occupation': 'odd_jobs'},     # earns
                {'role': 'sister', 'occupation': 'unemployed'},     # does NOT earn
            ],
        })
        app.refresh_from_db()
        self.assertEqual(family.earning_members(app), ['father', 'brother'])

    def test_grandfathered_free_text_untouched_without_roster(self):
        # No structured roster → the legacy free text / toggle are left as-is.
        app = self._app()
        save_application_details(app, {
            'parents_occupation': 'My dad drives a lorry.', 'first_in_family': True})
        app.refresh_from_db()
        self.assertEqual(app.parents_occupation, 'My dad drives a lorry.')
        self.assertTrue(app.first_in_family)


class FamilyCompletenessTests(_AppBase):
    """The structured roster is compulsory (`family_done`) — names exempt for an
    absent (deceased / no-contact) parent; both sibling counts must be answered."""

    def _fill(self, app, **over):
        data = dict(father_name='Aroon', father_occupation='driver',
                    mother_name='Komathi', mother_occupation='homemaker',
                    siblings_in_school=1, siblings_in_tertiary=0)
        data.update(over)
        save_application_details(app, data)
        app.refresh_from_db()

    def test_family_done_requires_full_roster(self):
        from apps.scholarship.services import application_completeness
        app = self._app()
        self.assertFalse(application_completeness(app)['family_done'])
        self._fill(app)
        self.assertTrue(application_completeness(app)['family_done'])

    def test_name_exempt_for_absent_parent(self):
        from apps.scholarship.services import application_completeness
        app = self._app()
        # Father passed away with no name → still done (name exempt for deceased).
        self._fill(app, father_name='', father_occupation='deceased')
        self.assertTrue(application_completeness(app)['family_done'])

    def test_missing_sibling_count_blocks(self):
        from apps.scholarship.services import application_completeness
        app = self._app()
        self._fill(app, siblings_in_tertiary=None)
        self.assertFalse(application_completeness(app)['family_done'])

    def test_consent_gate_blocks_on_incomplete_roster(self):
        from apps.scholarship.services import consent_blockers
        app = self._app()
        self.assertIn('family_incomplete', consent_blockers(app))
        self._fill(app)
        self.assertNotIn('family_incomplete', consent_blockers(app))

    def test_consent_blocks_on_a_red_academic_card(self):
        # #90 key doc v1.2: the slip's name mismatch no longer has its own code; it costs the Academic
        # card points, and a red Academic card blocks as academic_unverifiable. (Was results_slip_name_mismatch.)
        from unittest.mock import patch
        from apps.scholarship.fact_bands import CERTAIN, UNVERIFIABLE
        from apps.scholarship.models import ApplicantDocument
        from apps.scholarship.services import consent_blockers
        app = self._app()
        ApplicantDocument.objects.create(application=app, doc_type='results_slip', storage_path='x/r')
        for band, expect in ((UNVERIFIABLE, True), (CERTAIN, False)):
            with patch('apps.scholarship.verdict_engine.build_verdict', return_value=[
                    {'fact': 'academic', 'status': 'review', 'band': band, 'points': 8 if expect else 0,
                     'evidence': [], 'unresolved': []}]):
                codes = consent_blockers(app)
            self.assertNotIn('results_slip_name_mismatch', codes)
            self.assertEqual('academic_unverifiable' in codes, expect)

    def test_grandfathered_submitted_app_is_exempt(self):
        from django.utils import timezone
        from apps.scholarship.services import application_completeness
        app = self._app()
        # Already-submitted (profile_completed_at set) → grandfathered, no roster needed.
        app.profile_completed_at = timezone.now()
        app.save(update_fields=['profile_completed_at'])
        self.assertTrue(application_completeness(app)['family_done'])


class CardGateInsteadOfDocumentChecksTests(GateBase):
    """The per-document red checks (``document_red_blockers`` and ``document_unreadable_blockers``) are gone:
    request #90 Sprint 3, the submit and sign steps read the four cards (``document_codes``). What each old
    test protected, asked of the cards."""

    def test_a_rejected_str_holds_her(self):
        # Key doc: a red STR with nothing else behind it is a red Income card (Can't verify / Rule not met).
        app = self.base(route='str')
        self.ic(app)
        self.str_(app, status='Ditolak')
        self.assertIn(document_codes(app)[0], {'income_unverifiable', 'income_rule_not_met'})

    def test_a_good_str_lets_her_through(self):
        app = self.base(route='str')
        self.ic(app)
        self.str_(app)
        self.assertEqual(document_codes(app), [])

    def test_a_red_chip_alone_holds_no_one(self):
        # Key doc: a red chip alone never blocks (the card's points do); the slip name and a grades
        # mismatch cost the Academic card points only (the red academic card is tested in
        # FamilyCompletenessTests.test_consent_blocks_on_a_red_academic_card).
        app = self.base()
        self.ic(app)
        self.slip(app)
        ApplicantDocument.objects.filter(application=app, doc_type='results_slip').update(
            vision_name_match='mismatch')
        self.assertFalse([c for c in document_codes(app) if c.startswith('income')])

    def test_a_grade_that_differs_from_the_slip_does_not_hold_her(self):
        # Owner 2026-07-08, kept by the key doc: a typed grade that differs from the slip is soft. The slip is
        # the authority and the officer sees the difference.
        from unittest.mock import patch
        app = self.good_set()
        from apps.scholarship.academic_engine import student_slip_check
        slip = app.documents.get(doc_type='results_slip')
        self.assertEqual(document_codes(app), [])
        with patch('apps.scholarship.academic_engine.student_slip_check',
                   return_value=dict(student_slip_check(slip) or {}, results='mismatch')) as asked:
            self.assertEqual(document_codes(app), [])
        self.assertTrue(asked.called)

    def test_a_missing_pathway_paper_holds_her_and_a_paper_being_read_does_not(self):
        # Key doc: a missing must-have counts its chips red; Waiting never blocks.
        app = self.good_set()
        self.assertEqual(document_codes(app), [])
        app.documents.filter(doc_type='offer_letter').delete()
        self.assertTrue(any(c.startswith('pathway') for c in document_codes(app)), document_codes(app))
        ApplicantDocument.objects.create(application=app, doc_type='offer_letter', storage_path='o')
        self.assertFalse([c for c in document_codes(app) if c.startswith(('income', 'identity'))])

    def test_a_red_father_row_does_not_hold_a_re_upload(self):
        # BrightPath #23 (owner 2026-09-08): a red father row never stops a student. `doc_match_verdict` decides
        # whether a re-uploaded certificate closes its Action-Centre task; a red father there would leave a
        # student re-uploading for ever over a row they cannot change.
        from unittest.mock import patch
        from apps.scholarship.resolution import doc_match_verdict
        profile = make_student(supabase_user_id=f'red-{self.id()}', name='X', nric='030303-14-1234')
        app = make_application('submitted', cohort=make_cohort(code='red', name='B40', year=2026), student=profile)
        doc = ApplicantDocument.objects.create(application=app, doc_type='birth_certificate', storage_path='x')
        with patch('apps.scholarship.income_engine.student_bc_check',
                   return_value={'child_status': 'match', 'mother_status': 'match',
                                 'father_status': 'mismatch'}):
            self.assertNotEqual(doc_match_verdict(doc), 'mismatch')

    def good_set(self):
        app = self.base()
        self.ic(app)
        self.slip(app)
        return app

    def test_an_unreadable_earner_ic_holds_her_on_the_salary_route(self):
        # Regression (old test_salary_route_unreadable_income_ic_blocks): an unreadable earner IC on the
        # SALARY route must hold her too, not only on the STR route.
        app = self.good_set()
        ApplicantDocument.objects.filter(application=app, doc_type='parent_ic').update(
            vision_name='', vision_nric='')
        self.assertIn('income_unverifiable', document_codes(app))


class PersonNameValidatorTests(TestCase):
    def test_is_valid_person_name_accepts_names_rejects_numbers(self):
        from apps.scholarship import family
        for good in ('RAVINDRAN A/L MUTHAIYAN', 'THANGAM A/P RAMASAMY', 'Siti @ Aishah',
                     "D'CRUZ", 'S. Kumar', 'Nur-Ain', ''):
            self.assertTrue(family.is_valid_person_name(good), good)
        for bad in ('030303145383', '030303-10-5834', 'Kumar 123', '012-227 4556', '@#$'):
            self.assertFalse(family.is_valid_person_name(bad), bad)

    def test_details_serializer_rejects_ic_in_name_field(self):
        from apps.scholarship.serializers import ApplicationDetailsUpdateSerializer
        s = ApplicationDetailsUpdateSerializer(data={'father_name': '030303145383'})
        self.assertFalse(s.is_valid())
        self.assertIn('father_name', s.errors)
        ok = ApplicationDetailsUpdateSerializer(data={'father_name': 'RAVINDRAN A/L MUTHAIYAN'})
        self.assertTrue(ok.is_valid(), ok.errors)
