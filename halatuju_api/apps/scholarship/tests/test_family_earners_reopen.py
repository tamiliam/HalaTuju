"""Family list P2, review round 1 (engine): a stamped earner list never moves again.

The decision stamps the list (``earners_frozen_at``). From then on neither the list nor the stamp
moves: not on a reopen, a cancelled reopen, an award revert or a second decision. A stamped row back
at an undecided status (a reopen) reads its stored list, never the roster, with no fall-back to
tagged papers, and no student door changes it (the details PATCH, the route switch either way, the
profile PUT). Also here: a worked-out case counts the papers of the people on its list, and a
retired member on a pension ('retired_pension' since the job-list split of 9 Dec 2026) is on it like
any earner (owner ruling 8 Dec 2026), so her paper counts before and after the decision alike
(fix 2, as amended), and a working sibling on "other" with a
payslip or EPF tagged to them stays on the list when a sibling studies (fix 3).
Invented names only."""
from unittest import mock

from django.test import TestCase, override_settings

from apps.scholarship import award_revert, reopen
from apps.scholarship.family_earners import derives, evidence_roles
from apps.scholarship.income_engine import (
    effective_working_members, income_requirements, working_members)
from apps.scholarship.income_engine.household import _income_earning_members
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.services.blockers import document_unreadable_blockers
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, create_document, make_admin, make_application, make_cohort,
    make_org, make_student)
from apps.scholarship.tests.test_family_earners_more import _owed
from apps.scholarship.tests.test_family_earners_stamp import (
    _decide, _need_picture, _slip_with_pay, _stamp_case)

_BROTHER_AT_WORK = [{'role': 'brother', 'name': 'Sample Name C', 'occupation': 'factory'}]


def _frozen_pair(app):
    """The stored list and the stamp, as the database holds them now."""
    return ScholarshipApplication.objects.filter(pk=app.pk).values_list(
        'income_working_members', 'earners_frozen_at').get()


def _story_moved_in_the_database(app):
    """Your story moves under the row (the father stops working, the mother and a brother work):
    a re-run of the freeze would write ['mother', 'brother']."""
    ScholarshipApplication.objects.filter(pk=app.pk).update(
        father_occupation='unemployed', mother_occupation='clerk',
        other_family_members=_BROTHER_AT_WORK)
    app.refresh_from_db()
    return app


def _what_the_list_drives(app):
    """Who owes proof, the working members, the household income people."""
    return {'owed': _owed(app), 'blocks': income_requirements(app)['members'],
            'working': effective_working_members(app), 'stored': working_members(app),
            'income_people': _income_earning_members(app),
            'unreadable': document_unreadable_blockers(app)}


