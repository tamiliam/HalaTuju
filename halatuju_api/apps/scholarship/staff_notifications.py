"""Staff notifications (request #73, 2026-11-16): THE ONE WRITER of `staff_notifications`, and its reads.

A row says "this person has something new on this case they have not seen". Today the only kind is a note in
the two-way org admin and reviewer notes. The rows drive:

  * the "New note" mark on the applications table (`with_new_note`, one EXISTS column on the list query);
  * the bell line (`unseen_counts`, one query, served by `GET admin/scholarship/staff-notifications/count/`);
  * the email to the OTHER side of the conversation (`alert_by_email`, after the commit).

⚠ WHO GETS A ROW: the OTHER side of the conversation only, as the email (#73 review): the reviewer assigned to
the case when the org admin side writes; the organisation's org admin side (its active staff who may work
students, `surface_gates.may_work_students`, the same key that lets them write) when the reviewer writes. A
fellow org admin never gets a row for their own side's note. A platform super is never on an organisation's
staff list, so never gets one.

⚠ WHAT SHOWS: only a note from the OTHER side, asked of the case as it is NOW: the reviewer assigned to it sees
the org admin side's notes; everyone else sees the reviewer's. So an earlier reviewer's leftover rows stop
showing the moment the case changes hands, and `sweep` then deletes them: the assign-emails cron
(`assign_notify.send_one`, through `after_assignment`) sweeps after every assignment, and every new note
sweeps its case. The sweep reads who holds the case INSIDE its own DELETE, never who lost it, so an unassign
followed by a fresh assign is swept too, and a holder assigned a moment ago never loses a row (#73 re-check
L5). It also drops the holder's own rows for reviewer-side notes: an org admin who now holds the case reads
it as the reviewer (L6). The assignment writer itself is not touched: its query budget is pinned.

⚠ AT ASSIGNMENT (#73 re-check L7) the holder gets a mark for every org admin side note on the case that no
reviewer has read yet, so a note written while nobody held the case is not lost. No email: the assignment
email already goes. A note an earlier reviewer read is not marked again. The cron sweeps once more after
marking, so a reassignment in between leaves no stale mark (re-check 2 L-C).

⚠ THE EMAIL is billed to the case's organisation (`usage.usage_context(application=...)`) and cools down
over bursts: a person who still has an UNSEEN row on the case for a note written in the last
`EMAIL_COOL_DOWN` gets the row and the mark, but no second email. Someone who read the note and replied is
emailed for the next turn (#73 re-check L4); a mark made at assignment never silences the next email (M-A).

⚠ THE BELL COUNT is fenced to the caller's own organisation (`org_id`), or a case the caller holds (a super
who held a case before T1 keeps it, #73 re-check 2 L-A), on top of the recipient.

⚠ NO TEXT. A row holds ids only; the email says only that there is a new note, and links to the student page.

REQUEST #74 (2026-12-10): a second kind, `NEW_DOCUMENT` ("New document"): a student answered an outstanding
item (`ResolutionItem`) on the case after the first submit: an upload that matches an OPEN document request
(`after_student_upload`, from the upload door right after `record_upload`), a typed answer or a confirm
(`resolution.resolve_item` with by='student' and no document), or "I don't have this" (`optional_asks.decline`).
Never a 'system' or admin resolve. `source_id` is the item id; a second answer on the same item (after an
admin's "Ask again") RE-ARMS the same row (unseen again, `created_at` now), never a second row.
  * WHO: the case holder only (`case_holder`). No holder: no row and no email.
  * CLEARS when the holder opens the student's page (the admin detail GET); the notes keep clearing only
    note rows. At assignment the rows of anyone who no longer holds the case are deleted
    (`drop_new_documents_not_held`); the new holder gets no backlog.
  * THE NOTE LOGIC IS FENCED to `REVIEWER_NOTE`: `sweep`, `unseen_counts` and `mark_unread_for_the_holder`
    never read, count or delete a `NEW_DOCUMENT` row.
  * EMAIL (`alert_new_document`): one per case per unread period (only when the holder had no unseen
    `NEW_DOCUMENT` row on the case before this answer), and at most `NEW_DOCUMENT_EMAIL_DAILY_CAP` a
    Malaysian day, counted from the email meter (`usage_events`, source `send_new_document_email`).
"""
import logging
import os
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.utils import timezone

