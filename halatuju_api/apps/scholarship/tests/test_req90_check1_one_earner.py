"""Request #90 Sprint 3 (owner ruling 2026-12-12): the two roles of the Income card.

Before submit (Check 1) the card is a gate on the minimum papers: the STR, or ONE earner's papers. "It's either
or": two earners are never added up. After submit (Check 2) it is a forecast on all the evidence: one household
route, every working earner, all amounts added. The numbers in the test names are the rules of the brief.
Synthetic people only. The income line of these households is RM6,336 a month."""
from django.utils import timezone

from apps.scholarship.card_chips_income import income_card_input, served_income_chips
from apps.scholarship.card_notes import card_notes
from apps.scholarship.card_points_income import income_card_score, income_route
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET, UNVERIFIABLE
from apps.scholarship.services.income_gate import income_gate, income_slots
from apps.scholarship.tests.factories import APPROVED_INFORMAL_FIELDS
from apps.scholarship.tests.test_req90_p2f2d_income_gate import GateBase, NOT_MET, UNVERIFIED

WHO = {'father': ('RAMAN A/L SIVA', '000101-14-1111'), 'mother': ('LETCHUMI A/P MANIAM', '000101-14-2222'),
       'guardian': ('GOPAL A/L MUTHU', '000101-08-5555'), 'brother': ('KUMAR A/L RAMAN', '000101-14-3333'),
       'sister': ('VANI A/P RAMAN', '000101-14-4444')}
OTHER = ('SELVAM A/L KANNAN', '000101-10-7777')


class OneEarnerBase(GateBase):
    def household(self, submitted=False, certificate=True, typed=None, earner='father', route='salary', **states):
        """One application; ``states`` = member -> what that earner sent (see ``send``)."""
        app = self.base(members=tuple(states), earner=earner, route=route, occupation='')
        app.income_declared = typed or {}
        if submitted:
            app.profile_completed_at = timezone.now()
        app.save()
        if certificate:
            self.doc(app, 'birth_certificate', '', {
                'bc_child_name': 'ANIS A/P RAMAN', 'bc_child_nric': '030303-14-0211',
                'bc_mother_name': WHO['mother'][0], 'bc_mother_nric': WHO['mother'][1],
                'bc_father_name': WHO['father'][0], 'bc_father_nric': WHO['father'][1]})
        if 'guardian' in states:
            self.doc(app, 'guardianship_letter', '', {'guardian_name': WHO['guardian'][0],
                                                      'guardian_nric': WHO['guardian'][1],
                                                      'ward_name': 'ANIS A/P RAMAN'})
        for member, state in states.items():
            self.send(app, member, state)
        return type(app).objects.get(pk=app.pk)

    def send(self, app, member, state):
        """'' nothing; 'ic' the IC only; a number = the IC and a payslip of that amount; 'unread' a payslip whose
        amount cannot be read; 'wrong' another person's IC and payslip (the certificate then does not
        fit); 'reading' a payslip still being read; 'ic ours' our own
        failed read of the IC; 'letter' an approved letter."""
        name, nric = OTHER if state == 'wrong' else WHO[member]
        if not state:
            return
        if state == 'ic ours':
            self.doc(app, 'parent_ic', member, vision_error='503 Service Unavailable')
        else:
            self.ic(app, member, name, nric)
        if state == 'reading':
            self.doc(app, 'salary_slip', member, vision_run_at=None)
        elif state == 'letter':
            self.doc(app, 'income_support_doc', member, {'name': name, 'nric': nric, 'amount': 'RM900',
                                                         **APPROVED_INFORMAL_FIELDS})
        elif state != 'ic':
            gross = f'RM{state:,}' if isinstance(state, int) else '' if state == 'unread' else 'RM1,000'
            self.slip(app, member, name, nric, gross=gross)

    def chosen(self, app):
        return income_route(income_card_input(app)).get('earner')

    def assertFollows(self, app, earner, band, codes=()):
        """The card follows this earner, with this band, and the sign step says the same."""
        self.assertEqual(self.chosen(app), earner)
        fact = self.assertCard(app, band)
        self.assertEqual(self.income_codes(app), list(codes))
        return fact

    def told(self, app):
        """Every earner the card, the note, the sign step and its slots name."""
        fact, gate = self.fact(app), income_gate(app)
        named = {m for i in fact['unresolved'] for m in i['params'].get('members') or ()}
        for note in card_notes(app, with_income=True):
            if note['card'] == 'income':
                named |= {x.get('member') for x in note['found'] + note['needed']}
        named |= {r.get('member') for r in gate['reasons']}
        _docs, keys, absent = income_slots(app)
        named |= {k[1] for k in keys} | {a[1] for a in absent}
        return named - {None, ''}


