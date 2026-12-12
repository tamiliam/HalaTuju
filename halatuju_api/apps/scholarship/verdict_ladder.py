"""The genuineness / red-chip LADDER for Identity, Academic and Pathway (owner 2026-07-07).

⚠ MOVED, NOT REWRITTEN (Now sprint 3, 2026-10-02). Every line from the ladder's comment block to
the end of ``_apply_genuineness_ladder`` is the block that sat in ``verdict_engine.py``, in the same
order — moved because ``verdict_engine.py`` is on the oversize ledger (`code-standards.json`) and
TD-114 had to add a rule here, the same reason ``verdict_income_salary.py`` is a module.
``verdict_engine._apply_genuineness_ladder`` stays as a seam so its callers and imports are
unchanged. The one rule ADDED after the move is marked ``TD-114`` below.
"""
from __future__ import annotations

from .genuineness.bands import canonical_status, stored_authenticity, stored_status
from .services import ic_identity_blockers
from .verdict_engine import _item, _latest_doc, _suspect_genuineness


# ── Genuineness / eligibility LADDER (identity + academic + pathway) — owner 2026-07-07 ──
# The band is REBUILT explicitly (not "step the bespoke content band"):
#
#     band_index = max(base_index, genuineness_step + red_chip_count),  floored at 'gap'
#     _BAND_LADDER = ('verified'=Certain, 'review'=Probable, 'recommend'=Unsure, 'gap'=Fail)
#
#   • genuineness_step — by SCORE, uniform for every signature-scored doc (offers INCLUDED as of
#     MODEL_VERSION 1.4.0): genuine (p≥0.70) → 0, suspect (0.35–0.70) → 1, fake (p<0.35) → 2.
#   • red_chip_count — one −1 per RED content variable: Identity Name·NRIC; Academic Name·Subjects·
#     Results; Pathway Name·IC·Pathway. A variable is red when its value MISMATCHES or is
#     required-but-missing on an extracted offer (merely unread/pending → grey, the base band's
#     under-claim). The PATHWAY variable is additionally red when the document cannot establish any
#     pathway — a non-genuine offer (suspect/fake: interview slip, pemakluman, private-IPTS letter)
#     proves no pathway, so its chip stacks with the genuineness step (owner arithmetic: #31/#131
#     suspect −1 + pathway −1 = Unsure; #84 fake −2 + pathway −1 = Fail).
#   • base_index — the `_verdict_*` band, which carries only the missing→gap and unread→review
#     under-claims (mismatches are NOT baked into it any more, they are chips); `max` keeps an
#     unread-but-genuine doc at Probable rather than letting 0 chips + step 0 read Certain.
#
# Worked (owner-verified): #12 offer p=0.30 → fake(2) + Name+IC+Pathway(3) = 5 → Fail; #31 pemakluman
# p=0.40 → suspect(1) + Pathway(1), Name+IC green = 2 → Unsure. A lone academic name mismatch on a
# genuine slip → 0+1 = Probable (softens the old hard-Fail — owner accepted, rare / OCR misread).
_BAND_LADDER = ('verified', 'review', 'recommend', 'gap')

# The document whose genuineness fingerprint scores each card's step.
_LADDER_DOCS = {'identity': ['ic'], 'academic': ['results_slip'], 'pathway': ['offer_letter']}


def _genuineness_step(application, doc_types):
    """0 (genuine / not scored), 1 (suspect), or 2 (fake / wrong-type) from the feeding docs'
    fingerprint — by SCORE (``canonical_status`` folds band_for's genuine/suspect/not_<type>)."""
    st = _suspect_genuineness(application, doc_types)
    if not st:
        return 0
    return 2 if st.startswith('not_') else 1


def _genuineness_reason(application, doc_types):
    """The human reason string from the first non-genuine feeding doc (for the ic_low_confidence copy)."""
    from .higher_results import anchor_doc
    for dt in doc_types:
        d = anchor_doc(application, dt)
        auth = stored_authenticity(d.vision_fields if d else None)          # TD-293
        if canonical_status(auth.get('status'), getattr(d, 'doc_type', None) or dt) not in ('', 'genuine'):
            return auth.get('reason', '')
    return ''


