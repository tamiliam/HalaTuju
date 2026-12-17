"""TD-1405 / TD-1430: ties ``STUDENT_VISION_ERRORS`` (TD-1355) to the code that writes ``ApplicantDocument.vision_error``.

The student is served a ``vision_error`` as stored only if it is on that list; any other value is served as
``read_error``. Nothing tied the list to its writers, so a new writer's code could fall to ``read_error`` unseen and a
list entry could outlive its writer. This test reads the SOURCE (``ast``, no Django, no database) and fails when

  1. a value some writer can store is on neither the list nor ``MAPS_TO_READ_ERROR`` (the reasoned exceptions), or
  2. a list entry is written nowhere (TD-1430: the seven entries kept for old rows were proven dead on 17 Dec 2026
     and removed, so there is no keep-list any more), or
  3. a writer whose value cannot be read from the source (a variable, a call) is not one of ``DYNAMIC_WRITERS``.

Writers it sees: ``x.vision_error = ...`` (also inside tuple assignments, ``+=`` and annotated assignments);
``kw['vision_error'] = ...`` where ``kw`` is later splatted; ANY call with a ``vision_error=`` keyword (``update()``, ``create()``, the model
constructor ``ApplicantDocument(vision_error=...)``, ``dict(vision_error=...)``); ``setattr(obj, 'vision_error', v)``;
a dict with a ``'vision_error'`` key that is splatted (``kw = {...}; update(**kw)``, ``update(**{...})``); and the ``'error'`` values of the
OCR / IC result dicts (``vision/ocr.py``, ``vision/ic.py``), which ``vision/ic.py`` and ``vision/match.py`` store.

What it cannot see (so a writer there needs a human eye): a ``**kwargs`` built from a variable
(``update(**fields)``, where ``fields`` is made elsewhere with a non-literal key), ``bulk_update(objs, ['vision_error'])``
(it stores values the attribute writes above already set, so those writes are the ones read), ``getattr``/``setattr``
with a computed field name, raw SQL, and a walrus (``:=`` cannot target an attribute, so it cannot write the field). A
bare name is resolved to its value through the module's own constants and its ``from x import NAME`` imports (also
``module.NAME``); a local variable that shadows a module constant is read as that constant (a known blind spot).
"""
import ast
from pathlib import Path

from django.test import SimpleTestCase

from apps.scholarship.pdf_render_reason import CODES as PDF_CODES
from apps.scholarship.serializers.documents_student import STUDENT_VISION_ERRORS

ROOT = Path(__file__).resolve().parent.parent          # apps/scholarship
#: Modules whose result dicts carry the 'error' that ic.py / match.py store as ``vision_error``.
RESULT_DICT_MODULES = ('vision/ocr.py', 'vision/ic.py')

#: Values a writer can store that are served as ``read_error`` ON PURPOSE: Vision's own message and an exception's text
#: (``vision/ocr.py``: ``resp.error.message[:200]``, ``str(e)[:200]``) are free text that may quote the project, a key
#: or a path; the student has no use for them and no student page reads them. Literal values: none today.
MAPS_TO_READ_ERROR = frozenset()

#: Writers whose value is not readable from the source (it is passed through), as {file: how many}. Each stores
#: a value some other writer made, or Vision's own text; a NEW one fails the test until it is looked at and listed.
DYNAMIC_WRITERS = {
    'vision/ic.py': 1,                  # result['error']: an ocr.py literal / PDF code (read below), or Vision's text
    'vision/match.py': 1,               # r['error'] or 'no text read': ocr.py's value (read below), or Vision's text
    'services/read_retry.py': 3,        # puts back the doc's own prior error: unmark(error), doc.vision_error = error,
                                        # and F('vision_error') / doc.vision_error when nothing is stamped
    'services/reprocess_sweep.py': 1,   # prior_error: the doc's own error before the re-read, restored
}


def _sources():
    for path in sorted(ROOT.rglob('*.py')):
        rel = path.relative_to(ROOT).as_posix()
        if rel.split('/')[0] in ('tests', 'migrations') or path.name.startswith('test_'):
            continue
        yield rel, ast.parse(path.read_text(encoding='utf-8'))


def _module_constants(sources):
    """{rel: {NAME: 'text'}} for every module-level ``NAME = 'text'`` (a name is resolved per module, TD-1430)."""
    found = {}
    for rel, tree in sources:
        mod = found.setdefault(rel, {})
        for node in tree.body:
            if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, str)):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        mod[target.id] = node.value.value
    return found


