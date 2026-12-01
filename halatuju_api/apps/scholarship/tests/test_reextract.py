"""The bulk reextract command: self-batching by the pass marker, scoped to supporting
doc types (photos/ICs excluded), advancing each run. The actual per-doc read is mocked
(no Vision/Gemini in tests) — we assert the batching + marking contract."""
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.courses.models import StudentProfile
from apps.scholarship.models import (
    ApplicantDocument, ScholarshipApplication, ScholarshipCohort,
)
from apps.scholarship.tests.factories import create_document, make_application

MARKER = 'reextract_2026_06'


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)   # TD-407: the command refuses to run without it
class ReextractCommandTests(TestCase):
    def setUp(self):
        cohort = ScholarshipCohort.objects.create(code='c', name='B40', year=2026)
        profile = StudentProfile.objects.create(supabase_user_id='s', nric='030101-14-1234', name='P')
        self.app = ScholarshipApplication.objects.create(
            cohort=cohort, profile=profile, status='interviewing')
        for i in range(3):
            create_document(
                application=self.app, doc_type='offer_letter', storage_path=f'o{i}')
        # A photo must NEVER be picked up (not an extractable type).
        create_document(application=self.app, doc_type='photo', storage_path='p')

    def _marked(self):
        return ApplicantDocument.objects.filter(**{f'vision_fields__{MARKER}': True}).count()

    @staticmethod
    def _stamped_read(doc):
        # A REAL successful re-read advances vision_fields_run_at (the command uses the
        # unchanged-stamps signal to detect a clobber-guard-kept failure) — mirror that.
        from django.utils import timezone
        doc.vision_fields_run_at = timezone.now()
        doc.save(update_fields=['vision_fields_run_at'])
        return True

    @patch('apps.scholarship.management.commands.reextract_documents.reextract_document')
    def test_batches_advance_and_skip_photos(self, mock_re):
        mock_re.side_effect = self._stamped_read
        # Batch 1 of 2 → 2 processed + marked.
        call_command('reextract_documents', '--limit', '2')
        self.assertEqual(mock_re.call_count, 2)
        self.assertEqual(self._marked(), 2)
        # Batch 2 → the remaining offer letter (3rd); photo stays untouched.
        call_command('reextract_documents', '--limit', '2')
        self.assertEqual(mock_re.call_count, 3)        # only the 3 offer letters, never the photo
        self.assertEqual(self._marked(), 3)
        photo = ApplicantDocument.objects.get(doc_type='photo')
        self.assertNotIn(MARKER, (photo.vision_fields or {}))
        # Batch 3 → nothing left to do.
        call_command('reextract_documents', '--limit', '2')
        self.assertEqual(mock_re.call_count, 3)

    def _marked_error(self):
        return ApplicantDocument.objects.filter(**{f'vision_fields__{MARKER}': 'error'}).count()

    @patch('apps.scholarship.management.commands.reextract_documents.reextract_document',
           side_effect=RuntimeError('boom'))
    def test_error_marks_error_so_the_pass_never_wedges(self, _mock):
        # Code-health S2 #5b: a raising read no longer stamps the doc as DONE — it is
        # marked 'error' (skipped by default, so the pass still advances past it).
        call_command('reextract_documents', '--limit', '5')
        self.assertEqual(self._marked(), 0)
        self.assertEqual(self._marked_error(), 3)
        # A default re-run does NOT re-attempt errored docs (no wedge)...
        call_command('reextract_documents', '--limit', '5')
        self.assertEqual(self._marked_error(), 3)

    @patch('apps.scholarship.management.commands.reextract_documents.reextract_document')
    def test_retry_errors_reattempts_failed_docs(self, mock_re):
        mock_re.side_effect = RuntimeError('boom')
        call_command('reextract_documents', '--limit', '5')
        self.assertEqual(self._marked_error(), 3)
        # ...but --retry-errors picks them back up, and a now-working read flips them to done.
        mock_re.side_effect = self._stamped_read
        call_command('reextract_documents', '--limit', '5', '--retry-errors')
        self.assertEqual(self._marked(), 3)
        self.assertEqual(self._marked_error(), 0)

    @patch('apps.scholarship.management.commands.reextract_documents.reextract_document')
    def test_the_env_vars_are_the_production_door(self, mock_re):
        """⚠ The cron endpoint passes NO arguments, so a targeted re-read after a parser
        change is reachable in production ONLY through the env vars (TD-234). A NEW pass name
        must make already-done docs eligible again WITHOUT re-sweeping the whole corpus."""
        mock_re.side_effect = self._stamped_read
        create_document(
            application=self.app, doc_type='birth_certificate', storage_path='bc')
        call_command('reextract_documents', '--limit', '9')          # the standing pass
        self.assertEqual(mock_re.call_count, 4)                      # 3 offers + 1 certificate

        with patch.dict('os.environ', {'REEXTRACT_DOC_TYPE': 'birth_certificate',
                                       'REEXTRACT_PASS': 'reextract_bc_child_ic'}):
            call_command('reextract_documents', '--limit', '9')
        self.assertEqual(mock_re.call_count, 5)                      # ONLY the certificate again
        bc = ApplicantDocument.objects.get(doc_type='birth_certificate')
        self.assertTrue((bc.vision_fields or {}).get('reextract_bc_child_ic'))
        self.assertTrue((bc.vision_fields or {}).get(MARKER))        # the standing pass survives

    @patch('apps.scholarship.management.commands.reextract_documents.reextract_document')
    def test_stale_kept_run_is_marked_error(self, mock_re):
        # The clobber guard keeps the stored read and skips the save on a failed re-run —
        # no timestamp advances. The command must count that as an ERROR of this run
        # (retryable), never as a completed re-extraction.
        mock_re.return_value = True   # returns fine but nothing was written
        call_command('reextract_documents', '--limit', '5')
        self.assertEqual(self._marked(), 0)
        self.assertEqual(self._marked_error(), 3)


