"""The MENTOR's own door (student maintenance Sprint 7c, 2026-11-01; owner rulings in docs/decisions.md the
same day): a signed-in mentor sees their CURRENT students and logs meetings with them.

The HTTP shapes are `views_admin/mentor_students.py`; the meeting validation and write are 7b's own
(`mentoring.clean_meeting` / `mentoring.write_session`) — one rule for staff and mentor.

- WHO IS A MENTOR'S STUDENT (`current_assignments`): an OPEN `MentorAssignment` whose mentor is the
  caller's own (`PartnerAdmin.mentor`), on an application of the MENTOR'S OWN organisation that is in
  maintenance, and NEVER the mentor's own application (`mentoring.is_the_student`, read at every read
  — treated as no access). A deactivated mentor reads nothing (their login is off too, so `get_admin`
  already refuses them). S7d: a STAFF member who also mentors uses this same desk (`mentor_of`); once
  they stop mentoring (their mentor record deactivated, their staff login untouched) they read nothing. When mentoring ends, the student leaves the list and every per-student door
  answers 404 — ONE answer for another mentor's student, an ended assignment, another organisation's
  file and an id that does not exist.
- WHAT THE MENTOR SEES (`student_payload`) IS AN ALLOWLIST: the student's name; programme and
  institution (`card_display`, what the scholar file shows); their email and phone; "your student
  since"; what they asked for help with (`mentoring_read.help_asked`); the LATEST accepted result only —
  CGPA and term — and the standing (`standing.standing_of`), or none. NEVER money, documents, slips,
  family or income, letters, the contract, other mentors, history, staff notes, the activity log, a
  photo, the sub-state or a hold. S10: the student's development modules (`development_progress.mentor_rows`):
  lessons read, the task and what they sent (a short link to an upload), the review, "Late" — read-only.
- MEETINGS: those of the CURRENT assignment, newest first. A meeting THIS mentor logged
  (`logged_by_mentor`) shows in full (notes, next step, minutes, concern); one STAFF logged shows date
  and how only — never its notes, next step, minutes or who.
- THE MENTOR LOGS (`log_own_session`) with 7b's validation, under 7b's row lock on the application
  and the open assignment, RE-CHECKED inside the transaction: a staff End or a Deactivate that commits
  first leaves nothing open of theirs, and the log is refused (`not_found`, the same 404). A saved
  meeting is never edited. A CONCERN ("Tell the team I am worried about this student") rides on the
  meeting and logs `mentor_concern_raised`; staff clear it (`mentoring.handle_concern`).
- NOTES (S5, owner 3 Dec): the mentor adds a plain note from the scholar FILE's activity log, not this desk
  (`add_own_note`, under the same lock and re-check; `views_admin.base.note_rights` decides who).
- NO EMAIL to anyone, ever, from this door (the system never emails a mentor; the student is not told).
"""
from django.db import transaction
from django.utils import timezone

from . import card_display, maintenance_scope, mentoring, standing
from .mentoring import MentoringError
from .mentoring_read import help_asked
from .models import MentorAssignment, MentoringSession, ScholarshipApplication
from .models.activity import EVENT_MENTOR_CONCERN_RAISED
from .results_review import latest_accepted


def mentor_of(login):
    """The caller's own `Mentor`, or None: not a mentor, or not mentoring now. S7d: a STAFF member with
    an active mentor record is one too (`PartnerAdmin.mentors_now` — never a finance row, a revoked
    login or a stopped mentor), and keeps every staff page of their role besides.

    ⚠ S6d part 3b (owner, 10 Dec): THE GATE of every mentor door. With the switch "Mentor assigned students"
    off (`staff_permissions.mentor_assigned_on`) it is None, exactly as a reviewer with `review` off has the
    B40 scope 'none': My students and the student page, the scholar file and every tab of it, a module file,
    meetings, concerns, activity notes, My pending's mentee card and My programmes all answer as for someone
    who does not mentor (the doors' own 403, before any student is looked up). The person stays on Mentors
    (`mentors_now`) and keeps every staff power of their own (the Mentoring tab's keys never read this)."""
    if login is None or not login.mentors_now:
        return None
    from apps.courses.public import staff_permissions as sp
    if not sp.mentor_assigned_on(login):
        return None
    return login.mentor


def current_assignments(login):
    """The caller's OPEN assignments on their own organisation's files in maintenance, oldest
    first, minus any whose student IS the mentor (see the module docstring)."""
    mentor = mentor_of(login)
    if mentor is None:
        return []
    # org-fence: the mentor's OWN organisation's files only, in maintenance (the predicate's one home).
    live = ScholarshipApplication.objects.filter(maintenance_scope.in_maintenance_q(),
                                                 owning_organisation_id=mentor.organisation_id)
    # `application__cohort`: the cohort's gift (`gifts_of`) rides on this query (T5c P5 S1b). The
    # organisation's `configuration`: its lines for the Results overdue card (`scholars.lines_of`, no read).
    rows = (MentorAssignment.objects.filter(mentor=mentor, ended_at__isnull=True, application__in=live)
            .select_related('application__profile', 'application__owning_organisation__configuration',
                            'application__cohort', 'mentor')
            .order_by('started_at', 'id'))
    rows = list(rows)
    uid = (login.supabase_user_id or '').strip()
    from apps.courses.models_claim import ProfileLoginAlias   # TD-500: every mentee's alias in ONE query
    aliased = set(ProfileLoginAlias.objects.filter(
        alias_uid=uid, profile_id__in=[a.application.profile_id for a in rows],
    ).values_list('profile_id', flat=True)) if uid and rows else set()
    return [a for a in rows if not mentoring.is_the_student(login, a.application, aliased)]


