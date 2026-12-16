"""OCR-15 part B (owner option A, 29 Nov 2026): the parentage marker must sit in the father's place.

The student's marker (their father's name, after the joiner on their own card) must be the card's
OWN name (before the joiner) on the father's card, and the card's father's name (after it) on a
brother's or sister's card. Marker on the card but in the wrong place, while today says match ->
'pending' (a reviewer looks; no student ticket, no reason shown). Part B never adds a green and
never moves anything but match. Every name here is made up.
"""
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.courses.models import StudentProfile
from apps.scholarship import income_engine
from apps.scholarship.income_engine import relationships as rel
from apps.scholarship.models import ApplicantDocument, ScholarshipCohort
from apps.scholarship.tests.factories import make_application
from apps.scholarship.vision import relationship_name_match


def _today(student, card):
    """The father rule before part B, replicated: marker anywhere on the card -> match."""
    father = rel.father_name_from_ic(student)
    if not father:
        return 'unknown'
    if not (card or '').strip():
        return 'unknown' if rel._newly_derived(student) else 'pending'
    if relationship_name_match(father, card) != 'mismatch':
        return 'match'
    return 'unknown' if rel._newly_derived(student) else 'mismatch'


class TestMarkerPlace(SimpleTestCase):
    def test_convert_child_goes_to_pending(self):
        # The owner's accepted cost: the father's own name is not the child's marker.
        student, card = 'SITI BINTI ABDULLAH', 'JOHN BIN ABDULLAH'
        self.assertEqual(_today(student, card), 'match')
        self.assertTrue(rel.marker_out_of_place('father', student, card))
        self.assertEqual(rel.father_relationship(student, card), 'pending')
        self.assertEqual(rel.member_relationship_status('father', student, card), 'pending')

    def test_brother_card_in_the_father_slot_goes_to_pending(self):
        student, card = 'DEVAN A/L ARUMUGAM', 'LEVAN A/L ARUMUGAM'
        self.assertEqual(_today(student, card), 'match')
        self.assertEqual(rel.member_relationship_status('father', student, card), 'pending')

    def test_real_father_card_stays_green(self):
        for student, card in (('DEVAN A/L ARUMUGAM', 'ARUMUGAM A/L MUTHUKANNU'),
                              ('NURUL BINTI HASSANUDIN', 'HASSANUDIN BIN OSMANALI'),
                              ('PRIYA A/P ARUMUGAM', 'ARUMUGAM S/O MUTHUKANNU')):
            with self.subTest(card=card):
                self.assertFalse(rel.marker_out_of_place('father', student, card))
                self.assertEqual(rel.member_relationship_status('father', student, card), 'match')

    def test_sibling_slots_expect_the_marker_after_the_joiner(self):
        student = 'DEVAN A/L ARUMUGAM'
        for member in ('brother', 'sister'):
            with self.subTest(member=member):
                self.assertEqual(rel.member_relationship_status(
                    member, student, 'LEVAN A/L ARUMUGAM'), 'match')
                self.assertEqual(rel.member_relationship_status(
                    member, student, 'ARUMUGAM A/L MUTHUKANNU'), 'pending')

    def test_cannot_work_out_the_place_stays_as_today(self):
        student = 'DEVAN A/L ARUMUGAM'
        for card in ('ARUMUGAM MUTHUKANNU',          # no joiner
                     'MUTHUKANNU ARUMUGAM',          # no joiner, marker last
                     'LEVAN ANAK ARUMUGAM',          # a joiner outside the owner's list
                     'ARUMUGAM A/L',                 # nothing after the joiner
                     '',                              # blank card
                     'RAJENDRAN A/L KANNAPPAN'):      # today's no-match
            with self.subTest(card=card):
                self.assertFalse(rel.marker_out_of_place('father', student, card))
                self.assertEqual(rel.father_relationship(student, card), _today(student, card))

    def test_todays_no_match_is_unchanged(self):
        student, card = 'DEVAN A/L ARUMUGAM', 'RAJENDRAN A/L KANNAPPAN'
        self.assertEqual(rel.member_relationship_status('father', student, card), 'mismatch')

    def test_newly_derived_marker_is_never_moved(self):
        # TD-408's promise: a marker only a bare ANAK / BT gives never yields a new pending.
        for student in ('JAMES ANAK ARUMUGAM', 'AISYAH BT HASSANUDIN'):
            for card in ('LEVAN A/L ARUMUGAM', 'OSMAN BIN HASSANUDIN'):
                with self.subTest(student=student, card=card):
                    self.assertFalse(rel.marker_out_of_place('father', student, card))
                    self.assertEqual(rel.father_relationship(student, card), _today(student, card))

    def test_only_moves_match_to_pending(self):
        cases = [('SITI BINTI ABDULLAH', c) for c in ('JOHN BIN ABDULLAH', 'ABDULLAH BIN OSMANALI',
                                                     'ABDULLAH', '', 'YUSOF BIN KARIMAN')]
        cases += [('DEVAN A/L ARUMUGAM', c) for c in ('LEVAN A/L ARUMUGAM', 'RAJENDRAN A/L SAMY')]
        for student, card in cases:
            for member in ('father', 'brother', 'sister'):
                with self.subTest(student=student, card=card, member=member):
                    was = _today(student, card)
                    now = rel.father_relationship(student, card, member)
                    self.assertTrue(now == was or (was, now) == ('match', 'pending'))

    def test_other_members_are_never_position_checked(self):
        for member in ('mother', 'guardian', ''):
            self.assertFalse(rel.marker_out_of_place(member, 'SITI BINTI ABDULLAH', 'JOHN BIN ABDULLAH'))


