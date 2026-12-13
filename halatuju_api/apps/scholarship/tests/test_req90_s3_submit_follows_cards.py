"""Request #90 Sprint 3: the SUBMIT step follows the four cards, like the sign step.

Owner, 12 Dec 2026 (permission "open lock yes"): "The submit button checks the four cards before it allows a
student through. It no longer checks the documents directly." and "Additional documents should not penalise
the student." The one home of the check is ``services/document_gate.py``. The equality of the two steps over
the income mixes is in ``test_req90_p2f2d_income_gate.py``; here: each card, the faults, the student who has
submitted already, every other check, and that she stays submitted whatever the older bar says after submit.
"""
from unittest import mock

from django.test import override_settings
from django.utils import timezone

from apps.scholarship import requirements
from apps.scholarship.models import ApplicantDocument, Consent, FundingNeed, ScholarshipApplication
from apps.scholarship.services import application_completeness
from apps.scholarship.services import document_gate
from apps.scholarship.services.consent_blockers import consent_blockers
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, clean_card_documents, matched_str_pair,
)
from apps.scholarship.tests.test_req90_p2c_review_r2 import CGPA_ONLY
from apps.scholarship.tests.test_req90_p2f2c_income_switch import FATHER, FATHER_NRIC
from apps.scholarship.tests.test_req90_p2f2d_income_gate import FORM_CODES, GateBase
from apps.scholarship.tests.test_third_route_s3 import MATRIC_PATHWAY, SPM_HELD, STPM_FULL_READ, _app, _doc

BLOCKS = 'apps.scholarship.services.document_gate.live_card_blocks'
INCOME = 'apps.scholarship.services.income_gate.income_card_blockers'


class SubmitBase(GateBase):
    def good(self, **kw):
        app = self.base(**kw)
        self.ic(app)
        self.slip(app)
        return app

    def fresh(self, app):
        return ScholarshipApplication.objects.get(pk=app.pk)

    def done(self, app):
        return application_completeness(self.fresh(app))['documents_done']

    def steps(self, app):
        """The document codes of the sign step, after proving that the submit step agrees with it."""
        codes = [c for c in consent_blockers(self.fresh(app)) if c not in FORM_CODES]
        self.assertEqual(self.done(app), not codes, codes)
        return codes

    def assertStaysSubmitted(self, app, *, bar_passes):
        """She submits (her requirements freeze, as in ``confirm_profile``), then edits an answer at the real
        door: she is still submitted, whatever the older document bar says."""
        snapshot = requirements.freeze(self.fresh(app))
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            status='profile_complete', profile_completed_at=timezone.now())
        stamp = self.fresh(app).profile_completed_at
        self.assertEqual(self.done(app), bar_passes)
        r = authed_client(app.profile).patch(
            f'/api/v1/scholarship/applications/{app.pk}/', {'plans': 'A new plan'}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:200])
        app = self.fresh(app)
        self.assertEqual((app.plans, app.status, app.profile_completed_at, app.requirements_snapshot),
                         ('A new plan', 'profile_complete', stamp, snapshot))


class EachCardTests(SubmitBase):
    def test_the_clean_set_may_submit(self):
        self.assertEqual(self.steps(self.good()), [])

    def test_a_missing_paper_is_a_red_card_and_refuses(self):
        for doc_type, code in (('ic', 'identity'), ('results_slip', 'academic'), ('offer_letter', 'pathway'),
                               ('parent_ic', 'income'), ('salary_slip', 'income')):
            with self.subTest(doc_type):
                app = self.good()
                app.documents.filter(doc_type=doc_type).delete()
                codes = self.steps(app)
                self.assertTrue(codes and codes[0].startswith(code), codes)

    def test_a_card_code_refuses_and_no_code_lets_her_through(self):
        """The gate reads the codes only: amber, waiting and green cards send none."""
        app = self.good()
        for code in ('identity_unverifiable', 'academic_unverifiable', 'pathway_unverifiable'):
            with self.subTest(code), mock.patch(BLOCKS, return_value=[code]):
                self.assertEqual(self.steps(app), [code])
        with mock.patch(BLOCKS, return_value=[]):
            self.assertEqual(self.steps(app), [])

    def test_a_paper_still_being_read_does_not_hold_her(self):
        app = self.good()
        for doc_type in ('results_slip', 'offer_letter'):
            app.documents.filter(doc_type=doc_type).update(vision_run_at=None, vision_fields={})
            with self.subTest(doc_type):
                codes = self.steps(app)
                self.assertEqual(codes, [], codes)

    def test_additional_documents_do_not_penalise_her(self):
        app = self.good()
        reading = {'student_verdict': '', 'error': 'service_unavailable', 'fields': {}}
        self.str_(app, more=reading)                                     # an extra STR nobody has read yet
        self.assertEqual(self.steps(app), [])
        self.doc(app, 'water_bill', '', vision_run_at=None)
        self.doc(app, 'other', '', vision_run_at=None)
        self.assertEqual(self.steps(app), [])

    def test_an_open_income_question_holds_both_steps(self):
        self.assertTrue(self.steps(self.unanswered()))

    def test_our_own_ic_service_down_holds_both_steps(self):
        app = self.good()
        with mock.patch.object(document_gate, 'ic_identity_blockers',
                               return_value=[document_gate.IC_SERVICE_DOWN]):
            self.assertIn(document_gate.IC_SERVICE_DOWN, self.steps(app))

    def test_a_fault_of_ours_is_not_done_and_does_not_crash(self):
        app = self.good()
        for error in (KeyError('x'), ValueError('x'), ZeroDivisionError()):
            with self.subTest(type(error).__name__), mock.patch(BLOCKS, side_effect=error), \
                    self.assertLogs('apps.scholarship.services', level='ERROR'):
                self.assertEqual(self.steps(app), [document_gate.CHECKS_UNAVAILABLE])

    def test_the_sign_step_builds_the_answer_once(self):
        app = self.fresh(self.good())
        with mock.patch(BLOCKS, return_value=[]) as blocks:
            consent_blockers(app)
        self.assertEqual(blocks.call_count, 1)

    def test_a_document_no_card_reads_holds_the_submit_step_by_presence(self):
        """A programme may make a bill or a photo compulsory. The sign step never asked for it (known gap)."""
        app = self.good()
        required = {'ic', 'results_slip', 'offer_letter', 'income_proof', 'photo'}
        with mock.patch.object(document_gate.requirements, 'required_documents', return_value=required):
            self.assertFalse(self.done(app))
            self.doc(app, 'photo', '', vision_run_at=None)
            self.assertTrue(self.done(app))


