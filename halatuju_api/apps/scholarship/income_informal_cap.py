"""The informal-income cap: an income card whose chosen route rests on an INFORMAL amount is Probable at
best (owner ruling #374, 2026-10-27, ``income_declaration``: *"Even when it counts, a declared amount is
never Certain"*). Confirmed for the card points by the owner on 2026-12-12 (code i1); key document v1.3,
"Route 3: informal salary".

Read by ``card_chips_income`` (``flag``, ``card_income``), ``card_points_income`` (``formal_choices``,
``informal_members``) and ``verdict_income_salary`` / ``card_notes`` (``REASON``, ``card_income``).

How it works. The adapter flags an entry with the earners whose amount is informal (``FLAG``): the income
paper itself (a support letter, an informal payslip) and the household Within limit sum (the amount it
counted). The points do not change; only a route that would be Certain is held. A route that does not need
the informal amount, such as a clean STR (key document line 604), is not flagged and stays Certain.
"""
from __future__ import annotations

import re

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


# ── the amount printed on an approved letter (key document v1.3, Route 3 and Within limit) ──────────────
_MONTHLY = r'(?:sebulan|bulanan|monthly|(?:/|per|a|each|every|setiap|tiap[- ]tiap|1|one|satu)\s*(?:month|mth|bulan|bln))'
#: The whole text of the amount: one ringgit figure, with or without "a month". A range, a daily or weekly rate,
#: another currency or any other word does not match, so it stays unread.
_LETTER_AMOUNT = re.compile(
    rf'(?:rm|myr)?\s*(?P<figure>(?:\d{{1,3}}(?:,\d{{3}})+|\d+)(?:\.\d{{1,2}})?)(?:/-)?\s*\(?\s*(?P<monthly>{_MONTHLY})?\s*\)?')
_MONTH_NAME = (r'(?:jan(?:uary|uari)?|feb(?:ruary|ruari)?|mar(?:ch)?|mac|apr(?:il)?|may|mei|june?|jun|july?|julai|'
               r'aug(?:ust)?|ogos|ogo|sept?(?:ember)?|oct(?:ober)?|okt(?:ober)?|nov(?:ember)?|dec(?:ember)?|'
               r'dis(?:ember)?)')
#: The whole text of a period that is clearly ONE month: "monthly", "September 2026", "09/2026", "2026-09".
_ONE_MONTH = re.compile(rf'{_MONTHLY}|(?:bulan\s+)?{_MONTH_NAME}[\s.,/\-]*(?:20\d{{2}})?'
                        r'|(?:0?[1-9]|1[0-2])[/\-.]20\d{2}|20\d{2}[/\-.](?:0?[1-9]|1[0-2])')


def printed_monthly_amount(fields):
    """The MONTHLY ringgit figure a support letter prints, or None when it is not clearly one. The read is asked
    for a monthly figure (``vision/schemas``), so a bare figure with no period printed is monthly; a period that
    is not one month (a year, a range, "daily") is unclear, unless the amount itself says "a month". A Singapore
    issuer's figure may be in dollars: unread. The payslip's plausibility window applies."""
    from .income_engine.amounts import _slip_is_sgd
    from .income_engine.salary_figures import _parse_rm, _plausible_monthly
    text = {k: str(fields.get(k) or '').strip().lower() for k in ('amount', 'period', 'issuer', 'issuer_header')}
    match = _LETTER_AMOUNT.fullmatch(text['amount'])
    if not match or any(_slip_is_sgd({'employer': text[k]}) for k in ('issuer', 'issuer_header')):
        return None
    if text['period'] and not match['monthly'] and not _ONE_MONTH.fullmatch(text['period']):
        return None
    amount = _parse_rm(match['figure'])
    return amount if amount and _plausible_monthly(amount) else None


def _scored_fake(letter) -> bool:
    """The genuineness check flagged this letter (wrong type or suspect). An approved declaration form is always
    scored suspect by design (``genuineness/declaration_doc``), so that one is no flag; unscored is no flag."""
    from .genuineness.bands import canonical_status, stored_status
    from .income_declaration import DECLARATION, _seen
    status = canonical_status(stored_status(letter.vision_fields), 'income_support_doc')
    if status == 'suspect':
        return _seen(letter) != DECLARATION
    return status not in ('', 'genuine')


def _letter_income(application, member, members):
    """The monthly figure of the earner's own support LETTER, the one the card scores (the latest), when it is
    read, approved and not flagged; else None. A bank statement is no letter. An untagged letter with several
    earners and none named is nobody's: it is never counted twice."""
    from .income_engine import _cluster_docs
    from .income_engine.salary_figures import _doc_fields
    from .income_shown import income_support_doc_read, proof_flagged
    from .income_declaration import is_informal
    letter = _cluster_docs(application, member, 'income_support_doc').first()
    if letter is None or not income_support_doc_read(letter) or _scored_fake(letter) \
            or proof_flagged(letter, 'income_support_doc'):
        return None
    fields = _doc_fields(letter)
    if not is_informal(letter) or str(fields.get('kind') or '').strip().lower() == 'bank_statement':
        return None
    if not (letter.household_member or '').strip() and len(members) > 1 \
            and (application.income_earner or '').strip() != member:
        return None
    return printed_monthly_amount(fields)


def card_income(application, member, members) -> tuple:
    """``(amount, informal)``: the monthly income the Income CARD counts for this earner, one of ``members``.
    ``earner_monthly_income`` first (a payslip, an EPF, a typed amount). When it has no figure and the student
    typed none, the amount printed on the earner's approved letter, which is informal. The card only: the gate
    and the other readers of ``earner_monthly_income`` do not change."""
    from .income_engine import declared_amount, earner_monthly_income
    amount, source = earner_monthly_income(application, member)
    if amount is None and declared_amount(application, member) is None:
        printed = _letter_income(application, member, members)
        if printed is not None:
            return printed, True
    return amount, counts_informal_amount(application, member, source)
