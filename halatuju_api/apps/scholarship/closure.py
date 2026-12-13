"""Manual closure (the terminal step) — post-award lifecycle S6, widened by TD-352.

An application is CLOSED by hand by an officer, with a ``closure_reason`` recorded. Closure is
deliberately manual (owner decisions): there is no auto-close on graduation or on the last
tranche, and no clock on a stalled case — a human confirms the relationship has ended and WHY.

``closure_reason`` distinguishes the positive endings (``graduated`` = finished the programme;
``completed`` = the contractual support period was fulfilled, the programme may continue) from
the negative ones (``withdrawn`` / ``lapsed`` / ``terminated`` / ``stalled``).

TD-352 (owner ruling, option A, 2026-10-06): an application in play blocks a new one
(``services/apply_gate.py``), so a case that has STALLED — the student stopped answering, or the
case stopped moving — would hold her place for ever. An officer may close it, and once closed she
may apply again (``closed`` is a FINISHED status for the apply gate).

TD-488 (owner ruling 2026-11-07, supersedes the "from ANY in-play status" part of TD-352): close is
an EXTRAORDINARY step. Before an award it works only at ``submitted`` and ``recommended``
(``PRE_AWARD_CLOSEABLE``). From shortlisted / profile_complete / interviewing / interviewed the
case is declined instead (Reject, or the interview findings sent to Quality check), so the close
refuses with ``stage_not_closeable``. After an award nothing changed.

Closure is terminal within this lifecycle (no reopen path here). The graduation thank-you relay is
re-gated to remain available AFTER closure (see ``in_programme`` — ``submit_graduation_message``
accepts ``closed`` too), so a graduated student can still write to their sponsor once the file is
closed.
"""
import logging

from django.db import transaction
from django.utils import timezone

from . import usage as _usage
from .emails import send_application_closed_email
from .models import Disbursement, ScholarshipApplication, Sponsorship
from .services.apply_gate import IN_PLAY_STATUSES

#: ⚠ THE MODULE NAME, WRITTEN OUT (the `services/decline.py` convention): the AUDIT line's logger
#: is part of what the tests pin, so it must not move if this file ever does.
logger = logging.getLogger('apps.scholarship.closure')

#: Before a funder has committed — the CLASSIFICATION (role gate, email, sweep). Every pre-award
#: in-play status is here, closeable or not; PRE_AWARD | POST_AWARD == IN_PLAY (a test pins it).
PRE_AWARD_STATUSES = frozenset({
    'submitted', 'shortlisted', 'profile_complete', 'interviewing', 'interviewed', 'recommended',
})
#: A funder has committed (awarded) or the student is funded (active / maintenance).
POST_AWARD_STATUSES = frozenset({'awarded', 'active', 'maintenance'})

#: TD-488 (owner ruling 2026-11-07): the only pre-award stages a close works at. Submitted = the
#: case did not move on; recommended = no sponsor comes, the student stops responding, or says she
#: no longer wants the scholarship. Every other pre-award stage refuses ``stage_not_closeable``.
PRE_AWARD_CLOSEABLE = frozenset({'submitted', 'recommended'})

#: Where a close is valid. NO LONGER all of IN_PLAY_STATUSES (TD-488): the closeable pre-award
#: stages plus every post-award one ('awarded' is in, refused in practice by ``sponsorship_open``).
CLOSEABLE_FROM = PRE_AWARD_CLOSEABLE | POST_AWARD_STATUSES



def ever_awarded_q():
    """The ONE answer to "how many students were awarded" (a gift's card, the awards-per-month chart).

    Counts a student who is awarded, active or in maintenance now, or was CLOSED after funding
    began (`active_at`, stamped once and never cleared). ⚠ NOT `awarded_at` alone: an award that
    fell through before it became active (sponsor withdrew, student declined, lapse, hold) keeps its
    stamp, goes back to the pool and may later be rejected or closed — and is not an award
    (2026-10-22: the owner's test record, awarded then rejected, made the card read 66 against the
    list's 65). A close straight from `awarded` needs no live money (`sponsorship_open`), so it is a
    fallen-through award too."""
    from django.db.models import Q
    return Q(status__in=POST_AWARD_STATUSES) | Q(status='closed', active_at__isnull=False)


