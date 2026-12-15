"""TD-1149: the hourly reprocess-ic-vision sweep logs WHICH documents it picked, as numbers only.
Mocked reads; made-up people. The line must carry the ids and nothing a person could be traced by."""
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.services import reprocess_unread_ic_documents
from apps.scholarship.services.read_retry import APPROVAL_CURSOR_KEY
from apps.scholarship.tests.factories import make_application

LOGGER = 'apps.scholarship.services.reprocess_sweep'
NAME, NRIC, FILE = 'Kavinesh A/L Ravindran', '990101015555', 'private-payslip-scan.pdf'


class TestSweepLogsDocumentIds(TestCase):
    def setUp(self):
        cache.delete(APPROVAL_CURSOR_KEY)
        self.app = make_application('submitted')

    def _stuck(self, n):
        return [ApplicantDocument.objects.create(
            application=self.app, doc_type='parent_ic', household_member=f'm{i}', storage_path=f'test/{FILE}',
            original_filename=FILE, vision_run_at=None, vision_name=NAME, vision_nric=NRIC) for i in range(n)]

    def _run(self, **kw):
        with patch('apps.scholarship.vision.run_vision_for_document', return_value={'error': ''}):
            return reprocess_unread_ic_documents(**kw)

    def test_the_picked_ids_are_logged_and_no_personal_data(self):
        docs = self._stuck(2)
        with self.assertLogs(LOGGER, level='INFO') as seen:
            self._run(limit=50)
        text = '\n'.join(seen.output)
        self.assertIn(f'stuck_ids={[d.pk for d in docs]}', text)
        for private in (NAME, NRIC, FILE, 'Kavinesh', 'storage_path', 'test/'):
            self.assertNotIn(private, text)

    def test_a_dry_run_logs_nothing_and_reads_nothing(self):
        self._stuck(1)
        with self.assertNoLogs(LOGGER, level='INFO'):
            r = reprocess_unread_ic_documents(limit=50, dry_run=True)
        self.assertEqual(r['scanned'], 1)

    def test_the_result_is_unchanged_by_the_log(self):
        self._stuck(2)
        self.assertEqual(self._run(limit=50), {'scanned': 2, 'processed': 2, 'errored': 0})
