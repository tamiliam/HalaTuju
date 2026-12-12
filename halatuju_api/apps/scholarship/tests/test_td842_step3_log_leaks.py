"""TD-842 step 3: the failed-send lines of the invitation, organisation-request, referral, partner,
student-query, payment, invoice, alert and withdrawal mails, and the decline release, hold the mail
kind, a record id (or a short ref) and the exception CLASS only: never an address, a name, a phone,
an NRIC, the raw exception text or a traceback. Fake data throughout."""
import logging
from datetime import date
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings

from apps.scholarship import usage
from apps.scholarship.emails import (
    invitation_mail, invoice_mail, ops_alerts, org_request_mail, payment_mail, referral_mail,
    reviewer_mail, shared, spend_alerts, staff_note_mail, student_notices, student_queries,
    withdrawal_mail)
from apps.scholarship.services import decline
from apps.scholarship.tests.factories import make_application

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


def _assert_clean(test, cm, *, expect, kind=None, sent=True):
    text = '\n'.join(cm.output)
    for secret in (NAME, 'ZZ', EMAIL, 'example.test', PHONE, IC, 'rejected'):
        test.assertNotIn(secret, text)
    test.assertNotIn('Traceback', text)
    if sent:
        test.assertIn('Failed to send', text)
    test.assertIn('BoomError', text)
    test.assertIn(expect, text)
    if kind:
        test.assertIn(kind, text)
    for rec in cm.records:
        test.assertIsNone(rec.exc_info)


class _Base:
    def _fails(self, call, *, expect, kind=None, logger=LOGGER, level='WARNING', returns=False):
        with mock.patch('django.core.mail.EmailMessage.send', _boom), \
                self.assertLogs(logger, level=level) as cm:
            self.assertEqual(call(), returns)
        _assert_clean(self, cm, expect=expect, kind=kind)


@override_settings(ADMIN_NOTIFY_EMAIL=EMAIL, VIRCLE_PAYMENTS_EMAIL=EMAIL)
class HelperTest(SimpleTestCase):
    def _log(self, **kw):
        with self.assertLogs(LOGGER, level='WARNING') as cm:
            shared._log_send_failure('thing', BoomError(EMAIL), **kw)
        return cm

    def test_an_explicit_app_id_wins_over_the_usage_context(self):
        with usage.usage_context(application_id=1):
            cm = self._log(app_id=77, ref='invitation 5')
        self.assertIn('(application 77)', cm.output[0])
        self.assertNotIn(EMAIL, cm.output[0])

    def test_a_ref_is_used_when_there_is_no_app_id(self):
        with usage.usage_context(application_id=1):
            cm = self._log(ref='invitation 12')
        self.assertIn('(invitation 12): BoomError', cm.output[0])

    def test_the_usage_context_then_a_dash(self):
        with usage.usage_context(application_id=4242):
            self.assertIn('(application 4242)', self._log().output[0])
        self.assertIn('(application -)', self._log().output[0])
        self.assertTrue(self._log().output[0].split(':', 2)[-1].lstrip().startswith('Failed to send'))


class InvitationLogTest(_Base, TestCase):
    def test_sponsor_invitation(self):
        self._fails(lambda: invitation_mail.send_sponsor_invitation_email(
            EMAIL, org_name='ZZ Org', ref='invitation 12')[0], expect='invitation 12',
            kind='sponsor invitation')

    def test_source_invitation(self):
        self._fails(lambda: invitation_mail.send_source_invitation_email(
            EMAIL, name=NAME, source_name='ZZ Source', ref='invitation 13')[0],
            expect='invitation 13', kind='source invitation')

    def test_mentor_invitation(self):
        self._fails(lambda: invitation_mail.send_mentor_invitation_email(
            EMAIL, name=NAME, org_name='ZZ Org', ref='invitation 14')[0],
            expect='invitation 14', kind='mentor invitation')

    def test_partner_welcome(self):
        self._fails(lambda: reviewer_mail.send_partner_welcome_email(
            EMAIL, NAME, 'reviewer', temp_password='x', ref='invitation 15'),
            expect='invitation 15', kind='partner welcome email')

    def test_the_senders_still_run_without_a_ref(self):
        self._fails(lambda: reviewer_mail.send_partner_welcome_email(EMAIL, NAME, 'reviewer'),
                    expect='application -')


