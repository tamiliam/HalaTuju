"""Request #90 P2f2: ``card_points_income`` against the key document's own Income examples (key document
v1.2, halatuju_api/docs/card-points-system.html, section "Income", the Examples table) and the P2f2 rulings
(STR special route, salary fallback; over the B40 line = Rule not met; a grey "not compared yet" chip is
never Certain; Waiting is display only). Pure: no DB, synthetic rows only.

A row is (key, status, reason, capped): green 'verified', amber 'partial', red 'not', grey 'unknown'.
"""
from django.test import SimpleTestCase

from apps.scholarship import card_blocks as B, card_points_income as P
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET, UNSURE, UNVERIFIABLE

G, A, R, N = 'verified', 'partial', 'not', 'unknown'


def doc(track, **chips):
    return {'track': track, 'rows': [(k, s if isinstance(s, str) else s[0], '' if isinstance(s, str) else s[1],
                                      False) for k, s in chips.items()], 'missing': False}


def missing(track):
    return {'track': track, 'rows': [], 'missing': True}


def str_doc(**over):
    return doc('str', **dict({'type': G, 'status': G, 'current': G, 'name': G, 'ic_no': G}, **over))


def parent_ic(**over):
    return doc('parent_ic', **dict({'type': G, 'name': G, 'ic_no': G}, **over))


def bc(**over):
    return doc('relationship', **dict({'type': G, 'relationship': G}, **over))


def proof(**over):
    return doc('income_proof', **dict({'type': G, 'date': G, 'name': G, 'ic_no': G}, **over))


def limit(status=G):
    return doc('within_limit', withinLimit=status)


def str_route(*entries):
    return {'kind': 'str', 'entries': list(entries)}


def salary_route(*entries, over_limit=False):
    return {'kind': 'salary', 'entries': list(entries), 'over_limit': over_limit}


def card(*routes):
    return P.income_card_score(list(routes))


