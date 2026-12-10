"""Request #84 (2026-11-25), rule changed 7 Dec 2026 (family list P2, owner ruling).

The fault: the student ticked father, mother, guardian, brother and sister as working, while the
family details say the mother is unemployed and list no guardian or siblings; the case page showed
"Earns" for each.

The first fix (25 Nov) kept the ticks and WARNED where they disagreed with the family details
(``family.earner_tick_conflicts`` / ``earner_tick_warnings``), while every ticked member still owed
proof. The owner's ruling of 7 Dec replaces it: PROOF IS OWED BY THE YOUR STORY EARNERS ONLY. On an
undecided salary-route case with a structured roster the earner list is worked out from Your story
(``family_earners``); the ticks are not read, so there is nothing left to disagree with and the two
warning functions and their payload keys are gone. Each old test has a replacement below that pins
the new behaviour (the old name is in each docstring). Invented names only.
"""
from types import SimpleNamespace

from django.test import SimpleTestCase, TestCase, override_settings

from apps.scholarship.family import BENEFIT_OCC, NON_EARNING
from apps.scholarship.family_earners import (
    derivation_off, derives, evidence_roles, household_earners)
from apps.scholarship.income_engine import working_members
from apps.scholarship.serializers.application_read import ApplicationReadSerializer
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application,
)

ALL_FIVE = ['father', 'mother', 'guardian', 'brother', 'sister']


def _roster(**kw):
    """An undecided salary-route stand-in, so the list is worked out unless a test says not."""
    base = dict(status='interviewing', income_route='salary', income_working_members=[],
                father_name='', father_occupation='', father_occupation_other='',
                mother_name='', mother_occupation='', mother_occupation_other='',
                other_family_members=[], siblings_in_school=0, siblings_in_tertiary=0,
                siblings_finished_tertiary=None, siblings_finished_away=None,
                family_roster_version=None)
    base.update(kw)
    return SimpleNamespace(**base)


#: The #84 shape: father works, mother unemployed, nobody else listed, every member ticked.
CASE_84 = dict(father_name='Sample Name A', father_occupation='factory',
               mother_name='Sample Name B', mother_occupation='unemployed',
               income_working_members=list(ALL_FIVE))


class TestTheNewRule(SimpleTestCase):
    def test_the_84_shape_owes_proof_from_the_father_only(self):
        """Replaces ``test_the_84_shape`` (four members flagged as disagreeing)."""
        app = _roster(**CASE_84)
        self.assertTrue(derives(app))
        self.assertEqual(evidence_roles(app), ['father'])
        self.assertEqual(working_members(app), ['father'])

    def test_every_non_earning_code_owes_no_payslip(self):
        """Replaces ``test_every_non_earning_code_disagrees``. Owner ruling 8 Dec 2026: retired and
        unable (``BENEFIT_OCC``) are earners like any other, so they are on the list and asked."""
        for code in sorted(NON_EARNING):
            with self.subTest(code=code):
                app = _roster(father_name='Sample Name A', father_occupation=code,
                              mother_name='Sample Name B', mother_occupation='factory',
                              income_working_members=['father', 'mother'])
                owed = ['father', 'mother'] if code in BENEFIT_OCC else ['mother']
                self.assertEqual(evidence_roles(app), owed)

    def test_earning_and_other_codes_owe_proof_and_a_blank_owes_none(self):
        """Replaces ``test_earning_other_and_blank_occupations_agree``."""
        for code, owed in (('factory', ['father']), ('hawker', ['father']), ('other', ['father']),
                           ('', [])):
            with self.subTest(code=code):
                app = _roster(father_name='Sample Name A', father_occupation=code,
                              income_working_members=['father'])
                self.assertEqual(evidence_roles(app), owed)

    def test_a_parent_not_in_your_story_owes_nothing_even_when_ticked(self):
        """Replaces ``test_a_parent_with_no_name_and_no_occupation_is_not_listed``."""
        app = _roster(father_name='Sample Name A', father_occupation='factory',
                      income_working_members=['father', 'mother'])
        self.assertEqual(evidence_roles(app), ['father'])

    def test_pool_members_any_working_entry_owes_proof(self):
        """Replaces ``test_pool_members_any_earning_entry_agrees``."""
        pool = [{'role': 'brother', 'occupation': 'unemployed', 'name': 'Sample Name C'},
                {'role': 'brother', 'occupation': 'driver', 'name': 'Sample Name D'},
                {'role': 'sister', 'occupation': 'homemaker', 'name': 'Sample Name E'},
                {'role': 'guardian', 'occupation': '', 'name': 'Sample Name F'}]
        app = _roster(father_name='Sample Name A', other_family_members=pool,
                      income_working_members=['guardian', 'sister'])
        self.assertEqual(evidence_roles(app), ['brother'])

    def test_no_roster_reads_the_stored_ticks(self):
        """Replaces ``test_no_roster_at_all_compares_nothing``: an old case without a structured
        roster is not worked out; its ticks still say who earns."""
        app = _roster(income_working_members=['father'])
        self.assertFalse(derives(app))
        self.assertEqual(working_members(app), ['father'])


