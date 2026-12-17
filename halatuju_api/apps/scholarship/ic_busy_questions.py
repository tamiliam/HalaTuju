"""Open questions about an IC our PDF renderer was too busy to open (audit fix 1.1b).

The read of such a file is owed by us (``read_errors.ic_busy_read_owed``), so until it lands nothing is asked about
that person's IC and nothing already asked is closed. Both sync doors ask this module: ``resolution`` for the
verdict's tickets, ``check2_deferred`` for the IC that would settle whose STR it is. Another member's question is
never touched. When the read lands, ``after_busy_read`` gives the file the chance an upload has to answer.
"""
import logging

from .read_errors import ic_busy_read_owed

logger = logging.getLogger(__name__)

IC_TYPES = ('ic', 'parent_ic')
#: The student's own IC questions that carry no document type: they ask about what the card says.
_OWN_IC_CONFIRMS = ('nric_mismatch', 'name_mismatch')


def _ic_type(code, spec):
    return 'ic' if code in _OWN_IC_CONFIRMS else spec.get('doc_type', '')


def busy_ic(application, member) -> bool:
    """The IC the income rules read for this member is one we owe a read for."""
    from .income_engine.identity_checks import _member_ic_doc
    return ic_busy_read_owed(_member_ic_doc(application, member))


def _own_ic_busy(application):
    from .document_snapshot import latest_doc
    return ic_busy_read_owed(latest_doc(application, 'ic'))


def without_busy(application, wanted, tickets):
    """``wanted`` ({code: {fact, params}}) less what it asks about a busy IC: the whole code, or that member's name
    in a code that asks about several. Reads a document only for an IC code."""
    out = {}
    for code, info in wanted.items():
        ic_type = _ic_type(code, tickets[code])
        members = (info.get('params') or {}).get('members') or []
        if ic_type == 'ic' and _own_ic_busy(application):
            continue
        if ic_type == 'parent_ic' and members:
            left = [m for m in members if not busy_ic(application, m)]
            if not left:
                continue
            if len(left) < len(members):
                info = {**info, 'params': {**info['params'], 'members': left}}
        out[code] = info
    return out


def held_open(application, item, tickets) -> bool:
    """An open IC question waits while the IC of a person it names is busy. One that names nobody waits for any."""
    ic_type = _ic_type(item.code, tickets[item.code])
    if ic_type == 'ic':
        return _own_ic_busy(application)
    if ic_type != 'parent_ic':
        return False
    members = (item.params or {}).get('members')
    if members:
        return any(busy_ic(application, m) for m in members)
    from .document_snapshot import live_docs
    return any(ic_busy_read_owed(d) for d in live_docs(application, 'parent_ic'))


def names_another(application, item, doc) -> bool:
    """The question names a person whose IC is not this file (an untagged card is the STR earner's own)."""
    from .ic_question_people import another_card_named
    if another_card_named(application, item, doc):
        return True
    wanted = ((item.params or {}).get('household_member') or '').strip()      # an officer's question says it so
    if not wanted or doc.doc_type != 'parent_ic' or (doc.household_member or '').strip():
        return False                                     # a tagged card is told apart by its tag (`resolution`)
    from .income_engine import implied_single_member, resolved_member_for
    whose = resolved_member_for(application, doc) or implied_single_member(application)
    return bool(whose) and whose != wanted


def asked_since(item, doc) -> bool:
    """An officer asked this after the file was sent, or asked it again ("Ask again" keeps the first day): she wants
    another file than this one. A machine's question is not held to the clock: the only one about this person that is
    younger than the file is raised by the very read that landed, and ends as it would on an upload."""
    if item.source != 'officer':
        return False
    from django.utils.dateparse import parse_datetime
    from .document_replace import ASKED_AGAIN_AT
    again = (item.params or {}).get(ASKED_AGAIN_AT)
    again = parse_datetime(again) if isinstance(again, str) else None
    return max(item.created_at, again or item.created_at) > doc.uploaded_at


def after_busy_read(doc_id):
    """An IC that WAS busy has been read again, or settled as a fault of the file: the two steps an upload takes
    (``upload_read.judge``), on the row as it is now: the sync, then the upload matcher for this person only. A good
    read closes the open questions about that person; a bad one leaves her asked (and a parent-IC question names her
    if it did not, ``ic_question_people``). A Google failure is accepted, as on an upload (the busy mark is gone, so
    nothing would come back to an officer's question): it closes a question that names only her, and lets her go
    from a parent-IC question that also names another person, who is still asked (TD-1104); it never adds her to
    one while the failure stands, and it is not her answer: a later read that finds the card bad asks her. Nothing
    for a replaced or removed copy, or one still busy: a copy that was kept out comes here once it has taken the slot
    (``upload_read._judge_late_ic``). The caller has checked that it was busy. Never raises: the read is already
    stored."""
    from django.db import transaction
    from .models import ApplicantDocument
    from .resolution import resolve_doc_items_for_upload, sync_resolution_items
    try:
        with transaction.atomic():              # a database error here must not spoil the caller's own transaction
            doc = ApplicantDocument.objects.select_related('application').filter(
                pk=doc_id, doc_type__in=IC_TYPES, superseded_at__isnull=True).first()
            if doc is None or ic_busy_read_owed(doc):
                return
            sync_resolution_items(doc.application)
            resolve_doc_items_for_upload(doc.application, doc, this_person_only=True)
    except Exception:
        logger.exception('answering the open questions of IC %s failed; its read is kept', doc_id)
