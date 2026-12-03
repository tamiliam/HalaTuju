"""TD-862: the courses app's log lines and responses hold exception CLASS names only.

Each failure below is forced with an exception whose text holds a marker word and a fake IC-like
number (date 030303, state 14). The log line and any response must carry the class name and
NOT the marker, NOT the number, no traceback (`exc_info` empty). Fake data throughout."""
from types import SimpleNamespace
from unittest import mock

from django.db import DatabaseError
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIRequestFactory

from apps.courses import staff_activity_hook, supabase_admin, views_admin
from apps.courses.models import PartnerAdmin, StudentProfile
from apps.courses.views import SendVerificationView
from apps.courses.views.quiz import _persist_quiz_signals
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin

FAKE_IC = '030303-14-5001'
MARKER = 'leakmarker'
SECRET = f'{MARKER} {FAKE_IC}'
SUPABASE = dict(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                SUPABASE_URL='https://x.supabase.co', SUPABASE_SERVICE_ROLE_KEY='svc-key')
HTTP = 'apps.courses.supabase_admin.http_requests'


class BoomError(Exception):
    pass


def _boom(*_a, **_k):
    raise BoomError(SECRET)


def _clean(test, cm, *, ident=None):
    """The captured lines name the class, hold no marker, no IC, no traceback."""
    text = '\n'.join(cm.output)
    test.assertIn('BoomError', text)
    test.assertNotIn(MARKER, text)
    test.assertNotIn(FAKE_IC, text)
    test.assertNotIn('030303', text)
    test.assertNotIn('Traceback', text)
    if ident is not None:
        test.assertIn(str(ident), text)
    for rec in cm.records:
        test.assertIsNone(rec.exc_info)


def _answer(status):
    return mock.MagicMock(status_code=status, text=SECRET, json=lambda: {})


class SupabaseAdminLogTest(SimpleTestCase):
    """Every `except` in `supabase_admin` logs the class, and no failed answer logs its body."""

    def _run(self, verb, call):
        with override_settings(**SUPABASE), mock.patch(f'{HTTP}.{verb}', _boom), \
                self.assertLogs('apps.courses.supabase_admin', level='WARNING') as cm:
            call()
        _clean(self, cm)

    def test_read_back(self):
        self._run('get', lambda: supabase_admin._read_back_user_id('https://x.supabase.co', 'k', 'a@example.test'))

    def test_read_auth_user(self):
        self._run('get', lambda: supabase_admin.read_auth_user('uid-1'))

    def test_issue_temp_password(self):
        self._run('put', lambda: supabase_admin.issue_temp_password('uid-1', 'ZZ Test', 'pw'))

    def test_kill_temp_password(self):
        account = {'app_metadata': {'temp_password_expires_at': '2999-01-01T00:00:00+00:00'}}
        with mock.patch('apps.courses.supabase_admin.read_auth_user', return_value=account), \
                mock.patch('apps.courses.supabase_admin.password_change_flag.rotation_state',
                           return_value=('app', {})):
            self._run('put', lambda: supabase_admin.kill_temp_password('uid-1'))

    def test_delete_auth_user(self):
        self._run('delete', lambda: supabase_admin.delete_auth_user('uid-1'))

    def test_verify_password_unreachable(self):
        self._run('post', lambda: supabase_admin.verify_password('a@example.test', 'pw'))

    def test_set_password(self):
        self._run('put', lambda: supabase_admin.set_password('uid-1', 'pw'))

    def test_sign_out_other_sessions(self):
        self._run('post', lambda: supabase_admin.sign_out_other_sessions('Bearer tok'))

    def _failed_answer(self, verb, call):
        with override_settings(**SUPABASE), mock.patch(f'{HTTP}.{verb}', return_value=_answer(500)), \
                self.assertLogs('apps.courses.supabase_admin', level='ERROR') as cm:
            call()
        text = '\n'.join(cm.output)
        self.assertIn('500', text)
        self.assertNotIn(MARKER, text)
        self.assertNotIn(FAKE_IC, text)

    def test_a_failed_create_logs_the_status_not_the_body(self):
        self._failed_answer('post', lambda: supabase_admin._create_supabase_user(
            'https://x.supabase.co', 'k', 'a@example.test', 'ZZ Test', 'pw'))

    def test_a_failed_rotation_logs_the_status_not_the_body(self):
        self._failed_answer('put', lambda: supabase_admin.issue_temp_password('uid-1', 'ZZ Test', 'pw'))

    def test_a_failed_delete_logs_the_status_not_the_body(self):
        self._failed_answer('delete', lambda: supabase_admin.delete_auth_user('uid-1'))


