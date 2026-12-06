"""TD-754 (2026-12-06, owner option A): a student's "yes, they work" on a disagreeing tick is STORED.

Request #84 asks before the income step saves a "working" tick the family details disagree with.
The answer is now kept (`EarnerTickConfirmation`, written only by `earner_ticks.sync_confirmations`)
with the disagreement the student saw, and the officer's warning carries ``confirmed``. A stale
"yes" (the family details now give a different disagreement) reads unconfirmed; an untick drops it.
A warning's wording only: nothing owed moves.
"""
from django.test import TestCase, override_settings

from apps.scholarship.earner_ticks import mark_confirmed, sync_confirmations
from apps.scholarship.family import earner_tick_warnings
from apps.scholarship.models import EarnerTickConfirmation
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application,
)

#: The #84 shape: father works, mother unemployed, nobody else listed.
FAMILY = dict(father_name='A', father_occupation='factory', mother_name='B',
              mother_occupation='unemployed', income_route='salary')


def _stored(app):
    row = EarnerTickConfirmation.objects.filter(application=app).first()
    return row.members if row else {}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheStudentsYesIsStored(TestCase):
    def setUp(self):
        self.app = make_application('interviewing', income_working_members=['father'], **FAMILY)
        self.student = authed_client(self.app.profile_id)
        self.url = f'/api/v1/scholarship/applications/{self.app.id}/'

    def test_yes_on_the_income_step_stores_the_member_and_the_disagreement(self):
        r = self.student.patch(self.url, {'income_working_members': ['father', 'mother'],
                                          'earner_tick_confirmed': ['mother']}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        got = _stored(self.app)
        self.assertEqual(set(got), {'mother'})
        self.assertEqual(got['mother']['kind'], 'not_working')
        self.assertEqual(got['mother']['occupations'], ['unemployed'])
        self.assertTrue(got['mother']['confirmed_at'])

    def test_yes_on_the_route_switch_stores_it_too(self):
        r = self.student.post(f'{self.url}income-route/', {
            'income_route': 'salary', 'income_working_members': ['father', 'guardian'],
            'earner_tick_confirmed': ['guardian']}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(_stored(self.app)['guardian']['kind'], 'not_listed')

    def test_a_member_with_nothing_to_confirm_or_not_ticked_is_not_stored(self):
        self.student.patch(self.url, {'income_working_members': ['father'],
                                      'earner_tick_confirmed': ['father', 'mother']}, format='json')
        self.assertEqual(_stored(self.app), {})   # father agrees; mother is not ticked

    def test_an_untick_drops_the_confirmation_and_a_later_save_keeps_it(self):
        self.student.patch(self.url, {'income_working_members': ['father', 'mother'],
                                      'earner_tick_confirmed': ['mother']}, format='json')
        self.student.patch(self.url, {'income_working_members': ['father', 'mother', 'sister'],
                                      'earner_tick_confirmed': ['sister']}, format='json')
        self.assertEqual(set(_stored(self.app)), {'mother', 'sister'})   # mother's "yes" stays
        self.student.patch(self.url, {'income_working_members': ['father', 'sister']}, format='json')
        self.assertEqual(set(_stored(self.app)), {'sister'})

    def test_the_str_route_drops_every_confirmation(self):
        self.student.patch(self.url, {'income_working_members': ['father', 'mother'],
                                      'earner_tick_confirmed': ['mother']}, format='json')
        self.student.post(f'{self.url}income-route/', {'income_route': 'str', 'income_earner': 'father'},
                          format='json')
        self.assertEqual(_stored(self.app), {})

    def test_a_student_cannot_write_another_applications_confirmation(self):
        other = make_application('interviewing', income_working_members=['father'], **FAMILY)
        r = authed_client(other.profile_id).patch(self.url, {
            'income_working_members': ['father', 'mother'], 'earner_tick_confirmed': ['mother']},
            format='json')
        self.assertEqual(r.status_code, 404)
        r = authed_client(other.profile_id).post(f'{self.url}income-route/', {
            'income_route': 'salary', 'income_working_members': ['mother'],
            'earner_tick_confirmed': ['mother']}, format='json')
        self.assertEqual(r.status_code, 404)
        self.assertFalse(EarnerTickConfirmation.objects.exists())

    def test_an_unknown_member_is_refused(self):
        r = self.student.patch(self.url, {'income_working_members': ['father'],
                                          'earner_tick_confirmed': ['uncle']}, format='json')
        self.assertEqual(r.status_code, 400)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheOfficerWarningSaysWhetherItWasConfirmed(TestCase):
    def setUp(self):
        self.app = make_application('interviewing', income_working_members=['father', 'mother', 'sister'],
                                    **FAMILY)
        self.officer = authed_client(make_admin('org_admin', owning_org=self.app.owning_organisation))
        self.url = f'/api/v1/admin/scholarship/applications/{self.app.id}/'

    def _warnings(self):
        r = self.officer.get(self.url)
        self.assertEqual(r.status_code, 200, r.content[:200])
        return {w['member']: w['confirmed'] for w in r.json()['earner_tick_warnings']}

    def test_unconfirmed_then_confirmed(self):
        self.assertEqual(self._warnings(), {'mother': False, 'sister': False})
        sync_confirmations(self.app, ['mother'])
        self.assertEqual(self._warnings(), {'mother': True, 'sister': False})

    def test_a_stale_confirmation_reads_unconfirmed_after_the_family_details_change(self):
        sync_confirmations(self.app, ['mother', 'sister'])
        self.app.mother_occupation = 'homemaker'            # a different disagreement now
        self.app.other_family_members = [{'role': 'sister', 'occupation': 'unemployed'}]
        self.app.save(update_fields=['mother_occupation', 'other_family_members'])
        # sister: was "not listed", now listed as unemployed (a different disagreement)
        self.assertEqual(self._warnings(), {'mother': False, 'sister': False})
        # …and a fresh "yes" against the new disagreement counts again.
        sync_confirmations(self.app, ['mother'])
        self.assertEqual(self._warnings()['mother'], True)

    def test_a_member_the_details_now_agree_with_has_no_warning_at_all(self):
        sync_confirmations(self.app, ['mother'])
        self.app.mother_occupation = 'factory'
        self.app.save(update_fields=['mother_occupation'])
        self.assertNotIn('mother', self._warnings())

    def test_the_stored_row_costs_the_case_page_no_query(self):
        """The row rides `_get_application`'s join (the case page's budget, `test_query_budgets.py`)."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def count():
            self.officer.get(self.url)   # warm-up, as the budget test does
            with CaptureQueriesContext(connection) as q:
                self.officer.get(self.url)
            return len(q.captured_queries)
        without = count()
        sync_confirmations(self.app, ['mother'])
        self.assertEqual(count(), without)

    def test_mark_confirmed_ignores_a_malformed_stored_entry(self):
        EarnerTickConfirmation.objects.create(application=self.app, members={'mother': 'yes'})
        self.app.refresh_from_db()
        self.assertEqual({w['member']: w['confirmed'] for w in
                          mark_confirmed(earner_tick_warnings(self.app), self.app)},
                         {'mother': False, 'sister': False})


class TestWhatIsOwedDoesNotMove(TestCase):
    """A confirmation changes the warning's words only: what is owed is identical before and after."""

    def test_blockers_and_requirements_are_the_same(self):
        from apps.scholarship.income_engine import income_requirements
        from apps.scholarship.services.blockers import income_doc_blockers
        app = make_application('submitted', income_working_members=['father', 'mother', 'guardian'], **FAMILY)
        before = (income_requirements(app), income_doc_blockers(app))
        sync_confirmations(app, ['mother', 'guardian'])
        app.refresh_from_db()
        self.assertEqual(set(_stored(app)), {'mother', 'guardian'})
        self.assertEqual((income_requirements(app), income_doc_blockers(app)), before)
