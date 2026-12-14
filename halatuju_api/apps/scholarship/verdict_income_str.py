"""The STR route's half of the income verdict (``verdict_engine._verdict_income``).

⚠ WHY THIS IS A MODULE (audit sprint A3.4, 2026-11-10). ``_verdict_income`` was a 210-line
straight run on the long-function ledger, in a file on the oversize ledger. Its head — the bills,
STR PRECEDENCE, the salary route, the undeclared wizard and the absent-STR fall-through — stays in
``verdict_engine``; everything after it, the declared STR route, lives here as four named steps:
the earner's IC, the relationship, the STR document's reading, and placing the verdict.

⚠ THE SPLIT WAS A PURE MOVE. Every line below is the line that was in ``_verdict_income``, in the
same order, with the shared ``evidence`` / ``gap`` / ``review`` lists passed explicitly instead of
closed over. No rule, threshold, code or order changed; the A3.4 golden cases
(`tests/test_a34_golden_verdicts.py`) and the characterisation suites passed unedited across it.
The ONE consolidation is the STR currency tuples, which now name the shared income_engine
constants instead of re-typing their members (TD-262; the members are pinned by
``test_income_str_consistency.test_a34_str_state_tuples``).

Every collaborator that a test patches at its source (``income_engine.*``,
``verdict_income_salary.*``) is still imported INSIDE the function that calls it, exactly as it
was, so each patch reaches the moved code. ``verdict_engine`` imports this module lazily, so the
edge is one-way at import time (the ``verdict_income_salary`` pattern).
"""
from __future__ import annotations

from . import verdict_engine as _ve
from .read_errors import ic_render_busy, ic_second_opinion_deferred
from .verdict_engine import _fact, _income_open_item, _item, _usable_relationship_fields


def str_route_income_fact(application, earner, str_doc, student_name, present, evidence, utility):
    """A declared STR-route household that STR PRECEDENCE did not settle: check the earner's IC,
    prove the earner is the student's family, read the STR document, and place the verdict.
    ``evidence`` is the caller's list (the bills' soft context), appended to in place."""
    gap, review = [], []
    earner_ic_name, ic_deferred, ic_nric = _earner_ic(application, earner, evidence, gap, review)
    # Request #90: what the relationship and STR steps decided ON, kept for the reason line
    # (`_bc_eye_check`) so it reads the decision's own rows instead of scoring them again.
    trail = {'ic_deferred': ic_deferred}
    rel = _earner_relationship(application, earner, student_name, earner_ic_name, ic_deferred,
                               present, evidence, gap, review, ic_nric=ic_nric, trail=trail)
    reading = _str_reading(str_doc, earner, evidence, gap, review, trail=trail)
    fact = _place_income_verdict(application, earner, str_doc, student_name, present, utility,
                                 rel, reading, evidence, gap, review, trail=trail)
    # OCR-15 part B review: the reviewer-only note, after the band is placed (it moves none).
    from .income_engine import marker_out_of_place
    from .verdict_income_salary import with_marker_note
    out = rel == 'pending' and marker_out_of_place(earner, student_name, earner_ic_name)
    return with_marker_note(fact, [earner] if out else [])


def marker_only_precedence_fact(application, member, evidence, grade):
    """OCR-15 part B review fix 2: STR PRECEDENCE when the ONLY doubt is the father's marker out of
    place. It still settles (the route split never runs, so the student's tickets are today's), with
    no ``relationship_confirmed`` and the band this module already gives an unconfirmed relationship
    (`_place_income_verdict`): a not-current STR item → 'review'; else 'recommend' with the open item.
    Never green, never red; the reviewer-only note says why."""
    from .verdict_income_salary import with_marker_note
    if grade == 'current':
        fact = _fact('income', 'recommend', evidence, [_income_open_item(application)])
    else:
        fact = _fact('income', 'review', evidence, [_item('str_not_current', status='unconfirmed')])
    return with_marker_note(fact, [member])


