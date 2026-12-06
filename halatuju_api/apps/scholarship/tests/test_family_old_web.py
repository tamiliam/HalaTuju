"""Family list P1, review round 1: the web live before P1 keeps working, and moved out never counts
above finished.

* The member-name rule binds only a save from the NEW web (``family.is_new_family_client``: the
  payload carries the "finished" key, or a member entry carries a ``name`` key). An old web's save
  passes exactly as before P1, on every door: application details, profile PUT and profile sync.
* ``siblings_at_home`` subtracts at most the finished count, and a save that empties "finished"
  clears the moved-out count with it.
* ``household_size_confirm`` after a student confirm or an officer close: a version 1 row is never
  re-asked; a version 2 row follows the numbers as the sync's own rules say.
* A stale old page on a version 2 row (lead ruling, option A): its ``siblings_in_tertiary`` and
  member list are dropped on every door and through both two-way copies; its other edits still save.
All values are made up.
"""
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from apps.scholarship import family
from apps.scholarship.check2_confirms import _sync_household_size_confirm
from apps.scholarship.services import save_application_details
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_application, make_cohort, make_student,
)

OLD = [{'role': 'brother', 'occupation': 'factory'}]                # saved before names were asked
SISTER = {'role': 'sister', 'occupation': 'retail'}


def _split_row(**kw):
    row = dict(siblings_in_school=0, siblings_in_tertiary=0, siblings_finished_tertiary=0,
               siblings_finished_away=0, family_roster_version=2)
    row.update(kw)
    return type('Row', (), row)()


class TestNewClientRule(SimpleTestCase):
    def test_old_web_payloads_are_not_new_clients(self):
        for data in ({}, {'siblings_in_tertiary': 1}, {'other_family_members': OLD + [SISTER]},
                     {'other_family_members': 'not a list'}, {'other_family_members': ['x']}):
            with self.subTest(data=data):
                self.assertFalse(family.is_new_family_client(data))

    def test_the_finished_key_or_a_name_key_marks_a_new_client(self):
        for data in ({'siblings_finished_tertiary': None}, {'siblings_finished_tertiary': 0},
                     {'other_family_members': OLD + [{**SISTER, 'name': ''}]}):
            with self.subTest(data=data):
                self.assertTrue(family.is_new_family_client(data))

    def test_an_old_web_nameless_add_passes(self):
        self.assertEqual(family.family_save_errors({'other_family_members': OLD + [SISTER]},
                                                   _split_row(other_family_members=OLD)), {})

    def test_a_new_web_nameless_add_is_refused(self):
        stored = _split_row(other_family_members=OLD)
        for data in ({'other_family_members': [{**OLD[0], 'name': ''}, {**SISTER, 'name': ''}]},
                     {'siblings_finished_tertiary': 0, 'other_family_members': OLD + [SISTER]}):
            with self.subTest(data=data):
                self.assertEqual(family.family_save_errors(data, stored),
                                 {'other_family_members': [family.MEMBER_NAME_MISSING]})

    def test_a_new_web_named_add_passes_beside_old_nameless_members(self):
        data = {'other_family_members': [{**OLD[0], 'name': ''}, {**SISTER, 'name': 'Sample Name B'}]}
        self.assertEqual(family.family_save_errors(data, _split_row(other_family_members=OLD)), {})

    def test_the_split_check_runs_for_an_old_web_too(self):
        # A version 1 row: on a version 2 row an old web's split keys are dropped instead (below).
        stored = _split_row(siblings_finished_tertiary=1, family_roster_version=None)
        self.assertEqual(family.family_save_errors({'siblings_finished_away': 2}, stored),
                         {'siblings_finished_away': [family.SPLIT_AWAY_ERROR]})