class BestEarnerTests(OneEarnerBase):
    def test_1_a_good_earner_wins_whatever_the_other_looks_like(self):
        for other in ('', 'ic', 'unread', 'wrong', 'reading', 'ic ours', 6500, 9000):
            for good, bad in (('mother', 'father'), ('father', 'mother')):
                with self.subTest(good=good, other=other):
                    app = self.household(**{bad: other, good: 1000})
                    fact = self.assertFollows(app, good, CERTAIN)
                    self.assertEqual((fact['status'], fact['waiting'], fact['unresolved']), ('verified', False, []))

    def test_n2_one_parent_over_the_line_does_not_turn_a_good_mother_red(self):
        fact = self.assertFollows(self.household(father=6500, mother=1000), 'mother', CERTAIN)
        self.assertNotIn('income_above_b40_line', self.codes(fact))

    def test_two_good_earners_are_not_added_up(self):
        app = self.household(father=4000, mother=4000)
        self.assertEqual([e['counted'] for r in income_card_input(app) for e in r['entries']
                          if e['track'] == 'within_limit'], [[4000.0], [4000.0]])
        self.assertFollows(app, 'father', CERTAIN)

    def test_extra_papers_of_another_earner_never_penalise(self):
        """Adding any second earner to a passing first one never makes the card worse or holds the sign step."""
        for first in (1000, 'letter'):
            before = income_card_score(income_card_input(self.household(father=first)))
            for second in ('', 'ic', 'unread', 'wrong', 'reading', 'letter', 6500, 1000):
                with self.subTest(first=first, second=second):
                    app = self.household(father=first, mother=second)
                    after = income_card_score(income_card_input(app))
                    self.assertFalse(after['waiting'])
                    self.assertTrue(after['band'] == CERTAIN or after['band'] == before['band'], after)
                    self.assertEqual(self.income_codes(app), [])

    def test_a_certain_earner_goes_before_an_informal_one(self):
        """Ruling i1 stays: an informal amount is Probable at best."""
        self.assertFollows(self.household(father='letter', mother=1000), 'mother', CERTAIN)
        self.assertFollows(self.household(father='letter', mother=6500), 'father', PROBABLE)

    def test_2_nobody_passes_and_one_waits(self):
        for other in ('', 'ic', 'unread', 'wrong', 9000):
            for waits in ('reading', 'ic ours'):
                with self.subTest(other=other, waits=waits):
                    app = self.household(father=waits, mother=other)
                    self.assertEqual(self.chosen(app), 'father')
                    fact = self.fact(app)
                    self.assertTrue(fact['waiting'])
                    self.assertEqual(fact['status'], 'review')
                    self.assertNotIn(fact['band'], (UNVERIFIABLE, RULE_NOT_MET))
                    self.assertFalse({UNVERIFIED, NOT_MET} & set(self.income_codes(app)))

    def test_2_an_earner_still_read_with_a_fault_of_her_own_is_not_waiting(self):
        """The mother's payslip is still being read and her birth certificate is missing: red whatever it says."""
        app = self.household(father=9000, mother='reading', certificate=False)
        self.assertFollows(app, 'mother', UNVERIFIABLE, [UNVERIFIED])

    def test_3_a_fault_that_can_be_fixed_comes_before_over_the_line(self):
        for fixable in ('unread', 'wrong'):
            with self.subTest(fixable=fixable):
                app = self.household(father=9000, mother=fixable)
                fact = self.assertFollows(app, 'mother', UNVERIFIABLE, [UNVERIFIED])
                self.assertNotIn('income_above_b40_line', self.codes(fact))

    def test_3_an_income_paper_comes_before_an_ic_or_a_guardianship_letter_alone(self):
        """Lead ruling 2026-12-12: nobody passes, so the card follows an earner who sent an income paper."""
        for proof in ('unread', 'wrong'):
            for with_proof, ic_only in (('mother', 'father'), ('father', 'mother')):
                with self.subTest(proof=proof, with_proof=with_proof):
                    self.assertFollows(self.household(**{ic_only: 'ic', with_proof: proof}), with_proof,
                                       UNVERIFIABLE, [UNVERIFIED])
        for state in ('', 'ic'):                      # '' = the guardianship letter only (``household`` sends it)
            with self.subTest(guardian=state):
                app = self.household(guardian=state, mother='unread', earner='guardian')
                self.assertFollows(app, 'mother', UNVERIFIABLE, [UNVERIFIED])
        self.assertFollows(self.household(father=9000, mother='ic'), 'father', RULE_NOT_MET, [NOT_MET])

    def test_3_the_only_earner_with_papers_over_the_line_is_rule_not_met(self):
        for order in (('father', 'mother'), ('mother', 'father')):
            with self.subTest(over=order[0]):
                app = self.household(**{order[0]: 9000, order[1]: ''})
                fact = self.assertFollows(app, order[0], RULE_NOT_MET, [NOT_MET])
                self.assertEqual(fact['unresolved'][0]['params']['amount'], 2250.0)

    def test_3_the_line_names_one_earners_amount_never_the_sum(self):
        app = self.household(father=9000, mother=7000)
        fact = self.assertFollows(app, self.chosen(app), RULE_NOT_MET, [NOT_MET])
        self.assertIn(fact['unresolved'][0]['params']['amount'], (2250.0, 1750.0))

    def test_3_an_earner_with_no_papers_is_never_chosen_over_one_with_papers(self):
        """Also when the empty earner would cost fewer points; the birth certificate is the student's paper."""
        for state in ('ic', 'unread', 'wrong', 9000):
            for empty, sent in (('mother', 'father'), ('father', 'mother')):
                with self.subTest(sent=sent, state=state):
                    self.assertEqual(self.chosen(self.household(**{empty: '', sent: state})), sent)

    def test_4_nobody_sent_anything_is_red_as_before(self):
        app = self.household(father='', mother='', certificate=False)
        fact = self.assertFollows(app, 'father', UNVERIFIABLE, [UNVERIFIED])
        self.assertEqual(fact['unresolved'], [{'code': 'earner_ic_missing', 'params': {'members': ['father']}}])
        after = self.fact(self.household(father='', mother='', certificate=False, submitted=True))
        self.assertEqual(self.codes(after), ['earner_ic_missing', 'birth_cert_missing'])     # the household form
        # the earner the student named is the one asked for
        self.assertEqual(self.chosen(self.household(father='', mother='', earner='mother')), 'mother')

    def test_5_a_typed_amount_over_the_line_counts_for_its_own_earner_only(self):
        typed = {'father': 9000}
        self.assertFollows(self.household(father='', mother=1000, typed=typed), 'mother', CERTAIN)
        self.assertFollows(self.household(father='', mother='unread', typed=typed), 'mother', UNVERIFIABLE, [UNVERIFIED])
        self.assertFollows(self.household(father='', mother='', typed=typed), 'father', RULE_NOT_MET, [NOT_MET])
        # two typed amounts, each under the line, are not added up
        self.assertFollows(self.household(father='', mother='', typed={'father': 4000, 'mother': 4000}),
                           'father', UNVERIFIABLE, [UNVERIFIED])


