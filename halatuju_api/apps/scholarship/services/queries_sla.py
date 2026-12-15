"""
Open clarification queries, the SLA clock on them, and assignment readiness.

Moved here VERBATIM from `apps/scholarship/services.py` at code health H15 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
Changed since: which open items hold a case (``_holding_q``), owner's cool-off ruling 15 Dec 2026.
"""
from django.utils import timezone

from ..check2_specs import DOC_TIERS, USEFUL


# ── Check 2 STEP 2/3 — the query SLA clock (design §5) ───────────────────────
# Statuses where the post-submit query clock is live (submitted, not yet decided).
# V3 (#6): the query SLA / notify-email window. 'interviewed' DROPPED — once the case reaches
# interviewed the interview is concluded and querying is LOCKED (querying_locked), so the resolve
# endpoint refuses a clarify answer; a notify/reminder email to an interviewed student would invite
# an answer the API rejects. The window is now the answerable statuses only.
QUERY_SLA_ACTIVE_STATUSES = ('profile_complete', 'interviewing')


def open_clarify_queries(application):
    """The student's still-open Check-2 AI clarify queries (the ones the SLA governs)."""
    return application.resolution_items.filter(source='check2', kind='clarify', status='open')


def query_sla_days(application):
    """Days the student has to answer — the organisation's ``query_answer_days`` (org-timing
    Sprint 1; until then the intake round's ``query_response_sla_days``). ⚠ Also the
    reviewer-assignment floor: ``is_ready_for_assignment`` reads this same number."""
    from apps.courses import org_config
    return org_config.value(application.owning_organisation, 'query_answer_days')


def query_reminder_lead_days(application):
    """How many days before the answer deadline the one query reminder goes — the
    organisation's ``query_reminder_lead_days`` (org-timing Sprint 1; was a literal 2)."""
    from apps.courses import org_config
    return org_config.value(application.owning_organisation, 'query_reminder_lead_days')


def query_reminder_is_due(application, sla):
    """Is `application`'s one query reminder due, given its `query_sla` reading? ONE rule for the live
    sweep (`query_emails.send_query_reminders`) and the dry run (TD-370: the dry run measured the
    submit clock while the live sweep measures the latest open query's own clock, so it could report
    a reminder the live run would never send): due once the days left have fallen to the lead."""
    return sla['days_left'] is not None and sla['days_left'] <= query_reminder_lead_days(application)


def query_sla(application, now=None):
    """The Check-2 query SLA clock. V3 (#8): each open clarify query runs its OWN clock from when
    it was RAISED (``ResolutionItem.created_at``), not one shared clock from submit — so a query
    raised on day 6 is no longer BORN already-lapsed (notified but reminder-less). Returns
    ``{active, deadline, lapsed, open_count, days_left}``:
      - active     — there are open clarify queries (the clock is meaningfully running)
      - deadline   — the LATEST open query's per-item deadline (the last one to expire); falls back
                     to submit + SLA days when there are no open queries (the assignment-gate floor)
      - lapsed     — every open query has passed its own window (or none are open and submit+SLA has)
      - open_count — open clarify queries
      - days_left  — whole days until ``deadline`` (negative once lapsed; None before submit)."""
    from datetime import timedelta
    now = now or timezone.now()
    start = application.profile_completed_at
    if start is None:
        return {'active': False, 'deadline': None, 'lapsed': False,
                'open_count': 0, 'days_left': None}
    sla_days = query_sla_days(application)
    open_items = list(open_clarify_queries(application))
    open_count = len(open_items)
    # Per-item deadline = when each query was raised + the SLA window (fall back to `start` for a
    # legacy row with no created_at). The app-level deadline is the LATEST to expire, so the app
    # is only 'lapsed' once EVERY open query has had its full window. No open items → the submit
    # clock is the floor (mirrors the old behaviour + keeps the assignment gate from waiting forever).
    submit_deadline = start + timedelta(days=sla_days)
    if open_items:
        deadline = max((it.created_at or start) + timedelta(days=sla_days) for it in open_items)
    else:
        deadline = submit_deadline
    return {
        'active': open_count > 0,
        'deadline': deadline,
        'lapsed': now >= deadline,
        'open_count': open_count,
        'days_left': (timezone.localtime(deadline).date() - timezone.localtime(now).date()).days,
    }


