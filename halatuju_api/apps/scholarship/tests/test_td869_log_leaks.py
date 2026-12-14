"""TD-869, TD-871, TD-873, TD-893, TD-894, TD-895, TD-842: nothing logged or printed by these places
repeats a person's address.

Each failure is forced with an error whose text holds an invented address. The log line (or the
printed output) must carry the place and the error CLASS, and neither the address, nor any of its
text, nor a traceback. Fake data throughout."""
import io
import logging
import time
from types import SimpleNamespace
from unittest import mock

from django.core.management import call_command
from django.db import transaction
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from apps.courses.tests.test_m1a_archive_restore import no_group
from apps.scholarship import (
    after_commit, announcements, assign_draft, assign_notify, award_withdrawal,
    award_withdrawal_chain, invitations, sponsor_notify)
from apps.scholarship.models import SponsorProfile
from apps.scholarship.services import assignment
from apps.scholarship.tests.factories import make_admin, make_application

EMAIL = 'fake.person@example.test'


class BoomError(Exception):
    pass


def _boom(*_a, **_k):
    raise BoomError(f'rejected {EMAIL} as a recipient')


def _assert_clean(test, cm, *, place):
    text = '\n'.join(cm.output)
    test.assertNotIn(EMAIL, text)
    test.assertNotIn('example.test', text)
    test.assertNotIn('rejected', text)
    test.assertNotIn('Traceback', text)
    test.assertIn('BoomError', text)
    test.assertIn(place, text)
    for rec in cm.records:
        test.assertIsNone(rec.exc_info)


