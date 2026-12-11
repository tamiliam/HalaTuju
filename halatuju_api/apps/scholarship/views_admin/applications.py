"""Applications: the cockpit list, the detail read, and the officer actions on one application.

Moved verbatim from the package root at code health H12. Part of the `views_admin`
package: every name below is re-exported from `views_admin/__init__.py`, so `urls.py`
and every importer are unchanged.
"""
import logging

from django.db import transaction
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from halatuju.pagination import FlexiblePageNumberPagination
from apps.courses import public as courses_public
from .. import award_withdrawal_chain as withdrawal_chain
from .. import reopen as reopen_service
from .. import review_sla, staff_activity, staff_notifications
from .. import rejection_chip, surface_gates   # rejection_chip: the list's QC rejects in ONE query
from ..document_snapshot import document_snapshot, snapshot_unless_open
from ..models import Referee, ScholarshipApplication
from ..serializers import RefereeSerializer
from ..serializers_admin import AdminApplicationDetailSerializer, AdminApplicationListSerializer
from ..services import (
    admin_reject,
    application_completeness,
    cancel_pending_decline,
    handoff_ready,
    is_ready_for_assignment,
    org_admin_reject,
    set_reporting_date_by_officer,
)
from ..sponsorship import hold_pending_award
from .base import _AdminBase, may_cancel_held_decline, served_write_flags


# ⚠ THE PACKAGE'S name, spelled out — never `__name__`. A submodule logger reads
# `apps.scholarship.views_admin.<module>` and drops every audit line it carries out
# of the Cloud Logging scrape metric. Guarded by `AuditLoggerNameTest` (H11).
logger = logging.getLogger('apps.scholarship.views_admin')


def _detail_payload(app, admin):
    """The detail payload for THIS viewer. A1.11a adds two keys here, not in the serializer (at its
    line budget): `qc_refusal` (TD-483), the code the QC door would refuse this viewer with, from
    the same `qc_separation` rule, so the cockpit hides a QC panel the server would refuse; and
    `rejected_by_unassigned` (TD-227), whether a `/reject/` decline was made by someone other than
    the assigned reviewer. The write flags (POST-AWARD-CUT) are `served_write_flags`, so the cockpit never re-derives them."""
    from .. import qc_separation
    from ..services.decline import rejected_by_unassigned
    from ..services.pre_interview import offer_for as pre_interview_offer
    with snapshot_unless_open(app):   # A2.4: the POSTs that answer with the case read documents once too
        data = AdminApplicationDetailSerializer(app, context={'admin': admin}).data
        data['qc_refusal'] = qc_separation.for_viewer(admin, app)
        data.update(served_write_flags(admin, app))   # the write flags, can_qc, can_close_pre_award, case_stage
        data['rejected_by_unassigned'] = rejected_by_unassigned(app)
        data['withdrawal_request'] = withdrawal_chain.payload_for(app, admin)   # A1.13b; no query unless awarded
        data['pre_interview'] = pre_interview_offer(app, admin)   # #75; no query but at Awaiting review
    return data


