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
from django.utils import timezone

from apps.scholarship import help_engine
from apps.scholarship.income_engine import (income_cluster_advice, relationship_doc_for,
                                            student_bc_check, student_income_ic_check)
from apps.scholarship.services.document_gate import document_codes
from apps.scholarship.tests.factories import clean_card_documents, make_application, make_cohort, make_student
from apps.scholarship.tests.test_income_evidence_homes import _doc

STUDENT = 'KAVIN KUMAR'                 # no connector: the patronymic cannot link the father
STUDENT_IC = '030303-10-1235'
FATHER = 'KUMAR SELVAM'                 # first name = the student's last name (a sign only)
FATHER_IC = '000101-10-5677'
GRANDFATHER = 'SELVAM RAJU'
MOTHER = 'MEENA DEVI'
MOTHER_IC = '000101-10-5222'
STRANGER = 'ARJUN NAIR'
STRANGER_IC = '030303-08-1239'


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

    def _open(self, route='salary', earner='father'):
        """An OPEN application (the card gate speaks only before submit): his IC is on file and her own
        IC, results and offer letter are clean, so only the Income card can speak."""
        app = make_application('shortlisted', cohort=self.cohort,
                               student=make_student(name=STUDENT, nric=STUDENT_IC),
                               income_route=route, income_earner=earner,
                               income_working_members=[earner] if route == 'salary' else [],
                               father_name=FATHER, mother_name=MOTHER, father_occupation='private',
                               mother_occupation='homemaker', other_family_members=[])
        _doc(app, 'parent_ic', earner, name=FATHER, nric=FATHER_IC)
        clean_card_documents(app)
        return app

    def _proof(self, app, kind):
        if kind == 'str':
            _doc(app, 'str', 'father', fields={
                'recipient_name': FATHER, 'recipient_nric': FATHER_IC, 'status': 'Lulus',
                'year': str(timezone.localdate().year), 'source_type': 'semakan_status'})
        else:
            _doc(app, 'salary_slip', 'father', fields={
                'name': FATHER, 'nric': FATHER_IC, 'gross_income': '1800.00',
                'period': timezone.localdate().strftime('%B %Y')})

    def _card(self, app):
        """(band, points, the card's open reasons, the codes that stop her before submit)."""
        from apps.scholarship.verdict_engine import build_verdict
        income = next(f for f in build_verdict(app) if f['fact'] == 'income')
        return (income.get('band'), income.get('points'), [i['code'] for i in income['unresolved']],
                document_codes(app))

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
        """The certificate is asked for, never required: the father's own certificate (wrong child) beside
        his good STR changes nothing at the card gate against the same family with no certificate."""
        without = self._open('str')
        self._proof(without, 'str')
        app = self._open('str')
        self._proof(app, 'str')
        self._bc(app, FATHER, FATHER_IC, father=GRANDFATHER)
        (b1, p1, _r1, c1), (b2, p2, _r2, c2) = self._card(app), self._card(without)
        self.assertEqual((b1, p1, c1), (b2, p2, c2))          # same band, points and stop; only the reason differs
        self.assertNotIn('income_document_unreadable', c1)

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
        app = self._old_bc_case('030303-14-0003')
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


class AnotherChildsCertificateOnTheCardGate(_Base):
    """Extra check (#90 Sprint 3): a birth certificate that names a DIFFERENT child (a sibling, or no one on
    file), uploaded where the student's own belongs. What does the card gate do with it, in three families?
    Before submit it never counts against her (owner ruling W1, 2026-12-13: nobody can judge this father's
    link, so it is grey); after submit the link is red, as it was."""

    def _sibling(self, app):
        """A sibling's certificate: another child, the father (and mother) named as the parents."""
        self._bc(app, 'ARJUN KUMAR', STRANGER_IC, father=FATHER, father_nric=FATHER_IC,
                 mother=MOTHER, mother_nric=MOTHER_IC)

    def _stranger(self, app):
        self._bc(app, STRANGER, STRANGER_IC, father=GRANDFATHER)

    def _own(self, app):
        self._bc(app, STUDENT, STUDENT_IC, father=FATHER, father_nric=FATHER_IC, mother=MOTHER,
                 mother_nric=MOTHER_IC)

    def _check(self, route, proof, shape, submitted=False):
        app = self._open(route)
        if proof:
            self._proof(app, proof)
        getattr(self, '_' + shape)(app)
        if submitted:
            app.profile_completed_at = timezone.now()
            app.save()
        return self._card(app)

    # Band, points, open reasons, codes that stop her before submit. A student with no connector in her name
    # needs HER OWN certificate to link her father, so after submit every family below that has none is
    # unverifiable. Before submit she may sign on the other papers, exactly as with no certificate at all.
    def test_a_good_str_plus_another_childs_certificate(self):
        for shape in ('sibling', 'stranger'):
            with self.subTest(shape=shape):
                self.assertEqual(self._check('str', 'str', shape), ('certain', 0, [], []))
                self.assertEqual(self._check('str', 'str', shape, submitted=True),
                                 ('unverifiable', 6, ['father_patronymic_mismatch'], []))
        # control: her own certificate in the same slot, the same STR: certain, nothing stops her
        self.assertEqual(self._check('str', 'str', 'own'), ('certain', 0, [], []))

    def test_a_good_payslip_plus_another_childs_certificate(self):
        for shape in ('sibling', 'stranger'):
            with self.subTest(shape=shape):
                self.assertEqual(self._check('salary', 'slip', shape),
                                 ('probable', 0, ['income_unverified_needs_interview'], []))
                self.assertEqual(self._check('salary', 'slip', shape, submitted=True),
                                 ('unverifiable', 6, ['father_patronymic_mismatch'], []))
        # control: her own certificate: probable, 0 points, nothing stops her
        self.assertEqual(self._check('salary', 'slip', 'own'),
                         ('probable', 0, ['income_unverified_needs_interview'], []))

    def test_no_other_income_paper_plus_another_childs_certificate(self):
        for shape in ('sibling', 'stranger'):
            with self.subTest(shape=shape):
                self.assertEqual(self._check('salary', '', shape),
                                 ('unverifiable', 9, ['income_unverified_needs_interview'], ['income_unverifiable']))
                self.assertEqual(self._check('salary', '', shape, submitted=True),
                                 ('unverifiable', 15, ['father_patronymic_mismatch'], []))
        # control: her own certificate alone does not carry the card: unverifiable, 9 points
        self.assertEqual(self._check('salary', '', 'own'),
                         ('unverifiable', 9, ['income_unverified_needs_interview'], ['income_unverifiable']))