class NothingElseMovedTests(SubmitBase):
    def test_a_submitted_student_never_asks_the_cards(self):
        app = self.submitted(self.good())
        with mock.patch(BLOCKS, side_effect=AssertionError('asked')), \
                mock.patch(INCOME, side_effect=AssertionError('asked')):
            self.assertTrue(self.done(app))
            app.documents.filter(doc_type='offer_letter').delete()       # the frozen bar never asked for it
            self.assertTrue(self.done(app))
            app.documents.filter(doc_type='parent_ic').delete()
            self.assertFalse(self.done(app))

    def test_the_cards_move_no_other_step(self):
        app = self.good()
        with mock.patch(BLOCKS, return_value=[]):
            clear = application_completeness(self.fresh(app))
        with mock.patch(BLOCKS, return_value=['identity_unverifiable']):
            held = application_completeness(self.fresh(app))
        self.assertEqual({k for k in clear if clear[k] != held[k]}, {'documents_done'})
        self.assertFalse(clear['complete'])                              # good cards do not stand in for a form


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class AfterSubmitTests(SubmitBase):
    """The bar after submit is older than the cards and stays as it is (the permission ends there): some of
    these families submit and then fail it. It no longer moves anyone (owner ruling, 13 Dec 2026), so each of
    them stays in Awaiting Review after her next edit; ``passes`` pins what the older bar answers."""

    def test_a_support_letter_as_the_only_proof_fails_the_frozen_bar(self):
        for label, unread, typed, passes in (('read', False, None, False), ('read, amount typed', False, 900, True),
                                            ('being read', True, None, False),
                                            ('being read, amount typed', True, 900, False)):
            with self.subTest(label):
                app = self.base(occupation='')
                self.ic(app)
                if unread:
                    self.doc(app, 'income_support_doc', 'father', vision_run_at=None)
                else:
                    self.letter(app)
                if typed:
                    ScholarshipApplication.objects.filter(pk=app.pk).update(income_declared={'father': typed})
                self.assertEqual(self.steps(app), [])
                self.assertStaysSubmitted(app, bar_passes=passes)

    def test_any_payslip_epf_or_str_beside_it_passes_the_frozen_bar(self):
        for label, add in (('payslip', self.slip), ('STR', self.str_)):
            with self.subTest(label):
                app = self.base()
                self.ic(app)
                self.letter(app)
                add(app)
                self.assertEqual(self.steps(app), [])
                self.assertStaysSubmitted(app, bar_passes=True)

    def test_a_cgpa_only_gift_without_an_spm_slip_fails_the_frozen_bar(self):
        """A programme that ranks on the post-SPM CGPA alone: her card is clear without an SPM slip, but the
        frozen bar wants the slip unless her frozen requirement names the higher results."""
        app = _app(SPM_HELD, MATRIC_PATHWAY)
        app.cohort.criteria = CGPA_ONLY
        app.cohort.save(update_fields=['criteria'])
        app.profile.name = 'PRIYA A/P AROON'
        app.profile.save()
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            income_route='str', income_earner='father', father_name='AROON A/L SAMY', father_occupation='driver')
        app = self.fresh(app)
        clean_card_documents(app, only=('ic', 'offer_letter'))
        _doc(app, 'higher_results', dict(STPM_FULL_READ, candidate_name=app.profile.name),
             vision_run_at=timezone.now(), vision_name_match='match')
        matched_str_pair(app, member='father')
        self.assertEqual(self.steps(app), [])
        self.assertStaysSubmitted(app, bar_passes=False)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class SignedThenRedTests(SubmitBase):
    def ready(self):
        app = self.good()
        FundingNeed.objects.create(application=app, categories=['living'], programme_months=36)
        Consent.objects.create(application=app, version='t', is_active=True)
        return app

    def confirm(self, app):
        return authed_client(app.profile).post(f'/api/v1/scholarship/applications/{app.id}/confirm/')

    def test_a_card_that_turned_red_after_she_signed_refuses_submit_and_is_named(self):
        app = self.ready()
        app.documents.filter(doc_type='offer_letter').delete()
        response = self.confirm(app)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'incomplete_profile')
        self.assertFalse(response.json()['completeness']['documents_done'])
        self.assertEqual(self.fresh(app).status, 'shortlisted')
        consent = authed_client(app.profile).get('/api/v1/scholarship/consent/')
        self.assertIn('pathway_unverifiable', consent.json()['blockers'])    # the API names the card

    def test_she_can_put_the_paper_back_and_the_step_opens(self):
        app = self.ready()
        ApplicantDocument.objects.filter(application=app, doc_type='offer_letter').delete()
        self.assertFalse(self.done(app))
        clean_card_documents(app, only=('offer_letter',))
        self.assertTrue(self.done(app))
        self.assertEqual((FATHER, FATHER_NRIC), tuple(
            app.documents.filter(doc_type='parent_ic').values_list('vision_name', 'vision_nric')[0]))
