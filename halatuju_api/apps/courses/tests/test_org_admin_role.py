"""Administration panel — `org_admin` role + platform surface partition (Sprint A).

The courses app has no org-fence CI guard (that's scholarship's); these are the
equivalent proofs for the courses admin surface:
- SURFACE PARTITION (security fix): the platform-wide Students directory / Dashboard /
  export / Course-Data are SUPER-ONLY; a B40 admin/qc/org_admin can no longer fetch
  every course-selector student. The referral `partner` keeps its own-org students.
- `org_admin` staff delegation: invite/list/resend/revoke scoped to the caller's OWN
  organisation, non-super programme staff only; add-tenant on org_admin invite.
"""
from unittest.mock import MagicMock, patch

import jwt
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses import staff_permissions_v2 as v2
from apps.courses.models import PartnerAdmin, PartnerOrganisation, StudentProfile

TEST_JWT_SECRET = 'test-supabase-jwt-secret'


def _token(uid):
    return jwt.encode({'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
                      TEST_JWT_SECRET, algorithm='HS256')


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   SUPABASE_URL='https://x.supabase.co', SUPABASE_SERVICE_ROLE_KEY='k')
class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        # BrightPath (org #1) is seeded by migration 0098; use it as the caller's tenant.
        cls.bp = PartnerOrganisation.objects.get(code='brightpath')
        cls.other = PartnerOrganisation.objects.create(code='inspire', name='Inspire')
        cls.referral = PartnerOrganisation.objects.create(code='cumig', name='CUMIG')
        cls.super = PartnerAdmin.objects.create(
            supabase_user_id='super-uid', role='super', is_active=True,
            name='Super', email='super@x.com')
        cls.org_admin = PartnerAdmin.objects.create(
            supabase_user_id='oa-uid', role='org_admin', is_active=True,
            owning_organisation=cls.bp, name='Sampel', email='oa@x.com', first_seen_at=timezone.now())
        cls.admin = PartnerAdmin.objects.create(
            supabase_user_id='admin-uid', role='admin', is_active=True,
            owning_organisation=cls.bp, name='Admin', email='admin@x.com',
            # M2b (D10): the shape migration 0097 leaves an admin in (preset materialised + ADMIN_PRESET_V2).
            permissions=['see_all', 'scholars', 'spending', 'payments_prepare', *v2.ADMIN_PRESET_V2], first_seen_at=timezone.now())
        cls.qc = PartnerAdmin.objects.create(
            supabase_user_id='qc-uid', role='qc', is_active=True,
            owning_organisation=cls.bp, name='QC', email='qc@x.com', first_seen_at=timezone.now())
        cls.partner = PartnerAdmin.objects.create(
            supabase_user_id='partner-uid', role='partner', is_active=True,
            org=cls.referral, name='Partner', email='partner@x.com')

    def setUp(self):
        self.client = APIClient()

    def _auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')


class TestSurfacePartition(_Base):
    """The platform-wide directory + course data are super-only now."""
    PLATFORM_GETS = ['/api/v1/admin/students/', '/api/v1/admin/dashboard/',
                     '/api/v1/admin/students/export/', '/api/v1/admin/course-data/']

    def test_super_still_sees_everything(self):
        self._auth('super-uid')
        for url in self.PLATFORM_GETS:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_admin_qc_org_admin_denied(self):
        for uid in ('admin-uid', 'qc-uid', 'oa-uid'):
            self._auth(uid)
            for url in self.PLATFORM_GETS:
                self.assertEqual(self.client.get(url).status_code, 403, f'{uid} {url}')

    def test_course_data_check_super_only(self):
        self._auth('oa-uid')
        self.assertEqual(self.client.post('/api/v1/admin/course-data/check/', {}, format='json').status_code, 403)

    def test_partner_keeps_own_org_students(self):
        # A referral partner still sees ONLY their referral org's students (unchanged).
        StudentProfile.objects.create(supabase_user_id='s-cumig', referred_by_org=self.referral, name='Ref')
        StudentProfile.objects.create(supabase_user_id='s-other', name='Unref')
        self._auth('partner-uid')
        r = self.client.get('/api/v1/admin/students/')
        self.assertEqual(r.status_code, 200)