class TestPendingReachesNoStudent(TestCase):
    """The DB path: a brother's card in the father's slot is pending, so no red, no ticket, no coach
    line, and the student payload carries exactly the keys (and chips) a green card does."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code='pb', name='B40', year=2026)

    def _app(self, suffix, card_name):
        p = StudentProfile.objects.create(
            supabase_user_id=f'pb-{suffix}', name='DEVAN A/L ARUMUGAM', nric='030303-05-0505',
            household_income=1500, household_size=5)
        app = make_application('shortlisted', cohort=self.cohort, student=p,
                               income_route='salary', income_working_members=['father'])
        ic = ApplicantDocument.objects.create(
            application=app, doc_type='parent_ic', household_member='father',
            storage_path=f'x/pic/{suffix}', vision_run_at=timezone.now(), vision_name=card_name)
        ApplicantDocument.objects.create(
            application=app, doc_type='salary_slip', household_member='father',
            storage_path=f'x/slip/{suffix}', vision_run_at=timezone.now(), vision_name=card_name)
        return app, ic

    def test_pending_gives_no_ticket_and_no_reason(self):
        from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
        from apps.scholarship.services.income_gate import income_card_blockers
        from apps.scholarship.verdict_engine import build_verdict
        green_app, green_ic = self._app('g', 'ARUMUGAM A/L MUTHUKANNU')
        app, ic = self._app('p', 'LEVAN A/L ARUMUGAM')

        self.assertEqual(income_engine.student_income_ic_check(green_ic)['name_status'], 'match')
        self.assertEqual(income_engine.student_income_ic_check(ic)['name_status'], 'pending')
        # The Income card holds both alike (same codes, here none) and a brother's card in the slot changes no chip.
        self.assertEqual(income_card_blockers(app), income_card_blockers(green_app))
        self.assertNotEqual(income_engine.income_cluster_advice(app, 'father'),
                            'income_relationship_mismatch')
        # Review fix: the student-side gate reads the cluster exactly as before part B (a match).
        self.assertTrue(income_engine.member_cluster_complete(app, 'father'))
        self.assertEqual(income_engine.member_cluster_complete(app, 'father'),
                         income_engine.member_cluster_complete(green_app, 'father'))
        codes = [i['code'] for f in build_verdict(app) for k in ('evidence', 'unresolved')
                 for i in f.get(k) or []]
        self.assertNotIn('father_patronymic_mismatch', codes)
        self.assertNotIn('relationship_confirmed', codes)     # never green: the reviewer still looks
        self.assertIn('father_marker_out_of_place', codes)

        data, green = (ApplicantDocumentSerializer(d).data for d in (ic, green_ic))
        self.assertEqual(set(data), set(green))
        self.assertEqual(set(data['income_ic_check']), set(green['income_ic_check']))
        self.assertEqual(data['chips'], green['chips'])


#: The real father's card (the marker is his own name) and a brother's card in the father's slot.
_FATHER_CARD, _BROTHER_CARD = 'ARUMUGAM A/L MUTHUKANNU', 'LEVAN A/L ARUMUGAM'


class _ReviewFixtures:
    """The two households of the OCR-15 part B review, each built twice: with the real father's
    card ('today': part B leaves it green) and with a brother's card in the father's slot."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code=f'pbr-{cls.__name__}', name='B40', year=2026)

    def _household(self, suffix, card_name, route, members=(), earner=''):
        p = StudentProfile.objects.create(
            supabase_user_id=f'pbr-{suffix}', name='DEVAN A/L ARUMUGAM', nric='030303-05-0505',
            household_income=1500, household_size=5)
        app = make_application('shortlisted', cohort=self.cohort, student=p, income_route=route,
                               income_working_members=list(members), income_earner=earner)
        for dt in ('parent_ic', 'salary_slip'):
            ApplicantDocument.objects.create(
                application=app, doc_type=dt, household_member='father',
                storage_path=f'x/{dt}/{suffix}', vision_run_at=timezone.now(), vision_name=card_name)
        return app

    def _fill(self, app, gross='RM1,500'):
        """The same household with the papers fully read (the card points score every chip: key document
        v1.3, lines 424-447): an IC number on the father's card, and a payslip with his name, his number,
        this month and an amount."""
        today = timezone.localdate()
        ApplicantDocument.objects.filter(application=app, doc_type='parent_ic').update(
            vision_nric='000101-14-5003')
        for slip in ApplicantDocument.objects.filter(application=app, doc_type='salary_slip'):
            slip.vision_fields = {'fields': {'name': slip.vision_name, 'nric': '000101-14-5003',
                                             'period': today.strftime('%m/%Y'), 'gross_income': gross},
                                  'student_verdict': 'ok', 'warnings': [], 'error': ''}
            slip.save(update_fields=['vision_fields'])
        return app

    def _scenario_1(self, suffix, card):
        # STR route, no STR letter, the father's card + a matching payslip.
        return self._household(suffix, card, 'str', earner='father')

    def _scenario_2(self, suffix, card):
        # Salary route, father AND mother ticked; the father documented, the mother's papers missing.
        return self._household(suffix, card, 'salary', members=('father', 'mother'))

    def _student_side(self, app):
        """Every student-side answer the review named: the gate, the clusters,
        the tickets the verdict would raise. (The route switch is compared apart: it writes.) An item that
        only explains the officer's card (``CARD_ONLY``) is no ticket: ``sync_resolution_items`` never asks it."""
        from apps.scholarship.income_open_reason import CARD_ONLY
        from apps.scholarship.resolution import _ticketable_unresolved
        from apps.scholarship.services.income_gate import income_card_blockers
        return {
            'gate': income_card_blockers(app),
            'salary_satisfied': income_engine.salary_income_satisfied(app),
            'salary_satisfied_str_must_match': income_engine.salary_income_satisfied(
                app, str_must_match=True),
            # TD-1042: was `income_established` (salary_satisfied above, OR the STR half below); deleted.
            'household_str': income_engine.household_str_status(app),
            'father_cluster': income_engine.member_cluster_complete(app, 'father'),
            'tickets': sorted(c for c, i in _ticketable_unresolved(app).items() if not i.get(CARD_ONLY)),
            'advice': [income_engine.income_cluster_advice(app, m) for m in ('father', 'mother')],
        }


