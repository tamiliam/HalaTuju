"""Owner 2026-07-08 — "one complete, clean earner cluster is enough to submit".

On the salary route, once ONE selected working member is fully + coherently documented, every
OTHER member's missing docs and document errors (e.g. an extraneous, misread second-parent IC)
become soft Check-2 follow-ups, not submission blockers. Plus the OCR name-guard that stops a
header-fragment fused into a name (e.g. "RAJAANMALAYS") reading as a confident wrong name.
"""
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.courses.models import StudentProfile
from apps.scholarship import income_engine, services
from apps.scholarship.tests.package_patch import patch_engine
from apps.scholarship.models import (
    ApplicantDocument, ScholarshipApplication, ScholarshipCohort,
)
from apps.scholarship.services.document_gate import document_codes
from apps.scholarship.tests.test_req90_p2f2c_income_switch import BROTHER, BROTHER_NRIC, STRANGER, STRANGER_NRIC
from apps.scholarship.tests.test_req90_p2f2d_income_gate import GateBase
from apps.scholarship.vision import _name_looks_garbled, _extract_name


class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code='occ', name='B40', year=2026)

    def _app(self, suffix, **kw):
        p = StudentProfile.objects.create(
            supabase_user_id=f'occ-{suffix}', name='Anbu A/L Raj', nric='030303-14-1234',
            household_income=1500, household_size=5)
        defaults = dict(cohort=self.cohort, profile=p, status='shortlisted',
                        income_route='salary', income_working_members=['mother', 'father'])
        defaults.update(kw)
        return ScholarshipApplication.objects.create(**defaults)

    def _doc(self, app, doc_type, member='', **fields):
        return ApplicantDocument.objects.create(
            application=app, doc_type=doc_type, household_member=member,
            storage_path=f'x/{doc_type}/{member}', vision_run_at=timezone.now(), **fields)


class TestMemberClusterComplete(_Base):
    def test_complete_clean_father_cluster_qualifies(self):
        # Father needs no relationship doc (the patronymic on the IC proves it): IC + salary slip.
        app = self._app('a')
        self._doc(app, 'parent_ic', 'father', vision_name='RAJ KUMAR')
        self._doc(app, 'salary_slip', 'father', vision_name='RAJ KUMAR')
        with patch_engine(income_engine, 'student_income_ic_check',
                        return_value={'readable': True, 'name_status': 'match'}), \
             patch_engine(income_engine, 'student_income_proof_check',
                        return_value={'name_status': 'match', 'nric_status': 'match'}):
            self.assertTrue(income_engine.member_cluster_complete(app, 'father'))
            self.assertTrue(income_engine.salary_income_satisfied(app))

    def test_missing_salary_slip_does_not_qualify(self):
        app = self._app('b')
        self._doc(app, 'parent_ic', 'father', vision_name='RAJ KUMAR')  # IC only, no slip, no STR
        with patch_engine(income_engine, 'student_income_ic_check',
                        return_value={'readable': True, 'name_status': 'match'}):
            self.assertFalse(income_engine.member_cluster_complete(app, 'father'))

    def test_ic_name_mismatch_does_not_qualify(self):
        app = self._app('c')
        self._doc(app, 'parent_ic', 'father', vision_name='WRONG')
        self._doc(app, 'salary_slip', 'father')
        with patch_engine(income_engine, 'student_income_ic_check',
                        return_value={'readable': True, 'name_status': 'mismatch'}):
            self.assertFalse(income_engine.member_cluster_complete(app, 'father'))

    def test_no_cluster_is_not_satisfied_whatever_the_route(self):
        # Replaces the old `test_off_salary_route_is_not_satisfied` (owner 2026-07-22): it is the
        # EVIDENCE that decides now, not the declared route — but with no documents on file there
        # is still nothing to satisfy.
        app = self._app('d', income_route='str', income_earner='mother')
        self.assertFalse(income_engine.salary_income_satisfied(app))
        # TD-1042: was `income_established` (the line above OR the STR half); the STR half, live:
        self.assertEqual(income_engine.household_str_status(app), (None, None))


