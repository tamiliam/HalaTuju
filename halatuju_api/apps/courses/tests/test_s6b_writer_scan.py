"""TD-1016: a scan for every production writer of a staff role label, so a NEW one cannot go unseen.

Why. The suite's autouse hook (`conftest._s6b_fixture_rows_are_joined`, `factories.seed_joined`) joins every
labelled `PartnerAdmin` a test creates. A production writer that sets a role label but forgets to JOIN would pass
every test that leans on the hook. `test_s6b_writers_join.py` drives the known writers with the hook off, but it
is a hand-kept list: a new writer that nobody adds to it still passes. This file walks `apps/` (not tests, not
migrations) with `ast` and finds every function that WRITES a role label, then holds each one to an explicit
`WRITERS` entry. A writer that is not listed fails the suite; a listed one that is gone (or a guard test that is
gone) fails too, so the list cannot rot.

What counts as a write (per function, by `ast`):
  * a create / update call on a `PartnerAdmin` queryset or constructor carrying `role=` (or `**fields` where the
    function builds a `'role'` key, or `defaults={'role': ...}`);
  * an assignment to `<x>.role`, in a multi-name or tuple assignment too (`a.role, a.x = ..`), or to `x['role']`;
  * `.update` / `.create` / `.update_or_create` / `.get_or_create` with `**x` on ANY target, when the same function
    builds a `'role'` key (a dict literal or an `x['role'] = ..` store), as `rows.update(**fields)` does;
  * a `save(update_fields=[..., 'role', ...])` or `bulk_update(..., ['role'])`;
  * `setattr(x, 'role', ...)`;
  * a `save_model` that handles `'role'` (the Django admin screen).
NOT SEEN, by design of an `ast` walk: a `**kwargs` helper that holds no `'role'` key itself (the role arrives in
the dict its caller built; the caller is found, the helper is dropped), `setattr(x, name, v)` with a variable name,
and a factory such as `make_admin` called from a command. The list was checked against a grep of `apps/` too.
The scan is deliberately wide: a function that writes the `role` of some OTHER model (an `Invitation`, a
`StaffPermissionChange` history row) is caught too and listed as OTHER-MODEL. Each entry carries a class:
  DRIVEN       a writer that joins (or deliberately joins nothing); the named test in
               `test_s6b_writers_join.py` drives it with the hook off. The name is checked to exist.
  OTHER-MODEL  writes a `role` that is not `PartnerAdmin.role`.
  EXEMPT       a writer the hook does not concern, with the reason.
Adding a writer: drive it in `test_s6b_writers_join.py` and list it here as DRIVEN; do not list it EXEMPT to make
the test pass without a reason.
"""
import ast
import os

from django.test import SimpleTestCase

APPS = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
GUARD_FILE = os.path.join(os.path.dirname(__file__), 'test_s6b_writers_join.py')

WRITE_METHODS = {'create', 'get_or_create', 'update_or_create', 'update', 'bulk_create', 'bulk_update'}

