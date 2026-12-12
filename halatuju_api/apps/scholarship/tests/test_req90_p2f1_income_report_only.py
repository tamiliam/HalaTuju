"""Request #90 P2f1 (16:00 stack review, medium finding): the income chip code stays REPORT ONLY.

``card_chips.income_doc_payload`` / ``income_chip_rows`` and the v1.2 income helpers they call sit in the LIVE
card adapter (``card_chips``), so the other guards let them through: the chip dry run passes every
card_chips caller, the shadow scan treats card_chips as live, and ``test_model_versions`` excuses those
imports (``_P2F1_REPORT_ONLY``). This static scan closes that gap until P2f2 moves them to their own shadow
module (TD-NEW-p2f1-income-own-shadow-module): under ``halatuju_api/`` (tests aside) the two pass-through
functions are named only by ``band_shift_report.py``, and the helpers only inside ``income_chip_rows`` (or
inside another listed helper of their own module). Comments and prose docstrings are not read.

Request #90 P2f2b-2: the report-only Income card adapter (``card_chips.income_card_input`` and its private
helpers, ``ADAPTER``) may also call the helpers and the pass-through; nothing outside it may name the adapter
(tests aside), so no verdict, serializer, blocker or gate reaches it until the Income switch.
"""
import ast
import re
from pathlib import Path

from django.test import SimpleTestCase

API_DIR = Path(__file__).resolve().parents[3]                    # halatuju_api
_SKIP_DIRS = frozenset({'tests', 'migrations', '__pycache__', 'node_modules', '.venv', 'venv', '.pytest_cache'})
REPORT = 'apps/scholarship/management/commands/band_shift_report.py'
CARD_CHIPS = 'apps/scholarship/card_chips.py'
#: The card_chips pass-through: only the band-shift report may name it.
PASS_THROUGH = frozenset({'income_doc_payload', 'income_chip_rows'})
#: The v1.2 income helpers, by defining module: only ``income_chip_rows`` (or another helper of the same
#: module) may name them.
HELPERS = {
    'apps/scholarship/doc_chips_income.py': frozenset({'v11_income_proof_rows', 'v11_str_rows',
                                                       'v11_support_doc_rows', 'v11_within_limit'}),
    'apps/scholarship/doc_chips_relationship.py': frozenset({'v11_bc_rows', 'v11_guardianship_rows',
                                                             'v11_best_relationship'}),
    'apps/scholarship/doc_chips_identity.py': frozenset({'v11_parent_ic_rows'}),
}
ALL_HELPERS = frozenset().union(*HELPERS.values())
#: The P2f2b-2 Income card adapter in card_chips (report only): it may name the helpers; nothing else may
#: name it.
ADAPTER = frozenset({'income_card_input', '_income_payload', '_relationship_entry', '_parent_ic_entry',
                     '_ic_check_against', '_str_route', '_income_proof_rows', '_earner_entries',
                     '_salary_route'})
GUARDED = PASS_THROUGH | ALL_HELPERS | ADAPTER
_DOTTED = re.compile(r'^[\w.]+$')


def _refs(tree, skip=frozenset()):
    """Every guarded name the tree names (a name, an attribute, a from-import, a dotted string), leaving out
    the bodies of the top-level functions in ``skip``."""
    hits = []
    todo = [n for n in tree.body if not (isinstance(n, ast.FunctionDef) and n.name in skip)]
    for top in todo:
        for node in ast.walk(top):
            if isinstance(node, ast.Name) and node.id in GUARDED:
                hits.append(node.id)
            elif isinstance(node, ast.Attribute) and node.attr in GUARDED:
                hits.append(node.attr)
            elif isinstance(node, ast.ImportFrom):
                hits.extend(a.name for a in node.names if a.name in GUARDED)
            elif (isinstance(node, ast.Constant) and isinstance(node.value, str) and _DOTTED.match(node.value)
                  and node.value.rsplit('.', 1)[-1] in GUARDED):
                hits.append(node.value.rsplit('.', 1)[-1])
    return hits


def offenders(rel, source):
    """The guarded names ``rel`` (a path under halatuju_api) names where it may not."""
    if rel == REPORT:
        return []
    tree = ast.parse(source)
    if rel == CARD_CHIPS:
        return _refs(tree, skip={'income_chip_rows'} | ADAPTER)
    return _refs(tree, skip=HELPERS.get(rel, frozenset()))


