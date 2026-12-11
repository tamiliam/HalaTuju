"""Request #90 P2b2, adversarial review round 1: the card-points band switch (key document
halatuju_api/docs/card-points-system.html v1.2). Synthetic data only; fake ICs start 030303.

1. A Waiting card (a document still being read) scores 0 points and keeps its band (Waiting is a display
   flag, never a band), but its STATUS is 'review', never 'verified'; no consent block is added.
2. A stored fact with no 'band' key (a verdict built before P2b2) reads with the frozen legacy
   disqualifiers, so offer_not_official still reads Rule not met there; a fact with a band reads its band.
3. Either result is enough ('any'): a route whose own document fails its own group is dropped; with
   every route dropped the card is Rule not met.
4. The served offer chips take the verdict's rule flags (Course amber when the verdict asks her to
   confirm the course), so the served chips and the verdict agree.
"""
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship import card_blocks, card_chips as C
from apps.scholarship.fact_bands import (CERTAIN, LEGACY_DISQUALIFIERS, PROBABLE, RULE_NOT_MET,
                                         UNVERIFIABLE, fact_band)
from apps.scholarship.tests.factories import create_document, make_application, make_cohort, make_student
from apps.scholarship.tests.test_card_chips import read_slip
from apps.scholarship.verdict_engine import build_verdict


def _facts(app):
    return {f['fact']: f for f in build_verdict(app)}


class WaitingCardStatusTests(TestCase):
    """Finding 1: verdict_ladder._set_card_band."""

    def setUp(self):
        self.app = make_application('shortlisted')

    def _assert_waiting_review(self, f):
        self.assertTrue(f['waiting'])
        self.assertEqual(f['points'], 0)
        self.assertEqual(f['band'], CERTAIN)              # the band rule stands: Waiting is never a band
        self.assertEqual(f['status'], 'review')           # ...but the status never says verified

    def test_an_ic_not_read_yet_is_review_waiting_0_points(self):
        create_document(self.app, 'ic', storage_path='test/ic.jpg')
        self._assert_waiting_review(_facts(self.app)['identity'])

    def test_an_ic_our_read_service_failed_on_is_review_and_keeps_its_system_block(self):
        create_document(self.app, 'ic', storage_path='test/ic.jpg', vision_run_at=timezone.now(),
                        vision_error='503 Service Unavailable')
        f = _facts(self.app)['identity']
        self._assert_waiting_review(f)
        self.assertIn('ic_service_down', [i['code'] for i in f['unresolved']])

    def test_an_offer_still_being_read_is_review_waiting_0_points(self):
        create_document(self.app, 'offer_letter', storage_path='test/offer.pdf')
        self._assert_waiting_review(_facts(self.app)['pathway'])

    def test_no_consent_block_is_added(self):
        from apps.scholarship.services import consent_blockers
        before = list(consent_blockers(self.app))
        create_document(self.app, 'ic', storage_path='test/ic.jpg')
        create_document(self.app, 'offer_letter', storage_path='test/offer.pdf')
        _facts(self.app)
        after = list(consent_blockers(self.app))
        self.assertEqual((set(after) - set(before)) & set(card_blocks.CARD_BLOCK_CODES), set())
        scores = C.card_scores(self.app)
        reasons = card_blocks.card_block_reasons({k: scores[k] for k in ('identity', 'pathway')}, submitted=False)
        self.assertEqual(list(reasons), [])               # a waiting card never blocks, even on an open case


def _old(fact, status, codes, **extra):
    return {'fact': fact, 'status': status, 'evidence': [],
            'unresolved': [{'code': c, 'params': {}} for c in codes], **extra}


