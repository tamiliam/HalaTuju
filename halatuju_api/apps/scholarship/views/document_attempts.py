"""The re-ask circuit-breaker: stamp a failed attempt on the open doc-request items."""
import logging

from django.db import transaction

from .. import refile_lock
from ..models import ApplicantDocument
from ..read_errors import ic_busy_read_owed, is_ai_service_error
from ..refile_lock import asks_tried, closed, sent_types, stamped


def _our_side_failed(doc):
    """The read failed on our side, so this upload is not the student's failed try. After the lock that includes
    a paper the stamp holds as 'pending' (``refile_lock.fit``: not read on our side, or QC has decided)."""
    return (is_ai_service_error((doc.vision_fields or {}).get('error')) or ic_busy_read_owed(doc)
            or (stamped(doc) or {}).get('verdict') == 'pending')


def _note_unresolved_attempts(app, doc, stale_ids, kept_previous):
    """Human-aware re-ask (#83, owner 2026-07-08). After an upload has had its chance to resolve
    things (sync + resolve_doc_items_for_upload ran), any doc-request for THIS doc type that is
    STILL OPEN means the upload didn't do the job — the student re-sent the same file, or a
    different-but-still-wrong one. Stamp the attempt onto the open items' params so the Action
    Centre acknowledges it like a human would, instead of repeating the original ask verbatim:
      attempts            — how many uploads have failed to clear this request
      attempt_same_file   — the latest one was byte-identical-looking (same name + size) to a copy
                            already superseded in this slot
      attempt_rejected    — the STR keep-better guard kept the previous proof live
    Best-effort; never blocks the upload response. A read OUR side still owes is no attempt, and after the
    interview lock a paper is no attempt at another member's ask (``refile_lock.asks_tried``).
    Returns False only when the note failed (logged), else True (``_count_once_with`` undoes the card's mark then)."""
    try:
        if _our_side_failed(doc):   # inside the guard: its lock check reads the database (TD-1150)
            return True
        same_file = bool(
            stale_ids and (doc.original_filename or '')
            and ApplicantDocument.objects.filter(
                id__in=stale_ids, original_filename=doc.original_filename,
                size=doc.size or 0).exists())
        # The circuit-breaker's own set. After the interview lock also the reviewer's asks (officer_N) that are not
        # yet with an officer (``_officer_asks``). Before the lock nothing changes (audit fix 2.1a, lead ruling a).
        items = {i.pk: i for i in _asks_for(app, doc)}
        items.update((i.pk, i) for i in _officer_asks(app, doc))
        for item in asks_tried(doc, items.values()):
            p = dict(item.params or {})
            p['attempts'] = int(p.get('attempts') or 0) + 1
            p['attempt_same_file'] = same_file
            p['attempt_rejected'] = bool(kept_previous)
            item.params = p
            item.save(update_fields=['params'])
    except Exception:  # noqa: BLE001 — a stamping failure must never break the upload
        logging.getLogger(__name__).warning(
            'attempt-stamping failed for app %s doc %s', app.id, doc.id, exc_info=True)
        return False
    return True


def _count_once_with(doc, write):
    """TD-1150 / TD-1175: count a card's try once after the lock (``refile_lock.count_try_once`` marks it) and run
    ``write`` (the note, and on the sweep the hand-over check before it) in ONE transaction. Both are kept or neither:
    ``write`` raising, or returning False (the note failed and logged it), undoes the mark, so a later judging still
    counts the try. Returns True when the try was counted and noted."""
    plan = doc.read_plan
    try:
        with transaction.atomic():
            if not refile_lock.count_try_once(doc):
                return False
            if write() is False:
                transaction.set_rollback(True)
                doc.read_plan = plan
                return False
            return True
    except BaseException:
        doc.read_plan = plan
        raise


def _open_doc_request_items(app, doc_type):
    """The OPEN doc-request resolution items for this ``doc_type`` — matched by CODE via
    ``CODE_TO_TICKET`` + ``DOC_SPECS`` (the same way ``_note_unresolved_attempts`` finds them, so the
    circuit-breaker reads/writes exactly the items the attempt counter lives on)."""
    from ..resolution import CODE_TO_TICKET
    from ..check2_queries import DOC_SPECS
    codes = {c for c, s in CODE_TO_TICKET.items() if s.get('doc_type') == doc_type}
    codes |= {c for c, s in DOC_SPECS.items() if s.get('doc_type') == doc_type}
    return app.resolution_items.filter(code__in=codes, status='open')


