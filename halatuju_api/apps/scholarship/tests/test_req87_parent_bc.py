"""Request #87: a parent's OWN birth certificate uploaded in the student's slot.

A student whose name carries no connector (no A/L, A/P, BIN, ...) cannot be linked to the father by
the patronymic, so the father link falls back to the birth certificate (#55). When the certificate
uploaded is the father's (or mother's) OWN, its child row names that parent, not the student: the
link is a 'mismatch', and the coach used to blame the parent's MyKad.

Owner rulings this file pins:

* the link stays 'mismatch' (no verdict rule changes, no block lifted, no green from a name pattern);
* the coach names the ONE fix: the student's OWN birth certificate (``bc_not_own``);
* a real IC mismatch keeps ``income_relationship_mismatch``;
* the certificate is asked for, never required: no new blocker.

All names and IC numbers are made up.
"""
from django.test import SimpleTestCase, TestCase

from apps.scholarship import help_engine
from apps.scholarship.income_engine import (income_cluster_advice, relationship_doc_for,
                                            student_bc_check, student_income_ic_check)
from apps.scholarship.services.blockers import document_unreadable_blockers
from apps.scholarship.tests.factories import make_application, make_cohort, make_student
from apps.scholarship.tests.test_income_evidence_homes import _doc

STUDENT = 'KAVIN KUMAR'                 # no connector: the patronymic cannot link the father
STUDENT_IC = '050505-10-1235'
FATHER = 'KUMAR SELVAM'                 # first name = the student's last name (a sign only)
FATHER_IC = '750505-10-5677'
GRANDFATHER = 'SELVAM RAJU'
MOTHER = 'MEENA DEVI'
MOTHER_IC = '780808-10-5222'
STRANGER = 'ARJUN NAIR'
STRANGER_IC = '060606-08-1239'


