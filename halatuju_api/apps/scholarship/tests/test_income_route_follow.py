"""Request #88 Part 2, Rule 3: the income route follows the documents, at every stage.

The rule (``income_route_follow.align_route_to_documents``) runs at consent and each time an income
document finishes reading or is removed: a valid STR -> STR (both hold: STR); else complete salary
documents -> salary; neither -> no change. A switch writes the consent switch's log line, never
changes the status, sends no email about itself, and the asks it raises email as usual (3c). A
stamped row is judged on its frozen list whatever the route. Invented names; test ICs 030303 only.
"""
from unittest import mock

from django.core import mail
from django.db.models.query import QuerySet
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import income_route_follow, reopen
from apps.scholarship.family_earners import frozen_earners_as_if_salary, frozen_off_salary
from apps.scholarship.income_engine import effective_working_members
from apps.scholarship.income_route_follow import align_route_to_documents, follow_documents
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, create_document, make_admin, make_application, make_cohort,
    make_org, make_student)
from apps.scholarship.tests.test_family_earners_reopen_str import _FAMILY
from apps.scholarship.tests.test_family_earners_stamp import _decide, _slip_with_pay

ENGINE = 'apps.scholarship.income_engine'
SHOWN = 'apps.scholarship.income_shown'
VALID_STR = ('current', 'father')
NO_STR = (None, None)


def _signals(test, *, str_status, complete):
    """Patch the income signals the rule reads: the household STR and whether a cluster is complete."""
    patches = [
        mock.patch(f'{ENGINE}.household_str_status', return_value=str_status),
        mock.patch(f'{ENGINE}.member_cluster_complete', return_value=complete),
        mock.patch(f'{ENGINE}.cluster_income_matched', return_value=True),
        mock.patch(f'{SHOWN}.income_shown', return_value=mock.Mock(shown=complete)),
    ]
    for p in patches:
        p.start()
    test.addCleanup(lambda: [p.stop() for p in patches])


def _row(app):
    return ScholarshipApplication.objects.get(pk=app.pk)


