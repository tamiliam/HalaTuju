"""Request #90 P2c: ``card_notes``, the rows under the Identity, Academic and Pathway cards (key document
v1.2 "The note under the cards", halatuju_api/docs/card-points-system.html). Synthetic data only."""
from django.test import SimpleTestCase, TestCase

from apps.scholarship import card_blocks as B, card_notes as N, card_points as P
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET, UNSURE, UNVERIFIABLE
from apps.scholarship.tests.factories import make_application


def ic(*rows):
    return {'track': 'ic', 'rows': list(rows), 'missing': False, 'waiting': False}


def missing(track):
    return {'track': track, 'rows': [], 'missing': True, 'waiting': False}


def inp(*entries):
    return {'routes': [list(entries)], 'waiting': False, 'rule_not_met': False, 'type_red': False}


def score(band, points=0, waiting=False):
    return {'band': band, 'points': points, 'waiting': waiting}


class CardNoteTests(SimpleTestCase):
    def test_a_certain_card_has_no_row(self):
        self.assertIsNone(N.card_note('identity', score(CERTAIN), inp(ic(('name', 'verified'))), set(),
                                      submitted=False))

    def test_found_lists_costly_chips_biggest_first_and_skips_green(self):
        e = ic(('type', 'verified'), ('ic_no', 'partial', 'mismatch'), ('name', 'not', 'mismatch'))
        row = N.card_note('identity', score(UNSURE, 4), inp(e), set(), submitted=False)
        self.assertEqual([(i['chip'], i['state'], i['points']) for i in row['found']],
                         [('name', 'red', 3), ('ic_no', 'amber', 1)])
        self.assertFalse(row['blocks'])
        self.assertIsNone(row['blockCode'])
        self.assertEqual(row['kind'], N.TO_CERTAIN)                 # not red: "To make it Certain"
        self.assertEqual(row['needed'], [{'doc': 'ic', 'action': N.CHECK}])

    def test_a_missing_document_is_one_item_and_the_card_blocks(self):
        row = N.card_note('identity', score(UNVERIFIABLE, 12), inp(missing('ic')), set(), submitted=False)
        self.assertEqual(row['found'], [{'doc': 'ic', 'track': 'ic', 'chip': None, 'state': 'missing',
                                         'reason': '', 'points': P.missing_points('ic')}])
        self.assertTrue(row['blocks'])
        self.assertEqual(row['blockCode'], B.IDENTITY_UNVERIFIABLE)
        self.assertEqual(row['kind'], N.NEEDED)
        self.assertEqual(row['needed'], [{'doc': 'ic', 'action': N.UPLOAD}])

    def test_an_unreadable_document_needs_a_clearer_copy(self):
        e = ic(('name', 'partial', 'not_readable'), ('ic_no', 'partial', 'not_readable'))
        row = N.card_note('identity', score(PROBABLE, 2), inp(e), set(), submitted=False)
        self.assertEqual(row['needed'], [{'doc': 'ic', 'action': N.CLEARER}])

    def test_after_submit_a_red_card_does_not_block_and_reads_to_make_it_certain(self):
        row = N.card_note('identity', score(UNVERIFIABLE, 12), inp(missing('ic')), set(), submitted=True)
        self.assertFalse(row['blocks'])
        self.assertEqual(row['kind'], N.TO_CERTAIN)

    def test_pathway_rule_not_met_names_the_rule(self):
        e = {'track': 'offer', 'rows': [('pathway', 'not', 'private')], 'missing': False, 'waiting': False}
        row = N.card_note('pathway', score(RULE_NOT_MET, 6), inp(e),
                          {'pathway_offer_private', 'unrelated_code'}, submitted=False)
        self.assertEqual(row['rules'], ['pathway_offer_private'])
        self.assertEqual(row['blockCode'], B.PATHWAY_RULE_NOT_MET)
        self.assertEqual(row['needed'], [{'doc': 'offer_letter', 'action': N.CHECK}])

    def test_academic_rule_not_met_on_a_clean_slip_still_names_the_document(self):
        e = {'track': 'spm_slip', 'rows': [('type', 'verified')], 'missing': False, 'waiting': False}
        row = N.card_note('academic', score(RULE_NOT_MET, 0), inp(e), set(), submitted=False)
        self.assertEqual(row['rules'], [N.ACADEMIC_RULE])
        self.assertEqual(row['needed'], [{'doc': 'results_slip', 'action': N.CHECK}])

    def test_the_card_takes_the_route_with_fewer_points(self):
        cheap = {'track': 'stpm', 'rows': [('name', 'partial', 'mismatch')], 'missing': False, 'waiting': False}
        routes = {'routes': [[missing('spm_slip')], [cheap]], 'waiting': False, 'rule_not_met': False}
        row = N.card_note('academic', score(PROBABLE, 1), routes, set(), submitted=False)
        self.assertEqual([i['doc'] for i in row['found']], ['higher_results'])

    def test_a_document_still_being_read_lists_nothing(self):
        e = {'track': 'ic', 'rows': [], 'missing': False, 'waiting': True}
        row = N.card_note('identity', score(PROBABLE, 2, waiting=True), inp(e), set(), submitted=False)
        self.assertTrue(row['waiting'])
        self.assertEqual(row['found'], [])


class CardNotesOnAnApplicationTests(TestCase):
    def test_a_bare_application_gets_one_missing_row_per_card(self):
        app = make_application('shortlisted')
        rows = N.card_notes(app)
        self.assertEqual([r['card'] for r in rows], ['identity', 'academic', 'pathway'])
        for r in rows:
            with self.subTest(card=r['card']):
                self.assertEqual(r['band'], UNVERIFIABLE)
                self.assertTrue(r['blocks'])
                self.assertEqual(r['kind'], N.NEEDED)
                self.assertEqual({n['action'] for n in r['needed']}, {N.UPLOAD})
                self.assertTrue(all(i['state'] == 'missing' for i in r['found']))

    def test_the_notes_agree_with_the_gate(self):
        from apps.scholarship.services import consent_blockers
        app = make_application('shortlisted')
        gate = [c for c in consent_blockers(app) if c in B.CARD_BLOCK_CODES]
        self.assertEqual([r['blockCode'] for r in N.card_notes(app) if r['blocks']], gate)

    def test_all_certain_gives_no_rows(self):
        app = make_application('shortlisted')
        v = [{'fact': c, 'band': CERTAIN, 'points': 0, 'waiting': False} for c in ('identity', 'academic',
                                                                                    'pathway')]
        self.assertEqual(N.card_notes(app, v), [])
