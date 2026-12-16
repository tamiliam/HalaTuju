"""TD-1054: the household-size ask names who was counted (by role only), and the list always adds
up to the count the ask shows. Display only: the count itself is not changed here."""
from unittest import mock

from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.scholarship.check2_queries import _sync_household_size_confirm
from apps.scholarship.household_counted import counted_for_ask, counted_people
from apps.scholarship.income_engine.household import _described_household_count
from apps.scholarship.models import ResolutionItem, ScholarshipApplication
from apps.scholarship.tests.factories import (TEST_JWT_SECRET, auth_token, make_admin,
                                              make_application, make_student)


def _family(**kw):
    """A submitted case, stated household 2. By default 1 + 2 parents + 2 siblings = 5 described."""
    student = make_student(household_income=2000, household_size=2, receives_str=False,
                           receives_jkm=False)
    fields = dict(father_occupation='driver', mother_occupation='homemaker',
                  siblings_in_school=2, siblings_in_tertiary=0, other_family_members=[])
    fields.update(kw)
    return make_application('profile_complete', student=student, **fields)


class TestCountedPeople(TestCase):
    def _app(self, uid, **kw):
        return _family(**kw)

    def test_lists_each_role(self):
        app = self._app('a')
        self.assertEqual(counted_people(app), [
            {'who': 'you', 'n': 1}, {'who': 'father', 'n': 1}, {'who': 'mother', 'n': 1},
            {'who': 'siblings', 'n': 2},
        ])

    def test_leaves_out_a_parent_not_in_the_household(self):
        app = self._app('b', father_occupation='deceased', mother_occupation='no_contact',
                        siblings_in_school=0)
        self.assertEqual(counted_people(app), [{'who': 'you', 'n': 1}])

    def test_tallies_other_members_and_reads_unknown_roles_as_other(self):
        others = [
            {'role': 'brother', 'occupation': 'driver'},
            {'role': 'brother', 'occupation': ''},
            {'role': 'sister', 'occupation': 'deceased'},     # not in the household
            {'role': 'guardian', 'occupation': 'clerk'},
            {'role': 'uncle', 'occupation': 'clerk'},
            {'occupation': 'clerk'},                            # no role: not counted
        ]
        app = self._app('c', other_family_members=others, siblings_in_school=1)
        self.assertEqual(counted_people(app), [
            {'who': 'you', 'n': 1}, {'who': 'father', 'n': 1}, {'who': 'mother', 'n': 1},
            {'who': 'brother', 'n': 2}, {'who': 'guardian', 'n': 1}, {'who': 'other', 'n': 1},
            {'who': 'siblings', 'n': 1},
        ])

    def test_always_adds_up_to_the_described_count(self):
        cases = [
            {},
            {'father_occupation': '', 'mother_occupation': 'deceased'},
            {'siblings_in_school': 0, 'siblings_in_tertiary': 3},
            {'other_family_members': [{'role': 'sister', 'occupation': 'no_contact'},
                                      {'role': 'guardian', 'occupation': 'retired'},
                                      {'role': 'cousin', 'occupation': ''}]},
        ]
        for i, kw in enumerate(cases):
            app = self._app(f'd{i}', **kw)
            with self.subTest(case=i):
                self.assertEqual(sum(p['n'] for p in counted_people(app)),
                                 _described_household_count(app))

    def _ask(self, app, code='household_size_confirm', params=None):
        return ResolutionItem(application=app, code=code,
                              params={'described': 5, 'size': 2} if params is None else params)

    def test_served_on_the_household_size_ask_when_it_adds_up(self):
        app = self._app('e')   # 1 + 2 parents + 2 siblings = 5
        self.assertEqual(sum(p['n'] for p in counted_for_ask(self._ask(app))), 5)

    def test_hidden_when_it_does_not_add_up(self):
        app = self._app('f')
        self.assertIsNone(counted_for_ask(self._ask(app, params={'described': 6, 'size': 2})))

    def test_served_on_the_who_else_ask_with_no_params(self):
        """TD-1310: 'Who else lives in your household?' carries no params, so the list is checked
        against today's described count."""
        app = self._app('h')   # 1 + 2 parents + 2 siblings = 5
        got = counted_for_ask(self._ask(app, code='household_roster_undercount', params={}))
        self.assertEqual(sum(p['n'] for p in got), 5)
        self.assertEqual(got[0], {'who': 'you', 'n': 1})

    def test_who_else_ask_serves_none_for_an_unreadable_family(self):
        self.assertIsNone(counted_for_ask(ResolutionItem(code='household_roster_undercount', params={})))

    def test_hidden_on_other_codes_and_bad_params(self):
        app = self._app('g')
        self.assertIsNone(counted_for_ask(self._ask(app, code='pathway_confirm')))
        self.assertIsNone(counted_for_ask(self._ask(app, params={})))
        self.assertIsNone(counted_for_ask(self._ask(app, params={'described': 'many'})))


