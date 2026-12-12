"""Card points: the weights and the scale of key document v1.1 (request #90),
halatuju_api/docs/card-points-system.html. LIVE since P2b2: the verdict reads its bands for Identity,
Academic and Pathway (through ``card_chips.card_scores``, from ``verdict_ladder``); the band-shift report
(``management/commands/band_shift_report.py``) reads it too.

Pure: it reads chip rows (``(key, status, ...)`` tuples, the chip modules' row shape) and numbers, and
nothing else. No database, no storage, no AI call, no chip-module import (the rows are handed in).

The rules (key document v1.1):

- Each chip has a weight: 2 = the card's own question or Type; 1 = a tie to the person or a supporting
  detail; 0 = not needed. The tie to the person is Name 1 + IC No 1, or Name 2 when no IC number is
  printed (the IC No chip grey, or not there).
- A chip costs: green / grey / hidden 0; amber its weight; red 3 x its weight.
- The total gives the band: 0-1 Certain, 2-3 Probable, 4-5 Unsure, 6 or more Can't verify. A rule that
  fails gives Rule not met, whatever the points.
- A missing (or wholly unreadable) must-have document counts as every chip red.
- Extra proof can only help: of several routes the card takes the one with fewer points.
- Identity, Academic and Pathway only. Income comes in P2f.

"Waiting" (a document still being read) is a display word only (ruling Q4): it is carried beside the band
as a flag, never stored and never a band. The band stays inside ``fact_bands.BANDS``.
"""
from __future__ import annotations

from .fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET, UNSURE, UNVERIFIABLE

CARDS = ('identity', 'academic', 'pathway')

#: The weight of each chip key per document track. Keys are the chip modules' row keys (the officer
#: keys): the IC and the offer letter use 'ic_no', the academic rows use 'ic'; Course is 'pathway';
#: Qualification is 'kind'. A key not listed weighs 0 (Year, Subjects on higher results, Reporting date).
WEIGHTS = {
    'ic': {'type': 2, 'name': 1, 'ic_no': 1},
    'spm_slip': {'type': 2, 'results': 2, 'subjects': 1, 'name': 1, 'ic': 1},
    'stpm': {'type': 2, 'kind': 1, 'cgpa': 1, 'results': 1, 'name': 1, 'ic': 1},
    'higher': {'type': 2, 'kind': 1, 'cgpa': 2, 'name': 1, 'ic': 1},       # Matric, Asasi, Diploma
    'offer': {'type': 2, 'pathway': 2, 'name': 1, 'ic_no': 1, 'reportingDate': 0},
}

#: What a chip of weight w costs, by its status word: amber w, red 3w, green / grey 0.
COST_FACTOR = {'verified': 0, 'unknown': 0, 'partial': 1, 'not': 3}
_IC_KEYS = ('ic_no', 'ic')


def points_band(points: int) -> str:
    """The band of a points total: 0-1 Certain, 2-3 Probable, 4-5 Unsure, 6+ Can't verify."""
    if points <= 1:
        return CERTAIN
    if points <= 3:
        return PROBABLE
    if points <= 5:
        return UNSURE
    return UNVERIFIABLE


def chip_cost(status, weight: int) -> int:
    """One chip's points: an unknown status word costs nothing (grey)."""
    return COST_FACTOR.get(status, 0) * weight


def effective_weights(rows, track: str) -> dict:
    """The track's weights for THESE rows: when the IC No chip is grey or not there (no IC number printed
    or read), Name carries the whole tie (Name 1 + IC No 1 becomes Name 2)."""
    weights = dict(WEIGHTS[track])
    status = {r[0]: r[1] for r in rows}
    ic_key = next((k for k in _IC_KEYS if k in weights), None)
    if ic_key and 'name' in weights and status.get(ic_key, 'unknown') == 'unknown':
        weights['name'] += weights.pop(ic_key)
    return weights


def doc_points(rows, track: str) -> int:
    """The points of one document's chip rows on its track."""
    weights = effective_weights(rows, track)
    return sum(chip_cost(r[1], weights.get(r[0], 0)) for r in rows)


def missing_points(track: str) -> int:
    """A missing or wholly unreadable must-have document: every chip red."""
    return sum(3 * w for w in WEIGHTS[track].values())


def entry_points(entry: dict) -> int:
    """One document entry ``{'track', 'rows', 'missing'}``: its points."""
    if entry.get('missing'):
        return missing_points(entry['track'])
    return doc_points(entry.get('rows') or (), entry['track'])


def route_points(entries) -> int:
    """A route's points: the documents it needs, added up."""
    return sum(entry_points(e) for e in entries)


def card_score(routes, *, rule_not_met: bool = False, waiting: bool = False):
    """``{'points', 'band', 'waiting'}`` of a card, or None when the card has no route (not asked for).

    ``routes`` is a list of routes, each a list of document entries; the card takes the route with fewer
    points. ``rule_not_met`` (a rule failed on what the document shows) gives Rule not met whatever the
    points. ``waiting`` is the display flag (ruling Q4), never a band."""
    routes = [r for r in (routes or ()) if r]
    if not routes:
        return None
    points = min(route_points(r) for r in routes)
    band = RULE_NOT_MET if rule_not_met else points_band(points)
    return {'points': points, 'band': band, 'waiting': bool(waiting)}
