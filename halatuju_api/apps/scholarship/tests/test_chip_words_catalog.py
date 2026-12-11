"""Chip standard Sprint 9 Phase A: the chip-words catalog (``tests/fixtures/chip_words.json``) cannot drift.

The catalog lists every key / state / reason / student action / pill / student label the server can put on
a document chip, per family. It is generated (``eval/chip_words_catalog.py``), so a new server word is a
red test until the file is regenerated and reviewed, and the web then has to translate it. Every chip the
shared parity fixture produces must be inside it, and every document serializer must always serve
``chips`` + ``chip_pill``, also when the chip builder raises.
"""
import ast
import json
import pathlib
from unittest import mock

from django.test import SimpleTestCase, TestCase

from apps.scholarship import doc_chips, doc_chips_student
from apps.scholarship.eval import chip_words_catalog as catalog
from apps.scholarship.serializers import ApplicantDocumentSerializer
from apps.scholarship.serializers import documents as documents_ser
from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
from apps.scholarship.tests.factories import create_document, make_application, make_cohort

PARITY = pathlib.Path(__file__).resolve().parent / 'fixtures' / 'doc_chip_parity.json'
FAMILY = {'ic': 'identity_card', 'parent_ic': 'parent_ic', 'offer_letter': 'offer_letter', 'str': 'str',
          'salary_slip': 'income_proof', 'epf': 'income_proof', 'income_support_doc': 'support_doc',
          'water_bill': 'utility_bill', 'electricity_bill': 'utility_bill',
          'birth_certificate': 'relationship', 'guardianship_letter': 'relationship',
          'results_slip': 'academic', 'higher_results': 'academic', 'semester_result': 'academic',
          'school_leaving_cert': 'academic'}
CHIP_DOC_TYPES = tuple(FAMILY)
# Document types that earn no chip of their own (a photo, a letter ...): the parity fixture may carry them,
# and they can only earn the genuineness chip. A fixture type in neither FAMILY nor here fails the test, so a
# new chip family cannot be skipped by accident.
CHIPLESS_TYPES = frozenset({'photo', 'statement_of_intent'})
SCHOLARSHIP = pathlib.Path(__file__).resolve().parent.parent


def _is_junk_reason(reason):
    """str() of a junk value the parity fixture feeds on purpose (a list, a dict, a bare number): not a word."""
    return reason.startswith(('[', '{')) or reason.isdigit()


def _load():
    return json.loads(catalog.CATALOG_PATH.read_text(encoding='utf-8'))


class CatalogDriftTests(SimpleTestCase):
    def test_the_committed_catalog_is_what_the_code_builds(self):
        self.assertEqual(
            catalog.render_catalog(), catalog.CATALOG_PATH.read_text(encoding='utf-8'),
            'A chip word changed in the code. Review the new word (the web needs a translation for it), then '
            'regenerate the catalog: ' + catalog.REGENERATE)

    def test_the_catalog_is_stable_and_sorted(self):
        self.assertEqual(catalog.render_catalog(), catalog.render_catalog())
        for fam in _load()['families'].values():
            for field in ('officer_keys', 'student_keys', 'reasons', 'student_labels'):
                self.assertEqual(fam[field], sorted(set(fam[field])), field)

    def test_the_global_words_are_the_code_constants(self):
        data = _load()
        self.assertEqual(data['student_actions'], sorted(doc_chips.STUDENT_ACTIONS))
        self.assertEqual(data['pills'], sorted(doc_chips.PILLS))
        self.assertEqual(data['states'], sorted(set(doc_chips.STATES.values())))