class AdminApplicationListView(_AdminBase):
    """The B40 Applications list.

    ⚠ `?programme=<code>` NARROWS; IT DOES NOT FENCE, AND IT IS RE-FENCED SERVER-SIDE.
    The breadcrumb's gift switcher is a DISPLAY preference (`lib/programmeScope`) — it travels as
    an explicit request value, never as a header or a cookie, and this view resolves the code
    inside the caller's OWN organisation before it touches an application. A client that ignores
    the parameter reaches exactly the same rows the org fence already allowed. See
    `AdminScopeListView`'s docstring for why that distinction is load-bearing.

    ⚠ AN UNKNOWN OR CROSS-TENANT CODE IS 404, NEVER "show everything". Silently dropping an
    unrecognised narrowing is precisely the defect this sprint fixes — a heading naming one gift
    over another gift's applicants. The house rule elsewhere is the same: not recognised means
    ask, never substitute.

    ⚠ OMITTED IS A REAL ANSWER and it means EVERY gift this caller may see. Reading a list is not
    deciding something, so with several gifts and no choice the honest answer is the wider one —
    unlike the configuration screens, where a wrong silent pick would EDIT the wrong gift.
    """

    def get(self, request):
        admin = self.get_admin(request)
        if not admin:
            return self._deny()
        # `owning_organisation__configuration`: a row's readiness reads the organisation's
        # `query_answer_days` (org-timing Sprint 1) — joined here so it costs no query a row.
        # org-fence: _case_list_fence — the tenant wall, a reviewer's own cases; partner and finance 403.
        qs, refusal = self._case_list_fence(admin, ScholarshipApplication.objects.select_related(
            'profile', 'cohort', 'assigned_to',
            'owning_organisation__configuration').order_by('-submitted_at'))
        if refusal is not None:
            return refusal   # no B40 scope (partner, finance): no Applications access

        programme_f = (request.GET.get('programme') or '').strip()
        programme = None
        if programme_f:
            programme = self._programme_by_code(admin, programme_f)
            if programme is None:
                return Response({'error': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        if programme is not None:
            # ⚠ REACH THROUGH THE COHORT TOO — the same predicate `programme_delete_blocker` uses.
            # `ScholarshipApplication.programme` is denormalised at first save and SET ONCE, so a
            # cohort moved between gifts leaves its old applications pointing at the OLD gift.
            # Filtering on the column alone would show a gift's own round as empty. Both sides are
            # single-valued FK chains, so this cannot multiply rows.
            qs = qs.filter(Q(programme=programme) | Q(cohort__programme=programme))
        status_f = request.GET.get('status')
        bucket_f = request.GET.get('bucket')
        source_f = request.GET.get('source')   # "Who referred you?" as answered on the application
        assigned_f = request.GET.get('assigned')
        # Free-text search across name / NRIC / phone / email — digits-only for phone+NRIC,
        # and email covers notify_email too (most applicants have no contact_email). Shared
        # with the Students directory via apps.courses.search. notify_email is a direct column
        # here (no to-many join) → no distinct needed.
        qs = courses_public.apply_people_search(
            qs, courses_public.people_search_term(request),  # header first (TD-421: never the URL)
            name='profile__name', nric='profile__nric',
            phone='profile__contact_phone', email='profile__contact_email',
            extra_email='notify_email')
        if status_f:
            qs = qs.filter(status=status_f)
        if bucket_f:
            qs = qs.filter(bucket=bucket_f)
        if source_f:
            # The APPLICATION's own answer, kept at submit (sources Sprint C) — not the profile's.
            qs = qs.filter(referral_code=source_f)
        # Phase C: ?assigned=me|none|<admin_id>
        if assigned_f == 'me':
            qs = qs.filter(assigned_to=admin)
        elif assigned_f == 'none':
            qs = qs.filter(assigned_to__isnull=True)
        elif assigned_f and assigned_f.isdigit():
            qs = qs.filter(assigned_to_id=int(assigned_f))
        # Request #26, owner ruling B: ?parent_call=needed — the students whose parent phone needs a
        # call. super + org_admin only (the roles that see the flag and Record call); inside the fence
        # above, because it narrows `qs` itself. Two queries for the whole set, never one per row.
        if request.GET.get('parent_call') == 'needed':
            if not surface_gates.may_work_students(admin):   # students.edit (M3b G5)
                return self._deny_role()
            from ..parent_call import needing_call_profile_ids
            qs = qs.filter(profile_id__in=needing_call_profile_ids(qs))
        # Overview cards (owner 2026-11-05): `?ready=1` = the "Unassigned" card's cases (Awaiting review,
        # unassigned, undecided, READY: `queries_sla.assignable_now`); `?band=overdue|due_soon|open` = the
        # Overdue / Due-soon / My-open cards' cases (`review_sla.in_band`, with the clocks the Overview reads).
        # Both narrow INSIDE the fence and visibility above; any other value is ignored.
        if request.GET.get('ready') == '1':
            from ..services.queries_sla import assignable_now
            qs = assignable_now(qs)
        if request.GET.get('band') in ('overdue', 'due_soon', 'open'):
            sla_org = None if admin.is_super else admin.owning_organisation
            if sla_org is None and programme is not None:
                sla_org = programme.organisation
            qs = review_sla.in_band(qs, request.GET['band'], now=timezone.now(),
                                    clocks=review_sla.clocks(sla_org))
        qs = withdrawal_chain.narrow_list(qs, request.GET.get('withdrawal'), admin)   # A1.13b: the card's rule
        # TD-162: first-assignment readiness; #73/#74: the caller's "New note"/"New document"; #86: "Returned by QC".
        from ..services.queries_sla import with_open_student_tasks
        qs = review_sla.returned_by_qc(staff_notifications.with_case_marks(with_open_student_tasks(qs), admin))
        qs = courses_public.staff_membership.annotate_holder(qs)   # S6b: each holder's roles, in the SAME query
        # Sorting (?sort=name|source|status|submitted|assigned|merit, ?dir=asc|desc). Default (no sort) = newest
        # submitted first, as before. Name sorts in the DB; merit is COMPUTED (no
        # column), so we materialise the filtered set, sort in Python, then paginate
        # the list (DRF paginates lists fine) — fine at this scale (≈100s of rows).
        sort_f = (request.GET.get('sort') or '').strip()
        desc = (request.GET.get('dir') or '').lower() == 'desc'
        paginator = FlexiblePageNumberPagination()
        if sort_f == 'name':
            qs = qs.order_by('-profile__name' if desc else 'profile__name')
            page = paginator.paginate_queryset(qs, request, view=self)
        elif sort_f == 'source':
            # The Source column: the application's own answer (sources Sprint C).
            qs = qs.order_by('-referral_code' if desc else 'referral_code')
            page = paginator.paginate_queryset(qs, request, view=self)
        elif sort_f == 'status':
            qs = qs.order_by('-status' if desc else 'status')
            page = paginator.paginate_queryset(qs, request, view=self)
        elif sort_f == 'submitted':
            # Submitted-date column. Default (no sort) is already newest-first; this lets
            # the reviewer flip to oldest-first and back.
            qs = qs.order_by('-submitted_at' if desc else 'submitted_at')
            page = paginator.paginate_queryset(qs, request, view=self)
        elif sort_f == 'assigned':
            # Request #50: the Assigned column, by the reviewer's name, ignoring case. Unassigned
            # sorts LAST in both directions, like an absent merit. Within one reviewer, newest
            # submitted first, so the order is stable across pages.
            key = Lower('assigned_to__name')
            qs = qs.order_by(key.desc(nulls_last=True) if desc else key.asc(nulls_last=True),
                             '-submitted_at', '-id')
            # The requester's follow-up on #50: among the unassigned, the ones READY to assign
            # come first — the same gate the assign dropdown uses (`is_ready_for_assignment`, read
            # off the list's EXISTS annotation, so no query per row). Readiness is computed, not a
            # column, so the set is materialised like the merit sort.
            rows = list(qs)
            now = timezone.now()
            unassigned = [a for a in rows if a.assigned_to_id is None]
            ready = {a.pk for a in unassigned if is_ready_for_assignment(a, now)}
            rows = ([a for a in rows if a.assigned_to_id is not None]
                    + [a for a in unassigned if a.pk in ready]
                    + [a for a in unassigned if a.pk not in ready])
            page = paginator.paginate_queryset(rows, request, view=self)
        elif sort_f == 'merit':
            # One 0-100 merit for every route (`exam_questions.merit_100`, third results route S1),
            # so SPM and STPM holders interleave. An absent merit is NOT a low score (#106): it
            # sorts LAST in both directions instead of reading as 0.
            from ..serializers_admin import _application_merit_score
            scored = [(a, _application_merit_score(a)) for a in qs]
            rows = [a for a, m in sorted((r for r in scored if r[1] is not None),
                                         key=lambda r: r[1], reverse=desc)]
            rows += [a for a, m in scored if m is None]
            page = paginator.paginate_queryset(rows, request, view=self)
        else:
            page = paginator.paginate_queryset(qs, request, view=self)
        page = [courses_public.staff_membership.adopt_holder(a) for a in page]   # S6b: no roles query a row
        data = AdminApplicationListSerializer(page, many=True, context=rejection_chip.list_context(page)).data
        return paginator.envelope(
            data,
            results_key='applications',
            total_count=paginator.page.paginator.count,
        )


class AdminApplicationDetailView(_AdminBase):
    case_read_marks = True   # #74: the case read carries the caller's "New document" EXISTS (`seen_on_open`)

    def get(self, request, pk):
        # Read is role-scoped: reviewer only their assigned applicant; partner none.
        app, err = self._scoped_application(request, pk)
        if err:
            return err
        # Access audit (security item D): one structured line per applicant-record
        # open. A compromised/abusive admin scraping records produces a burst of
        # these, which a Cloud Logging alert trips (one admin reading > 30 records
        # in 10 min → email). app_id is a row pk, not PII — no name/NRIC is logged.
        admin = self.get_admin(request)
        logger.info(
            'AUDIT applicant_detail_read admin_id=%s app_id=%s',
            getattr(admin, 'id', '?'), pk,
        )
        # TD-282 — THE ONE PLACE A DOCUMENT SNAPSHOT IS OPENED. Building this payload used to
        # cost 315 database queries with no documents on file and 385 with three, because the
        # verdict, income, anomaly and blocker engines underneath each re-queried
        # `applicant_documents` every time they were asked a question. The snapshot reads them
        # once and every one of those helpers filters that list in Python instead; outside this
        # block they all behave exactly as before. It is safe here because this handler never
        # WRITES `applicant_documents`, so the list cannot go stale while it is open.
        # ⚠ THIS GET IS NOT READ-ONLY, and the first draft of this comment said it was. Building
        # the payload runs `sync_resolution_items`, which creates and resolves ResolutionItem rows
        # and can notify the student by email — driven by verdict facts that now read through
        # the snapshot. So a wrong row here would be PERSISTED AND EMAILED, not just drawn. The
        # rule is "no write to applicant_documents", and the stakes are why the ON==OFF matrix
        # in `test_document_snapshot.py` compares the FIRST open as well as the warmed one.
        staff_notifications.seen_on_open(admin, app)   # #74: the caller's own "New document" rows here
        with document_snapshot(app):
            return Response(_detail_payload(app, admin))

    def patch(self, request, pk):
        """Admin-editable per-application flags: mentoring-candidate. Writes are
        assignment-based (super, or the admin/reviewer this application is assigned to).
        Reviewer assignment itself is the super-only audited endpoint (F7: .../assign/)."""
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        fields = []
        if 'mentoring_candidate' in request.data:
            app.mentoring_candidate = bool(request.data['mentoring_candidate'])
            fields.append('mentoring_candidate')
        # Payments D9: CORRECT the Vircle ID here (without asking the student to redo the Action-Centre
        # task). Digits-only; must pass the D9 rule (or blank to clear). S3 / M4b (TD-664 d): on top of
        # the case's write fence, `surface_gates.may_correct_vircle_id` (a switch, never the role).
        if 'vircle_id' in request.data:
            if not surface_gates.may_correct_vircle_id(admin):
                return self._deny_role()
            from .. import payments
            vid = ''.join(ch for ch in (request.data.get('vircle_id') or '') if ch.isdigit())
            if vid and not payments.valid_vircle_id(vid):
                return Response({'error': 'bad_vircle_id', 'code': 'bad_vircle_id',
                                 'reason': payments.vircle_id_error(vid)},
                                status=status.HTTP_400_BAD_REQUEST)
            # This field decides where money goes, and until 2026-07-30 a change here left NO
            # record of who made it — unlike its sibling `reporting_date_set`. Log BOTH values:
            # the correction only makes sense against what it replaced.
            if vid != (app.vircle_id or ''):
                logger.info('AUDIT vircle_id_set app_id=%s by=%s was=%s now=%s',
                            app.id, (getattr(admin, 'email', '') or '?'),
                            (app.vircle_id or '-'), (vid or '-'))
            app.vircle_id = vid
            fields.append('vircle_id')
        if fields:
            app.save(update_fields=fields)
        return Response(_detail_payload(app, admin))


class AdminVerdictSummaryView(_AdminBase):
    """GET the Check-2 case summary — a short LLM briefing that narrates the (already-decided)
    verdict for the reviewer. Read-only; dark behind VERDICT_CASE_SUMMARY_ENABLED. The FE fetches
    it lazily so the detail GET is never blocked on the model call."""
    def get(self, request, pk):
        app, err = self._scoped_application(request, pk)
        if err:
            return err
        from ..verdict_narrative import verdict_case_summary
        return Response(verdict_case_summary(app))


class AdminVerifyAcceptView(_AdminBase):
    """
    POST .../<pk>/verify-accept/ — the human verification gate.

    The admin confirms a checklist (NRIC, name, results, document) against the
    uploaded MyKad. On accept we set ``profile.nric_verified`` (which LOCKS the
    NRIC — the student can no longer edit it), stamp who/when/what was confirmed,
    and advance the application ``shortlisted`` → ``accepted``.

    This is the single point where NRIC uniqueness is enforced (soft-NRIC): if
    another profile already has this NRIC *verified*, the clash is surfaced (409)
    for the admin to resolve rather than silently double-verifying. (Resolves TD-054.)
    """
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        # Must be a live pre-accept state (not already accepted/rejected/withdrawn).
        if app.status not in ('shortlisted', 'profile_complete', 'interviewing', 'interviewed'):
            return Response(
                {'error': 'Only a live shortlisted/in-review application can be accepted.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # HARD hand-off gate, no override; which parts count is `services/handoff.py` (owner 28 Nov).
        completeness = application_completeness(app)
        ready, missing = handoff_ready(app, completeness)
        if not ready:
            return Response({'error': 'This applicant has not completed every required step yet.',
                             'code': 'incomplete_profile', 'completeness': completeness,
                             'handoff_missing': missing}, status=status.HTTP_400_BAD_REQUEST)
        # HARD audit gate (no override): the reviewer must have RECORDED their verdict
        # (audited the AI's four-fact verdict) before a case can be closed/accepted.
        # See the application-processing-pipeline plan, Check 3.
        if app.verdict_decided_at is None:
            return Response(
                {'error': 'Record your verdict (review the AI’s checks) before accepting.',
                 'code': 'verdict_not_recorded'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        profile = app.profile
        if profile is None:
            return Response({'error': 'Application has no linked profile.'},
                            status=status.HTTP_400_BAD_REQUEST)

        # Soft-NRIC uniqueness is enforced HERE (and only here). A duplicate that
        # was tolerated while unverified must be resolved before a second verify.
        from apps.courses.models import StudentProfile
        if profile.nric and StudentProfile.objects.filter(
            nric=profile.nric, nric_verified=True,
        ).exclude(pk=profile.pk).exists():
            return Response(
                {'error': 'This NRIC is already verified on another account. Resolve the duplicate first.',
                 'code': 'nric_conflict'},
                status=status.HTTP_409_CONFLICT,
            )

        # Verify-&-accept is the highest-stakes admin write: the profile flag and the
        # application status must move together (TD audit 2026-06-14). Wrap both in one
        # transaction so a failure can't strand nric_verified=True with an un-accepted app.
        with transaction.atomic():
            if not profile.nric_verified:
                profile.nric_verified = True
                profile.save(update_fields=['nric_verified'])
            # QC (2026-07): the reviewer's verify-accept ("submit verdict") lands the case in
            # 'interviewed' = AWAITING QC (was 'recommended'). QC then clears it to 'recommended'
            # (qc-decision accept) or reopens it (qc-decision reopen). The reviewer still owns
            # identity verification (nric_verified + checklist) here; TD-378: a QC re-lock keeps that stamp.
            from ..birth_state import stamp_verify_accept
            stamp_verify_accept(app, admin, request.data.get('checklist', {}))
            # Common profile S3: the reviewer's own activity list, in this transaction. The only
            # writer of `verified_at`, so the only door.
            staff_activity.record(admin, staff_activity.VERIFY_ACCEPT, app)
        return Response(_detail_payload(app, admin))


class AdminRejectView(_AdminBase):
    """POST .../<pk>/reject/ {category} — post-shortlist admin rejection (buckets 3 & 4).
    'interview'  = REFUSED HERE AT EVERY STATUS (TD-487 / SEC-19, owner ruling 2026-11-07,
                   below). An interview decline goes record-verdict → submit-decline → QC; the
                   QC decision calls `admin_reject(..., 'interview', ...)` itself. 'interviewed'
                   keeps its TD-481 code `awaiting_qc`; every other status answers
                   400 `interview_decline_needs_qc`. Super included.
    'contractual' = failed post-award steps (allowed from 'recommended'/'sponsored') → generic email.
    Reviewer-gated. The engine buckets (merit/need/ineligible) are NOT settable here."""
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        category = request.data.get('category')
        # ⚠ TD-481 (owner ruling 2026-11-04): A CASE AWAITING QC IS DECLINED ONLY THROUGH THE QC
        # GATE. `_require_app_write` admits the assignee and every `qc` holder (they write org-wide),
        # so this door used to let either decline an 'interviewed' case directly — a QC outcome with
        # no `_require_qc`, no separation guard (`qc_separation.refusal`) and no QC record. The
        # reviewer's road is record-verdict → submit-decline → QC confirm (owner 2026-07-19); the QC
        # decides at `qc-decision` (accept a decline verdict, or reject). A super is refused here too
        # and loses nothing: `_require_qc` admits a super, exempt from separation.
        # The rule sits at THIS door, not in `admin_reject` / `INTERVIEW_REJECT_FROM`: the QC
        # decision itself calls `admin_reject(app, admin, 'interview', ...)` from 'interviewed'.
        if category == 'interview' and app.status == 'interviewed':
            return Response(
                {'error': 'This case is awaiting QC. It is declined through the QC decision, '
                          'not here.',
                 'code': 'awaiting_qc'},
                status=status.HTTP_400_BAD_REQUEST)
        # ⚠ TD-487 / SEC-19 (owner ruling 2026-11-07, option A): the 'interview' bucket is refused
        # at THIS door at every other status too. Before, a case reopened back to 'interviewing'
        # (QC reopen, or a super's reopen-decision) could be declined here with no QC at all. A
        # reviewer's interview decline always goes record-verdict → submit-decline → QC, which is
        # open at shortlisted / profile_complete / interviewing. The org admin's drop of a stuck
        # SHORTLISTED case keeps its own door (`org-reject`); 'contractual' is unchanged.
        if category == 'interview':
            return Response(
                {'error': 'An interview decline goes through Quality check. Record the decline '
                          'verdict and send it to QC.',
                 'code': 'interview_decline_needs_qc'},
                status=status.HTTP_400_BAD_REQUEST)
        # TD-227 (A1.11a): every decline here carries its reason, stored on the case
        # (`rejection_comments`), so a decline by someone other than the assignee is never silent.
        comments = request.data.get('comments')
        comments = comments.strip() if isinstance(comments, str) else ''
        if not comments:
            return Response(
                {'error': 'Say why you are declining. The reason is recorded on the case.',
                 'code': 'comments_required'},
                status=status.HTTP_400_BAD_REQUEST)
        try:
            admin_reject(app, admin, category, comments=comments)
        except ValueError as e:
            code = str(e)  # 'bad_status' | 'bad_category'
            msg = ('Only an accepted applicant can be declined for contractual reasons.'
                   if code == 'bad_status' and category == 'contractual'
                   else 'This applicant cannot be declined from their current status.'
                   if code == 'bad_status' else 'Unknown rejection category.')
            return Response({'error': msg, 'code': code}, status=status.HTTP_400_BAD_REQUEST)
        # Declining a REOPENED decision is a real correction (counting model B).
        reopen_service.close_reopen_with_change(app)
        return Response(_detail_payload(app, admin))


class AdminOrgRejectView(_AdminBase):
    """POST .../<pk>/org-reject/ {comments} — the ORG ADMIN's drop of a stuck SHORTLISTED
    applicant (bucket 'incomplete'). Owner 2026-07-21: "rejection is a super feature; the org
    admin is the super of the organisation", so this is gated tighter than every other
    per-application write — `super` or `org_admin` ONLY. A `qc` or the assigned reviewer, both
    of whom `_require_app_write` would let through, are deliberately refused: this action is
    immediate and irreversible (no cool-off, no cancel window), and it belongs to whoever owns
    the programme, not to whoever is reviewing the case.

    `comments` is REQUIRED (400 comments_required) — a blank reason on an unrecoverable action
    would leave no record of why. Status must be 'shortlisted' (400 bad_status); the cockpit
    renders the card under the same rule (services.ORG_REJECT_FROM)."""
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        # Narrow _require_app_write's set (super/org_admin/qc/assignee) to the two org-super
        # roles. Mirrors the vircle_id correction guard in AdminApplicationFlagsView.
        if not surface_gates.may_decide(admin):   # students.approve (M3b G5); TD-921: reject only, unchanged
            return self._deny_role()
        try:
            org_admin_reject(app, admin, request.data.get('comments'))
        except ValueError as e:
            code = str(e)   # 'bad_status' | 'comments_required'
            msg = ('Say why you are rejecting — the reason is recorded on the case.'
                   if code == 'comments_required'
                   else 'Only a shortlisted applicant can be rejected here.')
            return Response({'error': msg, 'code': code}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_detail_payload(app, admin))   # serves the new `can_write`: the case left the review


class AdminReportingDateView(_AdminBase):
    """POST .../<pk>/reporting-date/ {date: 'YYYY-MM-DD'} — record the date a student reports to
    their institution, when the offer letter carries no readable one (owner 2026-07-23).

    Exists because the date is NOT display-only: `award` sizes the bursary off the course-start
    year derived from it, `payments` gates eligibility on it, and `income_engine` asks a
    continuing student for their semester result off the same signal. A letter without a readable
    date used to leave all three silently defaulting; QC now refuses to accept such a case, and
    this is how the officer clears it.

    Gated by `_require_app_write` — super / org_admin / qc / the assigned reviewer, i.e. whoever
    can already act on the case. Narrower would recreate the deadlock the QC stop is meant to
    resolve: QC bounces the case back precisely so the REVIEWER can fill this in.

    No provenance is stored (owner: a rare one-off, not worth a column). The cockpit distinguishes
    a typed date from a documented one for free — its verified tick reads document corroboration,
    so a hand-typed date renders untick_ed — and WHO typed it is in the AUDIT log."""
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        try:
            set_reporting_date_by_officer(app, admin, request.data.get('date'))
        except ValueError:
            return Response({'error': 'Enter the date the student reports to their institution.',
                             'code': 'date_required'}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_detail_payload(app, admin))   # serves the write flags, as the detail does


class AdminNudgeStudentView(_AdminBase):
    """POST .../<pk>/nudge/ — an org admin manually re-sends the "you haven't submitted yet"
    reminder to a SHORTLISTED student who has consented but not pressed the final Review &
    submit. The manual counterpart to the one-time auto nudge (send_application_nudges cron).

    Gated to super / org_admin ONLY — mirrors AdminOrgRejectView: this belongs to whoever owns
    the programme, not to a reviewer/qc whom `_require_app_write` would also admit. Refuses when
    the student isn't in the consented-but-unsubmitted state (400 not_applicable), or during the
    pre-auto window / cooldown (400 nudge_unavailable). Returns the refreshed detail so the
    cockpit re-reads `nudge` (new sent_at + cooldown)."""
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        if not surface_gates.may_work_students(admin):   # students.edit (M3b G5)
            return self._deny_role()
        from ..nudge import is_applicable, nudge_state, send_nudge
        if not is_applicable(app):
            return Response(
                {'error': 'This reminder only applies to a shortlisted student who has given '
                          'consent but not yet submitted.', 'code': 'not_applicable'},
                status=status.HTTP_400_BAD_REQUEST)
        if not nudge_state(app)['available']:
            return Response(
                {'error': 'A reminder was sent recently — please wait before sending another.',
                 'code': 'nudge_unavailable'}, status=status.HTTP_400_BAD_REQUEST)
        if not send_nudge(app, manual=True):
            return Response(
                {'error': 'The reminder could not be sent — please try again.',
                 'code': 'send_failed'}, status=status.HTTP_502_BAD_GATEWAY)
        logger.info('AUDIT student_nudge app_id=%s by=%s', app.id, getattr(admin, 'email', ''))
        return Response(_detail_payload(app, admin))


class AdminCancelDeclineView(_AdminBase):
    """POST .../<pk>/cancel-decline/ — abort a scheduled-but-unrevealed decline within the
    decline cool-off (the student never saw it). Idempotent. Its own door: a pre-award decline is
    still the assignee's and QC's (`may_cancel_held_decline`, owner 17 Nov)."""
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk, judge=may_cancel_held_decline)
        if err:
            return err
        cancel_pending_decline(app, by_email=getattr(admin, 'email', '') or '')
        return Response(_detail_payload(app, admin))   # serves the new `can_write`; #75: and `pre_interview`, so the door reopens


class AdminHoldAwardView(_AdminBase):
    """POST .../<pk>/hold-award/ — reverse an accepted-but-unconfirmed award within the award
    cool-off (the amount returns to the sponsor; the student never saw confirmation).
    Reviewer-gated. Idempotent."""
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        hold_pending_award(app)
        return Response(_detail_payload(app, admin))   # serves the new `can_write`


class AdminApplicationRefereeView(_AdminBase):
    """
    GET  .../<pk>/referees/  — list referees recorded for an application.
    POST .../<pk>/referees/  — coordinator records a referee at the verify-&-accept
    stage (the referee was moved out of the student flow in the Step-4 redesign).
    """
    def get(self, request, pk):
        if not self.get_admin(request):
            return self._deny()
        app, _err = self._scoped_application(request, pk)
        if _err:
            return _err
        refs = Referee.objects.filter(application=app)
        return Response({'referees': RefereeSerializer(refs, many=True).data})

    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        serializer = RefereeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ref = Referee.objects.create(application=app, **serializer.validated_data)
        return Response(RefereeSerializer(ref).data, status=status.HTTP_201_CREATED)


class AdminRefereeDetailView(_AdminBase):
    """DELETE .../<pk>/referees/<ref_id>/ — remove a referee from the application."""
    def delete(self, request, pk, ref_id):
        _app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        ref = Referee.objects.filter(pk=ref_id, application_id=pk).first()
        if ref is None:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        ref.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
