"""
Assigning a reviewer, pausing one, and the income-route switch.

Moved here VERBATIM from `apps/scholarship/services.py` at code health H15 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
import logging

from django.db import transaction
from django.utils import timezone

from .errors import AssignmentError, PauseError
from .queries_sla import is_ready_for_assignment

#: ⚠ THE PACKAGE NAME, WRITTEN OUT. Never `__name__`: in a submodule that reads
#: `apps.scholarship.services.<module>`, and the one `assertLogs('apps.scholarship.services')`
#: site would still pass (a parent logger records its children) while the name on every line
#: changed underneath it. H11 met exactly this in `views_admin`.
logger = logging.getLogger('apps.scholarship.services')


# WHO MAY HOLD A CASE (and therefore act on it — record a verdict, propose interview times, etc.).
# ONE predicate, `is_review_target`: scheduling._can_review reads it too, so the interview surface can
# never drift out of step with the rest of the review surface again (a stale copy silently blocked a
# 'qc' reviewer from proposing interview times — 2026-07-10).
#
# ⚠ R1 (roadmap #39, 2026-10-19) let a SUPER hand a case to an admin / qc / org_admin; T1 (owner D7,
# 2026-11-09) retired it for ASSIGNING (`may_assign_to` admits only the Reviewers table). TD-622 (sprint
# LABELS) retired its role list for HOLDING too: who may hold a case is read from the TARGET'S KEYS, as
# TD-613 reads the rest of the target. A case an admin already holds is never stranded, because every
# preset that held one by role holds `see_all` (`qc` brings it). Neither `partner` nor the `finance`
# PRESET holds either key, so neither is a target — but a Finance person GIVEN `review` is one (owner,
# 2026-10-19), and so is one given `see_all` (they can open the case).


def is_review_target(admin):
    """May ``admin`` hold a case at all: `review`, or `see_all` — WHO CAN STILL OPEN THE CASE (a super
    holds every key). No active / pause check here — `_can_review` and `scheduling._can_review` add
    what each needs.

    ⚠ `see_all`, NOT A ROLE (Sprint 3 review fix 1; TD-622): a custom set WITHOUT `see_all` and without
    `review` has `_b40_scope` 'none', so a case handed to them would be STRANDED — they could not open it
    while the nudges and emails still named the student to them. Team tables T5b: `qc` brings `see_all`
    (`staff_permissions.IMPLIES`), so anyone holding `qc` is a target exactly as the QC preset is."""
    return admin.has_perm('review') or admin.has_perm('see_all')


def may_assign_to(caller, target):
    """Whether ``caller`` may hand a case to ``target`` — the assign endpoint's target rule, and the
    `assignable` flag `AdminAssignableAdminsView` serves per row, so the picker and the endpoint
    cannot disagree.

    T1 (owner D7, 2026-11-09): the target must sit in the REVIEWERS TABLE (`staff_tables.in_reviewers`:
    a team member who is a reviewer / qc or holds `review` / `qc`, or an org admin added to Reviewers),
    whoever is assigning. The R1 super override is retired here, so an admin with `see_all`, an org
    admin outside Reviewers and a super are never given a NEW case.

      super      → anyone in Reviewers (the service then refuses a revoked or paused one);
      org_admin  → anyone in Reviewers of the caller's own organisation (never a super:
                   `in_reviewers` already excludes one);
      anyone else → nobody (assigning is a lead-tier power; the endpoint refuses them first).

    ⚠ It must also be someone who could HOLD the case (`is_review_target`): a Reviewer by label whose
    saved set took every key away could not open it, and `_can_review` would refuse them anyway.
    ⚠ The GIFT is not asked here (it needs the case): `assign_reviewer` refuses `gift_mismatch`.
    ⚠ A case already held is never touched by this: `assign_reviewer` skips it for a re-pick of the
    current holder, so re-saving the same name is a no-op, not a refusal (T1-d).
    ⚠ M2d A1 (owner 2026-11-13): and they must have SIGNED IN (`staff_lifecycle.has_signed_in`). The
    picker serves `assignable` False for somebody who never has, so neither picker offers them — yet
    the row stays in the list, because the cockpit names the CURRENT holder from it (bug #66)."""
    from ..staff_lifecycle import has_signed_in
    return has_signed_in(target) and may_hand_to(caller, target)


def _in_reviewers(admin, *, seated=False):
    """`staff_tables.in_reviewers`, behind this module's ONE courses import (TD-613 added a second
    reader, `holder_can_review`, without adding an import across the app boundary). ``seated``
    reads a SUSPENDED row as a Restore would give it back (`staff_tables.seated`), so a suspension
    alone never reads as "left Reviewers" (TD-613 review F1, `_holder_gone_for_good`)."""
    from apps.courses import staff_tables
    if seated:
        admin = staff_tables.seated(admin)
    return staff_tables.in_reviewers(admin)


def may_hand_to(caller, target):
    """`may_assign_to` less the sign-in test (M2d A1): `assign_reviewer` asks the sign-in test on its
    own, AFTER revoked and paused, so the refusal it gives names the bigger fact first.

    M3b E3 (owner 2026-11-14): NOBODY hands a case to themselves, a super included; another person
    still may (a super or the other org admin can give one to an org admin in Reviewers).
    M3b G5: the org admin's arm reads `students.edit`. S6b A2: an invitee holds no key or seat, so those
    are asked of a SIGNED-IN target only; the service refuses an invitee `not_signed_in` first."""
    from .. import staff_lifecycle, surface_gates
    if caller.pk == target.pk:
        return False
    if staff_lifecycle.has_signed_in(target) and not (_in_reviewers(target) and is_review_target(target)):
        return False
    if caller.is_super:
        return True
    return (surface_gates.may_assign(caller) and not surface_gates.org_less_non_super(caller)   # TD-627
            and target.owning_organisation_id == caller.owning_organisation_id)


# ⚠ THE GIFT BLOCKS ASSIGNMENT (owner ruling, 2026-11-06, TD-501 / audit fix A1.3). Before, a
# reviewer's gift only greyed rows in the picker and the server took the assignment anyway. Now
# `assign_reviewer` refuses `gift_mismatch` when the case's gift is not one the reviewer covers.
# It blocks HANDING OUT work only: the READ fence is still the organisation (`_org_scoped` /
# `_org_allows`) plus assignment, and a case already held is never taken away by this.
# Multi-gift tagging (owner design, 2026-11-06): a reviewer's gifts are `ReviewerGift` rows, and
# NO rows means EVERY gift. TD-531 (b): a case's gifts are its own `programme` AND its cohort's —
# the same pair the gift lists filter on (`Q(programme=p) | Q(cohort__programme=p)`), so a case a
# reviewer sees in their gift's list is a case they may be given.
def reviewer_gifts(admin):
    """The gift ids ``admin`` covers, or None for EVERY gift (no `ReviewerGift` rows, the default)."""
    rows = getattr(admin, 'gift_rows', None) if getattr(admin, 'pk', None) else None
    ids = frozenset(row.programme_id for row in rows.all()) if rows is not None else frozenset()
    return ids or None


def case_gifts(application):
    """The case's gift ids: its own `programme` and its cohort's; empty when neither is known."""
    cohort = application.cohort if application.cohort_id else None
    return frozenset(g for g in (application.programme_id,
                                 cohort.programme_id if cohort is not None else None) if g)


def gift_allows(admin, application):
    """May ``admin`` be GIVEN this case by gift? Every-gift reviewer, or unknown case gift: yes.
    Otherwise the reviewer's gifts and the case's gifts must meet."""
    gifts = reviewer_gifts(admin)
    if gifts is None:
        return True
    case = case_gifts(application)
    return not case or bool(case & gifts)


def _can_review(admin):
    """A valid assignment target is an active reviewer, admin, qc, or super. Assignment grants
    selective WRITE access: a view-all 'admin' or the senior 'qc' role sees every application
    read-only but can only ACT on those assigned to them (2026-07). The 'qc' role can ALSO review
    its assigned cases (a senior QC who reviews + oversees); its own reviewed cases are then QC'd
    by someone else (the self-QC guard in _require_qc). A 'partner' (org rep) cannot be assigned.

    ⚠ **PAUSED people are refused HERE and nowhere else** (request #10, 2026-08-02). Pause means
    "no NEW work", so it belongs on the one gate that hands work out. It must NOT be copied into
    `scheduling._can_review`: that gates writes on cases somebody is ALREADY holding, and a paused
    reviewer has to be able to finish the interviews they started (owner's ruling). The two
    functions look like mirrors and this is the one place they legitimately differ — which is
    exactly why it is written down in both."""
    if admin is None or not getattr(admin, 'is_active', False):
        return False
    if getattr(admin, 'paused_at', None) is not None:
        return False
    return is_review_target(admin)




def may_pause(admin):
    """Could ``admin`` be HANDED a new case — in Reviewers (`staff_tables.in_reviewers`) and a review target
    (`is_review_target`), the target half of `may_hand_to`? Pause stops new work, so only such a person
    has any to stop. The person page's `pausable` and `set_paused` both read this, so the switch is
    offered exactly where it does something (review round, sprint LABELS). Says nothing about `is_active`
    (`set_paused` refuses a revoked row first, with its own code)."""
    return _in_reviewers(admin) and is_review_target(admin)


def set_paused(admin, paused, *, now=None):
    """Step a reviewer back from NEW work, or bring them back. Returns the admin row.

    ONE setter for both routes — the reviewer's own profile and an org_admin acting for them —
    because "pause" that means two slightly different things depending on who pressed it is how
    the two drift. Idempotent: pausing an already-paused person keeps the ORIGINAL timestamp, so
    a stray second click cannot rewrite when they stepped back.

    ⚠ It does NOT touch `is_active`, and nothing here is allowed to start doing so. Pause and
    revoke are different answers to different questions; see the field docstring on `PartnerAdmin`.

    ⚠ Pause is only meaningful for somebody who can be ASSIGNED work (`may_pause`: in Reviewers and a
    review target). Pausing a `finance` admin, a referral `partner`, an Admin who can open cases but
    sits outside Reviewers, or a super would set a flag that changes nothing and shows a "Paused" pill
    on a person who is never handed a case — a control that lies. Refused as 'not_reviewable'.
    """
    if admin is None:
        raise PauseError('not_found')
    if not getattr(admin, 'is_active', False):
        # A revoked account has no work coming either way; pausing it would imply it might.
        raise PauseError('not_active')
    if not may_pause(admin):
        raise PauseError('not_reviewable')

    want = bool(paused)
    if want == (admin.paused_at is not None):
        return admin                       # idempotent — keep the original stamp
    admin.paused_at = (now or timezone.now()) if want else None
    admin.save(update_fields=['paused_at'])
    return admin


# Unassigning must not orphan a case whose reviewer has already done the work. Once
# findings are submitted (status 'interviewed') or a decision is recorded (recommended and
# the post-award chain), a plain unassign is refused — the super must Reopen first (which
# walks the status back a step) so a completed verdict is never silently detached.
_UNASSIGN_BLOCKED_STATUSES = frozenset({
    'interviewed', 'recommended', 'awarded', 'active', 'maintenance', 'closed',
})

# WHEN A CASE MAY CHANGE HANDS AT ALL (owner, 2026-07-13). A reviewer is assigned to DO the
# review, so assignment only makes sense while there is a review to do:
#
#   shortlisted / rejected  —  not ready, or never will be. Nothing to review.
#   Completed               —  the case is waiting for a reviewer. ASSIGNABLE.
#   interviewing            —  a reviewer is working it; a super may hand it to someone else.
#   Awaiting QC onward      —  the review is OVER. The verdict is in; retargeting it would
#                              detach a completed piece of work from the person who did it.
#
# This gates EVERY change — assign, reassign AND unassign. Before this, only the FIRST assignment
# of an unassigned app was gated (on is_ready_for_assignment), and reassignment was explicitly
# allowed at any status — so all 31 awarded and 26 rejected students were silently retargetable
# from the list dropdown. `is_ready_for_assignment` still applies ON TOP for a first assignment,
# so this can only ever be stricter, never looser.
ASSIGNABLE_STATUSES = frozenset({'profile_complete', 'interviewing'})


def works_cases(admin, *, seated=False):
    """TD-613's ONE rule for working a case: in Reviewers and a review target. `holder_can_review` asks it
    past its activity test; the permission editor asks it of the set an edit would leave, ``seated`` (a
    suspension alone never reads as "cannot work it"), sprint LABELS review round 2."""
    return _in_reviewers(admin, seated=seated) and is_review_target(admin)


def holder_can_review(admin):
    """TD-613: can the person HOLDING a case still work it? Active (an archived row is never active,
    and `archived_at` is asked too), and a super, or in Reviewers and a review target. A PAUSED holder
    still can: pause stops NEW work, never the work already held (`_can_review`'s docstring)."""
    if admin is None or not getattr(admin, 'is_active', False) or getattr(admin, 'archived_at', None):
        return False
    if admin.is_super:
        return True
    return works_cases(admin)


def _holder_gone_for_good(admin):
    """TD-613 review F1 (owner approved 2026-11-15): has the holder left for good, not merely been
    suspended? Archived, or (read as a Restore would seat them) out of Reviewers or no longer a review
    target. A super is never gone short of an archive."""
    if getattr(admin, 'archived_at', None):
        return True
    if admin.is_super:
        return False
    return not (_in_reviewers(admin, seated=True) and is_review_target(admin))


def needs_new_holder(application):
    """TD-613 (derived, never stored): an OPEN case (R5: `staff_lifecycle.is_open_case`, a reopened
    decision included) whose holder can no longer work it (`holder_can_review`). R5 lets a holder leave
    Reviewers, be suspended or be archived while a FUNDED case they hold is closed; when that case is
    reopened or reverted it comes back open with nobody able to work it.

    ⚠ REVIEW F1 (owner approved 2026-11-15): a SUSPENDED holder (inactive, not archived) does not
    strand a case on their own. Outside ASSIGNABLE_STATUSES (Awaiting QC, a recorded verdict, a
    reopened decline) the answer is True only when the holder is GONE FOR GOOD
    (`_holder_gone_for_good`), or is suspended AND the case came back by a super's REOPEN
    (`decision_reopened_at`). Otherwise suspend → reassign → restore would let a lead move a finished
    case and the new holder overwrite its verdict. An award revert leaves no stored marker (it writes
    only `status` and `award_due_at`), so a suspended holder's reverted case is NOT stranded: it waits
    for a Restore or a super's reopen. Inside ASSIGNABLE_STATUSES nothing changes (R1's
    suspended-holders card already redistributes there).

    Such a case may then change hands at any open status (`is_assignable`). An unassign keeps the old
    window (`unassign_refusal`), so FROM AWAITING QC ON it can never be left with nobody; at Completed
    or interviewing it can still be unassigned, as before. A closed case (awarded / active not
    reopened, closed, withdrawn) never answers True."""
    from ..staff_lifecycle import is_open_case
    if application.assigned_to_id is None:
        return False
    if not is_open_case(application.status, application.decision_reopened_at):
        return False
    holder = application.assigned_to
    if holder_can_review(holder):
        return False
    if application.status in ASSIGNABLE_STATUSES:
        return True
    return _holder_gone_for_good(holder) or application.decision_reopened_at is not None


def is_assignable(application):
    """May this application's reviewer be changed at all right now? See ASSIGNABLE_STATUSES — or,
    TD-613, an open case whose holder can no longer work it (`needs_new_holder`), at any open status."""
    return application.status in ASSIGNABLE_STATUSES or needs_new_holder(application)


def unassign_refusal(application):
    """The code an UNASSIGN of this case is refused with, or None when it may be left with nobody —
    `_refuse_stage`'s unassign rule, and the `may_unassign` flag the detail and the list serve
    (TD-613 review F2), so neither picker greys out an unassign the server allows.

    Checked FIRST, ahead of the general stage gate: an unassign at 'interviewed' or beyond is also
    not-assignable, but 'findings_submitted' tells the super what to DO about it (reopen the
    decision), where 'not_assignable' would only tell them they can't. The more specific, more
    actionable refusal wins. TD-613: a case whose holder can no longer work it is assignable at any
    open status, but only to a NEW holder — an unassign keeps the old window (Completed /
    interviewing), so from Awaiting QC on such a case is never left with nobody."""
    if application.status in _UNASSIGN_BLOCKED_STATUSES:
        return 'findings_submitted'
    if application.status not in ASSIGNABLE_STATUSES:
        return 'not_assignable'
    return None


def may_unassign(application):
    """TD-613 review F2: does the server take "Unassigned" as the pick? Served as `may_unassign`, the
    ONE thing both pickers grey that option by. True when nobody holds the case (re-picking
    Unassigned is a no-op, never refused) or `unassign_refusal` has no code for it."""
    return application.assigned_to_id is None or unassign_refusal(application) is None


def _refuse_stage(application, current, reviewer, now):
    """The stage rules of `assign_reviewer`, in their order (moved out verbatim, #39 Sprint 4, when
    the row lock pushed the function past the 150-line standard). Raises `AssignmentError`."""
    unassigning = reviewer is None and current is not None
    refusal = unassign_refusal(application) if unassigning else None
    if refusal:
        raise AssignmentError(refusal)

    # A case may only change hands while there is a review to do (Completed / interviewing).
    # Gates assign, REASSIGN and unassign alike — a rejected or awarded student has no live
    # review, and retargeting one would detach finished work from the person who did it.
    if not is_assignable(application):
        raise AssignmentError('not_assignable')

    # Ready-gate applies only to the first assignment of an unassigned application.
    if current is None and reviewer is not None and not is_ready_for_assignment(application, now):
        raise AssignmentError('not_ready')


def _locked(reviewer, *, seat=False):
    """``reviewer`` (or its pk) re-read with its row locked (the editors' lock); a vanished row keeps the
    stale object (None for a pk). ⚠ NO KEY (#75 re-check 3): a reassign's deferred FK check takes KEY SHARE
    on the old holder at COMMIT, which FOR UPDATE blocked (a deadlock with an unassign); NO KEY UPDATE still
    conflicts with the editors' FOR UPDATE and other assigns. S6b ``seat``: the SAME query locks the open
    Reviewers row too and reads their roles (`test_s6b_assign_seat_lock` has the race and lock-order proof)."""
    from apps.courses.public import PartnerAdmin, staff_membership as sm
    qs = PartnerAdmin.objects.select_for_update(no_key=True).filter(pk=getattr(reviewer, 'pk', reviewer))
    row = seat and sm.annotate(qs.filter(role_memberships__role=sm.REVIEWER, role_memberships__left_at=None)).first()
    return row or qs.first() or (None if isinstance(reviewer, int) else reviewer)   # no open row: read alone


def _record_assignment(by_admin, application, current, reviewer):
    """Common profile S3: every (re)assignment is an `assigned` row on ``by_admin``'s own activity
    list, an unassignment an `unassigned` one. `assign_reviewer` is the ONE door, so it is written
    here and nowhere else — inside the target's row lock when there is one. Best-effort."""
    from .. import staff_activity
    staff_activity.record(
        by_admin, staff_activity.UNASSIGNED if reviewer is None else staff_activity.ASSIGNED,
        application, meta=lambda: {'from_admin': current, 'to_admin': reviewer})


def assign_reviewer(application, *, reviewer, by_admin, now=None):
    """F7: (re)assign an application to a reviewer, audited. The caller must already
    have checked the actor is a super-admin. Rules:
      - a non-null target must be an active reviewer/super (else AssignmentError
        'not_reviewer');
      - the FIRST assignment of an unassigned app is gated on is_ready_for_assignment
        (else 'not_ready'); a reassignment/unassignment of an already-assigned app is
        allowed any time (a super may redistribute work mid-flight);
      - UNASSIGN (reviewer=None) of a case still in interview is refused once findings are
        in (status in _UNASSIGN_BLOCKED_STATUSES → 'findings_submitted'); otherwise it tears
        down the interview (releases any booking/proposed slots + notifies) and walks status
        'interviewing' → 'profile_complete', preserving the invariant "interviewing ⇒
        assigned_to set" and returning the case to the assignable pool;
      - every change writes an AssignmentEvent (from -> to, by whom) and stamps
        assigned_at (null on unassign). A no-op (target unchanged) writes nothing.
    Returns the application.

    ⚠ THE CASE ITSELF (#75 review): a reject before interview that commits while this runs must win.
    An UNASSIGN re-reads the case under its row lock before any rule. An ASSIGN costs no extra query
    (the assign query budget): its one UPDATE is written only if the row still holds the status and
    the holder the rules judged (`_write_if_unmoved`); if not, the attempt rolls back and runs once
    more on the locked row, so the refusal names what is true now. Lock order: reviewer, then case;
    an unassign locks the outgoing holder first, and if the locked case names another holder (a
    stale page) it runs once more with that one locked first. Its teardown's Google and email calls
    run after commit (`after_commit`). A case that has gone is refused as `not_assignable`.
    """
    now = now or timezone.now()
    try:
        return _assign_once(application, reviewer, by_admin, now, relock=reviewer is None)
    except _Moved:
        return _assign_once(application, reviewer, by_admin, now, relock=True, last=True)


class _Moved(Exception):
    """The case row changed after it was read: `assign_reviewer` judges it again, locked."""


def _write_if_unmoved(application, current, fields):
    """The assign's one UPDATE, written only while the row still holds the status and the holder the
    rules judged. Returns the rows written: 0 means it moved. On PostgreSQL a concurrent reject's row
    lock makes this wait, then re-test the WHERE on the committed row."""
    from ..models import ScholarshipApplication
    return (ScholarshipApplication.objects
            .filter(pk=application.pk, status=application.status,
                    assigned_to_id=current.id if current else None)
            .update(**{f: getattr(application, f) for f in fields}))


def _assign_once(application, reviewer, by_admin, now, *, relock, last=False):
    """`assign_reviewer`'s body: one attempt, in one transaction. ``relock`` re-reads the case under
    its row lock first (the unassign, and the second try of an attempt whose row moved)."""
    from ..models import AssignmentEvent
    from ..staff_lifecycle import has_signed_in

    # ⚠ THE TARGET IS RE-READ UNDER ITS ROW LOCK (#39 Sprint 4, the TD-382 class). The editor's
    # permissions PATCH locks the same row to count the person's open cases before it removes
    # `review`; with both holding it, an assignment racing that removal is serialised — whichever
    # commits second sees the first, so a case can never land on somebody who just lost the power
    # to open it. #75 review: then the CASE, when ``relock`` asks (see `assign_reviewer`).
    from ..status_lock import relock_application
    with transaction.atomic():
        held, holder = application.assigned_to_id, None
        if reviewer is not None:
            reviewer = _locked(reviewer, seat=True)
        elif held is not None:
            # #75 re-check: an UNASSIGN locks the outgoing holder first, the assign's order (reviewer,
            # then case), so it never holds the case while a stale assign of that holder waits on it.
            holder = _locked(held)
        if relock and relock_application(application) is None:
            raise AssignmentError('not_assignable')    # the case is gone: never judge a stale copy
        if reviewer is None and application.assigned_to_id is not None:
            if application.assigned_to_id != held and not last:
                raise _Moved   # a stale page named another holder: once more, the real one locked first
            if application.assigned_to_id == held and holder is not None:
                application.assigned_to = holder    # the locked row, never the stale copy
        if reviewer is not None:
            # #39 S4 review fix 7: the caller-aware rule, re-asked on the LOCKED row — only someone
            # in Reviewers (an org admin: of their own organisation), and that row may have changed
            # since the endpoint asked. T1-d: re-picking the CURRENT holder is the no-op below, never
            # a refusal, so a case an admin held before T1 keeps its holder.
            holder = reviewer.pk == application.assigned_to_id
            if by_admin is not None and not holder and reviewer.pk == by_admin.pk:
                raise AssignmentError('self_assign')   # M3b E3: nobody gives a case to themselves
            if by_admin is not None and not holder and not may_hand_to(by_admin, reviewer):
                raise AssignmentError('not_reviewer')
            # Sprint LABELS review round (item 6): a NEW holder is of the CASE's organisation, the fence
            # the picker draws for an org admin. A super's `may_hand_to` asks no organisation, and
            # anyone else could never open a case of another (`_org_allows`): the case would be stranded.
            if not holder and reviewer.owning_organisation_id != application.owning_organisation_id:
                raise AssignmentError('wrong_organisation')   # TD-634: said, not `not_reviewer`
        if reviewer is not None and not _can_review(reviewer):
            # ⚠ SAY WHICH REFUSAL. `_can_review` folds three different facts into one False, and
            # telling an org_admin that a paused volunteer "is not a reviewer" is simply untrue — she
            # is one, she has stepped back. Found by walking pause end-to-end on production
            # (2026-08-03); the dropdown disables a paused option, so this is reached from a page that
            # loaded BEFORE somebody was paused, which is precisely when a wrong reason misleads most.
            # Revoked is checked first: a revoked account is a bigger fact than a pause on top of it.
            code = ('not_reviewer' if not getattr(reviewer, 'is_active', False)
                    else 'reviewer_paused' if getattr(reviewer, 'paused_at', None) is not None
                    else 'not_reviewer' if has_signed_in(reviewer) else None)   # S6b A2: see below
            if code:
                raise AssignmentError(code)
        # M2d A1 (owner 2026-11-13): a NEW case only goes to somebody who has signed in — asked after
        # revoked and paused (the bigger facts), before the keys (S6b A2: an invitee holds none) and the
        # gift. Re-picking the current holder is still the no-op below (T1-d), never refused by either.
        if reviewer is not None and reviewer.pk != application.assigned_to_id and not has_signed_in(reviewer):
            raise AssignmentError('not_signed_in')

        current = application.assigned_to
        if (current.id if current else None) == (reviewer.id if reviewer else None):
            return application  # no-op

        unassigning = reviewer is None and current is not None
        _refuse_stage(application, current, reviewer, now)
        if reviewer is not None and not gift_allows(reviewer, application):
            raise AssignmentError('gift_mismatch')     # owner 2026-11-06 — see `reviewer_gifts`

        AssignmentEvent.objects.create(
            application=application, from_admin=current, to_admin=reviewer,
            by_email=getattr(by_admin, 'email', '') or '',
            # A2.3: a real assignment queues its two emails (assign_notify); an unassign sends none.
            notify_state='pending' if reviewer is not None else '',
        )
        status_reverted = False
        if unassigning:
            # Release the outgoing reviewer's interview artefacts BEFORE we clear assigned_to
            # (the teardown notifies that reviewer). Best-effort — never block the unassignment.
            from .. import scheduling
            try:
                with transaction.atomic():   # a savepoint: a failure here never spoils the unassign
                    scheduling.release_for_unassign(application, now=now)
            except Exception:
                logger.exception('release_for_unassign failed for application %s', application.id)
            if application.status == 'interviewing':
                application.status = 'profile_complete'
                status_reverted = True
        application.assigned_to = reviewer
        application.assigned_at = now if reviewer is not None else None
        # Reset the verdict-SLA nudge stamps (TD-131) so the new reviewer's clock starts clean —
        # otherwise a prior owner's stamps would suppress nudges for the new assignee.
        application.review_nudged_soon_at = None
        application.review_nudged_overdue_at = None
        application.review_escalated_at = None
        _fields = ['assigned_to', 'assigned_at',
                   'review_nudged_soon_at', 'review_nudged_overdue_at', 'review_escalated_at']
        if status_reverted:
            _fields.append('status')
        if relock:
            application.save(update_fields=_fields)
        elif not _write_if_unmoved(application, current, _fields):
            raise _Moved   # rolls back the event above; `assign_reviewer` tries once more, locked
        _record_assignment(by_admin, application, current, reviewer)

    # A2.3 / TD-519: the reviewer's and the student's assignment emails are NOT sent here any more.
    # The AssignmentEvent above was written queued (notify_state 'pending'), and the assign-emails
    # cron sends both after the request, with the same gates and content (`assign_notify`).

    # Check-2 → Reviewer handoff: auto-draft the sponsor profile so the reviewer lands on
    # a ready profile to orient from (the owner's design). Fires only on the FIRST
    # assignment, reuses the STEP-3 generator (idempotent; omits unresolved claims), and is
    # gated behind the SAME CHECK2_AUTO_GENERATE flag as the sweep — so it stays dark (no
    # billable Gemini calls) until deliberately switched on, and never re-drafts an existing
    # profile. Best-effort: a generation failure or AI outage must never block the handoff.
    # A2.3b / TD-586: the draft is QUEUED here, not written: the finalise-profiles cron calls the
    # same generator after the request (`assign_draft`), so the assign replies without Gemini.
    if reviewer is not None and current is None:
        from .. import assign_draft
        try:
            assign_draft.queue_first_draft(application)
        except Exception:
            logger.exception('queue_first_draft failed for application %s', application.id)
    return application


def switch_income_route(application, *, route, earner='', members=None, by='student'):
    """Student self-serve income route switch (post-submit, Action Centre). Writes
    ``income_route`` + the route's identifying fields, audits the change to the
    structured log, and recomputes the resolution queue so the new route's missing-doc
    tickets appear and the old route's gap auto-resolves.

    Deliberately does NOT touch submission status or call ``revert_if_profile_incomplete``:
    a submitted student is NEVER re-blocked (consent-gate-v2) — the new route's missing
    documents become Check-2 Action-Centre tickets, not a submission block. (Routing the
    switch through the broad details PATCH would revert profile_complete → shortlisted the
    moment the salary route's new docs are unmet — the trap this endpoint avoids.)

      route='str'    → income_earner set, income_working_members cleared (a stamped row keeps it).
      route='salary' → income_working_members set, income_earner cleared.
    """
    members = list(members or [])
    from_route = (getattr(application, 'income_route', '') or '').strip()
    if route == 'str':
        application.income_route = 'str'
        application.income_earner = earner or ''
    elif route == 'salary':
        application.income_route, application.income_earner = 'salary', ''
    else:
        raise ValueError(f'switch_income_route: bad route {route!r}')
    from ..family_earners import switch_members   # family list P2: worked-out or stamped keeps it
    application.income_working_members = switch_members(application, route, members)
    application.save(update_fields=['income_route', 'income_earner', 'income_working_members'])
    # Audit (owner's call: audit-log only, no officer pre-interview flag). Cloud Logging
    # is the durable trail; no in-app surface + no migration. The STORED list is logged.
    logger.info('income_route_switch app=%s from=%s to=%s earner=%s members=%s by=%s',
                application.id, from_route or '(none)', route, earner or '-',
                application.income_working_members or '-', by)
    from ..resolution import sync_resolution_items
    sync_resolution_items(application)
    return application


def reconcile_income_route(application, *, by='auto'):
    """Silently align ``income_route`` with whichever evidence ACTUALLY cleared the income gate,
    called at consent (income is established by then, or consent would have been blocked). Fixes
    the route-vs-evidence mismatch at the source so the officer's verdict reads the correct route
    — a student who declared STR but documented salary (or vice versa) is relabelled here instead
    of surfacing a red route-mismatch downstream.

      STR route  + no valid STR + a complete salary cluster → switch to 'salary'.
      salary route + no complete salary cluster + a valid STR → switch to 'str'.
      both hold, or the declared route already matches the evidence → no change.

    Reuses ``switch_income_route`` (which audit-logs and recomputes the resolution queue without
    ever re-blocking a submission). Idempotent + no-op-safe. Returns the resulting route."""
    from ..income_engine import (household_str_status, salary_income_satisfied,
                                 effective_working_members, member_cluster_complete,
                                 cluster_income_matched)
    route = (getattr(application, 'income_route', '') or '').strip()
    str_grade, str_member = household_str_status(application)
    str_ok = str_grade is not None
    # TD-402: the gate's reading — a cluster carried only by an STR no card matched cleared nothing.
    salary_ok = salary_income_satisfied(application, str_must_match=True)
    if route == 'str' and not str_ok and salary_ok:
        members = [m for m in effective_working_members(application, any_route=True)
                   if member_cluster_complete(application, m) and cluster_income_matched(application, m)]
        switch_income_route(application, route='salary', members=members, by=by)
        return 'salary'
    if route == 'salary' and not salary_ok and str_ok:
        switch_income_route(application, route='str', earner=str_member or '', by=by)
        return 'str'
    return route