class _Desk:
    """A stamped case (decided at QC through the model save) and the same case reopened."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.super = make_admin('admin', super_admin=True)
        cls.cohort = make_cohort(owning_organisation=cls.org)

    def stamped(self, uid=None, **kw):
        fields = dict(income_route='salary', income_working_members=['mother'],
                      father_name='Sample Name A', father_occupation='factory',
                      mother_name='Sample Name B', mother_occupation='homemaker')
        fields.update(kw)
        if uid:
            fields['student'] = make_student(supabase_user_id=uid)
        app = make_application('awaiting_qc', outcome='recommend', cohort=self.cohort,
                               reviewer=make_admin('reviewer', owning_org=self.org), **fields)
        app = _decide(app, 'recommended')
        self.assertIsNotNone(app.earners_frozen_at)
        self.assertEqual(app.income_working_members, ['father'])
        return app

    def reopened(self, uid=None, **kw):
        app = self.stamped(uid, **kw)
        reopen.reopen_decision(app, by_admin=self.super, reason='Made-up reason.')
        app.refresh_from_db()
        self.assertEqual(app.status, 'interviewed')
        return app


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheListAndTheStampNeverMoveAgain(_Desk, TestCase):
    def test_reopen_then_cancel(self):
        app = self.stamped()
        before = _frozen_pair(app)
        reopen.reopen_decision(app, by_admin=self.super, reason='Made-up reason.')
        app.refresh_from_db()
        self.assertEqual(_frozen_pair(app), before)
        _story_moved_in_the_database(app)
        reopen.cancel_reopen(app)
        app.refresh_from_db()
        self.assertEqual(app.status, 'recommended')
        self.assertEqual(_frozen_pair(app), before)

    def test_reopen_then_a_real_second_decision(self):
        for second in ('recommended', 'rejected'):
            with self.subTest(second=second):
                app = self.reopened()
                before = _frozen_pair(app)
                _story_moved_in_the_database(app)
                reopen.close_reopen_with_change(app)
                row = _decide(app, second)
                self.assertEqual(row.status, second)
                self.assertEqual(_frozen_pair(row), before)

    def test_award_revert_to_the_pool(self):
        app = _decide(self.stamped(), 'awarded')
        before = _frozen_pair(app)
        _story_moved_in_the_database(app)
        award_revert.revert_to_pool(app)
        app.refresh_from_db()
        self.assertEqual(app.status, 'recommended')
        self.assertEqual(_frozen_pair(app), before)

    def test_award_revert_to_qc_then_the_qc_accepts(self):
        app = _decide(self.stamped(), 'awarded')
        before = _frozen_pair(app)
        _story_moved_in_the_database(app)
        with mock.patch.object(award_revert, 'divert_reasons', return_value=['rule_fails']):
            award_revert.revert_to_pool(app)
        app.refresh_from_db()
        self.assertEqual(app.status, 'interviewed')
        self.assertEqual(_frozen_pair(app), before)
        row = _decide(app, 'recommended')
        self.assertEqual(_frozen_pair(row), before)

    def test_an_old_unstamped_decided_row_derives_once_reopened_and_is_stamped_next_time(self):
        """Review round 1 (quiet, fix 4e): a row decided before P2 has no stamp. Reopened, it is
        worked out from Your story; at its next decision the list is stamped."""
        app = self.stamped()
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            earners_frozen_at=None, income_working_members=['mother'])
        app.refresh_from_db()
        reopen.reopen_decision(app, by_admin=self.super, reason='Made-up reason.')
        app.refresh_from_db()
        self.assertEqual(app.status, 'interviewed')
        self.assertTrue(derives(app))
        self.assertEqual(evidence_roles(app), ['father'])
        reopen.close_reopen_with_change(app)
        row = _decide(app, 'recommended')
        self.assertIsNotNone(row.earners_frozen_at)
        self.assertEqual(row.income_working_members, ['father'])


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestAYourStoryEditAfterAReopen(_Desk, TestCase):
    def test_nothing_the_list_drives_moves(self):
        uid = 'family-p2-reopen-story'
        app = self.reopened(uid)
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        _slip_with_pay(app, 'brother', 'RM 1,500.00')
        before = _what_the_list_drives(app)
        self.assertEqual(before['working'], ['father'])
        self.assertEqual(before['income_people'], ['father'])
        r = authed_client(uid).patch(
            f'/api/v1/scholarship/applications/{app.id}/',
            {'father_occupation': 'unemployed', 'other_family_members': _BROTHER_AT_WORK},
            format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        row = ScholarshipApplication.objects.get(pk=app.pk)
        self.assertEqual(row.father_occupation, 'unemployed')          # the edit landed
        self.assertEqual(row.other_family_members, _BROTHER_AT_WORK)
        self.assertEqual(_what_the_list_drives(row), before)
        self.assertEqual(_frozen_pair(row), (['father'], app.earners_frozen_at))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestNoStudentDoorMovesAStampedList(_Desk, TestCase):
    def test_the_details_patch_ignores_the_ticks(self):
        uid = 'family-p2-reopen-patch'
        app = self.reopened(uid)
        before = _frozen_pair(app)
        r = authed_client(uid).patch(
            f'/api/v1/scholarship/applications/{app.id}/',
            {'income_route': 'salary', 'income_working_members': ['mother', 'brother']},
            format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(r.json()['income_working_members'], ['father'])
        self.assertEqual(_frozen_pair(app), before)

    def test_the_route_switch_to_salary_ignores_the_ticks_and_logs_the_stored_list(self):
        uid = 'family-p2-reopen-salary'
        app = self.reopened(uid)
        before = _frozen_pair(app)
        with self.assertLogs('apps.scholarship.services', level='INFO') as logs:
            r = authed_client(uid).post(
                f'/api/v1/scholarship/applications/{app.id}/income-route/',
                {'income_route': 'salary', 'income_working_members': ['mother']}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(_frozen_pair(app), before)
        line = next(m for m in logs.output if 'income_route_switch' in m)
        self.assertIn("members=['father']", line)

    def test_the_route_switch_to_str_and_back_keeps_the_list(self):
        uid = 'family-p2-reopen-str'
        app = self.reopened(uid)
        before = _frozen_pair(app)
        client = authed_client(uid)
        url = f'/api/v1/scholarship/applications/{app.id}/income-route/'
        r = client.post(url, {'income_route': 'str', 'income_earner': 'father'}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        app.refresh_from_db()
        self.assertEqual(app.income_route, 'str')
        self.assertEqual(_frozen_pair(app), before)                     # not cleared
        r = client.post(url, {'income_route': 'salary', 'income_working_members': ['mother']},
                        format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(_frozen_pair(app), before)

    def test_the_profile_put_moves_the_story_not_the_list(self):
        uid = 'family-p2-reopen-profile'
        app = self.reopened(uid)
        before = _frozen_pair(app)
        body = {'father_name': 'Sample Name A', 'father_occupation': 'unemployed',
                'father_occupation_other': '', 'mother_name': 'Sample Name B',
                'mother_occupation': 'clerk', 'mother_occupation_other': '',
                'other_family_members': _BROTHER_AT_WORK, 'siblings_in_school': 0,
                'siblings_in_tertiary': 0, 'income_working_members': ['mother', 'brother']}
        r = authed_client(uid).put('/api/v1/profile/', body, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        row = ScholarshipApplication.objects.get(pk=app.pk)
        self.assertEqual(row.mother_occupation, 'clerk')                # the story synced
        self.assertEqual(_frozen_pair(row), before)
        self.assertEqual(effective_working_members(row), ['father'])


class TestAPensionersPaperCounts(TestCase):
    def test_the_figure_and_its_people_hold_across_the_decision(self):
        # owner ruling 8 Dec 2026: a retired member is an earner like any other, so her pension
        # statement (in the payslip slot) counts before the decision and after it. Since the
        # job-list split (owner 9 Dec 2026) that is "Retired, gets a pension" ('retired_pension').
        app = _stamp_case(mother_occupation='retired_pension')
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        _slip_with_pay(app, 'mother', 'RM 900.00')                     # a pension statement
        self.assertEqual(_income_earning_members(app), ['father', 'mother'])
        before = _need_picture(app)
        self.assertEqual(before['household']['read_total'], 2700.0)
        row = _decide(app)
        self.assertEqual(row.income_working_members, ['father', 'mother'])
        self.assertEqual(_income_earning_members(row), ['father', 'mother'])
        self.assertEqual(_need_picture(row), before)


class TestAStudyingSiblingWithAPayPaper(TestCase):
    def make(self):
        """The father works; a brother is on "other" with no helpful text; a sibling studies."""
        return make_application(
            'interviewing', income_route='salary', income_working_members=[],
            father_name='Sample Name A', father_occupation='factory',
            mother_name='Sample Name B', mother_occupation='homemaker',
            other_family_members=[{'role': 'brother', 'name': 'Sample Name C', 'occupation': 'other'}],
            siblings_in_school=1)

    def test_without_a_paper_the_sibling_is_left_out(self):
        app = self.make()
        self.assertEqual(evidence_roles(app), ['father'])
        self.assertEqual(effective_working_members(app), ['father'])
        self.assertEqual(_owed(app), ['father'])

    def test_a_tagged_payslip_or_epf_keeps_the_sibling(self):
        for doc_type in ('salary_slip', 'epf'):
            with self.subTest(doc_type=doc_type):
                app = self.make()
                create_document(app, doc_type, storage_path=f'p/{doc_type}', household_member='brother')
                self.assertEqual(evidence_roles(app), ['father', 'brother'])
                self.assertEqual(effective_working_members(app), ['father', 'brother'])   # need band
                self.assertEqual(_owed(app), ['father', 'brother'])                       # owes proof
                self.assertEqual(_income_earning_members(app), ['father', 'brother'])