class TestIncomeChipCodeIsReportOnly(SimpleTestCase):
    def _files(self):
        for path in sorted(API_DIR.rglob('*.py')):
            if not _SKIP_DIRS.intersection(path.relative_to(API_DIR).parts):
                yield path.relative_to(API_DIR).as_posix(), path

    def test_only_the_band_shift_report_reaches_the_income_chip_code(self):
        found = {}
        for rel, path in self._files():
            hits = offenders(rel, path.read_text(encoding='utf-8'))
            if hits:
                found[rel] = sorted(set(hits))
        self.assertEqual(found, {}, 'a module outside band_shift_report reaches the P2f1 income chip code '
                                    '(report only until P2f2: TD-NEW-p2f1-income-own-shadow-module)')

    def test_the_scan_is_not_empty(self):
        """The report and income_chip_rows really name the guarded code, so the scan reads the right files."""
        report = ast.parse((API_DIR / REPORT).read_text(encoding='utf-8'))
        self.assertTrue(PASS_THROUGH <= set(_refs(report)))
        card = ast.parse((API_DIR / CARD_CHIPS).read_text(encoding='utf-8'))
        body = next(n for n in card.body if isinstance(n, ast.FunctionDef) and n.name == 'income_chip_rows')
        self.assertTrue({'v11_income_proof_rows', 'v11_str_rows', 'v11_support_doc_rows', 'v11_parent_ic_rows',
                         'v11_bc_rows', 'v11_guardianship_rows'} <= set(_refs(ast.Module(body=[body], type_ignores=[]))))

    def test_the_adapter_really_reads_the_helpers(self):
        """P2f2b-2: the adapter's bodies name the v1.2 rows, the best relationship and the Within limit."""
        card = ast.parse((API_DIR / CARD_CHIPS).read_text(encoding='utf-8'))
        bodies = [n for n in card.body if isinstance(n, ast.FunctionDef) and n.name in ADAPTER]
        self.assertEqual({n.name for n in bodies}, ADAPTER)
        self.assertTrue({'v11_income_proof_rows', 'v11_str_rows', 'v11_support_doc_rows', 'v11_parent_ic_rows',
                         'v11_bc_rows', 'v11_guardianship_rows', 'v11_best_relationship', 'v11_within_limit',
                         'income_doc_payload'} <= set(_refs(ast.Module(body=bodies, type_ignores=[]))))

    def test_a_live_card_chips_function_may_not_call_the_adapter(self):
        src = ('def card_scores(app):\n'
               '    return income_card_input(app)\n'
               'def income_card_input(app):\n'
               '    return _salary_route(app, [], None, None, None)\n')
        self.assertEqual(offenders(CARD_CHIPS, src), ['income_card_input'])
        self.assertEqual(offenders('apps/scholarship/verdict_ladder.py',
                                   'from .card_chips import income_card_input\n'), ['income_card_input'])

    def test_the_scan_catches_a_live_caller(self):
        """Synthetic sources (no real file): a live card_chips function, a view and a helper's own live
        neighbour that reach the income code are all caught."""
        card_src = ('def served_card_chips(doc, s):\n'
                    '    return income_chip_rows(income_doc_payload(doc, s))\n'
                    'def income_chip_rows(p):\n'
                    '    return doc_chips_income.v11_str_rows(p)\n')
        self.assertEqual(sorted(offenders(CARD_CHIPS, card_src)), ['income_chip_rows', 'income_doc_payload'])
        view_src = ("from apps.scholarship.card_chips import income_chip_rows\n"
                    "from apps.scholarship import doc_chips_relationship as R\n"
                    "p = mock.patch('apps.scholarship.doc_chips_income.v11_within_limit')\n"
                    "r = R.v11_bc_rows({}, {})\n")
        self.assertEqual(sorted(offenders('apps/scholarship/views/fake.py', view_src)),
                         ['income_chip_rows', 'v11_bc_rows', 'v11_within_limit'])
        identity_src = ('def v11_ic_rows(doc):\n'
                        '    return v11_parent_ic_rows(doc, {})\n'
                        'def v11_parent_ic_rows(doc, c):\n'
                        '    return []\n')
        self.assertEqual(offenders('apps/scholarship/doc_chips_identity.py', identity_src), ['v11_parent_ic_rows'])
        prose_src = '"""``v11_str_rows`` in prose."""\n# income_chip_rows\n'
        self.assertEqual(offenders('apps/scholarship/views/fake.py', prose_src), [])