from apps.courses import public as courses_public
from . import surface_gates, usage
from .models import ReviewerNote, ScholarshipApplication, StaffNotification
from .models.reviewer_notes import ORG_ADMIN, REVIEWER
from .models.staff_notifications import NEW_DOCUMENT, REVIEWER_NOTE

logger = logging.getLogger(__name__)

#: One new-note email per person per case in this window (#73 review): a burst of notes is one email.
EMAIL_COOL_DOWN = timedelta(minutes=10)


def org_admin_side(application):
    """The organisation's people on the org admin side: its active staff who may work students."""
    if not application.owning_organisation_id:
        return []
    from . import staff_lifecycle
    staff = courses_public.staff_permissions.org_staff(application.owning_organisation_id)
    # A never-signed-in invitee is not working staff yet (2026-12-01): no alerts to them.
    found = [a for a in staff if staff_lifecycle.has_signed_in(a) and surface_gates.may_work_students(a)]
    if not found:
        # A case note that reaches nobody: say so, with ids only (no name, no email).
        logger.warning('Case note alert reaches nobody: organisation id=%s, application id=%s',
                       application.owning_organisation_id, application.pk)
    return found


def the_other_side(application, *, side, writer):
    """Who hears of a note ``writer`` wrote on ``side``: the assigned reviewer (if active) when the org admin
    side wrote; the org admin side when the reviewer wrote. Never the writer."""
    if side == REVIEWER:
        people = org_admin_side(application)
    else:
        reviewer = application.assigned_to if application.assigned_to_id else None
        people = [reviewer] if reviewer is not None and reviewer.is_active else []
    writer_id = getattr(writer, 'id', None)
    return [p for p in people if p.id != writer_id]


def notify(application, *, kind, source_id, recipients):
    """One unseen row per recipient. Called INSIDE the writer's transaction; a repeat is ignored."""
    StaffNotification.objects.bulk_create([
        StaffNotification(recipient=person, org_id=application.owning_organisation_id,
                          application=application, kind=kind, source_id=source_id)
        for person in recipients
    ], ignore_conflicts=True)


def alert_by_email(application, *, author_role, recipients, source_id):
    """After the commit, email ``recipients`` (the other side, `the_other_side`) that there is a new note on
    the case. Never the text. Billed to the case's organisation. Cools down: nobody who still has another
    UNSEEN row on this case for a note written in the last `EMAIL_COOL_DOWN` is emailed again. Best-effort,
    never raises."""
    ids = [p.id for p in recipients if p.email]
    if not ids:
        return
    # Recent is the NOTE behind the row, not the row, and for the holder only a note from since they were
    # assigned (#73 re-check 2 M-A): a mark made at assignment, for a note written before it, must not
    # silence the first real email after it. `assigned_at` is on the locked row: still one query.
    since = timezone.now() - EMAIL_COOL_DOWN
    if author_role == ORG_ADMIN and application.assigned_at is not None:
        since = max(since, application.assigned_at)
    fresh = ReviewerNote.objects.filter(application_id=application.id, created_at__gte=since).values('pk')
    recent = set(StaffNotification.objects.filter(
        application_id=application.id, recipient_id__in=ids, kind=REVIEWER_NOTE, seen_at__isnull=True,
        source_id__in=fresh,
    ).exclude(source_id=source_id).values_list('recipient_id', flat=True))
    to = [p.email for p in recipients if p.email and p.id not in recent]
    if not to:
        return

    def send():
        from .emails import send_staff_note_email
        from .pool import pool_ref
        with usage.usage_context(application=application):
            for email in to:
                try:
                    send_staff_note_email(email, from_side=author_role, ref=pool_ref(application.id),
                                          application_id=application.id)
                except Exception:   # one failed alert never stops the rest
                    logger.warning('staff note email failed app=%s', application.id, exc_info=True)
    transaction.on_commit(send)


def mark_seen(recipient, application, kinds=None):
    """``recipient`` has the case's notes on screen: their unseen rows for it are seen now."""
    rows = StaffNotification.objects.filter(
        recipient_id=recipient.id, application_id=application.id, seen_at__isnull=True)
    if kinds:
        rows = rows.filter(kind__in=kinds)
    return rows.update(seen_at=timezone.now())


