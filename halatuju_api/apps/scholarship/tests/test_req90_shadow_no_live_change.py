"""Request #90 Phase 2 after the switch (P2b2): what the card points changed, and what they did NOT.
Key document: halatuju_api/docs/card-points-system.html (request #90).

Since P2b2 the card points (``card_points``, ``card_chips``, ``academic_document_rule``: the LIVE card
modules) set the Identity, Academic and Pathway bands of ``build_verdict``. Everything else must be as
before, and one module stays SHADOW: the ``band_shift_report`` command. (P2c, 2026-12-11: ``card_blocks``
and the new ``card_notes`` went LIVE: the consent gate reads the card bands.)

Proofs, synthetic data only:

1. Run-time. Synthetic applications (Identity, Academic and Pathway documents; green, amber and red reads;
   open and submitted) are put through the live doors twice: once as live, once with the card path cut
   (``verdict_ladder.card_point_scores`` returns nothing, so every card takes the old ladder). The two
   shadow modules are POISONED in both runs (``sys.modules[name] = None`` and the attribute dropped from
   the parent package, so any import of them raises). The Income fact, every other non-card fact,
   ``consent_blockers`` and the four ``services.blockers`` gates must be equal across the two runs; the
   Identity, Academic and Pathway bands must sit inside ``fact_bands.BANDS`` and be the card points' own.
2. Static. No module under ``halatuju_api/`` (tests and the shadow modules aside) imports a shadow module,
   names one in a string (an ``import_module`` / ``call_command`` by name) or reaches one as a package
   attribute. The live card modules are reached only by their listed importers (``LIVE_CARD_IMPORTERS``),
   and only the card modules (live or shadow) call the chip modules' ``v11_*`` functions.
3. The key document's example tables, pinned through the live chain: chip rows, then points, then band,
   then the verdict fact (``_set_card_band``) and ``fact_bands``. And ruling Q3 (which results document
   the Academic card reads), on ``card_chips.academic_routes``.
"""
import ast
import importlib
import importlib.util
import json
import sys
from pathlib import Path
from unittest import mock

from django.db import transaction
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.tests.factories import make_application, make_cohort, make_student

#: Still shadow after P2c: the band-shift report only. (#90 P2c: card_blocks, the consent gate's rules, went
#: live; it moved from SHADOW to LIVE_CARD, with the new card_notes.) Request #90 P2f2a: the Income card
#: points (``card_points_income``) were shadow too until the Income switch (Sprint 3).
SHADOW = ('apps.scholarship.management.commands.band_shift_report',)    # P2f2e: card_points_income is live
#: LIVE since P2b2: the card points set the Identity, Academic and Pathway bands. LIVE since P2c (2026-12-11):
#: card_blocks (the consent gate reads the cards) and card_notes (the Found / Needed / Certain rows).
LIVE_CARD = ('apps.scholarship.card_points', 'apps.scholarship.card_points_income', 'apps.scholarship.card_chips',
             'apps.scholarship.card_chips_income',
             'apps.scholarship.academic_document_rule', 'apps.scholarship.card_blocks',
             'apps.scholarship.card_notes')
#: The only live modules (beyond the card modules themselves) that may reach a live card module, with why.
LIVE_CARD_IMPORTERS = {
    'apps/scholarship/verdict_ladder.py': 'the verdict reads the I/A/P bands from the card points (lazy import)',
    'apps/scholarship/verdict_income_salary.py': 'the verdict reads the Income band from the card points (lazy import)',
    'apps/scholarship/income_open_reason.py': 'names why an Income card is not Certain, off the chips the card points counted (#90 P2f2c gap 4)',
    'apps/scholarship/serializers/documents.py': 'serves the v1.1 chips (card_chips) to the officer (ruling Q7 a)',
    'apps/scholarship/model_table.py': 'names the card files as strings so the verdict digest moves',
    # #90 P2c: the consent gate and the card notes read the card bands.
    'apps/scholarship/services/document_gate.py': 'the sign and the submit step block on a red card (#90 Sprint 3)',
    'apps/scholarship/services/consent_blockers.py': 'names the Income card codes; slots via results_documents_read',
    'apps/scholarship/services/income_gate.py': 'the sign and the submit step block on a red Income card (#90 P2f2d1a)',
    'apps/scholarship/views/consent.py': 'the student consent GET serves the card notes (verdict_of, card_notes)',
    'apps/scholarship/serializers_admin/detail_blocks.py': 'the officer detail serves ai_card_notes (lazy import)',
    'apps/scholarship/serializers_admin/required_docs.py': 'the Documents panel takes its Income rows from the card (#90 Sprint 3 d1b)',
    # Lead ruling 10 (P2b2): the dry run lets the verdict reach the chip rows through card_chips only; it
    # names the adapter as a string to recognise its frame and imports nothing from it.
    'apps/scholarship/eval/chip_dry_run.py': 'names card_chips (a string) as the one adapter the dry run lets through',
}
CARDS = ('identity', 'academic', 'pathway')
APPS_DIR = Path(__file__).resolve().parents[2]          # halatuju_api/apps
API_DIR = APPS_DIR.parent                                # halatuju_api (the static scan's root)
#: Folders the static scan skips: tests, and anything that is not our source.
_SKIP_DIRS = frozenset({'tests', '__pycache__', 'node_modules', '.venv', 'venv', '.pytest_cache'})
FAKE_URL = 'https://storage.invalid/signed'


