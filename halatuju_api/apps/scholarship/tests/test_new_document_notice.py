"""Request #74 (2026-12-10) — the "New document" notice to the case holder, and the Outstanding box times.

Pinned here:
  * (a3) `answered_at` on a resolution item: set for a STUDENT answer (upload, typed answer or confirm, "I don't
    have this"); None for a system resolve, an admin resolve and a reopen. `created_at` (asked) is served.
  * B1/B2: a row per (holder, item), fired ONLY by a student answer after the first submit, through three
    doors: the upload door (an upload that matches an OPEN document request), `resolve_item` by the student
    (no document), and `optional_asks.decline`. Never a system or an admin resolve. A second answer on the
    same item re-arms the same row.
  * B3: the case holder only; no holder (or not active, or never signed in) = no row and no email.
  * B4/B5: the list's `new_document` mark and the bell's `new_documents` (CASES), fenced to the holder now.
    The note logic (sweep, the note counts, the holder's note marks) never reads a new-document row.
  * B6: the detail GET clears the caller's own new-document rows; the notes GET clears only note rows.
  * B7: at assignment the old holder's unseen rows go; the new holder gets no backlog.
  * B8: one email per case per unread period; at most NEW_DOCUMENT_EMAIL_DAILY_CAP a Malaysian day, counted
    from the email meter.
Synthetic data only.
"""
from datetime import datetime, timedelta, timezone as dt_timezone
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import optional_asks, staff_notifications
from apps.scholarship.emails.new_document_mail import build_new_document_email
from apps.scholarship.models import ResolutionItem, ScholarshipApplication, StaffNotification, UsageEvent
from apps.scholarship.models.staff_notifications import NEW_DOCUMENT, REVIEWER_NOTE
from apps.scholarship.resolution import resolve_item
from apps.scholarship.serializers import ResolutionItemSerializer
from apps.scholarship.tests.doc_keys import issued_key
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org, make_student,
)

LIST = '/api/v1/admin/scholarship/applications/'
COUNT = '/api/v1/admin/scholarship/staff-notifications/count/'
DOCS = '/api/v1/scholarship/documents/'
SEND = 'apps.scholarship.emails.new_document_mail._send_plain'


def _detail(pk):
    return f'/api/v1/admin/scholarship/applications/{pk}/'


def _notes(pk):
    return f'/api/v1/admin/scholarship/applications/{pk}/reviewer-notes/'


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET, CHECK2_STUDENT_QUERIES_ENABLED=True,
                   NEW_DOCUMENT_EMAIL_DAILY_CAP=40)
class _Base(TestCase):
    def setUp(self):
        self.org = make_org()
        self.cohort = make_cohort(owning_organisation=self.org)
        self.reviewer = make_admin('reviewer', owning_org=self.org, email='rev74@example.test',
                                   first_seen_at=timezone.now())
        self.org_admin = make_admin('org_admin', owning_org=self.org, email='oa74@example.test',
                                    first_seen_at=timezone.now())
        self.student = make_student()
        self.app = make_application('assigned', cohort=self.cohort, student=self.student, reviewer=self.reviewer)

    def _item(self, kind='doc', doc_type='salary_slip', member='father', app=None, **kw):
        app = app or self.app
        n = ResolutionItem.objects.filter(application=app).count() + 1
        params = {'household_member': member} if member else {}
        return ResolutionItem.objects.create(
            application=app, source='officer', code=f'officer_{n}', kind=kind, doc_type=doc_type,
            prompt='Please send it', params=params, created_by='rev74@example.test', **kw)

    def _rows(self, who=None, **kw):
        qs = StaffNotification.objects.filter(kind=NEW_DOCUMENT, **kw)
        return qs.filter(recipient=who) if who is not None else qs

    def _unseen(self, who):
        return self._rows(who, seen_at__isnull=True).count()

    def _answer(self, item, text='My answer'):
        """A student's typed answer, committed (the email runs on commit)."""
        with self.captureOnCommitCallbacks(execute=True):
            resolve_item(item, text=text, by='student')

    def _reopen(self, item):
        r = authed_client(self.reviewer).post(f'/api/v1/admin/scholarship/resolution-items/{item.pk}/reopen/')
        self.assertEqual(r.status_code, 200, r.content)
        item.refresh_from_db()

    def _open_case(self, who=None):
        r = authed_client(who or self.reviewer).get(_detail(self.app.pk))
        self.assertEqual(r.status_code, 200, r.content)

    def _marked(self, who):
        r = authed_client(who).get(LIST)
        self.assertEqual(r.status_code, 200, r.content)
        return {row['id'] for row in r.data['applications'] if row['new_document']}