class TestTheRule(TestCase):
    """The table, through the real switch (status and submission never move)."""

    def _run(self, *, route, str_status, complete):
        app = make_application('profile_complete', income_route=route,
                               income_earner='father' if route == 'str' else '',
                               income_working_members=['father'] if route == 'salary' else [])
        _slip_with_pay(app, 'father', 'RM 1,800.00')      # a tagged earner for the fall-back list
        _signals(self, str_status=str_status, complete=complete)
        with self.assertLogs('apps.scholarship', 'INFO') as logs:
            result = align_route_to_documents(app, by='test_follow')
            income_route_follow.logger.info('marker')     # assertLogs needs one line when nothing moved
        row = _row(app)
        self.assertEqual((row.status, row.profile_completed_at), (app.status, app.profile_completed_at))
        switches = [line for line in logs.output if 'income_route_switch' in line]
        return result, row, switches, True

    def test_str_route_no_str_complete_salary_goes_to_salary(self):
        result, row, switches, _ = self._run(route='str', str_status=NO_STR, complete=True)
        self.assertEqual((result, row.income_route, row.income_earner), ('salary', 'salary', ''))
        self.assertEqual(row.income_working_members, ['father'])
        self.assertEqual(len(switches), 1)
        self.assertIn('by=test_follow', switches[0])

    def test_back_to_salary_keeps_every_earner_not_only_the_complete_ones(self):
        """Review R3 round 1, S1: one complete earner moves the row to salary, and an earner whose
        papers are still missing goes with it (their income stays in; their ask stays open)."""
        app = make_application('profile_complete', income_route='str', income_earner='father',
                               income_working_members=[])
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        _slip_with_pay(app, 'mother', 'RM 1,200.00')
        _signals(self, str_status=NO_STR, complete=True)
        with mock.patch(f'{ENGINE}.member_cluster_complete', side_effect=lambda _a, m: m == 'father'):
            self.assertEqual(align_route_to_documents(app, by='test_follow'), 'salary')
        self.assertEqual(_row(app).income_working_members, ['father', 'mother'])

    def test_an_ic_only_homemaker_is_not_taken_as_an_earner(self):
        """Review R3 round 2: a person tagged only on an IC whom the family details list as not
        earning (often the STR's homemaker recipient) is not passed as a salary earner. (On a roster
        case the switch then keeps the worked-out list; the list handed over is what is pinned.)"""
        app = make_application('profile_complete', income_route='str', income_earner='mother',
                               income_working_members=[], mother_name='Mother Test',
                               mother_occupation='homemaker')
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        create_document(application=app, doc_type='parent_ic', household_member='mother',
                        storage_path=f'fake/parent_ic/mother/{app.id}')
        self.assertEqual(income_route_follow._salary_members(app, ['father', 'mother'], ['father']),
                         ['father'])

    def test_an_ic_only_person_the_details_do_not_rule_out_stays_an_earner(self):
        """Review R3 round 3, S2: an old case with no family details; the mother's IC is on file and
        her payslip is still being asked for. She goes with the switch, so her income and her ask
        stay."""
        app = make_application('profile_complete', income_route='str', income_earner='father',
                               income_working_members=[], mother_name='', mother_occupation='')
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        create_document(application=app, doc_type='parent_ic', household_member='mother',
                        storage_path=f'fake/parent_ic/mother/{app.id}')
        _signals(self, str_status=NO_STR, complete=True)
        with mock.patch(f'{ENGINE}.member_cluster_complete', side_effect=lambda _a, m: m == 'father'):
            self.assertEqual(align_route_to_documents(app, by='test_follow'), 'salary')
        self.assertEqual(_row(app).income_working_members, ['father', 'mother'])

    def test_salary_leaning_on_the_str_does_not_move_the_route(self):
        """Review R3 round 2: a cluster counted complete only because a not-yet-matched STR stands in
        (no income shown on its own) is not "complete salary documents"; the route stays."""
        app = make_application('shortlisted', income_route='str', income_earner='mother')
        _signals(self, str_status=NO_STR, complete=True)
        with mock.patch(f'{SHOWN}.income_shown', return_value=mock.Mock(shown=False)):
            self.assertEqual(align_route_to_documents(app, by='test_follow'), 'str')
        self.assertEqual(_row(app).income_route, 'str')

    def test_an_str_waiting_on_a_parent_card_holds_the_route(self):
        """Review R3 round 2: the STR is on file and not breached, but its recipient waits on the
        mother's IC: the route holds even with complete salary papers; once nothing waits, it moves."""
        app = make_application('shortlisted', income_route='str', income_earner='father')
        _signals(self, str_status=NO_STR, complete=True)
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        create_document(application=app, doc_type='str', storage_path=f'fake/str/{app.id}',
                        vision_fields={'fields': {'status': 'Lulus', 'year': '2026'}})
        with mock.patch(f'{ENGINE}.str_not_breached', return_value=True):
            for slots, near, want in (({'missing': ['mother'], 'unreadable': []}, '', 'str'),
                                      ({'missing': [], 'unreadable': ['mother']}, '', 'str'),
                                      ({'missing': [], 'unreadable': []}, 'mother', 'str'),
                                      ({'missing': [], 'unreadable': []}, '', 'salary')):
                with self.subTest(slots=slots, near=near), mock.patch(
                        'apps.scholarship.income_str_ownership.str_check2_ic_asks',
                        return_value=(slots, near)):
                    self.assertEqual(align_route_to_documents(_row(app), by='test_follow'), want)

    def test_salary_route_incomplete_with_a_valid_str_goes_to_str(self):
        result, row, switches, _ = self._run(route='salary', str_status=VALID_STR, complete=False)
        self.assertEqual((result, row.income_route, row.income_earner), ('str', 'str', 'father'))
        self.assertEqual(len(switches), 1)

    def test_both_hold_on_salary_goes_to_str(self):
        result, row, switches, _ = self._run(route='salary', str_status=VALID_STR, complete=True)
        self.assertEqual((result, row.income_route), ('str', 'str'))
        self.assertEqual(len(switches), 1)

    def test_both_hold_on_str_stays(self):
        result, row, switches, _ = self._run(route='str', str_status=VALID_STR, complete=True)
        self.assertEqual((result, row.income_route, switches), ('str', 'str', []))

    def test_no_route_yet(self):
        result, row, _s, _ = self._run(route='', str_status=VALID_STR, complete=True)
        self.assertEqual((result, row.income_route), ('str', 'str'))

    def test_no_route_yet_salary_only(self):
        result, row, _s, _ = self._run(route='', str_status=NO_STR, complete=True)
        self.assertEqual((result, row.income_route), ('salary', 'salary'))

    def test_no_route_yet_and_nothing_stays_empty(self):
        result, row, switches, _ = self._run(route='', str_status=NO_STR, complete=False)
        self.assertEqual((result, row.income_route, switches), ('', '', []))

    def test_neither_holds_no_change(self):
        for route in ('str', 'salary'):
            with self.subTest(route=route):
                result, row, switches, _ = self._run(route=route, str_status=NO_STR, complete=False)
                self.assertEqual((result, row.income_route, switches), (route, route, []))