#: Owner's cool-off ruling (15 Dec 2026, decisions.md): an OPTIONAL upload never makes a submitted
#: case wait before it is ready for a reviewer. Optional = a Check 2 document ask that the approved
#: tier table marks Useful (read the same way as ``ask_tiers.weight_for``). Every question, every
#: upload a reviewer asks for (even a bill) and every other upload the student is asked for waits.
#: The 5-day floor (``assignment_window_end``) stays for every case.
_OPTIONAL_UPLOAD_CODES = frozenset(code for code, tier in DOC_TIERS.items() if tier == USEFUL)

#: The list annotation's name (TD-162). Read by `is_ready_for_assignment` when it is present.
OPEN_STUDENT_TASKS_ANNOTATION = 'annot_has_open_student_tasks'


def _holding_q():
    """The ONE rule for "this open item makes the case wait", as a filter on ResolutionItem. Read by
    BOTH shapes below (per row and the list's EXISTS), so they cannot drift. An item holds when it
    is open, not a staff-only 'human' item, and one of:
      - source 'officer': anything a reviewer asked, whatever paper it names;
      - source 'check2': any ask except an optional upload (a 'doc' ask with a Useful code);
      - source 'system': a document request the student sees (``STUDENT_DOC_REQUEST_CODES``),
        unless it is flagged ``needs_officer_eye`` (she failed it K times; only our team can act).
        System tickets she never sees (``*_not_genuine``, ``*_name_mismatch``, confirms) do not hold.
    Lead's ruling (1) under the owner's cool-off ruling, 15 Dec 2026; the flag, lead's ruling of the
    same day (a case waits only for what the student can still do). Officer and Check 2 items hold
    even when flagged. The flag is JSON true (``views/document_attempts._flag_needs_officer_eye``);
    a missing key, false or null holds as before. Spelled out ("missing OR null OR not true")
    because ``~Q(key=True)`` alone drops a missing key (SQL NULL) on both databases."""
    from django.db.models import Q

    from ..resolution import STUDENT_DOC_REQUEST_CODES   # lazy: resolution imports services
    optional_upload = Q(kind='doc', code__in=_OPTIONAL_UPLOAD_CODES)
    not_held_for_our_team = (Q(params__needs_officer_eye__isnull=True)    # key missing
                             | Q(params__needs_officer_eye=None)           # JSON null
                             | ~Q(params__needs_officer_eye=True))
    return (Q(status='open') & ~Q(kind='human')
            & (Q(source='officer')
               | (Q(source='check2') & ~optional_upload)
               | (Q(source='system', code__in=STUDENT_DOC_REQUEST_CODES) & not_held_for_our_team)))


def open_student_tasks(application):
    """Every still-open item the student owes that HOLDS reviewer assignment (``_holding_q``).
    Broader than ``open_clarify_queries`` (which is only the clarify-SLA subset). Read by
    ``is_ready_for_assignment``."""
    return application.resolution_items.filter(_holding_q())


def with_open_student_tasks(queryset):
    """TD-162 (2026-10-03): the applicant LIST asks ``is_ready_for_assignment`` of every row, and
    each row used to cost its own ``open_student_tasks(...).exists()``. This annotates the same
    question onto the list's queryset as ONE ``EXISTS`` column, built from the same filter, and
    ``is_ready_for_assignment`` reads it when it is there. Same answer, one query for the page."""
    from django.db.models import Exists, OuterRef

    from ..models import ResolutionItem
    if OPEN_STUDENT_TASKS_ANNOTATION in queryset.query.annotations:   # TD-505: annotate ONCE
        return queryset
    return queryset.annotate(**{OPEN_STUDENT_TASKS_ANNOTATION: Exists(
        ResolutionItem.objects.filter(_holding_q(), application=OuterRef('pk')))})


