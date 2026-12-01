"""The household-size confirmation STUDENT query (a one-tap 'confirm', like pathway_confirm):
raised when the itemised roster outnumbers the stated size; never re-asked once the student has
confirmed (the over-count persists by design — we don't rewrite the stated size)."""
from django.test import TestCase
from django.utils import timezone

from apps.courses.models import StudentProfile
from apps.scholarship.models import ScholarshipApplication, ScholarshipCohort
from apps.scholarship.check2_queries import _sync_household_size_confirm


def _existing(app):
    return {r.code: r for r in app.resolution_items.filter(source='check2')}


class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code='c', name='B40', year=2026)

    def _app(self, *, size, siblings_school=2):
        p = StudentProfile.objects.create(
            supabase_user_id=f'hsc-{self.id()}', name='X', nric='080101-05-1234',
            household_income=2000, household_size=size, receives_str=False, receives_jkm=False,
        )
        # described = student(1) + father + mother (both in-household) + siblings_in_school
        return ScholarshipApplication.objects.create(
            cohort=self.cohort, profile=p, status='profile_complete',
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

    def test_student_resolved_item_is_untouched_when_the_numbers_change(self):
        item = self._raise(self._app(size=2))
        self._close(item, 'student')
        app = item.application
        app.siblings_in_school = 3
        app.save(update_fields=['siblings_in_school'])
        self.assertFalse(_sync_household_size_confirm(
            app, _existing(app), timezone.now(), may_ask=True))
        after = app.resolution_items.get(code='household_size_confirm')
        self.assertEqual((after.status, after.resolved_by), ('resolved', 'student'))
        self.assertEqual(after.params, item.params)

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
