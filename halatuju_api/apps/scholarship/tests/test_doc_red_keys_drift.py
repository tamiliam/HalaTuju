"""TD-110 — the "is this document wrong?" reader, characterised against ONE input list.

`resolution.doc_match_verdict` (the Action Centre: may this upload close its task?) classifies a
document's person-mismatch from `doc_red_keys.PERSON_RED_KEYS`. TD-110 once compared it with a second reader,
`services.blockers.document_red_blockers` (the consent gate). #90 Sprint 3 removed that reader: before submit
the four cards decide who is stopped (their chips and points are pinned in test_req90_s3_submit_follows_cards,
test_req90_p2f2d_income_gate and the card suites), so there is no second copy of the key list left to drift.

What this file still guards: the Action Centre reads EVERY key of the table (each one set to 'mismatch' alone
is red, a clean check is not), the BC father row never holds a task, and the table is pinned whole.
"""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import academic_engine, doc_red_keys, income_engine, pathway_engine, resolution
from apps.scholarship.tests.package_patch import patch_engine

#: The check the reader calls, per document type: (module, function name, every key it reads).
CHECKS = {
    'results_slip': (academic_engine, 'student_slip_check', ('name', 'results')),
    'offer_letter': (pathway_engine, 'student_offer_check', ('name', 'ic')),
    'parent_ic': (income_engine, 'student_income_ic_check',
                  ('name_status', 'proof_name_status', 'proof_nric_status')),
    'salary_slip': (income_engine, 'student_income_proof_check', ('name_status', 'nric_status')),
    'epf': (income_engine, 'student_income_proof_check', ('name_status', 'nric_status')),
    'str': (income_engine, 'student_str_check', ('name_status', 'nric_status')),
    'birth_certificate': (income_engine, 'student_bc_check',
                          ('child_status', 'mother_status', 'father_status')),
    'guardianship_letter': (income_engine, 'student_guardianship_check',
                            ('guardian_status', 'ward_status')),
}

def _doc(doc_type):
    return SimpleNamespace(
        doc_type=doc_type, household_member='father', vision_run_at='2026-10-04',
        vision_error='', vision_fields={'student_verdict': 'ok'},
        vision_nric='', vision_name='', application=SimpleNamespace(profile=None))


def _ac_red(doc_type, check, *, not_genuine=False):
    """Does the Action Centre read this document as a confirmed person-red under `check`?"""
    module, fn, _keys = CHECKS[doc_type]
    doc = _doc(doc_type)
    patcher = (patch_engine(module, fn, return_value=dict(check)) if module is income_engine
               else mock.patch.object(module, fn, return_value=dict(check)))
    with patcher, mock.patch.object(pathway_engine, 'offer_official_status',
                                    return_value='not_genuine' if not_genuine else 'official'):
        return resolution.doc_match_verdict(doc) == 'mismatch'


class TestTheActionCentreReadsEveryKey(SimpleTestCase):

    def test_every_key_of_every_tabled_type_is_red_alone(self):
        rows = 0
        for dt, (_m, _f, keys) in CHECKS.items():
            for k in keys:
                if k not in doc_red_keys.PERSON_RED_KEYS.get(dt, ()):
                    continue          # a key the table does not hold (a results grade, a father) is not red
                rows += 1
                with self.subTest(dt=dt, key=k):
                    self.assertTrue(_ac_red(dt, {**{x: 'match' for x in keys}, k: 'mismatch'}))
        self.assertGreaterEqual(rows, 15, 'a matrix that shrank compares nothing')

    def test_a_results_grade_mismatch_still_holds_a_slip_task_open(self):
        # was the drift matrix's ('results_slip', 'results') pin: the Action Centre holds it, the old gate did not
        self.assertTrue(_ac_red('results_slip', {'name': 'match', 'results': 'mismatch'}))

    def test_a_non_official_offer_is_refused_as_the_official_offer(self):
        self.assertTrue(_ac_red('offer_letter', {'name': 'match', 'ic': 'match'}, not_genuine=True))

    def test_every_red_state_of_an_str_is_red(self):
        for state in income_engine.STR_RED_STATES:
            with self.subTest(state=state):
                self.assertTrue(_ac_red('str', {'current_status': state}))

    def test_a_clean_document_is_red_to_nobody(self):
        for dt, (_m, _f, keys) in CHECKS.items():
            with self.subTest(dt=dt):
                self.assertFalse(_ac_red(dt, {k: 'match' for k in keys}))

    def test_the_father_row_holds_nothing(self):
        """BrightPath #23: a BC father mismatch is read and shown, never a held task."""
        keys = CHECKS['birth_certificate'][2]
        self.assertFalse(_ac_red('birth_certificate', {**{k: 'match' for k in keys}, 'father_status': 'mismatch'}))


class TestTheSharedKeys(SimpleTestCase):

    def test_the_reader_names_the_table_not_a_copy(self):
        import inspect
        from apps.scholarship.resolution_doc_match import DOC_MATCH_CHECKS
        # Audit sprint A3.4: doc_match_verdict's branches moved, one function per document type, to
        # resolution_doc_match; the guard follows them and now asks it of EVERY tabled type's check.
        fns = [DOC_MATCH_CHECKS[dt] for dt in doc_red_keys.PERSON_RED_KEYS]
        for fn in fns:
            with self.subTest(fn=fn.__name__):
                self.assertIn('person_red(', inspect.getsource(fn))

    def test_the_table_is_pinned_whole(self):
        """The agreement matrix cannot see a key REMOVED from the table — both readers lose it
        together and still agree. So the table is pinned as a literal: shrinking it un-reds a
        document at the Action Centre, and that is a deliberate,
        owner-visible edit, never a tidy-up (review of Later-tier batch 3, 2026-10-04)."""
        self.assertEqual(doc_red_keys.PERSON_RED_KEYS, {
            'offer_letter': ('name', 'ic'),
            'parent_ic': ('name_status', 'proof_name_status', 'proof_nric_status'),
            'salary_slip': ('name_status', 'nric_status'),
            'epf': ('name_status', 'nric_status'),
            'str': ('name_status', 'nric_status'),
            'birth_certificate': ('child_status', 'mother_status'),
            'guardianship_letter': ('guardian_status', 'ward_status'),
        })

    def test_every_tabled_type_is_one_the_readers_handle(self):
        self.assertEqual(set(doc_red_keys.PERSON_RED_KEYS) - set(CHECKS), set())
        self.assertNotIn('results_slip', doc_red_keys.PERSON_RED_KEYS)
