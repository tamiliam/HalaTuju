"""Payments module — Sprint P2 admin endpoints (org-fence + role gate + happy path).

Mirrors test_org_admin_powers.py's access-control style: reviewer/qc/partner are refused
(403), a cross-org run is 404 (no existence leak), admin/org_admin/super pass. Plus the run
lifecycle over the wire (create/detail/item/sign/cancel/csv).
"""
from datetime import date
from decimal import Decimal
from unittest import mock

import jwt
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.courses.models import PartnerAdmin, PartnerOrganisation, StudentProfile
from apps.scholarship import payments
from apps.scholarship.models import (
    PaymentRun, Programme, ScholarshipApplication, ScholarshipCohort,
)
from django.utils import timezone

TEST_JWT_SECRET = 'test-supabase-jwt-secret'
_PREFIX = '8000400175'


def _token(uid):
    return jwt.encode({'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
                      TEST_JWT_SECRET, algorithm='HS256')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   BURSARY_AGREEMENT_ENABLED=False)
class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org_a = PartnerOrganisation.objects.create(code='pe-a', name='Org A')
        cls.org_b = PartnerOrganisation.objects.create(code='pe-b', name='Org B')
        # Each org runs exactly ONE gift, which is BrightPath's real shape today — so the create
        # endpoint's "omitted + one programme → use it" path is what these tests exercise. The
        # two-programme case (where the operator must choose) is covered in TestProgrammeChoice.
        cls.prog_a = Programme.objects.create(
            organisation=cls.org_a, code='pe-pa', name_en='A Bursary')
        cls.prog_b = Programme.objects.create(
            organisation=cls.org_b, code='pe-pb', name_en='B Bursary')
        cls.cohort_a = ScholarshipCohort.objects.create(
            code='pe-ca', name='CA', year=2026, owning_organisation=cls.org_a,
            programme=cls.prog_a)
        cls.cohort_b = ScholarshipCohort.objects.create(
            code='pe-cb', name='CB', year=2026, owning_organisation=cls.org_b,
            programme=cls.prog_b)

        def app(cohort, org, i, suffix='001'):
            prof = StudentProfile.objects.create(
                supabase_user_id=f'pe-stud-{i}', nric=f'{i:06d}-14-{i:04d}', name=f'Stud {i}')
            return ScholarshipApplication.objects.create(
                cohort=cohort, profile=prof, owning_organisation=org, status='awarded',
                chosen_pathway='matric', award_amount=Decimal('2000'),
                reporting_date=date(2026, 6, 1), vircle_id=_PREFIX + suffix)
        cls.app_a = app(cls.cohort_a, cls.org_a, 1, '001')
        cls.app_b = app(cls.cohort_b, cls.org_b, 2, '002')

        cls.maker = PartnerAdmin.objects.create(
            supabase_user_id='pe-mk', role='admin', is_active=True, owning_organisation=cls.org_a,
            name='Maker One', email='maker@x.com', first_seen_at=timezone.now())
        cls.approver = PartnerAdmin.objects.create(
            supabase_user_id='pe-ap', role='org_admin', is_active=True, owning_organisation=cls.org_a,
            name='Approver One', email='approver@x.com', first_seen_at=timezone.now())
        cls.reviewer = PartnerAdmin.objects.create(
            supabase_user_id='pe-rv', role='reviewer', is_active=True, owning_organisation=cls.org_a,
            name='Rev', email='rev@x.com', first_seen_at=timezone.now())
        cls.qc = PartnerAdmin.objects.create(
            supabase_user_id='pe-qc', role='qc', is_active=True, owning_organisation=cls.org_a,
            name='QC', email='qc@x.com', first_seen_at=timezone.now())
        cls.partner = PartnerAdmin.objects.create(
            supabase_user_id='pe-pt', role='partner', is_active=True, org=cls.org_a,
            name='Partner', email='pt@x.com')
        cls.super = PartnerAdmin.objects.create(
            supabase_user_id='pe-su', role='super', is_active=True, name='Super', email='su@x.com')
        cls.admin_b = PartnerAdmin.objects.create(
            supabase_user_id='pe-ab', role='admin', is_active=True, owning_organisation=cls.org_b,
            name='Admin B', email='ab@x.com', first_seen_at=timezone.now())

    def setUp(self):
        self.client = APIClient()

    def _auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')

    def _create_run(self, uid='pe-mk', pay_date='2026-08-01'):
        self._auth(uid)
        with mock.patch('apps.scholarship.payments.timezone.localdate', return_value=date(2026, 7, 20)):
            return self.client.post('/api/v1/admin/scholarship/payment-runs/',
                                    {'payment_date': pay_date}, format='json')


