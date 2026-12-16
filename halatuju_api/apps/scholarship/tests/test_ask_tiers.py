"""Income Sprint 2: Important vs Useful (`ask_tiers.py`, `check2_specs.DOC_TIERS`).

Table-driven against the owner-approved tier table (2 Dec 2026,
docs/plans/income/income_s2_tier_table.md): every row of every section maps to its tier, the table
and DOC_SPECS name the same codes, and the tier is served on the item for both the student and the
reviewer. The tier changes tone, order and fold only: nothing on the server reads it. Synthetic data.
"""
import pathlib
import re

from django.test import SimpleTestCase, TestCase

from apps.scholarship import ask_tiers
from apps.scholarship.check2_specs import DOC_SPECS, DOC_TIERS
from apps.scholarship.models import ResolutionItem
from apps.scholarship.resolution import CODE_TO_TICKET, STUDENT_DOC_REQUEST_CODES
from apps.scholarship.serializers import ResolutionItemSerializer

from .factories import make_application, make_student

I, U = 'important', 'useful'

# Section A: Assistant (Check 2) document asks, DOC_SPECS. 35 rows: 23 Important, 12 Useful.
APPROVED_CHECK2 = {
    'father_income_proof_missing': I, 'mother_income_proof_missing': I,
    'guardian_income_proof_missing': I, 'brother_income_proof_missing': I,
    'sister_income_proof_missing': I,
    'father_pension_proof_missing': I, 'mother_pension_proof_missing': I,   # unsure 3, approved as proposed
    'income_doc_stale': U,                                                   # unsure 2, approved as proposed
    'recent_letter_needed': I,
    'declared_income_evidence_missing': I,
    'str_needs_recipient_ic': I,
    'father_ic_for_str_missing': I, 'mother_ic_for_str_missing': I, 'guardian_ic_for_str_missing': I,
    'brother_ic_for_str_missing': I, 'sister_ic_for_str_missing': I,
    'father_ic_for_str_unreadable': I, 'mother_ic_for_str_unreadable': I,
    'guardian_ic_for_str_unreadable': I, 'brother_ic_for_str_unreadable': I,
    'sister_ic_for_str_unreadable': I,
    'father_epf_missing': U, 'mother_epf_missing': U, 'guardian_epf_missing': U,
    'brother_epf_missing': U, 'sister_epf_missing': U,
    'unemployment_epf_missing': U, 'epf_statement_missing': U,
    'school_leaving_cert_missing': U,                                        # unsure 5, approved as proposed
    'semester_result_missing': I,                                            # unsure 4, approved as proposed
    'higher_results_requested': I, 'higher_results_declare_requested': I,
    'water_bill_recheck': U, 'electricity_bill_recheck': U, 'utility_bill_missing': U,
}

# Section B: system re-asks of a Check 1 document a student sees. All Important.
APPROVED_SYSTEM = (
    'ic_missing', 'ic_unreadable', 'results_slip_missing', 'results_slip_unreadable',
    'higher_results_missing', 'higher_results_unreadable', 'income_proof_missing', 'str_not_current',
    'earner_ic_missing', 'earner_ic_unreadable', 'birth_cert_missing', 'birth_cert_unreadable',
    'guardianship_letter_missing', 'guardianship_letter_unreadable', 'offer_letter_missing',
    'offer_unreadable', 'offer_no_identity',
)
# Reviewer-only document tickets ("not in scope"): they sort as Important with no tag.
REVIEWER_ONLY_SYSTEM = (
    'results_slip_name_mismatch', 'higher_results_name_mismatch', 'offer_name_mismatch',
    'offer_not_official', 'birth_cert_not_genuine', 'guardianship_letter_not_genuine',
)


def _item(source, code, kind='doc', doc_type=''):
    return ResolutionItem(source=source, code=code, kind=kind, doc_type=doc_type, fact='income', params={})


