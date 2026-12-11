"""Owner decision idA (11 Dec, request #90): the IC No weight moves onto Name ONLY when no IC number is
printed (key document v1.1, "Name 2 when no IC number is printed"): the IC row absent, or grey with reason
'not_printed', ``SLIP_IC_NOT_CAPTURED`` or ``ISSUER_PRINTS_NO_IC``. A grey IC No that was simply not checked
yet keeps its own weight (Name amber costs 1, not 2). Pure: synthetic rows only.
"""
import unittest

from django.test import SimpleTestCase

from apps.scholarship import card_points as C
from apps.scholarship.fact_bands import CERTAIN, PROBABLE

G, A, R, N = 'verified', 'partial', 'not', 'unknown'


def _ic(name, ic_no=None, reason=''):
    rows = [('type', G, '', False), ('name', name, '', False)]
    if ic_no is not None:
        rows.append(('ic_no', ic_no, reason, False))
    return [[{'track': 'ic', 'rows': rows, 'missing': False}]]


class IdentityWeightMoveTests(SimpleTestCase):
    @unittest.expectedFailure       # live bug, fixed by the ID-fix commit (owner decision idA)
    def test_name_amber_with_an_unchecked_ic_no_is_certain(self):
        self.assertEqual(C.card_score(_ic(A, N))['band'], CERTAIN)

    @unittest.expectedFailure       # live bug, fixed by the ID-fix commit (owner decision idA)
    def test_name_red_with_an_unchecked_ic_no_is_probable(self):
        self.assertEqual(C.card_score(_ic(R, N))['band'], PROBABLE)

    def test_not_printed_still_moves_the_weight(self):
        self.assertEqual(C.card_score(_ic(A, N, 'not_printed'))['points'], 2)

    def test_no_ic_row_moves_the_weight(self):
        self.assertEqual(C.card_score(_ic(A))['points'], 2)
