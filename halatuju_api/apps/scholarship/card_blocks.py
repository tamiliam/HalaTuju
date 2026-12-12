"""Card blocks: what blocks consent under the key document (request #90), section "What blocks consent",
halatuju_api/docs/card-points-system.html. LIVE since P2c: ``services/document_gate.py`` reads the
Identity, Academic and Pathway blocks through ``live_card_blocks``. The band-shift report still calls
``shadow_consent_blockers`` (its gate lines).

The rules:

- A red CARD blocks (Can't verify or Rule not met). A red chip alone does not: the points decide the card.
- A document still being read never blocks (it adds no points; the card's ``waiting`` flag is display only).
- Nothing new blocks after submit: when ``profile_completed_at`` is set, no card block is given.
- System blocks stay and are named as system blocks (ruling Q5): the form steps and our own "IC check
  service down" (``ic_service_down``). The minor's guardian check and the closed round are enforced in
  ``views/consent.py`` / ``confirmation.py``, not by the gate's code list, and stay there.
- Income blocks through ``income_card_block`` since P2f2d1a (``services/income_gate.py``); the sign and the
  submit step both read all four through ``services/document_gate.py`` (Sprint 3, owner 12 Dec 2026).

Every card block carries a reason code. The owner ruled (questions Q2 and Q3) that every red card blocks:
an Academic Rule not met blocks, and so does a not-official offer of an STPM student (the STPM exemption of
the old gate is gone). The live gate gives the STPM student the plain ``pathway_unverifiable``; the report
keeps ``PATHWAY_OFFER_NOT_OFFICIAL_STPM`` to count that case on its own line.
"""
from __future__ import annotations

from .fact_bands import RULE_NOT_MET, UNVERIFIABLE

IDENTITY_UNVERIFIABLE = 'identity_unverifiable'
ACADEMIC_UNVERIFIABLE = 'academic_unverifiable'
ACADEMIC_RULE_NOT_MET = 'academic_rule_not_met'          # new block (owner ruling Q2: it blocks)
PATHWAY_UNVERIFIABLE = 'pathway_unverifiable'
PATHWAY_RULE_NOT_MET = 'pathway_rule_not_met'
PATHWAY_OFFER_NOT_OFFICIAL_STPM = 'pathway_offer_not_official_stpm'   # new block (owner ruling Q3: it blocks)
CARD_BLOCK_CODES = (IDENTITY_UNVERIFIABLE, ACADEMIC_UNVERIFIABLE, ACADEMIC_RULE_NOT_MET,
                    PATHWAY_UNVERIFIABLE, PATHWAY_RULE_NOT_MET, PATHWAY_OFFER_NOT_OFFICIAL_STPM)
#: The blocks today's gate never sets, each with its report wording (counted on its own line).
NEW_BLOCKS = {ACADEMIC_RULE_NOT_MET: 'new block: academic rule not met',
              PATHWAY_OFFER_NOT_OFFICIAL_STPM: 'new block: STPM offer not official'}

_CODE = {('identity', UNVERIFIABLE): IDENTITY_UNVERIFIABLE,
         ('identity', RULE_NOT_MET): IDENTITY_UNVERIFIABLE,     # no rules on this card; never reached
         ('academic', UNVERIFIABLE): ACADEMIC_UNVERIFIABLE,
         ('academic', RULE_NOT_MET): ACADEMIC_RULE_NOT_MET,
         ('pathway', UNVERIFIABLE): PATHWAY_UNVERIFIABLE,
         ('pathway', RULE_NOT_MET): PATHWAY_RULE_NOT_MET}

#: System blocks (ruling Q5): today's form steps and our own outage, carried exactly as today
#: (``checks_unavailable``: our card check raised, P2c review r1 finding 4).
SYSTEM_CODES = ('quiz_incomplete', 'story_incomplete', 'family_incomplete', 'address_incomplete',
                'funding_incomplete', 'ic_service_down', 'checks_unavailable')

#: Today's gate codes that the three cards replace (the band-shift report reads them as "old blocks").
OLD_CARD_CODES = {
    'identity': ('ic_missing', 'ic_unreadable', 'ic_nric_mismatch', 'ic_name_mismatch'),
    'academic': ('results_slip_missing', 'higher_results_missing', 'results_slip_name_mismatch',
                 'higher_results_name_mismatch', 'results_slip_unreadable', 'higher_results_unreadable'),
    'pathway': ('offer_letter_missing', 'offer_not_official', 'offer_letter_mismatch',
                'offer_letter_unreadable'),
}
_REPLACED = frozenset(c for codes in OLD_CARD_CODES.values() for c in codes)
CARDS = tuple(OLD_CARD_CODES)


