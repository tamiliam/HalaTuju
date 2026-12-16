"""TD-921 [H] (closes TD-780): "Allow more uploads" on a document slot, logged and capped (Q1=A: 4 a grant,
8 a slot). The route `admin/scholarship/applications/<pk>/documents/allow-more/` (GET the slots, POST a grant),
who may (`manage_gates.may_call_grant_uploads`: the rule of `may_reopen`, or the assigned reviewer of an open
case), the gate order, the per-status answer, the SlotBook arithmetic after a grant, the log, and the cap under a
stale read. Migration 0227 is pinned too. The assigned-reviewer case, the served `can_grant_uploads`
(`may_grant_uploads`) and the per-slot `grant_open` / `can_grant` (TD-NEW-grant-button-closed-case) are covered
in `test_upload_grants_reviewer`.
"""
import json
from datetime import timedelta
from importlib import import_module
from unittest.mock import patch

from django.core import mail
from django.db import connection, migrations, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses.models import PartnerAdmin
from apps.scholarship import document_replace, surface_gates
from apps.scholarship.document_replace import GRANT_MAX_EACH, GRANT_MAX_TOTAL, SlotBook
from apps.scholarship.models import (
    ApplicantDocument, DocumentSlotGrant, DocumentSlotReplaces, InterviewSession, ResolutionItem,
)
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org,
)
from apps.scholarship.views_admin.base import b40_scope, reads_case, served_write_flags

APPS = '/api/v1/admin/scholarship/applications/'
REASON = 'The payslip is cut off at the bottom.'
SLIP = {'doc_type': 'salary_slip', 'household_member': 'father', 'request_code': ''}
REFUSED = (401, 403, 404)
#: Who may grant: the callers who may reopen (`test_td921_no_widening.REOPEN`), and since
#: TD-NEW-grant-button-closed-case the reviewer the open case is assigned to (`test_upload_grants_reviewer`).
GRANTERS = {'super', 'org_admin', 'org_admin_null', 'approve_qc', 'reviewer'}


def _url(app):
    return f'{APPS}{app.id}/documents/allow-more/'


def _fill(app, doc_type='salary_slip', member='father', n=4):
    """A slot that has taken `n` uploads (the counter row, as the upload door leaves it)."""
    ApplicantDocument.objects.create(application=app, doc_type=doc_type, household_member=member,
                                     storage_path='first')
    DocumentSlotReplaces.objects.create(application=app, doc_type=doc_type, household_member=member,
                                        request_code='', uploads=n, last_upload_at=timezone.now())


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = make_org()
        cls.cohort = make_cohort(owning_organisation=org)
        cls.reviewer = make_admin('reviewer', owning_org=org)
        null_lead = make_admin('org_admin', owning_org=org)
        PartnerAdmin.objects.filter(pk=null_lead.pk).update(permissions=None)
        null_lead.refresh_from_db()
        cls.who = {
            'super': make_admin('admin', super_admin=True),
            'org_admin': make_admin('org_admin', owning_org=org),
            'org_admin_null': null_lead,
            'approve_qc': make_admin('reviewer', owning_org=org,
                                     permissions=['review', 'see_all', 'qc', 'students.approve']),
            'approve_only': make_admin('admin', owning_org=org, permissions=['students.approve']),
            'manage_only': make_admin('admin', owning_org=org, permissions=['students.manage']),
            'qc': make_admin('qc', owning_org=org),
            'reviewer': cls.reviewer,
            'file_manager': make_admin('admin', owning_org=org),
            'outsider': make_admin('org_admin', owning_org=make_org()),
        }
        cls.lead = cls.who['org_admin']

    def case(self, stage='interviewing', **kw):
        return make_application(stage, cohort=self.cohort, reviewer=self.reviewer, **kw)

    def grant(self, app, extra=1, reason=REASON, who=None, **slot):
        body = {**SLIP, **slot, 'extra': extra, 'reason': reason}
        return authed_client(who or self.lead).post(_url(app), body, format='json')


