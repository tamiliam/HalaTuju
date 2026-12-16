"""Whether the household has proved its income: `has_valid_str`, `household_str_status`,
`str_not_breached`, `member_income_evidenced`, `salary_income_satisfied`,
`income_established`, and the declared amount beside them.

⛔ ELIGIBILITY. Every verdict the income rule reaches passes through this module. It was
moved byte-identically at code health H16 and NOT touched; the owner rulings behind it are
TD-262 chunks 1-3, rule-4 items 1 and 1b, F8, and the 2026-09-20 ruling that the cash door
stays off the STR route.

Moved here VERBATIM from `income_engine.py` at code health H16 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.

Changed since the move, deliberately and once: `has_valid_str` now also asks WHOSE STR it is
(TD-285, owner ruling 2026-09-29). Then, on 2026-10-03 (TD-293), its three stored-genuineness
reads moved onto `genuineness.bands.stored_status`, so a malformed value reads as no signal.
And on 2026-10-27 (TD-410, owner option A) an income proof flagged as possibly FAKE no longer shows
income (`income_shown.proof_flagged`); an informal payslip still does, and EPF waits on TD-411.
And on 2026-12-16 (TD-1174 b, owner ruling "pc1") a retired or unable member's no-employer EPF no
longer shows his income (`_member_has_epf_value`, `family_earners.pension_epf_skipped`).
"""
from __future__ import annotations

from ..genuineness.bands import stored_status
from ..document_snapshot import has_live_doc, latest_doc
from ..income_str_ownership import str_check_names_a_stranger
from .identity_checks import _cluster_docs, _member_ic_doc, student_income_ic_check, student_income_proof_check
from .relationships import (effective_working_members, marker_out_of_place, relationship_doc_for,
                            student_name_for_link)
from .salary_figures import _doc_fields, _epf_monthly_salary
from .str_route import STR_FAILED_STATES, STR_NOT_THIS_YEAR_STATES, student_str_check


def has_valid_str(application):
    """True when the household has a VALID STR DOCUMENT on file — approved and at least
    'unconfirmed' currency (a genuine, un-rejected STR), on either income route, AND NOT
    PROVABLY SOMEBODY ELSE'S. A valid STR is the household's own means-test, so it lets a
    working member's DECLARED informal income be ACCEPTED without a payslip (the STR already
    establishes B40 need — P5b). Reads the STR *document* via ``student_str_check``, never the
    ``receives_str`` self-tick.

    ⚠ TD-285 (owner, 2026-09-29: *"close it now, the F8 way"*). Until then this asked only the
    STR's CURRENCY, never WHOSE it was, so a stranger's current STR accepted a family's typed
    figure as a real number — against R5, *"only the family's own STR count"*. It now also asks
    F8's ownership rule (``income_str_ownership.str_check_names_a_stranger``) of the SAME reading:
    a POSITIVE mismatch refuses ONLY when every roster member's IC is on file (owner's F1 ruling,
    2026-09-29: *"we cannot judge" is NOT "stranger"*); a recipient that did not READ, an STR with
    no household IC to compare against (``no_ref``), or one that a missing roster IC might still
    match, still vouches — and the missing IC is asked for. Every caller moves
    together: the Check-2 declared-wage ask, per-capita income on both routes, ``on_str`` (which
    picks the STUDENT's high-utility clarify — ``check2_queries._gap_sets``) and the
    ``income_declared_accepted_str`` evidence code
    (``test_income_whose_str_vouches.py``). No extra read: the ownership rule is applied to the
    ``student_str_check`` already taken here."""
    docs = getattr(application, 'documents', None)
    if docs is None:
        return False
    str_doc = latest_doc(application, 'str')
    if str_doc is None:
        return False
    sc = student_str_check(str_doc)
    if not sc or sc['current_status'] not in ('current', 'unconfirmed'):
        return False
    return not str_check_names_a_stranger(sc, application)


