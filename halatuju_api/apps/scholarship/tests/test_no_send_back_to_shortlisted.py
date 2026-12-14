"""A submitted student is never moved back to ``shortlisted``.

Owner, 13 Dec 2026: "Students moving back to shortlisted? There is no such thing. A student who clears Check 1
with four green cards reaches Awaiting Review, and now the cards may change colour based on Check 2 matrix.
Student remains in the same Awaiting Review stage and is guided by Guna to settle the issues and improve the
card colours."

Until then a student's own edit that left her form incomplete cleared her submission. That code is gone. Here:
the source holds no such move, and the three doors a student can save through keep her status, her submit date
and the requirements she submitted under. Synthetic data only.
"""
import ast
import pathlib
import re
from collections import Counter
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from apps.scholarship import services
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client
from apps.scholarship.tests.source_walk import SKIP_PARTS, walk_sources
from apps.scholarship.tests.test_layer0_snapshot import _SnapshotCase

APPS = pathlib.Path(__file__).resolve().parents[2]
#: The removed functions. ``completeness.py`` is digest-locked and still names one in old comments, so the
#: scan looks for a definition, an import or a call, never for a word in a comment.
REMOVED = r'(?:revert_if_profile_incomplete|is_complete_submission)'
USES_REMOVED = re.compile(rf'(?:def\s+|\.){REMOVED}\b|\b{REMOVED}\s*\(|^\s*{REMOVED}\s*,|import\b[^#\n]*\b{REMOVED}\b'
                          r'|def\s+thaw\b|\brequirements\.thaw\b')
#: A write of the status: an attribute set, a queryset update's keyword, or a setattr.
WRITES_SHORTLISTED = re.compile(r'''\.status\s*=\s*['"]shortlisted|\bstatus\s*=\s*['"]shortlisted'''
                                r'''|['"]status['"]\s*[,:]\s*['"]shortlisted''')
CLEARS_THE_SUBMISSION = re.compile(r'\b(?:profile_completed_at|requirements_snapshot)\s*=\s*None\b')


def _code(path):
    """``(line number, text)`` of each line, the comment after a ``#`` cut off."""
    return [(n, line.split('#')[0]) for n, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1)]


def _hits(paths, *patterns):
    return [f'{p.relative_to(APPS).as_posix()}:{n}' for p in paths for n, line in _code(p)
            if any(rx.search(line) for rx in patterns)]


class TheSourceHoldsNoSuchMove(SimpleTestCase):
    def test_the_removed_functions_are_gone(self):
        paths = [p for p in APPS.rglob('*.py') if not {'tests', 'migrations'} & set(p.parts)]
        self.assertGreater(len(paths), 300)                      # the scan sees the code
        self.assertEqual(_hits(paths, USES_REMOVED), [])

    def test_no_student_door_writes_shortlisted_or_clears_the_submission(self):
        doors = [*sorted((APPS / 'scholarship' / 'views').glob('*.py')), APPS / 'courses' / 'views' / 'profile.py',
                 *(APPS / 'scholarship' / 'services' / f for f in ('details.py', 'offer_sync.py', 'profile_sync.py'))]
        self.assertGreater(len(doors), 10)
        self.assertEqual(_hits(doors, WRITES_SHORTLISTED, CLEARS_THE_SUBMISSION), [])

    def test_the_patterns_catch_the_old_code(self):
        for line in ("application.status = 'shortlisted'", "qs.update(status='shortlisted')",
                     "{'status': 'shortlisted'}", "setattr(app, 'status', 'shortlisted')"):
            self.assertTrue(WRITES_SHORTLISTED.search(line), line)
        for line in ('    revert_if_profile_incomplete,', 'from ..services import revert_if_profile_incomplete',
                     'def is_complete_submission(app):', 'requirements.thaw(application)'):
            self.assertTrue(USES_REMOVED.search(line), line)
        self.assertTrue(CLEARS_THE_SUBMISSION.search('application.profile_completed_at = None'))


