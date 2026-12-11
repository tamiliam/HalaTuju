"""Request #90 P2a: ``card_points`` against the key document's own example tables (key document v1.1,
request #90; halatuju_api/docs/card-points-system.html). Pure: no DB, synthetic rows only.

A row is (key, status): green 'verified', amber 'partial', red 'not', grey 'unknown'. A green Type is
hidden (no row). The IC No chip is green unless the example says otherwise.
"""
from django.test import SimpleTestCase

from apps.scholarship import card_points as P
from apps.scholarship.fact_bands import BANDS, CERTAIN, PROBABLE, RULE_NOT_MET, UNSURE, UNVERIFIABLE

G, A, R, N = 'verified', 'partial', 'not', 'unknown'


def rows(base, **chips):
    out = dict(base)
    out.update(chips)
    # A (status, reason) value carries its reason (owner decision idA: 'not_printed' moves the IC weight).
    return [(k, *s) if isinstance(s, tuple) else (k, s) for k, s in out.items()]


SPM = {'name': G, 'ic': G, 'subjects': G, 'results': G}
STPM = {'name': G, 'ic': G, 'kind': G, 'cgpa': G, 'results': G}
DIPLOMA = {'name': G, 'ic': G, 'kind': G, 'cgpa': G}
OFFER = {'name': G, 'ic_no': G, 'pathway': G, 'reportingDate': G}
IC = {'name': G, 'ic_no': G}


class ScaleTests(SimpleTestCase):
    def test_the_scale(self):
        for pts, band in ((0, CERTAIN), (1, CERTAIN), (2, PROBABLE), (3, PROBABLE), (4, UNSURE), (5, UNSURE),
                          (6, UNVERIFIABLE), (21, UNVERIFIABLE)):
            with self.subTest(pts=pts):
                self.assertEqual(P.points_band(pts), band)
                self.assertIn(P.points_band(pts), BANDS)    # ruling Q4: never a sixth band

    def test_chip_costs(self):
        for w in (0, 1, 2):
            self.assertEqual((P.chip_cost(G, w), P.chip_cost(N, w), P.chip_cost(A, w), P.chip_cost(R, w)),
                             (0, 0, w, 3 * w))

    def test_every_track_carries_the_key_document_total(self):
        totals = {t: sum(w.values()) for t, w in P.WEIGHTS.items()}
        self.assertEqual(totals, {'ic': 4, 'spm_slip': 7, 'stpm': 7, 'higher': 7, 'offer': 6})


class AcademicExampleTests(SimpleTestCase):
    """The key document's Academic examples table."""

    CASES = (
        ('none', 'spm_slip', SPM, {}, 0, CERTAIN),
        ('Name amber', 'spm_slip', SPM, {'name': A}, 1, CERTAIN),
        ('Results amber', 'spm_slip', SPM, {'results': A}, 2, PROBABLE),
        ('Name red, IC No green', 'spm_slip', SPM, {'name': R}, 3, PROBABLE),
        ('Name red + IC No red', 'spm_slip', SPM, {'name': R, 'ic': R}, 6, UNVERIFIABLE),
        ('Subjects red', 'spm_slip', SPM, {'subjects': R}, 3, PROBABLE),
        ('Type amber + Results amber', 'spm_slip', SPM, {'type': A, 'results': A}, 4, UNSURE),
        ('Subjects red + Results amber', 'spm_slip', SPM, {'subjects': R, 'results': A}, 5, UNSURE),
        ('Results red', 'spm_slip', SPM, {'results': R}, 6, UNVERIFIABLE),
        ('Diploma CGPA amber', 'higher', DIPLOMA, {'cgpa': A}, 2, PROBABLE),
        ('STPM CGPA amber + Results amber', 'stpm', STPM, {'cgpa': A, 'results': A}, 2, PROBABLE),
        ('STPM CGPA amber', 'stpm', STPM, {'cgpa': A}, 1, CERTAIN),
        ('STPM CGPA red + Results red', 'stpm', STPM, {'cgpa': R, 'results': R}, 6, UNVERIFIABLE),
        ('Qualification red', 'higher', DIPLOMA, {'kind': R}, 3, PROBABLE),
    )

    def test_the_examples(self):
        for label, track, base, chips, pts, band in self.CASES:
            with self.subTest(label):
                score = P.card_score([[{'track': track, 'rows': rows(base, **chips)}]])
                self.assertEqual((score['points'], score['band']), (pts, band))

    def test_higher_results_missing_is_cant_verify(self):
        score = P.card_score([[{'track': 'higher', 'missing': True}]])
        self.assertGreaterEqual(score['points'], 6)
        self.assertEqual(score['band'], UNVERIFIABLE)

    def test_a_broken_rule_is_rule_not_met_whatever_the_points(self):
        score = P.card_score([[{'track': 'spm_slip', 'rows': rows(SPM)}]], rule_not_met=True)
        self.assertEqual(score['band'], RULE_NOT_MET)

    def test_no_ic_printed_gives_name_weight_two(self):
        # The real stored row shape: a Diploma IC No is grey 'not_read' (no higher read keeps an IC), a tie
        # we cannot check, so Name takes weight 2 (key document v1.2; owner decision idA, review r1).
        score = P.card_score([[{'track': 'higher', 'rows': rows(DIPLOMA, ic=(N, 'not_read'), name=R)}]])
        self.assertEqual((score['points'], score['band']), (6, UNVERIFIABLE))
        not_checked = P.card_score([[{'track': 'higher', 'rows': rows(DIPLOMA, ic=N, name=R)}]])
        self.assertEqual((not_checked['points'], not_checked['band']), (3, PROBABLE))

    def test_both_documents_add_up(self):
        score = P.card_score([[{'track': 'spm_slip', 'rows': rows(SPM, name=A)},
                               {'track': 'stpm', 'rows': rows(STPM, cgpa=A)}]])
        self.assertEqual((score['points'], score['band']), (2, PROBABLE))