def household_str_status(application):
    """Owner 2026-07-07 — the single, ROUTE-AGNOSTIC "does this household hold a dispositive STR?".
    A genuine, approved, non-breached STR is the government's own means-test, so it settles B40 —
    on EITHER income route, before the route is even considered (STR PRECEDENCE; the CALLER hoists
    it above the route split). Returns ``(grade, member)`` where grade ∈ {'current','unconfirmed'}
    and member is the parent/guardian the recipient resolves to — or ``(None, None)`` when the STR
    is missing, BREACHED (rejected / wrong_type / stale / unreadable, or judged non-genuine), or its
    recipient matches NO household member (a stranger's STR proves nothing here).

    Supersedes ``salary_route_str``: the recipient match is now exhaustive across EVERY parent/
    guardian (name OR nric, independently — done inside ``student_str_check``), so "breached" is a
    LAST resort reached only when all matching attempts fail — not a first read off the declared
    earner. The CALLER still confirms the matched member's relationship to the student before it
    greens (so a matched-but-unrelated recipient can't settle B40)."""
    docs = getattr(application, 'documents', None)
    if docs is None:
        return None, None
    str_doc = latest_doc(application, 'str')
    if str_doc is None:
        return None, None
    # Genuineness guard: a positively non-genuine STR is breached (mirrors str_not_breached).
    auth = stored_status(getattr(str_doc, 'vision_fields', None))           # TD-293
    if auth and auth not in ('genuine', 'likely_genuine'):
        return None, None
    sc = student_str_check(str_doc)
    if not sc or sc['current_status'] not in ('current', 'unconfirmed'):
        return None, None
    if sc['name_status'] == 'match' or sc['nric_status'] == 'match':
        return sc['current_status'], sc['member']
    return None, None


def str_not_breached(application):
    """True when a genuine, NON-BREACHED STR is on file — approved-ish (any currency state EXCEPT
    wrong_type / rejected / unread) and not judged non-genuine. Mirrors the officer cockpit's
    ``strNotBreached`` (officerCockpit.ts): a non-breached STR makes the salary-route documents
    SUPPORTIVE, not compulsory, on EITHER route (owner 2026-07-05: "STR not breached → no full salary
    docs needed"). BROADER than ``has_valid_str`` (current/unconfirmed AND not provably a
    stranger's, TD-285), and this predicate stays recipient-agnostic on purpose (F8 — see
    ``income_str_ownership``). Keeps the consent gate + the student's wizard checklist in step
    with what the student is SHOWN — otherwise the docs box says "not required" while the gate blocks.

    ⚠ TD-403 (owner ruling 2026-10-26): an STR counts only if it is from THIS year. A stale-but-genuine
    STR used to be 'not breached' here, so a 2024 STR in the earner's own name completed his cluster
    and passed the gate on both routes. An earlier year ('stale') and a later one ('future') are now
    breached; an STR whose year did not read ('unconfirmed') still is not (Probable — officer checks)."""
    docs = getattr(application, 'documents', None)
    if docs is None:
        return False
    str_doc = latest_doc(application, 'str')
    if str_doc is None:
        return False
    sc = student_str_check(str_doc)
    cs = (sc or {}).get('current_status', '')
    # failed (TD-718: a received / appeal-pending page too), or not this year's
    if not cs or cs in STR_FAILED_STATES + STR_NOT_THIS_YEAR_STATES:
        return False
    auth = stored_status(getattr(str_doc, 'vision_fields', None))           # TD-293
    return not (auth and auth not in ('genuine', 'likely_genuine'))   # a positive non-genuine call → breached


def str_recipient_matched(application):
    """True when the live STR's recipient MATCHED a household member's card on name or NRIC (or the
    IC-number chain confirmed it) — the STR is provably this family's. Currency and genuineness are
    ``str_not_breached``'s question, not this one's (TD-402)."""
    str_doc = latest_doc(application, 'str') if getattr(application, 'documents', None) is not None else None
    sc = student_str_check(str_doc) if str_doc is not None else None
    return bool(sc and 'match' in (sc.get('name_status'), sc.get('nric_status')))