class _Poisoned:
    """Context manager: every shadow module unimportable while inside, restored on exit."""

    def __enter__(self):
        self.saved = {}
        for name in SHADOW:
            parent, _, leaf = name.rpartition('.')
            pkg = sys.modules.get(parent)
            self.saved[name] = (sys.modules.get(name, _MISSING), pkg,
                                getattr(pkg, leaf, _MISSING) if pkg is not None else _MISSING)
            sys.modules[name] = None
            if pkg is not None and hasattr(pkg, leaf):
                delattr(pkg, leaf)
        return self

    def __exit__(self, *exc):
        for name, (mod, pkg, attr) in self.saved.items():
            if mod is _MISSING:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
            if pkg is not None and attr is not _MISSING:
                setattr(pkg, name.rpartition('.')[2], attr)
        return False


_MISSING = object()


def _v11_names():
    """The v1.1 chip functions (``v11_*``) of the live chip modules: only the shadow modules may call them
    (review r2 nit n1). Read from the modules, so a new one is scanned without editing this test.
    Request #90 P2f1 (review r1 M4) added ``doc_chips`` and ``doc_chips_relationship``: the key document
    v1.2 income chips live there, shadow only until P2f2 wires them. The income rows then moved, unchanged,
    to ``doc_chips_income``, so that module is read too (``doc_chips`` stays in the list)."""
    from apps.scholarship import (doc_chips, doc_chips_academic, doc_chips_identity, doc_chips_income,
                                  doc_chips_offer, doc_chips_relationship)
    return frozenset(n for m in (doc_chips_academic, doc_chips_identity, doc_chips_offer, doc_chips,
                                 doc_chips_income, doc_chips_relationship) for n in vars(m)
                     if n.startswith('v11_') and callable(getattr(m, n)))


V11_NAMES = _v11_names()


def _is_shadow_name(name, modules=SHADOW):
    """One of ``modules``' dotted names, or a dotted name under one (``apps.scholarship.card_chips.x``)."""
    return any(name == s or name.startswith(s + '.') for s in modules)


def _shadow_string(value, leaves, modules=SHADOW):
    """A string that names one of ``modules``: exact, a dotted name under one (as ``mock.patch`` /
    ``import_string`` take it), a bare leaf (``call_command``), or a relative leaf (``'.card_points'``)."""
    if _is_shadow_name(value, modules) or value in leaves:
        return True
    if value.startswith('.'):
        rel = value.lstrip('.')
        return any(rel == leaf or rel.startswith(leaf + '.') for leaf in leaves)
    return False


def _relative_import_module(call):
    """The absolute name a relative ``import_module(name, package)`` call resolves to, when both are string
    literals (an absolute name is caught by the string check); else None."""
    args = list(call.args)
    if not args or not isinstance(args[0], ast.Constant) or not isinstance(args[0].value, str):
        return None
    name = args[0].value
    pkg = args[1] if len(args) > 1 else next((k.value for k in call.keywords if k.arg == 'package'), None)
    if not name.startswith('.') or not (isinstance(pkg, ast.Constant) and isinstance(pkg.value, str)):
        return None
    try:
        return importlib.util.resolve_name(name, pkg.value)
    except (ImportError, ValueError):
        return None


def _dotted(node):
    """``a.b.c`` of a Name / Attribute chain, or '?' for anything else (a call, a subscript)."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f'{_dotted(node.value)}.{node.attr}'
    return '?'


def _plain(value):
    """A comparable, JSON-shaped copy (dates and decimals as text)."""
    return json.loads(json.dumps(value, default=str, sort_keys=True))


def _differing_paths(a, b, path=''):
    """Where two JSON-shaped values differ (for the failure message only)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [p for k in sorted(set(a) | set(b)) for p in _differing_paths(a.get(k), b.get(k), f'{path}.{k}')]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [p for n, (x, y) in enumerate(zip(a, b)) for p in _differing_paths(x, y, f'{path}[{n}]')]
    return [] if a == b else [path or '.']


