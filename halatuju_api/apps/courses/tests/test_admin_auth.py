import datetime
from unittest.mock import MagicMock, patch

import jwt
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses import staff_membership
from apps.courses.models import PartnerOrganisation, PartnerAdmin, StudentProfile

TEST_JWT_SECRET = 'test-supabase-jwt-secret'


def _token(uid):
    return jwt.encode(
        {'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
        TEST_JWT_SECRET, algorithm='HS256',
    )


class PartnerOrgFieldsTest(TestCase):
    def test_contact_fields(self):
        org = PartnerOrganisation.objects.create(
            code='cumig', name='CUMIG',
            contact_person='Encik Ali',
            phone='012-3456789',
        )
        self.assertEqual(org.contact_person, 'Encik Ali')
        self.assertEqual(org.phone, '012-3456789')

    def test_contact_fields_optional(self):
        org = PartnerOrganisation.objects.create(code='cumig', name='CUMIG')
        self.assertEqual(org.contact_person, '')
        self.assertEqual(org.phone, '')


class PartnerAdminModelTest(TestCase):
    def setUp(self):
        self.org = PartnerOrganisation.objects.create(code='cumig', name='CUMIG')

    def test_create_partner_admin(self):
        admin = PartnerAdmin.objects.create(
            email='admin@cumig.org',
            name='Ali Ahmad',
            org=self.org,
        )
        self.assertEqual(admin.email, 'admin@cumig.org')
        self.assertEqual(admin.org, self.org)
        self.assertFalse(admin.is_super)
        self.assertIsNone(admin.supabase_user_id)

    def test_create_super_admin(self):
        admin = PartnerAdmin.objects.create(
            email='super@halatuju.com',
            name='Super Admin',
            role='super',
        )
        self.assertTrue(admin.is_super)
        self.assertIsNone(admin.org)

    def test_email_unique(self):
        PartnerAdmin.objects.create(email='admin@cumig.org', name='Admin 1', org=self.org)
        with self.assertRaises(Exception):
            PartnerAdmin.objects.create(email='admin@cumig.org', name='Admin 2', org=self.org)

    def test_supabase_uid_backfill(self):
        admin = PartnerAdmin.objects.create(email='admin@cumig.org', name='Ali', org=self.org)
        self.assertIsNone(admin.supabase_user_id)
        admin.supabase_user_id = 'uid-123'
        admin.save()
        admin.refresh_from_db()
        self.assertEqual(admin.supabase_user_id, 'uid-123')

    def test_str(self):
        admin = PartnerAdmin.objects.create(email='admin@cumig.org', name='Ali', org=self.org)
        self.assertIn('Ali', str(admin))
        self.assertIn('CUMIG', str(admin))


class PartnerAdminMixinTest(TestCase):
    def setUp(self):
        self.org = PartnerOrganisation.objects.create(code='cumig', name='CUMIG')
        self.partner_admin = PartnerAdmin.objects.create(
            supabase_user_id='admin-uid-1',
            email='admin@cumig.org',
            name='Ali',
            org=self.org,
        )
        self.super_admin = PartnerAdmin.objects.create(
            supabase_user_id='super-uid-1',
            email='super@halatuju.com',
            name='Super',
            role='super',
        )
        for i in range(2):
            StudentProfile.objects.create(
                supabase_user_id=f'student-{i}',
                name=f'Student {i}',
                referred_by_org=self.org,
            )
        StudentProfile.objects.create(
            supabase_user_id='student-other',
            name='Other',
        )

    def test_get_admin_by_uid(self):
        admin = PartnerAdmin.objects.filter(supabase_user_id='admin-uid-1').first()
        self.assertIsNotNone(admin)
        self.assertEqual(admin.org, self.org)

    def test_get_admin_by_email_fallback(self):
        self.partner_admin.supabase_user_id = None
        self.partner_admin.save()
        admin = PartnerAdmin.objects.filter(email='admin@cumig.org').first()
        self.assertIsNotNone(admin)
        admin.supabase_user_id = 'new-uid'
        admin.save()
        admin.refresh_from_db()
        self.assertEqual(admin.supabase_user_id, 'new-uid')

    def test_partner_admin_sees_own_students(self):
        students = StudentProfile.objects.filter(referred_by_org=self.org)
        self.assertEqual(students.count(), 2)

    def test_super_admin_sees_all_students(self):
        students = StudentProfile.objects.all()
        self.assertEqual(students.count(), 3)

    def test_unverified_email_does_not_acquire_admin(self):
        """TD audit 2026-06-14 — defence-in-depth. A caller presenting an admin's email in a JWT
        whose email is NOT verified must NOT be linked to that admin row (no privilege grab)."""
        from types import SimpleNamespace
        from apps.courses.views_admin import PartnerAdminMixin
        self.partner_admin.supabase_user_id = None
        self.partner_admin.save()
        req = SimpleNamespace(
            user_id='attacker-uid',
            supabase_user={'email': 'admin@cumig.org', 'email_verified': False})
        unconfirmed = {'id': 'attacker-uid', 'email': 'admin@cumig.org', 'email_confirmed_at': None}
        with patch('apps.courses.supabase_admin.read_auth_user', return_value=unconfirmed):
            self.assertIsNone(PartnerAdminMixin().get_admin(req))
        self.partner_admin.refresh_from_db()
        self.assertIsNone(self.partner_admin.supabase_user_id)  # not backfilled

    def test_verified_email_acquires_admin(self):
        """Positive control: an email the SERVER confirms (`email_confirmed_at`, audit SEC-02) still
        links + backfills the admin row."""
        from types import SimpleNamespace
        from apps.courses.views_admin import PartnerAdminMixin
        self.partner_admin.supabase_user_id = None
        self.partner_admin.save()
        req = SimpleNamespace(
            user_id='legit-uid',
            supabase_user={'email': 'admin@cumig.org', 'email_verified': True})
        confirmed = {'id': 'legit-uid', 'email': 'admin@cumig.org', 'email_confirmed_at': '2026-11-01T00:00:00Z'}
        with patch('apps.courses.supabase_admin.read_auth_user', return_value=confirmed) as read:
            admin = PartnerAdminMixin().get_admin(req)
        read.assert_called_once_with('legit-uid')
        self.assertIsNotNone(admin)
        self.partner_admin.refresh_from_db()
        self.assertEqual(self.partner_admin.supabase_user_id, 'legit-uid')  # backfilled

    def test_admin_role_view_exists(self):
        from apps.courses.views_admin import AdminRoleView
        self.assertTrue(hasattr(AdminRoleView, 'get'))

    def test_invite_view_exists(self):
        from apps.courses.views_staff import AdminInviteView   # moved there, request #39 S1
        self.assertTrue(hasattr(AdminInviteView, 'post'))

    def test_orgs_view_exists(self):
        from apps.courses.views_admin import AdminOrgsView
        self.assertTrue(hasattr(AdminOrgsView, 'get'))


@override_settings(
    ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
    SUPABASE_SERVICE_ROLE_KEY='svc-key', SUPABASE_URL='https://x.supabase.co',
)
class AdminInviteRoleTest(TestCase):
    """F5: the inviter picks the new admin's role (super|reviewer|viewer)."""

    @classmethod
    def setUpTestData(cls):
        cls.superadmin = PartnerAdmin.objects.create(
            supabase_user_id='super-uid', role='super', is_active=True,
            name='Super', email='super@halatuju.com',
        )

    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("super-uid")}')

    def _invite(self, email, role=None):
        # TD-501 (A1.3): a reviewer invite names its gift; other roles ignore the choice.
        payload = {'email': email, 'name': 'Invitee', 'gift_scope': 'every'}
        if role is not None:
            payload['role'] = role
        with patch('apps.courses.views_admin.http_requests.post') as mock_post:
            mock_post.return_value = MagicMock(
                status_code=200, text='ok', json=lambda: {'id': 'new-supabase-uid'})
            self.mock_post = mock_post
            return self.client.post('/api/v1/admin/invite/', payload, format='json')

    def test_invite_reviewer(self):
        r = self._invite('rev@example.com', 'reviewer')
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()['role'], 'reviewer')
        a = PartnerAdmin.objects.get(email='rev@example.com')
        self.assertEqual((a.role, a.invitations.get().role), ('member', 'reviewer'))   # S6b: bare till sign-in
        self.assertFalse(a.is_super)

    def test_invite_viewer(self):
        self._invite('view@example.com', 'admin')
        a = PartnerAdmin.objects.get(email='view@example.com')
        self.assertEqual((a.role, a.invitations.get().role), ('member', 'admin'))
        self.assertFalse(a.is_super)

    def test_invite_existing_supabase_user_grants_without_password(self):
        # Supabase 422 email_exists (person already has an account) is NOT a failure:
        # create the admin row anyway — it links by email on their next sign-in. We must NOT
        # reset the password of an account we did not create.
        payload = {'email': 'existing@example.com', 'name': 'Existing User', 'role': 'admin'}
        with patch('apps.courses.views_admin.http_requests.post') as mock_post:
            mock_post.return_value = MagicMock(
                status_code=422, text='exists',
                json=lambda: {'code': 422, 'error_code': 'email_exists', 'msg': 'already registered'})
            r = self.client.post('/api/v1/admin/invite/', payload, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.json()['already_registered'])
        a = PartnerAdmin.objects.get(email='existing@example.com')
        self.assertEqual((a.role, a.invitations.get().role), ('member', 'admin'))
        self.assertIsNone(a.supabase_user_id)  # backfilled when they next sign in
        # They still get told they have access — but with no password in the mail.
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn('temporary password', mail.outbox[0].body)

    def test_invite_genuine_supabase_failure_502(self):
        # Any other Supabase error is still a failure — 502, no admin row created.
        payload = {'email': 'fail@example.com', 'name': 'X', 'role': 'reviewer', 'gift_scope': 'every'}
        with patch('apps.courses.views_admin.http_requests.post') as mock_post:
            mock_post.return_value = MagicMock(
                status_code=500, text='boom', json=lambda: {'error_code': 'unexpected'})
            r = self.client.post('/api/v1/admin/invite/', payload, format='json')
        self.assertEqual(r.status_code, 502)
        self.assertFalse(PartnerAdmin.objects.filter(email='fail@example.com').exists())

    def test_invite_super_not_allowed_falls_back_to_reviewer(self):
        # Super is NOT invitable (there is one super admin — the owner). An attempt
        # to invite 'super' falls back to the safe workhorse role.
        self._invite('sup2@example.com', 'super')
        a = PartnerAdmin.objects.get(email='sup2@example.com')
        self.assertEqual((a.role, a.invitations.get().role), ('member', 'reviewer'))
        self.assertFalse(a.is_super)

    def test_invite_defaults_to_reviewer(self):
        self._invite('def@example.com')  # no role sent
        self.assertEqual(PartnerAdmin.objects.get(email='def@example.com').invitations.get().role, 'reviewer')

    def test_invalid_role_falls_back_to_reviewer(self):
        self._invite('bad@example.com', 'wizard')
        self.assertEqual(PartnerAdmin.objects.get(email='bad@example.com').invitations.get().role, 'reviewer')

    def test_non_super_cannot_invite(self):
        PartnerAdmin.objects.create(
            supabase_user_id='rev-uid', role='reviewer', is_active=True,
            name='Rev', email='rev-actor@example.com',
        )
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("rev-uid")}')
        r = self._invite('x@example.com', 'reviewer')
        self.assertEqual(r.status_code, 403)

    def test_admin_list_returns_role(self):
        PartnerAdmin.objects.create(
            supabase_user_id='v-uid', role='admin', is_active=True,
            name='V', email='v@example.com',
        )
        r = self.client.get('/api/v1/admin/admins/')
        self.assertEqual(r.status_code, 200)
        roles = {a['email']: a['role'] for a in r.json()['admins']}
        self.assertEqual(roles['v@example.com'], 'admin')
        self.assertEqual(roles['super@halatuju.com'], 'super')

    def test_admin_list_reports_who_has_paused(self):
        """⚠ The Staff table and the Reviewers table show the same people.

        Until 2026-08-03 only `AdminReviewerListView` serialised `paused_at`, so a reviewer who had
        stepped back read "Paused" on one screen and "Active" on the other. The column existed and
        one of its two readers had simply never asked for it.
        """
        from django.utils import timezone
        PartnerAdmin.objects.create(
            supabase_user_id='p-uid', role='reviewer', is_active=True,
            name='Paused One', email='paused@example.com', paused_at=timezone.now(),
        )
        PartnerAdmin.objects.create(
            supabase_user_id='w-uid', role='reviewer', is_active=True,
            name='Working One', email='working@example.com',
        )
        rows = {a['email']: a for a in self.client.get('/api/v1/admin/admins/').json()['admins']}
        self.assertTrue(rows['paused@example.com']['paused'])
        self.assertIsNotNone(rows['paused@example.com']['paused_at'])
        # And the ordinary case stays ordinary — a flag that is always true says nothing.
        self.assertFalse(rows['working@example.com']['paused'])
        self.assertIsNone(rows['working@example.com']['paused_at'])

    @override_settings(SUPABASE_URL='https://x.supabase.co', SUPABASE_SERVICE_ROLE_KEY='k')
    def test_super_invites_org_admin_creates_tenant(self):
        # A super may install an organisation admin, creating its tenant org (add-tenant).
        payload = {'email': 'inspire@example.com', 'name': 'Inspire Lead', 'role': 'org_admin',
                   'new_org_name': 'Inspire', 'new_org_code': 'inspire'}
        with patch('apps.courses.views_admin.http_requests.post') as mp:
            mp.return_value = MagicMock(status_code=200, text='ok', json=lambda: {'id': 'oa-new-uid'})
            r = self.client.post('/api/v1/admin/invite/', payload, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()['role'], 'org_admin')
        a = PartnerAdmin.objects.get(email='inspire@example.com')
        self.assertEqual((a.role, a.invitations.get().role), ('member', 'org_admin'))
        org = PartnerOrganisation.objects.get(code='inspire')
        self.assertEqual(a.owning_organisation_id, org.id)
        self.assertTrue(org.module_scholarship)


