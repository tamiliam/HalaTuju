"""Audit fix 2.1a, lead ruling 2 and the lead ruling on question 2 (15 Dec 2026): after the interview lock staff may
WAIVE an open document ask the circuit breaker handed to an officer (``needs_officer_eye``), in every stage before
QC decides. Without the flag, after QC decides, or to resolve, the lock still refuses. Made-up people only."""
from django.test import TestCase, override_settings

from apps.scholarship.models import InterviewSession, ResolutionItem
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_application, make_org


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class WaiveWhileLocked(TestCase):
    def setUp(self):
        self.officer = make_admin('super', owning_org=make_org(), email='officer@example.test')

    def _case(self, stage, outcome=None, *, flag=True, submitted=False):
        app = make_application(stage, outcome=outcome, reviewer=self.officer)
        if submitted:
            InterviewSession.objects.create(application=app, status='submitted')
        params = {'household_member': 'mother', **({'needs_officer_eye': True} if flag else {})}
        self.item = ResolutionItem.objects.create(
            application=app, source='officer', code='officer_1', kind='doc', doc_type='parent_ic',
            prompt='A new copy, please', params=params)
        return app

    def _act(self, action):
        answer = authed_client(self.officer).post(
            f'/api/v1/admin/scholarship/resolution-items/{self.item.pk}/{action}/', {}, format='json')
        self.item.refresh_from_db()
        return answer

    def _waived(self, answer):
        self.assertEqual(answer.status_code, 200, answer.content)
        self.assertEqual(self.item.status, 'waived')

    def _refused(self, answer, status='open'):
        self.assertEqual((answer.status_code, answer.json().get('error')), (400, 'querying_closed'))
        self.assertEqual(self.item.status, status)

    def test_interviewed_locked_with_the_flag_is_waived(self):
        """The interview is submitted, the verdict recorded: locked, still 'interviewing', before QC."""
        for outcome in ('recommend', 'decline'):
            with self.subTest(outcome):
                self._case('verdict_recorded', outcome, submitted=True)
                self._waived(self._act('waive'))

    def test_awaiting_qc_with_the_flag_is_waived(self):
        for outcome in ('recommend', 'decline'):
            with self.subTest(outcome):
                self._case('awaiting_qc', outcome)
                self._waived(self._act('waive'))

    def test_locked_without_the_flag_is_refused(self):
        for stage, outcome, submitted in (('verdict_recorded', 'recommend', True), ('awaiting_qc', 'recommend', False)):
            with self.subTest(stage):
                self._case(stage, outcome, flag=False, submitted=submitted)
                self._refused(self._act('waive'))

    def test_after_qc_decides_it_is_refused(self):
        """Accepted (recommended), or a decline QC accepted that the student has not been told of yet."""
        for stage in ('recommended', 'rejected'):
            with self.subTest(stage):
                self._case(stage)
                self._refused(self._act('waive'))

    def test_resolve_while_locked_is_refused(self):
        for stage, outcome, submitted in (('verdict_recorded', 'recommend', True), ('awaiting_qc', 'recommend', False)):
            with self.subTest(stage):
                self._case(stage, outcome, submitted=submitted)
                self._refused(self._act('resolve'))

    def test_before_the_lock_nothing_changes(self):
        """Interviewing, interview not submitted: the waive works with or without the flag, as before."""
        for flag in (True, False):
            with self.subTest(flag=flag):
                self._case('interviewing', flag=flag)
                self._waived(self._act('waive'))
