"""Billing & usage v1 — the super/org_admin usage endpoint (Sprint 13a).

Drives the REAL endpoint. Proves: flag-gated 404-first dark ship; super sees every org
plus the platform (NULL-org) row; org_admin sees ONLY its own org and NEVER the platform
row or any other org (the leak test); role refusals; exact-key payload snapshots for both
role shapes; the live document-storage snapshot; month scoping.
"""
import jwt
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses.models import PartnerAdmin, PartnerOrganisation, StudentProfile
from apps.scholarship.models import (
    ApplicantDocument, ScholarshipApplication, ScholarshipCohort, UsageEvent,
)
from rest_framework.test import APIClient

TEST_JWT_SECRET = 'test-supabase-jwt-secret'
URL = '/api/v1/admin/scholarship/billing/usage/'


def _token(uid):
    return jwt.encode({'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
                      TEST_JWT_SECRET, algorithm='HS256')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   BILLING_USAGE_ENABLED=True)
class TestBillingUsageEndpoint(TestCase):
    @classmethod
    def setUpTestData(cls):
        # LOCALTIME: the rows below are stamped now and grouped by Postgres under
        # TIME_ZONE='Asia/Kuala_Lumpur', so the month under test has to be the Malaysian
        # one. Using now() here encoded the very bug TD-209 was about, and made this file
        # go red for eight hours on the 1st of every month.
        cls.month = timezone.localtime().strftime('%Y-%m')
        cls.a = PartnerOrganisation.objects.create(code='aa', name='Alpha Org')
        cls.b = PartnerOrganisation.objects.create(code='bb', name='Beta Org')

        cohort = ScholarshipCohort.objects.create(code='ca', name='A', year=2026,
                                                  owning_organisation=cls.a)
        prof = StudentProfile.objects.create(supabase_user_id='stud-a', nric='030303-14-0001',
                                             name='Stud A')
        cls.app_a = ScholarshipApplication.objects.create(cohort=cohort, profile=prof,
                                                          status='submitted')
        ApplicantDocument.objects.create(application=cls.app_a, doc_type='ic',
                                         storage_path=f'{cls.app_a.id}/ic/x', size=2048)

        UsageEvent.objects.create(organisation=cls.a, application=cls.app_a, service='gemini',
                                  source='doc_extract', input_tokens=100, output_tokens=40)
        UsageEvent.objects.create(organisation=cls.a, service='email', source='send_ack')
        UsageEvent.objects.create(organisation=cls.b, service='whatsapp', source='reminder')
        UsageEvent.objects.create(organisation=None, service='gemini', source='report',
                                  input_tokens=200, output_tokens=80)

        cls.super = PartnerAdmin.objects.create(
            supabase_user_id='super-uid', role='super', is_active=True,
            name='Super', email='super@x.com')
        cls.org_admin_a = PartnerAdmin.objects.create(
            supabase_user_id='oa-a', role='org_admin', is_active=True,
            owning_organisation=cls.a, name='OA A', email='oa-a@x.com', first_seen_at=timezone.now())
        cls.reviewer_a = PartnerAdmin.objects.create(
            supabase_user_id='rev-a', role='reviewer', is_active=True,
            owning_organisation=cls.a, name='Rev A', email='rev-a@x.com', first_seen_at=timezone.now())

    def _get(self, uid, **params):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')
        return c.get(URL, params)

    # ── dark ship: ORG-FACING only (owner, 2026-07-26) ──────────────────────
    # This block previously asserted `flag off → 404 even for super`. The owner reversed that:
    # the flag darkens what the TENANT sees, not what the platform operator sees. A super runs
    # the meter and needs to read the numbers BEFORE an organisation is shown them — which is
    # what a dark-until-a-date rollout is for. The org-facing dark ship is unchanged, and that
    # is the invariant these tests now protect.
    @override_settings(BILLING_USAGE_ENABLED=False)
    def test_flag_off_still_darkens_the_org_facing_screen(self):
        """The 1 Aug flip is what opens this to org_admin — not this change."""
        self.assertEqual(self._get('oa-a').status_code, 404)

    @override_settings(BILLING_USAGE_ENABLED=False)
    def test_flag_off_does_not_darken_super(self):
        resp = self._get('super-uid')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['can_see_platform'])

    @override_settings(BILLING_USAGE_ENABLED=False)
    def test_flag_off_keeps_a_404_not_a_403_for_other_roles(self):
        """Ordering guard: the flag check sits BEFORE the role check, so a reviewer sees the
        same 404 they saw while dark. Moving the role check first would turn that into a 403 and
        disclose that the route exists a week before the feature does."""
        self.assertEqual(self._get('rev-a').status_code, 404)

    def test_flag_on_refuses_other_roles_with_403(self):
        """Once live, a wrong role is an honest 403 — the route is no longer a secret."""
        self.assertEqual(self._get('rev-a').status_code, 403)

    # ── super view ──────────────────────────────────────────────────────────
    def test_super_sees_all_orgs_plus_platform(self):
        resp = self._get('super-uid')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['can_see_platform'])
        by_id = {o['organisation_id']: o for o in data['organisations']}
        self.assertIn(None, by_id)                 # platform row
        self.assertTrue(by_id[None]['is_platform'])
        self.assertIn(self.a.id, by_id)
        self.assertIn(self.b.id, by_id)

    # ── org_admin view — THE fence + leak test ────────────────────────────────
    def test_org_admin_sees_only_own_org(self):
        resp = self._get('oa-a')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertFalse(data['can_see_platform'])
        self.assertEqual(len(data['organisations']), 1)
        block = data['organisations'][0]
        self.assertEqual(block['organisation_id'], self.a.id)
        self.assertFalse(block['is_platform'])

    def test_org_admin_payload_leaks_no_platform_or_other_org(self):
        data = self._get('oa-a').json()
        # No platform (NULL) block, no Beta org, anywhere in the payload.
        ids = {o['organisation_id'] for o in data['organisations']}
        self.assertNotIn(None, ids)
        self.assertNotIn(self.b.id, ids)
        blob = str(data)
        self.assertNotIn('Beta Org', blob)
        self.assertNotIn('Platform', blob)

    def test_org_admin_storage_snapshot(self):
        block = self._get('oa-a').json()['organisations'][0]
        self.assertEqual(block['storage_bytes'], 2048)

    # ── role refusals ─────────────────────────────────────────────────────────
    def test_reviewer_is_forbidden(self):
        self.assertEqual(self._get('rev-a').status_code, 403)

    def test_unknown_caller_is_forbidden(self):
        self.assertEqual(self._get('nobody').status_code, 403)

    # ── input validation ──────────────────────────────────────────────────────
    def test_bad_month_is_400(self):
        self.assertEqual(self._get('super-uid', month='2026/07').status_code, 400)
        self.assertEqual(self._get('super-uid', month='July').status_code, 400)

    def test_month_param_scopes_the_data(self):
        # An event in a different month must not appear in this month's totals.
        other = '2020-01'
        ev = UsageEvent.objects.create(organisation=self.a, service='email', source='old')
        UsageEvent.objects.filter(pk=ev.pk).update(created_at='2020-01-15T00:00:00Z')
        this_month = self._get('super-uid').json()
        a_block = next(o for o in this_month['organisations'] if o['organisation_id'] == self.a.id)
        self.assertNotIn('old', [s['service'] for s in a_block['services']])
        # And the old month is listed in the available months.
        self.assertIn(other, this_month['months'])

    # ── exact-key snapshots (the allowlist contract, per role) ────────────────
    def test_super_payload_exact_keys(self):
        data = self._get('super-uid').json()
        # `ai_jobs` + `ai_models_in_use` are SUPER-ONLY (2026-09-11) — the job → model list is a
        # platform fact. `test_and_NEVER_an_org_admin` pins the other side of that.
        self.assertEqual(set(data), {'month', 'months', 'can_see_platform', 'organisations',
                                     'ai_jobs', 'ai_models_in_use', 'platform_services'})
        block = data['organisations'][0]
        self.assertEqual(set(block), {'organisation_id', 'organisation', 'is_platform',
                                      'services', 'totals', 'storage_bytes'})
        self.assertEqual(set(block['totals']),
                         {'events', 'quantity', 'input_tokens', 'output_tokens'})
        svc = next(s for o in data['organisations'] for s in o['services'])
        # `models` joined the allowlist on 2026-09-11: which AI VERSION did the work. It was
        # already recorded on every call and never read back. Still no prices.
        self.assertEqual(set(svc), {'service', 'events', 'quantity', 'input_tokens',
                                    'output_tokens', 'models'})

    def test_the_job_model_list_reaches_a_super(self):
        """The upgrade checklist: which AI version each job is set to."""
        data = self._get('super-uid').json()
        jobs = {j['key']: j for j in data['ai_jobs']}
        self.assertIn('doc_read', jobs)
        self.assertTrue(jobs['doc_read']['model'])          # resolved, never blank
        self.assertIn('gemini-3.8-flash', data['ai_models_in_use'])

    def test_and_NEVER_an_org_admin(self):
        """⚠ Which model a job uses is a PLATFORM fact a tenant cannot change. Their own usage
        split by model is theirs and stays; the list of jobs is not."""
        data = self._get('oa-a').json()
        self.assertNotIn('ai_jobs', data)
        self.assertNotIn('ai_models_in_use', data)

    def test_but_an_org_admin_DOES_see_which_version_did_their_work(self):
        # Drive over the bump: hiding the whole subject from a tenant would pass the test above
        # and take away the half that is genuinely theirs.
        data = self._get('oa-a').json()
        svc = next(s for o in data['organisations'] for s in o['services'])
        self.assertIn('models', svc)

    def test_org_admin_payload_exact_keys(self):
        data = self._get('oa-a').json()
        self.assertEqual(set(data), {'month', 'months', 'can_see_platform', 'organisations',
                                     'platform_services'})
        block = data['organisations'][0]
        self.assertEqual(set(block), {'organisation_id', 'organisation', 'is_platform',
                                      'services', 'totals', 'storage_bytes'})


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   BILLING_USAGE_ENABLED=True)
class TestTheMonthTheScreenOpensOn(TestCase):
    """TD-209. Three things work out "which month" on this screen, and one of them used a
    different clock from the other two.

    The data side is Malaysian throughout — `available_months()` groups with `.dates()` and
    `monthly_usage` filters on `__year`/`__month`, both evaluated by Postgres under
    `TIME_ZONE='Asia/Kuala_Lumpur'`. The DEFAULT month was formatted straight off
    `timezone.now()`, which is an aware UTC instant that `strftime` prints without converting.

    For the eight hours between Malaysian midnight and 08:00 on the 1st, the two disagreed and
    the page opened on a month the data had already left. No figure was ever wrong — the default
    was. What this pins is that ALL THREE agree, at the exact instant they used to diverge.
    """

    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='tz', name='Timezone Org')
        PartnerAdmin.objects.create(supabase_user_id='tz-super',
                                    is_active=True, role='super',
                                    name='Super', email='s@example.org')

    def _payload(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("tz-super")}')
        return client.get(URL).json()

    def test_the_default_month_is_the_malaysian_one_inside_the_window(self):
        """02:00 on 1 September in Malaysia is still 31 August by the world clock."""
        from datetime import UTC, datetime
        from unittest import mock
        inside = datetime(2026, 8, 31, 18, 0, tzinfo=UTC)     # = 2026-09-01 02:00 MYT
        with mock.patch('apps.scholarship.views_admin.billing.timezone.localtime',
                        return_value=timezone.localtime(inside)):
            self.assertEqual(self._payload()['month'], '2026-09')

    def test_the_default_month_names_a_month_the_data_can_actually_be_in(self):
        """The load-bearing one: an event stamped at that instant belongs to the Malaysian
        month, so the month the screen opens on must be the month that event is counted in."""
        from datetime import UTC, datetime
        from unittest import mock
        inside = datetime(2026, 8, 31, 18, 0, tzinfo=UTC)
        ev = UsageEvent.objects.create(organisation=self.org, service='email')
        UsageEvent.objects.filter(pk=ev.pk).update(created_at=inside)
        with mock.patch('apps.scholarship.views_admin.billing.timezone.localtime',
                        return_value=timezone.localtime(inside)):
            data = self._payload()
        self.assertEqual(data['month'], '2026-09')
        self.assertIn('2026-09', data['months'])            # the list agrees…
        block = next(o for o in data['organisations'] if o['organisation_id'] == self.org.id)
        self.assertEqual(block['totals']['events'], 1)      # …and so does the count