def is_ready_for_assignment(application, now=None):
    """The Check-3 assignment gate: an application is ready when ALL student-assigned tasks
    that hold (``_holding_q``; an optional upload never holds) are done OR the SLA window (the organisation's ``query_answer_days`` from submit,
    platform default 5) has lapsed — whichever comes first
    (proceed-as-is, flagged for the reviewer). Never ready before submission.

    V3 (#8, owner decision 2026-07-03): the FLOOR here is the SUBMIT clock (submit + SLA days),
    DECOUPLED from a late query's own per-item deadline — so a query raised late can't push the
    review start back forever. The per-item clock (``query_sla``) governs the student REMINDER,
    not this floor."""
    if application.profile_completed_at is None:
        return False
    if not _has_open_student_tasks(application):
        return True
    now = now or timezone.now()
    return now >= assignment_window_end(application)


def _has_open_student_tasks(application):
    has_open = getattr(application, OPEN_STUDENT_TASKS_ANNOTATION, None)   # TD-162: the list's
    if has_open is None:
        has_open = open_student_tasks(application).exists()
    return bool(has_open)


def assignment_window_end(application):
    """When the submit-clock floor lapses: ``profile_completed_at`` + the organisation's
    ``query_answer_days``. None before the profile is complete. The ONE place that sum is made:
    ``is_ready_for_assignment`` and ``ready_on`` both read it."""
    from datetime import timedelta
    if application.profile_completed_at is None:
        return None
    return application.profile_completed_at + timedelta(days=query_sla_days(application))


def ready_on(application, now=None):
    """F1 / I-13: the moment the 5-day window ends, for a case that is NOT ready now because a
    student task is still open; None when it is ready already or the profile is not complete.
    Derived from ``is_ready_for_assignment``'s own pieces, not a second copy of the rule."""
    if is_ready_for_assignment(application, now):
        return None
    return assignment_window_end(application)


def ready_to_assign(queryset, now=None, organisation=None):
    """The queryset form of ``is_ready_for_assignment`` — ONE rule, two spellings (2026-11-05).

    Keeps the rows that are READY: ``profile_completed_at`` set AND (no open student task OR
    ``now >= profile_completed_at + the organisation's query_answer_days``). The grace is
    PER ORGANISATION, so a queryset pooling several organisations (a super's) reads each row's
    own number: the organisations that changed it (one ``org_config.custom_values`` read), and
    the platform default for everybody else, an organisation-less row included.
    ``test_ready_to_assign`` pins this against the per-row function.

    ``organisation``: pass it ONLY when the queryset is already fenced to that one organisation
    (every caller below the org fence): its own grace is then read from the object in hand, with no
    query for the map. A pooled (super) queryset passes nothing and reads the map."""
    from datetime import timedelta

    from django.db.models import Q

    from apps.courses import org_config
    now = now or timezone.now()
    if OPEN_STUDENT_TASKS_ANNOTATION not in queryset.query.annotations:
        queryset = with_open_student_tasks(queryset)
    if organisation is None:
        custom = org_config.custom_values('query_answer_days')
    else:
        v = org_config.stored(organisation, 'query_answer_days')
        custom = {} if v is None else {organisation.id: v}
    past = Q()
    for org_id, days in custom.items():
        past |= Q(owning_organisation_id=org_id, profile_completed_at__lte=now - timedelta(days=days))
    past |= (~Q(owning_organisation_id__in=list(custom))
             & Q(profile_completed_at__lte=now - timedelta(days=org_config.default('query_answer_days'))))
    return queryset.filter(profile_completed_at__isnull=False).filter(
        Q(**{OPEN_STUDENT_TASKS_ANNOTATION: False}) | past)


def assignable_now(queryset, now=None, organisation=None):
    """The cases that can be assigned NOW — the Overview's "Unassigned" card (owner, 2026-11-05,
    option A): Awaiting review, nobody holds it, no verdict, and READY by ``ready_to_assign``.
    The card's count and the Applications list's ``?ready=1`` both read this."""
    return ready_to_assign(queryset.filter(
        status='profile_complete', assigned_to__isnull=True, verdict_decided_at__isnull=True), now, organisation)