def _live_outputs(app_id):
    """The live doors, on a freshly loaded row (no cached state carried over). ``CARD_DOORS`` (the I/A/P
    facts and bands) may differ between the runs; every other key must not."""
    from apps.scholarship.fact_bands import fact_bands
    from apps.scholarship.serializers_admin import AdminApplicationDetailSerializer
    from apps.scholarship.services import blockers, consent_blockers
    from apps.scholarship.verdict_engine import build_verdict

    def fresh():
        return ScholarshipApplication.objects.select_related('profile', 'cohort').get(pk=app_id)

    verdict = build_verdict(fresh())
    bands = fact_bands(verdict)
    return _plain({
        'cards': [f for f in verdict if f.get('fact') in CARDS],
        'card_bands': {k: v for k, v in bands.items() if k in CARDS},
        'fact_names': [f.get('fact') for f in verdict],
        'other_facts': [f for f in verdict if f.get('fact') not in CARDS],     # Income, and any other
        'other_fact_bands': {k: v for k, v in bands.items() if k not in CARDS},
        'cockpit_present': bool(AdminApplicationDetailSerializer(fresh(), context={}).data),
        'consent_blockers': list(consent_blockers(fresh())),
        'ic_identity_blockers': blockers.ic_identity_blockers(fresh()),
        'income_doc_blockers': blockers.income_doc_blockers(fresh()),
        'document_red_blockers': blockers.document_red_blockers(fresh()),
        'document_red_blockers_per_doc': blockers.document_red_blockers(fresh(), per_doc=True),
        'document_unreadable_blockers': blockers.document_unreadable_blockers(fresh()),
        'document_unreadable_blockers_per_doc': blockers.document_unreadable_blockers(fresh(), per_doc=True),
    })


#: The doors the switch may change; every other door of ``_live_outputs`` must not move.
CARD_DOORS = ('cards', 'card_bands')


def _ic(app, *, nric, name, run=True):
    return ApplicantDocument.objects.create(
        application=app, doc_type='ic', storage_path=f'{app.id}/ic/x', vision_nric=nric, vision_name=name,
        vision_run_at=timezone.now() if run else None)


def _read(app, doc_type, fields, *, verdict='ok', name_match=''):
    return ApplicantDocument.objects.create(
        application=app, doc_type=doc_type, storage_path=f'{app.id}/{doc_type}/x',
        vision_fields={'fields': fields, 'warnings': [], 'student_verdict': verdict, 'error': ''},
        vision_name_match=name_match, vision_run_at=timezone.now())


def _slip_fields(name, grades):
    subjects = ('BAHASA MELAYU', 'BAHASA INGGERIS', 'MATEMATIK', 'SEJARAH', 'SAINS', 'FIZIK')
    return {'candidate_name': name, 'results': [{'subject': s, 'grade': g} for s, g in zip(subjects, grades)],
            '_debug_rows': ['JUMLAH MATA PELAJARAN : ENAM']}


def _stpm_fields(name, pngk, label='PNGK'):
    return {'candidate_name': name, 'results_kind_detected': 'stpm', 'cgpa': pngk, 'cgpa_label': label}


def _offer_fields(name, official=True):
    return {'candidate_name': name, 'institution': 'UNIVERSITI CONTOH', 'programme': 'IJAZAH SARJANA MUDA',
            'is_official_offer': official}


GRADE_TREE = {'all': [{'section': 'results', 'own': [
    {'route': 'spm', 'all': [{'test': 'grade_count', 'at_least': 5, 'grade_or_better': 'C'}]},
    {'route': 'post_spm', 'all': [{'test': 'min_pngk', 'value': 3.0}]}]}]}


class SwitchChangesOnlyTheCardsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cohort = make_cohort(criteria=GRADE_TREE)
        cls.ids = []

        def app(stage, **student):
            s = make_student(nric=student.pop('nric', '030303-14-0211'), **student)
            a = make_application(stage, cohort=cohort, student=s)
            cls.ids.append(a.id)
            return a, s

        # 1. Open, SPM: IC green, slip red (no credits: the Academic card is Rule not met).
        a, s = app('shortlisted', name='ANIS A/P RAMAN', grades={'bm': 'A', 'eng': 'A'})
        _ic(a, nric=s.nric, name=s.name)
        _read(a, 'results_slip', _slip_fields(s.name, ['D'] * 6), name_match='match')
        _read(a, 'offer_letter', _offer_fields(s.name), name_match='match')
        # 2. Open, STPM: IC number differs (amber), PNGK below the floor, offer not official (red Type).
        a, s = app('shortlisted', name='BALA A/L SIVA', nric='000101-14-0223', results_exam_type='stpm',
                   completed_qualifications=['stpm'])
        _ic(a, nric='000101-14-0299', name=s.name)
        _read(a, 'higher_results', _stpm_fields(s.name, '2.50'), name_match='match')
        _read(a, 'offer_letter', _offer_fields(s.name, official=False), name_match='partial')
        # 3. Open: IC name disjoint (red), slip all A (green), a semester GPA only.
        a, s = app('shortlisted', name='CHITRA A/P MANI')
        _ic(a, nric=s.nric, name='SOMEONE ELSE ENTIRELY')
        _read(a, 'results_slip', _slip_fields(s.name, ['A'] * 6), name_match='mismatch')
        # 4. Submitted: IC not read yet (waiting), slip read with a blank grade, offer read.
        a, s = app('profile_complete', name='DEVI A/P KUMAR', nric='030303-14-0235')
        _ic(a, nric='', name='', run=False)
        _read(a, 'results_slip', _slip_fields(s.name, ['A', 'B', '', 'C', 'A', 'B']), name_match='match')
        _read(a, 'offer_letter', _offer_fields(s.name), name_match='match')
        # 5. Submitted: nothing uploaded; 6. Open: a slip the reader could not read.
        app('profile_complete', name='EZHIL A/L RAJ', nric='000101-14-0247')
        a, s = app('shortlisted', name='FARAH A/P GOPAL', nric='030303-14-0259')
        _read(a, 'results_slip', {}, verdict='unreadable')

    def _all_outputs(self):
        """Both runs read the same clock (the cockpit's query SLA counts time from now) and the same rows: a
        live door may stamp a row as it reads (the cockpit does), so each run is rolled back after it."""
        with transaction.atomic():
            out = self._outputs_once()
            transaction.set_rollback(True)
        return out

    def _outputs_once(self):
        with mock.patch('django.utils.timezone.now', return_value=self.clock), \
                mock.patch('apps.scholarship.storage.create_signed_download_url', return_value=FAKE_URL), \
                mock.patch('apps.scholarship.storage.create_signed_download_urls',
                           side_effect=lambda paths, *a, **k: {p: FAKE_URL for p in paths}):
            return {i: _live_outputs(i) for i in self.ids}

    def _both_runs(self):
        """(live, card path cut), the shadow modules poisoned in both."""
        self.clock = timezone.now()
        with _Poisoned():
            live = self._all_outputs()
            with mock.patch('apps.scholarship.verdict_ladder.card_point_scores', return_value={}):
                cut = self._all_outputs()
        return live, cut

    def test_the_poison_bites(self):
        for name in SHADOW:
            importlib.import_module(name)                       # importable before
        with _Poisoned():
            for name in SHADOW:
                with self.subTest(module=name), self.assertRaises(ImportError):
                    importlib.import_module(name)
            with self.assertRaises(ImportError):
                from apps.scholarship.management.commands import band_shift_report  # noqa: F401
            from apps.scholarship.card_chips import card_scores  # noqa: F401   the live path still loads
        for name in SHADOW:
            self.assertIsNotNone(importlib.import_module(name))  # restored after

    def test_the_cases_cover_open_and_submitted_and_every_card(self):
        apps = ScholarshipApplication.objects.filter(pk__in=self.ids)
        self.assertEqual({a.profile_completed_at is None for a in apps}, {True, False})
        kinds = set(ApplicantDocument.objects.filter(application_id__in=self.ids).values_list('doc_type', flat=True))
        self.assertTrue({'ic', 'results_slip', 'higher_results', 'offer_letter'} <= kinds)
        from apps.scholarship.card_chips import shadow_scores
        from apps.scholarship.verdict_engine import build_verdict
        bands = set()
        for a in apps:
            for card, score in shadow_scores(a, build_verdict(a)).items():
                bands.add((card, score['band']))
        self.assertGreater(len({b for _c, b in bands}), 2, bands)       # more than two bands seen

    def test_income_consent_and_the_gates_do_not_move_with_the_switch(self):
        """Income (and any other non-card fact), consent_blockers and the four services.blockers gates are
        the same with the card points live and with the card path cut (the old ladder)."""
        live, cut = self._both_runs()
        from apps.scholarship.card_blocks import CARD_BLOCK_CODES
        for i in self.ids:
            for door in live[i]:
                if door in CARD_DOORS:
                    continue
                a, b = live[i][door], cut[i][door]
                if door == 'consent_blockers':
                    # #90 P2c: the gate reads the card bands, so the five card codes may differ between the
                    # runs; every other code (form steps, system, income) must not.
                    a, b = [c for c in a if c not in CARD_BLOCK_CODES], [c for c in b if c not in CARD_BLOCK_CODES]
                with self.subTest(application=i, door=door):
                    self.assertEqual(b, a, _differing_paths(a, b))
        self.assertTrue(all(live[i]['cockpit_present'] for i in self.ids))   # a real payload
        self.assertTrue(any(f.get('fact') == 'income' for i in self.ids for f in live[i]['other_facts']))

    def test_the_switch_bites_and_stays_inside_the_bands(self):
        """The card facts carry the card points (band + points) when live, and none when cut; every card
        band is one of fact_bands.BANDS and matches its fact's status word."""
        from apps.scholarship.fact_bands import BANDS
        from apps.scholarship.verdict_ladder import STATUS_OF_BAND
        live, cut = self._both_runs()
        scored = 0
        for i in self.ids:
            for fact in live[i]['cards']:
                with self.subTest(application=i, card=fact['fact']):
                    self.assertIn(live[i]['card_bands'][fact['fact']], BANDS)
                    if 'points' in fact:
                        scored += 1
                        self.assertEqual(live[i]['card_bands'][fact['fact']], fact['band'])
                        status = STATUS_OF_BAND[fact['band']]
                        if fact['waiting'] and status == 'verified':
                            status = 'review'         # review r1 finding 1: a Waiting card is never verified
                        self.assertEqual(fact['status'], status)
            for fact in cut[i]['cards']:
                self.assertNotIn('points', fact)
                self.assertNotIn('band', fact)
                self.assertIn(cut[i]['card_bands'][fact['fact']], BANDS)
        self.assertGreater(scored, 5)
        self.assertNotEqual([live[i]['card_bands'] for i in self.ids], [cut[i]['card_bands'] for i in self.ids])

    def test_the_verdict_band_is_the_adapters_band(self):
        """The live verdict's I/A/P band is exactly ``card_chips.card_scores``' band (one source of truth)."""
        from apps.scholarship.card_chips import card_scores, verdict_rule_codes
        from apps.scholarship.fact_bands import fact_bands
        from apps.scholarship.verdict_engine import build_verdict
        for a in ScholarshipApplication.objects.filter(pk__in=self.ids).select_related('profile', 'cohort'):
            verdict = build_verdict(a)
            bands = fact_bands(verdict)
            for card, score in card_scores(a, verdict_rule_codes(verdict)).items():
                with self.subTest(application=a.id, card=card):
                    self.assertEqual(bands.get(card), score['band'])