def _asks_for(app, doc):
    """The open doc-request items for every type this upload was sent as (``refile_lock.sent_types``): after the
    lock an EPF the read moved from the payslip slot is a try at the payslip-slot ask it answered, which a lookup
    under 'epf' alone never finds (audit fix 2.1a, design C). One type, the usual case and every case before the
    lock: ``_open_doc_request_items`` as it was."""
    types = sent_types(doc)
    if len(types) == 1:
        return _open_doc_request_items(app, types[0])
    items = {}
    for doc_type in types:
        items.update((i.pk, i) for i in _open_doc_request_items(app, doc_type))
    return list(items.values())


def _officer_asks(app, doc):
    """After the interview lock: the reviewer's open asks (officer_N) for the types this upload was sent as that are
    not yet with an officer. Their code names no type, so ``_open_doc_request_items`` never finds them, and every
    caller outside the circuit breaker keeps it that way. Before the lock: none, as before (lead ruling 8).

    The circuit breaker counts a try on them, and after the try limit hands them to an officer (``needs_officer_eye``)
    like any other ask: a misfit sent for a reviewer's ask is held and the door stays open, so without the hand-over
    the student is looped for ever and staff cannot waive the ask (lead ruling, 15 Dec 2026, T9; ruling 2)."""
    if not closed(doc):
        return []
    asks = app.resolution_items.filter(
        source='officer', kind='doc', doc_type__in=sent_types(doc), status='open', code__startswith='officer_')
    return [i for i in asks if not (i.params or {}).get('needs_officer_eye')]


def _stage_attempts_exhausted(app, doc, settings):
    """True when THIS not-usable upload is the K-th failed attempt for this doc_type — time to
    stop looping the student. Reads the PRE-increment count (``_note_unresolved_attempts`` stamps
    the +1 AFTER the decision, so we count prior failures).

    K is the APPLICATION's organisation's `doc_stage_max_attempts` (Org Config Sprint E). The
    `settings` argument is kept — callers pass it and it still carries the doc-assist knobs —
    but it is no longer where this number comes from.
    """
    if _our_side_failed(doc):
        return False                    # OUR outage deferred the read — not the student's attempt
    from apps.courses import org_config
    k = org_config.value(app.owning_organisation, 'doc_stage_max_attempts')
    prior = max((int((i.params or {}).get('attempts') or 0)
                 for i in asks_tried(doc, [*_asks_for(app, doc), *_officer_asks(app, doc)])), default=0)
    return (prior + 1) >= k


def _flag_needs_officer_eye(app, doc):
    """Stamp ``needs_officer_eye`` on the open doc-request items for this doc_type (``params``
    JSONField — NO migration) so the Action Centre swaps the re-upload loop for a calm "we're
    reviewing this with our team" and the cockpit shows a hold chip. A HOLD-for-human, never an
    auto-resolve. Best-effort; never breaks the upload."""
    try:
        from django.utils import timezone as _tz
        officer_asks = _officer_asks(app, doc)
        handed_over = {i.pk for i in officer_asks}
        for it in asks_tried(doc, [*_asks_for(app, doc), *officer_asks]):
            p = dict(it.params or {})
            if it.pk in handed_over:
                # ``_note_unresolved_attempts`` runs next and skips a reviewer's ask once it is with an officer, so
                # the try that hands it over is counted here, as it is on any other ask.
                p['attempts'] = int(p.get('attempts') or 0) + 1
            p['needs_officer_eye'] = True
            p.setdefault('escalated_at', _tz.now().isoformat())
            it.params = p
            it.save(update_fields=['params'])
    except Exception:  # noqa: BLE001 — never break the upload
        logging.getLogger(__name__).warning(
            'needs_officer_eye flag failed for app %s doc %s', app.id, doc.id, exc_info=True)
