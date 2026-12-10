"""Family list P2, review round 3 must-fix (owner ruling A): the day-7 catch-up
(``family_catch_up.py`` and ``family_quiet_sync --catch-up``).

For 7 days after go-live a family ask newly raised on an OLD case sends no email (the raise keeps the
notify stamp). On or after the day-7 line the catch-up clears the stamp ONCE per old case whose family
ask is still open, and stamps ``family_catch_up_at``; the next hourly sweep sends the normal email.

Every test sets ``FAMILY_EARNERS_LIVE_AT`` itself (``conftest.py`` pins it far in the past).
Invented data only."""
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses.models import StudentProfile
from apps.scholarship import family_catch_up
from apps.scholarship.family_asks import FAMILY_QUIET_DAYS
from apps.scholarship.models import ResolutionItem, ScholarshipApplication, ScholarshipCohort
from apps.scholarship.services import send_due_query_emails
from apps.scholarship.tests.factories import make_application
from apps.scholarship.tests.test_family_quiet_asks import only_these_asks

_LIVE_AT = 'apps.scholarship.family_asks.FAMILY_EARNERS_LIVE_AT'
_FAMILY = 'declared_income_evidence_missing'
_SEND = 'apps.scholarship.emails.send_query_raised_email'
#: Review round 4, M1: every run opens with what the switch reads in this process.
ON = 'Student query switch CHECK2_STUDENT_QUERIES_ENABLED reads ON in this process.\n'
OFF = 'Student query switch CHECK2_STUDENT_QUERIES_ENABLED reads OFF in this process.\n'


def _run(*args):
    out = StringIO()
    call_command('family_quiet_sync', '--catch-up', *args, stdout=out)
    return out.getvalue()


def _split(new=(), old=()):
    """The dry run's two go-live lines (review round 4, S1), ids only."""
    return (f'Of these, {len(new)} have a family ask first raised on or after go-live (most likely no '
            f'email of its own yet); ids={",".join(map(str, new))}\n'
            f'and {len(old)} have only family asks first raised before go-live (emailed the normal way '
            'then, OR re-opened silently in the quiet days with no email; the code cannot tell these '
            f'apart, so leaving them out with --ids can miss an email); ids={",".join(map(str, old))}\n')


@override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code='cu', name='Sample Programme', year=2026)

    def setUp(self):
        self.now = timezone.now()
        self.told = self.now - timedelta(days=12)          # the first email, long before go-live

    def _case(self, n, *, submitted_days_ago=20, status='profile_complete', told=True, ask='open'):
        profile = StudentProfile.objects.create(
            supabase_user_id=f'cu-{self.id()}-{n}', name=f'Sample Name {n}',
            contact_email=f'sample-{n}@example.invalid')
        app = make_application(
            'profile_complete', cohort=self.cohort, student=profile, status='profile_complete',
            profile_completed_at=self.now - timedelta(days=submitted_days_ago),
            notify_email=f'sample-{n}@example.invalid',
            query_raised_notified_at=self.told if told else None)
        if status != 'profile_complete':
            ScholarshipApplication.objects.filter(pk=app.pk).update(status=status)
        if ask:
            ResolutionItem.objects.create(
                application=app, source='check2', code=_FAMILY, fact='income', kind='doc',
                doc_type='income_support_doc', status=ask)
        return app

    def _after_the_line(self):
        """Go-live was 8 days ago: the day-7 line passed a day ago."""
        return mock.patch(_LIVE_AT, self.now - timedelta(days=8))

    def _row(self, app):
        return ScholarshipApplication.objects.values_list(
            'query_raised_notified_at', 'family_catch_up_at').get(pk=app.pk)