@override_settings(
    ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
    SUPABASE_SERVICE_ROLE_KEY='svc-key', SUPABASE_URL='https://x.supabase.co',
)
class PartnerAccountCreationTest(TestCase):
    """2026-07-12: onboarding creates the Supabase account outright (temp password in OUR email)
    instead of sending a Supabase invite whose magic link expired in 24h and could never be
    re-sent — the failure that stranded a reviewer on 2026-07-10."""

    @classmethod
    def setUpTestData(cls):
        cls.superadmin = PartnerAdmin.objects.create(
            supabase_user_id='super-uid', role='super', is_active=True,
            name='Super', email='super@halatuju.com',
        )

    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("super-uid")}')
        mail.outbox = []

    def _invite(self, email='new@example.com', role='reviewer'):
        with patch('apps.courses.views_admin.http_requests.post') as mock_post:
            mock_post.return_value = MagicMock(
                status_code=200, text='ok', json=lambda: {'id': 'created-uid'})
            r = self.client.post(
                '/api/v1/admin/invite/', {'email': email, 'name': 'New Partner', 'role': role,
                                          'gift_scope': 'every'},   # TD-501: a reviewer names its gift
                format='json')
        return r, mock_post

    def test_creates_the_supabase_account_rather_than_inviting(self):
        r, mock_post = self._invite()
        self.assertEqual(r.status_code, 201)
        url = mock_post.call_args[0][0]
        self.assertTrue(url.endswith('/auth/v1/admin/users'), url)
        self.assertNotIn('/invite', url)

    def test_account_is_created_with_a_password_and_a_verified_email(self):
        # email_confirm is load-bearing: get_admin only links a PartnerAdmin row by email when the
        # server-side email_confirmed_at is set (audit SEC-02), so without it the partner would have no role.
        _, mock_post = self._invite()
        body = mock_post.call_args[1]['json']
        self.assertTrue(body['email_confirm'])
        self.assertTrue(body['password'])
        self.assertEqual(body['user_metadata']['name'], 'New Partner')
        # TD-322: the flag goes where only the server can write it, never in user_metadata.
        self.assertTrue(body['app_metadata']['must_change_password'])
        self.assertNotIn('must_change_password', body['user_metadata'])

    def test_supabase_uid_is_stored_on_the_row(self):
        self._invite()
        self.assertEqual(
            PartnerAdmin.objects.get(email='new@example.com').supabase_user_id, 'created-uid')

    def test_the_email_carries_the_password_the_login_link_and_the_7_day_ttl(self):
        _, mock_post = self._invite()
        sent_password = mock_post.call_args[1]['json']['password']
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, ['new@example.com'])
        self.assertIn(sent_password, msg.body)
        self.assertIn('/admin/login', msg.body)
        self.assertIn('reviewer', msg.body)
        # The temp password now expires after 7 days (owner 2026-07-14), but onboarding still never
        # dead-ends — Forgot-password (any time) or a Resend re-issues it — so the mail states the
        # 7-day window + the recovery, and carries none of the old copy.
        body = msg.body.lower()
        self.assertIn('7 days', body)
        self.assertNotIn('24 hour', body)
        self.assertIn('forgot password', body)          # the any-time self-serve recovery
        self.assertNotIn('does not expire', body)        # was contradicting the 7-day expiry
        # Don't offer Google sign-in in the temp-password mail — the recipient's (non-gmail) address
        # is not necessarily a Google account, so it would mislead (owner 2026-07-14).
        self.assertNotIn('sign in with google', body)

    def test_the_create_body_stamps_the_temp_password_clock(self):
        # temp_password_issued_at starts the 7-day TTL the login gate + expire cron enforce.
        _, mock_post = self._invite()
        meta = mock_post.call_args[1]['json']['app_metadata']
        self.assertTrue(meta['must_change_password'])
        self.assertIn('temp_password_issued_at', meta)
        self.assertTrue(meta['temp_password_issued_at'])

    def test_the_password_never_reaches_the_caller(self):
        # The email is the only carrier — it must not leak into the API response body.
        r, mock_post = self._invite()
        sent_password = mock_post.call_args[1]['json']['password']
        self.assertNotIn(sent_password, str(r.json()))
        self.assertTrue(r.json()['emailed'])

    def test_a_failed_send_is_reported_not_swallowed(self):
        # A silent failure would strand the invitee with a password they never received.
        with patch('apps.courses.views_admin.http_requests.post') as mock_post, \
                patch('apps.courses.views_staff.send_partner_welcome_email', return_value=False):
            mock_post.return_value = MagicMock(
                status_code=200, text='ok', json=lambda: {'id': 'created-uid'})
            r = self.client.post(
                '/api/v1/admin/invite/',
                {'email': 'quiet@example.com', 'name': 'Q', 'role': 'reviewer',
                 'gift_scope': 'every'}, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertFalse(r.json()['emailed'])
        self.assertIn('Resend', r.json()['message'])

    def test_temp_passwords_are_unique_and_unambiguous(self):
        from apps.courses.views_admin import generate_temp_password
        pws = {generate_temp_password() for _ in range(50)}
        self.assertEqual(len(pws), 50)
        for ch in '0O1lI':
            self.assertNotIn(ch, ''.join(pws))

    def test_gmail_invite_creates_no_password_account(self):
        # Option 1 (owner 2026-07-14): a Google address signs in with Google — create ONLY the
        # PartnerAdmin row (no Supabase account, no temp password); the email routes to Google.
        with patch('apps.courses.views_admin.http_requests.post') as mock_post:
            r = self.client.post(
                '/api/v1/admin/invite/',
                {'email': 'alice@gmail.com', 'name': 'Alice', 'role': 'reviewer',
                 'gift_scope': 'every'}, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.json()['google'])
        mock_post.assert_not_called()                     # no Supabase account was created
        a = PartnerAdmin.objects.get(email='alice@gmail.com')
        self.assertIsNone(a.supabase_user_id)             # links on first Google sign-in
        self.assertEqual((a.role, a.invitations.get().role), ('member', 'reviewer'))   # S6b: bare till sign-in
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body.lower()
        self.assertIn('sign in with google', body)
        self.assertNotIn('temporary password', body)      # no password issued to a Google user


@override_settings(
    ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
    SUPABASE_SERVICE_ROLE_KEY='svc-key', SUPABASE_URL='https://x.supabase.co',
)
class AdminResendTest(TestCase):
    """Resend exists because there was previously NO way to re-send an invite to anyone."""

    #: TD-440: a Resend reads the live login first — one nobody has used since we made it.
    UNTOUCHED = {'id': 'target-uid', 'last_sign_in_at': None, 'app_metadata': {}}

    @classmethod
    def setUpTestData(cls):
        cls.superadmin = PartnerAdmin.objects.create(
            supabase_user_id='super-uid', role='super', is_active=True,
            name='Super', email='super@halatuju.com',
        )
        cls.target = PartnerAdmin.objects.create(
            supabase_user_id='target-uid', role='reviewer', is_active=True,
            name='Goban', email='goban@example.com',
        )
        # Pre-existing account we did NOT create (no UID captured at invite time).
        cls.no_uid = PartnerAdmin.objects.create(
            role='reviewer', is_active=True, name='Prior', email='prior@example.com',
        )
        # TD-440: a login is OURS only when its newest invitation issued a password.
        from apps.scholarship import invitations
        invitations.create_or_refresh(
            audience='staff', email=cls.target.email, name=cls.target.name, role='reviewer',
            organisation=None, partner_admin=cls.target, credential_issued=True)
        # TD-440: a UID `get_admin` linked from the person's OWN login (Google, or one they already
        # had) — the invitation issued no password, and `admin/role/` has not stamped the sign-in.
        cls.linked = PartnerAdmin.objects.create(
            supabase_user_id='their-own-uid', role='reviewer', is_active=True,
            name='Linked', email='linked@example.com',
        )
        invitations.create_or_refresh(
            audience='staff', email=cls.linked.email, name=cls.linked.name, role='reviewer',
            organisation=None, partner_admin=cls.linked, credential_issued=False)

    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("super-uid")}')
        mail.outbox = []

    def test_resend_rotates_the_password_and_re_emails(self):
        with patch('apps.courses.views_admin.http_requests.put') as mock_put, patch('apps.courses.supabase_admin.read_auth_user', return_value=self.UNTOUCHED):
            mock_put.return_value = MagicMock(status_code=200, text='ok', json=lambda: {})
            r = self.client.post(f'/api/v1/admin/admins/{self.target.id}/resend/', {}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(mock_put.call_args[0][0].endswith('/auth/v1/admin/users/target-uid'))
        new_password = mock_put.call_args[1]['json']['password']
        sent = mock_put.call_args[1]['json']
        self.assertTrue(sent['app_metadata']['must_change_password'])          # TD-322
        self.assertTrue(sent['app_metadata']['temp_password_issued_at'])       # a fresh clock
        self.assertIsNone(sent['user_metadata']['must_change_password'])       # old copy nulled
        self.assertEqual(sent['user_metadata']['name'], 'Goban')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(new_password, mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, ['goban@example.com'])
        self.assertNotIn(new_password, str(r.json()))

    def test_resend_never_resets_a_password_we_did_not_issue(self):
        # No stored UID = the person signed up themselves (student/Google). Resetting their
        # password would lock them out of their own account.
        with patch('apps.courses.views_admin.http_requests.put') as mock_put:
            r = self.client.post(f'/api/v1/admin/admins/{self.no_uid.id}/resend/', {}, format='json')
        self.assertEqual(r.status_code, 200)
        mock_put.assert_not_called()
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn('temporary password', mail.outbox[0].body)

    def test_td440_resend_never_resets_a_login_the_person_brought(self):
        """TD-440 (2026-10-31): the UID was linked from their own login, not made by us — no reset."""
        with patch('apps.courses.views_admin.http_requests.put') as mock_put:
            r = self.client.post(f'/api/v1/admin/admins/{self.linked.id}/resend/', {}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        mock_put.assert_not_called()
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn('temporary password', mail.outbox[0].body)

    def test_td440_resend_is_refused_once_they_have_signed_in(self):
        from django.utils import timezone
        PartnerAdmin.objects.filter(pk=self.target.pk).update(first_seen_at=timezone.now())
        with patch('apps.courses.views_admin.http_requests.put') as mock_put:
            r = self.client.post(f'/api/v1/admin/admins/{self.target.id}/resend/', {}, format='json')
        self.assertEqual((r.status_code, r.json()['code']), (400, 'already_joined'))
        mock_put.assert_not_called()
        self.assertEqual(mail.outbox, [])

    def test_td440_resend_never_resets_a_password_the_person_chose(self):
        """TD-440 review: the rows can be wrong (a backfilled invitation guessed "issued", a
        `first_seen_at` never stamped) — the LIVE login says it was used with a password of its own."""
        used = {'id': 'target-uid', 'last_sign_in_at': '2026-10-01T00:00:00Z', 'app_metadata': {}}
        with patch('apps.courses.views_admin.http_requests.put') as mock_put,                 patch('apps.courses.supabase_admin.read_auth_user', return_value=used):
            r = self.client.post(f'/api/v1/admin/admins/{self.target.id}/resend/', {}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        mock_put.assert_not_called()
        self.assertNotIn('temporary password', mail.outbox[0].body)

    def test_td440_a_login_that_cannot_be_read_is_not_reset(self):
        from apps.courses import supabase_admin
        with patch('apps.courses.views_admin.http_requests.put') as mock_put,                 patch('apps.courses.supabase_admin.read_auth_user', return_value=supabase_admin.FAILED):
            r = self.client.post(f'/api/v1/admin/admins/{self.target.id}/resend/', {}, format='json')
        self.assertEqual(r.status_code, 502)
        mock_put.assert_not_called()
        self.assertEqual(mail.outbox, [])

    def test_resend_reports_a_rotation_failure(self):
        with patch('apps.courses.views_admin.http_requests.put') as mock_put, patch('apps.courses.supabase_admin.read_auth_user', return_value=self.UNTOUCHED):
            mock_put.return_value = MagicMock(status_code=500, text='boom', json=lambda: {})
            r = self.client.post(f'/api/v1/admin/admins/{self.target.id}/resend/', {}, format='json')
        self.assertEqual(r.status_code, 502)
        self.assertEqual(len(mail.outbox), 0)

    def test_resend_404_for_unknown_admin(self):
        r = self.client.post('/api/v1/admin/admins/99999/resend/', {}, format='json')
        self.assertEqual(r.status_code, 404)

    def test_non_super_cannot_resend(self):
        PartnerAdmin.objects.create(
            supabase_user_id='rev-uid', role='reviewer', is_active=True,
            name='Rev', email='rev-actor@example.com',
        )
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("rev-uid")}')
        r = self.client.post(f'/api/v1/admin/admins/{self.target.id}/resend/', {}, format='json')
        self.assertEqual(r.status_code, 403)


@override_settings(
    SUPABASE_SERVICE_ROLE_KEY='svc-key', SUPABASE_URL='https://x.supabase.co',
    PARTNER_TEMP_PASSWORD_TTL_DAYS=7,
)
class ExpireTempPasswordsTest(TestCase):
    """The daily job that makes the 7-day temp-password TTL a real boundary (owner 2026-07-14):
    it rotates an UNCHANGED temp password dead once it is past the TTL, and never touches a partner
    who has set their own password or who signs in with Google (no UID)."""

    _MOD = 'apps.courses.management.commands.expire_temp_passwords.http_requests'

    def _admin(self, uid, email):
        return PartnerAdmin.objects.create(
            supabase_user_id=uid, role='reviewer', is_active=True, name='X', email=email)

    def _run(self, metadata_by_uid, home='app_metadata'):
        # TD-322: app_metadata is the home; the dated user_metadata branch has its own test below.
        def fake_get(url, **kw):
            uid = url.rstrip('/').rsplit('/', 1)[-1]
            if uid not in metadata_by_uid:
                return MagicMock(status_code=404, text='nf', json=lambda: {})
            meta = metadata_by_uid[uid]
            return MagicMock(status_code=200, text='ok', json=lambda m=meta: {home: m})
        with patch(f'{self._MOD}.get', side_effect=fake_get) as g, \
                patch(f'{self._MOD}.put') as p:
            p.return_value = MagicMock(status_code=200, text='ok')
            call_command('expire_temp_passwords')
        return g, p

    def _ago(self, days):
        return (timezone.now() - datetime.timedelta(days=days)).isoformat()

    def test_rotates_a_stale_unchanged_temp_password(self):
        # The pre-release (user_metadata) path, pinned to a date inside its release so the test
        # does not change meaning on 2026-11-01 (review F2).
        from apps.courses import password_change_flag as pcf
        self._admin('u-stale', 'stale@example.com')
        with patch.object(pcf, '_today', return_value=datetime.date(2026, 10, 2)):
            _, put = self._run({'u-stale': {'must_change_password': True,
                                            'temp_password_issued_at': self._ago(8)}},
                               home='user_metadata')
        put.assert_called_once()
        body = put.call_args[1]['json']
        self.assertTrue(body['password'])                                  # rotated to a new secret
        self.assertTrue(body['user_metadata']['temp_password_expired'])    # marked expired
        self.assertIsNone(body['user_metadata']['temp_password_issued_at'])  # clock nulled (merge-safe)

    def test_skips_a_fresh_temp_password(self):
        self._admin('u-fresh', 'fresh@example.com')
        _, put = self._run({'u-fresh': {'must_change_password': True,
                                        'temp_password_issued_at': self._ago(1)}})
        put.assert_not_called()

    def test_skips_a_partner_who_set_their_own_password(self):
        self._admin('u-changed', 'changed@example.com')
        _, put = self._run({'u-changed': {'must_change_password': False,
                                          'temp_password_issued_at': self._ago(30)}})
        put.assert_not_called()

    # ── TD-322: the flag's server-side home ────────────────────────────────────────────────────
    def test_rotates_a_stale_temp_password_recorded_in_app_metadata(self):
        self._admin('u-app', 'app@example.com')
        _, put = self._run({'u-app': {'must_change_password': True,
                                      'temp_password_issued_at': self._ago(8)}}, home='app_metadata')
        put.assert_called_once()
        body = put.call_args[1]['json']
        self.assertTrue(body['app_metadata']['temp_password_expired'])   # answered in the same home
        self.assertIsNone(body['app_metadata']['temp_password_issued_at'])
        self.assertNotIn('user_metadata', body)

    def test_app_metadata_saying_changed_outranks_a_browser_written_flag(self):
        self._admin('u-both', 'both@example.com')
        with patch(f'{self._MOD}.get') as g, patch(f'{self._MOD}.put') as p:
            g.return_value = MagicMock(status_code=200, json=lambda: {
                'app_metadata': {'must_change_password': False},
                'user_metadata': {'must_change_password': True,
                                  'temp_password_issued_at': self._ago(30)}})
            call_command('expire_temp_passwords')
        p.assert_not_called()

    def test_the_user_metadata_rotation_fallback_ends_on_its_removal_date(self):
        # Review F2: a stolen session on a pre-release account could forge the flag plus an old
        # clock and have the cron rotate the owner's password. That branch is bounded by the same
        # removal date as the set-password fallback — after it, user_metadata rotates nothing.
        from apps.courses import password_change_flag as pcf
        self._admin('u-legacy', 'legacy@example.com')
        forged = {'u-legacy': {'must_change_password': True, 'temp_password_issued_at': self._ago(30)}}
        with patch.object(pcf, '_today', return_value=pcf.LEGACY_FALLBACK_UNTIL):
            _, put = self._run(dict(forged), home='user_metadata')
        put.assert_called_once()                                    # still inside the release
        after = pcf.LEGACY_FALLBACK_UNTIL + datetime.timedelta(days=1)
        with patch.object(pcf, '_today', return_value=after):
            _, put = self._run(dict(forged), home='user_metadata')
        put.assert_not_called()

    def test_never_fetches_or_rotates_a_google_row_with_no_uid(self):
        PartnerAdmin.objects.create(supabase_user_id=None, role='reviewer', is_active=True,
                                    name='G', email='g@gmail.com')
        get, put = self._run({})
        get.assert_not_called()
        put.assert_not_called()


@override_settings(
    ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
    SUPABASE_SERVICE_ROLE_KEY='svc-key', SUPABASE_URL='https://x.supabase.co',
)
class AdminSetPasswordTest(TestCase):
    """A temp-password partner sets their OWN password server-side — the client
    updateUser({password}) is blocked by the project's re-auth-on-change policy. Scoped to the
    caller's uid AND must_change_password so it is not a general re-auth bypass."""

    _MOD = 'apps.courses.views_admin.http_requests'

    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("partner-uid")}')
        # Review F3: only an admin may use this endpoint, so the caller holds a PartnerAdmin row.
        self.admin = PartnerAdmin.objects.create(
            supabase_user_id='partner-uid', email=self._EMAIL, name='Org Admin', role='org_admin',
            is_active=True)

    def _post(self, password, meta, get_status=200, app_meta=None):
        account = {'user_metadata': meta}
        if app_meta is not None:
            account['app_metadata'] = app_meta
        with patch(f'{self._MOD}.get') as g, patch(f'{self._MOD}.put') as p:
            g.return_value = MagicMock(status_code=get_status, json=lambda: account)
            p.return_value = MagicMock(status_code=200, text='ok')
            r = self.client.post('/api/v1/admin/set-password/', {'password': password}, format='json')
        return r, g, p

    _PENDING = {'must_change_password': True, 'temp_password_issued_at': 'x'}

    def test_sets_the_password_and_clears_the_temp_flags(self):
        r, _, p = self._post('a-strong-password', {'name': 'Rev'}, app_meta=dict(self._PENDING))
        self.assertEqual(r.status_code, 200)
        self.assertIn('/admin/users/partner-uid', p.call_args[0][0])   # the caller's OWN uid
        body = p.call_args[1]['json']
        self.assertEqual(body['password'], 'a-strong-password')
        self.assertIs(body['app_metadata']['must_change_password'], False)
        # Nulled (not omitted) — Supabase merges metadata, so omitting wouldn't clear it.
        self.assertIsNone(body['app_metadata']['temp_password_issued_at'])
        self.assertIsNone(body['user_metadata']['must_change_password'])  # legacy copy nulled
        self.assertEqual(body['user_metadata']['name'], 'Rev')         # name preserved

    # ── TD-322: the flag a browser can write is not a key ─────────────────────────────────────
    def _invite(self, days_ago, **kw):
        from apps.scholarship import invitations
        fields = dict(audience='staff', email=self._EMAIL, partner_admin=self.admin,
                      credential_issued=True, ttl_days=7,
                      now=timezone.now() - datetime.timedelta(days=days_ago))
        fields.update(kw)
        return invitations.create_or_refresh(**fields)

    _BROWSER_FLAG = {'name': 'Org Admin', 'must_change_password': True,
                     'temp_password_issued_at': timezone.now().isoformat()}

    def test_a_browser_written_flag_on_an_ordinary_session_is_refused(self):
        # The attack: an ordinary signed-in session rewrites its own user_metadata, needing no
        # password. No app_metadata flag and no pending invite → refused, nothing written.
        r, _, p = self._post('attacker-password', dict(self._BROWSER_FLAG))
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()['error'], 'not_pending_password_change')
        p.assert_not_called()

    def test_app_metadata_saying_done_outranks_the_browser_flag(self):
        # Once a server writer has touched the account, user_metadata is never consulted — even
        # with an invitation still inside its TTL.
        self._invite(days_ago=1)
        r, _, p = self._post('attacker-password', dict(self._BROWSER_FLAG),
                             app_meta={'must_change_password': False})
        self.assertEqual(r.status_code, 403)
        p.assert_not_called()

    def test_a_pending_pre_release_invite_is_honoured_through_the_fallback(self):
        self._invite(days_ago=6)                      # issued 6 days ago, 7-day TTL: still live
        r, _, p = self._post('a-strong-password', dict(self._BROWSER_FLAG))
        self.assertEqual(r.status_code, 200, r.content)
        body = p.call_args[1]['json']
        self.assertIs(body['app_metadata']['must_change_password'], False)  # moves to the new home
        self.assertIsNone(body['user_metadata']['must_change_password'])

    def test_the_fallback_expires_with_the_invitation_ttl(self):
        self._invite(days_ago=8)                      # issued 8 days ago, 7-day TTL: expired
        r, _, p = self._post('a-strong-password', dict(self._BROWSER_FLAG))
        self.assertEqual(r.status_code, 403)
        p.assert_not_called()

    def test_the_fallback_needs_an_issued_unrevoked_invitation(self):
        from apps.scholarship import invitations
        for label, kw in (('no password issued', {'credential_issued': False}),
                          ('revoked', {})):
            with self.subTest(label):
                inv = self._invite(days_ago=1, **kw)
                if label == 'revoked':
                    invitations.revoke(inv)
                r, _, p = self._post('a-strong-password', dict(self._BROWSER_FLAG))
                self.assertEqual(r.status_code, 403)
                p.assert_not_called()

    def test_the_fallback_has_a_removal_date_past_the_longest_ttl(self):
        from apps.courses import org_config, password_change_flag
        longest = org_config.SETTINGS['temp_password_ttl_days']['max']
        self.assertGreaterEqual(password_change_flag.LEGACY_FALLBACK_UNTIL,
                                datetime.date(2026, 10, 2) + datetime.timedelta(days=longest))

    def test_refuses_when_the_caller_is_not_pending_a_change(self):
        r, _, p = self._post('a-strong-password', {'must_change_password': False})
        self.assertEqual(r.status_code, 403)
        p.assert_not_called()

    def test_rejects_a_short_password_without_touching_supabase(self):
        with patch(f'{self._MOD}.get') as g, patch(f'{self._MOD}.put') as p:
            r = self.client.post('/api/v1/admin/set-password/', {'password': 'short'}, format='json')
        self.assertEqual(r.status_code, 400)
        g.assert_not_called()
        p.assert_not_called()

    def test_requires_authentication(self):
        r = APIClient().post('/api/v1/admin/set-password/', {'password': 'a-strong-password'}, format='json')
        self.assertIn(r.status_code, (401, 403))

    # ── TD-207: "Forgot password" for an admin who finished onboarding ────────────────────────
    _EMAIL = 'org.admin@example.test'

    def _recover(self, minutes_ago, *, token_email=None, account_email=None, method='recovery',
                 meta=None):
        """POST with a token whose `amr` records ``method`` ``minutes_ago`` minutes ago, against an
        account (the mocked admin-API read) that is past onboarding unless ``meta`` says so."""
        stamp = int((timezone.now() - datetime.timedelta(minutes=minutes_ago)).timestamp())
        token = jwt.encode(
            {'sub': 'partner-uid', 'aud': 'authenticated', 'role': 'authenticated',
             'email': token_email or self._EMAIL,
             'amr': [{'method': method, 'timestamp': stamp}]},
            TEST_JWT_SECRET, algorithm='HS256')
        account = {'email': account_email or self._EMAIL,
                   'user_metadata': meta if meta is not None else {'name': 'Org Admin',
                                                                   'must_change_password': False}}
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        with patch(f'{self._MOD}.get') as g, patch(f'{self._MOD}.put') as p:
            g.return_value = MagicMock(status_code=200, json=lambda: account)
            p.return_value = MagicMock(status_code=200, text='ok')
            r = client.post('/api/v1/admin/set-password/', {'password': 'a-new-password'},
                            format='json')
        return r, p

    def test_a_fresh_recovery_session_sets_the_password(self):
        r, p = self._recover(minutes_ago=2)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn('/admin/users/partner-uid', p.call_args[0][0])   # the caller's OWN uid
        self.assertEqual(p.call_args[1]['json']['password'], 'a-new-password')
        self.assertEqual(p.call_args[1]['json']['user_metadata']['name'], 'Org Admin')

    def test_a_recovery_older_than_the_window_is_refused(self):
        r, p = self._recover(minutes_ago=16)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()['error'], 'not_pending_password_change')
        p.assert_not_called()

    def test_a_plain_session_with_the_flag_clear_is_still_refused(self):
        for method in ('password', 'oauth', 'otp', 'magiclink'):
            with self.subTest(method=method):
                r, p = self._recover(minutes_ago=1, method=method)
                self.assertEqual(r.status_code, 403)
                p.assert_not_called()

    def test_a_recovery_token_for_another_address_is_refused(self):
        r, p = self._recover(minutes_ago=1, token_email='someone.else@example.test')
        self.assertEqual(r.status_code, 403)
        p.assert_not_called()

    def test_the_email_match_ignores_case_and_spaces(self):
        r, _ = self._recover(minutes_ago=1, token_email=' Org.Admin@Example.TEST ')
        self.assertEqual(r.status_code, 200, r.content)

    def test_a_plain_string_amr_cannot_prove_freshness(self):
        token = jwt.encode(
            {'sub': 'partner-uid', 'aud': 'authenticated', 'role': 'authenticated',
             'email': self._EMAIL, 'amr': ['recovery']}, TEST_JWT_SECRET, algorithm='HS256')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        r, _, p = self._post('a-strong-password', {'must_change_password': False})
        self.assertEqual(r.status_code, 403)
        p.assert_not_called()

    def test_a_non_admin_with_a_fresh_recovery_is_refused(self):
        # Review F3: a student or sponsor following their own reset link must never reach the
        # service-role password write. No PartnerAdmin row → 403, and Supabase is never touched.
        gone = PartnerAdmin.objects.get(supabase_user_id='partner-uid')
        staff_membership.erase_history(gone)   # S6a: the erase path takes the role rows first (PROTECT)
        gone.delete()
        r, p = self._recover(minutes_ago=1)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()['error'], 'not_an_admin')
        p.assert_not_called()

    def test_it_acts_on_the_real_subject_never_an_alias(self):
        # TD-254: `request.user_id` may be redirected to another profile; staff identity is the
        # JWT subject. With an alias pointing partner-uid elsewhere, the write still targets it.
        with patch('halatuju.middleware.supabase_auth.resolve_login_alias',
                   return_value='someone-elses-profile'):
            r, p = self._recover(minutes_ago=1)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn('/admin/users/partner-uid', p.call_args[0][0])

    def test_the_invite_flow_is_unchanged_without_any_recovery(self):
        # Flag set by the server, an ordinary session (no amr at all): onboarding still works.
        r, _, p = self._post('a-strong-password', {}, app_meta={'must_change_password': True})
        self.assertEqual(r.status_code, 200)
        self.assertIs(p.call_args[1]['json']['app_metadata']['must_change_password'], False)
