"""TD-860: nothing an invitation logs or stores repeats the invitee's address.

(a) the three staff-invitation log lines in `courses/views_admin.py` hold the admin's id and the
exception CLASS only: no address, no traceback. (b) a failed invitation send returns, and so stores
as `last_send_error`, a fixed phrase and the exception class: never the provider's raw text.
Fake data throughout."""
from unittest import mock

from django.test import TestCase, override_settings

from apps.courses import views_admin
from apps.scholarship import invitations
from apps.scholarship.emails import invitation_mail, shared
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin

EMAIL = 'fake.person@example.test'
LOGGER = 'apps.courses.views_admin'


class BoomError(Exception):
    pass


def _boom(*_a, **_k):
    raise BoomError(f'rejected {EMAIL} as a recipient')


def _assert_clean_log(test, cm, *, pk):
    text = '\n'.join(cm.output)
    test.assertNotIn(EMAIL, text)
    test.assertNotIn('example.test', text)
    test.assertNotIn('rejected', text)
    test.assertNotIn('Traceback', text)
    test.assertIn('BoomError', text)
    if pk is not None:
        test.assertIn(f'admin {pk}', text)
    for rec in cm.records:
        test.assertIsNone(rec.exc_info)


class StaffInvitationLogTest(TestCase):
    def test_record_invitation_failure_logs_the_id_and_class(self):
        admin = make_admin('reviewer', email=EMAIL, first_seen_at=None)
        with mock.patch('apps.scholarship.invitations.create_or_refresh', _boom), \
                self.assertLogs(LOGGER, level='WARNING') as cm:
            with self.assertRaises(BoomError):   # S6b-2c: transactional, no longer swallowed
                views_admin._record_invitation(
                    admin, 'reviewer', None, invited_by=None, credential_issued=False)
        _assert_clean_log(self, cm, pk=admin.pk)
        self.assertIn('Could not record the invitation', '\n'.join(cm.output))

    def test_loading_invitations_failure_logs_the_class_only(self):
        admin = make_admin('reviewer', email=EMAIL, first_seen_at=None)
        with mock.patch('apps.scholarship.models.Invitation.objects') as objs, \
                self.assertLogs(LOGGER, level='WARNING') as cm:
            objs.filter.side_effect = _boom
            out = views_admin._invitations_for([admin])
        self.assertEqual(out, {})
        _assert_clean_log(self, cm, pk=None)
        self.assertIn('Could not load invitations for the staff list', '\n'.join(cm.output))

    @override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
    def test_closing_the_invitation_failure_logs_the_id_and_class(self):
        admin = make_admin('reviewer', email=EMAIL, first_seen_at=None)
        self.assertIsNone(admin.first_seen_at)
        with mock.patch('apps.scholarship.invitations.accept_for_admin', _boom), \
                self.assertLogs(LOGGER, level='WARNING') as cm:
            resp = authed_client(admin).get('/api/v1/admin/role/')
        self.assertEqual(resp.status_code, 503)   # S6b: the first sign-in is refused whole, retryable
        _assert_clean_log(self, cm, pk=admin.pk)
        self.assertIn('First sign-in refused', '\n'.join(cm.output))


class SendErrorTextTest(TestCase):
    def _assert_phrase(self, text):
        self.assertEqual(text, 'Mail could not be sent (BoomError)')
        self.assertNotIn(EMAIL, text)
        self.assertNotIn('rejected', text)

    def _stored(self, audience, result):
        inv = invitations.create_or_refresh(audience=audience, email=EMAIL, name='ZZ Test')
        ok, error = result
        invitations.record_send(inv, ok, error)
        inv.refresh_from_db()
        self.assertFalse(inv.last_send_ok)
        self._assert_phrase(inv.last_send_error)

    def _fail(self, call):
        with mock.patch('django.core.mail.EmailMessage.send', _boom), \
                self.assertLogs('apps.scholarship.emails', level='WARNING'):
            return call()

    def test_helper_returns_phrase_and_class_only(self):
        self._assert_phrase(shared._send_error_text(BoomError(EMAIL)))

    def test_sponsor_invitation(self):
        result = self._fail(lambda: invitation_mail.send_sponsor_invitation_email(
            EMAIL, org_name='ZZ Org', ref='invitation 1'))
        self.assertFalse(result[0])
        self._assert_phrase(result[1])
        self._stored('sponsor', result)

    def test_source_invitation(self):
        result = self._fail(lambda: invitation_mail.send_source_invitation_email(
            EMAIL, name='ZZ Test', source_name='ZZ Source', ref='invitation 2'))
        self.assertFalse(result[0])
        self._assert_phrase(result[1])
        self._stored('source_partner', result)

    def test_mentor_invitation(self):
        result = self._fail(lambda: invitation_mail.send_mentor_invitation_email(
            EMAIL, name='ZZ Test', org_name='ZZ Org', ref='invitation 3'))
        self.assertFalse(result[0])
        self._assert_phrase(result[1])
        self._stored('mentor', result)
