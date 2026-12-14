"""Sponsor-facing profiles: the vision re-run, the AI blurb, and what a sponsor may see.

Moved verbatim from the package root at code health H12. Part of the `views_admin`
package: every name below is re-exported from `views_admin/__init__.py`, so `urls.py`
and every importer are unchanged.
"""
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from .. import pool, profile_finalise
from ..models import ApplicantDocument, SponsorProfile
from ..sgd_conversion import AdminApplicantDocumentSerializer
from ..serializers_admin import SponsorProfileSerializer
from ..staff_lifecycle import PAST_AWARD, case_stage
from .applications import _detail_payload
from .base import _AdminBase


class AdminRunVisionView(_AdminBase):
    """
    POST .../<pk>/documents/<doc_id>/re-run-vision/ — re-run a document's automatic
    read. **IC / parent-IC** → MyKad OCR (identity soft signal). **Supporting docs**
    (results slip, income proofs, bills, offer letter) → the soft name/address match
    PLUS the doc-assist field extraction — i.e. the results-slip **GRADES** read (S2).
    This is an admin action and **FORCES** the (billable) extraction regardless of the
    cost knob / hourly throttle (the admin clicked it deliberately). The verify-&-accept
    stays the real identity gate. Returns the updated document. Past the award it stays open to
    the case's writers (review round 2, P1): the post-award bank statement is read here too.
    """
    def post(self, request, pk, doc_id):
        # Re-running a (billable) document read is a reviewer-gated WRITE action — it was
        # previously only scope-checked, letting a read-only admin trigger it (TD audit 2026-06-14).
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        # org-fence: parent application already fenced by _require_app_write above.
        doc = ApplicantDocument.objects.filter(pk=doc_id, application_id=pk).first()
        if doc is None:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        # Shared with the bulk reextract command so the per-doc + batch reads can't drift.
        from ..genuineness.sample_stamp import is_sample_flagged
        from ..reextract import reextract_document
        # The upload's sample check (H9) marked this REPLACED copy a sample? Asked BEFORE the re-read
        # (it never repeats that check and its fresh read drops the mark) and kept on the row, so the
        # re-judge skips it on this and every later Re-run. A live copy writes nothing.
        plan = doc.read_plan or {}
        if doc.superseded_at is not None and not plan.get('was_sample') and is_sample_flagged(doc):
            doc.read_plan = {**plan, 'was_sample': True}
            doc.save(update_fields=['read_plan'])
        if not reextract_document(doc):
            return Response({'error': 'This document type has no automatic check to re-run.'},
                            status=status.HTTP_400_BAD_REQUEST)
        # Owner 2026-11-24 (#945): a REPLACED copy that now reads better than the live copy is judged
        # again with the upload's own keep-better rule (here only — never in the shared read). A live
        # copy is answered exactly as before. The re-judge never raises (a failure is logged and the
        # slot left as it was); only a swap changes the row this answers with.
        if doc.superseded_at is not None:
            from ..rerun_rejudge import rejudge_after_rerun
            if rejudge_after_rerun(doc):
                doc.refresh_from_db()
        # Chip standard S1: the OFFICER's payload (officer chips, and the officer-only fields), the same
        # serializer the cockpit's document list uses. No extra query: the document's application,
        # which those fields read, is already loaded by the base payload.
        return Response(AdminApplicantDocumentSerializer(doc).data)