def str_confirmed_current(application):
    """True when the household's latest live STR reads as CURRENT — approved AND showing a payment
    this cycle. This is the exact criterion the Action-Centre ``str_not_current`` request asks the
    student to satisfy ("confirm it's approved AND being paid"). An 'unconfirmed' (Lulus but no
    payment date), 'unreadable', 'stale' or rejected STR is NOT current — so re-uploading one must not
    silence that ask (the SUBMISSION gate still accepts it as Probable; only the request stays open)."""
    docs = getattr(application, 'documents', None)
    if docs is None:
        return False
    str_doc = latest_doc(application, 'str')
    if str_doc is None:
        return False
    sc = student_str_check(str_doc)
    return bool(sc and sc['current_status'] == 'current')


def _salary_slip_not_wrongtype(doc) -> bool:
    """True unless the doc's stored genuineness says it isn't a salary slip at all ('not_salary' —
    a MyKad/other doc in the slot, #47). FAIL-OPEN: no authenticity signal (unscored / pre-model),
    'genuine', or 'suspect' (informal) → True. So an unscored legacy slip counts unchanged; only a
    slip EXPLICITLY scored not_salary is excluded."""
    from ..genuineness.bands import canonical_status
    raw = stored_status(getattr(doc, 'vision_fields', None))                # TD-293
    return not canonical_status(raw, 'salary_slip').startswith('not_')


def usable_salary_slip(application, member) -> bool:
    """A salary_slip tagged to *member* that reads as an actual payslip — the #47 fix: a doc scored
    'not_salary' (a MyKad/other doc in the salary-slip slot) no longer satisfies the income-proof
    requirement. SOFT: the miss becomes a Check-2 're-upload the payslip' item, never a hard trap.
    TD-410 (owner 2026-10-27, option A): a slip flagged as possibly FAKE no longer counts either
    (`income_shown.proof_flagged`); an INFORMAL slip (`suspect`, family `informal`) and one with no
    genuineness signal still do.
    Job-list split: a recently unemployed member's slip older than 12 months does not count
    (``freshness.slip_too_old_for_member``)."""
    from ..income_shown import proof_flagged
    from .freshness import slip_too_old_for_member
    return any(not proof_flagged(d, 'salary_slip')
               and not slip_too_old_for_member(application, d, member=member)
               for d in _cluster_docs(application, member, 'salary_slip'))


def _member_has_epf_value(application, member) -> bool:
    """A readable EPF statement tagged to *member* — a monthly-salary figure could be derived
    (including 0.0 for an all-zeros / lapsed account). It documents the member's income situation,
    so it counts as income evidence for the gate (owner 2026-07-25). TD-410's `proof_flagged` is read
    here but exempts EPF until TD-411 (the scorer's not_epf on a recognised statement).
    TD-1174 (b): a no-employer EPF of a retired or unable member (``family_earners.pension_epf_skipped``)
    has no figure for him, as in ``earner_monthly_income`` and ``income_shown``."""
    from ..family_earners import pension_epf_skipped
    from ..income_shown import proof_flagged
    return any(_epf_monthly_salary(_doc_fields(e)) is not None and not proof_flagged(e, 'epf')
               and not pension_epf_skipped(application, member, _doc_fields(e))
               for e in _cluster_docs(application, member, 'epf'))