class TestTheTicksAreNotRead(SimpleTestCase):
    def test_the_ticks_are_not_read_on_a_worked_out_case(self):
        """Replaces ``test_only_ticked_members_in_tick_order``."""
        ticked = _roster(**dict(CASE_84, income_working_members=['sister', 'father', 'mother']))
        unticked = _roster(**dict(CASE_84, income_working_members=[]))
        self.assertEqual(working_members(ticked), ['father'])
        self.assertEqual(working_members(unticked), ['father'])

    def test_off_the_salary_route_nothing_is_worked_out(self):
        """Replaces ``test_off_the_salary_route_no_warning``."""
        for route in ('str', ''):
            with self.subTest(route=route):
                app = _roster(**dict(CASE_84, income_route=route))
                self.assertFalse(derives(app))
                self.assertIsNone(household_earners(app))

    def test_junk_ticks_change_nothing(self):
        """Replaces ``test_junk_ticks_are_tolerated``."""
        for ticks in (None, ['mother', 'mother', 'cousin']):
            with self.subTest(ticks=str(ticks)):
                app = _roster(**dict(CASE_84, income_working_members=ticks))
                self.assertEqual(working_members(app), ['father'])


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestItIsServed(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.app = make_application('interviewing', income_route='salary', **CASE_84)
        cls.admin = make_admin('org_admin', owning_org=cls.app.owning_organisation)

    def test_the_officer_payload_serves_the_your_story_earners_and_no_warnings(self):
        """Replaces ``test_the_officer_payload_carries_the_warnings``."""
        r = authed_client(self.admin).get(f'/api/v1/admin/scholarship/applications/{self.app.id}/')
        self.assertEqual(r.status_code, 200, r.content[:200])
        body = r.json()
        self.assertNotIn('earner_tick_warnings', body)
        self.assertEqual(body['income_working_members'], ['father'])
        self.assertEqual(body['household_earners'],
                         [{'role': 'father', 'name': 'Sample Name A', 'kind': 'work'}])

    def test_the_student_payload_serves_the_your_story_earners_and_no_conflicts(self):
        """Replaces ``test_the_student_payload_carries_the_per_member_answer``."""
        data = ApplicationReadSerializer(self.app).data
        self.assertNotIn('earner_tick_conflicts', data)
        self.assertEqual(data['income_working_members'], ['father'])


class TestWhatIsOwedFollowsYourStory(TestCase):
    """Replaces ``TestWhatIsOwedDoesNotMove`` (the ticks no longer decide what is owed)."""

    def test_proof_is_owed_by_the_your_story_earners_only(self):
        """Replaces ``test_blockers_ignore_the_disagreement``. Under the old rule (derivation off)
        all five ticked members owed proof; now only the father, whom Your story says works."""
        from apps.scholarship.income_engine import income_requirements
        ticked = make_application('submitted', income_route='salary', **CASE_84)
        unticked = make_application('submitted', income_route='salary',
                                    **dict(CASE_84, income_working_members=[]))
        everyone = make_application('submitted', income_route='salary', **dict(
            CASE_84, mother_occupation='factory',
            other_family_members=[{'role': r, 'occupation': 'factory', 'name': f'Sample Name {r}'}
                                  for r in ('guardian', 'brother', 'sister')]))
        owed = income_requirements(ticked)
        self.assertEqual([b['member'] for b in owed['members']], ['father'])
        self.assertEqual(owed, income_requirements(unticked))
        self.assertEqual({b['member'] for b in income_requirements(everyone)['members']},
                         set(ALL_FIVE))
        with derivation_off():
            self.assertEqual({b['member'] for b in income_requirements(ticked)['members']},
                             set(ALL_FIVE))
