"""Regression: the five reviewer mails on the stored-template route put the TEXT in the text part
and the HTML in the HTML part. `_reviewer_render` once passed the two bodies to `_send_html` in the
wrong order, so the text part held markup and the HTML part held plain text.

The five kinds, all sent by `emails.reviewer_mail._reviewer_render`: reviewer_assigned, qc_returned,
qc_rejected, verdict_due_soon, verdict_overdue. Real sends go to the Django test outbox.
"""
from django.core import mail
from django.core.management import call_command
from django.test import TestCase

from apps.scholarship import emails

REVIEWER = 'zz-reviewer@example.test'
_TAGS = ('<html', '<table', '<p', '<div', '<br')


def _assigned():
    return emails.send_reviewer_assigned_email(
        REVIEWER, 'ZZ Test Reviewer', ref='SC-7', programme='ZZ Programme', review_by='01 Jan 2027')


def _returned():
    return emails.send_qc_returned_email(
        REVIEWER, 'ZZ Test Reviewer', ref='SC-7', applicant_name='ZZ Test Student',
        qc_comments='ZZ gap', case_id=7)


def _rejected():
    return emails.send_qc_rejected_email(
        REVIEWER, 'ZZ Test Reviewer', ref='SC-7', applicant_name='ZZ Test Student',
        qc_comments='ZZ reason')


def _due(overdue):
    return lambda: emails.send_reviewer_verdict_due_email(
        REVIEWER, reviewer_name='ZZ Test Reviewer', applicant_name='ZZ Test Student',
        ref='SC-7', due_by='01 Jan 2027', overdue=overdue)


#: kind -> (sender, one sentence that is in the mail)
KINDS = {
    'reviewer_assigned': (_assigned, 'A new applicant has been assigned to you for review.'),
    'qc_returned': (_returned, 'Quality control has returned one of your cases for revision.'),
    'qc_rejected': (_rejected, 'After quality control review, one of your cases has been rejected.'),
    'verdict_due_soon': (_due(False), 'Please open their record, complete your review'),
    'verdict_overdue': (_due(True), 'Please open their record, complete your review'),
}


class TestReviewerMailParts(TestCase):
    def setUp(self):
        call_command('seed_partner_email_templates', verbosity=0)

    def test_text_part_is_text_and_html_part_is_html_for_each_kind(self):
        for kind, (send, sentence) in KINDS.items():
            with self.subTest(kind=kind):
                mail.outbox.clear()
                send()
                self.assertEqual(len(mail.outbox), 1)
                msg = mail.outbox[0]
                for tag in _TAGS:
                    self.assertNotIn(tag, msg.body.lower())
                html_parts = [content for content, mimetype in msg.alternatives
                              if mimetype == 'text/html']
                self.assertEqual(len(html_parts), 1)
                self.assertEqual(len(msg.alternatives), 1)
                self.assertTrue(any(tag in html_parts[0].lower() for tag in _TAGS))
                self.assertIn(sentence, msg.body)
                self.assertIn(sentence, html_parts[0])