def _earner_ic(application, earner, evidence, gap, review):
    """── Earner IC (the income docs are issued in their name) ── Returns ``(name, deferred,
    nric)``; the IC number scores the earner's relationship row (request #78)."""
    # `members=[earner]` keeps the IC/relationship reason-code copy uniform with the
    # salary route (which lists several) — both render "… for {members}".
    # Code-health S4 #17: select the EARNER'S IC (member-tagged, with the earner-only
    # legacy-blank fallback) — the member-agnostic latest parent_ic could pick another
    # member's card after a route switch with several ICs on file, making this verdict
    # contradict the student checklist (which uses _member_ic_doc) on identical data.
    from .income_engine import _member_ic_doc
    ic_doc = _member_ic_doc(application, earner)
    earner_ic_name = (getattr(ic_doc, 'vision_name', '') or '').strip() if ic_doc else ''
    ic_deferred = ic_doc is not None and ic_second_opinion_deferred(ic_doc)   # TD-390
    if ic_doc is None:
        gap.append(_item('earner_ic_missing', members=[earner]))
    elif not earner_ic_name and (ic_deferred or ic_render_busy(ic_doc)):     # 1.1b: our renderer was busy
        review.append(_item('ic_service_down', members=[earner]))
    elif not earner_ic_name:
        review.append(_item('earner_ic_unreadable', members=[earner]))
    else:
        evidence.append(_item('earner_ic_present', name=earner_ic_name))
    ic_nric = (getattr(ic_doc, 'vision_nric', '') or '').strip() if ic_doc else ''
    return earner_ic_name, ic_deferred, ic_nric


def _earner_relationship(application, earner, student_name, earner_ic_name, ic_deferred, present,
                         evidence, gap, review, ic_nric='', trail=None):
    """── Relationship: prove the earner is the student's family ── Returns ``rel``. The mother /
    guardian rows, and the certificate's child row on the father fallback, are scored on name +
    IC number (`link_numbers`, request #78).

    ``trail`` (request #90), when given, is filled with the link BEFORE the TD-390 softening
    (``'raw'``) and, for a link scored in bands — the mother's certificate rows, or the IC-number
    chain's rows for a mother or father — a call returning exactly those rows (``'rows'``). It
    changes no answer."""
    from functools import partial
    from .income_engine import (father_link, mother_relationship, mother_link_rows,
                                guardian_link, chain_verified_earner, link_numbers,
                                chain_link_rows, chain_link_status, marker_out_of_place)
    trail = trail if trail is not None else {}
    # A WRONG-TYPE relationship doc (#27: a non-BC in the birth-certificate slot) is UNUSABLE —
    # its fields prove nothing, and the student gets a specific re-upload ticket (gap, like a
    # missing doc) instead of the officer-only generic genuineness caveat.
    rel = None
    if earner == 'father':
        # Patronymic, with a BC fallback for a mononym student (#55) when a BC is uploaded.
        _, bcf, _ = _usable_relationship_fields(application, 'birth_certificate')
        rel = father_link(student_name, earner_ic_name,
                          bcf.get('bc_child_name', ''), bcf.get('bc_father_name', ''),
                          link_numbers(application, bcf, ic_nric=ic_nric))   # #78: the child row
    elif earner == 'mother':
        if 'birth_certificate' not in present:
            gap.append(_item('birth_cert_missing'))
        else:
            _, bcf, bc_unusable = _usable_relationship_fields(application, 'birth_certificate')
            if bc_unusable == 'unreadable':
                gap.append(_item('birth_cert_unreadable'))
            elif bc_unusable:
                gap.append(_item('birth_cert_not_genuine'))
            else:
                args = (bcf.get('bc_child_name', ''), bcf.get('bc_mother_name', ''),
                        student_name, earner_ic_name, link_numbers(application, bcf, ic_nric=ic_nric))
                rel = mother_relationship(*args)
                trail['rows'] = partial(mother_link_rows, *args)     # the same rows, the same args
    elif earner == 'guardian':
        if 'guardianship_letter' not in present:
            gap.append(_item('guardianship_letter_missing'))
        else:
            g, _, g_unusable = _usable_relationship_fields(application, 'guardianship_letter')
            if g_unusable == 'unreadable':
                gap.append(_item('guardianship_letter_unreadable'))
            elif g_unusable:
                gap.append(_item('guardianship_letter_not_genuine'))
            else:
                rel = guardian_link(g, earner_ic_name, student_name,   # TD-089 + review F1
                                    link_numbers(application, letter=g, ic_nric=ic_nric))
    # IC-number chain: the BC's parent number matching the income proof's number confirms a
    # mother/father earner even when the IC uploaded in their slot is the wrong card (#9). It stands
    # in for the parent row only; the certificate's child row still decides (#78 review round 2).
    # OCR-15 part B: a marker out of place stays 'pending'; the chain is not asked (never a new red).
    if (rel != 'match' and earner in ('mother', 'father') and chain_verified_earner(application, earner)
            and not marker_out_of_place(earner, student_name, earner_ic_name)):
        rel = chain_link_status(application)
        trail['rows'] = partial(chain_link_rows, application)        # the rows that status is of
    trail['raw'] = rel
    rel = 'pending' if (rel == 'mismatch' and ic_deferred) else rel   # TD-390: half a read, no clash
    if rel == 'match':
        evidence.append(_item('relationship_confirmed'))
    elif rel == 'mismatch':
        if earner == 'father':
            review.append(_item('father_patronymic_mismatch', members=[earner]))
        else:
            review.append(_item('birth_cert_mismatch'))
    # 'unknown' (no patronymic — e.g. a Chinese name) / 'pending' → no claim; officer eyeballs.
    return rel