class LegacyDisqualifierTests(SimpleTestCase):
    """Finding 2: fact_bands reads a band-less stored fact with the frozen pre-P2b2 set."""

    def test_the_legacy_set_is_frozen_with_offer_not_official(self):
        self.assertIn('offer_not_official', LEGACY_DISQUALIFIERS)
        from apps.scholarship.award import CONFIDENT_DISQUALIFIERS
        self.assertLessEqual(set(CONFIDENT_DISQUALIFIERS), LEGACY_DISQUALIFIERS)

    def test_an_old_shape_fact_with_offer_not_official_reads_rule_not_met(self):
        self.assertEqual(fact_band(_old('pathway', 'review', ['offer_not_official'])), RULE_NOT_MET)
        self.assertEqual(fact_band(_old('pathway', 'gap', ['offer_not_official'])), RULE_NOT_MET)

    def test_a_new_shape_fact_reads_its_band(self):
        self.assertEqual(fact_band(_old('pathway', 'gap', ['offer_not_official'], band=UNVERIFIABLE)),
                         UNVERIFIABLE)
        self.assertEqual(fact_band(_old('pathway', 'review', ['offer_not_official'], band=PROBABLE)), PROBABLE)


#: A gift that takes EITHER result (synthetic): five SPM credits, or a printed PNGK of 2.50.
EITHER = {'all': [{'section': 'results', 'any': [
    {'route': 'spm', 'all': [{'test': 'grade_count', 'at_least': 5, 'grade_or_better': 'C'}]},
    {'route': 'post_spm', 'all': [{'test': 'min_pngk', 'value': 2.5}]}]}]}
REQUIRED = frozenset({'results_slip', 'higher_results'})


def _stpm_holder(grades):
    """An STPM holder whose SPM prerequisite grades are the ones her slip prints (synthetic)."""
    spm = dict(zip(('bm', 'eng', 'math', 'hist', 'sci', 'phy'), grades))
    student = make_student(nric='030303-14-0101', exam_type='stpm', results_exam_type='stpm', grades=spm,
                           spm_prereq_grades=spm, stpm_cgpa=3.0, completed_qualifications=['spm', 'stpm'])
    return make_application('shortlisted', student=student, cohort=make_cohort(criteria=EITHER))


def _read_stpm(app, pngk):
    fields = {'candidate_name': app.profile.name, 'exam': 'SIJIL TINGGI PERSEKOLAHAN MALAYSIA 2025',
              'cgpa': pngk, 'cgpa_label': 'PNGK', 'results_kind_detected': 'stpm'}
    return create_document(app, 'higher_results', storage_path='test/stpm.jpg', vision_run_at=timezone.now(),
                           results_kind='stpm',
                           vision_fields={'fields': fields, 'warnings': [], 'student_verdict': 'ok', 'error': ''})


def _academic(app):
    from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
    inp = C.academic_card_input(app, REQUIRED, ApplicantDocumentSerializer())
    from apps.scholarship import card_points
    return inp, card_points.card_score(inp['routes'], rule_not_met=inp['rule_not_met'], waiting=inp['waiting'])


class EitherRouteTests(TestCase):
    """Finding 3: card_chips.either_routes_meeting_their_group."""

    def test_a_a_clean_slip_failing_the_spm_group_no_longer_reads_certain(self):
        app = _stpm_holder(['D'] * 6)
        read_slip(app, ['D'] * 6)                                   # her only passing way is the PNGK...
        inp, score = _academic(app)                                 # ...and that document is missing
        self.assertEqual([[e['track'] for e in r] for r in inp['routes']], [['higher']])
        self.assertNotEqual(score['band'], CERTAIN)
        self.assertEqual(score['band'], UNVERIFIABLE)

    def test_b_a_slip_passing_its_group_keeps_the_spm_route(self):
        app = _stpm_holder(['A'] * 6)
        read_slip(app, ['A'] * 6)
        inp, score = _academic(app)
        self.assertIn(['spm_slip'], [[e['track'] for e in r] for r in inp['routes']])
        self.assertFalse(inp['rule_not_met'])
        self.assertEqual(score['band'], CERTAIN)

    def test_c_both_documents_failing_their_groups_is_rule_not_met(self):
        app = _stpm_holder(['D'] * 6)
        read_slip(app, ['D'] * 6)
        _read_stpm(app, '2.00')
        inp, score = _academic(app)
        self.assertTrue(inp['rule_not_met'])
        self.assertEqual(score['band'], RULE_NOT_MET)

    def test_the_group_alone_is_judged(self):
        from apps.scholarship import academic_document_rule as R
        tree = R.one_group_tree(EITHER, 'spm')
        sec = tree['all'][0]
        self.assertEqual([g['route'] for g in sec['all']], ['spm'])
        self.assertIsNone(R.one_group_tree({'all': []}, 'spm'))


