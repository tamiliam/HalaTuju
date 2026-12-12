"""Family list P2: the read-only dry run (``family_earners_dry_run``) and the quiet first sync
(``check2_queries.quiet_sync`` and ``family_quiet_sync``). Invented data only."""
import contextlib
from datetime import datetime, timedelta, timezone as _tz
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import family_asks, income_engine
from apps.scholarship.check2_queries import _QUIET, quiet_sync, sync_check2_queries
from apps.scholarship.check2_specs import _MEMBER_PROOF_CODE
from apps.scholarship.management.commands import family_earners_dry_run as dry_run_cmd
from apps.scholarship.models import ResolutionItem, ScholarshipApplication
from apps.scholarship.tests import test_check2_queries as c2
from apps.scholarship.tests.factories import create_document, make_application
from apps.scholarship.tests.package_patch import patch_engine
from apps.scholarship.tests.test_family_old_ticks_kept import complete_salary_case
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
        # B, C, E: a retired father on a pension is on the list like any earner (owner ruling 8 Dec
        # 2026; "Retired, gets a pension" since the job-list split of 9 Dec 2026). Only the working
        # mother is ticked, so on this NEW case (the suite pins the "old b" cut-off far in the past)
        # the father joins the list. Not G: G counts a plain retired or unable member on the list,
        # which only an old case can have. An OLD case: TestTheDryRunForOldB.
        cls.pension = make_application('interviewing', income_working_members=['mother'],
                                       father_occupation='retired_pension', mother_occupation='clerk',
                                       **base)
        # B only: the same shape with a plain retired father (no pension). On a new case he is not an
        # earner (job-list split), so the list is the ticked mother: no change, no G.
        cls.plain_retired = make_application('interviewing', income_working_members=['mother'],
                                             father_occupation='retired', mother_occupation='clerk',
                                             **base)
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
        b = sorted([self.swap.id, self.empty.id, self.pension.id, self.plain_retired.id])
        self.assertIn(f'B n=4 ids=[{",".join(map(str, b))}]', text)
        c = sorted([self.swap.id, self.empty.id, self.pension.id])
        self.assertIn(f'C n=3 ids=[{",".join(map(str, c))}]', text)
        self.assertIn(f'D n=2 ids=[{",".join(map(str, sorted([self.swap.id, self.empty.id])))}]', text)
        self.assertIn(f'E n=2 ids=[{",".join(map(str, sorted([self.swap.id, self.pension.id])))}]', text)
        self.assertIn(f'F n=1 ids=[{self.empty.id}]', text)
        self.assertIn('G n=0 ids=[]', text)                  # new cases only: G is an old-case bucket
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

    def test_a_plain_retired_father_on_a_new_case_changes_nothing(self):
        line = _line(_dry_run(), f'id={self.plain_retired.id} ')
        for part in ('buckets=[]', 'stored=[mother]', 'derived=[mother]', 'owed_before=[mother]',
                     'owed_after=[mother]', 'archived_papers=0'):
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
        for app in (self.swap, self.empty, self.pension, self.plain_retired, self.str_case):
            p = app.profile
            for value in (p.name, p.nric, getattr(p, 'contact_email', ''), getattr(p, 'contact_phone', ''),
                          app.notify_email):
                if value:
                    self.assertNotIn(str(value), text)

    def test_ids_narrow_the_run_and_bad_ids_are_refused(self):
        text = _dry_run('--ids', str(self.pension.id))
        self.assertIn(f'A n=1 ids=[{self.pension.id}]', text)
        self.assertIn(f'C n=1 ids=[{self.pension.id}]', text)
        self.assertIn('D n=0 ids=[]', text)
        with self.assertRaises(CommandError):
            _dry_run('--ids', 'x')

    def test_open_income_asks_are_counted_per_code(self):
        ResolutionItem.objects.create(application=self.swap, source='check2', code='father_status_unknown',
                                      fact='income', kind='clarify', params={})
        self.assertIn(f'K father_status_unknown n=1 ids=[{self.swap.id}]', _dry_run())


_CUT = datetime(2026, 12, 8, 4, 0, 0, tzinfo=_tz.utc)