# ── TD-1030: every module, every way to write it ────────────────────────────────────────────────────────
#: What she submitted. The scan reports every place that names one of these other than to read it.
SUBMISSION_FIELDS = re.compile(r'\b(?:profile_completed_at|requirements_snapshot)\b')
#: Calls whose keywords are a question to the database, not a write.
LOOKUPS = {'filter', 'exclude', 'get', 'Q', 'When'}
#: The names the code gives an application, for a status set from a value the source does not spell out.
APPLICATION_NAMES = {'app', 'application', 'fresh', 'locked'}
#: Every place allowed to name them, and how often. A new line here needs a reason: it must never clear a
#: submission or move a submitted student back.
KNOWN_WRITES = Counter({
    # The submit itself: the status, the date and the frozen requirements, in one save.
    ('scholarship/services/confirmation.py', 'sets profile_completed_at'): 1,
    ('scholarship/services/confirmation.py', "text 'profile_completed_at'"): 1,
    ('scholarship/services/confirmation.py', "text 'requirements_snapshot'"): 1,
    ('scholarship/requirements.py', 'sets requirements_snapshot'): 1,                    # freeze
    ('scholarship/requirements.py', "text 'requirements_snapshot'"): 1,
    # The one-off that amends a frozen snapshot; it keeps the rest of it.
    ('scholarship/management/commands/split_combined_results.py', 'sets requirements_snapshot'): 1,
    ('scholarship/management/commands/split_combined_results.py', "text 'requirements_snapshot'"): 1,
    # Lists of names that are only read: served fields, the verdict's inputs, the replay tool's words.
    ('scholarship/serializers/application_read.py', "text 'profile_completed_at'"): 1,
    ('scholarship/serializers_admin/application_detail.py', "text 'profile_completed_at'"): 1,
    ('scholarship/serializers_admin/application_list.py', "text 'profile_completed_at'"): 1,
    ('scholarship/verdict_context.py', "text 'profile_completed_at'"): 1,
    ('scholarship/verdict_context.py', "text 'requirements_snapshot'"): 1,
    ('scholarship/eval/replay/vocab_engine.py', "text 'profile_completed_at'"): 1,
    ('scholarship/eval/replay/vocab_engine.py', "text 'requirements_snapshot'"): 1,
    ('scholarship/eval/replay/lens_human_rows.py', 'sets profile_completed_at'): 1,      # a stand-in, not a row
    # The replay tool's own report, a dictionary: "refused: ..." is a line of text, not an application.
    ('scholarship/eval/replay/lens_human.py', "status from f'refused: {code}'"): 1,
    ('scholarship/eval/replay/lens_human.py', "status from f'refused: {EXAM_MISSING} ({len(pool)}{of})'"): 1,
    # A status the source does not spell out.
    ('scholarship/services/intake.py', 'status from application.verdict'): 1,            # reveal, before any submit
    ('scholarship/services/decline.py', 'status from restore_to'): 1,       # back to where the decline found her
    ('scholarship/reopen.py', 'status from target'): 1,                     # _REOPEN_MOVES: interviewing or later
})


def _outcomes(value):
    """The values an expression can give: both sides of an ``if`` or an ``or``, else itself."""
    if isinstance(value, ast.IfExp):
        return _outcomes(value.body) + _outcomes(value.orelse)
    if isinstance(value, ast.BoolOp):
        return [o for v in value.values for o in _outcomes(v)]
    return [value]


