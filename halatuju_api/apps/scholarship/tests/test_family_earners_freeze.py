"""Family list P2, owner ruling "freeze at the decision": when a case moves into a decided status,
the earner list worked out from Your story is written ONCE into ``income_working_members`` and
never moves again (``family_earners.freeze_earners_on_save``, called by the model's ``save``).

(a) a guard: no bulk ``.update`` / ``bulk_update`` in the app code can move an application into a
    decided status behind the freeze's back;
(b) for each decided status, the income figures, the verdict's income fact and the hashed declared
    values are the same just before and just after the move;
(c) a case decided before this change keeps its stored ticks.
Invented names only."""
import ast
import inspect
import pathlib

from django.test import SimpleTestCase, TestCase

from apps.scholarship.family import DECIDED_STATUSES
from apps.scholarship.income_engine import effective_working_members, working_members
from apps.scholarship.income_engine.household import household_income_reconciliation
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import create_document, make_application
from apps.scholarship.verdict_context import (
    _live_document_rows, declared_values, evidence_fingerprint, intake_values, profile_values,
    stage_facts)
from apps.scholarship.verdict_engine import build_verdict

APPS_DIR = pathlib.Path(__file__).resolve().parents[2]

#: Every bulk write in the app code that names ``status`` (or passes ``**fields``), keyed by
#: (file under apps/, the name the call chain starts from), with why it cannot decide a case.
KNOWN_BULK_WRITES = {
    ('courses/management/commands/fix_held_tvet_flags.py', 'CourseRequirement'): 'course rows',
    ('scholarship/announcements.py', 'Announcement'): 'announcement rows',
    ('scholarship/assign_draft.py', 'SponsorProfile'): 'sponsor rows',
    ('scholarship/check2_confirms.py', 'ResolutionItem'): 'resolution tickets',
    ('scholarship/development_emails.py', 'DevelopmentModule'): 'module rows',
    ('scholarship/eval/offer_fresh_gemini.py', 'rec'): 'a plain dict',
    ('scholarship/eval/replay/lens_human.py', 'out'): 'a plain dict',
    ('scholarship/eval/replay/parent.py', 'line'): 'a plain dict',
    ('scholarship/management/commands/backfill_stpm_cgpa.py', 'StudentProfile'): 'profile rows',
    ('scholarship/partner_notify.py', 'type'): 'stamps one *_at field only',
    ('scholarship/referrals.py', 'stale'): 'referral rows',
    ('scholarship/resolution.py', 'application'): 'resolution tickets of the case',
    ('scholarship/services/assignment.py', 'ScholarshipApplication'):
        'the assign: moves a case to profile_complete at most (checked below)',
    ('scholarship/spend_category.py', 'BursarySpendTxn'): 'spending rows, no status',
    ('scholarship/staff_lifecycle.py', 'PartnerAdmin'): 'staff rows',
    ('scholarship/staff_tables_admin.py', 'rows'): 'staff rows',
    ('scholarship/survey_emails.py', 'Survey'): 'survey rows',
}


def _write_root(node):
    while isinstance(node, (ast.Attribute, ast.Call, ast.Subscript)):
        node = node.func if isinstance(node, ast.Call) else node.value
    return getattr(node, 'id', '?')


def _bulk_status_writes():
    """(file, root, line) for every ``.update(status=...)`` / ``.update(**x)`` and every
    ``bulk_update`` in the app code (tests and migrations left out). A call that spans several
    lines is one node, so it is found the same way."""
    found = []
    for path in sorted(APPS_DIR.rglob('*.py')):
        rel = path.relative_to(APPS_DIR).as_posix()
        if '/tests/' in rel or '/migrations/' in rel:
            continue
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            names = [k.arg for k in node.keywords]
            if ((node.func.attr == 'update' and ('status' in names or None in names))
                    or node.func.attr == 'bulk_update'):
                found.append((rel, _write_root(node.func.value), node.lineno))
    return found


class TestNoBulkPathAroundTheFreeze(SimpleTestCase):
    def test_every_bulk_status_write_is_known(self):
        unknown = [f'{rel}:{line} ({root})' for rel, root, line in _bulk_status_writes()
                   if (rel, root) not in KNOWN_BULK_WRITES]
        self.assertEqual(unknown, [], 'A new bulk write can set a status. If it can move an '
                         'application into a decided status, route it through save() so the '
                         'earner list is frozen (family_earners.freeze_earners_on_save); else add '
                         'it to KNOWN_BULK_WRITES with the reason.')

    def test_the_list_has_no_stale_entries(self):
        live = {(rel, root) for rel, root, _line in _bulk_status_writes()}
        self.assertEqual(sorted(set(KNOWN_BULK_WRITES) - live), [])

    def test_the_assign_never_writes_a_decided_status(self):
        from apps.scholarship.services import assignment
        tree = ast.parse(inspect.getsource(assignment._assign_once).lstrip())
        written = {node.value.value for node in ast.walk(tree)
                   if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                   and any(isinstance(t, ast.Attribute) and t.attr == 'status' for t in node.targets)}
        self.assertTrue(written)
        self.assertEqual(written & DECIDED_STATUSES, set())