class StubbedPlacesTest(SimpleTestCase):
    """The places a stub reaches without a database."""

    def test_after_commit_call(self):
        app = SimpleNamespace(pk=41)
        with mock.patch.object(after_commit.transaction, 'on_commit', lambda f: f()), \
                mock.patch.object(after_commit.usage, 'usage_context', mock.MagicMock()), \
                self.assertLogs('apps.scholarship.after_commit', level='ERROR') as cm:
            after_commit.run_after_commit(app, [_boom])
        _assert_clean(self, cm, place='after-commit call failed: application 41')

    def test_announcement_emails(self):
        a = SimpleNamespace(id=52)
        qs = mock.MagicMock()
        qs.select_related.return_value.order_by.return_value = [a]
        with mock.patch.object(announcements, 'flip_due'), \
                mock.patch.object(announcements.Announcement.objects, 'filter', return_value=qs), \
                mock.patch.object(announcements, '_email_one', _boom), \
                self.assertLogs('apps.scholarship.announcements', level='ERROR') as cm:
            announcements.send_due_emails()
        _assert_clean(self, cm, place='announcement 52: emails failed')

    def test_apply_copy_draft(self):
        from apps.scholarship import apply_copy_draft
        prog = SimpleNamespace(pk=97, apply_copy={'en': {'title': 'T', 'intro': 'I', 'criteria': ['a']}})
        with mock.patch.object(apply_copy_draft.gemini, 'generate_with_fallback', _boom), \
                self.assertLogs('apps.scholarship.apply_copy_draft', level='ERROR') as cm:
            with self.assertRaises(apply_copy_draft.DraftError):
                apply_copy_draft.draft(prog, 'ms')
        _assert_clean(self, cm, place='programme=97')

    def test_award_withdrawn_email(self):
        with mock.patch('apps.scholarship.student_comms.send_student_email', _boom), \
                self.assertLogs('apps.scholarship.award_withdrawal', level='ERROR') as cm:
            award_withdrawal._send_withdrawn_email(SimpleNamespace(id=63))
        _assert_clean(self, cm, place='app 63 withdrawn but the email raised')

    def test_withdrawal_chain_checker_email(self):
        with mock.patch.object(award_withdrawal_chain, '_model', _boom), \
                self.assertLogs('apps.scholarship.award_withdrawal', level='ERROR') as cm:
            award_withdrawal_chain._mail_checkers(74, [])
        _assert_clean(self, cm, place='request 74 saved but the checker email raised')

    def test_withdrawal_chain_maker_email(self):
        with mock.patch.object(award_withdrawal_chain, '_model', _boom), \
                self.assertLogs('apps.scholarship.award_withdrawal', level='ERROR') as cm:
            award_withdrawal_chain._mail_maker(75)
        _assert_clean(self, cm, place='request 75 decided but the maker email raised')

    def test_sponsor_send_failure(self):
        sponsor = SimpleNamespace(pk=86, name='ZZ Test')
        tmpl = SimpleNamespace(enabled=True)
        sc = 'apps.scholarship.sponsor_notify.sponsor_comms'
        with mock.patch(f'{sc}.comms_enabled', return_value=True), \
                mock.patch(f'{sc}.template_for', return_value=tmpl), \
                mock.patch(f'{sc}.recipient_for', return_value=EMAIL), \
                mock.patch(f'{sc}.render', return_value=('s', 't', 'h')), \
                mock.patch(f'{sc}.log_attempt'), \
                mock.patch.object(sponsor_notify, 'send_sponsor_email', _boom), \
                self.assertLogs('apps.scholarship.emails', level='WARNING') as cm:
            self.assertFalse(sponsor_notify.deliver('welcome', sponsor))
        _assert_clean(self, cm, place='sponsor 86')

    def test_sponsor_could_not_be_attempted(self):
        with mock.patch.object(sponsor_notify, 'deliver', _boom), \
                self.assertLogs('apps.scholarship.sponsor_notify', level='WARNING') as cm:
            self.assertFalse(sponsor_notify._safe('welcome', SimpleNamespace(pk=1)))
        _assert_clean(self, cm, place='could not be attempted')

    def test_contact_submissions_prints_the_class_only(self):
        out = io.StringIO()
        with override_settings(ADMIN_NOTIFY_EMAIL='team@example.test'), \
                mock.patch('apps.scholarship.management.commands.notify_contact_submissions.connection') as conn:
            conn.cursor.side_effect = _boom
            call_command('notify_contact_submissions', stdout=out)
        text = out.getvalue()
        self.assertIn('BoomError', text)
        self.assertNotIn(EMAIL, text)
        self.assertNotIn('rejected', text)

    def test_refresh_reminder_names_no_address(self):
        out = io.StringIO()
        with override_settings(COURSE_REFRESH_REMINDER_EMAIL=EMAIL), \
                mock.patch('apps.courses.management.commands.send_refresh_reminder.send_mail',
                           return_value=0), \
                self.assertLogs('apps.courses.management.commands.send_refresh_reminder',
                                level='WARNING') as cm:
            call_command('send_refresh_reminder', stdout=out)
        self.assertNotIn(EMAIL, '\n'.join(cm.output))
        self.assertNotIn(EMAIL, out.getvalue())
        self.assertIn('did not send', '\n'.join(cm.output))
        with override_settings(COURSE_REFRESH_REMINDER_EMAIL=EMAIL), \
                mock.patch('apps.courses.management.commands.send_refresh_reminder.send_mail',
                           return_value=1):
            out = io.StringIO()
            call_command('send_refresh_reminder', stdout=out)
        self.assertNotIn(EMAIL, out.getvalue())

    def test_report_engine_logs_the_class_only(self):
        from apps.reports import report_engine
        lines = []

        class Catch(logging.Handler):
            def emit(self, rec):
                lines.append(rec)
        h = Catch()
        report_engine.logger.addHandler(h)
        client = mock.MagicMock()
        client.models.generate_content.side_effect = _boom
        openai = mock.MagicMock(side_effect=_boom)
        try:
            with override_settings(GEMINI_API_KEY='k', OPENAI_API_KEY='k'), \
                    mock.patch('google.genai.Client', return_value=client), \
                    mock.patch('openai.OpenAI', openai):
                report_engine.generate_report({'BM': 'A'}, [], {}, student_name='ZZ Test')
            # The prompt-formatting line: a template with a key nobody supplies.
            with override_settings(GEMINI_API_KEY='k', OPENAI_API_KEY=''), \
                    mock.patch('google.genai.Client', return_value=client), \
                    mock.patch.object(report_engine, 'get_prompt', return_value='{' + EMAIL + '}'):
                report_engine.generate_report({'BM': 'A'}, [], {}, student_name='ZZ Test')
        finally:
            report_engine.logger.removeHandler(h)
        mine = [r for r in lines if r.levelno >= logging.WARNING and
                any(s in r.getMessage() for s in ('Generation failed', 'OpenAI fallback', 'Prompt formatting'))]
        kinds = {s for r in mine for s in ('Generation failed', 'OpenAI fallback', 'Prompt formatting')
                 if s in r.getMessage()}
        self.assertEqual(kinds, {'Generation failed', 'OpenAI fallback', 'Prompt formatting'})
        for r in mine:
            msg = r.getMessage()
            self.assertNotIn(EMAIL, msg)
            self.assertNotIn('rejected', msg)
            self.assertIsNone(r.exc_info)
        self.assertTrue(any('BoomError' in r.getMessage() for r in mine))


