"""Check 2 — requesting more from a student, and the resolution items that come back.

Moved verbatim from the package root at code health H12. Part of the `views_admin`
package: every name below is re-exported from `views_admin/__init__.py`, so `urls.py`
and every importer are unchanged.
"""
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from .. import staff_activity
from ..document_snapshot import snapshot_unless_open
from ..emails import send_request_info_email

from .applications import _detail_payload
from .base import _AdminBase


class AdminRequestInfoView(_AdminBase):
    """POST .../<pk>/request-info/ — the admin asks the student for more
    documentation. Records a note on the application + emails the student. Does
    NOT change status (the student keeps editing). Reviewer/super only."""
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        note = (request.data.get('note', '') or '').strip()
        if not note:
            return Response({'error': 'A note is required.', 'code': 'note_required'},
                            status=status.HTTP_400_BAD_REQUEST)
        app.info_request_note = note
        app.info_requested_at = timezone.now()
        app.save(update_fields=['info_request_note', 'info_requested_at'])
        # Common profile S3: on the officer's own list — the kind of ask, never the note itself.
        staff_activity.record(admin, staff_activity.QUERY_RAISED, app, meta={'kind': 'note'})
        name = getattr(app.profile, 'name', '') if app.profile else ''
        from .. import usage as _usage
        with _usage.usage_context(application=app):   # S6a: billed to her organisation
            send_request_info_email(to_email=app.notify_email, applicant_name=name,
                                    programme_name=app.cohort.name, note=note, lang=app.locale)
        with snapshot_unless_open(app):   # A2.4: one document read, as the GET does
            return Response(_detail_payload(app, admin))


class AdminResolutionItemView(_AdminBase):
    """POST .../<pk>/resolution-items/ — officer raises a manual resolution ticket
    (the structured successor to request-info). Body: {kind, prompt, doc_type?,
    fact?, household_member?, results_kind?}. Reviewer/super only."""
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        # An officer may ask during Completed + Interviewing only (owner, 2026-07-13). Blocks
        # `shortlisted` — the Action Centre doesn't render until the student submits, so a ticket
        # raised there is invisible: a question nobody can see or answer. And blocks `interviewed`
        # onward — the interview is concluded, it's decision time. (Was gated on querying_locked,
        # which let an officer raise an unseeable ticket at `shortlisted`.)
        from ..services import officer_queries_allowed
        if not officer_queries_allowed(app):
            return Response({'error': 'querying_closed'}, status=status.HTTP_400_BAD_REQUEST)
        kind = (request.data.get('kind') or '').strip()
        prompt = (request.data.get('prompt') or '').strip()
        if kind not in ('doc', 'confirm', 'explanation'):
            return Response({'error': 'bad_kind'}, status=status.HTTP_400_BAD_REQUEST)
        if not prompt:
            return Response({'error': 'prompt_required'}, status=status.HTTP_400_BAD_REQUEST)
        member = (request.data.get('household_member') or '').strip()
        if member and member not in ('father', 'mother', 'guardian', 'brother', 'sister'):
            return Response({'error': 'bad_member'}, status=status.HTTP_400_BAD_REQUEST)
        doc_type = (request.data.get('doc_type') or '').strip()
        # S4 (#37): a request for named higher results carries its kind (chosen, else the one on file).
        from ..results_requests import request_params
        extra, bad = request_params(app, doc_type, request.data.get('results_kind'))
        if bad:
            return Response({'error': bad}, status=status.HTTP_400_BAD_REQUEST)
        from ..resolution import add_officer_item
        item = add_officer_item(app, kind=kind, prompt=prompt,
                                admin_email=getattr(admin, 'email', '') or '',
                                doc_type=doc_type,
                                fact=(request.data.get('fact') or 'other').strip(),
                                household_member=member, actor=admin)
        if extra:
            item.params = {**(item.params or {}), **extra}
            item.save(update_fields=['params'])
        # Re-notify the student that there's something new for them — but DON'T email
        # per item (a reviewer raises several in one sitting → email spam + Brevo quota).
        # Instead reset the one-time notify stamp so the delayed, batched, idempotent
        # `send_due_query_emails` sweep sends ONE summary email on its next run (it now
        # counts officer items too). A re-request after the student cleared everything
        # thus re-notifies them once. Flag-gated to the student-query channel.
        from django.conf import settings as _settings
        if (getattr(_settings, 'CHECK2_STUDENT_QUERIES_ENABLED', False)
                and app.query_raised_notified_at is not None):
            app.query_raised_notified_at = None
            app.save(update_fields=['query_raised_notified_at'])
        with snapshot_unless_open(app):   # A2.4: one document read, as the GET does
            return Response(_detail_payload(app, admin))