class KeyDocumentExamplesTests(SimpleTestCase):
    """The key document's Income examples table, row by row."""

    def check(self, score, points, band):
        self.assertEqual((score['points'], score['band']), (points, band))

    def test_str_route_all_green(self):
        self.check(card(str_route(str_doc(), parent_ic(), bc())), 0, CERTAIN)

    def test_str_year_amber_no_year_printed(self):
        self.check(card(str_route(str_doc(current=A), parent_ic(), bc())), 1, CERTAIN)

    def test_str_year_red_old_year_is_probable_and_does_not_block(self):
        score = card(str_route(str_doc(current=R), parent_ic(), bc()))
        self.check(score, 3, PROBABLE)
        self.assertIsNone(B.income_card_block(score, submitted=False))

    def test_relationship_green_with_a_note_costs_nothing(self):
        # The #90 student: the BC child name red, IC No green -> the derived Relationship chip is green.
        self.check(card(str_route(str_doc(), parent_ic(), bc(relationship=G))), 0, CERTAIN)

    def test_relationship_amber(self):
        self.check(card(str_route(str_doc(), parent_ic(), bc(relationship=A))), 2, PROBABLE)

    def test_str_type_amber_and_year_red(self):
        self.check(card(str_route(str_doc(type=A, current=R), parent_ic(), bc())), 5, UNSURE)

    def test_someone_elses_str(self):
        self.check(card(str_route(str_doc(name=R, ic_no=R), parent_ic(name=R, ic_no=R), bc())), 6, UNVERIFIABLE)

    def test_str_not_approved(self):
        self.check(card(str_route(str_doc(status=R), parent_ic(), bc())), 6, UNVERIFIABLE)

    def test_father_payslip_mother_signed_letter_under_the_limit(self):
        letter = doc('support_doc', type=G, name=(N, 'not_compared'), ic_no=(N, 'not_printed'))
        father = [proof(), parent_ic(), doc('name_link', relationship=G)]
        mother = [letter, parent_ic(name=G, ic_no=(N, 'not_printed')), bc()]
        self.check(card(salary_route(*father, *mother, limit())), 0, CERTAIN)

    def test_informal_letter_with_no_stamp_or_signature(self):
        letter = doc('support_doc', type=(R, 'unapproved'))
        self.check(card(salary_route(letter, parent_ic(), bc(), limit())), 6, UNVERIFIABLE)

    def test_mother_earner_with_no_birth_certificate(self):
        score = card(str_route(str_doc(), parent_ic(), missing('relationship')))
        self.assertGreaterEqual(score['points'], 6)
        self.assertEqual(score['band'], UNVERIFIABLE)

    def test_payslip_four_to_twelve_months_old(self):
        self.check(card(salary_route(proof(date=A), parent_ic(), doc('name_link', relationship=G), limit())),
                   1, CERTAIN)

    def test_payslip_older_than_twelve_months(self):
        self.check(card(salary_route(proof(date=R), parent_ic(), doc('name_link', relationship=G), limit())),
                   3, PROBABLE)

    def test_two_earners_each_parent_ic_name_amber(self):
        a = [proof(), parent_ic(name=A), doc('name_link', relationship=G)]
        b = [proof(), parent_ic(name=A), bc()]
        self.check(card(salary_route(*a, *b, limit())), 2, PROBABLE)

    def test_someone_elses_payslip(self):
        self.check(card(salary_route(proof(), parent_ic(name=R, ic_no=R), bc(), limit())), 6, UNVERIFIABLE)

    def test_brother_earns_with_no_name_link(self):
        self.check(card(salary_route(proof(), parent_ic(), doc('sibling_link', relationship=A), limit())),
                   0, CERTAIN)

    def test_amount_that_cannot_be_read(self):
        self.check(card(salary_route(proof(), parent_ic(), bc(), limit(R))), 6, UNVERIFIABLE)

    def test_sum_over_the_limit_is_rule_not_met_and_blocks(self):
        score = card(salary_route(proof(), parent_ic(), bc(), limit(R), over_limit=True))
        self.assertEqual(score['band'], RULE_NOT_MET)
        self.assertEqual(B.income_card_block(score, submitted=False), B.INCOME_RULE_NOT_MET)

    def test_support_document_no_ic_printed_name_green(self):
        letter = doc('support_doc', type=G, name=(N, 'not_compared'), ic_no=(N, 'not_printed'))
        self.check(card(salary_route(letter, parent_ic(name=G, ic_no=(N, 'not_printed')), bc(), limit())),
                   0, CERTAIN)

    def test_support_document_cannot_be_read(self):
        score = card(salary_route(missing('support_doc'), parent_ic(), bc(), limit()))
        self.assertGreaterEqual(score['points'], 6)
        self.assertEqual(score['band'], UNVERIFIABLE)


class WeightTests(SimpleTestCase):
    def test_name_takes_two_only_when_no_ic_number_is_printed(self):
        printed_none = parent_ic(name=A, ic_no=(N, 'not_printed'))
        self.assertEqual(P.entry_points(printed_none), 2)
        not_compared = parent_ic(name=A, ic_no=(N, 'not_compared'))
        self.assertEqual(P.entry_points(not_compared), 1)

    def test_income_document_name_and_ic_no_score_zero(self):
        self.assertEqual(P.entry_points(str_doc(name=R, ic_no=R)), 0)
        self.assertEqual(P.entry_points(proof(name=R, ic_no=R)), 0)

    def test_missing_documents_are_every_chip_red(self):
        self.assertEqual(P.missing_points('str'), 15)
        self.assertEqual(P.missing_points('parent_ic'), 12)
        self.assertEqual(P.missing_points('relationship'), 12)
        self.assertEqual(P.missing_points('income_proof'), 9)
        self.assertEqual(P.missing_points('support_doc'), 6)

    def test_father_name_link_alone_is_worth_two(self):
        self.assertEqual(P.entry_points(doc('name_link', relationship=A)), 2)
        self.assertEqual(P.entry_points(doc('name_link', relationship=R)), 6)


