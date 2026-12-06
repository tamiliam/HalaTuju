"""Family list P1, review round 3: a member with no name is counted the same way on the stored side
and in the save, and NOT through the cleaner.

The profile door stores the member list as sent, and the live old profile page can save a member
with no occupation yet (``{'role': 'brother', 'occupation': ''}``); the cleaner would drop that row.
* Case a: a new-web save that ADDS a nameless member with no occupation is refused on every door
  (before the fix the profile door stored it and copied it to the open application).
* Case b: a stored nameless member with no occupation is an OLD member: the new web may fill in its
  occupation and send it back without a name.
All values are made up.
"""
import json

from django.test import SimpleTestCase, TestCase, override_settings

from apps.scholarship import family
from apps.scholarship.tests.factories import TEST_JWT_SECRET, make_application, make_student
from apps.scholarship.tests.test_family_old_web import _FamilyDoors

NO_OCCUPATION = [{'role': 'brother', 'occupation': ''}]          # what the old profile page can save
FILLED_IN = [{'role': 'brother', 'occupation': 'factory', 'name': ''}]
CASE_A = {'siblings_finished_tertiary': None, 'other_family_members': NO_OCCUPATION}
CASE_B = {'siblings_finished_tertiary': None, 'other_family_members': FILLED_IN}


class TestNamelessCount(SimpleTestCase):
    def test_an_added_member_with_no_occupation_needs_a_name(self):
        for label, members in (('empty occupation', NO_OCCUPATION),
                               ('blank name', [{'role': 'brother', 'occupation': '', 'name': ''}]),
                               ('no occupation key', [{'role': 'brother'}])):
            with self.subTest(members=label):
                self.assertEqual(family.new_member_name_error(members, []), family.MEMBER_NAME_MISSING)
                self.assertEqual(family.family_save_errors({'siblings_finished_tertiary': None,
                                                            'other_family_members': members}, None),
                                 {'other_family_members': [family.MEMBER_NAME_MISSING]})

    def test_a_stored_member_with_no_occupation_counts_as_old(self):
        self.assertEqual(family.new_member_name_error(FILLED_IN, NO_OCCUPATION), '')
        self.assertEqual(family.new_member_name_error(NO_OCCUPATION, NO_OCCUPATION), '')
        # A second nameless member is still an added one.
        self.assertEqual(family.new_member_name_error(FILLED_IN * 2, NO_OCCUPATION),
                         family.MEMBER_NAME_MISSING)

    def test_an_old_web_save_with_no_occupation_is_never_refused(self):
        self.assertEqual(family.family_save_errors({'other_family_members': NO_OCCUPATION}, None), {})


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestNamelessCountEveryDoor(_FamilyDoors, TestCase):
    def test_case_a_a_nameless_add_with_no_occupation_is_refused(self):
        for door in self.DOORS:
            with self.subTest(door=door):
                row = self._row(door)
                before = row.other_family_members
                code, row, body = self._save(door, row, dict(CASE_A))
                self.assertEqual(code, 400, body)
                self.assertEqual(json.loads(body)['other_family_members'], [family.MEMBER_NAME_MISSING])
                self.assertEqual(row.other_family_members, before)          # nothing saved

    def test_case_a_the_profile_door_copies_nothing_to_the_open_application(self):
        for door in ('profile_put', 'profile_sync'):
            with self.subTest(door=door):
                prof = make_student()
                app = make_application('shortlisted', cohort=self.cohort, student=prof)
                before = app.other_family_members
                code, _, body = self._save(door, prof, dict(CASE_A))
                self.assertEqual(code, 400, body)
                app.refresh_from_db()
                self.assertEqual(app.other_family_members, before)

    def test_case_b_an_old_member_with_no_occupation_may_stay_nameless(self):
        for door in self.DOORS:
            with self.subTest(door=door):
                row = self._row(door, other_family_members=NO_OCCUPATION)
                code, row, body = self._save(door, row, dict(CASE_B))
                self.assertEqual(code, 200, body)
                # Stored with its occupation, the blank name key not kept.
                self.assertEqual(row.other_family_members, [{'role': 'brother', 'occupation': 'factory'}])
