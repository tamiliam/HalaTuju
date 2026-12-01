"""Income Sprint 1b: "I don't have this" on EVERY Check 2 document ask (`optional_asks.py`).

A system document ticket, an officer's document request and a Check 2 document query all take a
reason (+ note) and close. The post-award tasks refuse by name; so does an ask the student cannot
see, and every ask that is not a document. A decline closes the ask and moves nothing else: the
verdict, the stage and the Check 1 documents bar read the same before and after, and no sync asks
again. The deletion re-ask is pinned in `test_td079_resolution_reads_and_deletes.py`. Synthetic data.
"""
from unittest.mock import patch

from django.test import TestCase, override_settings

from apps.scholarship import higher_owed, optional_asks
from apps.scholarship.check2_queries import DOC_SPECS, sync_check2_queries
from apps.scholarship.models import ResolutionItem
from apps.scholarship.resolution import BANK_DETAILS_CODE, VIRCLE_CODE, sync_resolution_items
from apps.scholarship.serializers import ResolutionItemSerializer

from .factories import TEST_JWT_SECRET, authed_client, make_application, make_student


def _check2(app, code, **kw):
    spec = DOC_SPECS[code]
    params = {'household_member': spec['member']} if spec.get('member') else {}
    return ResolutionItem.objects.create(
        application=app, source='check2', code=code, fact=spec.get('fact', 'income'), kind='doc',
        doc_type=spec['doc_type'], params=params, **kw)


def _item(app, source, code, kind='doc', doc_type='', fact='other'):
    return ResolutionItem.objects.create(application=app, source=source, code=code, fact=fact,
                                         kind=kind, doc_type=doc_type, params={})


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   CHECK2_STUDENT_QUERIES_ENABLED=True)
class TestEveryDocumentAskDeclines(TestCase):
    def setUp(self):
        student = make_student()
        self.app = make_application('profile_complete', student=student)
        self.client = authed_client(student.supabase_user_id)

    def _post(self, item, **body):
        return self.client.post(f'/api/v1/scholarship/resolution-items/{item.id}/resolve/', body, format='json')

    def _declined(self, item, reason, note=''):
        resp = self._post(item, reason=reason, **({'note': note} if note else {}))
        self.assertEqual(resp.status_code, 200, resp.content)
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by, item.resolution_text), ('resolved', 'student', ''))
        return item

    def test_a_system_document_ticket(self):
        item = self._declined(_item(self.app, 'system', 'offer_letter_missing', doc_type='offer_letter',
                                    fact='pathway'), 'cannot_get_now')
        self.assertEqual((item.params['declined_reason'], item.params['declined_list']), ('cannot_get_now', 'general'))

    def test_an_officers_document_request(self):
        item = self._declined(_item(self.app, 'officer', 'officer_1', doc_type='payslip', fact='income'),
                              'other', 'My father is paid in cash.')
        self.assertEqual(item.params['declined_note'], 'My father is paid in cash.')

    def test_a_check2_payslip_ask(self):
        item = self._declined(_check2(self.app, 'father_income_proof_missing'), 'not_have')
        self.assertEqual(item.params['declined_list'], 'general')

    def test_every_check2_document_ask_is_declinable(self):
        for code, spec in DOC_SPECS.items():
            item = _check2(self.app, code)
            self.assertTrue(optional_asks.is_declinable(item), code)
            self.assertEqual(ResolutionItemSerializer(item).data['decline_list'],
                             spec['doc_type'] if spec['doc_type'] in optional_asks.REASONS else 'general')
            item.delete()

    def test_the_post_award_tasks_are_named_and_refuse(self):
        self.assertEqual(optional_asks.POST_AWARD_CODES, {'bank_details_missing', 'vircle_setup_pending'})
        with override_settings(BANK_DETAILS_CAPTURE_ENABLED=True, VIRCLE_SETUP_ENABLED=True):
            bank = _item(self.app, 'system', BANK_DETAILS_CODE, doc_type='bank_statement')
            vircle = _item(self.app, 'system', VIRCLE_CODE, kind='confirm')
            for item in (bank, vircle):
                self.assertEqual(ResolutionItemSerializer(item).data['decline_reasons'], [])
                self.assertEqual(optional_asks.decline(item, 'not_have'), 'reason_not_allowed')
            resp = self._post(bank, reason='not_have')
            self.assertEqual((resp.status_code, resp.json()['error']), (400, 'reason_not_allowed'))
            bank.refresh_from_db()
            self.assertEqual(bank.status, 'open')

    def test_a_question_is_not_a_document_and_refuses(self):
        item = _item(self.app, 'check2', 'utility_holder_unknown', kind='clarify', fact='income')
        resp = self._post(item, reason='not_have')
        self.assertEqual((resp.status_code, resp.json()['error']), (400, 'reason_not_allowed'))

    def test_an_ask_the_student_cannot_see_refuses(self):
        system = _item(self.app, 'system', 'offer_letter_missing', doc_type='offer_letter', fact='pathway')
        check2 = _check2(self.app, 'father_income_proof_missing')
        officer = _item(self.app, 'officer', 'officer_1', doc_type='payslip', fact='income')
        with override_settings(CHECK2_STUDENT_QUERIES_ENABLED=False):
            self.assertEqual(optional_asks.decline(system, 'not_have'), 'reason_not_allowed')
            self.assertEqual(optional_asks.decline(check2, 'not_have'), 'reason_not_allowed')
            self.assertIsNone(optional_asks.decline(officer, 'not_have'))     # officer asks always show

    def test_the_reviewer_payload_carries_the_reason_and_the_note(self):
        item = self._declined(_check2(self.app, 'mother_income_proof_missing'), 'other', 'She sells kuih.')
        data = ResolutionItemSerializer(item).data
        self.assertEqual((data['params']['declined_reason'], data['params']['declined_note'],
                          data['params']['declined_list']), ('other', 'She sells kuih.', 'general'))
        # the reviewer's admin detail carries the same row on the Outstanding queue
        from django.db.models import Q
        queue = self.app.resolution_items.filter(Q(status='open') | Q(status='resolved', resolved_by='student'))
        self.assertIn(item.id, [i.id for i in queue])