def sweep(application_id):
    """Delete the unseen rows on the case that no longer show: rows for an org admin side note held by anyone
    but the reviewer holding the case now, and the holder's own rows for a reviewer side note (an org admin
    who has since become the holder). Who holds the case is read INSIDE the DELETE, so a holder assigned a
    moment ago is never swept, and an unassign and then a fresh assign is swept as surely as a reassign."""
    notes = ReviewerNote.objects.filter(application_id=application_id)
    holds = Exists(ScholarshipApplication.objects.filter(
        pk=application_id, assigned_to_id=OuterRef('recipient_id')))
    rows = StaffNotification.objects.filter(
        application_id=application_id, kind=REVIEWER_NOTE, seen_at__isnull=True,
    ).filter((~holds & Q(source_id__in=notes.filter(author_role=ORG_ADMIN).values('pk')))
             | (holds & Q(source_id__in=notes.filter(author_role=REVIEWER).values('pk'))))
    return rows.delete()[0]


def mark_unread_for_the_holder(application_id):
    """At assignment (#73 re-check L7): the reviewer holding the case gets an unseen row for every org admin
    side note on it that no reviewer has read yet (a note written while nobody held the case reached
    nobody). Never their own note. No email: the assignment email already goes."""
    case = ScholarshipApplication.objects.filter(pk=application_id).select_related('assigned_to').first()
    person = case.assigned_to if case is not None else None
    if person is None or not person.is_active:
        return 0
    read = StaffNotification.objects.filter(kind=REVIEWER_NOTE, source_id=OuterRef('pk'), seen_at__isnull=False)
    unread = list(ReviewerNote.objects.filter(application_id=application_id, author_role=ORG_ADMIN)
                  .exclude(author_id=person.id).filter(~Exists(read)).values_list('pk', flat=True))
    StaffNotification.objects.bulk_create([
        StaffNotification(recipient=person, org_id=case.owning_organisation_id, application_id=application_id,
                          kind=REVIEWER_NOTE, source_id=pk)
        for pk in unread
    ], ignore_conflicts=True)
    return len(unread)


def after_assignment(application_id):
    """The assign-emails cron's housekeeping for one case: `sweep`, `mark_unread_for_the_holder`, then
    `sweep` again, so a reassignment between the two leaves no stale mark (#73 re-check 2 L-C). #74: then
    the unseen new-document rows of anyone who no longer holds the case go (`drop_new_documents_not_held`).
    In its own savepoint; the caller logs and carries on if it raises (it must never hold up the mail)."""
    with transaction.atomic():
        sweep(application_id)
        mark_unread_for_the_holder(application_id)
        sweep(application_id)
        drop_new_documents_not_held(application_id)


def _unseen_from_the_other_side(admin):
    """``admin``'s unseen note rows whose note came from the other side of the case, as it is now."""
    note_role = Subquery(ReviewerNote.objects.filter(pk=OuterRef('source_id')).values('author_role')[:1])
    theirs = Q(application__assigned_to_id=admin.id)
    return (StaffNotification.objects
            .filter(recipient_id=admin.id, kind=REVIEWER_NOTE, seen_at__isnull=True)
            .annotate(note_role=note_role)
            .filter(Q(theirs, note_role=ORG_ADMIN) | Q(~theirs, note_role=REVIEWER)))


def with_new_note(queryset, admin):
    """The applications ``queryset`` with ``new_note``: does ``admin`` have an unseen note from the other side
    on the row? One EXISTS column on the list's own query, so the list reads no extra query."""
    if admin is None:
        return queryset
    return queryset.annotate(new_note=Exists(
        _unseen_from_the_other_side(admin).filter(application_id=OuterRef('pk'))))


def unseen_counts(admin):
    """The bell line's numbers, in one query: how many STUDENTS have a new note from a reviewer, and how many
    from the org admin side (the second is a reviewer's own cases)."""
    # org-fence: the caller's own organisation, on top of their own rows (#73 review), or a case they hold
    # (#73 re-check 2 L-A: a super kept a case they held before T1, with no organisation of their own).
    fence = Q(org_id=admin.owning_organisation_id) | Q(application__assigned_to_id=admin.id)
    counts = _unseen_from_the_other_side(admin).filter(fence).aggregate(
        from_reviewer=Count('application_id', distinct=True, filter=Q(note_role=REVIEWER)),
        from_org_admin=Count('application_id', distinct=True, filter=Q(note_role=ORG_ADMIN)))
    return {k: v or 0 for k, v in counts.items()}