class TestAccessControl(_Base):
    def test_list_role_gate(self):
        # RE-POINTED by TD-334 (2026-10-05): the organisation-less super names a gift, as the
        # console always does; without one it is `programme_required` (TestTd334, below).
        for uid, q in (('pe-mk', ''), ('pe-ap', ''), ('pe-su', '?programme=pe-pa')):
            self._auth(uid)
            self.assertEqual(self.client.get(f'/api/v1/admin/scholarship/payment-runs/{q}').status_code, 200, uid)
        for uid in ('pe-rv', 'pe-qc', 'pe-pt'):
            self._auth(uid)
            self.assertEqual(self.client.get('/api/v1/admin/scholarship/payment-runs/').status_code, 403, uid)

    def test_create_role_gate(self):
        self.assertEqual(self._create_run('pe-rv').status_code, 403)
        self.assertEqual(self._create_run('pe-qc').status_code, 403)
        self.assertEqual(self._create_run('pe-pt').status_code, 403)

    def test_cross_org_detail_404(self):
        r = self._create_run('pe-mk')
        run_id = r.json()['id']
        self._auth('pe-ab')   # org B admin
        self.assertEqual(self.client.get(f'/api/v1/admin/scholarship/payment-runs/{run_id}/').status_code, 404)

    def test_list_is_org_fenced(self):
        self._create_run('pe-mk')            # a run in org A
        self._auth('pe-ab')                  # org B admin sees none of org A's runs
        self.assertEqual(self.client.get('/api/v1/admin/scholarship/payment-runs/').json()['runs'], [])


