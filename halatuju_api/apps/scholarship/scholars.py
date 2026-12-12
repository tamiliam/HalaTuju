"""The officer's Scholars list and maintenance file — the READS (student maintenance Sprint 2).

Roadmap `docs/plans/2026-10-29-student-maintenance-roadmap.md`; design of record: the owner-approved
canvas (2026-10-29). The views in `views_admin/scholars.py` fence and scope; this module only shapes
what the fenced queryset holds, so nothing here can widen what an officer reaches.

WHO IS LISTED. `maintenance_scope.in_maintenance_q()` — the ONE predicate (awarded with a live wallet,
active, maintenance); `?closed=1` lists the closed students who still have a file
(`maintenance_scope.has_file_q()` minus the in-maintenance ones). Nothing else decides it.

STANDING (S4a) is `standing.py`'s, from the latest ACCEPTED result and the organisation's
thresholds; a result awaiting review never moves it (it reads `awaiting_review`).

MENTOR (S7b): the current mentor's name (one subquery on the list query), whether the student asked
for help (`ASKED_FOR_HELP_Q`), and the No mentor / Asked for help counts. The VIEW strips all of it for a
role that may not see the Mentoring tab (`mentoring.may_act`). S7c: "Mentor concerned" — a meeting the
mentor logged with a concern staff have not marked handled (`MENTOR_CONCERNED_Q`), its row chip, its filter
and its count, stripped the same way.
"""
from decimal import Decimal

import re

from django.db.models import Count, Exists, F, OuterRef, Q, Subquery

from apps.courses import public as courses_public

from . import card_display, maintenance_scope, scholars_filters, standing
from .results_review import PENDING, accepted, latest_accepted
from .models import (
    BursaryAgreement, Disbursement, MentorAssignment, MentoringSession, ResultsExpectation,
    ScholarshipApplication, SemesterResult, StudentActivity,
)

#: The sub-states an officer may filter on (the model's choices).
SUBSTATES = ('on_track', 'probation', 'on_hold', 'ready_to_close')

#: `?sort=` keys → order_by. Every key ends on `id` so a page is stable. ⚠ A student with no
#: result / no activity sorts LAST in BOTH directions (`nulls_last`): Postgres puts NULLs first on
#: DESC, so "highest CGPA first" would otherwise open on every student who has none.
SORTS = {
    'name': ('profile__name', 'id'), '-name': ('-profile__name', '-id'),
    'cgpa': (F('latest_cgpa').asc(nulls_last=True), 'id'),
    '-cgpa': (F('latest_cgpa').desc(nulls_last=True), '-id'),
    'activity': (F('last_activity_at').asc(nulls_last=True), 'id'),
    '-activity': (F('last_activity_at').desc(nulls_last=True), '-id'),
    'due': (F('next_due').asc(nulls_last=True), 'id'),
    '-due': (F('next_due').desc(nulls_last=True), '-id'),
    # S6e part 1a-A: Year (Year 1 first = funded most recently first) and the last meeting (`last_met`:
    # a mentor-only reader's OWN meetings, `scholars_filters`).
    'year': (F('funded_from').desc(nulls_last=True), 'id'),
    '-year': (F('funded_from').asc(nulls_last=True), '-id'),
    'met': (F('last_met').asc(nulls_last=True), 'id'),
    '-met': (F('last_met').desc(nulls_last=True), '-id'),
    # S6e part 1c (e): the Status column (admins only — never in a mentor's `MENTOR_SORTS`), in the pill's order.
    'status': (scholars_filters.status_rank().asc(), 'id'), '-status': (scholars_filters.status_rank().desc(), '-id'),
    'id': ('id',), '-id': ('-id',),
}
DEFAULT_SORT = 'name'
MAX_PAGE_SIZE = 100
_ZERO = Decimal('0')
_CENTS = Decimal('0.01')


def _two(value):
    """A money or CGPA figure as a 2dp string (a subquery / aggregate can hand back a float or a
    bare integer on some backends), or None."""
    return None if value is None else str(Decimal(str(value)).quantize(_CENTS))


