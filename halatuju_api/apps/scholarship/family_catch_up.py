"""Family list P2, review round 3 must-fix (owner ruling A): the day-7 catch-up.

For ``FAMILY_QUIET_DAYS`` after go-live, a family ask newly raised on an OLD case does not clear
``query_raised_notified_at`` (``family_asks.family_raise_is_silent``), so the hourly sweep sends no
email about it (the daily reminder goes once per case near the deadline, so it is no dependable
stand-in). The catch-up runs once, on or after the day-7 line
(``FAMILY_EARNERS_LIVE_AT + FAMILY_QUIET_DAYS``): for each old case whose family ask is still open
it clears ``query_raised_notified_at`` and stamps ``family_catch_up_at``, in one save. The NEXT
hourly sweep (``send_due_query_emails``) then sends the normal query-raised email. Nothing here
sends mail or writes any new words.

A case is a candidate only when ALL of these hold:
  (a) ``profile_completed_at`` is set and before ``FAMILY_EARNERS_LIVE_AT`` (an old case);
  (b) the clock is at or after the day-7 line (before it nobody is selected);
  (c) an ask with a code in ``FAMILY_ASK_CODES`` is open and the student can see it (the same
      list the email counts, ``query_items.open_student_items``);
  (d) ``family_catch_up_at`` is empty (once per case, for good, even when the ask is raised again);
  (e) the hourly sweep can email it: the student-query switch is on, the status is one the sweep
      reads (``QUERY_SLA_ACTIVE_STATUSES``; a decided case is out) and it is inside the sweep's due
      window;
  (f) ``query_raised_notified_at`` is set. When it is empty the sweep emails her anyway, so she is
      not a candidate and is not stamped.
There is no reliable "raised at" time for the ask: ``created_at`` is not moved when a document ask
is re-opened. So (f) does not compare the stamp with the raise; when unclear, the email goes.
"""
from django.utils import timezone

from . import family_asks

NOT_YET = 'not_yet'
SWITCHED_OFF = 'switched_off'


def day_seven_line():
    """The moment the old-case quiet ends: ``FAMILY_EARNERS_LIVE_AT + FAMILY_QUIET_DAYS``."""
    return family_asks.FAMILY_EARNERS_LIVE_AT + family_asks.FAMILY_QUIET_DAYS


def _has_open_family_ask(application):
    from .services.query_items import open_student_items
    return any(item.code in family_asks.FAMILY_ASK_CODES for item in open_student_items(application))


def catch_up_candidates(ids=(), now=None):
    """``(reason, applications)``. ``reason`` is ``NOT_YET`` (before the day-7 line) or
    ``SWITCHED_OFF`` (the student-query switch is off) with no applications, else ``None`` with the
    candidates, in id order. Reads only."""
    from django.conf import settings
    from .models import ScholarshipApplication
    from .services.queries_sla import QUERY_SLA_ACTIVE_STATUSES
    from .services.query_emails import _query_email_due_window
    now = now or timezone.now()
    if now < day_seven_line():
        return NOT_YET, []
    if not getattr(settings, 'CHECK2_STUDENT_QUERIES_ENABLED', False):
        return SWITCHED_OFF, []
    qs = (ScholarshipApplication.objects
          .filter(_query_email_due_window(now),
                  status__in=QUERY_SLA_ACTIVE_STATUSES,
                  profile_completed_at__isnull=False,
                  profile_completed_at__lt=family_asks.FAMILY_EARNERS_LIVE_AT,
                  query_raised_notified_at__isnull=False,
                  family_catch_up_at__isnull=True,
                  resolution_items__code__in=family_asks.FAMILY_ASK_CODES,
                  resolution_items__status='open')
          .distinct().order_by('id'))
    if ids:
        qs = qs.filter(id__in=list(ids))
    return None, [app for app in qs if _has_open_family_ask(app)]


def apply_catch_up(ids=(), now=None):
    """Select as ``catch_up_candidates`` and, for each, clear ``query_raised_notified_at`` and set
    ``family_catch_up_at`` in ONE save. Returns ``(reason, ids written)``. Sends nothing."""
    from django.db import transaction
    now = now or timezone.now()
    with transaction.atomic():
        reason, apps = catch_up_candidates(ids, now)
        for app in apps:
            app.query_raised_notified_at = None
            app.family_catch_up_at = now
            app.save(update_fields=['query_raised_notified_at', 'family_catch_up_at'])
    return reason, [app.id for app in apps]