def gifts_of_file(programme_id, cohort_programme_id):
    """The gifts a file belongs to: its own column OR its cohort's (`gifts.programme_student_queryset`'s
    rule, spelled for rows already in hand)."""
    return {programme_id, cohort_programme_id} - {None}


def gifts_of(app):
    """`gifts_of_file` for an application whose cohort is loaded (`current_assignments` selects it)."""
    cohort = app.cohort if app.cohort_id else None
    return gifts_of_file(app.programme_id, cohort.programme_id if cohort is not None else None)


def assignment_for(login, application_id):
    """The caller's current assignment for ``application_id``, or None (→ 404)."""
    return next((a for a in current_assignments(login) if a.application_id == application_id), None)


def _student_bits(app):
    """Who the student is and how to reach them — the list card and the page share these."""
    prof = getattr(app, 'profile', None)
    return {
        'id': app.pk,
        'name': getattr(prof, 'name', '') or '',
        'course': card_display.resolve_course(app),
        'institution': card_display.resolve_institution(app),
        **contact_of(app),
    }


def contact_of(app):
    """The scholar's contact, THE rule My students serves (`_student_bits` asks it): ``{email, phone}``,
    either blank when the scholar gave none. S6e part 1: the Scholars file and list serve a MENTOR this, and
    no other copy of the rule exists (the web shows Call only when `phone` is not blank, as on My students)."""
    prof = getattr(app, 'profile', None)
    return {
        # The student's CURRENT contact address first; `notify_email` is the copy taken at submit
        # (7c review: a changed address must not send the mentor to an old one).
        'email': (getattr(prof, 'contact_email', '') or app.notify_email or '').strip(),
        'phone': (getattr(prof, 'contact_phone', '') or '').strip(),
    }


def _result(app):
    """The LATEST accepted result only (CGPA and its term), or None — and the standing."""
    latest = latest_accepted(app)
    result = None
    if latest is not None and latest.cgpa is not None:
        from .scholars import _two
        result = {'cgpa': _two(latest.cgpa), 'semester': latest.semester or ''}
    return result, standing.standing_of(app)


def _meeting_counts(assignment_ids):
    counts, last = {}, {}
    for aid, met_on in (MentoringSession.objects.filter(assignment_id__in=list(assignment_ids))
                        .order_by('-met_on', '-id').values_list('assignment_id', 'met_on')):
        counts[aid] = counts.get(aid, 0) + 1
        last.setdefault(aid, met_on)
    return counts, last


def list_payload(login, programme_id=None):
    """My students: one card per current student (allowlist — see the module docstring).

    `programme_id` (T5c P5 S1b, the landing's mentor card): only the current students of THAT gift
    (`gifts_of`). It narrows the caller's own list and never widens it, so a gift holding none of their
    students — another organisation's or an unknown id included — is simply an empty list."""
    rows = current_assignments(login)
    if programme_id is not None:
        rows = [a for a in rows if programme_id in gifts_of(a.application)]
    counts, last = _meeting_counts([a.pk for a in rows])
    mentor = mentor_of(login)
    out = []
    for a in rows:
        result, stand = _result(a.application)
        out.append({**_student_bits(a.application), 'since': timezone.localdate(a.started_at),
                    'meetings': counts.get(a.pk, 0), 'last_meeting': last.get(a.pk),
                    'latest_result': result, 'standing': stand,
                    'asked_for_help': help_asked(a.application)})
    return {'organisation': _org_name(mentor), 'students': out}


def _org_name(mentor):
    org = getattr(mentor, 'organisation', None) if mentor is not None else None
    return (getattr(org, 'name', '') or '') if org is not None else ''


def meeting_dict(session, mentor_id):
    """One meeting as the MENTOR sees it: in full when they logged it, date + how otherwise."""
    if session.logged_by_mentor and session.mentor_id == mentor_id:
        return {'id': session.pk, 'met_on': session.met_on, 'mode': session.mode, 'by_you': True,
                'minutes': session.minutes, 'notes': session.notes, 'next_step': session.next_step,
                'concern': bool(session.concern)}
    return {'id': session.pk, 'met_on': session.met_on, 'mode': session.mode, 'by_you': False}