@override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
class TestADeclineMovesNothingElse(TestCase):
    def setUp(self):
        self.app = make_application('profile_complete', student=make_student())

    def test_the_verdict_and_the_stage_are_unchanged(self):
        from apps.scholarship.verdict_engine import build_verdict
        sync_resolution_items(self.app)
        before, status = build_verdict(self.app), self.app.status
        tickets = list(self.app.resolution_items.filter(status='open', kind='doc'))
        tickets.append(_check2(self.app, 'father_income_proof_missing'))
        declined = [t for t in tickets if optional_asks.decline(t, 'not_have') is None]
        self.assertTrue(declined, 'the fixture raised no declinable ask')
        sync_resolution_items(self.app)
        self.app.refresh_from_db()
        self.assertEqual(build_verdict(self.app), before)
        self.assertEqual(self.app.status, status)

    def test_the_verdict_sync_never_reopens_a_declined_ticket(self):
        sync_resolution_items(self.app)
        item = self.app.resolution_items.filter(source='system', status='open', kind='doc').first()
        self.assertIsNotNone(item, 'the fixture raised no system document ticket')
        self.assertIsNone(optional_asks.decline(item, 'not_have'))
        for _ in range(3):
            sync_resolution_items(self.app)
        item.refresh_from_db()
        self.assertEqual((item.status, item.params['declined_reason']), ('resolved', 'not_have'))
        self.assertEqual(self.app.resolution_items.filter(code=item.code).count(), 1)

    def test_the_check2_sync_never_reopens_a_declined_payslip_ask(self):
        item = _check2(self.app, 'father_income_proof_missing')
        self.assertIsNone(optional_asks.decline(item, 'choose_not_to_give'))
        with patch('apps.scholarship.check2_queries._gap_sets',
                   return_value=(set(), {'father_income_proof_missing'})), \
             patch('apps.scholarship.check2_queries.higher_owed.may_raise', return_value=True):
            for _ in range(3):
                sync_check2_queries(self.app)
        item.refresh_from_db()
        self.assertEqual(item.status, 'resolved')
        self.assertEqual(self.app.resolution_items.filter(code='father_income_proof_missing').count(), 1)

    def test_a_declined_higher_results_ask_still_owns_its_card(self):
        # no second card for the same document, and no S3 ticket raised beside the declined one
        item = _check2(self.app, higher_owed.DECLARE_ASK_CODE)
        with patch.object(higher_owed, 'undeclared', return_value=False), \
             patch.object(higher_owed, '_owed', return_value=True), \
             patch.object(higher_owed, 'answered', return_value=False):
            self.assertEqual(higher_owed.ask_codes(self.app), {higher_owed.DECLARE_ASK_CODE})
            self.assertIsNone(optional_asks.decline(item, 'not_have'))
            self.assertEqual(higher_owed.ask_codes(self.app), {higher_owed.DECLARE_ASK_CODE})
            self.assertTrue(higher_owed.ask_owns_higher_tickets(self.app))
            item.params = {}
            item.save(update_fields=['params'])          # resolved by an upload, not declined
            self.assertEqual(higher_owed.ask_codes(self.app), {higher_owed.ASK_CODE})
            self.assertFalse(higher_owed.ask_owns_higher_tickets(self.app))

    def test_check1_still_needs_its_documents(self):
        from apps.scholarship.services import application_completeness
        app = make_application('shortlisted', student=make_student())
        self.assertFalse(application_completeness(app)['documents_done'])
        ic = _item(app, 'system', 'ic_missing', doc_type='ic', fact='identity')
        optional_asks.decline(ic, 'not_have')
        self.assertFalse(application_completeness(app)['documents_done'])
