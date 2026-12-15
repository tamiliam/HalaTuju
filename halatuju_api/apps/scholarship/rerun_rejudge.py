"""The officer's Re-run on a REPLACED copy: which copy is live is judged again (owner 2026-11-24, #945).

Moved as it was from ``upload_read.py`` (2026-12-14, moves only: that file had passed the 600-line limit). The rules
it judges by stay there, shared with the upload: ``_usable``, ``_slot_now``, ``_tag_guard_member`` and the newer-upload
checks. ``upload_read`` never imports this module. Pinned in ``tests/test_rerun_rejudge.py``.
"""
import logging

from .models import ApplicantDocument
from .upload_read import (PENDING, _align_name_after_promotion, _newer_upload_decided,
                          _newer_upload_decided_in_either_slot, _slot_now, _tag_guard_member, _usable)

logger = logging.getLogger('apps.scholarship.upload_read')      # the name its AUDIT lines have always had


def _str_names_a_stranger(doc):
    """Defect-4 guard of the Re-run only: an STR whose recipient the match verdict calls a person-red
    clash (``resolution_doc_match._str``'s person clause, without its currency half). Only an STR
    needs it: a rejected STR is 'news' (``doc_quality`` None), which ``should_promote`` promotes
    BEFORE the usable and TD-409 checks; every other type's mismatch is already refused as not usable."""
    if doc.doc_type != 'str':
        return False
    from . import income_engine
    from .doc_red_keys import person_red
    from .income_str_ownership import str_check_names_a_stranger
    chk = income_engine.student_str_check(doc) or {}
    matched = 'match' in (chk.get('name_status'), chk.get('nric_status'))
    return person_red('str', chk) and (matched or str_check_names_a_stranger(chk, doc.application))


# The types the upload may move to ANOTHER slot by their content (``views._reslot_income_doc``:
# salary_slip → epf, one way only). A Re-run reads without the OCR text that step asks, so it skips them.
_RESLOT_FROM_TYPES = ('salary_slip',)


def _after_the_lock(doc):
    """Audit fix 2.1a, step 3: ``(row, promoted)`` for a REPLACED copy after the interview lock whose type the
    after-lock rule judges (``refile_lock.fit``). None for any other type: the base rules decide, as before.

    The fresh read is judged by the upload's own after-lock rule and stored (``refile_lock.stamp``), so the stamp
    always belongs to the latest read. A copy that fits (``live``) replaces every live copy of its person and type,
    as an upload's does (``upload_read._against_the_persons_copies``, ``promote_into_slot(replace_all=True)``), also
    in an EMPTY slot and for a payslip: the Re-run never moves a paper to another slot or person after the lock, so
    the two base refusals for those (the empty slot, ``_RESLOT_FROM_TYPES``) do not apply. A support letter and an
    offer letter are judged here too, as an upload after the lock stages and judges both (Opus review M1: a Re-run
    that stamps one live must not leave it held, since the hourly sweep re-judges only 'pending' stamps); an offer
    letter that goes live fills the pathway (``rejudge_after_rerun``). Still left alone: a copy the rule holds, a read
    still queued, a sample or HEIC copy, a blank-tagged STR the tag guard would fill (a Re-run never re-tags), an STR
    naming a stranger, a NEWER upload already decided, and a newer live copy of that person.
    Never called on a decided case (``family.DECIDED_STATUSES``): the base rules leave it alone and write no stamp."""
    from . import promotion, refile_lock, slot_writes
    from .genuineness.sample_stamp import is_sample_flagged
    from .imaging import is_heic
    from .upload_read import _against_the_persons_copies
    answer = refile_lock.stamp(doc)
    if answer is None:
        return None
    app, keeper = doc.application, doc.superseded_by
    if (not answer[0] or doc.read_state == PENDING
            or (doc.read_plan or {}).get('was_sample') or is_sample_flagged(doc) or is_heic(doc)
            or (_tag_guard_member(app, doc) and refile_lock.may_take_member(doc)) or _str_names_a_stranger(doc)
            or (_newer_upload_decided_in_either_slot(doc, keeper) if keeper else _newer_upload_decided(doc))):
        return doc, False
    stale_ids, live, newer = _against_the_persons_copies(doc, _slot_now(doc, [])[0])
    promoted = (not newer and promotion.should_promote(doc, live, usable=_usable(doc))
                and slot_writes.promote_into_slot(app, doc, stale_ids, replace_all=True))
    if promoted:
        doc.refresh_from_db()
    return doc, promoted


def _settle_after_the_lock(row):
    """Audit fix 2.1a, step 3: a copy the Re-run let go live after the lock answers the asks it was sent for,
    by the upload's own settle rule (``resolution.resolve_doc_items_for_upload``: only a live paper that fits
    settles). Before the lock, and for a type the rule does not judge, a Re-run closes no request, as before."""
    from . import refile_lock
    if row.superseded_at is None and refile_lock.stamped(row) is not None:
        from .resolution import resolve_doc_items_for_upload
        resolve_doc_items_for_upload(row.application, row)