def _latest(field):
    """The latest ACCEPTED result's `field` (S4a: only an accepted result counts)."""
    return Subquery(accepted(SemesterResult.objects.filter(application=OuterRef('pk')))
                    .order_by('-created_at', '-id').values(field)[:1])


#: S7b: "Asked for help" — yes or not sure to help with university or scholarship applications when
#: applying, or flagged by staff for mentoring (`mentoring_read.help_asked` is the one-record twin).
ASKED_FOR_HELP_Q = (Q(help_university__in=('yes', 'unsure')) | Q(help_scholarship__in=('yes', 'unsure'))
                    | Q(mentoring_candidate=True))
#: `?mentoring=` filters (S7b; `mentor_concerned` S7c).
MENTORING_FILTERS = ('no_mentor', 'asked_for_help', 'mentor_concerned')


def _open_concern(app_ref, mentor_id=None):
    """S7c: a concern the mentor raised that staff have not marked handled. ``mentor_id`` (S6e part 1 review
    L2): a MENTOR-ONLY reader's own mentor id — then only the concerns THEY logged count, the Mentoring tab's
    own rule (`mentoring_read.file_payload(mentor_id=...)`), so a previous mentor's open worry is not shown."""
    rows = MentoringSession.objects.filter(application=app_ref, concern=True, concern_handled_at__isnull=True)
    return rows if mentor_id is None else rows.filter(logged_by_mentor=True, mentor_id=mentor_id)


def _open_assignment(app_ref):
    return MentorAssignment.objects.filter(application=app_ref, ended_at__isnull=True)


def base_queryset(*, closed=False):
    """The population, before the fence (the VIEW applies it — `_org_scoped`). `closed=None` is
    EVERY file (in maintenance and closed) — the summary counts both in one query."""
    if closed is None:
        q = maintenance_scope.has_file_q()
    elif closed:
        q = maintenance_scope.has_file_q() & ~maintenance_scope.in_maintenance_q()
    else:
        q = maintenance_scope.in_maintenance_q()
    # org-fence: the population only — every caller is `views_admin/scholars.py`, which fences it
    # with `_org_scoped` (+ `assigned_to` for a reviewer) before a row is read.
    return ScholarshipApplication.objects.filter(q)


def _activity(application, with_internal):
    """A file's log rows for `last_activity_at`. A mentor (`with_internal=False`) never reads a
    Staff-only (`internal`) row, so its date never moves their "last activity" (sprint S1)."""
    rows = StudentActivity.objects.filter(application=application)
    return rows if with_internal else rows.filter(internal=False)


def annotate(qs, *, with_internal=True, concern_mentor_id=None):
    """The per-row facts a list needs, as subqueries on ONE query (no per-row read). A mentor's list
    passes `with_internal=False`: the same subquery, filtered, so still no per-row read; and
    `concern_mentor_id`, their mentor id, so "Mentor concerned" counts only their own (`_open_concern`)
    and `last_met` only their own meetings (S6e part 1a-A, `scholars_filters.last_met`)."""
    return (qs.select_related('profile', 'programme', 'owning_organisation__configuration')
            .annotate(latest_cgpa=_latest('cgpa'), latest_semester=_latest('semester'),
                      latest_result_at=_latest('created_at'), latest_graduated=_latest('graduated'),
                      pending_review=Exists(SemesterResult.objects.filter(
                          application=OuterRef('pk'), review_status=PENDING)),
                      last_activity_at=Subquery(
                          _activity(OuterRef('pk'), with_internal)
                          .order_by('-created_at', '-id').values('created_at')[:1]),
                      # S4b: her earliest OPEN result term — its due date (past = late) and start.
                      next_due=Subquery(_open_term(OuterRef('pk')).values('due_on')[:1]),
                      next_due_starts=Subquery(_open_term(OuterRef('pk')).values('term_starts_on')[:1]),
                      # S7b: the current mentor (their login's name) — one subquery, no per-row read.
                      has_mentor=Exists(_open_assignment(OuterRef('pk'))),
                      mentor_name=Subquery(_mentor_name(OuterRef('pk'))),
                      has_open_concern=Exists(_open_concern(OuterRef('pk'), concern_mentor_id)),
                      **scholars_filters.annotations(concern_mentor_id))
            # Something she sent THIS term is waiting for the officer: not her lateness (review M3).
            .annotate(pending_for_due=Exists(SemesterResult.objects.filter(
                application=OuterRef('pk'), review_status=PENDING,
                created_at__date__gte=OuterRef('next_due_starts'))),
                      # A graduating result accepted: she has finished, never "not submitted" (review M2).
                      graduated_any=Exists(accepted(SemesterResult.objects.filter(
                          application=OuterRef('pk'), graduated=True)))))


