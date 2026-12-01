"""The household-size confirmation STUDENT query (a one-tap 'confirm', like pathway_confirm):
raised when the itemised roster outnumbers the stated size; not re-asked once the student has
confirmed the SAME numbers (the over-count persists by design — we don't rewrite the stated size).
Request #913 A3: the confirmation holds only for the numbers the student saw."""
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses.models import StudentProfile
from apps.scholarship.models import ScholarshipApplication, ScholarshipCohort
from apps.scholarship.check2_queries import _sync_household_size_confirm
from apps.scholarship.tests.factories import TEST_JWT_SECRET, auth_token


def _existing(app):
    return {r.code: r for r in app.resolution_items.filter(source='check2')}


class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code='c', name='B40', year=2026)

    def _app(self, *, size, siblings_school=2, uid=''):
        p = StudentProfile.objects.create(
            supabase_user_id=f'hsc-{self.id()}{uid}', name='X', nric='080101-05-1234',
            household_income=2000, household_size=size, receives_str=False, receives_jkm=False,
        )
        # described = student(1) + father + mother (both in-household) + siblings_in_school
        return ScholarshipApplication.objects.create(
            cohort=self.cohort, profile=p, status='profile_complete', profile_completed_at=timezone.now(),
            father_occupation='driver', mother_occupation='homemaker',
            siblings_in_school=siblings_school, siblings_in_tertiary=0, other_family_members=[],
        )


class TestSyncHouseholdSizeConfirm(_Base):
    def test_raises_on_overcount(self):
        app = self._app(size=2)   # described = 1+2+2 = 5 > stated 2
        self.assertTrue(_sync_household_size_confirm(app, _existing(app), timezone.now()))
        item = app.resolution_items.get(code='household_size_confirm')
        self.assertEqual(item.kind, 'confirm')
        self.assertEqual(item.source, 'check2')
        self.assertEqual(item.params['described'], 5)
        self.assertEqual(item.params['size'], 2)

    def test_not_raised_when_no_overcount(self):
        app = self._app(size=5)   # described 5 == stated 5 → no shortfall
        self.assertFalse(_sync_household_size_confirm(app, _existing(app), timezone.now()))
        self.assertFalse(app.resolution_items.filter(code='household_size_confirm').exists())

    def test_idempotent_while_open(self):
        app = self._app(size=2)
        _sync_household_size_confirm(app, _existing(app), timezone.now())
        _sync_household_size_confirm(app, _existing(app), timezone.now())   # no duplicate
        self.assertEqual(app.resolution_items.filter(code='household_size_confirm').count(), 1)

    def test_student_confirmed_is_not_re_asked(self):
        app = self._app(size=2)
        _sync_household_size_confirm(app, _existing(app), timezone.now())
        item = app.resolution_items.get(code='household_size_confirm')
        item.status = 'resolved'
        item.resolved_by = 'student'
        item.save(update_fields=['status', 'resolved_by'])
        # Over-count still exists, but a student-confirmed query must NOT re-ask.
        self.assertFalse(_sync_household_size_confirm(app, _existing(app), timezone.now()))
        self.assertEqual(app.resolution_items.filter(code='household_size_confirm').count(), 1)

    def test_auto_resolves_when_overcount_gone(self):
        app = self._app(size=2)
        _sync_household_size_confirm(app, _existing(app), timezone.now())
        # Student fixed their size to match the roster → no more shortfall → open query auto-closes.
        app.profile.household_size = 5
        app.profile.save(update_fields=['household_size'])
        _sync_household_size_confirm(app, _existing(app), timezone.now())
        item = app.resolution_items.get(code='household_size_confirm')
        self.assertEqual(item.status, 'resolved')
        self.assertEqual(item.resolved_by, 'system')