class TestTheDryRunForOldB(TestCase):
    """Owner ruling "old b" (8 Dec 2026): buckets L, M (old cases kept as on live), N (a new student
    ticket that is not a family ask) and O, P (drafts: the submit blockers before and after). The
    cut-off is patched between the old and the new cases. Every case has a retired father: a plain
    retired one on the old cases, one on a pension on the new case and the drafts (since the
    job-list split of 9 Dec 2026 a plain retired father is not an earner on a new case or a draft;
    the two plain twins pin that). All but the covered draft have a working mother, ticked."""

    @classmethod
    def setUpTestData(cls):
        def case(when, stage='profile_complete', mother_papers=True, **kw):
            fields = dict(income_route='salary', income_working_members=['mother'],
                          father_name='Sample Name A', father_occupation='retired',
                          mother_name='Sample Name B', mother_occupation='clerk')
            fields.update(kw)
            app = make_application(stage, **fields)
            ScholarshipApplication.objects.filter(pk=app.pk).update(profile_completed_at=when)
            if mother_papers:
                for doc_type in ('parent_ic', 'salary_slip'):
                    create_document(app, doc_type, storage_path=f'o/{doc_type}/{app.id}',
                                    household_member='mother', vision_name='Sample Name B',
                                    vision_run_at=_CUT)
            return app
        old, new = _CUT - timedelta(days=2), _CUT + timedelta(hours=1)
        cls.old_kept = case(old)                                    # L
        cls.old_paper = case(old)                                   # L, M: his payslip
        create_document(cls.old_paper, 'salary_slip', storage_path='o/f', household_member='father')
        cls.old_ticked = case(old, income_working_members=['father', 'mother'])     # G: named
        # N: his IC is now asked. Not G: a pensioner is an ordinary earner.
        cls.new = case(new, father_occupation='retired_pension')
        # Neither G nor N: a plain retired father on a new case is not an earner.
        cls.new_plain = case(new)
        # O, P: a draft with no complete earner; the card holds it before and after.
        cls.draft = case(None, stage='shortlisted', mother_papers=False,
                         father_occupation='retired_pension')
        # Not O: the same draft with a plain retired father lists the mother only, as before.
        cls.draft_plain = case(None, stage='shortlisted', mother_papers=False)
        # O only: a draft whose working brother's cluster is complete (one clean cluster is enough
        # to submit; his IC reads as linked in the draft tests), so the gate is covered. Mother at
        # home, brother ticked, retired father on a pension.
        cls.draft_ok = complete_salary_case(None, stage='shortlisted', father='retired_pension')

    def _text(self, linked=False):
        """``linked``: every IC and payslip read links to the student (the pattern of
        ``test_one_clean_cluster.py``), so the covered draft's brother is one clean cluster."""
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(family_asks, 'FAMILY_TICKS_KEPT_BEFORE', _CUT))
            if linked:
                # The real check always returns the earner's ``member`` (the card code reads it), so the
                # stand-in does too: the document's own household_member.
                stack.enter_context(patch_engine(
                    income_engine, 'student_income_ic_check',
                    side_effect=lambda doc, proof=None: {
                        'member': (getattr(doc, 'household_member', '') or '').strip(),
                        'readable': True, 'name_status': 'match'}))
                stack.enter_context(patch_engine(income_engine, 'student_income_proof_check',
                                                 return_value={'name_status': 'match',
                                                               'nric_status': 'match'}))
            return _dry_run()

    def _ids(self, *apps):
        return ','.join(str(a.id) for a in sorted(apps, key=lambda a: a.id))

    def test_the_old_b_buckets(self):
        text = self._text()
        self.assertIn(f'L n=2 ids=[{self._ids(self.old_kept, self.old_paper)}]', text)
        self.assertIn(f'M n=1 ids=[{self.old_paper.id}]', text)
        # G: only the old case whose live ticks name the plain retired father (job-list split)
        self.assertIn(f'G n=1 ids=[{self.old_ticked.id}]', text)
        self.assertIn('(owner ruling old b)', _line(text, 'L n='))

    def test_a_plain_retired_father_on_a_new_case_or_a_draft_changes_nothing(self):
        text = self._text()
        for app in (self.new_plain, self.draft_plain):
            line = _line(text, f'id={app.id} ')
            for part in ('buckets=[]', 'stored=[mother]', 'derived=[mother]'):
                self.assertIn(part, line)
            self.assertNotIn(f'O id={app.id} ', text)
            self.assertNotIn(f'N id={app.id} ', text)

    def test_an_old_kept_case_reads_as_before(self):
        line = _line(self._text(), f'id={self.old_kept.id} ')
        for part in ('buckets=[]', 'stored=[mother]', 'derived=[mother]'):
            self.assertIn(part, line)
        before = line.split('tickets_before=')[1].split(' ')[0]
        self.assertIn(f'tickets_after={before}', line)

    def test_a_new_student_ticket_is_counted_with_its_codes(self):
        text = self._text()
        self.assertIn(f'N n=1 ids=[{self.new.id}]', text)
        line = _line(text, f'N id={self.new.id} ')
        self.assertIn('earner_ic_missing', line)
        self.assertNotIn(_FAMILY_ASK, line)
        self.assertIn('earner_ic_missing', _line(text, f'id={self.new.id} ').split('tickets_after=')[1])

    def test_n_counts_interviewing_and_interviewed_cases_too(self):
        """Review round 2 (SHOULD-FIX 2): an old case at interview or awaiting QC whose working
        father (not ticked, no papers) joins the list gets a new ticket, and N counts it."""
        old = _CUT - timedelta(days=2)
        apps = []
        for stage, extra in (('interviewing', {}), ('awaiting_qc', {'outcome': 'recommend'})):
            app = make_application(stage, income_route='salary', income_working_members=['mother'],
                                   father_name='Sample Name A', father_occupation='driver',
                                   mother_name='Sample Name B', mother_occupation='clerk', **extra)
            ScholarshipApplication.objects.filter(pk=app.pk).update(profile_completed_at=old)
            for doc_type in ('parent_ic', 'salary_slip'):
                create_document(app, doc_type, storage_path=f'n/{doc_type}/{app.id}',
                                household_member='mother', vision_name='Sample Name B', vision_run_at=_CUT)
            apps.append(ScholarshipApplication.objects.get(pk=app.pk))
        self.assertEqual(sorted(a.status for a in apps), ['interviewed', 'interviewing'])
        with mock.patch.object(family_asks, 'FAMILY_TICKS_KEPT_BEFORE', _CUT):
            text = _dry_run('--ids', self._ids(*apps))
        self.assertIn(f'N n=2 ids=[{self._ids(*apps)}]', text)
        for app in apps:
            self.assertIn('earner_ic_missing', _line(text, f'N id={app.id} '))
        self.assertIn('interviewing or interviewed', _line(text, 'N n='))

    def test_the_drafts_submit_blockers_before_and_after(self):
        text = self._text(linked=True)
        self.assertIn(f'O n=2 ids=[{self._ids(self.draft, self.draft_ok)}]', text)
        # The codes are the Income card's (request #90 Sprint 3): one good earner is enough before submit, so
        # an extra earner on the list never adds a code (P stays empty) and no code names a member.
        self.assertIn('P n=0 ids=[]', text)
        line = _line(text, f'O id={self.draft.id} ')
        before = line.split('blockers_before=[')[1].split(']')[0].split(',')
        after = line.split('blockers_after=[')[1].split(']')[0].split(',')
        self.assertIn('earners_before=[mother] earners_after=[father,mother]', line)
        self.assertEqual(before, ['income_unverifiable'])
        self.assertEqual(after, before)

    def test_a_covered_gate_gains_no_blocker(self):
        line = _line(self._text(linked=True), f'O id={self.draft_ok.id} ')
        self.assertIn('earners_before=[brother] earners_after=[father,brother]', line)
        before = line.split('blockers_before=')[1].split(' ')[0]
        self.assertTrue(line.endswith(f'blockers_after={before}'))

    def test_no_personal_data_is_printed(self):
        text = self._text()
        self.assertNotIn('Sample Name', text)
        for app in (self.old_kept, self.old_paper, self.old_ticked, self.new, self.new_plain, self.draft,
                    self.draft_plain, self.draft_ok):
            p = app.profile
            for value in (p.name, p.nric, getattr(p, 'contact_email', ''), getattr(p, 'contact_phone', ''),
                          app.notify_email):
                if value:
                    self.assertNotIn(str(value), text)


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