#: (path under apps/, qualified function) -> (class, driving test in test_s6b_writers_join.py or the reason).
WRITERS = {
    ('courses/admin.py', 'PartnerAdminAdmin.save_model'): (
        'DRIVEN', ('test_a_django_admin_create_joins_nothing',
                   'test_a_django_admin_role_change_by_a_member_joins_exactly_the_new_role')),
    ('courses/staff_archive.py', 'restore'): (
        'DRIVEN', 'test_restore_writes_a_bare_account_and_joins_nothing_until_sign_in'),
    ('courses/staff_membership.py', 'join_invited'): (
        'DRIVEN', 'test_the_invite_joins_nothing_and_the_first_sign_in_joins_exactly_the_role'),
    ('courses/staff_reinvite.py', 'provision'): (
        'DRIVEN', 'test_the_invite_joins_nothing_and_the_first_sign_in_joins_exactly_the_role'),
    ('courses/staff_reinvite.py', 'bring_back'): (
        'DRIVEN', 'test_bring_back_writes_a_bare_account_and_joins_nothing'),
    ('scholarship/staff_lifecycle.py', 'change_role'): (
        'DRIVEN', 'test_change_role_by_a_member_moves_to_exactly_the_new_role'),
    ('scholarship/staff_tables_admin.py', 'change'): (
        'DRIVEN', 'test_the_team_add_joins_exactly_that_table_for_a_member_and_refuses_an_invitee'),
    ('scholarship/invitations.py', 'create_or_refresh'): (
        'OTHER-MODEL', 'writes `Invitation.role` (the role a person is invited to), not `PartnerAdmin.role`'),
    ('scholarship/staff_mentor.py', 'add_member'): (
        'EXEMPT', 'writes the `mentor` label on a bare member; a mentor login joins no team role '
                  '(`staff_membership.join_invited` docstring: a mentor or source login joins nothing)'),
    ('scholarship/staff_mentor.py', 'remove_mentor_login'): (
        'EXEMPT', 'writes the bare `member` label back and joins nothing; the person leaves mentoring'),
    ('scholarship/management/commands/bursary_e2e.py', 'Command._walk'): (
        'EXEMPT', 'an end-to-end seed creating one `super` row; a super holds every key and is never joined'),
    ('scholarship/management/commands/prune_never_signed_in.py', '_bare'): (
        'EXEMPT', 'a one-off clean-up command that makes a never-signed-in row bare `member` (joins nothing, '
                  'by design); it also writes the history row'),
    ('scholarship/management/commands/retire_legacy_labels.py', 'row_refusals'): (
        'EXEMPT', 'a dry run: sets the new label on an in-memory copy to compare keys; nothing is saved'),
    ('scholarship/management/commands/retire_legacy_labels.py', '_relabel'): (
        'EXEMPT', 'a one-off D3 relabel finance/qc -> admin/reviewer, labels only: it joins nobody and leaves '
                  'nobody (its docstring: "D3 joins nobody to any table and leaves nobody"); it refuses the whole '
                  'run, writing nothing, if the keys held would change or the row moved since the plan'),
    ('scholarship/management/commands/seed_local_console.py', 'Command._super_admin'): (
        'EXEMPT', 'a local-only seed command making one `super` row (a super holds every key and is never '
                  'joined). Its line 73 also makes a reviewer through the test factory `make_admin`: a factory '
                  'path is NOT seen by this scan (it reads production code for role writes, not factory calls)'),
}


def _mentions_partneradmin(node):
    return any((isinstance(n, ast.Name) and n.id == 'PartnerAdmin')
               or (isinstance(n, ast.Attribute) and n.attr == 'PartnerAdmin') for n in ast.walk(node))


def _is_role_const(node):
    return isinstance(node, ast.Constant) and node.value == 'role'