class MoreEarnersTests(OneEarnerBase):
    def test_three_earners(self):
        for good in ('father', 'mother', 'brother'):
            states = {'father': 'unread', 'mother': 9000, 'brother': ''}
            with self.subTest(good=good):
                self.assertFollows(self.household(**dict(states, **{good: 1000})), good, CERTAIN)
        self.assertFollows(self.household(father='unread', mother=9000, brother=''), 'father', UNVERIFIABLE, [UNVERIFIED])

    def test_a_sibling_counts_also_when_a_parent_is_over_the_limit(self):
        """Owner, 2026-12-13: "One good earner is enough. That is the principle." The student could take the
        parent's payslip out, so holding it against the household stopped only the honest one."""
        for sibling in ('brother', 'sister'):
            for parent in ('father', 'mother', 'guardian'):
                with self.subTest(parent=parent, sibling=sibling):
                    self.assertFollows(self.household(**{parent: 9000, sibling: 1000}), sibling, CERTAIN)
                    self.assertFollows(self.household(**{parent: 9000, sibling: 'unread'}), sibling, UNVERIFIABLE,
                                       [UNVERIFIED])
            self.assertFollows(self.household(father='unread', mother=9000, **{sibling: 1000}), sibling, CERTAIN)
        self.assertFollows(self.household(father=9000, brother=9000), 'father', RULE_NOT_MET,
                           ['income_rule_not_met'])

    def test_a_guardianship_letter_about_other_people_proves_nothing(self):
        """The guardian's own papers are good, but the letter names another ward, or another guardian."""
        for other in ({'ward_name': OTHER[0]}, {'guardian_name': OTHER[0], 'guardian_nric': OTHER[1]}):
            with self.subTest(other=other):
                app = self.household(guardian=1000)
                letter = app.documents.get(doc_type='guardianship_letter')
                letter.vision_fields['fields'].update(other)
                letter.save()
                self.assertFollows(type(app).objects.get(pk=app.pk), 'guardian', UNVERIFIABLE, [UNVERIFIED])

    def test_after_submit_every_earner_still_counts(self):
        app = self.household(submitted=True, father=9000, brother=1000)
        self.assertEqual(self.fact(app)['band'], RULE_NOT_MET)

    def test_the_earners_taken_from_the_family_section(self):
        """The same rule when the earners are not stored but come from the occupations the student gave."""
        app = self.household(father=6500, mother=1000)
        app.father_occupation = app.mother_occupation = 'factory_worker'
        app.income_working_members = []
        app.save()
        app = type(app).objects.get(pk=app.pk)
        self.assertEqual({r['earner'] for r in income_card_input(app)}, {'father', 'mother'})
        self.assertFollows(app, 'mother', CERTAIN)

    def test_one_wrong_card_beside_good_papers_stays_amber(self):
        """Earlier ruling stays: a read card with the marker out of place is amber 2, so she still passes."""
        app = self.household(father=9000, mother=1000)
        app.documents.filter(doc_type='parent_ic', household_member='mother').update(
            vision_name=OTHER[0], vision_nric=OTHER[1])
        self.assertFollows(type(app).objects.get(pk=app.pk), 'mother', PROBABLE)

    def test_a_guardian_earner(self):
        app = self.household(father=9000, guardian=1000)
        self.assertEqual(self.chosen(app), 'guardian')
        self.assertNotIn(self.fact(app)['band'], (UNVERIFIABLE, RULE_NOT_MET))
        self.assertEqual(self.income_codes(app), [])