def _identity_red_chips(application):
    """RED identity content chips — Name and/or NRIC MISMATCH (0–2). Mirrors the name/NRIC reads in
    ``_verdict_identity`` (and the cockpit's identity chips). A missing/unreadable IC is a gap
    pre-empt, not a chip."""
    if _latest_doc(application, 'ic') is None:
        return 0
    blockers = ic_identity_blockers(application)
    return (1 if 'ic_nric_mismatch' in blockers else 0) + \
           (1 if 'ic_name_mismatch' in blockers else 0)


def _academic_red_chips(application):
    """RED academic content chips — Name (slip in a different name), Subjects (a slip subject the
    student never entered, or a typed one not on the slip — #62), Results (a CONFIRMED typed-vs-slip grade mismatch). 0–3. An uncertain
    grade (band disagreement) and an unread slip are grey/pending, not red."""
    from . import higher_results
    # Third route S3b: a higher-results applicant's card counts the higher card's chips, plus the
    # SPM slip's when one is on file (the same pair `higher_results.verdict_academic` reads).
    n = higher_results.red_chips(application) if higher_results.anchors_on_higher(application) else 0
    slip = _latest_doc(application, 'results_slip')
    if slip is None:
        return n
    return n + spm_red_chips(slip)


def spm_red_chips(slip) -> int:
    """F1 (duplicate 1): the SPM card's RED chips ARE the drawer's red chips — Name, Subjects (missing
    or extra, #62: ONE chip either way round), Results (a confirmed grade mismatch) — read off the one
    home, ``academic_engine.student_slip_check``. A higher result in the SPM slot (S4, #43) reads
    'not_spm' there, never compared; an unread slip reads pending; a tertiary holder with nothing
    compared reads 'not_compared': none of those is red."""
    from .academic_engine import student_slip_check
    chk = student_slip_check(slip)
    return sum(1 for k in ('name', 'subjects', 'results') if chk[k] == 'mismatch')


# The unresolved codes the Academic card raises for each RED chip counted above, ONE home: SPM Name ·
# Subjects (missing or extra) · Results (a grade mismatch, band-confirmed or not); higher Name · Kind ·
# Results (CGPA, a grade, a missing or an extra subject: F1 Q3). Request #78 (owner 2026-11-23): the
# tile leads with the reason for its band, so `higher_results.academic_fact` sorts these first, after
# an unreadable higher-results slip, which `fact_bands` reads as red whatever the chips say.
ACADEMIC_RED_CODES = frozenset({
    'results_slip_name_mismatch', 'academic_missing_subjects', 'academic_extra_subjects',
    'academic_grade_mismatch', 'academic_grade_band_mismatch',
    'higher_results_name_mismatch', 'higher_results_is_spm', 'higher_results_kind_differs',
    'higher_results_cgpa_mismatch', 'higher_results_subjects_missing', 'higher_results_grade_mismatch',
})


def academic_red_first(items):
    """``items`` with the band's reason first: an unreadable higher-results slip, then the red-chip
    codes, then the rest. A stable sort, so each group keeps the order the card raised it in."""
    from .fact_bands import HIGHER_RESULTS_UNREADABLE
    return sorted(items, key=lambda it: (0 if it.get('code') == HIGHER_RESULTS_UNREADABLE
                                         else 1 if it.get('code') in ACADEMIC_RED_CODES else 2))


# A pathway identity chip (Name / IC) is RED only when its value MISMATCHES — another person (the owner's
# chip table, 2026-11-02, offer exact-read S6: green fine, yellow look, red WRONG). An unreadable / blank
# field is YELLOW: many universities print no IC at all, so a blank is often the correct read
# (decisions.md 2026-11-01 rule 4). This supersedes 2026-07-07's "missing-required on an offer = red".
# It mirrors the cockpit chip exactly (`offerFacts.ts`), so the verdict band and the visible chips agree.
_OFFER_CHIP_RED = {'mismatch'}