def _mentor_name(app_ref):
    from apps.courses.models import PartnerAdmin
    return (PartnerAdmin.objects.filter(mentor__assignments__application=app_ref,
                                        mentor__assignments__ended_at__isnull=True)
            .order_by('id').values('name')[:1])


def _open_term(app_ref):
    return (ResultsExpectation.objects.filter(application=app_ref, satisfied_by__isnull=True)
            .order_by('due_on', 'id'))


def overdue_q(custom=None, today=None):
    """S4b: the rows with an open result term past its due date AND THEIR organisation's grace
    (the Results overdue filter and tile), on an ANNOTATED queryset."""
    from datetime import timedelta
    from django.utils import timezone
    from apps.courses import org_config
    today = today or timezone.localdate()
    custom = (custom or custom_lines())['results_overdue_grace_days']
    cond = Q(next_due__lt=today - timedelta(days=org_config.default('results_overdue_grace_days'))) & ~Q(
        owning_organisation_id__in=list(custom))
    for org_id, grace in custom.items():
        cond |= Q(owning_organisation_id=org_id, next_due__lt=today - timedelta(days=grace))
    # ONE rule with the Standing column and the file (`results_expectations.late`, review M2/M4): in
    # maintenance, not finished (no accepted graduating result, not ready to close), and nothing she
    # sent this term waiting for the officer.
    finished = Q(maintenance_substate='ready_to_close') | Q(graduated_any=True)
    return cond & maintenance_scope.in_maintenance_q() & ~finished & Q(pending_for_due=False)


#: The organisation lines the Scholars rules read (`custom_lines`, `lines_of`).
LINE_KEYS = ('maintenance_min_cgpa', 'maintenance_failing_cgpa', 'results_overdue_grace_days')


def custom_lines():
    """Every organisation's own minimum and failing CGPA and overdue grace, in ONE query — for
    `below_minimum_q`, `overdue_q` and the standing filter (`scholars_filters.standing_q`) together (the
    list's query budget)."""
    from apps.courses import org_config
    return org_config.custom_values_many(LINE_KEYS)


def lines_of(organisation):
    """`custom_lines()`'s shape for ONE organisation in hand, read off its LOADED `configuration`
    (`select_related`; no read) — for rows that are all that organisation's (a mentor's scholars)."""
    from apps.courses import org_config
    stored = {key: org_config.stored(organisation, key) for key in LINE_KEYS}
    return {key: {} if v is None else {organisation.pk: v} for key, v in stored.items()}


def below_minimum_q(custom=None):
    """S4a: the rows whose latest ACCEPTED CGPA is under THEIR organisation's minimum (the
    Underperforming filter and tile — failing included), on an ANNOTATED queryset. Every
    organisation's own minimum comes from `custom_lines()`; the rest follow the default."""
    below = Q(latest_cgpa__isnull=False, latest_graduated=False)
    return below & scholars_filters.below_line_q('maintenance_min_cgpa', custom or custom_lines())


