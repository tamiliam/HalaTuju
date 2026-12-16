"""The upload read's after-lock and re-read judging, moved out of ``upload_read`` (audit fix 2.1, code standards).

Moves only, no behaviour change. What the hourly sweep judges after a re-read (``judge_reread_copy``), the after-lock
checks it asks first (``held_in_an_empty_place``, ``held_with_a_keeper``), the late IC held after the lock
(``_judge_late_ic_after_lock``) and the replace-all set a stamped paper is judged against
(``_against_the_persons_copies``). ``upload_read`` re-exports all six, so callers and tests import them from there.

The names this module uses from ``upload_read`` (``judge``, ``_slot_now``, ...) are imported inside the functions:
``upload_read`` imports this module, and a test that patches ``apps.scholarship.upload_read.judge`` still reaches the
code here. The logger keeps the ``upload_read`` name, so the audit lines read as before.
"""
import logging

from . import refile_lock
from .models import ApplicantDocument

logger = logging.getLogger('apps.scholarship.upload_read')


def _against_the_persons_copies(doc, stale_ids):
    """``(stale_ids, existing_live, newer)`` for a STAGED paper the after-lock stamp judged (design A, replace-all).
    The set it replaces when live: every live copy of its person and type under any request code
    (``refile_lock.live_copies``), plus the upload door's own copies of the same type. Never a copy of another type:
    an EPF the read moved from the payslip slot leaves that person's payslips alone. ``existing_live`` is the newest
    of them, and the row points at it, as a staged upload points at the copy it was judged against.
    ``newer``: one of them was uploaded after this paper, so it stays and this one does not go live
    (``refile_lock.newer_live``)."""
    copies = {c.id: c for c in ApplicantDocument.objects.filter(
        id__in=stale_ids, doc_type=doc.doc_type, superseded_at__isnull=True).exclude(id=doc.id)}
    copies.update((c.id, c) for c in refile_lock.live_copies(doc))
    existing_live = max(copies.values(), key=refile_lock.upload_order, default=None)
    keeper_id = existing_live.id if existing_live is not None else None
    stale_ids = list(copies)
    if doc.superseded_by_id != keeper_id:
        doc.superseded_by = existing_live
        doc.read_plan = {**(doc.read_plan or {}), 'stale_ids': stale_ids, 'existing_live': keeper_id}
        doc.save(update_fields=['superseded_by', 'read_plan'])
    return stale_ids, existing_live, refile_lock.newer_live(doc, copies.values())


def judge_reread_copy(doc):
    """A2.8a (TD-393): the hourly sweep re-read a staged copy our outage kept out
    (``services.read_retry``); judge it now exactly as the upload would have, against its slot as it
    is now: promote it if it is at least as good as the live copy, else it stays kept out. Returns
    the upload's response body (unused by the sweep), or None when it is skipped.
    A2.8a review: the slot is re-checked on a FRESH row first. A newer upload decided while the sweep
    was reading, or the older live copy no longer holding the slot, means the copy is not kept out by
    our outage any more: it is left as it is, so it can never push a newer decision out. A copy the
    re-read reslotted (salary_slip → epf) is asked of BOTH slots: its new one and its keeper's.
    Audit fix 1.1b: an IC (``read_retry._kept_out_busy_ics``) takes the slot or changes nothing (``_judge_late_ic``).
    Audit fix 2.1a (D2b): a late IC with a keeper on a locked case goes through the after-lock late-IC path
    (``_judge_late_ic_after_lock``); a held IC counts a try only when newly judged another person's (lead ruling S3)."""
    from .upload_read import _judge_late_ic, _newer_upload_decided_in_either_slot, _slot_now, judge
    doc = ApplicantDocument.objects.select_related('application', 'superseded_by').filter(pk=doc.pk).first()
    if doc is None:                                   # removed since the sweep picked it
        return None
    if held_in_an_empty_place(doc):
        logger.info('AUDIT after_lock_rejudged doc=%s app=%s', doc.id, doc.application_id)
        return judge(doc.application, doc, staged=True, stale_ids=list((doc.read_plan or {}).get('stale_ids') or []),
                     existing_live=None, after_lock_only=True)
    if held_with_a_keeper(doc):
        logger.info('AUDIT after_lock_rejudged doc=%s app=%s keeper=%s', doc.id, doc.application_id,
                    doc.superseded_by_id)
        if doc.doc_type in ('ic', 'parent_ic'):
            return _judge_late_ic_after_lock(doc)
        stale_ids, existing_live = _slot_now(doc, (doc.read_plan or {}).get('stale_ids') or [])
        return judge(doc.application, doc, staged=True, stale_ids=stale_ids, existing_live=existing_live,
                     after_lock_only=True)
    keeper = doc.superseded_by
    if (doc.superseded_at is None or keeper is None or keeper.id > doc.id or keeper.superseded_at is not None
            or _newer_upload_decided_in_either_slot(doc, keeper)):
        logger.info('AUDIT upload_rejudge_skipped doc=%s app=%s', doc.id, doc.application_id)
        return None
    if doc.doc_type in ('ic', 'parent_ic'):
        return _judge_late_ic(doc)
    plan = doc.read_plan or {}
    stale_ids, existing_live = _slot_now(doc, plan.get('stale_ids') or [])
    logger.info('AUDIT upload_rejudged doc=%s app=%s', doc.id, doc.application_id)
    return judge(doc.application, doc, staged=True, stale_ids=stale_ids, existing_live=existing_live)


