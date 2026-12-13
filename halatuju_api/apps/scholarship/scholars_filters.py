"""The Scholars list's S6e facts, filters and sorts (S6e part 1a-A; owner, 11 Dec 2026; plan
`docs/plans/2026-12-11-s6e-s6f-mentoring-plan.md`, section 3a "Scholars list" and "mentoring details").

Everything here is an EXPRESSION on the list's one query (`scholars.annotate`), so no row costs a read.
The view (`views_admin/scholars.py`) decides who may use which filter or sort; this module only shapes.

LAST MET (Wipe Guard's condition, 11 Dec): ``last_met(mentor_id)``.
  * a MENTOR-ONLY reader (``mentor_id`` given): the latest ``met_on`` of THEIR OWN meetings with the scholar
    (``MentoringSession.mentor`` = them) — never a meeting with another mentor, the scholar's previous mentor
    included. Sorting by it, and the rhythm filters built on it, therefore cannot reveal anyone else's dates.
    S6e part 1c: and only those under the CURRENT (open) assignment, the admin's own rule, so a mentor's to-do
    cards (`my_pending`), their list and an admin's list narrowed to them count the same meetings (a stint of
    theirs that ended before this one is not "last met");
  * an ADMIN (``mentor_id`` None): the latest meeting under the scholar's CURRENT (open) assignment.

RHYTHM (``rhythm_q``): the cohort's ``mentor_meet_every_days`` (default 60). A scholar's next meeting is due
on ``Coalesce(last met, the day the current mentoring began) + rhythm``. The kinds:
  * ``meeting_due``   — met at least once, and the next meeting's day has come (the mentor's to-do card);
  * ``first_meeting`` — a mentor now, and no meeting with them yet (the mentor's to-do card);
  * ``not_met``       — a mentor now, and that day has come, met or not ("Not met in 60 days" tile).
Date arithmetic differs between the test database and Postgres, so the condition is built PER DISTINCT
RHYTHM (``rhythms()``, one small read, only when a rhythm filter is asked for).

STANDING (``standing_q``): the list's ``standing.standing_for`` reading in SQL, one `Case` in the same order,
each organisation's own minimum AND failing CGPA (``scholars.custom_lines``, the one read of both).

YEAR (``year_facts``): "Year 2 · since 03-2025" — counted from the day she was funded
(``results_expectations.funded_since``: the earliest of ``active_at`` / ``vircle_activated_at``, else
``awarded_at``). Served as the MONTH only (``YYYY-MM``) and never which stamp it came from.
"""
from datetime import timedelta
from decimal import Decimal

from django.db.models import (
    Case, CharField, DateField, Exists, F, IntegerField, OuterRef, Q, Subquery, Value, When,
)
from django.db.models.functions import Coalesce, Least, TruncDate
from django.utils import timezone

from . import maintenance_scope, standing
from .models import MentorAssignment, MentoringSession, ScholarshipCohort

RHYTHM_FILTERS = ('meeting_due', 'first_meeting', 'not_met')
#: The `?standing=` words that name a standing (`standing.STANDINGS`); the view keeps the older
#: `below_minimum` and `results_overdue` too.
STANDING_FILTERS = standing.STANDINGS


def default_rhythm():
    """The cohort field's own default (60): a file with no cohort follows it."""
    return ScholarshipCohort._meta.get_field('mentor_meet_every_days').default


def last_met(mentor_id=None):
    """The latest meeting day, as a subquery on the list (module docstring: whose meetings count)."""
    rows = MentoringSession.objects.filter(application=OuterRef('pk'))
    rows = rows.filter(assignment_id__isnull=False, assignment__ended_at__isnull=True)
    if mentor_id is not None:
        rows = rows.filter(mentor_id=mentor_id)
    return Subquery(rows.order_by('-met_on', '-id').values('met_on')[:1], output_field=DateField())