def _named_writes(tree):
    """``(name, value, on an application)`` of each write: a set or deleted attribute or key (one of several
    at once too), ``setattr``, a keyword of any call that is not a lookup, and a dictionary's key."""
    def targets(target, value):
        if isinstance(target, (ast.Tuple, ast.List)):
            pairs = value.elts if isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(target.elts) \
                else [value] * len(target.elts)
            for t, v in zip(target.elts, pairs):
                yield from targets(t, v)
        elif isinstance(target, ast.Attribute):
            owner = target.value.attr if isinstance(target.value, ast.Attribute) else getattr(target.value, 'id', '')
            yield target.attr, value, owner in APPLICATION_NAMES
        elif isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant):
            yield target.slice.value, value, False

    for n in ast.walk(tree):
        if isinstance(n, (ast.Assign, ast.Delete)):
            for t in n.targets:
                yield from targets(t, getattr(n, 'value', None))
        elif isinstance(n, (ast.AnnAssign, ast.AugAssign)) and n.value is not None:
            yield from targets(n.target, n.value)
        elif isinstance(n, ast.Dict):
            yield from ((k.value, v, False) for k, v in zip(n.keys, n.values) if isinstance(k, ast.Constant))
        elif isinstance(n, ast.Call):
            called = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, 'id', '')
            if called in ('setattr', '__setattr__') and len(n.args) >= 2 and isinstance(n.args[-2], ast.Constant):
                yield n.args[-2].value, n.args[-1], True
            # A new row is not a move: ``create(status=...)`` and ``Model(status=...)`` may start anywhere.
            makes_a_row = called == 'create' or called[:1].isupper()
            for k in n.keywords:
                if k.arg and called not in LOOKUPS and not (k.arg == 'status' and makes_a_row):
                    yield k.arg, k.value, called == 'update'


def _moves(source):
    """Each place in ``source`` that could undo a submission, as a short text (see ``KNOWN_WRITES``)."""
    tree, out, quiet = ast.parse(source), [], set()
    for name, value, on_application in _named_writes(tree):
        if isinstance(name, str) and SUBMISSION_FIELDS.fullmatch(name):
            out.append(f'sets {name}')
        for o in _outcomes(value) if name == 'status' and value is not None else ():
            if isinstance(o, ast.Constant):
                out += ["status to 'shortlisted'"] if o.value == 'shortlisted' else []
            elif on_application:
                out.append(f'status from {ast.unparse(o)}')
    # A name in quotes reaches a field with no keyword to see (a loop of ``setattr``, ``update(**{...})``, SQL).
    for n in ast.walk(tree):
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            quiet.add(id(n.value))                                                     # a docstring
        elif isinstance(n, ast.Call) and getattr(n.func, 'id', '') in ('getattr', 'hasattr'):
            quiet.update(id(a) for a in n.args)                                        # a read
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in quiet:
            out += [f'text {m!r}' for m in SUBMISSION_FIELDS.findall(n.value)]
            out += ["status to 'shortlisted'"] if WRITES_SHORTLISTED.search(n.value) else []
    return out


