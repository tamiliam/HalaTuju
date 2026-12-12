"""Income card points: the Income weights and the route choice of key document v1.2 (request #90 P2f2),
halatuju_api/docs/card-points-system.html, section "Income". LIVE since P2f2c: the Income band
(``verdict_income_salary.place_income_card``), on the entries ``card_chips_income.income_card_input`` builds. The
consent gate does not call this module.

Pure, like ``card_points``: it reads chip rows (``(key, status, reason, capped)``, the chip modules' row
shape) handed in, and numbers. No database, no storage, no AI call, no chip-module import.

The rules (key document v1.2):

- Weights. STR: Type 2, Status 2, Year 1 (row key ``current``); its Name and IC No show and score 0.
  Payslip or EPF: Type 2, Date 1 (Name and IC No score 0). Support document: Type 2 (Name and IC No
  score 0). Parent IC: Type 2, Name 1, IC No 1; when the income document prints no IC number (the IC No
  row grey ``not_printed``) Name takes 2. Relationship, one derived chip per earner: the paper's Type 2
  plus Relationship 2 (birth certificate, guardianship letter), or Relationship 2 alone (the father's name
  link). A brother's or sister's name link scores 0. Within limit (salary routes, once per household) 2.
- A chip costs green / grey 0, amber its weight, red 3 x its weight (``card_points.chip_cost``). A missing
  or wholly unreadable must-have document counts as every chip red.
- The route with fewer points wins (principle 7); never a sum of routes. STR is the special route, the
  salary route the fallback (owner ruling): a salary route whose amounts go over the B40 line is Rule
  not met, but it never overrides an STR route that is not red.
- Never a false Certain (lead ruling, P2f2): a weighted chip that is grey because it was NOT COMPARED yet
  (``not_compared`` / ``no_ref``, e.g. the parent IC against a support letter, a tie the engine does not
  serve yet) holds the card at Probable at best. "Waiting" (``pending``) is the display flag only.
"""
from __future__ import annotations

from .card_points import chip_cost, points_band
from .fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET

#: The weight of each chip key per income track (the chip modules' officer row keys).
WEIGHTS = {
    'str': {'type': 2, 'status': 2, 'current': 1},
    'income_proof': {'type': 2, 'date': 1},                 # payslip, EPF, pension statement
    'support_doc': {'type': 2},
    'parent_ic': {'type': 2, 'name': 1, 'ic_no': 1},
    'relationship': {'type': 2, 'relationship': 2},          # birth certificate / guardianship letter
    'name_link': {'relationship': 2},                        # the father's name inside the student's name
    'sibling_link': {},                                      # shows, scores 0 (owner "1a")
    'within_limit': {'withinLimit': 2},
}
TRACKS = tuple(WEIGHTS)

NOT_PRINTED = 'not_printed'
#: Grey reasons that mean "not compared yet": the chip could cost points once compared, so it is never
#: read as a clean 0 (the card is held at Probable at best).
NOT_COMPARED = frozenset({'not_compared', 'no_ref'})
WAITING = 'pending'


def effective_weights(rows, track: str) -> dict:
    """The track's weights for THESE rows. On the parent IC, Name carries the whole tie (Name 2) only when
    the income document prints no IC number (IC No grey ``not_printed``). A grey IC No for any other
    reason (not compared, still being read) does NOT move its weight."""
    weights = dict(WEIGHTS[track])
    if track == 'parent_ic':
        ic = next((r for r in rows if r[0] == 'ic_no'), None)
        if ic is not None and ic[1] == 'unknown' and len(ic) > 2 and ic[2] == NOT_PRINTED:
            weights['name'] += weights.pop('ic_no')
    return weights


def doc_points(rows, track: str) -> int:
    weights = effective_weights(rows, track)
    return sum(chip_cost(r[1], weights.get(r[0], 0)) for r in rows)


def missing_points(track: str) -> int:
    """A missing or wholly unreadable must-have document: every chip red."""
    return sum(3 * w for w in WEIGHTS[track].values())


def entry_points(entry: dict) -> int:
    """One entry ``{'track', 'rows', 'missing'}``: its points."""
    if entry.get('missing'):
        return missing_points(entry['track'])
    return doc_points(entry.get('rows') or (), entry['track'])


