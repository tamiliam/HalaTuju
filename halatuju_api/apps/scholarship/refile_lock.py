"""After the interview lock the reader files nothing elsewhere (audit fix 2.1a, TD-1075).

Before the lock a paper sent under the wrong person or type is moved to the right one (``upload_read.judge``,
``views._reslot_income_doc``). After it only a paper we asked for comes in (`open_asks.py`), and a move would
replace a good live paper nobody asked about. So the paper stays as it was sent, with ``MARK`` in its
``read_plan``: ``resolution.doc_match_verdict`` then answers 'mismatch' and ``promotion.should_promote`` never
gives it a slot, so the live paper and the ask both stay.

A paper sent with NO person may still be given one when it is an STR: an STR may be asked for without naming
anybody (`open_asks._ONE_PERSON_TYPES`), so writing the recipient's name on it is not a move.

An EPF sent in the payslip slot may still go to the EPF slot of the SAME person when it answers that person's
income proof ask, whose words offer "a payslip or an EPF statement", or that parent's pension ask, which a
KWSP paper answers too (``epf_asked``). The upload's read alone
does this (``upload_read.read_and_judge``); it then judges the paper against that person's live EPF.
"""
import logging

logger = logging.getLogger(__name__)

MARK = 'refile_refused'
#: In a moved EPF's ``read_plan``: was the move asked for (``epf_asked``)?
MOVED = 'moved_epf_asked'


def is_marked(doc):
    plan = getattr(doc, 'read_plan', None)
    return isinstance(plan, dict) and bool(plan.get(MARK))


def closed(doc):
    """True once the student's documents are locked: `querying_locked`, the upload door's own test. Asked of
    the case as it is NOW, since a read takes up to half a minute and the lock may fall during it."""
    from .models import ScholarshipApplication
    from .services import querying_locked
    app = ScholarshipApplication.objects.filter(pk=doc.application_id).first()
    return app is not None and querying_locked(app)


def may_take_member(doc):
    """May the reader write the person it read on this paper? Asked only when it wants to."""
    return (doc.doc_type == 'str' and not (doc.household_member or '').strip()) or not closed(doc)


def _what_is_wrong_with_ic(doc, live):
    """Why this new IC is not good enough to go live over ``live``, the read ICs of the same person: 'pending' (the
    read failed on our side), 'unreadable', 'mismatch', or '' when nothing is wrong."""
    from .genuineness.bands import stored_status
    from .income_engine import _roster_candidates
    from .read_errors import ic_second_opinion_deferred, is_ic_service_error
    from .vision import nric_match, relationship_name_match
    if not doc.vision_run_at or is_ic_service_error(doc.vision_error) or ic_second_opinion_deferred(doc):
        return 'pending'
    if stored_status(doc.vision_fields) == 'not_ic':
        return 'mismatch'
    if doc.vision_error or not doc.vision_name:
        return 'unreadable'
    if not doc.vision_nric and any(card.vision_nric for card in live):     # a foreign card may carry no number
        return 'unreadable'
    if nric_match(doc.vision_nric, getattr(doc.application.profile, 'nric', '') or ''):
        return 'mismatch'
    held = [name for member, name in _roster_candidates(doc.application) if member == doc.household_member]
    if held and all(relationship_name_match(doc.vision_name, name) == 'mismatch' for name in held):
        return 'mismatch'
    return ''


def why_ic_is_held(doc):
    """After the lock, may this new family IC go live while a read IC of the same person is live, under ANY request
    code? '' = yes, or the rule does not apply (before the lock, an empty place, a card already live). Else the
    verdict that holds it: the live card and the ask both stay. The lock and the live cards are asked of the database,
    so last."""
    if getattr(doc, 'doc_type', '') != 'parent_ic' or getattr(doc, 'superseded_at', None) is None or not closed(doc):
        return ''
    from .models import ApplicantDocument
    others = ApplicantDocument.objects.filter(
        application_id=doc.application_id, doc_type='parent_ic', household_member=doc.household_member,
        superseded_at__isnull=True).exclude(pk=doc.pk)
    live = [card for card in others if card.vision_name or card.vision_nric]
    return _what_is_wrong_with_ic(doc, live) if live else ''


def person_clash(doc):
    """How a payslip or EPF clashes with its person's IC: 'number' (the name is that person's, so the number was
    most likely misread), 'person' (the name does not say it is theirs), or '' (no clash, or another type)."""
    from .doc_red_keys import person_red
    from .income_engine import student_income_proof_check
    check = student_income_proof_check(doc)
    if not person_red(doc.doc_type, check):
        return ''
    return 'number' if check['name_status'] == 'match' else 'person'


def strangers_proof(doc):
    """Is this a payslip or EPF of another person, on a case that is locked? The lock is asked last: it alone reads
    the database."""
    return getattr(doc, 'doc_type', '') in ('salary_slip', 'epf') and person_clash(doc) == 'person' and closed(doc)


def asks_tried(doc, items):
    """The asks in ``items`` that this upload was a try at. After the lock, one that names only other members is
    left out. An ask that names nobody stays in, and a paper that names nobody is a try at them all."""
    from .open_asks import _household_members_named
    member = (doc.household_member or '').strip()
    if not member or not closed(doc):
        return list(items)
    return [i for i in items if member in (named := _household_members_named(i)) or not any(named)]


def epf_asked(app, doc):
    """Is this payslip-slot upload for an open income proof ask, or pension ask, that names exactly its person? A
    paper sent for an officer's request (``request_code``) answers that request, which asked for one type."""
    from .check2_specs import _MEMBER_PENSION_CODE, _MEMBER_PROOF_CODE
    from .open_asks import open_asks
    member = (doc.household_member or '').strip()
    if doc.doc_type != 'salary_slip' or not member or doc.request_code:
        return False
    codes = {*_MEMBER_PROOF_CODE.values(), *_MEMBER_PENSION_CODE.values()}
    return any(ask['code'] in codes and ask['household_member'] == member
               for ask in open_asks(app))


def move_to_epf(doc, asked):
    """File a payslip-slot paper as an EPF. While the upload's read is still running, the same write keeps
    ``asked``, so a read that stops after the move and is run again decides as the first run would have."""
    doc.doc_type = 'epf'
    changed = ['doc_type']
    if getattr(doc, 'read_state', '') == 'pending':
        doc.read_plan = {**(doc.read_plan or {}), MOVED: asked}
        changed.append('read_plan')
    doc.save(update_fields=changed)


def sent_as(app, doc):
    """``(type, epf_asked)`` as the upload came in, also when an earlier run of its read moved it and stopped.
    A paper already live has been decided, so it is taken as it is."""
    asked = (doc.read_plan or {}).get(MOVED)
    if doc.doc_type == 'epf' and asked is not None and doc.superseded_at is not None:
        return 'salary_slip', asked
    return doc.doc_type, epf_asked(app, doc)


def mark(doc):
    """Record that the reader would have moved this paper and did not."""
    doc.read_plan = {**(doc.read_plan or {}), MARK: True}
    doc.save(update_fields=['read_plan'])
    logger.info('AUDIT refile_refused doc=%s app=%s', doc.pk, doc.application_id)
