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
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_application, make_cohort, make_shortlistable_student,
    make_student)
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

    def test_a_client_sent_roster_version_is_ignored(self):
        # Only the server sets the version (when the finished count is sent); a version the
        # browser sends is dropped on the application door and on the profile door.
        for door in ('application', 'profile_put'):
            for stored, sent in ((None, 2), (2, 1)):
                with self.subTest(door=door, stored=stored, sent=sent):
                    split = {'siblings_finished_tertiary': 0, 'siblings_finished_away': 0} if stored else {}
                    row = self._row(door, family_roster_version=stored, **split)
                    code, row, body = self._save(door, row, {'family_roster_version': sent,
                                                             'siblings_in_school': 1})
                    self.assertEqual(code, 200, body)
                    self.assertEqual(row.siblings_in_school, 1)
                    self.assertEqual(row.family_roster_version, stored)

    def test_a_client_sent_roster_version_is_ignored_at_the_sync_door(self):
        # P2 review round 1 (doors): the third door, the login-time profile sync.
        for stored, sent in ((None, 2), (2, 1)):
            with self.subTest(stored=stored, sent=sent):
                split = {'siblings_finished_tertiary': 0, 'siblings_finished_away': 0} if stored else {}
                row = self._row('profile_sync', family_roster_version=stored, **split)
                code, row, body = self._save('profile_sync', row, {'family_roster_version': sent,
                                                                   'siblings_in_school': 1})
                self.assertEqual(code, 200, body)
                self.assertEqual(row.siblings_in_school, 1)
                self.assertEqual(row.family_roster_version, stored)


#: P2 review round 1 (doors): six stored members saved with no name (old ones), and the four hand-made
#: new-web additions that were let through before (an odd-case role, a padded role, an unknown role,
#: a 7th row with a job). Every one is now counted as an added member with no name.
SIX_OLD = [{'role': 'brother', 'occupation': 'factory'}, {'role': 'sister', 'occupation': 'retail'}] * 3
ADDED = (('odd case', {'role': 'Brother', 'name': ''}),
         ('padded role', {'role': ' brother'}),
         ('unknown role', {'role': 'cousin', 'occupation': 'factory', 'name': ''}),
         ('7th row earning', {'role': 'brother', 'occupation': 'factory', 'name': ''}))


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestEveryNamelessRowCounted(_FamilyDoors, TestCase):
    def _payload(self, added):
        return {'siblings_finished_tertiary': None, 'other_family_members': SIX_OLD + [added]}

    def test_the_profile_put_refuses_and_copies_nothing(self):
        for label, added in ADDED:
            with self.subTest(added=label):
                prof = make_student(other_family_members=SIX_OLD)
                app = make_application('shortlisted', cohort=self.cohort, student=prof,
                                       other_family_members=SIX_OLD)
                code, prof, body = self._save('profile_put', prof, self._payload(added))
                self.assertEqual(code, 400, body)
                self.assertEqual(json.loads(body), {'other_family_members': [family.MEMBER_NAME_MISSING]})
                self.assertEqual(prof.other_family_members, SIX_OLD)
                app.refresh_from_db()
                self.assertEqual(app.other_family_members, SIX_OLD)

    def test_the_application_patch_refuses_with_member_name_missing(self):
        for label, added in ADDED:
            with self.subTest(added=label):
                app = self._row('application', other_family_members=SIX_OLD)
                code, app, body = self._save('application', app, self._payload(added))
                self.assertEqual(code, 400, body)
                self.assertEqual(json.loads(body), {'other_family_members': [family.MEMBER_NAME_MISSING]})
                self.assertEqual(app.other_family_members, SIX_OLD)

    def test_seven_stored_nameless_rows_may_be_saved_back(self):
        seven = SIX_OLD + [{'role': 'brother', 'occupation': 'factory'}]
        for label, members in (('unchanged', seven), ('reordered', seven[::-1]),
                               ('one deleted', seven[1:])):
            with self.subTest(save=label):
                prof = make_student(other_family_members=seven)
                code, prof, body = self._save('profile_put', prof, {
                    'siblings_finished_tertiary': None, 'other_family_members': members})
                self.assertEqual(code, 200, body)
                self.assertEqual(prof.other_family_members, members)


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestApplyPrefillCarriesTheSplit(TestCase):
    def test_the_new_application_gets_version_2_and_the_split(self):
        cohort = make_cohort(is_open=True, is_active=True)
        prof = make_shortlistable_student(
            father_name='Sample Name A', father_occupation='factory',
            mother_name='Sample Name B', mother_occupation='homemaker',
            siblings_in_school=1, siblings_in_tertiary=0, siblings_finished_tertiary=2,
            siblings_finished_away=1, family_roster_version=2)
        r = authed_client(prof).post('/api/v1/scholarship/applications/', {
            'household_income': 2500, 'receives_str': True, 'consent_to_contact': True,
            'programme_code': cohort.programme.code}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        app = ScholarshipApplication.objects.get(profile=prof)
        self.assertEqual((app.family_roster_version, app.siblings_finished_tertiary,
                          app.siblings_finished_away), (2, 2, 1))
        self.assertEqual((app.father_name, app.siblings_in_school), ('Sample Name A', 1))
