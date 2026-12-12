"""Request #90 P2c: the consent gate reads the cards (key document "What blocks consent",
halatuju_api/docs/card-points-system.html). Synthetic data only; fake ICs start 030303.

The gate reuses the application's ``_cached_verdict`` when there is one, so most tests hand it a synthetic
verdict: that pins the card bands without depending on the chip readers.
"""
from unittest import mock

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import card_blocks as B
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET, UNSURE, UNVERIFIABLE
from apps.scholarship.services import consent_blockers
from apps.scholarship.services.consent_blockers import EVERY_SLOT, consent_blocking_slots
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, auth_token, create_document, make_application, make_student,
)

CARD_CODES = set(B.CARD_BLOCK_CODES)
OLD_CODES = {c for codes in B.OLD_CARD_CODES.values() for c in codes}


def fact(card, band, points=0, waiting=False, codes=()):
    return {'fact': card, 'status': 'review', 'band': band, 'points': points, 'waiting': waiting,
            'evidence': [], 'unresolved': [{'code': c, 'params': {}} for c in codes]}


def verdict(identity=CERTAIN, academic=CERTAIN, pathway=CERTAIN, **kw):
    return [fact('identity', identity, **kw.get('i', {})), fact('academic', academic, **kw.get('a', {})),
            fact('pathway', pathway, **kw.get('p', {})), {'fact': 'income', 'status': 'review'}]


class GateCardBlockTests(TestCase):
    def setUp(self):
        self.app = make_application('shortlisted')

    def gate(self, v):
        self.app._cached_verdict = v
        return consent_blockers(self.app)

    def card_codes(self, v):
        return [c for c in self.gate(v) if c in CARD_CODES]

    def test_a_red_card_blocks_with_its_card_code(self):
        for kw, code in (({'identity': UNVERIFIABLE}, B.IDENTITY_UNVERIFIABLE),
                         ({'academic': UNVERIFIABLE}, B.ACADEMIC_UNVERIFIABLE),
                         ({'pathway': UNVERIFIABLE}, B.PATHWAY_UNVERIFIABLE),
                         ({'pathway': RULE_NOT_MET}, B.PATHWAY_RULE_NOT_MET)):
            with self.subTest(code=code):
                self.assertEqual(self.card_codes(verdict(**kw)), [code])

    def test_academic_rule_not_met_blocks(self):
        self.assertEqual(self.card_codes(verdict(academic=RULE_NOT_MET)), [B.ACADEMIC_RULE_NOT_MET])

    def test_a_red_chip_alone_does_not_block(self):
        # A Probable / Unsure card may hold a red chip; only a red CARD blocks.
        self.assertEqual(self.card_codes(verdict(identity=PROBABLE, academic=UNSURE, pathway=PROBABLE)), [])

    def test_waiting_never_blocks(self):
        v = verdict(i={'waiting': True}, a={'waiting': True}, p={'waiting': True})
        self.assertEqual(self.card_codes(v), [])

    def test_stpm_not_official_offer_blocks(self):
        # The old gate never blocked an STPM student on the offer; every red card blocks now (ruling Q3).
        self.app.chosen_pathway = 'stpm'
        self.app.save(update_fields=['chosen_pathway'])
        v = verdict(pathway=UNVERIFIABLE, p={'points': 6, 'codes': ['offer_not_official']})
        self.assertEqual(self.card_codes(v), [B.PATHWAY_UNVERIFIABLE])

    def test_a_card_the_points_did_not_score_never_blocks(self):
        v = [{'fact': 'identity', 'status': 'gap'}, {'fact': 'academic', 'status': 'gap'},
             {'fact': 'pathway', 'status': 'gap'}]
        self.assertEqual(self.card_codes(v), [])

    def test_no_old_card_code_is_given(self):
        # A bare application: no IC, no results, no offer on file. The cards say it now.
        codes = consent_blockers(self.app)
        self.assertFalse(OLD_CODES & set(codes), codes)
        self.assertEqual([c for c in codes if c in CARD_CODES],
                         [B.IDENTITY_UNVERIFIABLE, B.ACADEMIC_UNVERIFIABLE, B.PATHWAY_UNVERIFIABLE])


