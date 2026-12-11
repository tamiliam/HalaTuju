"""Request #74 (2026-12-10) - the "New on your cases" daily digest, which replaced the instant per-case email.

Pinned here:
  * WHEN: only from 08:00 Malaysia time, once a Malaysian day. The marker ('digest:new-document') is claimed
    BEFORE any send, so a same-day retry sends nothing; the next day sends only the rows made since. A run
    before 08:00 fails its health row (a wrong schedule), never the host's.
  * CATCH-UP (review round 1): a holder the cap, a failed send, a crash or a missing email address stopped
    gets everything since their last good send the next day (one email, at most 7 days back, the cap and
    the drop-off still applying); a holder who got theirs is never sent the same window twice.
  * WHAT: the holder's UNSEEN rows on cases they hold now, never at a drop-off status
    (`DIGEST_DROP_STATUSES`, which also takes the case off the bell count and the list mark); grouped by
    case; uploads vs explanations (a decline is an explanation). One email per holder, To = that holder.
  * Nothing new: no email. The cap (`NEW_DOCUMENT_EMAIL_DAILY_CAP`) counts the digest's meter rows.
  * Ids and counts only: no student name, no student text.
  * The chain: the digest runs after `results-overdue-flag` whether the host succeeds or fails, under its own
    health key, and never changes the host's result.
Synthetic data only.
"""
from datetime import datetime, timedelta
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import cron_health, new_document_digest as digest, optional_asks, staff_notifications
from apps.scholarship import system_health_store as store
from apps.scholarship.emails.new_document_mail import build_new_document_digest, counts_line
from apps.scholarship.models import (
    ResolutionItem, ScholarshipApplication, StaffNotification, SystemHealthStatus, UsageEvent,
)
from apps.scholarship.models.staff_notifications import NEW_DOCUMENT
from apps.scholarship.resolution import resolve_item
from apps.scholarship.tests.factories import make_admin, make_application, make_cohort, make_org, make_student
from apps.scholarship.views.cron import CronRunView


def _res(holders, sent, held=0, failed=0, no_email=0):
    return {'holders': holders, 'sent': sent, 'held': held, 'failed': failed, 'no_email': no_email}


def _myt(hour, minute=0, days=0):
    """Today (Malaysian date) at ``hour:minute`` Malaysia time, plus ``days``."""
    today = timezone.localtime(timezone.now(), digest.MYT).date()
    return datetime(today.year, today.month, today.day, hour, minute, tzinfo=digest.MYT) + timedelta(days=days)


@override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True, NEW_DOCUMENT_EMAIL_DAILY_CAP=40)
class _Base(TestCase):
    def setUp(self):
        store._since_seen = False
        self.org = make_org()
        self.cohort = make_cohort(owning_organisation=self.org)
        self.reviewer = make_admin('reviewer', owning_org=self.org, email='rev74d@example.test',
                                   first_seen_at=timezone.now())
        self.org_admin = make_admin('org_admin', owning_org=self.org, email='oa74d@example.test',
                                    first_seen_at=timezone.now())
        self.app = self._case()

    def _case(self, reviewer=None):
        return make_application('assigned', cohort=self.cohort, student=make_student(),
                                reviewer=reviewer or self.reviewer)

    def _item(self, app=None, kind='explanation'):
        app = app or self.app
        n = ResolutionItem.objects.filter(application=app).count() + 1
        doc = kind == 'doc'
        return ResolutionItem.objects.create(
            application=app, source='officer', code=f'officer_{n}', kind=kind,
            doc_type='salary_slip' if doc else '', params={'household_member': 'father'} if doc else {},
            prompt='Please send it', created_by='rev74d@example.test')

    def _answer(self, app=None, at=None, kind='explanation', text='My answer'):
        """A student's typed answer (or, for kind 'doc', an upload through the notice), made at ``at``."""
        item = self._item(app, kind)
        with self.captureOnCommitCallbacks(execute=True):
            if kind == 'doc':
                staff_notifications.student_answered(item.application, [item.pk])
            else:
                resolve_item(item, text=text, by='student')
        if at is not None:
            StaffNotification.objects.filter(kind=NEW_DOCUMENT, source_id=item.pk).update(created_at=at)
        return item

    def _run(self, now):
        return digest.send_daily(now=now)

    def _marker(self):
        row = SystemHealthStatus.objects.filter(key=digest.DIGEST_KEY).first()
        return row.data if row else None


