"""A STAFF member may ALSO be a mentor, on the same login (student maintenance Sprint 7d, 2026-11-01; owner
rulings and the lead's two data rulings in docs/decisions.md the same day). The HTTP shapes are in
`views_admin/mentors.py`.

- WHO MAY BE ADDED (`eligible`): an ACTIVE staff member of the organisation in role org_admin, admin,
  reviewer (`PartnerAdmin.STAFF_MENTOR_ROLES`), not a mentor yet. S6c: a leftover retired label is read as its
  successor (`staff_permissions.label_of`: qc as reviewer, finance as admin), as D3 will relabel it, so D3
  changes no one. Never a super, a partner, a source user, a pure `mentor` login or a revoked / switched-off
  row. WHO ADDS: a super or the organisation admin of that organisation (`mentor_invite.may_invite` /
  `manageable` — the 7a actors).
- ADDING (`add`) makes a `Mentor` for the staff member's organisation and links their login to it
  (`PartnerAdmin.mentor`). The person keeps role, permissions and every page; they gain My students (the
  7c desk, `mentor_desk.mentor_of`) and the profile's mentoring bits. NO EMAIL ("tell them yourself").
  An EXISTING profile's "share my phone with students" is set OFF unless they already held `review`
  (whose switch they were shown and set): they gave the number for staff use (owner ruling).
- THE STAFF LOGIN IS NEVER THIS MODULE'S. No door here sets `is_active`, kills a password, or touches an
  invitation; 7a's mentor doors refuse a staff mentor (`mentor_invite.is_staff_login`).
- WAYS OUT, each ending every open assignment (reason "Mentor stopped mentoring", cause
  `mentor_stopped`, an activity line on each file, no email) and stamping the mentor deactivated:
  `stop` (Team → Mentors "Remove from Mentors") and `leave` — called by the staff doors: People → Revoke
  (`courses.views_staff.AdminRevokeView`), a staff invitation's Cancel (it switches the account off,
  `views_admin/invitations.py`), People → Delete (`AdminDeleteView`; refused anyway once they have
  mentored anybody — `staff_footprint` counts it, lead ruling) and a role change to a role that may not
  mentor (`staff_lifecycle.change_role`; none since S6c, when a switch is only ever a relabel). The LINK IS KEPT on every way out (lead ruling
  2026-11-01: the mentor's name lives on this login and every scholar's history reads it; courses 0091
  lets a finance row keep it). Nothing brings mentoring back by itself — not a Restore, not a role change
  back: only `resume` (Team → Mentors → Add Mentor, which offers a removed staff mentor as "Mentored
  before", 2026-11-08), and only for an eligible, active login.
- SPRINT M1a (2026-11-10, owner O5/O6): Remove from Mentors (`stop`) is REFUSED `has_scholars` while they
  mentor anybody; it no longer ends assignments (each scholar is moved first, from their Mentoring card:
  `mentoring.assign` / `mentoring.end`). A MENTOR LOGIN removed from Mentors (`remove_mentor_login`) becomes
  "No group" (role `member`, the link kept, the Mentor deactivated). A member joins Mentors through
  `add_member` (the kept Mentor reactivated, or a new one) and becomes a mentor login (T3's shape).
- OWNER O18 (2026-11-10): People → Suspend (Revoke) is REFUSED `has_scholars` too while they mentor
  anybody (`courses.staff_archive.has_scholars_refusal`, counted under the Mentor lock): it never ends
  mentoring. With nobody mentored, `leave` still stamps the mentor deactivated (it ends nothing).
- S6c (owner choice A, 9 Dec 2026): the 1 Nov 2026 "a finance row is never an active mentor" rule ended with
  the Finance label. A leftover finance row reads as `admin` (`label_of`), so `eligible` lets `add` and `resume`
  take it; every reader still asks `PartnerAdmin.mentors_now` (never "mentor_id is set").
"""
import logging

from django.db import transaction
from django.utils import timezone

from apps.courses.models import PartnerAdmin
from apps.courses.public import staff_permissions as _staff_permissions

from . import mentoring
from .models import Mentor

