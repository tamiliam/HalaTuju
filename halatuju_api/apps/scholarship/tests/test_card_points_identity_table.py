"""The Identity card's 27-row table of key document v1.1 (request #90), halatuju_api/docs/card-points-system.html.

Each row (Name, IC No, Type) is fed through the real Identity scoring path (``card_points.card_score`` on one
``ic`` track entry) and the band is asserted against the LITERAL band of the key document's table: never
worked out here with the engine's own formula. g = green ('verified'), a = amber ('partial'), r = red ('not').
Weights Name 1, IC No 1, Type 2; costs g 0, a 1, r 3 times the weight; 0-1 Certain, 2-3 Probable, 4-5 Unsure,
6+ Can't verify. The footer: no IC uploaded, or an IC that cannot be read, is Can't verify.
"""
import pytest

from apps.scholarship import card_points
from apps.scholarship.doc_chips_identity import v11_ic_rows
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, UNSURE, UNVERIFIABLE

_WORD = {'g': 'verified', 'a': 'partial', 'r': 'not'}

#: (Name, IC No, Type) -> points -> band, copied from the key document's table.
TABLE = [
    ('ggg', 0, CERTAIN), ('gag', 1, CERTAIN), ('agg', 1, CERTAIN),
    ('gga', 2, PROBABLE), ('aag', 2, PROBABLE), ('gaa', 3, PROBABLE), ('grg', 3, PROBABLE),
    ('aga', 3, PROBABLE), ('rgg', 3, PROBABLE),
    ('aaa', 4, UNSURE), ('arg', 4, UNSURE), ('rag', 4, UNSURE), ('gra', 5, UNSURE), ('rga', 5, UNSURE),
    ('ggr', 6, UNVERIFIABLE), ('ara', 6, UNVERIFIABLE), ('raa', 6, UNVERIFIABLE), ('rrg', 6, UNVERIFIABLE),
    ('gar', 7, UNVERIFIABLE), ('agr', 7, UNVERIFIABLE), ('aar', 8, UNVERIFIABLE), ('rra', 8, UNVERIFIABLE),
    ('grr', 9, UNVERIFIABLE), ('rgr', 9, UNVERIFIABLE), ('arr', 10, UNVERIFIABLE), ('rar', 10, UNVERIFIABLE),
    ('rrr', 12, UNVERIFIABLE),
]


def _identity(rows=None, missing=False):
    entry = {'track': 'ic', 'rows': rows or [], 'missing': missing, 'waiting': False}
    return card_points.card_score([[entry]])


def test_the_table_has_27_distinct_rows():
    assert len(TABLE) == 27 and len({code for code, _p, _b in TABLE}) == 27


@pytest.mark.parametrize('code,points,band', TABLE, ids=[row[0] for row in TABLE])
def test_identity_table_row(code, points, band):
    name, ic_no, typ = (_WORD[c] for c in code)
    score = _identity([('name', name, '', False), ('ic_no', ic_no, '', False), ('type', typ, '', False)])
    assert score['points'] == points
    assert score['band'] == band


def test_footer_no_ic_uploaded_is_cant_verify():
    assert _identity(missing=True)['band'] == UNVERIFIABLE


def test_footer_ic_that_cannot_be_read_is_cant_verify():
    """Both values unreadable on a read IC (the v1.1 IC rows make each red)."""
    payload = {'doc_type': 'ic', 'authenticity': None,
               'vision_name_verdict': 'unreadable', 'vision_nric_verdict': 'unreadable'}
    assert _identity(v11_ic_rows(payload))['band'] == UNVERIFIABLE