class WhenTest(_Base):
    def test_before_eight_sends_nothing_and_claims_nothing(self):
        self._answer(at=_myt(7, 0))
        self.assertEqual(self._run(_myt(7, 59)), {'skipped': 'before_08_00'})
        self.assertEqual(len(mail.outbox), 0)
        self.assertIsNone(self._marker())

    def test_once_a_day_then_the_next_day_only_the_new_rows(self):
        first, second = self.app, self._case()
        self._answer(first, at=_myt(7, 0))
        result = self._run(_myt(8, 0))
        self.assertEqual(result, _res(1, 1))
        end = (_myt(8) - digest.END_LAG).isoformat()
        self.assertEqual(self._marker(), {'day': _myt(8).date().isoformat(), 'last_run_end': end, 'holder_end': {}})
        self.assertIn(f'Case #{first.pk}', mail.outbox[0].body)
        # A Scheduler retry, or a second run the same day, sends nothing, even with a new row.
        self._answer(second, at=_myt(9, 0))
        self.assertEqual(self._run(_myt(9, 30)), {'skipped': 'already_ran_today'})
        self.assertEqual(len(mail.outbox), 1)
        # Next day: only the row made since yesterday's run (the first case's row is still unseen, but old).
        self._run(_myt(8, 0, days=1))
        self.assertEqual(len(mail.outbox), 2)
        body = mail.outbox[1].body
        self.assertIn(f'Case #{second.pk}', body)
        self.assertNotIn(f'Case #{first.pk}', body)

    def test_the_first_run_ever_looks_back_24_hours(self):
        old, recent = self.app, self._case()
        self._answer(old, at=_myt(7, 0, days=-1))      # 25 h before 08:00
        self._answer(recent, at=_myt(9, 0, days=-1))   # 23 h before
        self._run(_myt(8, 0))
        body = mail.outbox[0].body
        self.assertIn(f'Case #{recent.pk}', body)
        self.assertNotIn(f'Case #{old.pk}', body)

    def test_the_claim_comes_before_the_send(self):
        self._answer(at=_myt(7, 0))
        with mock.patch('apps.scholarship.emails.send_new_document_digest', side_effect=RuntimeError('boom')):
            self.assertEqual(self._run(_myt(8, 0)), _res(1, 0, failed=1))   # one failed send is logged, no crash
        self.assertEqual(self._marker()['day'], _myt(8).date().isoformat())   # claimed: a retry sends nothing
        self.assertEqual(self._run(_myt(8, 5)), {'skipped': 'already_ran_today'})
        self.assertEqual(len(mail.outbox), 0)
        self._run(_myt(8, 0, days=1))                                        # ...and the next day catches up
        self.assertIn(f'Case #{self.app.pk}', mail.outbox[0].body)

    def test_two_runs_on_one_day_send_one_email(self):
        self._answer(at=_myt(7, 0))
        self._run(_myt(8, 0))
        self._answer(self._case(), at=_myt(8, 30))
        self._run(_myt(10, 0))
        self.assertEqual(len(mail.outbox), 1)

    def test_the_first_claim_creates_the_row_before_the_locked_read(self):
        """Two first-ever runs at once: the row exists before `_apply`'s select_for_update, so the second
        waits on the lock and finds the day claimed (it can never read 'no row' and claim too)."""
        seen, real = [], store._apply

        def spy(key, mutate):
            seen.append(SystemHealthStatus.objects.filter(key=key).exists())
            return real(key, mutate)
        with mock.patch.object(store, '_apply', side_effect=spy):
            self.assertEqual(store.claim_day('digest:test', '2026-12-10', 'x')[0], True)
            self.assertEqual(store.claim_day('digest:test', '2026-12-10', 'x'), (False, None))
        self.assertEqual(seen, [True, True])

    def test_the_window_is_start_exclusive_and_end_inclusive_and_ends_two_minutes_early(self):
        start, end = _myt(8) - digest.FIRST_LOOK_BACK, _myt(8) - digest.END_LAG
        at_start, at_end, late = self._case(), self._case(), self._case()
        self._answer(at_start, at=start)
        self._answer(at_end, at=end)
        self._answer(late, at=end + timedelta(seconds=30))   # still being committed at the run: read tomorrow
        self._run(_myt(8, 0))
        body = mail.outbox[0].body
        self.assertIn(f'Case #{at_end.pk}', body)
        self.assertNotIn(f'Case #{at_start.pk}', body)
        self.assertNotIn(f'Case #{late.pk}', body)
        self._run(_myt(8, 0, days=1))
        self.assertIn(f'Case #{late.pk}', mail.outbox[1].body)
        self.assertNotIn(f'Case #{at_end.pk}', mail.outbox[1].body)

    def test_an_empty_day_sends_nothing(self):
        self.assertEqual(self._run(_myt(8, 0)), _res(0, 0))
        self.assertEqual(len(mail.outbox), 0)
        self.assertIsNotNone(self._marker())

    def test_the_command_runs_it(self):
        out = StringIO()
        with mock.patch.object(digest, 'send_daily', return_value={'holders': 0, 'sent': 0, 'held': 0}) as run:
            call_command('send_new_document_digest', stdout=out)
        run.assert_called_once_with()
        self.assertIn('sent=0', out.getvalue())