class StrAndEarnersTests(OneEarnerBase):
    def with_str(self, status, **states):
        app = self.household(**states)
        self.str_(app, 'father', *WHO['father'], status=status)
        return type(app).objects.get(pk=app.pk)

    def test_a_complete_str_takes_over(self):
        """Ruling q2a stays: whatever the earners' payslips say."""
        for mother in ('', 'unread', 'reading', 9000, 1000):
            with self.subTest(mother=mother):
                app = self.with_str('Lulus', father=9000, mother=mother)
                self.assertCard(app, CERTAIN)
                self.assertEqual(income_route(income_card_input(app))['kind'], 'str')
                self.assertEqual(self.income_codes(app), [])

    def reading_str(self, **states):
        app = self.household(**states)
        self.doc(app, 'str', 'father', vision_run_at=None)
        return type(app).objects.get(pk=app.pk)

    def test_a_str_still_being_read_does_not_take_over_a_settled_earner(self):
        """Lead ruling 2026-12-12: an unread STR is not a complete STR. Also when she passes at Probable only."""
        for mother, band in ((1000, CERTAIN), ('letter', PROBABLE)):
            with self.subTest(mother=mother):
                fact = self.assertFollows(self.reading_str(father='ic', mother=mother), 'mother', band)
                self.assertFalse(fact['waiting'])

    def test_a_str_still_being_read_waits_when_no_earner_passes(self):
        for mother in ('', 'unread', 'reading', 9000):
            with self.subTest(mother=mother):
                app = self.reading_str(father='ic', mother=mother)
                self.assertTrue(self.fact(app)['waiting'])
                self.assertEqual(self.income_codes(app), [])

    def test_a_red_str_gives_way_to_one_good_earner(self):
        self.assertFollows(self.with_str('Ditolak', father=9000, mother=1000), 'mother', CERTAIN)

    def test_a_red_str_and_the_only_earner_over_the_line_is_rule_not_met(self):
        self.assertFollows(self.with_str('Ditolak', father=9000, mother=''), 'father', RULE_NOT_MET, [NOT_MET])


