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

from .factories import TEST_JWT_SECRET, authed_client, create_document, make_application, make_student


def _check2(app, code, **kw):
    spec = DOC_SPECS[code]
    params = {'household_member': spec['member']} if spec.get('member') else {}
    return ResolutionItem.objects.create(
        application=app, source='check2', code=code, fact=spec.get('fact', 'income'), kind='doc',
        doc_type=spec['doc_type'], params=params, **kw)


def _ask(app, source, code, kind='doc', doc_type='', fact='other'):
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
        item = self._declined(_ask(self.app, 'system', 'offer_letter_missing', doc_type='offer_letter',
                                    fact='pathway'), 'cannot_get_now')
        self.assertEqual((item.params['declined_reason'], item.params['declined_list']), ('cannot_get_now', 'general'))

    def test_an_officers_document_request(self):
        item = self._declined(_ask(self.app, 'officer', 'officer_1', doc_type='payslip', fact='income'),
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
            bank = _ask(self.app, 'system', BANK_DETAILS_CODE, doc_type='bank_statement')
            vircle = _ask(self.app, 'system', VIRCLE_CODE, kind='confirm')
            for item in (bank, vircle):
                self.assertEqual(ResolutionItemSerializer(item).data['decline_reasons'], [])
                self.assertEqual(optional_asks.decline(item, 'not_have'), 'reason_not_allowed')
            resp = self._post(bank, reason='not_have')
            self.assertEqual((resp.status_code, resp.json()['error']), (400, 'reason_not_allowed'))
            bank.refresh_from_db()
            self.assertEqual(bank.status, 'open')

    def test_a_question_is_not_a_document_and_refuses(self):
        item = _ask(self.app, 'check2', 'utility_address_mismatch', kind='clarify', fact='income')
        resp = self._post(item, reason='not_have')
        self.assertEqual((resp.status_code, resp.json()['error']), (400, 'reason_not_allowed'))

    def test_an_ask_the_student_cannot_see_refuses(self):
        system = _ask(self.app, 'system', 'offer_letter_missing', doc_type='offer_letter', fact='pathway')
        check2 = _check2(self.app, 'father_income_proof_missing')
        officer = _ask(self.app, 'officer', 'officer_1', doc_type='payslip', fact='income')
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
        # Review L1: the decline really lands, and the Check 1 gates that block Submit and consent
        # (`confirm_profile` -> `application_completeness`, `consent_blockers`) read exactly as before.
        from apps.scholarship.services import (
            IncompleteProfileError, application_completeness, confirm_profile, consent_blockers)
        app = make_application('shortlisted', student=make_student())
        blockers = consent_blockers(app)
        self.assertIn('pathway_unverifiable', blockers)   # #90 P2c: the red Pathway card (was offer_letter_missing)
        self.assertFalse(application_completeness(app)['documents_done'])
        offer = _ask(app, 'system', 'offer_letter_missing', doc_type='offer_letter', fact='pathway')
        self.assertIsNone(optional_asks.decline(offer, 'not_have'))
        offer.refresh_from_db()
        self.assertEqual((offer.status, offer.params['declined_reason']), ('resolved', 'not_have'))
        self.assertEqual(consent_blockers(app), blockers)
        self.assertFalse(application_completeness(app)['documents_done'])
        with self.assertRaises(IncompleteProfileError):
            confirm_profile(app)
        app.refresh_from_db()
        self.assertEqual(app.status, 'shortlisted')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   CHECK2_STUDENT_QUERIES_ENABLED=True)