def mentor_since():
    """When the CURRENT mentoring began (the open assignment's start)."""
    return Subquery(MentorAssignment.objects.filter(application=OuterRef('pk'), ended_at__isnull=True)
                    .values('started_at')[:1])


def funded_from():
    """`results_expectations.funded_since` in SQL: the earlier of the two funding stamps (either may be
    blank), else the award. `Least` of two Coalesces, so neither backend's NULL rule decides it."""
    both = Least(Coalesce('active_at', 'vircle_activated_at'), Coalesce('vircle_activated_at', 'active_at'))
    return Coalesce(both, 'awarded_at')


def annotations(mentor_id=None):
    """The S6e annotations `scholars.annotate` adds (same query; the cohort is one join)."""
    return {
        'last_met': last_met(mentor_id),
        'mentor_since': mentor_since(),
        'funded_from': funded_from(),
        'intake_year': F('cohort__year'),
        'meet_every': Coalesce(F('cohort__mentor_meet_every_days'), Value(default_rhythm()),
                               output_field=IntegerField()),
    }


def _anchor():
    return Coalesce(F('last_met'), TruncDate(F('mentor_since')), output_field=DateField())


def rhythms():
    """Every rhythm a cohort uses, and the default (ONE read, only when a rhythm filter is asked for)."""
    return set(ScholarshipCohort.objects.values_list('mentor_meet_every_days', flat=True).distinct()) | {
        default_rhythm()}


def rhythms_of(apps):
    """`rhythms()` for these files only, from their LOADED cohorts (`select_related`; no read)."""
    days = (getattr(getattr(a, 'cohort', None), 'mentor_meet_every_days', None) for a in apps)
    return {default_rhythm() if d is None else d for d in days} | {default_rhythm()}


def rhythm_q(kind, every=None, today=None):
    """The rows of one rhythm kind (module docstring), on a queryset ANNOTATED by `scholars.annotate` and
    `with_anchor` (`rhythm_filter` does both). `every` = `rhythms()` (read here when not given)."""
    today = today or timezone.localdate()
    every = rhythms() if every is None else every
    due = None
    for days in sorted(every):
        one = Q(meet_every=days, meet_anchor__lte=today - timedelta(days=days))
        due = one if due is None else due | one
    base = maintenance_scope.in_maintenance_q() & Q(has_mentor=True)
    if kind == 'first_meeting':
        return base & Q(last_met__isnull=True)
    if kind == 'meeting_due':
        return base & Q(last_met__isnull=False) & due
    if kind == 'not_met':
        return base & due
    raise ValueError(kind)


def with_anchor(qs):
    """The anchor `rhythm_q` compares, annotated (only when a rhythm filter runs)."""
    return qs.annotate(meet_anchor=_anchor())


def rhythm_filter(qs, kind, every=None, today=None):
    """`qs` (annotated by `scholars.annotate`) narrowed to one rhythm kind."""
    return with_anchor(qs).filter(rhythm_q(kind, every, today))


def below_line_q(key, custom):
    """Latest accepted CGPA under THEIR organisation's `key` line (`maintenance_min_cgpa` or
    `maintenance_failing_cgpa`), the rest following the platform default. `custom` = `scholars.custom_lines()`."""
    from apps.courses.public import org_config
    own = {o: Decimal(str(v)) for o, v in custom[key].items()}
    cond = Q(latest_cgpa__lt=Decimal(str(org_config.default(key)))) & ~Q(owning_organisation_id__in=list(own))
    for org_id, line in own.items():
        cond |= Q(owning_organisation_id=org_id, latest_cgpa__lt=line)
    return cond


