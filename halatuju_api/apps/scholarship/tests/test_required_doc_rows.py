"""Request #90 P2e: ``required_doc_rows``, the Documents panel lists every required document
(key document v1.2, "The Documents panel"). Synthetic data only."""
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.serializers_admin.detail_blocks import required_doc_rows
from apps.scholarship.tests.factories import create_document, make_application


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