#: The stages before QC decides in which staff may waive while locked: 'interviewing' (locked once the interview is
#: submitted or the verdict recorded) and 'interviewed', which IS awaiting QC (`STATUS_CHOICES`).
_WAIVE_WHILE_LOCKED_STAGES = ('interviewing', 'interviewed')


def _waive_while_locked(item, action):
    """Audit fix 2.1a, lead ruling 2 (15 Dec 2026): after the interview lock a right paper the after-lock rule holds
    (``refile_lock.fit``) may leave its ask open with nothing the student can send. Staff may WAIVE such an ask:
    an open document ask the circuit-breaker handed to an officer (``needs_officer_eye``), before QC decides.
    Resolve and reopen stay refused while locked. The waive writes a staff activity row only, which the student
    never reads (``staff_activity_read``: own rows, staff only); her Action Centre lists no waived ask.

    Lead ruling on question 2 (15 Dec 2026): the waive works in every stage before QC decides, awaiting QC included.
    The stage test is local on purpose: ``open_asks._before_qc_decides`` answers for a decline QC has accepted but
    not yet released as for the stage it came from, which is right for the student's door and wrong here."""
    from ..family import DECIDED_STATUSES
    app = item.application
    params = item.params if isinstance(item.params, dict) else {}
    qc_has_not_decided = app.status not in DECIDED_STATUSES and not app.pending_rejection_category
    return (action == 'waive' and item.kind == 'doc' and item.status == 'open'
            and bool(params.get('needs_officer_eye'))
            and app.status in _WAIVE_WHILE_LOCKED_STAGES and qc_has_not_decided)


class AdminResolutionItemActionView(_AdminBase):
    """POST .../resolution-items/<item_id>/<action>/ — officer waives or resolves
    a ticket by hand, or asks again. action ∈ {waive, resolve, reopen}; resolve is refused
    (``not_resolvable``) on a waived or machine-closed ticket. Reviewer/super only."""
    def post(self, request, item_id, action):
        admin = self.get_admin(request)
        if not admin:
            return self._deny()
        if action not in ('waive', 'resolve', 'reopen'):
            return Response({'error': 'bad_action'}, status=status.HTTP_400_BAD_REQUEST)
        from ..models import ResolutionItem
        item = ResolutionItem.objects.filter(pk=item_id).select_related('application').first()
        if item is None:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        # Assignment-based write: super, or the admin/reviewer assigned to the item's application.
        if not self._can_review_app(admin, item.application):
            return self._deny_role()
        from ..services import querying_locked
        if querying_locked(item.application) and not _waive_while_locked(item, action):
            return Response({'error': 'querying_closed'}, status=status.HTTP_400_BAD_REQUEST)
        # Resolve = accept: an open ask, or the student's answer (the cockpit's "Accept"); an
        # officer re-resolve stays an idempotent re-stamp. A waived ask, or one the machine closed
        # (resolved_by 'system' / ''), has no answer to accept — refused, nothing changed, so a
        # resolve can never turn it into an accepted ask (e.g. the household-size tick).
        if action == 'resolve' and (item.status == 'waived' or (
                item.status == 'resolved' and item.resolved_by in ('', 'system'))):
            return Response({'error': 'not_resolvable'}, status=status.HTTP_400_BAD_REQUEST)
        if action == 'reopen':
            # "Ask again" — the officer wasn't satisfied with the student's answer; send
            # the query back to the student's to-do. The typed answer stays in
            # resolution_text for the audit trail; only the answered stamp is cleared.
            item.status = 'open'
            item.resolved_by = ''
            item.resolved_at = None
            from ..optional_asks import DECLINE_KEYS, SUPERSEDED, is_declined
            if is_declined(item):   # H7: asking again clears a student's "I don't have this" (superseded or not)
                item.params = {k: v for k, v in item.params.items() if k not in DECLINE_KEYS + (SUPERSEDED,)}
            # H6 stamp: when a person asked again. TD-921 Q2=A: it no longer lifts the upload limit
            # ("Allow more uploads" does, `document_replace.grant_uploads`); kept as a fact on the item.
            from ..document_replace import ASKED_AGAIN_AT
            item.params = {**(item.params if isinstance(item.params, dict) else {}),
                           ASKED_AGAIN_AT: timezone.now().isoformat()}
        else:
            item.status = 'waived' if action == 'waive' else 'resolved'
            item.resolved_by = getattr(admin, 'email', '') or 'officer'
            item.resolved_at = timezone.now()
        item.save(update_fields=['status', 'resolved_by', 'resolved_at', 'params'])
        # Common profile S3: "Ask again" raises the query again; waive / resolve closes it.
        if action == 'reopen':
            staff_activity.record(admin, staff_activity.QUERY_RAISED, item.application,
                                  meta={'item': item, 'asked_again': True})
        else:
            staff_activity.record(admin, staff_activity.QUERY_RESOLVED, item.application,
                                  meta={'item': item, 'action': action})
        return Response(_detail_payload(item.application, admin))
