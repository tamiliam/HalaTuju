"""Request #90 P2f2d1a: a red Income card holds the SIGN step (``services/income_gate.py``) and, since Sprint 3,
the SUBMIT step.

Key document halatuju_api/docs/card-points-system.html, "What blocks consent": a red card blocks, a red chip
alone does not, a document being read never does, nothing new blocks after submit. Synthetic people only.
"""
import json
from unittest import mock

from django.test import override_settings
from django.utils import timezone

from apps.scholarship import requirements
from apps.scholarship.card_points_income import income_card_score
from apps.scholarship.card_chips_income import income_card_input
from apps.scholarship.fact_bands import PROBABLE, RULE_NOT_MET, UNVERIFIABLE
from apps.scholarship.income_route_follow import align_route_to_documents
from apps.scholarship.models import Consent
from apps.scholarship.services import income_gate as gate_module
from apps.scholarship.services.blockers import income_doc_blockers
from apps.scholarship.services.completeness import application_completeness
from apps.scholarship.services.consent_blockers import (
    CHECKS_UNAVAILABLE, EVERY_SLOT, IC_SERVICE_DOWN, consent_blockers, consent_blocking_slots,
)
from apps.scholarship.services.income_gate import income_card_blockers, income_gate
from apps.scholarship.tests.factories import TEST_JWT_SECRET, auth_token, clean_card_documents
from apps.scholarship.tests.test_req90_p2f2c_income_switch import (
    BROTHER, BROTHER_NRIC, FATHER, FATHER_NRIC, IncomeSwitchBase, STRANGER, STRANGER_NRIC,
)

UNVERIFIED, NOT_MET, OPEN_QUESTION = 'income_unverifiable', 'income_rule_not_met', 'income_incomplete'
NEW_CODES = {UNVERIFIED, NOT_MET, OPEN_QUESTION}
FORM_CODES = {'quiz_incomplete', 'story_incomplete', 'family_incomplete', 'address_incomplete', 'funding_incomplete'}


class GateBase(IncomeSwitchBase):
    def base(self, **kw):
        """An open case with every other compulsory document on file, so only income can hold it."""
        app = self.app(**kw)
        clean_card_documents(app)
        return app

    def unanswered(self):
        return self.base(route='', earner='', members=(), occupation='')

    def income_codes(self, app):
        """What the card says on income, after proving that the consent gate says it too."""
        codes = income_card_blockers(app)
        self.assertLessEqual(set(codes), set(consent_blockers(app)))
        return codes

    def over_the_line(self, **kw):
        app = self.base(**kw)
        self.ic(app)
        self.slip(app, gross='RM9,000')
        return app


class RedCardBlocksTests(GateBase):
    def test_clean_sets_do_not_block(self):
        for route, proof in (('str', self.str_), ('salary', self.slip)):
            with self.subTest(route=route):
                app = self.base(route=route)
                self.ic(app)
                proof(app)
                self.assertEqual(self.income_codes(app), [])

    def test_cant_verify_blocks(self):
        app = self.base()
        self.ic(app, name=STRANGER, nric=STRANGER_NRIC)
        self.slip(app)
        self.assertCard(app, UNVERIFIABLE)
        self.assertEqual(self.income_codes(app), [UNVERIFIED])

    def test_over_the_line_is_rule_not_met_and_blocks(self):
        app = self.over_the_line()
        self.assertCard(app, RULE_NOT_MET)
        self.assertEqual(self.income_codes(app), [NOT_MET])

    def test_a_red_str_and_payslips_over_the_line_is_rule_not_met(self):
        app = self.over_the_line(route='str')
        self.str_(app, status='Ditolak')
        self.assertEqual(self.income_codes(app), [NOT_MET])

    def test_a_good_str_beats_payslips_over_the_line(self):
        app = self.over_the_line()
        self.str_(app)
        self.assertEqual(self.income_codes(app), [])

    def test_a_red_chip_alone_does_not_block(self):
        """An approved informal letter is Probable at best (owner) and may consent, amber card and all."""
        app = self.base()
        self.ic(app)
        self.letter(app)
        self.assertCard(app, PROBABLE)
        self.assertEqual(self.income_codes(app), [])
        red_chip = self.base()
        self.ic(red_chip)
        self.slip(red_chip, years_ago=2)
        fact = self.fact(red_chip)
        self.assertEqual(bool(self.income_codes(red_chip)), fact['band'] in (UNVERIFIABLE, RULE_NOT_MET), fact)

    def test_the_old_per_document_codes_are_gone(self):
        app = self.base()
        self.slip(app, gross='')
        heads = {c.partition(':')[0] for c in consent_blockers(app)}
        self.assertFalse(heads & {'parent_ic_missing', 'income_evidence_missing', 'income_document_unreadable',
                                  'income_doc_unapproved', 'str_missing', 'str_not_household'}, heads)