# ⚠ THE PACKAGE'S name, never `__name__` — an audit line must stay on the scrape metric (H11).
logger = logging.getLogger('apps.scholarship.views_admin')

STAFF_MENTOR_ROLES = PartnerAdmin.STAFF_MENTOR_ROLES
#: S6c: the stored labels that may mentor — the roles above plus a leftover retired label whose successor is one
#: of them (`staff_permissions.LEGACY_LABELS`), so a leftover row is neither locked out nor given more before D3.
_MAY_MENTOR_LABELS = (*STAFF_MENTOR_ROLES, *(label for label, successor in _staff_permissions.LEGACY_LABELS.items()
                                             if successor in STAFF_MENTOR_ROLES))

#: M1a: the refusal a Remove from Mentors meets while they mentor somebody (owner O5).
HAS_SCHOLARS = 'has_scholars'


def has_scholars_message(name, n):
    return (f'{name} mentors {n} scholar(s) now. Move each scholar to another mentor from the scholar\'s '
            'Mentoring card first.')


def has_scholars_body(name, n):
    """The 409 body every `has_scholars` refusal answers (Remove from Mentors, Suspend): the sentence, the
    code and the count (`scholars_now`), so a screen can word it in its own language."""
    return {'error': has_scholars_message(name, n), 'code': HAS_SCHOLARS, 'scholars_now': n}


def eligible(login):
    """May this STAFF login mentor (be added, or mentor again)? See the module docstring."""
    # S6b-2c (owner Q1): MEMBERS only. An invitee (never signed in) is not a member and is never offered or added.
    # S6c (owner, 9 Dec 2026): a leftover finance row reads as admin and may be added as a mentor; the 1 Nov 2026
    # 'finance never mentors' rule ended with the Finance label. (Pinned: test_s6c_leftover_rows.)
    return (login is not None and login.is_active and not login.is_super and login.first_seen_at is not None
            and _staff_permissions.label_of(login.role) in STAFF_MENTOR_ROLES
            and login.owning_organisation_id is not None)


def mentored_before_joining(login):
    """S1b owner ruling (23 Nov): does this STAFF login carry a mentor record that was STOPPED BEFORE the
    login's own `created_at` ("Joined")? Only one write moves `created_at` forward: a re-invite restore of a
    never-signed-in row (`courses.staff_archive.restore`), stamped after the archive deactivated the mentor.
    Anyone else's mentor was stopped while they were already here, so this is False for them. Such a
    person is offered by Add to Mentors as new (never "Mentored before"); the LINK is kept, because the
    mentor's name on every scholar's past assignment and meeting is read through it (`mentor_facts`)."""
    m = login.mentor if login is not None and login.mentor_id is not None else None
    return (m is not None and login.role != PartnerAdmin.MENTOR_ROLE and m.deactivated_at is not None
            and m.deactivated_at < login.created_at and m.organisation_id == login.owning_organisation_id)


def without_mentored_before_joining(mentors):
    """``mentors`` (a `Mentor` queryset) less the records `mentored_before_joining` treats as an earlier
    life: the Mentors page never serves them, so the sheet never tags the person "Mentored before"."""
    from django.db.models import Exists, OuterRef
    earlier = PartnerAdmin.objects.filter(
        mentor=OuterRef('pk'), created_at__gt=OuterRef('deactivated_at'),
        owning_organisation_id=OuterRef('organisation_id')).exclude(role=PartnerAdmin.MENTOR_ROLE)
    return mentors.exclude(Exists(earlier))


def candidates(organisation_ids=None):
    """The staff the "Add a staff member as mentor" sheet may offer: eligible, not a mentor yet, of
    ``organisation_ids`` (None = every organisation, a super with no narrowing) — and (M1a) every active,
    signed-in "No group" member, link kept or not (`add_member`). S1b (owner, 23 Nov): also a re-invited
    person whose kept mentor record was stopped before they joined again (`mentored_before_joining`).
    Name order."""
    from django.db.models import F, Q
    qs = PartnerAdmin.objects.filter(
        Q(role__in=_MAY_MENTOR_LABELS, mentor__isnull=True)
        | Q(role__in=_MAY_MENTOR_LABELS, mentor__deactivated_at__lt=F('created_at'),
            mentor__organisation_id=F('owning_organisation_id'))
        | Q(role=PartnerAdmin.MEMBER_ROLE),
        is_active=True, owning_organisation__isnull=False, first_seen_at__isnull=False)   # S6b-2c Q1: members only
    if organisation_ids is not None:
        qs = qs.filter(owning_organisation_id__in=list(organisation_ids))
    return list(qs.select_related('owning_organisation').order_by('name', 'id'))


