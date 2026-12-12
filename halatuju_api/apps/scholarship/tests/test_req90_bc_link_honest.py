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
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship import verdict_income_str
from apps.scholarship.income_engine import income_cluster_advice, student_bc_check
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.read_errors import IC_SECOND_OPINION_ERROR, IC_SECOND_OPINION_UNTIL
from apps.scholarship.services.document_gate import document_codes
from apps.scholarship.tests.factories import clean_card_documents, make_application, make_cohort, make_student
from apps.scholarship.tests.test_income_evidence_homes import _doc

STUDENT = 'DIVYA A/P RAMAN'
STUDENT_IC = '030303-14-0808'
MOTHER = 'KAMALA A/P SUPPIAH'
MOTHER_IC = '000101-14-5556'
FAR_IC = '030303-08-1234'          # a different person's number: many digits out
FAR_NAME = 'LATHA A/P GOPAL'
FATHER = 'RAMAN A/L MUNIANDY'
FATHER_IC = '000101-14-5677'
WRONG_CARD = 'VELU A/L SAMY'          # another man's card in the father's slot (the #9 chain case)
WRONG_CARD_IC = '000101-10-1111'
NEW_CODE = 'str_verified_bc_eye_check'


class _Base(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(year=2026)

    def _case(self, *, child=STUDENT, child_nric=STUDENT_IC, mother=MOTHER, mother_nric=MOTHER_IC,
              str_name=MOTHER, str_nric=MOTHER_IC, bc_fields=None, authenticity=None, read=True,
              stage='submitted'):
        app = make_application(stage, cohort=self.cohort,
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
        if stage != 'submitted':                     # an open application: her IC, slip and offer are clean
            clean_card_documents(app)
        return app, bc

    def _father_case(self, *, child=STUDENT, child_nric=STUDENT_IC, deferred=False):
        """A father earner on the STR route whose card in the slot is another man's, so the
        patronymic fails and the IC-NUMBER chain (#9: the certificate's father number is the STR
        recipient's) stands in for the parent row. The certificate's child row still decides."""
        app = make_application('submitted', cohort=self.cohort,
                               student=make_student(name=STUDENT, nric=STUDENT_IC),
                               income_route='str', income_earner='father')
        ic = _doc(app, 'parent_ic', 'father', name=WRONG_CARD, nric=WRONG_CARD_IC)
        if deferred:                                 # TD-390: the card's second opinion is owed
            ApplicantDocument.objects.filter(id=ic.id).update(vision_fields={
                IC_SECOND_OPINION_ERROR: 'service down',
                IC_SECOND_OPINION_UNTIL: timezone.now().timestamp() + 3600})
        bc = _doc(app, 'birth_certificate', fields={
            'bc_child_name': child, 'bc_child_nric': child_nric,
            'bc_father_name': FATHER, 'bc_father_nric': FATHER_IC})
        ApplicantDocument.objects.filter(id=bc.id).update(vision_fields_run_at=timezone.now())
        _doc(app, 'str', fields={'recipient_name': FATHER, 'recipient_nric': FATHER_IC,
                                 'status': 'Lulus', 'year': str(timezone.localdate().year),
                                 'source_type': 'semakan_status'})
        return app

    def _income(self, app):
        from apps.scholarship.verdict_engine import build_verdict
        fact = {f['fact']: f for f in build_verdict(app)}['income']
        return (fact['status'], [i['code'] for i in fact['evidence']],
                [i['code'] for i in fact['unresolved']])

    def _old_income(self, app):
        """The income fact as it was before #90's reason line (the eye check never answers)."""
        with mock.patch.object(verdict_income_str, '_bc_eye_check', return_value=''):
            return self._income(app)


class TestStrVerifiedBcEyeCheck(_Base):
    """Item 2: the honest reason when the STR is verified and only the certificate link is open."""

    def test_blue_link_is_certain_with_the_new_reason(self):
        # The child row: a far name beside the student's exact IC number (BLUE); the mother row exact.
        app, bc = self._case(child=FAR_NAME)
        self.assertEqual(student_bc_check(bc)['link'], 'amber')       # the chip: not G+G
        status, evidence, unresolved = self._income(app)
        # Key document v1.3, line 544: "STR all green, birth certificate child name red, child IC No green (the
        # #90 student; Relationship chip green with a note)" = 0 = Certain (was Probable: the certificate,
        # read before the read stamp existed, counted as still being read). The note stays.
        self.assertEqual(status, 'verified')
        self.assertIn('str_verified', evidence)
        self.assertEqual(unresolved, [NEW_CODE])

    def test_f1_str_matched_on_the_name_alone_keeps_the_old_line(self):
        # Review F1: the STR names the mother but carries no IC number, so only its NAME matched. The
        # new line needs BOTH; the blue mother row / blue child row keep today's wording and band.
        for kw in ({'mother': FAR_NAME}, {'child': FAR_NAME}):
            with self.subTest(**kw):
                app, _ = self._case(str_nric='', **kw)
                status, evidence, unresolved = self._income(app)
                self.assertIn('str_verified', evidence)
                self.assertNotIn(NEW_CODE, unresolved)
                self.assertEqual((status, evidence, unresolved), self._old_income(app))

    def test_f1_str_resolving_to_another_member_keeps_the_old_line(self):
        # Review F1: the STR is the FATHER's (his card is on file), the earner is the mother. The STR
        # is verified for the household, but it does not vouch for the earner: no new line.
        app, _ = self._case(child=FAR_NAME, str_name=FATHER, str_nric=FATHER_IC)
        _doc(app, 'parent_ic', 'father', name=FATHER, nric=FATHER_IC)
        status, evidence, unresolved = self._income(app)
        self.assertNotIn(NEW_CODE, unresolved)
        self.assertEqual((status, evidence, unresolved), self._old_income(app))

    def test_the_number_chain_still_vouches_for_a_blue_mother_row(self):
        # Unchanged: the certificate's mother number is the STR recipient's, so the chain makes the
        # parent row green and the link confirms (the new code never runs on a confirmed link).
        status, evidence, unresolved = self._income(self._case(mother=FAR_NAME)[0])
        self.assertEqual(status, 'verified')
        self.assertIn('relationship_confirmed', evidence)
        self.assertNotIn(NEW_CODE, unresolved)

    def test_amber_link_is_probable_with_the_new_reason(self):
        # The exact child name beside a far child number: AMBER (a name is not unique).
        app, bc = self._case(child_nric=FAR_IC)
        self.assertEqual(student_bc_check(bc)['link'], 'amber')
        status, evidence, unresolved = self._income(app)
        # Key document v1.3, line 545: STR all green and Relationship amber (a side scores 4-5) = 2 points = Probable (was Unsure).
        self.assertEqual(status, 'review')
        self.assertIn('str_verified', evidence)
        self.assertEqual(unresolved, [NEW_CODE])

    def test_two_blue_rows_are_certain_with_the_new_reason(self):
        # B+B is AMBER in the link table; only G+B with an exact number is blue.
        app, _ = self._case(child=FAR_NAME, mother=FAR_NAME)
        status, _, unresolved = self._income(app)
        # Key document v1.3, line 535: "both sides have a far name and an exact IC No ...: each side 3, chip
        # green with a note" = 0 points = Certain (was Probable, see the test above). The note stays.
        self.assertEqual(status, 'verified')
        self.assertEqual(unresolved, [NEW_CODE])

    def test_red_link_still_holds_her_through_the_red_card(self):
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


class TestFatherThroughTheChain(_Base):
    """Lead's addition: a father earner reaches the same banded rows only through the IC-number
    chain (#9) — his patronymic and his certificate fallback row are names alone, outside the
    bands. Through the chain the parent row is GREEN, so the child row alone sets the colour."""

    def test_blue_child_row_gives_the_new_reason(self):
        # A close child name beside a close child number: BLUE. Not 'exact number', so Unsure. (A
        # far name — the only BLUE with an exact number — fails the chain's own child-name test.)
        app = self._father_case(child='DIVYAA A/P RAMAN', child_nric='030303-14-0809')
        status, evidence, unresolved = self._income(app)
        self.assertIn('str_verified', evidence)
        # Key document v1.3, line 545: STR all green and Relationship amber (a side scores 4-5) = 2 points = Probable (was Unsure).
        self.assertEqual(status, 'review')
        self.assertEqual(unresolved, [NEW_CODE])

    def test_amber_child_row_gives_the_new_reason(self):
        app = self._father_case(child_nric=FAR_IC)
        status, evidence, unresolved = self._income(app)
        self.assertIn('str_verified', evidence)
        # Key document v1.3, line 88 (amber costs its weight) and lines 119-124: the other man's card in the slot
        # is amber on Name and IC No (1 + 1) and Relationship is amber (2) = 4 = Unsure.
        self.assertEqual(status, 'recommend')
        self.assertEqual(unresolved, [NEW_CODE])

    def test_red_child_row_is_unchanged(self):
        app = self._father_case(child='SITI NUR AISYAH BINTI AHMAD', child_nric=FAR_IC)
        status, evidence, unresolved = self._income(app)
        self.assertIn('father_patronymic_mismatch', unresolved)
        self.assertNotIn(NEW_CODE, unresolved)
        self.assertEqual((status, evidence, unresolved), self._old_income(app))

    def test_deferred_ic_mismatch_is_unchanged(self):
        # TD-390 softens the card's clash to 'pending'; that was a RED link, not an eye-check.
        app = self._father_case(child='SITI NUR AISYAH BINTI AHMAD', child_nric=FAR_IC, deferred=True)
        status, evidence, unresolved = self._income(app)
        self.assertNotIn(NEW_CODE, unresolved)
        self.assertEqual((status, evidence, unresolved), self._old_income(app))

    def test_deferred_ic_with_an_amber_chain_is_unchanged(self):
        # Review F2: a half-read earner card never gets the new line, whatever the rows say.
        app = self._father_case(child_nric=FAR_IC, deferred=True)
        status, evidence, unresolved = self._income(app)
        self.assertNotIn(NEW_CODE, unresolved)
        self.assertEqual((status, evidence, unresolved), self._old_income(app))


class TestEyeCheckReadsTheDecisionsOwnRows(SimpleTestCase):
    """Review F2, on `_bc_eye_check` itself: it answers only for a link the decision called
    'pending' BEFORE TD-390, with a fully read earner card, and only off the decision's own rows."""

    _SC = {'current_status': 'current', 'member': 'mother', 'name_status': 'match', 'nric_status': 'match'}

    def _row(self, band, number='exact'):
        return {'name': 'far', 'number': number, 'band': band, 'waiting': False}

    def _trail(self, **kw):
        rows = {'child': self._row('green'), 'parent': self._row('blue'), 'link': 'amber'}
        trail = {'ic_deferred': False, 'raw': 'pending', 'str_check': dict(self._SC), 'rows': lambda: rows}
        trail.update(kw)
        return trail

    def test_the_plain_case_answers(self):
        self.assertEqual(verdict_income_str._bc_eye_check('mother', self._trail()), 'blue')

    def test_a_link_red_before_td390_never_answers(self):
        self.assertEqual(verdict_income_str._bc_eye_check('mother', self._trail(raw='mismatch')), '')

    def test_a_deferred_earner_card_never_answers(self):
        self.assertEqual(verdict_income_str._bc_eye_check('mother', self._trail(ic_deferred=True)), '')

    def test_rows_that_disagree_with_the_decision_never_answer(self):
        green = {'child': self._row('green'), 'parent': self._row('green'), 'link': 'green'}
        self.assertEqual(verdict_income_str._bc_eye_check('mother', self._trail(rows=lambda: green)), '')

    def test_the_guardian_never_answers(self):
        sc = dict(self._SC, member='guardian')
        self.assertEqual(verdict_income_str._bc_eye_check('guardian', self._trail(str_check=sc)), '')

    def test_f1_each_str_condition_is_needed(self):
        for change in ({'nric_status': 'no_ref'}, {'name_status': 'no_ref'}, {'member': 'father'},
                       {'current_status': 'unconfirmed'}):
            with self.subTest(**change):
                trail = self._trail(str_check=dict(self._SC, **change))
                self.assertEqual(verdict_income_str._bc_eye_check('mother', trail), '')


class TestBlueAndAmberDoNotBlockSubmit(_Base):
    """Item 3: only a certificate that told us nothing asks for a clearer copy at the gate."""

    # CHANGED (#90 S3): these ran on a submitted application and read ``income_document_unreadable``. Before submit the
    # student is held by the Income CARD alone (key doc: Can't verify 6+ blocks, a red chip alone does not), so each
    # case is an open application and asks ``document_codes``.
    def _case(self, **kw):
        return super()._case(stage='shortlisted', **kw)

    def _blocks(self, app):
        return 'income_unverifiable' in document_codes(app)

    def _card(self, app):
        from apps.scholarship.verdict_engine import build_verdict
        card = next(f for f in build_verdict(app) if f['fact'] == 'income')
        return card['band'], card['points']

    def test_blue_link_does_not_block(self):
        app, _ = self._case(child=FAR_NAME)
        self.assertNotEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertFalse(self._blocks(app))
        self.assertEqual(self._card(app), ('certain', 0))

    def test_amber_link_does_not_block(self):
        app, _ = self._case(child_nric=FAR_IC)
        self.assertNotEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertFalse(self._blocks(app))
        self.assertEqual(self._card(app), ('probable', 2))      # a side scores 4-5: Relationship amber, weight 2

    def test_a_certificate_that_read_nothing_still_blocks(self):
        app, _ = self._case(bc_fields={'bc_child_name': '', 'bc_child_nric': '',
                                       'bc_mother_name': '', 'bc_mother_nric': ''})
        self.assertEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertTrue(self._blocks(app))
        self.assertEqual(self._card(app), ('unverifiable', 6))  # unreadable must-have: Type 2 + Relationship 2, all red

    def test_f5_a_grey_mother_link_still_blocks_though_the_father_rows_read(self):
        # Review F5: the rows that make the mother's link read nothing (child + mother blank), but
        # the father's rows did, so the document is not "all blank". The link is GREY with the
        # mother's card read — not blue or amber — and it still asks for a clearer copy.
        app, bc = self._case(bc_fields={'bc_child_name': '', 'bc_child_nric': '',
                                        'bc_mother_name': '', 'bc_mother_nric': '',
                                        'bc_father_name': FATHER, 'bc_father_nric': FATHER_IC})
        self.assertEqual(student_bc_check(bc)['link'], 'grey')
        self.assertEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertTrue(self._blocks(app))
        self.assertEqual(self._card(app), ('unverifiable', 6))

    def test_r2_a_grey_child_row_beside_a_green_mother_row_no_longer_blocks(self):
        # Review r2: the child row read nothing, the mother's name + number are exact. The link is
        # AMBER (a grey row with its reference in) and the certificate is partly unread.
        # CHANGED (#90 S3): it blocked as income_document_unreadable. Key doc, Income: the mother row is green, so the
        # Relationship chip is not red and the card is Probable 0 (never a false Certain, a question stays open).
        app, bc = self._case(child='', child_nric='')
        self.assertEqual(student_bc_check(bc)['link'], 'amber')
        self.assertEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertFalse(self._blocks(app))
        self.assertEqual(self._card(app), ('probable', 0))

    def test_r2_a_grey_mother_row_beside_a_green_child_row_still_blocks(self):
        app, bc = self._case(mother='', mother_nric='')
        self.assertEqual(student_bc_check(bc)['link'], 'amber')
        self.assertEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertTrue(self._blocks(app))
        self.assertEqual(self._card(app), ('unverifiable', 6))   # the mother row is the one the link needs

    def test_r2_blue_beside_green_still_does_not_block(self):
        # Unchanged #90 behaviour: no grey row, so the blue row is the reviewer's eye-check.
        app, _ = self._case(child=FAR_NAME)
        from apps.scholarship.income_engine.advice import _decision_link_rows
        from apps.scholarship.income_engine.identity_checks import _member_ic_doc, student_income_ic_check
        ic = _member_ic_doc(app, 'mother')
        rows = _decision_link_rows(app, 'mother', ic, student_income_ic_check(ic))
        self.assertEqual({rows['child']['band'], rows['parent']['band']}, {'blue', 'green'})
        self.assertNotEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertFalse(self._blocks(app))
        self.assertEqual(self._card(app), ('certain', 0))

    def test_a_wrong_type_document_still_blocks_as_today(self):
        # A 'pending' link on a document the genuineness check calls not a birth certificate kept
        # the code before #90 and keeps it now.
        app, _ = self._case(child=FAR_NAME, authenticity='not_birth_certificate')
        self.assertEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertTrue(self._blocks(app))
        self.assertEqual(self._card(app), ('unverifiable', 12))  # a wrong-type paper: all its chips red, 3x

    def test_a_read_our_outage_deferred_does_not_block_as_today(self):
        app, _ = self._case(bc_fields={}, read=True)
        ApplicantDocument.objects.filter(application=app, doc_type='birth_certificate').update(
            vision_fields={'student_verdict': 'review_manually'})
        self.assertNotEqual(income_cluster_advice(app, 'mother'), 'income_rel_doc_unreadable')
        self.assertFalse(self._blocks(app))
        self.assertEqual(self._card(app), ('certain', 0))        # our outage is a waiting paper: no points

    def test_red_link_still_holds_her_through_the_red_card(self):
        app, _ = self._case(child='SITI NUR AISYAH BINTI AHMAD', child_nric=FAR_IC)
        self.assertEqual(income_cluster_advice(app, 'mother'), 'income_relationship_mismatch')
        # CHANGED (#90 S3): the red link used to hold her through document_red_blockers. Key doc, Income: the
        # Relationship chip is red (weight 2, 3x = 6) = Can't verify, and the red card holds her.
        self.assertTrue(self._blocks(app))
        self.assertEqual(self._card(app), ('unverifiable', 6))