def member_income_evidenced(application, member) -> bool:
    """True when a working member's income is SHOWN — ANY ONE way (owner 2026-07-25):
      - a usable salary slip (not a wrong-type doc), OR
      - a readable EPF (KWSP) statement, OR
      - a DECLARED average amount backed by a supporting letter (``income_support_doc`` — a school /
        ketua-kampung / penghulu / employer letter), OR
      - a non-breached household STR (the government means-test standing in, P3 precedence).

    ⚠ THE FOURTH ARM IS A SUBMISSION-GATE SHORTCUT ABOUT THE HOUSEHOLD, NOT A STATEMENT ABOUT
    THIS MEMBER (owner 2026-09-19, ``docs/decisions.md``). An STR is evidence that the HOUSEHOLD
    is B40; it says nothing about what this earner earns, and a working adult's income proof is
    ADDITIONAL to a proven STR, never replaced by it. So a PER-EARNER cue — the student's green
    tick, the officer's per-member slot — must NOT read this predicate as "this member's income
    is shown". The web's student-side cue deliberately carries only the first three arms.

    The SINGLE source for the salary-route "income proof" requirement, read by
    ``member_cluster_complete``. (The submit gate read it too until #90 Sprint 3; the Income card decides there now.) A declared amount ALONE (no letter) does NOT count: it stays 'unproven'
    (Unsure) until the letter lands (owner decision, mirroring ``earner_monthly_income``'s
    ``declared_unproven``) — the assessment never inflates income on an unbacked self-report.

    ⚠ THE FIRST THREE ARMS NOW LIVE IN ``income_shown`` AND THIS IS A PURE RE-EXPRESSION (TD-262
    chunks 2+3). The gate's answer did not move by a single row — ``income_shown(...).shown`` IS
    the OR of the same three predicates, in the same order, and the fourth arm is still OR-ed on
    here and ONLY here. That split is the whole point: the per-earner answer has no STR arm, so
    every per-earner reader (the officer's slot, the chase list, the verdict's evidence line)
    gets the owner's rule, while the household gate keeps the shortcut it has always had."""
    from ..income_shown import income_shown
    return income_shown(application, member).shown or str_not_breached(application)


def any_member_income_evidenced(application) -> bool:
    """True when AT LEAST ONE working member's income is SHOWN any one way
    (``member_income_evidenced``). Deliberately WEAKER than ``member_cluster_complete``: it asks only
    *has this household shown what it earns?*, not *is the earner's relationship to the student
    proven?*.

    It exists for ONE caller — the GRANDFATHERED branch of ``services.application_completeness``
    (BrightPath request #21). That branch is a 5-June-2026 copy of the income bar, frozen as
    ``bool(present & {'str', 'salary_slip', 'epf'})`` — three DOCUMENT TYPES. On 25 July 2026 the
    live rule became "income shown ANY ONE WAY", which added a fourth way with no document of its
    own: a DECLARED average amount backed by an ``income_support_doc`` (a school / ketua-kampung /
    penghulu / employer letter). The frozen copy cannot see that fourth way, so a household that
    proved its income the modern way was told its profile was incomplete — application 144 sat at
    Interview with every officer verdict recorded and could not be accepted (measured on production
    2026-09-07: she was the ONLY submitted application lacking all three legacy proof types).

    ⚠ THIS IS AN OR-ARM, NEVER A REPLACEMENT — see the call site. Every document set the frozen
    rule accepted must keep passing, or a fix for one stuck student un-submits a cohort. Widening
    here can only ever UNBLOCK; it can never newly block.

    ⚠ AND IT MUST NOT BECOME ``member_cluster_complete``. That predicate also demands the earner's
    IC read cleanly AND link to the student (for a mother, through the birth certificate). Applicant
    144's birth certificate scored ``not_birth_certificate`` with every field blank, so her cluster
    is NOT complete and never will be until that document is re-read — and the relationship is the
    REVIEWER's judgement at interview, not a precondition for the reviewer being allowed to work the
    case. Tightening this to the cluster rule re-traps her."""
    return any(member_income_evidenced(application, m)
               for m in effective_working_members(application, any_route=True))


def cluster_income_matched(application, member):
    """TD-402 — a cluster's income is shown on its own (payslip / EPF / declared + letter), or the
    household STR carrying it has had its recipient MATCHED by a card. False only for a cluster
    carried by an STR nobody matched — see ``salary_income_satisfied(str_must_match=True)``."""
    from ..income_shown import income_shown
    return income_shown(application, member).shown or str_recipient_matched(application)


