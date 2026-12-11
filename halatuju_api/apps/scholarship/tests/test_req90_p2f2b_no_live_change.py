"""Request #90 P2f2b (shadow): the earner's IC compared with the support letter on route 3, and proof that
nothing live moves. Key document: halatuju_api/docs/card-points-system.html (v1.2, line 523: the parent IC's
Name and IC No show the tie with the income document; scored once, on the IC).

``income_engine.identity_checks.support_letter_proof`` is NEW and report only: the live engine still never
compares the card with a support letter (``_cluster_proof_identity`` reads the STR or the payslip / EPF), so
the served ``income_ic_check`` keeps ``proof_kind`` '' on route 3. Proofs, synthetic data only:

1. The function itself: match, mismatch, no number printed, letter not read / missing / another member's,
   a deferred card, and its words run through the existing ``v11_parent_ic_rows`` as real colours.
2. Static: under ``halatuju_api/`` (tests aside) nothing names it but ``card_chips.income_card_input``.
3. Run-time: the live doors (the verdict facts and bands, ``consent_blockers``, the four
   ``services.blockers`` gates) and the served ``income_ic_check`` of every parent IC are the same with the
   function POISONED (it raises if called) as without, on route 3 cases.
"""
import ast
import re
from pathlib import Path
from unittest import mock

from django.db import transaction
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.tests.factories import make_application, make_student

API_DIR = Path(__file__).resolve().parents[3]                    # halatuju_api
_SKIP_DIRS = frozenset({'tests', 'migrations', '__pycache__', 'node_modules', '.venv', 'venv', '.pytest_cache'})
GUARDED = 'support_letter_proof'
#: Where the name may appear (file -> the top-level functions whose bodies may name it).
ALLOWED = {'apps/scholarship/card_chips.py': frozenset({'income_card_input', '_parent_ic_entry'})}
TARGET = 'apps.scholarship.income_engine.identity_checks.support_letter_proof'
FAKE_URL = 'https://storage.invalid/signed'
_DOTTED = re.compile(r'^[\w.]+$')

FATHER = 'RAMAN A/L SIVA'
FATHER_NRIC = '700101-14-1111'


def _parent_ic(app, *, member='father', name=FATHER, nric=FATHER_NRIC, **kw):
    return ApplicantDocument.objects.create(
        application=app, doc_type='parent_ic', storage_path=f'{app.id}/parent_ic/{member}',
        household_member=member, vision_name=name, vision_nric=nric, vision_run_at=timezone.now(), **kw)


def _letter(app, *, member='father', name=FATHER, nric=FATHER_NRIC, verdict='ok'):
    fields = {'name': name, 'amount': 'RM900', 'issuer': 'JKKK KAMPUNG CONTOH', 'kind': 'community_letter'}
    if nric is not None:
        fields['nric'] = nric
    return ApplicantDocument.objects.create(
        application=app, doc_type='income_support_doc', storage_path=f'{app.id}/support/{member}',
        household_member=member, vision_run_at=timezone.now(),
        vision_fields={'fields': fields, 'warnings': [], 'student_verdict': verdict, 'error': ''})


def _route3(stage='shortlisted', **student):
    s = make_student(name=student.pop('name', 'ANIS A/P RAMAN'), **student)
    return make_application(stage, student=s, income_route='salary', income_earner='father')


def _proof(ic):
    from apps.scholarship.income_engine.identity_checks import student_income_ic_check, support_letter_proof
    return support_letter_proof(ic, student_income_ic_check(ic))