def _pathway_effective_step(application):
    """The offer's genuineness step AFTER the reporting-date BONUS (owner 2026-07-08): a VALIDATED
    official registration summons (``offer_reporting_bonus`` — the issuer family's own Malay label +
    the public-issuer signature on the page + no private-company marker) is genuineness evidence and
    lifts the step one band, floored at 0 (suspect→0, fake→1). The bonus is genuineness-only: the
    Name/IC/pathway-mismatch content chips, the Official chip's colour, ``offer_official_status``
    and the Check-2 official-doc request are all UNTOUCHED."""
    from .pathway_engine import offer_reporting_bonus
    step = _genuineness_step(application, ['offer_letter'])
    if step and offer_reporting_bonus(_latest_doc(application, 'offer_letter')):
        step -= 1
    return step


def _pathway_red_chips(application):
    """RED pathway content chips — Name and IC, each when it names ANOTHER person. 0–2. Reads the SAME
    ``student_offer_check`` the cockpit chips + ``_verdict_pathway`` read.

    ⚠ OFFER EXACT-READ S6 (owner's chip table 2026-11-02 + ruling 8 of 2026-11-01): the PATHWAY chip is
    NEVER red and is no longer counted. A different pathway is not a fault in the letter (yellow; the
    Check 2 ``pathway_confirm`` query asks her, which already holds the base band at Probable), and a
    not-genuine offer is carried by the genuineness STEP alone (suspect −1, not_offer_letter −2) — so a
    suspect reads Probable and never blocks; a not_offer_letter blocks by rule 1 (`offer_fails`). The
    2026-07-08 text below (the stacked "pathway not established" chip) is SUPERSEDED, kept for history.

    The Pathway VARIABLE (owner 2026-07-08, off #131/#84 — refining the locked #31 example) asks
    "does this document establish the declared pathway?" — red when the offer names a genuinely
    DIFFERENT place/field than declared (unreconciled), **or** when the document cannot establish ANY
    pathway because it is not a genuine official offer (suspect / fake / non-official — an interview
    slip, a pemakluman, a private-IPTS letter). This mirrors the cockpit chip exactly
    (officerCockpit ``documentFacts``: notOfficial → Pathway red), so the tile counts precisely the
    chips the reviewer sees. NB it deliberately STACKS with the genuineness step — the owner's
    arithmetic: #31/#131 suspect(−1) + pathway-not-established(−1) = Unsure; #84 fake(−2) +
    pathway(−1) = Fail. 'Official' remains the step's own display chip, never counted here.

    Reporting-date BONUS (owner 2026-07-08): "not official" is judged on the EFFECTIVE step — a
    suspect offer carrying a validated official registration summons (step lifted to 0) DOES
    establish the pathway (the letter provably summons the student to register at a public
    institution), so its Pathway chip is not red. A fake offer stays not-official even with the
    bonus (effective step 1). The mismatch arm is untouched — the bonus never offsets a genuine
    declared-vs-offer clash."""
    from .pathway_engine import student_offer_check
    offer = _latest_doc(application, 'offer_letter')
    if offer is None:
        return 0
    chk = student_offer_check(offer)
    return (1 if chk['name'] in _OFFER_CHIP_RED else 0) + (1 if chk['ic'] in _OFFER_CHIP_RED else 0)


_LADDER_CHIPS = {'identity': _identity_red_chips, 'academic': _academic_red_chips,
                 'pathway': _pathway_red_chips}


def _add_genuineness_caveat(application, fact, docs, step):
    """Surface WHY the genuineness step bit (the 'Official' dimension), decoupled from the content
    chips. Identity → ``ic_low_confidence``; academic → ``document_not_genuine``; pathway →
    ``offer_not_official`` when fake (step 2), else the softer ``document_not_genuine`` (suspect /
    cropped). Since P2b2 (request #90) ``offer_not_official`` is a caveat line only, no longer an award
    CONFIDENT_DISQUALIFIER: a not-official offer is a red Type chip, so the card reads Can't verify."""
    if step == 0:
        return
    st = _suspect_genuineness(application, docs)
    if fact['fact'] == 'identity':
        code = 'ic_low_confidence'
    elif fact['fact'] == 'pathway' and step == 2:
        code = 'offer_not_official'
    else:
        code = 'document_not_genuine'
    if any(i['code'] in (code, 'higher_results_not_results') for i in fact['unresolved']):
        return
    if code == 'ic_low_confidence':
        fact['unresolved'].append(_item('ic_low_confidence', status=st,
                                        reason=_genuineness_reason(application, docs)))
    elif code == 'offer_not_official':
        fact['unresolved'].append(_item('offer_not_official'))
    else:
        fact['unresolved'].append(doc_caveat(application, docs, st))