def card_block(card, score, *, stpm_offer_type_red=False):
    """The block reason of ONE card's score (``card_points.card_score``), or None when it does not block.
    A red card blocks; anything else (a red chip in a Probable card, a Waiting card) does not."""
    if not score:
        return None
    code = _CODE.get((card, score.get('band')))
    if code == PATHWAY_UNVERIFIABLE and stpm_offer_type_red:
        return PATHWAY_OFFER_NOT_OFFICIAL_STPM
    return code


def card_block_reasons(scores, *, submitted, stpm_offer_type_red=False):
    """The card block reasons, in card order. Empty after submit (nothing new blocks after submit)."""
    if submitted:
        return []
    out = []
    for card in CARDS:
        code = card_block(card, (scores or {}).get(card), stpm_offer_type_red=stpm_offer_type_red)
        if code:
            out.append(code)
    return out


#: Request #90 P2f2 (key document v1.2, owner Q1 "a"): the Income card blocks like the others. LIVE
#: since P2f2d1a through ``services/income_gate.py``. Kept out of ``CARDS``
#: so the band-shift report's three-card lines do not change.
INCOME_UNVERIFIABLE = 'income_unverifiable'
INCOME_RULE_NOT_MET = 'income_rule_not_met'      # household over the B40 line (new block, owner Q1)
_INCOME_CODE = {UNVERIFIABLE: INCOME_UNVERIFIABLE, RULE_NOT_MET: INCOME_RULE_NOT_MET}


def income_card_block(score, *, submitted):
    """The Income card's block reason (``card_points_income.income_card_score``), or None. A red card blocks
    (Can't verify or Rule not met); nothing new blocks after submit (``profile_completed_at`` set)."""
    if submitted or not score:
        return None
    return _INCOME_CODE.get(score.get('band'))


def system_blocks(old_codes):
    """Today's system blocks, unchanged (ruling Q5)."""
    return [c for c in old_codes if c in SYSTEM_CODES]


def carried_blocks(old_codes):
    """Today's codes the cards do not replace and that are not system blocks (Income in P2a): unchanged."""
    return [c for c in old_codes if c not in SYSTEM_CODES and c not in _REPLACED]


def shadow_consent_blockers(application, scores, old_codes, *, stpm_offer_type_red=False):
    """The band-shift report's gate line, as written in P2a (report only since P2c). ``old_codes`` is today's ``consent_blockers`` list.

    Submitted (``profile_completed_at`` set): today's list EXACTLY, each once (review r1 finding 1, plan
    "Submitted unaffected"). Today's rule is kept after submit: nothing is added and nothing is dropped
    (today's gate still sets, after submit, a missing document, an IC identity red, a red or unreadable
    document; only ``offer_not_official`` is open-only, and today's list already leaves it out).

    Open: system blocks, then the card blocks, then the carried codes (Income), each once."""
    if getattr(application, 'profile_completed_at', None) is not None:
        return list(dict.fromkeys(old_codes))
    codes = system_blocks(old_codes) + card_block_reasons(
        scores, submitted=False, stpm_offer_type_red=stpm_offer_type_red) + carried_blocks(old_codes)
    return list(dict.fromkeys(codes))


# ── P2c (2026-12-11): the live gate ─────────────────────────────────────────────────────────────────────
def verdict_of(application):
    """The application's verdict (``build_verdict``): the one already built for this serialised application
    (``_cached_verdict``, shared by the officer detail fields) when there is one, else built now. Never
    stored here: the gate may run again on the same object after an upload."""
    verdict = getattr(application, '_cached_verdict', None)
    if verdict is None:
        from .verdict_engine import build_verdict     # lazy: importing the gate never loads the engine
        verdict = build_verdict(application)
    return verdict


def verdict_card_scores(verdict) -> dict:
    """``{card: {'points', 'band', 'waiting'}}`` of the cards the verdict scored by points (a fact that
    carries ``points``, set by ``verdict_ladder._set_card_band``). A card the points could not score (its
    document optional) is left out: it gives no card block."""
    out = {}
    for f in verdict or ():
        if isinstance(f, dict) and f.get('fact') in CARDS and 'points' in f:
            out[f['fact']] = {'points': f['points'], 'band': f.get('band'), 'waiting': bool(f.get('waiting'))}
    return out


def live_card_blocks(application, verdict=None) -> list:
    """The consent gate's card blocks, in card order: none after submit (nothing new blocks after
    submit), else one code per red card (Can't verify or Rule not met)."""
    if getattr(application, 'profile_completed_at', None) is not None:
        return []
    scores = verdict_card_scores(verdict if verdict is not None else verdict_of(application))
    return card_block_reasons(scores, submitted=False)