class NoLiveModuleImportsTheShadowTests(TestCase):
    """Static: a live module never imports a shadow module (and never names one in a string); the live
    card modules are reached only by ``LIVE_CARD_IMPORTERS``."""

    SHADOW_FILES = {APPS_DIR / (name.split('.', 1)[1].replace('.', '/') + '.py') for name in SHADOW}
    LIVE_CARD_FILES = {APPS_DIR / (name.split('.', 1)[1].replace('.', '/') + '.py') for name in LIVE_CARD}
    #: The synthetic-source tests scan for both families (the scan's forms, whatever the module's status).
    ALL_CARD = SHADOW + LIVE_CARD

    @staticmethod
    def _package_of(path):
        rel = path.relative_to(APPS_DIR.parent).with_suffix('')
        parts = list(rel.parts)
        return '.'.join(parts[:-1] if parts[-1] != '__init__' else parts[:-1])

    def _hits(self, path, modules=SHADOW, v11=True):
        """Every way ``path`` reaches one of ``modules`` (and, with ``v11``, a ``v11_*`` chip function)."""
        tree = ast.parse(path.read_text(encoding='utf-8'))
        pkg = self._package_of(path)
        leaves = {n.rpartition('.')[2] for n in modules}
        v11_names = V11_NAMES if v11 else frozenset()
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found += [a.name for a in node.names if _is_shadow_name(a.name, modules)]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ''
                if node.level:
                    root = pkg.split('.')
                    root = root[:len(root) - (node.level - 1)]
                    base = '.'.join(root + ([node.module] if node.module else []))
                for a in node.names:
                    full = f'{base}.{a.name}'
                    if base in modules or full in modules:
                        found.append(full if full in modules else base)
                    elif a.name in v11_names:
                        found.append(f'import {full}')
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if _shadow_string(node.value, leaves, modules) or node.value in v11_names:
                    found.append(f'string {node.value!r}')
            elif isinstance(node, ast.Call) and _dotted(node.func).rpartition('.')[2] == 'import_module':
                # Review r2 nit n1: import_module('.card_points', 'apps.scholarship'), resolved.
                name = _relative_import_module(node)
                if name and _is_shadow_name(name, modules):
                    found.append(f'import_module {name}')
            elif isinstance(node, ast.Name) and node.id in v11_names:
                found.append(f'name {node.id}')
            elif isinstance(node, ast.Attribute) and node.attr in v11_names:
                found.append(f'attribute {_dotted(node.value)}.{node.attr}')
            elif isinstance(node, ast.Attribute) and node.attr in leaves:
                # Review r1 nit 7: ``scholarship.card_points`` (a module reached as an attribute of its
                # package, never imported by name). Only ``self.`` / ``cls.`` attributes are let through.
                base = _dotted(node.value)
                if base not in ('self', 'cls'):
                    found.append(f'attribute {base}.{node.attr}')
        return found

    def test_the_scan_sees_a_shadow_import(self):
        hits = self._hits(APPS_DIR / 'scholarship' / 'management' / 'commands' / 'band_shift_report.py',
                          self.ALL_CARD)
        self.assertIn('apps.scholarship.card_blocks', hits)
        self.assertIn('apps.scholarship.card_chips', hits)
        hits = self._hits(APPS_DIR / 'scholarship' / 'card_chips.py', LIVE_CARD)
        self.assertIn('apps.scholarship.card_points', hits)

    def test_the_scan_sees_attribute_access(self):
        src = ('from apps import scholarship\n'
               'import apps.scholarship\n'
               'x = scholarship.card_points.card_score\n'
               'y = apps.scholarship.academic_document_rule\n'
               'z = self.card_chips\n')
        with mock.patch.object(Path, 'read_text', return_value=src):
            hits = self._hits(API_DIR / 'apps' / 'scholarship' / 'views' / 'fake.py', self.ALL_CARD)
        self.assertEqual(sorted(hits), ['attribute apps.scholarship.academic_document_rule',
                                        'attribute scholarship.card_points'])

    def test_the_scan_sees_dotted_and_relative_strings_and_v11_names(self):
        """Review r2 nit n1: every new form, on a synthetic source (no real file)."""
        src = ("from unittest import mock\n"
               "import importlib\n"
               "from django.utils.module_loading import import_string\n"
               "from apps.scholarship.doc_chips_offer import v11_offer_rows\n"
               "from apps.scholarship import doc_chips_identity as I\n"
               "p = mock.patch('apps.scholarship.card_chips.x')\n"
               "f = import_string('apps.scholarship.card_points.card_score')\n"
               "m = importlib.import_module('.card_points', 'apps.scholarship')\n"
               "n = importlib.import_module('.commands.band_shift_report', package='apps.scholarship.management')\n"
               "r = v11_offer_rows({}, {})\n"
               "s = I.v11_ic_rows({})\n")
        with mock.patch.object(Path, 'read_text', return_value=src):
            hits = self._hits(API_DIR / 'apps' / 'scholarship' / 'views' / 'fake.py', self.ALL_CARD)
        for hit in ("string 'apps.scholarship.card_chips.x'",
                    "string 'apps.scholarship.card_points.card_score'",
                    "string '.card_points'",
                    'import_module apps.scholarship.card_points',
                    'import_module apps.scholarship.management.commands.band_shift_report',
                    'import apps.scholarship.doc_chips_offer.v11_offer_rows',
                    'name v11_offer_rows',
                    'attribute I.v11_ic_rows'):
            with self.subTest(hit=hit):
                self.assertIn(hit, hits)

    def test_the_scan_lets_near_names_through(self):
        """No false alarm: a name that only shares a prefix, a non-v11 chip function, an absolute non-shadow
        import_module."""
        src = ("import importlib\n"
               "a = 'apps.scholarship.card_chipsx'\n"
               "b = 'apps.scholarship.card_points_extra.y'\n"
               "c = importlib.import_module('.doc_chips_offer', 'apps.scholarship')\n"
               "from apps.scholarship.doc_chips_offer import offer_rows\n"
               "d = offer_rows({}, {})\n")
        with mock.patch.object(Path, 'read_text', return_value=src):
            hits = self._hits(API_DIR / 'apps' / 'scholarship' / 'views' / 'fake.py', self.ALL_CARD)
        self.assertEqual(hits, [])

    def test_the_v11_names_are_read_from_the_chip_modules(self):
        self.assertTrue({'v11_ic_rows', 'v11_slip_rows', 'v11_higher_rows', 'v11_offer_rows',
                         'v11_wholly_unreadable'} <= V11_NAMES, V11_NAMES)
        # Request #90 P2f1: the income chips of the key document v1.2 (shadow only).
        self.assertTrue({'v11_income_proof_rows', 'v11_str_rows', 'v11_support_doc_rows', 'v11_within_limit',
                         'v11_parent_ic_rows', 'v11_bc_rows', 'v11_guardianship_rows',
                         'v11_best_relationship'} <= V11_NAMES, V11_NAMES)
        self.assertFalse({n for n in V11_NAMES if not n.startswith('v11_')})

    def test_the_scan_sees_a_live_use_of_an_income_chip_function(self):
        """Request #90 P2f1 (review r1 M4): a live caller of a v1.2 income chip function is a hit, by import,
        by name and by attribute (a synthetic source, no real file)."""
        src = ("from apps.scholarship.doc_chips_income import v11_within_limit\n"
               "from apps.scholarship import doc_chips_relationship as R\n"
               "a = v11_within_limit([], 0)\n"
               "b = R.v11_best_relationship([])\n")
        with mock.patch.object(Path, 'read_text', return_value=src):
            hits = self._hits(API_DIR / 'apps' / 'scholarship' / 'views' / 'fake.py')
        for hit in ('import apps.scholarship.doc_chips_income.v11_within_limit', 'name v11_within_limit',
                    'attribute R.v11_best_relationship'):
            with self.subTest(hit=hit):
                self.assertIn(hit, hits)

    def test_the_scan_covers_all_of_halatuju_api(self):
        scanned = {p.relative_to(API_DIR).parts[0] for p in self._live_files()}
        self.assertTrue({'apps', 'halatuju', 'scripts', 'manage.py'} <= scanned, scanned)

    def _live_files(self):
        for path in sorted(API_DIR.rglob('*.py')):
            parts = path.relative_to(API_DIR).parts
            if _SKIP_DIRS.intersection(parts) or path in self.SHADOW_FILES:
                continue
            yield path

    def test_no_live_module_imports_a_shadow_module(self):
        """The live card modules may call the v1.1 chip functions (they are the card points' input); no
        live module reaches card_blocks or the band-shift report."""
        offenders = {}
        for path in self._live_files():
            hits = self._hits(path, SHADOW, v11=path not in self.LIVE_CARD_FILES)
            if hits:
                offenders[str(path.relative_to(API_DIR))] = hits
        self.assertEqual(offenders, {}, 'a live module reaches a shadow module (the band-shift report is still shadow)')

    def test_only_the_listed_modules_reach_a_live_card_module(self):
        """P2b2: the verdict (lazily), the document serializer and the model table, nothing else. Each
        listed importer must still reach one, so the list cannot rot."""
        reached = set()
        for path in self._live_files():
            if path in self.LIVE_CARD_FILES:
                continue
            if self._hits(path, LIVE_CARD, v11=False):
                reached.add(path.relative_to(API_DIR).as_posix())
        self.assertEqual(reached, set(LIVE_CARD_IMPORTERS))