class SignAndSubmitAgreeTests(GateBase):
    """Request #90 Sprint 3 (owner permission "open lock yes", 12 Dec 2026): the submit step reads the same
    cards as the sign step (``services/document_gate.py``). Until then it read the old per-document rule, and
    145 of 1,008 mixes could sign and were refused at submit; those known gaps are now equality."""

    def assertAgree(self, app):
        """``documents_done`` is true exactly when the sign step names no document code."""
        codes = [c for c in consent_blockers(app) if c not in FORM_CODES]
        self.assertEqual(application_completeness(app)['documents_done'], not codes, codes)
        return codes

    def aligned(self, app):
        """The route after the papers decided it, as at every income document read and at consent."""
        align_route_to_documents(app, by='test')
        return type(app).objects.get(pk=app.pk)

    def papers(self, app, ic=FATHER, status=None, gross=None):
        if ic:
            self.ic(app, name=ic, nric=FATHER_NRIC if ic == FATHER else STRANGER_NRIC)
        if status:
            self.str_(app, status=status)
        if gross is not None:
            self.slip(app, gross=gross)
        return app

    def test_both_steps_refuse_exactly_when_the_income_card_is_red(self):
        """Every mix of IC, STR and payslip, answered or not, before and after the route is aligned."""
        seen = set()
        for route in ('', 'str', 'salary'):
            for ic in (None, FATHER, STRANGER):
                for status in (None, 'Lulus', 'Ditolak'):
                    for gross in (None, 'RM2,000', 'RM9,000', ''):
                        with self.subTest(route=route, ic=ic, status=status, gross=gross):
                            app = self.base(route=route) if route else self.unanswered()
                            self.papers(app, ic, status, gross)
                            codes = self.income_codes(app)
                            band = self.fact(app)['band']
                            self.assertEqual(bool(codes), band in (UNVERIFIABLE, RULE_NOT_MET), (codes, band))
                            self.assertEqual(NOT_MET in codes, band == RULE_NOT_MET)
                            seen.update(codes or ['clear'])
                            self.assertEqual(self.assertAgree(app), codes)
                            self.assertAgree(self.aligned(app))
        self.assertEqual(seen, NEW_CODES | {'clear'})

    def test_no_answer_with_good_papers_may_submit_before_the_route_is_aligned(self):
        app = self.papers(self.unanswered(), status='Lulus')
        self.assertEqual(self.assertAgree(app), [])
        self.assertEqual(income_doc_blockers(app), [OPEN_QUESTION])           # the old rule, no longer asked

    def test_papers_the_old_rule_refused_and_the_card_passes_may_submit(self):
        """Were pinned as known gaps: these students could sign, and the submit step then refused them."""
        reading = {'student_verdict': '', 'error': 'service_unavailable', 'fields': {}}
        stranger = {'name': STRANGER, 'nric': STRANGER_NRIC}
        cases = {
            'approved letter, no STR': ('str', self.letter, None, ['str_missing']),
            'approved letter, salary route': ('salary', self.letter, None, ['income_evidence_missing:father']),
            'approved letter beside a stranger STR': (
                'str', self.letter, lambda a: self.str_(a, **stranger), ['str_not_household']),
            'STR still being read': ('str', None, lambda a: self.str_(a, more=reading), [IC_SERVICE_DOWN]),
            'EPF still being read': ('salary', lambda a: self.doc(a, 'epf', 'father', {}, more=reading), None,
                                     ['income_evidence_missing:father']),
        }
        for label, (route, paper, str_, old) in cases.items():
            with self.subTest(label):
                app = self.base(route=route, occupation='')
                self.ic(app)
                for add in (paper, str_):
                    if add:
                        add(app)
                app = self.aligned(app)
                self.assertEqual(income_doc_blockers(app), old)
                self.assertEqual(self.assertAgree(app), [])

    def test_a_red_card_waiting_on_another_paper_still_blocks(self):
        """A read STR with no name or number on it makes the card red, whatever else is still being read."""
        app = self.base(route='str', occupation='')
        self.ic(app)
        self.doc(app, 'income_support_doc', 'father', vision_run_at=None)
        self.str_(app, name='', nric='')
        self.assertCard(app, UNVERIFIABLE)
        self.assertEqual(self.income_codes(app), [UNVERIFIED])

    def test_a_fault_of_ours_shuts_both_steps(self):
        app = self.papers(self.base(), gross='RM2,000')
        with mock.patch.object(gate_module, 'income_gate', side_effect=KeyError('x')), \
                self.assertLogs('apps.scholarship.services', level='ERROR'):
            self.assertIn(CHECKS_UNAVAILABLE, consent_blockers(app))
            self.assertFalse(application_completeness(app)['documents_done'])


