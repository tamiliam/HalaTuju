"""TD-1053: a paper that is NOT a birth certificate must not decide who the student's parent is.

``relationship_inputs_and_numbers`` read the names (and IC numbers) off whatever lay in the
birth-certificate slot and never looked at the stored flag, so a wrong-type paper could make the
mother's card green (matching names) or red (clashing names). The officer's card and the verdict
already blanked such a paper (``verdict_engine._usable_relationship_fields``, #27).

``suspect`` and unscored certificates are read exactly as before.

All names and IC numbers are made up.
"""
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.income_engine import student_income_ic_check
from apps.scholarship.income_engine.advice import _decision_link_rows
from apps.scholarship.income_engine.relationships import relationship_inputs_and_numbers
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import clean_card_documents, make_application, make_cohort, make_student
from apps.scholarship.tests.test_income_evidence_homes import _doc

STUDENT = 'DIVYA A/P RAMAN'
STUDENT_IC = '030303-14-0808'
ONE_NAME = 'DIVYA'                   # a student's name that carries no father's name (#55)
MOTHER = 'KAMALA A/P SUPPIAH'
MOTHER_IC = '000101-14-5556'
FATHER = 'RAMAN A/L MUNIANDY'
FATHER_IC = '000101-14-5677'
OTHER = 'LATHA A/P GOPAL'
OTHER_MAN = 'VELU A/L SAMY'
OTHER_IC = '000101-10-1111'
WRONG = 'not_birth_certificate'