def filter_rows(qs, *, substate='', on_hold=False, search='', below=None, overdue=None, mentoring='',
                with_ic=True):
    """`below` (from `below_minimum_q`) narrows to the students under their minimum; `overdue`
    (from `overdue_q`) to those with a result past due and grace (S4b); `mentoring` (S7b) to
    `no_mentor` or `asked_for_help` (an ANNOTATED queryset). `with_ic=False` (S6e part 1 review M2, a
    MENTOR-ONLY caller): the search never reads the IC or the notify email — name, #id, the profile email
    and phone only (what they are served), so a mentor cannot confirm a guess at a field never shown
    (review round 1)."""
    if mentoring == 'no_mentor':
        qs = qs.filter(has_mentor=False)
    elif mentoring == 'asked_for_help':
        qs = qs.filter(ASKED_FOR_HELP_Q)
    elif mentoring == 'mentor_concerned':
        qs = qs.filter(maintenance_scope.in_maintenance_q(), has_open_concern=True)
    if below is not None:
        qs = qs.filter(below)
    if overdue is not None:
        qs = qs.filter(overdue)
    if substate in SUBSTATES:
        qs = qs.filter(maintenance_substate=substate)
    if on_hold:
        qs = qs.filter(maintenance_substate='on_hold')
    text = (search or '').strip()
    return _searched(qs, text, with_ic) if text else qs


def _searched(qs, text, with_ic):
    """`filter_rows`' search, on its own frame (few locals, so an error report's frame keeps `digits` and
    the Sentry scrub is tested on it, `test_sentry_scrub`)."""
    if text.startswith('#') and text[1:].isdigit():
        return qs.filter(pk=int(text[1:]))      # `#104` is an application number and nothing else
    # The Applications search (`apps.courses.search.apply_people_search`): name / IC / phone / email,
    # IC and phone matched DIGITS-ONLY on both sides, so `000101140001` and a `000101` prefix find
    # `000101-14-0001`. Its own expression is reused rather than the function, because a bare
    # number may ALSO be an application number, and that alternative has to join the same OR.
    cond = Q(profile__name__icontains=text) | Q(profile__contact_email__icontains=text)
    if with_ic:     # staff only: the IC and the notify email (never served to a mentor)
        cond |= Q(profile__nric__icontains=text) | Q(notify_email__icontains=text)
    digits = re.sub(r'\D', '', text)
    if digits:
        qs = qs.annotate(_phone_digits=courses_public.digits_expr('profile__contact_phone'))
        cond |= Q(_phone_digits__icontains=digits)
        if with_ic:
            qs = qs.annotate(_nric_digits=courses_public.digits_expr('profile__nric'))
            cond |= Q(_nric_digits__icontains=digits)
    if text.isdigit():
        cond |= Q(pk=int(text))
    return qs.filter(cond)


SUMMARY_KEYS = ('in_programme', 'on_hold', 'probation', 'ready_to_close', 'closed', 'below_minimum',
                'results_overdue', 'no_mentor', 'asked_for_help', 'mentor_concerned')
#: The keys only a Mentoring-tab role is served (S7b; the view strips them for the rest).
MENTORING_KEYS = ('no_mentor', 'asked_for_help', 'mentor_concerned')
#: The ROW keys only a Mentoring-tab role is served (S7b; S7c `mentor_concerned`).
MENTORING_ROW_KEYS = ('mentor', 'asked_for_help', 'mentor_concerned', 'last_met', 'next_meeting_due')


def summary(qs, below, overdue, **extra):
    """The tiles, counted in ONE query over the scoped files (annotated — `base_queryset(closed=None)`):
    the in-maintenance counts, the closed files, and the students under their minimum (S4a). `extra`
    (S6e part 1a-C2, the Overview's Scholars section): more `{key: Q}` counts over the same in-maintenance
    population, in the same aggregate, returned under their keys."""
    row = qs.aggregate(**_tiles(below, overdue, extra))
    return {k: row[k] or 0 for k in (*SUMMARY_KEYS, *extra)}


def summary_with_intakes(qs, below, overdue):
    """`(summary, intakes)` in the SAME one query (S6e part 1c): the tiles counted per intake year and added
    up (every tile is a plain count, so the sums are `summary`'s), and the years found, newest first."""
    groups = list(qs.order_by().values('intake_year').annotate(**_tiles(below, overdue, {})))
    tiles = {k: sum(g[k] or 0 for g in groups) for k in SUMMARY_KEYS}
    return tiles, sorted({g['intake_year'] for g in groups if g['intake_year'] is not None}, reverse=True)


