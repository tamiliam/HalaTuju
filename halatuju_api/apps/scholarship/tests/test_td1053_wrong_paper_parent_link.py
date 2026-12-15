"""TD-1053: a paper that is NOT a birth certificate must not decide who the student's parent is.

``relationship_inputs_and_numbers`` read the names (and IC numbers) off whatever lay in the
birth-certificate slot and never looked at the stored flag, so a wrong-type paper could make the
mother's card green (matching names) or red (clashing names). The officer's card and the verdict
already blanked such a paper (``verdict_engine._usable_relationship_fields``, #27).

``suspect`` and unscored certificates are read exactly as before.

All names and IC numbers are made up.
"""
import itertools
import unittest.mock as mock

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.income_engine import income_cluster_advice, student_income_ic_check
from apps.scholarship.income_engine.advice import _decision_link_rows
from apps.scholarship.income_engine.relationships import relationship_inputs_and_numbers
from apps.scholarship.models import ApplicantDocument, FundingNeed, ScholarshipApplication
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, clean_card_documents, make_admin, make_application, make_cohort,
    make_shortlistable_student, make_student)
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
    """STR declared, none on file; the mother's IC and payslip, a wrong paper: the mother's link is
    pending at every stage. Only the link is pinned here. That the wrong paper now sends the route
    back to 'str' (her payslip no longer counts as a complete salary cluster) is logged as
    TD-NEW-wrong-bc-sends-route-back-to-str, not pinned."""

    def _check(self, stage, clash):
        self._pin(self.case_c(clash=clash, stage=stage), link={'mother': 'pending'})

    def test_before_submit_matching_names(self):
        self._check('shortlisted', False)

    def test_before_submit_clashing_names(self):
        self._check('shortlisted', True)

    def test_after_submit_matching_names(self):
        self._check('profile_complete', False)

    def test_after_submit_clashing_names(self):
        self._check('profile_complete', True)

    def test_awarded_matching_names(self):
        self._check('awarded', False)

    def test_awarded_clashing_names(self):
        self._check('awarded', True)

    def test_a_genuine_certificate_is_still_read(self):
        self._pin(self.case_c(clash=False, authenticity='genuine'), link={'mother': 'match'})


# ── Owner ruling t1 (15 Dec 2026) and the lead's ruling under it ─────────────────────────────────────
# A birth certificate the system refuses is never proof of the family link, and (lead, under t1) not
# proof against it either. So a refused paper carrying a STRANGER's names gives a grey (pending) link
# for the mother, while the certificate itself stays fully red. Everything else is what it was before
# TD-1053: the measured cells of 15 Dec 2026, pinned here before and after Submit.

#: Another family's certificate: the child, the mother and the father are all strangers (made up).
STRANGER_PAPER = {'bc_child_dob': '12 March 1980', 'bc_child_name': 'ZAINAL BIN OMAR',
                  'bc_child_nric': '000101-10-2222', 'bc_mother_name': OTHER, 'bc_mother_nric': OTHER_IC,
                  'bc_father_name': OTHER_MAN, 'bc_father_nric': OTHER_IC}
#: The student's OWN certificate: the right child, mother and father (made up). For a one-name student
#: the father's name can come only from the certificate (#55).
OWN_PAPER = {'bc_child_name': STUDENT, 'bc_child_nric': STUDENT_IC, 'bc_mother_name': MOTHER,
             'bc_mother_nric': MOTHER_IC, 'bc_father_name': FATHER, 'bc_father_nric': FATHER_IC}
OWN_PAPER_ONE_NAME = dict(OWN_PAPER, bc_child_name=ONE_NAME)
PEOPLE = {'mother': (MOTHER, MOTHER_IC), 'father': (FATHER, FATHER_IC)}
API ='/api/v1/scholarship/'
CONFIRMATION = "We've received your completed B40 application"

