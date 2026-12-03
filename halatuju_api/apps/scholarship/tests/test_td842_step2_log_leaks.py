"""TD-842 step 2: the failed-send log lines hold the mail kind, the application id and the
exception CLASS only: never the recipient address, a name, a phone, an NRIC or the raw exception
text (provider errors repeat the address). Fake data throughout."""
from datetime import timedelta
from io import StringIO
from types import SimpleNamespace
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from apps.scholarship import usage
from apps.scholarship.emails import sending, student_decisions
from apps.scholarship.emails.student_reminders import send_reminder_email
from apps.scholarship.income_engine.relationships import _MEMBER_ORDER
from apps.scholarship.services import send_application_reminders
from apps.scholarship.tests.factories import make_application, make_cohort, make_student

NAME = 'ZZ Test Person'
EMAIL = 'zz.person@example.test'
PHONE = '+60-000-000-0000'
IC = '000000-00-0000'
LOGGER = 'apps.scholarship.emails'


class BoomError(Exception):
    pass


def _boom(*_a, **_k):
    # a provider error that repeats the recipient, the name, the phone and the IC
    raise BoomError(f'rejected {EMAIL} for {NAME} {PHONE} {IC}')


class _Leak:
    def assertClean(self, cm):
        text = '\n'.join(cm.output)
        for secret in (NAME, 'ZZ', EMAIL, 'example.test', PHONE, IC):
            self.assertNotIn(secret, text)
        self.assertNotIn('Traceback', text)
        self.assertNotIn('rejected', text)
        self.assertIn('Failed to send', text)
        self.assertIn('BoomError', text)
        for rec in cm.records:
            self.assertIsNone(rec.exc_info)


class FailedSendLogTest(_Leak, SimpleTestCase):
    def _run(self, call):
        with usage.usage_context(application_id=4242), \
                mock.patch.object(sending.EmailMessage, 'send', _boom), \
                mock.patch.object(sending.EmailMultiAlternatives, 'send', _boom), \
                mock.patch.object(student_decisions.EmailMessage, 'send', _boom), \
                self.assertLogs(LOGGER, level='WARNING') as cm:
            self.assertFalse(call())
        self.assertClean(cm)
        self.assertIn('4242', '\n'.join(cm.output))

    def test_bilingual_interview_email(self):
        self._run(lambda: sending._send_bilingual(EMAIL, 'Hi', 'en body', 'bm body'))

    def test_html_email(self):
        self._run(lambda: sending._send_html(EMAIL, 'Hi', 'text', '<p>html</p>'))

    def test_reviewer_plain_email(self):
        self._run(lambda: sending._send_plain(EMAIL, 'Hi', 'body'))

    def test_student_reminder_email(self):
        self._run(lambda: send_reminder_email(EMAIL, NAME, 'B40', 1))


class ReminderSweepLogTest(_Leak, TestCase):
    def test_the_sweep_failure_log_names_the_application_not_the_student(self):
        cohort = make_cohort(code='td842', name='B40', year=2026)
        p = make_student(supabase_user_id='td842-s2', name=NAME, nric=IC)
        now = timezone.now()
        app = make_application('shortlisted', cohort=cohort, student=p, status='shortlisted',
                               notify_email=EMAIL, locale='en', reminder_stage=0,
                               reminder_anchor_at=now - timedelta(days=30))
        with mock.patch.object(student_decisions.EmailMessage, 'send', _boom), \
                self.assertLogs(LOGGER, level='WARNING') as cm:
            send_application_reminders(now=now)
        self.assertClean(cm)
        self.assertIn(str(app.id), '\n'.join(cm.output))


class UsageMeteringLogTest(SimpleTestCase):
    def test_metering_failure_logs_the_class_only(self):
        from apps.scholarship.models import UsageEvent
        err = BoomError(f'bad row for {EMAIL} {IC}')
        with mock.patch.object(UsageEvent.objects, 'create', side_effect=err), \
                self.assertLogs('apps.scholarship.usage', level='WARNING') as cm:
            usage.record_usage(usage.EMAIL, source='x', quantity=1)
        text = '\n'.join(cm.output)
        self.assertIn('BoomError', text)
        for secret in (EMAIL, IC, 'bad row'):
            self.assertNotIn(secret, text)


class IcReadMembersKeysTest(SimpleTestCase):
    def test_member_keys_are_roles_never_names(self):
        """TD-842 (E): ``ic_read_members`` (``near_miss``, ``name``, ``nric``, ``on_file``) lists
        household ROLES taken from ``_MEMBER_ORDER`` (str_route.py), never a person's name."""
        self.assertEqual(set(_MEMBER_ORDER), {'father', 'mother', 'guardian', 'brother', 'sister'})


class DryRunLinesTest(TestCase):
    """TD-842 (F): the dry-run lines of three mail commands name the application id only."""

    def _app(self, **kw):
        kw.setdefault('notify_email', EMAIL)
        kw.setdefault('profile_completed_at', timezone.now() - timedelta(hours=3))
        return make_application('profile_complete', locale='en', **kw)

    def _run(self, cmd):
        out = StringIO()
        call_command(cmd, '--dry-run', stdout=out)
        return out.getvalue()

    def _assert_clean(self, text, app):
        self.assertIn(f'app #{app.pk}', text)
        self.assertNotIn(EMAIL, text)
        self.assertNotIn('example.test', text)
        self.assertNotIn('(no email)', text)

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
    def test_send_due_query_emails(self):
        app = self._app()
        with mock.patch('apps.scholarship.management.commands.send_due_query_emails.sync_check2_queries',
                        return_value=[SimpleNamespace(kind='clarify')]):
            text = self._run('send_due_query_emails')
        self._assert_clean(text, app)
        self.assertIn('would be sent', text)

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
    def test_send_query_reminders(self):
        app = self._app()
        mod = 'apps.scholarship.management.commands.send_query_reminders'
        sla = {'active': True, 'lapsed': False, 'days_left': 1, 'open_count': 2}
        with mock.patch(f'{mod}.query_sla', return_value=sla), \
                mock.patch(f'{mod}.query_reminder_is_due', return_value=True), \
                mock.patch(f'{mod}.open_student_items', return_value=[1, 2]):
            text = self._run('send_query_reminders')
        self._assert_clean(text, app)
        self.assertIn('would remind', text)

    def _due_decision(self):
        cohort = make_cohort(code='td842f', name='B40', year=2026)
        return make_application(
            'submitted', cohort=cohort, verdict='rejected', notify_email=EMAIL,
            decision_due_at=timezone.now() - timedelta(hours=1))

    def test_send_pending_decision_emails(self):
        app = self._due_decision()
        text = self._run('send_pending_decision_emails')
        self._assert_clean(text, app)
        self.assertIn('would release', text)

    def test_a_failed_release_logs_the_class_not_the_message(self):
        app = self._due_decision()
        name = 'apps.scholarship.management.commands.send_pending_decision_emails'
        with mock.patch(f'{name}.release_decision', _boom), \
                self.assertLogs(name, level='ERROR') as cm:
            call_command('send_pending_decision_emails', stdout=StringIO())
        text = '\n'.join(cm.output)
        self.assertIn(str(app.pk), text)
        self.assertIn('BoomError', text)
        for secret in (EMAIL, NAME, PHONE, IC, 'rejected ', 'Traceback'):
            self.assertNotIn(secret, text)
