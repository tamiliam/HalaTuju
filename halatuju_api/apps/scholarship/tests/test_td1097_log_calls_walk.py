"""TD-1097: one walk over every logger call in the API source.

HARD rule (must stay 0): no logger call passes a student's email, name, phone or IC (nric) value, by
attribute or by variable name.
  * Lead ruling 15 Dec 2026: staff email may appear in any log line; student data stays 0.
    Staff data is recognised only by: a field hanging DIRECTLY off a Name `admin`, `caller` or
    `staff` (admin.application.profile.email is not excused); and the left side of a comparison
    (it logs only True/False, never the value). A bare variable is never excused by its event name.
RATCHET (may only go down): calls with exc_info=True / logger.exception (the TD-892 trade-off, an
owner call) and calls that pass an exception object as an argument.
Nothing is allow-listed for TD-873: it is fixed.

Source is read only; tests and migrations are skipped. Self-tests feed the walker made-up source."""
import ast
import os
from pathlib import Path

from django.test import SimpleTestCase

API_ROOT = Path(__file__).resolve().parents[3]
SCAN_DIRS = [API_ROOT / 'apps', API_ROOT / 'halatuju']

LEVELS = {'debug', 'info', 'warning', 'warn', 'error', 'critical', 'exception', 'fatal', 'log'}
LOGGERS = {'logger', 'log', 'logging', '_logger', '_log', 'LOGGER', 'LOG'}

# Attributes that are a person's data whoever holds them; `name` only on a person-named object.
PERSONAL_ATTRS = {'email', 'phone', 'phone_number', 'mobile', 'nric', 'ic_number', 'ic_no',
                  'full_name', 'student_email', 'student_name', 'applicant_name'}
NAME_ATTR = {'name', 'first_name', 'last_name'}
PERSON_OBJECTS = {'student', 'applicant', 'profile', 'candidate', 'parent', 'guardian', 'mother',
                  'father', 'member', 'user', 'owner', 'person', 'child', 'earner', 'holder'}
# Exactly the ruled set (lead ruling 15 Dec 2026): admin, caller, staff. Nothing wider.
STAFF_OBJECTS = {'admin', 'caller', 'staff'}
# No other allowance: a bare variable is never excused by the event name (round 3).
PERSONAL_VARS = {'email', 'phone', 'nric', 'ic_number', 'full_name', 'student_email', 'student_name',
                 'applicant_email', 'applicant_name', 'phone_number', 'student_phone', 'student_nric',
                 'applicant_nric', 'applicant_phone', 'profile_email', 'profile_name', 'profile_nric'}

# Measured 2026-12-15 (after review round 1: apps/ and halatuju/, all receiver forms). Never raise these. When the real count drops, lower them.
EXC_INFO_RATCHET = 124
EXC_ARG_RATCHET = 20


LOGGER_ATTRS = {'logger', 'log', '_logger'}


def _is_logger_call(node):
    """Receiver forms: a logger name, logging.getLogger(...), or any chain ending .logger/.log."""
    f = node.func
    if not (isinstance(f, ast.Attribute) and f.attr in LEVELS):
        return False
    r = f.value
    if isinstance(r, ast.Name):
        return r.id in LOGGERS
    if isinstance(r, ast.Attribute):
        return r.attr in LOGGER_ATTRS
    return (isinstance(r, ast.Call) and isinstance(r.func, ast.Attribute)
            and r.func.attr == 'getLogger')


def _root(node):
    while isinstance(node, (ast.Attribute, ast.Subscript, ast.Call)):
        node = node.value if not isinstance(node, ast.Call) else node.func
    return node.id if isinstance(node, ast.Name) else ''


def _first_text(call):
    """The leading literal text of the message, to recognise the AUDIT convention."""
    if not call.args:
        return ''
    a = call.args[0]
    if isinstance(a, ast.Constant) and isinstance(a.value, str):
        return a.value
    if isinstance(a, ast.JoinedStr) and a.values and isinstance(a.values[0], ast.Constant):
        return str(a.values[0].value)
    return ''