def _weighted_rows(entry):
    if entry.get('missing'):
        return []
    weights = effective_weights(entry.get('rows') or (), entry['track'])
    return [r for r in (entry.get('rows') or ()) if weights.get(r[0], 0) > 0]


def entry_not_compared(entry: dict) -> bool:
    """True when a weighted chip of the entry is grey because it was not compared yet."""
    return any(r[1] == 'unknown' and len(r) > 2 and r[2] in NOT_COMPARED for r in _weighted_rows(entry))


def entry_waiting(entry: dict) -> bool:
    return bool(entry.get('waiting')) or any(
        r[1] == 'unknown' and len(r) > 2 and r[2] == WAITING for r in _weighted_rows(entry))


def choice_entries(choice: dict) -> list:
    """One paper and the entries read against that very paper (``with``: the earner's IC and Relationship)."""
    return [choice] + list(choice.get('with') or ())


def chosen_entry(entry: dict) -> dict:
    """An entry, or for ``{'any_of': [entry, ...]}`` (one is enough: the payslip OR the EPF statement of
    one earner, key document "Route 2 · optional: the other one ... used only when it scores better") the
    choice with fewer points. The adapter hands them all in, so the choice is scored here. A choice is
    scored WITH the entries read against it (``choice_entries``): a fresh EPF statement in another person's
    name never borrows the IC that matches the old payslip. On a tie, a paper fully compared and read goes
    before one that is not; then the first."""
    choices = [e for e in (entry.get('any_of') or ()) if e]
    if not choices:
        return entry

    def key(choice):
        entries = choice_entries(choice)
        return (sum(entry_points(e) for e in entries),
                any(entry_not_compared(e) or entry_waiting(e) for e in entries))
    return min(choices, key=key)


def scored_entries(route: dict) -> list:
    """The entries the route is scored on: every ``any_of`` settled, its ``with`` entries laid out."""
    return [e for entry in (route.get('entries') or ()) for e in choice_entries(chosen_entry(entry))]


def route_score(route: dict) -> dict:
    """One route ``{'kind': 'str' | 'salary', 'entries': [...], 'over_limit': bool}``: its points, its band
    on its own, and its flags. ``over_limit`` (salary routes: the household sum read over the B40 line,
    ``doc_chips_income.v11_within_limit``) makes the route Rule not met whatever its points. An entry may
    be ``{'any_of': [...]}`` (``chosen_entry``)."""
    entries = scored_entries(route)
    points = sum(entry_points(e) for e in entries)
    rule = bool(route.get('over_limit'))
    not_compared = any(entry_not_compared(e) for e in entries)
    band = RULE_NOT_MET if rule else points_band(points)
    if band == CERTAIN and not_compared:
        band = PROBABLE
    return {'kind': route.get('kind', ''), 'points': points, 'band': band, 'rule_not_met': rule,
            'not_compared': not_compared, 'waiting': any(entry_waiting(e) for e in entries)}


def _red(score) -> bool:
    return score['rule_not_met'] or score['points'] >= 6


def choose_route(scores):
    """The route the card takes (principle 7 + the owner's STR ruling): of the routes that are not Rule not
    met, the one with fewer points (an STR route wins a tie: it is the special route). When every such
    route is red (Can't verify) and a salary route shows the household over the line, the card is Rule
    not met (what the documents show). Otherwise the fewest points."""
    def key(s):
        return (s['points'], 0 if s['kind'] == 'str' else 1)
    clean = [s for s in scores if not s['rule_not_met']]
    best = min(clean, key=key) if clean else None
    if best is not None and not _red(best):
        return best
    ruled = [s for s in scores if s['rule_not_met']]
    if ruled:
        return min(ruled, key=key)
    return best


def income_card_score(routes):
    """``{'points', 'band', 'waiting', 'route', 'not_compared'}`` of the Income card, or None when there is
    no route at all (the card is not asked for). ``routes``: see ``route_score``. ``waiting`` is the display
    flag (ruling Q4), never a band."""
    scores = [route_score(r) for r in (routes or ()) if r and r.get('entries')]
    if not scores:
        return None
    chosen = choose_route(scores)
    return {'points': chosen['points'], 'band': chosen['band'], 'waiting': chosen['waiting'],
            'route': chosen['kind'], 'not_compared': chosen['not_compared']}
