"""TD-783 — a case QC sends back runs on its OWN verdict clock, from `decision_reopened_at`.

Before the fix a returned case was on "My open" but got no reminder and sat in no band, because the
nudges and bands read `AWAITING_VERDICT` (no verdict saved). Built with the factory.
"""
from datetime import timedelta

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import reopen, review_sla
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import make_admin, make_application, make_cohort

CLOCKS = (10, 2, 3)    # sla, soon, grace — the platform values pinned below


@override_settings(REVIEW_NUDGES_ENABLED=True, REVIEW_SLA_DAYS=10,
                   REVIEW_NUDGE_SOON_DAYS=2, REVIEW_ESCALATE_GRACE_DAYS=3)
class ReopenedCaseClockTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort()
        cls.reviewer = make_admin('reviewer', owning_org=cls.cohort.owning_organisation,
                                  email='rev@example.test')
        cls.super = make_admin('super', super_admin=True)

    def _returned(self, *, assigned_days_ago=30, reopened_days_ago=0, **kw):
        """A case QC sent back: verdict kept, status 'interviewing', reopen stamp set."""
        now = timezone.now()
        app = make_application('verdict_recorded', outcome='recommend', cohort=self.cohort,
                               reviewer=self.reviewer, **kw)
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            assigned_at=now - timedelta(days=assigned_days_ago),
            decision_reopened_at=now - timedelta(days=reopened_days_ago))
        app.refresh_from_db()
        return app

    def _band(self, app):
        qs = ScholarshipApplication.objects.filter(pk=app.pk)
        now = timezone.now()
        return [b for b in ('overdue', 'due_soon')
                if review_sla.in_band(qs, b, now=now, clocks=CLOCKS).exists()]

    def test_returned_case_is_open_not_overdue_on_the_old_clock(self):
        app = self._returned(assigned_days_ago=30, reopened_days_ago=1)
        self.assertEqual(self._band(app), [])
        self.assertEqual(review_sla.review_band(app.assigned_at, clocks=CLOCKS,
                                                reopened_at=app.decision_reopened_at), 'open')

    def test_returned_case_enters_due_soon_then_overdue_from_the_reopen(self):
        soon = self._returned(assigned_days_ago=30, reopened_days_ago=9)
        late = self._returned(assigned_days_ago=30, reopened_days_ago=11)
        self.assertEqual(self._band(soon), ['due_soon'])
        self.assertEqual(self._band(late), ['overdue'])
        self.assertEqual(review_sla.review_band(
            late.assigned_at, clocks=CLOCKS, reopened_at=late.decision_reopened_at), 'overdue')

    def test_reassignment_after_the_reopen_restarts_the_clock(self):
        app = self._returned(assigned_days_ago=1, reopened_days_ago=20)
        self.assertEqual(self._band(app), [])

    def test_nudges_fire_on_the_reopen_clock_and_once(self):
        soon = self._returned(reopened_days_ago=9)
        late = self._returned(reopened_days_ago=11)
        fresh = self._returned(reopened_days_ago=1)
        call_command('send_review_nudges')
        for a in (soon, late, fresh):
            a.refresh_from_db()
        self.assertIsNotNone(soon.review_nudged_soon_at)
        self.assertIsNotNone(late.review_nudged_overdue_at)
        self.assertIsNone(fresh.review_nudged_soon_at)
        self.assertIsNone(fresh.review_nudged_overdue_at)
        subjects = sorted(m.subject for m in mail.outbox)
        self.assertEqual(len(subjects), 2)
        self.assertTrue(any('Verdict overdue' in s for s in subjects))
        mail.outbox.clear()
        call_command('send_review_nudges')
        self.assertEqual(len(mail.outbox), 0)

    def test_a_verdict_saved_but_never_reopened_gets_no_nudge_and_no_band(self):
        # Case 513: verdict saved, never reached QC, NOT reopened. Old assigned_at clock would
        # read "overdue" at once — so it is left out on purpose.
        app = make_application('verdict_recorded', outcome='recommend', cohort=self.cohort,
                               reviewer=self.reviewer)
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            assigned_at=timezone.now() - timedelta(days=40))
        self.assertEqual(self._band(app), [])
        call_command('send_review_nudges')
        self.assertEqual(len(mail.outbox), 0)

    def test_a_never_decided_case_is_unchanged(self):
        app = make_application('interviewing', cohort=self.cohort, reviewer=self.reviewer)
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            assigned_at=timezone.now() - timedelta(days=11))
        self.assertEqual(self._band(app), ['overdue'])
        call_command('send_review_nudges')
        self.assertEqual(len(mail.outbox), 1)

    def test_reopening_clears_the_first_rounds_reminder_stamps(self):
        app = make_application('awaiting_qc', outcome='recommend', cohort=self.cohort,
                               reviewer=self.reviewer)
        now = timezone.now()
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            review_nudged_soon_at=now, review_nudged_overdue_at=now, review_escalated_at=now)
        app.refresh_from_db()
        reopen.reopen_decision(app, by_admin=self.super, reason='Income mis-read.', activity=False)
        app.refresh_from_db()
        self.assertIsNotNone(app.decision_reopened_at)
        self.assertIsNone(app.review_nudged_soon_at)
        self.assertIsNone(app.review_nudged_overdue_at)
        self.assertIsNone(app.review_escalated_at)

    def test_the_sweep_still_asks_review_due_for_a_returned_case(self):
        from unittest import mock
        self._returned(reopened_days_ago=9)
        with mock.patch('apps.scholarship.review_sla.review_due',
                        side_effect=RuntimeError('x')), self.assertRaises(RuntimeError):
            call_command('send_review_nudges')