class AuditPathwayTicksPrintTest(TestCase):
    def test_a_failed_offer_read_prints_the_class_only(self):
        """TD-842: the old line printed the raw error text; it must not come back."""
        from apps.scholarship.management.commands import audit_pathway_ticks
        from apps.scholarship.models import ApplicantDocument
        app = make_application('profile_complete')
        ApplicantDocument.objects.create(application=app, doc_type='offer_letter',
                                         storage_path=f'{app.id}/offer/td842')
        out = io.StringIO()
        with mock.patch.object(audit_pathway_ticks, 'student_offer_check', _boom):
            call_command('audit_pathway_ticks', stdout=out)
        text = out.getvalue()
        self.assertIn(f'app {app.id}: could not read (BoomError)', text)
        self.assertNotIn(EMAIL, text)
        self.assertNotIn('rejected', text)


class ReportEngineErrorTextTest(SimpleTestCase):
    """TD-869: the report engine's `errors` (log line, 503 body) hold the model, the error class, the
    status code and fixed outage words only; the cascade prefix the outage alert reads is unchanged."""

    class _Err(Exception):
        def __init__(self, msg, code=None):
            super().__init__(msg)
            self.code = code

    def _run(self, exc):
        from apps.reports import report_engine
        client = mock.MagicMock()
        client.models.generate_content.side_effect = exc
        lines = []

        class Catch(logging.Handler):
            def emit(self, rec):
                lines.append(rec.getMessage())
        h = Catch()
        report_engine.logger.addHandler(h)
        try:
            with override_settings(GEMINI_API_KEY='k', OPENAI_API_KEY=''), \
                    mock.patch('google.genai.Client', return_value=client):
                res = report_engine.generate_report({'BM': 'A'}, [], {}, student_name='ZZ Test')
        finally:
            report_engine.logger.removeHandler(h)
        return res['error'], '\n'.join(lines)

    def test_402_429_and_503_still_read_as_an_ai_service_outage(self):
        from apps.scholarship.read_errors import is_ai_service_error
        from apps.scholarship.services.outage import gemini_read_outcome
        from apps.scholarship.services.system_health import _BILLING_ERROR
        cases = (
            (self._Err("402 RESOURCE_EXHAUSTED. Your prepayment credits are depleted.", 402), '402', True),
            (self._Err("429 RESOURCE_EXHAUSTED. Your project has exceeded its monthly spending cap.", 429), '429', False),
            (self._Err("503 UNAVAILABLE. The model is overloaded.", 503), '503', False),
        )
        for exc, code, billing in cases:
            with self.subTest(code=code):
                err, log = self._run(exc)
                self.assertTrue(is_ai_service_error(err))
                self.assertEqual(gemini_read_outcome({'capture': 'ai', 'error': err}), 'failed')
                self.assertIn(code, err)
                self.assertIn(code, log)
                self.assertEqual(bool(_BILLING_ERROR.search(err)), billing or code == '402')
        err, _ = self._run(cases[1][0])
        self.assertIn('spend cap', err)

    def test_raw_text_with_an_address_does_not_reach_the_log_or_the_error(self):
        err, log = self._run(self._Err(f'400 rejected {EMAIL} as a recipient', 400))
        for text in (err, log):
            self.assertNotIn(EMAIL, text)
            self.assertNotIn('example.test', text)
            self.assertNotIn('rejected', text)
            self.assertIn('_Err', text)
            self.assertIn('gemini', text)