def award_ever_made_q():
    """Was an award EVER made on this case, even one that fell through? NOT a count (counts read
    `ever_awarded_q`). Data Safety S3, owner ruling 11 Dec 2026: the student delete guard
    (`apps.courses.student_delete_guard`) keeps a student whose case was ever awarded, and it fails
    closed, so it reads `ever_awarded_q` OR the award's own stamps: ``awarded_at`` (set once when a
    funder commits, never cleared, so it outlives a fallen-through award) and ``active_at`` (funded
    once, never cleared). The two signs disagree on purpose; a record that someone was awarded must
    keep its student either way."""
    from django.db.models import Q
    return ever_awarded_q() | Q(awarded_at__isnull=False) | Q(active_at__isnull=False)


#: Statuses that carry a live sponsorship BY NATURE: the agreement has bound and the student is
#: funded. The pre-existing funded close (S6) has always closed these with the sponsorship left as
#: it is, and still does — the sponsorship refusal below does not apply to them.
FUNDED_STATUSES = frozenset({'active', 'maintenance'})

#: The reasons-by-stage table (the web mirrors it in ``src/lib/closeOffer.ts``; a drift test reads
#: this file). Before an award only "no movement" or "the student withdrew" can be true; the
#: post-award reasons (graduated, completed, lapsed, terminated) describe a funded relationship.
PRE_AWARD_REASONS = ('stalled', 'withdrawn')
POST_AWARD_REASONS = ('graduated', 'completed', 'withdrawn', 'lapsed', 'terminated', 'stalled')

# The valid closure reasons (mirror ScholarshipApplication.CLOSURE_REASONS).
VALID_REASONS = {code for code, _label in ScholarshipApplication.CLOSURE_REASONS}

# Positive closures (finished well) vs negative — used for student/sponsor copy.
POSITIVE_REASONS = ('graduated', 'completed')

#: The sentence for ``sponsorship_open`` (the web shows its own translated copy of it).
SPONSORSHIP_OPEN_MESSAGE = (
    "This application holds a sponsor's offer or paid money. It cannot be closed here. "
    'Ask the platform owner.')   # releasing an awarded student is an owner decision (TD-366)


#: The sentence for ``stage_not_closeable`` (TD-488; the web shows its own translated copy).
STAGE_NOT_CLOSEABLE_MESSAGE = ('A case can be closed before an award only at Submitted or '
                               'Recommended. At this stage, use Reject, or write it in the '
                               'interview findings for Quality check.')


#: The sentence for ``decline_pending`` (as `reopen.reopen_decision` refuses, TD-349).
DECLINE_PENDING_MESSAGE = ('A decline is pending on this application. Cancel the pending decline '
                           'first; a close would otherwise race its email.')


class ClosureError(Exception):
    """Raised by close_application with a machine code for the view: 'not_closeable',
    'stage_not_closeable', 'bad_reason', 'reason_not_allowed', 'decline_pending',
    'sponsorship_open' or 'forbidden' (the view answers that one 403, never as a code)."""
    def __init__(self, code, message=''):
        self.code = code
        super().__init__(message or code)


def reasons_for(status):
    """The closure reasons an officer may record from ``status`` — () when it cannot be closed."""
    if status in PRE_AWARD_CLOSEABLE:
        return PRE_AWARD_REASONS
    if status in POST_AWARD_STATUSES:
        return POST_AWARD_REASONS
    return ()


def has_live_money(application):
    """True when ``application`` carries a LIVE sponsorship: a ``Sponsorship`` row whose status is
    in ``Sponsorship.HOLDING`` ('offered' — the offer is out, not yet cancelled / lapsed /
    declined; or 'active' — accepted), OR any ``Disbursement`` whose status is in
    ``Disbursement.PAID`` ('released' — money paid out, e.g. a grandfathered student paid before
    her in-app acceptance). 'cancelled' / 'lapsed' sponsorships and scheduled / due / withheld /
    returned tranches do not count."""
    return (application.sponsorships.filter(status__in=Sponsorship.HOLDING).exists()
            or application.disbursements.filter(status__in=Disbursement.PAID).exists())