def _str_reading(str_doc, earner, evidence, gap, review, trail=None):
    """── Income evidence — the STR document (recipient = the earner, and CURRENT) ──
    Returns ``(str_verified, str_failed, str_unsure, str_mismatch)``. ``trail`` (request #90), when
    given, keeps the STR check this reading was made from (``'str_check'``); it changes no answer."""
    # The STR currency state (docs/scholarship/str-proof-spec.md) carries its own decisive copy via
    # the `status` param: wrong_type (not an STR at all) / rejected (Ditolak) / stale (prior-year) /
    # unreadable (cropped) / unconfirmed (approved, no date → confirm currency). Anything that isn't
    # a CURRENT approved STR keeps the income fact off green — a human looks (and, post Sprint-2, the
    # salary route is assessed when the STR is wrong_type/rejected).
    from .income_engine import STR_COACH_STATES, STR_FAILED_STATES, STR_NOT_THIS_YEAR_STATES, student_str_check
    sc = student_str_check(str_doc) if str_doc is not None else None
    if trail is not None:
        trail['str_check'] = sc
    str_verified = False
    # A wrong_type (not an STR at all) or rejected (Ditolak) STR is definitively NOT a current STR;
    # the family may still be B40 on their salary/benefit docs, so we fall through to the salary
    # route below rather than freezing on the failed STR (str-proof-spec.md §6).
    # TD-718: a received / appeal-pending page ('not_approved') fails the same way (STR_FAILED_STATES).
    str_failed = bool(sc and sc['current_status'] in STR_FAILED_STATES)
    # STR-proof band matrix (str-proof-spec.md): approval Status × cycle Current →
    #   Lulus + dated-current → Certain (verified) ; Lulus + no date → Probable (review, needs a green)
    #   Lulus + prior-year (stale) OR approval-unread (unreadable) → Unsure (recommend → amber)
    #   Ditolak / not-an-STR → Fail, with the salary route as the net beneath it (str_failed).
    # 'stale'/'unreadable' → Unsure (NOT the blue 'review'): a review tile would read BLUE off the
    # verified earner-IC/relationship greens, overstating a doc whose cycle is old or whose approval
    # never read. Same reasoning as the salary unsure/over bands below.
    # 'unknown' (not read yet / deferred by our outage) bands with them, unticketed (2026-10-24).
    # TD-262 (A3.4): the year states are TD-403's shared tuple — ('stale', 'future') — not a copy.
    str_unsure = bool(sc and sc['current_status'] in STR_NOT_THIS_YEAR_STATES + ('unreadable', 'unknown'))
    # V5 (#10): a POSITIVE recipient mismatch (the STR is in someone else's name) bands Unsure
    # (amber) per str-proof-spec.md §8 — never a blue 'review' read off the earner-IC/relationship
    # greens, which would overstate an STR that provably belongs to a different person.
    str_mismatch = False
    if str_doc is None:
        gap.append(_item('income_proof_missing'))
    # TD-262 (A3.4): every non-green state the student coach names (`STR_COACH_STATES`) — the same
    # six members this line used to re-type: stale, future, rejected, unconfirmed, wrong_type,
    # unreadable.
    elif sc and sc['current_status'] in STR_COACH_STATES:
        review.append(_item('str_not_current', status=sc['current_status']))
    elif sc and 'mismatch' in (sc['name_status'], sc['nric_status']):
        str_mismatch = True
        review.append(_item('str_recipient_mismatch', members=[earner]))
    elif sc and (sc['name_status'] == 'match' or sc['nric_status'] == 'match'):
        str_verified = True
        evidence.append(_item('str_verified'))
    else:
        # Present but the recipient couldn't be confirmed (earner IC missing/unreadable,
        # or the STR didn't read) — a human looks.
        review.append(_item('str_present_unverified'))
    return str_verified, str_failed, str_unsure, str_mismatch