def held_in_an_empty_place(doc):
    """Audit fix 2.1a, step 3 (D2a): a staged paper the after-lock stamp held with NO copy to keep its place
    (``superseded_by`` None: its person had no live paper of that type), which the hourly sweep may read again and
    judge (``services.read_retry._held_after_lock``). The kept-out selectors (``upload_read.kept_out_by_outage``) need
    a live keeper, so without this such a paper held on our outage would never be read again. All of: a stamp is on
    the row, its type is one the rule judges (``refile_lock._FIT``), the read is not still queued, the case is locked
    NOW and QC has not decided it, and no newer upload of that person and type, nor of the slot it was sent for
    (``refile_lock.sent_types``), was decided. ``judge`` then stamps it afresh and decides by the after-lock rule
    (replace-all against any copy that went live since). A paper held WITH a keeper is ``held_with_a_keeper``. The
    lock is asked last."""
    return doc.superseded_by_id is None and _held_for_the_sweep(doc)


def held_with_a_keeper(doc):
    """Audit fix 2.1a, step 3 (D2b): the same checks (``_held_for_the_sweep``) for a staged paper held after the lock
    that WAS judged against a live copy (``superseded_by`` set), read again by the sweep. After the re-read its stamp's
    read time is stale, so without this it would be judged by the base rules: a stranger's card read late would take
    the place of the person's own. Also asked of its keeper's type (a copy the re-read moved to another slot)."""
    keeper = doc.superseded_by
    return keeper is not None and _held_for_the_sweep(doc, keeper.doc_type)


def _held_for_the_sweep(doc, *also):
    """The checks ``held_in_an_empty_place`` and ``held_with_a_keeper`` share: replaced, staged, carrying an after-lock
    stamp (stale or not), of a type the rule judges, its read not queued, QC not decided, no newer decided upload of its
    types (``refile_lock.sent_types``, and ``also``), and the case locked NOW. The lock is asked last."""
    from .family import DECIDED_STATUSES
    from .upload_read import PENDING, _newer_upload_decided
    plan = doc.read_plan if isinstance(doc.read_plan, dict) else {}
    return (doc.superseded_at is not None and bool(plan.get('staged'))
            and isinstance(plan.get(refile_lock.AFTER_LOCK), dict) and doc.doc_type in refile_lock._FIT
            and doc.read_state != PENDING and doc.application.status not in DECIDED_STATUSES
            and not any(_newer_upload_decided(doc, t) for t in {*refile_lock.sent_types(doc), *also})
            and refile_lock.closed(doc))


def _judge_late_ic_after_lock(doc):
    """Audit fix 2.1a, step 3 (D2b): a card held after the lock with a keeper, which our side could not open, has now
    been read (``held_with_a_keeper``). Judged by the after-lock rule, in this order: stamped afresh on the new read;
    when it fits, judged against every live copy of its person (replace-all) and promoted inside the case lock. When it
    goes live: the name is aligned (own IC), the route follows the papers and the questions that waited are answered.
    When it is held, the live card stays and nothing is closed. Lead ruling S3 (review round 1): a card now judged
    another person's ('mismatch', when its stamp before said otherwise) counts one try at its ask, as ``judge`` counts
    one read at once, and may hand the ask to an officer; once only, ever: the card is marked when its try is counted
    (``refile_lock.count_try_once``, here or in ``judge``), so a later judging counts none, also after a staff Re-run
    stamped it 'pending' again (review round 2, F3). Still unread, or her own card kept out, counts none; a staff
    Re-run never comes here. A case unlocked since the check changes nothing. Returns None, as ``_judge_late_ic``
    does."""
    from django.conf import settings
    from . import promotion, slot_writes
    from .ic_busy_questions import after_busy_read
    from .income_route_follow import follow_documents
    from .upload_read import _align_name_after_promotion, _slot_now, _usable
    from .views import _count_once_with, _flag_needs_officer_eye, _note_unresolved_attempts, _stage_attempts_exhausted
    app = doc.application
    plan = doc.read_plan if isinstance(doc.read_plan, dict) else {}
    answer = refile_lock.stamp(doc)
    live, stale_ids, existing_live, newer = bool(answer and answer[0]), [], None, False
    if live:
        stale_ids, existing_live, newer = _against_the_persons_copies(
            doc, _slot_now(doc, (doc.read_plan or {}).get('stale_ids') or [])[0])
    if (not live or newer or not promotion.should_promote(doc, existing_live, usable=_usable(doc))
            or not slot_writes.promote_into_slot(app, doc, stale_ids, replace_all=True)):
        logger.info('AUDIT late_ic_held_after_lock doc=%s app=%s answer=%s', doc.id, app.id, answer)
        # Only another person's card counts here. Lead ruling (2.1 review round 2, F4): with a keeper (a good card on
        # file) an unreadable late copy counts no try; in an empty place it counts one, as an upload does (``judge``).
        # TD-1175: the mark, the hand-over check and the note are kept together or not at all (``_count_once_with``).
        if answer is not None and answer[1] == 'mismatch':
            def count_and_note():
                if _stage_attempts_exhausted(app, doc, settings):
                    _flag_needs_officer_eye(app, doc)
                return _note_unresolved_attempts(app, doc, list(plan.get('stale_ids') or []), True)
            _count_once_with(doc, count_and_note)
        return None
    logger.info('AUDIT late_ic_promoted_after_lock doc=%s app=%s', doc.id, app.id)
    doc.refresh_from_db()
    if doc.doc_type == 'ic':
        _align_name_after_promotion(doc)
    follow_documents(app, doc.doc_type)
    after_busy_read(doc.pk)
    return None