class TestReviewFixGatesAsToday(_ReviewFixtures, TestCase):
    """OCR-15 part B review (two must-fix findings, one cause): a 'pending' read off a marker that
    is only out of place must leave every STUDENT-side answer exactly as today, while the
    REVIEWER's verdict keeps the pending (no relationship_confirmed, so never green) and names it."""

    def _income(self, app):
        from apps.scholarship.verdict_engine import build_verdict
        return next(f for f in build_verdict(app) if f['fact'] == 'income')

    def _route_switch(self, app):
        from apps.scholarship.services.assignment import reconcile_income_route
        route = reconcile_income_route(app)
        app.refresh_from_db()
        return route, app.income_route, list(app.income_working_members or [])

    @staticmethod
    def _established(side):
        """What the deleted `income_established` answered (TD-1042), off its two live halves."""
        return side['salary_satisfied'] or side['household_str'][0] is not None

    def _assert_reviewer_side(self, today, now, band):
        self.assertEqual((today['status'], now['status']), (band, band))
        self.assertIn('relationship_confirmed', [i['code'] for i in today['evidence']])
        self.assertNotIn('relationship_confirmed', [i['code'] for i in now['evidence']])
        # The same asks in the same order (unresolved[0] still leads), the note LAST, once.
        self.assertEqual(now['unresolved'][:-1], today['unresolved'])
        self.assertEqual(now['unresolved'][-1],
                         {'code': 'father_marker_out_of_place', 'params': {'members': ['father']}})

    def test_scenario_1_str_route_no_str_letter_gates_as_today(self):
        today, now = self._scenario_1('1t', _FATHER_CARD), self._scenario_1('1n', _BROTHER_CARD)
        self.assertEqual(self._student_side(now), self._student_side(today))
        self.assertEqual(self._student_side(now)['gate'], [])
        self.assertTrue(self._established(self._student_side(now)))
        self.assertEqual(self._route_switch(now), self._route_switch(today))
        self.assertEqual(self._route_switch(now), ('salary', 'salary', ['father']))

    def test_scenario_1_band_where_the_gift_tests_no_income(self):
        today = self._income(self._fill(self._scenario_1('1ct', _FATHER_CARD)))
        now = self._income(self._fill(self._scenario_1('1cn', _BROTHER_CARD)))
        # The papers are complete and cost 0 points. This gift has no income line, so Within limit is not
        # compared, which holds the card at Probable (card_points_income, "Never a false Certain", lead ruling
        # P2f2; key document v1.3, lines 119-124: 4-5 points = Unsure, and there are none). Was Unsure.
        self._assert_reviewer_side(today, now, 'review')

    def test_scenario_1_today_green_becomes_amber_never_green(self):
        from unittest import mock
        # A means-tested gift with the household under the line: today's card is green.
        with mock.patch('apps.scholarship.income_engine.income_test_configured', return_value=True), \
                mock.patch('apps.scholarship.income_engine.income_headroom',
                           return_value=('probable', {'per_capita': 300, 'per_capita_ceiling': 1000})), \
                mock.patch('apps.scholarship.criteria_read.income_ceilings',
                           return_value=(None, 1000, 'any')):
            today = self._income(self._fill(self._scenario_1('1bt', _FATHER_CARD)))
            now = self._income(self._fill(self._scenario_1('1bn', _BROTHER_CARD)))
        self.assertEqual(today['status'], 'verified')
        # Key document line 86 ("amber there is a gap, or the system is not sure of its read"): the card WAS read,
        # so its Relationship chip is amber = 2 points = Probable (was Waiting; lead ruling 2026-12-12).
        self.assertEqual(now['status'], 'review')
        self.assertEqual([i['code'] for i in now['unresolved']],
                         ['income_unverified_needs_interview', 'father_marker_out_of_place'])
        self.assertNotIn('relationship_confirmed', [i['code'] for i in now['evidence']])

    def test_a_card_out_of_place_costs_two_points_and_an_unread_one_waits(self):
        from apps.scholarship.card_chips_income import income_card_input
        from apps.scholarship.card_points_income import income_card_score
        for n, (label, change, link, waiting) in enumerate((
                ('read', {}, ('partial', 'uncertain'), False),
                ('our service failed', {'vision_error': '503 Service Unavailable'}, ('unknown', 'pending'), True),
                ('never read', {'vision_run_at': None}, ('unknown', 'pending'), True))):
            with self.subTest(label):
                app = self._fill(self._scenario_1(f'1w{n}', _BROTHER_CARD))
                ApplicantDocument.objects.filter(application=app, doc_type='parent_ic').update(
                    **{'vision_run_at': timezone.now(), **change})
                app = type(app).objects.get(pk=app.pk)
                routes = income_card_input(app)
                rows = [r for route in routes for e in route['entries'] if e.get('rows')
                        for r in e['rows'] if r[0] == 'relationship']
                self.assertEqual([r[1:3] for r in rows], [link])
                score = income_card_score(routes)
                self.assertEqual(bool(score['waiting']), waiting, score)
                self.assertEqual(score['points'], 0 if waiting else 2, score)

    def test_scenario_2_two_members_gates_as_today(self):
        today, now = self._scenario_2('2t', _FATHER_CARD), self._scenario_2('2n', _BROTHER_CARD)
        self.assertEqual(self._student_side(now), self._student_side(today))
        self.assertEqual(self._student_side(now)['gate'], [])
        self.assertTrue(self._established(self._student_side(now)))
        self.assertEqual(self._route_switch(now), self._route_switch(today))
        self.assertEqual(self._route_switch(now)[:2], ('salary', 'salary'))

    def test_scenario_2_band_as_today_and_the_note_is_last(self):
        # After submit the mother's missing papers are counted too: red.
        today, now = self._scenario_2('2bt', _FATHER_CARD), self._scenario_2('2bn', _BROTHER_CARD)
        for app in (today, now):
            app.profile_completed_at = timezone.now()
            app.save()
        self._assert_reviewer_side(self._income(today), self._income(now), 'gap')

    def test_scenario_2_before_submit_the_mothers_missing_papers_do_not_count(self):
        """Owner ruling 2026-12-12: the card follows the father alone, so it stands where his papers put it."""
        today = self._income(self._fill(self._scenario_2('2ot', _FATHER_CARD)))
        now = self._income(self._fill(self._scenario_2('2on', _BROTHER_CARD)))
        self.assertEqual((today['status'], now['status']), ('review', 'review'))
        self.assertEqual([i['code'] for i in now['unresolved']], ['father_marker_out_of_place'])
        for fact in (today, now):
            self.assertNotIn('mother', str(fact['unresolved']))

    def test_the_note_is_never_a_student_ticket(self):
        from apps.scholarship.resolution import CODE_TO_TICKET
        self.assertNotIn('father_marker_out_of_place', CODE_TO_TICKET)

    def test_student_payload_carries_no_new_key_or_reason(self):
        from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
        for build in (self._scenario_1, self._scenario_2):
            green_app = build(f'{build.__name__}g', _FATHER_CARD)
            app = build(f'{build.__name__}p', _BROTHER_CARD)
            for dt in ('parent_ic', 'salary_slip'):
                with self.subTest(scenario=build.__name__, doc=dt):
                    doc = ApplicantDocument.objects.get(application=app, doc_type=dt)
                    green = ApplicantDocument.objects.get(application=green_app, doc_type=dt)
                    data, gdata = (ApplicantDocumentSerializer(d).data for d in (doc, green))
                    self.assertEqual(set(data), set(gdata))
                    self.assertEqual(data['chips'], gdata['chips'])
                    if gdata.get('income_ic_check') is not None:
                        self.assertEqual(set(data['income_ic_check']), set(gdata['income_ic_check']))
                    self.assertNotIn('father_marker_out_of_place', str(data))


