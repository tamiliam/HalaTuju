"""Family list P2: who earns is worked out from the family roster in "Your story".

Covers ``family_earners`` (the two lists, the person list, the archive), the readers wired to it
(``working_members``, ``effective_working_members``, the household sum, the per-earner answer, the
fingerprint's declared values, the route switch) and what the student and officer payloads serve.
Invented names only."""
from datetime import datetime, timezone
from types import SimpleNamespace

from django.test import SimpleTestCase, TestCase

from apps.scholarship.family_earners import (
    archived_earners, derivation_off, derives, evidence_roles, hashed_earners,
    household_earners, same_set)
from apps.scholarship.income_engine import effective_working_members, working_members
from apps.scholarship.income_engine.household import _income_earning_members
from apps.scholarship.income_engine.studying import says_studying
from apps.scholarship.serializers.application import IncomeRouteSwitchSerializer
from apps.scholarship.serializers.application_read import ApplicationReadSerializer
from apps.scholarship.serializers_admin import AdminApplicationDetailSerializer
from apps.scholarship.services.assignment import switch_income_route
from apps.scholarship.tests.factories import create_document, make_application
from apps.scholarship.verdict_context import declared_values


def stand_in(**kw):
    """A plain row: undecided, salary route, father works, mother at home."""
    base = dict(status='interviewing', income_route='salary', income_working_members=[],
                father_name='Sample Name A', father_occupation='factory', father_occupation_other='',
                mother_name='Sample Name B', mother_occupation='homemaker', mother_occupation_other='',
                other_family_members=[], siblings_in_school=0, siblings_in_tertiary=0,
                siblings_finished_tertiary=None, siblings_finished_away=None,
                family_roster_version=None)
    base.update(kw)
    return SimpleNamespace(**base)


class TestDerives(SimpleTestCase):
    def test_undecided_salary_row_with_a_roster_derives(self):
        self.assertTrue(derives(stand_in()))

    def test_str_route_is_untouched(self):
        self.assertFalse(derives(stand_in(income_route='str')))
        self.assertIsNone(household_earners(stand_in(income_route='str')))

    def test_a_decided_row_does_not_derive(self):
        for status in ('recommended', 'awarded', 'active', 'maintenance', 'closed', 'rejected',
                       'withdrawn', 'expired'):
            with self.subTest(status=status):
                self.assertFalse(derives(stand_in(status=status)))

    def test_no_roster_does_not_derive(self):
        row = stand_in(father_name='', father_occupation='', mother_name='', mother_occupation='')
        self.assertFalse(derives(row))

    def test_a_stand_in_without_a_status_reads_its_ticks(self):
        row = stand_in(income_working_members=['mother'])
        del row.status
        self.assertFalse(derives(row))
        self.assertEqual(working_members(row), ['mother'])

    def test_derivation_off_reads_the_ticks(self):
        row = stand_in(income_working_members=['mother'])
        with derivation_off():
            self.assertFalse(derives(row))
            self.assertEqual(working_members(row), ['mother'])
        self.assertEqual(working_members(row), ['father'])

    def test_a_planned_switch_to_salary_can_be_asked(self):
        row = stand_in(income_route='str')
        self.assertTrue(derives(row, route='salary'))


