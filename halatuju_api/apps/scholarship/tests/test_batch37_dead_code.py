"""Batch 37: five functions that nothing called (and no test used) are gone, and stay gone.

Each was found by counting every use of its name across the API source and tests: one hit, its own
`def`. A name coming back as a definition would mean dead code has been re-added; if a name is
wanted again, give it a caller and a test and remove it from this list."""
import ast
from pathlib import Path

from django.test import SimpleTestCase

SCHOLARSHIP = Path(__file__).resolve().parents[1]

DELETED = {
    'apply_copy.py': 'is_configured',
    'optional_asks.py': 'is_optional',
    'partner_comms.py': 'template_state',
    'scheduling.py': '_reviewer_phone',
    'eval/offer_s4_dry_run.py': 's4_fields',
}


def _top_level_names(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    return {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}


class DeadCodeStaysGone(SimpleTestCase):
    def test_the_five_dead_functions_are_not_defined(self):
        back = [f'{rel}:{name}' for rel, name in DELETED.items()
                if name in _top_level_names(SCHOLARSHIP / rel)]
        self.assertEqual(back, [], 'dead code is defined again')

    def test_the_walker_sees_a_definition(self):
        # Positive control: the check can fail. `is_declinable` is live in the same module.
        self.assertIn('is_declinable', _top_level_names(SCHOLARSHIP / 'optional_asks.py'))