class TestPendingReachesNoStudentTwoMembersAndStr(_ReviewFixtures, TestCase):
    """`TestPendingReachesNoStudent`, extended to two members (scenario 2) and the STR route
    (scenario 1): the card reads pending, yet no red, no ticket and the same coach advice as the
    real father's card."""

    def test_no_red_no_ticket_no_coach_line(self):
        for build in (self._scenario_1, self._scenario_2):
            with self.subTest(scenario=build.__name__):
                green_app = build(f'{build.__name__}cg', _FATHER_CARD)
                app = build(f'{build.__name__}cp', _BROTHER_CARD)
                ic = ApplicantDocument.objects.get(application=app, doc_type='parent_ic')
                self.assertEqual(income_engine.student_income_ic_check(ic)['name_status'], 'pending')
                side = self._student_side(app)
                self.assertEqual(side, self._student_side(green_app))
                self.assertEqual(side['gate'], [])      # the Income card holds neither household
                self.assertNotIn('father_patronymic_mismatch', side['tickets'])
                self.assertNotIn('income_relationship_mismatch', side['advice'])


#: Review fix 2. The convert child: the father's own name is ABDULLAH only on a convert's card that
#: carries it AFTER the joiner (JOHN BIN ABDULLAH); ABDULLAH BIN OSMANALI is the control.
_CONVERT_STUDENT, _CONVERT_CARD, _CONVERT_CONTROL = (
    'SITI BINTI ABDULLAH', 'JOHN BIN ABDULLAH', 'ABDULLAH BIN OSMANALI')


