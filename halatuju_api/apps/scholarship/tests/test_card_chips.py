"""Request #90 P2a: the one chip adapter (``card_chips``, ruling Q7). It builds the cards from STORED reads
with no storage, URL or network call (the offline replay runs it under netguard). Synthetic data only."""
import socket
from unittest import mock

from django.test import SimpleTestCase, TestCase

from apps.scholarship import card_chips as C
from apps.scholarship.card_blocks import PATHWAY_UNVERIFIABLE
from apps.scholarship.doc_chips_academic import V11_RULE_NOT_MET
from apps.scholarship.fact_bands import BANDS, PROBABLE, RULE_NOT_MET, UNVERIFIABLE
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

    def test_higher_track_falls_back_to_the_kind_she_holds(self):
        """Ruling 5 (#90 P2b2): a legacy higher-results row with no stored kind takes the kind she declared
        (the check's ``kind_held``), so STPM results score on the STPM table (CGPA weight 1)."""
        legacy = mock.Mock(results_kind='')
        self.assertEqual(C.higher_track(legacy, {'kind_held': 'stpm'}), 'stpm')
        self.assertEqual(C.higher_track(legacy, {'kind_held': 'matric'}), 'higher')
        self.assertEqual(C.higher_track(mock.Mock(results_kind='matric'), {'kind_held': 'stpm'}), 'higher')

    def test_ic_service_down_waits_and_a_bad_file_does_not(self):
        """Ruling 1 (#90 P2b2): our read service failing is Waiting (no colour, 0 points), never a red
        chip; a file the student must send again (a decode error) is not service-down."""
        self.assertTrue(C.ic_service_down(mock.Mock(vision_error='503 Service Unavailable')))
        self.assertFalse(C.ic_service_down(mock.Mock(vision_error='empty image')))
        self.assertFalse(C.ic_service_down(mock.Mock(vision_error='')))
        from django.utils import timezone
        create_document(self.app, 'ic', storage_path='test/ic.jpg', vision_run_at=timezone.now(),
                        vision_error='503 Service Unavailable')
        inputs = C.card_inputs(self.app)
        self.assertTrue(inputs['identity']['waiting'])
        self.assertEqual(C.card_scores(self.app)['identity']['points'], 0)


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
        # #90 P2c key doc v1.2: the gate now reads the Pathway CARD (was offer_letter_unreadable).
        from apps.scholarship.services import consent_blockers
        return 'pathway_unverifiable' in consent_blockers(self.app)

    def test_a_read_that_failed_counts_as_missing(self):
        create_document(self.app, 'offer_letter', storage_path='test/offer.pdf',
                        vision_fields={'fields': {}, 'warnings': [], 'student_verdict': 'unreadable',
                                       'error': 'bad image', 'service_error': False})
        entry, score = self._pathway()
        self.assertTrue(entry['missing'])
        self.assertEqual(score['band'], UNVERIFIABLE)
        self.assertFalse(score['type_red'])
        self.assertTrue(self._today_blocks_unreadable())          # the two agree: the live gate blocks it too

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


def _name_only_payload(ic):
    """A read offer letter (synthetic): only the Name cannot be read; Type hidden (no genuineness word),
    Course green, Reporting date official."""
    check = {'name': 'unreadable', 'ic': ic, 'pathway': 'match', 'programme': 'DIPLOMA SAMPLE',
             'institution': 'POLITEKNIK SAMPLE', 'reporting_date': '1 Jul 2099', 'reporting_official': True}
    return {'doc_type': 'offer_letter', 'vision_fields': {'student_verdict': 'ok'}, 'pathway_check': check,
            'authenticity': None}


def _pathway_card(payload):
    """The Pathway card of ONE offer letter: (rows by key, score, block), through the v1.1 chips, the
    points and the card block, exactly as ``card_chips.offer_entry`` / ``shadow_scores`` chain them."""
    from apps.scholarship import card_points, doc_chips_offer
    from apps.scholarship.card_blocks import card_block
    c = payload['pathway_check']
    assert not doc_chips_offer.v11_wholly_unreadable(payload, c)
    rows = doc_chips_offer.v11_offer_rows(payload, c)
    # idA: offer_entry flags an issuer that prints no IC ('not_printed'; its grey row shows no reason).
    score = card_points.card_score([[{'track': 'offer', 'rows': rows, 'missing': False, 'waiting': False,
                                      'issuer_prints_no_ic': c.get('ic') == 'not_printed'}]])
    return {r[0]: r[1:3] for r in rows}, score, card_block('pathway', score)