@override_settings(ADMIN_NOTIFY_EMAIL=EMAIL)
class OrgRequestLogTest(_Base, TestCase):
    def _req(self):
        org = SimpleNamespace(name='ZZ Org')
        return SimpleNamespace(
            pk=77, title='ZZ title', description='ZZ text', organisation=org,
            submitted_by=SimpleNamespace(name=NAME, email=EMAIL),
            get_kind_display=lambda: 'Request',
            quote_note='ZZ note', quote_hours=8.5)

    def test_submitted(self):
        self._fails(lambda: org_request_mail.send_org_request_submitted_email(self._req()),
                    expect='org request 77', kind='org-request submitted email')

    def test_sponsor_interest(self):
        self._fails(lambda: org_request_mail.send_sponsor_interest_admin_email(
            NAME, EMAIL, 'ZZ Org', 'hello', ref='sponsor 9'), expect='sponsor 9')

    def test_questions(self):
        self._fails(lambda: org_request_mail.send_org_request_questions_email(
            self._req(), ['ZZ question?']), expect='org request 77',
            kind='org-request questions email')

    def test_answered(self):
        self._fails(lambda: org_request_mail.send_org_request_answered_email(self._req()),
                    expect='org request 77', kind='org-request answered email')

    def test_quote(self):
        self._fails(lambda: org_request_mail.send_org_request_quote_email(self._req()),
                    expect='org request 77', kind='org-request quote email')

    def test_accepted(self):
        self._fails(lambda: org_request_mail.send_org_request_accepted_email(self._req()),
                    expect='org request 77', kind='org-request accepted email')


class StudentMailLogTest(_Base, TestCase):
    def test_request_info_reads_the_usage_context(self):
        app_id = make_application().pk
        with usage.usage_context(application_id=app_id):
            self._fails(lambda: student_queries.send_request_info_email(
                EMAIL, NAME, 'B40', 'note'), expect=str(app_id), kind='request-info email')

    def test_query_raised(self):
        app_id = make_application().pk
        with usage.usage_context(application_id=app_id):
            self._fails(lambda: student_queries.send_query_raised_email(
                EMAIL, NAME, 'B40', 1, titles=['one']), expect=str(app_id),
                kind='query-raised email')

    def test_query_reminder(self):
        app_id = make_application().pk
        with usage.usage_context(application_id=app_id):
            self._fails(lambda: student_queries.send_query_reminder_email(
                EMAIL, NAME, 'B40', 1, 3, titles=['one']), expect=str(app_id),
                kind='query-reminder email')

    def test_contact_submission(self):
        self._fails(lambda: student_notices.send_contact_submission_admin_email(
            to_email=EMAIL, name=NAME, contact=EMAIL, category='x', message='m',
            created_at='now', ref='contact submission 5'), expect='contact submission 5')

    def test_referral_invite(self):
        self._fails(lambda: referral_mail.send_sponsor_referral_invite(
            EMAIL, NAME, 'note', 'CODE', ref='referral 8'), expect='referral 8')

    def test_staff_note_passes_the_application_id_to_the_primitive(self):
        self._fails(lambda: staff_note_mail.send_staff_note_email(
            EMAIL, from_side='officer', application_id=555), expect='application 555')

    def test_withdrawal_names_the_application(self):
        row = SimpleNamespace(pk=3, application_id=909)
        self._fails(lambda: withdrawal_mail._send(EMAIL, 's', 'b', row), expect='application 909',
                    kind='award-withdrawal mail')


