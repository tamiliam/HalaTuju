"""TD-921 [H] (closes TD-780): "Allow more uploads" on a document slot, logged and capped.

`GET  admin/scholarship/applications/<pk>/documents/allow-more/` serves the case's slots: uploads so far,
extras granted, the uploads each still takes and its grants (`document_replace.slot_overview`). It is served
HERE and not in the case detail, whose query count is pinned (`test_query_budgets`); the case detail serves
only the flag `can_grant_uploads`.

`POST` the same path `{doc_type, household_member, request_code, extra, reason}` grants `extra` (1..4) more
uploads to that slot, at most 8 in all (`document_replace.GRANT_MAX_EACH` / `GRANT_MAX_TOTAL`, TD-921 Q1=A).

Gate order: 401 (no session); 404 (no such case, or another organisation's: `_scoped_application`); 403 (out
of the caller's read scope, or not `manage_gates.may_call_grant_uploads`: a super, "Manage applications", or
the assigned reviewer of an open case); then 400 `bad_extra`,
`reason_required` (under 10 characters), `bad_slot`; then 409 `case_closed` (ended, not reopened:
`services.review_writes_closed`, the rule the review doors and scheduling already ask),
`documents_locked` (the student's own documents lock for this type, `document_lock.doc_type_open`: a grant
would be useless), `grant_cap_reached` with `{left}`. A grant never messages the student.

The GET serves each slot's `grant_open` and `can_grant` (TD-NEW-grant-button-closed-case, owner 12 Dec 2026:
show the row "only where action is possible"): the slot's type, member (TD-1375: `_slot_ok`) and request code
ones the POST takes (TD-1315 review H1: `document_replace.request_code_ok`, the one rule both ask), the case not closed and the type's documents open
(`doc_type_open`); `can_grant` adds room left under the cap. Each slot also serves `prompt`, a request
slot's own officer words. The web draws a slot's grant row only where
`grant_open` is true and never derives the stage; the POST keeps every refusal above, in the same order, as
the backstop.
"""
from rest_framework import status
from rest_framework.response import Response

from .. import document_replace
from ..models import ApplicantDocument
from ..services import querying_locked, review_writes_closed
from ..views.document_lock import DOCUMENTS_LOCKED, doc_type_open
from .base import _AdminBase
from .manage_gates import may_call_grant_uploads

_REASON_MIN = 10
_DOC_TYPES = frozenset(k for k, _label in ApplicantDocument.DOC_TYPES)
_MEMBERS = frozenset(k for k, _label in ApplicantDocument.HOUSEHOLD_MEMBER_CHOICES) | {''}


def _bad(code, **extra):
    return Response({'error': code, 'code': code, **extra}, status=status.HTTP_400_BAD_REQUEST)


def _conflict(code, **extra):
    return Response({'error': code, 'code': code, **extra}, status=status.HTTP_409_CONFLICT)


def _slot_ok(doc_type, member):
    """TD-1375: the slot's type and member are values the POST takes (`bad_slot` otherwise). One check for
    both doors: the GET serves a stored slot that fails it as not open, the POST refuses it."""
    return (isinstance(doc_type, str) and doc_type in _DOC_TYPES
            and isinstance(member, str) and member in _MEMBERS)


def _limits():
    return {'grant_max_each': document_replace.GRANT_MAX_EACH, 'grant_max_total': document_replace.GRANT_MAX_TOTAL}


def _with_can_grant(app, slots):
    """Each slot plus `grant_open` and `can_grant`. `grant_open`: the POST's own rules would let a grant in
    now: the slot passes the POST's `bad_slot` check (its type and member: `_slot_ok`, the POST's own; its
    request code: `slot_overview` serves that half, from `document_replace.request_code_ok`, the rule the POST
    asks; TD-1375: a stored slot with a type or member outside the allowed values is not open), the case is not closed
    (`review_writes_closed`, asked once) and the type's documents are open (`doc_type_open`, with the lock
    (`querying_locked`) worked out once and handed to it). `can_grant`: that, and room left under the cap
    (`GRANT_MAX_TOTAL` less the slot's `granted`). The web draws no row where `grant_open` is false, and the
    "none left" line where it is true but `can_grant` is not."""
    closed = review_writes_closed(app)
    locked = not closed and querying_locked(app)
    open_types = {}
    for slot in slots:
        dt = slot['doc_type']
        if not _slot_ok(dt, slot['household_member']):
            slot['grant_open'] = slot['can_grant'] = False
            continue
        if dt not in open_types:
            open_types[dt] = not closed and doc_type_open(app, dt, locked=locked)
        slot['grant_open'] = bool(slot['grant_open']) and open_types[dt]
        slot['can_grant'] = slot['grant_open'] and slot['granted'] < document_replace.GRANT_MAX_TOTAL
    return slots


class AdminAllowMoreUploadsView(_AdminBase):
    """The case's slots (GET) and one grant (POST); who: `manage_gates.may_call_grant_uploads`."""

    def _case(self, request, pk):
        app, err = self._scoped_application(request, pk)
        if err:
            return None, None, err
        admin = self.get_admin(request)
        if not may_call_grant_uploads(admin, app):
            return None, None, self._deny_role()
        return app, admin, None

    def get(self, request, pk):
        app, _admin, err = self._case(request, pk)
        if err:
            return err
        return Response({**_limits(), 'slots': _with_can_grant(app, document_replace.slot_overview(app))})

    def post(self, request, pk):
        app, admin, err = self._case(request, pk)
        if err:
            return err
        data = request.data if isinstance(request.data, dict) else {}
        extra = data.get('extra')
        if isinstance(extra, bool) or not isinstance(extra, int) or not 1 <= extra <= document_replace.GRANT_MAX_EACH:
            return _bad('bad_extra', max=document_replace.GRANT_MAX_EACH)
        reason = data.get('reason')
        reason = reason.strip() if isinstance(reason, str) else ''
        if len(reason) < _REASON_MIN:
            return _bad('reason_required')
        doc_type, member, request_code = (data.get('doc_type'), data.get('household_member') or '',
                                          data.get('request_code') or '')
        if (not _slot_ok(doc_type, member) or not isinstance(request_code, str)
                or document_replace.request_code_refusal(app, doc_type, member, request_code) is not None):
            return _bad('bad_slot')
        if review_writes_closed(app):   # ended, not reopened: the review track's own rule (`services.decline`)
            return _conflict('case_closed')
        if not doc_type_open(app, doc_type):
            return _conflict(DOCUMENTS_LOCKED)
        granted, left = document_replace.grant_uploads(app, admin, doc_type, member, request_code, extra, reason)
        if granted is None:
            return _conflict(document_replace.GRANT_CAP_REACHED, left=left)
        members = document_replace.slot_members(app, doc_type, member, request_code)
        book = document_replace.SlotBook(app)
        uploads, _last = book.uploads(doc_type, members, request_code)
        return Response({'granted': granted, 'extra': extra, 'uploads': uploads,
                         'allowed_left': book.uploads_left(doc_type, members, request_code), **_limits()})