def _personal_hits(call):
    """Yield (lineno, text) for each student personal value passed to this logger call."""
    exprs = list(call.args[1:]) + [k.value for k in call.keywords if k.arg != 'exc_info']
    if call.args:
        exprs.append(call.args[0])
    # The left side of a comparison logs only True/False, never the value itself.
    flags = {id(c.left) for e in exprs for c in ast.walk(e) if isinstance(c, ast.Compare)}
    for expr in exprs:
        for n in ast.walk(expr):
            hit = None
            if isinstance(n, ast.Attribute):
                root = _root(n.value).lower()
                # The object the field hangs off must BE admin/caller/staff, not merely start there.
                staff = isinstance(n.value, ast.Name) and n.value.id in STAFF_OBJECTS
                if n.attr in PERSONAL_ATTRS and not staff:
                    hit = f'{root or "?"}.{n.attr}'
                elif n.attr in NAME_ATTR and root in PERSON_OBJECTS:
                    hit = f'{root}.{n.attr}'
            elif isinstance(n, ast.Name) and n.id in PERSONAL_VARS:
                if id(n) not in flags:
                    hit = n.id
            elif (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'getattr'
                  and len(n.args) >= 2 and isinstance(n.args[1], ast.Constant)
                  and n.args[1].value in PERSONAL_ATTRS):
                root = _root(n.args[0]).lower()
                if not (isinstance(n.args[0], ast.Name) and n.args[0].id in STAFF_OBJECTS):
                    hit = f'getattr({root}, {n.args[1].value})'
            if hit:
                yield n.lineno, hit


def _exc_names(tree):
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ExceptHandler) and n.name:
            names.add(n.name)
    return names


def _is_exc_info(call):
    if call.func.attr == 'exception':
        return True
    for k in call.keywords:
        if k.arg == 'exc_info' and not (isinstance(k.value, ast.Constant) and not k.value.value):
            return True
    return False


def _exc_as_arg(call, exc_names):
    exprs = list(call.args) + [k.value for k in call.keywords if k.arg != 'exc_info']
    for expr in exprs:
        skip = set()   # e.code reads one field; type(e) is the class only. e.args IS the text.
        for n in ast.walk(expr):
            if isinstance(n, ast.Attribute) and n.attr != 'args':
                skip.add(id(n.value))
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'type':
                skip.update(id(a) for a in n.args)
        for n in ast.walk(expr):
            if isinstance(n, ast.Name) and n.id in exc_names and id(n) not in skip:
                return True    # bare e, (a, e), f'{e}', str(e), repr(e)
    return False


def scan_source(source, label='<src>'):
    """Walk one module. Returns dict of lists: personal, exc_info, exc_arg (each 'label:line ...')."""
    tree = ast.parse(source)
    excs = _exc_names(tree)
    out = {'personal': [], 'exc_info': [], 'exc_arg': []}
    for n in ast.walk(tree):
        if not (isinstance(n, ast.Call) and _is_logger_call(n)):
            continue
        for ln, txt in _personal_hits(n):
            out['personal'].append(f'{label}:{ln} {txt}')
        if _is_exc_info(n):
            out['exc_info'].append(f'{label}:{n.lineno}')
        if _exc_as_arg(n, excs):
            out['exc_arg'].append(f'{label}:{n.lineno}')
    return out


def _source_files():
    for root_dir in SCAN_DIRS:
        for dirpath, dirs, files in os.walk(root_dir):
            dirs[:] = [d for d in dirs if d not in {'tests', 'migrations', '__pycache__'}]
            for f in files:
                if f.endswith('.py') and not f.startswith('test_') and f != 'tests.py' \
                        and f != 'conftest.py':
                    yield Path(dirpath) / f


def scan_tree():
    total = {'personal': [], 'exc_info': [], 'exc_arg': []}
    for p in sorted(_source_files()):
        res = scan_source(p.read_text(encoding='utf-8'), p.relative_to(API_ROOT).as_posix())
        for k in total:
            total[k] += res[k]
    return total