class TestEitherRouteSatisfies(_Base):
    """Owner 2026-07-22 — "it is either STR or salary; students may fulfil both but are not
    required to". #116: the STR failed the FORMAT gate (a BSN payment receipt classified
    source_type='unknown' → wrong_type → RED) while the mother was fully documented, and the
    salary evidence was never even inspected because `salary_income_satisfied` early-returned off
    the declared route. The complete cluster must carry the application through."""

    def _shape_116(self, suffix):
        """#116: declared the STR route, so never touched the salary checkboxes — the earners are
        discoverable only from the tags on the documents she actually uploaded."""
        app = self._app(suffix, income_route='str', income_earner='mother',
                        income_working_members=[])
        self._doc(app, 'parent_ic', 'mother', vision_name='VIGINESWARY A/P BATUMALAI')
        self._doc(app, 'salary_slip', 'mother', vision_name='VIGINESWARY A/P BATUMALAI')
        self._doc(app, 'birth_certificate')      # mother → birth certificate links her to the student
        return app

    def _clean_checks(self):
        return (patch_engine(income_engine, 'student_income_ic_check',
                           return_value={'readable': True, 'name_status': 'match'}),
                patch_engine(income_engine, 'student_income_proof_check',
                           return_value={'name_status': 'match', 'nric_status': 'match'}))

    def _failed_str(self, app):
        """A genuine bank STR receipt the format gate can't place → wrong_type (RED)."""
        return self._doc(app, 'str', 'mother', vision_fields={
            'fields': {'recipient_name': '', 'recipient_nric': '000101-08-6530',
                       'status': '', 'year': '2026', 'source_type': 'unknown'},
            'authenticity': {'status': 'genuine'},
        })

    def test_complete_salary_cluster_satisfies_on_the_str_route(self):
        app = self._shape_116('e116a')
        ic, proof = self._clean_checks()
        with ic, proof:
            self.assertTrue(income_engine.salary_income_satisfied(app))
            # TD-1042: `income_established` (deleted) was True whenever the line above is.


MOTHER, MOTHER_NRIC = 'KAMALA A/P SUPPIAH', '000101-14-2222'


class TestOneCleanClusterOnTheCards(GateBase):
    """The gate half of the rule above, asked of the four cards (``document_codes``) since request #90 Sprint 3.
    Key doc: extra proof can only help; before submit the Income card takes the BEST single earner, and a
    complete STR takes over. The old per-document tests (``test_str_triplet_not_demanded_when_salary_is_complete``,
    ``test_failed_str_*``, ``test_income_doc_blockers_clear_when_one_cluster_complete``, the extraneous-IC
    suppression and the BrightPath #23 parentage pair) are replaced by these."""

    def clean_father(self, **kw):
        app = self.base(**kw)
        self.ic(app)
        self.slip(app)
        return app

    def income(self, app):
        return [c for c in document_codes(app) if c.startswith('income')]

    def test_a_complete_salary_cluster_needs_no_str(self):
        self.assertEqual(document_codes(self.clean_father(route='str')), [])

    def test_a_failed_str_does_not_hold_a_complete_salary_cluster(self):
        # The #116 regression: a red STR must not hard-block a family whose salary papers stand alone.
        app = self.clean_father(route='str')
        self.str_(app, name=STRANGER, nric=STRANGER_NRIC)
        self.assertEqual(self.income(app), [])

    def test_a_failed_str_still_holds_her_with_no_salary_cluster(self):
        # The guard-rail: without a complete cluster the failed STR still holds her.
        app = self.base(route='str')
        self.ic(app)
        self.str_(app, name=STRANGER, nric=STRANGER_NRIC)
        self.assertEqual(self.income(app), ['income_unverifiable'])

    def test_a_second_member_with_nothing_on_file_does_not_hold_a_clean_earner(self):
        app = self.clean_father(members=('father', 'mother'))
        self.assertEqual(self.income(app), [])

    def test_a_misread_second_ic_is_suppressed_by_one_clean_cluster_and_holds_alone(self):
        # NATHIYAA case: the father IC fails the person check. Alone it holds her; beside a clean earner it does not.
        alone = self.base()
        self.ic(alone, name='RAJAANMALAYS', nric=STRANGER_NRIC)
        self.slip(alone)
        self.assertEqual(self.income(alone), ['income_unverifiable'])
        beside = self.base(members=('father', 'brother'), occupation='')
        self.ic(beside, name='RAJAANMALAYS', nric=STRANGER_NRIC)
        self.ic(beside, 'brother', BROTHER, BROTHER_NRIC)
        self.slip(beside, 'brother', BROTHER, BROTHER_NRIC)
        self.assertEqual(self.income(beside), [])

    def test_a_dispositive_str_suppresses_an_extraneous_ic(self):
        # #28: a valid father STR plus another member's IC that matches nothing.
        app = self.base(route='str')
        self.ic(app)
        self.str_(app)
        self.ic(app, 'mother', 'JEYASUTHA A/P JAGANATHAN', STRANGER_NRIC)
        self.assertEqual(document_codes(app), [])

    def mother_case(self, child_name):
        """A mother earner on the STR route: her IC and STR are clean; the certificate is what links her."""
        app = self.base(route='str', earner='mother', members=('mother',), occupation='')
        self.ic(app, 'mother', MOTHER, MOTHER_NRIC)
        self.str_(app, 'mother', MOTHER, MOTHER_NRIC)
        self.doc(app, 'birth_certificate', '', {
            'bc_child_name': child_name, 'bc_child_nric': '030303-14-0211',
            'bc_mother_name': MOTHER, 'bc_mother_nric': MOTHER_NRIC}, vision_fields_run_at=timezone.now())
        return app

    def test_a_certificate_of_the_student_links_her_mother(self):
        self.assertEqual(self.income(self.mother_case('ANIS A/P RAMAN')), [])

    def test_a_certificate_of_another_child_is_not_proof_of_her_mother(self):
        # BrightPath #23 (owner 2026-09-08): proving the income must not settle who somebody's parent is.
        app = self.mother_case('LATHA A/P GOPAL')
        ApplicantDocument.objects.filter(application=app, doc_type='birth_certificate').update(
            vision_fields={'fields': {'bc_child_name': 'LATHA A/P GOPAL', 'bc_child_nric': '000101-08-9999',
                                      'bc_mother_name': MOTHER, 'bc_mother_nric': MOTHER_NRIC},
                           'warnings': [], 'student_verdict': 'ok', 'error': ''})
        self.assertEqual(self.income(app), ['income_unverifiable'])


