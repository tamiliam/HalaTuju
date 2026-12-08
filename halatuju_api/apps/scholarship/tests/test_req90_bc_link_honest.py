"""Request #90: a READ birth certificate whose link is BLUE or AMBER is the reviewer's eye-check.

Two things, both under decisions.md #78 (only RED blocks; BLUE and AMBER go to the reviewer):

* the income card: with the STR verified and the certificate link the only gap, the fact says so in
  its own code, ``str_verified_bc_eye_check``. BLUE (one row exact, the other a far name beside an
  exact IC number) is Probable ('review'); AMBER is Unsure ('recommend'). RED is unchanged.
* the submit gate: only a certificate that told us nothing (or is not a certificate at all) asks for
  a clearer copy (``income_rel_doc_unreadable`` -> ``income_document_unreadable``). A blue or amber
  link on a read certificate no longer blocks.

All names and IC numbers are made up.
"""
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.income_engine import income_cluster_advice, student_bc_check
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.services.blockers import document_red_blockers, document_unreadable_blockers
from apps.scholarship.tests.factories import make_application, make_cohort, make_student
from apps.scholarship.tests.test_income_evidence_homes import _doc

STUDENT = 'DIVYA A/P RAMAN'
STUDENT_IC = '030303-14-0808'
MOTHER = 'KAMALA A/P SUPPIAH'
MOTHER_IC = '000101-14-5556'
FAR_IC = '030303-08-1234'          # a different person's number: many digits out
FAR_NAME = 'LATHA A/P GOPAL'
NEW_CODE = 'str_verified_bc_eye_check'