class TestHouseholdSizeConfirmFollowsLiveNumbers(_Base):
    """Request #913: the student page prints "{described} people ... size says {size}" from the
    item's params, so the numbers must follow the live roster and size; and a query the SYSTEM closed
    must come back when the over-count does (gated like every other machine re-open)."""

    def _raise(self, app):
        _sync_household_size_confirm(app, _existing(app), timezone.now())
        return app.resolution_items.get(code='household_size_confirm')

    def _close(self, item, by, status='resolved'):
        item.status, item.resolved_by, item.resolved_at = status, by, timezone.now()
        item.save(update_fields=['status', 'resolved_by', 'resolved_at'])

    def test_open_item_follows_a_roster_change(self):
        app = self._raise(self._app(size=2)).application   # described 5, size 2
        app.siblings_in_school = 3                          # described 6, still over the size
        app.save(update_fields=['siblings_in_school'])
        self.assertFalse(_sync_household_size_confirm(app, _existing(app), timezone.now()))
        items = app.resolution_items.filter(code='household_size_confirm')
        self.assertEqual(items.count(), 1)
        item = items.get()
        self.assertEqual(item.status, 'open')
        self.assertEqual((item.params['described'], item.params['size']), (6, 2))

    def test_open_item_follows_a_size_change_and_keeps_other_params(self):
        item = self._raise(self._app(size=2))
        item.params = {**item.params, 'note': 'kept'}
        item.save(update_fields=['params'])
        app = item.application
        app.profile.household_size = 3                      # described 5, size 3: still over
        app.profile.save(update_fields=['household_size'])
        self.assertFalse(_sync_household_size_confirm(app, _existing(app), timezone.now()))
        item.refresh_from_db()
        self.assertEqual(item.params, {'described': 5, 'size': 3, 'note': 'kept'})
        self.assertEqual(item.status, 'open')

    def test_no_write_when_the_numbers_are_unchanged(self):
        from unittest import mock
        from apps.scholarship.models import ResolutionItem
        app = self._raise(self._app(size=2)).application
        with mock.patch.object(ResolutionItem, 'save') as save:
            self.assertFalse(_sync_household_size_confirm(app, _existing(app), timezone.now()))
        save.assert_not_called()

    def test_system_closed_item_reopens_with_live_numbers(self):
        item = self._raise(self._app(size=2))
        self._close(item, 'system')                         # the over-count had cleared once
        app = item.application
        app.siblings_in_school = 4                          # described 7 > size 2: it is back
        app.save(update_fields=['siblings_in_school'])
        self.assertTrue(_sync_household_size_confirm(
            app, _existing(app), timezone.now(), may_ask=True))
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by, item.resolved_at), ('open', '', None))
        self.assertEqual((item.params['described'], item.params['size']), (7, 2))
        self.assertEqual(app.resolution_items.filter(code='household_size_confirm').count(), 1)

    def test_student_resolved_item_reopens_when_the_numbers_change(self):
        # A3 (owner): a student confirmation holds only for the numbers they saw. Before A3 this
        # test pinned the opposite (a student-resolved item was never touched).
        item = self._raise(self._app(size=2))
        self._close(item, 'student')
        app = item.application
        app.siblings_in_school = 3
        app.save(update_fields=['siblings_in_school'])
        self.assertTrue(_sync_household_size_confirm(
            app, _existing(app), timezone.now(), may_ask=True))
        after = app.resolution_items.get(code='household_size_confirm')
        self.assertEqual((after.status, after.resolved_by), ('open', ''))
        self.assertEqual((after.params['described'], after.params['size']), (6, 2))

    def test_item_closed_by_an_officer_or_waived_is_not_reopened(self):
        item = self._raise(self._app(size=2))
        # resolved_by holds the officer's email for an officer closure; a waive is its own status.
        for status, by in (('resolved', 'officer@example.org'), ('waived', 'officer@example.org'),
                           ('waived', 'system')):
            self._close(item, by, status)
            app = item.application
            self.assertFalse(_sync_household_size_confirm(
                app, _existing(app), timezone.now(), may_ask=True))
            after = app.resolution_items.get(code='household_size_confirm')
            self.assertEqual((after.status, after.resolved_by), (status, by))

    def test_system_closed_item_does_not_reopen_when_the_machine_may_not_ask(self):
        item = self._raise(self._app(size=2))
        self._close(item, 'system')
        app = item.application
        self.assertFalse(_sync_household_size_confirm(
            app, _existing(app), timezone.now(), may_ask=False))
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by), ('resolved', 'system'))

    def test_without_may_ask_a_concluded_case_does_not_reopen(self):
        """A caller that does not pass may_ask gets the stage rule worked out: an interviewed (locked)
        case is never re-asked; the same case in the Completed stage is."""
        item = self._raise(self._app(size=2))
        self._close(item, 'system')
        app = item.application
        app.profile_completed_at = timezone.now()
        app.status = 'interviewed'
        app.save(update_fields=['profile_completed_at', 'status'])
        self.assertFalse(_sync_household_size_confirm(app, _existing(app), timezone.now()))
        item.refresh_from_db()
        self.assertEqual(item.status, 'resolved')
        app.status = 'profile_complete'
        app.save(update_fields=['status'])
        self.assertTrue(_sync_household_size_confirm(app, _existing(app), timezone.now()))
        item.refresh_from_db()
        self.assertEqual(item.status, 'open')