# ── Request #74: "New document" ─────────────────────────────────────────────────────────────────────────

#: The email meter tags each send with the nearest `send_*` caller; the daily cap counts this tag.
NEW_DOCUMENT_SOURCE = 'send_new_document_email'
#: The cap's day is the Malaysian day, whatever the server's clock zone.
MYT = ZoneInfo('Asia/Kuala_Lumpur')
#: New-document emails a Malaysian day when `NEW_DOCUMENT_EMAIL_DAILY_CAP` is not set (`daily_cap`).
DEFAULT_DAILY_CAP = 40


def case_holder(application):
    """The one person who hears of a student's answer: the admin holding the case, if active and signed in
    (a never-signed-in invitee is not working staff yet, as `org_admin_side`). None when nobody qualifies."""
    person = application.assigned_to if application.assigned_to_id else None
    if person is None or not person.is_active:
        return None
    from . import staff_lifecycle
    return person if staff_lifecycle.has_signed_in(person) else None


def _first_submitted(application):
    """Has the student submitted at least once? The first submit date, else the submit stamp (an older row
    has only that one, as `family_earners.submitted_before_cut_off` reads it)."""
    return (getattr(application, 'first_submitted_at', None) or getattr(application, 'profile_completed_at', None)) is not None


def student_answered(application, item_ids):
    """A STUDENT answered the outstanding items ``item_ids`` on ``application``: the holder gets one unseen
    row per item (re-armed if it was there), and an email when it is the first unseen one on the case.
    Called INSIDE the writer's transaction, in its own savepoint: a failure here is logged (ids only) and
    never undoes the student's answer."""
    item_ids = sorted({int(i) for i in item_ids if i is not None})
    if not item_ids:
        return
    try:
        with transaction.atomic():
            # Read fresh: who holds the case NOW, and the submit stamps.
            case = (ScholarshipApplication.objects.select_related('assigned_to')
                    .filter(pk=application.pk).first())
            if case is None or not _first_submitted(case):
                return
            holder = case_holder(case)
            if holder is None:
                return
            mine = StaffNotification.objects.filter(recipient_id=holder.id, kind=NEW_DOCUMENT)
            had_unseen = mine.filter(application_id=case.id, seen_at__isnull=True).exists()
            there = set(mine.filter(source_id__in=item_ids).values_list('source_id', flat=True))
            if there:
                mine.filter(source_id__in=there).update(
                    seen_at=None, created_at=timezone.now(), application_id=case.id,
                    org_id=case.owning_organisation_id)
            StaffNotification.objects.bulk_create([
                StaffNotification(recipient=holder, org_id=case.owning_organisation_id, application_id=case.id,
                                  kind=NEW_DOCUMENT, source_id=pk)
                for pk in item_ids if pk not in there
            ], ignore_conflicts=True)
            if not had_unseen:
                alert_new_document(case, holder)
    except Exception as exc:   # a notice never undoes a student's answer
        logger.warning('new-document notice failed app=%s (%s)', application.pk, type(exc).__name__)


def after_student_upload(application, doc_type, member, request_code):
    """The upload door, right after `record_upload`: the OPEN document requests this upload answers (the
    request code, else the document type; a member-tagged request only for that member, as
    `resolution.resolve_doc_items_for_upload` matches them). Never waits for the read."""
    from .models import ResolutionItem
    qs = ResolutionItem.objects.filter(application_id=application.pk, status='open', kind='doc')
    qs = qs.filter(code=request_code) if request_code else qs.filter(doc_type=doc_type)
    member = (member or '').strip()
    ids = [pk for pk, params in qs.values_list('pk', 'params')
           if not (member and ((params or {}).get('household_member') or '').strip() not in ('', member))]
    student_answered(application, ids)


def _myt_day_start(now=None):
    local = timezone.localtime(now or timezone.now(), MYT)
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


def new_document_emails_today(now=None):
    """How many new-document emails went today (Malaysian day), from the email meter."""
    from .models import UsageEvent
    return UsageEvent.objects.filter(service=usage.EMAIL, source=NEW_DOCUMENT_SOURCE,
                                     created_at__gte=_myt_day_start(now)).count()