class NotAskedOrSubmittedTests(GateBase):
    def test_a_programme_that_does_not_ask_gets_no_income_block(self):
        app = self.over_the_line()
        self.assertEqual(self.income_codes(app), [NOT_MET])
        real = requirements.resolve

        def off(application, kind):
            return dict(real(application, kind), **({'income_proof': 'off'} if kind == 'document' else {}))
        with mock.patch.object(requirements, 'resolve', off):
            self.assertEqual(self.income_codes(app), [])
            self.assertFalse(any('income' in c for c in consent_blockers(app)))

    def test_nothing_on_income_blocks_after_submit(self):
        app = self.over_the_line()
        app.profile_completed_at = timezone.now()
        app.save(update_fields=['profile_completed_at'])
        with mock.patch('apps.scholarship.card_chips_income.income_card_input') as scored:
            self.assertEqual(income_card_blockers(app), [])
            scored.assert_not_called()
        self.assertFalse([c for c in consent_blockers(app) if c.startswith(('income', 'str_', 'parent_ic'))])
        self.assertTrue(application_completeness(app)['documents_done'])      # the grandfathered arm, unmoved


class OurReadUnfinishedTests(GateBase):
    """Lead ruling a, 2026-12-12."""

    def test_an_earner_ic_our_service_could_not_read_is_ours_not_hers(self):
        for label, kw in (('service error', {'vision_error': '503 Service Unavailable'}),
                          ('never ran', {'vision_run_at': None})):
            with self.subTest(label):
                app = self.base()
                self.doc(app, 'parent_ic', 'father', **kw)
                self.slip(app)
                self.assertEqual(self.income_codes(app), [IC_SERVICE_DOWN])

    def test_a_bad_file_is_hers_to_send_again(self):
        app = self.base()
        self.doc(app, 'parent_ic', 'father', vision_error='Bad image data')
        self.slip(app)
        self.assertNotIn(IC_SERVICE_DOWN, self.income_codes(app))

    def test_a_red_card_for_her_own_reason_says_both(self):
        app = self.base()
        self.doc(app, 'parent_ic', 'father', vision_error='503 Service Unavailable')
        self.slip(app, gross='RM9,000')
        self.assertEqual(self.income_codes(app), [NOT_MET, IC_SERVICE_DOWN])

    def test_a_route_that_stands_without_that_card_is_not_held(self):
        """Principle 7, extra proof can only help: the brother's card is not needed beside a good STR."""
        app = self.base(route='str', members=('father', 'brother'))
        self.ic(app)
        self.str_(app)
        self.slip(app)
        self.doc(app, 'parent_ic', 'brother', vision_error='503 Service Unavailable')
        self.slip(app, 'brother', BROTHER, BROTHER_NRIC)
        self.assertEqual(self.income_codes(app), [])

    def test_a_letter_not_checked_yet_waits_and_never_blocks(self):
        app = self.base()
        self.ic(app)
        self.doc(app, 'income_support_doc', 'father', vision_run_at=None)
        fact = self.fact(app)
        self.assertTrue(fact['waiting'], fact)
        self.assertEqual(self.income_codes(app), [])

    def test_an_str_being_read_never_blocks(self):
        app = self.base(route='str')
        self.ic(app)
        self.str_(app, more={'student_verdict': '', 'error': 'service_unavailable', 'fields': {}})
        self.assertEqual(self.income_codes(app), [])

    def test_a_payslip_being_read_never_blocks(self):
        app = self.base()
        self.ic(app)
        self.slip(app, more={'student_verdict': '', 'error': 'service_unavailable', 'fields': {}})
        self.assertEqual(self.income_codes(app), [])

    def test_two_papers_being_read_never_block(self):
        app = self.base()
        self.ic(app)
        for doc_type in ('salary_slip', 'epf'):
            self.doc(app, doc_type, 'father', {}, more={'student_verdict': '', 'error': 'service_unavailable'})
        self.assertEqual(self.income_codes(app), [])

    def test_a_bad_card_beside_a_paper_being_read_still_blocks(self):
        """Only a card we read in full is spared: a photo with no name or number is hers to send again."""
        app = self.base(route='str')
        self.ic(app, name='', nric='')
        self.str_(app, more={'student_verdict': '', 'error': 'service_unavailable', 'fields': {}})
        self.assertEqual(self.income_codes(app), [UNVERIFIED])


