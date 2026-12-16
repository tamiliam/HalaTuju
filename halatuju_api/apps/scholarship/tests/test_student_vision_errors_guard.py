"""TD-1405: ties ``STUDENT_VISION_ERRORS`` (TD-1355) to the code that writes ``ApplicantDocument.vision_error``.

The student is served a ``vision_error`` as stored only if it is on that list; any other value is served as
``read_error``. Nothing tied the list to its writers, so a new writer's code could fall to ``read_error`` unseen and a
list entry could outlive its writer. This test reads the SOURCE (``ast``, no Django, no database) and fails when

  1. a value some writer can store is on neither the list nor ``MAPS_TO_READ_ERROR`` (the reasoned exceptions), or
  2. a list entry is written nowhere and is not on ``KEPT_FOR_OLD_ROWS`` (the reasoned exceptions), or
  3. a writer whose value cannot be read from the source (a variable, a call) is not one of ``DYNAMIC_WRITERS``.

Writers it sees: ``x.vision_error = ...`` (also inside tuple assignments), ``update()/create()/get_or_create()/
update_or_create()`` with ``vision_error=``; and the ``'error'`` values of the OCR / IC result dicts
(``vision/ocr.py``, ``vision/ic.py``), which ``vision/ic.py`` and ``vision/match.py`` store as ``vision_error``.
"""
import ast
from pathlib import Path

from django.test import SimpleTestCase

from apps.scholarship.pdf_render_reason import CODES as PDF_CODES
from apps.scholarship.serializers.documents_student import STUDENT_VISION_ERRORS

ROOT = Path(__file__).resolve().parent.parent          # apps/scholarship
#: Modules whose result dicts carry the 'error' that ic.py / match.py store as ``vision_error``.
RESULT_DICT_MODULES = ('vision/ocr.py', 'vision/ic.py')
_WRITING_CALLS = {'update', 'create', 'get_or_create', 'update_or_create'}

#: Values a writer can store that are served as ``read_error`` ON PURPOSE: Vision's own message and an exception's text
#: (``vision/ocr.py``: ``resp.error.message[:200]``, ``str(e)[:200]``) are free text that may quote the project, a key
#: or a path; the student has no use for them and no student page reads them. Literal values: none today.
MAPS_TO_READ_ERROR = frozenset()

#: List entries written to ``vision_error`` by NO current code, kept because a stored row may still hold them.
#: Today these seven are written to ``vision_fields['error']`` / the approval and offer read's own error and to
#: ``read_errors`` decisions, never to ``vision_error`` (``vision/gemini_read.py``, ``vision/slip_read.py``,
#: ``offer_reader.py``, ``income_declaration.py``). They were put on the list when TD-1355 covered every code that
#: ``read_errors.py`` defines (the AI-outage sprint, 2026-10-25, 9d3ff53a1, moved service errors around between
#: ``vision_error`` and ``vision_fields``), so an older row may carry one. Not proven dead from stored rows: no
#: production-database read is allowed to a builder. Removing one is a decision for a run that can query the rows.
KEPT_FOR_OLD_ROWS = frozenset({
    'All AI models failed',                    # read_errors.CASCADE_FAILED
    'AI service not configured',               # read_errors.SERVICE_ERROR_PREFIXES
    'OCR service failed',                      # read_errors.OCR_SERVICE_FAILED
    'rate_limited',                            # read_errors.RATE_LIMITED (doc_chips_identity still reads it from both)
    'unparseable model response',              # read_errors.UNPARSEABLE_RESPONSE
    'the read found nothing on the page',      # read_errors.EMPTY_ANSWER
    'No model could read this document',       # read_errors.DOCUMENT_FAILED
})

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


def _module_constants(trees):
    """{NAME: 'text'} for every module-level ``NAME = 'text'`` across the app (a name is one value everywhere)."""
    found = {}
    for tree in trees:
        for node in tree.body:
            if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, str)):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        found[target.id] = node.value.value
    return found


def _values(node, consts):
    """(literal strings, True when some part is not readable from the source) for one written value."""
    if isinstance(node, ast.Constant):
        return ({node.value} if isinstance(node.value, str) and node.value else set()), False
    if isinstance(node, ast.Name) and node.id in consts:
        return ({consts[node.id]} if consts[node.id] else set()), False
    if isinstance(node, ast.BoolOp):
        parts = [_values(v, consts) for v in node.values]
    elif isinstance(node, ast.IfExp):
        parts = [_values(node.body, consts), _values(node.orelse, consts)]
    else:
        return set(), True
    return set().union(*(p[0] for p in parts)), any(p[1] for p in parts)


