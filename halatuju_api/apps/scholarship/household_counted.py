"""TD-1054: who the household-size ask counted, for its card. Display only.

The household-size confirm (``check2_confirms._sync_household_size_confirm``) tells the student
"you've described N people", but never said who those N are. This names them, by role only (no
names, no ICs), from the family list the server already holds.

It walks the same rule as ``income_engine.household._described_household_count`` (the student, each
parent with an in-household job, each ``other_family_members`` entry that is not deceased or not in
contact, plus ``family.siblings_at_home``) and adds up to it. That count is left exactly as it was:
nothing here feeds a count, a verdict, a band, a ruling or money. The card shows the list only when
it adds up to the N printed on the ask, so a later change to the count rule hides the list instead
of showing a wrong one (``tests/test_td1054_household_counted.py`` pins the two together).
"""
from .family import siblings_at_home
from .income_engine.household import _NOT_IN_HOUSEHOLD, _described_household_count
from .income_engine.occupation import _member_occupation

#: The ``other_family_members`` roles the card names; any other role reads 'other'.
_LISTED_ROLES = ('brother', 'sister', 'guardian')


def counted_people(application):
    """``[{'who', 'n'}]`` in card order: 'you', 'father', 'mother', 'brother', 'sister', 'guardian',
    'other', 'siblings' (the brothers and sisters at home). A role nobody fills is left out. The
    ``n`` values add up to ``_described_household_count``."""
    out = [{'who': 'you', 'n': 1}]
    for member in ('father', 'mother'):
        occ = _member_occupation(application, member)
        if occ and occ not in _NOT_IN_HOUSEHOLD:
            out.append({'who': member, 'n': 1})
    tally = {}
    for m in (getattr(application, 'other_family_members', None) or []):
        if isinstance(m, dict) and m.get('role') \
                and (m.get('occupation', '') or '').strip() not in _NOT_IN_HOUSEHOLD:
            who = m['role'] if m['role'] in _LISTED_ROLES else 'other'
            tally[who] = tally.get(who, 0) + 1
    out.extend({'who': who, 'n': tally[who]} for who in (*_LISTED_ROLES, 'other') if tally.get(who))
    siblings = siblings_at_home(application)
    if siblings:
        out.append({'who': 'siblings', 'n': siblings})
    return out


def counted_for_ask(item):
    """The ``counted`` list served on a household ask, or None. ``household_size_confirm`` (TD-1054):
    None for an ask with no whole ``described`` number, a family list that cannot be read, or a list
    that does not add up to the ask's ``described`` (the numbers moved since: the card then shows
    its numbers alone, as before). ``household_roster_undercount`` (TD-1310, "Who else lives in your
    household?"): that ask carries no params, so the list is checked against today's described count
    instead. None for any other code."""
    if item.code not in ('household_size_confirm', 'household_roster_undercount'):
        return None
    try:
        if item.code == 'household_roster_undercount':
            described = _described_household_count(item.application)
        else:
            params = item.params if isinstance(item.params, dict) else {}
            described = int(params.get('described'))
        people = counted_people(item.application)
    except (AttributeError, TypeError, ValueError):
        return None
    return people if sum(p['n'] for p in people) == described else None