def _rerun_rejudge_in_slot(pk):
    """``(row, promoted)``: the decision and the swap, on a FRESH row, inside the caller's atomic block.
    After the interview lock a type the after-lock rule judges is decided there (``_after_the_lock``)."""
    from . import promotion, refile_lock, slot_writes
    from .family import DECIDED_STATUSES
    from .genuineness.sample_stamp import is_sample_flagged
    from .imaging import is_heic
    from .views.document_rules import _BYPASS_JUDGE_TYPES
    doc = ApplicantDocument.objects.select_related('application', 'superseded_by').get(pk=pk)
    if doc.superseded_at is None:
        return doc, False
    # A decided case stays with the base rules, which leave it alone: no stamp is written there.
    if doc.application.status not in DECIDED_STATUSES and refile_lock.closed(doc):
        after_lock = _after_the_lock(doc)
        if after_lock is not None:
            return after_lock
    app, keeper = doc.application, doc.superseded_by
    # The EXACT slot only (application, doc type, member, request code): the stored read_plan
    # stale_ids are the upload's and may name another member's, request's or form's copy.
    stale_ids, live = _slot_now(doc, [])
    promoted = not (
        (doc.read_plan or {}).get('was_sample') or is_sample_flagged(doc) or is_heic(doc)  # not repeated
        or app.status in DECIDED_STATUSES or doc.read_state == PENDING
        or doc.doc_type in _BYPASS_JUDGE_TYPES or doc.doc_type in ('offer_letter', *_RESLOT_FROM_TYPES)
        or live is None or live.id > doc.id
        or (_newer_upload_decided_in_either_slot(doc, keeper) if keeper else _newer_upload_decided(doc))
        or _tag_guard_member(app, doc) or _str_names_a_stranger(doc)
        or not promotion.should_promote(doc, live, usable=_usable(doc))
        or not slot_writes.promote_into_slot(app, doc, stale_ids))
    if promoted:
        doc.refresh_from_db()
    return doc, promoted


def rejudge_after_rerun(doc):
    """Owner 2026-11-24 (#945): an officer's Re-run on a REPLACED copy judges again which copy is live.
    Called by ``AdminRunVisionView`` only, after ``reextract.reextract_document`` succeeded (the bulk
    command and the hourly sweep share that read and are unchanged). Returns True when it promoted.

    The upload's own rule: ``_usable`` and ``promotion.should_promote`` against the live copy of the
    copy's OWN exact slot as it is NOW (``_slot_now(doc, [])``; the stored ``read_plan`` stale ids are
    ignored), then ``slot_writes.promote_into_slot`` with that slot's ids only (one transaction; a
    clash keeps the live copy). Left alone: a live copy; a decided case (``family.DECIDED_STATUSES``,
    open owner question); a read still queued; a type the upload never judges (``_BYPASS_JUDGE_TYPES``);
    an offer letter (the read already ran the pathway autofill against the old live letter); a salary
    slip (``_RESLOT_FROM_TYPES``: the upload may re-file it as an EPF by OCR text a Re-run lacks); a slot
    with no live copy; a NEWER upload already decided, or a newer live copy; a copy the upload's tag guard
    would file under ANOTHER member (``_tag_guard_member``: the upload judges it in that member's slot,
    not this one, and a Re-run never re-tags); an STR the match verdict says names a stranger
    (``_str_names_a_stranger``: stricter than the upload, never looser); a copy the upload's sample check
    marked, now or at ANY earlier Re-run (``read_plan['was_sample']``, kept by the view: a fresh read
    drops the mark), and a copy still in HEIC (the upload's sample check and HEIC fix are read steps a Re-run never runs).
    Only the slot write and the IC name alignment an upload promotion does: no request closing, no
    attempt notes, no circuit-breaker, no dedupe and no ticket sync. Never raises: a failure is one
    ``AUDIT rerun_rejudge_failed`` line and the slot as it was. Exactly one AUDIT line per call.

    Audit fix 2.1a, step 3: after the interview lock a type the after-lock rule judges (``refile_lock.fit``) is
    judged by that rule instead (``_after_the_lock``): an empty slot and a payslip are judged too, and a copy that
    goes live settles its asks in the same transaction (``_settle_after_the_lock``). A support letter and an offer
    letter are judged there too (Opus review M1), and an offer letter that goes live fills the pathway from it
    (``services.autofill_pathway_from_offer``, as ``upload_read.judge`` does; the read ran it against the old live
    letter). A staff Re-run still counts no try. Before the lock nothing changes."""
    from django.db import transaction
    pk, app_id = doc.pk, doc.application_id
    try:
        with transaction.atomic():
            row, promoted = _rerun_rejudge_in_slot(pk)
            if promoted:
                _settle_after_the_lock(row)
    except Exception:      # a paid, successful Re-run must never become a 500 over the re-judge
        logger.exception('AUDIT rerun_rejudge_failed doc=%s app=%s', pk, app_id)
        return False
    if not promoted:
        logger.info('AUDIT rerun_rejudge_skipped doc=%s app=%s', pk, app_id)
        return False
    logger.info('AUDIT rerun_rejudge_promoted doc=%s app=%s', pk, app_id)
    from .income_route_follow import follow_documents   # the promoted copy may move the route (#88)
    follow_documents(row.application, row.doc_type)
    if row.doc_type == 'ic':
        _align_name_after_promotion(row)
    if row.doc_type == 'offer_letter':                  # only after the lock: before it an offer letter is skipped
        try:
            from .services import autofill_pathway_from_offer
            autofill_pathway_from_offer(row.application)
        except Exception as exc:    # TD-1097: a fixed sentence and ids only, the class of the error, no trace
            logger.warning('autofill_pathway_from_offer failed for app %s: %s', app_id, type(exc).__name__)
    return True