#: A gift whose results rule asks for a post-SPM result ONLY (synthetic): a CGPA of 3.00.
CGPA_ONLY = {'all': [{'section': 'results', 'all': [
    {'route': 'post_spm', 'all': [{'test': 'min_pngk', 'value': 3.0}]}]}]}


class PostSpmOnlyRuleTests(TestCase):
    """Owner ruling 5 (10 Dec, key document card-points-system.html, Academic and "What blocks consent"):
    a post-SPM-only results rule reads the higher results only (the SPM slip costs 0); missing, they are
    "Higher results needed but missing" (6 or more, Can't verify), owed or not. A red card blocks an open
    application; after submit nothing new blocks."""

    ACADEMIC_CODES = {card_blocks.ACADEMIC_UNVERIFIABLE, card_blocks.ACADEMIC_RULE_NOT_MET}

    def _owed(self):
        """The #388 shape under a CGPA-only gift: submitted, STPM held, a degree, only an SPM slip."""
        from apps.scholarship import higher_owed
        from apps.scholarship.tests.test_third_route_higher_owed import _submitted
        app = _submitted()
        app.cohort.criteria = CGPA_ONLY
        app.cohort.save(update_fields=['criteria'])
        from apps.scholarship.tests.test_third_route_s4 import _fresh
        app = _fresh(app)
        self.assertEqual(higher_owed.owed_kind(app), 'stpm')
        self.assertNotIn('higher_results', app.requirements_snapshot['documents'])
        return app

    def _assert_cant_verify(self, app):
        scores = C.card_scores(app)
        self.assertEqual(scores['academic']['band'], UNVERIFIABLE)
        self.assertGreaterEqual(scores['academic']['points'], 6)
        routes = C.card_inputs(app)['academic']['routes']
        self.assertEqual([[e['track'] for e in r] for r in routes], [['higher']])     # the slip costs 0
        self.assertTrue(routes[0][0]['missing'])
        self.assertEqual(_facts(app)['academic']['status'], 'gap')
        return scores

    def test_1_owed_and_submitted_is_cant_verify_with_no_new_block(self):
        from apps.scholarship.services import consent_blockers
        app = self._owed()
        scores = self._assert_cant_verify(app)
        old = list(consent_blockers(app))
        self.assertEqual(card_blocks.shadow_consent_blockers(app, scores, old), list(dict.fromkeys(old)))
        self.assertFalse(self.ACADEMIC_CODES & set(card_blocks.shadow_consent_blockers(app, scores, old)))

    def test_2_the_same_case_open_is_cant_verify_and_blocks(self):
        app = self._owed()
        scores = self._assert_cant_verify(app)
        app.profile_completed_at = None                                   # read as open
        self.assertIn(card_blocks.ACADEMIC_UNVERIFIABLE, card_blocks.shadow_consent_blockers(app, scores, []))

    def test_not_owed_is_cant_verify_too(self):
        """Owed or not: an SPM holder on a post-SPM pathway under the CGPA-only gift, only her SPM slip."""
        from apps.scholarship.tests.test_third_route_higher_owed import _submitted
        from apps.scholarship.tests.test_third_route_s4 import POLY, SPM_HELD, _fresh
        app = _submitted(profile=SPM_HELD, plan=POLY)
        app.cohort.criteria = CGPA_ONLY
        app.cohort.save(update_fields=['criteria'])
        self._assert_cant_verify(_fresh(app))

    def test_a_stored_pngk_only_intake_is_post_spm_only(self):
        """Review round 2: a real PNGK-only intake is stored as 'own' with one 'post_spm' group
        (criteria.from_legacy). Ruling 5 must apply to it: owed and submitted, only an SPM slip ->
        Can't verify, and no new block after submit."""
        from apps.scholarship.services import consent_blockers
        app = self._owed()
        app.cohort.criteria = {'all': [{'section': 'results', 'own': [
            {'route': 'post_spm', 'all': [{'test': 'min_pngk', 'value': 3.0}]}]}]}
        app.cohort.save(update_fields=['criteria'])
        from apps.scholarship.tests.test_third_route_s4 import _fresh
        app = _fresh(app)
        self.assertTrue(C.post_spm_only(app))
        scores = self._assert_cant_verify(app)
        old = list(consent_blockers(app))
        self.assertEqual(card_blocks.shadow_consent_blockers(app, scores, old), list(dict.fromkeys(old)))

    def test_an_own_rule_naming_both_groups_is_not_post_spm_only(self):
        from apps.scholarship.tests.test_third_route_higher_owed import _submitted
        from apps.scholarship.tests.test_third_route_s4 import _fresh
        app = _submitted()
        app.cohort.criteria = {'all': [{'section': 'results', 'own': [
            {'route': 'post_spm', 'all': [{'test': 'min_pngk', 'value': 3.0}]},
            {'route': 'spm', 'all': [{'test': 'grade_count', 'at_least': 5, 'grade_or_better': 'C'}]}]}]}
        app.cohort.save(update_fields=['criteria'])
        self.assertFalse(C.post_spm_only(_fresh(app)))

    def test_a_never_stored_pngk_only_intake_is_not_post_spm_only(self):
        """Review round 3: an intake with no stored tree reads today's columns with the empty SPM group
        kept (criteria.tree_of, keep_empty_spm=True), so a deploy changes no decision. That rule names
        both groups, so it is NOT post-SPM only."""
        app = make_application('shortlisted', cohort=make_cohort(criteria=None, min_stpm_pngk=3.0))
        self.assertIsNone(app.cohort.criteria)
        self.assertEqual(C.results_shape(app), ('own', frozenset({'post_spm', 'spm'})))
        self.assertFalse(C.post_spm_only(app))

    def test_an_own_result_rule_keeps_the_highest_result(self):
        """Ruling 5 B, the control: the factory's 'own' rule reads the highest result on file (no change)."""
        from apps.scholarship.tests.test_third_route_higher_owed import _submitted
        app = _submitted()
        self.assertFalse(C.post_spm_only(app))
        self.assertEqual(C.card_scores(app)['academic']['band'], CERTAIN)