def _send_closed_email(application, closure_reason):
    """Best-effort: tell the student her application is closed and she may start again. The
    sender answers False on failure (or a missing address); that is logged, never raised."""
    name = getattr(application.profile, 'name', '') if application.profile else ''
    with _usage.usage_context(application=application):
        sent = send_application_closed_email(
            to_email=application.notify_email, applicant_name=name,
            programme_name=application.cohort.name, lang=application.locale,
            closure_reason=closure_reason)
    if not sent:
        logger.warning('close_application: app %s is closed but the closed email did not go '
                       '(no address, or the send failed) — tell the student by hand.',
                       application.id)
    return sent


def _withdraw_proposed_times(row, now):
    """Inside the close's transaction (a plain write, so a rollback undoes it): every PROPOSED
    interview time is withdrawn, so the student cannot book one after the close."""
    row.interview_slots.filter(is_active=True).update(is_active=False, updated_at=now)


def _booking_ahead(row, now):
    """A booked interview that has NOT YET HAPPENED. ⚠ A booking stays 'booked' after the
    interview takes place (there is no 'done' status), so a past start is the record of an
    interview that happened and is never voided (review round 2, the blocker)."""
    return (row.interview_status == 'booked' and row.interview_start is not None
            and row.interview_start > now)


def _void_booking(pk):
    """AFTER COMMIT (``transaction.on_commit``): void a future booking — the Meet event cancelled,
    the booking cleared, the reviewer told — through the existing teardown
    (`scheduling.release_for_unassign`), WITHOUT its student notice (the close emails her itself).
    Outside the close's transaction and its row lock, so a rollback can never leave a deleted
    calendar event or a sent email. Re-reads the row and acts only if it is still closed with the
    booking still ahead."""
    from . import scheduling
    app = ScholarshipApplication.objects.filter(pk=pk).first()
    if app is None or app.status != 'closed' or not _booking_ahead(app, timezone.now()):
        return
    scheduling.release_for_unassign(
        app, student_notice=False, reason='Application closed by an officer',
        reviewer_reason='The application was closed by an officer.')


