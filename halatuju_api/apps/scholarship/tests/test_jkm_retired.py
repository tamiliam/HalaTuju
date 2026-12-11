"""Item D (2026-12-03): the JKM tick is retired. Need rests on income documents that can be checked.

Pinned here:
* a submit that still posts ``receives_jkm`` (an old cached form) succeeds and never changes the
  stored tick, whichever way it was set;
* the cockpit no longer asks ``jkm_high_income``, so the interview-submit door and the reviewer's
  Approve/Decline door pass without it;
* an old stored finding keyed ``jkm_high_income`` does no harm at either door.
"""
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses.models import StudentProfile
from apps.scholarship.interview_completeness import (
    agenda_keys, decision_refusal, missing_agenda_items,
)
from apps.scholarship.models import InterviewSession
from apps.scholarship.services.profile_sync import sync_profile_fields
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, answered_findings, authed_client, make_admin, make_application, make_cohort,
    make_student,
)
from apps.scholarship.tests.test_api import _make_token
from apps.scholarship.views_admin.interviews import _validate_findings

_JKM = 'jkm_high_income'
_OLD_FINDING = {'verdict': '', 'rationale': ''}   # an old item, never answered
_ACCEPT = {'identity': 'pass', 'academic': 'pass', 'income': 'pass', 'pathway': 'pass',
           'overall': 'accept'}
_DECLINE = {**_ACCEPT, 'income': 'fail', 'overall': 'decline'}


class TestSyncNeverWritesTheJkmTick(TestCase):
    def test_a_posted_tick_changes_neither_stored_value(self):
        for stored in (False, True):
            with self.subTest(stored=stored):
                p = make_student(supabase_user_id=f'jkm-sync-{stored}', receives_jkm=stored)
                self.assertNotIn('receives_jkm', sync_profile_fields(p, {'receives_jkm': not stored}))
                p.refresh_from_db()
                self.assertIs(p.receives_jkm, stored)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestSubmitIgnoresTheJkmTick(TestCase):
    URL = '/api/v1/scholarship/applications/'
    USER = 'jkm-retired-user'

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='b40-2026', name='B40 2026', year=2026, income_ceiling=5250)

    def _submit(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {_make_token(self.USER)}')
        body = {'household_income': 2500, 'receives_str': True, 'consent_to_contact': True,
                'receives_jkm': True}
        return client.post(self.URL, body, format='json')

    def test_a_stored_false_stays_false(self):
        make_student(supabase_user_id=self.USER, school='SMK Contoh', receives_jkm=False)
        resp = self._submit()
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertIs(StudentProfile.objects.get(supabase_user_id=self.USER).receives_jkm, False)

    def test_a_stored_true_stays_true(self):
        make_student(supabase_user_id=self.USER, school='SMK Contoh', receives_jkm=True)
        resp = self._submit()
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertIs(StudentProfile.objects.get(supabase_user_id=self.USER).receives_jkm, True)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheGatesPassWithoutTheJkmItem(TestCase):
    """A ticked JKM with an income the old rule flagged (RM 5000): the item is not on the agenda,
    and an old stored finding for it is ignored at both doors."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort()
        cls.reviewer = make_admin('reviewer', owning_org=cls.cohort.owning_organisation)

    def _case(self):
        student = make_student(receives_jkm=True, household_income=5000)
        return make_application('interviewing', cohort=self.cohort, student=student,
                                reviewer=self.reviewer)

    def _findings(self, app):
        findings = answered_findings(app)
        findings[_JKM] = dict(_OLD_FINDING)
        return findings

    def _url(self, app, tail):
        return f'/api/v1/admin/scholarship/applications/{app.id}/{tail}/'

    def test_the_item_is_not_on_the_agenda(self):
        app = self._case()
        self.assertNotIn(_JKM, agenda_keys(app))
        self.assertNotIn(_JKM, missing_agenda_items(app, {}))

    def test_an_old_finding_is_accepted_and_owes_nothing(self):
        app = self._case()
        findings = self._findings(app)
        self.assertIsNone(_validate_findings(findings))
        self.assertEqual(missing_agenda_items(app, findings), [])

    def test_the_interview_submit_door_passes(self):
        app = self._case()
        InterviewSession.objects.create(application=app, status='draft', findings=self._findings(app),
                                        started_at=timezone.now())
        r = authed_client(self.reviewer).post(self._url(app, 'interview/submit'))
        self.assertEqual(r.status_code, 200, r.content)

    def test_approve_and_decline_pass(self):
        for verdict in (_ACCEPT, _DECLINE):
            with self.subTest(overall=verdict['overall']):
                app = self._case()
                InterviewSession.objects.create(application=app, status='submitted',
                                                submitted_at=timezone.now(),
                                                findings=self._findings(app))
                self.assertIsNone(decision_refusal(app))
                r = authed_client(self.reviewer).post(
                    self._url(app, 'record-verdict'),
                    {'officer_verdict': verdict, 'reason': 'Because.'}, format='json')
                self.assertEqual(r.status_code, 200, r.content)
