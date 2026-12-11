"""Request #90 P2a: ``card_blocks`` (key document v1.1, request #90, "What blocks consent";
halatuju_api/docs/card-points-system.html). Pure: no DB, synthetic scores only."""
from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.scholarship import card_blocks as B, card_points as P
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET, UNSURE, UNVERIFIABLE

OPEN = SimpleNamespace(profile_completed_at=None)
SUBMITTED = SimpleNamespace(profile_completed_at='2026-12-01T09:00:00+08:00')


def score(band, waiting=False):
    return {'points': 0, 'band': band, 'waiting': waiting}


class RedCardTests(SimpleTestCase):
    def test_a_red_card_blocks(self):
        for card, band, code in (('identity', UNVERIFIABLE, B.IDENTITY_UNVERIFIABLE),
                                 ('academic', UNVERIFIABLE, B.ACADEMIC_UNVERIFIABLE),
                                 ('academic', RULE_NOT_MET, B.ACADEMIC_RULE_NOT_MET),
                                 ('pathway', UNVERIFIABLE, B.PATHWAY_UNVERIFIABLE),
                                 ('pathway', RULE_NOT_MET, B.PATHWAY_RULE_NOT_MET)):
            with self.subTest(card=card, band=band):
                self.assertEqual(B.card_block_reasons({card: score(band)}, submitted=False), [code])

    def test_a_red_chip_alone_does_not_block(self):
        # Name red with IC No green: 3 points, Probable. The chip is red; the card is not.
        s = P.card_score([[{'track': 'ic', 'rows': [('name', 'not'), ('ic_no', 'verified')]}]])
        self.assertEqual(s['band'], PROBABLE)
        self.assertEqual(B.card_block_reasons({'identity': s}, submitted=False), [])

    def test_certain_probable_unsure_never_block(self):
        for band in (CERTAIN, PROBABLE, UNSURE):
            with self.subTest(band=band):
                self.assertEqual(B.card_block_reasons({c: score(band) for c in B.CARDS}, submitted=False), [])

    def test_a_card_not_asked_for_never_blocks(self):
        self.assertEqual(B.card_block_reasons({}, submitted=False), [])
        self.assertIsNone(B.card_block('pathway', None))

    def test_a_document_still_being_read_adds_no_points(self):
        s = P.card_score([[{'track': 'ic', 'rows': []}]], waiting=True)
        self.assertEqual(B.card_block_reasons({'identity': s}, submitted=False), [])

    def test_new_block_reasons_are_tagged(self):
        self.assertEqual(B.NEW_BLOCKS, {B.ACADEMIC_RULE_NOT_MET: 'new block: academic rule not met',
                                        B.PATHWAY_OFFER_NOT_OFFICIAL_STPM: 'new block: STPM offer not official'})
        self.assertEqual(B.card_block_reasons({'pathway': score(UNVERIFIABLE)}, submitted=False,
                                              stpm_offer_type_red=True), [B.PATHWAY_OFFER_NOT_OFFICIAL_STPM])
        self.assertEqual(B.card_block_reasons({'academic': score(RULE_NOT_MET)}, submitted=False),
                         [B.ACADEMIC_RULE_NOT_MET])
        # An STPM Rule not met is not the new STPM offer block.
        self.assertEqual(B.card_block_reasons({'pathway': score(RULE_NOT_MET)}, submitted=False,
                                              stpm_offer_type_red=True), [B.PATHWAY_RULE_NOT_MET])


class SubmittedTests(SimpleTestCase):
    def test_nothing_is_added_after_submit(self):
        reds = {c: score(UNVERIFIABLE) for c in B.CARDS}
        self.assertEqual(B.card_block_reasons(reds, submitted=True), [])
        old = ['ic_unreadable', 'quiz_incomplete']
        new = B.shadow_consent_blockers(SUBMITTED, reds, old)
        self.assertEqual([c for c in new if c not in old], [])

    def test_a_submitted_student_keeps_todays_list_exactly(self):
        """Review r1 finding 1 (a): today's rule is kept after submit; nothing added, nothing dropped."""
        old = ['results_slip_missing']
        self.assertEqual(B.shadow_consent_blockers(SUBMITTED, {'academic': score(UNVERIFIABLE)}, old), old)
        self.assertEqual(B.shadow_consent_blockers(SUBMITTED, {}, old), old)    # card not scored: still kept
        old = ['quiz_incomplete', 'ic_missing', 'results_slip_unreadable', 'offer_letter_mismatch',
               'offer_letter_unreadable', 'ic_name_mismatch', 'income_document_unreadable', 'ic_missing']
        reds = {c: score(UNVERIFIABLE) for c in B.CARDS}
        for scores in ({}, reds, {c: score(CERTAIN) for c in B.CARDS}):
            with self.subTest(scores=sorted(scores)):
                self.assertEqual(B.shadow_consent_blockers(SUBMITTED, scores, old, stpm_offer_type_red=True),
                                 list(dict.fromkeys(old)))
        self.assertEqual(B.shadow_consent_blockers(SUBMITTED, reds, []), [])

    def test_open_case_gets_the_card_blocks(self):
        reds = {'identity': score(UNVERIFIABLE)}
        self.assertIn(B.IDENTITY_UNVERIFIABLE, B.shadow_consent_blockers(OPEN, reds, ['ic_unreadable']))


class SystemBlockTests(SimpleTestCase):
    def test_system_blocks_stay_as_today(self):
        old = ['quiz_incomplete', 'story_incomplete', 'family_incomplete', 'address_incomplete',
               'funding_incomplete', 'ic_service_down']
        for app in (OPEN, SUBMITTED):
            with self.subTest(submitted=app is SUBMITTED):
                self.assertEqual(B.shadow_consent_blockers(app, {}, old), old)

    def test_the_card_codes_of_today_are_replaced_and_income_is_carried(self):
        old = ['ic_missing', 'results_slip_unreadable', 'offer_not_official', 'income_document_unreadable',
               'parent_ic_missing:mother', 'str_person_mismatch']
        new = B.shadow_consent_blockers(OPEN, {'pathway': score(UNVERIFIABLE)}, old)
        self.assertEqual(new, [B.PATHWAY_UNVERIFIABLE, 'income_document_unreadable', 'parent_ic_missing:mother',
                               'str_person_mismatch'])

    def test_old_card_blocked(self):
        self.assertTrue(B.old_card_blocked(['offer_letter_missing'], 'pathway'))
        self.assertFalse(B.old_card_blocked(['offer_letter_missing'], 'identity'))
        self.assertFalse(B.old_card_blocked(['ic_service_down'], 'identity'))   # a system block, not the card