class TestReviewRoundOneGuards(TestCase):
    """Income S1b review round 1: L2 (a held ask refuses) and L3 (a later upload supersedes)."""

    def setUp(self):
        student = make_student()
        self.app = make_application('profile_complete', student=student)
        self.client = authed_client(student.supabase_user_id)

    def test_an_ask_held_for_the_officer_refuses_a_decline(self):
        item = _ask(self.app, 'officer', 'officer_1', doc_type='payslip', fact='income')
        item.params = {'needs_officer_eye': True}
        item.save(update_fields=['params'])
        self.assertEqual(optional_asks.decline(item, 'not_have'), 'reason_not_allowed')
        resp = self.client.post(f'/api/v1/scholarship/resolution-items/{item.id}/resolve/',
                                {'reason': 'not_have'}, format='json')
        self.assertEqual((resp.status_code, resp.json()['error']), (400, 'reason_not_allowed'))
        item.refresh_from_db()
        self.assertEqual((item.status, item.params), ('open', {'needs_officer_eye': True}))

    def _doc(self, doc_type, member=''):
        return create_document(self.app, doc_type, household_member=member,
                               storage_path=f'{self.app.id}/{doc_type}/x')

    def _resolve(self, doc):
        from apps.scholarship.resolution import resolve_doc_items_for_upload
        with patch('apps.scholarship.resolution.doc_match_verdict', return_value='ok'):
            self.assertEqual(resolve_doc_items_for_upload(self.app, doc), 'ok')

    def test_a_later_upload_supersedes_the_decline_and_moves_nothing_else(self):
        from apps.scholarship.verdict_engine import build_verdict
        item = _check2(self.app, 'father_income_proof_missing')
        self.assertIsNone(optional_asks.decline(item, 'other', 'Paid in cash.'))
        item.refresh_from_db()
        doc = self._doc(item.doc_type, member=item.params['household_member'])
        # the verdict reads the document itself; the supersede on top of it must move nothing
        resolved_at, status, verdict = item.resolved_at, self.app.status, build_verdict(self.app)
        self._resolve(doc)
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by, item.resolved_at, item.resolution_doc_id),
                         ('resolved', 'student', resolved_at, doc.id))
        for key in optional_asks.DECLINE_KEYS:
            self.assertNotIn(key, item.params)
        self.assertIn(optional_asks.SUPERSEDED, item.params)
        self.assertTrue(optional_asks.is_declined(item))          # still never re-asked by a sync
        self.assertNotIn('declined_reason', ResolutionItemSerializer(item).data['params'])
        self.app.refresh_from_db()
        self.assertEqual((self.app.status, build_verdict(self.app)), (status, verdict))
        with patch('apps.scholarship.check2_queries._gap_sets',
                   return_value=(set(), {'father_income_proof_missing'})), \
             patch('apps.scholarship.check2_queries.higher_owed.may_raise', return_value=True):
            sync_check2_queries(self.app)
        item.refresh_from_db()
        self.assertEqual(item.status, 'resolved')

    def test_another_members_upload_leaves_the_decline(self):
        item = _check2(self.app, 'father_income_proof_missing')
        self.assertIsNone(optional_asks.decline(item, 'not_have'))
        self._resolve(self._doc(item.doc_type, member='mother'))
        item.refresh_from_db()
        self.assertEqual((item.params['declined_reason'], item.resolution_doc_id), ('not_have', None))

    def test_a_superseded_decline_is_never_re_asked_by_a_deletion(self):
        from apps.scholarship.resolution import after_document_deleted
        item = _ask(self.app, 'system', 'offer_letter_missing', doc_type='offer_letter', fact='pathway')
        self.assertIsNone(optional_asks.decline(item, 'not_have'))
        doc = self._doc('offer_letter')
        self._resolve(doc)
        item.refresh_from_db()
        self.assertEqual((item.resolution_doc_id, item.params.get('declined_reason')), (doc.id, None))
        self.assertTrue(self.app.resolution_items.filter(optional_asks.declined_q(), pk=item.pk).exists())
        doc.delete()
        after_document_deleted(self.app, 'offer_letter')
        item.refresh_from_db()
        self.assertEqual(item.status, 'resolved')


#: Review M3: the "0 verdict change" test above cannot fail while the verdict never reads the asks.
#: This guard fails the day the verdict engine or the anomaly engine starts to: a decline is meant to
#: change nothing on the verdict, so neither may import or query ResolutionItem.
_ASK_NAMES = {'ResolutionItem', 'resolution_items', 'resolutionitem_set'}
_ASK_MODULES = {'resolution', 'optional_asks', 'check2_queries', 'resolution_postaward'}


def _reads_the_asks(source):
    """Every place `source` names a ResolutionItem / its related manager, or imports an ask module."""
    import ast
    hits = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name) and node.id in _ASK_NAMES:
            hits.append(node.id)
        elif isinstance(node, ast.Attribute) and node.attr in _ASK_NAMES:
            hits.append(node.attr)
        elif isinstance(node, ast.alias) and node.name.split('.')[-1] in _ASK_NAMES | _ASK_MODULES:
            hits.append(node.name)
        elif isinstance(node, ast.ImportFrom) and (node.module or '').split('.')[-1] in _ASK_MODULES:
            hits.append(node.module)
        elif isinstance(node, ast.Constant) and node.value in _ASK_NAMES:
            hits.append(node.value)
    return hits


class TestTheVerdictNeverReadsTheAsks(TestCase):
    def test_the_guard_catches_a_read(self):
        for src in ('from .models import ResolutionItem', 'app.resolution_items.all()',
                    'from . import optional_asks', "apps.get_model('scholarship', 'ResolutionItem')",
                    'from .resolution import CODE_TO_TICKET'):
            self.assertTrue(_reads_the_asks(src), src)

    def test_no_verdict_or_anomaly_module_reads_the_asks(self):
        from pathlib import Path
        pkg = Path(optional_asks.__file__).parent
        files = [pkg / 'verdict_engine.py', pkg / 'anomaly_engine.py', *sorted(pkg.glob('verdict_*.py'))]
        self.assertGreater(len(files), 5)
        for path in files:
            self.assertEqual(_reads_the_asks(path.read_text(encoding='utf-8')), [], path.name)