class TestTheList(SimpleTestCase):
    def test_a_retired_member_with_a_pension_is_an_earner_like_any_other(self):
        # owner ruling 8 Dec 2026: a retired member is on the one earner list; 'pension' is a label.
        # Since the job-list split (owner 9 Dec 2026) that is "Retired, gets a pension"
        # ('retired_pension'); plain 'retired' (no pension) is not an earner on a new case.
        # A NEW case (stamped after the cut-off): an unstamped interviewing row is an old case under
        # owner ruling "old b" and keeps its ticks (test_family_old_ticks_kept.py).
        row = stand_in(mother_occupation='retired_pension',
                       profile_completed_at=datetime(2026, 12, 10, tzinfo=timezone.utc))
        self.assertEqual(evidence_roles(row), ['father', 'mother'])
        self.assertEqual(working_members(row), ['father', 'mother'])
        self.assertEqual(effective_working_members(row), ['father', 'mother'])
        self.assertEqual(household_earners(row), [
            {'role': 'father', 'name': 'Sample Name A', 'kind': 'work'},
            {'role': 'mother', 'name': 'Sample Name B', 'kind': 'pension'}])
        plain = stand_in(mother_occupation='retired',
                         profile_completed_at=datetime(2026, 12, 10, tzinfo=timezone.utc))
        self.assertEqual(evidence_roles(plain), ['father'])
        self.assertEqual(working_members(plain), ['father'])
        self.assertEqual(household_earners(plain), [
            {'role': 'father', 'name': 'Sample Name A', 'kind': 'work'}])

    def test_non_earning_codes_are_skipped(self):
        # plain 'retired' and 'unable' (no pension, no allowance) are skipped too on a new case since
        # the job-list split (owner 9 Dec 2026): test_family_job_split.py pins them
        for code in ('homemaker', 'unemployed', 'deceased', 'no_contact', ''):
            with self.subTest(code=code):
                row = stand_in(father_occupation=code)
                self.assertEqual(evidence_roles(row), [])

    def test_ticks_are_not_read_on_a_derived_row(self):
        row = stand_in(income_working_members=['mother', 'brother'])
        self.assertEqual(working_members(row), ['father'])

    def test_other_members_in_the_income_step_order(self):
        row = stand_in(other_family_members=[
            {'role': 'sister', 'occupation': 'clerk', 'name': 'Sample Name C'},
            {'role': 'guardian', 'occupation': 'driver', 'name': 'Sample Name D'},
            {'role': 'brother', 'occupation': 'unemployed', 'name': 'Sample Name E'}])
        self.assertEqual(evidence_roles(row), ['father', 'guardian', 'sister'])
        roles = [p['role'] for p in household_earners(row)]
        self.assertEqual(roles, ['father', 'guardian', 'sister'])

    def test_a_member_without_a_name_key_reads_an_empty_name(self):
        row = stand_in(father_occupation='', father_name='',
                       other_family_members=[{'role': 'brother', 'occupation': 'factory'}])
        self.assertEqual(household_earners(row), [{'role': 'brother', 'name': '', 'kind': 'work'}])

    def test_a_studying_sibling_on_other_is_skipped(self):
        self.assertTrue(says_studying('student'))
        row = stand_in(other_family_members=[
            {'role': 'brother', 'occupation': 'other', 'occupation_other': 'student',
             'name': 'Sample Name C'}])
        self.assertEqual(evidence_roles(row), ['father'])

    def test_a_working_sibling_beside_a_studying_one_stays(self):
        row = stand_in(other_family_members=[
            {'role': 'brother', 'occupation': 'other', 'occupation_other': 'student'},
            {'role': 'brother', 'occupation': 'factory', 'name': 'Sample Name C'}])
        self.assertEqual(evidence_roles(row), ['father', 'brother'])

    def test_version_1_row_unclear_other_with_a_sibling_counted_as_studying(self):
        # Request #864 on version 1: "studying" is the old count (school or tertiary).
        row = stand_in(siblings_in_tertiary=1, other_family_members=[
            {'role': 'sister', 'occupation': 'other', 'occupation_other': 'xyz'}])
        self.assertEqual(evidence_roles(row), ['father'])
        row.siblings_in_tertiary = 0
        self.assertEqual(evidence_roles(row), ['father', 'sister'])

    def test_version_2_row_finished_only_does_not_excuse(self):
        row = stand_in(family_roster_version=2, siblings_in_tertiary=0,
                       siblings_finished_tertiary=1, siblings_finished_away=0,
                       other_family_members=[{'role': 'sister', 'occupation': 'other',
                                              'occupation_other': 'xyz'}])
        self.assertEqual(evidence_roles(row), ['father', 'sister'])
        row.siblings_in_school = 1
        self.assertEqual(evidence_roles(row), ['father'])


