"""Request #90 P2e: ``required_doc_rows``, the Documents panel lists every required document
(key document v1.2, "The Documents panel"). Synthetic data only."""
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.scholarship.serializers_admin.detail_blocks import required_doc_rows
from apps.scholarship.tests.factories import create_document, make_application
from apps.scholarship.tests.test_income_evidence_homes import (
    FATHER_NAME, FATHER_NRIC, IncomeHomesBase, _doc, _str_doc)


def _snapshot(**docs):
    """A frozen requirements copy (what a submitted application reads); ``required_documents`` reads it."""
    base = {'ic': 'required', 'results_slip': 'required', 'offer_letter': 'required', 'income_proof': 'required'}
    return {'captured_at': '2026-12-01T00:00:00+00:00', 'documents': {**base, **docs}, 'questions': {}}


def by_type(rows):
    return {r['doc_type']: (r['card'], r['state']) for r in rows}


class RequiredDocRowsTests(TestCase):
    def test_nothing_uploaded_lists_each_required_document_missing_and_income_waiting(self):
        app = make_application('shortlisted')
        app.income_route = ''
        rows = by_type(required_doc_rows(app))
        self.assertEqual(rows['ic'], ('identity', 'missing'))
        self.assertEqual(rows['results_slip'], ('academic', 'missing'))
        self.assertEqual(rows['offer_letter'], ('pathway', 'missing'))
        self.assertEqual(rows['income_proof'], ('income', 'waiting'))

    def test_an_uploaded_document_is_uploaded(self):
        app = make_application('shortlisted')
        create_document(app, 'ic')
        self.assertEqual(by_type(required_doc_rows(app))['ic'], ('identity', 'uploaded'))

    def test_a_replaced_copy_does_not_count(self):
        app = make_application('shortlisted')
        create_document(app, 'ic', superseded_at=timezone.now())
        self.assertEqual(by_type(required_doc_rows(app))['ic'], ('identity', 'missing'))

    def test_a_higher_results_upload_does_not_satisfy_a_required_results_slip(self):
        # The gate judges each required type on its own (required_types.issubset(present)).
        app = make_application('shortlisted')
        create_document(app, 'higher_results')
        self.assertEqual(by_type(required_doc_rows(app))['results_slip'], ('academic', 'missing'))

    def test_a_results_slip_does_not_satisfy_a_required_higher_results_row(self):
        app = make_application('shortlisted')
        app.requirements_snapshot = _snapshot(results_slip='optional', higher_results='required')
        create_document(app, 'results_slip')
        self.assertEqual(by_type(required_doc_rows(app))['higher_results'], ('academic', 'missing'))

    def test_income_is_not_waiting_once_the_route_is_chosen(self):
        app = make_application('shortlisted')
        app.income_route = 'str'
        self.assertNotIn('income_proof', by_type(required_doc_rows(app)))

    def test_rows_come_in_card_order(self):
        app = make_application('shortlisted')
        app.income_route = ''
        cards = [r['card'] for r in required_doc_rows(app)]
        self.assertEqual(cards, ['identity', 'academic', 'pathway', 'income'])