def _over_counted():
    """A case whose household-size ask is open: 1 + 2 parents + 2 siblings = 5 > stated 2."""
    app = _family()
    _sync_household_size_confirm(app, {r.code: r for r in app.resolution_items.filter(source='check2')},
                                 timezone.now(), may_ask=True)
    return app


_FIVE = [{'who': 'you', 'n': 1}, {'who': 'father', 'n': 1}, {'who': 'mother', 'n': 1},
         {'who': 'siblings', 'n': 2}]


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   CHECK2_STUDENT_QUERIES_ENABLED=True)
class TestCountedIsServed(TestCase):
    """Part 2: the item serializer serves ``counted`` to the student's Action Centre and to the
    officer's case page; None on every other ask, and None when the list no longer adds up to the
    number the ask shows. It costs no query: the list reads the application the queue already holds."""

    def setUp(self):
        self.app = _over_counted()
        self.item = self.app.resolution_items.get(code='household_size_confirm')
        self.assertEqual((self.item.status, self.item.params['described']), ('open', 5))
        self.other = ResolutionItem.objects.create(
            application=self.app, source='officer', code='officer_1', kind='explanation',
            status='open', prompt='Tell us more', params={})

    def _student_get(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(self.app.profile)}')
        r = client.get('/api/v1/scholarship/resolution-items/')
        self.assertEqual(r.status_code, 200, r.content[:300])
        return r.json()

    def _admin_items(self):
        admin = make_admin(super_admin=True, email='td1054@example.org', uid='td1054-admin')
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(admin)}')
        r = client.get(f'/api/v1/admin/scholarship/applications/{self.app.pk}/')
        self.assertEqual(r.status_code, 200, r.content[:300])
        return r.json()['resolution_items']

    @staticmethod
    def _by_code(items):
        return {i['code']: i['counted'] for i in items}

    def test_the_student_list_serves_it_on_the_open_ask_only(self):
        got = self._by_code(self._student_get()['open'])
        self.assertEqual(got['household_size_confirm'], _FIVE)
        self.assertIsNone(got['officer_1'])

    def test_the_officer_case_page_serves_it_on_the_open_ask_only(self):
        got = self._by_code(self._admin_items())
        self.assertEqual(got['household_size_confirm'], _FIVE)
        self.assertIsNone(got['officer_1'])

    def test_the_who_else_ask_is_served_to_student_and_officer(self):
        """TD-1310: an open 'Who else lives in your household?' ask (no params) carries the list."""
        ResolutionItem.objects.create(
            application=self.app, source='check2', code='household_roster_undercount',
            kind='explanation', status='open', prompt='Who else?', params={})
        self.assertEqual(self._by_code(self._student_get()['open'])['household_roster_undercount'], _FIVE)
        self.assertEqual(self._by_code(self._admin_items())['household_roster_undercount'], _FIVE)

    def test_an_answer_on_old_numbers_serves_none(self):
        # A student answer on 5, then the family grows to 6 past the Completed stage (no re-ask):
        # the ask still shows 5, the list would add up to 6, so no list is served (numbers alone).
        from apps.scholarship.resolution import resolve_item
        resolve_item(self.item, text='confirmed', by='student')
        self.app.status, self.app.siblings_in_school = 'interviewed', 3
        self.app.save(update_fields=['status', 'siblings_in_school'])
        admin = {i['code']: i for i in self._admin_items()}['household_size_confirm']
        self.assertEqual((admin['params']['described'], admin['numbers_changed'], admin['counted']),
                         (5, True, None))
        student = self._by_code(self._student_get()['resolved'])
        self.assertIsNone(student['household_size_confirm'])

    def test_counted_reads_no_query_on_a_loaded_queue(self):
        items = list(ScholarshipApplication.objects.get(pk=self.app.pk).resolution_items.all())
        ask = next(i for i in items if i.code == 'household_size_confirm')
        with self.assertNumQueries(0):
            self.assertEqual(counted_for_ask(ask), _FIVE)

    def test_the_student_list_costs_the_same_queries_with_or_without_it(self):
        self._student_get()                                     # warm: the first sync may write
        with CaptureQueriesContext(connection) as served:
            self.assertEqual(self._by_code(self._student_get()['open'])['household_size_confirm'], _FIVE)
        with mock.patch('apps.scholarship.household_counted.counted_for_ask', return_value=None), \
                CaptureQueriesContext(connection) as without:
            self._student_get()
        self.assertEqual(len(served.captured_queries), len(without.captured_queries))