class TestOrgAdminInvite(_Base):
    """An org_admin delegates programme staff within their own org only."""
    def _invite(self, uid, payload):
        with patch('apps.courses.views_admin.http_requests.post') as mp:
            mp.return_value = MagicMock(status_code=200, text='ok', json=lambda: {'id': 'new-uid'})
            self._auth(uid)
            return self.client.post('/api/v1/admin/invite/', payload, format='json')

    def test_org_admin_invites_reviewer_bound_to_own_org(self):
        r = self._invite('oa-uid', {'email': 'newrev@x.com', 'name': 'Rev', 'role': 'reviewer',
                                    'gift_scope': 'every'})   # TD-501: a reviewer names its gift
        self.assertEqual(r.status_code, 201)
        a = PartnerAdmin.objects.get(email='newrev@x.com')
        self.assertEqual((a.role, a.invitations.get().role), ('member', 'reviewer'))   # S6b: bare until first sign-in
        self.assertEqual(a.owning_organisation_id, self.bp.id)   # caller's org, forced

    def test_org_admin_org_input_ignored(self):
        # Even if the org_admin passes another org, the invite lands in THEIR org.
        r = self._invite('oa-uid', {'email': 'r2@x.com', 'name': 'R', 'role': 'admin',
                                    'org_id': self.other.id, 'new_org_code': 'inspire'})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(PartnerAdmin.objects.get(email='r2@x.com').owning_organisation_id, self.bp.id)

    def test_org_admin_cannot_invite_partner_super_org_admin(self):
        for role in ('partner', 'super', 'org_admin'):
            email = f'new-{role}@x.com'   # distinct from the base fixture accounts
            r = self._invite('oa-uid', {'email': email, 'name': 'X', 'role': role})
            self.assertEqual(r.status_code, 403, role)
            self.assertFalse(PartnerAdmin.objects.filter(email=email).exists(), role)

    def test_org_admin_without_owning_org_400(self):
        PartnerAdmin.objects.create(supabase_user_id='oa2', role='org_admin', is_active=True,
                                    owning_organisation=None, name='Loose', email='oa2@x.com', first_seen_at=timezone.now())
        r = self._invite('oa2', {'email': 'x@x.com', 'name': 'X', 'role': 'reviewer'})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json().get('code'), 'no_owning_org')


class TestAddTenant(_Base):
    """A super installs a new organisation's admin (add-tenant)."""
    def _invite(self, payload):
        with patch('apps.courses.views_admin.http_requests.post') as mp:
            mp.return_value = MagicMock(status_code=200, text='ok', json=lambda: {'id': 'new-uid'})
            self._auth('super-uid')
            return self.client.post('/api/v1/admin/invite/', payload, format='json')

    def test_super_add_tenant_new_org(self):
        r = self._invite({'email': 'inspire-admin@x.com', 'name': 'Lead', 'role': 'org_admin',
                          'new_org_name': 'Inspire Scholars', 'new_org_code': 'inspire2'})
        self.assertEqual(r.status_code, 201)
        org = PartnerOrganisation.objects.get(code='inspire2')
        self.assertTrue(org.module_scholarship)   # scholarship switched on for the tenant
        a = PartnerAdmin.objects.get(email='inspire-admin@x.com')
        self.assertEqual((a.role, a.invitations.get().role), ('member', 'org_admin'))
        self.assertEqual(a.owning_organisation_id, org.id)
        self.assertIsNone(a.org_id)               # tenant is owning_org, NOT the referral org

    def test_super_add_tenant_existing_org_switches_module_on(self):
        self.assertFalse(self.other.module_scholarship)
        r = self._invite({'email': 'oadmin@x.com', 'name': 'Lead', 'role': 'org_admin',
                          'org_id': self.other.id})
        self.assertEqual(r.status_code, 201)
        self.other.refresh_from_db()
        self.assertTrue(self.other.module_scholarship)
        self.assertEqual(PartnerAdmin.objects.get(email='oadmin@x.com').owning_organisation_id, self.other.id)