def add(caller, target):
    """Make ``target`` (a staff login, already fenced by the view) a mentor of its own organisation.
    ``(mentor, error)``: `not_eligible`, `already_mentor`. Under a row lock; nothing is emailed.

    S1b (owner, 23 Nov): a re-invited person whose kept mentor record was stopped before they joined
    again (`mentored_before_joining`) is added like anyone: that record is switched back on (no
    assignment comes back), never replaced, so the scholars' past records keep their name. The Mentor is
    locked before the login (the Mentor → PartnerAdmin order every door takes)."""
    from . import staff_contact
    from .models import ReviewerProfile
    by = (getattr(caller, 'email', '') or '')[:254]
    with transaction.atomic():
        kept = PartnerAdmin.objects.filter(pk=target.pk).values_list('mentor_id', flat=True).first()
        if kept is not None:
            Mentor.objects.select_for_update().filter(pk=kept).first()
        row = PartnerAdmin.objects.select_for_update().filter(pk=target.pk).first()
        if row is None or row.is_mentor:
            return None, 'not_eligible'
        if row.mentor_id is not None and (row.mentor_id != kept or not mentored_before_joining(row)):
            return None, 'already_mentor'
        if not eligible(row):
            return None, 'not_eligible'
        if row.mentor_id is not None:
            mentor = row.mentor
            Mentor.objects.filter(pk=mentor.pk).update(deactivated_at=None, deactivated_by_email='')
            mentor.refresh_from_db()
        else:
            mentor = Mentor.objects.create(organisation_id=row.owning_organisation_id, created_by_email=by)
            PartnerAdmin.objects.filter(pk=row.pk, mentor__isnull=True).update(mentor=mentor)
        _clear_switches(row)
        if not staff_contact.reviews_cases(row):
            # They gave this number for staff use (owner ruling): their students do not see it until
            # they switch it on. A `review` holder already chose for the students they interview.
            ReviewerProfile.objects.filter(partner_admin=row).update(share_phone_with_students=False)
    target.mentor_id, target.mentor = mentor.pk, mentor
    logger.info('AUDIT staff_mentor_added mentor=%s account=%s org=%s by=%s',
                mentor.pk, row.pk, mentor.organisation_id, by)
    return mentor, None


def add_member(caller, target):
    """M1a (brief §2 item 8): a "No group" member joins Mentors and becomes a MENTOR LOGIN (role `mentor`,
    NULL keys, the T3 shape): their kept Mentor is reactivated, or a new one made. ``(mentor, error)``:
    `not_eligible` (not an active, signed-in member of an organisation). Under the row lock; no email."""
    by = (getattr(caller, 'email', '') or '')[:254]
    with transaction.atomic():
        row = PartnerAdmin.objects.select_for_update().filter(pk=target.pk).first()
        if (row is None or not row.is_member or not row.is_active or row.first_seen_at is None
                or row.owning_organisation_id is None):
            return None, 'not_eligible'
        mentor = Mentor.objects.filter(pk=row.mentor_id).first() if row.mentor_id else None
        if mentor is not None and mentor.organisation_id == row.owning_organisation_id:
            Mentor.objects.filter(pk=mentor.pk).update(deactivated_at=None, deactivated_by_email='')
        else:
            mentor = Mentor.objects.create(organisation_id=row.owning_organisation_id, created_by_email=by)
        if not PartnerAdmin.objects.filter(pk=row.pk, role=PartnerAdmin.MEMBER_ROLE, is_active=True).update(
                role=PartnerAdmin.MENTOR_ROLE, mentor=mentor, permissions=None):
            return None, 'not_eligible'
    mentor.refresh_from_db()
    target.role, target.mentor_id, target.mentor, target.permissions = 'mentor', mentor.pk, mentor, None
    logger.info('AUDIT staff_mentor_member_added mentor=%s account=%s org=%s by=%s',
                mentor.pk, row.pk, mentor.organisation_id, by)
    return mentor, None


