"""TD-532 — a Meet booking that does not commit leaves no calendar event behind.

`scheduling.book_slot` calls Google BEFORE it takes the row lock, so each race below is staged by a
Google mock whose side effect commits the rival write while "Google" is being called, exactly where
it lands in production. (SQLite ignores `select_for_update`; as in `test_lifecycle_lock.py`, what is
proved is the RE-READ under the lock, which is what makes the lock count on PostgreSQL.)

  (a) a RESCHEDULE refused after its event was moved moves the event to the time the committed
      row holds (back, or on to where a twin click put it);
  (b) a second click whose rival committed first writes nothing and drops its own event;
  (c) a slot withdrawn during the Meet call is refused under the lock;
  (d) a database error after `create_event` drops the new event.

Google is mocked throughout; no live call, no mail beyond Django's test outbox.
"""
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.db import DatabaseError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import scheduling
from apps.scholarship.models import InterviewSlot, ScholarshipApplication
from apps.scholarship.tests.factories import make_admin, make_application

MEET = 'https://meet.example.test/'


def _soon(**kw):
    return timezone.now() + timedelta(**kw)


@override_settings(INTERVIEW_SCHEDULING_ENABLED=True)
@mock.patch('apps.scholarship.meeting.meet_enabled', return_value=True)
@mock.patch('apps.scholarship.meeting.cancel_event', return_value=True)
class TestABookingOwnsItsEvent(TestCase):
    def setUp(self):
        self.reviewer = make_admin('reviewer')
        self.app = make_application('interviewing', reviewer=self.reviewer)
        self.slot_a = self._slot(days=3, duration_min=30)
        self.slot_b = self._slot(days=4, duration_min=45)

    def _slot(self, **kw):
        duration = kw.pop('duration_min')
        return InterviewSlot.objects.create(application=self.app, reviewer=self.reviewer,
                                            start=_soon(**kw), duration_min=duration)

    def _book_a_with(self, event_id):
        with mock.patch('apps.scholarship.meeting.create_event',
                        return_value={'url': MEET + event_id, 'event_id': event_id}):
            scheduling.book_slot(self.app, slot_id=self.slot_a.id)
        mail.outbox.clear()

    def _row(self):
        return ScholarshipApplication.objects.get(pk=self.app.pk)

    # ── (c) the slot is re-read under the lock ─────────────────────────────────────────────────

    def test_a_slot_withdrawn_during_the_meet_call_is_refused_and_its_event_dropped(self, cancel, _on):
        def withdraw_meanwhile(**_kw):     # a fresh menu (or a cancel) commits while Google works
            InterviewSlot.objects.filter(pk=self.slot_a.pk).update(is_active=False)
            return {'url': MEET + 'evt-new', 'event_id': 'evt-new'}

        with mock.patch('apps.scholarship.meeting.create_event', side_effect=withdraw_meanwhile), \
                self.assertRaises(scheduling.SchedulingError) as cm:
            scheduling.book_slot(self.app, slot_id=self.slot_a.id)
        self.assertEqual(str(cm.exception), 'bad_slot')
        cancel.assert_called_once_with('evt-new')
        row = self._row()
        self.assertEqual((row.interview_status, row.interview_slot_id,
                          row.interview_calendar_event_id), ('', None, ''))
        self.assertEqual(len(mail.outbox), 0)

    # ── (d) any error after create_event ───────────────────────────────────────────────────────

    def test_a_database_error_after_the_meet_call_drops_the_new_event(self, cancel, _on):
        with mock.patch('apps.scholarship.meeting.create_event',
                        return_value={'url': MEET + 'evt-new', 'event_id': 'evt-new'}), \
                mock.patch.object(ScholarshipApplication, 'save', side_effect=DatabaseError('x')), \
                self.assertRaises(DatabaseError):
            scheduling.book_slot(self.app, slot_id=self.slot_a.id)
        cancel.assert_called_once_with('evt-new')
        self.assertEqual(self._row().interview_status, '')
        self.assertEqual(len(mail.outbox), 0)

    # ── (b) two clicks, two Meet events ────────────────────────────────────────────────────────

    def test_a_second_click_whose_twin_committed_first_writes_nothing_and_drops_its_event(
            self, cancel, _on):
        def twin_commits_meanwhile(**_kw):  # the first click's whole booking lands during ours
            ScholarshipApplication.objects.filter(pk=self.app.pk).update(
                interview_status='booked', interview_slot=self.slot_a,
                interview_start=self.slot_a.start, interview_calendar_event_id='evt-first',
                interview_meeting_url=MEET + 'evt-first')
            return {'url': MEET + 'evt-second', 'event_id': 'evt-second'}

        with mock.patch('apps.scholarship.meeting.create_event', side_effect=twin_commits_meanwhile):
            returned = scheduling.book_slot(self.app, slot_id=self.slot_a.id)
        cancel.assert_called_once_with('evt-second')
        row = self._row()
        self.assertEqual((row.interview_status, row.interview_calendar_event_id),
                         ('booked', 'evt-first'))
        # The caller is answered with the booking that stands, and nobody is emailed twice.
        self.assertEqual(returned.interview_calendar_event_id, 'evt-first')
        self.assertEqual(len(mail.outbox), 0)

    def test_a_racing_click_on_another_time_keeps_the_first_booking(self, cancel, _on):
        def twin_books_a_meanwhile(**_kw):
            ScholarshipApplication.objects.filter(pk=self.app.pk).update(
                interview_status='booked', interview_slot=self.slot_a,
                interview_start=self.slot_a.start, interview_calendar_event_id='evt-first')
            return {'url': MEET + 'evt-b', 'event_id': 'evt-b'}

        with mock.patch('apps.scholarship.meeting.create_event', side_effect=twin_books_a_meanwhile):
            scheduling.book_slot(self.app, slot_id=self.slot_b.id)
        cancel.assert_called_once_with('evt-b')
        row = self._row()
        self.assertEqual((row.interview_slot_id, row.interview_calendar_event_id),
                         (self.slot_a.id, 'evt-first'))

    def test_a_plain_first_booking_still_writes_and_keeps_its_event(self, cancel, _on):  # guard
        self._book_a_with('evt-one')
        cancel.assert_not_called()
        row = self._row()
        self.assertEqual((row.interview_status, row.interview_slot_id,
                          row.interview_calendar_event_id), ('booked', self.slot_a.id, 'evt-one'))

    # ── (a) a reschedule that loses the race ───────────────────────────────────────────────────

    def test_a_reschedule_refused_after_the_move_moves_the_event_back(self, cancel, _on):
        self._book_a_with('evt-held')
        moves = []

        def move_then_close(event_id, *, start, duration_min):
            moves.append((event_id, start, duration_min))
            if len(moves) == 1:            # the case closes while the event is being moved
                ScholarshipApplication.objects.filter(pk=self.app.pk).update(status='closed')
            return True

        app = self._row()
        with mock.patch('apps.scholarship.meeting.update_event', side_effect=move_then_close), \
                mock.patch('apps.scholarship.meeting.create_event') as create, \
                self.assertRaises(scheduling.SchedulingError) as cm:
            scheduling.book_slot(app, slot_id=self.slot_b.id)
        self.assertEqual(str(cm.exception), 'case_closed')
        create.assert_not_called()
        cancel.assert_not_called()          # the held event is kept, not deleted
        self.assertEqual(moves, [('evt-held', self.slot_b.start, 45),
                                 ('evt-held', self.slot_a.start, 30)])   # ... and moved back
        row = self._row()
        self.assertEqual((row.interview_slot_id, row.interview_calendar_event_id),
                         (self.slot_a.id, 'evt-held'))

    def test_a_refused_reschedule_whose_move_failed_keeps_the_held_event(self, cancel, _on):
        self._book_a_with('evt-held')
        app = self._row()

        def create_then_close(**_kw):
            ScholarshipApplication.objects.filter(pk=self.app.pk).update(status='closed')
            return {'url': MEET + 'evt-new', 'event_id': 'evt-new'}

        with self.captureOnCommitCallbacks(execute=True), \
                mock.patch('apps.scholarship.meeting.update_event', return_value=False), \
                mock.patch('apps.scholarship.meeting.create_event', side_effect=create_then_close), \
                self.assertRaises(scheduling.SchedulingError):
            scheduling.book_slot(app, slot_id=self.slot_b.id)
        # Before TD-532 the held event was deleted BEFORE the lock, so a refused booking lost it.
        cancel.assert_called_once_with('evt-new')   # and evt-held was never deleted

    def test_a_reschedule_whose_move_failed_drops_the_old_event_once_it_commits(self, cancel, _on):
        self._book_a_with('evt-held')
        app = self._row()
        with mock.patch('apps.scholarship.meeting.update_event', return_value=False), \
                mock.patch('apps.scholarship.meeting.create_event',
                           return_value={'url': MEET + 'evt-new', 'event_id': 'evt-new'}), \
                self.captureOnCommitCallbacks(execute=False) as on_commit:
            scheduling.book_slot(app, slot_id=self.slot_b.id)
        cancel.assert_not_called()          # not before the commit ...
        for callback in on_commit:
            callback()
        cancel.assert_called_once_with('evt-held')   # ... but once it lands
        row = self._row()
        self.assertEqual((row.interview_slot_id, row.interview_calendar_event_id),
                         (self.slot_b.id, 'evt-new'))

    def test_a_reschedule_whose_move_and_create_both_failed_keeps_the_old_event(self, cancel, _on):
        self._book_a_with('evt-held')
        app = self._row()
        with mock.patch('apps.scholarship.meeting.update_event', return_value=False), \
                mock.patch('apps.scholarship.meeting.create_event', return_value=None), \
                self.captureOnCommitCallbacks(execute=True):
            scheduling.book_slot(app, slot_id=self.slot_b.id)
        # Nothing replaced the old event, so it is not deleted: the row still points at it.
        cancel.assert_not_called()
        row = self._row()
        self.assertEqual((row.interview_slot_id, row.interview_calendar_event_id),
                         (self.slot_b.id, 'evt-held'))

    def test_a_double_clicked_reschedule_leaves_the_event_where_the_winning_click_put_it(
            self, cancel, _on):
        self._book_a_with('evt-held')
        second_click = self._row()        # click 2 read the booking at A, as click 1 did
        moves = []

        def twin_reschedules_meanwhile(event_id, *, start, duration_min):
            moves.append((event_id, start, duration_min))
            if len(moves) == 1:           # click 1 moved evt-held to B too, and committed first
                ScholarshipApplication.objects.filter(pk=self.app.pk).update(
                    interview_slot=self.slot_b, interview_start=self.slot_b.start)
            return True

        with mock.patch('apps.scholarship.meeting.update_event',
                        side_effect=twin_reschedules_meanwhile), \
                mock.patch('apps.scholarship.meeting.create_event') as create, \
                self.captureOnCommitCallbacks(execute=True):
            scheduling.book_slot(second_click, slot_id=self.slot_b.id)
        # The DB and the mails say B, so the invite must say B: never back to A.
        self.assertEqual(moves[-1], ('evt-held', self.slot_b.start, 45))
        create.assert_not_called()
        cancel.assert_not_called()
        row = self._row()
        self.assertEqual((row.interview_slot_id, row.interview_start,
                          row.interview_calendar_event_id),
                         (self.slot_b.id, self.slot_b.start, 'evt-held'))
        self.assertEqual(len(mail.outbox), 0)

    def test_overtaken_by_a_booking_that_no_longer_stands_is_refused_as_bad_slot(self, cancel, _on):
        def twin_booked_then_cancelled(**_kw):   # status moved on, but not to 'booked'
            ScholarshipApplication.objects.filter(pk=self.app.pk).update(
                interview_status='cancelled')
            return {'url': MEET + 'evt-new', 'event_id': 'evt-new'}

        with mock.patch('apps.scholarship.meeting.create_event',
                        side_effect=twin_booked_then_cancelled), \
                self.assertRaises(scheduling.SchedulingError) as cm:
            scheduling.book_slot(self.app, slot_id=self.slot_a.id)
        self.assertEqual(str(cm.exception), 'bad_slot')
        cancel.assert_called_once_with('evt-new')
        row = self._row()
        self.assertEqual((row.interview_status, row.interview_slot_id), ('cancelled', None))
        self.assertEqual(len(mail.outbox), 0)

    def test_a_failing_clean_up_never_hides_the_first_error(self, cancel, _on):
        cancel.side_effect = RuntimeError('google fell over')
        with mock.patch('apps.scholarship.meeting.create_event',
                        return_value={'url': MEET + 'evt-new', 'event_id': 'evt-new'}), \
                mock.patch.object(ScholarshipApplication, 'save', side_effect=DatabaseError('x')), \
                self.assertLogs('apps.scholarship.interview_booking', 'WARNING'), \
                self.assertRaises(DatabaseError):
            scheduling.book_slot(self.app, slot_id=self.slot_a.id)
        cancel.assert_called_once_with('evt-new')


