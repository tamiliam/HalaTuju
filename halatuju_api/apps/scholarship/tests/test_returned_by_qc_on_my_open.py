"""#86's promise, end to end (review round 1, 27 Nov 2026): a case QC sends back shows again on the
interviewer's My open, marked "Returned by QC".

The reopen is made by the REAL service (`reopen.reopen_decision`), so the case keeps its verdict stamp
exactly as production does. Checked on both readers of the rule: the Overview's `mine` section and
the list the My-open card opens (`?assigned=me&band=open`). The flag needs the reviewer's turn too:
a reopen left open while the case moved on (resubmitted to QC, or declined) is not "Returned by QC".
TD-783: a returned case now runs on its OWN clock (from `decision_reopened_at`), so it has a band on
My open and reads "open", not "overdue", after a reopen; a stuck case (verdict saved, never reopened)
still has no clock and is in no band.
"""
import datetime

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import reopen
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.review_sla import clocks as review_clocks
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org, make_programme,
)

LIST = '/api/v1/admin/scholarship/applications/'
OVERVIEW = '/api/v1/admin/scholarship/programme-overview/?programme=rq86-gift'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class ReturnedByQcOnMyOpen(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.cohort = make_cohort(programme=make_programme(cls.org, code='rq86-gift'))
        cls.rev = make_admin('reviewer', owning_org=cls.org)
        cls.rev_other = make_admin('reviewer', owning_org=cls.org)
        cls.super = make_admin('super', super_admin=True)
        long_ago = timezone.now() - datetime.timedelta(days=review_clocks(cls.org)[0] + 5)

        def sent_back(reviewer):
            app = make_application('awaiting_qc', outcome='decline', cohort=cls.cohort, reviewer=reviewer)
            # QC's own path: `activity=False` (the view writes its `qc_decision` row instead).
            reopen.reopen_decision(app, by_admin=cls.super, reason='QC sends it back', activity=False)
            # An old assignment: on the `assigned_at` clock this case would read "overdue".
            ScholarshipApplication.objects.filter(pk=app.pk).update(assigned_at=long_ago)
            app.refresh_from_db()
            return app

        cls.returned = sent_back(cls.rev)
        cls.closed = sent_back(cls.rev)
        reopen.close_reopen_with_change(cls.closed)      # re-decided: the reopen is closed
        cls.theirs = sent_back(cls.rev_other)
        # #81-style: a verdict saved that never reached QC, no reopen, an old assignment.
        cls.stuck = make_application('assigned', cohort=cls.cohort, reviewer=cls.rev)
        ScholarshipApplication.objects.filter(pk=cls.stuck.pk).update(
            verdict_decided_at=timezone.now(), assigned_at=long_ago)

    def _mine(self, who=None):
        r = authed_client(who or self.rev).get(OVERVIEW)
        self.assertEqual(r.status_code, 200, r.content)
        return {c['id']: c for c in r.json()['mine']['cases']}

    def _list(self, query, who=None):
        r = authed_client(who or self.rev).get(LIST + query)
        self.assertEqual(r.status_code, 200, r.content)
        return {a['id']: a for a in r.json()['applications']}

    def test_the_reopen_is_the_real_one(self):
        self.assertEqual(self.returned.status, 'interviewing')
        self.assertIsNotNone(self.returned.verdict_decided_at)     # the stamp a reopen keeps
        self.assertIsNotNone(self.returned.decision_reopened_at)

    def test_a_returned_case_is_on_my_open_marked(self):
        for rows in (self._mine(), self._list('?assigned=me&band=open')):
            self.assertIn(self.returned.pk, rows)
            self.assertIs(rows[self.returned.pk]['returned_by_qc'], True)

    def test_a_closed_reopen_is_on_my_open_unmarked(self):
        for rows in (self._mine(), self._list('?assigned=me&band=open')):
            self.assertIn(self.closed.pk, rows)
            self.assertIs(rows[self.closed.pk]['returned_by_qc'], False)

    def test_another_reviewers_returned_case_is_not_on_mine(self):
        for rows in (self._mine(), self._list('?assigned=me&band=open')):
            self.assertNotIn(self.theirs.pk, rows)
        self.assertIn(self.theirs.pk, self._mine(self.rev_other))

    def test_a_returned_case_has_its_own_fresh_clock_and_a_stuck_one_has_none(self):
        mine = self._mine()
        # TD-783: the clock starts at the reopen, so an old assignment does not make it overdue.
        self.assertEqual(mine[self.returned.pk]['band'], 'open')
        self.assertIsNotNone(mine[self.returned.pk]['due_at'])
        self.assertIsNone(mine[self.stuck.pk]['band'])
        self.assertIsNone(mine[self.stuck.pk]['due_at'])

    def test_the_overdue_and_due_soon_bands_stay_untouched(self):
        for band in ('overdue', 'due_soon'):
            for who in (self.rev, self.super):
                rows = self._list(f'?band={band}', who)
                for app in (self.returned, self.stuck, self.closed):
                    self.assertNotIn(app.pk, rows, (band, app.pk))

    def test_a_reopen_left_open_after_a_resubmit_is_not_marked(self):
        r = authed_client(self.super).post(
            f'{LIST}{self.returned.pk}/submit-decline/', {}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        app = ScholarshipApplication.objects.get(pk=self.returned.pk)
        self.assertEqual(app.status, 'interviewed')                # back at QC
        self.assertIsNotNone(app.decision_reopened_at)             # the reopen is still open
        self.assertIs(self._list('', self.super)[app.pk]['returned_by_qc'], False)
        self.assertNotIn(app.pk, self._mine())

    def test_a_reopen_left_open_on_a_declined_case_is_not_marked(self):
        ScholarshipApplication.objects.filter(pk=self.returned.pk).update(status='rejected')
        self.assertIs(self._list('', self.super)[self.returned.pk]['returned_by_qc'], False)
        self.assertNotIn(self.returned.pk, self._mine())

    def test_a_super_admin_reopen_of_an_interviewed_case_is_not_returned_by_qc(self):
        """The super path writes a `decision_reopened` activity row; QC's does not (TD-784)."""
        app = make_application('awaiting_qc', outcome='decline', cohort=self.cohort, reviewer=self.rev)
        reopen.reopen_decision(app, by_admin=self.super, reason='Income mis-read.')   # super's way
        for rows in (self._mine(), self._list('?assigned=me&band=open')):
            self.assertIn(app.pk, rows)                       # still the reviewer's to finish
            self.assertIs(rows[app.pk]['returned_by_qc'], False)

    def test_a_backfilled_reopen_row_does_not_strip_the_mark_from_an_old_qc_send_back(self):
        """The S4 back-fill wrote a `decision_reopened` row for EVERY old reopen, QC's included, at
        the reopen's own instant; only a LIVE row (`backfilled=False`) proves a super-admin made it."""
        from apps.scholarship.models import DecisionReopen, StaffActivity
        app = make_application('awaiting_qc', outcome='decline', cohort=self.cohort, reviewer=self.rev)
        reopen.reopen_decision(app, by_admin=self.super, reason='QC sends it back', activity=False)
        row = DecisionReopen.objects.get(application=app, closed_at__isnull=True)
        StaffActivity.objects.create(
            actor=self.super, verb='decision_reopened', subject_type='application', subject_id=app.pk,
            created_at=row.created_at, backfilled=True)
        for rows in (self._mine(), self._list('?assigned=me&band=open')):
            self.assertIs(rows[app.pk]['returned_by_qc'], True)