class ParityChipsAreInTheCatalogTests(SimpleTestCase):
    """Every chip either module builds for a parity-fixture document is a word the catalog lists."""

    def _check(self, module, cases, audience, allow_junk=False):
        data = _load()
        fams = data['families']
        junk_hits = []
        for case in cases:
            doc = case['doc']
            # a type with no chips of its own (a photo ...) can only earn the genuineness chip
            self.assertTrue(doc['doc_type'] in FAMILY or doc['doc_type'] in CHIPLESS_TYPES,
                            f"doc type {doc['doc_type']!r} has no catalog family: add it to FAMILY (or CHIPLESS_TYPES)")
            fam = fams.get(FAMILY.get(doc['doc_type']), fams['genuineness'])
            gen, year = fams['genuineness'], fams['year']
            keys_field = 'officer_keys' if audience == 'officer' else 'student_keys'
            # every other listed document earns the student's soft supporting chip (support_doc family)
            sup = fams['support_doc'] if audience == 'student' else fam
            keys = set(fam[keys_field]) | set(gen[keys_field]) | set(year[keys_field]) | set(sup[keys_field])
            reasons = set(fam['reasons']) | set(gen['reasons']) | set(year['reasons']) | set(sup['reasons'])
            labels = set(fam['student_labels']) | set(gen['student_labels']) | set(sup['student_labels'])
            chips = module.chips_for(doc)
            with self.subTest(case['name']):
                for c in chips:
                    self.assertIn(c['key'], keys, c)
                    self.assertIn(c['state'], data['states'], c)
                    self.assertIn(c['status'], data['statuses'], c)
                    self.assertIn(c['kind'], data['kinds'], c)
                    self.assertIn(c['student_action'], data['student_actions'], c)
                    if allow_junk and _is_junk_reason(c['reason']):   # officer chips only: see test_officer_chips
                        junk_hits.append((case['name'], c['reason']))
                    else:
                        self.assertIn(c['reason'], reasons, c)
                    if audience == 'student':
                        self.assertIn(c['label'], labels, c)
                self.assertIn(module.pill_for(chips), data['pills'])
        return junk_hits

    def test_officer_chips(self):
        cases = json.loads(PARITY.read_text(encoding='utf-8'))['cases']
        # the officer chips str() a junk value the fixture feeds on purpose; at least one case must hit the
        # filter, so it is never dead code
        self.assertTrue(self._check(doc_chips, cases, 'officer', allow_junk=True),
                        'the junk-reason filter matched no case: dead')

    def test_student_chips(self):
        cases = json.loads(PARITY.read_text(encoding='utf-8'))['student_cases']
        self._check(doc_chips_student, cases, 'student')   # strict: no junk filter


# -- the AST guard: a new literal chip word in the chip modules must be in the catalog ---------
#
# Parses the chip modules and collects every STRING LITERAL the code hands to the chip builders, by role:
#   key      first argument of the chip helpers, a dict value under 'key', the first item of a chip row tuple
#   status   the tone word of a row / helper call / 'status' dict value (verified / partial / not / unknown)
#   reason   the reason argument of the helpers, a 'reason' dict value, the third item of a row tuple, the
#            second of a (status, reason) pair, NAME_REASON constants
#   checkword the keys of a check-word -> tone table (a reason, or a label variant such as match.name-missing)
#   kind / state / student_action   dict values under those names; the returns (and ``.get`` defaults) of the
#            *_action functions, and the values of the *_ACTION tables
#   label    the literal tail of ``<prefix> + 'tail'`` (the prefixes _D / _I / _U / _S / _L / _O)
# and asserts each one is in the catalog (by role, any family). A literal added in ``_offer_letter`` or
# ``_utility_bill`` with no catalog entry turns this red, whether or not the parity fixture produces it.
# Honest limits (KNOWN GAPS, also in document-chip-standard.md): a word that is BUILT at run time is not
# a literal and is not seen here: ``not_<doc type>`` reasons, the ``assist.<verdict>`` / ``icCheck.<word>``
# label tails, a reason that is ``str(some value)``, the offer chip KINDS (not an ``_offer_row`` role; the
# catalog lists them by hand), and any word an engine
# serves (``authenticity.status``, the check words). Those are covered by the generator reading the
# real tables and by the parity-membership test, not by this one.
CHIP_MODULES = ('doc_chips', 'doc_chips_student', 'doc_chips_academic', 'doc_chips_relationship',
                'doc_chips_offer', 'doc_chips_identity',
                'doc_chips_income')          # request #90 P2f1: the v1.2 income rows (shadow), moved out of doc_chips
TONES = ('verified', 'partial', 'not', 'unknown')
# helper name -> argument roles, per module (the officer and student helpers have different signatures)
HELPERS = {
    'doc_chips': {'_chip': ('key', 'status', 'reason', 'kind')},
    'doc_chips_student': {'_chip': ('key', 'status', 'reason', 'label', 'kind'),
                          '_plain': ('key', 'label', 'reason'), '_note': ('label', 'reason'),
                          '_income_chip': ('key', 'status', 'reason'), '_bill_chip': ('key', 'status', 'reason'),
                          '_str_chip': ('key', 'status', 'reason')},
    'doc_chips_academic': {'_chip': ('key', 'status', 'reason', 'kind')},
    'doc_chips_offer': {'_offer_row': ('key', 'status', 'reason')},
}
DICT_ROLES = {'key': 'key', 'status': 'status', 'reason': 'reason', 'state': 'state', 'kind': 'kind',
              'student_action': 'student_action'}
