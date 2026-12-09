"""Contract Go-Live Transition — Sprint T1 (backend).

Covers the six T1 behaviours + the plan's T1 acceptance block:
  1. Award email flag matrix — flag-OFF path byte-identical (Vircle award email + setup task);
     flag-ON path sends the sign-flavoured variant and raises NO Vircle task.
  2. Vircle invite at execution + the grandfather skip (a resolved task / non-blank vircle_id →
     nothing sent, nothing raised).
  3. Maintenance flip in payments.complete (active → maintenance on the first released item;
     never from awarded; idempotent from maintenance).
  4. Offer-lapse rework — armed-only lapse, paid apps flagged not lapsed, deadline armed at
     sign-invitation send and cleared when the agreement binds.
  5. Witness resolution order: override → referral → none.
  6. Sources + witness-assignment admin endpoints (super/org_admin only).

All external seams (email backend, Vircle/PDF/Drive) are locmem/mocked — no live calls.
"""
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import jwt
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses.models import PartnerAdmin, PartnerOrganisation, StudentProfile
from apps.scholarship import bursary, payments
from apps.scholarship import sponsorship as svc
from apps.scholarship.models import (
    BursaryAgreement, Consent, Disbursement, Donation, PaymentRun, PaymentRunItem,
    Programme, ScholarshipApplication, ScholarshipCohort, Sponsor, Sponsorship,
    SponsorProfile,
)
from apps.scholarship.tests.contract_helpers import brightpath_org
from apps.scholarship.tests.factories import make_admin

TEST_JWT_SECRET = 'test-supabase-jwt-secret'
ADULT_NRIC = '000101-10-1233'


def _gift():
    """THE gift these fixtures fund into. TD-258 refuses to fund an application that
    belongs to no gift (the NULL programme bucket is not a wallet), and money is restricted
    to the gift it was given to — so the cohort and the donation must name the same one.
    Every cohort here hangs off `brightpath_org()`; idempotent within a test."""
    programme, _ = Programme.objects.get_or_create(
        organisation=brightpath_org(), code='gl-gift',
        defaults={'name_en': 'Go-live Gift'})
    return programme


def _cohort(org, suffix='t1'):
    return ScholarshipCohort.objects.create(
        code=f'gl-{suffix}', name='B40', year=2026, owning_organisation=org,
        programme=_gift())


def _fundable_app(cohort, *, suffix='1', award=Decimal('3000'), referred=None):
    profile = StudentProfile.objects.create(
        supabase_user_id=f'gl-stu-{suffix}', name='Zxq Student', nric=ADULT_NRIC,
        exam_type='spm', grades={'bm': 'A'}, contact_email='student@secret.example',
        contact_phone='012-7776666', referred_by_org=referred)
    app = ScholarshipApplication.objects.create(
        cohort=cohort, profile=profile, status='recommended', award_amount=award,
        notify_email='student@secret.example')
    SponsorProfile.objects.create(application=app, anon_markdown='Determined.', anon_published=True)
    Consent.objects.create(application=app, consent_type='share_with_sponsors', version='e', is_active=True)
    return app


def _sponsor(uid='gl-spon', amount='9000'):
    s = Sponsor.objects.create(
        supabase_user_id=uid, name='Jane', email='jane@sponsor.example', phone='0123',
        source='friend', consent_at=timezone.now(), status='approved')
    Donation.objects.create(sponsor=s, amount=Decimal(amount), programme=_gift())
    return s


def _offered_past_cooloff(cohort, suffix):
    """A HOLDING (offered) sponsorship whose offered_at is older than the email cool-off, so
    release_award_offer_emails will pick it up. Returns (sponsorship, application)."""
    app = _fundable_app(cohort, suffix=suffix)
    sp = svc.fund_student(_sponsor(uid=f'gl-spon-{suffix}'), app)
    old = timezone.now() - timedelta(hours=48)
    Sponsorship.objects.filter(id=sp.id).update(offered_at=old)
    sp.refresh_from_db()
    return sp, app