def daily_cap():
    """``NEW_DOCUMENT_EMAIL_DAILY_CAP``: a Django setting if one is set (tests use `override_settings`), else
    the environment variable of that name (Cloud Run), else 40. Not in `settings/base.py`: that file is at
    its size allowance (`test_code_standards.py`). A value that is not a whole number reads as 40."""
    value = getattr(settings, 'NEW_DOCUMENT_EMAIL_DAILY_CAP', None)
    if value is None:
        value = os.environ.get('NEW_DOCUMENT_EMAIL_DAILY_CAP', '')
    try:
        return int(value)
    except (TypeError, ValueError):
        return DEFAULT_DAILY_CAP


def alert_new_document(application, holder):
    """After the commit, email the holder that a student answered on the case. Ids only. Billed to the
    case's organisation. Past the daily cap: no email, one log line (ids only). Never raises."""
    if not holder.email:
        return
    email, app_id = holder.email, application.id

    def send():
        try:
            cap = daily_cap()
            if new_document_emails_today() >= cap:
                logger.info('new-document email held: daily cap %s reached app=%s admin=%s', cap, app_id, holder.id)
                return
            from .emails import send_new_document_email
            from .pool import pool_ref
            with usage.usage_context(application=application):
                send_new_document_email(email, ref=pool_ref(app_id), application_id=app_id)
        except Exception as exc:   # a failed alert never surfaces
            logger.warning('new-document email failed app=%s (%s)', app_id, type(exc).__name__)
    transaction.on_commit(send)


def drop_new_documents_not_held(application_id):
    """At assignment: delete the unseen new-document rows on the case of anyone who no longer holds it.
    Who holds it is read INSIDE the DELETE. The new holder gets no backlog."""
    holds = Exists(ScholarshipApplication.objects.filter(
        pk=application_id, assigned_to_id=OuterRef('recipient_id')))
    return StaffNotification.objects.filter(
        application_id=application_id, kind=NEW_DOCUMENT, seen_at__isnull=True,
    ).filter(~holds).delete()[0]


def _unseen_new_documents(admin):
    """``admin``'s unseen new-document rows on the cases they hold NOW (a row left by a case that changed
    hands before the cron's housekeeping never shows)."""
    return StaffNotification.objects.filter(recipient_id=admin.id, kind=NEW_DOCUMENT, seen_at__isnull=True,
                                            application__assigned_to_id=admin.id)


def with_new_document(queryset, admin):
    """The applications ``queryset`` with ``new_document``: has ``admin`` an unseen new-document row on the
    row's case? One EXISTS column on the list's own query, as `with_new_note`."""
    if admin is None:
        return queryset
    return queryset.annotate(new_document=Exists(
        _unseen_new_documents(admin).filter(application_id=OuterRef('pk'))))


def with_case_marks(queryset, admin):
    """The list's two per-caller marks, "New note" (#73) and "New document" (#74), as EXISTS columns."""
    return with_new_document(with_new_note(queryset, admin), admin)


def with_my_new_documents(queryset, admin):
    """The case detail's read with ``my_new_document``: has ``admin`` ANY unseen new-document row on the case?
    One EXISTS column on the detail's own query, so an open with nothing to clear costs no query and writes
    nothing (`test_query_budgets.py`, `test_td079_resolution_reads_and_deletes.py`)."""
    if admin is None:
        return queryset
    return queryset.annotate(my_new_document=Exists(StaffNotification.objects.filter(
        recipient_id=admin.id, kind=NEW_DOCUMENT, seen_at__isnull=True, application_id=OuterRef('pk'))))


def seen_on_open(admin, application):
    """The case detail GET: the caller has the student's page open, so THEIR new-document rows on it are seen.
    Only theirs and only that kind (a note row clears when the notes are read). No write when the case read
    (`with_my_new_documents`) found none; without that column it clears anyway."""
    if admin is not None and getattr(application, 'my_new_document', True):
        mark_seen(admin, application, kinds=[NEW_DOCUMENT])


def new_document_count(admin):
    """The bell's new-document number: how many CASES ``admin`` holds with an unseen new-document row."""
    return _unseen_new_documents(admin).aggregate(n=Count('application_id', distinct=True))['n'] or 0
