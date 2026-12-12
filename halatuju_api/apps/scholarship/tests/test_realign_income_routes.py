"""Request #88 fix (owner, 2026-12-11): ``realign_income_routes``, the one-off for LEGACY cases on the
STR route with no STR document at all. Count and --dry-run select only (no switch, no ask re-sync, no
mail); --apply switches through ``switch_income_route``, skips any case with an STR (live or staged),
a finished or a decided one, and is idempotent. Review of the fix: the student-query switch line in
every mode and --apply refused with it OFF (unless --switch-off-ok); an errored switch listed apart and
logged without its message; the cases already in a reviewer's hands listed. Invented data only."""
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import create_document, make_application
from apps.scholarship.tests.test_family_earners_stamp import _slip_with_pay

SWITCH = 'apps.scholarship.services.assignment.switch_income_route'
RESYNC = 'apps.scholarship.resolution.sync_resolution_items'


def _run(*args):
    out = StringIO()
    call_command('realign_income_routes', *args, stdout=out)
    return out.getvalue()


def _route(app):
    return ScholarshipApplication.objects.get(pk=app.pk).income_route


def _on_str(stage, **kw):
    app = make_application(stage, income_route='str', income_earner='father', **kw)
    _slip_with_pay(app, 'father', 'RM 1,800.00')
    return app


@override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)    # as the service reads; OFF is tested apart
class _Cases(TestCase):
    """The shared cases (no tests of its own)."""

    def setUp(self):
        self.stuck = _on_str('profile_complete')                  # consented, no STR at all
        self.early = _on_str('shortlisted')                       # before consent, no STR at all
        self.live_str = _on_str('profile_complete')
        create_document(application=self.live_str, doc_type='str', storage_path='fake/str/live')
        self.staged_str = _on_str('profile_complete')             # a first STR still being read
        create_document(application=self.staged_str, doc_type='str', storage_path='fake/str/staged',
                        superseded_at=timezone.now(), read_state='pending')
        self.closed = _on_str('closed')
        self.decided = _on_str('awaiting_qc', outcome='recommend')
        self.salary = make_application('profile_complete', income_route='salary',
                                       income_working_members=['father'])
        self.picked = sorted([self.stuck.id, self.early.id])

    def _untouched(self):
        return [_route(a) for a in (self.stuck, self.early, self.live_str, self.staged_str,
                                    self.closed, self.decided, self.salary)]