class NameOnlyUnreadableOfferPinTests(SimpleTestCase):
    """Lead ruling, 10 Dec (key document v1.1: a red card blocks, a red chip does not). Pins BOTH cases of an
    offer letter where only the Name cannot be read."""

    def test_a_ic_no_green_is_3_points_probable_no_block(self):
        rows, score, block = _pathway_card(_name_only_payload('match'))
        self.assertEqual(rows['name'], ('not', 'unreadable'))
        self.assertEqual(rows['ic_no'][0], 'verified')
        self.assertEqual((score['points'], score['band']), (3, PROBABLE))   # Name red x weight 1
        self.assertIsNone(block)

    def test_b_no_ic_printed_is_name_weight_2_6_points_cant_verify_block_stays(self):
        """Key document row "Name red, no IC printed": the IC No chip grey, so Name carries weight 2."""
        rows, score, block = _pathway_card(_name_only_payload('not_printed'))
        self.assertEqual(rows['name'], ('not', 'unreadable'))
        self.assertEqual(rows['ic_no'], ('unknown', ''))                    # grey, no reason
        self.assertEqual((score['points'], score['band']), (6, UNVERIFIABLE))
        self.assertEqual(block, PATHWAY_UNVERIFIABLE)


class NameOnlyUnreadableOfferEndToEndTests(TestCase):
    """The same two cases on stored reads (synthetic). #90 P2c key doc v1.2: the live gate now reads the
    Pathway card, so (a) (Probable) does not block and (b) (Can't verify) blocks as pathway_unverifiable."""

    def _gate(self, app):
        from apps.scholarship.card_blocks import shadow_consent_blockers
        from apps.scholarship.services import consent_blockers
        from apps.scholarship.verdict_engine import build_verdict
        old = list(consent_blockers(app))
        score = C.shadow_scores(app, build_verdict(app))['pathway']
        new = shadow_consent_blockers(app, {'pathway': score}, old)
        return old, score, new

    def test_a_ic_no_green(self):
        app = make_application('shortlisted')
        read_offer(app, {'candidate_nric': app.profile.nric, 'programme': 'DIPLOMA SAMPLE',
                         'institution': 'POLITEKNIK SAMPLE'})
        rows = {r[0]: r[1:3] for r in C.card_inputs(app)['pathway']['routes'][0][0]['rows']}
        self.assertEqual((rows['name'], rows['ic_no'][0]), (('not', 'unreadable'), 'verified'))
        old, score, new = self._gate(app)
        self.assertNotIn('offer_letter_unreadable', old)                    # the code is gone (#90 P2c)
        self.assertNotIn(PATHWAY_UNVERIFIABLE, old)                         # live gate: Probable does not block
        self.assertEqual(score['band'], PROBABLE)
        self.assertNotIn(PATHWAY_UNVERIFIABLE, new)                         # v1.1: no block

    def test_b_no_ic_printed(self):
        app = make_application('shortlisted')
        read_offer(app, {'programme': 'IJAZAH SARJANA MUDA SAMPLE', 'institution': 'UNIVERSITI UTARA MALAYSIA'})
        rows = {r[0]: r[1:3] for r in C.card_inputs(app)['pathway']['routes'][0][0]['rows']}
        self.assertEqual((rows['name'], rows['ic_no'][0]), (('not', 'unreadable'), 'unknown'))
        old, score, new = self._gate(app)
        self.assertIn(PATHWAY_UNVERIFIABLE, old)                            # live gate blocks (#90 P2c)
        self.assertEqual(score['band'], UNVERIFIABLE)
        self.assertIn(PATHWAY_UNVERIFIABLE, new)                            # the block stays

    def test_the_report_counts_b_as_a_pathway_block_and_not_a(self):
        """#90 P2c fix round 2 (review r1 finding 1): the report's old gate column is gone (the live gate IS
        the card gate), so the expected-loss line is gone too; the report counts the gate's own blocks."""
        from apps.scholarship.management.commands import band_shift_report as R
        a = make_application('shortlisted')
        read_offer(a, {'candidate_nric': a.profile.nric, 'programme': 'DIPLOMA SAMPLE',
                       'institution': 'POLITEKNIK SAMPLE'})
        b = make_application('shortlisted')
        read_offer(b, {'programme': 'IJAZAH SARJANA MUDA SAMPLE', 'institution': 'UNIVERSITI UTARA MALAYSIA'})
        rows = [R.compare_case(a), R.compare_case(b)]
        self.assertEqual([PATHWAY_UNVERIFIABLE in r['new_codes'] for r in rows], [False, True])
        t = R.band_shift_tally(rows)
        self.assertNotIn('expected_lose', t)
        self.assertEqual(t['card_block_reason'][PATHWAY_UNVERIFIABLE], 1)
        self.assertIn(R.OLD_GATE_DROPPED, R.render_report(t))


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