class TestTheDaySevenLine(_Base):
    def test_one_day_before_the_line_nobody_is_selected_and_apply_writes_nothing(self):
        old = self._case('A')
        with mock.patch(_LIVE_AT, self.now - timedelta(days=6)):
            self.assertEqual(family_catch_up.catch_up_candidates(), (family_catch_up.NOT_YET, []))
            text = _run('--apply')
        self.assertIn('is not reached yet. Nobody is selected; nothing written.', text)
        self.assertEqual(self._row(old), (self.told, None))

    def test_just_before_and_at_the_line(self):
        old = self._case('A', submitted_days_ago=40)
        # Review round 4, S2: the last email must be before this test's line (go-live 30 days ago).
        ScholarshipApplication.objects.filter(pk=old.pk).update(
            query_raised_notified_at=self.now - timedelta(days=35))
        with mock.patch(_LIVE_AT, self.now - timedelta(days=30)):
            line = family_catch_up.day_seven_line()
            self.assertEqual(line, self.now - timedelta(days=30) + FAMILY_QUIET_DAYS)
            reason, _ = family_catch_up.catch_up_candidates(now=line - timedelta(microseconds=1))
            self.assertEqual(reason, family_catch_up.NOT_YET)
            reason, apps = family_catch_up.catch_up_candidates(now=line)
        self.assertIsNone(reason)
        self.assertEqual([a.id for a in apps], [old.id])