#: The four households measured. ``str_of``: whose STR is on file (None: no STR).
SHAPES = {
    'father_str': dict(route='str', earner='mother', members=[], str_of='father', slips=['mother']),
    'mother_str': dict(route='str', earner='mother', members=[], str_of='mother', slips=[]),
    'salary_mother': dict(route='salary', earner='', members=['mother'], str_of=None, slips=['mother']),
    'salary_both': dict(route='salary', earner='', members=['mother', 'father'], str_of=None,
                        slips=['mother', 'father']),
}
_NO_FATHER_STR = dict(card=('unverifiable', 12), link={'father': 'match', 'mother': 'pending'})
#: What each household shows with the refused stranger's paper (unchanged from today but the link and the
#: advice of the mother, which said mismatch / income_relationship_mismatch before TD-1053).
WANT = {
    'father_str': dict(card=('certain', 0), link={'father': 'match', 'mother': 'pending'},
                       advice={'father': '', 'mother': UNREAD}, route='str',
                       verdict=('verified', ['earner_ic_present', 'relationship_confirmed', 'str_verified'], [])),
    'mother_str': dict(_NO_FATHER_STR, advice={'father': '', 'mother': UNREAD}, route='str',
                       verdict=('gap', ['earner_ic_present', 'str_verified'], ['birth_cert_not_genuine'])),
    'salary_mother': dict(_NO_FATHER_STR, advice={'father': 'income_proof_needed', 'mother': UNREAD},
                          route='salary', verdict=('gap', ['earner_ic_present', 'income_proof_present'],
                                                   ['birth_cert_not_genuine'])),
    'salary_both': dict(_NO_FATHER_STR, advice={'father': '', 'mother': UNREAD}, route='salary',
                        verdict=('gap', ['earner_ic_present', 'income_proof_present'], ['birth_cert_not_genuine'])),
}
#: The relationship chips each household shows with a refused paper (the certificate's rows are all red,
#: the father of a full-name student is green by his child's name). The same before and after Submit.
_CERT_RED_STR = [('father', 'not'), ('mother', 'not')]
CHIP = {
    'father_str': {'certificate': _CERT_RED_STR, 'father': [('', 'verified')], 'mother': []},
    'mother_str': {'certificate': _CERT_RED_STR[::-1], 'father': [('', 'verified')], 'mother': []},
    'salary_mother': {'certificate': [('mother', 'not')], 'father': [], 'mother': []},
    'salary_both': {'certificate': [('mother', 'not')], 'father': [], 'mother': []},
}
#: The papers Submit waits on (``consent_blocking_slots``): none once the card is green or the case is
#: submitted; otherwise the certificate, the mother's IC and her income proof.
NO_SLOTS = [[], []]
_HELD = ["('birth_certificate', '', '')", "('parent_ic', 'mother', '')"]
BLOCKED_SLOTS = {
    'mother_str': [_HELD + ["('str', '', '')", "('str', 'mother', '')"], []],
    'salary_mother': [_HELD + ["('salary_slip', 'mother', '')"], []],
    'salary_both': [_HELD + ["('salary_slip', 'mother', '')"], []],
}