def _tiles(below, overdue, extra):
    live = maintenance_scope.in_maintenance_q()
    return dict(
        in_programme=Count('id', filter=live),
        on_hold=Count('id', filter=live & Q(maintenance_substate='on_hold')),
        probation=Count('id', filter=live & Q(maintenance_substate='probation')),
        ready_to_close=Count('id', filter=live & Q(maintenance_substate='ready_to_close')),
        closed=Count('id', filter=~live),
        below_minimum=Count('id', filter=live & below),
        results_overdue=Count('id', filter=live & overdue),
        # S7b: the pills' counts, over the students in maintenance (closed files have no mentor).
        no_mentor=Count('id', filter=live & Q(has_mentor=False)),
        asked_for_help=Count('id', filter=live & ASKED_FOR_HELP_Q),
        # S7c: the "Mentor concerned · n" pill, over the same population as its filter's list.
        mentor_concerned=Count('id', filter=live & Q(has_open_concern=True)),
        **{key: Count('id', filter=live & cond) for key, cond in extra.items()})


def _gift(app):
    p = getattr(app, 'programme', None)
    return {'code': p.code, 'name': p.name_en} if p is not None else None


def _result(cgpa, semester, at):
    if at is None:
        return None
    return {'cgpa': _two(cgpa), 'semester': semester or '', 'at': at}


def _scholar_identity(app, names=None):
    from .maintenance import is_on_hold
    prof = getattr(app, 'profile', None)
    return {
        'id': app.id,
        'name': getattr(prof, 'name', '') or '',
        'gift': _gift(app),
        'course': card_display.resolve_course(app, names=names),
        'institution': card_display.resolve_institution(app),
        'status': app.status,
        'maintenance_substate': app.maintenance_substate,
        'is_on_hold': is_on_hold(app),
    }


def rows(apps):
    """List rows for one PAGE of annotated applications (catalogue names in two queries; one
    thresholds read per organisation on the page)."""
    names = card_display.catalogue_course_names(
        (a.chosen_programme or {}).get('course_id') if isinstance(a.chosen_programme, dict) else ''
        for a in apps)
    from . import results_expectations
    lines = {}
    out = []
    for app in apps:
        if app.owning_organisation_id not in lines:
            org = app.owning_organisation
            lines[app.owning_organisation_id] = (*standing.thresholds(org),
                                                 results_expectations.settings_for(org)[2])
        minimum, failing, grace = lines[app.owning_organisation_id]
        live = maintenance_scope.is_in_maintenance(app)
        latest = _result(app.latest_cgpa, app.latest_semester, app.latest_result_at)
        out.append({
            **_scholar_identity(app, names),
            'latest_result': latest,
            'pending_review': bool(app.pending_review),
            'standing': standing.standing_for(
                app.latest_cgpa, bool(app.latest_graduated), has_accepted=latest is not None,
                has_pending=bool(app.pending_review), minimum=minimum, failing=failing,
                overdue=(live and app.maintenance_substate != 'ready_to_close' and not app.graduated_any
                         and not app.pending_for_due and results_expectations.is_overdue(app.next_due, grace))),
            # A closed file has no next due date (review M2).
            'next_due': app.next_due if live else None,
            'mentor': app.mentor_name or None,
            'asked_for_help': _asked(app),
            # A closed file is read-only, so its concern cannot be handled: no chip (7c review).
            'mentor_concerned': live and bool(app.has_open_concern),
            'last_activity_at': app.last_activity_at,
            # S6e part 1a-A: the intake, the Year column and the meeting rhythm (a mentor's own meetings).
            'intake': app.intake_year,
            'year': scholars_filters.year_facts(app),
            'last_met': app.last_met,
            'next_meeting_due': scholars_filters.next_meeting_due(app) if live else None,
        })
    return out


def _asked(app):
    from .mentoring_read import help_asked
    h = help_asked(app)
    return h['university'] or h['scholarship'] or h['flagged']


