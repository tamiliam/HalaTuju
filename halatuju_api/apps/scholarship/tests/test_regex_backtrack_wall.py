"""TD-700: a catastrophic regex backtrack inside ONE `re` call is caught by a bounded wall-clock limit.

The work-counted timing tests (`_timing.calls()`) count Python and C function calls, so a single `re` call that
backtracks for minutes is counted as one call and passes until the 60 s backstop. `re` cannot be interrupted from
inside the same thread, so a test cannot time it after the fact: this one runs every module-level regex of the
`pdf_*` modules in a CHILD process against adversarial input of a bounded size (`SIZE` bytes), and fails when the
child has not finished inside `WALL_BACKSTOP_S` (a hang, never a slow machine: the shared backstop, not a tight
limit). This is a wider safety net on the PDF guards; it is NOT the TD-700 target, which is the offer-letter and
session-year reader patterns that the `calls()` / `assert_linear` tests time (not scanned here: document-reading
code). The runner takes any pattern list, so the fail proof is the same runner given a synthetic `(a+)+$`.
"""
import glob
import importlib
import os
import re
import subprocess
import sys

from django.test import SimpleTestCase

from apps.scholarship.tests._timing import WALL_BACKSTOP_S

#: Bytes per adversarial input. Quadratic work on this is tens of milliseconds; exponential work never ends.
SIZE = 1500

_CHILD = r'''
import json, re, sys
data = json.loads(sys.stdin.read())
size = data["size"]
runs = [b" ", b"\x00", b"\r\n", b"0", b"9", b"1 0 ", b"0 0 obj ", b"/", b"/A", b"#", b"#4", b"<", b"<<", b"(",
        b"%", b"x", b"A", b"R ", b"0000000000 00000 n \n", b"/A#", b"[", b"1 0 R "]
tails = [b"", b"Z", b"\x00Z", b"obj", b"endobj"]
for pattern, flags, is_bytes in data["patterns"]:
    rx = re.compile(pattern.encode("latin-1") if is_bytes else pattern, flags)
    for run in runs:
        body = (run * (size // len(run) + 1))[:size]
        for head in (b"", b"xref\n0 1\n", b"1 0 obj"):
            for tail in tails:
                blob = head + body + tail
                rx.search(blob if is_bytes else blob.decode("latin-1"))
print("done")
'''


def module_patterns(names):
    """Every compiled regex bound at module level (also inside a tuple or list) in the named modules."""
    found = []
    for name in names:
        mod = importlib.import_module('apps.scholarship.' + name)
        for value in vars(mod).values():
            for item in (value if isinstance(value, (tuple, list)) else [value]):
                if isinstance(item, re.Pattern):
                    found.append((name, item))
    return found


def run_child(patterns, size=SIZE, timeout=WALL_BACKSTOP_S):
    """True when the child ran every pattern over every adversarial input inside ``timeout``; False on a hang."""
    import json
    payload = json.dumps({'size': size, 'patterns': [
        [p.pattern.decode('latin-1') if isinstance(p.pattern, bytes) else p.pattern, p.flags & ~re.UNICODE,
         isinstance(p.pattern, bytes)] for p in patterns]})
    try:
        out = subprocess.run([sys.executable, '-c', _CHILD], input=payload, capture_output=True, text=True,
                             timeout=timeout)
    except subprocess.TimeoutExpired:
        return False
    return out.returncode == 0 and out.stdout.strip() == 'done'


class RegexBacktrackWallTests(SimpleTestCase):
    def test_the_pdf_guard_regexes_do_not_backtrack_catastrophically(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        names = sorted(os.path.basename(f)[:-3] for f in glob.glob(os.path.join(here, 'pdf_*.py')))
        found = module_patterns(names)
        self.assertGreater(len(found), 40, 'the scan found too few regexes to mean anything')
        self.assertTrue(run_child([p for _n, p in found]),
                        'a pdf_* regex did not finish on %d bytes of adversarial input inside %s s'
                        % (SIZE, WALL_BACKSTOP_S))

    def test_a_backtracking_pattern_is_caught_by_the_same_runner(self):
        # The runner's own proof, kept fast: the same child and the same adversarial shapes, but a 2 s limit and a
        # synthetic exponential pattern. `(?:x+)+$` on a run of 'x' ending in a non-match does not finish.
        evil = re.compile(rb'(?:x+)+$')
        self.assertFalse(run_child([evil], size=60, timeout=2.0))
        self.assertTrue(run_child([re.compile(rb'x+$')], size=60, timeout=WALL_BACKSTOP_S))