class TestTheCatchUp(_Base):
    def test_after_the_line_the_old_case_is_selected_dry_run_writes_nothing_apply_writes(self):
        old = self._case('A')
        with self._after_the_line():
            text = _run()
            self.assertEqual(text, ON + f'Would catch up 1 applications (no --apply: nothing written); '
                                        f'ids={old.id}\n' + _split(new=[old.id]))
            self.assertEqual(self._row(old), (self.told, None))
            text = _run('--apply')
        self.assertEqual(
            text, ON + f'Caught up 1 applications (notify stamp cleared, catch-up stamped); ids={old.id}\n')
        notified, stamp = self._row(old)
        self.assertIsNone(notified)
        self.assertIsNotNone(stamp)

    def test_end_to_end_exactly_one_email_and_never_a_second(self):
        old = self._case('A')
        with self._after_the_line(), only_these_asks(family=[_FAMILY]), mock.patch(_SEND) as send:
            self.assertEqual(send_due_query_emails(now=timezone.now())['sent'], 0)   # silent so far
            _run('--apply')
            stamp = self._row(old)[1]
            self.assertEqual(send_due_query_emails(now=timezone.now())['sent'], 1)
            self.assertEqual(send.call_count, 1)
            self.assertEqual(send.call_args.kwargs['to_email'], 'sample-A@example.invalid')
            self.assertEqual(send.call_args.kwargs['n_queries'], 1)
            self.assertIsNotNone(self._row(old)[0])                                # the sweep stamped
            self.assertIn('Caught up 0 applications', _run('--apply'))
            self.assertEqual(send_due_query_emails(now=timezone.now())['sent'], 0)
        self.assertEqual(send.call_count, 1)
        self.assertEqual(self._row(old)[1], stamp)

    def test_a_stamped_case_is_never_caught_up_again_even_when_the_ask_is_raised_again(self):
        old = self._case('A')
        with self._after_the_line():
            _run('--apply')
            stamp = self._row(old)[1]
            ScholarshipApplication.objects.filter(pk=old.pk).update(query_raised_notified_at=self.now)
            item = old.resolution_items.get(code=_FAMILY)
            item.status = 'resolved'
            item.save(update_fields=['status'])
            item.status = 'open'
            item.save(update_fields=['status'])
            self.assertIn('Would catch up 0 applications', _run())
            _run('--apply')
        self.assertEqual(self._row(old), (self.now, stamp))

    def test_a_caught_up_case_with_an_old_notify_stamp_is_never_selected_again(self):
        """Review round 5: rule (d) on its own. Everything else says "candidate" (old case, open family
        ask, notify stamp before the line); only ``family_catch_up_at`` keeps her out."""
        old = self._case('A')
        earlier = self.now - timedelta(hours=3)
        ScholarshipApplication.objects.filter(pk=old.pk).update(family_catch_up_at=earlier)
        with self._after_the_line():
            self.assertEqual(family_catch_up.catch_up_candidates(), (None, []))
            self.assertIn('Would catch up 0 applications', _run())
            self.assertIn('Caught up 0 applications', _run('--apply'))
        self.assertEqual(self._row(old), (self.told, earlier))

    def test_an_answered_ask_is_not_selected(self):
        for n, status in (('A', 'resolved'), ('B', 'waived')):
            with self.subTest(status=status):
                case = self._case(n, ask=status)
                with self._after_the_line(), only_these_asks(family=[_FAMILY]), mock.patch(_SEND) as send:
                    self.assertIn('Caught up 0 applications', _run('--apply'))
                    send_due_query_emails(now=timezone.now())
                send.assert_not_called()
                self.assertEqual(self._row(case), (self.told, None))

    def test_a_case_with_no_family_ask_is_not_selected(self):
        case = self._case('A', ask=None)
        ResolutionItem.objects.create(application=case, source='check2', code='device_status_unknown',
                                      fact='need', kind='clarify')
        with self._after_the_line():
            self.assertIn('Caught up 0 applications', _run('--apply'))
        self.assertEqual(self._row(case), (self.told, None))

    def test_a_hidden_family_row_is_not_selected(self):
        """Only an ask the student can see (the list the email counts) brings her in."""
        case = self._case('A', ask=None)
        ResolutionItem.objects.create(application=case, source='check2', code=_FAMILY, fact='income',
                                      kind='human')
        with self._after_the_line():
            self.assertIn('Caught up 0 applications', _run('--apply'))
        self.assertEqual(self._row(case), (self.told, None))

    def test_a_new_case_is_not_selected(self):
        live = self.now - timedelta(days=8)
        at_live = self._case('A', submitted_days_ago=8)
        after = self._case('B', submitted_days_ago=7)
        ScholarshipApplication.objects.filter(pk=at_live.pk).update(profile_completed_at=live)
        with self._after_the_line():
            self.assertIn('Caught up 0 applications', _run('--apply'))
        for case in (at_live, after):
            self.assertEqual(self._row(case), (self.told, None))

    def test_an_old_case_re_submitted_after_go_live_is_selected(self):
        """Post-review check (lead ruling A, 9 Dec 2026): rule (a) reads the FIRST submit date, as
        ``family_asks.family_raise_is_silent`` does. An old case sent back by the student's own edit
        and re-submitted after go-live has a submit stamp after go-live; its family ask was silent
        in the quiet days, so the catch-up must pick it up. A case FIRST sent after go-live, with
        the same submit stamp, stays out."""
        again = self._case('A', submitted_days_ago=7)       # go-live is 8 days ago: stamp after it
        new = self._case('B', submitted_days_ago=7)
        ScholarshipApplication.objects.filter(pk=again.pk).update(
            first_submitted_at=self.now - timedelta(days=20))
        ScholarshipApplication.objects.filter(pk=new.pk).update(
            first_submitted_at=self.now - timedelta(days=7))
        with self._after_the_line():
            reason, apps = family_catch_up.catch_up_candidates()
            self.assertEqual((reason, [a.id for a in apps]), (None, [again.id]))
            self.assertEqual(_run('--apply'), ON + 'Caught up 1 applications (notify stamp cleared, '
                                                   f'catch-up stamped); ids={again.id}\n')
        self.assertIsNone(self._row(again)[0])
        self.assertIsNotNone(self._row(again)[1])
        self.assertEqual(self._row(new), (self.told, None))

    def test_a_decided_or_later_case_is_not_selected(self):
        """Only the statuses the hourly sweep emails (profile_complete, interviewing) are in."""
        cases = [self._case(n, status=s) for n, s in (('A', 'awarded'), ('B', 'rejected'),
                                                       ('C', 'recommended'), ('D', 'interviewed'))]
        keep = self._case('E', status='interviewing')
        with self._after_the_line():
            self.assertEqual(_run('--apply'), ON + 'Caught up 1 applications (notify stamp cleared, '
                                                   f'catch-up stamped); ids={keep.id}\n')
        for case in cases:
            self.assertEqual(self._row(case), (self.told, None))

    def test_a_case_never_told_is_not_selected_and_not_stamped(self):
        case = self._case('A', told=False)
        with self._after_the_line(), only_these_asks(family=[_FAMILY]), mock.patch(_SEND) as send:
            self.assertIn('Caught up 0 applications', _run('--apply'))
            self.assertEqual(self._row(case), (None, None))
            self.assertEqual(send_due_query_emails(now=timezone.now())['sent'], 1)   # the sweep, as always
        self.assertEqual(send.call_count, 1)
        self.assertIsNone(self._row(case)[1])

    def test_no_reliable_raise_time_so_an_ask_older_than_the_email_still_goes(self):
        """Condition (f) compares no raise time: ``created_at`` does not move when a document ask is
        re-opened, so an ask created before the last email may have been raised again after it.
        When unclear, the email goes."""
        case = self._case('A')
        ResolutionItem.objects.filter(application=case).update(created_at=self.told - timedelta(days=1))
        with self._after_the_line():
            self.assertIn(f'ids={case.id}', _run())

    def test_the_switch_off_selects_nobody(self):
        case = self._case('A')
        with self._after_the_line(), override_settings(CHECK2_STUDENT_QUERIES_ENABLED=False):
            text = _run('--apply')
        self.assertIn('student query emails are switched off', text)
        self.assertEqual(self._row(case), (self.told, None))

    def test_a_stamp_before_the_line_is_selected_and_one_at_the_line_is_not(self):
        """Review round 4, S2: a stamp at or after the day-7 line means a normal email already went
        after the quiet ended, so the catch-up must not clear it."""
        before, at = self._case('A'), self._case('B')
        live = self.now - timedelta(days=8)
        line = live + FAMILY_QUIET_DAYS
        ScholarshipApplication.objects.filter(pk=before.pk).update(
            query_raised_notified_at=line - timedelta(microseconds=1))
        ScholarshipApplication.objects.filter(pk=at.pk).update(query_raised_notified_at=line)
        with mock.patch(_LIVE_AT, live):
            reason, apps = family_catch_up.catch_up_candidates()
            _run('--apply')
        self.assertIsNone(reason)
        self.assertEqual([a.id for a in apps], [before.id])
        self.assertEqual(self._row(at), (line, None))
        self.assertIsNone(self._row(before)[0])

    def test_only_a_case_inside_the_sweeps_due_window_is_selected(self):
        """Nit (review round 4): condition (e)'s due window is applied, at the selection's own time.
        The real org ceiling (6 hours) is always passed by an old case after the line, so the window
        is stood in by one 30 days long."""
        from django.db.models import Q
        inside, outside = self._case('A', submitted_days_ago=40), self._case('B', submitted_days_ago=20)
        seen = []

        def window(now):
            seen.append(now)
            return Q(profile_completed_at__lte=now - timedelta(days=30))
        with self._after_the_line(), mock.patch(
                'apps.scholarship.services.query_emails._query_email_due_window', side_effect=window):
            reason, apps = family_catch_up.catch_up_candidates(now=self.now)
        self.assertIsNone(reason)
        self.assertEqual([a.id for a in apps], [inside.id])
        self.assertEqual(seen, [self.now])
        self.assertNotIn(outside.id, [a.id for a in apps])