@override_settings(ADMIN_NOTIFY_EMAIL=EMAIL, VIRCLE_PAYMENTS_EMAIL=EMAIL)
class AlertAndMoneyLogTest(_Base, TestCase):
    def _run(self):
        return SimpleNamespace(
            id=5, pk=5, reference='RUN-X', period_month=date(2026, 7, 1),
            payment_date=date(2026, 7, 20), admin_signed_name=NAME, org_admin_signed_name=NAME,
            organisation_id=None, items=SimpleNamespace(all=lambda: []))

    def _invoice(self):
        inv = SimpleNamespace(
            pk=31, number='INV-X', issuer_snapshot={}, bill_to_snapshot={},
            organisation=SimpleNamespace(name='ZZ Org'), period_month='2026-07',
            total_myr=10, due_on=date(2026, 8, 1), balance=lambda: 0)
        return inv

    def test_approval_notification(self):
        person = SimpleNamespace(email=EMAIL, name=NAME)
        with mock.patch('apps.scholarship.payments.eligible_approvers', return_value=[person]):
            self._fails(lambda: payment_mail.send_payment_countersign_email(self._run()),
                        expect='payment run 5', kind='approval notification', returns=False)

    def test_finance_check_notification(self):
        person = SimpleNamespace(email=EMAIL, name=NAME)
        with mock.patch('apps.scholarship.payments.eligible_checkers', return_value=[person]):
            self._fails(lambda: payment_mail.send_payment_finance_check_email(self._run()),
                        expect='payment run 5', kind='finance-check notification')

    def test_vircle_payment_email(self):
        with mock.patch('apps.scholarship.sheets.payment_csv_text', return_value='csv'), \
                mock.patch.object(payment_mail, '_instruction_cc', return_value=[]):
            self._fails(lambda: payment_mail.send_payment_run_email(self._run()),
                        expect='payment run 5', kind='Vircle payment email')

    def test_invoice(self):
        self._fails(lambda: invoice_mail.send_invoice_email(self._invoice(), b'pdf', [EMAIL]),
                    expect='invoice 31')

    def test_receipt(self):
        receipt = SimpleNamespace(pk=41, number='RCP-X', invoice=self._invoice(),
                                  received_on=date(2026, 7, 5), amount_myr=10, reference='R')
        self._fails(lambda: invoice_mail.send_receipt_email(receipt, b'pdf', [EMAIL]),
                    expect='receipt 41')

    def test_payment_declared(self):
        decl = SimpleNamespace(invoice=self._invoice(), declared_by_email=EMAIL,
                               paid_on=date(2026, 7, 5), reference='R')
        self._fails(lambda: invoice_mail.send_payment_declared_email(decl), expect='invoice 31')

    def test_invoicing_alert(self):
        report = {'month': '2026-07', 'refused': [{'organisation': 'ZZ Org', 'problems': ['p']}]}
        self._fails(lambda: invoice_mail.send_invoicing_alert_email(report),
                    expect='invoicing alert')

    def test_vision_outage_alert(self):
        stats = {'service': 'vision', 'window_hours': 6, 'service_failures': 3, 'attempts': 3,
                 'mode': 'start', 'sample_error': ''}
        self._fails(lambda: ops_alerts.send_vision_outage_alert_email(stats),
                    expect='read-service alert')

    def test_admin_notify(self):
        self._fails(lambda: ops_alerts.send_profile_complete_admin_email(612, NAME, 'B40'),
                    expect='application 612', kind='admin-notify email')

    def test_spending_alert(self):
        self._fails(lambda: spend_alerts.send_spending_alert_email(['a line']),
                    expect='spending alert')

    def test_vircle_wallet_alert(self):
        self._fails(lambda: spend_alerts.send_vircle_wallet_alert_email(733, 'set', 'W-1'),
                    expect='application 733')


class TemplateRenderLogTest(TestCase):
    def test_reviewer_template_render_failure_logs_the_class_only(self):
        with mock.patch('apps.scholarship.partner_templates.template_for', _boom), \
                self.assertLogs(LOGGER, level='WARNING') as cm:
            out = reviewer_mail._reviewer_render('assigned', EMAIL, {})
        self.assertEqual(out, reviewer_mail._REVIEWER_LEGACY)
        _assert_clean(self, cm, expect='assigned', sent=False)

    def test_invitation_template_render_failure_logs_the_class_only(self):
        from apps.scholarship.models import PartnerEmailTemplate
        with mock.patch.object(PartnerEmailTemplate.objects, 'filter', _boom), \
                self.assertLogs(LOGGER, level='WARNING') as cm:
            self.assertIsNone(reviewer_mail._invite_render('invite_mentor', {}))
        _assert_clean(self, cm, expect='invite_mentor', sent=False)


class DeclineReleaseLogTest(TestCase):
    def test_a_failed_release_logs_the_class_and_no_traceback(self):
        fake = mock.MagicMock()
        fake.objects.filter.return_value.exclude.return_value.values_list.return_value = [99]
        with mock.patch.object(decline, 'ScholarshipApplication', fake), \
                mock.patch.object(decline, '_claim_due_decline', _boom), \
                mock.patch.object(decline, '_keep_sent_stamp'), \
                self.assertLogs('apps.scholarship.services', level='ERROR') as cm:
            self.assertEqual(decline.release_pending_declines(), 0)
        _assert_clean(self, cm, expect='app 99', sent=False)
        self.assertIn('the release raised BoomError', cm.output[0])

    def test_a_stamp_that_could_not_be_kept_logs_the_class_and_no_traceback(self):
        fake = mock.MagicMock()
        fake.objects.filter.side_effect = _boom
        with mock.patch.object(decline, 'ScholarshipApplication', fake), \
                self.assertLogs('apps.scholarship.services', level='ERROR') as cm:
            decline._keep_sent_stamp(98, object())
        _assert_clean(self, cm, expect='app 98', sent=False)
        self.assertEqual(cm.records[0].levelno, logging.ERROR)
