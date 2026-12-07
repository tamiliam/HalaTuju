"""Family list P2 (review round 1, quiet): the asks that hang on the family details or the earner
list, and the ONE rule for when raising one is silent.

When the family list goes live, an OLD case (submitted before ``FAMILY_EARNERS_LIVE_AT``) gets a new
set of family asks at its next ordinary sync. The student did nothing to cause them, so they must not
send her an email of their own. "Silent" means only this: the raise does not clear
``query_raised_notified_at``, so the hourly sweep does not announce it. The ask is still raised, still
shows in the Action Centre and still counts in the daily reminder.

``family_raise_is_silent`` is used by both sync doors (``check2_queries.sync_check2_queries`` and
``resolution.sync_resolution_items``) and covers the quiet pass (``quiet_sync``) too. A sync that also
raised any NON-family ask is never silent: that ask is news the student should hear about.

Pure: no database. Imports only the ask catalogue (``check2_specs``), which is pure data.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone as _tz

from .check2_specs import (
    _MEMBER_EPF_CODE, _MEMBER_PENSION_CODE, _MEMBER_PROOF_CODE, _PARENT_STATUS_CODE, _STR_IC_CODE)

#: ⚠ PLACEHOLDER. Set to the end of the train day at the final rebase; if the train slips past it,
#: move it in the same commit before deploy. A case whose ``profile_completed_at`` is BEFORE this
#: moment is an OLD case: a newly raised family ask never clears its notify stamp. On or after it,
#: or not submitted, the case behaves as before. (Pattern: ``offer_sync.PICKER_COMPLETE_AT``.)
FAMILY_EARNERS_LIVE_AT = datetime(2026, 12, 7, 15, 59, 59, tzinfo=_tz.utc)   # PLACEHOLDER: 23:59:59 MYT

#: Every ask whose EXISTENCE depends on the family details or on the earner list. Not here: the
#: pathway confirm, the STPM asks, the household size confirm, the bills, the academic and offer asks,
#: and any document ask that does not depend on who is in the family (the reasons are in the tests).
FAMILY_ASK_CODES = frozenset({
    # Check 2 documents: a member's proof of income, pension statement and EPF (the deprecated
    # memberless EPF codes only auto-resolve today), the STR IC holder, a declared wage's proof.
    *_MEMBER_PROOF_CODE.values(), *_MEMBER_PENSION_CODE.values(),
    *_MEMBER_EPF_CODE.values(), 'unemployment_epf_missing', 'epf_statement_missing',
    *_STR_IC_CODE.values(), 'str_needs_recipient_ic', 'declared_income_evidence_missing',
    # Check 2 clarifies: a parent's status and the family questions.
    *_PARENT_STATUS_CODE.values(),
    'informal_income_detail', 'pension_amount_unknown', 'unemployment_detail_unknown',
    'deceased_parent_detail', 'informal_work_detail', 'household_roster_undercount',
    'sibling_level_unknown', 'sibling_tertiary_funding', 'sibling_school_detail',
    # Verdict tickets (resolution.py) whose existence follows the earner list.
    'income_earner_undeclared', 'earner_ic_missing', 'earner_ic_unreadable',
    'birth_cert_missing', 'birth_cert_unreadable', 'birth_cert_not_genuine', 'birth_cert_mismatch',
    'guardianship_letter_missing', 'guardianship_letter_unreadable',
    'guardianship_letter_not_genuine', 'father_patronymic_mismatch',
})

_QUIET = ContextVar('check2_quiet_sync', default=False)


@contextmanager
def quiet_sync():
    """Family list P2 (owner D5, "a quiet sync with no student notices"), narrowed at review round 1:
    inside this block a sync raises, re-opens and resolves asks exactly as usual, and a newly raised
    FAMILY ask does not clear the notify stamp. A newly raised non-family ask clears it as an ordinary
    sync does. For the first sync after the family list goes live. Safe across threads."""
    token = _QUIET.set(True)
    try:
        yield
    finally:
        _QUIET.reset(token)


def family_raise_is_silent(application, codes):
    """True when a sync that newly raised exactly ``codes`` (student-visible) must NOT clear the
    notify stamp: every code is a family ask, AND either the quiet pass is on or the case is old
    (``profile_completed_at`` set and before ``FAMILY_EARNERS_LIVE_AT``). Nothing raised → False."""
    codes = set(codes)
    if not codes or not codes <= FAMILY_ASK_CODES:
        return False
    if _QUIET.get():
        return True
    submitted = getattr(application, 'profile_completed_at', None)
    return submitted is not None and submitted < FAMILY_EARNERS_LIVE_AT