class TestTheSwitchLine(_Base):
    """Review round 4, M1: the release-decisions job does not carry the service's
    CHECK2_STUDENT_QUERIES_ENABLED. Every path says what it reads here; OFF is never called normal."""

    def _sync(self, *args):
        out = StringIO()
        call_command('family_quiet_sync', *args, stdout=out)
        return out.getvalue()

    def test_every_path_opens_with_the_switch_reading_on(self):
        case = self._case('A')
        with self._after_the_line():
            texts = [self._sync('--ids', str(case.id)), _run(), _run('--apply'),
                     self._sync('--apply', '--ids', str(case.id))]
        for text in texts:
            self.assertTrue(text.startswith(ON), text)
            self.assertNotIn('STOP', text)
            self.assertNotIn('WARNING', text)

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=False)
    def test_the_sync_with_the_switch_off_says_stop_and_its_apply_warns(self):
        """With ``--switch-off-ok`` (the service itself reads OFF) the apply runs and warns."""
        from apps.scholarship.management.commands import family_quiet_sync as cmd
        case = self._case('A', ask=None)
        dry = self._sync('--ids', str(case.id))
        self.assertEqual(dry, OFF + cmd.SWITCH_STOP + '\nWould sync 1 applications quietly '
                                                       '(no --apply: nothing written).\n')
        applied = self._sync('--apply', '--switch-off-ok', '--ids', str(case.id))
        self.assertTrue(applied.startswith(OFF + cmd.SWITCH_STOP + '\n'))
        self.assertIn(f'Synced 1 applications quietly; ids={case.id}\n', applied)
        self.assertTrue(applied.endswith(cmd.SYNC_OFF_WARNING + '\n'))
        for text in (dry, applied):
            self.assertIn('CHECK2_STUDENT_QUERIES_ENABLED=<service value>', text)
            self.assertNotIn('normal', text)

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=False)
    def test_the_sync_apply_with_the_switch_off_is_refused_before_it_syncs_anything(self):
        """Review round 5: with the switch OFF a non-family ask is raised without clearing its notify
        stamp, and a second run cannot repair it. So a plain ``--apply`` stops before the first sync."""
        from apps.scholarship.management.commands import family_quiet_sync as cmd
        case = self._case('A', ask=None)
        out = StringIO()
        with mock.patch('apps.scholarship.check2_queries.sync_check2_queries') as sync:
            with self.assertRaises(CommandError) as refused:
                call_command('family_quiet_sync', '--apply', '--ids', str(case.id), stdout=out)
        sync.assert_not_called()
        self.assertEqual(str(refused.exception), cmd.SYNC_OFF_REFUSED)
        self.assertEqual(out.getvalue(), OFF + cmd.SWITCH_STOP + '\n')
        self.assertNotIn('normal', cmd.SYNC_OFF_REFUSED)
        self.assertFalse(case.resolution_items.exists())
        self.assertEqual(self._row(case), (self.told, None))

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=False)
    def test_the_catch_up_with_the_switch_off_says_stop_and_its_apply_warns_and_writes_nothing(self):
        from apps.scholarship.management.commands import family_quiet_sync as cmd
        case = self._case('A')
        with self._after_the_line():
            dry, applied = _run(), _run('--apply')
        off = ('Catch-up: student query emails are switched off in this process '
               '(CHECK2_STUDENT_QUERIES_ENABLED). Nobody is selected; nothing written.\n')
        self.assertEqual(dry, OFF + cmd.SWITCH_STOP + '\n' + off)
        self.assertEqual(applied, OFF + cmd.SWITCH_STOP + '\n' + off + cmd.CATCH_UP_OFF_WARNING + '\n')
        for text in (dry, applied):
            self.assertNotIn('normal', text)
        self.assertEqual(self._row(case), (self.told, None))


