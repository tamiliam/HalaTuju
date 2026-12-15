"""TD-1097: one walk over every logger call in the API source.

HARD rule (must stay 0): no logger call passes a student's email, name, phone or IC (nric) value, by
attribute or by variable name.
  * Lead ruling 15 Dec 2026: staff email may appear in any log line; student data stays 0.
    Staff data is recognised by a staff-named object (admin, caller, staff, ...), by a bare name
    inside an AUDIT line about a staff/mentor/reviewer event, and a value used only in an
    `is` / `is not` test is a flag, not data.
RATCHET (may only go down): calls with exc_info=True / logger.exception (the TD-892 trade-off, an
owner call) and calls that pass an exception object as an argument.
Nothing is allow-listed for TD-873: it is fixed.

Source is read only; tests and migrations are skipped. Self-tests feed the walker made-up source."""
import ast
import os
from pathlib import Path

from django.test import SimpleTestCase

API_ROOT = Path(__file__).resolve().parents[3]
APPS = API_ROOT / 'apps'

LEVELS = {'debug', 'info', 'warning', 'warn', 'error', 'critical', 'exception', 'fatal', 'log'}
LOGGERS = {'logger', 'log', 'logging', '_logger', '_log', 'LOGGER', 'LOG'}

# Attributes that are a person's data whoever holds them; `name` only on a person-named object.
PERSONAL_ATTRS = {'email', 'phone', 'phone_number', 'mobile', 'nric', 'ic_number', 'ic_no',
                  'full_name', 'student_email', 'student_name', 'applicant_name'}
NAME_ATTR = {'name', 'first_name', 'last_name'}
PERSON_OBJECTS = {'student', 'applicant', 'profile', 'candidate', 'parent', 'guardian', 'mother',
                  'father', 'member', 'user', 'owner', 'person', 'child', 'earner', 'holder'}
STAFF_OBJECTS = {'admin', 'caller', 'staff', 'actor', 'reviewer', 'officer', 'invitee_admin',
                 'request_user', 'staff_user', 'admin_user'}
PERSONAL_VARS = {'email', 'phone', 'nric', 'ic_number', 'full_name', 'student_email', 'student_name',
                 'applicant_email', 'applicant_name', 'phone_number', 'student_phone', 'student_nric',
                 'applicant_nric', 'applicant_phone', 'profile_email', 'profile_name', 'profile_nric'}

# Measured 2026-12-15 at 463dcb423. Never raise these. When the real count drops, lower them.
EXC_INFO_RATCHET = 117
EXC_ARG_RATCHET = 16


def _is_logger_call(node):
    f = node.func
    return (isinstance(f, ast.Attribute) and f.attr in LEVELS
            and isinstance(f.value, ast.Name) and f.value.id in LOGGERS)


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
    audit = _first_text(call).lstrip().startswith('AUDIT')
    exprs = list(call.args[1:]) + [k.value for k in call.keywords if k.arg != 'exc_info']
    if call.args:
        exprs.append(call.args[0])
    # An AUDIT line about a staff/mentor/reviewer event holds that staff member's own address.
    head = _first_text(call).lower()
    staff_audit = audit and any(w in head for w in ('staff', 'mentor', 'reviewer', 'invitee'))
    flags = {id(c.left) for e in exprs for c in ast.walk(e) if isinstance(c, ast.Compare)}
    for expr in exprs:
        for n in ast.walk(expr):
            hit = None
            if isinstance(n, ast.Attribute):
                root = _root(n.value).lower()
                staff = root in STAFF_OBJECTS or root.endswith('_admin') or root.startswith('admin')
                if n.attr in PERSONAL_ATTRS and not staff:
                    hit = f'{root or "?"}.{n.attr}'
                elif n.attr in NAME_ATTR and root in PERSON_OBJECTS:
                    hit = f'{root}.{n.attr}'
            elif isinstance(n, ast.Name) and n.id in PERSONAL_VARS:
                if not (staff_audit or id(n) in flags):
                    hit = n.id
            elif (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'getattr'
                  and len(n.args) >= 2 and isinstance(n.args[1], ast.Constant)
                  and n.args[1].value in PERSONAL_ATTRS):
                root = _root(n.args[0]).lower()
                if not (root in STAFF_OBJECTS or root.startswith('admin')):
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
    exprs = list(call.args[1:]) + [k.value for k in call.keywords if k.arg != 'exc_info']
    for expr in exprs:
        if isinstance(expr, ast.Name) and expr.id in exc_names:
            return True
        if isinstance(expr, ast.Tuple) and any(isinstance(e, ast.Name) and e.id in exc_names
                                               for e in expr.elts):
            return True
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
    for dirpath, dirs, files in os.walk(APPS):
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