def remove_mentor_login(caller, mentor, login):
    """M1a: Team → Mentors → Remove for a MENTOR LOGIN (its only group): it becomes "No group" (role
    `member`, the link kept, the Mentor stamped deactivated; sign-in kept). ``(scholars, error)``:
    `not_active` (the mentor already deactivated; since M2c, owner R3, a suspended login is NOT refused: it
    leaves Mentors under the same scholar check, and stays suspended), `not_arrived` (never signed in — the
    invitation is Revoke's), `has_scholars` (with the count). Under the login lock `stop` takes.

    ⚠ M1a review: the MENTOR row is locked FIRST, then the login — the order `delete_mentor`,
    `mentor_archive.archive` and Deactivate take (Mentor → PartnerAdmin), so two doors never deadlock.
    Holding the Mentor lock also makes the scholar count final: `mentoring.assign` locks the same row, so
    an assignment cannot commit between the count and the stamp."""
    by = (getattr(caller, 'email', '') or '')[:254]
    with transaction.atomic():
        locked = Mentor.objects.select_for_update().filter(pk=mentor.pk).first()
        row = PartnerAdmin.objects.select_for_update().filter(pk=getattr(login, 'pk', None)).first()
        if locked is None or row is None or not row.is_mentor or row.mentor_id != mentor.pk:
            return 0, 'not_active'
        if locked.deactivated_at is not None:      # M2c (owner R3): a SUSPENDED login may still leave
            return 0, 'not_active'
        if row.first_seen_at is None:
            return 0, 'not_arrived'
        n = mentoring.scholars_now([mentor.pk]).get(mentor.pk, 0)
        if n:
            return n, HAS_SCHOLARS
        Mentor.objects.filter(pk=mentor.pk).update(deactivated_at=timezone.now(), deactivated_by_email=by)
        PartnerAdmin.objects.filter(pk=row.pk).update(role=PartnerAdmin.MEMBER_ROLE, permissions=None)
    mentor.refresh_from_db()
    login.role = PartnerAdmin.MEMBER_ROLE
    logger.info('AUDIT mentor_login_to_member mentor=%s account=%s by=%s', mentor.pk, login.pk, by)
    return 0, None


def _clear_switches(row):
    """S6d (owner Q6): joining or leaving Mentors drops any stored Mentor switches, so a person on Mentors starts
    with both ON (an unstored row reads both on: `mentor_switches_on_record`). Nothing is written to a row that
    holds none (a NULL row stays NULL), nor to a vanished row (None). Inside the caller's transaction, on the LOCKED
    row. Also a MENTOR-ONLY login's leave and rejoin (`mentor_invite`: revoke, deactivate, reactivate, re-invite)."""
    if row is None:
        return
    left = _staff_permissions.without_mentor_part(row.permissions)
    if left != row.permissions:
        PartnerAdmin.objects.filter(pk=row.pk).update(permissions=left)
        row.permissions = left


def _end_mentoring(mentor, by):
    """Stamp ``mentor`` deactivated and end every open assignment — inside the caller's transaction.
    Returns ``(stamped, ended)``; `stamped` is False when it was already deactivated (ends anyway)."""
    stamped = bool(Mentor.objects.filter(pk=mentor.pk, deactivated_at__isnull=True).update(
        deactivated_at=timezone.now(), deactivated_by_email=by))
    ended = mentoring.end_for_mentor(mentor, by=by, reason=mentoring.REASON_STOPPED,
                                     cause=mentoring.CAUSE_STOPPED)
    return stamped, ended