# ── (a3) Outstanding box times ───────────────────────────────────────────────────────────────────────────────
class AnsweredAtTest(_Base):
    def _data(self, item):
        item.refresh_from_db()
        return ResolutionItemSerializer(item).data

    def test_asked_time_is_served_and_an_open_item_has_no_answer_time(self):
        data = self._data(self._item())
        self.assertIsNotNone(data['created_at'])
        self.assertIsNone(data['answered_at'])

    def test_a_student_typed_answer_and_confirm_are_answered(self):
        for kind in ('explanation', 'confirm'):
            with self.subTest(kind):
                item = self._item(kind=kind, doc_type='', member='')
                resolve_item(item, text='yes', by='student')
                data = self._data(item)
                self.assertIsNotNone(data['answered_at'])
                self.assertEqual(data['answered_at'], data['resolved_at'])

    def test_a_student_upload_resolve_is_answered(self):
        item = self._item()
        resolve_item(item, doc=None, text='', by='student')
        self.assertIsNotNone(self._data(item)['answered_at'])

    def test_a_student_decline_is_answered_and_stamped_student(self):
        item = self._item()
        reason = next(k for k in optional_asks.reasons_for(item) if k != optional_asks.OTHER)
        self.assertIsNone(optional_asks.decline(item, reason))
        self.assertEqual(item.resolved_by, 'student')
        self.assertIsNotNone(self._data(item)['answered_at'])

    def test_a_system_resolve_has_no_answer_time(self):
        item = self._item()
        resolve_item(item, by='system')
        data = self._data(item)
        self.assertIsNotNone(data['resolved_at'])
        self.assertIsNone(data['answered_at'])

    def test_an_admin_resolve_has_no_answer_time(self):
        item = self._item(kind='explanation', doc_type='', member='')
        r = authed_client(self.reviewer).post(
            f'/api/v1/admin/scholarship/resolution-items/{item.pk}/resolve/')
        self.assertEqual(r.status_code, 200, r.content)
        item.refresh_from_db()
        self.assertEqual(item.resolved_by, 'rev74@example.test')
        self.assertIsNone(self._data(item)['answered_at'])

    def test_a_reopen_clears_the_answer_time(self):
        item = self._item(kind='explanation', doc_type='', member='')
        resolve_item(item, text='first', by='student')
        self._reopen(item)
        self.assertIsNone(self._data(item)['answered_at'])


