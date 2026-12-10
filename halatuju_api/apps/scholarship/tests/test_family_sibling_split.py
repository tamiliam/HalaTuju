"""Family list P1 (API): the sibling split with a moved-out count, and named family members.

Version 1 rows (``family_roster_version`` absent or 1) keep today's meaning: ``siblings_in_tertiary``
is "in college now or before" and every counted sibling is at home. A save that carries the new
"finished" count marks the row version 2: ``siblings_in_tertiary`` is then "now", the finished
siblings count for first-in-family, and the ones who moved out are NOT in the household (owner).
All values are made up.
"""
from types import SimpleNamespace
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.scholarship import check2_queries, family
from apps.scholarship.anomaly_engine import sibling_tertiary_count
from apps.scholarship.check2_confirms import _sync_household_size_confirm
from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.income_engine import gaps as gaps_mod
from apps.scholarship.income_engine.followups import household_roster_undercount
from apps.scholarship.income_engine.household import _described_household_count
from apps.scholarship.income_engine.occupation import sibling_tertiary_funding_unknown
from apps.scholarship.services import save_application_details
from apps.scholarship.services.completeness import _family_done
from apps.scholarship.submission_review import build_facts_ledger
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, auth_token, make_application, make_cohort, make_student,
)


def _row(**kw):
    base = dict(siblings_in_school=None, siblings_in_tertiary=None, siblings_finished_tertiary=None,
                siblings_finished_away=None, family_roster_version=None)
    base.update(kw)
    return SimpleNamespace(**base)


def _v2(school=0, now=0, finished=0, away=0, **kw):
    return _row(siblings_in_school=school, siblings_in_tertiary=now, siblings_finished_tertiary=finished,
                siblings_finished_away=away, family_roster_version=2, **kw)


class TestCounts(SimpleTestCase):
    def test_version_1_at_home_is_school_plus_tertiary_as_before(self):
        self.assertEqual(family.siblings_at_home(_row(siblings_in_school=2, siblings_in_tertiary=1)), 3)
        self.assertEqual(family.siblings_at_home(_row(siblings_in_school=2, siblings_in_tertiary=1,
                                                      family_roster_version=1)), 3)
        self.assertEqual(family.siblings_at_home(_row()), 0)       # None reads as 0

    def test_version_1_ignores_split_columns_even_when_set(self):
        r = _row(siblings_in_school=1, siblings_in_tertiary=1, siblings_finished_tertiary=3,
                 siblings_finished_away=3)
        self.assertEqual(family.siblings_at_home(r), 2)
        self.assertEqual(family.finished_tertiary(r), 0)
        self.assertEqual(family.tertiary_ever(r), 1)

    def test_version_2_at_home_leaves_out_the_moved_out(self):
        self.assertEqual(family.siblings_at_home(_v2(school=2, now=1, finished=2, away=1)), 4)
        self.assertEqual(family.siblings_at_home(_v2(school=0, now=0, finished=1, away=1)), 0)
        self.assertEqual(family.siblings_at_home(_v2(school=1, now=0, finished=1, away=0)), 2)

    def test_version_2_at_home_never_below_zero(self):
        # A bad stored row (moved out above the total) cannot make a negative head count.
        self.assertEqual(family.siblings_at_home(_v2(school=0, now=0, finished=0, away=3)), 0)

    def test_tertiary_ever_counts_finished_moved_out_or_not(self):
        self.assertEqual(family.tertiary_ever(_v2(now=1, finished=2, away=2)), 3)
        self.assertEqual(family.tertiary_ever(_v2(now=0, finished=0)), 0)


class TestVersionMarker(SimpleTestCase):
    def test_a_save_with_finished_is_version_2_and_away_defaults_to_0(self):
        data = family.apply_split_marker({'siblings_finished_tertiary': 1})
        self.assertEqual(data['family_roster_version'], 2)
        self.assertEqual(data['siblings_finished_away'], 0)

    def test_a_given_away_is_kept(self):
        data = family.apply_split_marker({'siblings_finished_tertiary': 2, 'siblings_finished_away': 1})
        self.assertEqual(data['siblings_finished_away'], 1)

    def test_a_save_without_finished_leaves_the_version(self):
        for data in ({'siblings_in_tertiary': 1}, {'siblings_finished_tertiary': None}, {}):
            with self.subTest(data=data):
                self.assertNotIn('family_roster_version', family.apply_split_marker(dict(data)))