@override_settings(**SUPABASE)
class ViewsAdminTest(TestCase):
    def test_course_data_check_response_and_log_hold_the_class_only(self):
        sup = make_admin('super', super_admin=True)
        with mock.patch('django.core.management.call_command', _boom), \
                self.assertLogs('apps.courses.views_admin', level='WARNING') as cm:
            resp = authed_client(sup).post('/api/v1/admin/course-data/check/', {}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['error'], 'The check could not run (BoomError).')
        self.assertNotIn(MARKER, resp.content.decode())
        self.assertNotIn(FAKE_IC, resp.content.decode())
        _clean(self, cm)

    def test_auth_users_lookup_failure_logs_the_class_at_error(self):
        with mock.patch.object(views_admin, 'connection') as conn, \
                self.assertLogs('apps.courses.views_admin', level='ERROR') as cm:
            conn.cursor.side_effect = BoomError(SECRET)
            self.assertEqual(views_admin._fetch_auth_data(['u1']), {})
        self.assertEqual(cm.records[0].levelname, 'ERROR')
        _clean(self, cm)

    def test_mentor_link_failure_logs_the_class_and_admin_id_only(self):
        admin = make_admin('reviewer')
        staff = (None, None, SimpleNamespace(end_if_self=_boom))
        with mock.patch.object(views_admin, '_scholarship_staff_modules', return_value=staff), \
                self.assertLogs('apps.courses.views_admin', level='ERROR') as cm:
            views_admin._mentor_linked(SimpleNamespace(pk=admin.pk, mentor=None))
        _clean(self, cm, ident=admin.pk)

    def test_set_password_failed_logs_the_status_not_the_body(self):
        admin = make_admin('reviewer')
        with mock.patch('apps.courses.views_admin.http_requests.get', return_value=_answer(200)), \
                mock.patch('apps.courses.views_admin.password_change_flag.owes_password_change',
                           return_value=True), \
                mock.patch('apps.courses.views_admin.http_requests.put', return_value=_answer(500)), \
                self.assertLogs('apps.courses.views_admin', level='ERROR') as cm:
            resp = authed_client(admin).post('/api/v1/admin/set-password/', {'password': 'Fake-pass-0303'},
                                             format='json')
        self.assertEqual(resp.status_code, 502)
        self.assertIn('500', '\n'.join(cm.output))
        self.assertNotIn(MARKER, '\n'.join(cm.output))
        self.assertNotIn(FAKE_IC, '\n'.join(cm.output))


@override_settings(**SUPABASE)
class StaffDeleteLogTest(TestCase):
    def test_a_failed_delete_logs_the_id_and_class_and_answers_503(self):
        sup = make_admin('super', super_admin=True)
        target = make_admin('reviewer')
        # views_staff.py logs under the name 'apps.courses.views_admin'.
        with mock.patch('apps.courses.staff_archive.before_delete', side_effect=DatabaseError(SECRET)), \
                self.assertLogs('apps.courses.views_admin', level='ERROR') as cm:
            resp = authed_client(sup).delete(f'/api/v1/admin/admins/{target.pk}/')
        self.assertEqual((resp.status_code, resp.json()['code']), (503, 'delete_failed'))
        _clean_db = '\n'.join(cm.output)
        self.assertIn('DatabaseError', _clean_db)
        self.assertIn(str(target.pk), _clean_db)
        self.assertNotIn(MARKER, _clean_db)
        self.assertNotIn(FAKE_IC, _clean_db)
        self.assertNotIn('Traceback', _clean_db)
        self.assertIsNone(cm.records[0].exc_info)
        self.assertTrue(PartnerAdmin.objects.filter(pk=target.pk).exists())


class SmallSitesTest(TestCase):
    def test_staff_activity_hand_over(self):
        with mock.patch.object(staff_activity_hook, 'RECORDER', _boom), \
                self.assertLogs('apps.courses.staff_activity_hook', level='WARNING') as cm:
            self.assertIsNone(staff_activity_hook.record(None, 'a_verb'))
        _clean(self, cm)

    def test_quiz_signal_persist(self):
        request = SimpleNamespace(user_id='u-862', supabase_user={})
        with mock.patch.object(StudentProfile.objects, 'get', _boom), \
                self.assertLogs('apps.courses.views', level='WARNING') as cm:
            _persist_quiz_signals(request, {'field': ['x']})
        _clean(self, cm)

    def test_verification_email_failure(self):
        profile = StudentProfile.objects.create(supabase_user_id='send-v-862', nric=FAKE_IC)
        request = APIRequestFactory().post('/api/v1/profile/verify-email/send/',
                                           {'email': 'new@example.test'}, format='json')
        request.user_id = 'send-v-862'
        request.supabase_user = {'id': 'send-v-862', 'email': 'old@example.test'}
        with mock.patch('django.core.mail.send_mail', _boom), \
                self.assertLogs('apps.courses.views', level='WARNING') as cm:
            resp = SendVerificationView.as_view()(request)
        self.assertEqual(resp.status_code, 200)
        _clean(self, cm, ident=profile.pk)