class TestRoundFourGuards(_Base):
    def test_the_dry_run_splits_the_cases_by_go_live_and_both_still_go(self):
        """Review round 4, S1: there is no time that proves the normal email went after the ask's
        last raise, so both kinds are candidates; the dry run only counts them, ids only."""
        new, old = self._case('A'), self._case('B')
        live = self.now - timedelta(days=8)
        ResolutionItem.objects.filter(application=old).update(created_at=live - timedelta(microseconds=1))
        ResolutionItem.objects.filter(application=new).update(created_at=live)     # at go-live = new
        with mock.patch(_LIVE_AT, live):
            text = _run()
        self.assertEqual(text, ON + 'Would catch up 2 applications (no --apply: nothing written); '
                                    f'ids={new.id},{old.id}\n' + _split(new=[new.id], old=[old.id]))

    def test_a_row_changed_between_the_read_and_the_write_is_not_overwritten_or_counted(self):
        """Review round 4, S3: the write is conditional. A row another run already caught up (and the
        sweep then stamped again) keeps its stamps; a row whose notify stamp was cleared meanwhile
        is not stamped; only the row really written is counted. Review round 5: a row the hourly
        sweep stamped AGAIN meanwhile (a stamp at or after the day-7 line, not yet caught up) is not
        cleared either, so she gets no second email."""
        again, cleared, fine, swept = self._case('A'), self._case('B'), self._case('C'), self._case('D')
        earlier = self.now - timedelta(hours=2)
        real = family_catch_up.catch_up_candidates

        def racing(ids=(), now=None):
            found = real(ids, now)
            ScholarshipApplication.objects.filter(pk=again.pk).update(
                family_catch_up_at=earlier, query_raised_notified_at=self.now)
            ScholarshipApplication.objects.filter(pk=cleared.pk).update(query_raised_notified_at=None)
            ScholarshipApplication.objects.filter(pk=swept.pk).update(query_raised_notified_at=self.now)
            return found
        with self._after_the_line(), mock.patch.object(family_catch_up, 'catch_up_candidates',
                                                       side_effect=racing):
            text = _run('--apply')
        self.assertEqual(text, ON + 'Caught up 1 applications (notify stamp cleared, catch-up stamped); '
                                    f'ids={fine.id}\n')
        self.assertEqual(self._row(again), (self.now, earlier))
        self.assertEqual(self._row(cleared), (None, None))
        self.assertEqual(self._row(swept), (self.now, None))
        notified, stamp = self._row(fine)
        self.assertIsNone(notified)
        self.assertIsNotNone(stamp)

    def test_the_catch_up_does_not_sync(self):
        case = self._case('A', ask=None)
        with self._after_the_line(), mock.patch('apps.scholarship.check2_queries.sync_check2_queries') as sync:
            _run('--apply')
        sync.assert_not_called()
        self.assertFalse(case.resolution_items.exists())