class _Base(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(year=2026)

    def _case(self, *, child=STUDENT, child_nric=STUDENT_IC, mother=MOTHER, mother_nric=MOTHER_IC,
              str_name=MOTHER, str_nric=MOTHER_IC, bc_fields=None, authenticity=None, read=True):
        app = make_application('submitted', cohort=self.cohort,
                               student=make_student(name=STUDENT, nric=STUDENT_IC),
                               income_route='str', income_earner='mother')
        _doc(app, 'parent_ic', 'mother', name=MOTHER, nric=MOTHER_IC)
        fields = bc_fields if bc_fields is not None else {
            'bc_child_name': child, 'bc_child_nric': child_nric,
            'bc_mother_name': mother, 'bc_mother_nric': mother_nric}
        bc = _doc(app, 'birth_certificate', fields=fields, authenticity=authenticity)
        if read:                                     # the field read ran (the gate's "processed")
            ApplicantDocument.objects.filter(id=bc.id).update(vision_fields_run_at=timezone.now())
            bc.refresh_from_db()
        _doc(app, 'str', fields={'recipient_name': str_name, 'recipient_nric': str_nric,
                                 'status': 'Lulus', 'year': str(timezone.localdate().year),
                                 'source_type': 'semakan_status'})
        return app, bc

    def _income(self, app):
        from apps.scholarship.verdict_engine import build_verdict
        fact = {f['fact']: f for f in build_verdict(app)}['income']
        return (fact['status'], [i['code'] for i in fact['evidence']],
                [i['code'] for i in fact['unresolved']])


class TestStrVerifiedBcEyeCheck(_Base):
    """Item 2: the honest reason when the STR is verified and only the certificate link is open."""

    def test_blue_link_is_probable_with_the_new_reason(self):
        # The child row: a far name beside the student's exact IC number (BLUE); the mother row exact.
        app, bc = self._case(child=FAR_NAME)
        self.assertEqual(student_bc_check(bc)['link'], 'amber')       # the chip: not G+G
        status, evidence, unresolved = self._income(app)
        self.assertEqual(status, 'review')
        self.assertIn('str_verified', evidence)
        self.assertEqual(unresolved, [NEW_CODE])

    def test_blue_mother_row_is_probable_too(self):
        # The STR is verified on the recipient's name alone, so the number chain (#9) does not hold.
        app, _ = self._case(mother=FAR_NAME, str_nric='')
        status, evidence, unresolved = self._income(app)
        self.assertIn('str_verified', evidence)
        self.assertEqual(status, 'review')
        self.assertEqual(unresolved, [NEW_CODE])

    def test_the_number_chain_still_vouches_for_a_blue_mother_row(self):
        # Unchanged: the certificate's mother number is the STR recipient's, so the chain makes the
        # parent row green and the link confirms (the new code never runs on a confirmed link).
        status, evidence, unresolved = self._income(self._case(mother=FAR_NAME)[0])
        self.assertEqual(status, 'verified')
        self.assertIn('relationship_confirmed', evidence)
        self.assertNotIn(NEW_CODE, unresolved)

    def test_amber_link_is_unsure_with_the_new_reason(self):
        # The exact child name beside a far child number: AMBER (a name is not unique).
        app, bc = self._case(child_nric=FAR_IC)
        self.assertEqual(student_bc_check(bc)['link'], 'amber')
        status, evidence, unresolved = self._income(app)
        self.assertEqual(status, 'recommend')
        self.assertIn('str_verified', evidence)
        self.assertEqual(unresolved, [NEW_CODE])

    def test_two_blue_rows_are_amber_not_blue(self):
        # B+B is AMBER in the link table; only G+B with an exact number is blue.
        app, _ = self._case(child=FAR_NAME, mother=FAR_NAME)
        status, _, unresolved = self._income(app)
        self.assertEqual(status, 'recommend')
        self.assertEqual(unresolved, [NEW_CODE])

    def test_red_link_is_unchanged(self):
        app, bc = self._case(child='SITI NUR AISYAH BINTI AHMAD', child_nric=FAR_IC)
        self.assertEqual(student_bc_check(bc)['link'], 'red')
        _, _, unresolved = self._income(app)
        self.assertIn('birth_cert_mismatch', unresolved)
        self.assertNotIn(NEW_CODE, unresolved)

    def test_green_link_is_unchanged(self):
        status, evidence, unresolved = self._income(self._case()[0])
        self.assertIn('relationship_confirmed', evidence)
        self.assertNotIn(NEW_CODE, unresolved)

    def test_str_not_verified_is_unchanged(self):
        # No recipient read off the STR: the STR is not verified, so the old open item stands.
        app, _ = self._case(child=FAR_NAME, str_name='', str_nric='')
        _, evidence, unresolved = self._income(app)
        self.assertNotIn('str_verified', evidence)
        self.assertNotIn(NEW_CODE, unresolved)


class TestBlueAndAmberDoNotBlockSubmit(_Base):
    """Item 3: only a certificate that told us nothing asks for a clearer copy at the gate."""

    def _blocks(self, app):
        return 'income_document_unreadable' in document_unreadable_blockers(app)

    def test_blue_link_does_not_block(self):
        app, _ = self._case(child=FAR_NAME)
        self.assertNotEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertFalse(self._blocks(app))

    def test_amber_link_does_not_block(self):
        app, _ = self._case(child_nric=FAR_IC)
        self.assertNotEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertFalse(self._blocks(app))

    def test_a_certificate_that_read_nothing_still_blocks(self):
        app, _ = self._case(bc_fields={'bc_child_name': '', 'bc_child_nric': '',
                                       'bc_mother_name': '', 'bc_mother_nric': ''})
        self.assertEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertTrue(self._blocks(app))

    def test_a_wrong_type_document_still_blocks_as_today(self):
        # A 'pending' link on a document the genuineness check calls not a birth certificate kept
        # the code before #90 and keeps it now.
        app, _ = self._case(child=FAR_NAME, authenticity='not_birth_certificate')
        self.assertEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertTrue(self._blocks(app))

    def test_a_read_our_outage_deferred_does_not_block_as_today(self):
        app, _ = self._case(bc_fields={}, read=True)
        ApplicantDocument.objects.filter(application=app, doc_type='birth_certificate').update(
            vision_fields={'student_verdict': 'review_manually'})
        self.assertNotEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertFalse(self._blocks(app))

    def test_red_link_is_unchanged(self):
        app, _ = self._case(child='SITI NUR AISYAH BINTI AHMAD', child_nric=FAR_IC)
        self.assertEqual(income_cluster_advice(app, 'mother'), 'income_relationship_mismatch')
        self.assertFalse(self._blocks(app))
        self.assertTrue(document_red_blockers(app))