def close_application(application, *, closure_reason, by_email='', pre_award_allowed=True,
                      actor=None):
    """Manually close an application. Stamps closed_at / closed_by, flips status to 'closed' and
    returns the application. Checked in this order, each a ``ClosureError`` code:

      1. ``not_closeable`` — the status is not in play. A finished application (rejected /
         withdrawn / closed / expired) cannot be closed again.
         ``forbidden`` — the LOCKED status is pre-award and ``pre_award_allowed`` is False. The
         view passes ``admin is super or org_admin`` (lead decision, review round 1) and answers
         403; judging it here, on the locked row, means a status that moved under the view cannot
         slip a pre-award close past the role gate. It defaults to True for in-process callers
         (management code, tests), which carry no role.
         ``stage_not_closeable`` — TD-488 (owner 2026-11-07): an in-play pre-award stage that is
         not in CLOSEABLE_FROM (shortlisted / profile_complete / interviewing / interviewed). The
         case is declined there instead (Reject, or the interview findings sent to QC).
      2. ``bad_reason`` — blank, or not one of ``CLOSURE_REASONS``.
      3. ``reason_not_allowed`` — the reason does not fit the stage. The table:

           from submitted / recommended           -> stalled, withdrawn
           from awarded / active / maintenance    -> graduated, completed, withdrawn, lapsed,
                                                     terminated, stalled

      4. ``decline_pending`` — a decline marker is set (``pending_rejection_category`` or
         ``decline_due_at``), the same refusal `reopen.reopen_decision` makes (TD-349): the
         embargoed decline is cancelled through its own door first, never overtaken by a close.
      5. ``sponsorship_open`` — ONE DOOR PER JOB. From any status OTHER than active / maintenance,
         the close REFUSES while ``has_live_money`` holds (a HOLDING sponsorship, or a released
         tranche). Closing never cancels or lapses a sponsorship. In practice an 'awarded'
         application always carries a HOLDING sponsorship (``sponsorship.fund_student`` writes
         both), so an awarded case CANNOT be closed here — and there is today no admin door that
         releases it either once the offer email has gone (TD-366, an owner decision: the sponsor's
         ``cancel_offer`` refuses after notification, the lapse runs only on an armed deadline, the
         contractual reject is barred from 'awarded', and released tranches keep the money live).
         The cockpit therefore does not offer the Close card at 'awarded' at all. Active and
         maintenance carry a live sponsorship by nature and close exactly as before (S6): no
         money side effect — the disbursement ledger is historical, and
         ``disbursement.release_tranche`` refuses to pay a closed student, so a leftover
         scheduled tranche simply becomes un-releasable.

    The status is re-read under a row lock (``select_for_update``; a no-op on SQLite) so the
    checks judge the row as it is now, and the in-memory ``application`` is refreshed from the
    database afterwards. A PRE-award close also withdraws any proposed interview times inside the
    transaction, and — only for a booking still AHEAD (a past one is the record of an interview
    that happened) — voids it AFTER COMMIT (``_void_booking``: the Meet event, the reviewer's
    notice; never on a rollback).

    After the write: one AUDIT log line naming the status it was closed FROM (no DB field holds
    it); then, for a close from a PRE-award status only, the student is sent
    ``send_application_closed_email`` in its OFFICER variant (``closure_reason`` given: "closed by
    our team … you may apply again in a later round" — never the auto-expiry "not completed in
    time"), best-effort, with a WARNING when it answers False. No email from awarded / active / maintenance: that notice invites a fresh application
    and does not fit a student who was funded or holds an award — her closure is told through the
    in-programme page as before. The email is sent OUTSIDE the transaction, so it never goes for
    a close that rolled back (the one caller, the admin view, is not inside an outer atomic).

    ``actor`` (the admin who pressed Close; the view passes it) gets a `case_closed` row on their own
    activity list (common profile S3), in the same transaction. None — management code — writes none.
    An open mentoring assignment ends with the file in the same transaction (S7b,
    `mentoring.end_for_closure`: reason "File closed", no email).
    """
    if application is None or application.pk is None:
        raise ClosureError('not_closeable')
    with transaction.atomic():
        row = (ScholarshipApplication.objects.select_for_update()
               .filter(pk=application.pk).first())
        if row is None or row.status not in IN_PLAY_STATUSES:
            raise ClosureError('not_closeable')
        closed_from = row.status
        if closed_from in PRE_AWARD_STATUSES and not pre_award_allowed:
            raise ClosureError('forbidden')
        if closed_from not in CLOSEABLE_FROM:
            raise ClosureError('stage_not_closeable', STAGE_NOT_CLOSEABLE_MESSAGE)
        if closure_reason not in VALID_REASONS:
            raise ClosureError('bad_reason')
        if closure_reason not in reasons_for(closed_from):
            raise ClosureError('reason_not_allowed')
        if row.pending_rejection_category or row.decline_due_at:
            raise ClosureError('decline_pending', DECLINE_PENDING_MESSAGE)
        if closed_from not in FUNDED_STATUSES and has_live_money(row):
            raise ClosureError('sponsorship_open', SPONSORSHIP_OPEN_MESSAGE)
        row.status = 'closed'
        row.closure_reason = closure_reason
        row.closed_at = timezone.now()
        row.closed_by = (by_email or '')[:254]
        row.save(update_fields=['status', 'closure_reason', 'closed_at', 'closed_by'])
        # Student maintenance S1: the file's activity log records the close, in this transaction.
        from . import activity
        from .models.activity import EVENT_CLOSED
        activity.log_event(row, EVENT_CLOSED, actor_email=by_email,
                           meta={'reason': closure_reason, 'from': closed_from})
        # S7b: an open mentoring assignment ends with the file ("File closed", no email).
        from . import mentoring
        mentoring.end_for_closure(row, by=by_email)
        from . import staff_activity
        staff_activity.record(actor, staff_activity.CASE_CLOSED, row,
                              meta={'reason': closure_reason, 'from_status': closed_from})
        if closed_from in PRE_AWARD_STATUSES:
            _withdraw_proposed_times(row, row.closed_at)
            if _booking_ahead(row, row.closed_at):
                pk = row.pk
                transaction.on_commit(lambda: _void_booking(pk))
    application.refresh_from_db()
    logger.info('AUDIT application_closed app_id=%s from=%s reason=%s by=%s',
                application.id, closed_from, closure_reason, by_email or '?')
    if closed_from in PRE_AWARD_STATUSES:
        _send_closed_email(application, closure_reason)
    return application