class TestSplitValidation(SimpleTestCase):
    def test_away_above_finished_is_refused(self):
        self.assertEqual(family.sibling_split_error(
            {'siblings_finished_tertiary': 1, 'siblings_finished_away': 2}), family.SPLIT_AWAY_ERROR)

    def test_away_below_zero_is_refused(self):
        self.assertEqual(family.sibling_split_error(
            {'siblings_finished_tertiary': 1, 'siblings_finished_away': -1}), family.SPLIT_AWAY_ERROR)

    def test_away_missing_means_zero(self):
        self.assertEqual(family.sibling_split_error({'siblings_finished_tertiary': 0}), '')

    def test_reads_the_stored_row_for_the_missing_half(self):
        stored = _v2(finished=1, away=1)
        self.assertEqual(family.sibling_split_error({'siblings_finished_away': 2}, stored),
                         family.SPLIT_AWAY_ERROR)
        # A new "finished" with no "moved out" resets moved out to 0, so a lower finished passes.
        self.assertEqual(family.sibling_split_error({'siblings_finished_tertiary': 0}, stored), '')
        self.assertEqual(family.sibling_split_error({}, stored), '')


class TestMemberNames(SimpleTestCase):
    def test_a_new_nameless_member_is_refused(self):
        self.assertEqual(family.new_member_name_error([{'role': 'brother', 'occupation': 'factory'}]),
                         family.MEMBER_NAME_MISSING)

    def test_an_old_nameless_member_still_passes(self):
        old = [{'role': 'brother', 'occupation': 'factory'}]
        self.assertEqual(family.new_member_name_error(old, old), '')
        grown = old + [{'role': 'sister', 'occupation': 'retail', 'name': 'Sample Name B'}]
        self.assertEqual(family.new_member_name_error(grown, old), '')
        twice = old + [{'role': 'sister', 'occupation': 'retail'}]
        self.assertEqual(family.new_member_name_error(twice, old), family.MEMBER_NAME_MISSING)

    def test_a_number_for_a_name_is_refused(self):
        self.assertEqual(family.new_member_name_error(
            [{'role': 'brother', 'occupation': 'factory', 'name': '030303140000'}]), family.MEMBER_NAME_BAD)

    def test_a_named_member_and_odd_shapes_pass(self):
        self.assertEqual(family.new_member_name_error(
            [{'role': 'brother', 'occupation': 'factory', 'name': 'Sample Name A'}]), '')
        self.assertEqual(family.new_member_name_error('not a list'), '')

    def test_the_cleaner_keeps_the_name(self):
        out = family.clean_other_members([
            {'role': 'brother', 'occupation': 'factory', 'name': '  Sample Name A  '},
            {'role': 'sister', 'occupation': 'retail'},
            {'role': 'sister', 'occupation': 'retail', 'name': 'A' * 250}])
        self.assertEqual(out[0], {'role': 'brother', 'occupation': 'factory', 'name': 'Sample Name A'})
        self.assertEqual(out[1], {'role': 'sister', 'occupation': 'retail'})
        self.assertEqual(len(out[2]['name']), 200)


class TestReaders(SimpleTestCase):
    def _home(self, **kw):
        return _v2(father_occupation='driver', mother_occupation='homemaker', other_family_members=[], **kw)

    def test_described_count_version_1_is_unchanged(self):
        app = _row(father_occupation='driver', mother_occupation='homemaker', other_family_members=[],
                   siblings_in_school=1, siblings_in_tertiary=1)
        self.assertEqual(_described_household_count(app), 5)    # student + 2 parents + 2 siblings

    def test_described_count_version_2_drops_one_who_moved_out(self):
        stayed = self._home(school=1, now=0, finished=1, away=0)
        left = self._home(school=1, now=0, finished=1, away=1)
        self.assertEqual(_described_household_count(stayed), 5)
        self.assertEqual(_described_household_count(left), 4)

    def test_funding_ask_not_raised_for_finished_only_on_version_2(self):
        self.assertFalse(sibling_tertiary_funding_unknown(_v2(now=0, finished=2, away=1)))
        self.assertTrue(sibling_tertiary_funding_unknown(_v2(now=1, finished=0)))
        self.assertTrue(sibling_tertiary_funding_unknown(_row(siblings_in_tertiary=1)))   # version 1

    def test_rule_d_reads_now_on_version_2(self):
        rule = gaps_mod._studying_sibling_on_other
        self.assertFalse(rule(_v2(school=0, now=0, finished=1), 'brother', ['other']))
        self.assertTrue(rule(_v2(school=0, now=1, finished=0), 'brother', ['other']))
        self.assertTrue(rule(_row(siblings_in_school=0, siblings_in_tertiary=1), 'brother', ['other']))

    def test_anomaly_count_is_tertiary_ever(self):
        app = _v2(now=0, finished=1, away=1, siblings_studying_count=None)
        self.assertEqual(sibling_tertiary_count(app), 1)
        legacy = _row(siblings_studying_count=0)
        self.assertEqual(sibling_tertiary_count(legacy), 0)       # the legacy fallback is kept


