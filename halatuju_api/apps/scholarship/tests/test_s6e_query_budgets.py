"""S6e part 1a review round 1: HOW MANY DATABASE QUERIES the two new Scholars reads cost.

* A MENTOR's Scholars list (`GET admin/scholarship/scholars/` from a mentor login): their current scholars only,
  each row with a semester result, a meeting of theirs and a phone (`mentor_desk.contact_of`). Read at two
  sizes, and the two readings must be EQUAL: a row costs nothing extra (no N+1).
* The programme Overview's Scholars section (`overview_scholars.scholars_section`, served on
  `GET admin/scholarship/programme-overview/` to an org admin), with mentored scholars, at two sizes; EQUAL too.

The org admin's Scholars list keeps its own pair (`test_query_budgets.py`, SCHOLARS_BUDGETS). The numbers live in
`halatuju_api/code-standards.json` (`_admitted`, ledger `query_budgets`), read directly from that file;
`S6E_BUDGETS` is merged into that file's `MEASURED`, so a record nothing here measures is refused there.
SQLite, the test client, one warm-up request first. A budget may only go DOWN.
"""
import json
import os
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import resolve
from django.utils import timezone

from apps.scholarship import mentor_desk, mentoring
from apps.scholarship.models import SemesterResult
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_student
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor

SCHOLARS_ROUTE = 'api/v1/admin/scholarship/scholars/'
OVERVIEW_ROUTE = 'api/v1/admin/scholarship/programme-overview/'
FIXTURES = {SCHOLARS_ROUTE: ('mentor-2-rows', 'mentor-5-rows'),
            OVERVIEW_ROUTE: ('scholars-section-2-scholars', 'scholars-section-5-scholars')}


def _budgets():
    """Read the `_admitted` records directly (not through `test_query_budgets.RECORD`): that file imports this
    dict into its `MEASURED`, so importing it back here would be circular."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))), 'code-standards.json')
    with open(path, encoding='utf-8') as fh:
        admitted = {r['key']: r['value'] for r in json.load(fh).get('_admitted', [])
                    if isinstance(r, dict) and r.get('ledger') == 'query_budgets'}
    keys = [f'{route}::GET::{name}' for route, names in FIXTURES.items() for name in names]
    return {key: admitted.get(key) for key in keys}


S6E_BUDGETS = _budgets()


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class TestTheS6eScholarsReadsQueryBudget(TestCase):
    """The mentor's list and the Overview's Scholars section, counted: a per-row read fails the larger reading."""

    def _world(self, n):
        first = _scholar(student=make_student(name='SCHOLAR 0', contact_phone='010-000 0000'))
        org = first.owning_organisation
        lead = make_admin('org_admin', owning_org=org)
        mentor = make_mentor(org, 'Mentor A')
        login = mentoring._login(mentor)
        apps = [first] + [_scholar(cohort=first.cohort, student=make_student(
            name=f'SCHOLAR {i}', contact_phone=f'010-000 000{i}')) for i in range(1, n)]
        for app in apps:
            mentoring.assign(lead, app, mentor, email_student=False)
            SemesterResult.objects.create(application=app, semester='Sem 1', cgpa='3.10', review_status='accepted')
            mentor_desk.log_own_session(login, app.id, met_on=timezone.localdate(),
                                        mode='video', notes='Placeholder.')
        return lead, login

    def _reading(self, key):
        route, _, name = key.split('::')
        n = int(name.split('-')[-2])
        lead, login = self._world(n)
        client = authed_client(login if route == SCHOLARS_ROUTE else lead)
        url = f'/{route}'
        self.assertEqual(client.get(url).status_code, 200)               # warm-up
        with CaptureQueriesContext(connection) as captured:
            response = client.get(url)
        self.assertEqual(response.status_code, 200, response.content[:200])
        body = response.json()
        if route == SCHOLARS_ROUTE:
            self.assertEqual(len(body['results']), n)
            self.assertTrue(all('phone' in r for r in body['results']))
        else:
            self.assertIn('scholars', body)
        return len(captured.captured_queries)

    def test_each_reading_stays_inside_its_budget(self):
        for key, limit in S6E_BUDGETS.items():
            with self.subTest(key=key):
                now = self._reading(key)
                self.assertLessEqual(now, limit, f'{key} now costs {now} queries; budget {limit}. '
                                     'DO NOT RAISE IT: a per-row read is back.')

    def test_a_row_costs_nothing_extra(self):
        for route, (small, large) in FIXTURES.items():
            with self.subTest(route=route):
                self.assertEqual(self._reading(f'{route}::GET::{small}'), self._reading(f'{route}::GET::{large}'))

    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        loose = [f'"{k}": budget {limit}, code {m} - LOWER it to {m} in code-standards.json "_admitted"'
                 for k, limit in S6E_BUDGETS.items() for m in (self._reading(k),) if limit > m]
        self.assertEqual(loose, [], 'A budget may only go down:\n' + '\n'.join(loose))

    def test_the_budgeted_routes_still_resolve(self):
        for route in FIXTURES:
            self.assertEqual(resolve('/' + route).route, route)