class PathwayExampleTests(SimpleTestCase):
    """The key document's Pathway examples table (Reporting date costs 0)."""

    CASES = (
        ('none', {}, 0, CERTAIN),
        ('IC No not printed', {'ic_no': N}, 0, CERTAIN),
        ('Reporting date not shown', {'reportingDate': N}, 0, CERTAIN),
        ('Reporting date amber costs nothing', {'reportingDate': A}, 0, CERTAIN),
        ('Course amber', {'pathway': A}, 2, PROBABLE),
        ('Name red, IC No green', {'name': R}, 3, PROBABLE),
        ('Name red, no IC printed', {'name': R, 'ic_no': (N, ''), 'issuer_prints_no_ic': True}, 6, UNVERIFIABLE),
        ('Type amber + Course amber', {'type': A, 'pathway': A}, 4, UNSURE),
        ('Name red + Course amber', {'name': R, 'pathway': A}, 5, UNSURE),
        ('Name red + IC No red', {'name': R, 'ic_no': R}, 6, UNVERIFIABLE),
        ('Type red (not an official letter)', {'type': R}, 6, UNVERIFIABLE),
    )

    def test_the_examples(self):
        for label, chips, pts, band in self.CASES:
            with self.subTest(label):
                # A real offer row from an issuer that prints no IC: grey, reason '', the entry flag set
                # (doc_chips_offer; card_chips.offer_entry).
                chips = dict(chips)
                flag = chips.pop('issuer_prints_no_ic', False)
                score = P.card_score([[{'track': 'offer', 'rows': rows(OFFER, **chips),
                                        'issuer_prints_no_ic': flag}]])
                self.assertEqual((score['points'], score['band']), (pts, band))

    def test_course_red_is_rule_not_met(self):
        score = P.card_score([[{'track': 'offer', 'rows': rows(OFFER, pathway=R)}]], rule_not_met=True)
        self.assertEqual((score['points'], score['band']), (6, RULE_NOT_MET))

    def test_reporting_date_outside_the_intake_is_rule_not_met_at_zero_points(self):
        score = P.card_score([[{'track': 'offer', 'rows': rows(OFFER)}]], rule_not_met=True)
        self.assertEqual((score['points'], score['band']), (0, RULE_NOT_MET))

    def test_no_offer_letter(self):
        score = P.card_score([[{'track': 'offer', 'missing': True}]])
        self.assertEqual(score['band'], UNVERIFIABLE)


class IdentityAndRouteTests(SimpleTestCase):
    def test_a_fully_unreadable_ic_is_cant_verify(self):
        score = P.card_score([[{'track': 'ic', 'rows': rows(IC, name=R, ic_no=R)}]])
        self.assertEqual((score['points'], score['band']), (6, UNVERIFIABLE))

    def test_name_amber_and_ic_no_amber_stays_probable(self):
        score = P.card_score([[{'track': 'ic', 'rows': rows(IC, name=A, ic_no=A)}]])
        self.assertEqual((score['points'], score['band']), (2, PROBABLE))

    def test_take_the_route_with_fewer_points(self):
        worse = [{'track': 'offer', 'rows': rows(OFFER, name=R, ic_no=R)}]
        better = [{'track': 'offer', 'rows': rows(OFFER, pathway=A)}]
        self.assertEqual(P.card_score([worse, better])['points'], 2)
        self.assertEqual(P.card_score([better, worse])['points'], 2)

    def test_no_route_means_no_card(self):
        self.assertIsNone(P.card_score([]))
        self.assertIsNone(P.card_score([[]]))

    def test_waiting_is_a_flag_never_a_band(self):
        score = P.card_score([[{'track': 'ic', 'rows': []}]], waiting=True)
        self.assertEqual(score, {'points': 0, 'band': CERTAIN, 'waiting': True})
