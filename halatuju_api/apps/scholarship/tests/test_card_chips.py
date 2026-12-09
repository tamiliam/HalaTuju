"""Request #90 P2a: the one chip adapter (``card_chips``, ruling Q7). It builds the cards from STORED reads
with no storage, URL or network call (the offline replay runs it under netguard). Synthetic data only."""
import socket
from unittest import mock

from django.test import TestCase

from apps.scholarship import card_chips as C
from apps.scholarship.doc_chips_academic import V11_RULE_NOT_MET
from apps.scholarship.fact_bands import BANDS, RULE_NOT_MET, UNVERIFIABLE
from apps.scholarship.tests.factories import create_document, make_application, make_cohort

#: A gift whose own rule asks for five SPM credits (synthetic).
FIVE_CREDITS = {'all': [{'section': 'results', 'own': [
    {'route': 'spm', 'all': [{'test': 'grade_count', 'at_least': 5, 'grade_or_better': 'C'}]}]}]}
SUBJECTS = ('BAHASA MELAYU', 'BAHASA INGGERIS', 'MATEMATIK', 'SEJARAH', 'SAINS', 'FIZIK')


def read_slip(app, grades):
    """A results slip read in full (six rows, the printed total six), synthetic."""
    from django.utils import timezone
    fields = {'candidate_name': app.profile.name, '_debug_rows': ['JUMLAH MATA PELAJARAN : ENAM'],
              'results': [{'subject': s, 'grade': g} for s, g in zip(SUBJECTS, grades)]}
    return create_document(app, 'results_slip', storage_path='test/slip.jpg', vision_run_at=timezone.now(),
                           vision_name_match='match',
                           vision_fields={'fields': fields, 'warnings': [], 'student_verdict': 'ok', 'error': ''})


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


def read_offer(app, fields, verdict='ok'):
    """An offer letter with a stored read (synthetic values only)."""
    from django.utils import timezone
    return create_document(app, 'offer_letter', storage_path='test/offer.pdf', vision_run_at=timezone.now(),
                           vision_fields={'fields': fields, 'warnings': [], 'student_verdict': verdict,
                                          'error': ''})


class WhollyUnreadableOfferTests(TestCase):
    """Review r1 finding 2 (key document line 90): an offer letter that cannot be read AT ALL counts as
    missing (every chip red, Can't verify). Only-the-Name-unreadable keeps ruling Q2."""

    def setUp(self):
        self.app = make_application('shortlisted')

    def _pathway(self):
        entry = C.card_inputs(self.app)['pathway']['routes'][0][0]
        return entry, C.shadow_scores(self.app, [])['pathway']

    def _today_blocks_unreadable(self):
        from apps.scholarship.services.blockers import document_unreadable_blockers
        return 'offer_letter_unreadable' in document_unreadable_blockers(self.app)

    def test_a_read_that_failed_counts_as_missing(self):
        create_document(self.app, 'offer_letter', storage_path='test/offer.pdf',
                        vision_fields={'fields': {}, 'warnings': [], 'student_verdict': 'unreadable',
                                       'error': 'bad image', 'service_error': False})
        entry, score = self._pathway()
        self.assertTrue(entry['missing'])
        self.assertEqual(score['band'], UNVERIFIABLE)
        self.assertFalse(score['type_red'])
        self.assertTrue(self._today_blocks_unreadable())          # the two agree: today blocks it too

    def test_name_and_ic_unreadable_and_nothing_else_read_counts_as_missing(self):
        read_offer(self.app, {}, verdict='wrong_doc')
        entry, score = self._pathway()
        self.assertTrue(entry['missing'])
        self.assertEqual(score['band'], UNVERIFIABLE)
        self.assertTrue(self._today_blocks_unreadable())

    def test_only_the_name_unreadable_keeps_ruling_q2(self):
        nric = self.app.profile.nric
        read_offer(self.app, {'candidate_nric': nric, 'programme': 'DIPLOMA SAMPLE',
                              'institution': 'POLITEKNIK SAMPLE'})
        entry, score = self._pathway()
        self.assertFalse(entry['missing'])
        rows = {r[0]: r[1:3] for r in entry['rows']}
        self.assertEqual(rows['name'], ('not', 'unreadable'))      # Q2: Name red
        self.assertNotEqual(rows['ic_no'][0], 'not')               # IC No is not red
        self.assertLess(score['points'], card_points_missing())

    def test_a_service_outage_is_waiting_never_missing(self):
        create_document(self.app, 'offer_letter', storage_path='test/offer.pdf',
                        vision_fields={'fields': {}, 'warnings': [], 'student_verdict': 'review_manually',
                                       'error': 'quota', 'service_error': True})
        entry, score = self._pathway()
        self.assertFalse(entry['missing'])
        self.assertTrue(entry['waiting'])


def card_points_missing():
    from apps.scholarship.card_points import missing_points
    return missing_points('offer')


class AcademicRuleFromTheDocumentTests(TestCase):
    """P2b1: Academic Rule not met comes from what the slip SHOWS (``academic_document_rule``)."""

    def _app(self):
        return make_application('shortlisted', cohort=make_cohort(criteria=FIVE_CREDITS))

    def test_a_slip_that_shows_no_credit_is_rule_not_met_and_its_results_row_red(self):
        app = self._app()
        read_slip(app, ['D'] * 6)
        acad = C.card_inputs(app)['academic']
        self.assertTrue(acad['rule_not_met'])
        rows = acad['routes'][0][0]['rows']
        self.assertIn(('results', 'not', V11_RULE_NOT_MET), [r[:3] for r in rows])
        self.assertEqual(C.shadow_scores(app, [])['academic']['band'], RULE_NOT_MET)

    def test_a_slip_that_passes_is_not_rule_not_met(self):
        app = self._app()
        read_slip(app, ['A'] * 6)
        acad = C.card_inputs(app)['academic']
        self.assertFalse(acad['rule_not_met'])
        self.assertNotIn(V11_RULE_NOT_MET, [r[2] for r in acad['routes'][0][0]['rows']])

    def test_a_slip_not_read_or_not_there_is_never_rule_not_met(self):
        app = self._app()
        self.assertFalse(C.card_inputs(app)['academic']['rule_not_met'])          # missing
        create_document(app, 'results_slip', storage_path='test/slip.jpg')         # not read yet
        self.assertFalse(C.card_inputs(app)['academic']['rule_not_met'])

    def test_the_helper_is_asked_with_the_built_rows(self):
        app = self._app()
        read_slip(app, ['D'] * 6)
        with mock.patch('apps.scholarship.academic_document_rule.document_rule_answer',
                        return_value=None) as ask:
            self.assertFalse(C.card_inputs(app)['academic']['rule_not_met'])
        _app, slip_doc, higher_doc, rows = ask.call_args.args
        self.assertEqual((slip_doc.doc_type, higher_doc), ('results_slip', None))
        self.assertTrue(rows)
