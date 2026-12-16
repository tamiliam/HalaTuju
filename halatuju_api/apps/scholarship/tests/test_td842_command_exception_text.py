"""TD-842: no management command writes exception TEXT to the job log or the console.

Walks every `management/commands/*.py` under `apps` with `ast`. A hit is a write call
(`self.stdout.write`, `self.stderr.write`, `print`, or a call to a logging method on ANY receiver:
debug, info, warning, warn, error, exception, critical, log) whose message or arguments use a name
bound by `except ... as <name>`. An attribute read on that name is safe ONLY for `code`, `__name__`
and `__class__`, so `type(e).__name__`, `e.__class__.__name__` and `e.code` are allowed. Every other
attribute read (`e.args`, `e.message`, `e.stderr`, `e.response.text`, `e.reason`, `e.output`) is a hit.

NOT covered (see TD-842 and TD-1209): text stored in a list or variable and printed later, and
`logger.exception(...)` with no exception variable, which logs a traceback holding the text (that is
the TD-1097 `exc_info` ratchet's part).

The allow-list below is exact: {file: number of hits}. A listed file with MORE or FEWER hits fails,
so for the forms covered the list can only shrink. Any other file with a hit fails. Fake data only."""
import ast
from pathlib import Path

from django.test import SimpleTestCase

APPS_ROOT = Path(__file__).resolve().parents[2]
API_ROOT = APPS_ROOT.parent

# TD-842 OPEN PART: split_combined_results.py (lines 457 and 458) sits near document code and was
# left out of batch 28. record_platform_cost.py:158 prints a rate-lookup error (money code, left
# alone; its own register entry). reread_academic_ocr.py has no hit: it already prints the class.
# Remove a line (never raise a count) when its file is fixed.
ALLOWED = {
    'apps/scholarship/management/commands/split_combined_results.py': 2,
    'apps/scholarship/management/commands/record_platform_cost.py': 1,
}

SAFE_ATTRS = {'code', '__name__', '__class__'}
LOG_METHODS = {'debug', 'info', 'warning', 'warn', 'error', 'exception', 'critical', 'log'}


# Known gap (see the TD-842 note): text KEPT in a list and printed later is not seen, e.g.
# `errors.append(..., str(e))`. Only a direct write call is walked.
def _is_write_call(call):
    f = call.func
    if isinstance(f, ast.Name):
        return f.id == 'print'
    if not isinstance(f, ast.Attribute):
        return False
    if f.attr == 'write' and isinstance(f.value, ast.Attribute) and f.value.attr in {'stdout', 'stderr'}:
        return True
    return f.attr in LOG_METHODS      # logger.x, an aliased logger, logging.getLogger('x').x


def _uses_exception_text(call, exc_names):
    exprs = list(call.args) + [k.value for k in call.keywords if k.arg not in {'exc_info', 'file'}]
    for expr in exprs:
        skip = set()
        for n in ast.walk(expr):
            if isinstance(n, ast.Attribute) and n.attr in SAFE_ATTRS:
                skip.add(id(n.value))      # e.code, e.__class__ (so e.__class__.__name__)
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'type':
                skip.update(id(a) for a in n.args)     # type(e) is the class
        for n in ast.walk(expr):
            if isinstance(n, ast.Name) and n.id in exc_names and id(n) not in skip:
                return True
    return False


def scan_source(source, label='<src>'):
    tree = ast.parse(source)
    hits = []
    for h in ast.walk(tree):
        if not (isinstance(h, ast.ExceptHandler) and h.name):
            continue
        for stmt in h.body:
            for n in ast.walk(stmt):
                if isinstance(n, ast.Call) and _is_write_call(n) and _uses_exception_text(n, {h.name}):
                    hits.append(f'{label}:{n.lineno}')
    return sorted(set(hits))


def scan_tree():
    found = {}
    for p in sorted(APPS_ROOT.glob('*/management/commands/*.py')):
        label = p.relative_to(API_ROOT).as_posix()
        hits = scan_source(p.read_text(encoding='utf-8'), label)
        if hits:
            found[label] = hits
    return found


class CommandExceptionTextTest(SimpleTestCase):
    def test_walker_sees_the_commands(self):
        self.assertGreater(len(list(APPS_ROOT.glob('*/management/commands/*.py'))), 40)

    def test_no_command_writes_exception_text_beyond_the_allow_list(self):
        found = scan_tree()
        problems = []
        for label, hits in found.items():
            if label not in ALLOWED:
                problems.append(f'{label} writes exception text at {hits}')
            elif len(hits) != ALLOWED[label]:
                problems.append(f'{label} has {len(hits)} hits, allow-list says {ALLOWED[label]}: {hits}')
        for label, count in ALLOWED.items():
            if label not in found:
                problems.append(f'{label} is allow-listed for {count} but has none: remove it from ALLOWED')
        self.assertEqual(problems, [])

    def test_the_walker_catches_each_write_form(self):
        head = 'import logging\nlogger = logging.getLogger(__name__)\n'
        forms = [
            "self.stdout.write(f'bad {e}')",
            "self.stderr.write(self.style.ERROR(f'bad: {e}'))",
            "print('bad', e)",
            "print(str(e))",
            "logger.warning('bad %s', e)",
            "logger.error('bad ' + repr(e))",
            "print(e.args)",
            "print(e.message)",
            "print(e.stderr)",
            "print(e.response.text)",
            "self.stdout.write(f'{e.output}')",
            "print(e.reason)",
            "logging.getLogger('x').error('%s', e)",
            "log2.error('bad %s', e)",
        ]
        for form in forms:
            src = head + f"def f(self):\n    try:\n        pass\n    except Exception as e:\n        {form}\n"
            self.assertEqual(len(scan_source(src)), 1, form)

    def test_class_only_forms_pass(self):
        head = 'import logging\nlogger = logging.getLogger(__name__)\n'
        forms = [
            "self.stdout.write(f'bad {type(e).__name__}')",
            "print(e.__class__.__name__)",
            "logger.warning('bad %s', type(e).__name__)",
            "print(e.code)",
            "print(e.__class__.__name__)",
            "print(type(e).__name__)",
            "logging.getLogger('x').error('%s', type(e).__name__)",
            "self.stdout.write('bad')",
        ]
        for form in forms:
            src = head + f"def f(self):\n    try:\n        pass\n    except Exception as e:\n        {form}\n"
            self.assertEqual(scan_source(src), [], form)

    def test_a_name_not_bound_by_except_is_not_a_hit(self):
        src = "def f(self, e):\n    print(e)\n"
        self.assertEqual(scan_source(src), [])
