"""Why an Income card is not Certain, when the route builders left no reason (request #90 P2f2c, gap 4).

The card points band the route with the fewest points, also one nobody tapped, while the builders write the
reasons of the tapped route only. So a card could be Probable, or red, and say nothing. The reasons come off
the chips the score counted (the same chips the card note lists), biggest first, in the verdict's EXISTING
codes. A chip with no code of its own gives the officer's open line (``_income_open_item``); no new sentence.

They are for the officer's card only (lead ruling 2026-12-12): each carries ``CARD_ONLY``, and ``resolution``
raises no student ticket and no email for it.
"""
from __future__ import annotations

from .card_points_income import entry_points, income_route
from .verdict_engine import _income_open_item, _item

#: The item key that says "shown on the officer's card, never asked of the student".
CARD_ONLY = 'card_only'
_UNREADABLE = frozenset({'unreadable', 'not_readable'})
#: The paper -> (missing, unreadable, wrong kind, does not match).
_RELATIONSHIP = {
    'birth_certificate': ('birth_cert_missing', 'birth_cert_unreadable', 'birth_cert_not_genuine',
                          'birth_cert_mismatch'),
    'guardianship_letter': ('guardianship_letter_missing', 'guardianship_letter_unreadable',
                            'guardianship_letter_not_genuine', ''),
}
#: The codes that name the earner(s) they are about, as the builders raise them.
_NAMES_THE_EARNER = frozenset({'earner_ic_missing', 'earner_ic_unreadable', 'str_recipient_mismatch',
                               'father_patronymic_mismatch'})

#: Every code this module can raise (all are literals of the route builders too: ``test_verdict_item_i18n``).
CODES = (_NAMES_THE_EARNER | {'str_not_current'} | {c for row in _RELATIONSHIP.values() for c in row if c})


def _ic_code(entry, red, route_kind):
    if entry.get('missing'):
        return 'earner_ic_missing'
    if any(reason in _UNREADABLE for reason in red.values()):
        return 'earner_ic_unreadable'
    return 'str_recipient_mismatch' if route_kind == 'str' and {'name', 'ic_no'} & set(red) else ''


def _relationship_code(entry, red):
    if entry['track'] == 'name_link':
        return 'father_patronymic_mismatch' if red else ''
    missing, unreadable, wrong_kind, mismatch = _RELATIONSHIP.get(entry.get('doc'), ('',) * 4)
    if entry.get('missing'):
        return missing
    if any(reason in _UNREADABLE for reason in red.values()):
        return unreadable
    return wrong_kind if 'type' in red else mismatch if red else ''


def _reason(entry, route_kind):
    """``(code, params)`` of ONE scored entry that cost points; code '' when no existing code says it."""
    from .income_engine import STR_COACH_STATES
    rows = [(r[0], r[1], r[2] if len(r) > 2 else '') for r in entry.get('rows') or ()]
    red = {key: reason for key, status, reason in rows if status == 'not'}
    if entry['track'] == 'parent_ic':
        return _ic_code(entry, red, route_kind), {}
    if entry['track'] in ('relationship', 'name_link'):
        return _relationship_code(entry, red), {}
    if entry['track'] == 'str':
        state = next((reason for _k, status, reason in rows
                      if status in ('partial', 'not') and reason in STR_COACH_STATES), '')
        if state:
            return 'str_not_current', {'status': state}
        return ('str_recipient_mismatch' if set(red) - {'type', 'current'} else ''), {}
    return '', {}


def without_unjudged_father_link(application, items) -> list:
    """``items`` without "the father's name does not match" when, before submit, nobody can judge his name link
    (the student's name carries no father's name). The builders raise it off a birth certificate that names
    another child; his Relationship chip is grey then and costs nothing (owner ruling W1, 2026-12-13), so the
    reason goes too. Another member named on the same line stays. A clear mismatch, and every submitted case,
    keeps the line."""
    from .card_chips_income import before_submit
    from .income_engine import _member_ic_doc, father_relationship, student_name_for_link
    code = 'father_patronymic_mismatch'
    if not any(i['code'] == code for i in items) or not before_submit(application):
        return items
    name = (getattr(_member_ic_doc(application, 'father'), 'vision_name', '') or '').strip()
    if father_relationship(student_name_for_link(application), name) != 'unknown':
        return items
    out = []
    for item in items:
        if item['code'] == code:
            members = [m for m in item['params'].get('members') or () if m != 'father']
            if not members:
                continue
            item = dict(item, params=dict(item['params'], members=members))
        out.append(item)
    return out


def open_reasons(application, routes, waiting=False) -> list:
    """The unresolved items of a card that is not Certain and has none. Each code once, its earners joined. A
    card only ``waiting`` (a document still being read, no chip lost) has no reason yet: it says Waiting. Every
    item is marked ``CARD_ONLY``."""
    route = income_route(routes) or {'kind': '', 'entries': []}
    if waiting and not any(entry_points(e) for e in route['entries']):
        return []
    out = {}
    for entry in sorted(route['entries'], key=lambda e: -entry_points(e)):
        member = entry.get('member') or ''
        code, params = _reason(entry, route['kind']) if entry_points(entry) else ('', {})
        if not code or (code in _NAMES_THE_EARNER and not member):
            continue
        item = out.setdefault(code, _item(code, **params))
        if code in _NAMES_THE_EARNER:
            members = item['params'].setdefault('members', [])
            if member not in members:
                members.append(member)
    return [dict(item, **{CARD_ONLY: True}) for item in list(out.values()) or [_income_open_item(application)]]
