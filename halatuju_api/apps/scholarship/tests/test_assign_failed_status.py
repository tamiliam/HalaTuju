"""Honest status for the assignment mail: a reviewer mail that fails to send is recorded 'failed',
never 'sent', and is NOT retried (no retry is built: `send_pending` only claims 'pending').

Real mail goes to the test outbox; the failing send is `_send_html` / `_send_plain` returning False,
which is what a Brevo error looks like to the caller (they log and return False).
"""
import logging
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import assign_notify
from apps.scholarship.models import AssignmentEvent
from apps.scholarship.services import assignment
from apps.scholarship.tests.factories import make_admin, make_application

STUDENT_MAIL = 'apps.scholarship.emails.send_student_assigned_reviewer_email'
HTML_SEND = 'apps.scholarship.emails.reviewer_mail._send_html'
PLAIN_SEND = 'apps.scholarship.emails.reviewer_mail._send_plain'


@override_settings(STUDENT_ASSIGNMENT_EMAIL_ENABLED=True)
class TestAFailedReviewerMailIsNotRecordedAsSent(TestCase):
    def setUp(self):
        self.app = make_application('profile_complete', notify_email='zz-student@example.test')
        org = self.app.owning_organisation
        self.super = make_admin(super_admin=True, email='zz-super@example.test')
        self.reviewer = make_admin('reviewer', owning_org=org, name='ZZ Reviewer',
                                   email='zz-reviewer@example.test', first_seen_at=timezone.now())
        assignment.assign_reviewer(self.app, reviewer=self.reviewer, by_admin=self.super)
        self.event = AssignmentEvent.objects.get(application=self.app)

    def _state(self):
        self.event.refresh_from_db()
        return self.event.notify_state

    def test_a_failed_templated_send_is_failed_and_not_retried(self):
        call_command('seed_partner_email_templates', verbosity=0)
        with patch(HTML_SEND, return_value=False) as send, patch(STUDENT_MAIL) as student:
            first = assign_notify.send_pending()
            second = assign_notify.send_pending()
        self.assertEqual((first['failed'], first['sent']), (1, 0))
        self.assertEqual(second, {k: 0 for k in second})
        self.assertEqual(self._state(), assign_notify.FAILED)
        send.assert_called_once()           # one attempt only: nothing picks it up again
        student.assert_called_once()        # the student's mail is untouched, and goes once

    def test_a_failed_built_in_send_is_failed_too(self):
        with patch(PLAIN_SEND, return_value=False), patch(STUDENT_MAIL):
            counts = assign_notify.send_pending()
        self.assertEqual((counts['failed'], counts['sent']), (1, 0))
        self.assertEqual(self._state(), assign_notify.FAILED)

    def test_the_cron_command_never_sends_a_failed_event_again(self):
        with patch(PLAIN_SEND, return_value=False), patch(STUDENT_MAIL):
            call_command('send_pending_assign_emails', verbosity=0)
        with patch(PLAIN_SEND) as again, patch(STUDENT_MAIL) as student_again:
            call_command('send_pending_assign_emails', verbosity=0)
        again.assert_not_called()
        student_again.assert_not_called()

    def test_a_good_send_is_still_sent(self):
        call_command('seed_partner_email_templates', verbosity=0)
        counts = assign_notify.send_pending()
        self.assertEqual((counts['sent'], counts['failed']), (1, 0))
        self.assertEqual(self._state(), '')
        self.assertEqual(len([m for m in mail.outbox if m.to == ['zz-reviewer@example.test']]), 1)

    def test_a_template_switched_off_is_not_a_failure(self):
        call_command('seed_partner_email_templates', verbosity=0)
        from apps.scholarship.models import PartnerEmailTemplate
        PartnerEmailTemplate.objects.filter(kind='reviewer_assigned').update(enabled=False)
        counts = assign_notify.send_pending()
        self.assertEqual((counts['sent'], counts['failed']), (1, 0))
        self.assertEqual(self._state(), '')

    def test_the_failure_log_holds_ids_only(self):
        with patch(PLAIN_SEND, return_value=False), patch(STUDENT_MAIL):
            with self.assertLogs('apps.scholarship.assign_notify', level=logging.WARNING) as logs:
                assign_notify.send_pending()
        text = '\n'.join(logs.output)
        self.assertIn(f'event={self.event.id}', text)
        self.assertIn(f'app={self.app.id}', text)
        self.assertNotIn('@', text)
        self.assertNotIn('ZZ Reviewer', text)

    def test_a_raising_send_logs_the_class_name_not_the_message(self):
        with patch('apps.scholarship.emails.send_reviewer_assigned_email',
                   side_effect=RuntimeError('zz-reviewer@example.test refused')), patch(STUDENT_MAIL):
            with self.assertLogs('apps.scholarship.assign_notify', level=logging.WARNING) as logs:
                assign_notify.send_pending()
        text = '\n'.join(logs.output)
        self.assertIn('RuntimeError', text)
        self.assertNotIn('@', text)
        self.assertNotIn('refused', text)