# ── B1/B2/B3: the doors and the "nevers" ───────────────────────────────────────────────────────────────────
@mock.patch('apps.scholarship.storage.delete_own_doc_objects', return_value=None)
@mock.patch('apps.scholarship.upload_read.needs_read', return_value=True)    # recorded queued: no paid read
@mock.patch('apps.scholarship.storage.object_exists', return_value=True)
class UploadDoorTest(_Base):
    def _upload(self, doc_type='salary_slip', member='father', code=''):
        body = {'doc_type': doc_type, 'storage_path': issued_key(self.app, doc_type, 'x'),
                'original_filename': 'a.pdf', 'size': 1000, 'household_member': member, 'request_code': code}
        with self.captureOnCommitCallbacks(execute=True):
            r = authed_client(self.student.supabase_user_id).post(DOCS, body, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        return r

    def test_an_upload_matching_an_open_request_marks_the_holder_and_emails_once(self, *_):
        item = self._item()
        with mock.patch(SEND, return_value=True) as sent:
            self._upload()
        row = self._rows(self.reviewer).get()
        self.assertEqual((row.source_id, row.application_id, row.seen_at), (item.pk, self.app.pk, None))
        self.assertEqual(sent.call_count, 1)
        self.assertEqual(sent.call_args.args[0], 'rev74@example.test')

    def test_an_upload_by_request_code_marks_that_request(self, *_):
        item = self._item()
        self._upload(code=item.code)
        self.assertEqual(list(self._rows(self.reviewer).values_list('source_id', flat=True)), [item.pk])

    def test_one_upload_is_one_notice_and_one_email_even_after_the_cron_read_resolves_it(self, *_):
        """Lead's ruling: the upload door fires; later the read-documents cron (`upload_read.run_pending`, the
        real path: claim, read, judge, `resolve_doc_items_for_upload` → `resolve_item(doc=...)`) closes the
        same request. Still ONE row, untouched by the read (not re-armed), and ONE email. Every paid read is
        mocked; the verdict is forced 'ok' so the read really resolves the item."""
        from apps.scholarship import upload_read
        from apps.scholarship.models import ApplicantDocument
        item = self._item()
        with mock.patch(SEND, return_value=True) as sent:
            doc_id = self._upload().data['id']
            self.assertEqual(ApplicantDocument.objects.get(pk=doc_id).read_state, upload_read.PENDING)
            row = self._rows(self.reviewer).get()
            item.refresh_from_db()
            self.assertEqual(item.status, 'open')                  # the upload alone closes nothing
            with mock.patch('apps.scholarship.vision.run_vision_for_document', return_value=None), \
                    mock.patch('apps.scholarship.vision.ocr_document_full', return_value={'text': '', 'error': None}), \
                    mock.patch('apps.scholarship.vision.run_vision_match_for_document', return_value=None), \
                    mock.patch('apps.scholarship.vision.read_text_document', return_value=None), \
                    mock.patch('apps.scholarship.views.DocumentListCreateView._maybe_extract_fields',
                               return_value=None), \
                    mock.patch('apps.scholarship.resolution.doc_match_verdict', return_value='ok'), \
                    self.captureOnCommitCallbacks(execute=True):
                counts = upload_read.run_pending()
        self.assertEqual(counts['done'], 1, counts)
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolution_doc_id, item.resolved_by), ('resolved', doc_id, 'student'))
        rows = self._rows()
        self.assertEqual(rows.count(), 1)
        again = rows.get()
        self.assertEqual((again.pk, again.recipient_id, again.source_id, again.application_id),
                         (row.pk, self.reviewer.pk, item.pk, self.app.pk))
        self.assertEqual((again.seen_at, again.created_at), (None, row.created_at))   # the read never re-armed it
        self.assertEqual(sent.call_count, 1)

    def test_an_upload_with_no_open_request_makes_no_row(self, *_):
        resolved = self._item()
        resolve_item(resolved, by='system')
        self._item(doc_type='epf')                 # another type
        self._item(member='mother')                # another member
        with mock.patch(SEND, return_value=True) as sent:
            self._upload()
        self.assertFalse(self._rows().exists())
        sent.assert_not_called()