def _income_asks(app):
    return sorted((i.code, i.doc_type, i.status) for i in app.resolution_items.all()
                  if i.code.startswith(('income_', 'birth_cert_', 'earner_')))


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET, CHECK2_STUDENT_QUERIES_ENABLED=True,
                   VIRCLE_SETUP_ENABLED=True, ROOT_URLCONF='halatuju.urls',
                   EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class _RefusedPaper(TestCase):
    """The households above, made through the real Submit path; no tests of its own."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(year=2026, name='B40')
        cls.admin = make_admin('super', super_admin=True)

    def setUp(self):
        # No outside call anywhere: no network, no signed links, no coach.
        for p in (mock.patch('socket.socket.connect', side_effect=OSError('no network in this test')),
                  mock.patch('apps.scholarship.storage.create_signed_download_url', return_value='https://x.test/d')):
            p.start()
            self.addCleanup(p.stop)
        mail.outbox.clear()
        self._ids = itertools.count(1)

    def _app(self, shape, stage, *, authenticity=WRONG, student=STUDENT, paper=STRANGER_PAPER):
        s = SHAPES[shape]
        works = s['slips'][0] if s['slips'] else 'mother'
        app = make_application(
            stage, cohort=self.cohort,
            student=make_shortlistable_student(name=student, nric=STUDENT_IC,
                                               supabase_user_id=f'td1053-{shape}-{next(self._ids)}'),
            income_route=s['route'], income_earner=s['earner'], income_working_members=s['members'],
            father_name=FATHER, mother_name=MOTHER, other_family_members=[], siblings_in_school=0,
            siblings_in_tertiary=0, siblings_finished_tertiary=0,
            father_occupation='factory' if works == 'father' else 'retired',
            mother_occupation='factory' if works == 'mother' else 'homemaker',
            aspirations='a ' * 40, plans='p ' * 40, daily_life='d ' * 40, fears='f ' * 40)
        FundingNeed.objects.create(application=app, categories=['living'], programme_months=36)
        for m in ('father', 'mother'):
            _doc(app, 'parent_ic', m, name=PEOPLE[m][0], nric=PEOPLE[m][1])
        bc = _doc(app, 'birth_certificate', authenticity=authenticity, fields=paper)
        vf = dict(bc.vision_fields, authenticity={'status': authenticity, 'score': 0.318, 'title_found': True})
        ApplicantDocument.objects.filter(pk=bc.pk).update(vision_fields=vf)
        if s['str_of']:
            name, nric = PEOPLE[s['str_of']]
            _doc(app, 'str', fields={'recipient_name': name, 'recipient_nric': nric, 'status': 'Lulus',
                                     'year': '2026', 'source_type': 'semakan_status'})
        for m in s['slips']:
            _doc(app, 'salary_slip', m, fields={'name': PEOPLE[m][0], 'nric': PEOPLE[m][1], 'gross': 'RM 1,800.00'})
        clean_card_documents(app)
        ApplicantDocument.objects.filter(application=app).update(vision_fields_run_at=timezone.now())
        return app

    def _pin(self, app, want):
        got = record(ScholarshipApplication.objects.get(pk=app.pk))
        got['asks'] = [a for a in got['asks'] if a[0].startswith(('income_', 'birth_cert_', 'earner_'))]
        self.assertEqual({k: got[k] for k in want}, want)

    def _pin_record(self, app, shape, *, blockers, asks, slots):
        self._pin(app, dict(WANT[shape], chip=CHIP[shape], blockers=blockers, asks=asks, slots=slots))

    def _pin_staff_view(self, app):
        """The officer's case page: the certificate is fully red as not a birth certificate, and the staff
        note document_not_genuine is still there."""
        r = authed_client(self.admin).get(f'/api/v1/admin/scholarship/applications/{app.pk}/')
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn(('document_not_genuine', 'not_birth_certificate'),
                      [(a['code'], a['params'].get('status')) for a in body['anomalies']])
        bc = next(d for d in body['documents'] if d['doc_type'] == 'birth_certificate')
        self.assertEqual([(c['key'], c['state'], c['reason']) for c in bc['chips']],
                         [(k, 'red', WRONG) for k in ('type', 'child', 'mother', 'father')])
        self.assertEqual(bc['card_chips']['pill'], 'problem')
        self.assertTrue(bc['card_chips']['rows'])
        self.assertEqual({(row['status'], row['reason']) for row in bc['card_chips']['rows']}, {('not', WRONG)})

    def _submit(self, app):
        c = authed_client(ScholarshipApplication.objects.get(pk=app.pk).profile)
        r = c.post(API + 'consent/', {'granted_by': 'self', 'locale': 'en'}, format='json')
        if r.status_code not in (200, 201):
            return r.status_code, r.json()
        r = c.post(f'{API}applications/{app.pk}/confirm/', {}, format='json')
        return r.status_code, None


class TestARefusedStrangersPaper(_RefusedPaper):

    def test_before_and_after_submit_with_the_fathers_str(self):
        # His STR proves the household: the card is green (certain, 0 points) before and after Submit, the
        # student can submit, and the only mail is the confirmation.
        app = self._app('father_str', 'shortlisted')
        self._pin_record(app, 'father_str', blockers=[], asks=[], slots=NO_SLOTS)
        self.assertEqual(self._submit(app), (200, None))
        app.refresh_from_db()
        self.assertEqual(app.status, 'profile_complete')
        self.assertEqual([m.subject for m in mail.outbox], [CONFIRMATION])
        self.assertIsNone(app.query_raised_notified_at)
        self._pin_record(app, 'father_str', blockers=[], asks=[], slots=NO_SLOTS)
        self.assertEqual(_income_asks(app), [])
        self._pin_staff_view(app)

    def test_before_submit_without_the_fathers_str(self):
        # Income stays red (unverifiable, 12) and still blocks Submit; no ask, no mail.
        for shape in ('mother_str', 'salary_mother', 'salary_both'):
            with self.subTest(shape=shape):
                mail.outbox.clear()
                app = self._app(shape, 'shortlisted')
                self._pin_record(app, shape, blockers=['income_unverifiable'], asks=[],
                                 slots=BLOCKED_SLOTS[shape])
                self.assertEqual(self._submit(app),
                                 (400, {'blockers': ['income_unverifiable'], 'error': 'consent_not_ready'}))
                app.refresh_from_db()
                self.assertEqual(app.status, 'shortlisted')
                self.assertEqual(mail.outbox, [])
                self.assertEqual(_income_asks(app), [])
                self._pin_staff_view(app)

    def test_after_submit_without_the_fathers_str(self):
        # The officer's birth_cert_not_genuine item is there as today (reviewer-only); no mail goes out.
        for shape in ('mother_str', 'salary_mother', 'salary_both'):
            with self.subTest(shape=shape):
                mail.outbox.clear()
                app = self._app(shape, 'profile_complete')
                self._pin_record(app, shape, blockers=[], asks=[NOT_GENUINE], slots=NO_SLOTS)
                app.refresh_from_db()
                self.assertEqual(mail.outbox, [])
                self.assertIsNone(app.query_raised_notified_at)
                self._pin_staff_view(app)

    def test_a_genuine_or_suspect_paper_with_the_same_strangers_names_is_still_a_mismatch(self):
        for authenticity in ('genuine', 'suspect'):
            for shape in SHAPES:
                with self.subTest(authenticity=authenticity, shape=shape):
                    app = self._app(shape, 'shortlisted', authenticity=authenticity)
                    ic = ApplicantDocument.objects.get(application=app, doc_type='parent_ic',
                                                       household_member='mother')
                    self.assertEqual(student_income_ic_check(ic)['name_status'], 'mismatch')
                    self.assertEqual(income_cluster_advice(app, 'mother'), 'income_relationship_mismatch')


# ── The student's OWN names on a refused paper (review round 1, 15 Dec 2026) ─────────────────────────
# The stricter side of t1: a refused paper proves nothing, even when its names are right. The student is
# asked for the whole page.

#: A one-name student, the father's STR, the own certificate refused. Before Submit the father's link
#: cannot be made (his name is only on the certificate): his chip is grey, the card stays green on his
#: STR. After Submit the officer's birth_cert_not_genuine item opens and the card drops to Can't verify.
ONE_NAME_REFUSED = dict(link={'father': 'unknown', 'mother': 'pending'}, advice={'father': '', 'mother': UNREAD},
                        route='str', slots=NO_SLOTS, blockers=[])
#: The same household with the same certificate accepted (unscored): both links green, verified.
ONE_NAME_ACCEPTED = dict(link={'father': 'match', 'mother': 'match'}, card=('certain', 0), route='str',
                         chip={'certificate': [('father', 'verified'), ('mother', 'verified')],
                               'father': [], 'mother': []},
                         verdict=('verified', ['earner_ic_present', 'relationship_confirmed', 'str_verified'], []),
                         blockers=[], asks=[], slots=NO_SLOTS)


class TestOwnNamesOnARefusedPaper(_RefusedPaper):

    def test_full_name_student_the_paper_changes_nothing(self):
        # The mother's link is grey (pending); the card, the verdict, the chips, the blockers and the asks
        # are exactly those of a stranger's refused paper, i.e. those of a household whose certificate
        # has no effect.
        for shape in SHAPES:
            blocked = shape != 'father_str'
            for stage, blockers, asks, slots in (
                    ('shortlisted', ['income_unverifiable'] if blocked else [], [],
                     BLOCKED_SLOTS[shape] if blocked else NO_SLOTS),
                    ('profile_complete', [], [NOT_GENUINE] if blocked else [], NO_SLOTS)):
                with self.subTest(shape=shape, stage=stage):
                    app = self._app(shape, stage, paper=OWN_PAPER)
                    self._pin_record(app, shape, blockers=blockers, asks=asks, slots=slots)
                    self.assertEqual(record(app)['link']['mother'], 'pending')

    def test_one_name_student_fathers_str_before_and_after_submit(self):
        app = self._app('father_str', 'shortlisted', student=ONE_NAME, paper=OWN_PAPER_ONE_NAME)
        self._pin(app, dict(ONE_NAME_REFUSED, card=('certain', 0), asks=[],
                            chip={'certificate': _CERT_RED_STR, 'father': [('', 'unknown')], 'mother': []},
                            verdict=('verified', ['earner_ic_present', 'str_verified'], [])))
        self.assertEqual(self._submit(app), (200, None))
        app.refresh_from_db()
        self.assertEqual(app.status, 'profile_complete')
        self.assertEqual([m.subject for m in mail.outbox], [CONFIRMATION])
        self._pin(app, dict(ONE_NAME_REFUSED, card=('unverifiable', 6), asks=[NOT_GENUINE],
                            chip={'certificate': _CERT_RED_STR, 'father': [('', 'not')], 'mother': []},
                            verdict=('gap', ['earner_ic_present', 'str_verified'], ['birth_cert_not_genuine'])))
        self._pin_staff_view(app)

    def test_one_name_student_fathers_str_with_the_paper_accepted(self):
        # The contrast: the same certificate, unscored, proves both links before and after Submit.
        app = self._app('father_str', 'shortlisted', student=ONE_NAME, paper=OWN_PAPER_ONE_NAME,
                        authenticity=None)
        self._pin(app, ONE_NAME_ACCEPTED)
        self.assertEqual(self._submit(app), (200, None))
        self._pin(app, ONE_NAME_ACCEPTED)