class TestNamesCountedAfterCleaning(SimpleTestCase):
    def test_an_entry_the_cleaner_drops_needs_no_name(self):
        raw = [{'role': 'cousin', 'occupation': 'factory', 'name': ''}]     # unknown role: dropped
        self.assertEqual(family.new_member_name_error(raw), '')

    def test_a_dropped_stored_entry_does_not_cover_a_new_nameless_one(self):
        stored = [{'role': 'cousin', 'occupation': 'factory'}]
        self.assertEqual(family.new_member_name_error([{**SISTER, 'name': ''}], stored),
                         family.MEMBER_NAME_MISSING)

    def test_entries_past_the_cap_are_not_counted(self):
        named = [{**SISTER, 'name': 'Sample Name A'}] * family.MAX_OTHER_MEMBERS
        self.assertEqual(family.new_member_name_error(named + [{**SISTER, 'name': ''}]), '')

    def test_an_odd_role_is_dropped_not_an_error(self):
        self.assertEqual(family.clean_other_members([{'role': ['brother'], 'occupation': 'factory'},
                                                     {'role': 'brother', 'occupation': {}}]), [])


class TestTidyMemberNames(SimpleTestCase):
    def test_trims_caps_and_drops_a_blank_name_only(self):
        out = family.tidy_member_names([
            {'role': 'brother', 'occupation': 'factory', 'name': '  Sample Name A  ', 'extra': 1},
            {**SISTER, 'name': '   '}, {**SISTER, 'name': 'A' * 250}, dict(SISTER), 'odd'])
        self.assertEqual(out[0], {'role': 'brother', 'occupation': 'factory', 'name': 'Sample Name A',
                                  'extra': 1})
        self.assertEqual(out[1], SISTER)
        self.assertEqual(len(out[2]['name']), 200)
        self.assertEqual(out[3:], [SISTER, 'odd'])

    def test_a_non_list_is_returned_as_it_is(self):
        self.assertEqual(family.tidy_member_names('not a list'), 'not a list')


class TestMovedOutNeverAboveFinished(SimpleTestCase):
    def test_at_home_subtracts_at_most_finished(self):
        self.assertEqual(family.siblings_at_home(_split_row(siblings_in_school=1, siblings_in_tertiary=1,
                                                     siblings_finished_tertiary=None,
                                                     siblings_finished_away=2)), 2)
        self.assertEqual(family.siblings_at_home(_split_row(siblings_in_school=1, siblings_in_tertiary=1,
                                                     siblings_finished_tertiary=1,
                                                     siblings_finished_away=3)), 2)

    def test_emptying_finished_clears_moved_out(self):
        data = family.apply_split_marker({'siblings_finished_tertiary': None})
        self.assertEqual(data, {'siblings_finished_tertiary': None, 'siblings_finished_away': None})

    def test_finished_zero_resets_moved_out_to_zero(self):
        data = family.apply_split_marker({'siblings_finished_tertiary': 0})
        self.assertEqual((data['family_roster_version'], data['siblings_finished_away']), (2, 0))

    def test_an_unrelated_save_is_not_judged_on_an_odd_stored_row(self):
        bad = _split_row(siblings_finished_tertiary=1, siblings_finished_away=3)
        self.assertEqual(family.sibling_split_error({'siblings_in_school': 1}, bad), '')


#: A stored version 2 row whose "finished" a save will empty, and one already odd (moved out above
#: finished, as the bug could leave it).
SPLIT_ROW = dict(siblings_in_school=1, siblings_in_tertiary=1, siblings_finished_tertiary=2,
                 siblings_finished_away=2, family_roster_version=2)
ODD_ROW = dict(SPLIT_ROW, siblings_finished_tertiary=1, siblings_finished_away=3)