#: The items `_str_reading` raises; one of them is what sets the Unsure band in `_place_income_verdict`.
_STR_BAND_CODES = ('str_not_current', 'str_recipient_mismatch', 'str_present_unverified')


def _str_vouches_for_earner(sc, earner) -> bool:
    """Request #90 review F1: the STR is THIS YEAR's, it resolved to the EARNER, and BOTH its
    recipient name and its IC number matched (the chain, #9, sets both). `_str_reading` verifies an
    STR on either one; the new reason line asks for both."""
    sc = sc or {}
    return (sc.get('current_status') == 'current' and sc.get('member') == earner
            and sc.get('name_status') == 'match' and sc.get('nric_status') == 'match')


def _bc_eye_check(earner, trail):
    """Request #90: how the birth-certificate link looks when it is the household's ONLY open
    point — 'blue', 'amber', or '' (not this case; the old wording stands).

    It reads the rows the decision itself used (``trail['rows']``, filled by `_earner_relationship`:
    the mother's certificate rows, or the IC-number chain's rows for a mother or father), never a
    second scoring, and only when that decision was 'pending' BEFORE TD-390 — a link the decision
    called RED (a deferred earner IC included) keeps today's answer exactly (review F2). Owner
    rule: one GREEN row and one BLUE row whose IC number is EXACT is Probable — 'blue'. Any other
    mix with no RED and no GREY row — B+B included (#78 ruling) — is 'amber'.

    The father counts only through the chain: his patronymic and his certificate row are names
    alone, outside the bands on purpose (`match_bands`, BrightPath #23), so they have no blue.
    The guardian stays out (a TD)."""
    if earner not in ('mother', 'father') or trail.get('ic_deferred') or trail.get('raw') != 'pending':
        return ''
    if not _str_vouches_for_earner(trail.get('str_check'), earner) or not trail.get('rows'):
        return ''
    from .income_engine.match_bands import BLUE, EXACT, GREEN, GREY, RED, link_status
    rows = trail['rows']()
    if link_status(rows['link']) != trail['raw']:
        return ''                                  # not the rows the decision read: no new claim
    child, parent = rows['child'], rows['parent']
    bands = {child['band'], parent['band']}
    if bands & {RED, GREY} or bands == {GREEN}:
        return ''
    other = parent if child['band'] == GREEN else child
    if GREEN in bands and other['band'] == BLUE and other['number'] == EXACT:
        return 'blue'
    return 'amber'


