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
- Before submit (Check 1, owner ruling 2026-12-12) the adapter hands in one salary route PER earner
  (``earner`` on the route): one earner's minimum papers are enough, and nobody is added up. ``_best_earner``
  takes one of them first; then the rules above apply, unchanged. After submit there is one household route.
- A route that rests on an informal amount is Probable at best (``income_informal_cap``, owner ruling #374).
"""
from __future__ import annotations

from .card_points import chip_cost, points_band
from .fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET
from .income_informal_cap import formal_choices, informal_members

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
#: The income papers. A route ``has_proof`` when one is on file and its earner is known.
INCOME_PAPERS = frozenset({'str', 'income_proof', 'support_doc'})

NOT_PRINTED = 'not_printed'
#: Grey reasons that mean "not compared yet": the chip could cost points once compared, so it is never
#: read as a clean 0 (the card is held at Probable at best).
NOT_COMPARED = frozenset({'not_compared', 'no_ref'})
WAITING = 'pending'
_NOT_THE_EARNERS = frozenset({'birth_certificate', 'within_limit'})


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
    """The entries the route is scored on: every ``any_of`` settled, its ``with`` entries laid out. When the
    fewest points rest on an informal paper (held at Probable) and the formal papers alone are Certain, the
    formal ones are scored: extra proof can only help (key document line 92)."""
    def laid_out(entries):
        return [e for entry in entries for e in choice_entries(chosen_entry(entry))]
    entries = list(route.get('entries') or ())
    fewest = laid_out(entries)
    if informal_members(fewest):
        formal = laid_out(formal_choices(e) for e in entries)
        if _entries_band(formal) == CERTAIN:
            return formal
    return fewest


def _entries_band(entries) -> str:
    """The band of scored entries on their points, held at Probable when a chip was not compared or the
    amount is informal."""
    band = points_band(sum(entry_points(e) for e in entries))
    if band == CERTAIN and (any(entry_not_compared(e) for e in entries) or informal_members(entries)):
        return PROBABLE
    return band


def route_score(route: dict) -> dict:
    """One route ``{'kind': 'str' | 'salary', 'entries': [...], 'over_limit': bool}``: its points, its band
    on its own, and its flags. ``over_limit`` (salary routes: the household sum read over the B40 line,
    ``doc_chips_income.v11_within_limit``) makes the route Rule not met whatever its points. An entry may
    be ``{'any_of': [...]}`` (``chosen_entry``). ``earner``: whose own route it is (before submit), else ''.
    ``own_papers``: a paper of the earner is on file; the student's birth certificate is nobody's own."""
    entries = scored_entries(route)
    points = sum(entry_points(e) for e in entries)
    rule = bool(route.get('over_limit'))
    return {'kind': route.get('kind', ''), 'points': points, 'rule_not_met': rule,
            'band': RULE_NOT_MET if rule else _entries_band(entries),
            'not_compared': any(entry_not_compared(e) for e in entries),
            'waiting': any(entry_waiting(e) for e in entries), 'informal': informal_members(entries),
            'has_proof': any(e['track'] in INCOME_PAPERS and e.get('member') and not e.get('missing')
                             for e in entries),
            'earner': route.get('earner') or '',
            'own_papers': any(not e.get('missing') and e.get('doc') not in _NOT_THE_EARNERS for e in entries)}


def _red(score) -> bool:
    return score['rule_not_met'] or score['points'] >= 6


SIBLINGS = ('brother', 'sister')


def no_sibling_rescue(scores) -> list:
    """Before submit: a brother or sister never rescues a father, mother or guardian who is over the line, so
    their routes go. Only another of those three can (ruling n2 speaks of the other parent; a sibling's link is
    never checked, weight 0). One rule for the card and for the hold on an IC of ours (``income_gate``)."""
    if any(s['rule_not_met'] and s['earner'] not in SIBLINGS for s in scores):
        return [s for s in scores if s['earner'] not in SIBLINGS]
    return list(scores)


def _best_earner(scores):
    """The earner the card follows before submit (owner ruling 2026-12-12: "it's either or"). In order: a read
    route that passes; one that only waits for a document being read; an earner with an income paper and a fault
    that can be fixed; one with an income paper over the line; an earner with only an IC or a guardianship letter
    (lead ruling 2026-12-12), the same two steps; then those who sent nothing (over the line on a typed amount
    first: that is what is known). Among equals: Certain, the fewest points, the order handed in. Those who sent
    nothing are not told apart by points."""
    scores = no_sibling_rescue(scores)

    def key(s):
        if not _red(s):
            rank = 1 if s['waiting'] else 0
        elif s['own_papers']:
            rank = (2 if s['has_proof'] else 4) + bool(s['rule_not_met'])
        else:
            return (6 if s['rule_not_met'] else 7, False, 0)
        return (rank, s['band'] != CERTAIN, s['points'])
    return min(scores, key=key)


def choose_route(scores):
    """The route the card takes (principle 7 + the owner's STR ruling): of the routes that are not Rule not
    met, the one with fewer points (an STR route wins a tie: it is the special route); a Certain route goes
    before one held at Probable, whose points can be fewer. When every such
    route is red (Can't verify) and a salary route shows the household over the line, the card is Rule
    not met (what the documents show). Otherwise the fewest points. Routes of one earner each are settled
    first (``_best_earner``). A route that still waits for a document being read is not complete: it never goes before one
    that passes with every paper read, an STR or an earner's, before submit or after (key document lines 422 and
    428; lead ruling 2026-12-12, both ways since review round 1)."""
    earners = [s for s in scores if s.get('earner')]
    if earners:
        scores = [s for s in scores if not s.get('earner')] + [_best_earner(earners)]
    if any(not _red(s) and not s['waiting'] for s in scores):
        scores = [s for s in scores if _red(s) or not s['waiting']]

    def key(s):
        return (s['band'] != CERTAIN, s['points'], 0 if s['kind'] == 'str' else 1)
    clean = [s for s in scores if not s['rule_not_met']]
    best = min(clean, key=key) if clean else None
    if best is not None and not _red(best):
        return best
    ruled = [s for s in scores if s['rule_not_met']]
    if ruled:
        return min(ruled, key=key)
    return best


def income_route(routes) -> dict | None:
    """The route the Income card scored on (``choose_route``), each ``any_of`` entry
    resolved to the one it scored."""
    pairs = [(route_score(r), r) for r in (routes or ()) if r and r.get('entries')]
    if not pairs:
        return None
    chosen = choose_route([s for s, _r in pairs])
    route = next(r for s, r in pairs if s is chosen)
    return dict(route, entries=scored_entries(route))


def income_card_score(routes):
    """``{'points', 'band', 'waiting', 'route', 'not_compared', 'informal', 'has_proof'}`` of the
    Income card, or None when there is no route at all (the card is not asked for). ``routes``: see
    ``route_score``. ``waiting`` is the display flag (ruling Q4), never a band. ``has_proof`` of an earner's
    own route is True when any earner's income paper is on file: the question whose income is answered."""
    scores = [route_score(r) for r in (routes or ()) if r and r.get('entries')]
    if not scores:
        return None
    chosen = choose_route(scores)
    has_proof = chosen['has_proof'] or bool(chosen['earner']) and any(s['has_proof'] for s in scores if s['earner'])
    return {'points': chosen['points'], 'band': chosen['band'], 'waiting': chosen['waiting'],
            'route': chosen['kind'], 'not_compared': chosen['not_compared'],
            'informal': chosen['informal'], 'has_proof': has_proof}