LABEL_PREFIXES = ('_D', '_I', '_U', '_S', '_L', '_O')
# Literals the walk meets that are NOT chip words, each with why (keep this honest and short):
NOT_CHIP_WORDS = {
    ('checkword', 'warn'): 'tone-variant NAME inside _SUPPORT_TONE (picks a tone; never served)',
    ('checkword', 'info'): 'tone-variant NAME inside _SUPPORT_TONE (picks a tone; never served)',
    ('reason', 'verified'): "doc_chips_offer.v11_offer_rows tests status in ('unknown', 'verified') (request #90); "
                            'the tuple rule reads that membership tuple as (status, reason). A tone, never a reason',
}


def _literals(node):
    """The string literals a chip argument can evaluate to (through ``a if c else b`` and ``a or b``)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value
    elif isinstance(node, ast.IfExp):
        yield from _literals(node.body)
        yield from _literals(node.orelse)
    elif isinstance(node, ast.BoolOp):
        for v in node.values:
            yield from _literals(v)


def _action_words(node):
    """An action function's return: literals, and the default of ``TABLE.get(key, 'we_check')``."""
    out = set(_literals(node))
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call) and getattr(sub.func, 'attr', '') == 'get' and len(sub.args) == 2:
            out.update(_literals(sub.args[1]))
    return out


def collect_chip_literals(module_name):
    """``{(role, literal)}`` for one chip module; a missing module fails loudly."""
    path = SCHOLARSHIP / f'{module_name}.py'
    if not path.exists():
        raise AssertionError(f'chip module {module_name} is listed in CHIP_MODULES but {path} does not exist')
    found = set()
    helpers = HELPERS.get(module_name, {})
    for n in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if isinstance(n, ast.Call) and getattr(n.func, 'id', None) in helpers:
            roles = helpers[n.func.id]
            for role, arg in zip(roles, n.args):
                found.update((role, w) for w in _literals(arg))
            for kw in n.keywords:
                if kw.arg in roles:
                    found.update((kw.arg, w) for w in _literals(kw.value))
        elif isinstance(n, ast.Dict):
            if n.values and all(isinstance(v, ast.Constant) and v.value in TONES for v in n.values):
                found.update(('checkword', k.value) for k in n.keys if isinstance(k, ast.Constant))   # word -> tone
            elif not all(isinstance(v, ast.Constant) and isinstance(v.value, str) for v in n.values):
                for k, v in zip(n.keys, n.values):          # a chip dict (an all-literal key map is skipped)
                    if isinstance(k, ast.Constant) and k.value in DICT_ROLES:
                        found.update((DICT_ROLES[k.value], w) for w in _literals(v))
        elif isinstance(n, ast.Tuple) and n.elts and isinstance(n.elts[0], ast.Constant):
            e = n.elts
            if len(e) >= 3 and isinstance(e[1], ast.Constant) and e[1].value in TONES and isinstance(e[0].value, str):
                found.add(('key', e[0].value))                      # a chip row: (key, status, reason, capped)
                found.add(('status', e[1].value))
                if len(e) > 2:
                    found.update(('reason', w) for w in _literals(e[2]))
            elif len(e) >= 2 and e[0].value in TONES:               # a (status, reason[, kind, value]) tuple
                found.update(('reason', w) for w in _literals(e[1]))
        elif isinstance(n, ast.FunctionDef) and 'action' in n.name:
            for r in ast.walk(n):
                if isinstance(r, ast.Return) and r.value is not None:
                    found.update(('student_action', w) for w in _action_words(r.value))
        elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add) and isinstance(n.right, ast.Constant) \
                and isinstance(n.left, ast.Name) and n.left.id in LABEL_PREFIXES and isinstance(n.right.value, str):
            found.add(('label', n.right.value))
        elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            name = n.targets[0].id
            if name.endswith('_REASON') and isinstance(n.value, ast.Constant):
                found.add(('reason', n.value.value))
            elif name.endswith('_ACTION') and isinstance(n.value, ast.Dict):      # (key, state) -> action tables
                found.update(('student_action', w) for v in n.value.values for w in _literals(v))
    return found


def catalog_words_by_role(data):
    fams = list(data['families'].values())
    return {
        'key': {k for f in fams for k in f['officer_keys'] + f['student_keys']},
        'status': set(data['statuses']),
        'reason': {r for f in fams for r in f['reasons']},
        'state': set(data['states']),
        'kind': set(data['kinds']),
        'student_action': set(data['student_actions']),
        'labels': {x for f in fams for x in f['student_labels']},
    }


