"""The informal-income cap: an income card whose chosen route rests on an INFORMAL amount is Probable at
best (owner ruling #374, 2026-10-27, ``income_declaration``: *"Even when it counts, a declared amount is
never Certain"*). Confirmed for the card points by the owner on 2026-12-12 (code i1); key document v1.3,
"Route 3: informal salary".

Read by ``card_chips_income`` (``flag``), ``card_points_income`` (``formal_choices``, ``informal_members``)
and ``verdict_income_salary`` / ``card_notes`` (``REASON``).

How it works. The adapter flags an entry with the earners whose amount is informal (``FLAG``): the income
paper itself (a support letter, an informal payslip) and the household Within limit sum (the amount it
counted). The points do not change; only a route that would be Certain is held. A route that does not need
the informal amount, such as a clean STR (key document line 604), is not flagged and stays Certain.
"""
from __future__ import annotations

FLAG = 'informal_amount'
#: The reason line, on the Income fact and on the note (the words exist in en / ms / ta).
REASON = 'income_declared_probable'


def flag(entry: dict, members) -> dict:
    return dict(entry, **{FLAG: list(members)}) if members else entry


def informal_members(entries) -> list:
    """The earners whose informal amount these scored entries rest on, each once."""
    return list(dict.fromkeys(m for e in entries for m in e.get(FLAG) or ()))


def formal_choices(entry: dict) -> dict:
    """The entry with only its formal papers to choose from; unchanged when it has no choice, or no
    formal paper."""
    formal = [c for c in entry.get('any_of') or () if c and not c.get(FLAG)]
    return dict(entry, any_of=formal) if formal else entry


def counts_informal_amount(application, member, source) -> bool:
    """True when the amount ``earner_monthly_income`` counted for this earner (``source``, its second
    answer) is informal: a declared amount, or the figure of a payslip that is itself informal."""
    if source.startswith('declared'):
        return True
    if source != 'salary':
        return False
    from .income_engine.freshness import slip_too_old_for_member
    from .income_declaration import is_informal
    from .income_engine import _cluster_docs
    from .income_engine.amounts import _doc_fields, _salary_monthly_amount
    for slip in _cluster_docs(application, member, 'salary_slip'):      # the payslip the amount came from
        if not slip_too_old_for_member(application, slip, member=member) and _salary_monthly_amount(_doc_fields(slip)):
            return is_informal(slip)
    return False