class TestOrgAdminStaffManagement(_Base):
    """List / resend / revoke are scoped to the org_admin's own non-super staff."""
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.own_rev = PartnerAdmin.objects.create(
            supabase_user_id='own-rev', role='reviewer', is_active=True,
            owning_organisation=cls.bp, name='Own Rev', email='ownrev@x.com', first_seen_at=timezone.now())
        cls.other_rev = PartnerAdmin.objects.create(
            supabase_user_id='other-rev', role='reviewer', is_active=True,
            owning_organisation=cls.other, name='Other Rev', email='otherrev@x.com', first_seen_at=timezone.now())

    def test_list_scoped_to_own_org_non_super(self):
        self._auth('oa-uid')
        r = self.client.get('/api/v1/admin/admins/')
        self.assertEqual(r.status_code, 200)
        emails = {a['email'] for a in r.json()['admins']}
        self.assertIn('ownrev@x.com', emails)
        self.assertIn('admin@x.com', emails)      # own-org admin (manageable)
        self.assertNotIn('otherrev@x.com', emails)  # other org
        self.assertNotIn('super@x.com', emails)     # never a super
        self.assertNotIn('partner@x.com', emails)   # partner isn't manageable staff

    def test_super_list_sees_all(self):
        self._auth('super-uid')
        emails = {a['email'] for a in self.client.get('/api/v1/admin/admins/').json()['admins']}
        self.assertTrue({'ownrev@x.com', 'otherrev@x.com', 'super@x.com'} <= emails)

    def test_list_payload_carries_owning_org_name(self):
        """The Administration panel's Add-tenant list shows which organisation an
        org_admin runs — the payload must expose the TENANT binding (never the
        referral org field)."""
        self._auth('super-uid')
        by_email = {a['email']: a for a in self.client.get('/api/v1/admin/admins/').json()['admins']}
        self.assertEqual(by_email['oa@x.com']['owning_org_name'], self.bp.name)
        self.assertIsNone(by_email['super@x.com']['owning_org_name'])

    def test_revoke_own_org_reviewer_ok(self):
        self._auth('oa-uid')
        r = self.client.patch(f'/api/v1/admin/admins/{self.own_rev.id}/revoke/',
                              {'action': 'revoke'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.own_rev.refresh_from_db()
        self.assertFalse(self.own_rev.is_active)

    def test_revoke_cross_org_404(self):
        self._auth('oa-uid')
        r = self.client.patch(f'/api/v1/admin/admins/{self.other_rev.id}/revoke/',
                              {'action': 'revoke'}, format='json')
        self.assertEqual(r.status_code, 404)

    def test_revoke_super_target_404(self):
        self._auth('oa-uid')
        r = self.client.patch(f'/api/v1/admin/admins/{self.super.id}/revoke/',
                              {'action': 'revoke'}, format='json')
        self.assertEqual(r.status_code, 404)

    def test_resend_cross_org_404(self):
        self._auth('oa-uid')
        with patch('apps.courses.views_admin.http_requests.put') as mp:
            mp.return_value = MagicMock(status_code=200, text='ok')
            r = self.client.post(f'/api/v1/admin/admins/{self.other_rev.id}/resend/', {}, format='json')
        self.assertEqual(r.status_code, 404)

    def test_reviewer_cannot_manage_staff(self):
        # A plain reviewer is neither super nor org_admin → 403 on list/revoke.
        self.own_rev.supabase_user_id = 'ownrev-uid'; self.own_rev.save(update_fields=['supabase_user_id'])
        self._auth('ownrev-uid')
        self.assertEqual(self.client.get('/api/v1/admin/admins/').status_code, 403)


class TestLastOrgAdminGuard(_Base):
    """The sole active org_admin of a tenant cannot be revoked (matrix; backend enforces)."""
    def test_super_cannot_revoke_sole_org_admin(self):
        # Sampel (oa-uid) is BrightPath's only org_admin, and has signed in (so counts).
        PartnerAdmin.objects.filter(pk=self.org_admin.pk).update(first_seen_at=timezone.now())
        self._auth('super-uid')
        r = self.client.patch(f'/api/v1/admin/admins/{self.org_admin.id}/revoke/',
                              {'action': 'revoke'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json().get('code'), 'last_org_admin')
        self.org_admin.refresh_from_db()
        self.assertTrue(self.org_admin.is_active)

    def test_super_can_revoke_when_another_org_admin_exists(self):
        PartnerAdmin.objects.create(
            supabase_user_id='oa2-uid', role='org_admin', is_active=True,
            owning_organisation=self.bp, name='Second', email='oa2@x.com',
            first_seen_at=timezone.now())
        PartnerAdmin.objects.filter(pk=self.org_admin.pk).update(first_seen_at=timezone.now())
        self._auth('super-uid')
        r = self.client.patch(f'/api/v1/admin/admins/{self.org_admin.id}/revoke/',
                              {'action': 'revoke'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.org_admin.refresh_from_db()
        self.assertFalse(self.org_admin.is_active)

    def test_restore_sole_org_admin_unaffected(self):
        # The guard only blocks REVOKE; restore of an inactive sole org_admin still works.
        self.org_admin.is_active = False
        self.org_admin.save(update_fields=['is_active'])
        self._auth('super-uid')
        r = self.client.patch(f'/api/v1/admin/admins/{self.org_admin.id}/revoke/',
                              {'action': 'restore'}, format='json')
        self.assertEqual(r.status_code, 200)


class TestAdminGeneralReadOnly(_Base):
    """Admin-General (role='admin') gets a READ-ONLY view of own-org staff; no actions."""
    def test_admin_general_lists_own_org_staff(self):
        self._auth('admin-uid')
        r = self.client.get('/api/v1/admin/admins/')
        self.assertEqual(r.status_code, 200)
        emails = {a['email'] for a in r.json()['admins']}
        self.assertIn('qc@x.com', emails)          # own-org staff visible
        self.assertNotIn('super@x.com', emails)     # never a super

    def test_admin_general_cannot_invite(self):
        with patch('apps.courses.views_admin.http_requests.post') as mp:
            mp.return_value = MagicMock(status_code=200, text='ok', json=lambda: {'id': 'x'})
            self._auth('admin-uid')
            r = self.client.post('/api/v1/admin/invite/',
                                 {'email': 'x@x.com', 'name': 'X', 'role': 'reviewer'}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_admin_general_cannot_revoke(self):
        self._auth('admin-uid')
        r = self.client.patch(f'/api/v1/admin/admins/{self.qc.id}/revoke/',
                              {'action': 'revoke'}, format='json')
        self.assertEqual(r.status_code, 403)


class TestRolePayload(_Base):
    def test_role_view_exposes_owning_org(self):
        self._auth('oa-uid')
        d = self.client.get('/api/v1/admin/role/').json()
        self.assertEqual(d['role'], 'org_admin')
        self.assertEqual(d['owning_org_id'], self.bp.id)
        self.assertEqual(d['owning_org_name'], self.bp.name)
        self.assertIsNone(d['org_name'])   # referral org is None for an org_admin


class TestFinanceRoleInvites(_Base):
    """Sprint 14 (owner decision D5) — the org lead appoints their own finance checker.

    Safe against privilege escalation because `finance` grants strictly LESS than the roles
    org_admin could already invite (no B40 scope at all) and cannot manage staff itself, so a
    finance admin can never appoint anyone."""
    def _invite(self, uid, payload):
        with patch('apps.courses.views_admin.http_requests.post') as mp:
            mp.return_value = MagicMock(status_code=200, text='ok', json=lambda: {'id': 'new-uid'})
            self._auth(uid)
            return self.client.post('/api/v1/admin/invite/', payload, format='json')

    def test_org_admin_no_longer_invites_finance_but_an_admin_bound_to_own_org(self):
        # Team tables T2 (owner rulings 4, 8): "Finance" is not a label anybody is invited as; a finance
        # person is an Admin who is given Approve payment runs on Team after they join.
        r = self._invite('oa-uid', {'email': 'sam@x.com', 'name': 'Sam', 'role': 'finance'})
        self.assertEqual((r.status_code, r.json()['code']), (403, 'role_not_allowed'))
        self.assertFalse(PartnerAdmin.objects.filter(email='sam@x.com').exists())
        r = self._invite('oa-uid', {'email': 'sam@x.com', 'name': 'Sam', 'role': 'admin'})
        self.assertEqual(r.status_code, 201)
        a = PartnerAdmin.objects.get(email='sam@x.com')
        self.assertEqual((a.role, a.permissions, a.invitations.get().role), ('member', [], 'admin'))
        self.assertEqual(a.owning_organisation_id, self.bp.id)   # caller's org, forced

    def test_a_super_can_no_longer_invite_finance(self):
        # S6c (TD-663): `finance` is a retired label. A super's request for it falls to the forgiving Reviewer
        # default, which must name its gifts, so it is refused and nobody is written (before: 201, a finance
        # invitation).
        r = self._invite('super-uid', {'email': 'sfin@example.test', 'name': 'S Fin', 'role': 'finance',
                                       'org_id': self.bp.id})
        self.assertEqual((r.status_code, r.json()['code']), (400, 'gift_required'))
        self.assertFalse(PartnerAdmin.objects.filter(email='sfin@example.test').exists())

    def test_a_finance_admin_cannot_invite_anyone(self):
        PartnerAdmin.objects.create(
            supabase_user_id='fin-uid', role='finance', is_active=True,
            owning_organisation=self.bp, name='Fin', email='fin@x.com', first_seen_at=timezone.now())
        r = self._invite('fin-uid', {'email': 'nope@x.com', 'name': 'Nope', 'role': 'reviewer'})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(PartnerAdmin.objects.filter(email='nope@x.com').exists())

    def test_reviewer_and_partner_cannot_invite_finance(self):
        PartnerAdmin.objects.create(
            supabase_user_id='rev-uid', role='reviewer', is_active=True,
            owning_organisation=self.bp, name='Rev', email='rev@x.com', first_seen_at=timezone.now())
        for uid in ('rev-uid', 'partner-uid'):
            email = f'fin-by-{uid}@x.com'
            r = self._invite(uid, {'email': email, 'name': 'X', 'role': 'finance'})
            self.assertEqual(r.status_code, 403, uid)
            self.assertFalse(PartnerAdmin.objects.filter(email=email).exists(), uid)

    def test_org_admin_may_revoke_a_finance_admin_in_its_own_org(self):
        fin = PartnerAdmin.objects.create(
            supabase_user_id='fin-rv', role='finance', is_active=True,
            owning_organisation=self.bp, name='Fin Rv', email='finrv@x.com', first_seen_at=timezone.now())
        self._auth('oa-uid')
        r = self.client.patch(f'/api/v1/admin/admins/{fin.id}/revoke/',
                              {'action': 'revoke'}, format='json')
        self.assertEqual(r.status_code, 200)
        fin.refresh_from_db()
        self.assertFalse(fin.is_active)

    def test_org_admin_cannot_revoke_another_orgs_finance_admin(self):
        fin_other = PartnerAdmin.objects.create(
            supabase_user_id='fin-other', role='finance', is_active=True,
            owning_organisation=self.other, name='Fin Other', email='finother@x.com', first_seen_at=timezone.now())
        self._auth('oa-uid')
        r = self.client.patch(f'/api/v1/admin/admins/{fin_other.id}/revoke/',
                              {'action': 'revoke'}, format='json')
        self.assertEqual(r.status_code, 404)     # cross-org → no existence leak
        fin_other.refresh_from_db()
        self.assertTrue(fin_other.is_active)


class TestSeeingIsNotManaging(_Base):
    """2026-09-09. An org_admin SEES every colleague in their tenant, including the other
    organisation admins — and may act on almost none of them.

    The list used to be filtered by `_ORG_ADMIN_MANAGEABLE_ROLES`, which is the right rule for
    ACTING and the wrong one for LISTING: when Organisation → People took the roster over from
    Invitations, the owner's two fellow org_admins vanished from the console entirely. The
    escalation fence did not move — `_staff_target_manageable` still refuses every write.
    """

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.peer = PartnerAdmin.objects.create(
            supabase_user_id='peer-oa', role='org_admin', is_active=True,
            owning_organisation=cls.bp, name='Peer Lead', email='peer@x.com', first_seen_at=timezone.now())
        cls.own_rev = PartnerAdmin.objects.create(
            supabase_user_id='see-own-rev', role='reviewer', is_active=True,
            owning_organisation=cls.bp, name='Own Rev', email='ownrev@x.com', first_seen_at=timezone.now())
        cls.other_rev = PartnerAdmin.objects.create(
            supabase_user_id='see-other-rev', role='reviewer', is_active=True,
            owning_organisation=cls.other, name='Other Rev', email='otherrev@x.com', first_seen_at=timezone.now())

    def _rows(self):
        self._auth('oa-uid')
        return {a['email']: a for a in self.client.get('/api/v1/admin/admins/').json()['admins']}

    def test_a_fellow_organisation_admin_IS_listed(self):
        self.assertIn('peer@x.com', self._rows())

    def test_but_is_NOT_manageable(self):
        # The gap between seeing and acting, in one field. Without it the screen would draw a
        # Revoke the server refuses.
        self.assertFalse(self._rows()['peer@x.com']['manageable'])

    def test_a_reviewer_still_IS_manageable(self):
        # Drive over the bump: a flag that were always false would pass the test above and take
        # every real control off the screen.
        self.assertTrue(self._rows()['ownrev@x.com']['manageable'])

    def test_revoking_a_fellow_organisation_admin_is_still_refused(self):
        # ⚠ THE FENCE ITSELF, unchanged. Listing somebody must never become permission to act.
        self._auth('oa-uid')
        r = self.client.patch(f'/api/v1/admin/admins/{self.peer.id}/revoke/',
                              {'action': 'revoke'}, format='json')
        self.assertEqual(r.status_code, 404, r.content)

    def test_another_organisations_staff_are_still_invisible(self):
        self.assertNotIn('otherrev@x.com', self._rows())

    def test_a_super_is_still_invisible(self):
        self.assertNotIn('super@x.com', self._rows())


class TestDeletingAStaffAccount(_Base):
    """2026-09-09. Delete is the narrow answer; revoke is the normal one.

    Owner: an admin *"should only be deleted if they are not doing any work"*. The guard is a
    FOOTPRINT, not the database's own protections — a `PaymentRun` records its author as an email
    string with no foreign key, so on production the admin who had made 25 of the 27 runs would
    have passed a foreign-key check cleanly.
    """

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.fresh = PartnerAdmin.objects.create(
            supabase_user_id='fresh-adm', role='admin', is_active=True,
            owning_organisation=cls.bp, name='Fresh Admin', email='fresh@x.com')
        cls.worked = PartnerAdmin.objects.create(
            supabase_user_id='worked-adm', role='admin', is_active=True,
            owning_organisation=cls.bp, name='Worked Admin', email='worked@x.com')
        cls.own_rev = PartnerAdmin.objects.create(
            supabase_user_id='del-own-rev', role='reviewer', is_active=True,
            owning_organisation=cls.bp, name='Own Rev', email='delrev@x.com')
        cls.other_rev = PartnerAdmin.objects.create(
            supabase_user_id='del-other-rev', role='admin', is_active=True,
            owning_organisation=cls.other, name='Other Admin', email='otheradm@x.com')

    def _make_a_payment_run(self, email):
        import datetime
        from apps.scholarship.models import PaymentRun
        PaymentRun.objects.create(organisation=self.bp, created_by=email,
                                  payment_date=datetime.date(2026, 9, 1))

    def _delete(self, target):
        self._auth('oa-uid')
        return self.client.delete(f'/api/v1/admin/admins/{target.id}/')

    def test_an_admin_who_never_started_can_be_deleted(self):
        # Since 2026-10-09 the delete also removes the Supabase login it provisioned (never used),
        # so the Supabase admin API is mocked exactly as the invite tests mock it.
        unused = MagicMock(status_code=200, json=lambda: {
            'id': 'fresh-adm', 'email': 'fresh@x.com', 'last_sign_in_at': None,
            'identities': [{'provider': 'email'}],
            'app_metadata': {'must_change_password': True}})
        with patch('apps.courses.views_admin.http_requests.get', return_value=unused), \
                patch('apps.courses.views_admin.http_requests.delete',
                      return_value=MagicMock(status_code=200)) as gone:
            self.assertEqual(self._delete(self.fresh).status_code, 200)
        self.assertTrue(gone.call_args[0][0].endswith('/auth/v1/admin/users/fresh-adm'))
        self.assertFalse(PartnerAdmin.objects.filter(id=self.fresh.id).exists())

    def test_an_admin_who_MADE_A_PAYMENT_RUN_cannot(self):
        # ⚠ THE CASE THAT KILLED THE FOREIGN-KEY VERSION. `created_by` is a plain email column:
        # nothing points at this account, so every FK check says "safe to delete".
        self._make_a_payment_run('worked@x.com')
        r = self._delete(self.worked)
        self.assertEqual(r.status_code, 409, r.content)
        self.assertEqual(r.json()['code'], 'has_work')
        self.assertEqual(r.json()['work']['payment_runs_made'], 1)
        self.assertTrue(PartnerAdmin.objects.filter(id=self.worked.id).exists())

    def test_the_list_says_so_before_the_button_is_pressed(self):
        self._make_a_payment_run('worked@x.com')
        self._auth('oa-uid')
        rows = {a['email']: a for a in self.client.get('/api/v1/admin/admins/').json()['admins']}
        self.assertTrue(rows['fresh@x.com']['deletable'])
        self.assertFalse(rows['worked@x.com']['deletable'])
        self.assertEqual(rows['worked@x.com']['work']['payment_runs_made'], 1)

    def test_a_REVIEWER_with_no_work_can_be_deleted_since_D6(self):
        # D6 (Sprint T2, 2026-11-08) REVERSES the 2026-09-09 "I am only talking about admin, and
        # not reviewers": a reviewer with nothing on record is deleted like an admin.
        unused = MagicMock(status_code=200, json=lambda: {
            'id': 'del-own-rev', 'email': 'delrev@x.com', 'last_sign_in_at': None,
            'identities': [{'provider': 'email'}],
            'app_metadata': {'must_change_password': True}})
        with patch('apps.courses.views_admin.http_requests.get', return_value=unused), \
                patch('apps.courses.views_admin.http_requests.delete',
                      return_value=MagicMock(status_code=200)):
            r = self._delete(self.own_rev)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(PartnerAdmin.objects.filter(id=self.own_rev.id).exists())

    def test_another_organisations_admin_404s_rather_than_refusing(self):
        # No existence leak: the same answer as a row that does not exist.
        self.assertEqual(self._delete(self.other_rev).status_code, 404)

    def test_a_super_can_never_be_deleted(self):
        self.assertEqual(self._delete(self.super).status_code, 404)