def scan_source(source):
    """Every function in ``source`` that writes a role label, as ``{qualified name: {signals}}``."""
    tree = ast.parse(source)
    found = {}

    def add(stack, signal):
        if stack:
            found.setdefault('.'.join(stack), set()).add(signal)

    def walk(node, stack):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                walk(child, stack + [child.name])
                continue
            if isinstance(child, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
                targets = child.targets if isinstance(child, ast.Assign) else [child.target]
                for t in _flatten(targets):
                    if isinstance(t, ast.Attribute) and t.attr == 'role':
                        add(stack, 'role-store')
                    if isinstance(t, ast.Subscript) and _is_role_const(t.slice):
                        add(stack, 'subscript-store')
            if isinstance(child, ast.Call):
                _call(child, stack)
            walk(child, stack)

    def _call(call, stack):
        kws = {k.arg for k in call.keywords}
        func = call.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, 'id', '')
        on_pa = _mentions_partneradmin(func)
        if name == 'setattr' and len(call.args) >= 2 and _is_role_const(call.args[1]):
            add(stack, 'setattr')
        if name in WRITE_METHODS and None in kws:
            add(stack, 'splat-write')   # any target: `rows.update(**fields)`; kept only if the function builds a 'role' key
        if on_pa and (name == 'PartnerAdmin' or name in WRITE_METHODS):
            if 'role' in kws:
                add(stack, 'pa-write-role-kw')
            for k in call.keywords:
                if k.arg == 'defaults' and isinstance(k.value, ast.Dict) and any(_is_role_const(x) for x in k.value.keys):
                    add(stack, 'pa-write-defaults')
        for k in call.keywords:
            if k.arg == 'update_fields' and isinstance(k.value, (ast.List, ast.Tuple)) \
                    and any(_is_role_const(x) for x in k.value.elts):
                add(stack, 'update-fields')
        if name == 'bulk_update' and any(isinstance(a, (ast.List, ast.Tuple)) and any(_is_role_const(x) for x in a.elts)
                                         for a in call.args):
            add(stack, 'update-fields')

    walk(tree, [])
    # `**fields` only counts when the same function builds a 'role' key (change_role), and `save_model` only when
    # it handles 'role'; both need the function body, so they are resolved here.
    out = {}
    keyed = _functions_with_role_key(tree)
    for q, sigs in found.items():
        sigs = set(sigs)
        if 'splat-write' in sigs and q not in keyed:
            sigs.discard('splat-write')
        if sigs:
            out[q] = sigs
    for q in keyed:
        if q.split('.')[-1] == 'save_model':
            out.setdefault(q, set()).add('save_model-role')
    return out


def _flatten(targets):
    """Every name in an assignment's targets, tuples and lists unpacked (`a.role, a.x = 1, 2`)."""
    for t in targets:
        if isinstance(t, (ast.Tuple, ast.List)):
            yield from _flatten(t.elts)
        elif isinstance(t, ast.Starred):
            yield from _flatten([t.value])
        else:
            yield t


def _functions_with_role_key(tree):
    """Qualified names of functions whose own body builds a ``'role'`` key (a dict literal key or a
    ``x['role'] = ..`` store) or, for `save_model`, holds a ``'role'`` constant at all."""
    names = set()

    def walk(node, stack):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                walk(child, stack + [child.name])
                continue
            if stack:
                is_key = (isinstance(child, ast.Dict) and any(_is_role_const(k) for k in child.keys if k)) or (
                    isinstance(child, ast.Subscript) and _is_role_const(child.slice)
                    and isinstance(child.ctx, ast.Store))
                if is_key or (stack[-1] == 'save_model' and _is_role_const(child)):
                    names.add('.'.join(stack))
            walk(child, stack)

    walk(tree, [])
    return names


def production_files():
    for base, dirs, files in os.walk(APPS):
        dirs[:] = [d for d in dirs if d not in ('tests', 'migrations', '__pycache__')]
        for name in files:
            if name.endswith('.py') and not name.startswith('test_') and name != 'conftest.py':
                yield os.path.join(base, name)


def scan_tree():
    found = {}
    for path in production_files():
        rel = os.path.relpath(path, APPS).replace(os.sep, '/')
        with open(path, encoding='utf-8') as fh:
            source = fh.read()
        if 'role' not in source:
            continue
        for qualified in scan_source(source):
            found[(rel, qualified)] = True
    return set(found)


def _names(value):
    return (value,) if isinstance(value, str) else tuple(value)


def guard_test_names():
    with open(GUARD_FILE, encoding='utf-8') as fh:
        tree = ast.parse(fh.read())
    return {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}