class SupportLetterProofTests(TestCase):
    def test_the_live_check_never_compares_the_card_with_the_letter(self):
        """The gap P2f2b closes in shadow: the served check has no income document to compare with."""
        from apps.scholarship.income_engine.identity_checks import student_income_ic_check
        app = _route3()
        ic = _parent_ic(app)
        _letter(app)
        chk = student_income_ic_check(ic)
        self.assertEqual((chk['proof_kind'], chk['proof_name_status'], chk['proof_nric_status']),
                         ('', 'no_ref', 'no_ref'))

    def test_a_matching_letter(self):
        app = _route3()
        ic = _parent_ic(app)
        _letter(app)
        self.assertEqual(_proof(ic), {
            'proof_kind': 'income_support_doc', 'proof_name_status': 'match', 'proof_nric_status': 'match',
            'display_proof_name_status': 'match', 'display_proof_nric_status': 'match'})

    def test_another_persons_number_is_a_mismatch_shown_neutral(self):
        app = _route3()
        ic = _parent_ic(app)
        _letter(app, nric='800202-10-2222')
        out = _proof(ic)
        self.assertEqual((out['proof_name_status'], out['proof_nric_status']), ('match', 'mismatch'))
        self.assertEqual(out['display_proof_nric_status'], 'no_ref')

    def test_a_letter_that_prints_no_number(self):
        app = _route3()
        ic = _parent_ic(app)
        _letter(app, nric=None)
        out = _proof(ic)
        self.assertEqual((out['proof_name_status'], out['proof_nric_status']), ('match', 'no_ref'))

    def test_no_comparison_without_a_read_letter_of_that_member(self):
        for case in ('none', 'unread', 'mother'):
            with self.subTest(case):
                app = _route3()
                ic = _parent_ic(app)
                if case == 'unread':
                    _letter(app, verdict='unreadable')
                elif case == 'mother':
                    _letter(app, member='mother')
                self.assertIsNone(_proof(ic))

    def test_no_comparison_for_another_document_or_no_member(self):
        from apps.scholarship.income_engine.identity_checks import support_letter_proof
        app = _route3()
        letter = _letter(app)
        self.assertIsNone(support_letter_proof(letter, {'member': 'father'}))
        self.assertIsNone(support_letter_proof(_parent_ic(app), {'member': ''}))
        self.assertIsNone(support_letter_proof(_parent_ic(app, member='mother'), None))

    def test_a_deferred_card_never_shows_a_mismatch(self):
        from apps.scholarship.income_engine.identity_checks import student_income_ic_check, support_letter_proof
        app = _route3()
        ic = _parent_ic(app)
        _letter(app, nric='800202-10-2222')
        chk = dict(student_income_ic_check(ic), deferred=True)
        out = support_letter_proof(ic, chk)
        self.assertEqual((out['proof_name_status'], out['proof_nric_status']), ('match', 'no_ref'))

    def test_the_words_give_real_colours_through_the_existing_rows(self):
        """Route 3, key document line 523: with the letter as the income document the IC's Name and IC No come
        back green / red / grey 'not_printed' from ``v11_parent_ic_rows``, never grey 'not compared'."""
        from apps.scholarship.doc_chips_identity import v11_parent_ic_rows
        from apps.scholarship.income_engine.identity_checks import student_income_ic_check
        cases = (({}, {'name': 'verified', 'ic_no': 'verified'}),
                 ({'nric': '800202-10-2222'}, {'name': 'verified', 'ic_no': 'not'}),
                 ({'nric': None}, {'name': 'verified', 'ic_no': 'unknown'}))
        for letter_kw, want in cases:
            with self.subTest(letter_kw):
                app = _route3()
                ic = _parent_ic(app)
                _letter(app, **letter_kw)
                chk = student_income_ic_check(ic)
                before = {r[0]: r[1:3] for r in v11_parent_ic_rows(ic, chk, informal=True)}
                self.assertEqual({k: before[k] for k in ('name', 'ic_no')},
                                 {'name': ('unknown', 'not_compared'), 'ic_no': ('unknown', 'not_compared')})
                rows = {r[0]: r[1:3] for r in v11_parent_ic_rows(ic, dict(chk, **_proof(ic)), informal=True)}
                self.assertEqual({k: rows[k][0] for k in ('name', 'ic_no')}, want)
                if letter_kw.get('nric', '') is None:
                    self.assertEqual(rows['ic_no'][1], 'not_printed')