class StudentDoorsTest(_Base):
    def test_a_typed_answer_through_the_student_view(self):
        item = self._item(kind='explanation', doc_type='', member='')
        with mock.patch(SEND, return_value=True) as sent, self.captureOnCommitCallbacks(execute=True):
            r = authed_client(self.student.supabase_user_id).post(
                f'/api/v1/scholarship/resolution-items/{item.pk}/resolve/', {'text': 'Because'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self._unseen(self.reviewer), 1)
        self.assertEqual(sent.call_count, 1)

    def test_a_decline_through_the_student_view(self):
        item = self._item()
        reason = next(k for k in optional_asks.reasons_for(item) if k != optional_asks.OTHER)
        with mock.patch(SEND, return_value=True) as sent, self.captureOnCommitCallbacks(execute=True):
            r = authed_client(self.student.supabase_user_id).post(
                f'/api/v1/scholarship/resolution-items/{item.pk}/resolve/', {'reason': reason}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(list(self._rows(self.reviewer).values_list('source_id', flat=True)), [item.pk])
        self.assertEqual(sent.call_count, 1)

    def test_a_confirm(self):
        item = self._item(kind='confirm', doc_type='', member='')
        self._answer(item, text='')
        self.assertEqual(self._unseen(self.reviewer), 1)

    def test_never_a_system_resolve(self):
        with mock.patch(SEND, return_value=True) as sent, self.captureOnCommitCallbacks(execute=True):
            resolve_item(self._item(), by='system')
        self.assertFalse(self._rows().exists())
        sent.assert_not_called()

    def test_never_an_admin_resolve_or_waive(self):
        for action in ('resolve', 'waive'):
            with self.subTest(action):
                item = self._item(kind='explanation', doc_type='', member='')
                with mock.patch(SEND, return_value=True) as sent, self.captureOnCommitCallbacks(execute=True):
                    r = authed_client(self.reviewer).post(
                        f'/api/v1/admin/scholarship/resolution-items/{item.pk}/{action}/')
                self.assertEqual(r.status_code, 200, r.content)
                sent.assert_not_called()
        self.assertFalse(self._rows().exists())

    def test_never_a_document_resolve_from_the_read(self):
        # The read's resolve carries the document; the upload door has announced it already.
        item = self._item()
        from apps.scholarship.models import ApplicantDocument
        doc = ApplicantDocument.objects.create(application=self.app, doc_type='salary_slip',
                                               household_member='father', storage_path='k')
        resolve_item(item, doc=doc, by='student')
        self.assertFalse(self._rows().exists())

    def test_never_before_the_first_submit(self):
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(profile_completed_at=None,
                                                                     first_submitted_at=None)
        with mock.patch(SEND, return_value=True) as sent:
            self._answer(self._item(kind='explanation', doc_type='', member=''))
        self.assertFalse(self._rows().exists())
        sent.assert_not_called()

    def test_the_first_submit_date_alone_counts(self):
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(profile_completed_at=None,
                                                                     first_submitted_at=timezone.now())
        self._answer(self._item(kind='explanation', doc_type='', member=''))
        self.assertEqual(self._unseen(self.reviewer), 1)

    def test_no_holder_no_row_and_no_email(self):
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(assigned_to=None, assigned_at=None)
        with mock.patch(SEND, return_value=True) as sent:
            self._answer(self._item(kind='explanation', doc_type='', member=''))
        self.assertFalse(self._rows().exists())
        sent.assert_not_called()

    def test_an_inactive_or_never_signed_in_holder_gets_nothing(self):
        for label, change in (('inactive', {'is_active': False}), ('never signed in', {'first_seen_at': None})):
            with self.subTest(label):
                type(self.reviewer).objects.filter(pk=self.reviewer.pk).update(**change)
                with mock.patch(SEND, return_value=True) as sent:
                    self._answer(self._item(kind='explanation', doc_type='', member=''))
                self.assertFalse(self._rows().exists())
                sent.assert_not_called()
                type(self.reviewer).objects.filter(pk=self.reviewer.pk).update(is_active=True,
                                                                              first_seen_at=timezone.now())

    def test_a_reviewer_holder_hears_without_the_students_edit_door(self):
        """B3 as built: the holder test is #73's holder test (active + signed in), NOT `may_work_students`.
        That door is the org admin side's (`students.edit`, lead only); a plain reviewer holder lacks it and
        would never hear of an answer on their own case."""
        from apps.scholarship import surface_gates
        self.assertFalse(surface_gates.may_work_students(self.reviewer))
        self._answer(self._item(kind='explanation', doc_type='', member=''))
        self.assertEqual(self._unseen(self.reviewer), 1)

    def test_only_the_holder_hears(self):
        self._answer(self._item(kind='explanation', doc_type='', member=''))
        self.assertEqual(set(self._rows().values_list('recipient_id', flat=True)), {self.reviewer.pk})

    def test_a_second_answer_after_ask_again_rearms_the_same_row(self):
        item = self._item(kind='explanation', doc_type='', member='')
        self._answer(item, 'first')
        self._open_case()
        row = self._rows(self.reviewer).get()
        self.assertIsNotNone(row.seen_at)
        first_created = row.created_at
        self._reopen(item)
        self.assertEqual(self._rows(self.reviewer).get().seen_at, row.seen_at)   # a reopen fires nothing
        self._answer(item, 'second')
        again = self._rows(self.reviewer).get()                                   # still ONE row
        self.assertEqual(again.pk, row.pk)
        self.assertIsNone(again.seen_at)
        self.assertGreaterEqual(again.created_at, first_created)

    def test_a_notice_failure_never_undoes_the_answer(self):
        item = self._item(kind='explanation', doc_type='', member='')
        with mock.patch.object(staff_notifications, 'case_holder', side_effect=RuntimeError('boom')), \
                self.assertLogs('apps.scholarship.staff_notifications', level='WARNING') as cm:
            self._answer(item)
        item.refresh_from_db()
        self.assertEqual(item.status, 'resolved')
        self.assertIn('RuntimeError', cm.output[0])
        self.assertNotIn('boom', cm.output[0])


# ── B4/B5/B6/B7: the mark, the bell, clearing, reassignment, and the note logic's fence ───────────────────────
class MarkBellAndClearingTest(_Base):
    def test_the_list_mark_and_the_bell_count_cases(self):
        other = make_application('assigned', cohort=self.cohort, reviewer=self.reviewer)
        self._answer(self._item(kind='explanation', doc_type='', member=''))
        self._answer(self._item(kind='explanation', doc_type='', member=''))   # same case: still one
        self.assertEqual(self._marked(self.reviewer), {self.app.pk})
        self.assertEqual(authed_client(self.reviewer).get(COUNT).data['new_documents'], 1)
        self._answer(self._item(kind='explanation', doc_type='', member='', app=other))
        self.assertEqual(self._marked(self.reviewer), {self.app.pk, other.pk})
        self.assertEqual(authed_client(self.reviewer).get(COUNT).data,
                         {'from_reviewer': 0, 'from_org_admin': 0, 'new_documents': 2})

    def test_the_note_counts_and_marks_ignore_new_document_rows(self):
        self._answer(self._item(kind='explanation', doc_type='', member=''))
        self.assertEqual(staff_notifications.unseen_counts(self.reviewer), {'from_reviewer': 0, 'from_org_admin': 0})
        r = authed_client(self.reviewer).get(LIST)
        self.assertFalse(any(row['new_note'] for row in r.data['applications']))

    def test_sweep_never_deletes_new_document_rows(self):
        self._answer(self._item(kind='explanation', doc_type='', member=''))
        # A row on a case the person does not hold (left before the cron ran): the note sweep leaves it.
        StaffNotification.objects.create(recipient=self.org_admin, org=self.org, application=self.app,
                                         kind=NEW_DOCUMENT, source_id=999001)
        before = self._rows().count()
        staff_notifications.sweep(self.app.pk)
        self.assertEqual(staff_notifications.mark_unread_for_the_holder(self.app.pk), 0)
        self.assertEqual(self._rows().count(), before)
        self.assertEqual(self._rows(seen_at__isnull=True).count(), 2)

    def test_opening_the_case_clears_only_the_callers_new_document_rows(self):
        self._answer(self._item(kind='explanation', doc_type='', member=''))
        theirs = StaffNotification.objects.create(recipient=self.org_admin, org=self.org, application=self.app,
                                                  kind=NEW_DOCUMENT, source_id=999002)
        note = StaffNotification.objects.create(recipient=self.reviewer, org=self.org, application=self.app,
                                                kind=REVIEWER_NOTE, source_id=999003)
        self._open_case()
        self.assertEqual(self._unseen(self.reviewer), 0)
        theirs.refresh_from_db()
        note.refresh_from_db()
        self.assertIsNone(theirs.seen_at)          # another admin's row stays unseen
        self.assertIsNone(note.seen_at)            # a note row clears only with the notes
        self.assertEqual(self._marked(self.reviewer), set())
        self.assertEqual(authed_client(self.reviewer).get(COUNT).data['new_documents'], 0)

    def test_the_notes_get_never_clears_a_new_document_row(self):
        self._answer(self._item(kind='explanation', doc_type='', member=''))
        r = authed_client(self.reviewer).get(_notes(self.app.pk))
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self._unseen(self.reviewer), 1)

    def test_reassignment_drops_the_old_holders_rows_and_gives_no_backlog(self):
        self._answer(self._item(kind='explanation', doc_type='', member=''))
        new = make_admin('reviewer', owning_org=self.org, email='rev74b@example.test',
                         first_seen_at=timezone.now())
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(assigned_to=new)
        # Before the cron's housekeeping the read already hides the row from the old holder.
        self.assertEqual(self._marked(self.reviewer), set())
        self.assertEqual(staff_notifications.new_document_count(self.reviewer), 0)
        staff_notifications.after_assignment(self.app.pk)
        self.assertFalse(self._rows(self.reviewer).exists())
        self.assertFalse(self._rows(new).exists())
        self.assertEqual(staff_notifications.new_document_count(new), 0)

    def test_the_bell_and_the_list_read_one_query_each_way(self):
        self._answer(self._item(kind='explanation', doc_type='', member=''))
        with self.assertNumQueries(1):
            staff_notifications.new_document_count(self.reviewer)


# ── B8: the email ───────────────────────────────────────────────────────────────────────────────────────────
class EmailTest(_Base):
    def _five(self):
        return [self._item(kind='explanation', doc_type='', member='') for _ in range(5)]

    def test_five_answers_before_opening_are_one_email_then_opening_rearms(self):
        items = self._five()
        with mock.patch(SEND, return_value=True) as sent:
            for item in items:
                self._answer(item)
            self.assertEqual(sent.call_count, 1)
            self._open_case()
            self._answer(self._item(kind='explanation', doc_type='', member=''))
            self.assertEqual(sent.call_count, 2)

    def test_ids_only_and_the_link(self):
        with mock.patch(SEND, return_value=True) as sent:
            self._answer(self._item(kind='explanation', doc_type='', member=''), text='ZQX private words')
        to, subject, body = sent.call_args.args[:3]
        self.assertEqual(to, 'rev74@example.test')
        self.assertTrue(subject.startswith('New document on a student case'))
        self.assertIn(f'/admin/scholarship/{self.app.pk}', body)
        self.assertNotIn('ZQX', body)
        self.assertNotIn(self.app.profile.name or 'zz-no-name', body)

    def test_a_real_send_is_metered_under_the_tag_the_cap_counts(self):
        self._answer(self._item(kind='explanation', doc_type='', member=''))
        self.assertEqual(len(mail.outbox), 1)
        ev = UsageEvent.objects.get(source=staff_notifications.NEW_DOCUMENT_SOURCE)
        self.assertEqual((ev.service, ev.organisation_id, ev.application_id), ('email', self.org.pk, self.app.pk))
        self.assertEqual(staff_notifications.new_document_emails_today(), 1)

    def _sent_today(self, n):
        UsageEvent.objects.bulk_create([UsageEvent(service='email', source=staff_notifications.NEW_DOCUMENT_SOURCE)
                                        for _ in range(n)])

    def test_at_39_sent_today_it_sends(self):
        self._sent_today(39)
        with mock.patch(SEND, return_value=True) as sent:
            self._answer(self._item(kind='explanation', doc_type='', member=''))
        self.assertEqual(sent.call_count, 1)

    def test_at_40_sent_today_it_holds_logs_once_and_still_marks(self):
        self._sent_today(40)
        with mock.patch(SEND, return_value=True) as sent, \
                self.assertLogs('apps.scholarship.staff_notifications', level='INFO') as cm:
            self._answer(self._item(kind='explanation', doc_type='', member='', ))
        sent.assert_not_called()
        held = [line for line in cm.output if 'daily cap' in line]
        self.assertEqual(len(held), 1)
        self.assertIn(f'app={self.app.pk}', held[0])
        self.assertNotIn('@', held[0])
        self.assertEqual(self._unseen(self.reviewer), 1)
        self.assertEqual(self._marked(self.reviewer), {self.app.pk})
        self.assertEqual(authed_client(self.reviewer).get(COUNT).data['new_documents'], 1)

    def test_the_cap_falls_back_to_the_environment_then_40(self):
        from django.conf import settings as dj
        with self.settings():
            del dj.NEW_DOCUMENT_EMAIL_DAILY_CAP     # no Django setting: Cloud Run's variable, else 40
            for env, want in (({'NEW_DOCUMENT_EMAIL_DAILY_CAP': '7'}, 7),
                              ({'NEW_DOCUMENT_EMAIL_DAILY_CAP': 'lots'}, 40),
                              ({'NEW_DOCUMENT_EMAIL_DAILY_CAP': ''}, 40)):
                with self.subTest(env), mock.patch.dict('os.environ', env):
                    self.assertEqual(staff_notifications.daily_cap(), want)

    @override_settings(NEW_DOCUMENT_EMAIL_DAILY_CAP=2)
    def test_the_cap_is_a_setting(self):
        self._sent_today(2)
        with mock.patch(SEND, return_value=True) as sent:
            self._answer(self._item(kind='explanation', doc_type='', member=''))
        sent.assert_not_called()

    def test_the_day_is_the_malaysian_day_not_utc(self):
        # 00:30 on 10 Dec in Kuala Lumpur is 16:30 UTC on 9 Dec.
        now = datetime(2026, 12, 9, 16, 30, tzinfo=dt_timezone.utc)
        self._sent_today(2)
        early, late = UsageEvent.objects.order_by('pk')
        UsageEvent.objects.filter(pk=early.pk).update(created_at=now - timedelta(minutes=40))   # 23:50 MYT, 9 Dec
        UsageEvent.objects.filter(pk=late.pk).update(created_at=now - timedelta(minutes=20))    # 00:10 MYT, 10 Dec
        self.assertEqual(staff_notifications.new_document_emails_today(now), 1)
        # A UTC day would have counted both.
        self.assertEqual(UsageEvent.objects.filter(created_at__gte=datetime(2026, 12, 9, tzinfo=dt_timezone.utc))
                         .count(), 2)

    def test_other_email_kinds_do_not_count(self):
        UsageEvent.objects.create(service='email', source='send_staff_note_email')
        self.assertEqual(staff_notifications.new_document_emails_today(), 0)


class EmailWordingTest(TestCase):
    def test_all_three_languages_with_the_link_and_the_ref(self):
        subject, body = build_new_document_email(ref='BP-7', application_id=42)
        self.assertTrue(subject.startswith('New document on a student case / Dokumen baharu'))
        self.assertTrue(subject.endswith('— BP-7'))
        self.assertEqual(body.count('/admin/scholarship/42'), 3)
        en, ms, ta = 'A student has answered', 'Seorang pelajar telah menjawab', 'ஒரு மாணவர்'
        self.assertLess(body.index(en), body.index(ms))
        self.assertLess(body.index(ms), body.index(ta))
        self.assertNotIn('staff', (subject + body).lower())