def _import_base(rel, node):
    """The dotted path (as a '/' path, no extension) ``from X import ...`` points at, relative or ``apps.scholarship.``
    absolute; None for any other package."""
    pkg = rel.split('/')[:-1]
    if node.level:
        pkg = pkg[:len(pkg) - (node.level - 1)]
        return '/'.join(pkg + (node.module.split('.') if node.module else []))
    if node.module == 'apps.scholarship':
        return ''
    if node.module and node.module.startswith('apps.scholarship.'):
        return node.module[len('apps.scholarship.'):].replace('.', '/')
    return None


def _imports(rel, tree, known):
    """({local: (file, NAME)} for ``from x import NAME [as local]``, {local: file} for ``from pkg import module``)."""
    names, modules = {}, {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom):
            continue
        base = _import_base(rel, node)
        if base is None:
            continue
        for alias in node.names:
            local = alias.asname or alias.name
            as_module = f'{base}/{alias.name}.py' if base else f'{alias.name}.py'
            if as_module in known:
                modules[local] = as_module
            for cand in (base + '.py', base + '/__init__.py'):
                if cand in known:
                    names[local] = (cand, alias.name)
    return names, modules


class _Consts:
    """Resolves a ``Name`` / ``module.NAME`` to its text through the module's own constants and its imports."""

    def __init__(self, sources):
        self.by_module = _module_constants(sources)
        known = set(self.by_module)
        self.imports = {rel: _imports(rel, tree, known) for rel, tree in sources}

    def get(self, rel, node):
        names, modules = self.imports.get(rel, ({}, {}))
        if isinstance(node, ast.Name):
            if node.id in self.by_module.get(rel, {}):
                return self.by_module[rel][node.id]
            mod, name = names.get(node.id, (None, None))
            return self.by_module.get(mod, {}).get(name)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in modules:
            return self.by_module.get(modules[node.value.id], {}).get(node.attr)     # ``read_errors.NAME``
        return None


def _values(node, consts, rel):
    """(literal strings, True when some part is not readable from the source) for one written value."""
    if isinstance(node, ast.Constant):
        return ({node.value} if isinstance(node.value, str) and node.value else set()), False
    if isinstance(node, (ast.Name, ast.Attribute)):
        text = consts.get(rel, node)
        if text is not None:
            return ({text} if text else set()), False
        return set(), True
    if isinstance(node, ast.BoolOp):
        parts = [_values(v, consts, rel) for v in node.values]
    elif isinstance(node, ast.IfExp):
        parts = [_values(node.body, consts, rel), _values(node.orelse, consts, rel)]
    else:
        return set(), True
    return set().union(*(p[0] for p in parts)), any(p[1] for p in parts)


def _assigned_pairs(node):
    """(target, value) pairs of an Assign, unpacking ``a, b = x, y``; AugAssign / AnnAssign give their one pair."""
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple) \
                    and len(target.elts) == len(node.value.elts):
                yield from zip(target.elts, node.value.elts)
            else:
                yield target, node.value
    elif node.value is not None:
        yield node.target, node.value


def _is_field_target(target, splat):
    """``x.vision_error``, or ``kw['vision_error']`` where ``kw`` is later splatted (``update(**kw)``): any other
    ``data['vision_error']`` is a read-side dict (a serializer's payload), not the column."""
    if isinstance(target, ast.Attribute):
        return target.attr == 'vision_error'
    return isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant) \
        and target.slice.value == 'vision_error' and isinstance(target.value, ast.Name) and target.value.id in splat


def _dict_values(node, key):
    return [v for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant) and k.value == key]


def _splatted_names(tree):
    """Names passed as ``f(**name)`` in the file: their dict keys become keyword arguments (``update(**kw)``)."""
    return {kw.value.id for n in ast.walk(tree) if isinstance(n, ast.Call) for kw in n.keywords
            if kw.arg is None and isinstance(kw.value, ast.Name)}


def _written_nodes(node, rel, splat):
    """The value nodes this one AST node stores into ``vision_error``."""
    if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
        out = [value for target, value in _assigned_pairs(node) if _is_field_target(target, splat)]
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict) \
                and any(isinstance(t, ast.Name) and t.id in splat for t in node.targets):
            out += _dict_values(node.value, 'vision_error')      # ``kw = {'vision_error': v}; update(**kw)``
        return out
    if isinstance(node, ast.Call):
        out = [kw.value for kw in node.keywords if kw.arg == 'vision_error']
        out += [v for kw in node.keywords if kw.arg is None and isinstance(kw.value, ast.Dict)
                for v in _dict_values(kw.value, 'vision_error')]       # ``update(**{'vision_error': v})``
        if isinstance(node.func, ast.Name) and node.func.id == 'setattr' and len(node.args) == 3 \
                and isinstance(node.args[1], ast.Constant) and node.args[1].value == 'vision_error':
            out.append(node.args[2])
        return out
    return []