def _salary_case(stage='awaiting_qc', **kw):
    fields = dict(income_route='salary', income_working_members=['mother'],
                  father_name='Sample Name A', father_occupation='factory',
                  mother_name='Sample Name B', mother_occupation='clerk')
    fields.update(kw)
    if stage == 'awaiting_qc':
        fields['outcome'] = 'recommend'
    return make_application(stage, **fields)


def _income_picture(app, stage):
    """What must not move at the decision. The stage is held fixed for the fingerprint, because the
    decided-status fact moves it on purpose (``verdict_context.stage_facts``)."""
    income_fact = [f for f in build_verdict(app) if f.get('fact') == 'income']
    rows = _live_document_rows(app)
    return {
        'working': working_members(app),
        'effective': effective_working_members(app),
        'household': household_income_reconciliation(app),
        'income_fact': income_fact,
        'declared': declared_values(app),
        'fingerprint': evidence_fingerprint(rows, declared_values(app), profile_values(app),
                                            intake_values(app), stage),
    }


class TestFreezeAtTheDecision(TestCase):
    def test_each_decided_status_keeps_the_income_picture(self):
        for status in sorted(DECIDED_STATUSES):
            with self.subTest(status=status):
                app = _salary_case()
                create_document(app, 'salary_slip', storage_path='p/1', household_member='father')
                create_document(app, 'salary_slip', storage_path='p/2', household_member='mother')
                stage = stage_facts(app)
                before = _income_picture(app, stage)
                app.status = status
                app.save(update_fields=['status'])
                after_row = ScholarshipApplication.objects.get(pk=app.pk)
                self.assertEqual(after_row.income_working_members, ['father', 'mother'])
                self.assertEqual(_income_picture(after_row, stage), before)

    def test_the_freeze_survives_update_fields(self):
        app = _salary_case()
        app.status = 'recommended'
        app.save(update_fields=['status'])
        app.refresh_from_db()
        self.assertEqual(app.income_working_members, ['father', 'mother'])

    def test_the_freeze_on_a_plain_save(self):
        app = _salary_case(mother_occupation='homemaker')
        app.status = 'rejected'
        app.save()
        app.refresh_from_db()
        self.assertEqual(app.income_working_members, ['father'])

    def test_the_same_set_is_kept_as_stored(self):
        app = _salary_case(income_working_members=['mother', 'father'])
        app.status = 'recommended'
        app.save(update_fields=['status'])
        app.refresh_from_db()
        self.assertEqual(app.income_working_members, ['mother', 'father'])

    def test_it_is_written_once_and_never_moves_again(self):
        app = _salary_case()
        app.status = 'recommended'
        app.save(update_fields=['status'])
        app.refresh_from_db()
        app.mother_occupation = 'unemployed'
        app.status = 'awarded'
        app.save(update_fields=['status', 'mother_occupation'])
        app.refresh_from_db()
        self.assertEqual(app.income_working_members, ['father', 'mother'])
        self.assertEqual(working_members(app), ['father', 'mother'])

    def test_a_save_that_does_not_write_the_status_does_not_freeze(self):
        app = _salary_case()
        app.status = 'recommended'
        app.save(update_fields=['mother_occupation'])
        app.refresh_from_db()
        self.assertEqual(app.income_working_members, ['mother'])

    def test_the_str_route_is_never_frozen(self):
        app = _salary_case(income_route='str', income_earner='father')
        app.status = 'recommended'
        app.save(update_fields=['status'])
        app.refresh_from_db()
        self.assertEqual(app.income_working_members, ['mother'])

    def test_an_undecided_move_does_not_freeze(self):
        app = _salary_case(stage='profile_complete')
        app.status = 'interviewing'
        app.save(update_fields=['status'])
        app.refresh_from_db()
        self.assertEqual(app.income_working_members, ['mother'])


class TestOldDecidedRows(TestCase):
    def test_an_old_decided_row_keeps_its_ticks(self):
        for status in ('recommended', 'awarded', 'closed', 'rejected', 'expired'):
            with self.subTest(status=status):
                app = _salary_case(stage=status)
                self.assertEqual(working_members(app), ['mother'])
                app.status = 'closed' if status != 'closed' else 'expired'
                app.save()
                app.refresh_from_db()
                self.assertEqual(app.income_working_members, ['mother'])
                self.assertEqual(working_members(app), ['mother'])
