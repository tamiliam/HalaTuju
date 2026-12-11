"""TD-842 step 1: management commands run as Cloud Run jobs, so what they print lands in the job
log. That log holds ids, counts and exception class names only: never a name, e-mail, phone or
NRIC. Fake data throughout."""
import os
import tempfile
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import sponsor_terms
from apps.scholarship.models import Consent, Sponsor
from apps.scholarship.tests.factories import make_admin, make_application, make_cohort, make_student

NAME = 'ZZ Test Person'
EMAIL = 'zz.person@example.test'
PHONE = '+60-000-000-0000'
IC = '000000-00-0000'
IC_DIGITS = '000000000000'


def run(*args, **opts):
    out, err = StringIO(), StringIO()
    call_command(*args, stdout=out, stderr=err, **opts)
    return out.getvalue() + err.getvalue()


class _Leak:
    def assertClean(self, text):
        for secret in (NAME, 'ZZ', EMAIL, 'example.test', PHONE, IC, IC_DIGITS):
            self.assertNotIn(secret, text)


class _AppBase(_Leak, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='td842', name='B40', year=2026)

    def _app(self, **kw):
        s = make_student(name=NAME, nric=IC)
        return make_application('shortlisted', cohort=self.cohort, student=s,
                                notify_email=EMAIL, locale='en', **kw)


class TestStuckReport(_AppBase):
    def test_prints_the_id_not_the_name(self):
        app = self._app()
        text = run('stuck_report')
        self.assertIn(str(app.id), text)
        self.assertClean(text)

    def test_ready_row_prints_the_id_not_the_name(self):
        app = self._app()
        with mock.patch('apps.scholarship.management.commands.stuck_report.consent_blockers',
                        return_value=[]):
            text = run('stuck_report')
        self.assertIn(f'{app.id}\tREADY', text)
        self.assertClean(text)


class TestNudgeDryRun(_AppBase):
    def test_prints_the_id_not_the_email(self):
        app = self._app()
        c = Consent.objects.create(application=app, version='t', granted_by='guardian',
                                   guardian_name='Parent', is_active=True)
        Consent.objects.filter(pk=c.pk).update(granted_at=timezone.now() - timedelta(hours=5))
        text = run('send_application_nudges', '--dry-run')
        self.assertIn(f'would nudge app #{app.pk}', text)
        self.assertClean(text)


class TestReminderDryRun(_AppBase):
    def test_remind_row_prints_the_id_not_the_email(self):
        app = self._app(reminder_anchor_at=timezone.now() - timedelta(days=10), reminder_stage=0)
        text = run('send_application_reminders', '--dry-run')
        self.assertIn(f'to app #{app.pk}', text)
        self.assertClean(text)

    def test_close_row_prints_the_id_not_the_email(self):
        app = self._app(reminder_anchor_at=timezone.now() - timedelta(days=10), reminder_stage=0)
        with mock.patch('apps.scholarship.management.commands.send_application_reminders.reminder_due',
                        return_value=('close', None)):
            text = run('send_application_reminders', '--dry-run')
        self.assertIn(f'would CLOSE app #{app.pk}', text)
        self.assertClean(text)


FAMILY_NAME = 'Sample Name D'


class TestFamilyGoLiveCommands(_AppBase):
    """Family list P2 (review round 1): the two go-live commands print ids, counts and roles only.
    The family names, and a free-text word in the stored ticks, never reach the job log."""

    def _family_app(self):
        s = make_student(name=NAME, nric=IC)
        return make_application(
            'interviewing', cohort=self.cohort, student=s, notify_email=EMAIL, locale='en',
            profile_completed_at=timezone.now(), income_route='salary',
            income_working_members=['mother', FAMILY_NAME],
            father_name=FAMILY_NAME, father_occupation='factory',
            mother_name=FAMILY_NAME, mother_occupation='homemaker',
            other_family_members=[{'role': 'brother', 'name': FAMILY_NAME, 'occupation': 'other'}])

    def test_the_dry_run_prints_ids_and_counts_only(self):
        app = self._family_app()
        text = run('family_earners_dry_run')
        self.assertIn(f'id={app.id} ', text)
        self.assertIn('stored=[mother]', text)
        self.assertNotIn(FAMILY_NAME, text)
        self.assertNotIn('Sample Name', text)
        self.assertClean(text)

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
    def test_the_quiet_sync_prints_ids_and_counts_only(self):
        # The switch reads ON, as on the go-live run: a plain --apply with it OFF is refused
        # (review round 5; pinned in test_family_catch_up.py).
        app = self._family_app()
        for args in ((), ('--apply',)):
            with self.subTest(args=' '.join(args)):
                text = run('family_quiet_sync', *args)
                self.assertIn('1 applications', text)
                if args:
                    self.assertIn(f'ids={app.id}', text)
                self.assertNotIn('Sample Name', text)
                self.assertClean(text)


class TestBackfillInvitations(_Leak, TestCase):
    def test_report_prints_the_id_not_the_email(self):
        admin = make_admin('reviewer', email=EMAIL, name=NAME)
        text = run('backfill_invitations')
        self.assertIn(f'#{admin.id}', text)
        self.assertClean(text)


