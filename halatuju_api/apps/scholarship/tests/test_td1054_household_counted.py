"""TD-1054: the household-size ask names who was counted (by role only), and the list always adds
up to the count the ask shows. Display only: the count itself is not changed here."""
from django.test import TestCase
from django.utils import timezone

from apps.courses.models import StudentProfile
from apps.scholarship.household_counted import counted_for_ask, counted_people
from apps.scholarship.income_engine.household import _described_household_count
from apps.scholarship.models import ResolutionItem, ScholarshipApplication, ScholarshipCohort


class TestCountedPeople(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code='c', name='B40', year=2026)

    def _app(self, uid, **kw):
        p = StudentProfile.objects.create(
            supabase_user_id=f'td1054-{uid}', name='X', nric='030303-14-0266',
            household_income=2000, household_size=2, receives_str=False, receives_jkm=False,
        )
        fields = dict(father_occupation='driver', mother_occupation='homemaker',
                      siblings_in_school=2, siblings_in_tertiary=0, other_family_members=[])
        fields.update(kw)
        return ScholarshipApplication.objects.create(
            cohort=self.cohort, profile=p, status='profile_complete',
            profile_completed_at=timezone.now(), **fields)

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

    def test_hidden_on_other_codes_and_bad_params(self):
        app = self._app('g')
        self.assertIsNone(counted_for_ask(self._ask(app, code='pathway_confirm')))
        self.assertIsNone(counted_for_ask(self._ask(app, params={})))
        self.assertIsNone(counted_for_ask(self._ask(app, params={'described': 'many'})))