def missing_from_catalog(data):
    """``([(module, role, literal)], checked)``: what the chip modules use that the catalog does not list."""
    words = catalog_words_by_role(data)
    missing, checked = [], 0
    for module_name in CHIP_MODULES:
        for role, lit in sorted(collect_chip_literals(module_name)):
            if (role, lit) in NOT_CHIP_WORDS:
                continue
            checked += 1
            if role == 'checkword':          # a check word the table maps to a tone, or a label variant (match.*)
                ok = lit in words['reason'] or any(x.endswith('.' + lit) for x in words['labels'])
            elif role == 'label':
                ok = lit.endswith('.') or any(x.endswith(lit) for x in words['labels'])   # 'icCheck.' = a prefix
            else:
                ok = lit in words[role]
            if not ok:
                missing.append((module_name, role, lit))
    return missing, checked


class EveryLiteralChipWordIsInTheCatalogTests(SimpleTestCase):
    def test_every_literal_the_chip_modules_build_chips_from_is_listed(self):
        missing, checked = missing_from_catalog(_load())
        self.assertGreater(checked, 80, 'the AST walk found almost nothing: the patterns no longer match the code')
        self.assertEqual(missing, [], 'A chip word is written in a chip module but is not in the catalog. Add it to '
                         'the generator (eval/chip_words_catalog.py), review it, then regenerate: ' + catalog.REGENERATE)

    def test_the_guard_goes_red_for_a_new_word(self):
        """A catalog without a word that the code uses is reported (the guard is not vacuous)."""
        data = _load()
        for fam in data['families'].values():
            fam['reasons'] = [r for r in fam['reasons'] if r != 'figure_refused']
        missing, _ = missing_from_catalog(data)
        self.assertIn(('doc_chips', 'reason', 'figure_refused'), missing)

    def test_an_offer_reason_missing_from_the_catalog_is_reported(self):
        """The offer module is walked too: dropping one of its reason words turns the guard red."""
        data = _load()
        for fam in data['families'].values():
            fam['reasons'] = [r for r in fam['reasons'] if r != 'not_shown']
        missing, _ = missing_from_catalog(data)
        self.assertIn(('doc_chips_offer', 'reason', 'not_shown'), missing)

    def test_every_chip_module_file_is_walked(self):
        on_disk = {p.stem for p in SCHOLARSHIP.glob('doc_chips*.py')}
        self.assertEqual(on_disk, set(CHIP_MODULES), 'a doc_chips*.py file is not in CHIP_MODULES (or vice versa)')

    def test_a_missing_module_fails_loudly(self):
        with self.assertRaises(AssertionError):
            collect_chip_literals('doc_chips_does_not_exist')

    def test_the_allowlist_has_no_dead_entries(self):
        seen = set().union(*(collect_chip_literals(m) for m in CHIP_MODULES))
        for entry in NOT_CHIP_WORDS:
            self.assertIn(entry, seen, f'{entry} is allow-listed but no longer found: remove it')


class EverySerializerAlwaysServesChipsTests(TestCase):
    """Both document serializers serve ``chips`` + ``chip_pill`` for every chip document type, with no check
    served, and when the chip builder raises (``_served_chips``: [] + 'unread' + the loud counter)."""

    def setUp(self):
        self.app = make_application('assigned', cohort=make_cohort())

    def _docs(self):
        return [create_document(self.app, dt, storage_path=f's/{dt}') for dt in CHIP_DOC_TYPES]

    def test_chips_and_pill_are_always_served_with_known_words(self):
        pills = _load()['pills']
        for ser in (ApplicantDocumentSerializer, AdminApplicantDocumentSerializer):
            for d in self._docs():
                with self.subTest(ser.__name__, doc_type=d.doc_type):
                    data = ser(d).data
                    self.assertIn('chips', data)
                    self.assertIn('chip_pill', data)
                    self.assertIsInstance(data['chips'], list)
                    self.assertIn(data['chip_pill'], pills)

    def test_a_raise_serves_no_chips_unread_and_counts(self):
        for ser, module in ((ApplicantDocumentSerializer, doc_chips_student),
                            (AdminApplicantDocumentSerializer, doc_chips)):
            for d in self._docs():
                before = documents_ser.CHIP_FALLBACKS['count']
                with self.subTest(ser.__name__, doc_type=d.doc_type), \
                        mock.patch.object(module, 'chips_for', side_effect=ValueError('x')), \
                        mock.patch.object(documents_ser.logger, 'error'):
                    data = ser(d).data
                    self.assertEqual((data['chips'], data['chip_pill']), ([], 'unread'))
                    self.assertEqual(documents_ser.CHIP_FALLBACKS['count'], before + 1)
