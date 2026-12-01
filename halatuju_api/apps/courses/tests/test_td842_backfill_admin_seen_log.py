"""TD-842 step 1: backfill_admin_seen runs as a Cloud Run job; its log holds ids, counts and
exception class names only. Fake data throughout."""
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.courses.models import PartnerAdmin

NAME = 'ZZ Test Person'
EMAIL = 'zz.person@example.test'
IC = '000000-00-0000'


@override_settings(SUPABASE_URL='https://supabase.example.test', SUPABASE_SERVICE_ROLE_KEY='k')
class TestBackfillAdminSeenLog(TestCase):
    def setUp(self):
        self.admin = PartnerAdmin.objects.create(
            supabase_user_id='00000000-0000-0000-0000-000000000042', name=NAME, email=EMAIL,
            role='reviewer', is_active=True)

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