class _Db(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort()

    def _app(self, stage='shortlisted', size=None, **fields):
        prof = make_student(**({'household_size': size} if size else {}))
        return make_application(stage, cohort=self.cohort, student=prof, **fields)


class TestFirstInFamily(_Db):
    def test_finished_and_moved_out_sibling_is_not_first_in_family(self):
        app = self._app(father_occupation='driver')
        save_application_details(app, {'siblings_in_school': 0, 'siblings_in_tertiary': 0,
                                        'siblings_finished_tertiary': 1, 'siblings_finished_away': 1})
        app.refresh_from_db()
        self.assertEqual(app.family_roster_version, 2)
        self.assertFalse(app.first_in_family)
        self.assertEqual(family.siblings_at_home(app), 0)

    def test_submission_review_does_not_verify_it(self):
        app = self._app(first_in_family=True, siblings_in_school=0, siblings_in_tertiary=0,
                        siblings_finished_tertiary=1, siblings_finished_away=1, family_roster_version=2)
        led = {r['claim']: r for r in build_facts_ledger(app)}
        self.assertEqual(led['first_in_family']['verification'], 'unverified')

    def test_a_version_1_save_stays_version_1(self):
        app = self._app(father_occupation='driver')
        save_application_details(app, {'siblings_in_school': 1, 'siblings_in_tertiary': 1})
        app.refresh_from_db()
        self.assertIsNone(app.family_roster_version)
        self.assertFalse(app.first_in_family)


class TestCompleteness(_Db):
    def _filled(self, **kw):
        return self._app(profile_completed_at=None, father_name='Sample Name A', father_occupation='driver',
                         mother_name='Sample Name B', mother_occupation='homemaker',
                         siblings_in_school=0, siblings_in_tertiary=0, **kw)

    def test_version_1_needs_no_finished_answer(self):
        self.assertTrue(_family_done(self._filled()))

    def test_version_2_needs_the_finished_answer(self):
        self.assertFalse(_family_done(self._filled(family_roster_version=2)))
        self.assertTrue(_family_done(self._filled(family_roster_version=2, siblings_finished_tertiary=0)))


class TestHouseholdAsks(_Db):
    def _submitted(self, size, **fields):
        return self._app('profile_complete', size=size, profile_completed_at=timezone.now(),
                         father_occupation='driver', mother_occupation='homemaker',
                         other_family_members=[], siblings_in_school=0, **fields)

    def test_size_confirm_closes_when_version_2_moves_a_sibling_out(self):
        app = self._submitted(3, siblings_in_tertiary=1)           # version 1: described 4 > 3
        existing = {r.code: r for r in app.resolution_items.filter(source='check2')}
        self.assertTrue(_sync_household_size_confirm(app, existing, timezone.now()))
        save_application_details(app, {'siblings_in_tertiary': 0, 'siblings_finished_tertiary': 1,
                                        'siblings_finished_away': 1})
        app.refresh_from_db()
        existing = {r.code: r for r in app.resolution_items.filter(source='check2')}
        _sync_household_size_confirm(app, existing, timezone.now())
        item = app.resolution_items.get(code='household_size_confirm')
        self.assertEqual((item.status, item.resolved_by), ('resolved', 'system'))

    def test_roster_undercount_is_raised_exactly_once(self):
        app = self._submitted(4, siblings_in_tertiary=0, siblings_finished_tertiary=1,
                              siblings_finished_away=1, family_roster_version=2)   # described 3 < 4
        self.assertEqual(household_roster_undercount(app), {'described': 3, 'size': 4})
        asks = app.resolution_items.filter(code='household_roster_undercount')
        # A cap high enough that no other ask can crowd this one out: the count is the rule's own.
        with mock.patch.object(check2_queries, 'max_clarify', return_value=99):
            sync_check2_queries(app)
            self.assertEqual(asks.count(), 1)
            self.assertEqual(asks.get().status, 'open')
            sync_check2_queries(app)
            self.assertEqual(asks.count(), 1)
            asks.update(status='resolved', resolved_by='student', resolved_at=timezone.now())
            sync_check2_queries(app)                     # an answered clarify is never re-asked
        self.assertEqual(asks.count(), 1)
        self.assertEqual(asks.get().status, 'resolved')


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestDoors(_Db):
    def _client(self, uid):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(uid)}')
        return c

    def _patch(self, app, body):
        return self._client(app.profile_id).patch(
            f'/api/v1/scholarship/applications/{app.pk}/', body, format='json')

    def test_application_door_refuses_away_above_finished(self):
        app = self._app()
        r = self._patch(app, {'siblings_finished_tertiary': 1, 'siblings_finished_away': 2})
        self.assertEqual(r.status_code, 400, r.content)
        self.assertIn('siblings_finished_away', r.json())
        r = self._patch(app, {'siblings_finished_tertiary': 1, 'siblings_finished_away': -1})
        self.assertEqual(r.status_code, 400, r.content)

    def test_application_door_marks_version_2_and_defaults_away(self):
        app = self._app()
        r = self._patch(app, {'siblings_finished_tertiary': 2})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.data['family_roster_version'], r.data['siblings_finished_away']), (2, 0))

    def test_application_door_names_on_a_new_web_save(self):
        app = self._app(other_family_members=[{'role': 'brother', 'occupation': 'factory'}])
        old = [{'role': 'brother', 'occupation': 'factory'}]
        self.assertEqual(self._patch(app, {'other_family_members': old}).status_code, 200)
        # A new-web save (it carries the "finished" key) that adds a nameless member is refused.
        r = self._patch(app, {'siblings_finished_tertiary': None,
                              'other_family_members': [{**old[0], 'name': ''},
                                                       {'role': 'sister', 'occupation': 'retail', 'name': ''}]})
        self.assertEqual(r.status_code, 400, r.content)
        self.assertIn('other_family_members', r.json())
        named = old + [{'role': 'sister', 'occupation': 'retail', 'name': 'Sample Name B'}]
        r = self._patch(app, {'siblings_finished_tertiary': None, 'other_family_members': named})
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.other_family_members[1]['name'], 'Sample Name B')

    def _put(self, prof, body):
        return self._client(prof.supabase_user_id).put('/api/v1/profile/', body, format='json')

    def test_profile_door_checks_split_and_names_on_a_new_web_save(self):
        prof = make_student()
        r = self._put(prof, {'siblings_finished_tertiary': 1, 'siblings_finished_away': 2})
        self.assertEqual(r.status_code, 400, r.content)
        r = self._put(prof, {'siblings_finished_tertiary': None,         # a new-web save
                             'other_family_members': [{'role': 'brother', 'occupation': 'factory',
                                                       'name': ''}]})
        self.assertEqual(r.status_code, 400, r.content)
        r = self._put(prof, {'siblings_finished_tertiary': 1})
        self.assertEqual(r.status_code, 200, r.content)
        prof.refresh_from_db()
        self.assertEqual((prof.family_roster_version, prof.siblings_finished_away), (2, 0))
        got = self._client(prof.supabase_user_id).get('/api/v1/profile/').data
        self.assertEqual(got['family_roster_version'], 2)
        self.assertEqual(got['siblings_finished_tertiary'], 1)

    def _filled(self, **kw):
        return self._app(profile_completed_at=None, father_name='Sample Name A', father_occupation='driver',
                         mother_name='Sample Name B', mother_occupation='homemaker',
                         siblings_in_school=0, siblings_in_tertiary=0, **kw)

    def test_a_new_web_save_with_finished_empty_keeps_version_1(self):
        # Lead ruling (review round 2): "finished" left empty on a version 1 row keeps it version 1,
        # the rest of the save goes through, and "Your story" asks nothing new.
        app = self._filled()
        self.assertTrue(_family_done(app))
        r = self._patch(app, {'siblings_finished_tertiary': None, 'siblings_in_school': 1,
                              'family_context': 'Sample story text'})
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertIsNone(app.family_roster_version)
        self.assertEqual((app.siblings_in_school, app.family_context), (1, 'Sample story text'))
        self.assertTrue(_family_done(app))
        prof = app.profile
        prof.refresh_from_db()
        r = self._put(prof, {'siblings_finished_tertiary': None, 'siblings_in_school': 2,
                             'city': 'Sample Town'})
        self.assertEqual(r.status_code, 200, r.content)
        prof.refresh_from_db()
        app.refresh_from_db()
        self.assertEqual((prof.family_roster_version, prof.siblings_in_school, prof.city),
                         (None, 2, 'Sample Town'))
        self.assertEqual((app.family_roster_version, app.siblings_in_school), (None, 2))
        self.assertTrue(_family_done(app))

    def test_profile_door_rederives_first_in_family_on_the_open_application(self):
        # The /profile save copies the profile's roster onto the open application, so the
        # profile carries the same father as the application.
        prof = make_student(father_occupation='driver')
        app = make_application('shortlisted', cohort=self.cohort, student=prof, first_in_family=True,
                               father_occupation='driver', siblings_in_school=0, siblings_in_tertiary=0)
        r = self._put(prof, {'siblings_in_tertiary': 0, 'siblings_finished_tertiary': 1,
                                    'siblings_finished_away': 1})
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual((app.family_roster_version, app.siblings_finished_tertiary), (2, 1))
        self.assertFalse(app.first_in_family)


class TestMigrations(TestCase):
    def test_no_model_change_is_missing_a_migration(self):
        call_command('makemigrations', 'scholarship', 'courses', check=True, dry_run=True, verbosity=0)