class WhoAndWhatTest(_Base):
    def test_holder_only_one_email_each_no_admin_copies(self):
        other = make_admin('reviewer', owning_org=self.org, email='rev74e@example.test',
                           first_seen_at=timezone.now())
        theirs = self._case(reviewer=other)
        self._answer(at=_myt(7, 0))
        self._answer(theirs, at=_myt(7, 0))
        self._run(_myt(8, 0))
        self.assertEqual(sorted(tuple(m.to) for m in mail.outbox), [('rev74d@example.test',), ('rev74e@example.test',)])
        for m in mail.outbox:
            self.assertEqual((m.cc, m.bcc), ([], []))
        mine = next(m for m in mail.outbox if m.to == ['rev74d@example.test'])
        self.assertIn(f'Case #{self.app.pk}', mine.body)
        self.assertNotIn(f'Case #{theirs.pk}', mine.body)
        self.assertFalse(any('oa74d@example.test' in m.to for m in mail.outbox))

    def test_unseen_only(self):
        self._answer(at=_myt(7, 0))
        staff_notifications.mark_seen(self.reviewer, self.app, kinds=[NEW_DOCUMENT])   # opened the case
        self._run(_myt(8, 0))
        self.assertEqual(len(mail.outbox), 0)

    def test_an_inactive_or_never_signed_in_holder_gets_nothing(self):
        self._answer(at=_myt(7, 0))
        type(self.reviewer).objects.filter(pk=self.reviewer.pk).update(first_seen_at=None)
        self._run(_myt(8, 0))
        self.assertEqual(len(mail.outbox), 0)

    def test_uploads_and_explanations_per_case(self):
        when = _myt(7, 0)
        self._answer(kind='doc', at=when)
        self._answer(kind='doc', at=when)
        declined = self._item(kind='doc')
        reason = next(k for k in optional_asks.reasons_for(declined) if k != optional_asks.OTHER)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertIsNone(optional_asks.decline(declined, reason))
        StaffNotification.objects.filter(source_id=declined.pk).update(created_at=when)
        self._answer(at=when)                          # a typed answer
        self._answer(kind='confirm', at=when, text='')
        self.assertEqual(digest.collect(when - timedelta(hours=1), _myt(8, 0)),
                         {self.reviewer: [(self.app.pk, 2, 3)]})
        self._run(_myt(8, 0))
        self.assertIn('2 uploads · 3 explanations', mail.outbox[0].body)

    def test_is_upload(self):
        self.assertTrue(digest.is_upload('doc', {}))
        self.assertTrue(digest.is_upload('doc', None))
        self.assertFalse(digest.is_upload('doc', {'declined_reason': 'no_payslip'}))
        for kind in ('explanation', 'confirm', ''):
            self.assertFalse(digest.is_upload(kind, {}))

    def test_a_reassigned_case_leaves_the_old_holders_digest(self):
        self._answer(at=_myt(7, 0))
        new = make_admin('reviewer', owning_org=self.org, email='rev74f@example.test', first_seen_at=timezone.now())
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(assigned_to=new)
        self._run(_myt(8, 0))
        self.assertEqual(len(mail.outbox), 0)          # the old holder no longer holds it; the new one has no backlog