def _refs(tree, skip=frozenset()):
    """Every place the tree names the guarded function (a name, an attribute, a from-import, a dotted string),
    leaving out the bodies of the top-level functions in ``skip``. Comments and prose are not read."""
    hits = []
    for top in (n for n in tree.body if not (isinstance(n, ast.FunctionDef) and n.name in skip)):
        for node in ast.walk(top):
            if ((isinstance(node, ast.Name) and node.id == GUARDED)
                    or (isinstance(node, ast.Attribute) and node.attr == GUARDED)
                    or (isinstance(node, ast.ImportFrom) and any(a.name == GUARDED for a in node.names))
                    or (isinstance(node, ast.Constant) and isinstance(node.value, str)
                        and _DOTTED.match(node.value) and node.value.rsplit('.', 1)[-1] == GUARDED)):
                hits.append(getattr(node, 'lineno', 0))
    return hits


class SupportLetterProofIsReportOnlyTests(SimpleTestCase):
    def test_no_live_module_names_it(self):
        found = {}
        for path in sorted(API_DIR.rglob('*.py')):
            rel = path.relative_to(API_DIR)
            if _SKIP_DIRS.intersection(rel.parts):
                continue
            hits = _refs(ast.parse(path.read_text(encoding='utf-8')), ALLOWED.get(rel.as_posix(), frozenset()))
            if hits:
                found[rel.as_posix()] = hits
        self.assertEqual(found, {}, 'support_letter_proof is report only (request #90 P2f2b) until the Income switch')

    def test_the_scan_catches_a_caller(self):
        src = ('from apps.scholarship.income_engine.identity_checks import support_letter_proof\n'
               'def f(doc, c):\n'
               '    return identity_checks.support_letter_proof(doc, c)\n'
               "p = mock.patch('apps.scholarship.income_engine.identity_checks.support_letter_proof')\n"
               '# support_letter_proof in a comment\n')
        self.assertEqual(len(_refs(ast.parse(src))), 3)
        self.assertEqual(_refs(ast.parse('def income_card_input(a):\n    return support_letter_proof(a, {})\n'),
                               ALLOWED['apps/scholarship/card_chips.py']), [])


class NothingLiveMovesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ids = []
        for stage, letter_kw in (('shortlisted', {}), ('shortlisted', {'nric': '800202-10-2222'}),
                                 ('profile_complete', {'nric': None}), ('shortlisted', {'verdict': 'unreadable'})):
            app = _route3(stage, nric='030303-14-0211')
            _parent_ic(app)
            _letter(app, **letter_kw)
            cls.ids.append(app.id)

    def _outputs(self):
        from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
        from apps.scholarship.tests.test_req90_shadow_no_live_change import _live_outputs, _plain
        out = {}
        with transaction.atomic(), \
                mock.patch('django.utils.timezone.now', return_value=self.clock), \
                mock.patch('apps.scholarship.storage.create_signed_download_url', return_value=FAKE_URL), \
                mock.patch('apps.scholarship.storage.create_signed_download_urls',
                           side_effect=lambda paths, *a, **k: {p: FAKE_URL for p in paths}):
            for i in self.ids:
                ics = ApplicantDocument.objects.filter(application_id=i, doc_type='parent_ic')
                out[i] = dict(_live_outputs(i), income_ic_check=_plain(
                    [ApplicantDocumentSerializer(d, context={}).data.get('income_ic_check') for d in ics]))
            transaction.set_rollback(True)
        return out

    def test_the_live_doors_and_the_served_ic_check_do_not_call_it(self):
        self.clock = timezone.now()
        live = self._outputs()
        with mock.patch(TARGET, side_effect=AssertionError('support_letter_proof reached from a live door')):
            poisoned = self._outputs()
        self.assertEqual(poisoned, live)
        for i in self.ids:
            self.assertTrue(live[i]['income_ic_check'])
            self.assertEqual({c['proof_kind'] for c in live[i]['income_ic_check']}, {''})   # still not compared
            self.assertTrue(any(f.get('fact') == 'income' for f in live[i]['other_facts']))

    def test_the_poison_bites(self):
        from apps.scholarship.income_engine import identity_checks
        ic = ApplicantDocument.objects.filter(application_id=self.ids[0], doc_type='parent_ic').get()
        with mock.patch(TARGET, side_effect=AssertionError('bite')), self.assertRaises(AssertionError):
            identity_checks.support_letter_proof(ic, {'member': 'father'})