class TestWhoMayGrant(_Base):
    def codes(self, send):
        got = {}
        for name, admin in self.who.items():
            with transaction.atomic():
                got[name] = send(authed_client(admin), self.case()).status_code
                transaction.set_rollback(True)
        return got

    def assert_passes(self, got):
        wrong = {n: c for n, c in got.items() if (c != 200 if n in GRANTERS else c not in REFUSED)}
        self.assertEqual(wrong, {}, got)

    def test_the_post_opens_to_the_reopen_callers_and_the_assigned_reviewer(self):
        got = self.codes(lambda c, app: c.post(_url(app), {**SLIP, 'extra': 1, 'reason': REASON}, format='json'))
        self.assert_passes(got)
        # the assigned reviewer now passes (TD-NEW-grant-button-closed-case); QC (no key) is 403, the other
        # organisation's lead 404
        self.assertEqual((got['reviewer'], got['qc'], got['outsider']), (200, 403, 404))

    def test_the_get_opens_to_the_same_callers(self):
        self.assert_passes(self.codes(lambda c, app: c.get(_url(app))))

    def test_no_session_is_401_and_an_unknown_case_404(self):
        self.assertEqual(APIClient().post(_url(self.case()), {}, format='json').status_code, 401)
        self.assertEqual(authed_client(self.lead).get(f'{APPS}999999/documents/allow-more/').status_code, 404)

    def test_the_case_detail_serves_the_flag_from_the_same_rule(self):
        app = self.case()
        for name, expect in (('super', True), ('org_admin', True), ('qc', False), ('reviewer', True)):
            resp = authed_client(self.who[name]).get(f'{APPS}{app.id}/')
            self.assertEqual(resp.status_code, 200, (name, resp.content[:200]))
            self.assertIs(resp.json()['can_grant_uploads'], expect, name)


class TestAScholarFileReaderIsNotServedADoorItCannotPass(_Base):
    """Review round 1 (L1): "Manage applications" with only the scholar-file read (no `see_all`, `review` or
    `qc`, so B40 scope 'none'). Every reopen and grant door asks `_scoped_application` first, which answers
    403, so the served flags must say False too: the flag is the doors' own rule, never wider."""

    def setUp(self):
        self.file_only = make_admin('admin', owning_org=self.cohort.owning_organisation,
                                    permissions=['scholars.view', 'scholars.approve', 'students.manage'])

    def test_no_flag_and_every_door_refuses(self):
        app = self.case('maintenance')
        admin = self.file_only
        # the branch that was dropped: the key and the scholar-file read, with no B40 scope
        self.assertEqual((surface_gates.may_manage_applications(admin), b40_scope(admin), reads_case(admin, app)),
                         (True, 'none', True))
        flags = served_write_flags(admin, app)
        self.assertEqual((flags['can_reopen_decision'], flags['can_grant_uploads']), (False, False))
        client = authed_client(admin)
        self.assertEqual(client.post(f'{APPS}{app.id}/reopen-decision/', {'reason': 'a second look'},
                                     format='json').status_code, 403)
        self.assertEqual(client.post(f'{APPS}{app.id}/cancel-reopen/', {}, format='json').status_code, 403)
        self.assertEqual(client.get(_url(app)).status_code, 403)
        self.assertEqual(client.post(_url(app), {**SLIP, 'extra': 1, 'reason': REASON},
                                     format='json').status_code, 403)
        self.assertFalse(DocumentSlotGrant.objects.filter(application=app).exists())


class TestTheBody(_Base):
    def test_extra_one_to_four_is_taken(self):
        for extra in range(1, GRANT_MAX_EACH + 1):
            with self.subTest(extra=extra):
                resp = self.grant(self.case(), extra)
                self.assertEqual(resp.status_code, 200, resp.content)
                self.assertEqual(resp.json()['extra'], extra)

    def test_any_other_extra_is_bad_extra(self):
        for extra in (0, 5, -1, '2', 2.5, True, None):
            with self.subTest(extra=extra):
                resp = self.grant(self.case(), extra)
                self.assertEqual((resp.status_code, resp.json()['code']), (400, 'bad_extra'))

    def test_a_reason_under_ten_characters_is_refused(self):
        for reason in ('', 'too short', '   padded   ', None):
            with self.subTest(reason=reason):
                resp = self.grant(self.case(), reason=reason)
                self.assertEqual((resp.status_code, resp.json()['code']), (400, 'reason_required'))

    def test_a_slot_the_case_cannot_have_is_bad_slot(self):
        app = self.case()
        for slot in ({'doc_type': 'passport_photo_x'}, {'household_member': 'cousin'},
                     {'request_code': 'officer_9'}, {'household_member': 7}):
            with self.subTest(slot=slot):
                resp = self.grant(app, **slot)
                self.assertEqual((resp.status_code, resp.json()['code']), (400, 'bad_slot'))
        ResolutionItem.objects.create(application=app, code='officer_9', doc_type='salary_slip', kind='doc',
                                      source='officer', status='open', params={'household_member': 'father'})
        self.assertEqual(self.grant(app, request_code='officer_9').status_code, 200)

    def test_the_gate_order(self):
        closed = self.case('closed')
        self.assertEqual(self.grant(closed, 9).json()['code'], 'bad_extra')                 # 400 before 409
        self.assertEqual(self.grant(closed, 1, reason='x', doc_type='nope').json()['code'], 'reason_required')
        self.assertEqual(self.grant(closed, 1, doc_type='nope').json()['code'], 'bad_slot')
        self.assertEqual(self.grant(closed, 1).json()['code'], 'case_closed')
        self.assertEqual(self.grant(self.case('awaiting_qc', outcome='recommend')).json()['code'],
                         'documents_locked')