def doc_caveat(application, docs, st):
    """The Official caveat for a non-genuine feeding document: ``document_not_genuine`` — except a
    Matriculation offer letter in the higher-results card (owner ruling D, M4b), which is "not a
    results document", never "may not be the genuine original" (review nit, 2026-10-30)."""
    if 'higher_results' in docs and _offer_in_results_card(application):
        return _item('higher_results_not_results', held=_held_label(application))
    return _item('document_not_genuine', status=st)


def _offer_in_results_card(application):
    """Ruling D (M4b): the upload the Academic card reads is a Matriculation offer letter."""
    from .higher_results import anchor_doc, not_results
    d = anchor_doc(application, 'higher_results')
    return d is not None and not_results(d)


def _held_label(application):
    from apps.courses import public as courses_public
    from .higher_results import anchor_doc, student_higher_check
    kind = student_higher_check(anchor_doc(application, 'higher_results'))['kind_held']
    return courses_public.QUALIFICATION_LABELS.get(kind, kind)


# ── Request #90 P2b2 (2026-12-10): the CARD POINTS set the Identity, Academic and Pathway bands ──
# Key document v1.2 (halatuju_api/docs/card-points-system.html): the points of the v1.1 chips REPLACE the
# ladder arithmetic above, the TD-114 unscored floor and the base band's under-claims for these three cards.
# The chips come from the ONE adapter (``card_chips``, ruling Q7 a), imported lazily so that importing an
# engine never loads a chip module (import fence, lock 3). The ladder below now runs only for a card the
# points cannot score (its document asked for as optional, not required: no card input), so such a card
# keeps today's band. The caveat lines (ic_low_confidence, document_not_genuine, offer_not_official) are
# still written: they say WHY, and none of them is a disqualifier any more (offer_not_official left
# ``award.CONFIDENT_DISQUALIFIERS`` in P2b2: a not-official offer is a red Type, so Can't verify).
# Income takes its points in `verdict_income_salary.place_income_card` (P2f2c).

#: The verdict status of each card-points band. Status stays the old four words so every reader of
#: ``status`` (narrative, audit, cockpit) keeps working; ``fact['band']`` carries the exact band
#: (``fact_bands`` reads it first). Rule not met and Can't verify are both 'gap' (a rule fact already was).
STATUS_OF_BAND = {'certain': 'verified', 'probable': 'review', 'unsure': 'recommend',
                  'unverifiable': 'gap', 'ruleNotMet': 'gap'}


def card_point_scores(application, facts) -> dict:
    """``{card: {'points', 'band', 'waiting', 'type_red'}}`` for the cards this application is scored on.
    Pathway Rule not met comes from the facts' own rule codes (a private / funded / out-of-intake place);
    Academic Rule not met from what the document shows (``academic_document_rule``)."""
    from . import card_chips          # lazy: card_chips loads the chip modules (import fence, lock 3)
    return card_chips.card_scores(application, card_chips.verdict_rule_codes(facts))


def _set_card_band(fact, score):
    """The card points' band on the fact. P2b2 review r1 finding 1: a card still Waiting (a document not
    read yet, our read service down, a result still owed) adds no points, so its band can be Certain; its
    STATUS is held at 'review', never 'verified', so no reader of status (the cockpit tile, the
    submission_review ledger) calls a card Certain before its documents are read. The band stays as it is
    (key document: Waiting is a display flag, never a band)."""
    fact['band'] = score['band']
    fact['points'] = score['points']
    fact['waiting'] = bool(score['waiting'])
    status = STATUS_OF_BAND[score['band']]
    if fact['waiting'] and status == 'verified':
        status = 'review'
    fact['status'] = status


