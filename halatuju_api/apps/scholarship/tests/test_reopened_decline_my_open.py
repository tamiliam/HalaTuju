"""TD-784 - a decline that was REOPENED shows on the interviewer's My open list.

`reopen_decision` leaves a `rejected` case AT `rejected` (the student already has the decline
email), with `decision_reopened_at` set and an open `DecisionReopen` row (`reopened_from='rejected'`).
`REVIEWERS_TURN` used to drop every terminal status, so request #86's promise ("a case QC sends back
shows again on My open") did not hold for it. Built with the factory; the reopen is the REAL service.
"""
import datetime

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import reopen, review_sla
from apps.scholarship.models import DecisionReopen, ScholarshipApplication
from apps.scholarship.review_sla import clocks as review_clocks
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org, make_programme,
)

LIST = '/api/v1/admin/scholarship/applications/'
OVERVIEW = '/api/v1/admin/scholarship/programme-overview/?programme=td784-gift'


def _decline_with_email_gone(cohort, reviewer):
    """A decided decline whose student email HAS gone (so a reopen is allowed, TD-349)."""
    app = make_application('rejected', cohort=cohort, reviewer=reviewer)
    ScholarshipApplication.objects.filter(pk=app.pk).update(
        decline_due_at=None, pending_rejection_category='', pending_decline_by='')
    app.refresh_from_db()
    return app


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   REVIEW_NUDGES_ENABLED=True, REVIEW_SLA_DAYS=10,
                   REVIEW_NUDGE_SOON_DAYS=2, REVIEW_ESCALATE_GRACE_DAYS=3)
class ReopenedDeclineOnMyOpen(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.cohort = make_cohort(programme=make_programme(cls.org, code='td784-gift'))
        cls.rev = make_admin('reviewer', owning_org=cls.org, email='rev784@example.test')
        cls.super = make_admin('super', super_admin=True)
        long_ago = timezone.now() - datetime.timedelta(days=review_clocks(cls.org)[0] + 5)
        cls.reopened = _decline_with_email_gone(cls.cohort, cls.rev)
        reopen.reopen_decision(cls.reopened, by_admin=cls.super, reason='Income mis-read.')
        ScholarshipApplication.objects.filter(pk=cls.reopened.pk).update(assigned_at=long_ago)
        cls.closed_decline = _decline_with_email_gone(cls.cohort, cls.rev)   # never reopened
        ScholarshipApplication.objects.filter(pk=cls.closed_decline.pk).update(assigned_at=long_ago)
        cls.reopened.refresh_from_db()

    def _mine(self):
        r = authed_client(self.rev).get(OVERVIEW)
        self.assertEqual(r.status_code, 200, r.content)
        return {c['id']: c for c in r.json()['mine']['cases']}

    def _list(self, query, who=None):
        r = authed_client(who or self.rev).get(LIST + query)
        self.assertEqual(r.status_code, 200, r.content)
        return {a['id']: a for a in r.json()['applications']}

    def test_the_reopen_is_recorded_at_rejected(self):
        self.assertEqual(self.reopened.status, 'rejected')             # the student's status does not move
        self.assertIsNotNone(self.reopened.decision_reopened_at)
        row = DecisionReopen.objects.get(application=self.reopened, closed_at__isnull=True)
        self.assertEqual(row.reopened_from, 'rejected')

    def test_a_reopened_decline_is_on_my_open_on_its_reopen_clock(self):
        for rows in (self._mine(), self._list('?assigned=me&band=open')):
            self.assertIn(self.reopened.pk, rows)
        case = self._mine()[self.reopened.pk]
        self.assertEqual(case['band'], 'open')                         # a fresh clock, not "overdue"
        self.assertIsNotNone(case['due_at'])
        self.assertEqual(case['status'], 'rejected')

    def test_it_is_not_marked_returned_by_qc(self):
        self.assertIs(self._list('?assigned=me&band=open')[self.reopened.pk]['returned_by_qc'], False)

    def test_a_decline_that_was_never_reopened_is_not_on_my_open(self):
        for rows in (self._mine(), self._list('?assigned=me&band=open')):
            self.assertNotIn(self.closed_decline.pk, rows)

    def test_a_stale_send_back_stamp_on_a_declined_case_stays_out(self):
        """QC sent it back, the resubmitted decline was accepted: stamp and send-back row stay open."""
        app = make_application('awaiting_qc', outcome='decline', cohort=self.cohort, reviewer=self.rev)
        reopen.reopen_decision(app, by_admin=self.super, reason='QC sends it back')
        ScholarshipApplication.objects.filter(pk=app.pk).update(status='rejected')
        self.assertNotIn(app.pk, self._mine())
        self.assertFalse(ScholarshipApplication.objects.filter(
            review_sla.NUDGEABLE, pk=app.pk).exists())

    def test_every_other_terminal_status_stays_out(self):
        for status in sorted(review_sla.TERMINAL - {'rejected'}):
            ScholarshipApplication.objects.filter(pk=self.reopened.pk).update(status=status)
            for q in (review_sla.REVIEWERS_TURN, review_sla.NUDGEABLE):
                self.assertFalse(ScholarshipApplication.objects.filter(q, pk=self.reopened.pk).exists(),
                                 status)
        ScholarshipApplication.objects.filter(pk=self.reopened.pk).update(status='rejected')

    def test_it_is_reminded_on_the_reopen_clock(self):
        long = timezone.now() - datetime.timedelta(days=11)
        ScholarshipApplication.objects.filter(pk=self.reopened.pk).update(decision_reopened_at=long)
        mail.outbox.clear()
        call_command('send_review_nudges')
        self.assertTrue(any('rev784@example.test' in m.to for m in mail.outbox))
        self.assertTrue(ScholarshipApplication.objects.filter(
            pk=self.reopened.pk, review_nudged_overdue_at__isnull=False).exists())
        self.assertFalse(ScholarshipApplication.objects.filter(
            pk=self.closed_decline.pk, review_nudged_overdue_at__isnull=False).exists())

    def test_the_overview_attention_does_not_count_a_closed_decline(self):
        qs = ScholarshipApplication.objects.filter(pk__in=[self.reopened.pk, self.closed_decline.pk])
        self.assertEqual(list(qs.filter(review_sla.NUDGEABLE).values_list('pk', flat=True)),
                         [self.reopened.pk])

    def test_the_redecision_works_from_rejected_and_closes_the_reopen(self):
        """The reviewer re-saves a verdict on the reopened decline: it is accepted, the reopen closes
        as a real correction, and the case leaves My open."""
        from apps.scholarship.tests.factories import answered_findings
        from apps.scholarship.models import InterviewSession
        app = self.reopened
        InterviewSession.objects.create(application=app, status='submitted', submitted_at=timezone.now(),
                                        findings=answered_findings(app))
        r = authed_client(self.rev).post(f'{LIST}{app.pk}/record-verdict/', {
            'officer_verdict': {'identity': 'pass', 'academic': 'pass', 'income': 'pass',
                                'pathway': 'pass', 'overall': 'decline'},
            'comments': 'Corrected.'}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:400])
        app.refresh_from_db()
        self.assertIsNone(app.decision_reopened_at)
        row = DecisionReopen.objects.get(application=app)
        self.assertTrue(row.resulted_in_change)
        self.assertIsNotNone(row.closed_at)
        self.assertNotIn(app.pk, self._mine())