class TestOcrNameGuard(TestCase):
    def test_fused_header_fragment_is_garbled(self):
        self.assertTrue(_name_looks_garbled('RAJAANMALAYS'))      # MALAYSIA header bled in
        self.assertTrue(_name_looks_garbled('SITIWARGANEGARA'))

    def test_clean_names_are_not_garbled(self):
        self.assertFalse(_name_looks_garbled('MAHENDIRAN A/L MUTHIAIAH'))
        self.assertFalse(_name_looks_garbled('RAJ KUMAR'))
        self.assertFalse(_name_looks_garbled('NIRMALA DEVI'))     # contains MALA, not MALAYS

    def test_extract_name_blanks_a_garbled_read(self):
        text = '000101105279\nRAJAANMALAYS\nKAD PENGENALAN'
        self.assertEqual(_extract_name(text), '')


class TestPatronymicFromIc(_Base):
    """#88: a typed profile name WITHOUT the A/P connector must not lose the father link when
    the student's own verified IC carries it — `student_name_for_link` prefers the IC read
    (same identity, anchored) so a dispositive STR settles income Certain, not Unsure."""

    def _app88(self, suffix, profile_name='THIVYA THANGARAJAN', ic_name='THIVYA A/P THANGARAJAN'):
        p = StudentProfile.objects.create(
            supabase_user_id=f'pat-{suffix}', name=profile_name, nric='000101-08-0788')
        app = ScholarshipApplication.objects.create(
            cohort=self.cohort, profile=p, status='shortlisted',
            income_route='str', income_earner='father')
        if ic_name:
            self._doc(app, 'ic', '', vision_name=ic_name)
        self._doc(app, 'parent_ic', 'father', vision_name='THANGARAJAN A/L CHANDARIAH')
        return app

    def test_prefers_ic_read_when_typed_name_lacks_marker(self):
        app = self._app88('a')
        self.assertEqual(income_engine.student_name_for_link(app), 'THIVYA A/P THANGARAJAN')

    def test_keeps_typed_name_when_it_has_marker(self):
        app = self._app88('b', profile_name='THIVYA A/P THANGARAJAN')
        self.assertEqual(income_engine.student_name_for_link(app), 'THIVYA A/P THANGARAJAN')

    def test_ignores_ic_read_of_a_different_person(self):
        # The IC-name substitution is anchored on SAME-person agreement — a mismatching IC
        # read must never be adopted for the patronymic.
        app = self._app88('c', ic_name='KAVITHA A/P RAJAN')
        self.assertEqual(income_engine.student_name_for_link(app), 'THIVYA THANGARAJAN')

    def test_no_ic_uploaded_falls_back_to_typed_name(self):
        app = self._app88('d', ic_name='')
        self.assertEqual(income_engine.student_name_for_link(app), 'THIVYA THANGARAJAN')

    def test_str_precedence_fires_for_marker_less_typed_name(self):
        # The #88 regression end-to-end: dispositive current STR (father) + father IC + a
        # typed name without the connector -> income VERIFIED with the relationship
        # confirmed (was: 'recommend' + income_unverified_needs_interview).
        from apps.scholarship.verdict_engine import build_verdict
        app = self._app88('e')
        # Request #90 P2f2c2: the card points count the IC No tie and an STR document (key document
        # v1.3, lines 89-90 and 660), so the fixture carries the father's IC number and his STR.
        app.documents.filter(doc_type='parent_ic').update(vision_nric='000101-01-1111')
        self._doc(app, 'str', '', vision_fields={'fields': {
            'recipient_name': 'THANGARAJAN A/L CHANDARIAH', 'recipient_nric': '000101-01-1111',
            'status': 'Lulus', 'year': '2026'}, 'student_verdict': 'ok', 'error': ''})
        with patch_engine(income_engine, 'household_str_status',
                        return_value=('current', 'father')):
            income = next(f for f in build_verdict(app) if f['fact'] == 'income')
        self.assertEqual(income['status'], 'verified')
        codes = [e['code'] for e in income['evidence']]
        self.assertIn('relationship_confirmed', codes)
        self.assertIn('str_verified', codes)
        self.assertEqual(income['unresolved'], [])