class _Base(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(year=2026)

    def _app(self, earner='father', student=STUDENT):
        return make_application('submitted', cohort=self.cohort,
                                student=make_student(name=student, nric=STUDENT_IC),
                                income_route='salary', income_earner=earner,
                                income_working_members=[earner])

    def _bc(self, app, child, child_nric, *, father='', father_nric='', mother='', mother_nric=''):
        return _doc(app, 'birth_certificate', fields={
            'bc_child_name': child, 'bc_child_nric': child_nric,
            'bc_father_name': father, 'bc_father_nric': father_nric,
            'bc_mother_name': mother, 'bc_mother_nric': mother_nric})

    def _father_case(self, *, bc='father'):
        app = self._app('father')
        ic = _doc(app, 'parent_ic', 'father', name=FATHER, nric=FATHER_IC)
        _doc(app, 'salary_slip', 'father', fields={'name': FATHER, 'nric': FATHER_IC})
        if bc == 'father':          # the father's OWN certificate: he is the child on it
            self._bc(app, FATHER, FATHER_IC, father=GRANDFATHER)
        elif bc == 'own':           # the student's own: the student is the child, the father named
            self._bc(app, STUDENT, STUDENT_IC, father=FATHER, father_nric=FATHER_IC,
                     mother=MOTHER, mother_nric=MOTHER_IC)
        elif bc == 'stranger':      # someone else's entirely: no parent on file is its child
            self._bc(app, STRANGER, STRANGER_IC, father=GRANDFATHER)
        return app, ic


class FatherOwnCertificateTests(_Base):
    """The request #87 case: the father's own certificate on a no-connector student."""

    def test_check_says_not_own_and_whose(self):
        app, _ic = self._father_case()
        from apps.scholarship.document_snapshot import latest_doc
        chk = student_bc_check(latest_doc(app, 'birth_certificate'))
        self.assertTrue(chk['not_own'])
        self.assertEqual(chk['looks_like'], 'father')
        self.assertEqual(chk['child_status'], 'mismatch')     # the row is unchanged

    def test_link_stays_mismatch(self):
        _app, ic = self._father_case()
        self.assertEqual(student_income_ic_check(ic)['name_status'], 'mismatch')

    def test_coach_asks_for_the_students_own_certificate(self):
        app, _ic = self._father_case()
        self.assertEqual(income_cluster_advice(app, 'father'), 'bc_not_own')

    def test_no_new_blocker(self):
        app, _ic = self._father_case()
        self.assertNotIn('income_document_unreadable', document_unreadable_blockers(app))

    def _old_bc_case(self, child_number):
        """Review r1: the real shape. A father's own certificate is decades old, so it prints no
        MyKad number, or an old-format one; the name decides."""
        app = self._app('father')
        _doc(app, 'parent_ic', 'father', name=FATHER, nric=FATHER_IC)
        _doc(app, 'salary_slip', 'father', fields={'name': FATHER, 'nric': FATHER_IC})
        self._bc(app, FATHER, child_number, father=GRANDFATHER)
        return app

    def test_no_number_on_the_fathers_certificate(self):
        app = self._old_bc_case('')
        self.assertEqual(income_cluster_advice(app, 'father'), 'bc_not_own')

    def test_old_format_number_on_the_fathers_certificate(self):
        app = self._old_bc_case('4123456')
        self.assertEqual(income_cluster_advice(app, 'father'), 'bc_not_own')

    def test_a_full_number_that_is_not_the_fathers_is_no_claim(self):
        """A 12-digit number far from the father's card still speaks: same name, other person."""
        app = self._old_bc_case('990909-14-0003')
        from apps.scholarship.document_snapshot import latest_doc
        self.assertFalse(student_bc_check(latest_doc(app, 'birth_certificate'))['not_own'])
        self.assertEqual(income_cluster_advice(app, 'father'), 'income_relationship_mismatch')

    def _names_the_father_as_parent(self, child, mother=''):
        """Review r2: a certificate whose FATHER row names the father on file is not his own."""
        app = self._app('father')
        _doc(app, 'parent_ic', 'father', name=FATHER, nric=FATHER_IC)
        _doc(app, 'salary_slip', 'father', fields={'name': FATHER, 'nric': FATHER_IC})
        self._bc(app, child, '', father=FATHER, mother=mother)
        from apps.scholarship.document_snapshot import latest_doc
        return app, student_bc_check(latest_doc(app, 'birth_certificate'))

    def test_a_misread_own_certificate_is_no_claim(self):
        """The student's own certificate with the father's name misread into the child row."""
        app, chk = self._names_the_father_as_parent(FATHER)
        self.assertFalse(chk['not_own'])
        self.assertNotEqual(income_cluster_advice(app, 'father'), 'bc_not_own')

    def test_a_siblings_certificate_is_no_claim(self):
        """A sibling named after the grandfather: word order aside, the name scores like the father's."""
        app, chk = self._names_the_father_as_parent('SELVAM KUMAR')
        self.assertFalse(chk['not_own'])
        self.assertNotEqual(income_cluster_advice(app, 'father'), 'bc_not_own')

    def test_the_mother_named_as_mother_is_no_claim(self):
        app = self._app('father')
        _doc(app, 'parent_ic', 'father', name=FATHER, nric=FATHER_IC)
        _doc(app, 'parent_ic', 'mother', name=MOTHER, nric=MOTHER_IC)
        self._bc(app, FATHER, '', father=GRANDFATHER, mother=MOTHER, mother_nric=MOTHER_IC)
        from apps.scholarship.document_snapshot import latest_doc
        self.assertFalse(student_bc_check(latest_doc(app, 'birth_certificate'))['not_own'])


class OtherCertificateTests(_Base):

    def test_students_own_certificate_links_the_father(self):
        app, ic = self._father_case(bc='own')
        from apps.scholarship.document_snapshot import latest_doc
        chk = student_bc_check(latest_doc(app, 'birth_certificate'))
        self.assertFalse(chk['not_own'])
        self.assertEqual(chk['looks_like'], '')
        self.assertEqual(student_income_ic_check(ic)['name_status'], 'match')
        self.assertNotIn(income_cluster_advice(app, 'father'),
                         ('bc_not_own', 'income_relationship_mismatch'))

    def test_a_strangers_certificate_is_no_claim(self):
        """Conservative: a red child row that matches no parent on file says nothing new."""
        app, ic = self._father_case(bc='stranger')
        from apps.scholarship.document_snapshot import latest_doc
        chk = student_bc_check(latest_doc(app, 'birth_certificate'))
        self.assertFalse(chk['not_own'])
        self.assertEqual(chk['looks_like'], '')
        self.assertEqual(student_income_ic_check(ic)['name_status'], 'mismatch')
        self.assertEqual(income_cluster_advice(app, 'father'), 'income_relationship_mismatch')

    def test_mothers_own_certificate(self):
        app = self._app('mother')
        _doc(app, 'parent_ic', 'mother', name=MOTHER, nric=MOTHER_IC)
        _doc(app, 'salary_slip', 'mother', fields={'name': MOTHER, 'nric': MOTHER_IC})
        self._bc(app, MOTHER, MOTHER_IC, mother='LAKSHMI AMMAL')
        from apps.scholarship.document_snapshot import latest_doc
        chk = student_bc_check(latest_doc(app, 'birth_certificate'))
        self.assertEqual((chk['not_own'], chk['looks_like']), (True, 'mother'))
        self.assertEqual(income_cluster_advice(app, 'mother'), 'bc_not_own')

    def test_patronymic_decides_a_real_ic_mismatch(self):
        """A student WITH a connector: the father link is the patronymic, the certificate plays no
        part, so a wrong MyKad keeps income_relationship_mismatch even beside a parent's own BC."""
        app = self._app('father', student='KAVIN A/L MOHAN')
        _doc(app, 'parent_ic', 'father', name=FATHER, nric=FATHER_IC)
        _doc(app, 'salary_slip', 'father', fields={'name': FATHER, 'nric': FATHER_IC})
        self._bc(app, FATHER, FATHER_IC, father=GRANDFATHER)
        self.assertEqual(income_cluster_advice(app, 'father'), 'income_relationship_mismatch')


class NoGreenFromNamePatternTests(_Base):

    def test_no_certificate_leaves_the_link_unknown(self):
        """Owner ruling: the name pattern (father's first name = student's last name) is never a
        green. Without a certificate the father link stays 'unknown'."""
        _app, ic = self._father_case(bc='none')
        self.assertEqual(student_income_ic_check(ic)['name_status'], 'unknown')

    def test_certificate_is_not_required_for_a_father(self):
        self.assertEqual(relationship_doc_for('father'), '')
        app, _ic = self._father_case(bc='none')
        self.assertNotIn(income_cluster_advice(app, 'father'),
                         ('income_rel_doc_needed', 'income_rel_doc_unreadable', 'bc_not_own'))


class CoachTests(SimpleTestCase):

    def test_code_is_in_both_tables(self):
        self.assertIn('bc_not_own', help_engine.VERDICT_GUIDANCE)
        self.assertIn('bc_not_own', help_engine.VERDICT_FIX_HINT)

    def test_one_cause_one_action(self):
        hint = help_engine.VERDICT_FIX_HINT['bc_not_own']
        self.assertIn('ONE cause and ONE action', hint)
        self.assertIn('names them as the child', hint)
        self.assertIn('no "or"', hint)

    def test_specifics_name_the_parent(self):
        block = help_engine._specifics_block({'member': 'father', 'bc_looks_like': 'father'})
        self.assertIn("looks like their father's own birth certificate", block)


class NamePatternHintTests(_Base):
    """Request #87 part (b): the officer's grey "name pattern" hint on the father's card. A hint
    only (owner: no green from the name pattern): the link, the verdict and the ticks never read it."""

    def _shown(self, app, ic):
        from apps.scholarship.link_display import income_ic_display
        chk = student_income_ic_check(ic)
        return chk, income_ic_display(ic, chk)

    def test_fits_without_a_certificate_and_the_link_stays_unknown(self):
        app, ic = self._father_case(bc='none')
        chk, shown = self._shown(app, ic)
        self.assertTrue(shown['display_name_pattern'])
        self.assertEqual(chk['name_status'], 'unknown')           # never a green from the pattern
        self.assertNotIn('display_name_pattern', chk)             # the decision fields are untouched

    def test_advice_is_unchanged_by_the_hint(self):
        app, _ic = self._father_case(bc='none')
        self.assertNotEqual(income_cluster_advice(app, 'father'), 'bc_not_own')

    def test_no_hint_once_the_students_own_certificate_links_him(self):
        app, ic = self._father_case(bc='own')
        _chk, shown = self._shown(app, ic)
        self.assertFalse(shown['display_name_pattern'])

    def test_no_hint_when_the_pattern_does_not_fit(self):
        app = self._app('father')
        ic = _doc(app, 'parent_ic', 'father', name='RAVI SELVAM', nric=FATHER_IC)
        _chk, shown = self._shown(app, ic)
        self.assertFalse(shown['display_name_pattern'])

    def test_no_hint_when_the_connector_already_decides(self):
        app = self._app('father', student='KAVIN A/L KUMAR')
        ic = _doc(app, 'parent_ic', 'father', name=FATHER, nric=FATHER_IC)
        _chk, shown = self._shown(app, ic)
        self.assertFalse(shown['display_name_pattern'])

    def test_no_hint_for_the_mother(self):
        app = self._app('mother', student='KAVIN MEENA')
        ic = _doc(app, 'parent_ic', 'mother', name=MOTHER, nric=MOTHER_IC)
        _chk, shown = self._shown(app, ic)
        self.assertFalse(shown['display_name_pattern'])

    def test_officer_only(self):
        from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
        from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
        _app, ic = self._father_case(bc='none')
        self.assertTrue(AdminApplicantDocumentSerializer(ic).data['income_ic_check']['display_name_pattern'])
        self.assertNotIn('display_name_pattern', ApplicantDocumentSerializer(ic).data['income_ic_check'])