class TestThePerStatusAnswer(_Base):
    """409 `case_closed` for a case that ended (unless reopened); 409 `documents_locked` where the student's
    own documents lock holds the type (`document_lock.doc_type_open`); otherwise the grant goes in."""

    def answer(self, app, doc_type='salary_slip'):
        member = 'father' if doc_type == 'salary_slip' else ''
        resp = self.grant(app, doc_type=doc_type, household_member=member)
        return resp.status_code if resp.status_code == 200 else resp.json()['code']

    def test_each_stage(self):
        cases = [
            ('submitted', {}, 200), ('shortlisted', {}, 200), ('profile_complete', {}, 200),
            ('assigned', {}, 200), ('interviewing', {}, 200),
            ('awaiting_qc', {'outcome': 'recommend'}, 'documents_locked'),
            ('recommended', {}, 'documents_locked'), ('awarded', {}, 'documents_locked'),
            ('active', {}, 'documents_locked'), ('maintenance', {}, 'documents_locked'),
            ('closed', {}, 'case_closed'), ('rejected', {}, 'case_closed'), ('expired', {}, 'case_closed'),
            ('shortlisted', {'status': 'withdrawn'}, 'case_closed'),
        ]
        for stage, kw, want in cases:
            with self.subTest(stage=stage, **kw):
                self.assertEqual(self.answer(self.case(stage, **kw)), want)

    def test_a_submitted_interview_locks_and_the_open_types_stay_open(self):
        app = self.case('interviewing')
        InterviewSession.objects.create(application=app, status='submitted')
        self.assertEqual(self.answer(app), 'documents_locked')
        self.assertEqual(self.answer(self.case('active'), 'bank_statement'), 200)
        self.assertEqual(self.answer(self.case('maintenance'), 'semester_result'), 200)

    def test_after_the_lock_a_grant_follows_the_type_never_an_ask(self):
        """A grant still goes in for an exempt type nobody asked for, and an open ask for another paper
        (TD-1075: the student's own upload door) opens no grant."""
        app = self.case('awaiting_qc', outcome='recommend')
        self.assertFalse(ResolutionItem.objects.filter(application=app).exists())
        self.assertEqual(self.answer(app, 'higher_results'), 200)
        ResolutionItem.objects.create(application=app, source='officer', code='officer_1', kind='doc',
                                      doc_type='salary_slip', params={'household_member': 'father'})
        self.assertEqual(self.answer(app), 'documents_locked')

    def test_a_reopened_decision_opens_an_ended_case(self):
        self.assertEqual(self.answer(self.case('rejected', decision_reopened_at=timezone.now())), 200)