def student_payload(login, assignment):
    """One student's page for the mentor (allowlist — see the module docstring)."""
    app = assignment.application
    result, stand = _result(app)
    sessions = (MentoringSession.objects.filter(assignment_id=assignment.pk).order_by('-met_on', '-id'))
    return {
        **_student_bits(app),
        'since': timezone.localdate(assignment.started_at),
        'asked_for_help': help_asked(app),
        'latest_result': result,
        'standing': stand,
        'organisation': _org_name(assignment.mentor),
        'meetings': [meeting_dict(s, assignment.mentor_id) for s in sessions],
        # S10: the student's development modules and their work (`development_progress.mentor_rows`, an
        # allowlist): read-only, the CURRENT mentor only — an ended assignment never reaches this.
        'modules': _modules(app),
    }


def _modules(app):
    from .development_progress import mentor_rows
    return mentor_rows(app)


def log_own_session(login, application_id, *, met_on, mode, minutes=None, notes='', next_step='',
                    concern=False):
    """The MENTOR logs one meeting with their current student. Refusals (`MentoringError`): not_found
    (not their current student, now or by the time the lock is held), file_closed, and 7b's bad_date,
    future_date, bad_mode, bad_minutes, notes_required, too_long, before_assignment. A mentor switched off never
    gets here (`mentor_of`: the desk's 403). Returns the row."""
    assignment = assignment_for(login, application_id)
    if assignment is None:
        raise MentoringError('not_found')
    meeting = mentoring.clean_meeting(met_on=met_on, mode=mode, minutes=minutes, notes=notes,
                                      next_step=next_step)
    by = (login.email or '')[:254]
    with transaction.atomic():
        # 7b's lock: the application row, then its open assignment — a staff End, a change or a
        # Deactivate that committed first leaves no open row of THIS mentor's, and nothing is written.
        row, current = mentoring._locked_open(assignment.application)
        if not maintenance_scope.is_in_maintenance(row):
            raise MentoringError('file_closed')
        if current is None or current.pk != assignment.pk or current.mentor_id != login.mentor_id:
            raise MentoringError('not_found')
        session = mentoring.write_session(row, current, meeting, by=by, by_mentor=True,
                                          concern=concern is True)
        if session.concern:
            from . import activity
            activity.log_event(row, EVENT_MENTOR_CONCERN_RAISED, actor_email=by, internal=True,
                               meta={'mentor_id': current.mentor_id,
                                     'mentor': mentoring.mentor_name(current.mentor),
                                     'session_id': session.pk})
    return session


def review_own_task(login, application_id, module_id, comment):
    """S6e part 1a-D (owner, 11 Dec 2026): the CURRENT mentor marks their own scholar's Growth task reviewed,
    with a comment the scholar sees — the admins' own rule (`development_progress.review`), with the actor's
    email set HERE, never from a body. The module is one the scholar can see (`development.modules_for_file`:
    the scholar's own organisation, live or started). Under 7b's row lock, RE-CHECKED as `log_own_session`
    does: a staff End, a change of mentor, a Deactivate or a closure that committed first writes nothing.
    Raises `MentoringError('not_found')` (not their current scholar, now or once the lock is held: the one
    404) or `DevelopmentError` (`not_found`: no such module for her; `nothing_to_review`: no task sent yet;
    `comment_too_long`). Returns the progress row."""
    from .development import DevelopmentError, modules_for_file
    from .development_progress import review
    assignment = assignment_for(login, application_id)
    if assignment is None:
        raise MentoringError('not_found')
    module = modules_for_file(assignment.application).filter(pk=module_id).first()
    if module is None:
        raise DevelopmentError('not_found')
    with transaction.atomic():
        row, current = mentoring._locked_open(assignment.application)
        if (current is None or current.pk != assignment.pk or current.mentor_id != login.mentor_id
                or current.mentor.deactivated_at is not None or not maintenance_scope.is_in_maintenance(row)):
            raise MentoringError('not_found')
        try:
            return review(module, row.pk, comment, by_email=login.email or '')
        except DevelopmentError as e:
            # The module is hers to see; no progress row only means she has sent nothing yet.
            raise DevelopmentError('nothing_to_review' if e.code == 'not_found' else e.code) from e


def add_own_note(login, application, assignment, body):
    """S5 (owner 3 Dec, Q1 = B, Q2, Q3): the caller's PLAIN note on their current student's activity log —
    kind `note`, never "Staff only" — under 7b's row lock, RE-CHECKED as `log_own_session` does: a staff
    End, a change of mentor, a Deactivate or a closure that committed first leaves no open row of theirs,
    and nothing is written (`not_found`, the same 404: a mentor never reaches a closed file, so never
    409). `assignment` is the one `views_admin.base.note_rights` found. Raises `MentoringError`, or
    `activity.ActivityError` (empty_body / too_long). Returns the row."""
    from . import activity
    with transaction.atomic():
        row, current = mentoring._locked_open(application)
        if (current is None or current.pk != assignment.pk or current.mentor_id != login.mentor_id
                or current.mentor.deactivated_at is not None or not maintenance_scope.is_in_maintenance(row)):
            raise MentoringError('not_found')
        return activity.add_entry(row, 'note', body, actor_email=login.email or '', internal=False)
