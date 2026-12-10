"""Request #74 (2026-12-10) - the "New on your cases" daily digest, which replaced the instant per-case email.

Pinned here:
  * WHEN: only from 08:00 Malaysia time, once a Malaysian day. The marker ('digest:new-document') is claimed
    BEFORE any send, so a same-day retry sends nothing; the next day sends only the rows made since.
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
        self.assertEqual(result, {'holders': 1, 'sent': 1, 'held': 0})
        self.assertEqual(self._marker(), {'day': _myt(8).date().isoformat(), 'window_end': _myt(8).isoformat()})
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
        with mock.patch('apps.scholarship.emails.send_new_document_digest',
                        side_effect=RuntimeError('boom')), self.assertRaises(RuntimeError):
            self._run(_myt(8, 0))
        self.assertEqual(self._marker()['day'], _myt(8).date().isoformat())   # claimed: a retry sends nothing
        self.assertEqual(self._run(_myt(8, 5)), {'skipped': 'already_ran_today'})
        self.assertEqual(len(mail.outbox), 0)

    def test_an_empty_day_sends_nothing(self):
        self.assertEqual(self._run(_myt(8, 0)), {'holders': 0, 'sent': 0, 'held': 0})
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

    def test_a_reopen_back_before_qc_brings_them_back(self):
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
        self.assertEqual(result, {'holders': 2, 'sent': 1, 'held': 1})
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

    def test_other_jobs_chain_nothing(self):
        with mock.patch.object(cron_health, 'call_command') as cc:
            self.client.post('/api/v1/internal/cron/results-due-reminders/', HTTP_X_CRON_SECRET='shared')
        self.assertEqual([c.args[0] for c in cc.call_args_list], ['send_results_due_reminders'])
