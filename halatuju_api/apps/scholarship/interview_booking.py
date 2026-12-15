"""The calendar event of ONE interview booking attempt (TD-532).

`scheduling.book_slot` calls Google BEFORE it takes the row lock (a lock must never wait on Google,
TD-368), so what commits meanwhile can overtake the event work: a close, a fresh menu, a cancel, or
the student's own second click. This object owns that work, so every way out of a booking leaves
the calendar as the database says it is:

  * ``prepare`` moves the booked event (a reschedule) or creates a new one. It no longer deletes
    the old event up front: that waits for ``finish``.
  * ``undo`` runs when the booking does NOT commit (refused under the lock, overtaken by another
    booking, or any error, a database one included): it deletes the event this attempt created, or
    moves the event it moved to the time the COMMITTED row holds (not the time read before Google:
    a twin click may have moved the booking meanwhile).
  * ``finish`` runs once the booking has committed (`transaction.on_commit`): it deletes the old
    event, but only when a new event really replaced it. (The old code deleted it before the lock,
    so a refused booking lost it.)
  * ``overtaken`` tells the locked re-read that another booking committed while Google was called
    (two clicks each made a Meet event before either took the lock).

``write_booking`` is the booking's own row write, moved here from `book_slot` to keep that file
inside its line budget. Every Google call is best-effort (``meeting`` never raises), so none of this can fail a booking.
"""
import logging

from . import meeting
from .models import ScholarshipApplication

logger = logging.getLogger(__name__)


def _booking_of(application):
    """What a booking attempt must find unchanged under the lock to write its own."""
    return (application.interview_status, application.interview_slot_id,
            application.interview_calendar_event_id or '')


class BookingEvent:
    def __init__(self, application):
        self._seen = _booking_of(application)
        self.prev_event = application.interview_calendar_event_id or ''
        self._prev_url = application.interview_meeting_url
        self._pk = application.pk
        self._moved = False
        self.result = None

    def prepare(self, slot, *, summary, attendee_emails):
        """Move the booked event to ``slot`` (reschedule), else create a fresh one. Returns the
        ``{'url', 'event_id'}`` to store, or None when Google gave nothing (Meet off or failed)."""
        if self.prev_event and meeting.meet_enabled():
            if meeting.update_event(self.prev_event, start=slot.start, duration_min=slot.duration_min):
                self._moved = True
                self.result = {'url': self._prev_url, 'event_id': self.prev_event}
        if self.result is None:
            self.result = meeting.create_event(
                summary=summary, description='B40 Assistance Programme interview.',
                start=slot.start, duration_min=slot.duration_min, attendee_emails=attendee_emails)
        return self.result

    def _new_event(self):
        event_id = (self.result or {}).get('event_id') or ''
        return event_id if event_id != self.prev_event else ''

    def overtaken(self, locked_application):
        """True when the locked row's booking is not the one this attempt read before Google."""
        return _booking_of(locked_application) != self._seen

    def undo(self):
        """The booking did not commit: leave no event of this attempt behind. A moved event goes
        where the COMMITTED row says (a twin click may have moved the booking meanwhile); a row
        that no longer holds it needs nothing. Never raises: a clean-up failure must not hide the
        first error or turn a standing booking into a 500."""
        try:
            new_event = self._new_event()
            if new_event:
                meeting.cancel_event(new_event)
            elif self._moved:
                row = (ScholarshipApplication.objects.filter(pk=self._pk)
                       .values('interview_status', 'interview_calendar_event_id',
                               'interview_start', 'interview_slot__duration_min').first())
                if (row and row['interview_status'] == 'booked' and row['interview_start']
                        and row['interview_calendar_event_id'] == self.prev_event):
                    meeting.update_event(self.prev_event, start=row['interview_start'],
                                         duration_min=row['interview_slot__duration_min'])
        except Exception:
            logger.warning('interview booking: undo failed for application %s', self._pk,
                           exc_info=True)

    def finish(self):
        """The booking committed: drop the old event, but only when a NEW event replaced it (a
        failed move AND a failed create keep the old one, which the row still points at)."""
        if self.prev_event and not self._moved and self._new_event():
            meeting.cancel_event(self.prev_event)


def write_booking(application, slot, result, now):
    """The booking fields, written by `scheduling.book_slot` under the lock it took."""
    application.interview_slot = slot
    application.interview_start = slot.start
    application.interview_status = 'booked'
    application.interview_cancelled_at = None
    if result is not None:
        application.interview_meeting_url = result.get('url', '') or application.interview_meeting_url
        application.interview_calendar_event_id = result.get('event_id', '') or application.interview_calendar_event_id
        if result.get('url'):
            application.interview_meeting_provider = 'google_meet'
    # Set on EVERY (re)booking so reminder-notice (interview_start − interview_booked_at) reflects
    # the CURRENT slot — a reschedule to a sooner time then correctly re-gates the 24h/1h reminders.
    application.interview_booked_at = now
    application.interview_confirmation_sent_at = now
    application.interview_reminded_1d_at = None
    application.interview_reminded_1h_at = None
    application.save(update_fields=[
        'interview_slot', 'interview_start', 'interview_status', 'interview_cancelled_at',
        'interview_meeting_url', 'interview_calendar_event_id', 'interview_meeting_provider',
        'interview_booked_at', 'interview_confirmation_sent_at',
        'interview_reminded_1d_at', 'interview_reminded_1h_at',
    ])