def _cluster_link_status(application, icc):
    """The card's link to the student AS THE STUDENT-SIDE GATES READ IT. OCR-15 part B review: a
    parentage marker only out of place (the card's ``name_status`` 'pending' for that reason alone)
    was 'match' before part B, so every gate built on this cluster stays exactly as today; only the
    reviewer's verdict sees the 'pending' (part B never adds a red, a block or a ticket)."""
    st = icc.get('name_status')
    if st == 'pending' and marker_out_of_place(
            icc.get('member') or '', student_name_for_link(application), (icc.get('name') or '').strip()):
        return 'match'
    return st


def member_cluster_complete(application, member):
    """True when this working member's salary-route income cluster is COMPLETE and COHERENT on its
    own — the unit behind the "one complete, clean earner cluster is enough to submit" gate (owner
    2026-07-08). Requires:
      - the earner's IC present, readable, and LINKING to the student (name_status 'match' — the
        shared patronymic for a father/sibling, the birth certificate for a mother, the letter for
        a guardian);
      - this earner's income SHOWN any one way (``member_income_evidenced``: a usable salary slip,
        a readable EPF, a declared amount + a supporting letter, OR a non-breached household STR);
      - the relationship doc present where required (mother -> birth certificate, guardian ->
        letter; father/sibling need none);
      - NO person-mismatch between the IC and the salary slip.
    A member whose cluster clears this carries the application through the income gate; every OTHER
    member's missing docs or document errors then become soft Check-2 follow-ups (see
    `salary_income_satisfied`)."""
    if not member:
        return False
    ic = _member_ic_doc(application, member)
    if ic is None:
        return False
    icc = student_income_ic_check(ic)
    if not icc or not icc.get('readable') or _cluster_link_status(application, icc) != 'match':
        return False
    if not member_income_evidenced(application, member):
        return False
    from .freshness import slip_too_old_for_member
    for p in _cluster_docs(application, member, 'salary_slip'):
        if slip_too_old_for_member(application, p, member=member):
            continue                  # job-list split, review round 2 (N1): it counts for nothing
        pc = student_income_proof_check(p)
        if pc and 'mismatch' in (pc.get('name_status'), pc.get('nric_status')):
            return False
    rel = relationship_doc_for(member)
    if rel and not has_live_doc(application, rel):
        return False
    return True


def salary_income_satisfied(application, *, str_must_match=False):
    """True when AT LEAST ONE working member has a complete, clean cluster
    (`member_cluster_complete`). This is the "one clean cluster is enough to submit" gate (owner
    2026-07-08): once one earner is fully and coherently documented, every OTHER member's missing
    docs AND document errors (e.g. an extraneous, misread second-parent IC) become soft Check-2
    follow-ups, never submission blockers.

    ROUTE-AGNOSTIC since 2026-07-22 (owner: "it is either STR or salary — either one is fine;
    students may fulfil both but are not required to"). It used to return False off the declared
    salary route, which asked *which radio button did they tick?* instead of *what did they
    actually prove* — so a student who declared STR, had the STR fail the format gate, yet fully
    documented an earner (#116: mother's IC + genuine payslip + a birth certificate linking her to
    the student) was trapped with her salary evidence never even inspected. Earners are resolved
    with ``any_route=True`` because such a student never touches the salary checkboxes.

    NO LONGER confined to the submission gate (2026-08-01). It was — and the sentence that used to
    stand here said so, adding "so widening it moves no verdict and no band". That confinement was
    exactly what let the gate and the verdict disagree about one household: the gate accepted #106's
    salary cluster and let her submit, while `verdict_engine._verdict_income` filed her declared-but-
    absent STR as a hard gap and painted the same household RED. The verdict now calls this
    predicate too (str-proof-spec.md §6 rule 2, the ABSENT-STR case), so **widening it MOVES A
    BAND** — measure the blast radius on production before you touch it. Callers today:
    only `income_established`. The old gate and the old band were the others; #90 Sprint 3 moved both to the
    Income card (`income_gate`, `card_chips_income`).

    ``str_must_match`` (TD-402, 2026-10-25; owner rule with TD-394 — a money gate never passes on a
    document nobody has matched) is the SUBMISSION GATE's form of this question, and only the gate
    passes it. "One clean cluster is enough" lets the gate skip every other requirement — the STR
    route's own earner IC included — so a cluster carried by the household-STR arm alone counts there
    only when a card has MATCHED that STR's recipient. Without it a stranger's STR that F1 cannot
    judge (the re-pointed earner's IC never uploaded) carried the other parent's clean card through.
    The verdict keeps the recipient-agnostic reading (`test_income_evidence_homes`: F8 is a GATE
    ruling, so tightening the predicate the band reads would move a band)."""
    return any(member_cluster_complete(application, m)
               and (not str_must_match or cluster_income_matched(application, m))
               for m in effective_working_members(application, any_route=True))