def file_payload(app):
    """The file header + Overview cards for ONE application the view has fenced, for an ADMIN (a `scholars`
    holder). A mentor-only caller never reaches it (S6e part 1: `mentor_file_payload`), so the "last activity"
    reads every row, Staff-only ones included."""
    from . import results_expectations
    from .payments import _remaining, paid_to_date
    latest = latest_accepted(app)
    latest = {'cgpa': latest.cgpa, 'semester': latest.semester, 'created_at': latest.created_at} if latest else None
    paid = paid_to_date(app)
    award = app.award_amount
    last = (Disbursement.objects.filter(application=app, status__in=Disbursement.PAID)
            .order_by('-released_at', '-id').values('amount', 'released_at').first())
    agreement = BursaryAgreement.objects.filter(application=app).first()
    last_activity = (_activity(app, True)
                     .order_by('-created_at', '-id').values_list('created_at', flat=True).first())
    result = _result(latest['cgpa'], latest['semester'], latest['created_at']) if latest else None
    return {
        **_scholar_identity(app),
        'in_maintenance': maintenance_scope.is_in_maintenance(app),
        'has_file': maintenance_scope.has_file(app),
        'closure_reason': app.closure_reason,
        'awarded_at': app.awarded_at,
        'vircle_activated_at': app.vircle_activated_at,
        'closed_at': app.closed_at,
        'latest_result': result,
        'standing': standing.standing_of(app),
        'next_due': results_expectations.next_due(app),
        'thresholds': dict(zip(('minimum', 'failing'),
                               (_two(v) for v in standing.thresholds(app.owning_organisation)))),
        'money': {
            'award_amount': _two(award),
            'paid_to_date': _two(paid),
            # The Payments funding summary's own rule (`payments._remaining`): no award reads 0
            # remaining, never a blank, so the two screens can never disagree about one student.
            'remaining': _two(_remaining(app)),
            'last_payment': ({'amount': _two(last['amount']), 'at': last['released_at']}
                             if last else None),
        },
        'contract': {'exists': agreement is not None,
                     'status': agreement.status if agreement is not None else None},
        'mentor': _mentor_summary(app),     # S7b (the view strips it for a role without the tab)
        'asked_for_help': _help(app),       # S7b
        'letters': _letters_summary(app),   # S6b
        'last_activity_at': last_activity,
    }


#: S6e part 1 (owner Q1, 11 Dec 2026): the ONLY header and Overview keys a MENTOR-ONLY caller is served (the
#: mentor scope, `views_admin.scopes.scholars_scope`) — who the scholar is, the latest result and standing, the
#: mentor card and what they asked help with; the view adds the contact (`mentor_desk.contact_of`). NEVER the
#: money, the contract, letters, the last activity, the status, sub-state or hold, closure, award or Vircle
#: dates or the thresholds. An allowlist: a key added to `file_payload` tomorrow stays out.
#: S6e part 1a-A (owner, 11 Dec 2026, an approved widening; docs/decisions.md): the results-due date
#: (`next_due`) and `last_met`, the latest of THEIR OWN meetings with the scholar (never another mentor's).
#: S6e part 1a-B (owner widening 11 Dec 2026; docs/decisions.md): `anon_profile`, the sponsor profile's
#: anonymised text ("About this scholar") ONLY while it is published (`pool.profile_published`), else ''.
#: S6e part 1c (g): the view adds `intake`, `next_meeting_due` and `mentor_concerned` (their own concerns).
#: S6e 1c round 2 (M1): and `is_your_mentee` (always true here: the mentor scope reads only current scholars).
MENTOR_FILE_KEYS = ('id', 'name', 'gift', 'course', 'institution', 'in_maintenance', 'has_file',
                    'latest_result', 'standing', 'mentor', 'asked_for_help', 'next_due', 'last_met',
                    'anon_profile', 'intake', 'next_meeting_due', 'mentor_concerned', 'is_your_mentee')