class TestConfirmationFollowsTheConfirmedNumbers(_Base):
    """Request #913, A3 (owner): the student confirmed specific numbers — the item's params. The
    confirmation (the cockpit tick, and "settled" for the sync) counts only while today's numbers are
    the same; when they change the ask re-opens with the live numbers (gated by may_ask)."""

    def _confirmed(self, app):
        from apps.scholarship.resolution import resolve_item
        _sync_household_size_confirm(app, _existing(app), timezone.now())
        item = app.resolution_items.get(code='household_size_confirm')
        return resolve_item(item, text='confirmed', by='student')

    def _sync(self, app, may_ask=True):
        return _sync_household_size_confirm(app, _existing(app), timezone.now(), may_ask=may_ask)

    @staticmethod
    def _tick(app):
        from apps.scholarship.serializers_admin.detail_blocks import ServesTheDetailBlocks
        app = ScholarshipApplication.objects.get(pk=app.pk)   # fresh, as the cockpit reads it
        return ServesTheDetailBlocks().get_household_check(app)['size']['confirmed']

    def _grow_roster(self, app):
        app.siblings_in_school = 3                          # described 6, size 2: still over
        app.save(update_fields=['siblings_in_school'])

    def _set_size(self, app, size):
        app.profile.household_size = size
        app.profile.save(update_fields=['household_size'])

    def test_same_numbers_is_settled_and_ticked(self):
        item = self._confirmed(self._app(size=2))
        app = item.application
        self.assertFalse(self._sync(app))
        after = app.resolution_items.get(code='household_size_confirm')
        self.assertEqual((after.status, after.resolved_by), ('resolved', 'student'))
        self.assertEqual(after.params, {'described': 5, 'size': 2})
        self.assertTrue(self._tick(app))

    def test_roster_grows_after_the_confirm_reopens_with_the_live_numbers(self):
        item = self._confirmed(self._app(size=2))
        confirmed_at = item.resolved_at
        app = item.application
        self._grow_roster(app)
        self.assertFalse(self._tick(app))                   # off at once, before any sync
        self.assertTrue(self._sync(app))                    # True → the caller re-notifies
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by, item.resolved_at), ('open', '', None))
        self.assertEqual(item.params, {
            'described': 6, 'size': 2, 'last_confirmed_described': 5, 'last_confirmed_size': 2,
            'last_confirmed_at': confirmed_at.isoformat()})
        self.assertFalse(self._tick(app))
        self.assertEqual(app.resolution_items.filter(code='household_size_confirm').count(), 1)

    def test_stated_size_changes_after_the_confirm_reopens_with_the_live_numbers(self):
        item = self._confirmed(self._app(size=2))
        app = item.application
        self._set_size(app, 3)                              # described 5, size 3: still over
        self.assertFalse(self._tick(app))
        self.assertTrue(self._sync(app))
        item.refresh_from_db()
        self.assertEqual(item.status, 'open')
        self.assertEqual((item.params['described'], item.params['size']), (5, 3))
        self.assertEqual((item.params['last_confirmed_described'],
                          item.params['last_confirmed_size']), (5, 2))
        self.assertFalse(self._tick(app))

    def test_numbers_differ_but_the_machine_may_not_ask(self):
        item = self._confirmed(self._app(size=2))
        app = item.application
        self._grow_roster(app)
        self.assertFalse(self._sync(app, may_ask=False))
        after = app.resolution_items.get(code='household_size_confirm')
        self.assertEqual((after.status, after.resolved_by), ('resolved', 'student'))
        self.assertEqual(after.params, {'described': 5, 'size': 2})
        self.assertFalse(self._tick(app))

    def test_without_may_ask_a_concluded_case_keeps_the_student_answer(self):
        item = self._confirmed(self._app(size=2))
        app = item.application
        app.profile_completed_at = timezone.now()
        app.status = 'interviewed'
        app.save(update_fields=['profile_completed_at', 'status'])
        self._grow_roster(app)
        self.assertFalse(_sync_household_size_confirm(app, _existing(app), timezone.now()))
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by), ('resolved', 'student'))

    def test_overcount_gone_leaves_the_answer_and_drops_the_tick(self):
        item = self._confirmed(self._app(size=2))
        app = item.application
        self._set_size(app, 5)                              # described 5 == size 5: no over-count
        self.assertFalse(self._sync(app))
        after = app.resolution_items.get(code='household_size_confirm')
        self.assertEqual((after.status, after.resolved_by), ('resolved', 'student'))
        self.assertEqual(after.params, {'described': 5, 'size': 2})
        self.assertFalse(self._tick(app))

    def test_legacy_item_with_empty_or_broken_params(self):
        for n, broken in enumerate(({}, {'described': 'five', 'size': 2}, {'size': 2},
                                    {'described': None, 'size': 2})):
            with self.subTest(params=broken):
                item = self._confirmed(self._app(size=2, uid=f'-{n}'))
                item.params = broken
                item.save(update_fields=['params'])
                app = item.application
                self.assertFalse(self._tick(app))            # the safe side: no tick
                self.assertFalse(self._sync(app, may_ask=False))
                item.refresh_from_db()
                self.assertEqual((item.status, item.resolved_by, item.params),
                                 ('resolved', 'student', broken))
                self.assertTrue(self._sync(app, may_ask=True))
                item.refresh_from_db()
                self.assertEqual(item.status, 'open')
                self.assertEqual((item.params['described'], item.params['size']), (5, 2))
                self.assertIsNone(item.params['last_confirmed_described'])

    def test_numbers_compare_as_integers(self):
        item = self._confirmed(self._app(size=2))
        item.params = {'described': '5', 'size': 2.0}
        item.save(update_fields=['params'])
        self.assertTrue(self._tick(item.application))

    def test_confirming_again_after_a_reopen_ticks_the_new_numbers(self):
        from apps.scholarship.resolution import resolve_item
        item = self._confirmed(self._app(size=2))
        app = item.application
        self._grow_roster(app)
        self.assertTrue(self._sync(app))
        item.refresh_from_db()
        resolve_item(item, text='confirmed', by='student')
        self.assertTrue(self._tick(app))
        self.assertFalse(self._sync(app))                   # settled again on (6, 2)
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by), ('resolved', 'student'))

    def test_the_student_page_still_reads_described_and_size(self):
        from apps.scholarship.serializers import ResolutionItemSerializer
        item = self._confirmed(self._app(size=2))
        app = item.application
        self._grow_roster(app)
        self._sync(app)
        item.refresh_from_db()
        params = ResolutionItemSerializer(item).data['params']
        self.assertEqual((params['described'], params['size']), (6, 2))
        # The trace is flat (no nested object for the card's message values to stringify).
        self.assertTrue(all(not isinstance(v, (dict, list)) for v in params.values()))

    def test_no_item_means_no_tick(self):
        app = self._app(size=2)
        self.assertFalse(self._tick(app))