class TestGrandfatherSponsorTerms(_Leak, TestCase):
    def test_lists_sponsor_ids_not_names_or_emails(self):
        sponsor_terms.create_version(version='zz-v1', by_email='ops@example.test')
        a = Sponsor.objects.create(supabase_user_id='zz-a', name=NAME, email=EMAIL, phone=PHONE)
        b = Sponsor.objects.create(supabase_user_id='zz-b', name=NAME, email='pilot@example.test')
        text = run('grandfather_sponsor_terms', '--terms-version', 'zz-v1', '--except', 'pilot@example.test')
        self.assertIn(f'sponsor #{a.id}', text)
        self.assertIn(f'sponsor #{b.id}', text)
        self.assertNotIn(NAME, text)
        self.assertNotIn(EMAIL, text)
        self.assertNotIn(PHONE, text)
        for secret in ('ZZ', 'example.test'):
            self.assertNotIn(secret, text)

    def test_unmatched_except_address_prints_a_count_not_the_address(self):
        sponsor_terms.create_version(version='zz-v2', by_email='ops@example.test')
        text = run('grandfather_sponsor_terms', '--terms-version', 'zz-v2',
                   '--except', 'zz.typo@example.test')
        self.assertIn('1 --except address(es) matched no sponsor', text)
        self.assertNotIn('zz.typo', text)
        self.assertNotIn('example.test', text)
        self.assertNotIn('ZZ', text)


class TestVircleImportUnmatched(_Leak, TestCase):
    def test_unmatched_row_names_the_row_not_the_nric(self):
        with tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False,
                                         encoding='utf-8', newline='') as fh:
            fh.write('No,Student NRIC,Vircle ID,Monthly,Batch\n')
            fh.write(f'7,{IC},8000400175001,200.00,01/08/2026\n')
            path = fh.name
        try:
            text = run('import_vircle_csv', path, '--dry-run')
        finally:
            os.unlink(path)
        self.assertIn('UNMATCHED CSV line 2', text)
        self.assertNotIn(IC, text)
        self.assertNotIn(IC_DIGITS, text)


class TestVircleImportErrors(_Leak, TestCase):
    HEADER = 'No,Student NRIC,Vircle ID,Monthly,Batch\n'

    def _csv(self, monthly, batch, no='7'):
        s = make_student(name=NAME, nric=IC)
        make_application('shortlisted', cohort=make_cohort(code='td842v', name='B40', year=2026),
                         student=s)
        with tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False,
                                         encoding='utf-8', newline='') as fh:
            fh.write(self.HEADER)
            fh.write(f'{no},{IC},8000400175001,{monthly},{batch}\n')
            return fh.name

    def _error(self, monthly, batch, no='7'):
        path = self._csv(monthly, batch, no)
        try:
            with self.assertRaises(CommandError) as caught:
                run('import_vircle_csv', path, '--dry-run')
        finally:
            os.unlink(path)
        return str(caught.exception)

    def test_missing_file_error_names_the_class_not_the_path(self):
        with self.assertRaises(CommandError) as caught:
            run('import_vircle_csv', 'ZZ_Fake_Name.csv')
        msg = str(caught.exception)
        self.assertIn('FileNotFoundError', msg)
        self.assertNotIn('ZZ_Fake_Name', msg)

    def test_bad_amount_names_row_and_column_not_the_cell(self):
        msg = self._error('ZZ Fake Name', '01/08/2026')
        self.assertEqual(msg, 'CSV line 2: Unrecognised Monthly amount (column Monthly)')
        self.assertNotIn('ZZ', msg)

    def test_bad_batch_date_names_row_and_column_not_the_cell(self):
        msg = self._error('200.00', 'ZZ Fake Name')
        self.assertEqual(msg, 'CSV line 2: Unrecognised Batch date (column Batch)')
        self.assertNotIn('ZZ', msg)

    def test_a_name_in_the_no_cell_is_not_printed_for_a_bad_amount(self):
        msg = self._error('ZZ bad', '01/08/2026', no='ZZ Fake Name')
        self.assertEqual(msg, 'CSV line 2: Unrecognised Monthly amount (column Monthly)')
        self.assertNotIn('ZZ Fake Name', msg)

    def test_a_name_in_the_no_cell_is_not_printed_for_a_bad_batch_date(self):
        msg = self._error('200.00', 'ZZ bad', no='ZZ Fake Name')
        self.assertEqual(msg, 'CSV line 2: Unrecognised Batch date (column Batch)')
        self.assertNotIn('ZZ Fake Name', msg)

    def test_line_number_is_the_true_file_line_after_a_blank_line(self):
        # header = line 1, good row = line 2, blank = line 3, bad row = line 4
        s = make_student(name=NAME, nric=IC)
        make_application('shortlisted', cohort=make_cohort(code='td842w', name='B40', year=2026),
                         student=s)
        with tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False,
                                         encoding='utf-8', newline='') as fh:
            fh.write(self.HEADER)
            fh.write(f'7,{IC},8000400175001,200.00,01/08/2026\n')
            fh.write('\n')
            fh.write(f'8,{IC},8000400175001,ZZ bad,01/08/2026\n')
            path = fh.name
        try:
            with self.assertRaises(CommandError) as caught:
                run('import_vircle_csv', path, '--dry-run')
        finally:
            os.unlink(path)
        self.assertEqual(str(caught.exception),
                         'CSV line 4: Unrecognised Monthly amount (column Monthly)')

    def test_a_name_in_the_no_cell_is_not_printed_for_an_unmatched_row(self):
        fake = 'ZZ Fake Name'
        with tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False,
                                         encoding='utf-8', newline='') as fh:
            fh.write(self.HEADER)
            fh.write(f'{fake},{IC},8000400175001,200.00,01/08/2026\n')
            path = fh.name
        try:
            text = run('import_vircle_csv', path, '--dry-run')
        finally:
            os.unlink(path)
        self.assertIn('UNMATCHED CSV line 2', text)
        self.assertNotIn(fake, text)