class TestApprovedTable(SimpleTestCase):
    def test_the_approved_totals(self):
        self.assertEqual(len(APPROVED_CHECK2) + len(APPROVED_SYSTEM) + 1, 53)
        tiers = list(APPROVED_CHECK2.values()) + [I] * (len(APPROVED_SYSTEM) + 1)
        self.assertEqual((tiers.count(I), tiers.count(U)), (41, 12))

    def test_the_table_and_doc_specs_name_the_same_codes(self):
        # A new Check 2 document ask fails here until the owner gives it a tier.
        self.assertEqual(set(APPROVED_CHECK2), set(DOC_SPECS))
        self.assertEqual(set(DOC_TIERS), set(DOC_SPECS))

    def test_every_check2_row_maps_to_its_tier(self):
        for code, tier in APPROVED_CHECK2.items():
            with self.subTest(code=code):
                self.assertEqual(DOC_TIERS[code], tier)
                self.assertEqual(ask_tiers.weight_for(_item('check2', code, doc_type=DOC_SPECS[code]['doc_type'])), tier)

    def test_every_system_row_is_important_and_a_student_ticket(self):
        for code in APPROVED_SYSTEM:
            with self.subTest(code=code):
                self.assertIn(code, STUDENT_DOC_REQUEST_CODES)
                spec = CODE_TO_TICKET[code]
                self.assertEqual(ask_tiers.weight_for(_item('system', code, doc_type=spec['doc_type'])), I)

    def test_reviewer_only_document_tickets_are_important(self):
        for code in REVIEWER_ONLY_SYSTEM:
            with self.subTest(code=code):
                self.assertNotIn(code, STUDENT_DOC_REQUEST_CODES)
                self.assertEqual(ask_tiers.weight_for(_item('system', code, doc_type=CODE_TO_TICKET[code]['doc_type'])), I)

    def test_an_officer_request_is_important_whatever_it_names(self):
        # Unsure 1, approved as proposed: even an officer's water-bill request is Important.
        for doc_type in ('water_bill', 'epf', 'salary_slip', ''):
            self.assertEqual(ask_tiers.weight_for(_item('officer', 'officer_3', doc_type=doc_type)), I)
        # An officer item that happens to carry a Useful code still reads Important.
        self.assertEqual(ask_tiers.weight_for(_item('officer', 'water_bill_recheck', doc_type='water_bill')), I)

    def test_questions_keep_their_place(self):
        for code, kind in (('utility_holder_unknown', 'clarify'), ('high_utility_expense', 'clarify'),
                           ('pathway_confirm', 'confirm'), ('nric_mismatch', 'confirm')):
            self.assertEqual(ask_tiers.weight_for(_item('check2', code, kind=kind)), I)

    def test_post_award_tasks_are_important(self):
        for code in ('bank_details_missing', 'vircle_setup_pending'):
            self.assertEqual(ask_tiers.weight_for(_item('system', code)), I)


class TestNothingReadsTheTier(SimpleTestCase):
    """Owner rule: tone, order and fold only. Only the serializer and the tier module itself read it,
    plus one reader added openly on 15 Dec 2026: ``services/queries_sla.py`` (the owner's cool-off
    ruling: a Useful ask never holds a case for a reviewer)."""

    def test_only_the_serializer_imports_weight_for(self):
        root = pathlib.Path(ask_tiers.__file__).resolve().parent
        readers = set()
        for path in root.rglob('*.py'):
            if 'tests' in path.parts or 'migrations' in path.parts or path.name == 'ask_tiers.py':
                continue
            text = path.read_text(encoding='utf-8')
            if re.search(r'\bweight_for\b|\bDOC_TIERS\b', text):
                readers.add(path.relative_to(root).as_posix())
        # TD-1054 moved the item serializer from serializers/documents.py to its own file (same reader).
        self.assertEqual(readers, {'serializers/action_centre.py', 'check2_specs.py',
                                   'services/queries_sla.py'})


class TestServedOnTheItem(TestCase):
    def setUp(self):
        self.app = make_application('profile_complete', student=make_student())

    def _make(self, source, code, kind='doc', doc_type=''):
        return ResolutionItem.objects.create(application=self.app, source=source, code=code, fact='income',
                                             kind=kind, doc_type=doc_type, params={})

    def test_the_serializer_serves_the_weight(self):
        # One serializer serves the student's list and the reviewer's Outstanding panel alike.
        rows = ResolutionItemSerializer([
            self._make('check2', 'father_income_proof_missing', doc_type='salary_slip'),
            self._make('check2', 'water_bill_recheck', doc_type='water_bill'),
            self._make('officer', 'officer_1', doc_type='water_bill'),
            self._make('check2', 'transport_cost_unknown', kind='clarify'),
        ], many=True).data
        self.assertEqual([r['weight'] for r in rows], [I, U, I, I])

    def test_a_declined_useful_item_keeps_its_tier(self):
        item = self._make('check2', 'father_epf_missing', doc_type='epf')
        item.status, item.params = 'resolved', {'declined_reason': 'abroad', 'declined_list': 'epf'}
        item.save()
        self.assertEqual(ResolutionItemSerializer(item).data['weight'], U)