def income_established(application):
    """True when the household's income is ALREADY established by a clean, dispositive document, on
    EITHER route: a complete salary cluster (`salary_income_satisfied`) OR a valid household STR
    (`household_str_status` — the government's means-test, matched to a parent/guardian). Owner
    2026-07-08: in either case an EXTRANEOUS or misread income document must NOT hard-block
    submission — it becomes a soft Check-2 follow-up. This is the route-agnostic form of "one clean
    cluster is enough"; it also covers the STR twin where the OTHER parent's IC is cross-checked
    against a single-recipient STR and 'mismatches' meaninglessly (a valid father's STR + an
    extraneous mother IC, #28).

    Genuinely route-agnostic since 2026-07-22: `salary_income_satisfied` no longer returns False
    off the declared salary route, so a FAILED STR plus a complete salary cluster now establishes
    income (#116) — which is what this docstring promised all along."""
    if salary_income_satisfied(application):
        return True
    grade, _member = household_str_status(application)
    return grade is not None


def declared_amount(application, member):
    """A working member's DECLARED average monthly income (RM, int > 0) from the income
    wizard, or None. Stored in ``ScholarshipApplication.income_declared = {member: amount}``.
    Tolerant of a blank/None/garbage value."""
    raw = getattr(application, 'income_declared', None)
    if not isinstance(raw, dict):
        return None
    try:
        amt = int(raw.get(member))
    except (TypeError, ValueError):
        return None
    return amt if amt > 0 else None


def has_income_support_doc(application, member):
    """True when a supporting income document is on file for this member AND IT READ —
    an ``income_support_doc`` (an employer/wage letter, bank statements showing income, OR a
    community/penghulu letter; D1 flexible evidence, any ONE suffices). Backs a DECLARED
    amount for a non-STR household. Accepts a doc tagged to the member OR untagged
    (household-level) — an Action-Centre request upload may land without a member tag, and
    one family-level supporting letter is enough under the flexible-evidence rule.

    **V1 (finding #2):** mere PRESENCE no longer counts — a blank/wrong image used to "prove"
    a declared informal income. The doc must have been READ: its stored ``student_verdict``
    (from the field-extraction on upload) is ``'ok'`` (a real support document with at least
    one field). A doc that read nothing (``'wrong_doc'``) or was never scanned does NOT clear
    the gap, so Check 2 keeps asking for real evidence.

    The reading lives in ``income_shown`` (TD-262 chunks 2+3) so the per-earner answer and this
    predicate can never disagree about which letters are in scope. TD-410: a letter flagged as
    possibly fake backs nothing (`proof_flagged`), as on the student's wizard."""
    from ..income_shown import income_support_doc_read, income_support_docs, proof_flagged
    return any(income_support_doc_read(d) and not proof_flagged(d, 'income_support_doc')
               for d in income_support_docs(application, member))