def _place_income_verdict(application, earner, str_doc, student_name, present, utility, rel,
                          reading, evidence, gap, review, *, trail=None):
    """── Place the verdict ──"""
    str_verified, str_failed, str_unsure, str_mismatch = reading
    # ⚠ TD-262 item 1b (R4, owner 2026-09-19): an INCOMPLETE STR cluster — a missing earner IC or
    # birth certificate — used to RETURN here, ahead of BOTH fall-throughs below, so the payslips
    # on file were never looked at. It now offers the salary reading too and keeps whichever is
    # stronger; see `_stronger_income_fact`, which can only RAISE and carries these asks onward.
    # ⚠ AND ONLY WHERE AN STR ACTUALLY EXISTS. With NO STR letter at all, §6 rule 2 above has
    # ALREADY decided this household — on `salary_income_satisfied`, a deliberately STRICTER gate
    # that holds §8's red row for a household with nothing to fall through to. Offering a second,
    # looser reading here would quietly overrule a gate somebody chose on purpose (an unlinked
    # adult's payslip would lift the card off the floor `test_unrelated_earner_ic_...` pins).
    if gap:
        red = _fact('income', 'gap', evidence, gap + review)
        return (_ve._stronger_income_fact(red, application, student_name, present, utility)
                if str_doc is not None else red)
    if str_failed:
        # §6 evidence-driven fall-through, in the salary module for the usual reason (this file is
        # on the oversize ledger): a rejected / wrong-type STR is no STR, so band the household on
        # the salary/benefit documents it did supply. Same one-way edge as the two calls above.
        from .verdict_income_salary import _failed_str_headroom_fact
        return _failed_str_headroom_fact(application, earner, evidence, review)
    # Two states, one answer (they are mutually exclusive — a mismatch is only read off a CURRENT
    # STR). `str_unsure`: Lulus-but-stale or approval-unread → Unsure (amber), not a blue review
    # off incidental greens. `str_mismatch`: an approved STR provably in someone ELSE'S name
    # proves nothing about this household (spec §8), so a human owns the call.
    # ⚠ TD-262 item 1 (R4): each of these used to RETURN here, so the payslips on file were never
    # looked at. They now offer the salary reading too and keep whichever is stronger — see
    # `_stronger_income_fact`, which can only ever RAISE a household.
    if str_unsure or str_mismatch:
        # Request #78, Part D (the owner's rule, after the 17 Nov Academic fix and #804): the item that
        # decides the band leads the tile (`unresolved[0]`). The STR's own item was appended AFTER the
        # earner-IC / relationship items, so it moves to the front; the rest keep their order.
        review = sorted(review, key=lambda i: i['code'] not in _STR_BAND_CODES)
        return _ve._stronger_income_fact(_fact('income', 'recommend', evidence, review),
                                         application, student_name, present, utility)
    if review:
        return _fact('income', 'review', evidence, review)
    # Income GREEN only when the whole cluster adds up: a CURRENT STR whose recipient is
    # the earner + the earner IC present + the relationship CONFIRMED (mother→BC,
    # father→patronymic, guardian→letter). An unconfirmed relationship → a human places it.
    if str_verified and rel == 'match':
        return _fact('income', 'verified', evidence, [])
    # Request #90: the STR is verified and the ONLY open point is a birth-certificate link that is
    # neither confirmed nor disjoint. Say so, instead of "income cannot be document-verified" —
    # which it was. A G+B link with an exact number is Probable (owner); any other amber, Unsure.
    # A gift that does not means-test income keeps its own line (`_income_open_item`).
    from .income_engine import income_test_configured
    eye = (_bc_eye_check(earner, trail or {})
           if str_verified and rel == 'pending' and income_test_configured(application) else '')
    if eye == 'blue':
        return _fact('income', 'review', evidence, [_item('str_verified_bc_eye_check')])
    if eye == 'amber':
        return _fact('income', 'recommend', evidence, [_item('str_verified_bc_eye_check')])
    return _fact('income', 'recommend', evidence, [_income_open_item(application)])