def _rows(track, **not_green):
    """A document's chip rows on ``track``: every weighted chip green except those named
    (``name='not'``, ``ic_no='unknown'``...)."""
    from apps.scholarship.card_points import WEIGHTS
    vals = {k: not_green.get(k, 'verified') for k in WEIGHTS[track]}
    # A (status, reason) value carries its reason (owner decision idA: 'not_printed' moves the IC weight).
    return [(k, *v) if isinstance(v, tuple) else (k, v) for k, v in vals.items()]


def _entry(track, missing=False, issuer_prints_no_ic=False, **not_green):
    return {'track': track, 'rows': [] if missing else _rows(track, **not_green), 'missing': missing,
            'issuer_prints_no_ic': issuer_prints_no_ic}


#: Key document v1.2 example tables (Academic, Pathway; a few Identity rows; the 27-row Identity table is
#: pinned in test_card_points_identity_table): (label, routes, rule not met, points, band).
KEY_DOCUMENT_EXAMPLES = (
    # Academic: SPM slip
    ('SPM none', [[_entry('spm_slip')]], False, 0, 'certain'),
    ('SPM name amber', [[_entry('spm_slip', name='partial')]], False, 1, 'certain'),
    ('SPM results amber', [[_entry('spm_slip', results='partial')]], False, 2, 'probable'),
    ('SPM name red, IC green', [[_entry('spm_slip', name='not')]], False, 3, 'probable'),
    ("SPM a friend's slip", [[_entry('spm_slip', name='not', ic='not')]], False, 6, 'unverifiable'),
    ('SPM subjects red', [[_entry('spm_slip', subjects='not')]], False, 3, 'probable'),
    ('SPM type + results amber', [[_entry('spm_slip', type='partial', results='partial')]], False, 4, 'unsure'),
    ('SPM subjects red + results amber', [[_entry('spm_slip', subjects='not', results='partial')]], False, 5,
     'unsure'),
    ('SPM results red', [[_entry('spm_slip', results='not')]], False, 6, 'unverifiable'),
    ('SPM typed 5 A, slip 4 A', [[_entry('spm_slip', results='not')]], True, 6, 'ruleNotMet'),
    # Academic: higher results
    ('Diploma CGPA amber', [[_entry('higher', cgpa='partial')]], False, 2, 'probable'),
    ('STPM CGPA + results amber', [[_entry('stpm', cgpa='partial', results='partial')]], False, 2, 'probable'),
    ('STPM CGPA amber, rule still met', [[_entry('stpm', cgpa='partial')]], False, 1, 'certain'),
    ('STPM CGPA + results red', [[_entry('stpm', cgpa='not', results='not')]], False, 6, 'unverifiable'),
    ('Qualification red', [[_entry('stpm', kind='not')]], False, 3, 'probable'),
    ('Higher results missing', [[_entry('higher', missing=True)]], False, 21, 'unverifiable'),
    ('Diploma, no IC printed, name red', [[_entry('higher', ic=('unknown', 'not_read'), name='not')]], False, 6,
     'unverifiable'),
    # Academic: ruling Q3 (Both adds up; Either takes the fewer points)
    ('Both: SPM name amber + STPM CGPA amber', [[_entry('spm_slip', name='partial'),
                                                 _entry('stpm', cgpa='partial')]], False, 2, 'probable'),
    ('Either: SPM name amber or STPM CGPA amber', [[_entry('spm_slip', name='partial')],
                                                   [_entry('stpm', cgpa='partial', name='not')]], False, 1,
     'certain'),
    # Pathway
    ('Offer none', [[_entry('offer')]], False, 0, 'certain'),
    ('Offer IC not printed', [[_entry('offer', ic_no='unknown')]], False, 0, 'certain'),
    ('Offer reporting date not shown', [[_entry('offer', reportingDate='unknown')]], False, 0, 'certain'),
    ('Offer course amber', [[_entry('offer', pathway='partial')]], False, 2, 'probable'),
    ('Offer name red, IC green', [[_entry('offer', name='not')]], False, 3, 'probable'),
    ("Offer name red, no IC (someone else's)",
     [[_entry('offer', name='not', ic_no=('unknown', ''), issuer_prints_no_ic=True)]], False, 6, 'unverifiable'),
    ('Offer type + course amber', [[_entry('offer', type='partial', pathway='partial')]], False, 4, 'unsure'),
    ('Offer name red + course amber', [[_entry('offer', name='not', pathway='partial')]], False, 5, 'unsure'),
    ('Offer name + IC red', [[_entry('offer', name='not', ic_no='not')]], False, 6, 'unverifiable'),
    ('Offer course red (private)', [[_entry('offer', pathway='not')]], True, 6, 'ruleNotMet'),
    ('Offer reporting date outside the intake', [[_entry('offer')]], True, 0, 'ruleNotMet'),
    ('Offer not official (type red): no longer a disqualifier', [[_entry('offer', type='not')]], False, 6,
     'unverifiable'),
    ('No offer letter', [[_entry('offer', missing=True)]], False, 18, 'unverifiable'),
    # Identity (a few; the full 27 rows: test_card_points_identity_table)
    ('IC all green', [[_entry('ic')]], False, 0, 'certain'),
    ('IC name + IC No amber', [[_entry('ic', name='partial', ic_no='partial')]], False, 2, 'probable'),
    ('IC type red', [[_entry('ic', type='not')]], False, 6, 'unverifiable'),
    ('IC missing', [[_entry('ic', missing=True)]], False, 12, 'unverifiable'),
)