class RequiredDocRowsProgrammeConfigTests(TestCase):
    """The programme's own set decides the rows (make_application alone uses the platform defaults)."""

    def test_a_higher_route_student_has_a_higher_results_row_and_no_results_slip_row(self):
        app = make_application('shortlisted')
        app.requirements_snapshot = _snapshot(results_slip='optional', higher_results='required')
        rows = by_type(required_doc_rows(app))
        self.assertNotIn('results_slip', rows)
        self.assertEqual(rows['higher_results'], ('academic', 'missing'))

    def test_a_required_photo_or_statement_is_a_missing_additional_row(self):
        app = make_application('shortlisted')
        app.requirements_snapshot = _snapshot(photo='required', statement_of_intent='required')
        rows = by_type(required_doc_rows(app))
        self.assertEqual(rows['photo'], ('additional', 'missing'))
        self.assertEqual(rows['statement_of_intent'], ('additional', 'missing'))
        create_document(app, 'photo')
        self.assertEqual(by_type(required_doc_rows(app))['photo'], ('additional', 'uploaded'))

    def test_an_optional_extra_has_no_row(self):
        app = make_application('shortlisted')
        app.requirements_snapshot = _snapshot(photo='optional', water_bill='optional')
        rows = by_type(required_doc_rows(app))
        self.assertNotIn('photo', rows)
        self.assertNotIn('water_bill', rows)

    def test_a_submitted_case_reads_the_frozen_snapshot_not_the_live_catalogue(self):
        app = make_application('shortlisted')
        app.requirements_snapshot = _snapshot(ic='off', photo='required')
        rows = by_type(required_doc_rows(app))
        self.assertNotIn('ic', rows)
        self.assertEqual(rows['photo'], ('additional', 'missing'))

    def test_a_required_water_bill_not_on_file_is_a_missing_income_row(self):
        app = make_application('shortlisted')
        app.income_route = 'str'
        app.requirements_snapshot = _snapshot(water_bill='required')
        self.assertEqual(by_type(required_doc_rows(app))['water_bill'], ('income', 'missing'))
        create_document(app, 'water_bill')
        self.assertEqual(by_type(required_doc_rows(app))['water_bill'], ('income', 'uploaded'))


class RequiredDocRowsIncomeRouteTests(TestCase):
    """Once the route is chosen the gate's own compulsory income slots are served (review round 2)."""

    def _income(self, app):
        return [(r['doc_type'], r.get('member', ''), r['state']) for r in required_doc_rows(app) if r['card'] == 'income']

    def test_str_route_with_nothing_uploaded_serves_missing_str_and_earner_ic(self):
        app = make_application('shortlisted')
        app.income_route, app.income_earner = 'str', 'father'
        income = self._income(app)
        self.assertIn(('str', '', 'missing'), income)
        self.assertIn(('parent_ic', 'father', 'missing'), income)
        self.assertNotIn('income_proof', [i[0] for i in income])

    def test_an_unread_str_is_checking_not_uploaded(self):
        app = make_application('shortlisted')
        app.income_route, app.income_earner = 'str', 'father'
        create_document(app, 'str')
        create_document(app, 'parent_ic', household_member='father')
        income = self._income(app)
        self.assertIn(('str', '', 'checking'), income)
        self.assertIn(('parent_ic', 'father', 'uploaded'), income)

    def test_str_route_with_no_earner_chosen_serves_income_incomplete(self):
        app = make_application('shortlisted')
        app.income_route, app.income_earner = 'str', ''
        self.assertEqual(self._income(app), [('income_incomplete', '', 'missing')])

    def test_salary_route_with_no_member_serves_income_incomplete(self):
        app = make_application('shortlisted')
        app.income_route, app.income_working_members = 'salary', []
        self.assertEqual(self._income(app), [('income_incomplete', '', 'missing')])

    def test_salary_route_serves_each_members_ic_and_evidence(self):
        app = make_application('shortlisted')
        app.income_route, app.income_working_members = 'salary', ['father']
        income = self._income(app)
        self.assertIn(('parent_ic', 'father', 'missing'), income)
        self.assertIn(('income_evidence', 'father', 'missing'), income)

    def test_a_supporting_document_is_never_a_row(self):
        app = make_application('shortlisted')
        app.income_route, app.income_earner = 'str', 'father'
        create_document(app, 'salary_slip', household_member='father')
        self.assertNotIn('salary_slip', [i[0] for i in self._income(app)])

    def test_income_proof_optional_still_shows_waiting_when_route_not_chosen(self):
        app = make_application('shortlisted')
        app.income_route = ''
        app.requirements_snapshot = _snapshot(income_proof='optional')
        self.assertEqual(by_type(required_doc_rows(app))['income_proof'], ('income', 'waiting'))

    def test_income_proof_off_serves_no_income_rows(self):
        app = make_application('shortlisted')
        app.income_route, app.income_earner = 'str', 'father'
        app.requirements_snapshot = _snapshot(income_proof='off')
        self.assertEqual(self._income(app), [])


GATE = 'apps.scholarship.services.blockers.income_doc_blockers'