class AStrangersPapersTests(OneEarnerBase):
    """Key document, Relationship table, father with a birth certificate: "Father name and IC No vs the father's
    IC". The certificate's father was compared only with the father's name inside the student's name, so a
    stranger's IC with the stranger's own payslip was Certain in the father's slot."""

    def relationship(self, app):
        return [r[1] for route in income_card_input(app) for e in route['entries'] if e.get('doc') == 'birth_certificate'
                for r in e['rows'] if r[0] == 'relationship']

    def test_a_strangers_ic_and_payslip_never_pass_in_either_slot_or_role(self):
        for submitted in (False, True):
            for member in ('father', 'mother'):
                with self.subTest(member=member, submitted=submitted):
                    app = self.household(submitted=submitted, earner=member, **{member: 'wrong'})
                    self.assertCard(app, UNVERIFIABLE)

    def test_the_real_father_is_still_certain(self):
        for submitted in (False, True):
            with self.subTest(submitted=submitted):
                app = self.household(submitted=submitted, father=1000)
                self.assertCard(app, CERTAIN, 0)

    def test_a_father_whose_name_is_not_in_the_students_name_is_proved_by_the_certificate(self):
        """The certificate and his IC agree, so it is green; it used to be "not compared", Probable at best."""
        app = self.household(father='')
        app.profile.name = 'TAN MEI LING'
        app.profile.save()
        app.documents.filter(doc_type='birth_certificate').update(vision_fields={
            'fields': {'bc_child_name': 'TAN MEI LING', 'bc_child_nric': '030303-14-0211',
                       'bc_father_name': 'TAN AH KOW', 'bc_father_nric': '000101-14-1111'},
            'student_verdict': 'ok', 'warnings': [], 'error': ''})
        self.ic(app, 'father', 'TAN AH KOW', '000101-14-1111')
        self.slip(app, 'father', 'TAN AH KOW', '000101-14-1111', gross='RM1,000')
        app = type(app).objects.get(pk=app.pk)
        self.assertEqual(self.relationship(app), ['verified'])
        self.assertCard(app, CERTAIN, 0)


class OnlyTheChosenEarnerIsNamedTests(OneEarnerBase):
    def test_reasons_notes_codes_and_slots(self):
        states = ('', 'ic', 'unread', 'wrong', 'reading', 'letter', 9000)
        for route in ('salary', 'str'):
            for father in states:
                for mother in states:
                    with self.subTest(route=route, father=father, mother=mother):
                        app = self.household(father=father, mother=mother, route=route)
                        chosen = self.chosen(app)
                        told = self.told(app)
                        if route == 'str':
                            told -= {'father'} if chosen == 'mother' and self.owes_the_str(app) else set()
                        self.assertLessEqual(told, {chosen})

    def owes_the_str(self, app):
        """Her own STR answer is a gap of its own, not another earner's (``income_slots``)."""
        return ('str', None) in income_slots(app)[2]

    def test_the_mothers_certificate_is_not_asked_when_the_card_follows_the_father(self):
        for father in ('unread', 'wrong'):
            for route in ('salary', 'str'):
                with self.subTest(father=father, route=route):
                    app = self.household(father=father, mother='', certificate=False, route=route)
                    self.assertEqual(self.chosen(app), 'father')
                    self.assertNotIn('birth_cert_missing', self.codes(self.fact(app)))

    def test_the_other_earners_ic_chips_stay_on_the_document(self):
        """The chips on a document say what that document shows; the card just does not count them."""
        from apps.scholarship.card_chips_income import _officer_serializer
        app = self.household(father='letter', mother=1000)
        ic = app.documents.get(doc_type='parent_ic', household_member='father')
        done = self.household(father='letter', mother=1000, submitted=True)
        same = done.documents.get(doc_type='parent_ic', household_member='father')
        self.assertEqual(served_income_chips(ic, _officer_serializer()), served_income_chips(same, _officer_serializer()))


