"""Request #90 Sprint 3, adversarial review round 1: the faults it found, each with its own test.

Key document halatuju_api/docs/card-points-system.html (STR ownership; "A complete STR takes over, in both
roles"); owner ruling 2026-09-19 (only a parent's or the guardian's STR counts). Synthetic people only.
"""
from datetime import timedelta
from unittest import mock

from django.utils import timezone

from apps.scholarship.card_chips_income import _str_holder, income_card_input
from apps.scholarship.card_points_income import choose_route, income_route
from apps.scholarship.fact_bands import CERTAIN, UNVERIFIABLE
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.services.consent_blockers import IC_SERVICE_DOWN, consent_blocking_slots
from apps.scholarship.services.read_retry import run_service_retries, service_error_documents
from apps.scholarship.tests.test_req90_check1_one_earner import OTHER, WHO, OneEarnerBase
from apps.scholarship.tests.test_req90_p2f2d_income_gate import UNVERIFIED

OUTAGE = 'Vision API error: 503 Service Unavailable'


def fresh(app):
    return type(app).objects.get(pk=app.pk)


class WhoseStrTests(OneEarnerBase):
    def strangers_str(self, slot, tag='father', submitted=False, route='str', **father):
        app = self.household(route=route, submitted=submitted, **father)
        self.str_(app, tag, *OTHER)
        self.ic(app, slot, *OTHER)
        return fresh(app)

    def test_h1_a_strangers_str_never_passes_through_the_brothers_or_sisters_slot(self):
        for submitted in (False, True):
            for slot in ('brother', 'sister'):
                for tag in ('father', slot):
                    for father in ({}, {'father': 'ic'}, {'father': 9000}):
                        with self.subTest(slot=slot, tag=tag, father=father, submitted=submitted):
                            app = self.strangers_str(slot, tag, submitted, **father)
                            fact = self.fact(app)
                            self.assertNotEqual(fact['status'], 'verified')
                            if not submitted:
                                self.assertTrue(self.income_codes(app))

    def test_a_brothers_own_str_is_not_the_familys_and_opens_the_str_slot(self):
        app = self.household(route='str', father='')
        self.str_(app, 'brother', *WHO['brother'])
        self.ic(app, 'brother', *WHO['brother'])
        app = fresh(app)
        self.assertEqual(_str_holder(app, app.documents.get(doc_type='str')), 'brother')
        self.assertCard(app, UNVERIFIABLE)
        self.assertEqual(self.income_codes(app), [UNVERIFIED])
        slots, _missing = consent_blocking_slots(app)
        self.assertIn('str', {s[0] for s in slots})

    def test_m1_the_fathers_own_papers_never_turn_the_mothers_str_red(self):
        """Salary tapped, the father named, the mother's STR with a wrong card in her slot."""
        def case(**father):
            app = self.household(route='salary', earner='father', **father)
            self.str_(app, 'mother', *WHO['mother'])
            self.ic(app, 'mother', *OTHER)
            return fresh(app)
        before, after = case(father=''), case(father=9000)
        for app in (before, after):
            self.assertEqual(_str_holder(app, app.documents.get(doc_type='str')), 'mother')
        self.assertEqual(self.fact(after)['band'], self.fact(before)['band'])
        self.assertEqual(self.income_codes(after), self.income_codes(before))

    def test_the_matching_parent_holds_the_str_whatever_its_tag(self):
        for who in ('father', 'mother'):
            with self.subTest(who=who):
                app = self.household(route='str', earner='father', father='ic', mother='ic')
                self.str_(app, 'father', *WHO[who])
                app = fresh(app)
                self.assertEqual(_str_holder(app, app.documents.get(doc_type='str')), who)
                self.assertCard(app, CERTAIN, 0)

    def test_nobody_matches_so_the_person_named_stays(self):
        app = self.household(route='str', earner='mother', father='ic', mother='ic')
        self.str_(app, 'mother', *OTHER)
        app = fresh(app)
        self.assertEqual(_str_holder(app, app.documents.get(doc_type='str')), 'mother')
        self.assertCard(app, UNVERIFIABLE)