class TestReviewFix2StrPrecedenceStillSettles(_ReviewFixtures, TestCase):
    """Review fix 2, must-fix: a current Lulus STR in the card's name and number settles income
    BEFORE the route split. When the only doubt is a marker out of place it must still settle (no
    salary-route asks for the mother's papers), at the STR route's band for an unconfirmed
    relationship: never green, never red, the tickets exactly the control's."""

    def _str_household(self, suffix, student, card, year='2026'):
        from apps.scholarship.tests.factories import matched_str_pair
        p = StudentProfile.objects.create(
            supabase_user_id=f'pbr2-{suffix}', name=student, nric='030303-05-0505',
            household_income=1500, household_size=5)
        app = make_application('shortlisted', cohort=self.cohort, student=p, income_route='salary',
                               income_working_members=['father', 'mother'])
        ApplicantDocument.objects.create(
            application=app, doc_type='salary_slip', household_member='father',
            storage_path=f'x/salary_slip/{suffix}', vision_run_at=timezone.now(), vision_name=card)
        matched_str_pair(app, name=card, nric='000101-14-5003', member='father', year=year)
        return app

    def _income(self, app):
        from apps.scholarship.verdict_engine import build_verdict
        return next(f for f in build_verdict(app) if f['fact'] == 'income')

    def _pair(self, tag, student, card, control, year='2026'):
        today = self._str_household(f'{tag}t', student, control, year)
        now = self._str_household(f'{tag}n', student, card, year)
        return today, now

    def _assert_settles_like_the_control(self, today, now, band_now):
        ti, ni = self._income(today), self._income(now)
        codes = [i['code'] for i in ni['unresolved']]
        self.assertEqual(ni['status'], band_now)
        self.assertNotIn('relationship_confirmed', [i['code'] for i in ni['evidence']])
        self.assertIn('relationship_confirmed', [i['code'] for i in ti['evidence']])
        # The route split never ran: none of the salary route's asks for the mother's papers.
        self.assertNotIn('earner_ic_missing', codes)
        self.assertNotIn('birth_cert_missing', codes)
        self.assertEqual(codes.count('father_marker_out_of_place'), 1)
        self.assertEqual(ni['unresolved'][-1],
                         {'code': 'father_marker_out_of_place', 'params': {'members': ['father']}})
        side_today, side_now = self._student_side(today), self._student_side(now)
        self.assertEqual(side_now, side_today)          # gate, clusters, red, tickets, advice
        self.assertNotIn('birth_cert_missing', side_now['tickets'])
        self.assertNotIn('earner_ic_missing', side_now['tickets'])
        return ti, ni

    def test_convert_child_current_str_is_amber_with_the_controls_tickets(self):
        today, now = self._pair('cv', _CONVERT_STUDENT, _CONVERT_CARD, _CONVERT_CONTROL)
        # Key document v1.3, lines 156 + 661: the father's name link is not confirmed (marker out of place), so the Relationship chip scores 2 = Probable (was Unsure).
        ti, ni = self._assert_settles_like_the_control(today, now, 'review')
        self.assertEqual((ti['status'], ti['unresolved']), ('verified', []))
        self.assertEqual([i['code'] for i in ni['unresolved']],
                         ['income_not_means_tested', 'father_marker_out_of_place'])

    def test_brother_card_current_str_is_amber_with_the_controls_tickets(self):
        today, now = self._pair('bc', 'DEVAN A/L ARUMUGAM', _BROTHER_CARD, _FATHER_CARD)
        # Key document v1.3, lines 156 + 661: the father's name link is not confirmed (marker out of place), so the Relationship chip scores 2 = Probable (was Unsure).
        ti, ni = self._assert_settles_like_the_control(today, now, 'review')
        self.assertEqual((ti['status'], ti['unresolved']), ('verified', []))

    def test_means_tested_gift_names_the_interview_item(self):
        from unittest import mock
        with mock.patch('apps.scholarship.income_engine.income_test_configured', return_value=True):
            today, now = self._pair('mt', _CONVERT_STUDENT, _CONVERT_CARD, _CONVERT_CONTROL)
            # Key document v1.3, lines 156 + 661: the father's name link is not confirmed (marker out of place), so the Relationship chip scores 2 = Probable (was Unsure).
            ti, ni = self._assert_settles_like_the_control(today, now, 'review')
        self.assertEqual(ti['status'], 'verified')
        self.assertEqual([i['code'] for i in ni['unresolved']],
                         ['income_unverified_needs_interview', 'father_marker_out_of_place'])

    def test_the_card_reads_pending_and_the_gate_is_open(self):
        today, now = self._pair('gt', _CONVERT_STUDENT, _CONVERT_CARD, _CONVERT_CONTROL)
        ic = ApplicantDocument.objects.get(application=now, doc_type='parent_ic')
        self.assertEqual(income_engine.student_income_ic_check(ic)['name_status'], 'pending')
        self.assertEqual(self._student_side(now)['gate'], [])