def _staged(stage, **kw):
    """An over-counted case at ``stage`` (described 1 + 2 parents + 2 siblings = 5 > stated 2)."""
    from apps.scholarship.tests.factories import make_application, make_student
    student = make_student(household_income=2000, household_size=2, receives_str=False,
                           receives_jkm=False)
    return make_application(stage, student=student, father_occupation='driver',
                            mother_occupation='homemaker', siblings_in_school=2,
                            siblings_in_tertiary=0, other_family_members=[], **kw)


class TestANewAskObeysTheStageGate(TestCase):
    """A NEW household-size ask is raised only while the machine may ask (the Completed stage), as
    the re-opens already were. Before the fix a case past that stage still got a fresh ask."""

    def test_completed_case_gets_the_ask(self):
        app = _staged('profile_complete')
        self.assertTrue(_sync_household_size_confirm(app, _existing(app), timezone.now()))
        self.assertTrue(app.resolution_items.filter(code='household_size_confirm').exists())

    def test_a_case_past_the_completed_stage_gets_no_new_ask(self):
        for stage, outcome in (('interviewing', None), ('awaiting_qc', 'recommend'),
                               ('recommended', None)):
            with self.subTest(stage=stage):
                app = _staged(stage, outcome=outcome) if outcome else _staged(stage)
                self.assertFalse(_sync_household_size_confirm(app, _existing(app), timezone.now()))
                self.assertFalse(app.resolution_items.filter(code='household_size_confirm').exists())

    def test_may_ask_false_creates_nothing(self):
        app = _staged('profile_complete')
        self.assertFalse(_sync_household_size_confirm(app, _existing(app), timezone.now(),
                                                      may_ask=False))
        self.assertFalse(app.resolution_items.filter(code='household_size_confirm').exists())

    def test_an_ask_open_when_the_case_concludes_stays_open_and_follows_the_numbers(self):
        # Owner 2026-07-13: an ask already open when the case moves on stays open and answerable.
        app = _staged('profile_complete')
        _sync_household_size_confirm(app, _existing(app), timezone.now())
        app.status = 'interviewed'
        app.siblings_in_school = 3                          # described 6, size 2
        app.save(update_fields=['status', 'siblings_in_school'])
        self.assertFalse(_sync_household_size_confirm(app, _existing(app), timezone.now()))
        item = app.resolution_items.get(code='household_size_confirm')
        self.assertEqual(item.status, 'open')
        self.assertEqual((item.params['described'], item.params['size']), (6, 2))


