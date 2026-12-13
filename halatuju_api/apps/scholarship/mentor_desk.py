"""The MENTOR's own rules (student maintenance Sprint 7c, 2026-11-01; owner rulings in docs/decisions.md the
same day): who a signed-in mentor's CURRENT students are, how they are reached, and the mentor's writes.

The doors are the Scholars pages' (`views_admin/scholars.py`, `views_admin/mentoring.py`, `views_admin/development.py`);
S6e part 1c (12 Dec 2026) removed My students' own doors (`admin/mentor/students/...`), whose capabilities live there
now (docs/decisions.md 12 Dec 2026, the capability map). The meeting validation and write are 7b's own
(`mentoring.clean_meeting` / `mentoring.write_session`) — one rule for staff and mentor.

- WHO IS A MENTOR'S STUDENT (`current_assignments`): an OPEN `MentorAssignment` whose mentor is the
  caller's own (`PartnerAdmin.mentor`), on an application of the MENTOR'S OWN organisation that is in
  maintenance, and NEVER the mentor's own application (`mentoring.is_the_student`, read at every read
  — treated as no access). A deactivated mentor reads nothing (their login is off too, so `get_admin`
  already refuses them). S7d: a STAFF member who also mentors uses this same desk (`mentor_of`); once
  they stop mentoring (their mentor record deactivated, their staff login untouched) they read nothing. When mentoring ends, the student leaves the list and every per-student door
  answers 404 — ONE answer for another mentor's student, an ended assignment, another organisation's
  file and an id that does not exist.
- WHAT THE MENTOR IS SERVED is the Scholars file's mentor allowlist (`scholars.mentor_file_payload`); the contact
  (`contact_of`) is this module's one rule.
- MEETINGS (`meeting_dict`): a meeting THIS mentor logged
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

from . import maintenance_scope, mentoring
from .mentoring import MentoringError
from .models import MentorAssignment, ScholarshipApplication
from .models.activity import EVENT_MENTOR_CONCERN_RAISED


def mentor_of(login):
    """The caller's own `Mentor`, or None: not a mentor, or not mentoring now. S7d: a STAFF member with
    an active mentor record is one too (`PartnerAdmin.mentors_now` — never a finance row, a revoked
    login or a stopped mentor), and keeps every staff page of their role besides.

    ⚠ S6d part 3b (owner, 10 Dec): THE GATE of every mentor door. With the switch "Mentor assigned students"
    off (`staff_permissions.mentor_assigned_on`) it is None, exactly as a reviewer with `review` off has the
    B40 scope 'none': the scholar file and every tab of it, a module file,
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


def contact_of(app):
    """The scholar's contact, THE rule (My students served it until S6e part 1c): ``{email, phone}``, either
    blank when the scholar gave none. S6e part 1: the Scholars file and list serve a MENTOR this, and no other
    copy of the rule exists (the web shows Call only when `phone` is not blank)."""
    prof = getattr(app, 'profile', None)
    return {
        # The student's CURRENT contact address first; `notify_email` is the copy taken at submit
        # (7c review: a changed address must not send the mentor to an old one).
        'email': (getattr(prof, 'contact_email', '') or app.notify_email or '').strip(),
        'phone': (getattr(prof, 'contact_phone', '') or '').strip(),
    }


def meeting_dict(session, mentor_id):
    """One meeting as the MENTOR sees it: in full when they logged it, date + how otherwise."""
    if session.logged_by_mentor and session.mentor_id == mentor_id:
        return {'id': session.pk, 'met_on': session.met_on, 'mode': session.mode, 'by_you': True,
                'minutes': session.minutes, 'notes': session.notes, 'next_step': session.next_step,
                'concern': bool(session.concern)}
    return {'id': session.pk, 'met_on': session.met_on, 'mode': session.mode, 'by_you': False}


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
