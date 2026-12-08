"""TD-842 step 1: backfill_admin_seen runs as a Cloud Run job; its log holds ids, counts and
exception class names only. Fake data throughout."""
import datetime
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.courses.models import PartnerAdmin

NAME = 'ZZ Test Person'
EMAIL = 'zz.person@example.test'
IC = '000000-00-0000'
MADE = datetime.datetime(2025, 12, 1, tzinfo=datetime.timezone.utc)   # before every stamp below


@override_settings(SUPABASE_URL='https://supabase.example.test', SUPABASE_SERVICE_ROLE_KEY='k')
class TestBackfillAdminSeenLog(TestCase):
    def setUp(self):
        self.admin = PartnerAdmin.objects.create(
            supabase_user_id='00000000-0000-0000-0000-000000000042', name=NAME, email=EMAIL,
            role='reviewer', is_active=True)
        PartnerAdmin.objects.filter(pk=self.admin.pk).update(created_at=MADE)   # S6b A-fix: before the stamp

    def _run(self):
        out, err = StringIO(), StringIO()
        call_command('backfill_admin_seen', stdout=out, stderr=err)
        return out.getvalue() + err.getvalue()

    def _assert_clean(self, text):
        for secret in (NAME, EMAIL, 'example.test', IC):
            self.assertNotIn(secret, text)
        self.assertIn(f'#{self.admin.id}', text)

    def test_exception_prints_only_the_class_name(self):
        with mock.patch('requests.get', side_effect=RuntimeError(f'boom {NAME} {IC} {EMAIL}')):
            text = self._run()
        self._assert_clean(text)
        self.assertIn('RuntimeError', text)
        self.assertNotIn('boom', text)

    def test_http_failure_prints_the_id(self):
        with mock.patch('requests.get', return_value=mock.Mock(status_code=500)):
            text = self._run()
        self._assert_clean(text)
        self.assertIn('HTTP 500', text)

    def test_seeded_row_prints_the_id(self):
        resp = mock.Mock(status_code=200)
        resp.json.return_value = {'last_sign_in_at': '2026-01-02T03:04:05+00:00'}
        with mock.patch('requests.get', return_value=resp):
            text = self._run()
        self._assert_clean(text)
        self.assertIn('2026-01-02', text)


@override_settings(SUPABASE_URL='https://supabase.example.test', SUPABASE_SERVICE_ROLE_KEY='k')
class TestBackfillAdminSeenS6bA6(TestCase):
    """S6b fix A6: active rows only (revoked listed apart); the report names the invitation id and the role
    each row would join (ids and roles only); `seeded` counts only a True arrival."""

    def setUp(self):
        from apps.scholarship.models import Invitation
        self.bare = PartnerAdmin.objects.create(supabase_user_id='uid-a6-bare', name=NAME, email=EMAIL,
                                                role='member', permissions=[], is_active=True)
        self.inv = Invitation.objects.create(audience='staff', email=EMAIL, role='admin', partner_admin=self.bare)
        PartnerAdmin.objects.filter(pk=self.bare.pk).update(created_at=MADE)    # S6b A-fix: before the stamp
        Invitation.objects.filter(pk=self.inv.pk).update(created_at=MADE)
        self.revoked = PartnerAdmin.objects.create(supabase_user_id='uid-a6-rev', name='ZZ Other',
                                                   email='zz.other@example.test', role='member', is_active=False)

    def _run(self, *args):
        resp = mock.Mock(status_code=200)
        resp.json.return_value = {'last_sign_in_at': '2026-01-02T03:04:05+00:00'}
        out = StringIO()
        with mock.patch('requests.get', return_value=resp) as got:
            call_command('backfill_admin_seen', *args, stdout=out)
        return out.getvalue(), got

    def test_the_report_names_the_invitation_and_role_and_lists_revoked_apart(self):
        text, got = self._run()
        self.assertIn(f'#{self.bare.id}: 2026-01-02T03:04:05+00:00 · invitation {self.inv.id} · joins admin', text)
        self.assertIn(f'revoked, never stamped (Restore first): #{self.revoked.id}', text)
        self.assertEqual(got.call_count, 1)                        # the revoked row is never read
        for secret in (NAME, EMAIL, 'example.test', 'ZZ Other'):
            self.assertNotIn(secret, text)

    def test_seeded_counts_only_a_true_arrival(self):
        with mock.patch('apps.courses.staff_activity_hook.arrive', return_value=False):
            text, _ = self._run('--apply')
        self.assertIn('seeded 0 ', text)
        text, _ = self._run('--apply')
        self.assertIn('seeded 1 ', text)
        self.revoked.refresh_from_db()
        self.assertIsNone(self.revoked.first_seen_at)