class TestReviewFix2OverTheLineRedIsKept(_ReviewFixtures, TestCase):
    """Review fix 2: a marker-only pending is today's match for the over-B40 test, so the salary
    route's red and profile_engine's extenuating-circumstances emphasis stay."""

    def _over(self, app):
        from unittest import mock
        from apps.scholarship.profile_engine import _income_above_line
        from apps.scholarship.verdict_engine import build_verdict
        with mock.patch('apps.scholarship.income_engine.income_test_configured', return_value=True), \
                mock.patch('apps.scholarship.income_engine.income_headroom',
                           return_value=('over', {'per_capita': 2500, 'per_capita_ceiling': 1000})), \
                mock.patch('apps.scholarship.criteria_read.income_ceilings',
                           return_value=(None, 1000, 'any')):
            income = next(f for f in build_verdict(app) if f['fact'] == 'income')
            return income, _income_above_line(app), self._student_side(app)

    def test_red_and_profile_emphasis_kept(self):
        today, now = (self._over(self._fill(self._household(tag, card, 'salary', members=('father',)), 'RM12,500'))
                      for tag, card in (('ot', _FATHER_CARD), ('on', _BROTHER_CARD)))
        self.assertEqual((today[0]['status'], now[0]['status']), ('gap', 'gap'))
        self.assertEqual([i['code'] for i in today[0]['unresolved']], ['income_above_b40_line'])
        self.assertEqual([i['code'] for i in now[0]['unresolved']],
                         ['income_above_b40_line', 'father_marker_out_of_place'])
        self.assertEqual((today[1], now[1]), (True, True))
        self.assertEqual(now[2], today[2])
        self.assertNotIn('relationship_confirmed', [i['code'] for i in now[0]['evidence']])

    def test_an_unread_relationship_still_skips_the_red(self):
        # Other pending relationships do not change: a blank card (no claim) is not a match today.
        income, above, _side = self._over(self._household('ob', '', 'salary', members=('father',)))
        self.assertNotIn('income_above_b40_line', [i['code'] for i in income['unresolved']])
        self.assertFalse(above)