class KeyDocumentExampleBandTests(SimpleTestCase):
    """The key document's example tables, through the LIVE chain: rows -> points -> band -> the verdict fact
    (``verdict_ladder._set_card_band``) -> ``fact_bands.fact_band``."""

    def test_the_examples_through_the_verdict_fact(self):
        from apps.scholarship.card_points import card_score
        from apps.scholarship.fact_bands import BANDS, fact_band
        from apps.scholarship.verdict_ladder import STATUS_OF_BAND, _set_card_band
        for label, routes, rule_not_met, points, band in KEY_DOCUMENT_EXAMPLES:
            with self.subTest(label):
                score = card_score(routes, rule_not_met=rule_not_met)
                self.assertEqual((score['points'], score['band']), (points, band))
                fact = {'fact': 'academic', 'status': 'verified', 'evidence': [], 'unresolved': []}
                _set_card_band(fact, score)
                self.assertIn(fact_band(fact), BANDS)
                self.assertEqual(fact_band(fact), band)
                self.assertEqual(fact['status'], STATUS_OF_BAND[band])

    def test_a_card_band_beats_an_old_disqualifier_code_on_the_fact(self):
        """offer_not_official on a fact used to force Rule not met; the card band now decides."""
        from apps.scholarship.card_points import card_score
        from apps.scholarship.fact_bands import fact_band
        from apps.scholarship.verdict_ladder import _set_card_band
        fact = {'fact': 'pathway', 'status': 'gap', 'evidence': [],
                'unresolved': [{'code': 'offer_not_official'}]}
        _set_card_band(fact, card_score([[_entry('offer', type='not')]]))
        self.assertEqual(fact_band(fact), 'unverifiable')

    def test_the_status_of_every_band(self):
        from apps.scholarship.fact_bands import BANDS
        from apps.scholarship.verdict_ladder import STATUS_OF_BAND
        self.assertEqual(set(STATUS_OF_BAND), set(BANDS))
        self.assertEqual(STATUS_OF_BAND, {'certain': 'verified', 'probable': 'review', 'unsure': 'recommend',
                                          'unverifiable': 'gap', 'ruleNotMet': 'gap'})