class TheWritersOfARoleLabelAreAllListed(SimpleTestCase):

    def test_every_writer_the_scan_finds_is_listed(self):
        unlisted = sorted(scan_tree() - set(WRITERS))
        self.assertEqual(unlisted, [], (
            'A production function now writes a role label and is not in WRITERS. If it makes a labelled '
            'PartnerAdmin, drive it with the hook off in test_s6b_writers_join.py (it must join what it '
            'should, or nothing) and list it as DRIVEN; otherwise list it with its reason (TD-1016).'))

    def test_every_listed_writer_still_exists(self):
        stale = sorted(set(WRITERS) - scan_tree())
        self.assertEqual(stale, [], 'These WRITERS entries are not found by the scan any more: remove them.')

    def test_every_driven_entry_names_a_real_guard_test(self):
        guard = guard_test_names()
        bad = sorted((k, n) for k, v in WRITERS.items() if v[0] == 'DRIVEN' for n in _names(v[1])
                     if n not in guard)
        self.assertEqual(bad, [], 'A DRIVEN writer names a test that is not in test_s6b_writers_join.py.')

    def test_classes_are_known_and_every_entry_has_a_reason(self):
        for key, (klass, why) in WRITERS.items():
            self.assertIn(klass, {'DRIVEN', 'OTHER-MODEL', 'EXEMPT'}, key)
            self.assertTrue(all(n.strip() for n in _names(why)), key)


class TheScanBites(SimpleTestCase):
    """The scan is only worth having if it finds a new writer: shown on synthetic source, nothing on disk."""

    def test_a_new_unlisted_writer_is_found_and_would_fail(self):
        for label, source in {
            'a create with role=': "def invite_someone(email):\n    PartnerAdmin.objects.create(email=email, role='reviewer')\n",
            'an update with role=': "def promote(pk):\n    PartnerAdmin.objects.filter(pk=pk).update(role='admin')\n",
            'a splat with a role key': "def switch(pk, r):\n    f = {'role': r}\n    PartnerAdmin.objects.filter(pk=pk).update(**f)\n",
            'an attribute store': "def relabel(admin):\n    admin.role = 'admin'\n    admin.save()\n",
            'a save with update_fields': "def w(a):\n    a.save(update_fields=['name', 'role'])\n",
            'a defaults dict': "def w(e):\n    PartnerAdmin.objects.update_or_create(email=e, defaults={'role': 'member'})\n",
            'a setattr': "def w(a):\n    setattr(a, 'role', 'admin')\n",
            'a splat on a plain variable with a role key': "def switch(rows, r):\n    fields = {'role': r}\n    rows.update(**fields)\n",
            'a subscript store': "def build(r):\n    fields = {}\n    fields['role'] = r\n    return fields\n",
            'a tuple assignment': "def relabel(admin):\n    admin.role, admin.is_active = 'super', True\n",
            'a multi-name assignment': "def relabel(a, b):\n    a.role = b.role = 'admin'\n",
            'a method in a class': "class Svc:\n    def go(self, a):\n        a.role = 'admin'\n",
        }.items():
            found = scan_source(source)
            self.assertTrue(found, f'the scan missed {label}')
            fake = {('courses/brand_new_writer.py', q) for q in found}
            self.assertTrue(fake - set(WRITERS), f'{label} would pass as listed')

    def test_reads_and_other_calls_are_not_writers(self):
        for source in (
            "def read(a):\n    return a.role == 'admin'\n",
            "def f(pk):\n    return PartnerAdmin.objects.filter(pk=pk, role='admin').first()\n",
            "def g(x):\n    return Thing.objects.create(name=x)\n",
            "def h(a):\n    a.save(update_fields=['name'])\n",
            "def k(rows, n):\n    f = {'name': n}\n    rows.update(**f)\n",
        ):
            self.assertEqual(scan_source(source), {}, source)

    def test_the_scan_finds_the_writers_that_exist_today(self):
        # The wiring check: if the walk were broken (wrong root, nothing read), "every writer is listed" would
        # pass on an empty set. The known writers must be seen.
        found = scan_tree()
        for key in (('scholarship/staff_lifecycle.py', 'change_role'),
                    ('scholarship/staff_tables_admin.py', 'change'),
                    ('scholarship/management/commands/seed_local_console.py', 'Command._super_admin'), ('courses/staff_reinvite.py', 'provision'),
                    ('courses/admin.py', 'PartnerAdminAdmin.save_model'), ('courses/staff_archive.py', 'restore')):
            self.assertIn(key, found)
