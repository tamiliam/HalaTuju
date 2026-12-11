"""Tests for the verdict-completion SLA nudges (TD-131) — send_review_nudges cron."""
from datetime import datetime, timedelta, timezone as dt_timezone

from django.core.management import call_command
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses.models import PartnerAdmin, PartnerOrganisation, StudentProfile
from apps.scholarship.models import ScholarshipApplication, ScholarshipCohort
from apps.scholarship.pool import pool_ref


@override_settings(REVIEW_NUDGES_ENABLED=True, REVIEW_SLA_DAYS=10,
                   REVIEW_NUDGE_SOON_DAYS=2, REVIEW_ESCALATE_GRACE_DAYS=3)
class ReviewNudgeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='nudge-test-org', name='Nudge Test Org')
        cls.reviewer = PartnerAdmin.objects.create(
            first_seen_at=timezone.now(), supabase_user_id='rev-uid', role='reviewer', is_active=True,
            owning_organisation=cls.org, name='Rohini', email='rohini@example.com')
        cls.org_admin = PartnerAdmin.objects.create(
            supabase_user_id='orgadmin-uid', role='org_admin', is_active=True,
            owning_organisation=cls.org, name='Sampel', email='orgadmin@example.com')
        cls.super = PartnerAdmin.objects.create(
            supabase_user_id='sup-uid', role='super', is_active=True,
            name='Super', email='super@example.com')
        cls.cohort = ScholarshipCohort.objects.create(
            code='c', name='B40', year=2026, owning_organisation=cls.org)
        cls.profile = StudentProfile.objects.create(
            supabase_user_id='stud', nric='030303-14-1234', name='Priya')

    def _app(self, *, assigned_days_ago, status='interviewing', **kw):
        now = timezone.now()
        return ScholarshipApplication.objects.create(
            cohort=self.cohort, profile=kw.pop('profile', self.profile), status=status,
            notify_email='priya@example.com', assigned_to=kw.pop('assigned_to', self.reviewer),
            assigned_at=now - timedelta(days=assigned_days_ago), **kw)

    def test_inert_when_flag_off(self):
        self._app(assigned_days_ago=20)
        with override_settings(REVIEW_NUDGES_ENABLED=False):
            call_command('send_review_nudges')
        self.assertEqual(len(mail.outbox), 0)

    def test_approaching_nudge_fires_once(self):
        app = self._app(assigned_days_ago=9)   # due in 1 day → inside the 2-day soon window
        call_command('send_review_nudges')
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, ['rohini@example.com'])
        self.assertIn('Verdict due soon', msg.subject)
        self.assertIn(pool_ref(app.id), msg.subject)
        app.refresh_from_db()
        self.assertIsNotNone(app.review_nudged_soon_at)
        # Idempotent: a second run sends nothing new.
        mail.outbox.clear()
        call_command('send_review_nudges')
        self.assertEqual(len(mail.outbox), 0)

    def test_overdue_nudge_fires(self):
        self._app(assigned_days_ago=11)    # due yesterday → overdue, not yet at escalation
        call_command('send_review_nudges')
        subjects = [m.subject for m in mail.outbox]
        self.assertTrue(any('Verdict overdue' in s for s in subjects))
        self.assertFalse(any('needs attention' in s for s in subjects))  # no escalation yet

    def test_escalation_to_org_admin_and_reviewer_not_super(self):
        self._app(assigned_days_ago=14)    # due 4 days ago → past the +3 grace
        call_command('send_review_nudges')
        esc = [m for m in mail.outbox if 'needs attention' in m.subject]
        recipients = {addr for m in esc for addr in m.to}
        # Escalation goes to the org's own admin + the assigned reviewer — never the super-admin.
        self.assertIn('orgadmin@example.com', recipients)
        self.assertIn('rohini@example.com', recipients)
        self.assertNotIn('super@example.com', recipients)

    def test_escalation_falls_back_to_admin_notify_when_no_org_admin(self):
        # An org with no active org_admin must NOT escalate to a super — a platform mailbox instead.
        self.org_admin.is_active = False
        self.org_admin.save(update_fields=['is_active'])
        self.addCleanup(lambda: PartnerAdmin.objects.filter(pk=self.org_admin.pk).update(is_active=True))
        self._app(assigned_days_ago=14)
        with override_settings(ADMIN_NOTIFY_EMAIL='ops@example.com'):
            call_command('send_review_nudges')
        recipients = {addr for m in mail.outbox if 'needs attention' in m.subject for addr in m.to}
        self.assertIn('ops@example.com', recipients)
        self.assertIn('rohini@example.com', recipients)
        self.assertNotIn('super@example.com', recipients)

    def test_recorded_verdict_cancels_nudge(self):
        self._app(assigned_days_ago=20, verdict_decided_at=timezone.now())
        call_command('send_review_nudges')
        self.assertEqual(len(mail.outbox), 0)

    def test_terminal_status_excluded(self):
        self._app(assigned_days_ago=20, status='rejected')
        call_command('send_review_nudges')
        self.assertEqual(len(mail.outbox), 0)

    def test_due_date_in_the_email_is_the_malaysian_day_td249(self):
        # A due INSTANT at 23:30 UTC is 07:30 the NEXT day in Kuala Lumpur (UTC+8, no DST).
        # The expected string is built from the UTC calendar date plus one day — plain date
        # arithmetic, deliberately NOT a timezone conversion like the code under test does.
        now = timezone.now()
        utc_day = (now - timedelta(days=2)).date()      # overdue, inside the 3-day grace
        due = datetime(utc_day.year, utc_day.month, utc_day.day, 23, 30, tzinfo=dt_timezone.utc)
        app = self._app(assigned_days_ago=0)
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            assigned_at=due - timedelta(days=10))       # REVIEW_SLA_DAYS=10 → due == `due`
        call_command('send_review_nudges')
        bodies = [m.body for m in mail.outbox if 'Verdict overdue' in m.subject]
        self.assertEqual(len(bodies), 1)
        malaysian = (utc_day + timedelta(days=1)).strftime('%d %b %Y')
        self.assertIn(malaysian, bodies[0])
        self.assertNotIn(utc_day.strftime('%d %b %Y'), bodies[0])

    def test_reassignment_resets_nudge_stamps(self):
        from apps.scholarship.services import assign_reviewer
        other = PartnerAdmin.objects.create(
            first_seen_at=timezone.now(), supabase_user_id='rev2-uid', role='reviewer', is_active=True,
            owning_organisation=self.org, name='Bala', email='bala@example.com')
        app = self._app(assigned_days_ago=11)
        call_command('send_review_nudges')           # sends overdue, stamps it
        app.refresh_from_db()
        self.assertIsNotNone(app.review_nudged_overdue_at)
        # Reassigning to a DIFFERENT reviewer starts a fresh clock: stamps clear.
        assign_reviewer(app, reviewer=other, by_admin=self.super)
        app.refresh_from_db()
        self.assertIsNone(app.review_nudged_overdue_at)
        self.assertIsNone(app.review_nudged_soon_at)
        self.assertIsNone(app.review_escalated_at)

    def test_holder_can_review_is_asked_once_per_holder_and_only_when_an_email_is_due(self):
        from unittest import mock
        def another_app(days, **kw):
            profile = StudentProfile.objects.create(
                supabase_user_id=f'stud{days}-{ScholarshipApplication.objects.count()}',
                nric=f'03030{ScholarshipApplication.objects.count()}-14-1234', name='Anbu')
            return self._app(assigned_days_ago=days, profile=profile, **kw)
        idle = PartnerAdmin.objects.create(
            first_seen_at=timezone.now(), supabase_user_id='rev-idle-uid', role='reviewer', is_active=True,
            owning_organisation=self.org, name='Kavitha', email='kavitha@example.com')
        for _ in range(3):
            another_app(20)
        another_app(1, assigned_to=idle)         # nothing due for this holder: must not ask at all
        with mock.patch('apps.scholarship.management.commands.send_review_nudges.holder_can_review',
                        return_value=True) as ask:
            call_command('send_review_nudges')
        self.assertEqual(ask.call_count, 1)      # one holder with three due cases, one lookup
        asked = [c.args[0].pk for c in ask.call_args_list]
        self.assertNotIn(idle.pk, asked)         # the holder with nothing due was never asked
