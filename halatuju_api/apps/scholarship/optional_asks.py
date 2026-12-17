"""H7 + income Sprint 1b: "I don't have this" on a Check 2 document ask.

H7 offered it on the four OPTIONAL asks only (``DOC_SPECS`` ``'optional': True``: the per-member EPF
statements, the two utility-bill re-asks and the school-leaving certificate). Income Sprint 1b widens
it to EVERY document ask the student is shown during Check 2: a system document ticket, an officer's
document request and a Check 2 document query alike (``kind == 'doc'``). The post-award tasks are not
Check 2 asks and refuse by name (``POST_AWARD_CODES``).

A student who cannot give the document taps "I don't have this", picks a reason and the ask CLOSES.
The four optional document types keep their own short reason lists; every other document type reads
the one general list. "Other" always needs a note. Nothing else moves: no verdict, award, stage or
money rule reads a closed ask (the verdict reads the documents, never the asks), so the gap stays on
the officer's verdict exactly as before; the decline only stops the asking. The reason is kept on
``params`` (``declined_reason`` / ``declined_note`` / ``declined_list``), NOT in ``resolution_text``,
so it never reaches the AI prompts that quote a student's typed answers. No sync re-opens a declined
item (``check2_queries.sync_check2_queries`` and ``resolution.after_document_deleted`` ask
``is_declined``; ``resolution.sync_resolution_items`` never re-opens a resolved item at all). Only the
admin API's reopen action re-opens one, on purpose (the web app has no button for it; the Guide tells
a reviewer to raise a new document request). A later upload that answers the ask supersedes the
decline (``supersede_on_upload``): the document is attached and the reason dropped, the item stays
closed.
"""
from django.utils import timezone

from .resolution_postaward import BANK_DETAILS_CODE, VIRCLE_CODE

OTHER = 'other'
GENERAL = 'general'

#: list key -> {reason key: the English words the reviewer reads}. The student's own words (any of
#: en / ms / ta) live in the front end's i18n under the same list key; the key is the contract.
#: Every list ends with 'other'. A document type not named here reads the GENERAL list.
REASONS = {
    'epf': {
        'no_epf_job': 'Does not work in a job that pays EPF (for example self-employed, farmer, odd jobs)',
        'abroad': 'Works abroad',
        'cannot_get_now': 'Has EPF, but cannot get the statement now',
        'not_with_us': 'Does not live with us, or we have no contact',
        OTHER: 'Other',
    },
    'electricity_bill': {
        'landlord_pays': 'The landlord pays it, or it is in the rent',
        'shared_meter': 'We share a meter with another house',
        'no_supply': 'We have no electricity supply',
        'lost_bill': 'We lost the bill and cannot get a copy',
        OTHER: 'Other',
    },
    'water_bill': {
        'no_water_bill': 'We use a well, river or hill water (no water bill)',
        'landlord_pays': 'The landlord pays it, or it is in the rent',
        'shared_meter': 'We share a meter with another house',
        'lost_bill': 'We lost the bill and cannot get a copy',
        OTHER: 'Other',
    },
    'school_leaving_cert': {
        'not_given_yet': 'The school has not given it to me yet',
        'lost_asked_copy': 'I lost it and I am asking for a copy',
        'cannot_reach_school': 'I cannot reach the school',
        OTHER: 'Other',
    },
    GENERAL: {
        'not_have': 'Does not have this document',
        'cannot_get_now': 'Cannot get it now',
        'choose_not_to_give': 'Chooses not to give it',
        OTHER: 'Other',
    },
}

#: Post-award tasks: never a Check 2 ask, so never declinable. Named, not inferred (a test pins it).
POST_AWARD_CODES = frozenset({BANK_DETAILS_CODE, VIRCLE_CODE})

MAX_NOTE = 500

#: The ``params`` keys a decline writes (and the admin reopen or a later answering upload drops).
DECLINE_KEYS = ('declined_reason', 'declined_note', 'declined_list')
#: Stamped when a later upload supersedes a decline (review L3). The reviewer no longer reads "Student
#: declined" (every display keys on ``declined_reason``), but no sync re-asks the item: it still counts
#: as declined for ``is_declined`` / ``declined_q``. The admin reopen clears it with the reason.
SUPERSEDED = 'declined_superseded_at'


def declined_q():
    """The ORM filter for an item the student declined, superseded or not (never re-asked by a sync)."""
    from django.db.models import Q
    return Q(params__has_key='declined_reason') | Q(params__has_key=SUPERSEDED)


def is_optional(item):
    """True when this item is a Check 2 document ask marked optional in ``DOC_SPECS`` (H7's four)."""
    from .check2_queries import DOC_SPECS
    if item.source != 'check2' or item.kind != 'doc':
        return False
    spec = DOC_SPECS.get(item.code)
    return bool(spec and spec.get('optional') and spec.get('doc_type') in REASONS)