def mentor_file_payload(app, mentor_id):
    """`file_payload` for a MENTOR-ONLY caller (`mentor_id`, their own), cut to `MENTOR_FILE_KEYS` and built
    without the money, contract, letters or activity reads (nothing outside the allowlist is ever computed)."""
    from . import results_expectations
    latest = latest_accepted(app)
    body = {
        **_scholar_identity(app),
        'in_maintenance': maintenance_scope.is_in_maintenance(app),
        'has_file': maintenance_scope.has_file(app),
        'latest_result': _result(latest.cgpa, latest.semester, latest.created_at) if latest else None,
        'standing': standing.standing_of(app),
        'mentor': _mentor_summary(app),
        'asked_for_help': _help(app),
        'next_due': results_expectations.next_due(app),
        'last_met': scholars_filters.file_last_met(app, mentor_id),
        'anon_profile': _published_profile(app),
    }
    return {k: v for k, v in body.items() if k in MENTOR_FILE_KEYS}


def _published_profile(app):
    """The sponsor profile's anonymised text, only when published (`pool.profile_published`, the one home);
    '' otherwise. Nothing else from the sponsor side: no sponsor, reference, amount or link."""
    from . import pool
    return (app.sponsor_profile.anon_markdown or '') if pool.profile_published(app) else ''


def controls(app, *, can_write, can_hold, can_review_results=None, can_write_activity=False,
             can_mark_staff_only=False, can_close=False):
    """What the file's header may OFFER this officer (maintenance S3 — the sub-state and Close moved
    here from the cockpit). An offer, never the gate: `AdminMaintenanceSubstateView` and
    `AdminCloseApplicationView` judge every request again.

      * `can_review_results` — may accept / query a result: the scholar-file write (S1-d,
        `_may_write_file`; `can_write` when not given) while she is in maintenance;
      * `can_write_activity` — may add an activity note: the activity POST's door
        (`AdminScholarActivityView.post`: `_may_write_file`, then in maintenance, else 409
        `file_closed`). Its own key (sprint S1): S4 moves the file write key, S5 gives mentors notes
        (`views_admin.base.note_rights`, served as the door);
      * `can_mark_staff_only` — may mark a note "Staff only" (`internal`): `note_rights` again — Manage
        scholar files, never a mentor (S5, owner Q3); the composer draws the toggle only then;
      * `can_set_substate` — may write this case (`_can_review_app`) and the case takes a sub-state
        (`maintenance.can_set_substate`);
      * `can_hold` — may move it to or from `on_hold`: the door's own rule (`views_admin.base.may_hold`: the
        case half and Payments: Prepare, owner Q-B; S4 served it as the door, not the payments key alone);
      * `close_reasons` — the closure table for this status (`closure.reasons_for`), empty when the
        close would be refused; TD-921: empty unless `can_close` (the close door's own rule: the case
        write AND "Manage applications", `surface_gates.may_manage_applications`);
      * `close_refusal` — `sponsorship_open` for an AWARDED case still holding the sponsor's offer or
        paid money: `close_application` refuses it and no admin door releases it (TD-366). Said, not
        silently hidden (S1 review L4).
    """
    from . import closure
    from .maintenance import can_set_substate
    post_award = app.status in closure.POST_AWARD_STATUSES
    refusal = ''
    if post_award and app.status not in closure.FUNDED_STATUSES and closure.has_live_money(app):
        refusal = 'sponsorship_open'
    return {
        # S4a: accepting / querying a result is a write on the case, and only while she is in it.
        'can_review_results': bool((can_write if can_review_results is None else can_review_results)
                                   and maintenance_scope.is_in_maintenance(app)),
        'can_write_activity': bool(can_write_activity and maintenance_scope.is_in_maintenance(app)),
        'can_mark_staff_only': bool(can_mark_staff_only and maintenance_scope.is_in_maintenance(app)),
        'can_set_substate': bool(can_write and can_set_substate(app)),
        'can_hold': bool(can_hold),
        'close_reasons': (list(closure.reasons_for(app.status))
                          if can_close and post_award and not refusal else []),
        'close_refusal': refusal,
    }


