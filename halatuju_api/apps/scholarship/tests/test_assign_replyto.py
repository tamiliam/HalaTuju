"""Owner, 29 Nov 2026: a reply to the "New applicant assigned to you" email goes to the admin who
assigned the case, and ONLY to them (no help desk address in Reply-To, no copy to one).

The one send path is the assign-emails queue (`assign_notify`): `assign_reviewer` (the only caller is
the assign endpoint) writes an `AssignmentEvent` whose `by_email` snapshots the acting admin, and the
cron / `send_pending_assign_emails` sends from it. Real mail goes to the Django test outbox: no send.
"""
from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.scholarship import assign_notify
from apps.scholarship.emails.shared import _P
from apps.scholarship.models import AssignmentEvent
from apps.scholarship.pool import pool_ref
from apps.scholarship.services import assignment
from apps.scholarship.tests.factories import make_admin, make_application

REVIEWER_ADDRESS = 'zz-reviewer@example.test'
ASSIGNER_ADDRESS = 'zz-assigner@example.test'
SUBJECT = 'New applicant assigned to you'


class _Base(TestCase):
    def setUp(self):
        self.app = make_application('profile_complete', notify_email='zz-student@example.test')
        org = self.app.owning_organisation
        self.org_admin = make_admin('org_admin', owning_org=org, name='ZZ Assigner',
                                    email=ASSIGNER_ADDRESS, first_seen_at=timezone.now())
        self.super = make_admin(super_admin=True, name='ZZ Super', email='zz-super@example.test')
        self.reviewer = make_admin('reviewer', owning_org=org, name='ZZ Reviewer',
                                   email=REVIEWER_ADDRESS, first_seen_at=timezone.now())

    def assign(self, by_admin):
        assignment.assign_reviewer(self.app, reviewer=self.reviewer, by_admin=by_admin)

    def reviewer_mail(self):
        found = [m for m in mail.outbox if m.to == [REVIEWER_ADDRESS] and SUBJECT in m.subject]
        self.assertEqual(len(found), 1)
        return found[0]

    def assert_only_the_assigner(self, address):
        msg = self.reviewer_mail()
        self.assertEqual(list(msg.reply_to), [address])
        self.assertEqual(list(msg.cc), [])
        self.assertEqual(list(msg.bcc), [])
        for desk in (_P.interview_reply_to, _P.email_support):
            self.assertNotIn(desk, list(msg.reply_to) + list(msg.cc) + list(msg.bcc))
        self.assertEqual(msg.to, [REVIEWER_ADDRESS])     # who RECEIVES it is unchanged

    def assert_unchanged_alias(self):
        msg = self.reviewer_mail()
        self.assertEqual(list(msg.reply_to), [_P.interview_reply_to])
        self.assertEqual((list(msg.cc), list(msg.bcc)), ([], []))


class TestReplyGoesToTheAssigner(_Base):
    def test_built_in_body_org_admin_assigns(self):
        self.assign(self.org_admin)
        assign_notify.send_pending()
        self.assert_only_the_assigner(ASSIGNER_ADDRESS)

    def test_stored_template_org_admin_assigns(self):
        call_command('seed_partner_email_templates', verbosity=0)
        self.assign(self.org_admin)
        assign_notify.send_pending()
        self.assert_only_the_assigner(ASSIGNER_ADDRESS)

    def test_a_super_assigner_is_used_all_the_same(self):
        self.assign(self.super)
        assign_notify.send_pending()
        self.assert_only_the_assigner('zz-super@example.test')

    def test_the_management_command_path(self):
        self.assign(self.org_admin)
        call_command('send_pending_assign_emails', verbosity=0)
        self.assert_only_the_assigner(ASSIGNER_ADDRESS)

    def test_a_reassignment_names_the_admin_of_that_reassignment(self):
        other = make_admin('reviewer', owning_org=self.app.owning_organisation,
                           email='zz-other@example.test', first_seen_at=timezone.now())
        assignment.assign_reviewer(self.app, reviewer=other, by_admin=self.super)
        assign_notify.send_pending()
        mail.outbox.clear()
        self.assign(self.org_admin)       # re-assign to the reviewer, by the org admin
        assign_notify.send_pending()
        self.assert_only_the_assigner(ASSIGNER_ADDRESS)

    def test_an_inactive_assigner_at_send_time_is_still_named(self):
        # The address is the event's own snapshot, taken at the assign: a queue send hours later
        # still names who acted.
        self.assign(self.org_admin)
        self.org_admin.is_active = False
        self.org_admin.save(update_fields=['is_active'])
        assign_notify.send_pending()
        self.assert_only_the_assigner(ASSIGNER_ADDRESS)

    def test_the_recipient_and_subject_are_unchanged(self):
        self.assign(self.org_admin)
        assign_notify.send_pending()
        msg = self.reviewer_mail()
        self.assertEqual(msg.to, [REVIEWER_ADDRESS])
        self.assertEqual(msg.subject, f'{SUBJECT} — {pool_ref(self.app.id)}')


class TestNoActingAdminKeepsTodaysBehaviour(_Base):
    def _queue(self, by_email):
        AssignmentEvent.objects.create(
            application=self.app, to_admin=self.reviewer, by_email=by_email, notify_state='pending')
        self.app.assigned_to = self.reviewer
        self.app.assigned_at = timezone.now()
        self.app.save(update_fields=['assigned_to', 'assigned_at'])

    def test_an_event_with_no_acting_admin_keeps_the_interview_alias(self):
        self._queue('')
        assign_notify.send_pending()
        self.assert_unchanged_alias()

    def test_an_assigner_with_no_email_keeps_the_interview_alias(self):
        self._queue('   ')
        assign_notify.send_pending()
        self.assert_unchanged_alias()

    def test_an_assigner_who_is_the_reviewer_keeps_the_interview_alias(self):
        self._queue(REVIEWER_ADDRESS.upper())
        assign_notify.send_pending()
        self.assert_unchanged_alias()


class TestABadAssignerAddressNeverCostsTheReviewerTheirMail(_Base):
    """Review round 1: a malformed, multiple or display-name snapshot falls back to the alias, and
    the reviewer still gets exactly one mail."""

    def _send_with(self, by_email):
        AssignmentEvent.objects.create(
            application=self.app, to_admin=self.reviewer, by_email=by_email, notify_state='pending')
        self.app.assigned_to = self.reviewer
        self.app.assigned_at = timezone.now()
        self.app.save(update_fields=['assigned_to', 'assigned_at'])
        assign_notify.send_pending()

    def test_each_bad_value_falls_back_to_the_alias_with_one_mail(self):
        for bad in ('not-an-address@', 'zz@@example.test', 'a@example.test, b@example.test',
                    'a@example.test; b@example.test', 'a@example.test\nb@example.test',
                    'Some Name <a@example.test>', 'a b@example.test'):
            with self.subTest(bad=bad):
                AssignmentEvent.objects.all().delete()
                mail.outbox.clear()
                self._send_with(bad)
                self.assert_unchanged_alias()

    def test_a_valid_address_with_capitals_and_outer_spaces_is_still_used(self):
        self._send_with('  ZZ-Assigner@Example.test  ')
        self.assertEqual(list(self.reviewer_mail().reply_to), ['ZZ-Assigner@Example.test'])

    def test_a_bad_address_writes_nothing_to_the_log(self):
        with self.assertNoLogs('apps.scholarship.assign_notify', level='DEBUG'):
            self._send_with('a@example.test, b@example.test')