class TestRealignIncomeRoutes(_Cases):

    def test_count_selects_only_and_sends_nothing(self):
        before = self._untouched()
        with mock.patch(SWITCH) as switch, mock.patch(RESYNC) as resync:
            out = _run()
        switch.assert_not_called()
        resync.assert_not_called()
        self.assertEqual(mail.outbox, [])
        self.assertIn('COUNT ONLY; selected=2 would-switch=2 no-earner=0', out)
        self.assertIn(f'would switch str -> salary: {self.picked}\n', out)
        self.assertIn(f'not recorded in the database): [{self.stuck.id}]\n', out)
        self.assertIn(f'upper bound (at most one each, hourly query email): 1 [{self.stuck.id}]\n', out)
        self.assertIn('nothing written', out)
        self.assertNotIn('application ', out)
        self.assertEqual(self._untouched(), before)

    def test_dry_run_one_line_per_case_and_sends_nothing(self):
        before = self._untouched()
        with mock.patch(SWITCH) as switch, mock.patch(RESYNC) as resync:
            out = _run('--dry-run')
        switch.assert_not_called()
        resync.assert_not_called()
        self.assertEqual(mail.outbox, [])
        for app_id in self.picked:
            self.assertIn(f'  application {app_id}: str -> salary\n', out)
        for other in (self.live_str, self.staged_str, self.closed, self.decided, self.salary):
            self.assertNotIn(f'application {other.id}:', out)
        self.assertEqual(self._untouched(), before)

    def test_apply_switches_only_the_no_str_cases_and_is_idempotent(self):
        with self.assertLogs('apps.scholarship.services', level='INFO') as logs:
            out = _run('--apply')
        self.assertIn(f'switched=2 {self.picked}', out)
        self.assertEqual(self._untouched(),
                         ['salary', 'salary', 'str', 'str', 'str', 'str', 'salary'])
        lines = [m for m in logs.output if 'income_route_switch' in m]
        self.assertEqual(len(lines), 2)
        self.assertTrue(all('from=str to=salary' in m and 'by=realign_income_routes' in m for m in lines))
        self.assertEqual(ScholarshipApplication.objects.get(pk=self.stuck.pk).income_working_members,
                         ['father'])
        again = _run('--apply')
        self.assertIn('selected=0 would-switch=0', again)
        self.assertIn('switched=0 []', again)

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
    def test_apply_sends_no_mail_itself(self):
        """The switch sends nothing; an ask it raises is left to the hourly query email: at most one
        email, and only to a consented case (the count's upper bound)."""
        from datetime import timedelta
        from apps.scholarship.services.query_emails import send_due_query_emails
        ScholarshipApplication.objects.update(query_raised_notified_at=timezone.now())   # all told once
        _run('--apply')
        self.assertEqual(mail.outbox, [])
        self.assertIsNone(ScholarshipApplication.objects.get(pk=self.stuck.pk).query_raised_notified_at)
        self.assertEqual(send_due_query_emails(now=timezone.now() + timedelta(days=30))['sent'], 1)
        self.assertEqual(len(mail.outbox), 1)                   # the consented case's new salary asks
        self.assertEqual(send_due_query_emails(now=timezone.now() + timedelta(days=31))['sent'], 0)

    def test_a_case_with_no_earner_is_listed_apart_and_left(self):
        with mock.patch('apps.scholarship.income_route_follow._earners_if_salary', return_value=[]):
            out = _run('--apply')
        self.assertIn('selected=2 would-switch=0 no-earner=2', out)
        self.assertIn(f'left on STR (no earner known): {self.picked}', out)
        self.assertEqual((_route(self.stuck), _route(self.early)), ('str', 'str'))

    def test_a_case_moved_between_survey_and_write_is_left(self):
        """The locked re-check: an STR that arrives after the survey stops the switch."""
        from apps.scholarship.management.commands import realign_income_routes as cmd
        create_document(application=self.stuck, doc_type='str', storage_path='fake/str/late')
        self.assertEqual(cmd.switch_one(self.stuck.id), cmd.REFUSED)
        self.assertEqual(_route(self.stuck), 'str')

    def test_an_errored_switch_is_listed_apart_and_logged_without_its_message(self):
        with mock.patch(SWITCH, side_effect=ValueError('Failing row contains (SECRET)')), \
                self.assertLogs('apps.scholarship.management.commands.realign_income_routes',
                                level='WARNING') as logs, \
                self.assertRaises(CommandError) as failed:    # an errored case fails the job execution
            buf = StringIO()
            call_command('realign_income_routes', '--apply', '--application', str(self.stuck.id), stdout=buf)
        out = buf.getvalue()
        self.assertNotIn('SECRET', str(failed.exception))
        self.assertIn('switched=0 []\n', out)
        self.assertIn('not switched on the locked re-check: []\n', out)
        self.assertIn(f'  errored=[{self.stuck.id}]\n', out)
        logged = '\n'.join(logs.output)
        self.assertIn(f'app={self.stuck.id} (ValueError)', logged)
        self.assertNotIn('SECRET', out)
        self.assertNotIn('SECRET', logged)
        self.assertEqual(_route(self.stuck), 'str')

    def test_cases_in_a_reviewers_hands_are_listed_not_left_out(self):
        ScholarshipApplication.objects.filter(pk=self.stuck.pk).update(status='interviewing')
        ScholarshipApplication.objects.filter(pk=self.early.pk).update(decision_reopened_at=timezone.now())
        for args in ((), ('--dry-run',)):
            with self.subTest(args=args):
                out = _run(*args)
                self.assertIn("  in a reviewer's hands (interviewing, or reopened; not left out): "
                              f'{self.picked}\n', out)
                self.assertIn('selected=2 would-switch=2', out)
        self.assertEqual((_route(self.stuck), _route(self.early)), ('str', 'str'))

    def test_no_case_in_a_reviewers_hands_prints_an_empty_list(self):
        self.assertIn("  in a reviewer's hands (interviewing, or reopened; not left out): []\n", _run())