@override_settings(INTERVIEW_SCHEDULING_ENABLED=True)
@mock.patch('apps.scholarship.meeting.meet_enabled', return_value=True)
@mock.patch('apps.scholarship.meeting.cancel_event', return_value=True)
class TestReviewerMailSaysInviteSentOnlyForThisMove(TestCase):
    """TD-1126: a reschedule whose move and fallback create both fail keeps the OLD event id on the
    row, so the reviewer mail must not claim a Google invite was sent. Google is mocked."""

    SENT = 'a Google invite has been sent'
    ADD = 'Add to your calendar'

    def setUp(self):
        self.reviewer = make_admin('reviewer')
        self.app = make_application('interviewing', reviewer=self.reviewer)
        self.slot_a = InterviewSlot.objects.create(
            application=self.app, reviewer=self.reviewer, start=_soon(days=3), duration_min=30)
        self.slot_b = InterviewSlot.objects.create(
            application=self.app, reviewer=self.reviewer, start=_soon(days=4), duration_min=30)
        with mock.patch('apps.scholarship.meeting.create_event',
                        return_value={'url': MEET + 'evt-held', 'event_id': 'evt-held'}):
            scheduling.book_slot(self.app, slot_id=self.slot_a.id)
        self.app = ScholarshipApplication.objects.get(pk=self.app.pk)
        mail.outbox.clear()

    def _reviewer_body(self):
        sent = [m for m in mail.outbox if self.reviewer.email in m.to]
        self.assertEqual(len(sent), 1)
        return sent[0].body

    def test_a_successful_move_says_the_invite_was_sent(self, cancel, _on):
        with mock.patch('apps.scholarship.meeting.update_event', return_value=True), \
                mock.patch('apps.scholarship.meeting.create_event') as create:
            scheduling.book_slot(self.app, slot_id=self.slot_b.id)
        create.assert_not_called()
        body = self._reviewer_body()
        self.assertIn(self.SENT, body)
        self.assertNotIn(self.ADD, body)

    def test_a_failed_move_with_a_working_fallback_create_says_the_invite_was_sent(self, cancel, _on):
        with mock.patch('apps.scholarship.meeting.update_event', return_value=False), \
                mock.patch('apps.scholarship.meeting.create_event',
                           return_value={'url': MEET + 'evt-new', 'event_id': 'evt-new'}):
            scheduling.book_slot(self.app, slot_id=self.slot_b.id)
        body = self._reviewer_body()
        self.assertIn(self.SENT, body)
        self.assertNotIn(self.ADD, body)

    def test_a_failed_move_and_failed_create_uses_the_add_to_your_calendar_mail(self, cancel, _on):
        with mock.patch('apps.scholarship.meeting.update_event', return_value=False), \
                mock.patch('apps.scholarship.meeting.create_event', return_value=None):
            scheduling.book_slot(self.app, slot_id=self.slot_b.id)
        self.assertEqual(ScholarshipApplication.objects.get(pk=self.app.pk)
                         .interview_calendar_event_id, 'evt-held')   # the old id is still on the row
        body = self._reviewer_body()
        self.assertNotIn(self.SENT, body)
        self.assertIn(self.ADD, body)