class TestTheHook(TestCase):
    """``follow_documents``: income papers only, not on finished or awarded cases, locked, never
    re-entrant, never raises, and the caller's object carries the moved route."""

    def test_only_income_documents_run_the_check(self):
        app = make_application('profile_complete', income_route='str')
        with mock.patch.object(income_route_follow, 'align_route_to_documents') as align:
            follow_documents(app, 'offer_letter')
            follow_documents(app, 'results_slip')
            self.assertEqual(align.call_count, 0)
            follow_documents(app, 'salary_slip')
            self.assertEqual(align.call_count, 1)

    def test_no_op_on_finished_decided_and_awarded_cases(self):
        for stage in ('closed', 'rejected', 'expired', 'awarded', 'active', 'maintenance',
                      'awaiting_qc', 'recommended'):
            with self.subTest(stage=stage):
                outcome = {'awaiting_qc': 'recommend'}.get(stage)
                app = make_application(stage, outcome=outcome, income_route='str')
                with mock.patch.object(income_route_follow, 'align_route_to_documents') as align:
                    follow_documents(app, 'str')
                align.assert_not_called()
        app = make_application('submitted', income_route='str')
        app.status = 'withdrawn'
        app.save(update_fields=['status'])
        with mock.patch.object(income_route_follow, 'align_route_to_documents') as align:
            follow_documents(app, 'str')
        align.assert_not_called()

    def test_runs_at_every_open_stage(self):
        for stage in ('submitted', 'shortlisted', 'profile_complete', 'interviewing'):
            with self.subTest(stage=stage):
                app = make_application(stage, income_route='str')
                with mock.patch.object(income_route_follow, 'align_route_to_documents') as align:
                    follow_documents(app, 'str')
                align.assert_called_once()

    def test_takes_the_row_lock_and_copies_the_route_back(self):
        app = make_application('interviewing', income_route='str', income_earner='father')
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        _signals(self, str_status=NO_STR, complete=True)
        with mock.patch.object(QuerySet, 'select_for_update', autospec=True,
                               side_effect=lambda qs, *a, **k: qs) as lock:
            follow_documents(app, 'str')
        lock.assert_called_once()
        self.assertEqual((app.income_route, app.income_earner), ('salary', ''))
        self.assertEqual(_row(app).income_route, 'salary')

    def test_not_re_entrant(self):
        app = make_application('profile_complete', income_route='str')
        calls = []

        def nested(row, by):
            calls.append(by)
            follow_documents(row, 'salary_slip')     # a switch's own work never runs it again
            return row.income_route

        with mock.patch.object(income_route_follow, 'align_route_to_documents', side_effect=nested):
            follow_documents(app, 'str')
        self.assertEqual(len(calls), 1)

    def test_a_failure_is_logged_never_raised(self):
        app = make_application('profile_complete', income_route='str')
        with mock.patch.object(income_route_follow, 'align_route_to_documents',
                               side_effect=RuntimeError('boom')), \
                self.assertLogs('apps.scholarship.income_route_follow', 'ERROR'):
            follow_documents(app, 'str')
        self.assertEqual(_row(app).income_route, 'str')