class QcDropTest(_Base):
    def _mark(self):
        qs = staff_notifications.with_case_marks(ScholarshipApplication.objects.filter(pk=self.app.pk), self.reviewer)
        return qs.get().new_document

    def test_every_status_is_classified_on_exactly_one_side(self):
        """A new status fails here until someone puts it on a side."""
        keep, drop = staff_notifications.DIGEST_KEEP_STATUSES, staff_notifications.DIGEST_DROP_STATUSES
        every = {code for code, _ in ScholarshipApplication.STATUS_CHOICES}
        self.assertEqual(keep | drop, every)
        self.assertEqual(keep & drop, set())
        self.assertEqual(keep, {'submitted', 'shortlisted', 'profile_complete', 'interviewing'})
        self.assertLessEqual({'interviewed', 'recommended', 'awarded', 'active', 'maintenance', 'closed',
                              'rejected', 'withdrawn', 'expired'}, drop)

    def test_at_awaiting_qc_and_every_later_stage_no_digest_no_bell_no_mark_and_the_rows_stay(self):
        self._answer(at=_myt(7, 0))
        self.assertTrue(self._mark())
        self.assertEqual(staff_notifications.new_document_count(self.reviewer), 1)
        for status in sorted(staff_notifications.DIGEST_DROP_STATUSES):
            with self.subTest(status):
                ScholarshipApplication.objects.filter(pk=self.app.pk).update(status=status)
                self.assertFalse(self._mark())
                self.assertEqual(staff_notifications.new_document_count(self.reviewer), 0)
                self.assertEqual(digest.collect(_myt(6, 0), _myt(8, 0)), {})
        self._run(_myt(8, 0))
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(StaffNotification.objects.filter(kind=NEW_DOCUMENT, seen_at__isnull=True).count(), 1)

    def test_a_reopen_before_qc_shows_them_on_the_bell_the_mark_and_an_unsent_window(self):
        self._answer(at=_myt(7, 0))
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(status='interviewed')
        self.assertFalse(self._mark())
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(status='interviewing')   # sent back by QC
        self.assertTrue(self._mark())
        self.assertEqual(staff_notifications.new_document_count(self.reviewer), 1)
        self._run(_myt(8, 0))
        self.assertIn(f'Case #{self.app.pk}', mail.outbox[0].body)

    def test_widening_the_set_is_one_line(self):
        self._answer(at=_myt(7, 0))
        status = ScholarshipApplication.objects.get(pk=self.app.pk).status
        with mock.patch.object(staff_notifications, 'DIGEST_DROP_STATUSES', frozenset({'interviewed', status})):
            self.assertFalse(self._mark())
            self.assertEqual(staff_notifications.new_document_count(self.reviewer), 0)
            self._run(_myt(8, 0))
        self.assertEqual(len(mail.outbox), 0)


class CapTest(_Base):
    def _two_holders(self):
        other = make_admin('reviewer', owning_org=self.org, email='rev74g@example.test',
                           first_seen_at=timezone.now())
        self._answer(at=_myt(7, 0))
        self._answer(self._case(reviewer=other), at=_myt(7, 0))

    @override_settings(NEW_DOCUMENT_EMAIL_DAILY_CAP=1)
    def test_past_the_cap_the_rest_are_skipped_with_one_log_line(self):
        self._two_holders()
        with self.assertLogs('apps.scholarship.new_document_digest', level='INFO') as cm:
            result = self._run(_myt(8, 0))
        self.assertEqual(result, _res(2, 1, held=1))
        self.assertEqual(len(mail.outbox), 1)
        held = [line for line in cm.output if 'daily cap' in line]
        self.assertEqual(len(held), 1)
        self.assertNotIn('@', held[0])

    def test_a_send_is_metered_under_the_tag_the_cap_counts(self):
        self._answer(at=_myt(7, 0))
        self._run(_myt(8, 0))
        ev = UsageEvent.objects.get(source=digest.DIGEST_SOURCE)
        self.assertEqual((ev.service, ev.organisation_id), ('email', self.org.pk))
        self.assertEqual(digest.digests_sent_today(_myt(8, 1)), 1)

    @override_settings(NEW_DOCUMENT_EMAIL_DAILY_CAP=2)
    def test_the_cap_counts_todays_digests_only(self):
        UsageEvent.objects.bulk_create([UsageEvent(service='email', source=digest.DIGEST_SOURCE) for _ in range(2)])
        UsageEvent.objects.create(service='email', source='send_staff_note_email')
        self._answer(at=_myt(7, 0))
        self.assertEqual(self._run(_myt(8, 0))['sent'], 0)

    def test_the_cap_falls_back_to_the_environment_then_40(self):
        from django.conf import settings as dj
        with self.settings():
            del dj.NEW_DOCUMENT_EMAIL_DAILY_CAP
            for env, want in (({'NEW_DOCUMENT_EMAIL_DAILY_CAP': '7'}, 7),
                              ({'NEW_DOCUMENT_EMAIL_DAILY_CAP': 'lots'}, 40),
                              ({'NEW_DOCUMENT_EMAIL_DAILY_CAP': ''}, 40)):
                with self.subTest(env), mock.patch.dict('os.environ', env):
                    self.assertEqual(digest.daily_cap(), want)