class TestAReopenedAskStartsClean(_Base):
    """A machine re-open clears the old answer text and document, like the doc-kind re-open; the
    numbers the student confirmed stay in the params trace. Before the fix the old 'confirmed' text
    stayed on the open ask."""

    def test_a_student_confirm_reopened_on_new_numbers_has_no_old_answer(self):
        from apps.scholarship.resolution import resolve_item
        app = self._app(size=2)
        _sync_household_size_confirm(app, _existing(app), timezone.now())
        item = resolve_item(app.resolution_items.get(code='household_size_confirm'),
                            text='confirmed', by='student')
        self.assertEqual(item.resolution_text, 'confirmed')
        app.siblings_in_school = 3                          # described 6, size 2
        app.save(update_fields=['siblings_in_school'])
        self.assertTrue(_sync_household_size_confirm(app, _existing(app), timezone.now(),
                                                     may_ask=True))
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolution_text, item.resolution_doc), ('open', '', None))
        self.assertEqual((item.params['last_confirmed_described'],
                          item.params['last_confirmed_size']), (5, 2))

    def test_a_system_closed_ask_that_comes_back_has_no_old_answer(self):
        app = self._app(size=2)
        _sync_household_size_confirm(app, _existing(app), timezone.now())
        item = app.resolution_items.get(code='household_size_confirm')
        item.status, item.resolved_by, item.resolution_text = 'resolved', 'system', 'confirmed'
        item.save(update_fields=['status', 'resolved_by', 'resolution_text'])
        self.assertTrue(_sync_household_size_confirm(app, _existing(app), timezone.now(),
                                                     may_ask=True))
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolution_text), ('open', ''))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestAStalePageCannotConfirmOtherNumbers(TestCase):
    """Item 7: the one-tap confirm sends the numbers its page SHOWED. The open ask follows the live
    numbers, so a page loaded before a change shows old ones: the API refuses (409 params_changed),
    changes nothing and sends the current params. A request with no `shown` (an old cached bundle)
    is accepted as before."""

    def setUp(self):
        self.app = _staged('profile_complete')
        _sync_household_size_confirm(self.app, _existing(self.app), timezone.now())
        self.item = self.app.resolution_items.get(code='household_size_confirm')   # (5, 2)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(self.app.profile)}')

    def _post(self, **body):
        return self.client.post(f'/api/v1/scholarship/resolution-items/{self.item.id}/resolve/',
                                {'text': 'confirmed', **body}, format='json')

    def test_the_numbers_the_page_showed_confirm(self):
        r = self._post(shown={'described': 5, 'size': 2})
        self.assertEqual(r.status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual((self.item.status, self.item.resolved_by), ('resolved', 'student'))

    def test_numbers_sent_as_text_are_the_same_numbers(self):
        r = self._post(shown={'described': '5', 'size': ' 2 '})
        self.assertEqual(r.status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'resolved')

    def test_a_stale_page_is_refused_and_nothing_changes(self):
        self.app.siblings_in_school = 3                     # described 6, size 2
        self.app.save(update_fields=['siblings_in_school'])
        _sync_household_size_confirm(self.app, _existing(self.app), timezone.now())  # the ask follows
        r = self._post(shown={'described': 5, 'size': 2})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()['code'], 'params_changed')
        self.assertEqual(r.json()['error'], 'params_changed')
        self.assertEqual((r.json()['params']['described'], r.json()['params']['size']), (6, 2))
        self.item.refresh_from_db()
        self.assertEqual((self.item.status, self.item.resolved_by, self.item.resolution_text),
                         ('open', '', ''))
        self.assertEqual(self._post(shown={'described': 6, 'size': 2}).status_code, 200)

    def test_keys_the_card_is_not_built_from_never_refuse(self):
        self.item.params = {**self.item.params, 'last_confirmed_described': 4}
        self.item.save(update_fields=['params'])
        self.assertEqual(self._post(shown={'described': 5, 'size': 2, 'other': 'x'}).status_code, 200)

    def test_a_request_with_no_shown_is_accepted_as_before(self):
        """Known limit: an old cached web bundle sends no `shown`, so it cannot be checked."""
        self.app.siblings_in_school = 3
        self.app.save(update_fields=['siblings_in_school'])
        _sync_household_size_confirm(self.app, _existing(self.app), timezone.now())
        self.assertEqual(self._post().status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual((self.item.status, self.item.resolved_by), ('resolved', 'student'))


class TestAnOfficerAcceptTicksTheHouseholdSize(_Base):
    """Item 8: an officer who RESOLVES the household-size ask accepts its numbers, so the cockpit
    ticks them, as for a student Yes. A waive (the panel's "Delete": drop a poorly worded query) is
    not an accept and gives no tick. The numbers comparison still holds, and the sync never re-opens
    an officer-closed ask (known limit: a later change of numbers drops the tick with no new ask)."""

    def _closed(self, by, status='resolved'):
        app = self._app(size=2, uid=f'-{status}-{by}')
        _sync_household_size_confirm(app, _existing(app), timezone.now())
        item = app.resolution_items.get(code='household_size_confirm')         # (5, 2)
        item.status, item.resolved_by, item.resolved_at = status, by, timezone.now()
        item.save(update_fields=['status', 'resolved_by', 'resolved_at'])
        return item

    def _tick(self, app):
        return TestConfirmationFollowsTheConfirmedNumbers._tick(app)

    def test_an_officer_resolve_ticks(self):
        item = self._closed('officer@example.org')
        self.assertTrue(self._tick(item.application))

    def test_the_resolve_view_fallback_name_ticks_too(self):
        item = self._closed('officer')
        self.assertTrue(self._tick(item.application))

    def test_a_waive_or_a_system_close_does_not_tick(self):
        for by, status in (('officer@example.org', 'waived'), ('system', 'resolved')):
            with self.subTest(by=by, status=status):
                item = self._closed(by, status)
                self.assertFalse(self._tick(item.application))
                item.delete()

    def test_an_officer_accept_of_other_numbers_drops_the_tick_and_is_not_reopened(self):
        item = self._closed('officer@example.org')
        app = item.application
        app.siblings_in_school = 3                          # described 6, size 2: still over
        app.save(update_fields=['siblings_in_school'])
        self.assertFalse(self._tick(app))
        self.assertFalse(_sync_household_size_confirm(app, _existing(app), timezone.now(),
                                                      may_ask=True))
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by), ('resolved', 'officer@example.org'))

    def test_the_admin_resolve_action_ticks_and_waive_does_not(self):
        from apps.scholarship.tests.factories import make_admin
        for action, ticks in (('resolve', True), ('waive', False)):
            with self.subTest(action=action):
                app = self._app(size=2, uid=f'-{action}')
                _sync_household_size_confirm(app, _existing(app), timezone.now())
                item = app.resolution_items.get(code='household_size_confirm')
                admin = make_admin(super_admin=True, email=f'{action}@example.org',
                                   uid=f'hs-admin-{action}')
                client = APIClient()
                client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_token(admin)}')
                with override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET):
                    r = client.post(f'/api/v1/admin/scholarship/resolution-items/{item.id}/{action}/')
                self.assertEqual(r.status_code, 200, r.content[:300])
                self.assertEqual(self._tick(app), ticks)
