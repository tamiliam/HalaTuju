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
from apps.scholarship.tests.test_family_quiet_asks import only_these_asks

_LIVE_AT = 'apps.scholarship.family_asks.FAMILY_EARNERS_LIVE_AT'
_FAMILY = 'declared_income_evidence_missing'
_SEND = 'apps.scholarship.emails.send_query_raised_email'


def _run(*args):
    out = StringIO()
    call_command('family_quiet_sync', '--catch-up', *args, stdout=out)
    return out.getvalue()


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
        app = ScholarshipApplication.objects.create(
            cohort=self.cohort, profile=profile, status='profile_complete',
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
            self.assertEqual(text, f'Would catch up 1 applications (no --apply: nothing written); ids={old.id}\n')
            self.assertEqual(self._row(old), (self.told, None))
            text = _run('--apply')
        self.assertEqual(
            text, f'Caught up 1 applications (notify stamp cleared, catch-up stamped); ids={old.id}\n')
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

    def test_a_decided_or_later_case_is_not_selected(self):
        """Only the statuses the hourly sweep emails (profile_complete, interviewing) are in."""
        cases = [self._case(n, status=s) for n, s in (('A', 'awarded'), ('B', 'rejected'),
                                                       ('C', 'recommended'), ('D', 'interviewed'))]
        keep = self._case('E', status='interviewing')
        with self._after_the_line():
            self.assertEqual(_run('--apply'), 'Caught up 1 applications (notify stamp cleared, '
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
        self.assertEqual(texts[1], 'Caught up 2 applications (notify stamp cleared, catch-up stamped); '
                                   f'ids={a.id},{b.id}\n')
        for text in texts:
            self.assertNotIn('Sample Name', text)
            self.assertNotIn('@', text)

    def test_ids_narrow_the_catch_up_and_bad_ids_are_refused(self):
        a, b = self._case('A'), self._case('B')
        with self._after_the_line():
            self.assertEqual(_run('--ids', str(b.id)),
                             f'Would catch up 1 applications (no --apply: nothing written); ids={b.id}\n')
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