class CatchUpTest(_Base):
    """Review round 1: what stops one holder's email (the cap, a failed send, a crash, no email address) never
    loses their rows; they catch up the next day, once, and nobody is sent the same window twice."""

    def setUp(self):
        super().setUp()
        self.other = make_admin('reviewer', owning_org=self.org, email='rev74h@example.test',
                                first_seen_at=timezone.now())
        self.theirs = self._case(reviewer=self.other)

    def _to(self, email):
        return [m for m in mail.outbox if m.to == [email]]

    @override_settings(NEW_DOCUMENT_EMAIL_DAILY_CAP=1)
    def test_the_cap_holds_a_holder_who_catches_up_next_day_first_with_both_days(self):
        self._answer(at=_myt(7, 0))                         # mine (lower id: first today)
        held_case = self.theirs
        self._answer(held_case, at=_myt(7, 0))               # theirs, held today
        self.assertEqual(self._run(_myt(8, 0)), _res(2, 1, held=1))
        self.assertEqual([m.to for m in mail.outbox], [['rev74d@example.test']])   # only the first holder
        start = (_myt(8) - digest.FIRST_LOOK_BACK).isoformat()
        self.assertEqual(self._marker()['holder_end'], {str(self.other.pk): start})
        second = self._case(reviewer=self.other)
        self._answer(second, at=_myt(9, 0))                  # theirs, a new day's row
        self._answer(self._case(), at=_myt(9, 0))            # mine, a new day's row
        # Next day: they waited longest, so they go first and take the one slot; I am held this time.
        self.assertEqual(self._run(_myt(8, 0, days=1)), _res(2, 1, held=1))
        caught = self._to('rev74h@example.test')
        self.assertEqual(len(caught), 1)
        body = caught[0].body
        self.assertIn(f'Case #{held_case.pk}', body)
        self.assertIn(f'Case #{second.pk}', body)
        self.assertIn('New on your cases: 2 students', caught[0].subject)
        day = timezone.localtime(_myt(8) - digest.FIRST_LOOK_BACK, digest.MYT).date()
        self.assertIn(f'Since {day.day} {day:%b}, 2 students on your cases sent something new.', body)
        self.assertEqual(set(self._marker()['holder_end']), {str(self.reviewer.pk)})

    def test_an_smtp_failure_for_one_holder_leaves_the_others_and_catches_up_next_day(self):
        from apps.scholarship import emails
        real = emails.send_new_document_digest
        self._answer(at=_myt(7, 0))
        self._answer(self.theirs, at=_myt(7, 0))

        def flaky(to, **kw):
            return False if to == 'rev74d@example.test' else real(to, **kw)
        with mock.patch('apps.scholarship.emails.send_new_document_digest', side_effect=flaky):
            self.assertEqual(self._run(_myt(8, 0)), _res(2, 1, failed=1))
        self.assertEqual([m.to for m in mail.outbox], [['rev74h@example.test']])
        self._run(_myt(8, 0, days=1))
        self.assertEqual([m.to for m in mail.outbox[1:]], [['rev74d@example.test']])
        self.assertIn(f'Case #{self.app.pk}', mail.outbox[1].body)

    def test_a_crash_after_one_good_send_never_resends_it_and_the_rest_catch_up(self):
        self._answer(at=_myt(7, 0))
        self._answer(self.theirs, at=_myt(7, 0))
        real = digest.digests_sent_today
        with mock.patch.object(digest, 'digests_sent_today', side_effect=[real(_myt(8, 0)), RuntimeError('boom')]), \
                self.assertRaises(RuntimeError):                  # a database crash between holders
            self._run(_myt(8, 0))
        self.assertEqual([m.to for m in mail.outbox], [['rev74d@example.test']])
        marker = self._marker()
        self.assertEqual(marker['holder_end'], {str(self.reviewer.pk): (_myt(8) - digest.END_LAG).isoformat()})
        self.assertEqual(marker['last_run_end'], (_myt(8) - digest.FIRST_LOOK_BACK).isoformat())  # not moved
        mine_new = self._case()
        self._answer(mine_new, at=_myt(10, 0))
        self._run(_myt(8, 0, days=1))
        mine = self._to('rev74d@example.test')[1].body
        self.assertIn(f'Case #{mine_new.pk}', mine)
        self.assertNotIn(f'Case #{self.app.pk}', mine)            # already sent: never twice
        self.assertIn(f'Case #{self.theirs.pk}', self._to('rev74h@example.test')[0].body)
        self.assertEqual(self._marker()['holder_end'], {})

    def test_a_billing_lookup_failure_for_one_holder_never_stops_the_others(self):
        self._answer(at=_myt(7, 0))
        self._answer(self.theirs, at=_myt(7, 0))
        with mock.patch.object(digest, '_billing_org', side_effect=[RuntimeError('boom'), self.org.pk]):
            self.assertEqual(self._run(_myt(8, 0)), _res(2, 1, failed=1))
        self.assertEqual([m.to for m in mail.outbox], [['rev74h@example.test']])
        self._run(_myt(8, 0, days=1))                              # the failed holder catches up
        self.assertIn(f'Case #{self.app.pk}', self._to('rev74d@example.test')[0].body)
        self.assertEqual(len(self._to('rev74h@example.test')), 1)  # the other is never sent twice

    def test_a_failed_sent_note_never_stops_the_others_and_is_not_resent(self):
        self._answer(at=_myt(7, 0))
        self._answer(self.theirs, at=_myt(7, 0))
        with mock.patch.object(digest, '_sent_to', side_effect=[RuntimeError('boom'), None]) as spy:
            self.assertEqual(self._run(_myt(8, 0)), _res(2, 2))
        self.assertEqual(spy.call_count, 2)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(self._marker()['holder_end'], {})        # pruned at completion: no resend
        self._run(_myt(8, 0, days=1))
        self.assertEqual(len(mail.outbox), 2)

    @override_settings(NEW_DOCUMENT_EMAIL_DAILY_CAP=1)
    def test_a_case_that_reaches_awaiting_qc_before_the_catch_up_is_dropped(self):
        self._answer(at=_myt(7, 0))
        self._answer(self.theirs, at=_myt(7, 0))
        self._run(_myt(8, 0))                                     # theirs held by the cap
        ScholarshipApplication.objects.filter(pk=self.theirs.pk).update(status='interviewed')
        self.assertEqual(self._run(_myt(8, 0, days=1)), _res(0, 0))
        self.assertEqual(len(self._to('rev74h@example.test')), 0)
        self.assertEqual(self._marker()['holder_end'], {})        # nothing left to catch up

    def test_a_holder_with_no_email_is_skipped_and_catches_up_when_one_appears(self):
        type(self.other).objects.filter(pk=self.other.pk).update(email='')
        self._answer(self.theirs, at=_myt(7, 0))
        self.assertEqual(self._run(_myt(8, 0)), _res(1, 0, no_email=1))
        self.assertEqual(len(mail.outbox), 0)
        type(self.other).objects.filter(pk=self.other.pk).update(email='rev74h@example.test')
        self._run(_myt(8, 0, days=1))
        self.assertIn(f'Case #{self.theirs.pk}', self._to('rev74h@example.test')[0].body)

    def test_the_catch_up_reaches_back_7_days_at_most(self):
        SystemHealthStatus.objects.create(key=digest.DIGEST_KEY, data={
            'day': '2000-01-01', 'last_run_end': (_myt(8) - timedelta(days=10)).isoformat(), 'holder_end': {}})
        too_old, kept = self._case(), self._case()
        self._answer(too_old, at=_myt(8) - timedelta(days=8))
        self._answer(kept, at=_myt(8) - timedelta(days=6))
        self._run(_myt(8, 0))
        body = mail.outbox[0].body
        self.assertIn(f'Case #{kept.pk}', body)
        self.assertNotIn(f'Case #{too_old.pk}', body)
        day = timezone.localtime(_myt(8) - digest.MAX_LOOK_BACK, digest.MYT).date()
        self.assertIn(f'Since {day.day} {day:%b}, 1 student on your cases', body)

    def test_a_re_armed_old_row_counts_again_in_the_next_window(self):
        item = self._answer(at=_myt(9, 0, days=-2))
        self._run(_myt(8, 0, days=-1))
        self.assertEqual(len(mail.outbox), 1)
        with mock.patch('django.utils.timezone.now', return_value=_myt(10, 0, days=-1)):
            staff_notifications.student_answered(self.app, [item.pk])   # answered again ("Ask again")
        self.assertEqual(StaffNotification.objects.filter(kind=NEW_DOCUMENT).count(), 1)
        self._run(_myt(8, 0))
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn(f'Case #{self.app.pk}', mail.outbox[1].body)
        self.assertIn('Since yesterday, 1 student', mail.outbox[1].body)

    @override_settings(NEW_DOCUMENT_EMAIL_DAILY_CAP=1)
    def test_the_run_counts_its_own_sends_when_the_meter_fails(self):
        self._answer(at=_myt(7, 0))
        self._answer(self.theirs, at=_myt(7, 0))
        with mock.patch('apps.scholarship.usage.record_usage', side_effect=RuntimeError('meter down')):
            self.assertEqual(self._run(_myt(8, 0)), _res(2, 1, held=1))
        self.assertFalse(UsageEvent.objects.filter(source=digest.DIGEST_SOURCE).exists())
        self.assertEqual(len(mail.outbox), 1)