def income_rows(app):
    return [(r['doc_type'], r.get('member', ''), r['state']) for r in required_doc_rows(app) if r['card'] == 'income']


class EveryGateCodeIsARowTests(IncomeHomesBase):
    """Review round 3: a code the gate emits that no expected slot names still becomes a row."""

    MOTHER_NAME = 'Kamala A/P Suppiah'
    MOTHER_NRIC = '000101-14-5002'

    def test_the_owners_example_the_mothers_str_with_only_the_fathers_ic(self):
        for route, kw in (('salary', {}), ('str', {'members': (), 'earner': 'father'})):
            with self.subTest(route=route):
                app = self._app(route=route, **kw)
                _doc(app, 'parent_ic', 'father', name=FATHER_NAME, nric=FATHER_NRIC)
                _str_doc(app, recipient_name=self.MOTHER_NAME, recipient_nric=self.MOTHER_NRIC)
                income = income_rows(app)
                self.assertIn(('parent_ic', 'mother', 'missing'), income)
                self.assertIn(('parent_ic', 'father', 'uploaded'), income)

    def test_the_familys_own_str_with_the_earners_ic_is_uploaded(self):
        app = self._app(route='str', members=(), earner='father')
        _doc(app, 'parent_ic', 'father', name=FATHER_NAME, nric=FATHER_NRIC)
        _str_doc(app, recipient_name=FATHER_NAME, recipient_nric=FATHER_NRIC)
        income = income_rows(app)
        self.assertIn(('str', '', 'uploaded'), income)
        self.assertIn(('parent_ic', 'father', 'uploaded'), income)
        self.assertEqual([i for i in income if i[2] != 'uploaded'], [])

    def test_str_needs_recipient_ic_is_a_missing_row_with_its_member(self):
        app = self._app(route='str', members=(), earner='father')
        with mock.patch(GATE, return_value=['str_needs_recipient_ic:mother']):
            self.assertIn(('str_needs_recipient_ic', 'mother', 'missing'), income_rows(app))

    def test_income_document_unreadable_is_a_missing_row(self):
        app = self._app()
        with mock.patch(GATE, return_value=['income_document_unreadable']):
            self.assertIn(('income_document_unreadable', '', 'missing'), income_rows(app))

    def test_a_stranger_str_is_missing_not_uploaded(self):
        app = self._app(route='str', members=(), earner='father')
        create_document(app, 'str')
        with mock.patch(GATE, return_value=['str_not_household']):
            income = income_rows(app)
        self.assertIn(('str', '', 'missing'), income)
        self.assertNotIn(('str', '', 'uploaded'), income)

    def test_a_str_still_being_checked_is_checking_not_uploaded(self):
        app = self._app(route='str', members=(), earner='father')
        create_document(app, 'str')
        with mock.patch(GATE, return_value=['ic_service_down']):
            income = income_rows(app)
        self.assertIn(('str', '', 'checking'), income)
        self.assertNotIn(('str', '', 'uploaded'), income)

    def test_our_side_still_checking_on_the_salary_route_is_a_neutral_row(self):
        app = self._app()
        with mock.patch(GATE, return_value=['ic_service_down']):
            income = income_rows(app)
        self.assertIn(('income_checking', '', 'checking'), income)
        self.assertNotIn('missing', [i[2] for i in income if i[0] == 'income_checking'])

    def test_an_unapproved_letter_is_a_missing_evidence_row_with_the_reason(self):
        app = self._app()
        with mock.patch(GATE, return_value=['income_doc_unapproved:father']):
            rows = [r for r in required_doc_rows(app) if r['doc_type'] == 'income_evidence']
        self.assertEqual([(r['state'], r.get('reason')) for r in rows], [('missing', 'unapproved')])


class RowsNotServedTests(TestCase):
    def test_a_failure_serves_none_not_an_empty_list(self):
        from apps.scholarship.serializers_admin.detail_blocks import ServesTheDetailBlocks
        app = make_application('shortlisted')
        with mock.patch('apps.scholarship.serializers_admin.detail_blocks.required_doc_rows', side_effect=ValueError('x')):
            self.assertIsNone(ServesTheDetailBlocks().get_required_doc_rows(app))