def _apply_genuineness_ladder(application, facts):
    """P2b2: the Identity / Academic / Pathway band is the card points' band (``card_point_scores``), with
    the genuineness caveat lines added as before. A card the points cannot score keeps the old ladder
    (``_ladder_band``). Income is placed before this (``verdict_income_salary.place_income_card``)."""
    scores = card_point_scores(application, facts) if any(f['fact'] in _LADDER_DOCS for f in facts) else {}
    for fact in facts:
        docs = _LADDER_DOCS.get(fact['fact'])
        if not docs:
            continue
        if fact['fact'] == 'academic':
            from .higher_results import anchors_on_higher
            if anchors_on_higher(application):          # S3b: the higher results anchor the card;
                docs = ['higher_results', 'results_slip']   # unscored ("not checked") → Probable
            docs = _without_spm_scored_higher(application, fact, docs)
        step = _genuineness_step(application, docs)
        score = scores.get(fact['fact'])
        if score is not None:
            _set_card_band(fact, score)
        else:
            _ladder_band(application, fact, docs, step)
        _add_genuineness_caveat(application, fact, docs, step)
    return facts


def _ladder_band(application, fact, docs, step):
    """The pre-P2b2 ladder, for a card the points cannot score: ``max(base, genuineness_step +
    red_chips)``, floored at 'gap', with the TD-114 unscored floor.

    PATHWAY uses the EFFECTIVE step (raw − the reporting-date bonus) for the BAND, but the RAW step
    for the caveat. A ``str_verified``-style evidence line explains the lift."""
    band_step = step
    if fact['fact'] == 'pathway':
        band_step = _pathway_effective_step(application)
        if band_step < step:                 # the bonus fired — say why the band lifted
            fact['evidence'].append(_item('offer_reporting_official'))
    chips = _LADDER_CHIPS[fact['fact']](application)
    try:
        base_i = _BAND_LADDER.index(fact['status'])
    except ValueError:
        base_i = 0
    band_i = max(base_i, band_step + chips)
    if band_i == 0 and _genuineness_unscored(application, docs):     # TD-114
        band_i = _UNSCORED_FLOOR
    fact['status'] = _BAND_LADDER[min(band_i, len(_BAND_LADDER) - 1)]


def _without_spm_scored_higher(application, fact, docs):
    """S4 (#43): the SPM card's document is a higher result whose stored score came from the SPM
    lists alone (before C3) — a measurement of the wrong thing, so it feeds no step; a C3 score
    (1.9.0+) stands, whatever it says (`wrong_slip.spm_genuineness_skipped`). Asked only when the
    card already said so (`results_slip_is_higher`), so no other application pays a query."""
    from .wrong_slip import spm_genuineness_skipped
    named = any(i.get('code') == 'results_slip_is_higher' for i in fact.get('unresolved', []))
    if named and 'results_slip' in docs and spm_genuineness_skipped(_latest_doc(application, 'results_slip')):
        return [d for d in docs if d != 'results_slip']
    return docs


# ── TD-114 (2026-10-02): a NEVER-SCORED anchor document holds its fact at Probable ──
# The rule is the owner's approved design for exactly this gap (2026-06-13,
# `docs/scholarship/verification-genuineness-gating-plan.md`, rule 1): "a fact cannot be Certain
# unless a genuineness check actually RAN and passed on its anchor document — not-run → Probable at
# most." It is a FLOOR, never a step: the 2026-07-07 ladder steps by SCORE and an unscored document
# has none, so it is not "suspect" and does not stack with the red chips (one red chip on an
# unscored slip is still Probable, not Unsure). Same shape as the base band's unread→Probable
# under-claim, and as the 2026-07-29 IC-lock ruling: "we could not check" never means "checked".
# Inert while DOC_GENUINENESS_CHECK_ENABLED is off — nothing is scored then, as the design says.
_UNSCORED_FLOOR = _BAND_LADDER.index('review')


def _genuineness_unscored(application, doc_types):
    """True when a feeding anchor document is on file but carries NO genuineness signal."""
    from django.conf import settings
    if not getattr(settings, 'DOC_GENUINENESS_CHECK_ENABLED', False):
        return False
    from .higher_results import anchor_doc
    for dt in doc_types:
        d = anchor_doc(application, dt)          # M4b SF4: the upload the verdict reads
        if d is None:
            continue        # a missing document is the base band's gap, not this rule's
        if not canonical_status(stored_status(d.vision_fields), dt):         # TD-293
            return True
    return False