class TestTheCapAndTheLog(_Base):
    def test_four_and_four_then_one_more_is_refused_with_none_left(self):
        app = self.case()
        self.assertEqual(self.grant(app, 4).json()['granted'], 4)
        self.assertEqual(self.grant(app, 4).json()['granted'], GRANT_MAX_TOTAL)
        resp = self.grant(app, 1)
        self.assertEqual((resp.status_code, resp.json()), (409, {'error': 'grant_cap_reached',
                                                                 'code': 'grant_cap_reached', 'left': 0}))
        self.assertEqual(DocumentSlotGrant.objects.filter(application=app).count(), 2)

    def test_a_refusal_names_what_is_left(self):
        app = self.case()
        self.grant(app, 3)
        self.grant(app, 3)
        resp = self.grant(app, 3)
        self.assertEqual((resp.status_code, resp.json()['left']), (409, 2))
        self.assertEqual(self.grant(app, 2).status_code, 200)

    def test_one_log_row_per_grant_and_the_counter_sums_them(self):
        app = self.case()
        _fill(app)
        self.grant(app, 2)
        self.grant(app, 3, reason='Second copy was blurred too.', who=self.who['super'])
        rows = list(DocumentSlotGrant.objects.filter(application=app).order_by('pk')
                    .values_list('doc_type', 'household_member', 'request_code', 'extra', 'granted_after',
                                 'reason', 'granted_by_id', 'granted_by_email'))
        self.assertEqual(rows, [
            ('salary_slip', 'father', '', 2, 2, REASON, self.lead.id, self.lead.email),
            ('salary_slip', 'father', '', 3, 5, 'Second copy was blurred too.', self.who['super'].id,
             self.who['super'].email)])
        self.assertTrue(all(r[-1].endswith('example.test') for r in rows))
        self.assertEqual(DocumentSlotReplaces.objects.get(application=app, doc_type='salary_slip').granted, 5)

    def test_the_answer_and_no_message_to_the_student(self):
        app = self.case()
        _fill(app)
        resp = self.grant(app, 2)
        self.assertEqual(resp.json(), {'granted': 2, 'extra': 2, 'uploads': 4, 'allowed_left': 2,
                                       'grant_max_each': 4, 'grant_max_total': 8})
        self.assertEqual(mail.outbox, [])

    def test_a_grant_read_before_another_committed_cannot_pass_the_cap(self):
        # The test database is SQLite, which ignores `select_for_update` and cannot run two writers at once, so
        # (as `test_status_lock` does) the race is staged: the losing grant holds a read taken BEFORE the winner
        # committed. The UPDATE itself refuses it, so nothing is written.
        app = self.case()
        self.grant(app, 4)
        self.grant(app, 4)                                                     # the winner: 8 in all
        stale = {'father': 4}                                                  # what the loser read
        with patch.object(document_replace, '_locked_grants', return_value=stale):
            resp = self.grant(app, 4)
        self.assertEqual((resp.status_code, resp.json()['left']), (409, 0))
        self.assertEqual(DocumentSlotReplaces.objects.get(application=app).granted, GRANT_MAX_TOTAL)
        self.assertEqual(DocumentSlotGrant.objects.filter(application=app).count(), 2)

    def test_the_other_order_a_smaller_winner_still_holds_the_cap(self):
        app = self.case()
        self.grant(app, 4)
        self.grant(app, 1)                                                     # the winner: 5 in all
        with patch.object(document_replace, '_locked_grants', return_value={'father': 4}):
            resp = self.grant(app, 4)                                          # 4 + 4 read as room
        self.assertEqual((resp.status_code, resp.json()['left']), (409, 3))
        self.assertEqual(DocumentSlotReplaces.objects.get(application=app).granted, 5)

    def test_the_get_serves_slots_and_grants_with_a_name_never_an_email(self):
        app = self.case()
        _fill(app)
        self.grant(app, 2)
        body = authed_client(self.who['super']).get(_url(app)).json()
        self.assertEqual((body['grant_max_each'], body['grant_max_total']), (4, 8))
        (slot,) = body['slots']
        grants = slot.pop('grants')
        self.assertEqual(slot, {'doc_type': 'salary_slip', 'household_member': 'father', 'request_code': '',
                                'uploads': 4, 'granted': 2, 'allowed_left': 2, 'grant_open': True,
                                'can_grant': True, 'prompt': ''})
        self.assertEqual([(g['by_name'], g['extra']) for g in grants], [(self.lead.name, 2)])
        self.assertIn('when', grants[0])
        self.assertNotIn('@', json.dumps(body))