class TestRunLifecycle(_Base):
    def test_past_date_rejected(self):
        self._auth('pe-mk')
        with mock.patch('apps.scholarship.payments.timezone.localdate', return_value=date(2026, 8, 5)):
            r = self.client.post('/api/v1/admin/scholarship/payment-runs/',
                                 {'payment_date': '2026-08-01'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'past_date')

    def test_create_lists_eligible_item(self):
        r = self._create_run('pe-mk')
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertEqual(body['status'], 'draft')
        self.assertEqual(len(body['items']), 1)
        self.assertEqual(body['items'][0]['application_id'], self.app_a.id)
        self.assertEqual(body['items'][0]['amount'], '200.00')
        self.assertEqual(body['total'], '200.00')

    def test_item_exclude_requires_reason_then_ok(self):
        run = self._create_run('pe-mk').json()
        item_id = run['items'][0]['id']
        url = f"/api/v1/admin/scholarship/payment-runs/{run['id']}/items/{item_id}/"
        self._auth('pe-mk')
        self.assertEqual(self.client.patch(url, {'included': False, 'exclude_reason': ''}, format='json').status_code, 400)
        r = self.client.patch(url, {'included': False, 'exclude_reason': 'Semester break'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()['items'][0]['included'])

    def test_sign_maker_then_approver_completes(self):
        run = self._create_run('pe-mk').json()
        sign = f"/api/v1/admin/scholarship/payment-runs/{run['id']}/sign/"
        self._auth('pe-mk')
        r1 = self.client.post(sign, {'typed_name': 'Maker One'}, format='json')
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()['status'], 'admin_signed')
        self._auth('pe-ap')
        r2 = self.client.post(sign, {'typed_name': 'Approver One'}, format='json')
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()['status'], 'completed')
        # completion wrote a released disbursement
        self.assertEqual(self.app_a.disbursements.filter(status='released').count(), 1)

    def test_completed_run_does_not_skip_its_own_students(self):
        # Regression (owner 2026-07-17, PR-2026-07-17): after completion the live skipped
        # list matched the run's OWN items as already_paid and listed all its students.
        run = self._create_run('pe-mk').json()
        sign = f"/api/v1/admin/scholarship/payment-runs/{run['id']}/sign/"
        self._auth('pe-mk')
        self.client.post(sign, {'typed_name': 'Maker One'}, format='json')
        self._auth('pe-ap')
        self.client.post(sign, {'typed_name': 'Approver One'}, format='json')
        detail = self.client.get(f"/api/v1/admin/scholarship/payment-runs/{run['id']}/").json()
        self.assertEqual(detail['status'], 'completed')
        skipped_ids = [s['application_id'] for s in detail['skipped']]
        self.assertNotIn(self.app_a.id, skipped_ids)

    def test_sign_name_mismatch(self):
        run = self._create_run('pe-mk').json()
        self._auth('pe-mk')
        r = self.client.post(f"/api/v1/admin/scholarship/payment-runs/{run['id']}/sign/",
                             {'typed_name': 'Wrong Name'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'name_mismatch')

    def test_cancel_draft(self):
        run = self._create_run('pe-mk').json()
        self._auth('pe-mk')
        r = self.client.post(f"/api/v1/admin/scholarship/payment-runs/{run['id']}/cancel/", {}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['status'], 'cancelled')

    def test_csv_download_after_admin_signed(self):
        run = self._create_run('pe-mk').json()
        csv_url = f"/api/v1/admin/scholarship/payment-runs/{run['id']}/csv/"
        self._auth('pe-mk')
        self.assertEqual(self.client.get(csv_url).status_code, 400)   # draft → not_ready
        self.client.post(f"/api/v1/admin/scholarship/payment-runs/{run['id']}/sign/",
                         {'typed_name': 'Maker One'}, format='json')
        r = self.client.get(csv_url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'text/csv')
        body = r.content.decode()
        self.assertIn('Wallet ID', body)
        self.assertNotIn('Phone', body)   # owner 2026-07-16: column dropped
        self.assertIn(self.app_a.vircle_id, r.content.decode())


class TestAdvanceWindowEndpoint(_Base):
    """The API contract for the 25th-of-the-previous-month rule (owner 2026-07-22).

    The frontend deliberately does NOT reimplement the date rule — it renders the `earliest`
    value this endpoint returns. That keeps one source of truth (payments.earliest_payment_date)
    instead of a keep-in-sync pair, so this test guards the field the UI depends on.
    """
    def _post(self, pay_date, pay_month, today=date(2026, 7, 20)):
        self._auth('pe-mk')
        with mock.patch('apps.scholarship.payments.timezone.localdate', return_value=today):
            return self.client.post(
                '/api/v1/admin/scholarship/payment-runs/',
                {'payment_date': pay_date, 'payment_month': pay_month}, format='json')

    def test_too_early_returns_400_with_the_earliest_valid_date(self):
        r = self._post('2026-07-24', '2026-08')
        self.assertEqual(r.status_code, 400)
        body = r.json()
        self.assertEqual(body['code'], 'too_early')
        self.assertEqual(body['earliest'], '2026-07-25')   # the UI renders this verbatim

    def test_the_25th_is_accepted(self):
        self.assertEqual(self._post('2026-07-25', '2026-08').status_code, 201)

    def test_backpay_is_accepted(self):
        """Rule 1: a July run paid in September."""
        r = self._post('2026-09-15', '2026-07', today=date(2026, 9, 1))
        self.assertEqual(r.status_code, 201)

    def test_past_date_still_wins_over_too_early(self):
        """A date in the past is rejected as past_date, not as too_early — the clearer message."""
        r = self._post('2026-07-01', '2026-08')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'past_date')


# ── Sprint 14: finance over the wire ───────────────────────────────────────────

