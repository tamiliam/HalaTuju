"""Family list P2: the read-only dry run (``family_earners_dry_run``) and the quiet first sync
(``check2_queries.quiet_sync`` and ``family_quiet_sync``). Invented data only."""
from io import StringIO

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.check2_queries import _QUIET, quiet_sync, sync_check2_queries
from apps.scholarship.models import ResolutionItem, ScholarshipApplication
from apps.scholarship.tests import test_check2_queries as c2
from apps.scholarship.tests.factories import create_document, make_application


def _dry_run(*args):
    out = StringIO()
    call_command('family_earners_dry_run', *args, stdout=out)
    return out.getvalue()


def _line(text, prefix):
    return next(line for line in text.splitlines() if line.startswith(prefix))


class TestTheDryRun(TestCase):
    @classmethod
    def setUpTestData(cls):
        base = dict(income_route='salary', father_name='Sample Name A', mother_name='Sample Name B')
        # B, C, D, E: the mother is ticked, Your story says the father works; her papers archive.
        cls.swap = make_application('interviewing', income_working_members=['mother'],
                                    father_occupation='factory', mother_occupation='homemaker', **base)
        cls.slip = create_document(cls.swap, 'salary_slip', storage_path='p/1', household_member='mother')
        cls.ic = create_document(cls.swap, 'parent_ic', storage_path='p/2', household_member='mother')
        # B, C, D, F: nobody works in Your story.
        cls.empty = make_application('interviewing', income_working_members=['father'],
                                     father_occupation='unemployed', mother_occupation='homemaker', **base)
        # B, G: a retired father is shown; the ticks already match the working mother.
        cls.retired = make_application('interviewing', income_working_members=['mother'],
                                       father_occupation='retired', mother_occupation='clerk', **base)
        # A only: the STR route; and H: a brother on "other".
        cls.str_case = make_application(
            'interviewing', income_route='str', income_earner='father', father_name='Sample Name A',
            father_occupation='factory',
            other_family_members=[{'role': 'brother', 'occupation': 'other', 'name': 'Sample Name C'}])
        # Not in A: decided.
        cls.decided = make_application('awarded', income_working_members=['mother'],
                                       father_occupation='factory', mother_occupation='homemaker', **base)

    def test_the_buckets(self):
        text = _dry_run()
        b = sorted([self.swap.id, self.empty.id, self.retired.id])
        self.assertIn(f'B n=3 ids=[{",".join(map(str, b))}]', text)
        self.assertIn(f'C n=2 ids=[{",".join(map(str, sorted([self.swap.id, self.empty.id])))}]', text)
        self.assertIn(f'D n=2 ids=[{",".join(map(str, sorted([self.swap.id, self.empty.id])))}]', text)
        self.assertIn(f'E n=1 ids=[{self.swap.id}]', text)
        self.assertIn(f'F n=1 ids=[{self.empty.id}]', text)
        self.assertIn(f'G n=1 ids=[{self.retired.id}]', text)
        self.assertIn(f'H n=1 ids=[{self.str_case.id}]', text)
        self.assertIn(f'I n=2 ids=[{",".join(map(str, sorted([self.slip.id, self.ic.id])))}]', text)
        self.assertIn(f'J n=1 ids=[{self.slip.id}]', text)
        a_ids = [int(x) for x in _line(text, 'A n=').split('ids=[')[1].split(']')[0].split(',')]
        self.assertNotIn(self.decided.id, a_ids)
        self.assertIn(self.str_case.id, a_ids)

    def test_the_line_per_application(self):
        line = _line(_dry_run(), f'id={self.swap.id} ')
        for part in ('buckets=[C,D,E]', 'stored=[mother]', 'derived=[father]',
                     'owed_before=[mother]', 'owed_after=[father]', 'archived_papers=2',
                     'asks_before=[', 'asks_after=[', 'income_verdict='):
            self.assertIn(part, line)

    def test_it_writes_nothing(self):
        def snapshot():
            return (list(ScholarshipApplication.objects.order_by('id').values()),
                    list(ResolutionItem.objects.order_by('id').values()),
                    list(self.swap.documents.model.objects.order_by('id').values()))
        before = snapshot()
        _dry_run()
        self.assertEqual(snapshot(), before)

    def test_no_personal_data_is_printed(self):
        text = _dry_run()
        self.assertNotIn('Sample Name', text)
        for app in (self.swap, self.empty, self.retired, self.str_case):
            p = app.profile
            for value in (p.name, p.nric, getattr(p, 'contact_email', ''), getattr(p, 'contact_phone', ''),
                          app.notify_email):
                if value:
                    self.assertNotIn(str(value), text)

    def test_ids_narrow_the_run_and_bad_ids_are_refused(self):
        text = _dry_run('--ids', str(self.retired.id))
        self.assertIn(f'A n=1 ids=[{self.retired.id}]', text)
        self.assertIn('C n=0 ids=[]', text)
        with self.assertRaises(CommandError):
            _dry_run('--ids', 'x')

    def test_open_income_asks_are_counted_per_code(self):
        ResolutionItem.objects.create(application=self.swap, source='check2', code='father_status_unknown',
                                      fact='income', kind='clarify', params={})
        self.assertIn(f'K father_status_unknown n=1 ids=[{self.swap.id}]', _dry_run())


@override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
class TestTheQuietSync(c2._Base):
    """The c2 base case has standing device + transport clarify gaps, so a sync raises asks."""

    def _stamp(self):
        self.app.query_raised_notified_at = timezone.now()
        self.app.save(update_fields=['query_raised_notified_at'])

    def test_quiet_sync_raises_the_asks_but_keeps_the_stamp(self):
        self._stamp()
        with quiet_sync():
            sync_check2_queries(self.app)
        self.assertFalse(_QUIET.get())
        self.assertTrue(self.app.resolution_items.filter(source='check2', status='open').exists())
        self.app.refresh_from_db()
        self.assertIsNotNone(self.app.query_raised_notified_at)

    def test_the_command_counts_without_apply_and_syncs_quietly_with_it(self):
        self._stamp()
        out = StringIO()
        call_command('family_quiet_sync', '--ids', str(self.app.id), stdout=out)
        self.assertIn('Would sync 1 applications', out.getvalue())
        self.assertFalse(self.app.resolution_items.filter(source='check2').exists())
        call_command('family_quiet_sync', '--apply', '--ids', str(self.app.id), stdout=StringIO())
        self.assertTrue(self.app.resolution_items.filter(source='check2', status='open').exists())
        self.app.refresh_from_db()
        self.assertIsNotNone(self.app.query_raised_notified_at)