class TestTheSlotBookAfterAGrant(_Base):
    def book(self, app):
        return SlotBook(app), ['father']

    def test_after_consent_a_grant_moves_every_limit_up(self):
        app = self.case()
        _fill(app)
        book, m = self.book(app)
        self.assertEqual((book.allowed('salary_slip', m, ''), book.replaces_left('salary_slip', m, '')), (False, 0))
        self.grant(app, 2)
        book, m = self.book(app)
        self.assertEqual((book.granted('salary_slip', m, ''), book.allowed('salary_slip', m, ''),
                          book.replaces_left('salary_slip', m, ''), book.uploads_left('salary_slip', m, '')),
                         (2, True, 2, 2))
        DocumentSlotReplaces.objects.filter(application=app).update(uploads=6)
        book, m = self.book(app)
        self.assertEqual((book.allowed('salary_slip', m, ''), book.replaces_left('salary_slip', m, '')), (False, 0))

    def test_a_fresh_slot_shows_three_plus_the_grant(self):
        app = self.case()
        _fill(app, n=1)
        self.grant(app, 4)
        book, m = self.book(app)
        self.assertEqual((book.replaces_left('salary_slip', m, ''), book.uploads_left('salary_slip', m, '')), (7, 7))

    def test_before_consent_a_blocking_slot_reaches_eight_plus_the_grant(self):
        app = self.case('shortlisted')
        _fill(app, n=8)
        blocking = ({('salary_slip', 'father', '')}, set())
        with patch('apps.scholarship.services.consent_blockers.consent_blocking_slots', return_value=blocking):
            book, m = self.book(app)
            self.assertEqual((book.allowed('salary_slip', m, ''), book.support_only('salary_slip', m, '')),
                             (False, True))
            self.grant(app, 3)
            book, m = self.book(app)
            self.assertEqual((book.allowed('salary_slip', m, ''), book.replaces_left('salary_slip', m, ''),
                              book.support_only('salary_slip', m, '')), (True, 3, False))
            DocumentSlotReplaces.objects.filter(application=app).update(uploads=11)
            book, m = self.book(app)
            self.assertEqual(book.allowed('salary_slip', m, ''), False)

    def test_before_consent_a_slot_that_does_not_block_gets_the_grant_only(self):
        app = self.case('shortlisted')
        _fill(app, n=4)
        self.grant(app, 1)
        with patch('apps.scholarship.services.consent_blockers.consent_blocking_slots', return_value=(set(), set())):
            book, m = self.book(app)
            self.assertEqual((book.allowed('salary_slip', m, ''), book.replaces_left('salary_slip', m, '')), (True, 1))
            DocumentSlotReplaces.objects.filter(application=app).update(uploads=5)
            book, m = self.book(app)
            self.assertEqual(book.allowed('salary_slip', m, ''), False)

    def test_an_ask_again_stamp_lifts_nothing_an_officer_request_still_does(self):
        app = self.case()
        _fill(app)
        later = (timezone.now() + timedelta(minutes=5)).isoformat()
        ResolutionItem.objects.create(application=app, code='salary_slip_recheck', doc_type='salary_slip',
                                      kind='doc', source='system', status='open',
                                      params={'household_member': 'father', document_replace.ASKED_AGAIN_AT: later})
        book, m = self.book(app)
        self.assertEqual(book.allowed('salary_slip', m, ''), False)


class TestMigration0227(TestCase):
    """Additive only, numbered 0227 on main's leaf 0225 (0226 unused; #74 is 0228), and its hand SQL turns RLS on."""

    def test_it_is_additive_and_its_dependencies(self):
        mod = import_module('apps.scholarship.migrations.0227_document_slot_grants')
        ops = mod.Migration.operations
        self.assertEqual([type(op) for op in ops], [migrations.AddField, migrations.CreateModel])
        self.assertEqual(ops[0].field.db_default, 0)                    # the still-serving image inserts
        self.assertIn(('scholarship', '0225_first_submitted_at'), mod.Migration.dependencies)
        doc = mod.__doc__
        for line in ('ALTER TABLE public.document_slot_grants ENABLE ROW LEVEL SECURITY;',
                     'CREATE POLICY document_slot_grants_service_role ON public.document_slot_grants',
                     "INSERT INTO django_migrations (app, name, applied) VALUES ('scholarship', "
                     "'0227_document_slot_grants', now());",
                     'DROP TABLE "document_slot_grants";'):
            self.assertIn(line, doc)
        self.assertNotIn('DROP DEFAULT', doc)


class TestMigration0227BackAndForth(TransactionTestCase):
    """The migration runs backwards (the column and the table go) and forwards again (both come back)."""

    def _cols(self, table):
        with connection.cursor() as cur:
            return [c.name for c in connection.introspection.get_table_description(cur, table)]

    def test_backwards_and_forwards(self):
        before = ('scholarship', '0225_first_submitted_at')
        target = ('scholarship', '0227_document_slot_grants')
        executor = MigrationExecutor(connection)
        leaves = executor.loader.graph.leaf_nodes()
        try:
            executor.migrate([before])
            tables = connection.introspection.table_names()
            self.assertNotIn('document_slot_grants', tables)
            self.assertNotIn('granted', self._cols('document_slot_replaces'))
            executor = MigrationExecutor(connection)
            executor.migrate([target])
            self.assertIn('document_slot_grants', connection.introspection.table_names())
            self.assertIn('granted', self._cols('document_slot_replaces'))
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(leaves)