@override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
class TestEmails(TestCase):
    """3c (owner, 2026-12-09): no email about the switch; an actionable ask it raises emails as usual
    (the re-announce stamp is cleared, so the hourly query email names it)."""

    def _app(self):
        app = make_application('profile_complete', income_route='str', income_earner='father',
                               query_raised_notified_at=timezone.now())
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        _signals(self, str_status=NO_STR, complete=True)
        return app

    def test_a_switch_that_raises_no_ask_sends_nothing(self):
        app = self._app()
        with mock.patch('apps.scholarship.resolution._ticketable_unresolved', return_value={}):
            follow_documents(app, 'str')
        row = _row(app)
        self.assertEqual(row.income_route, 'salary')
        self.assertIsNotNone(row.query_raised_notified_at)
        self.assertEqual(len(mail.outbox), 0)

    def test_an_actionable_ask_raised_by_the_switch_is_announced(self):
        from apps.scholarship.resolution import STUDENT_DOC_REQUEST_CODES
        code = sorted(STUDENT_DOC_REQUEST_CODES)[0]
        app = self._app()
        with mock.patch('apps.scholarship.resolution._ticketable_unresolved',
                        return_value={code: {'fact': 'income', 'params': {}}}), \
                mock.patch('apps.scholarship.resolution.family_raise_is_silent', return_value=False):
            follow_documents(app, 'str')
        row = _row(app)
        self.assertEqual(row.income_route, 'salary')
        self.assertTrue(row.resolution_items.filter(code=code, status='open').exists())
        self.assertIsNone(row.query_raised_notified_at)     # the hourly sweep emails this ask
        self.assertEqual(len(mail.outbox), 0)                # nothing sent about the switch itself


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestStampedRow(TestCase):
    """A decided-then-reopened row is judged on its FROZEN list whatever the route: salary -> STR ->
    salary. The verdict's readers on the stamped STR row still read nobody."""

    def test_salary_to_str_and_back(self):
        org = make_org()
        cohort = make_cohort(owning_organisation=org)
        app = make_application('awaiting_qc', outcome='recommend', cohort=cohort,
                               reviewer=make_admin('reviewer', owning_org=org),
                               student=make_student(supabase_user_id='follow-stamped'),
                               income_route='salary', income_working_members=['mother'], **_FAMILY)
        app = _decide(app, 'recommended')
        reopen.reopen_decision(app, by_admin=make_admin('admin', super_admin=True), reason='Made-up reason.')
        app = _row(app)
        self.assertEqual(app.status, 'interviewed')     # reopened: back to awaiting QC, still followed
        frozen = (app.income_working_members, app.earners_frozen_at)
        self.assertEqual(frozen[0], ['father', 'brother'])

        _signals(self, str_status=VALID_STR, complete=False)
        follow_documents(app, 'str')
        row = _row(app)
        self.assertEqual(row.income_route, 'str')
        self.assertEqual((row.income_working_members, row.earners_frozen_at), frozen)
        self.assertTrue(frozen_off_salary(row))
        self.assertEqual(effective_working_members(row, any_route=True), [])     # the verdict: nobody
        self.assertEqual(frozen_earners_as_if_salary(row), ['father', 'brother'])

        mock.patch.stopall()
        _signals(self, str_status=NO_STR, complete=True)
        follow_documents(row, 'salary_slip')
        row = _row(app)
        self.assertEqual(row.income_route, 'salary')
        self.assertEqual((row.income_working_members, row.earners_frozen_at), frozen)

    def test_an_empty_frozen_list_never_moves_the_row_to_salary(self):
        """A stamped row whose family had no earner stores []: "salary papers complete" is not true by
        default (no all() over nothing), so the row stays where it is."""
        app = make_application('interviewing', income_route='str', income_working_members=['father'])
        stamped_at = timezone.now()
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            income_working_members=[], earners_frozen_at=stamped_at)
        app = _row(app)
        self.assertEqual(frozen_earners_as_if_salary(app), [])

        _signals(self, str_status=NO_STR, complete=True)
        follow_documents(app, 'salary_slip')
        row = _row(app)
        self.assertEqual(row.income_route, 'str')
        self.assertEqual((row.income_working_members, row.earners_frozen_at), ([], stamped_at))

    def test_the_helper_reads_nobody_on_an_unstamped_row(self):
        app = make_application('interviewing', income_route='str', income_working_members=['father'])
        self.assertEqual(frozen_earners_as_if_salary(app), [])


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestHookPoints(TestCase):
    """Every path where an income paper's read completes or it is removed calls the check."""

    def test_student_remove(self):
        student = make_student(supabase_user_id='follow-remove')
        app = make_application('profile_complete', student=student, income_route='str',
                               income_earner='father')
        doc = create_document(application=app, doc_type='str', storage_path='p/str.png')
        _signals(self, str_status=NO_STR, complete=True)
        with mock.patch(f'{ENGINE}.effective_working_members', return_value=['father']):
            r = authed_client('follow-remove').delete(f'/api/v1/scholarship/documents/{doc.id}/')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertFalse(ApplicantDocument.objects.filter(pk=doc.pk).exists())
        self.assertEqual(_row(app).income_route, 'salary')

    def test_upload_judge(self):
        from apps.scholarship import upload_read
        app = make_application('profile_complete', income_route='str')
        doc = create_document(application=app, doc_type='parent_ic', storage_path='p/ic.png',
                              household_member='father')
        with mock.patch('apps.scholarship.income_route_follow.follow_documents') as hook:
            upload_read.judge(app, doc, staged=False, stale_ids=[], existing_live=None)
        hook.assert_called_once_with(app, 'parent_ic')

    def test_re_read(self):
        from apps.scholarship import reextract
        app = make_application('profile_complete', income_route='str')
        doc = create_document(application=app, doc_type='parent_ic', storage_path='p/ic.png')
        with mock.patch('apps.scholarship.income_route_follow.follow_documents') as hook, \
                mock.patch.object(reextract._vision, 'run_vision_for_document'):
            self.assertTrue(reextract.reextract_document(doc))
        hook.assert_called_once_with(app, 'parent_ic')

    def test_re_run_promotion(self):
        from apps.scholarship import rerun_rejudge
        app = make_application('profile_complete', income_route='str')
        doc = create_document(application=app, doc_type='str', storage_path='p/str.png')
        with mock.patch.object(rerun_rejudge, '_rerun_rejudge_in_slot', return_value=(doc, True)), \
                mock.patch('apps.scholarship.income_route_follow.follow_documents') as hook:
            self.assertTrue(rerun_rejudge.rejudge_after_rerun(doc))
        hook.assert_called_once_with(app, 'str')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestPartOneGuardKept(TestCase):
    """Item 5: Part 1's guard is kept as it is. After consent a tap to STR with no STR on file is
    still allowed (it opens the only STR upload door) and the switch itself runs no check; the next
    income read moves the route to what the documents show."""

    def test_after_consent_the_tap_stands_until_a_read(self):
        student = make_student(supabase_user_id='follow-guard')
        app = make_application('profile_complete', student=student, income_route='salary',
                               income_working_members=['father'])
        _signals(self, str_status=NO_STR, complete=True)
        r = authed_client('follow-guard').post(
            f'/api/v1/scholarship/applications/{app.id}/income-route/',
            {'income_route': 'str', 'income_earner': 'father'}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(_row(app).income_route, 'str')
        with mock.patch(f'{ENGINE}.effective_working_members', return_value=['father']):
            follow_documents(app, 'salary_slip')
        self.assertEqual(_row(app).income_route, 'salary')