FAKE_NAME = 'ZZ TEST PERSON'
FAKE_IC = '9' * 12


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)
class ReextractOutputIsPersonalDataFreeTests(TestCase):
    """The job log (Cloud Run) must hold ids and presence flags only: never a name, an IC or a
    fragment of one, in normal mode, in a dry run, or on an error line."""

    def setUp(self):
        from io import StringIO
        self.StringIO = StringIO
        app = make_application()
        self.docs = []
        for dt, fields in (
                ('offer_letter', {'candidate_name': FAKE_NAME, 'candidate_nric': FAKE_IC}),
                ('birth_certificate', {'bc_child_name': FAKE_NAME, 'bc_child_nric': FAKE_IC,
                                       'bc_child_dob': '2001-01-01', 'bc_mother_name': FAKE_NAME}),
                ('results_slip', {'slip_name': FAKE_NAME}),
                ('school_leaving_cert', {'name': FAKE_NAME, 'kelakuan': 'BAIK'}),
                ('salary_slip', {'name': FAKE_NAME})):
            doc = create_document(application=app, doc_type=dt, storage_path=dt)
            doc.vision_fields = {'fields': fields, 'capture': 'good'}
            doc.save(update_fields=['vision_fields'])
            self.docs.append(doc)

    def _run(self, *args):
        import re
        out, err = self.StringIO(), self.StringIO()
        call_command('reextract_documents', *args, stdout=out, stderr=err)
        text = out.getvalue() + err.getvalue()
        self.assertNotIn(FAKE_NAME, text)
        self.assertIsNone(re.search(r'9{4,}', text))
        self.assertNotIn('2001', text)
        for d in self.docs:
            self.assertIn(f'doc{d.id}', text)
        return text

    @patch('apps.scholarship.management.commands.reextract_documents.reextract_document')
    def test_normal_mode_prints_presence_flags_only(self, mock_re):
        mock_re.side_effect = ReextractCommandTests._stamped_read
        text = self._run('--limit', '9')
        self.assertIn('ic=yes name=yes', text)

    def test_dry_run_prints_ids_only(self):
        self._run('--dry-run', '--limit', '9')

    @patch('apps.scholarship.management.commands.reextract_documents.reextract_document',
           side_effect=RuntimeError(f'cannot read {FAKE_NAME} {FAKE_IC}'))
    def test_error_line_prints_the_class_not_the_message(self, _mock):
        text = self._run('--limit', '9')
        self.assertIn('ERROR RuntimeError', text)

    @patch('apps.scholarship.management.commands.reextract_documents.reextract_document',
           return_value=True)
    def test_stale_kept_line_is_clean(self, _mock):
        self._run('--limit', '9')