def is_declinable(item):
    """True when the student may close this ask with "I don't have this": a document ask (system,
    officer or Check 2) that is not a post-award task and that the student can actually see."""
    from django.conf import settings

    from .resolution import item_student_visible
    if item.kind != 'doc' or item.source not in ('system', 'officer', 'check2'):
        return False
    if item.code in POST_AWARD_CODES:
        return False
    return item_student_visible(item, getattr(settings, 'CHECK2_STUDENT_QUERIES_ENABLED', False))


def is_declined(item):
    """True when the student closed this ask with "I don't have this" (no sync asks it again), even
    after a later upload superseded the decline."""
    params = item.params or {}
    return bool(params.get('declined_reason') or params.get(SUPERSEDED))


def list_for(item):
    """The reason list this item reads: its own document type's, else the general one."""
    return item.doc_type if item.doc_type in REASONS and item.doc_type != GENERAL else GENERAL


def reasons_for(item):
    """The reason keys this item accepts (empty when it cannot be declined)."""
    return list(REASONS[list_for(item)]) if is_declinable(item) else []


def decline(item, reason, note=''):
    """Close a document ask with the student's reason. Returns ``None`` on success, else the error
    code: ``reason_not_allowed`` (not a declinable ask, or one held for the officer), ``invalid_reason``,
    or ``note_required`` ("Other" needs words). The caller has already checked the item is open and the
    student's own."""
    if not is_declinable(item):
        return 'reason_not_allowed'
    if (item.params or {}).get('needs_officer_eye'):   # review L2: "our team is checking" - not hers to close
        return 'reason_not_allowed'
    key = list_for(item)
    reason = str(reason or '').strip()
    if reason not in REASONS[key]:
        return 'invalid_reason'
    note = str(note or '').strip()[:MAX_NOTE]
    if reason == OTHER and not note:
        return 'note_required'
    params = {k: v for k, v in (item.params or {}).items() if k not in DECLINE_KEYS}
    params['declined_reason'] = reason
    params['declined_list'] = key
    if note:
        params['declined_note'] = note
    item.params = params
    item.status = 'resolved'
    item.resolved_by = 'student'
    item.resolved_at = timezone.now()
    item.save(update_fields=['params', 'status', 'resolved_by', 'resolved_at'])
    from . import staff_notifications   # #74: "I don't have this" is an answer too ("New document")
    staff_notifications.student_answered(item.application, [item.id])
    return None


def supersede_on_upload(application, doc, request_code='', member='', *, late_read=False):
    """Review L3: the student declined an ask, then uploaded a document that answers it (the same match
    ``resolution.resolve_doc_items_for_upload`` uses for an open ask: the request code, else the document
    type; the household member; SPM vs a higher result). The decline is superseded: the upload is attached
    as ``resolution_doc`` and the reason, note and list are dropped (``SUPERSEDED`` stamped), so the
    reviewer no longer reads "Student declined" and no sync re-asks it (not even when the upload is later
    deleted). The item stays closed: no status, verdict or stage moves. #74: the upload is a new answer,
    so each superseded item re-arms its "New document" notice (`staff_notifications.student_answered`:
    one row per item, the holder only, nothing before the first submit). Returns the count.
    ``late_read`` (a busy IC read again by the sweep, audit fix 1.1b) leaves a decline made after the file was sent:
    her later word stands. A parent-IC question is answered only by the IC on file for every person it names
    (TD-1104): the mother's untagged STR card never replaces a decline about the father."""
    from .ic_question_people import IC_PEOPLE_CODES, another_card_named
    from .results_requests import answers
    qs = application.resolution_items.filter(status='resolved', kind='doc', params__has_key='declined_reason')
    qs = qs.filter(code=request_code) if request_code else qs.filter(doc_type=doc.doc_type)
    done = []
    for item in qs:
        item_member = ((item.params or {}).get('household_member') or '').strip()
        if item_member and member and item_member != member:
            continue
        if item.source == 'system' and item.code in IC_PEOPLE_CODES and another_card_named(application, item, doc):
            continue
        if not answers(doc, item):
            continue
        if late_read and item.resolved_at and item.resolved_at > doc.uploaded_at:     # `decline` stamps the time
            continue
        params = {k: v for k, v in (item.params or {}).items() if k not in DECLINE_KEYS}
        params[SUPERSEDED] = timezone.now().isoformat()
        item.params = params
        item.resolution_doc = doc
        item.save(update_fields=['params', 'resolution_doc'])
        done.append(item.id)
    if done:
        from . import staff_notifications
        staff_notifications.student_answered(application, done)
    return len(done)
