"""Request #90 Phase 2 is SHADOW ONLY: the key document v1.1 card modules change nothing a student, an
officer or the gate sees. Key document: halatuju_api/docs/card-points-system.html, key document v1.1
(request #90).

Two proofs, synthetic data only:

1. Run-time. Synthetic applications (Identity, Academic and Pathway documents; green, amber and red reads;
   open and submitted) are put through every live door: ``build_verdict``, ``fact_bands``,
   ``consent_blockers``, the four ``services.blockers`` gates and the officer cockpit payload
   (``AdminApplicationDetailSerializer``, which carries the detail blocks). Then the five shadow modules
   are POISONED (``sys.modules[name] = None`` and the attribute dropped from the parent package, so any
   import of them raises) and the same doors are called again on freshly loaded rows. The outputs must be
   equal. A test first proves the poison bites: importing each poisoned module raises.
2. Static. No module under ``halatuju_api/`` (tests and the shadow modules themselves aside) imports a
   shadow module, names one in a string (an ``import_module`` / ``call_command`` by name) or reaches one as
   a package attribute (``scholarship.card_points``), so a live module cannot hold a reference taken before
   the poison (review r1 nit 7 widened the scan from ``apps/`` and added the attribute check). Review r2
   nit n1 added: a string under a shadow module's dotted name (``mock.patch`` / ``import_string``), a
   relative ``import_module('.card_points', 'apps.scholarship')``, and any use of the live chip modules'
   ``v11_*`` functions (only the shadow modules may call them).
"""
import ast
import importlib
import importlib.util
import json
import sys
from pathlib import Path
from unittest import mock

from django.db import transaction
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.tests.factories import make_application, make_cohort, make_student

SHADOW = ('apps.scholarship.card_points', 'apps.scholarship.card_blocks', 'apps.scholarship.card_chips',
          'apps.scholarship.academic_document_rule',
          'apps.scholarship.management.commands.band_shift_report')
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


def _is_shadow_name(name):
    """A shadow module's dotted name, or a dotted name under one (``apps.scholarship.card_chips.x``)."""
    return any(name == s or name.startswith(s + '.') for s in SHADOW)


def _shadow_string(value, leaves):
    """A string that names a shadow module: exact, a dotted name under one (as ``mock.patch`` /
    ``import_string`` take it), a bare leaf (``call_command``), or a relative leaf (``'.card_points'``)."""
    if _is_shadow_name(value) or value in leaves:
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
    """Every live door, on a freshly loaded row (no cached state carried over)."""
    from apps.scholarship.fact_bands import fact_bands
    from apps.scholarship.serializers_admin import AdminApplicationDetailSerializer
    from apps.scholarship.services import blockers, consent_blockers
    from apps.scholarship.verdict_engine import build_verdict

    def fresh():
        return ScholarshipApplication.objects.select_related('profile', 'cohort').get(pk=app_id)

    verdict = build_verdict(fresh())
    return _plain({
        'verdict': verdict,
        'fact_bands': fact_bands(verdict),
        'consent_blockers': list(consent_blockers(fresh())),
        'ic_identity_blockers': blockers.ic_identity_blockers(fresh()),
        'income_doc_blockers': blockers.income_doc_blockers(fresh()),
        'document_red_blockers': blockers.document_red_blockers(fresh()),
        'document_red_blockers_per_doc': blockers.document_red_blockers(fresh(), per_doc=True),
        'document_unreadable_blockers': blockers.document_unreadable_blockers(fresh()),
        'document_unreadable_blockers_per_doc': blockers.document_unreadable_blockers(fresh(), per_doc=True),
        'cockpit': AdminApplicationDetailSerializer(fresh(), context={}).data,
    })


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


class ShadowChangesNothingLiveTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cohort = make_cohort(criteria=GRADE_TREE)
        cls.ids = []

        def app(stage, **student):
            s = make_student(nric=student.pop('nric', '030303-14-0211'), **student)
            a = make_application(stage, cohort=cohort, student=s)
            cls.ids.append(a.id)
            return a, s

        # 1. Open, SPM: IC green, slip red (no credits: the shadow Academic card is Rule not met).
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

    def test_the_poison_bites(self):
        for name in SHADOW:
            importlib.import_module(name)                       # importable before
        with _Poisoned():
            for name in SHADOW:
                with self.subTest(module=name), self.assertRaises(ImportError):
                    importlib.import_module(name)
            with self.assertRaises(ImportError):
                from apps.scholarship import card_chips  # noqa: F401
            with self.assertRaises(ImportError):
                from apps.scholarship.card_points import card_score  # noqa: F401
            with self.assertRaises(ImportError):
                from apps.scholarship.management.commands import band_shift_report  # noqa: F401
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

    def test_every_live_door_is_the_same_with_the_shadow_modules_gone(self):
        self.clock = timezone.now()
        before = self._all_outputs()
        with _Poisoned():
            after = self._all_outputs()
        for i in self.ids:
            for door in before[i]:
                with self.subTest(application=i, door=door):
                    self.assertEqual(after[i][door], before[i][door],
                                     _differing_paths(before[i][door], after[i][door]))
        self.assertTrue(all(before[i]['cockpit'] for i in self.ids))   # a real payload, not an empty one