class AWaitingRouteIsNotCompleteTests(OneEarnerBase):
    def test_m2_a_payslip_still_being_read_never_goes_before_a_complete_str(self):
        for submitted in (False, True):
            with self.subTest(submitted=submitted):
                app = self.household(submitted=submitted, father='reading')
                self.str_(app, 'father', *WHO['father'])
                doc = app.documents.get(doc_type='str')
                doc.vision_fields['fields'].pop('year', None)          # not printed: amber, 1 point
                doc.save(update_fields=['vision_fields'])
                app = fresh(app)
                self.assertEqual(income_route(income_card_input(app))['kind'], 'str')
                self.assertFalse(self.fact(app)['waiting'])

    def test_m2_after_submit_a_str_still_being_read_never_hides_a_settled_salary(self):
        app = self.household(submitted=True, father=1000)
        self.doc(app, 'str', 'father', vision_run_at=None)
        app = fresh(app)
        fact = self.assertCard(app, CERTAIN, 0)
        self.assertFalse(fact['waiting'])

    def test_the_order_in_one_table(self):
        def score(kind, points, waiting=False, rule=False):
            return {'kind': kind, 'points': points, 'waiting': waiting, 'rule_not_met': rule, 'earner': None,
                    'band': 'rule_not_met' if rule else 'certain' if points < 2 else 'probable' if points < 4
                    else 'unsure' if points < 6 else 'unverifiable'}
        good, wait, red = score('str', 1), score('salary', 0, True), score('str', 6)
        self.assertIs(choose_route([good, wait]), good)
        self.assertIs(choose_route([wait, good]), good)
        self.assertIs(choose_route([red, wait]), wait)
        self.assertIs(choose_route([score('str', 0, rule=True), wait]), wait)


class OurFailedReadOfAFamilyIcTests(OneEarnerBase):
    def held(self, error=OUTAGE):
        app = self.household(father=1000)
        ic = app.documents.get(doc_type='parent_ic', household_member='father')
        ApplicantDocument.objects.filter(pk=ic.pk).update(
            vision_name='', vision_nric='', vision_error=error, vision_run_at=timezone.now())
        return fresh(app), ic

    def test_the_student_may_send_that_card_again(self):
        app, _ic = self.held()
        self.assertEqual(self.income_codes(app), [IC_SERVICE_DOWN])
        slots, missing = consent_blocking_slots(app)
        self.assertEqual({(t, m) for t, m, _rc in slots}, {('parent_ic', 'father')})
        self.assertEqual(missing, set())

    def test_a_good_second_parent_needs_no_slot(self):
        app = self.household(father='ic ours', mother=1000)
        self.assertEqual(consent_blocking_slots(app), (set(), set()))

    def test_the_hourly_sweep_reads_it_again_and_the_hold_goes(self):
        for error in (OUTAGE, 'reprocess_failed'):
            with self.subTest(error=error):
                app, ic = self.held(error)
                picked = [d for d in service_error_documents(50) if d.application_id == app.pk]
                self.assertEqual([d.pk for d in picked], [ic.pk])

                def read(doc, *a, **kw):
                    name, nric = WHO['father']
                    ApplicantDocument.objects.filter(pk=doc.pk).update(
                        vision_name=name, vision_nric=nric, vision_error='')
                    return {'error': ''}
                with mock.patch('apps.scholarship.vision.run_vision_for_document', side_effect=read), \
                        mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False):
                    self.assertEqual(run_service_retries(picked), (1, 1, 0))
                self.assertEqual(self.income_codes(fresh(app)), [])

    def test_what_the_sweep_leaves_alone(self):
        """A fault of the file, a read that killed the process, a card past the window, a closed case."""
        mine = lambda app: [d for d in service_error_documents(50) if d.application_id == app.pk]
        for error in ('Bad image data.', 'no text read', 'reprocess_attempted', ''):
            with self.subTest(error=error):
                self.assertEqual(mine(self.held(error)[0]), [])
        app, ic = self.held()
        ApplicantDocument.objects.filter(pk=ic.pk).update(uploaded_at=timezone.now() - timedelta(hours=73))
        self.assertEqual(mine(app), [])
        app, _ic = self.held()
        type(app).objects.filter(pk=app.pk).update(status='rejected')
        self.assertEqual(mine(app), [])