class UnansweredQuestionTests(GateBase):
    """Lead ruling c, 2026-12-12: the documents decide the route."""

    def test_no_answer_but_good_papers_may_consent(self):
        app = self.unanswered()
        self.ic(app)
        self.str_(app)
        self.assertEqual(self.income_codes(app), [])

    def test_no_answer_and_no_papers_is_blocked_and_points_to_the_income_step(self):
        app = self.unanswered()
        self.assertCard(app, UNVERIFIABLE)
        self.assertEqual(self.income_codes(app), [OPEN_QUESTION])

    def test_half_an_answer_points_there_too(self):
        for kw in ({'route': 'str', 'earner': ''}, {'route': 'salary', 'earner': '', 'members': (),
                                                    'occupation': ''}):
            with self.subTest(**kw):
                self.assertEqual(self.income_codes(self.base(**kw)), [OPEN_QUESTION])

    def test_an_answer_with_no_papers_is_the_red_card(self):
        for route in ('str', 'salary'):
            with self.subTest(route=route):
                self.assertEqual(self.income_codes(self.base(route=route)), [UNVERIFIED])


class ReasonsTests(GateBase):
    """Lead ruling b, 2026-12-12: the data the student's words need, and nothing officer-only."""

    def test_an_amount_that_cannot_be_read_names_its_earner(self):
        """The father is over the line, so the card follows the brother, whose fault can be fixed."""
        app = self.base(members=('father', 'brother'), occupation='')
        self.ic(app)
        self.slip(app, gross='RM9,000')
        self.ic(app, 'brother', BROTHER, BROTHER_NRIC)
        self.slip(app, 'brother', BROTHER, BROTHER_NRIC, gross='')
        self.assertEqual(self.income_codes(app), [UNVERIFIED])
        self.assertEqual(income_gate(app)['reasons'],
                         [{'code': 'income_amount_unreadable', 'member': 'brother', 'doc_type': 'salary_slip'}])

    def test_over_the_limit(self):
        self.assertEqual(income_gate(self.over_the_line())['reasons'], [{'code': 'income_over_limit'}])

    def test_a_missing_paper_is_not_an_unreadable_amount(self):
        app = self.base()
        self.ic(app)
        self.assertEqual(self.income_codes(app), [UNVERIFIED])
        self.assertEqual(income_gate(app)['reasons'], [])

    def test_no_reason_without_a_red_card(self):
        app = self.over_the_line()
        self.str_(app)
        self.assertEqual(income_gate(app)['reasons'], [])