class TestHashedAndSwitch(SimpleTestCase):
    def test_same_set_keeps_the_stored_value(self):
        row = stand_in(mother_occupation='clerk', income_working_members=['mother', 'father'])
        self.assertEqual(hashed_earners(row, row.income_working_members), ['mother', 'father'])

    def test_a_different_set_hashes_the_derived_list(self):
        row = stand_in(income_working_members=['mother'])
        self.assertEqual(hashed_earners(row, ['mother']), ['father'])

    def test_off_the_derived_case_the_stored_value_is_hashed(self):
        row = stand_in(income_route='str', income_working_members=['mother'])
        self.assertEqual(hashed_earners(row, ['mother']), ['mother'])

    def test_same_set_rules(self):
        self.assertTrue(same_set(['b', 'a', 'a'], ['a', 'b']))
        self.assertFalse(same_set(None, []))
        self.assertFalse(same_set(['a'], ['a', 'b']))


class TestDatabaseReaders(TestCase):
    def make(self, stage='interviewing', **kw):
        fields = dict(income_route='salary', income_working_members=['mother'],
                      father_name='Sample Name A', father_occupation='factory',
                      mother_name='Sample Name B', mother_occupation='homemaker')
        fields.update(kw)
        return make_application(stage, **fields)

    def test_archived_papers_are_listed_and_stop_counting(self):
        app = self.make()
        slip = create_document(app, 'salary_slip', storage_path='p/1', household_member='mother')
        ic = create_document(app, 'parent_ic', storage_path='p/2', household_member='mother')
        create_document(app, 'salary_slip', storage_path='p/3', household_member='father')
        self.assertEqual(archived_earners(app), [
            {'role': 'mother', 'name': 'Sample Name B', 'document_ids': sorted([slip.id, ic.id])}])
        self.assertEqual(_income_earning_members(app), ['father'])

    def test_a_pensioners_paper_is_not_archived_and_counts(self):
        # owner ruling 8 Dec 2026: a retired member is an earner like any other, so her paper
        # counts on the worked-out case, as it would on a ticked one; it is not archived. Since the
        # job-list split (owner 9 Dec 2026) that is "Retired, gets a pension" ('retired_pension').
        app = self.make(mother_occupation='retired_pension')
        create_document(app, 'epf', storage_path='p/1', household_member='mother')
        self.assertEqual(archived_earners(app), [])
        self.assertEqual(_income_earning_members(app), ['father', 'mother'])

    def test_a_plain_retired_members_paper_is_archived_even_when_ticked(self):
        # job-list split (owner 9 Dec 2026): plain 'retired' (no pension) is not an earner on a new
        # case, so her tagged EPF is archived and does not count, though the stored ticks name her
        app = self.make(mother_occupation='retired')
        epf = create_document(app, 'epf', storage_path='p/1', household_member='mother')
        self.assertEqual(archived_earners(app), [
            {'role': 'mother', 'name': 'Sample Name B', 'document_ids': [epf.id]}])
        self.assertEqual(_income_earning_members(app), ['father'])

    def test_a_superseded_paper_is_not_archived(self):
        from django.utils import timezone
        app = self.make()
        create_document(app, 'salary_slip', storage_path='p/1', household_member='mother',
                        superseded_at=timezone.now())
        self.assertEqual(archived_earners(app), [])

    def test_an_empty_derived_list_does_not_fall_back_to_tagged_papers(self):
        app = self.make(father_occupation='unemployed')
        create_document(app, 'salary_slip', storage_path='p/1', household_member='mother')
        self.assertEqual(effective_working_members(app), [])
        self.assertEqual(effective_working_members(app, any_route=True), [])

    def test_decided_and_str_rows_serve_no_archive(self):
        for kw in ({'stage': 'awarded'}, {'income_route': 'str'}):
            with self.subTest(case=str(sorted(kw))):
                app = self.make(**kw)
                create_document(app, 'salary_slip', storage_path='p/1', household_member='mother')
                self.assertEqual(archived_earners(app), [])

    def test_fingerprint_of_an_undecided_row_whose_ticks_equal_the_derived_list(self):
        app = self.make(mother_occupation='clerk', income_working_members=['mother', 'father'])
        before = declared_values(app)['income_working_members']
        with derivation_off():
            old = declared_values(app)['income_working_members']
        self.assertEqual(before, old)
        self.assertEqual(before, ['mother', 'father'])

    def test_student_payload(self):
        app = self.make()
        create_document(app, 'salary_slip', storage_path='p/1', household_member='mother')
        data = ApplicationReadSerializer(app).data
        self.assertEqual(data['income_working_members'], ['father'])
        self.assertEqual(data['household_earners'],
                         [{'role': 'father', 'name': 'Sample Name A', 'kind': 'work'}])
        self.assertEqual([a['role'] for a in data['archived_earners']], ['mother'])

    def test_student_payload_on_str_route_serves_the_stored_value(self):
        app = self.make(income_route='str', income_working_members=['mother'])
        data = ApplicationReadSerializer(app).data
        self.assertEqual(data['income_working_members'], ['mother'])
        self.assertIsNone(data['household_earners'])
        self.assertEqual(data['archived_earners'], [])

    def test_officer_payload(self):
        app = self.make()
        create_document(app, 'salary_slip', storage_path='p/1', household_member='mother')
        data = AdminApplicationDetailSerializer(app).data
        self.assertEqual(data['income_working_members'], ['father'])
        self.assertEqual(data['household_earners'],
                         [{'role': 'father', 'name': 'Sample Name A', 'kind': 'work'}])
        self.assertEqual([a['role'] for a in data['archived_earners']], ['mother'])
        self.assertEqual(list(data)[-1], 'programme')

    def test_officer_payload_on_a_decided_row_serves_the_stored_ticks(self):
        app = self.make('awarded')
        data = AdminApplicationDetailSerializer(app).data
        self.assertEqual(data['income_working_members'], ['mother'])
        self.assertIsNone(data['household_earners'])