class _FinanceBase(_Base):
    """_Base plus an ACTIVE finance admin in org A — since #39 Sprint 2 the run's APPROVER."""
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.finance = PartnerAdmin.objects.create(
            supabase_user_id='pe-fi', role='finance', is_active=True,
            owning_organisation=cls.org_a, name='Fin One', email='fin@x.com',
            first_seen_at=date(2026, 7, 1))     # has signed in: an eligible approver (fix 4)
        cls.finance_b = PartnerAdmin.objects.create(
            supabase_user_id='pe-fib', role='finance', is_active=True,
            owning_organisation=cls.org_b, name='Fin B', email='finb@x.com', first_seen_at=timezone.now())

    def _sign(self, uid, typed_name, run_id):
        self._auth(uid)
        return self.client.post(f'/api/v1/admin/scholarship/payment-runs/{run_id}/sign/',
                                {'typed_name': typed_name}, format='json')


class TestFinanceAccessControl(_FinanceBase):
    def test_finance_may_read_the_list_and_a_run(self):
        run_id = self._create_run('pe-mk').json()['id']
        self._auth('pe-fi')
        self.assertEqual(self.client.get('/api/v1/admin/scholarship/payment-runs/').status_code, 200)
        self.assertEqual(
            self.client.get(f'/api/v1/admin/scholarship/payment-runs/{run_id}/').status_code, 200)

    def test_finance_may_not_create_a_run(self):
        self.assertEqual(self._create_run('pe-fi').status_code, 403)

    def test_finance_may_not_edit_an_item(self):
        r = self._create_run('pe-mk').json()
        item_id = r['items'][0]['id']
        self._auth('pe-fi')
        resp = self.client.patch(
            f"/api/v1/admin/scholarship/payment-runs/{r['id']}/items/{item_id}/",
            {'amount': '50'}, format='json')
        self.assertEqual(resp.status_code, 403)

    def test_finance_may_not_cancel_a_run(self):
        run_id = self._create_run('pe-mk').json()['id']
        self._auth('pe-fi')
        self.assertEqual(
            self.client.post(f'/api/v1/admin/scholarship/payment-runs/{run_id}/cancel/',
                             {}, format='json').status_code, 403)

    def test_cross_org_run_is_404_for_finance(self):
        run_id = self._create_run('pe-mk').json()['id']
        self._auth('pe-fib')      # org B finance
        self.assertEqual(
            self.client.get(f'/api/v1/admin/scholarship/payment-runs/{run_id}/').status_code, 404)

    def test_finance_may_download_the_csv_at_finance_checked(self):
        run_id = self._create_run('pe-mk').json()['id']
        self._sign('pe-mk', 'Maker One', run_id)
        self._sign('pe-fi', 'Fin One', run_id)
        self._auth('pe-fi')
        resp = self.client.get(f'/api/v1/admin/scholarship/payment-runs/{run_id}/csv/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'text/csv')


class TestFinanceSignEndpoint(_FinanceBase):
    """#39 Sprint 2 over the wire (owner, 2026-10-19, option A): Admin prepares, Finance APPROVES and
    that completes the run; the organisation admin does not countersign while Finance can."""

    def _detail(self, uid, run_id):
        self._auth(uid)
        return self.client.get(f'/api/v1/admin/scholarship/payment-runs/{run_id}/').json()

    def test_detail_payload_carries_the_chain_fields(self):
        body = self._create_run('pe-mk').json()
        self.assertIsNone(body['finance_signed'])
        # No preset holds the check any more: the chain is two steps, under both key names.
        self.assertFalse(body['finance_check_required'])
        self.assertFalse(body['check_step_required'])
        self.assertEqual((body['your_step'], body['can_prepare']), ('sign', True))
        self.assertFalse(body['approver_fallback'])          # Finance holds the approval

        self._sign('pe-mk', 'Maker One', body['id'])
        fin = self._detail('pe-fi', body['id'])
        self.assertEqual((fin['your_step'], fin['can_prepare']), ('approve', False))
        org_admin = self._detail('pe-ap', body['id'])
        self.assertEqual((org_admin['your_step'], org_admin['can_prepare']), (None, True))

        done = self._sign('pe-fi', 'Fin One', body['id']).json()
        self.assertEqual(done['status'], 'completed')
        self.assertEqual(done['org_admin_signed']['email'], 'fin@x.com')   # the APPROVER slot
        self.assertIsNone(done['finance_signed'])
        self.assertIsNone(done['your_step'])
        self.assertFalse(done['approver_fallback'])          # only asked of a run in flight

    def test_the_org_admin_cannot_approve_while_finance_can(self):
        run_id = self._create_run('pe-mk').json()['id']
        self._sign('pe-mk', 'Maker One', run_id)
        resp = self._sign('pe-ap', 'Approver One', run_id)
        self.assertEqual((resp.status_code, resp.json()['code']), (400, 'wrong_role'))
        self.assertEqual(PaymentRun.objects.get(pk=run_id).status, 'admin_signed')

    def test_without_finance_the_org_admin_approves_under_the_fallback(self):
        PartnerAdmin.objects.filter(pk=self.finance.pk).update(is_active=False)
        run_id = self._create_run('pe-mk').json()['id']
        self._sign('pe-mk', 'Maker One', run_id)
        body = self._detail('pe-ap', run_id)
        self.assertEqual((body['your_step'], body['approver_fallback']), ('approve', True))
        with mock.patch('apps.scholarship.sheets.write_payment_csv', return_value=''):
            done = self._sign('pe-ap', 'Approver One', run_id)
        self.assertEqual(done.json()['status'], 'completed')

    def test_a_granted_check_arms_the_three_step_chain_and_surfaces_the_code(self):
        PartnerAdmin.objects.filter(pk=self.qc.pk).update(role='admin', permissions=['payments_check'],
                                                          first_seen_at=date(2026, 7, 1))
        run_id = self._create_run('pe-mk').json()['id']
        self._sign('pe-mk', 'Maker One', run_id)
        self.assertTrue(self._detail('pe-fi', run_id)['check_step_required'])
        resp = self._sign('pe-fi', 'Fin One', run_id)
        self.assertEqual(resp.json()['code'], 'finance_check_required')
        self.assertEqual(self._detail('pe-qc', run_id)['your_step'], 'check')
        self.assertEqual(self._sign('pe-qc', 'QC', run_id).json()['status'], 'finance_checked')
        with mock.patch('apps.scholarship.sheets.write_payment_csv', return_value=''):
            done = self._sign('pe-fi', 'Fin One', run_id)
        self.assertEqual(done.json()['status'], 'completed')

    def test_the_list_serves_your_step_and_can_prepare(self):
        run_id = self._create_run('pe-mk').json()['id']
        self._sign('pe-mk', 'Maker One', run_id)
        for uid, step, prepare in (('pe-fi', 'approve', False), ('pe-mk', None, True),
                                   ('pe-ap', None, True)):
            self._auth(uid)
            body = self.client.get('/api/v1/admin/scholarship/payment-runs/').json()
            row = next(r for r in body['runs'] if r['id'] == run_id)
            self.assertEqual((row['your_step'], body['can_prepare']), (step, prepare), uid)

    def test_reviewer_still_refused_on_sign(self):
        run_id = self._create_run('pe-mk').json()['id']
        self.assertEqual(self._sign('pe-rv', 'Rev', run_id).status_code, 403)


class TestFundingSummaryEndpoint(_FinanceBase):
    URL = '/api/v1/admin/scholarship/payments/funding-summary/'

    # The exact key set finance is allowed to see. A snapshot, so ADDING a field to the
    # serializer fails here and becomes a deliberate role-matrix decision rather than a
    # quiet widening of what a no-B40-scope role can read.
    # `programme` added DELIBERATELY in P2b (owner decision, 2026-07-26): finance reconciles per
    # gift once an org runs more than one, and this snapshot failing is exactly how that addition
    # was reviewed rather than slipped in. It names the gift and nothing else — no code, no
    # organisation — so it widens what finance sees by one non-identifying fact.
    # `wallet_not_live` added DELIBERATELY by TD-244 (2026-10-03): a yes/no that Vircle has not
    # reported this student's wallet switched on — the report that replaced the retired chaser.
    # Payment readiness, which finance already reads off `vircle_id`; no date, no contact.
    KEYS = {'application_id', 'name', 'ref', 'status', 'pathway', 'award_amount',
            'paid_to_date', 'remaining', 'vircle_id', 'last_run', 'programme',
            'wallet_not_live'}

    def test_role_gate(self):
        for uid in ('pe-mk', 'pe-ap', 'pe-fi'):
            self._auth(uid)
            self.assertEqual(self.client.get(self.URL).status_code, 200, uid)
        for uid in ('pe-rv', 'pe-qc', 'pe-pt'):
            self._auth(uid)
            self.assertEqual(self.client.get(self.URL).status_code, 403, uid)

    def test_allowlist_key_set_is_exact(self):
        self._auth('pe-fi')
        rows = self.client.get(self.URL).json()['rows']
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(set(row), self.KEYS)

    def test_no_identifying_or_assessment_fields_leak(self):
        """Belt-and-braces on top of the key snapshot: none of the words that would indicate a
        document / income / verdict / contact leak appear anywhere in the payload."""
        self._auth('pe-fi')
        body = str(self.client.get(self.URL).json()).lower()
        for banned in ('nric', 'verdict', 'income', 'document', 'phone', 'email', 'address'):
            self.assertNotIn(banned, body, banned)

    def test_is_org_fenced(self):
        self._auth('pe-fi')
        ids_a = {r['application_id'] for r in self.client.get(self.URL).json()['rows']}
        self.assertIn(self.app_a.id, ids_a)
        self.assertNotIn(self.app_b.id, ids_a)
        self._auth('pe-fib')      # org B finance sees only org B
        ids_b = {r['application_id'] for r in self.client.get(self.URL).json()['rows']}
        self.assertEqual(ids_b, {self.app_b.id})

    def test_super_without_an_org_SEES_EVERY_ORGANISATION(self):
        """⚠ **REVERSED IN PLACE, 2026-09-12.** This asserted `400 no_org`, matching the Spending
        screen's original refusal. The owner hit that refusal on Spending, it was reversed there on
        2026-09-11 — and this neighbour was missed, so a super opened Payments and the money
        summary came back empty. It was found in the LIVE LOGS (repeated 400s on this path), not
        reported, because the page around it still renders.

        **Do not "restore" the refusal.** The organisation is still the fence for everybody else:
        the two tests above this one prove each finance admin sees only their own tenant.

        RE-POINTED by TD-334 (2026-10-05): the super still opens ANY organisation's gift (both
        gifts below, one per tenant), but naming none is `programme_required` — the web gift gate
        never sends that, and the server no longer pools every tenant into one list for it.
        """
        self._auth('pe-su')
        for prog, app in ((self.prog_a, self.app_a), (self.prog_b, self.app_b)):
            resp = self.client.get(f'{self.URL}?programme={prog.code}')
            self.assertEqual(resp.status_code, 200)
            self.assertEqual({r['application_id'] for r in resp.json()['rows']}, {app.id})
        resp = self.client.get(self.URL)
        self.assertEqual((resp.status_code, resp.json()['code']), (400, 'programme_required'))

    def test_totals_reconcile_with_the_rows(self):
        self._auth('pe-fi')
        body = self.client.get(self.URL).json()
        rows, totals = body['rows'], body['totals']
        self.assertEqual(totals['students'], len(rows))
        self.assertEqual(Decimal(totals['award_total']),
                         sum(Decimal(r['award_amount']) for r in rows))
        self.assertEqual(Decimal(totals['remaining_total']),
                         sum(Decimal(r['remaining']) for r in rows))

    def test_paid_and_remaining_follow_the_ledger(self):
        created = self._create_run('pe-mk').json()
        run_id, reference = created['id'], created['reference']
        self._sign('pe-mk', 'Maker One', run_id)
        self._sign('pe-fi', 'Fin One', run_id)
        with mock.patch('apps.scholarship.sheets.write_payment_csv', return_value=''):
            self._sign('pe-ap', 'Approver One', run_id)
        self._auth('pe-fi')
        row = next(r for r in self.client.get(self.URL).json()['rows']
                   if r['application_id'] == self.app_a.id)
        self.assertEqual(Decimal(row['paid_to_date']), Decimal('200'))
        self.assertEqual(Decimal(row['remaining']), Decimal('1800'))   # 2000 award - 200 paid
        self.assertEqual(row['last_run']['reference'], reference)

    def test_wallet_not_live_names_a_wallet_vircle_has_not_switched_on(self):
        """TD-244: a held wallet with no activation date is flagged and counted; an activated
        one is not; a student with no wallet at all is not (that is `vircle_unconfirmed` on the
        run, a different gap)."""
        from django.utils import timezone
        self._auth('pe-fi')
        body = self.client.get(self.URL).json()
        row = next(r for r in body['rows'] if r['application_id'] == self.app_a.id)
        self.assertIs(row['wallet_not_live'], True)          # wallet held, never activated
        self.assertEqual(body['totals']['wallet_not_live'], 1)
        ScholarshipApplication.objects.filter(pk=self.app_a.pk).update(
            vircle_activated_at=timezone.now())
        body = self.client.get(self.URL).json()
        row = next(r for r in body['rows'] if r['application_id'] == self.app_a.id)
        self.assertIs(row['wallet_not_live'], False)
        self.assertEqual(body['totals']['wallet_not_live'], 0)
        ScholarshipApplication.objects.filter(pk=self.app_a.pk).update(
            vircle_id='', vircle_activated_at=None)
        row = next(r for r in self.client.get(self.URL).json()['rows']
                   if r['application_id'] == self.app_a.id)
        self.assertIs(row['wallet_not_live'], False)          # no wallet: not this report

    def test_last_run_is_null_before_any_completed_run(self):
        self._auth('pe-fi')
        row = next(r for r in self.client.get(self.URL).json()['rows']
                   if r['application_id'] == self.app_a.id)
        self.assertIsNone(row['last_run'])


# ── TD-261: what the run-item box refuses, over the wire ─────────────────────
# Defect 4: 'NaN' on a run line used to be a 500 — `Decimal('NaN')` quantises without raising,
# so the try/except was behind us when the range check compared it and raised.
# Oddity (b): a third decimal place used to be silently ROUNDED. This box is the ONLY path that
# reaches `_payment_amount` (the computed figure, `default_amount`, quantises at its own site and
# is written straight onto the item), and this is money going OUT to a student's wallet.

class TestRunItemAmountRefusals(_Base):

    def _item_url(self):
        run = self._create_run('pe-mk').json()
        return (f"/api/v1/admin/scholarship/payment-runs/{run['id']}/"
                f"items/{run['items'][0]['id']}/")

    def _patch(self, url, amount):
        self._auth('pe-mk')
        return self.client.patch(url, {'amount': amount}, format='json')

    def test_a_non_finite_amount_is_a_400_bad_amount(self):
        url = self._item_url()
        for amount in ('NaN', 'sNaN', 'Infinity', '-Infinity'):
            with self.subTest(amount=amount):
                response = self._patch(url, amount)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()['code'], 'bad_amount')

    def test_a_third_decimal_place_is_refused_not_rounded(self):
        url = self._item_url()
        for amount in ('150.005', '150.001', '12.345678'):
            with self.subTest(amount=amount):
                response = self._patch(url, amount)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()['code'], 'bad_amount')
        # …and nothing was written on the way past: the line still holds its computed figure.
        self.assertEqual(self.client.get(url.rsplit('/items/', 1)[0] + '/')
                         .json()['items'][0]['amount'], '200.00')

    def test_two_decimal_places_and_fewer_are_still_accepted_and_stored_as_cents(self):
        url = self._item_url()
        for amount, stored in (('150.25', '150.25'), ('150.5', '150.50'), ('150', '150.00'),
                               ('0', '0.00')):
            with self.subTest(amount=amount):
                response = self._patch(url, amount)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()['items'][0]['amount'], stored)