class WordingTest(_Base):
    def test_ids_and_counts_only_no_name_no_text(self):
        name = self.app.profile.name
        self.assertTrue(name)
        self._answer(at=_myt(7, 0), text='ZQX private words')
        self._run(_myt(8, 0))
        m = mail.outbox[0]
        html = m.alternatives[0][0]
        for part in (m.subject, m.body, html):
            self.assertNotIn(name, part)
            self.assertNotIn('ZQX', part)
            self.assertNotIn('staff', part.lower())
        self.assertIn(f'/admin/scholarship/{self.app.pk}', html)
        self.assertIn('/admin/scholarship?assigned=me', html)

    def test_the_approved_words(self):
        day = datetime(2026, 12, 10).date()
        subject, text, html = build_new_document_digest([(1042, 2, 1), (1077, 1, 0), (1103, 0, 1)], day)
        self.assertEqual(subject, 'New on your cases: 3 students (10 Dec)')
        for words in ('Good morning', 'Since yesterday, 3 students on your cases sent something new.',
                      'Case #1042', '2 uploads · 1 explanation', '1 upload', 'See all my cases', '>Open<',
                      'You get this because these cases are assigned to you. A case leaves this email when it '
                      'reaches Awaiting QC. No email is sent on a day with nothing new.'):
            self.assertIn(words, html)
        self.assertIn('Since yesterday, 3 students on your cases sent something new.', text)
        one, _, _ = build_new_document_digest([(7, 1, 0)], datetime(2026, 1, 3).date())
        self.assertEqual(one, 'New on your cases: 1 student (3 Jan)')
        self.assertEqual(counts_line(0, 1), '1 explanation')
        self.assertEqual(counts_line(3, 0), '3 uploads')

    def test_a_long_catch_up_names_its_first_day(self):
        _, text, html = build_new_document_digest([(7, 1, 0)], datetime(2026, 12, 10).date(),
                                                  since=datetime(2026, 12, 7).date())
        for part in (text, html):
            self.assertIn('Since 7 Dec, 1 student on your cases sent something new.', part)
            self.assertNotIn('Since yesterday', part)