def standing_case(custom, overdue):
    """`standing.standing_for` as one SQL `Case`, in the same order, on an ANNOTATED queryset. `overdue` is
    `scholars.overdue_q` (it already leaves out a graduate and a result waiting this term)."""
    accepted = Q(latest_result_at__isnull=False)
    return Case(
        When(accepted & Q(latest_graduated=True), then=Value(standing.PERFORMING)),
        When(overdue, then=Value(standing.NOT_SUBMITTED)),
        When(Q(latest_result_at__isnull=True, pending_review=True), then=Value(standing.AWAITING_REVIEW)),
        When(Q(latest_result_at__isnull=True) | Q(latest_cgpa__isnull=True), then=Value(standing.NO_RESULT_YET)),
        When(below_line_q('maintenance_failing_cgpa', custom), then=Value(standing.FAILING)),
        When(below_line_q('maintenance_min_cgpa', custom), then=Value(standing.UNDERPERFORMING)),
        default=Value(standing.PERFORMING), output_field=CharField())


def standing_q(qs, kind, custom, overdue):
    """`qs` narrowed to one standing word (`STANDING_FILTERS`)."""
    return qs.annotate(standing_now=standing_case(custom, overdue)).filter(standing_now=kind)


def status_rank():
    """The Status pill's order as a number (S6e part 1c): on track, probation, on hold, ready to close, closed."""
    return Case(When(~maintenance_scope.in_maintenance_q(), then=Value(4)),
                *(When(maintenance_substate=word, then=Value(n))
                  for n, word in enumerate(('probation', 'on_hold', 'ready_to_close'), start=1)),
                default=Value(0), output_field=IntegerField())


def mentor_q(mentor_id):
    """The scholars whose CURRENT mentor is `mentor_id` (an ADMIN's filter; the view never runs it for a
    mentor-only reader)."""
    return Q(Exists(MentorAssignment.objects.filter(application=OuterRef('pk'), ended_at__isnull=True,
                                                    mentor_id=mentor_id)))


def year_facts(app, today=None):
    """`{number, since}` for one annotated row — year of funding (1 in the first twelve months) and the
    month it began (`YYYY-MM`) — or None when she was never funded."""
    start = app.funded_from
    if start is None:
        return None
    start = timezone.localdate(start)
    today = today or timezone.localdate()
    years = today.year - start.year - ((today.month, today.day) < (start.month, start.day))
    return {'number': max(years, 0) + 1, 'since': f'{start.year:04d}-{start.month:02d}'}


def next_meeting_due(app):
    """The day the next meeting is due (`rhythm_q`'s anchor + the cohort's rhythm), or None (no mentor)."""
    began = getattr(app, 'mentor_since', None)
    anchor = app.last_met or (timezone.localdate(began) if began is not None else None)
    if anchor is None or not getattr(app, 'has_mentor', False):
        return None
    return anchor + timedelta(days=app.meet_every)


def file_rhythm(app, *, mentor_id=None, mentoring=True):
    """S6e part 1c (g): ``intake`` for ONE file, and — for a reader of its mentoring (``mentoring``) —
    ``next_meeting_due`` and ``mentor_concerned`` by the LIST's own rules, in one read. ``mentor_id``: a mentor
    reading as one (either scope) — only their own meetings and their own open concern count (`last_met`)."""
    from .models import ScholarshipApplication
    from .scholars import _open_assignment, _open_concern
    if not mentoring:
        return {'intake': app.cohort.year if app.cohort_id else None}
    row = (ScholarshipApplication.objects.filter(pk=app.pk)
           .annotate(**annotations(mentor_id), has_mentor=Exists(_open_assignment(OuterRef('pk'))),
                     has_open_concern=Exists(_open_concern(OuterRef('pk'), mentor_id))).get())
    live = maintenance_scope.is_in_maintenance(app)
    return {'intake': row.intake_year, 'next_meeting_due': next_meeting_due(row) if live else None,
            'mentor_concerned': live and bool(row.has_open_concern)}


def file_last_met(app, mentor_id):
    """`last_met` for ONE file a mentor-only reader opens: their own meetings with this scholar, under the
    current assignment only (`last_met`)."""
    return (MentoringSession.objects.filter(application=app, mentor_id=mentor_id, assignment_id__isnull=False,
                                            assignment__ended_at__isnull=True)
            .order_by('-met_on', '-id').values_list('met_on', flat=True).first())
