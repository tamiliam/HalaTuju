"""Request #90 P2e: ``required_doc_rows``, the Documents panel lists every required document
(key document v1.2, "The Documents panel"). Synthetic data only."""
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.serializers_admin.detail_blocks import required_doc_rows
from apps.scholarship.tests.factories import create_document, make_application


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

    def test_a_higher_results_upload_satisfies_the_results_row(self):
        app = make_application('shortlisted')
        create_document(app, 'higher_results')
        self.assertEqual(by_type(required_doc_rows(app))['results_slip'], ('academic', 'uploaded'))

    def test_income_is_not_waiting_once_the_route_is_chosen(self):
        app = make_application('shortlisted')
        app.income_route = 'str'
        self.assertNotIn('income_proof', by_type(required_doc_rows(app)))

    def test_rows_come_in_card_order(self):
        app = make_application('shortlisted')
        app.income_route = ''
        cards = [r['card'] for r in required_doc_rows(app)]
        self.assertEqual(cards, ['identity', 'academic', 'pathway', 'income'])