class ServedOfferChipsTests(TestCase):
    """Finding 4: card_chips.served_card_chips passes the verdict's rule flags."""

    def _offer(self):
        from apps.scholarship.tests.test_card_chips import read_offer
        app = make_application('shortlisted')
        doc = read_offer(app, {'candidate_name': app.profile.name, 'candidate_nric': app.profile.nric,
                               'programme': 'DIPLOMA SAMPLE', 'institution': 'POLITEKNIK SAMPLE'})
        return app, doc

    def _course(self, rows):
        return next((r['status'] if isinstance(r, dict) else r[1]) for r in rows
                    if (r['key'] if isinstance(r, dict) else r[0]) == 'pathway')

    def test_served_course_is_amber_when_the_verdict_counts_it_amber(self):
        from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
        app, doc = self._offer()
        app._cached_verdict = [{'fact': 'pathway', 'status': 'review', 'evidence': [],
                                'unresolved': [{'code': 'pathway_confirm', 'params': {}}]}]
        doc.application = app
        verdict_rows = C.card_inputs(app, C.verdict_rule_codes(app._cached_verdict))['pathway']['routes'][0][0]['rows']
        served = C.served_card_chips(doc, ApplicantDocumentSerializer())
        self.assertEqual(self._course(verdict_rows), 'partial')
        self.assertEqual(self._course(served['rows']), 'partial')

    def test_served_chips_agree_with_the_live_verdict(self):
        from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
        app, doc = self._offer()
        doc.application = app
        served = C.served_card_chips(doc, ApplicantDocumentSerializer())       # builds and caches the verdict
        codes = C.verdict_rule_codes(app._cached_verdict)
        verdict_rows = C.card_inputs(app, codes)['pathway']['routes'][0][0]['rows']
        self.assertEqual(self._course(served['rows']), self._course(verdict_rows))