def collect_writes(sources=None):
    """({value: [where]}, {file: dynamic count}) over the app's non-test source."""
    sources = list(sources if sources is not None else _sources())
    consts = _Consts(sources)
    literal, dynamic = {}, {}
    for rel, tree in sources:
        splat = _splatted_names(tree)
        for node in ast.walk(tree):
            for value in _written_nodes(node, rel, splat):
                vals, dyn = _values(value, consts, rel)
                for v in vals:
                    literal.setdefault(v, []).append(f'{rel}:{value.lineno}')
                if dyn:
                    dynamic[rel] = dynamic.get(rel, 0) + 1
            if isinstance(node, ast.Dict) and rel in RESULT_DICT_MODULES:
                for value in _dict_values(node, 'error'):    # a call / variable here is the dynamic Vision text
                    for v in _values(value, consts, rel)[0]:
                        literal.setdefault(v, []).append(f'{rel}:{value.lineno}')
        if rel == 'vision/ocr.py' and any('why[0]' in ast.unparse(n) for n in ast.walk(tree)
                                          if isinstance(n, ast.Subscript)):
            for code in PDF_CODES:     # ocr.extract_mykad answers the closed PDF reason as its error (``why[0]``)
                literal.setdefault(code, []).append(f'{rel}:why[0]')
    return literal, dynamic


def problems(literal, dynamic, listed=STUDENT_VISION_ERRORS):
    out = []
    for value, where in sorted(literal.items()):
        if value not in listed and value not in MAPS_TO_READ_ERROR:
            out.append(f'{value!r} is written ({", ".join(where)}) but is neither on STUDENT_VISION_ERRORS nor on '
                       f'MAPS_TO_READ_ERROR: the student would be served read_error')
    for value in sorted(listed - set(literal)):
        out.append(f'{value!r} is on STUDENT_VISION_ERRORS but no code writes it')
    for rel, n in sorted(dynamic.items()):
        if DYNAMIC_WRITERS.get(rel) != n:
            out.append(f'{rel}: {n} writer(s) of a value the source does not show, listed {DYNAMIC_WRITERS.get(rel, 0)}')
    for rel in sorted(set(DYNAMIC_WRITERS) - set(dynamic)):
        out.append(f'{rel} is on DYNAMIC_WRITERS but no longer has such a writer')
    return out


class StudentVisionErrorsGuardTests(SimpleTestCase):
    def test_every_written_value_is_listed_and_every_entry_is_written(self):
        literal, dynamic = collect_writes()
        self.assertEqual(problems(literal, dynamic), [])

    def test_the_scan_sees_the_known_writers(self):
        # A scan that silently finds nothing would pass the test above: pin what it must find.
        literal, _ = collect_writes()
        for value in ('no text read', 'reprocess_attempted', 'reprocess_failed', 'empty image', 'no image',
                      'Bad image data.', 'could not fetch image', 'AI module not installed', *PDF_CODES):
            self.assertIn(value, literal)

    def test_exception_lists_are_honest(self):
        self.assertFalse(MAPS_TO_READ_ERROR & STUDENT_VISION_ERRORS)

    def test_the_seven_dead_entries_are_gone_from_the_list(self):
        # TD-1430: a live read on 17 Dec 2026 found no row holding any of them; the keep-list is gone.
        for dead in ('All AI models failed', 'AI service not configured', 'OCR service failed', 'rate_limited',
                     'unparseable model response', 'the read found nothing on the page',
                     'No model could read this document'):
            self.assertNotIn(dead, STUDENT_VISION_ERRORS)
        self.assertIn('AI module not installed', STUDENT_VISION_ERRORS)     # still written by vision/ocr.py

    def test_the_check_itself_flags_an_unlisted_write_and_a_dead_entry(self):
        planted = ast.parse("def f(doc):\n    doc.vision_error = 'brand new code'\n"
                            "    X.objects.filter(pk=1).update(vision_error='another new one')\n"
                            "    doc.vision_error = some_call()\n")
        literal, dynamic = collect_writes([('services/planted.py', planted)])
        text = '\n'.join(problems(literal, dynamic, listed=frozenset({'dead entry'})))
        self.assertIn("'brand new code'", text)
        self.assertIn("'another new one'", text)
        self.assertIn("'dead entry'", text)
        self.assertIn('services/planted.py: 1 writer(s)', text)