class LoggerCallWalkTest(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.found = scan_tree()

    def test_walker_sees_the_source(self):
        # Guards against a walk that silently finds nothing (a wrong root path).
        self.assertGreater(len(list(_source_files())), 100)
        self.assertGreater(len(self.found['exc_info']), 0)

    def test_no_logger_call_passes_student_personal_data(self):
        self.assertEqual(self.found['personal'], [],
                         'a logger call passes a student email/name/phone/nric: log an id instead')

    def test_exc_info_ratchet(self):
        n = len(self.found['exc_info'])
        self.assertLessEqual(n, EXC_INFO_RATCHET,
                             f'exc_info/logger.exception calls went UP to {n} (TD-892): do not add more')
        self.assertEqual(n, EXC_INFO_RATCHET,
                         f'exc_info calls dropped to {n}: lower EXC_INFO_RATCHET to {n} so it tightens')

    def test_exception_as_argument_ratchet(self):
        n = len(self.found['exc_arg'])
        self.assertLessEqual(n, EXC_ARG_RATCHET,
                             f'calls passing an exception object went UP to {n}: log the class only')
        self.assertEqual(n, EXC_ARG_RATCHET,
                         f'exception-argument calls dropped to {n}: lower EXC_ARG_RATCHET to {n}')


class WalkerSelfTest(SimpleTestCase):
    def test_a_student_email_in_a_log_line_is_caught(self):
        src = ("import logging\nlogger = logging.getLogger(__name__)\n"
               "def f(student):\n    logger.info('sent to %s', student.email)\n"
               "def g(applicant):\n    logger.warning(f'bad {applicant.full_name}')\n")
        res = scan_source(src)
        self.assertEqual(len(res['personal']), 2)

    def test_a_staff_email_in_an_audit_line_passes(self):
        # Lead ruling 15 Dec 2026: staff email may appear in any log line.
        src = ("import logging\nlogger = logging.getLogger(__name__)\n"
               "def f(admin):\n    logger.info('AUDIT thing_done by=%s', admin.email)\n")
        self.assertEqual(scan_source(src)['personal'], [])

    def test_a_bare_email_is_caught_whatever_the_audit_event(self):
        head = "import logging\nlogger = logging.getLogger(__name__)\n"
        for event in ('staff_deleted', 'mentor_assigned', 'student_mentor_assigned'):
            src = head + f"def f(email):\n    logger.info('AUDIT {event} email=%s', email)\n"
            self.assertEqual(len(scan_source(src)['personal']), 1, event)
        for var in ('nric', 'student_email'):
            src = head + f"def f({var}):\n    logger.info('AUDIT staff_deleted x=%s', {var})\n"
            self.assertEqual(len(scan_source(src)['personal']), 1, var)

    def test_only_the_object_itself_may_be_staff(self):
        head = "import logging\nlogger = logging.getLogger(__name__)\n"
        src = head + "def f(admin):\n    logger.info('x %s', admin.application.profile.email)\n"
        self.assertEqual(len(scan_source(src)['personal']), 1)

    def test_exception_in_the_message_or_args_is_counted(self):
        head = "import logging\nlogger = logging.getLogger(__name__)\n"
        for call in ("logger.warning(f'Invalid token: {e}')", "logger.warning('x %s', e.args)",
                     "logger.warning('x %s', str(e))"):
            src = head + f"def f():\n    try:\n        pass\n    except Exception as e:\n        {call}\n"
            self.assertEqual(len(scan_source(src)['exc_arg']), 1, call)
        ok = head + ("def f():\n    try:\n        pass\n    except Exception as e:\n"
                     "        logger.warning('x %s', type(e).__name__)\n")
        self.assertEqual(scan_source(ok)['exc_arg'], [])

    def test_a_comparison_logs_only_true_or_false(self):
        src = ("import logging\nlogger = logging.getLogger(__name__)\n"
               "def f(email):\n    logger.info('changed=%s', email is not None)\n")
        self.assertEqual(scan_source(src)['personal'], [])

    def test_the_vircle_shape_is_caught(self):
        src = ("import logging\nlogger = logging.getLogger(__name__)\n"
               "def f(nric):\n    logger.warning('no_match %s', digits_only(nric)[:6])\n")
        self.assertEqual(len(scan_source(src)['personal']), 1)

    def test_only_admin_caller_staff_are_staff_objects(self):
        head = "import logging\nlogger = logging.getLogger(__name__)\n"
        for obj in ('admin', 'caller', 'staff'):
            self.assertEqual(scan_source(head + f"def f({obj}):\n    logger.info('%s', {obj}.email)\n")
                             ['personal'], [], obj)
        for obj in ('actor', 'request_user', 'reviewer', 'admin_user'):
            res = scan_source(head + f"def f({obj}):\n    logger.info('%s', {obj}.email)\n")
            self.assertEqual(len(res['personal']), 1, obj)

    def test_inline_and_module_loggers_are_walked(self):
        src = ("import logging\n"
               "def f(student):\n    logging.getLogger(__name__).info('%s', student.nric)\n"
               "def g(student):\n    wd.logger.info('%s', student.nric)\n")
        self.assertEqual(len(scan_source(src)['personal']), 2)

    def test_a_student_email_in_an_audit_line_is_still_caught(self):
        src = ("import logging\nlogger = logging.getLogger(__name__)\n"
               "def f(student):\n    logger.info('AUDIT thing_done for=%s', student.email)\n")
        self.assertEqual(len(scan_source(src)['personal']), 1)

    def test_ratchet_kinds_are_counted(self):
        src = ("import logging\nlogger = logging.getLogger(__name__)\n"
               "def f():\n    try:\n        pass\n    except Exception as e:\n"
               "        logger.warning('x %s', e)\n        logger.error('y', exc_info=True)\n"
               "        logger.exception('z')\n")
        res = scan_source(src)
        self.assertEqual((len(res['exc_arg']), len(res['exc_info'])), (1, 2))