class AdminGenerateProfileView(_AdminBase):
    """POST .../<pk>/generate-profile/ — the pre-award STEP-3 sponsor-profile draft (billable).
    Refused past the award (review round 2, P1): no funded-stage flow asks for it (the cockpit
    never calls it; a fallen-through award is back at an open status, where it works), and a
    regenerate turns a published profile back into a draft."""
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        if case_stage(app) == PAST_AWARD:
            return self._case_closed(app)
        # Optional output language ('en'/'ms'); defaults to the applicant's locale.
        # Shared store path (Check 2 STEP 3): same as the auto-trigger, with claim-gating.
        from ..services import generate_ready_profile
        sp, error = generate_ready_profile(app, language=request.data.get('language'))
        if error is not None:
            return Response({'error': error}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(SponsorProfileSerializer(sp).data)


class AdminFinaliseProfileView(_AdminBase):
    """Phase D: POST .../<pk>/finalise-profile/ — the second Gemini pass that refines the
    existing draft profile with the SUBMITTED interview's findings → ``final_markdown``.
    Reviewer-gated, admin-on-demand. Requires both a draft and a submitted interview.

    ⚠ A2.1 review (L1): it RE-QUEUES the profile for the ``finalise-profiles`` cron (pending,
    attempts 0, a new token) instead of calling Gemini inline; this is the retry after 'failed'.
    Only the queue columns are saved, so it can never revert a row a running job is writing.
    Refused past the award as generate-profile is (review round 3): the queued cron pass is billable."""
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        if case_stage(app) == PAST_AWARD:
            return self._case_closed(app)
        result, sp = profile_finalise.queue_finalise(app, request.data.get('language'))
        if sp is None:
            message = {'no_draft': 'Draft a profile first.',
                       'no_interview': 'Submit an interview first.'}[result['code']]
            return Response({'error': message, 'code': result['code']},
                            status=status.HTTP_400_BAD_REQUEST)
        sp.save(update_fields=profile_finalise.QUEUE_FIELDS)
        return Response(SponsorProfileSerializer(sp).data)


class AdminPublishAnonProfileView(_AdminBase):
    """Phase E2: POST .../<pk>/anon-profile/publish/ {publish: true|false} — the
    human gate that makes the anonymous profile visible in the sponsor pool (with
    an active share consent). Reviewer-gated. Requires a generated anon profile."""
    def post(self, request, pk):
        _app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        sp = SponsorProfile.objects.filter(application_id=pk).first()
        if sp is None or not sp.anon_markdown.strip():
            return Response({'error': 'Generate an anonymous profile first.', 'code': 'no_anon'},
                            status=status.HTTP_400_BAD_REQUEST)
        publish = request.data.get('publish', True)
        if publish:
            # Backstop: refuse to publish a profile that leaks the student's forbidden
            # PII (name/NRIC/phone/email — school + town are allowed by the 2026-06-15 policy).
            leaks = pool.scan_profile_pii(sp.anon_markdown, getattr(sp.application, 'profile', None))
            if leaks:
                return Response(
                    {'error': 'The anonymous profile may contain identifying details — regenerate before publishing.',
                     'code': 'anon_identifier_leak', 'fields': leaks},
                    status=status.HTTP_400_BAD_REQUEST)
        sp.anon_published = bool(publish)
        sp.anon_published_at = timezone.now() if publish else None
        # F3: mark this student for the next real-time sponsor alert. Resetting on
        # both publish AND unpublish means a re-published student is alerted again
        # (no synchronous fan-out here — the hourly job picks them up).
        sp.realtime_notified_at = None
        sp.save(update_fields=['anon_published', 'anon_published_at', 'realtime_notified_at', 'updated_at'])
        return Response(SponsorProfileSerializer(sp).data)


class AdminSuggestGapsView(_AdminBase):
    """Phase B: admin-on-demand Gemini interview gap-spotter. One Gemini call →
    up to 3 suggested interview questions stored on the application, shown beside the
    deterministic pre-interview flags. With ``append: true`` it generates 3 MORE
    (not repeating the existing ones) and appends; otherwise it replaces with a
    fresh set of 3. Reviewer-gated (billable)."""
    def post(self, request, pk):
        app, admin, err = self._require_open_case(request, pk)
        if err:
            return err
        from ..gap_engine import generate_interview_gaps
        append = bool(request.data.get('append'))
        existing = app.interview_gaps or []
        result = generate_interview_gaps(
            app, language=request.data.get('language'),
            existing=existing if append else None)
        if 'error' in result:
            return Response({'error': result['error']}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        app.interview_gaps = (existing + result['gaps']) if append else result['gaps']
        app.interview_gaps_run_at = timezone.now()
        app.save(update_fields=['interview_gaps', 'interview_gaps_run_at'])
        return Response(_detail_payload(app, admin))


class AdminProfileEditView(_AdminBase):
    def put(self, request, pk):
        _app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        sp = SponsorProfile.objects.filter(application_id=pk).first()
        if sp is None:
            return Response({'error': 'No profile drafted yet'}, status=status.HTTP_404_NOT_FOUND)
        sp.edited_markdown = request.data.get('edited_markdown', '')
        new_status = request.data.get('status')
        if new_status in ('draft', 'approved'):
            sp.status = new_status
        sp.save()
        return Response(SponsorProfileSerializer(sp).data)


class AdminPublishProfileView(_AdminBase):
    def post(self, request, pk):
        _app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        sp = SponsorProfile.objects.filter(application_id=pk).first()
        if sp is None or not sp.current_markdown.strip():
            return Response({'error': 'Nothing to publish.'}, status=status.HTTP_400_BAD_REQUEST)
        sp.status = 'published'
        sp.published_at = timezone.now()
        sp.save()
        return Response(SponsorProfileSerializer(sp).data)
