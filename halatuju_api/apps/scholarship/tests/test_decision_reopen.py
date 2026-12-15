"""Decision reopen / cancel-reopen — reversing a finalised decision.

Covers: a reopen (a super, or Manage applications `students.manage` inside the organisation fence since
TD-921; was super-only) holds the sponsor profile from the pool + opens an audit
row; cancel restores the prior published state with NO reviewer correction;
re-recording (record-verdict / reject) closes the reopen as a real correction
(counting model B) and the corrections count surfaces internally.
"""
import datetime
from unittest.mock import patch

import jwt
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses.models import PartnerAdmin, StudentProfile
from apps.scholarship.models import (
    DecisionReopen, InterviewSession, ScholarshipApplication, ScholarshipCohort,
    SponsorProfile,
)
from apps.scholarship.tests.factories import answered_findings

TEST_JWT_SECRET = 'test-supabase-jwt-secret'
SUPER, REVIEWER, STUDENT = 'reopen-super', 'reopen-reviewer', 'reopen-student'


# QC refuses to accept a case with no reporting date (owner 2026-07-23) - it sizes the
# bursary, so a missing one is no longer acceptable at the gate. A fresh-entrant date,
# matching the cohort year, so these suites' existing amount assertions are unchanged.
_QC_REPORTING_DATE = datetime.date(2026, 6, 8)