@override_settings(ROOT_URLCONF='halatuju.urls', CRON_SECRET='shared', CRON_FAMILY_SECRETS={})
class ChainTest(TestCase):
    URL = '/api/v1/internal/cron/results-overdue-flag/'

    def setUp(self):
        store._since_seen = False

    def _post(self, fail):
        calls = []

        def fake(command, *args, **kw):
            calls.append(command)
            if command == fail:
                raise RuntimeError('boom')
            kw['stdout'].write(f'{command} ok')

        with mock.patch.object(cron_health, 'call_command', side_effect=fake), \
                self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post(self.URL, HTTP_X_CRON_SECRET='shared')
        return resp, calls

    def _row(self, job):
        return SystemHealthStatus.objects.get(key=store.CRON_PREFIX + job).data

    def test_the_wiring(self):
        self.assertEqual(CronRunView.AFTER['results-overdue-flag'], ('new-document-digest', 'send_new_document_digest'))
        self.assertEqual(cron_health.EXPECTED_CADENCE['new-document-digest'], cron_health.DAILY)

    def test_a_host_failure_still_runs_the_digest(self):
        resp, calls = self._post(fail='flag_results_overdue')
        self.assertEqual(calls, ['flag_results_overdue', 'send_new_document_digest'])
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['job'], 'results-overdue-flag')
        self.assertIn('error', resp.data)
        self.assertEqual(self._row('results-overdue-flag')['consecutive_errors'], 1)
        self.assertIn('last_ok_at', self._row('new-document-digest'))

    def test_a_digest_failure_never_changes_the_host(self):
        resp, calls = self._post(fail='send_new_document_digest')
        self.assertEqual(calls, ['flag_results_overdue', 'send_new_document_digest'])
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data, {'job': 'results-overdue-flag', 'output': 'flag_results_overdue ok'})
        host = self._row('results-overdue-flag')
        self.assertIn('last_ok_at', host)
        self.assertEqual(host['consecutive_errors'], 0)
        self.assertEqual(self._row('new-document-digest')['consecutive_errors'], 1)

    def test_even_a_raising_chain_never_changes_the_host(self):
        with mock.patch.object(cron_health, 'call_command'), \
                mock.patch.object(cron_health, 'run_job', wraps=cron_health.run_job) as run:
            run.side_effect = [{'job': 'results-overdue-flag', 'output': ''}, RuntimeError('boom')]
            resp = self.client.post(self.URL, HTTP_X_CRON_SECRET='shared')
        self.assertEqual((resp.status_code, resp.data), (200, {'job': 'results-overdue-flag', 'output': ''}))

    def _post_real_digest(self, at):
        """The host is faked; the digest command runs for real at ``at`` (Malaysia time)."""
        real_send, real_call = digest.send_daily, call_command

        def fake(command, *args, **kw):
            if command == 'send_new_document_digest':
                return real_call(command, *args, **kw)
            kw['stdout'].write(f'{command} ok')
        with mock.patch.object(cron_health, 'call_command', side_effect=fake), \
                mock.patch.object(digest, 'send_daily', side_effect=lambda: real_send(now=at)), \
                self.captureOnCommitCallbacks(execute=True):
            return self.client.post(self.URL, HTTP_X_CRON_SECRET='shared')

    def test_a_run_before_eight_fails_the_digest_row_and_never_the_host(self):
        resp = self._post_real_digest(_myt(7, 30))
        self.assertEqual((resp.status_code, resp.data),
                         (200, {'job': 'results-overdue-flag', 'output': 'flag_results_overdue ok'}))
        self.assertEqual(self._row('results-overdue-flag')['consecutive_errors'], 0)
        row = self._row('new-document-digest')
        self.assertEqual((row['consecutive_errors'], row['last_error']), (1, 'CommandError'))
        self.assertNotIn('last_ok_at', row)

    def test_an_already_sent_today_run_stays_green(self):
        self._post_real_digest(_myt(9, 0))
        self._post_real_digest(_myt(9, 30))
        row = self._row('new-document-digest')
        self.assertEqual(row['consecutive_errors'], 0)
        self.assertIn('last_ok_at', row)

    def test_other_jobs_chain_nothing(self):
        with mock.patch.object(cron_health, 'call_command') as cc:
            self.client.post('/api/v1/internal/cron/results-due-reminders/', HTTP_X_CRON_SECRET='shared')
        self.assertEqual([c.args[0] for c in cc.call_args_list], ['send_results_due_reminders'])