def _scan(*files):
    literal, dynamic = collect_writes([(rel, ast.parse(src)) for rel, src in files])
    return literal, dynamic


class ScanCoverageTests(SimpleTestCase):
    """TD-1430: every writer shape the scan claims to see is caught from a sample source string."""

    def assertSeen(self, src, value='sample'):
        literal, dynamic = _scan(('services/s.py', src))
        self.assertIn(value, literal, src)
        self.assertEqual(dynamic, {}, src)

    def test_constructor_call(self):
        self.assertSeen("def f():\n    ApplicantDocument(application=a, vision_error='sample')\n")

    def test_setattr(self):
        self.assertSeen("def f(d):\n    setattr(d, 'vision_error', 'sample')\n")

    def test_kwargs_dict_and_dict_call_and_update_splat(self):
        self.assertSeen("def f(d):\n    kw = {'vision_error': 'sample'}\n    X.objects.update(**kw)\n")
        self.assertSeen("def f(d):\n    X.objects.update(**{'vision_error': 'sample'})\n")
        self.assertSeen("def f(d):\n    kw = dict(vision_error='sample')\n")

    def test_augassign_annassign_subscript_and_tuple(self):
        self.assertSeen("def f(d):\n    d.vision_error: str = 'sample'\n")
        self.assertSeen("def f(d):\n    kw = {}\n    kw['vision_error'] = 'sample'\n    Y.update(**kw)\n")
        self.assertSeen("def f(d):\n    d.vision_error, d.other = 'sample', 1\n")
        literal, dynamic = _scan(('services/s.py', "def f(d):\n    d.vision_error += 'x'\n"))
        self.assertEqual(dynamic, {})
        self.assertIn('x', literal)

    def test_a_read_side_dict_is_not_a_writer(self):
        # a serializer payload / a dict handed to a template is not the column: no splat, no write
        literal, dynamic = _scan(('services/s.py', "def f(d):\n    data = {'vision_error': d.vision_error}\n"
                                  "    data['vision_error'] = clean(data['vision_error'])\n"))
        self.assertEqual((literal, dynamic), ({}, {}))

    def test_bulk_update_writers_are_the_attribute_writes(self):
        # bulk_update(objs, ['vision_error']) stores what the attribute writes set: those are read, the call adds none.
        literal, dynamic = _scan(('services/s.py', "def f(objs):\n    for o in objs:\n        o.vision_error = 'sample'\n"
                                  "    D.objects.bulk_update(objs, ['vision_error'])\n"))
        self.assertEqual((set(literal), dynamic), ({'sample'}, {}))

    def test_a_non_literal_value_in_these_shapes_is_a_dynamic_writer(self):
        for src in ("def f(d):\n    ApplicantDocument(vision_error=err())\n",
                    "def f(d):\n    setattr(d, 'vision_error', err())\n",
                    "def f(d):\n    x = {'vision_error': err()}\n    Y.update(**x)\n"):
            literal, dynamic = _scan(('services/s.py', src))
            self.assertEqual(dynamic, {'services/s.py': 1}, src)

    def test_a_constant_is_resolved_by_module_not_by_bare_name(self):
        consts_a = "CODE = 'from a'\n"
        consts_b = "CODE = 'from b'\n"
        user = ("from .a import CODE\n\ndef f(d):\n    d.vision_error = CODE\n")
        literal, dynamic = _scan(('services/a.py', consts_a), ('services/b.py', consts_b), ('services/u.py', user))
        self.assertEqual((set(literal), dynamic), ({'from a'}, {}))
        user_b = "from services_b_alias import CODE\nfrom .b import CODE\n\ndef f(d):\n    d.vision_error = CODE\n"
        literal, _ = _scan(('services/a.py', consts_a), ('services/b.py', consts_b), ('services/u.py', user_b))
        self.assertEqual(set(literal), {'from b'})

    def test_module_attribute_and_parent_package_imports(self):
        mod = "CODE = 'dotted'\n"
        for imp in ("from .. import read_errors\n", "from apps.scholarship import read_errors\n"):
            user = imp + "\ndef f(d):\n    d.vision_error = read_errors.CODE\n"
            literal, dynamic = _scan(('read_errors.py', mod), ('services/u.py', user))
            self.assertEqual((set(literal), dynamic), ({'dotted'}, {}), imp)

    def test_an_unimported_name_is_dynamic_not_borrowed_from_another_module(self):
        literal, dynamic = _scan(('services/a.py', "CODE = 'from a'\n"),
                                 ('services/u.py', "def f(d):\n    d.vision_error = CODE\n"))
        self.assertEqual((literal, dynamic), ({}, {'services/u.py': 1}))
