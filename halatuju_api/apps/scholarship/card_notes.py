"""Card notes (request #90 P2c): the rows under the Identity, Academic and Pathway cards, key document v1.2
section "The note under the cards" (halatuju_api/docs/card-points-system.html).

- A Certain card has no row. Any other band has one row.
- "Found:" names each chip that cost points, with its points, biggest first (a missing document is one
  item that costs the whole document). Green and grey chips cost nothing and are not listed.
- Then "Needed:" when the card blocks consent, or "To make it Certain:" when it does not (a card that
  is not red, or any card after submit: nothing new blocks after submit).
- Rule not met names the rule that failed (``rule``) and the document that shows it (``needed``).

The API serves CODES only; the screens turn them into words (en first; Sol translates). No "you", no
internal words reach the student: the words are the frontend's (keys ``verdict.notes.*`` and
``scholarship.consent.card.*``, P2d).

The chips come from the ONE adapter (``card_chips``, ruling Q7) and the band from the verdict
(``verdict_ladder._set_card_band``), so a note never disagrees with its card. Income is not here (P2f2).
"""
from __future__ import annotations

from . import card_chips, card_points
from .card_blocks import card_block, verdict_card_scores, verdict_of
from .card_points import CARDS
from .document_snapshot import snapshot_unless_open
from .fact_bands import CERTAIN, RULE_NOT_MET

NEEDED = 'needed'
TO_CERTAIN = 'toCertain'

#: The document type each chip track reads (the slot the student sends again).
DOC_TYPE_OF_TRACK = {'ic': 'ic', 'spm_slip': 'results_slip', 'stpm': 'higher_results',
                     'higher': 'higher_results', 'offer': 'offer_letter'}
#: Chip status word -> the colour word the note serves.
_STATE = {'partial': 'amber', 'not': 'red'}
#: The chip reasons that mean "we could not read it" (a clearer copy is what is needed).
UNREADABLE_REASONS = frozenset({'not_readable', 'unreadable'})

#: The "what is needed" action of a document.
UPLOAD = 'upload'      # not on file
CLEARER = 'clearer'    # on file, cannot be read: a clearer copy of the same document
CHECK = 'check'        # on file, a chip does not match: the right document, or the entry fixed
ACADEMIC_RULE = 'academic_rule_not_met'


def _entry_found(entry) -> list:
    """The items of ONE document entry that cost points, each ``{doc, track, chip, state, reason,
    points}``. A missing document is one item (``chip`` None, state ``missing``); one on file that cannot
    be read at all costs the same but is state ``unreadable`` (a clearer copy, P2c review r1 finding 3); a
    document still being read gives none (it adds no points)."""
    track = entry['track']
    doc = DOC_TYPE_OF_TRACK.get(track, track)
    if entry.get('missing'):
        unreadable = bool(entry.get('unreadable'))
        return [{'doc': doc, 'track': track, 'chip': None, 'state': 'unreadable' if unreadable else 'missing',
                 'reason': 'unreadable' if unreadable else '', 'points': card_points.missing_points(track)}]
    rows = entry.get('rows') or ()
    weights = card_points.effective_weights(rows, track)
    out = []
    for r in rows:
        cost = card_points.chip_cost(r[1], weights.get(r[0], 0))
        if cost:
            out.append({'doc': doc, 'track': track, 'chip': r[0], 'state': _STATE.get(r[1], r[1]),
                        'reason': r[2] if len(r) > 2 and isinstance(r[2], str) else '', 'points': cost})
    return out


def _action(items) -> str:
    if any(i['state'] == 'missing' for i in items):
        return UPLOAD
    if items and all(i['reason'] in UNREADABLE_REASONS for i in items):
        return CLEARER
    return CHECK


def _best_route(routes):
    """The route the card scored on (fewer points; the first on a tie, as ``card_score``)."""
    routes = [r for r in (routes or ()) if r]
    return min(routes, key=card_points.route_points) if routes else []


def _rules(card, score, rule_codes) -> list:
    if score.get('band') != RULE_NOT_MET:
        return []
    if card == 'pathway':
        return sorted(set(rule_codes) & card_chips.PATHWAY_RULE_CODES)
    return [ACADEMIC_RULE] if card == 'academic' else []


def card_note(card, score, inp, rule_codes, *, submitted) -> dict | None:
    """ONE card's note row, or None for a Certain card."""
    if not score or score.get('band') == CERTAIN:
        return None
    route = _best_route((inp or {}).get('routes'))
    per_doc = [(e, _entry_found(e)) for e in route]
    found = sorted((i for _e, items in per_doc for i in items), key=lambda i: -i['points'])
    code = None if submitted else card_block(card, score)
    rules = _rules(card, score, rule_codes)
    needed = [{'doc': items[0]['doc'], 'action': _action(items)} for _e, items in per_doc if items]
    if rules and not needed:
        # Rule not met on a clean document: the document that shows the rule (the card's first).
        needed = [{'doc': DOC_TYPE_OF_TRACK.get(e['track'], e['track']), 'action': CHECK} for e in route[:1]]
    return {
        'card': card,
        'band': score['band'],
        'points': score.get('points'),
        'waiting': bool(score.get('waiting')),
        'blocks': code is not None,
        'blockCode': code,
        'found': found,
        'rules': rules,
        'kind': NEEDED if code is not None else TO_CERTAIN,
        'needed': needed,
    }


def card_notes(application, verdict=None) -> list:
    """The note rows of the application's Identity, Academic and Pathway cards, in card order (Certain
    cards have none). ``verdict``: the built verdict when the caller has it (the officer detail
    serializer's ``_cached_verdict``), else ``card_blocks.verdict_of``. Reads only: no storage, no
    network (the chips come from the stored reads)."""
    with snapshot_unless_open(application):
        verdict = verdict if verdict is not None else verdict_of(application)
        scores = {c: s for c, s in verdict_card_scores(verdict).items() if s.get('band') != CERTAIN}
        if not scores:
            return []
        rule_codes = card_chips.verdict_rule_codes(verdict)
        inputs = card_chips.card_inputs(application, rule_codes)
    submitted = getattr(application, 'profile_completed_at', None) is not None
    out = []
    for card in CARDS:
        row = card_note(card, scores.get(card), inputs.get(card), rule_codes, submitted=submitted)
        if row is not None:
            out.append(row)
    return out