class TestTheOutput(_Base):
    def test_ids_and_counts_only_never_a_name_or_an_email(self):
        a, b = self._case('A'), self._case('B')
        with self._after_the_line():
            texts = [_run(), _run('--apply'), _run()]
        self.assertEqual(texts[1], ON + 'Caught up 2 applications (notify stamp cleared, catch-up stamped); '
                                        f'ids={a.id},{b.id}\n')
        for text in texts:
            self.assertNotIn('Sample Name', text)
            self.assertNotIn('@', text)

    def test_ids_narrow_the_catch_up_and_bad_ids_are_refused(self):
        a, b = self._case('A'), self._case('B')
        with self._after_the_line():
            self.assertEqual(_run('--ids', str(b.id)),
                             ON + f'Would catch up 1 applications (no --apply: nothing written); ids={b.id}\n'
                             + _split(new=[b.id]))
            _run('--apply', '--ids', str(b.id))
        self.assertEqual(self._row(a), (self.told, None))
        self.assertIsNone(self._row(b)[0])
        with self.assertRaises(CommandError):
            _run('--ids', 'x')

    def test_without_catch_up_the_command_still_syncs(self):
        case = self._case('A', ask=None)
        out = StringIO()
        call_command('family_quiet_sync', '--ids', str(case.id), stdout=out)
        self.assertIn('Would sync 1 applications quietly', out.getvalue())