def mentor_controls(app, *, can_write_activity):
    """`controls` for a MENTOR-ONLY caller (S6e part 1 review L1): every header offer off and no close
    refusal, built WITHOUT the money read `controls` makes (`closure.has_live_money`) — the money is not
    theirs to know, even as a reason. The ONE offer left is the activity note, served as its door
    (`base.note_rights`, S5): a mentor still adds a plain note while the file is in maintenance."""
    return {'can_review_results': False,
            'can_write_activity': bool(can_write_activity and maintenance_scope.is_in_maintenance(app)),
            'can_mark_staff_only': False, 'can_set_substate': False, 'can_hold': False,
            'close_reasons': [], 'close_refusal': ''}


def result_dict(row, *, names=None):
    """One result for the officer's Results tab — the slip by signed URL (org-fenced by the key).
    ``names`` (S1 ruling A — a MENTOR reads the tab): ``{email: name}``; the reviewer is served by name."""
    slip = row.results_slip
    url = None
    if slip is not None:
        from .storage import create_signed_download_url, resolve_org_for_path
        path_org = resolve_org_for_path(slip.storage_path)
        if path_org is None or path_org == row.application.owning_organisation_id:
            url = create_signed_download_url(slip.storage_path)
    return {
        'id': row.id, 'semester': row.semester, 'cgpa': _two(row.cgpa), 'graduated': row.graduated,
        'note': row.note, 'created_at': row.created_at,
        'review_status': row.review_status, 'review_note': row.review_note,
        'reviewed_by': (row.reviewed_by if names is None
                        else names.get((row.reviewed_by or '').lower(), '')),
        'reviewed_at': row.reviewed_at,
        'slip': ({'url': url, 'filename': slip.original_filename, 'content_type': slip.content_type}
                 if slip is not None else None),
    }


#: The `meta` keys that carry a payment run's name (`payment_released`: `run` from a run, `reference`
#: from a hand release; `substate_changed`: `excluded_from_runs`, the runs an on-hold scholar was taken
#: out of, `maintenance.set_substate`). S6e owner ruling 1 (12 Dec 2026): only for the payment runs read.
RUN_META_KEYS = ('run', 'reference', 'excluded_from_runs')


def activity_dict(row, actors=None, *, names_only=False, may_see_runs=False):
    """One log row for the officer. ``actors`` (`activity_people.Actors`, built once per page) adds
    ``actor: {name, photo_url, kind} | None`` (sprint P1) and serves ``actor_email`` only for an unknown
    writer (P1 review); without it the row carries ``actor: None`` and its email as stored.
    ``names_only`` (S1 ruling A — a MENTOR reads the log): no address at all — not an unknown writer's
    (``actor_email`` and the name it stood in for are blank), not one in ``meta``.
    ``may_see_runs`` (S6e owner ruling 1, `payments_chain.may_read`): without it, no event's ``meta``
    carries ``run`` or ``reference`` — the Money door's rule, on every event."""
    actor, email = actors.of(row) if actors is not None else (None, row.actor_email)
    meta = row.meta or {}
    if not may_see_runs:
        meta = {k: v for k, v in meta.items() if k not in RUN_META_KEYS}
    if names_only:
        if email and actor is not None and actor.get('name') == email:
            actor = {**actor, 'name': ''}
        email = ''
        meta = {k: v for k, v in meta.items() if not (isinstance(v, str) and '@' in v)}
    return {
        'id': row.id, 'kind': row.kind, 'event': row.event, 'body': row.body,
        'meta': meta, 'actor_email': email, 'actor': actor, 'internal': row.internal,
        'created_at': row.created_at,
    }


def _mentor_summary(app):
    """The Overview's mentor card: the current mentor's name, since when and how many meetings."""
    from .models import MentoringSession
    a = _open_assignment(app).select_related('mentor').first()
    if a is None:
        return None
    from .mentoring import mentor_name
    return {'name': mentor_name(a.mentor), 'since': a.started_at,
            'meetings': MentoringSession.objects.filter(assignment=a).count()}


def _help(app):
    from .mentoring_read import help_asked
    return help_asked(app)


def _letters_summary(app):
    from .letters import summary
    return summary(app)