class NoLiveModuleImportsTheShadowTests(TestCase):
    """Static: a live module never imports a shadow module (and never names one in a string)."""

    SHADOW_FILES = {APPS_DIR / (name.split('.', 1)[1].replace('.', '/') + '.py') for name in SHADOW}

    @staticmethod
    def _package_of(path):
        rel = path.relative_to(APPS_DIR.parent).with_suffix('')
        parts = list(rel.parts)
        return '.'.join(parts[:-1] if parts[-1] != '__init__' else parts[:-1])

    def _hits(self, path):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        pkg = self._package_of(path)
        leaves = {n.rpartition('.')[2] for n in SHADOW}
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found += [a.name for a in node.names if any(a.name == s or a.name.startswith(s + '.')
                                                             for s in SHADOW)]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ''
                if node.level:
                    root = pkg.split('.')
                    root = root[:len(root) - (node.level - 1)]
                    base = '.'.join(root + ([node.module] if node.module else []))
                for a in node.names:
                    full = f'{base}.{a.name}'
                    if base in SHADOW or full in SHADOW:
                        found.append(full if full in SHADOW else base)
                    elif a.name in V11_NAMES:
                        found.append(f'import {full}')
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if _shadow_string(node.value, leaves) or node.value in V11_NAMES:
                    found.append(f'string {node.value!r}')
            elif isinstance(node, ast.Call) and _dotted(node.func).rpartition('.')[2] == 'import_module':
                # Review r2 nit n1: import_module('.card_points', 'apps.scholarship'), resolved.
                name = _relative_import_module(node)
                if name and _is_shadow_name(name):
                    found.append(f'import_module {name}')
            elif isinstance(node, ast.Name) and node.id in V11_NAMES:
                found.append(f'name {node.id}')
            elif isinstance(node, ast.Attribute) and node.attr in V11_NAMES:
                found.append(f'attribute {_dotted(node.value)}.{node.attr}')
            elif isinstance(node, ast.Attribute) and node.attr in leaves:
                # Review r1 nit 7: ``scholarship.card_points`` (a module reached as an attribute of its
                # package, never imported by name). Only ``self.`` / ``cls.`` attributes are let through.
                base = _dotted(node.value)
                if base not in ('self', 'cls'):
                    found.append(f'attribute {base}.{node.attr}')
        return found

    def test_the_scan_sees_a_shadow_import(self):
        hits = self._hits(APPS_DIR / 'scholarship' / 'management' / 'commands' / 'band_shift_report.py')
        self.assertIn('apps.scholarship.card_blocks', hits)
        self.assertIn('apps.scholarship.card_chips', hits)
        hits = self._hits(APPS_DIR / 'scholarship' / 'card_chips.py')
        self.assertIn('apps.scholarship.card_points', hits)

    def test_the_scan_sees_attribute_access(self):
        src = ('from apps import scholarship\n'
               'import apps.scholarship\n'
               'x = scholarship.card_points.card_score\n'
               'y = apps.scholarship.academic_document_rule\n'
               'z = self.card_chips\n')
        with mock.patch.object(Path, 'read_text', return_value=src):
            hits = self._hits(API_DIR / 'apps' / 'scholarship' / 'views' / 'fake.py')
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
            hits = self._hits(API_DIR / 'apps' / 'scholarship' / 'views' / 'fake.py')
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
            hits = self._hits(API_DIR / 'apps' / 'scholarship' / 'views' / 'fake.py')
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
        offenders = {}
        for path in self._live_files():
            hits = self._hits(path)
            if hits:
                offenders[str(path.relative_to(API_DIR))] = hits
        self.assertEqual(offenders, {}, 'a live module reaches a shadow module (request #90 is shadow only)')
