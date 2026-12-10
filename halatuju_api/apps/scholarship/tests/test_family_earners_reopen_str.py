"""Family list P2, review round 2 (fix 1, ruling Q1=A): a stamped row off the salary route reads no
workers.

The reviewer's case: salary decided with the father and a brother at work (the list is stamped),
reopened, switched to STR. The stored list is kept untouched, but nobody on it is read as a worker:
the brother is not on the STR roster (so an STR in his name is not the household's), he is not in
the failed-STR headroom, and no tagged paper counts. That is the behaviour from before the engine
fix, when the switch cleared the list. Switched back to salary, the frozen list reads again.
An UNSTAMPED row on the STR route is unchanged (the last class pins it). Invented names only."""
from unittest import mock

from django.test import TestCase, override_settings

from apps.scholarship import reopen
from apps.scholarship.family_earners import frozen_off_salary, paper_roles
from apps.scholarship.income_engine import effective_working_members, working_members
from apps.scholarship.income_engine.household import _income_earning_members
from apps.scholarship.income_str_ownership import str_roster
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org, make_student)
from apps.scholarship.tests.test_family_earners_stamp import _decide, _slip_with_pay
from apps.scholarship.verdict_income_salary import _failed_str_headroom_fact

_BROTHER_AT_WORK = [{'role': 'brother', 'name': 'Sample Name C', 'occupation': 'factory'}]
_FAMILY = dict(father_name='Sample Name A', father_occupation='factory',
               mother_name='Sample Name B', mother_occupation='homemaker',
               other_family_members=_BROTHER_AT_WORK)


def _frozen_pair(app):
    return ScholarshipApplication.objects.filter(pk=app.pk).values_list(
        'income_working_members', 'earners_frozen_at').get()


def _headroom_members(app):
    """The people the failed-STR headroom sums, for the STR earner 'father'."""
    with mock.patch('apps.scholarship.income_engine.income_headroom', return_value=('unknown', {})) as hr:
        _failed_str_headroom_fact(app, 'father', [], [])
    return hr.call_args[0][1]


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheReviewersCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.super = make_admin('admin', super_admin=True)
        cls.cohort = make_cohort(owning_organisation=cls.org)

    def _reopened(self, uid):
        app = make_application('awaiting_qc', outcome='recommend', cohort=self.cohort,
                               reviewer=make_admin('reviewer', owning_org=self.org),
                               student=make_student(supabase_user_id=uid), income_route='salary',
                               income_working_members=['mother'], **_FAMILY)
        app = _decide(app, 'recommended')
        self.assertEqual(app.income_working_members, ['father', 'brother'])
        self.assertIsNotNone(app.earners_frozen_at)
        reopen.reopen_decision(app, by_admin=self.super, reason='Made-up reason.')
        app.refresh_from_db()
        self.assertEqual(app.status, 'interviewed')
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        _slip_with_pay(app, 'brother', 'RM 1,500.00')
        return app

    def _switch(self, app, uid, body):
        r = authed_client(uid).post(
            f'/api/v1/scholarship/applications/{app.id}/income-route/', body, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        return ScholarshipApplication.objects.get(pk=app.pk)

    def test_on_str_the_brother_counts_nowhere_and_back_on_salary_the_frozen_list_returns(self):
        uid = 'family-p2-r2-reopen-str'
        app = self._reopened(uid)
        before = _frozen_pair(app)
        self.assertEqual(working_members(app), ['father', 'brother'])          # salary, stamped
        self.assertIn('brother', str_roster(app))
        self.assertEqual(_income_earning_members(app), ['father', 'brother'])
        self.assertEqual(_headroom_members(app), ['father', 'brother'])

        row = self._switch(app, uid, {'income_route': 'str', 'income_earner': 'father'})
        self.assertEqual(row.income_route, 'str')
        self.assertEqual(_frozen_pair(row), before)                            # stored list untouched
        self.assertTrue(frozen_off_salary(row))
        self.assertEqual(working_members(row), [])
        self.assertEqual(effective_working_members(row), [])
        self.assertEqual(effective_working_members(row, any_route=True), [])
        self.assertNotIn('brother', str_roster(row))                           # his STR: not the household's
        self.assertIn('father', str_roster(row))                               # a parent stays on it
        self.assertEqual(_headroom_members(row), ['father'])                   # his income: not in the headroom
        self.assertEqual(paper_roles(row), set())
        self.assertEqual(_income_earning_members(row), [])                     # his papers: not counted

        row = self._switch(row, uid, {'income_route': 'salary', 'income_working_members': ['mother']})
        self.assertEqual(row.income_route, 'salary')
        self.assertEqual(_frozen_pair(row), before)
        self.assertFalse(frozen_off_salary(row))
        self.assertEqual(working_members(row), ['father', 'brother'])          # the frozen list returns
        self.assertIn('brother', str_roster(row))
        self.assertEqual(paper_roles(row), {'father', 'brother'})
        self.assertEqual(_income_earning_members(row), ['father', 'brother'])
        self.assertEqual(_headroom_members(row), ['father', 'brother'])


class TestAnUnstampedRowOnTheStrRouteIsUnchanged(TestCase):
    """Not changed by fix 1: an undecided, unstamped STR row reads its stored ticks (cleared by the
    switch), so the default list is empty; ``any_route=True`` still finds a tagged payslip, and every
    tagged paper counts (``paper_roles`` is None)."""

    def test_the_old_rule(self):
        app = make_application('interviewing', income_route='str', income_earner='father',
                               income_working_members=[], **_FAMILY)
        _slip_with_pay(app, 'brother', 'RM 1,500.00')
        self.assertIsNone(app.earners_frozen_at)
        self.assertFalse(frozen_off_salary(app))
        self.assertEqual(working_members(app), [])
        self.assertEqual(effective_working_members(app), [])
        self.assertEqual(effective_working_members(app, any_route=True), ['brother'])
        self.assertIsNone(paper_roles(app))
        self.assertEqual(_income_earning_members(app), ['brother'])