class _FamilyDoors:
    """The three doors. ``_save`` returns (status, the stored row, the body)."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort()

    DOORS = ('application', 'profile_put', 'profile_sync')

    def _row(self, door, **fields):
        prof = make_student(**fields)
        if door == 'application':
            return make_application('shortlisted', cohort=self.cohort, student=prof, **fields)
        return prof

    def _save(self, door, row, body):
        if door == 'application':
            r = authed_client(row.profile_id).patch(
                f'/api/v1/scholarship/applications/{row.pk}/', body, format='json')
        elif door == 'profile_put':
            r = authed_client(row.supabase_user_id).put('/api/v1/profile/', body, format='json')
        else:
            r = authed_client(row.supabase_user_id).post('/api/v1/profile/sync/', body, format='json')
        row.refresh_from_db()
        return r.status_code, row, r.content


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestEveryDoor(_FamilyDoors, TestCase):
    """The same cases on the three doors."""

    def test_an_old_web_nameless_add_is_accepted(self):
        for door in self.DOORS:
            with self.subTest(door=door):
                code, row, body = self._save(door, self._row(door, other_family_members=OLD),
                                             {'other_family_members': OLD + [SISTER]})
                self.assertEqual(code, 200, body)
                self.assertEqual(len(row.other_family_members), 2)

    def test_a_new_web_nameless_add_is_refused(self):
        for door in self.DOORS:
            for payload in ({'other_family_members': [{**OLD[0], 'name': ''}, {**SISTER, 'name': ''}]},
                            {'siblings_finished_tertiary': 0, 'other_family_members': OLD + [SISTER]}):
                with self.subTest(door=door, payload=payload):
                    code, row, body = self._save(door, self._row(door, other_family_members=OLD), payload)
                    self.assertEqual(code, 400, body)
                    self.assertEqual(row.other_family_members, OLD)          # nothing saved

    def test_a_new_web_named_add_is_accepted_beside_old_nameless_members(self):
        payload = {'other_family_members': [{**OLD[0], 'name': ''},
                                            {**SISTER, 'name': '  Sample Name B  '}]}
        for door in self.DOORS:
            with self.subTest(door=door):
                code, row, body = self._save(door, self._row(door, other_family_members=OLD), payload)
                self.assertEqual(code, 200, body)
                # Stored trimmed, the blank name key not kept (the profile door tidies like the cleaner).
                self.assertEqual(row.other_family_members, [OLD[0], {**SISTER, 'name': 'Sample Name B'}])

    def test_the_profile_door_caps_a_name_and_keeps_the_rest_as_sent(self):
        for door in ('profile_put', 'profile_sync'):
            with self.subTest(door=door):
                member = {**SISTER, 'name': 'A' * 250, 'occupation_other': 'kept as sent'}
                code, row, body = self._save(door, self._row(door), {'other_family_members': [member]})
                self.assertEqual(code, 200, body)
                self.assertEqual(row.other_family_members,
                                 [{**SISTER, 'name': 'A' * 200, 'occupation_other': 'kept as sent'}])

    def test_emptying_finished_clears_moved_out(self):
        for door in self.DOORS:
            with self.subTest(door=door):
                code, row, body = self._save(door, self._row(door, **SPLIT_ROW),
                                             {'siblings_finished_tertiary': None})
                self.assertEqual(code, 200, body)
                self.assertEqual((row.siblings_finished_tertiary, row.siblings_finished_away), (None, None))
                self.assertEqual(family.siblings_at_home(row), 2)            # school 1 + now 1

    def test_the_profile_door_copies_the_cleared_count_to_the_open_application(self):
        prof = make_student(**SPLIT_ROW)
        app = make_application('shortlisted', cohort=self.cohort, student=prof, **SPLIT_ROW)
        code, _, body = self._save('profile_put', prof, {'siblings_finished_tertiary': None})
        self.assertEqual(code, 200, body)
        app.refresh_from_db()
        self.assertEqual((app.siblings_finished_tertiary, app.siblings_finished_away), (None, None))

    def test_an_odd_stored_row_counts_moved_out_up_to_finished_and_saves(self):
        for door in self.DOORS:
            with self.subTest(door=door):
                code, row, body = self._save(door, self._row(door, **ODD_ROW), {'siblings_in_school': 2})
                self.assertEqual(code, 200, body)
                self.assertEqual(family.siblings_at_home(row), 3)            # 2 + 1 + 1 - min(3, 1)


#: A version 2 row with named members: school 0, now studying 1, finished 2, moved out 0 (home 3).
NAMED_MEMBERS = [{**OLD[0], 'name': 'Sample Name A'}, {**SISTER, 'name': 'Sample Name B'}]
STALE_SPLIT_ROW = dict(siblings_in_school=0, siblings_in_tertiary=1, siblings_finished_tertiary=2,
                       siblings_finished_away=0, family_roster_version=2,
                       other_family_members=NAMED_MEMBERS)
#: What the live old web resends for the members: nameless, shorter, empty.
OLD_PAGE_MEMBER_LISTS = (OLD + [SISTER], OLD, [])


def _split_of(row):
    return (row.siblings_in_tertiary, row.siblings_finished_tertiary, row.siblings_finished_away,
            row.family_roster_version)


class TestStaleOldPageRule(SimpleTestCase):
    def test_an_old_page_loses_the_split_and_members_on_a_version_2_row(self):
        data = {'siblings_in_tertiary': 3, 'siblings_finished_away': 1, 'siblings_in_school': 1,
                'other_family_members': OLD, 'family_context': 'Sample text'}
        self.assertEqual(family.family_save_errors(data, _split_row(other_family_members=NAMED_MEMBERS)), {})
        self.assertEqual(data, {'siblings_in_school': 1, 'family_context': 'Sample text'})

    def test_an_old_page_on_a_version_1_row_or_a_new_row_keeps_its_payload(self):
        # The label is plain text: the parallel test runner cannot send a row object between its workers.
        for label, stored in (('version 1 row', _split_row(family_roster_version=None)), ('new row', None)):
            data = {'siblings_in_tertiary': 3, 'other_family_members': OLD}
            with self.subTest(stored=label):
                self.assertEqual(family.family_save_errors(data, stored), {})
                self.assertEqual(data, {'siblings_in_tertiary': 3, 'other_family_members': OLD})

    def test_a_new_page_on_a_version_2_row_keeps_its_payload(self):
        data = {'siblings_finished_tertiary': 2, 'siblings_in_tertiary': 3,
                'other_family_members': NAMED_MEMBERS[:1]}
        kept = dict(data)
        self.assertEqual(family.family_save_errors(kept, _split_row(other_family_members=NAMED_MEMBERS)), {})
        self.assertEqual(kept, data)

    def test_the_copy_skips_the_split_and_members_only_for_an_old_page_onto_version_2(self):
        old, new = {'siblings_in_school': 1}, {'siblings_finished_tertiary': 2}
        fields = family.roster_fields_to_copy(old, _split_row())
        self.assertFalse(set(fields) & set(family.SPLIT_KEYS))
        self.assertIn('siblings_in_school', fields)
        self.assertIn('father_occupation', fields)
        self.assertEqual(family.roster_fields_to_copy(old, _split_row(family_roster_version=None)),
                         family.PROFILE_FAMILY_FIELDS)
        self.assertEqual(family.roster_fields_to_copy(new, _split_row()), family.PROFILE_FAMILY_FIELDS)


#: A field outside the family list, per door, that the same old-page save must still store.
OTHER_FIELD = {'application': ('family_context', 'Sample story text'),
               'profile_put': ('city', 'Sample Town'), 'profile_sync': ('city', 'Sample Town')}


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestStaleOldPageDoors(_FamilyDoors, TestCase):
    """The live old web (384586c6c) resends ``siblings_in_tertiary`` and a nameless member list on
    EVERY save. On a version 2 row those are ignored; everything else in the save goes through."""

    def test_the_split_and_names_stay_and_the_rest_saves(self):
        for door in self.DOORS:
            field, value = OTHER_FIELD[door]
            for members in OLD_PAGE_MEMBER_LISTS:
                body = {'siblings_in_tertiary': 3, 'siblings_in_school': 1,
                        'other_family_members': members, field: value}
                with self.subTest(door=door, members=members):
                    code, row, content = self._save(door, self._row(door, **STALE_SPLIT_ROW), body)
                    self.assertEqual(code, 200, content)
                    self.assertEqual(_split_of(row), (1, 2, 0, 2))
                    self.assertEqual(row.other_family_members, NAMED_MEMBERS)
                    self.assertEqual(row.siblings_in_school, 1)              # saved
                    self.assertEqual(getattr(row, field), value)             # saved
                    self.assertEqual(family.siblings_at_home(row), 4)        # 1 + 1 + 2 - 0

    def test_an_old_page_tertiary_does_not_raise_the_count(self):
        for door in self.DOORS:
            with self.subTest(door=door):
                code, row, content = self._save(door, self._row(door, **STALE_SPLIT_ROW),
                                                {'siblings_in_tertiary': 3})
                self.assertEqual(code, 200, content)
                self.assertEqual(family.siblings_at_home(row), 3)            # not 5

    def test_the_application_door_leaves_a_version_2_profile_split_and_names(self):
        prof = make_student(**STALE_SPLIT_ROW)
        app = make_application('shortlisted', cohort=self.cohort, student=prof,
                               siblings_in_tertiary=1, other_family_members=OLD)       # version 1
        code, app, content = self._save('application', app, {
            'siblings_in_tertiary': 3, 'siblings_in_school': 2, 'other_family_members': OLD + [SISTER]})
        self.assertEqual(code, 200, content)
        self.assertEqual((app.siblings_in_tertiary, len(app.other_family_members)), (3, 2))   # as before
        prof.refresh_from_db()
        self.assertEqual(_split_of(prof), (1, 2, 0, 2))
        self.assertEqual(prof.other_family_members, NAMED_MEMBERS)
        self.assertEqual(prof.siblings_in_school, 2)                                 # copied

    def test_the_profile_copy_leaves_a_version_2_application_split_and_names(self):
        prof = make_student(siblings_in_tertiary=1, other_family_members=OLD)           # version 1
        app = make_application('shortlisted', cohort=self.cohort, student=prof, **STALE_SPLIT_ROW)
        code, prof, content = self._save('profile_put', prof, {
            'siblings_in_tertiary': 3, 'siblings_in_school': 2, 'other_family_members': OLD + [SISTER]})
        self.assertEqual(code, 200, content)
        self.assertEqual((prof.siblings_in_tertiary, len(prof.other_family_members)), (3, 2))  # as before
        app.refresh_from_db()
        self.assertEqual(_split_of(app), (1, 2, 0, 2))
        self.assertEqual(app.other_family_members, NAMED_MEMBERS)
        self.assertEqual(app.siblings_in_school, 2)                                  # copied

    def test_an_old_page_on_a_version_1_row_saves_as_before(self):
        for door in self.DOORS:
            with self.subTest(door=door):
                code, row, content = self._save(
                    door, self._row(door, siblings_in_tertiary=1, other_family_members=NAMED_MEMBERS),
                    {'siblings_in_tertiary': 3, 'other_family_members': OLD})
                self.assertEqual(code, 200, content)
                self.assertEqual((row.siblings_in_tertiary, row.family_roster_version), (3, None))
                self.assertEqual(row.other_family_members, OLD)

    def test_a_new_page_on_a_version_2_row_saves_as_sent(self):
        for door in self.DOORS:
            with self.subTest(door=door):
                code, row, content = self._save(door, self._row(door, **STALE_SPLIT_ROW), {
                    'siblings_finished_tertiary': 2, 'siblings_in_tertiary': 3,
                    'other_family_members': NAMED_MEMBERS[:1]})
                self.assertEqual(code, 200, content)
                self.assertEqual((row.siblings_in_tertiary, row.siblings_finished_tertiary), (3, 2))
                self.assertEqual(row.other_family_members, NAMED_MEMBERS[:1])


class TestSizeConfirmAfterAnAnswer(TestCase):
    """``household_size_confirm`` once the student confirmed it or an officer closed it."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort()

    def _submitted(self, size, **fields):
        prof = make_student(household_size=size)
        return make_application('profile_complete', cohort=self.cohort, student=prof,
                                profile_completed_at=timezone.now(), father_occupation='driver',
                                mother_occupation='homemaker', other_family_members=[],
                                siblings_in_school=0, **fields)

    def _sync(self, app):
        app.refresh_from_db()
        existing = {r.code: r for r in app.resolution_items.filter(source='check2')}
        return _sync_household_size_confirm(app, existing, timezone.now())

    def _asked_then_closed(self, size, by, **fields):
        app = self._submitted(size, **fields)
        self.assertTrue(self._sync(app))
        app.resolution_items.filter(code='household_size_confirm').update(
            status='resolved', resolved_by=by, resolved_at=timezone.now())
        return app

    def _item(self, app):
        return app.resolution_items.get(code='household_size_confirm')

    def test_version_1_is_not_re_asked_after_a_student_confirm(self):
        app = self._asked_then_closed(3, 'student', siblings_in_tertiary=1)         # 4 > 3
        save_application_details(app, {'siblings_in_school': 0, 'siblings_in_tertiary': 1})
        self.assertFalse(self._sync(app))
        self.assertIsNone(app.family_roster_version)
        self.assertEqual((self._item(app).status, self._item(app).resolved_by), ('resolved', 'student'))

    def test_version_1_is_not_re_asked_after_an_officer_close(self):
        app = self._asked_then_closed(3, 'officer@example.org', siblings_in_tertiary=1)
        save_application_details(app, {'siblings_in_tertiary': 2})                  # now 5 > 3
        self.assertFalse(self._sync(app))
        self.assertEqual(self._item(app).resolved_by, 'officer@example.org')

    def test_version_2_with_new_numbers_re_asks_after_a_student_confirm(self):
        app = self._asked_then_closed(3, 'student', siblings_in_tertiary=2)         # 5 > 3
        save_application_details(app, {'siblings_in_tertiary': 0, 'siblings_finished_tertiary': 2,
                                        'siblings_finished_away': 1})                # 4 > 3
        self.assertTrue(self._sync(app))
        item = self._item(app)
        self.assertEqual(item.status, 'open')
        self.assertEqual((item.params['described'], item.params['size']), (4, 3))
        self.assertEqual(item.params['last_confirmed_described'], 5)

    def test_version_2_without_an_over_count_keeps_the_student_answer(self):
        app = self._asked_then_closed(3, 'student', siblings_in_tertiary=1)         # 4 > 3
        save_application_details(app, {'siblings_in_tertiary': 0, 'siblings_finished_tertiary': 1,
                                        'siblings_finished_away': 1})                # 3, no over-count
        self.assertFalse(self._sync(app))
        self.assertEqual((self._item(app).status, self._item(app).resolved_by), ('resolved', 'student'))

    def test_version_2_never_re_opens_an_officer_close(self):
        app = self._asked_then_closed(3, 'officer@example.org', siblings_in_tertiary=2)
        save_application_details(app, {'siblings_in_tertiary': 0, 'siblings_finished_tertiary': 2,
                                        'siblings_finished_away': 1})
        self.assertFalse(self._sync(app))
        self.assertEqual((self._item(app).status, self._item(app).resolved_by),
                         ('resolved', 'officer@example.org'))

    def _split_submitted(self):
        # Household 6 = parents 2 + the student + at home 3 (school 0, now 1, finished 2, moved 0).
        return self._submitted(6, siblings_in_tertiary=1, siblings_finished_tertiary=2,
                               siblings_finished_away=0, family_roster_version=2)

    def test_an_old_page_tertiary_does_not_raise_the_size_ask(self):
        app = self._split_submitted()
        data = {'siblings_in_tertiary': 3, 'other_family_members': []}    # the old page's resend
        self.assertEqual(family.family_save_errors(data, app), {})          # the door's rule, then
        save_application_details(app, data)                                 # the door's save
        app.refresh_from_db()
        self.assertEqual(family.siblings_at_home(app), 3)                  # not 5
        self.assertFalse(self._sync(app))

    def test_without_the_rule_the_same_resend_would_raise_it(self):
        # Pins that the case above is sensitive: the raw resend makes home 5, described 8 > 6.
        app = self._split_submitted()
        save_application_details(app, {'siblings_in_tertiary': 3})
        self.assertTrue(self._sync(app))