class TestReviewFix2OneMergedNote(SimpleTestCase):
    """Review fix 2 nit: one fact carries ONE father_marker_out_of_place listing every member,
    even when a raised STR fact already carries the salary reading's note for other members."""

    def test_the_members_merge_in_order_without_repeats(self):
        from apps.scholarship.verdict_engine import _fact, _item
        from apps.scholarship.verdict_income_salary import with_marker_note
        first = _item('father_marker_out_of_place', members=['brother', 'father'])
        fact = _fact('income', 'gap', [], [_item('earner_ic_missing', members=['mother']), first])
        out = with_marker_note(fact, ['father', 'sister', 'sister'])
        notes = [i for i in out['unresolved'] if i['code'] == 'father_marker_out_of_place']
        self.assertEqual(notes, [{'code': 'father_marker_out_of_place',
                                  'params': {'members': ['brother', 'father', 'sister']}}])
        self.assertEqual(out['unresolved'][0]['code'], 'earner_ic_missing')     # the lead is unchanged
        self.assertEqual(first['params']['members'], ['brother', 'father'])     # never mutated
        self.assertEqual(out['status'], 'gap')

    def test_no_members_no_note_and_a_fresh_note_goes_last(self):
        from apps.scholarship.verdict_engine import _fact, _item
        from apps.scholarship.verdict_income_salary import with_marker_note
        fact = _fact('income', 'recommend', [], [_item('income_not_means_tested')])
        self.assertEqual(with_marker_note(fact, [])['unresolved'], [_item('income_not_means_tested')])
        out = with_marker_note(fact, ['father'])
        self.assertEqual(out['unresolved'][-1],
                         {'code': 'father_marker_out_of_place', 'params': {'members': ['father']}})
