"""TD-1163: every reason code the slip IC code writes, and the record keys it stores, are known to the replay
vocabulary (``eval/replay/vocab_engine.py``), so the replay scrubber passes them as written instead of hashing
them. The reasons are read from the source of ``slip_ic_match`` (every string returned), so a new reason added
there later fails here until the vocabulary is reviewed. No database, no network, no personal data."""
import ast

from django.test import SimpleTestCase

from apps.scholarship import slip_ic, slip_ic_match
from apps.scholarship.doc_chips_academic import SLIP_IC_NOT_CAPTURED
from apps.scholarship.eval.replay import scrub, vocab  # noqa: F401 - registers the vocabulary


def _returned_strings(module):
    """Every string constant inside a ``return`` statement of ``module``'s source."""
    with open(module.__file__, encoding='utf-8') as fh:
        tree = ast.parse(fh.read())
    return {c.value for r in ast.walk(tree) if isinstance(r, ast.Return) and r.value is not None
            for c in ast.walk(r.value) if isinstance(c, ast.Constant) and isinstance(c.value, str)}


class TheSlipICCodesAreKnownToTheReplayVocabulary(SimpleTestCase):
    def test_every_reason_slip_ic_colour_returns_is_known(self):
        reasons = _returned_strings(slip_ic_match) - {slip_ic_match.GREEN, slip_ic_match.GREY, slip_ic_match.RED}
        self.assertTrue({'not_stamped', 'no_ic', 'no_ref', 'not_whole', 'match', 'one_digit', 'mismatch',
                         'only_differs'} <= reasons, sorted(reasons))
        self.assertEqual(sorted(r for r in reasons if not scrub.is_code(r)), [])

    def test_the_chip_reason_and_the_record_keys_are_known(self):
        for code in (SLIP_IC_NOT_CAPTURED, slip_ic.STAMP_KEY, slip_ic.SOURCE_KEY, *slip_ic_match.slip_ic_status({}, '')):
            with self.subTest(code):
                self.assertTrue(scrub.is_code(code), code)

    def test_they_leave_the_scrubber_as_written(self):
        record = {slip_ic.STAMP_KEY: 'x', slip_ic.SOURCE_KEY: 'x', 'nric_reason': 'only_differs',
                  'reason': SLIP_IC_NOT_CAPTURED}
        out = scrub.scrub({'params': record})['params']
        self.assertEqual(sorted(out), sorted(record))
        self.assertEqual((out['nric_reason'], out['reason']), ('only_differs', SLIP_IC_NOT_CAPTURED))


class TheOlderICNotPrintedReasonIsKnown(SimpleTestCase):
    """TD-1208: ``not_printed`` (``card_points.IC_NOT_PRINTED_REASONS``) passes the scrubber as written."""

    def test_every_not_printed_reason_is_known(self):
        from apps.scholarship.card_points import IC_NOT_PRINTED_REASONS
        self.assertIn('not_printed', IC_NOT_PRINTED_REASONS)
        for code in IC_NOT_PRINTED_REASONS:
            with self.subTest(code):
                self.assertTrue(scrub.is_code(code), code)

    def test_it_leaves_the_scrubber_as_written(self):
        out = scrub.scrub({'params': {'reason': 'not_printed'}})['params']
        self.assertEqual(out, {'reason': 'not_printed'})
