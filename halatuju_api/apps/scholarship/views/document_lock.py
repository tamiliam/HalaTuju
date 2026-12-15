"""The documents stage lock: once querying is locked the student can no longer add or remove documents.

`services.querying_locked` is the one definition of "locked" (the interview concluded, or any later
stage; a reopened decision unlocks again). The student's document upload (sign + record) and delete
refuse from there with `documents_locked`. Reviewer / admin document paths live in `views_admin` and
do not pass through here.

Three uploads stay open after the lock because the case itself asks for them then:
* the post-award bank statement (`BANK_CAPTURE_STATES`, awarded / active);
* the funded student's semester results (the in-programme upload: `semester_result`, awarded / active /
  maintenance);
* the two higher-results asks, which Check 2 may raise while interviewing / interviewed
  (`higher_owed.LATE_ASK_STATUSES`, owner 2026-11-07).

Those three are whole types, open for upload and Remove alike. Apart from them, a paper WE asked for can be
uploaded or replaced, never removed, until QC decides: that type and that person only (`open_asks.py`, TD-650,
TD-1075). Only the two upload doors ask that, through `upload_locked_refusal`.

Data Safety S3 (F7): from Submit until that lock, a COMPULSORY document can be REPLACED (a re-upload
soft-supersedes it) but not REMOVED (`compulsory_remove_refusal`). See that function.
"""
from rest_framework import status
from rest_framework.response import Response

from ..document_replace import earner_tag
from ..higher_owed import ASK_SPECS, LATE_ASK_STATUSES
from ..open_asks import open_asks
from ..resolution_postaward import BANK_CAPTURE_STATES
from ..services import querying_locked
from .common import _FUNDED_STATES

DOCUMENTS_LOCKED = 'documents_locked'
_MESSAGE = ('Your interview stage has started, so documents can no longer be added or removed here. '
            'If something is missing, your reviewer will ask you for it.')
_LATE_DOC_TYPES = frozenset(spec['doc_type'] for spec in ASK_SPECS.values())


def doc_type_open(app, doc_type, locked=None):
    """True if the student may add / remove `doc_type` documents on `app` right now. `locked` is
    `querying_locked(app)` when a caller asking for many types has already worked it out (it may run a
    query); left out, it is asked here."""
    if not (querying_locked(app) if locked is None else locked):
        return True
    if doc_type == 'bank_statement' and app.status in BANK_CAPTURE_STATES:
        return True
    if doc_type == 'semester_result' and app.status in _FUNDED_STATES:
        return True
    return doc_type in _LATE_DOC_TYPES and app.status in LATE_ASK_STATUSES


def lock_state(app):
    """What the student's pages need to know, served with the document list: `locked` (querying is
    locked), `open_doc_types` (the exempt types that stay open while locked) and `open_asks` (the papers we
    asked for that may still be uploaded: type, person, ask code). Both lists are empty when unlocked,
    because then everything is open."""
    if app is None or not querying_locked(app):
        return {'locked': False, 'open_doc_types': [], 'open_asks': []}
    open_types = sorted(t for t in {'bank_statement', 'semester_result'} | _LATE_DOC_TYPES
                        if doc_type_open(app, t))
    return {'locked': True, 'open_doc_types': open_types, 'open_asks': open_asks(app)}


def documents_locked_refusal(app, doc_type):
    """A 409 Response if the student may not change `doc_type` documents on `app` now, else None."""
    if doc_type_open(app, doc_type):
        return None
    return Response({'error': DOCUMENTS_LOCKED, 'code': DOCUMENTS_LOCKED, 'message': _MESSAGE},
                    status=status.HTTP_409_CONFLICT)


def upload_locked_refusal(app, doc_type, slot=None):
    """`documents_locked_refusal` for an UPLOAD, which an open ask for this paper also lets through. Sign
    knows only the type, so it passes no `slot`. Record passes `(member, request_code)` as sent, and that
    check is the one that holds: the ask must be for the person the file will be filed under (`earner_tag`,
    the door's own rule), and a request code must be that open ask's own."""
    refusal = documents_locked_refusal(app, doc_type)
    if refusal is None:
        return None
    asks = [a for a in open_asks(app) if a['doc_type'] == doc_type]
    if slot is not None:
        member, request_code = slot
        member = earner_tag(app, doc_type, member, request_code)[1]
        asks = [a for a in asks if a['household_member'] == member and request_code in ('', a['code'])]
    return None if asks else refusal


COMPULSORY_KEPT = 'compulsory_document_kept'
_KEPT_MESSAGE = ('Your application has been submitted and this document is required for it, so it can '
                 'be replaced but not removed. Upload the new copy to replace it.')
#: The classes a submitted case rests on: the ones the SUBMITTED completeness bar holds
#: (`services/completeness.py`, the grandfathered branch): the identity card (the student's and each
#: family member's, one class), the parent / guardian IC and the results (the SPM slip, or the third
#: route's upload). Without one of them the case cannot be read.
#: NOT the offer letter: that bar does not hold it, a removal leaves the case submitted and re-asks
#: through its ticket (TD-079). NOT the income documents: which of them a case rests on is the route
#: engine's answer per member, and that is a follow-up for the owner (data-safety-s3-plan.md).
COMPULSORY_AFTER_SUBMIT = frozenset({'ic', 'parent_ic', 'results_slip', 'higher_results'})


def submitted_case(app):
    """The case a compulsory document is kept for (review round 1, finding 8): the held-results
    lock's own test, through the courses door (`results_switch.case_locked`): a submitted case still
    open (S1's "submitted"; a send-back case keeps its first stamp), or a closed case that was ever
    awarded. A withdrawn, expired, or rejected-not-reopened case releases its documents."""
    from apps.courses import public as courses_public
    return courses_public.results_switch.case_locked(app)


def compulsory_remove_refusal(app, doc_type):
    """A 409 Response if a Remove of a `doc_type` document on `app` would take a compulsory document
    off a submitted case, else None. Before Submit every Remove stays open; optional classes stay open
    after it. The upload (replace) path never asks this."""
    if doc_type not in COMPULSORY_AFTER_SUBMIT or not submitted_case(app):
        return None
    return Response({'error': COMPULSORY_KEPT, 'code': COMPULSORY_KEPT, 'message': _KEPT_MESSAGE},
                    status=status.HTTP_409_CONFLICT)
