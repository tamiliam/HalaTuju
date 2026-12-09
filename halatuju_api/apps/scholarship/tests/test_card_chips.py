"""Request #90 P2a: the one chip adapter (``card_chips``, ruling Q7). It builds the cards from STORED reads
with no storage, URL or network call (the offline replay runs it under netguard). Synthetic data only."""
import socket
from unittest import mock

from django.test import TestCase

from apps.scholarship import card_chips as C
from apps.scholarship.fact_bands import BANDS, UNVERIFIABLE
from apps.scholarship.tests.factories import create_document, make_application


def _boom(*_a, **_k):
    raise AssertionError('the adapter reached storage or the network')


class AdapterTests(TestCase):
    def setUp(self):
        self.app = make_application('shortlisted')

    def test_no_storage_or_network_call(self):
        create_document(self.app, 'ic', storage_path='test/ic.jpg')
        create_document(self.app, 'results_slip', storage_path='test/slip.jpg')
        create_document(self.app, 'offer_letter', storage_path='test/offer.pdf')
        with mock.patch('apps.scholarship.storage.create_signed_download_url', _boom), \
                mock.patch('apps.scholarship.storage.create_signed_download_urls', _boom), \
                mock.patch('apps.scholarship.vision._fetch_image_bytes', _boom), \
                mock.patch('apps.scholarship.vision._call_gemini_json', _boom), \
                mock.patch.object(socket.socket, 'connect', _boom):
            scores = C.shadow_scores(self.app, [])
        self.assertIn('identity', scores)
        for s in scores.values():
            self.assertIn(s['band'], BANDS)                  # ruling Q4: never a sixth band

    def test_a_document_not_read_yet_is_waiting_and_adds_no_points(self):
        create_document(self.app, 'ic', storage_path='test/ic.jpg')
        inputs = C.card_inputs(self.app)
        self.assertTrue(inputs['identity']['waiting'])
        self.assertEqual(inputs['identity']['routes'][0][0]['rows'], [])
        self.assertEqual(C.shadow_scores(self.app, [])['identity']['points'], 0)

    def test_a_missing_required_document_is_every_chip_red(self):
        scores = C.shadow_scores(self.app, [])
        self.assertEqual(scores['identity']['band'], UNVERIFIABLE)
        self.assertFalse(scores['identity']['waiting'])

    def test_pathway_rule_codes_come_from_the_live_verdict(self):
        verdict = [{'fact': 'pathway', 'status': 'review', 'evidence': [],
                    'unresolved': [{'code': 'pathway_offer_private', 'params': {}}]}]
        self.assertEqual(C.verdict_rule_codes(verdict), {'pathway_offer_private'})
        inputs = C.card_inputs(self.app, C.verdict_rule_codes(verdict))
        if 'pathway' in inputs:
            self.assertTrue(inputs['pathway']['rule_not_met'])
        self.assertNotIn('offer_not_official', C.PATHWAY_RULE_CODES)   # v1.1: a red Type, Can't verify

    def test_higher_track(self):
        self.assertEqual(C.higher_track(mock.Mock(results_kind='stpm')), 'stpm')
        for kind in ('matric', 'asasi', 'diploma', ''):
            self.assertEqual(C.higher_track(mock.Mock(results_kind=kind)), 'higher')