class _Base(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(year=2026)

    def _link(self, member, *, student=STUDENT, authenticity=None, clash=False, blank=False):
        """The member's card beside one paper in the birth-certificate slot (salary route, so no
        STR and no IC-number chain can speak for the parent). Returns (application, card)."""
        app = make_application('submitted', cohort=self.cohort,
                               student=make_student(name=student, nric=STUDENT_IC),
                               income_route='salary', income_working_members=[member])
        name, nric = {'mother': (MOTHER, MOTHER_IC), 'father': (FATHER, FATHER_IC)}[member]
        ic = _doc(app, 'parent_ic', member, name=name, nric=nric)
        fields = {'bc_child_name': student, 'bc_child_nric': STUDENT_IC,
                  'bc_mother_name': OTHER if clash else MOTHER,
                  'bc_mother_nric': OTHER_IC if clash else MOTHER_IC,
                  'bc_father_name': OTHER_MAN if clash else FATHER,
                  'bc_father_nric': OTHER_IC if clash else FATHER_IC}
        _doc(app, 'birth_certificate', fields={k: '' for k in fields} if blank else fields,
             authenticity=authenticity)
        return app, ic

    def _status(self, member, **kw):
        return student_income_ic_check(self._link(member, **kw)[1])['name_status']


class TestAWrongPaperSaysNothing(_Base):

    def test_mother_matching_names_give_no_match(self):
        self.assertEqual(self._status('mother', authenticity=WRONG), 'pending')

    def test_mother_clashing_names_give_no_mismatch(self):
        self.assertEqual(self._status('mother', authenticity=WRONG, clash=True), 'pending')

    def test_father_of_a_one_name_student_matching_names_give_no_match(self):
        self.assertNotIn(self._status('father', student=ONE_NAME, authenticity=WRONG),
                         ('match', 'mismatch'))

    def test_father_of_a_one_name_student_clashing_names_give_no_mismatch(self):
        self.assertNotIn(self._status('father', student=ONE_NAME, authenticity=WRONG, clash=True),
                         ('match', 'mismatch'))

    def test_the_legacy_wrong_type_spelling_counts_too(self):
        self.assertEqual(self._status('mother', authenticity='wrong_type'), 'pending')

    def test_the_numbers_go_blank_with_the_names(self):
        app, _ = self._link('mother', authenticity=WRONG)
        *names, nums = relationship_inputs_and_numbers(app, 'mother', MOTHER, MOTHER_IC)
        self.assertEqual(names, ['', '', '', '', ''])
        self.assertEqual((nums['child'], nums['mother']), ('', ''))
        self.assertEqual((nums['student'], nums['ic']), (STUDENT_IC, MOTHER_IC))

    def test_an_unreadable_certificate_gives_neither(self):
        # Already so before TD-1053: "unreadable" means every field is blank.
        for member, student in (('mother', STUDENT), ('father', ONE_NAME)):
            with self.subTest(member=member):
                self.assertNotIn(self._status(member, student=student, blank=True),
                                 ('match', 'mismatch'))


class TestWhatStaysTheSame(_Base):

    def test_a_father_linked_by_the_students_name_needs_no_certificate(self):
        for authenticity in (None, 'genuine', 'suspect', WRONG):
            with self.subTest(authenticity=authenticity):
                self.assertEqual(self._status('father', authenticity=authenticity), 'match')

    def test_genuine_unscored_and_suspect_certificates_are_read(self):
        for authenticity in (None, 'genuine', 'suspect'):
            for member, student in (('mother', STUDENT), ('father', ONE_NAME)):
                with self.subTest(authenticity=authenticity, member=member):
                    self.assertEqual(self._status(member, student=student,
                                                  authenticity=authenticity), 'match')
                    self.assertEqual(self._status(member, student=student, clash=True,
                                                  authenticity=authenticity), 'mismatch')

    def test_the_two_callers_agree(self):
        # ``_decision_link_rows`` gives rows only where the card's own answer is 'pending'.
        for authenticity, clash in ((None, False), ('suspect', True), (WRONG, False), (WRONG, True)):
            with self.subTest(authenticity=authenticity, clash=clash):
                app, ic = self._link('mother', authenticity=authenticity, clash=clash)
                icc = student_income_ic_check(ic)
                rows = _decision_link_rows(app, 'mother', ic, icc)
                self.assertEqual(rows is not None, icc['name_status'] == 'pending')


def codes(items):
    return sorted(i['code'] for i in items)


def record(app):
    """Everything the parent's link can move, as plain values: what the student and officer see."""
    from apps.scholarship.card_chips_income import served_income_chips
    from apps.scholarship.check2_queries import sync_check2_queries
    from apps.scholarship.income_engine import income_cluster_advice
    from apps.scholarship.income_route_follow import align_route_to_documents
    from apps.scholarship.resolution import doc_match_verdict, sync_resolution_items
    from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
    from apps.scholarship.services.consent_blockers import consent_blocking_slots
    from apps.scholarship.services.document_gate import document_codes
    from apps.scholarship.verdict_engine import build_verdict
    ics = {d.household_member: d for d in ApplicantDocument.objects.filter(
        application=app, doc_type='parent_ic').select_related('application')}
    bc = ApplicantDocument.objects.get(application=app, doc_type='birth_certificate')
    out = {'link': {m: student_income_ic_check(d)['name_status'] for m, d in ics.items()},
           'advice': {m: income_cluster_advice(app, m) for m in ics},
           'ask_held_by': {m: doc_match_verdict(d) for m, d in ics.items()}}
    out['chip'] = {(d.household_member or 'certificate'): [
        (c.get('earner', ''), c['status']) for c in
        (served_income_chips(d, ApplicantDocumentSerializer()) or {}).get('rows', [])
        if c['key'] == 'relationship'] for d in [*ics.values(), bc]}
    card = next(f for f in build_verdict(app) if f['fact'] == 'income')
    out['card'] = (card['band'], card['points'])
    out['verdict'] = (card['status'], codes(card['evidence']), codes(card['unresolved']))
    out['blockers'] = [c for c in document_codes(app)]
    out['slots'] = [sorted(map(str, group)) for group in consent_blocking_slots(app)]
    out['route'] = align_route_to_documents(app)
    sync_resolution_items(app)
    sync_check2_queries(app)
    out['asks'] = sorted((i.code, i.doc_type, i.status) for i in app.resolution_items.all())
    return out


class _Cases(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(year=2026)

    def _app(self, stage, *, clash, route='str', earner='mother', father_ic=False, has_str=True,
             payslip=False, authenticity=WRONG):
        app = make_application(stage, cohort=self.cohort,
                               student=make_student(name=STUDENT, nric=STUDENT_IC),
                               income_route=route, income_earner=earner)
        _doc(app, 'parent_ic', 'mother', name=MOTHER, nric=MOTHER_IC)
        if father_ic:
            _doc(app, 'parent_ic', 'father', name=FATHER, nric=FATHER_IC)
        bc = _doc(app, 'birth_certificate', authenticity=authenticity, fields={
            'bc_child_name': STUDENT, 'bc_child_nric': STUDENT_IC,
            'bc_mother_name': OTHER if clash else MOTHER,
            'bc_mother_nric': OTHER_IC if clash else MOTHER_IC})
        ApplicantDocument.objects.filter(id=bc.id).update(vision_fields_run_at=timezone.now())
        if has_str:
            _doc(app, 'str', fields={'recipient_name': MOTHER, 'recipient_nric': MOTHER_IC,
                                     'status': 'Lulus', 'year': str(timezone.localdate().year),
                                     'source_type': 'semakan_status'})
        if payslip:
            _doc(app, 'salary_slip', 'mother', fields={'name': MOTHER, 'nric': MOTHER_IC,
                                                       'gross': 'RM 1,800.00'})
        clean_card_documents(app)
        return app

    def case_a(self, *, clash, stage='shortlisted', **kw):
        return self._app(stage, clash=clash, father_ic=True, **kw)

    def case_b(self, *, clash, stage='awarded', **kw):
        return self._app(stage, clash=clash, **kw)

    def case_c(self, *, clash, stage='shortlisted', **kw):
        return self._app(stage, clash=clash, has_str=False, payslip=True, **kw)

    def _pin(self, app, **want):
        """The recorded values against ``want``. The asks are narrowed to the income ones."""
        got = record(app)
        got['asks'] = [a for a in got['asks'] if a[0].startswith(('income_', 'birth_cert_', 'earner_'))]
        self.assertEqual({k: got[k] for k in want}, want)


NOT_GENUINE = ('birth_cert_not_genuine', 'birth_certificate', 'open')
NO_PROOF = ('income_proof_missing', 'str', 'open')
UNREAD = 'income_rel_doc_unreadable'     # "the paper may be unclear or the wrong document"


class TestCaseAMotherAndFatherOnFile(_Cases):
    """The mother's STR, both parents' ICs, a wrong paper. Only the link, the advice and the hold on
    the mother's IC request moved; the card was red before TD-1053 and is the same red now."""

    WANT = dict(link={'mother': 'pending', 'father': 'match'}, advice={'mother': UNREAD, 'father': ''},
                ask_held_by={'mother': 'ok', 'father': 'ok'}, route='str',
                chip={'mother': [], 'father': [('', 'verified')],
                      'certificate': [('mother', 'not'), ('father', 'not')]})

    def _before_submit(self, clash):
        self._pin(self.case_a(clash=clash), card=('unverifiable', 9), blockers=['income_unverifiable'],
                  verdict=('gap', ['earner_ic_present', 'str_verified'],
                           ['income_unverified_needs_interview']), asks=[], **self.WANT)

    def _after_submit(self, clash):
        self._pin(self.case_a(clash=clash, stage='profile_complete'), card=('unverifiable', 12),
                  blockers=[], verdict=('gap', ['earner_ic_present', 'str_verified'],
                                        ['birth_cert_not_genuine']), asks=[NOT_GENUINE], **self.WANT)

    def test_before_submit_matching_names(self):
        self._before_submit(False)

    def test_before_submit_clashing_names(self):
        self._before_submit(True)

    def test_after_submit_matching_names(self):
        self._after_submit(False)

    def test_after_submit_clashing_names(self):
        self._after_submit(True)


class TestCaseBMotherOnlyAfterSubmit(_Cases):
    """The mother's STR and IC, a wrong paper, after submit and after the lock (awarded). The card,
    the verdict, the blockers and the asks are what they were before TD-1053."""

    def _check(self, stage, clash, asks):
        self._pin(self.case_b(clash=clash, stage=stage), link={'mother': 'pending'},
                  advice={'mother': UNREAD}, ask_held_by={'mother': 'ok'}, route='str',
                  chip={'mother': [], 'certificate': [('mother', 'not')]},
                  card=('unverifiable', 12), blockers=[], asks=asks,
                  verdict=('gap', ['earner_ic_present', 'str_verified'], ['birth_cert_not_genuine']))

    def test_after_submit_matching_names(self):
        self._check('profile_complete', False, [NOT_GENUINE])

    def test_after_submit_clashing_names(self):
        self._check('profile_complete', True, [NOT_GENUINE])

    def test_awarded_matching_names(self):
        self._check('awarded', False, [])

    def test_awarded_clashing_names(self):
        self._check('awarded', True, [])


class TestCaseCStrDeclaredButNotOnFile(_Cases):
    """STR declared, none on file; the mother's IC and payslip, a wrong paper.

    MOVED by TD-1053 when the wrong paper's names MATCH: her salary papers counted as complete, so the
    route followed them to 'salary' and the fact said ``income_proof_present``. Now the route stays
    'str' and the fact adds ``income_proof_missing``, which after submit asks for the STR. The
    clashing names always gave that answer. The card (red, 12) and the blockers did not move."""

    def _check(self, stage, clash, *, blockers=(), asks=()):
        self._pin(self.case_c(clash=clash, stage=stage), link={'mother': 'pending'},
                  advice={'mother': UNREAD}, ask_held_by={'mother': 'ok'}, route='str',
                  chip={'mother': [], 'certificate': [('mother', 'not')]},
                  card=('unverifiable', 12), blockers=list(blockers), asks=list(asks),
                  verdict=('gap', ['earner_ic_present'],
                           ['birth_cert_not_genuine', 'income_proof_missing']))

    def test_before_submit_matching_names(self):
        self._check('shortlisted', False, blockers=['income_unverifiable'])

    def test_before_submit_clashing_names(self):
        self._check('shortlisted', True, blockers=['income_unverifiable'])

    def test_after_submit_matching_names(self):
        self._check('profile_complete', False, asks=[NOT_GENUINE, NO_PROOF])

    def test_after_submit_clashing_names(self):
        self._check('profile_complete', True, asks=[NOT_GENUINE, NO_PROOF])

    def test_awarded_matching_names(self):
        self._check('awarded', False)

    def test_awarded_clashing_names(self):
        self._check('awarded', True)

    def test_a_genuine_certificate_still_moves_the_route_to_salary(self):
        self._pin(self.case_c(clash=False, authenticity='genuine'), link={'mother': 'match'},
                  advice={'mother': ''}, route='salary', blockers=[])