class NoModuleMovesHerBack(SimpleTestCase):
    """TD-1030: not only the student's doors, and not only the spellings the old code used. Migrations are
    not read (each is run once, on the owner's yes)."""
    maxDiff = None

    def test_every_write_in_the_api_is_a_known_one(self):
        paths = walk_sources(APPS, '*.py', 850, 'any module could clear a submission or set shortlisted',
                             skip_parts=(*SKIP_PARTS, 'tests'))
        found = Counter((p.relative_to(APPS).as_posix(), move) for p in paths
                        for move in _moves(p.read_text(encoding='utf-8')))
        self.assertEqual(sorted((found - KNOWN_WRITES).elements()), [], 'a new write: can it undo a submission?')
        self.assertEqual(sorted((KNOWN_WRITES - found).elements()), [], 'gone, or the scan no longer sees it')

    def test_the_scan_sees_each_way_to_write_it(self):
        for line in ('qs.update(profile_completed_at=None)', 'app.profile_completed_at = None',
                     'app.status, app.profile_completed_at = old, None', 'del app.requirements_snapshot',
                     "setattr(app, 'requirements_snapshot', {})", "qs.update(**{'profile_completed_at': None})",
                     "for f in ('profile_completed_at',):\n    setattr(app, f, None)",
                     "cursor.execute('UPDATE t SET profile_completed_at = NULL')",
                     "qs.update(status='shortlisted')", "app.status = 'shortlisted'",
                     "app.status = 'shortlisted' if gap else app.status", "app.status, app.x = 'shortlisted', 1",
                     "setattr(app, 'status', 'shortlisted')", "qs.update(**{'status': 'shortlisted'})",
                     'app.status = SENT_BACK', 'self.application.status = before', 'qs.update(status=SENT_BACK)',
                     "cursor.execute(\"UPDATE t SET status = 'shortlisted'\")"):
            with self.subTest(line=line):
                self.assertTrue(_moves(line))

    def test_the_scan_leaves_reads_and_other_moves_alone(self):
        for line in ("qs.filter(status='shortlisted', profile_completed_at=None)", "app.status == 'shortlisted'",
                     "Q(status='shortlisted') | Q(profile_completed_at__isnull=False)",
                     "getattr(app, 'profile_completed_at', None)", "app.status = 'interviewing'",
                     "Application.objects.create(status='shortlisted')", 'donation.status = STATUS_CONFIRMED',
                     "app.status = 'a' if app.status == 'shortlisted' else 'b'"):
            with self.subTest(line=line):
                self.assertEqual(_moves(line), [])


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TheThreeStudentDoorsKeepHerSubmitted(_SnapshotCase):
    def setUp(self):
        super().setUp()
        self._set('justification', 'required')
        self.app.justification = 'Because'
        self.app.save(update_fields=['justification'])
        self._submit()
        self.assertTrue(services.application_completeness(self.app)['complete'])
        self.client_ = authed_client(self.profile)
        self.url = f'/api/v1/scholarship/applications/{self.app.pk}/'

    def assertStillSubmitted(self, response, code=200):
        """Her form is incomplete now, and she has not moved."""
        self.assertEqual(response.status_code, code, response.content[:200])
        row = ScholarshipApplication.objects.get(pk=self.app.pk)
        self.assertFalse(services.application_completeness(row)['complete'])
        self.assertIsNotNone(row.profile_completed_at)
        self.assertTrue(row.requirements_snapshot)
        self.assertEqual((row.status, row.profile_completed_at, row.requirements_snapshot),
                         ('profile_complete', self.app.profile_completed_at, self.app.requirements_snapshot))

    def _clear_a_needed_answer(self):
        self.app.documents.filter(doc_type='str').delete()     # the gap: no clearable answer alone makes one
        return self.client_.patch(self.url, {'justification': '', 'clear_fields': ['justification']}, format='json')

    def _remove(self, doc_type):
        doc = self.app.documents.get(doc_type=doc_type)
        with patch('apps.scholarship.storage.delete_objects', return_value=True):
            return self.client_.delete(f'/api/v1/scholarship/documents/{doc.pk}/')

    def test_the_details_save_that_clears_a_needed_answer(self):
        self.assertStillSubmitted(self._clear_a_needed_answer())

    def test_the_remove_of_the_only_income_document(self):
        self.assertStillSubmitted(self._remove('str'))

    def test_the_remove_of_the_offer_letter(self):
        self._clear_a_needed_answer()
        self.assertStillSubmitted(self._remove('offer_letter'))
        self.assertFalse(self.app.documents.filter(doc_type='offer_letter').exists())

    def test_the_profile_save_that_clears_an_answer(self):
        self._clear_a_needed_answer()
        r = self.client_.put('/api/v1/profile/', {'uncertainty_note': 'A note'}, format='json')
        self.assertStillSubmitted(r)
        r = self.client_.put('/api/v1/profile/', {'uncertainty_note': '', 'clear_fields': ['uncertainty_note']},
                             format='json')
        self.assertStillSubmitted(r)
        self.app.refresh_from_db()
        self.assertEqual(self.app.uncertainty_note, '')          # the copy to the application ran