class TestRealignStudentQuerySwitch(_Cases):
    """Finding 1: the release-decisions job does not carry the service's switch. Every mode prints what
    it reads here; --apply with OFF is refused before any write unless --switch-off-ok."""

    def test_every_mode_prints_the_switch_line_on(self):
        for args in ((), ('--dry-run',), ('--apply',)):
            with self.subTest(args=args):
                out = _run(*args)
                self.assertIn('Student query switch CHECK2_STUDENT_QUERIES_ENABLED reads ON in this process.',
                              out)
                self.assertNotIn('STOP', out)

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=False)
    def test_count_and_dry_run_print_off_and_stop(self):
        for args in ((), ('--dry-run',)):
            with self.subTest(args=args):
                out = _run(*args)
                self.assertIn('reads OFF in this process.', out)
                self.assertIn('STOP: the switch is OFF here.', out)
                self.assertIn('nothing written', out)

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=False)
    def test_apply_with_the_switch_off_is_refused_and_writes_nothing(self):
        from django.core.management.base import CommandError
        before = self._untouched()
        out = StringIO()
        with mock.patch(SWITCH) as switch, mock.patch(RESYNC) as resync:
            with self.assertRaises(CommandError) as refused:
                call_command('realign_income_routes', '--apply', stdout=out)
        self.assertIn('REFUSED: --apply does not run with the switch OFF', str(refused.exception))
        self.assertIn('reads OFF in this process.', out.getvalue())
        switch.assert_not_called()
        resync.assert_not_called()
        self.assertEqual(self._untouched(), before)
        self.assertEqual(mail.outbox, [])

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=False)
    def test_switch_off_ok_lets_apply_run_with_a_warning(self):
        out = _run('--apply', '--switch-off-ok')
        self.assertIn('reads OFF in this process.', out)
        self.assertIn(f'switched=2 {self.picked}', out)
        self.assertIn('WARNING: --apply ran with the switch OFF.', out)
        self.assertEqual((_route(self.stuck), _route(self.early)), ('salary', 'salary'))


class TestRealignOneCaseAtATime(_Cases):
    """``--application <id>`` limits every mode to the named ids, with the same selection and guards."""

    def test_count_limited_to_one_id(self):
        with mock.patch(SWITCH) as switch:
            out = _run('--application', str(self.stuck.id))
        switch.assert_not_called()
        self.assertIn('COUNT ONLY; selected=1 would-switch=1 no-earner=0', out)
        self.assertIn(f'would switch str -> salary: [{self.stuck.id}]\n', out)
        self.assertNotIn('not selected', out)

    def test_dry_run_limited_to_one_id(self):
        out = _run('--dry-run', '--application', str(self.early.id))
        self.assertIn(f'  application {self.early.id}: str -> salary\n', out)
        self.assertNotIn(f'application {self.stuck.id}:', out)
        self.assertEqual(mail.outbox, [])
        self.assertEqual(_route(self.early), 'str')

    def test_apply_limited_to_one_id(self):
        out = _run('--apply', '--application', str(self.early.id))
        self.assertIn(f'switched=1 [{self.early.id}]', out)
        self.assertEqual((_route(self.early), _route(self.stuck)), ('salary', 'str'))

    def test_a_named_id_not_selected_prints_why(self):
        missing = ScholarshipApplication.objects.order_by('-id').first().id + 1000
        args = []
        for app_id in (self.live_str.id, self.staged_str.id, self.closed.id, self.decided.id,
                       self.salary.id, missing):
            args += ['--application', str(app_id)]
        out = _run('--apply', *args)
        self.assertIn('selected=0 would-switch=0', out)
        for app_id, reason in ((self.live_str.id, 'has an STR'), (self.staged_str.id, 'has an STR'),
                               (self.closed.id, 'finished or decided'),
                               (self.decided.id, 'finished or decided'),
                               (self.salary.id, 'not on str'), (missing, 'not found')):
            self.assertIn(f'  application {app_id}: not selected ({reason})\n', out)
        self.assertEqual((_route(self.live_str), _route(self.staged_str)), ('str', 'str'))

    def test_a_named_id_with_no_earner_prints_why(self):
        with mock.patch('apps.scholarship.income_route_follow._earners_if_salary', return_value=[]):
            out = _run('--application', str(self.stuck.id))
        self.assertIn(f'  application {self.stuck.id}: not selected (no earner)\n', out)

    def test_at_most_twenty_ids(self):
        from django.core.management.base import CommandError
        args = []
        for app_id in range(1, 22):
            args += ['--application', str(app_id)]
        with self.assertRaises(CommandError):
            _run(*args)