class AcademicRouteQ3Tests(SimpleTestCase):
    """Ruling Q3 on ``card_chips.academic_routes``: the ONE document the results decision rests on."""
    SLIP, HIGHER = {'doc': 'slip'}, {'doc': 'higher'}

    def _routes(self, mode, groups, tertiary=False, slip=SLIP, higher=HIGHER):
        from apps.scholarship import card_chips
        with mock.patch.object(card_chips, 'results_shape', return_value=(mode, frozenset(groups))), \
                mock.patch.object(card_chips, '_holds_tertiary', return_value=tertiary):
            return card_chips.academic_routes(object(), slip, higher)

    def test_both_adds_the_two_documents(self):
        self.assertEqual(self._routes('all', {'spm', 'post_spm'}), [[self.SLIP, self.HIGHER]])

    def test_either_gives_two_routes_one_document_each(self):
        self.assertEqual(self._routes('any', {'spm', 'post_spm'}), [[self.SLIP], [self.HIGHER]])

    def test_one_group_reads_its_own_document(self):
        self.assertEqual(self._routes('all', {'spm'}, tertiary=True), [[self.SLIP]])
        self.assertEqual(self._routes('any', {'post_spm'}), [[self.HIGHER]])

    def test_own_or_no_rule_reads_the_highest_result(self):
        for mode, groups in (('own', {'spm', 'post_spm'}), (None, set())):
            with self.subTest(mode=mode):
                self.assertEqual(self._routes(mode, groups, tertiary=True), [[self.HIGHER]])
                self.assertEqual(self._routes(mode, groups, tertiary=False), [[self.SLIP]])

    def test_one_document_asked_for_is_the_route_whatever_the_rule(self):
        self.assertEqual(self._routes('all', {'spm', 'post_spm'}, higher=None), [[self.SLIP]])
        self.assertEqual(self._routes('any', {'spm'}, slip=None), [[self.HIGHER]])
        self.assertEqual(self._routes('all', {'spm'}, slip=None, higher=None), [])

    def test_never_a_sum_of_an_either_pair(self):
        from apps.scholarship.card_points import card_score
        slip, higher = _entry('spm_slip', name='partial'), _entry('stpm', name='not')
        with mock.patch('apps.scholarship.card_chips.results_shape',
                        return_value=('any', frozenset({'spm', 'post_spm'}))):
            from apps.scholarship import card_chips
            routes = card_chips.academic_routes(object(), slip, higher)
        self.assertEqual(card_score(routes)['points'], 1)        # the slip's 1, not 1 + 3