@override_settings(CHECK2_AUTO_GENERATE=True)
class AssignPlacesTest(TestCase):
    def setUp(self):
        self.app = make_application('profile_complete')
        self.super = make_admin(super_admin=True)
        self.reviewer = make_admin('reviewer', first_seen_at=timezone.now(),
                                   owning_org=self.app.owning_organisation, name='ZZ Test')
        assignment.assign_reviewer(self.app, reviewer=self.reviewer, by_admin=self.super)
        self.sp = SponsorProfile.objects.get(application=self.app)

    def test_draft_raised_and_batch_failed(self):
        with mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False):
            with mock.patch('apps.scholarship.services.generate_ready_profile', _boom), \
                    self.assertLogs('apps.scholarship.assign_draft', level='WARNING') as cm:
                assign_draft.run_draft(self.sp.pk)
            _assert_clean(self, cm, place='first-assign draft raised')
            with mock.patch.object(assign_draft, 'run_draft', _boom), \
                    self.assertLogs('apps.scholarship.assign_draft', level='WARNING') as cm:
                assign_draft.draft_pending(time.monotonic())
            _assert_clean(self, cm, place='first-assign draft run failed')

    def _event(self):
        from apps.scholarship.models import AssignmentEvent
        return AssignmentEvent.objects.get(application=self.app)

    @override_settings(STUDENT_ASSIGNMENT_EMAIL_ENABLED=True)
    def test_assign_notify_places(self):
        event = self._event()
        base = 'apps.scholarship.assign_notify'
        with mock.patch('apps.scholarship.student_email_catalogue.may_send', return_value=True), \
                mock.patch('apps.scholarship.emails.send_reviewer_assigned_email', return_value=True), \
                mock.patch('apps.scholarship.emails.send_student_assigned_reviewer_email', _boom), \
                self.assertLogs(base, level='WARNING') as cm:
            assign_notify.send_assignment_emails(event)
        _assert_clean(self, cm, place='student assigned email failed')

        with mock.patch('apps.scholarship.staff_notifications.after_assignment', _boom), \
                mock.patch.object(assign_notify, 'send_assignment_emails', return_value=True), \
                self.assertLogs(base, level='WARNING') as cm:
            assign_notify.send_one(event.id)
        _assert_clean(self, cm, place='new-note housekeeping failed')

    def test_assign_notify_failed_run_and_batch(self):
        event = self._event()
        base = 'apps.scholarship.assign_notify'
        with mock.patch.object(assign_notify, 'send_assignment_emails', _boom), \
                self.assertLogs(base, level='WARNING') as cm:
            assign_notify.send_one(event.id)
        _assert_clean(self, cm, place='assignment emails failed')
        with mock.patch.object(assign_notify, 'send_one', _boom), \
                self.assertLogs(base, level='WARNING') as cm:
            assign_notify.send_pending()
        _assert_clean(self, cm, place='assignment emails run failed')


class StaffArchiveAuditTest(TestCase):
    def test_the_audit_line_names_the_staff_row_id_not_the_address(self):
        from apps.courses import staff_archive
        org = make_application('profile_complete').owning_organisation
        caller = make_admin('org_admin', owning_org=org, email=EMAIL)
        row = no_group(make_admin('reviewer', owning_org=org, name='ZZ Test', first_seen_at=timezone.now()))
        with transaction.atomic(), \
                mock.patch('apps.scholarship.staff_lifecycle.plan_login_retirement', return_value=('none', None)), \
                self.assertLogs('apps.courses.views_admin', level='INFO') as cm:
            staff_archive.archive_locked(caller, row)
        text = '\n'.join(cm.output)
        self.assertIn('AUDIT staff_archived', text)
        self.assertIn(f'by={caller.pk} ', text)
        self.assertNotIn(EMAIL, text)


class PurgeBlanksSendErrorTest(TestCase):
    def test_purge_expired_blanks_the_stored_send_error(self):
        inv = invitations.create_or_refresh(audience='sponsor', email=EMAIL, name='ZZ Test')
        invitations.Invitation.objects.filter(pk=inv.pk).update(
            last_send_error=f'rejected {EMAIL}', expires_at=timezone.now() - timezone.timedelta(days=400))
        self.assertEqual(invitations.purge_expired(), 1)
        inv.refresh_from_db()
        self.assertEqual((inv.email, inv.name, inv.last_send_error), ('', '', ''))


class SupabaseNoUserIdTest(SimpleTestCase):
    def test_the_no_user_id_warning_names_no_address(self):
        from apps.courses import supabase_admin
        ok = mock.MagicMock(status_code=201, json=lambda: {})
        with mock.patch('apps.courses.supabase_admin.http_requests.post', return_value=ok), \
                mock.patch.object(supabase_admin, '_read_back_user_id', return_value=None), \
                self.assertLogs('apps.courses.supabase_admin', level='WARNING') as cm:
            supabase_admin._create_supabase_user('https://x.supabase.co', 'k', EMAIL, 'ZZ Test', 'pw')
        text = '\n'.join(cm.output)
        self.assertIn('no user id could be read', text)
        self.assertNotIn(EMAIL, text)