def _token(uid):
    return jwt.encode({'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
                      TEST_JWT_SECRET, algorithm='HS256')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestDecisionReopen(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.cohort = ScholarshipCohort.objects.create(code='c', name='B40', year=2026)
        self.profile = StudentProfile.objects.create(
            supabase_user_id=STUDENT, nric='030303-14-1234', name='Priya')
        self.reviewer = PartnerAdmin.objects.create(
            supabase_user_id=REVIEWER, role='reviewer', is_active=True, name='Rev', email='r@x.com',
            first_seen_at=timezone.now())   # signed in: a never-signed-in invitee is not working staff
        self.superadmin = PartnerAdmin.objects.create(
            supabase_user_id=SUPER, role='super', is_active=True, name='Boss', email='s@x.com')
        # A decided, accepted application with a PUBLISHED sponsor profile.
        self.app = ScholarshipApplication.objects.create(reporting_date=_QC_REPORTING_DATE, 
            cohort=self.cohort, profile=self.profile, status='recommended',
            assigned_to=self.reviewer, verdict_decided_at=timezone.now(),
            officer_verdict={'identity': 'pass', 'academic': 'pass',
                             'income': 'pass', 'pathway': 'pass', 'overall': 'accept'})
        self.sp = SponsorProfile.objects.create(
            application=self.app, draft_markdown='## Draft', anon_markdown='## Pool',
            anon_published=True, anon_published_at=timezone.now())

    def _auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')

    def _reopen_url(self):
        return f'/api/v1/admin/scholarship/applications/{self.app.id}/reopen-decision/'

    def _cancel_url(self):
        return f'/api/v1/admin/scholarship/applications/{self.app.id}/cancel-reopen/'

    def _record_url(self):
        return f'/api/v1/admin/scholarship/applications/{self.app.id}/record-verdict/'

    # ── reopen ───────────────────────────────────────────────────────────────
    def test_reopen_holds_profile_and_opens_audit_row(self):
        self._auth(SUPER)
        r = self.client.post(self._reopen_url(), {'reason': 'Income mis-read by reviewer.'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db(); self.sp.refresh_from_db()
        self.assertIsNotNone(self.app.decision_reopened_at)        # panel unlocks
        self.assertFalse(self.sp.anon_published)                   # held from the pool
        self.assertIsNone(self.sp.anon_published_at)
        row = DecisionReopen.objects.get(application=self.app)
        self.assertIsNone(row.closed_at)                          # open
        self.assertTrue(row.was_published)
        self.assertEqual(row.reviewer_id, self.reviewer.id)        # attributed to the reviewer
        self.assertEqual(row.reopened_by, 's@x.com')
        self.assertFalse(row.resulted_in_change)
        # The detail GET surfaces the reopened state + reason for the banner.
        body = r.json()
        self.assertIsNotNone(body['decision_reopened_at'])
        self.assertEqual(body['decision_reopen_reason'], 'Income mis-read by reviewer.')

    def test_reopen_requires_reason(self):
        self._auth(SUPER)
        r = self.client.post(self._reopen_url(), {'reason': '   '}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'reason_required')

    def test_reopen_requires_a_recorded_decision(self):
        self.app.verdict_decided_at = None
        self.app.save(update_fields=['verdict_decided_at'])
        self._auth(SUPER)
        r = self.client.post(self._reopen_url(), {'reason': 'x'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'not_decided')

    def test_double_reopen_rejected(self):
        self._auth(SUPER)
        self.client.post(self._reopen_url(), {'reason': 'first'}, format='json')
        r = self.client.post(self._reopen_url(), {'reason': 'again'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'already_reopened')

    def test_reviewer_cannot_reopen(self):
        # TD-921: was "non-super 403"; now "no Manage applications (students.manage) 403" - this reviewer holds none.
        self._auth(REVIEWER)
        r = self.client.post(self._reopen_url(), {'reason': 'x'}, format='json')
        self.assertEqual(r.status_code, 403)

    # ── reopen returns an accepted case to the decision point (interviewed) ───
    def test_reopen_moves_accepted_to_interviewed(self):
        from apps.scholarship import reopen as reopen_service
        reopen_service.reopen_decision(self.app, by_admin=self.superadmin, reason='wrong institution')
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, 'interviewed')

    def test_cancel_reopen_restores_accepted_status(self):
        from apps.scholarship import reopen as reopen_service
        reopen_service.reopen_decision(self.app, by_admin=self.superadmin, reason='check')
        reopen_service.cancel_reopen(self.app)
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, 'recommended')

    def test_reopen_refuses_a_pending_decline(self):
        # RE-POINTED by TD-349 (2026-10-06): this asserted the reopen CLEARED the pending markers,
        # which is the defect — a reopen of a 'rejected' case left it unmasked with no email.
        # A pending decline is now refused ('decline_pending'); cancel it instead. Nothing moves.
        from datetime import timedelta
        self.app.pending_rejection_category = 'contractual'
        self.app.decline_due_at = timezone.now() + timedelta(days=7)
        self.app.pending_decline_by = 's@x.com'
        self.app.save(update_fields=['pending_rejection_category', 'decline_due_at', 'pending_decline_by'])
        from apps.scholarship import reopen as reopen_service
        with self.assertRaises(reopen_service.ReopenError) as caught:
            reopen_service.reopen_decision(self.app, by_admin=self.superadmin, reason='reconsider')
        self.assertEqual(caught.exception.code, 'decline_pending')
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, 'recommended')
        self.assertEqual(self.app.pending_rejection_category, 'contractual')
        self.assertIsNone(self.app.decision_reopened_at)

    def test_reject_after_reopen_is_interview_not_contractual(self):
        # Reopen an accepted case → 'interviewed'; declining then buckets as 'interview'
        # (reviewed-but-not-selected), NOT 'contractual'. Cool-off is 0 in tests → immediate.
        from apps.scholarship import reopen as reopen_service
        from apps.scholarship.services import admin_reject
        reopen_service.reopen_decision(self.app, by_admin=self.superadmin, reason='private college')
        self.app.refresh_from_db()
        admin_reject(self.app, self.superadmin, 'interview')
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, 'rejected')
        self.assertEqual(self.app.rejection_category, 'interview')

    # ── cancel-reopen (no change → restore, no correction) ───────────────────
    def test_cancel_restores_published_state_without_counting(self):
        self._auth(SUPER)
        self.client.post(self._reopen_url(), {'reason': 'check something'}, format='json')
        r = self.client.post(self._cancel_url(), {}, format='json')
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db(); self.sp.refresh_from_db()
        self.assertIsNone(self.app.decision_reopened_at)          # re-locked
        self.assertTrue(self.sp.anon_published)                   # restored to the pool
        row = DecisionReopen.objects.get(application=self.app)
        self.assertIsNotNone(row.closed_at)
        self.assertFalse(row.resulted_in_change)                  # NOT a correction
        # No correction counted against the reviewer.
        self.assertEqual(self._corrections_for(self.reviewer.id), 0)

    def test_cancel_without_open_reopen_400(self):
        self._auth(SUPER)
        r = self.client.post(self._cancel_url(), {}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'not_reopened')

    # ── re-record (real change → correction counts) ──────────────────────────
    @patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False)
    @patch('apps.scholarship.profile_finalise.generate_anon_blurb', return_value='')
    @patch('apps.scholarship.profile_finalise.refine_sponsor_profile')
    def test_rerecord_counts_correction_then_republishes_at_qc(self, mock_refine, _blurb, _down):
        mock_refine.return_value = {'markdown': '## Corrected', 'model_used': 'gemini-3.8-flash'}
        # TD-253: a REOPENED decision is the reviewer's again, so its interview must be complete.
        InterviewSession.objects.create(application=self.app, status='submitted', submitted_at=timezone.now(),
                                        findings=answered_findings(self.app))
        self._auth(SUPER)
        self.client.post(self._reopen_url(), {'reason': 'wrong income verdict'}, format='json')
        self.app.refresh_from_db(); self.sp.refresh_from_db()
        self.assertFalse(self.sp.anon_published)                  # held during reopen
        self.assertEqual(self.app.status, 'interviewed')          # recommended → awaiting QC
        # Re-record the (corrected) decision with finalise → regenerate the profile, but publishing
        # is now bound to QC-Accept, so the case is NOT republished here (it re-enters AWAITING QC).
        r = self.client.post(self._record_url(), {
            'officer_verdict': {'identity': 'pass', 'academic': 'pass', 'income': 'pass',
                                'pathway': 'pass', 'overall': 'accept'},
            'reason': 'corrected', 'finalise': True}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()['finalise_result']['ok'])
        self.assertFalse(r.json()['finalise_result']['published'])   # verdict never publishes
        self.app.refresh_from_db(); self.sp.refresh_from_db()
        self.assertIsNone(self.app.decision_reopened_at)          # re-locked
        self.assertFalse(self.sp.anon_published)                  # NOT yet republished — awaiting QC
        row = DecisionReopen.objects.get(application=self.app)
        self.assertTrue(row.resulted_in_change)                   # COUNTS
        self.assertIsNotNone(row.closed_at)
        self.assertEqual(self._corrections_for(self.reviewer.id), 1)
        # A2.1: the request only queued the profile; the cron writes it (still unpublished).
        mock_refine.assert_not_called()
        # (This fixture carries no documents, so the V5 QC gap floor would refuse on an all-gaps
        # verdict; patch the verdict seam to a clean read — the floor is covered in test_qc_gate.py.)
        qc_url = f'/api/v1/admin/scholarship/applications/{self.app.id}/qc-decision/'
        # A2.1 review (M1): while the corrected profile is still being written, QC-Accept refuses —
        # otherwise it would publish the STALE '## Pool' text and nobody would read the new one.
        with patch('apps.scholarship.views_admin.verdict.build_verdict', return_value=[]):
            early = self.client.post(qc_url, {'decision': 'accept'}, format='json')
        self.assertEqual((early.status_code, early.json()['code']), (400, 'profile_pending'))
        self.app.refresh_from_db(); self.sp.refresh_from_db()
        self.assertEqual((self.app.status, self.sp.anon_published, self.sp.anon_markdown),
                         ('interviewed', False, '## Pool'))
        from apps.scholarship import profile_finalise
        profile_finalise.run_pending()
        self.sp.refresh_from_db()
        self.assertEqual((self.sp.anon_markdown, self.sp.anon_published), ('## Corrected', False))
        # QC reads the corrected profile and clears the case → NOW it publishes, with that text.
        with patch('apps.scholarship.views_admin.verdict.build_verdict', return_value=[]):
            qc = self.client.post(qc_url, {'decision': 'accept'}, format='json')
        self.assertEqual(qc.status_code, 200)
        self.app.refresh_from_db(); self.sp.refresh_from_db()
        self.assertEqual(self.app.status, 'recommended')
        self.assertTrue(self.sp.anon_published)                   # republished at QC-Accept
        self.assertEqual(self.sp.anon_markdown, '## Corrected')   # the text QC read

    @patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False)
    @patch('apps.scholarship.profile_finalise.generate_anon_blurb', return_value='')
    @patch('apps.scholarship.profile_finalise.refine_sponsor_profile')
    def test_qc_accept_refuses_when_the_corrected_profile_failed(self, mock_refine, _blurb, _down):
        # A2.1 re-review (Med): the corrected profile's job failed every attempt. QC-Accept must
        # refuse, or it publishes the OLD '## Pool' text the reopen said was wrong.
        mock_refine.return_value = {'error': 'boom'}
        InterviewSession.objects.create(application=self.app, status='submitted', submitted_at=timezone.now(),
                                        findings=answered_findings(self.app))
        self._auth(SUPER)
        self.client.post(self._reopen_url(), {'reason': 'wrong income verdict'}, format='json')
        r = self.client.post(self._record_url(), {
            'officer_verdict': {'identity': 'pass', 'academic': 'pass', 'income': 'pass',
                                'pathway': 'pass', 'overall': 'accept'},
            'reason': 'corrected', 'finalise': True}, format='json')
        self.assertEqual(r.status_code, 200)
        from apps.scholarship import profile_finalise
        for _ in range(profile_finalise.MAX_ATTEMPTS + 1):
            profile_finalise.run_pending()
        self.sp.refresh_from_db()
        self.assertEqual(self.sp.finalise_state, 'failed')
        qc_url = f'/api/v1/admin/scholarship/applications/{self.app.id}/qc-decision/'
        with patch('apps.scholarship.views_admin.verdict.build_verdict', return_value=[]):
            qc = self.client.post(qc_url, {'decision': 'accept'}, format='json')
        self.assertEqual((qc.status_code, qc.json()['code']), (400, 'profile_failed'))
        self.app.refresh_from_db(); self.sp.refresh_from_db()
        self.assertEqual((self.app.status, self.sp.anon_published, self.sp.anon_markdown),
                         ('interviewed', False, '## Pool'))

    @patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False)
    @patch('apps.scholarship.profile_finalise.generate_anon_blurb', return_value='')
    @patch('apps.scholarship.profile_finalise.refine_sponsor_profile')
    def test_a_rerecord_without_finalise_supersedes_a_queued_profile(self, mock_refine, _b, _d):
        # A2.1 review (L3): a profile queued for the OLD verdict must never be written after the
        # verdict changed without asking for a new one.
        InterviewSession.objects.create(application=self.app, status='submitted', submitted_at=timezone.now(),
                                        findings=answered_findings(self.app))
        self._auth(SUPER)
        self.client.post(self._reopen_url(), {'reason': 'wrong income verdict'}, format='json')
        from apps.scholarship import profile_finalise
        self.app.refresh_from_db()
        _, row = profile_finalise.queue_finalise(self.app, 'en')
        row.save(update_fields=profile_finalise.QUEUE_FIELDS)
        r = self.client.post(self._record_url(), {
            'officer_verdict': {'identity': 'pass', 'academic': 'pass', 'income': 'pass',
                                'pathway': 'pass', 'overall': 'accept'},
            'reason': 'corrected'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.sp.refresh_from_db()
        self.assertEqual(self.sp.finalise_state, '')
        self.assertEqual(profile_finalise.run_pending()['done'], 0)
        mock_refine.assert_not_called()

    @patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False)
    @patch('apps.scholarship.profile_finalise.generate_anon_blurb', return_value='')
    @patch('apps.scholarship.profile_finalise.refine_sponsor_profile')
    def test_reopen_keeps_the_verdict_date_and_the_answers_and_a_rerecord_restamps(self, _r, _b, _d):
        # TD-673: the second look and the QC panel's tap reset key on `verdict_decided_at`. Pin it:
        # Reopen NEVER touches the date (nor the stored second-look answers); only re-recording
        # a verdict writes a new date, and that write drops the answers that judged the old one.
        InterviewSession.objects.create(application=self.app, status='submitted', submitted_at=timezone.now(),
                                        findings=answered_findings(self.app))
        old = timezone.now() - datetime.timedelta(days=30)
        self.app.verdict_decided_at = old
        self.app.officer_verdict = {**self.app.officer_verdict, 'qc_fact_checks': {'income': 'agreed'}}
        self.app.save(update_fields=['verdict_decided_at', 'officer_verdict'])
        self._auth(SUPER)
        r = self.client.post(self._reopen_url(), {'reason': 'wrong income verdict'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        self.assertEqual(self.app.verdict_decided_at, old)                       # date kept
        self.assertEqual(self.app.officer_verdict['qc_fact_checks'], {'income': 'agreed'})   # answers kept
        r = self.client.post(self._record_url(), {
            'officer_verdict': {'identity': 'pass', 'academic': 'pass', 'income': 'pass',
                                'pathway': 'pass', 'overall': 'accept'},
            'reason': 'corrected'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        self.assertGreater(self.app.verdict_decided_at, old)                     # re-stamped
        self.assertNotIn('qc_fact_checks', self.app.officer_verdict)             # old answers dropped

    @patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False)
    @patch('apps.scholarship.profile_finalise.generate_anon_blurb', return_value='')
    @patch('apps.scholarship.profile_finalise.refine_sponsor_profile')
    def test_a_profile_queued_during_a_reopen_never_rides_back_on_cancel(self, mock_refine, _b, _d):
        # A2.1 review: a reopen holds the published profile back; cancelling republishes it as it
        # stands. A worker run in between must not swap new, unread text in under it.
        mock_refine.return_value = {'markdown': '## Unread', 'model_used': 'gemini-3.8-flash'}
        InterviewSession.objects.create(application=self.app, status='submitted', submitted_at=timezone.now(),
                                        findings=answered_findings(self.app))
        self._auth(SUPER)
        self.client.post(self._reopen_url(), {'reason': 'check something'}, format='json')
        from apps.scholarship import profile_finalise
        self.app.refresh_from_db()
        _, row = profile_finalise.queue_finalise(self.app, 'en')
        row.save(update_fields=profile_finalise.QUEUE_FIELDS)
        self.assertEqual(profile_finalise.run_pending()['done'], 1)
        self.sp.refresh_from_db()
        self.assertEqual((self.sp.final_markdown, self.sp.anon_markdown), ('## Unread', '## Pool'))
        self.assertEqual(self.client.post(self._cancel_url(), {}, format='json').status_code, 200)
        self.sp.refresh_from_db()
        self.assertEqual((self.sp.anon_published, self.sp.anon_markdown), (True, '## Pool'))

    def test_reject_after_reopen_counts_correction_and_stays_unpublished(self):
        # RE-POINTED by TD-481 (2026-11-04): the decline used to go straight through `/reject/` at
        # 'interviewed', which is the hole — a case AWAITING QC is declined only through the QC gate.
        # The road now: reopen (→ 'interviewed') → re-record a DECLINE verdict (closes the reopen as
        # a correction) → QC decision 'accept' upholds the decline (a super passes the QC gate).
        # Every assertion below is as before; only the road changed.
        InterviewSession.objects.create(application=self.app, status='submitted', submitted_at=timezone.now(),
                                        findings=answered_findings(self.app))   # TD-253 decision gate
        self._auth(SUPER)
        self.client.post(self._reopen_url(), {'reason': 'should be declined'}, format='json')
        # Reopen moved the accepted case back to 'interviewed' (AWAITING QC): `/reject/` refuses it.
        r = self.client.post(
            f'/api/v1/admin/scholarship/applications/{self.app.id}/reject/',
            {'category': 'interview'}, format='json')
        self.assertEqual((r.status_code, r.json()['code']), (400, 'awaiting_qc'))
        r = self.client.post(self._record_url(), {
            'officer_verdict': {'identity': 'pass', 'academic': 'pass', 'income': 'pass',
                                'pathway': 'pass', 'overall': 'decline'},
            'reason': 'private college'}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        r = self.client.post(
            f'/api/v1/admin/scholarship/applications/{self.app.id}/qc-decision/',
            {'decision': 'accept'}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.app.refresh_from_db(); self.sp.refresh_from_db()
        self.assertEqual(self.app.status, 'rejected')
        self.assertEqual(self.app.rejection_category, 'interview')   # reviewed-but-not-selected
        self.assertIsNone(self.app.decision_reopened_at)
        self.assertFalse(self.sp.anon_published)                  # a decline never republishes
        row = DecisionReopen.objects.get(application=self.app)
        self.assertTrue(row.resulted_in_change)
        self.assertEqual(self._corrections_for(self.reviewer.id), 1)

    # ── reopen unlocks the whole case (Check 2 + Interview), not just the panel ──
    def test_reopen_unlocks_querying(self):
        from apps.scholarship import services
        self.assertTrue(services.querying_locked(self.app))    # accepted → Check 2 locked
        self.app.decision_reopened_at = timezone.now()
        self.app.save(update_fields=['decision_reopened_at'])
        self.assertFalse(services.querying_locked(self.app))   # reopened → unlocked

    def test_reopened_interview_edits_submitted_session_in_place(self):
        InterviewSession.objects.create(
            application=self.app, status='submitted', submitted_at=timezone.now(),
            findings={'a': {'verdict': 'resolved', 'rationale': 'ok'}})
        self.app.decision_reopened_at = timezone.now()
        self.app.save(update_fields=['decision_reopened_at'])
        self._auth(SUPER)
        r = self.client.post(
            f'/api/v1/admin/scholarship/applications/{self.app.id}/interview/',
            {'findings': {'a': {'verdict': 'resolved', 'rationale': 'edited'}}}, format='json')
        self.assertEqual(r.status_code, 200)
        # Edited in place — no duplicate session spawned (the app #15 trap).
        self.assertEqual(InterviewSession.objects.filter(application=self.app).count(), 1)

    # ── corrections count surfaces internally ────────────────────────────────
    def _corrections_for(self, reviewer_id):
        """Read the reviewer's corrections tally from the assignable-admins endpoint."""
        self._auth(SUPER)
        r = self.client.get('/api/v1/admin/scholarship/assignable-admins/')
        self.assertEqual(r.status_code, 200)
        for a in r.json()['admins']:
            if a['id'] == reviewer_id:
                return a['corrections']
        return None

    def test_assignable_admins_exposes_corrections(self):
        self.assertEqual(self._corrections_for(self.reviewer.id), 0)


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestDecisionTrailSerializer(TestCase):
    """`last_decision_reopen` surfaces the reviewer-recommend → QC-reopen(reason) → decline
    thread on a decided case, so the cockpit record no longer hides the flip behind a lone
    'Declined by …' line (the #51 case)."""

    def setUp(self):
        self.cohort = ScholarshipCohort.objects.create(code='c', name='B40', year=2026)
        self.profile = StudentProfile.objects.create(
            supabase_user_id='trail-student', nric='030303-05-0068', name='Vitharsna')
        self.reviewer = PartnerAdmin.objects.create(
            supabase_user_id='trail-rev', role='reviewer', is_active=True,
            name='Kaneswaran Sinakalai', email='kaneswaran@x.com')
        self.app = ScholarshipApplication.objects.create(reporting_date=_QC_REPORTING_DATE, 
            cohort=self.cohort, profile=self.profile, status='rejected',
            assigned_to=self.reviewer, rejection_category='interview',
            rejected_by='qc@x.com', rejected_at=timezone.now())

    def _data(self):
        from apps.scholarship.serializers_admin import AdminApplicationDetailSerializer
        return AdminApplicationDetailSerializer(self.app).data

    def test_null_when_never_reopened(self):
        self.assertIsNone(self._data()['last_decision_reopen'])

    def test_surfaces_latest_reopen_thread(self):
        DecisionReopen.objects.create(
            application=self.app, reviewer=self.reviewer, reopened_by='qc@x.com',
            reason='5A- is the absolute minimum; grades not met so the application fails.',
            resulted_in_change=True, closed_at=timezone.now())
        ro = self._data()['last_decision_reopen']
        self.assertIsNotNone(ro)
        self.assertEqual(ro['reviewer_name'], 'Kaneswaran Sinakalai')
        self.assertEqual(ro['reopened_by'], 'qc@x.com')
        self.assertIn('absolute minimum', ro['reason'])
        self.assertTrue(ro['resulted_in_change'])

    def test_returns_most_recent_reopen(self):
        # TD-775: explicit, distinct reopen times (Windows' clock tick could make them equal).
        now = timezone.now()
        first = DecisionReopen.objects.create(
            application=self.app, reviewer=self.reviewer, reopened_by='qc@x.com',
            reason='first', closed_at=now)
        latest = DecisionReopen.objects.create(
            application=self.app, reviewer=self.reviewer, reopened_by='qc@x.com',
            reason='second and latest')
        DecisionReopen.objects.filter(pk=first.pk).update(created_at=now - datetime.timedelta(hours=1))
        DecisionReopen.objects.filter(pk=latest.pk).update(created_at=now)
        self.assertEqual(self._data()['last_decision_reopen']['reason'], 'second and latest')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTD476ReopenNeverStrandsAnAssigneeWithoutReview(TestCase):
    """TD-476 (A1.10a), REWRITTEN at TD-613 (2026-11-15): a reopen that leaves the case WHERE IT IS
    (a decline that has gone, a funded case) used to be REFUSED (`reviewer_cannot_review`) when the
    assigned officer no longer held `review`. Under R5 that left the case stuck for ever, so the
    reopen now SUCCEEDS and the case derives `needs_new_holder`: it may change hands at its status
    (`services.is_assignable`). A reopen that steps the case back is unchanged."""
    setUp = TestDecisionReopen.setUp
    _auth = TestDecisionReopen._auth
    _reopen_url = TestDecisionReopen._reopen_url

    def _take_review_away(self):
        # Neither `review` nor `see_all`: since TD-622 (sprint LABELS) `see_all` alone still lets them hold the case.
        self.reviewer.permissions = ['spending']
        self.reviewer.save(update_fields=['permissions'])

    def _set_status(self, value):
        self.app.status = value
        self.app.save(update_fields=['status'])

    def test_a_decided_decline_reopens_and_needs_a_new_holder(self):
        from apps.scholarship.services import is_assignable, needs_new_holder
        self._set_status('rejected')
        self._take_review_away()
        self._auth(SUPER)
        r = self.client.post(self._reopen_url(), {'reason': 'Income mis-read.'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db(); self.sp.refresh_from_db()
        self.assertIsNotNone(self.app.decision_reopened_at)
        self.assertFalse(self.sp.anon_published)
        self.assertTrue(DecisionReopen.objects.filter(application=self.app).exists())
        self.assertTrue(needs_new_holder(self.app))
        self.assertTrue(is_assignable(self.app))

    def test_the_same_case_reopens_while_the_assignee_holds_review(self):
        from apps.scholarship.services import is_assignable, needs_new_holder
        self._set_status('rejected')
        self._auth(SUPER)
        r = self.client.post(self._reopen_url(), {'reason': 'Income mis-read.'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        # A holder who can still work it keeps it, and the case does not change hands at 'rejected'.
        self.assertFalse(needs_new_holder(self.app))
        self.assertFalse(is_assignable(self.app))

    def _revoke(self):
        self.reviewer.is_active = False
        self.reviewer.save(update_fields=['is_active'])

    def test_a_REVOKED_assignee_counts_as_unable_to_review(self):
        # Review fix: a revoked reviewer still holds `review` on their row, but cannot open anything.
        from apps.scholarship.services import needs_new_holder
        self._set_status('rejected')
        self._revoke()
        self._auth(SUPER)
        r = self.client.post(self._reopen_url(), {'reason': 'Income mis-read.'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        self.assertIsNotNone(self.app.decision_reopened_at)
        self.assertTrue(needs_new_holder(self.app))

    def test_a_reopen_back_to_qc_is_unrefused_with_a_revoked_assignee(self):
        self._revoke()
        self._auth(SUPER)
        r = self.client.post(self._reopen_url(), {'reason': 'Income mis-read.'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, 'interviewed')

    def test_a_reopen_that_steps_back_is_unchanged(self):
        # recommended -> interviewed: AWAITING QC is the QC's, not the reviewer's.
        self._take_review_away()
        self._auth(SUPER)
        r = self.client.post(self._reopen_url(), {'reason': 'Income mis-read.'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, 'interviewed')
