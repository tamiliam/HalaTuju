"""Family list P2: the read-only dry run (``family_earners_dry_run``) and the quiet first sync
(``check2_queries.quiet_sync`` and ``family_quiet_sync``). Invented data only."""
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.check2_queries import _QUIET, quiet_sync, sync_check2_queries
from apps.scholarship.check2_specs import _MEMBER_PROOF_CODE
from apps.scholarship.management.commands import family_earners_dry_run as dry_run_cmd
from apps.scholarship.models import ResolutionItem, ScholarshipApplication
from apps.scholarship.tests import test_check2_queries as c2
from apps.scholarship.tests.factories import create_document, make_application
from apps.scholarship.tests.test_family_quiet_asks import only_these_asks

_FAMILY_ASK = 'declared_income_evidence_missing'     # the narrowed set's one code (review round 2)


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
        # B, G: a retired father is on the list like any earner (owner ruling 8 Dec 2026); the
        # ticks already match the retired father and the working mother.
        cls.retired = make_application('interviewing', income_working_members=['father', 'mother'],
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
        """Review round 1: PROVE the rollback. A reader inside the run writes a row (as a reader
        written by mistake would); after the command the row is as it was."""
        def snapshot():
            return (list(ScholarshipApplication.objects.order_by('id').values()),
                    list(ResolutionItem.objects.order_by('id').values()),
                    list(self.swap.documents.model.objects.order_by('id').values()))
        real = dry_run_cmd._sibling_on_other
        wrote = []

        def a_reader_that_writes(app):
            wrote.append(ScholarshipApplication.objects.filter(pk=self.swap.pk)
                         .update(father_occupation='zz-changed'))
            return real(app)
        before = snapshot()
        with mock.patch.object(dry_run_cmd, '_sibling_on_other', side_effect=a_reader_that_writes):
            _dry_run()
        self.assertTrue(wrote and all(n == 1 for n in wrote))           # the write really happened
        self.assertEqual(ScholarshipApplication.objects.get(pk=self.swap.pk).father_occupation, 'factory')
        self.assertEqual(snapshot(), before)

    def test_the_stored_ticks_print_roles_only(self):
        """Review round 1: a free-text word in the stored ticks is never printed."""
        odd = make_application('interviewing', income_route='salary',
                               income_working_members=['mother', 'Sample Name D'],
                               father_name='Sample Name A', father_occupation='factory',
                               mother_name='Sample Name B', mother_occupation='homemaker')
        text = _dry_run('--ids', str(odd.id))
        self.assertIn('stored=[mother]', _line(text, f'id={odd.id} '))
        self.assertNotIn('Sample Name', text)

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
    """The c2 base case has standing device + transport clarify gaps (NOT family asks), so a plain
    sync raises non-family asks. Review round 1: the quiet pass quiets FAMILY asks only."""

    def _stamp(self):
        self.app.query_raised_notified_at = timezone.now()
        self.app.save(update_fields=['query_raised_notified_at'])

    def test_quiet_sync_raises_the_asks_and_a_non_family_ask_still_clears_the_stamp(self):
        # was: test_quiet_sync_raises_the_asks_but_keeps_the_stamp (the old "quiets everything")
        self._stamp()
        with quiet_sync():
            sync_check2_queries(self.app)
        self.assertFalse(_QUIET.get())
        self.assertTrue(self.app.resolution_items.filter(source='check2', status='open').exists())
        self.app.refresh_from_db()
        self.assertIsNone(self.app.query_raised_notified_at)

    def test_the_command_quiets_only_family_asks_and_prints_the_cleared_stamps(self):
        """Was: test_the_command_counts_without_apply_and_quiets_only_family_asks_with_it (and before
        that test_the_command_counts_without_apply_and_syncs_quietly_with_it). Review round 2: the
        family ask is the narrowed set's one code, and --apply prints the rows really synced and the
        notify stamps it cleared, as ids."""
        self._stamp()
        out = StringIO()
        call_command('family_quiet_sync', '--ids', str(self.app.id), stdout=out)
        self.assertIn('Would sync 1 applications', out.getvalue())
        self.assertFalse(self.app.resolution_items.filter(source='check2').exists())
        out = StringIO()
        with only_these_asks(family=[_FAMILY_ASK]):
            call_command('family_quiet_sync', '--apply', '--ids', str(self.app.id), stdout=out)
        self.assertTrue(self.app.resolution_items.filter(code=_FAMILY_ASK, status='open').exists())
        self.assertIn(f'Synced 1 applications quietly; ids={self.app.id}\n', out.getvalue())
        self.assertIn('Cleared 0 notify stamps; ids=\n', out.getvalue())
        self.app.refresh_from_db()
        self.assertIsNotNone(self.app.query_raised_notified_at)        # a family ask alone: quiet
        out = StringIO()
        call_command('family_quiet_sync', '--apply', '--ids', str(self.app.id), stdout=out)
        self.app.refresh_from_db()
        self.assertIsNone(self.app.query_raised_notified_at)           # device + transport: news
        self.assertIn(f'Cleared 1 notify stamps; ids={self.app.id}\n', out.getvalue())

    def test_a_non_family_ask_clears_the_stamp_and_is_counted(self):
        """New in review round 2: a member's income proof is no longer a family ask, so --apply
        clears the stamp for it and counts it."""
        self._stamp()
        out = StringIO()
        with only_these_asks(family=[_MEMBER_PROOF_CODE['father']]):
            call_command('family_quiet_sync', '--apply', '--ids', str(self.app.id), stdout=out)
        self.app.refresh_from_db()
        self.assertIsNone(self.app.query_raised_notified_at)
        self.assertIn(f'Cleared 1 notify stamps; ids={self.app.id}\n', out.getvalue())

    def test_an_unstamped_row_is_not_counted_as_cleared(self):
        """New in review round 2: a row the sweep never stamped has nothing to clear."""
        out = StringIO()
        call_command('family_quiet_sync', '--apply', '--ids', str(self.app.id), stdout=out)
        self.assertIn('Synced 1 applications', out.getvalue())
        self.assertIn('Cleared 0 notify stamps; ids=\n', out.getvalue())

    def test_the_command_skips_a_decided_case(self):
        self._stamp()
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(status='awarded')
        out = StringIO()
        call_command('family_quiet_sync', '--apply', '--ids', str(self.app.id), stdout=out)
        self.assertIn('Synced 0 applications', out.getvalue())
        self.assertIn('Cleared 0 notify stamps; ids=\n', out.getvalue())
        self.assertFalse(self.app.resolution_items.filter(source='check2').exists())
        self.app.refresh_from_db()
        self.assertIsNotNone(self.app.query_raised_notified_at)
