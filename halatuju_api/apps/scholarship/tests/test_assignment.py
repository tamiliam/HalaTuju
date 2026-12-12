"""Tests for F7 reviewer assignment / reassignment (super-only, gated, audited)."""
from unittest.mock import ANY, patch

import jwt
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses.models import PartnerAdmin, StudentProfile
from apps.scholarship import assign_notify
from apps.scholarship.models import (
    AssignmentEvent, ReviewerProfile, ScholarshipApplication, ScholarshipCohort,
)

TEST_JWT_SECRET = 'test-supabase-jwt-secret'


def _token(uid):
    return jwt.encode(
        {'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
        TEST_JWT_SECRET, algorithm='HS256',
    )


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestReviewerAssignment(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superadmin = PartnerAdmin.objects.create(
            supabase_user_id='super-uid', role='super', is_active=True,
            name='Super', email='super@example.com',
        )
        cls.reviewer = PartnerAdmin.objects.create(
            first_seen_at=timezone.now(), supabase_user_id='rev-uid', role='reviewer', is_active=True,
            name='Reviewer', email='rev@example.com',
        )
        cls.reviewer2 = PartnerAdmin.objects.create(
            first_seen_at=timezone.now(), supabase_user_id='rev2-uid', role='reviewer', is_active=True,
            name='Reviewer Two', email='rev2@example.com',
        )
        cls.viewer = PartnerAdmin.objects.create(   # signed in: refused as not a reviewer (S6b A2)
            first_seen_at=timezone.now(), supabase_user_id='view-uid', role='admin', is_active=True,
            name='Viewer', email='view@example.com',
        )
        cls.cohort = ScholarshipCohort.objects.create(code='c', name='B40', year=2026)
        cls.profile = StudentProfile.objects.create(
            supabase_user_id='stud', nric='030303-14-0216', name='Priya',
        )

    def setUp(self):
        self.client = APIClient()
        # A submitted app with no open queries is ready for assignment. `profile_complete` is
        # the status a submitted student actually holds — and the only one (with `interviewing`)
        # where a case may change hands at all.
        self.app = ScholarshipApplication.objects.create(
            cohort=self.cohort, profile=self.profile, status='profile_complete', bucket='A',
            profile_completed_at=timezone.now(),
        )

    def _auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')

    def _assign(self, reviewer_id):
        return self.client.post(
            f'/api/v1/admin/scholarship/applications/{self.app.id}/assign/',
            {'reviewer_id': reviewer_id}, format='json')

    # --- F7 advance-notice email to the student (flag-gated) ------------------

    def _set_student_email(self):
        self.app.notify_email = 'priya@example.com'
        self.app.save(update_fields=['notify_email'])

    @override_settings(STUDENT_ASSIGNMENT_EMAIL_ENABLED=True)
    @patch('apps.scholarship.emails.send_student_assigned_reviewer_email')
    def test_student_email_passes_name_and_language(self, mock_send):
        # New contract: the student email gets the interviewer's NAME + the english_only
        # language flag — no phone/contact is shared anymore.
        self._set_student_email()
        self._auth('super-uid')
        self.assertEqual(self._assign(self.reviewer.id).status_code, 200)
        self.assertFalse(mock_send.called)          # A2.3: never inside the request
        assign_notify.send_pending()                 # the assign-emails cron
        self.assertTrue(mock_send.called)
        kw = mock_send.call_args.kwargs
        self.assertEqual(kw['reviewer_name'], 'Reviewer')
        self.assertIn('english_only', kw)
        self.assertNotIn('reviewer_phone', kw)

    @patch('apps.scholarship.emails.send_student_assigned_reviewer_email')
    def test_student_email_not_sent_when_flag_off(self, mock_send):
        # default: STUDENT_ASSIGNMENT_EMAIL_ENABLED is off
        self._set_student_email()
        self._auth('super-uid')
        self._assign(self.reviewer.id)
        self.assertFalse(mock_send.called)

    def test_assignable_admins_past_assignees(self):
        # The list filter's "Past reviewers": anyone still on record as an application's
        # assignee — INDEPENDENT of is_active/role, so an inactive ex-admin's old cases stay
        # filterable. She must appear in past_assignees but NOT in admins (not offerable).
        old = PartnerAdmin.objects.create(
            supabase_user_id='old-uid', role='admin', is_active=False,
            name='Old Reviewer', email='old@example.com')
        self.app.assigned_to = old
        self.app.save(update_fields=['assigned_to'])
        self._auth('super-uid')
        r = self.client.get('/api/v1/admin/scholarship/assignable-admins/')
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertNotIn(old.id, [a['id'] for a in body['admins']])
        self.assertIn({'id': old.id, 'name': 'Old Reviewer'}, body['past_assignees'])

    def test_list_serializer_exposes_ready_for_assignment(self):
        # The list dropdown disables a not-ready FIRST assignment (mirroring the cockpit), so the
        # LIST serializer must ship the same gate — not just `assignable` (the stage gate). Guards
        # the field's presence + its wiring to services.is_ready_for_assignment. self.app is
        # submitted with no open tasks → ready.
        from apps.scholarship.serializers_admin import AdminApplicationListSerializer
        ser = AdminApplicationListSerializer()
        self.assertIn('ready_for_assignment', ser.fields)
        self.assertTrue(ser.get_ready_for_assignment(self.app))
        with patch('apps.scholarship.services.is_ready_for_assignment', return_value=False):
            self.assertFalse(ser.get_ready_for_assignment(self.app))

    def _open_task(self):
        from apps.scholarship.models import ResolutionItem
        ResolutionItem.objects.create(
            application=self.app, source='officer', kind='clarify', status='open', code='x')

    def test_list_serializer_ready_on_is_null_when_ready(self):
        # F1 / I-13: ready now -> no date to wait for.
        from apps.scholarship.serializers_admin import AdminApplicationListSerializer
        ser = AdminApplicationListSerializer()
        self.assertIn('ready_on', ser.fields)
        self.assertIsNone(ser.get_ready_on(self.app))

    def test_list_serializer_ready_on_is_the_window_end_when_a_task_is_open(self):
        from datetime import timedelta
        from apps.scholarship.serializers_admin import AdminApplicationListSerializer
        from apps.scholarship.services import is_ready_for_assignment, queries_sla
        self._open_task()
        self.assertFalse(is_ready_for_assignment(self.app))
        got = AdminApplicationListSerializer().get_ready_on(self.app)
        self.assertEqual(got, (self.app.profile_completed_at
                               + timedelta(days=queries_sla.query_sla_days(self.app))).isoformat())

    def test_list_serializer_ready_on_is_null_once_the_window_lapsed(self):
        from datetime import timedelta
        from apps.scholarship.serializers_admin import AdminApplicationListSerializer
        self._open_task()
        self.app.profile_completed_at = timezone.now() - timedelta(days=60)
        self.app.save(update_fields=['profile_completed_at'])
        self.assertIsNone(AdminApplicationListSerializer().get_ready_on(self.app))

    def test_list_serializer_ready_on_is_null_when_held_or_not_awaiting_review(self):
        from apps.scholarship.serializers_admin import AdminApplicationListSerializer
        self._open_task()
        ser = AdminApplicationListSerializer()
        self.app.assigned_to = self.reviewer
        self.assertIsNone(ser.get_ready_on(self.app))
        self.app.assigned_to = None
        self.app.status = 'interviewing'
        self.assertIsNone(ser.get_ready_on(self.app))

    def test_student_email_body_copy(self):
        from django.core import mail
        from apps.scholarship.emails import send_student_assigned_reviewer_email
        # Default: bilingual (EN + BM), HTML primary + plain-text fallback.
        self.assertTrue(send_student_assigned_reviewer_email(
            's@example.com', student_name='Priya Devi', reviewer_name='Rohini'))
        msg = mail.outbox[-1]
        self.assertEqual(msg.subject, 'Your BrightPath Bursary Programme interview — what happens next')
        self.assertEqual(msg.reply_to, ['interview@halatuju.xyz'])
        body = msg.body
        self.assertIn('Hi Priya,', body)                      # first name only
        self.assertIn('BrightPath Bursary Programme', body)
        self.assertIn('Program Bursari BrightPath', body)            # BM mirror present
        self.assertIn('your interview will be with Rohini', body)  # interviewer NAME woven in
        self.assertIn('camera on', body)                      # prep list
        self.assertIn('help@halatuju.xyz', body)              # safety contact
        self.assertNotIn('save the above number', body)       # old phone copy gone
        # HTML alternative present
        html, mime = msg.alternatives[0]
        self.assertEqual(mime, 'text/html')
        self.assertIn('<ul', html)                            # prep list as bullets
        # TD-709: no need to reply, the times follow separately - both languages, text and HTML
        for line in ("You don't need to reply to this email. Your interview times will come in a separate email.",
                     'Anda tidak perlu membalas e-mel ini. Masa temu duga anda akan dihantar dalam e-mel yang berasingan.'):
            self.assertIn(line, body)
            self.assertIn(line, html)
        # english_only drops the BM mirror
        send_student_assigned_reviewer_email(
            's@example.com', student_name='Priya Devi', english_only=True)
        body2 = mail.outbox[-1].body
        self.assertIn('BrightPath Bursary Programme', body2)
        self.assertNotIn('Program Bursari BrightPath', body2)

    # --- happy path -----------------------------------------------------------

    def test_super_assigns_ready_app(self):
        self._auth('super-uid')
        r = self._assign(self.reviewer.id)
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        self.assertEqual(self.app.assigned_to_id, self.reviewer.id)
        self.assertIsNotNone(self.app.assigned_at)
        ev = AssignmentEvent.objects.get(application=self.app)
        self.assertIsNone(ev.from_admin_id)
        self.assertEqual(ev.to_admin_id, self.reviewer.id)
        self.assertEqual(ev.by_email, 'super@example.com')

    # --- gating ---------------------------------------------------------------

    def test_cannot_assign_before_ready(self):
        self.app.profile_completed_at = None  # not submitted -> not ready
        self.app.save(update_fields=['profile_completed_at'])
        self._auth('super-uid')
        r = self._assign(self.reviewer.id)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'not_ready')
        self.assertFalse(AssignmentEvent.objects.exists())

    def test_only_super_can_assign(self):
        self._auth('rev-uid')
        self.assertEqual(self._assign(self.reviewer.id).status_code, 403)

    def test_requires_auth(self):
        self.assertEqual(self._assign(self.reviewer.id).status_code, 401)

    def test_cannot_assign_an_admin_who_is_not_a_reviewer(self):
        # T1 (owner D7, 2026-11-09) retired the R1 super override for ASSIGNING: a view-all admin
        # is not in the Reviewers table, so even a super cannot give them a NEW case. (2026-07 to
        # T1 a super could: assignment grants WRITE on the case; that still holds for a case they
        # already hold — see test_assign_reviewers_only.py.)
        self._auth('super-uid')
        r = self._assign(self.viewer.id)   # self.viewer is role='admin'
        self.assertEqual((r.status_code, r.json()['code']), (400, 'not_reviewer'))
        self.app.refresh_from_db()
        self.assertIsNone(self.app.assigned_to_id)

    def test_cannot_assign_a_partner(self):
        # A partner (org rep) has no review role and cannot be assigned work.
        partner = PartnerAdmin.objects.create(   # signed in: the point is the role, not the sign-in
            first_seen_at=timezone.now(), supabase_user_id='partner-assign-uid', role='partner', is_active=True,
            name='Partner', email='partner-assign@example.com')
        self._auth('super-uid')
        r = self._assign(partner.id)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'not_reviewer')

    def test_bad_assignee(self):
        self._auth('super-uid')
        r = self._assign(999999)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'bad_assignee')

    # --- reassign / unassign --------------------------------------------------

    def test_reassign_bypasses_ready_gate(self):
        # assign first while ready, then make it NOT ready and reassign — allowed.
        self.app.assigned_to = self.reviewer
        self.app.assigned_at = timezone.now()
        self.app.save(update_fields=['assigned_to', 'assigned_at'])
        self.app.profile_completed_at = None  # would block a first assign
        self.app.save(update_fields=['profile_completed_at'])
        self._auth('super-uid')
        r = self._assign(self.reviewer2.id)
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        self.assertEqual(self.app.assigned_to_id, self.reviewer2.id)
        ev = AssignmentEvent.objects.filter(application=self.app).first()  # latest
        self.assertEqual(ev.from_admin_id, self.reviewer.id)
        self.assertEqual(ev.to_admin_id, self.reviewer2.id)

    def test_unassign_clears_and_audits(self):
        self.app.assigned_to = self.reviewer
        self.app.assigned_at = timezone.now()
        self.app.save(update_fields=['assigned_to', 'assigned_at'])
        self._auth('super-uid')
        r = self._assign(None)
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        self.assertIsNone(self.app.assigned_to_id)
        self.assertIsNone(self.app.assigned_at)
        self.assertTrue(AssignmentEvent.objects.filter(
            application=self.app, to_admin__isnull=True).exists())

    # --- unassign must not orphan a case mid-interview ------------------------

    def _assigned_at(self, status):
        """Put self.app under self.reviewer at a given status (no AssignmentEvent)."""
        self.app.assigned_to = self.reviewer
        self.app.assigned_at = timezone.now()
        self.app.status = status
        self.app.save(update_fields=['assigned_to', 'assigned_at', 'status'])

    def test_unassign_from_interviewing_reverts_to_profile_complete(self):
        # The invariant "interviewing => assigned_to set": dropping the reviewer must walk
        # the case back to the assignable pool, not leave it orphaned in 'interviewing'.
        self._assigned_at('interviewing')
        self._auth('super-uid')
        self.assertEqual(self._assign(None).status_code, 200)
        self.app.refresh_from_db()
        self.assertIsNone(self.app.assigned_to_id)
        self.assertEqual(self.app.status, 'profile_complete')

    def test_unassign_from_profile_complete_keeps_status(self):
        # No spurious status change when the case was not yet in interview.
        self._assigned_at('profile_complete')
        self._auth('super-uid')
        self.assertEqual(self._assign(None).status_code, 200)
        self.app.refresh_from_db()
        self.assertIsNone(self.app.assigned_to_id)
        self.assertEqual(self.app.status, 'profile_complete')

    def test_unassign_blocked_once_findings_submitted(self):
        # A submitted verdict ('interviewed', awaiting QC) must not be silently detached —
        # the super must Reopen first. Nothing changes and no event is written.
        self._assigned_at('interviewed')
        self._auth('super-uid')
        r = self._assign(None)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'findings_submitted')
        self.app.refresh_from_db()
        self.assertEqual(self.app.assigned_to_id, self.reviewer.id)
        self.assertEqual(self.app.status, 'interviewed')
        self.assertFalse(AssignmentEvent.objects.exists())

    @patch('apps.scholarship.meeting.cancel_event')
    @patch('apps.scholarship.emails.send_interview_released_email')
    def test_unassign_releases_booked_interview_and_notifies(self, mock_release, mock_meet):
        from apps.scholarship.models import InterviewSlot
        self._assigned_at('interviewing')
        self.app.notify_email = 'priya@example.com'
        slot = InterviewSlot.objects.create(
            application=self.app, reviewer=self.reviewer, start=timezone.now(), is_active=True)
        self.app.interview_status = 'booked'
        self.app.interview_slot = slot
        self.app.interview_start = slot.start
        self.app.interview_calendar_event_id = 'evt-123'
        self.app.save(update_fields=[
            'notify_email', 'interview_status', 'interview_slot', 'interview_start',
            'interview_calendar_event_id'])
        self._auth('super-uid')
        with self.captureOnCommitCallbacks(execute=True):   # #75: Google + email run after commit
            self.assertEqual(self._assign(None).status_code, 200)
        self.app.refresh_from_db()
        slot.refresh_from_db()
        self.assertEqual(self.app.status, 'profile_complete')
        self.assertEqual(self.app.interview_status, 'cancelled')
        self.assertIsNone(self.app.interview_slot_id)
        self.assertFalse(slot.is_active)
        mock_meet.assert_called_once_with('evt-123')
        self.assertTrue(mock_release.called)

    def test_noop_assign_writes_no_event(self):
        self.app.assigned_to = self.reviewer
        self.app.save(update_fields=['assigned_to'])
        self._auth('super-uid')
        r = self._assign(self.reviewer.id)  # same reviewer -> no change
        self.assertEqual(r.status_code, 200)
        self.assertFalse(AssignmentEvent.objects.exists())

    # --- reviewer-assigned email ---------------------------------------------

    def test_assign_emails_the_reviewer(self):
        self._auth('super-uid')
        from apps.scholarship.pool import pool_ref
        with patch('apps.scholarship.emails.send_reviewer_assigned_email') as m:
            self.assertEqual(self._assign(self.reviewer.id).status_code, 200)
            m.assert_not_called()                   # A2.3: never inside the request
            assign_notify.send_pending()             # the assign-emails cron
        m.assert_called_once_with(
            to_email='rev@example.com', reviewer_name='Reviewer',
            ref=pool_ref(self.app.id), programme='B40', review_by=ANY,
            # The owner changed the rule on 29 Nov 2026: a reply goes to the admin who assigned.
            reply_to=['super@example.com'],
            # P3 (TD-966): the wording is the case's own organisation's copy, else the platform default.
            org=self.app.owning_organisation_id)

    def test_unassign_sends_no_email(self):
        self.app.assigned_to = self.reviewer
        self.app.assigned_at = timezone.now()
        self.app.save(update_fields=['assigned_to', 'assigned_at'])
        self._auth('super-uid')
        with patch('apps.scholarship.emails.send_reviewer_assigned_email') as m:
            self.assertEqual(self._assign(None).status_code, 200)
        m.assert_not_called()

    def test_noop_assign_sends_no_email(self):
        self.app.assigned_to = self.reviewer
        self.app.save(update_fields=['assigned_to'])
        self._auth('super-uid')
        with patch('apps.scholarship.emails.send_reviewer_assigned_email') as m:
            self.assertEqual(self._assign(self.reviewer.id).status_code, 200)
        m.assert_not_called()