def _assigned_pairs(node):
    """(target, value) pairs of an Assign, unpacking ``a, b = x, y``."""
    for target in node.targets:
        if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple) \
                and len(target.elts) == len(node.value.elts):
            yield from zip(target.elts, node.value.elts)
        else:
            yield target, node.value


def collect_writes(sources=None):
    """({value: [where]}, {file: dynamic count}) over the app's non-test source."""
    sources = list(sources if sources is not None else _sources())
    consts = _module_constants(tree for _, tree in sources)
    literal, dynamic = {}, {}

    def record(rel, node, line):
        vals, dyn = _values(node, consts)
        for v in vals:
            literal.setdefault(v, []).append(f'{rel}:{line}')
        if dyn:
            dynamic[rel] = dynamic.get(rel, 0) + 1

    for rel, tree in sources:
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target, value in _assigned_pairs(node):
                    if isinstance(target, ast.Attribute) and target.attr == 'vision_error':
                        record(rel, value, node.lineno)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr in _WRITING_CALLS:
                for kw in node.keywords:
                    if kw.arg == 'vision_error':
                        record(rel, kw.value, node.lineno)
            elif isinstance(node, ast.Dict) and rel in RESULT_DICT_MODULES:
                for key, value in zip(node.keys, node.values):
                    if isinstance(key, ast.Constant) and key.value == 'error':
                        vals, _ = _values(value, consts)    # a call / variable here is the dynamic Vision text
                        for v in vals:
                            literal.setdefault(v, []).append(f'{rel}:{value.lineno}')
        if rel == 'vision/ocr.py' and 'why[0]' in (ROOT / rel).read_text(encoding='utf-8'):
            for code in PDF_CODES:     # ocr.extract_mykad answers the closed PDF reason as its error (``why[0]``)
                literal.setdefault(code, []).append(f'{rel}:why[0]')
    return literal, dynamic


def problems(literal, dynamic, listed=STUDENT_VISION_ERRORS):
    out = []
    for value, where in sorted(literal.items()):
        if value not in listed and value not in MAPS_TO_READ_ERROR:
            out.append(f'{value!r} is written ({", ".join(where)}) but is neither on STUDENT_VISION_ERRORS nor on '
                       f'MAPS_TO_READ_ERROR: the student would be served read_error')
    for value in sorted(listed - set(literal) - KEPT_FOR_OLD_ROWS):
        out.append(f'{value!r} is on STUDENT_VISION_ERRORS but no code writes it and it is not on KEPT_FOR_OLD_ROWS')
    for rel, n in sorted(dynamic.items()):
        if DYNAMIC_WRITERS.get(rel) != n:
            out.append(f'{rel}: {n} writer(s) of a value the source does not show, listed {DYNAMIC_WRITERS.get(rel, 0)}')
    for rel in sorted(set(DYNAMIC_WRITERS) - set(dynamic)):
        out.append(f'{rel} is on DYNAMIC_WRITERS but no longer has such a writer')
    return out


class StudentVisionErrorsGuardTests(SimpleTestCase):
    def test_every_written_value_is_listed_and_every_entry_is_written_or_kept(self):
        literal, dynamic = collect_writes()
        self.assertEqual(problems(literal, dynamic), [])

    def test_the_scan_sees_the_known_writers(self):
        # A scan that silently finds nothing would pass the test above: pin what it must find.
        literal, _ = collect_writes()
        for value in ('no text read', 'reprocess_attempted', 'reprocess_failed', 'empty image', 'no image',
                      'Bad image data.', 'could not fetch image', 'AI module not installed', *PDF_CODES):
            self.assertIn(value, literal)

    def test_exception_lists_are_honest(self):
        literal, _ = collect_writes()
        self.assertTrue(KEPT_FOR_OLD_ROWS <= STUDENT_VISION_ERRORS)       # kept entries really are on the list
        self.assertFalse(KEPT_FOR_OLD_ROWS & set(literal))                # ...and one that is written leaves the list
        self.assertFalse(MAPS_TO_READ_ERROR & STUDENT_VISION_ERRORS)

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
