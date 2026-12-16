"""TD-1047: every coach code the live coach can give is known to the replay vocabulary
(``eval/replay/vocab_engine.py``), so a replay or lens run passes it as written instead of hashing it.
The codes are read from the coach itself: the keys of the verdict guidance and fix-hint tables in
``help_engine`` and every verdict string ``income_engine.advice`` returns. A new code added there later fails
here until the vocabulary is reviewed. No database, no network, no personal data."""
import ast

from django.test import SimpleTestCase

from apps.scholarship import help_engine
from apps.scholarship.eval.replay import scrub, vocab  # noqa: F401 - registers the vocabulary
from apps.scholarship.income_engine import advice


def _literals(node):
    """String literals a return hands back directly (also through ``a or b`` and ``x if c else y``), not the ones
    used inside a call such as ``chk.get('not_own')``."""
    if isinstance(node, ast.Constant):
        return {node.value} if isinstance(node.value, str) and node.value else set()
    if isinstance(node, ast.BoolOp):
        return set().union(*(_literals(v) for v in node.values))
    if isinstance(node, ast.IfExp):
        return _literals(node.body) | _literals(node.orelse)
    return set()


def _advice_verdicts():
    """Verdict strings returned by the coach's income advice functions."""
    with open(advice.__file__, encoding='utf-8') as fh:
        tree = ast.parse(fh.read())
    out = set()
    for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
               and n.name in ('income_cluster_advice', '_bc_not_own')):
        for ret in (r for r in ast.walk(fn) if isinstance(r, ast.Return)):
            out |= _literals(ret.value)
    return out


class EveryCoachCodeIsKnownToTheReplayVocabulary(SimpleTestCase):
    def test_the_new_birth_certificate_code_is_known(self):
        self.assertTrue(scrub.is_code('bc_not_own'))
        self.assertEqual(scrub.scrub({'params': {'verdict': 'bc_not_own'}})['params'], {'verdict': 'bc_not_own'})

    def test_every_verdict_guidance_and_fix_hint_key_is_known(self):
        codes = set(help_engine.VERDICT_GUIDANCE) | set(help_engine.VERDICT_FIX_HINT)
        self.assertIn('bc_not_own', codes)
        self.assertEqual(sorted(c for c in codes if not scrub.is_code(c)), [])

    def test_every_income_advice_verdict_is_known(self):
        codes = _advice_verdicts()
        self.assertIn('bc_not_own', codes)
        self.assertEqual(sorted(c for c in codes if not scrub.is_code(c)), [])