class TestRouteSwitch(TestCase):
    def make(self, **kw):
        fields = dict(income_route='str', income_earner='father', income_working_members=[],
                      father_name='Sample Name A', father_occupation='factory',
                      mother_name='Sample Name B', mother_occupation='homemaker')
        fields.update(kw)
        return make_application('interviewing', **fields)

    def test_switch_to_salary_ignores_the_ticks_and_keeps_the_column(self):
        app = self.make()
        s = IncomeRouteSwitchSerializer(data={'income_route': 'salary'}, context={'application': app})
        self.assertTrue(s.is_valid(), s.errors)
        with self.assertLogs('apps.scholarship.services', level='INFO') as logs:
            switch_income_route(app, route='salary', members=['mother'], by='student')
        line = next(m for m in logs.output if 'income_route_switch' in m)
        self.assertIn('members=- ', line)               # the STORED list is logged, not the ticks
        self.assertNotIn('mother', line)
        app.refresh_from_db()
        self.assertEqual(app.income_route, 'salary')
        self.assertEqual(app.income_working_members, [])
        self.assertEqual(working_members(app), ['father'])

    def test_switch_to_salary_needs_someone_who_works(self):
        app = self.make(father_occupation='unemployed')
        s = IncomeRouteSwitchSerializer(data={'income_route': 'salary',
                                              'income_working_members': ['mother']},
                                        context={'application': app})
        self.assertFalse(s.is_valid())
        self.assertIn('income_working_members', s.errors)

    def test_without_a_roster_the_ticks_still_count(self):
        app = self.make(father_name='', father_occupation='', mother_name='', mother_occupation='')
        s = IncomeRouteSwitchSerializer(data={'income_route': 'salary'}, context={'application': app})
        self.assertFalse(s.is_valid())
        switch_income_route(app, route='salary', members=['mother'], by='student')
        app.refresh_from_db()
        self.assertEqual(app.income_working_members, ['mother'])

    def test_str_switch_still_saves_the_earner(self):
        app = self.make(income_route='salary', income_earner='', income_working_members=['father'])
        switch_income_route(app, route='str', earner='mother', by='student')
        app.refresh_from_db()
        self.assertEqual((app.income_route, app.income_earner), ('str', 'mother'))