class SystemBlockTests(TestCase):
    def setUp(self):
        self.app = make_application('shortlisted')

    def test_ic_service_down_stays_a_system_block(self):
        create_document(self.app, 'ic', storage_path='test/ic.jpg', vision_run_at=timezone.now(),
                        vision_error='503 Service Unavailable')
        codes = consent_blockers(self.app)
        self.assertIn('ic_service_down', codes)
        self.assertNotIn(B.IDENTITY_UNVERIFIABLE, codes)        # the card waits; it is not red

    def test_an_ic_not_read_yet_is_ic_service_down_never_a_card_block(self):
        create_document(self.app, 'ic', storage_path='test/ic.jpg')
        codes = consent_blockers(self.app)
        self.assertIn('ic_service_down', codes)
        self.assertNotIn(B.IDENTITY_UNVERIFIABLE, codes)


class SubmittedNeverBlockedTests(TestCase):
    """Nothing new blocks after submit (owner, plan "Submitted unaffected"; Q1 pick a)."""

    def submitted(self):
        app = make_application('shortlisted')
        app.profile_completed_at = timezone.now()
        app.save(update_fields=['profile_completed_at'])
        return app

    def test_a_submitted_case_gets_no_card_block(self):
        app = self.submitted()
        app._cached_verdict = verdict(UNVERIFIABLE, RULE_NOT_MET, RULE_NOT_MET)
        codes = consent_blockers(app)
        self.assertFalse(CARD_CODES & set(codes), codes)
        self.assertFalse(OLD_CODES & set(codes), codes)

    def test_a_submitted_case_never_builds_the_verdict_for_the_gate(self):
        app = self.submitted()
        with mock.patch('apps.scholarship.verdict_engine.build_verdict') as bv:
            consent_blockers(app)
        bv.assert_not_called()


class BlockingSlotTests(TestCase):
    def setUp(self):
        self.app = make_application('shortlisted')

    def test_a_red_card_with_its_document_missing_counts_the_empty_slot(self):
        self.app._cached_verdict = verdict(identity=UNVERIFIABLE)
        slots, missing = consent_blocking_slots(self.app)
        self.assertIn(('ic', None), missing)
        self.assertNotIn(EVERY_SLOT, missing)

    def test_a_red_card_holds_its_live_copy(self):
        create_document(self.app, 'offer_letter', storage_path='test/offer.pdf')
        self.app._cached_verdict = verdict(pathway=RULE_NOT_MET)
        slots, missing = consent_blocking_slots(self.app)
        self.assertIn(('offer_letter', '', ''), slots)
        self.assertNotIn(EVERY_SLOT, missing)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class ConsentGetCardNotesTests(TestCase):
    """The student's consent GET serves the card notes beside the blockers; none after submit."""
    UID = 'p2c-consent-get'

    def setUp(self):
        from rest_framework.test import APIClient
        self.student = make_student(supabase_user_id=self.UID, nric='030303-14-0901')
        self.app = make_application('shortlisted', student=self.student)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(self.UID)}')

    def get(self):
        resp = self.client.get('/api/v1/scholarship/consent/')
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()

    def test_an_open_case_gets_card_notes_that_match_its_card_blocks(self):
        body = self.get()
        notes = body['card_notes']
        self.assertEqual({n['card'] for n in notes}, {'identity', 'academic', 'pathway'})
        blocking = {n['blockCode'] for n in notes if n['blocks']}
        self.assertEqual(blocking, CARD_CODES & set(body['blockers']))

    def test_the_students_notes_carry_no_points_and_no_band(self):
        notes = self.get()['card_notes']
        self.assertTrue(any(n['found'] for n in notes))
        for n in notes:
            self.assertFalse({'points', 'band'} & set(n))
            self.assertFalse([i for i in n['found'] if 'points' in i])

    def test_a_submitted_case_gets_no_card_notes_and_no_card_block(self):
        self.app.profile_completed_at = timezone.now()
        self.app.save(update_fields=['profile_completed_at'])
        body = self.get()
        self.assertEqual(body['card_notes'], [])
        self.assertFalse(CARD_CODES & set(body['blockers']), body['blockers'])

    def test_an_index_error_building_the_verdict_is_checks_unavailable_not_a_500(self):
        """#90 integration review finding 1: the consent page now builds the verdict, so a lookup fault there
        (IndexError, outside the old KeyError-only set) must still give the system block, never a 500."""
        with mock.patch('apps.scholarship.verdict_engine.build_verdict', side_effect=IndexError('x')):
            body = self.get()
        self.assertIn('checks_unavailable', body['blockers'])
        self.assertFalse(CARD_CODES & set(body['blockers']), body['blockers'])