# ─────────────────────────────────────────────────────────────────────────────
# 1. Award email flag matrix
# ─────────────────────────────────────────────────────────────────────────────
class TestAwardEmailFlagMatrix(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = brightpath_org()
        cls.cohort = _cohort(cls.org)

    @override_settings(BURSARY_AGREEMENT_ENABLED=False)
    @patch('apps.scholarship.sponsorship.offers.raise_setup_task')
    @patch('apps.scholarship.sponsorship.offers.send_award_offer_sign_email')
    @patch('apps.scholarship.sponsorship.offers.send_award_offer_email', return_value=True)
    def test_flag_off_sends_vircle_award_and_raises_task(self, m_vircle, m_sign, m_task):
        sp, app = _offered_past_cooloff(self.cohort, 'off')
        self.assertEqual(svc.release_award_offer_emails(), 1)
        m_vircle.assert_called_once()      # the Vircle-flavoured award email
        m_task.assert_called_once()        # setup task raised, as before
        m_sign.assert_not_called()         # NOT the sign variant
        sp.refresh_from_db()
        self.assertIsNotNone(sp.offer_emailed_at)

    @override_settings(BURSARY_AGREEMENT_ENABLED=True)
    @patch('apps.scholarship.sponsorship.offers.raise_setup_task')
    @patch('apps.scholarship.sponsorship.offers.send_award_offer_sign_email', return_value=True)
    @patch('apps.scholarship.sponsorship.offers.send_award_offer_email')
    def test_flag_on_sends_sign_variant_and_raises_no_task(self, m_vircle, m_sign, m_task):
        sp, app = _offered_past_cooloff(self.cohort, 'on')
        self.assertEqual(svc.release_award_offer_emails(), 1)
        m_sign.assert_called_once()        # the review-&-sign variant
        m_vircle.assert_not_called()       # NO Vircle award email
        m_task.assert_not_called()         # NO Vircle task on this path
        sp.refresh_from_db()
        self.assertIsNotNone(sp.offer_emailed_at)

    @override_settings(BURSARY_AGREEMENT_ENABLED=True,
                       EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_sign_variant_points_to_award_page_and_has_no_vircle(self):
        mail.outbox = []
        from apps.scholarship import emails
        self.assertTrue(emails.send_award_offer_sign_email('s@e.test', 'Zxq', lang='en'))
        body = mail.outbox[0].body
        self.assertIn('/scholarship/award', body)
        self.assertNotIn('Vircle', body)
        self.assertNotIn('eWallet', body)


# ─────────────────────────────────────────────────────────────────────────────
# 2. Vircle invite at execution + grandfather skip
# ─────────────────────────────────────────────────────────────────────────────
class TestVircleAtExecution(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = brightpath_org()
        cls.cohort = _cohort(cls.org)

    def _app(self, suffix, **kw):
        app = _fundable_app(self.cohort, suffix=suffix)
        for k, v in kw.items():
            setattr(app, k, v)
        if kw:
            app.save(update_fields=list(kw))
        return app

    @patch('apps.scholarship.emails.send_vircle_install_email', return_value=True)
    def test_new_student_gets_vircle_email_and_task_at_execution(self, m_email):
        app = self._app('new')
        bursary.send_vircle_setup_at_execution(app)
        m_email.assert_called_once()
        from apps.scholarship import vircle
        self.assertIsNotNone(vircle.setup_task(app))

    @patch('apps.scholarship.emails.send_vircle_install_email', return_value=True)
    def test_grandfather_with_vircle_id_is_skipped(self, m_email):
        app = self._app('gf-id', vircle_id='8000400175123')
        bursary.send_vircle_setup_at_execution(app)
        m_email.assert_not_called()

    @patch('apps.scholarship.emails.send_vircle_install_email', return_value=True)
    def test_grandfather_with_existing_task_is_skipped(self, m_email):
        app = self._app('gf-task')
        from apps.scholarship import vircle
        vircle.raise_setup_task(app)     # they already carry the task (old merged-award cohort)
        m_email.reset_mock()
        bursary.send_vircle_setup_at_execution(app)
        m_email.assert_not_called()

    @patch('apps.scholarship.emails.send_vircle_install_email', return_value=True)
    def test_idempotent_second_call_does_not_resend(self, m_email):
        app = self._app('idem')
        bursary.send_vircle_setup_at_execution(app)
        bursary.send_vircle_setup_at_execution(app)   # task now exists → skip
        m_email.assert_called_once()

    @patch('apps.scholarship.emails.send_vircle_install_email', return_value=False)
    def test_failed_send_raises_no_task_so_it_retries(self, m_email):
        app = self._app('fail')
        bursary.send_vircle_setup_at_execution(app)
        from apps.scholarship import vircle
        self.assertIsNone(vircle.setup_task(app))   # no task on a failed send → next run retries


# ─────────────────────────────────────────────────────────────────────────────
# 3. Maintenance flip in payments.complete
# ─────────────────────────────────────────────────────────────────────────────
class TestMaintenanceFlipOnRun(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = brightpath_org()
        cls.cohort = _cohort(cls.org)

    def _app(self, suffix, status):
        profile = StudentProfile.objects.create(
            supabase_user_id=f'gl-pay-{suffix}', name='Pay Stu', nric=ADULT_NRIC)
        return ScholarshipApplication.objects.create(
            cohort=self.cohort, profile=profile, status=status,
            award_amount=Decimal('2000'), notify_email='p@e.test')

    def _run_and_complete(self, app, amount='200', ref='r'):
        run = PaymentRun.objects.create(
            organisation=self.org, payment_date=date(2026, 7, 1), period_month=date(2026, 7, 1),
            status='completed', reference=f'{ref}-{app.id}')
        PaymentRunItem.objects.create(run=run, application=app, included=True, amount=Decimal(amount))
        return payments.complete(run)

    def test_active_flips_to_maintenance_on_first_paid_run(self):
        app = self._app('active', 'active')
        self._run_and_complete(app)
        app.refresh_from_db()
        self.assertEqual(app.status, 'maintenance')
        self.assertIsNotNone(app.maintenance_at)

    def test_awarded_never_flips(self):
        app = self._app('awarded', 'awarded')
        self._run_and_complete(app)
        app.refresh_from_db()
        self.assertEqual(app.status, 'awarded')

    def test_maintenance_stays_maintenance(self):
        app = self._app('maint', 'maintenance')
        self._run_and_complete(app, ref='r2')
        app.refresh_from_db()
        self.assertEqual(app.status, 'maintenance')

    def test_zero_amount_item_does_not_flip(self):
        app = self._app('zero', 'active')
        run = PaymentRun.objects.create(
            organisation=self.org, payment_date=date(2026, 7, 1), period_month=date(2026, 7, 1),
            status='completed', reference=f'zero-{app.id}')
        PaymentRunItem.objects.create(run=run, application=app, included=True, amount=Decimal('0'))
        payments.complete(run)
        app.refresh_from_db()
        self.assertEqual(app.status, 'active')   # no money released → no flip


# ─────────────────────────────────────────────────────────────────────────────
# 4. Offer-lapse rework
# ─────────────────────────────────────────────────────────────────────────────
class TestLapseRework(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = brightpath_org()
        cls.cohort = _cohort(cls.org)

    def _armed_offer(self, suffix, *, days_ago=1):
        app = _fundable_app(self.cohort, suffix=suffix)
        sp = svc.fund_student(_sponsor(uid=f'gl-lap-{suffix}'), app)
        Sponsorship.objects.filter(id=sp.id).update(
            accept_deadline=timezone.now() - timedelta(days=days_ago))
        sp.refresh_from_db()
        return sp, app

    def test_null_deadline_never_lapses(self):
        app = _fundable_app(self.cohort, suffix='null')
        sp = svc.fund_student(_sponsor(uid='gl-lap-null'), app)
        self.assertIsNone(sp.accept_deadline)
        self.assertEqual(svc.lapse_expired_offers(), {'lapsed': 0, 'flagged': []})

    def test_armed_and_expired_unpaid_offer_lapses(self):
        sp, app = self._armed_offer('exp')
        result = svc.lapse_expired_offers()
        self.assertEqual(result['lapsed'], 1)
        self.assertEqual(result['flagged'], [])
        sp.refresh_from_db()
        self.assertEqual(sp.status, 'lapsed')

    def test_paid_app_is_flagged_not_lapsed(self):
        sp, app = self._armed_offer('paid')
        Disbursement.objects.create(
            application=app, amount=Decimal('200'), status='released', sequence=1,
            released_at=timezone.now())
        result = svc.lapse_expired_offers()
        self.assertEqual(result['lapsed'], 0)
        self.assertEqual(result['flagged'], [app.id])
        sp.refresh_from_db()
        self.assertEqual(sp.status, 'offered')   # protected — never lapsed out from under money

    def test_arm_sign_deadline_sets_window(self):
        app = _fundable_app(self.cohort, suffix='arm')
        svc.fund_student(_sponsor(uid='gl-lap-arm'), app)
        with override_settings(SIGN_ACCEPT_DEADLINE_DAYS=30):
            deadline = svc.arm_sign_deadline(app)
        self.assertIsNotNone(deadline)
        sp = svc.current_offer(app)
        self.assertIsNotNone(sp.accept_deadline)
        self.assertGreater(sp.accept_deadline, timezone.now() + timedelta(days=29))


# ─────────────────────────────────────────────────────────────────────────────
# 4b. Sign-invitation command arms the deadline
# ─────────────────────────────────────────────────────────────────────────────
class TestSignInvitationArmsDeadline(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = brightpath_org()
        cls.cohort = _cohort(cls.org)
        # TD-229: the invitation is sent only when THIS gift has an agreement to sign — so the
        # gift these students belong to gets an active template of its own.
        from apps.scholarship import contracts
        from apps.scholarship.tests.contract_helpers import make_deployable
        t = make_deployable('2026-gl-invite', programme=_gift().code)
        contracts.submit_for_deployment(t)
        contracts.deploy(t, is_super=True)

    @override_settings(BURSARY_AGREEMENT_ENABLED=True, SIGN_ACCEPT_DEADLINE_DAYS=30)
    @patch('apps.scholarship.management.commands.send_sign_invitation_emails.send_sign_invitation_email', return_value=True)
    def test_command_arms_deadline_on_successful_send(self, _m):
        app = _fundable_app(self.cohort, suffix='inv')
        svc.fund_student(_sponsor(uid='gl-inv'), app)
        with override_settings(SIGN_INVITE_APP_IDS=str(app.id)):
            call_command('send_sign_invitation_emails')
        sp = svc.current_offer(app)
        self.assertIsNotNone(sp.accept_deadline)
        self.assertGreater(sp.accept_deadline, timezone.now() + timedelta(days=29))

    @override_settings(BURSARY_AGREEMENT_ENABLED=True, SIGN_ACCEPT_DEADLINE_DAYS=30)
    @patch('apps.scholarship.management.commands.send_sign_invitation_emails.send_sign_invitation_email', return_value=False)
    def test_failed_send_does_not_arm(self, _m):
        app = _fundable_app(self.cohort, suffix='inv-fail')
        svc.fund_student(_sponsor(uid='gl-inv-fail'), app)
        with override_settings(SIGN_INVITE_APP_IDS=str(app.id)):
            call_command('send_sign_invitation_emails')
        sp = svc.current_offer(app)
        self.assertIsNone(sp.accept_deadline)

    @override_settings(BURSARY_AGREEMENT_ENABLED=True, SIGN_ACCEPT_DEADLINE_DAYS=30)
    @patch('apps.scholarship.management.commands.send_sign_invitation_emails.send_sign_invitation_email', return_value=True)
    def test_a_gift_with_no_template_is_not_invited_and_no_clock_starts(self, send):
        """TD-229: a student whose GIFT has no active agreement would be invited to a signing
        step that can only refuse — so no email, no clock, and the operator is told why."""
        from io import StringIO
        bare = Programme.objects.create(organisation=self.org, code='gl-bare', name_en='Bare Gift')
        cohort = ScholarshipCohort.objects.create(
            code='gl-bare', name='B40', year=2026, owning_organisation=self.org, programme=bare)
        app = _fundable_app(cohort, suffix='inv-bare')
        s = Sponsor.objects.create(
            supabase_user_id='gl-inv-bare', name='Jane', email='bare@sponsor.example',
            phone='0123', source='friend', consent_at=timezone.now(), status='approved')
        Donation.objects.create(sponsor=s, amount=Decimal('9000'), programme=bare)
        svc.fund_student(s, app)
        out = StringIO()
        with override_settings(SIGN_INVITE_APP_IDS=str(app.id)):
            call_command('send_sign_invitation_emails', stdout=out)
        send.assert_not_called()
        self.assertIsNone(svc.current_offer(app).accept_deadline)
        self.assertIn('no_active_template', out.getvalue())


# ─────────────────────────────────────────────────────────────────────────────
# 5. Witness resolution order
# ─────────────────────────────────────────────────────────────────────────────
class TestWitnessResolution(TestCase):
    @classmethod
    def setUpTestData(cls):
        from apps.scholarship.models import ReferralSource
        cls.org = brightpath_org()
        cls.cohort = _cohort(cls.org)
        # Sources Sprint B: the referral partner row and its SOURCE twin (same id and code); the
        # override is a source of the organisation.
        cls.referral = PartnerOrganisation.objects.create(code='wr-ref', name='Referral Org',
                                                          is_referral_partner=True)
        cls.referral_source = ReferralSource.objects.create(
            pk=cls.referral.pk, organisation=cls.org, code='wr-ref', name='Referral Org')
        cls.override = ReferralSource.objects.create(organisation=cls.org, code='wr-ovr',
                                                     name='Override Org')

    def _app(self, suffix, *, referred=None, override=None):
        app = _fundable_app(self.cohort, suffix=suffix, referred=referred)
        if override is not None:
            app.witness_org = override
            app.save(update_fields=['witness_org'])
        return app

    def test_override_wins(self):
        app = self._app('ovr', referred=self.referral, override=self.override)
        self.assertEqual(bursary._resolve_witness_org(app), self.override)

    def test_the_applications_source_when_no_override(self):
        # Sources Sprint C: the source THIS APPLICATION named at submit (was: the profile's source,
        # else the referral partner's twin).
        app = self._app('src')
        app.source = self.referral_source
        app.save(update_fields=['source'])
        self.assertEqual(bursary._resolve_witness_org(app), self.referral_source)

    def test_a_referral_partner_alone_is_never_the_witness(self):
        # Superseded the Sprint A/B "referral when no override" (owner ruling 2026-10-09, Sprint C):
        # the witness comes from the source only — a `?ref=` partner, even with a source twin,
        # witnesses nothing.
        app = self._app('ref', referred=self.referral)
        self.assertIsNone(bursary._resolve_witness_org(app))

    def test_none_when_neither(self):
        app = self._app('none')
        self.assertIsNone(bursary._resolve_witness_org(app))


# ─────────────────────────────────────────────────────────────────────────────
# 6. Sources + witness-assignment admin endpoints (super/org_admin only)
# ─────────────────────────────────────────────────────────────────────────────
def _token(uid):
    return jwt.encode({'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
                      TEST_JWT_SECRET, algorithm='HS256')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestSourcesAdminAPI(TestCase):
    SOURCES = '/api/v1/admin/scholarship/sources/'

    @classmethod
    def setUpTestData(cls):
        from apps.scholarship.models import ReferralSource
        cls.org = brightpath_org()
        cls.cohort = _cohort(cls.org)
        # A SOURCE owned by the organisation (sources Sprint B).
        cls.src = ReferralSource.objects.create(
            organisation=cls.org, code='src-a', name='Source A', contact_person='P',
            contact_email='p@e.test', phone='0111', show_in_apply=True)
        cls.superadmin = PartnerAdmin.objects.create(
            supabase_user_id='gl-super', role='super', is_active=True,
            name='Super', email='s@x.com')
        cls.oa = PartnerAdmin.objects.create(
            supabase_user_id='gl-oa', role='org_admin', is_active=True,
            owning_organisation=cls.org, name='OA', email='oa@x.com', first_seen_at=timezone.now())
        cls.reviewer = PartnerAdmin.objects.create(
            supabase_user_id='gl-rev', role='reviewer', is_active=True,
            owning_organisation=cls.org, name='Rev', email='r@x.com', first_seen_at=timezone.now())
        # The Admin role manages sources too (owner 2026-07-19); qc does NOT. M2b: the factory, so the
        # row holds the page keys migration 0097 stored (an admin's live shape).
        cls.adm = make_admin('admin', owning_org=cls.org, uid='gl-adm', name='Adm', email='a@x.com')
        cls.qc = PartnerAdmin.objects.create(
            supabase_user_id='gl-qc', role='qc', is_active=True,
            owning_organisation=cls.org, name='Qc', email='qc@x.com', first_seen_at=timezone.now())
        # Counts come from bursary APPLICATIONS attributed by THEIR OWN answer (sources Sprint C:
        # `ScholarshipApplication.source`, kept at submit; until then the profile's chip) — NOT
        # the referred_by_org FK. One applicant via src-a → src-a's count is 1; two self-referred
        # applicants (fixed choices) are nobody's source — since sources Sprint B the house org
        # is not a source and no longer carries them as a residual.
        from apps.scholarship.gift_sources import submitted_source
        for suffix, chip in (('srca', 'src-a'), ('house1', 'halatuju'), ('house2', 'social')):
            a = _fundable_app(cls.cohort, suffix=suffix)
            a.profile.referral_source = chip
            a.profile.save(update_fields=['referral_source'])
            a.referral_code, a.source = chip, submitted_source(cls.org.id, chip)
            a.save(update_fields=['referral_code', 'source'])

    def setUp(self):
        from rest_framework.test import APIClient
        self.client = APIClient()

    def _auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')

    def test_list_with_counts_super_admin_orgadmin(self):
        # super + Admin + org_admin may all manage sources (owner 2026-07-19).
        for uid in ('gl-super', 'gl-oa', 'gl-adm'):
            self._auth(uid)
            r = self.client.get(self.SOURCES)
            self.assertEqual(r.status_code, 200, uid)
            rows = {s['code']: s for s in r.json()['sources']}
            # External partner: application count by its own chip.
            self.assertEqual(rows['src-a']['student_count'], 1, uid)
            self.assertEqual(rows['src-a']['phone'], '0111', uid)
            # The house org is not a source (sources Sprint B): it is not listed at all.
            self.assertNotIn('brightpath', rows, uid)

    def test_a_drifted_partner_link_never_reaches_a_source_count(self):
        # A drifted FK must NOT leak into a source's count: an applicant whose chip is a
        # self-referral ('other') but whose referred_by_org names a referral partner counts for
        # nobody's source. Guards the CUMIG-inflation bug.
        partner = PartnerOrganisation.objects.create(code='gl-rp', name='RP',
                                                     is_referral_partner=True)
        drift = _fundable_app(self.cohort, suffix='drift')
        drift.profile.referral_source = 'other'
        drift.profile.referred_by_org = partner
        drift.profile.save(update_fields=['referral_source', 'referred_by_org'])
        self._auth('gl-super')
        rows = {s['code']: s for s in self.client.get(self.SOURCES).json()['sources']}
        self.assertEqual(rows['src-a']['student_count'], 1)       # unchanged by the drift
        self.assertEqual(set(rows), {'src-a'})                    # no partner, no house row

    def test_add_source_moved_into_the_invite_which_an_admin_may_not_send(self):
        # ⚠ FLIPPED ON PURPOSE (source sign-in S2, 2026-10-30): the Sources POST is retired (410) —
        # a source is added by inviting its person, which only a super or an org_admin may do. The
        # Admin role keeps the list and Edit (owner 2026-07-19), not Add.
        from apps.scholarship.models import ReferralSource
        from apps.scholarship.tests.test_sources_b import add_source
        self._auth('gl-adm')
        r = self.client.post(self.SOURCES, {'code': 'admincreated', 'name': 'By Admin'}, format='json')
        self.assertEqual((r.status_code, r.json()['code']), (410, 'use_source_invitation'))
        self.assertEqual(add_source(self.client, 'admincreated', 'By Admin').status_code, 403)
        self.assertFalse(ReferralSource.objects.filter(code='admincreated').exists())
        self.assertFalse(PartnerOrganisation.objects.filter(code='admincreated').exists())

    def test_reviewer_and_qc_forbidden(self):
        for uid in ('gl-rev', 'gl-qc'):
            self._auth(uid)
            self.assertEqual(self.client.get(self.SOURCES).status_code, 403, uid)
            self.assertEqual(self.client.post(self.SOURCES, {'code': 'x', 'name': 'X'}).status_code, 403, uid)

    def test_create_source(self):
        # A super with no organisation of its own names the owner with the crumb (`?org=`).
        # Through the source invite since source sign-in S2.
        from apps.scholarship.models import ReferralSource
        from apps.scholarship.tests.test_sources_b import add_source
        self._auth('gl-super')
        r = add_source(self.client, 'NewOrg', 'New Org', '?org=brightpath', phone='0999')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(ReferralSource.objects.filter(code='neworg', organisation=self.org,
                                                      phone='0999').exists())

    def test_create_duplicate_code_rejected(self):
        from apps.scholarship.tests.test_sources_b import add_source
        self._auth('gl-oa')
        r = add_source(self.client, 'src-a', 'Dup')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'code_taken')

    def test_patch_contacts_and_active_flag(self):
        self._auth('gl-oa')
        r = self.client.patch(f'{self.SOURCES}{self.src.id}/',
                              {'phone': '0222', 'show_in_apply': False, 'contact_email': 'n@e.test'},
                              format='json')
        self.assertEqual(r.status_code, 200)
        self.src.refresh_from_db()
        self.assertEqual(self.src.phone, '0222')
        self.assertFalse(self.src.show_in_apply)
        self.assertEqual(self.src.contact_email, 'n@e.test')

    def test_assign_and_clear_witness(self):
        app = _fundable_app(self.cohort, suffix='wit')
        url = f'/api/v1/admin/scholarship/applications/{app.id}/witness/'
        self._auth('gl-super')
        r = self.client.patch(url, {'witness_org': 'src-a'}, format='json')
        self.assertEqual(r.status_code, 200)
        app.refresh_from_db()
        self.assertEqual(app.witness_org_id, self.src.id)
        # clear
        r = self.client.patch(url, {'witness_org': None}, format='json')
        self.assertEqual(r.status_code, 200)
        app.refresh_from_db()
        self.assertIsNone(app.witness_org_id)

    def test_assign_unknown_org_rejected(self):
        app = _fundable_app(self.cohort, suffix='wit2')
        self._auth('gl-super')
        r = self.client.patch(f'/api/v1/admin/scholarship/applications/{app.id}/witness/',
                              {'witness_org': 'nope'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'unknown_organisation')

    def test_witness_assign_reviewer_forbidden(self):
        app = _fundable_app(self.cohort, suffix='wit3')
        self._auth('gl-rev')
        r = self.client.patch(f'/api/v1/admin/scholarship/applications/{app.id}/witness/',
                              {'witness_org': 'src-a'}, format='json')
        self.assertEqual(r.status_code, 403)