class TheMomentOfSubmitTests(OneEarnerBase):
    def test_submit_flips_one_form_to_the_other(self):
        for father, mother in ((6500, 1000), (4000, 4000)):
            with self.subTest(father=father, mother=mother):
                app = self.household(father=father, mother=mother)
                self.assertCard(app, CERTAIN)
                self.assertEqual([r.get('earner') for r in income_card_input(app)], ['father', 'mother'])
                app.profile_completed_at = timezone.now()
                app.save()
                app = type(app).objects.get(pk=app.pk)
                routes = income_card_input(app)
                self.assertEqual([r.get('earner') for r in routes], [None])
                self.assertEqual(routes[0]['entries'][-1]['counted'], [float(father), float(mother)])
                fact = self.assertCard(app, RULE_NOT_MET)
                self.assertEqual(fact['unresolved'][0]['params']['amount'], (father + mother) / 4)
                self.assertEqual(self.income_codes(app), [])              # nothing new blocks after submit

    def test_after_submit_every_earner_is_still_asked_about(self):
        app = self.household(father=1000, mother='', submitted=True)
        self.assertCard(app, UNVERIFIABLE)
        note = next(n for n in card_notes(app, with_income=True) if n['card'] == 'income')
        self.assertIn('mother', {x.get('member') for x in note['found']})


class TheTapDoesNotScoreTests(OneEarnerBase):
    """Owner's standing rule: the uploaded documents decide the income route, a tap never does. The mother's
    certificate row is read against the paper being scored (key document, Relationship table, mother with a
    birth certificate: "Mother name and IC No vs the mother's IC"), not the tapped route's document."""

    def mothers_card(self, route, submitted, papers):
        """The mother is the one earner; her slot holds another woman's IC, beside ``papers`` of hers."""
        app = self.household(submitted=submitted, earner='mother', route=route, mother='')
        self.ic(app, 'mother', 'KAMALA A/P RAJAN', '000101-10-7778')
        name, nric = WHO['mother']
        if 'slip' in papers:
            self.slip(app, 'mother', name, nric, gross='RM1,000')
        if 'letter' in papers:
            self.doc(app, 'income_support_doc', 'mother', {'name': name, 'nric': nric, 'amount': 'RM900',
                                                           **APPROVED_INFORMAL_FIELDS})
        if 'str' in papers:
            self.str_(app, 'mother', name, nric, status='Lulus')
        app = type(app).objects.get(pk=app.pk)
        score = income_card_score(income_card_input(app))
        return score['band'], score['points'], self.income_codes(app)

    def test_both_taps_give_the_mother_one_band_one_score_and_one_gate(self):
        for submitted in (False, True):
            for papers in (('slip',), ('letter',), ('str',), ('slip', 'str'), ('letter', 'str'), ('slip', 'letter')):
                with self.subTest(papers=papers, submitted=submitted):
                    self.assertEqual(self.mothers_card('salary', submitted, papers),
                                     self.mothers_card('str', submitted, papers))

    def test_her_own_payslip_and_the_certificate_are_probable_on_both_taps(self):
        """The lead's example: it was Probable on the salary tap and Can't verify on the STR tap."""
        for route in ('salary', 'str'):
            with self.subTest(route=route):
                band, points, _codes = self.mothers_card(route, True, ('slip',))
                self.assertEqual((band, points), (PROBABLE, 2))