class NeverAFalseCertainTests(SimpleTestCase):
    def test_parent_ic_not_compared_with_the_support_letter_is_never_certain(self):
        letter = doc('support_doc', type=G, name=(N, 'not_compared'), ic_no=(N, 'not_compared'))
        ic = parent_ic(name=(N, 'not_compared'), ic_no=(N, 'not_compared'))
        score = card(salary_route(letter, ic, bc(), limit()))
        self.assertEqual(score['points'], 0)
        self.assertEqual(score['band'], PROBABLE)
        self.assertTrue(score['not_compared'])

    def test_a_not_compared_chip_with_weight_zero_does_not_hold_the_card(self):
        letter = doc('support_doc', type=G, name=(N, 'not_compared'), ic_no=(N, 'not_compared'))
        self.assertEqual(card(salary_route(letter, parent_ic(), bc(), limit()))['band'], CERTAIN)

    def test_no_ref_counts_as_not_compared(self):
        score = card(str_route(str_doc(), parent_ic(name=(N, 'no_ref'), ic_no=(N, 'no_ref')), bc()))
        self.assertEqual(score['band'], PROBABLE)

    def test_waiting_is_a_flag_not_a_band(self):
        score = card(str_route(str_doc(status=(N, 'pending')), parent_ic(), bc()))
        self.assertEqual(score['band'], CERTAIN)
        self.assertTrue(score['waiting'])
        self.assertIsNone(B.income_card_block(score, submitted=False))


class RouteChoiceTests(SimpleTestCase):
    def test_fewer_points_wins_never_a_sum(self):
        good_str = str_route(str_doc(), parent_ic(), bc())
        poor_salary = salary_route(proof(date=R), parent_ic(name=A), bc(), limit())
        score = card(good_str, poor_salary)
        self.assertEqual((score['points'], score['route']), (0, 'str'))

    def test_good_str_beats_a_salary_route_over_the_line(self):
        score = card(str_route(str_doc(current=R), parent_ic(), bc()),
                     salary_route(proof(), parent_ic(), bc(), limit(R), over_limit=True))
        self.assertEqual((score['band'], score['route']), (PROBABLE, 'str'))

    def test_red_str_and_salary_over_the_line_is_rule_not_met(self):
        score = card(str_route(str_doc(status=R), parent_ic(), bc()),
                     salary_route(proof(), parent_ic(), bc(), limit(R), over_limit=True))
        self.assertEqual((score['band'], score['route']), (RULE_NOT_MET, 'salary'))

    def test_salary_route_rescues_a_red_str(self):
        score = card(str_route(str_doc(status=R), parent_ic(), bc()),
                     salary_route(proof(), parent_ic(), bc(), limit()))
        self.assertEqual((score['band'], score['route']), (CERTAIN, 'salary'))

    def test_str_wins_a_tie(self):
        score = card(salary_route(proof(), parent_ic(), bc(), limit()), str_route(str_doc(), parent_ic(), bc()))
        self.assertEqual(score['route'], 'str')

    def test_no_route_is_no_card(self):
        self.assertIsNone(P.income_card_score([]))
        self.assertIsNone(P.income_card_score([str_route()]))


class IncomeBlockTests(SimpleTestCase):
    def test_a_red_income_card_blocks_an_open_case(self):
        self.assertEqual(B.income_card_block({'band': UNVERIFIABLE}, submitted=False), B.INCOME_UNVERIFIABLE)

    def test_nothing_new_blocks_after_submit(self):
        self.assertIsNone(B.income_card_block({'band': RULE_NOT_MET}, submitted=True))
        self.assertIsNone(B.income_card_block({'band': UNVERIFIABLE}, submitted=True))

    def test_amber_and_blue_do_not_block(self):
        for band in (CERTAIN, PROBABLE, UNSURE):
            self.assertIsNone(B.income_card_block({'band': band}, submitted=False))

    def test_income_stays_out_of_the_three_card_report_lines(self):
        self.assertNotIn('income', B.CARDS)
        self.assertNotIn(B.INCOME_UNVERIFIABLE, B.CARD_BLOCK_CODES)
