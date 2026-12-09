"""Pension members, the pension context line, and the STR earner income-document gap.

Moved here VERBATIM from `income_engine.py` at code health H16 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
from __future__ import annotations

from .gaps import _member_income_documented
from .informal import _NEGATIONS


# ── The retired / unable parent's pension (#117, owner 2026-07-14) ────────────────────────────
# A 'retired' / 'unable' parent sits in family.NON_EARNING, so member_income_status returns
# 'satisfied': we never ask what they draw and never count it. #117 asked FIRST ("does he draw a
# pension / benefit, and roughly how much?") and only on an explicit YES asked for the statement
# (the salary_slip slot) — mirroring #126.
# Owner ruling 9 Dec 2026 (job-list split): those codes now read "Retired, no pension" / "Unable to
# work, no allowance", and a parent WITH a pension or allowance picks retired_pension /
# unable_allowance, which carry the normal earner card. So the #117 ask (and everything that follows
# it) runs ONLY on a case submitted before go-live (``family_earners.submitted_before_cut_off``,
# owner ruling "old b"), exactly as on live. On a draft or a new case a plain retired / unable
# parent is simply a no-income member. The rule lives in ``pension_members``; every reader goes
# through it.
_PENSION_TERMS = ('pension', 'pencen', 'benefit', 'bantuan', 'faedah', 'perkeso', 'socso')


def pension_members(application):
    """Parents whose status is retired / unable (``family.BENEFIT_OCC``) and who have NO income
    evidence on file — the ones whose pension is currently invisible to the means test. Parent-
    scoped (father/mother), matching the father/mother pension-proof codes.

    Empty on a draft or a new case (owner ruling 9 Dec 2026): only a case submitted before the
    cut-off (``family_earners.submitted_before_cut_off``) keeps the #117 ask, as on live. Inside
    ``family_earners.before_job_split`` (the dry run's "before", the case as on live today) every
    case keeps it, so the dry run shows the ask going away (review round 2, S3)."""
    from ..family import BENEFIT_OCC
    from ..family_earners import reads_before_job_split    # local: family_earners imports the engine
    if not reads_before_job_split(application):
        return []
    out = []
    for member in ('father', 'mother'):
        occ = (getattr(application, f'{member}_occupation', '') or '').strip()
        # #117 (owner 2026-07-16): the STR-ignoring documented check — a retired father who is the
        # STR recipient still draws an invisible pension, so being the STR earner must NOT suppress
        # the pension ask (the STR settles the verdict, not the salary picture).
        if occ in BENEFIT_OCC and not _member_income_documented(application, member):
            out.append(member)
    return out


def pension_context(application):
    """Params for the ``pension_amount_unknown`` clarify, or ``None`` when there is no gap — the
    ``ctx is not None`` idiom doubles as the gap detector (as ``high_utility_expense_context`` does).
    Mirrors ``informal_income_context``: ``members`` = the retired/unable parents with no income
    evidence, ``jobs`` = their declared status label(s) for display. The question exists only on a
    case read as before the job-list split, so ``jobs`` carries the OLD job words ("Retired /
    pensioner"), never "Retired, no pension" (owner ruling S4 = A, ``family_old_words``)."""
    from ..family_old_words import parent_job_words
    members = pension_members(application)
    if not members:
        return None
    jobs = [lbl for lbl in (parent_job_words(application, m) for m in members) if lbl]
    return {'members': members, 'jobs': '; '.join(jobs)}


def str_earner_income_document_gap(application):
    """The STR-recipient parent's OWN salary is still worth documenting for the household picture
    even though the STR settles the means test (owner 2026-07-16). This covers the FORMAL working
    STR earner (factory / teacher / clerk / …) whose salary slip we never asked for because the STR
    marked them 'evidenced' — the retired/unable case is ``pension_members`` and the informal case is
    ``informal_income_members``, so this partition excludes both. Returns the parent member code
    ('father'|'mother') or None. STR route only; a soft doc request, never a submission blocker."""
    if (getattr(application, 'income_route', '') or '').strip() != 'str':
        return None
    earner = (getattr(application, 'income_earner', '') or '').strip()
    if earner not in ('father', 'mother'):
        return None
    from ..family import NON_EARNING, INFORMAL_OCC
    occ = (getattr(application, f'{earner}_occupation', '') or '').strip()
    if not occ or occ in NON_EARNING or occ in INFORMAL_OCC:
        return None                                  # non-earning / retired-unable / informal → other paths
    if _member_income_documented(application, earner):
        return None                                  # their income is already SHOWN (income_shown)
    return earner


def pension_claim(text):
    """Does this answer say the retired / unable member DOES draw a pension / recurring benefit?
    → 'yes' | 'no' | 'unclear'. A near-copy of ``payslip_claim`` — negation is checked FIRST ("he
    gets no pension" contains 'pension'), the ordering that stops the #130-style dead-end from
    re-forming (never demand a statement from someone who just told us there is none)."""
    t = ' ' + (text or '').lower().strip() + ' '
    if not any(term in t for term in _PENSION_TERMS):
        return 'unclear'
    if any(neg in t for neg in _NEGATIONS):
        return 'no'
    return 'yes'


def pension_claimed(application, member):
    """True when the student answered the pension clarify saying the retired/unable earner DOES draw
    a pension / benefit — read from the RESOLVED item's stored params (classified once, at resolve
    time; never an LLM inside a sync). Household-level: the answer opens the proof request for each
    such member, so ``member`` is accepted for call-site symmetry but the claim is shared. Tolerant
    of a stand-in application with no items relation (the #126 SimpleNamespace lesson)."""
    items = getattr(application, 'resolution_items', None)
    if items is None:
        return False
    for item in items.filter(code='pension_amount_unknown', status='resolved'):
        if (getattr(item, 'params', None) or {}).get('pension_claim') == 'yes':
            return True
    return False