class HeldSlotsTests(GateBase):
    def test_the_documents_of_the_scored_route_are_held(self):
        app = self.over_the_line(route='str')
        self.str_(app, status='Ditolak')
        self.assertEqual(income_card_score(income_card_input(app))['route'], 'salary')
        slots, missing = consent_blocking_slots(app)
        self.assertIn(('salary_slip', 'father', ''), slots)
        self.assertIn(('parent_ic', 'father', ''), slots)
        self.assertNotIn('str', {t for t, _m, _c in slots})
        self.assertNotIn(EVERY_SLOT, missing)

    def test_an_earner_with_no_paper_opens_every_way_of_showing_income(self):
        app = self.base()
        self.ic(app)
        _slots, missing = consent_blocking_slots(app)
        for doc_type in ('salary_slip', 'epf', 'income_support_doc'):
            self.assertIn((doc_type, 'father'), missing)

    def test_an_str_household_with_nothing_on_file_owes_the_str(self):
        _slots, missing = consent_blocking_slots(self.base(route='str'))
        self.assertIn(('str', None), missing)
        self.assertNotIn(EVERY_SLOT, missing)

    def test_a_card_that_is_not_red_holds_no_income_slot(self):
        app = self.base()
        self.ic(app)
        self.slip(app)
        slots, _missing = consent_blocking_slots(app)
        self.assertFalse({t for t, _m, _c in slots} & {'salary_slip', 'parent_ic', 'str'})


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class ConsentPayloadTests(GateBase):
    URL = '/api/v1/scholarship/consent/'

    def client_for(self, app):
        from rest_framework.test import APIClient
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(app.profile.supabase_user_id)}')
        return client

    def test_the_student_gets_the_code_and_the_reason_and_no_income_points(self):
        app = self.over_the_line()
        body = self.client_for(app).get(self.URL).json()
        self.assertIn(NOT_MET, body['blockers'])
        self.assertEqual(body['income_reasons'], [{'code': 'income_over_limit'}])
        self.assertNotIn('income', {n['card'] for n in body['card_notes']})
        self.assertFalse({'points', 'card_only'} & {k for r in body['income_reasons'] for k in r})
        self.assertNotIn('card_only', json.dumps(body))

    def test_red_only_because_of_the_limit_names_the_limit_and_no_document(self):
        """#90 Sprint 3 d1b: no STR, good papers, the amount over the line. The student reads the limit; no
        word says a paper is missing or cannot be read, and no Within limit points or wording reach her."""
        for route in ('salary', 'str'):
            with self.subTest(route=route):
                app = self.over_the_line(route=route)
                self.assertEqual(self.income_codes(app), [NOT_MET])
                body = self.client_for(app).get(self.URL).json()
                income = [c for c in body['blockers'] if 'income' in c or 'str' in c.split('_')]
                self.assertEqual(income, [NOT_MET])
                self.assertEqual(body['income_reasons'], [{'code': 'income_over_limit'}])
                text = json.dumps([income, body['income_reasons']])
                for word in ('unreadable', 'unverifiable', 'missing', 'incomplete'):
                    self.assertNotIn(word, text)
                for word in ('withinLimit', 'within_limit', 'B40', 'income_points'):
                    self.assertNotIn(word, json.dumps(body))

    def test_the_server_refuses_her_consent_on_the_same_code(self):
        app = self.over_the_line()
        resp = self.client_for(app).post(self.URL, {'granted_by': 'guardian', 'consent_text_version': 'v1',
                                                    'guardian_name': FATHER, 'guardian_relationship': 'father',
                                                    'guardian_nric': FATHER_NRIC}, format='json')
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn(NOT_MET, resp.json()['blockers'])
        self.assertFalse(Consent.objects.filter(application=app).exists())