def stop(caller, mentor, login):
    """Mentors page → "Remove from Mentors" for a STAFF mentor. ``(n, error)``: `not_staff` (a pure
    mentor: its own doors), `not_active` (already stopped), `has_scholars` (M1a, owner O5: ``n`` is how
    many they mentor now; nothing is ended). The staff login is not touched; ``n`` is 0 on success.

    ⚠ M1a review: the MENTOR row is locked first (Mentor → PartnerAdmin, as `remove_mentor_login`), so
    the scholar count is final — `mentoring.assign` takes the same lock, and an assignment committed
    after the count can never be ended here by "refuse, never end" (owner O5)."""
    if login is None or not login.is_staff_mentor:
        return 0, 'not_staff'
    by = (getattr(caller, 'email', '') or '')[:254]
    with transaction.atomic():
        # T3 review: the LOGIN row is locked and judged again — the lock Team -> Remove
        # (`staff_tables_admin.change`) takes. A Remove that made them a mentor login first wins: their
        # mentoring is then Deactivate's (`not_staff`), never a stamp that leaves a live mentor login with a
        # deactivated mentor sitting in no table. M1a review: the Mentor row first (the lock order).
        Mentor.objects.select_for_update().filter(pk=mentor.pk).first()
        row = PartnerAdmin.objects.select_for_update().filter(pk=login.pk, archived_at=None).first()
        if row is None or not row.is_staff_mentor or row.mentor_id != mentor.pk:
            return 0, 'not_staff'
        n = mentoring.scholars_now([mentor.pk]).get(mentor.pk, 0)
        if n:
            return n, HAS_SCHOLARS
        stamped, ended = _end_mentoring(mentor, by)
        if not stamped:
            return 0, 'not_active'
        _clear_switches(row)
    mentor.refresh_from_db()
    logger.info('AUDIT staff_mentor_stopped mentor=%s account=%s ended=%s by=%s',
                mentor.pk, login.pk, ended, by)
    return ended, None


def resume(caller, mentor, login):
    """Team → Mentors → Add Mentor → a "Mentored before" staff member. ``error`` or None: `not_staff`, `active` (not stopped),
    `not_eligible` (the login is revoked, or its role may not mentor). No email; the staff
    login untouched; no assignment comes back."""
    if login is None or not login.is_staff_mentor:
        return 'not_staff'
    with transaction.atomic():
        row = PartnerAdmin.objects.select_for_update().filter(pk=login.pk).first()
        if not eligible(row):
            return 'not_eligible'   # judged first: a login that is off is never "already active"
        if mentor.deactivated_at is None:
            return 'active'
        if not Mentor.objects.filter(pk=mentor.pk, deactivated_at__isnull=False).update(
                deactivated_at=None, deactivated_by_email=''):
            return 'active'
        _clear_switches(row)
    mentor.refresh_from_db()
    logger.info('AUDIT staff_mentor_resumed mentor=%s account=%s by=%s', mentor.pk, login.pk,
                getattr(caller, 'email', '') or '')
    return None


def leave(login, by=''):
    """A STAFF door has taken ``login`` out of mentoring (revoked, switched off, about to be deleted, or a
    role that may not mentor): the mentor is stamped deactivated and every open assignment ends, inside
    the caller's transaction (a savepoint). The login itself is the caller's business. Returns how many
    assignments ended; 0 and nothing written for a login that is not a staff mentor.

    ⚠ S7d REVIEW FIX 2: DECIDED ON THE ROW AS IT IS NOW, never on the caller's copy. The row is re-read
    UNDER A LOCK (`mentor_id`, `role`) inside this transaction, so an Add that committed after the
    caller read the row (a Revoke or a Cancel racing it) is still caught: its mentor is stamped too."""
    if login is None:
        return 0
    by = (by or '')[:254]
    with transaction.atomic():
        row = PartnerAdmin.objects.select_for_update().filter(pk=login.pk).first()
        if row is None or not row.is_staff_mentor:
            return 0
        mentor = Mentor.objects.filter(pk=row.mentor_id).first()
        if mentor is None:
            return 0
        _, ended = _end_mentoring(mentor, by)
        _clear_switches(row)
    login.mentor_id = row.mentor_id
    logger.info('AUDIT staff_mentor_left mentor=%s account=%s ended=%s by=%s', mentor.pk, login.pk, ended, by)
    return ended
