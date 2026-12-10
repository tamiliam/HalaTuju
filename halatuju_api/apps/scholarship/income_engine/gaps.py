"""Per-member and per-parent income status, and the gaps each one raises.

Moved here VERBATIM from `income_engine.py` at code health H16 (2026-09-20).
That move was moves only: not a line of the body was reworded then. See `__init__.py`.
Later changes: request #864 added `_studying_sibling_on_other`; Check 2 pick 4a (2026-12-01) split
`_status_for` out of `member_income_status`, added `check2_entries`, `_entry_code` and
`check2_member_occupation`, and changed `_studying_sibling_on_other` and `household_status_gaps`.
"""
from __future__ import annotations

from ..document_snapshot import has_live_doc
from .identity_checks import chain_verified_earner
from .occupation import _member_occupation


# ── Full-household-income completeness (reviewer-query automation S1) ─────────
# The sponsor counts the FULL household income, but apply only collects the ONE declared
# earner's documents — so reviewers repeatedly ask, by hand, for the OTHER parent's payslip
# (when they work) or their status (when their slot is blank). This is deterministic: every
# parent must be EITHER marked non-earning (status known) OR have income evidence on file.

def _member_income_documented(application, member):
    """True when this member's income has been SHOWN — the per-earner answer (``income_shown``:
    a usable payslip, a readable EPF, or a declared amount backed by a letter that read) — or the
    IC-number chain confirms them.

    ⚠ IT READS, IT NO LONGER COUNTS (TD-262 chunks 2+3, findings F1 / F4 / F5). It used to ask
    ``_cluster_docs(...).exists()`` — document PRESENCE — while the submission gate asked whether
    the document could be READ, so the two answered differently about the same household and the
    chase list went quiet on exactly the families the gate was holding shut: a BLANK EPF and a
    ``not_salary`` photo each read 'satisfied' (F4 / F5), and income proved the owner's third way
    (a declared amount + a letter that read) read 'need_proof' and was chased for a payslip the
    family cannot produce (F1, application 144). Both directions are now the gate's own
    answer.

    ⚠ IT STILL DOES NOT COUNT AN STR, AND THAT IS THE OWNER'S RULING, NOT AN OVERSIGHT. An STR
    (Sumbangan Tunai Rahmah) proves the HOUSEHOLD's B40 / welfare status; it neither quantifies
    nor even mentions this member's own pay or pension. So for building the household's SALARY
    PICTURE (owner 2026-07-16 — "the STR route shouldn't prevent the system from getting a
    complete salary picture of the household") an STR-recipient parent is still 'undocumented'
    and IS inquired about. It falls out for free here: ``income_shown`` has no STR arm. This
    governs only the soft completeness ASKS (pension / informal / formal-slip); it never touches
    the income verdict or the submission gate, where the STR stays dispositive."""
    from ..income_shown import income_shown
    if income_shown(application, member).shown:
        return True
    if member in ('mother', 'father') and chain_verified_earner(application, member):
        return True
    return False


def _parent_has_income_evidence(application, member):
    """True when income evidence covers this parent for the MEANS TEST: their income is SHOWN
    (``_member_income_documented``) OR — on the STR route — they are the single STR earner with an
    STR doc on file. Used by ``parent_income_status`` / ``member_income_status`` (whether a member's
    economic status is 'known', which the household-size tick keys off) and the STR-route reads.

    For the SALARY-PICTURE completeness asks (pension / informal / formal-slip) use
    ``_member_income_documented`` instead — an STR must not silence those (owner 2026-07-16)."""
    if _member_income_documented(application, member):
        return True
    route = (getattr(application, 'income_route', '') or '').strip()
    if (route == 'str'
            and (getattr(application, 'income_earner', '') or '').strip() == member
            and has_live_doc(application, 'str')):
        return True
    return False


def parent_income_status(application, member):
    """One parent's income-completeness verdict (member = 'father' | 'mother'):
      'satisfied'  — non-earning status is recorded (homemaker/deceased/…), OR income
                     evidence is on file;
      'need_proof' — an EARNING occupation is recorded but NO income document covers them
                     (ask for that parent's salary slip / EPF);
      'need_status'— the parent's slot is blank (no occupation), so we don't know whether
                     they earn (ask their work/status — the "why one earner" question).
    Tolerant of a test double missing the roster columns."""
    from ..family import NON_EARNING
    occ = (getattr(application, f'{member}_occupation', '') or '').strip()
    if occ in NON_EARNING:
        return 'satisfied'                       # status known, non-earning → answered
    if _parent_has_income_evidence(application, member):
        return 'satisfied'                       # documented income on file
    if occ:
        return 'need_proof'                      # earning occupation, no income doc
    return 'need_status'                         # blank slot → ask their work/status


def parent_income_gaps(application):
    """The household-income completeness gaps across BOTH parents, as
    ``[{'member': 'father'|'mother', 'need': 'proof'|'status'}, …]`` (empty when both are
    satisfied). Drives the auto-raised reviewer queries that today are typed by hand.
    (Superseded by ``household_status_gaps``; kept for any parent-only callers.)"""
    gaps = []
    for member in ('father', 'mother'):
        status = parent_income_status(application, member)
        if status == 'need_proof':
            gaps.append({'member': member, 'need': 'proof'})
        elif status == 'need_status':
            gaps.append({'member': member, 'need': 'status'})
    return gaps


def member_income_status(application, member):
    """Income-completeness verdict for ANY roster member (father/mother/guardian/brother/sister),
    from the roster occupation + income evidence. Same states as ``parent_income_status``:
    'satisfied' | 'need_proof' | 'need_status'. Reads the occupation via ``_member_occupation``
    (father/mother columns; guardian/brother/sister from the FIRST ``other_family_members`` entry of
    that role). Any member can come out 'need_status': a blank parent slot, a role with no entry, or
    an entry whose occupation was left empty all read as ''. ``household_status_gaps`` turns only
    'need_proof' into a gap for a guardian/brother/sister, so a blank one there is never asked."""
    return _status_for(application, member, _member_occupation(application, member))


def _status_for(application, member, occ):
    """``member_income_status`` for a given occupation code ``occ`` (pick 4a): the same states,
    worked out from ``occ`` and the member's income evidence. ``member_income_status`` passes the
    first entry of the role, so its answer is unchanged; the Check 2 chase passes the first entry
    left once the studying siblings are set aside (``check2_member_occupation``)."""
    from ..family import NON_EARNING
    if occ in NON_EARNING:
        return 'satisfied'
    if _parent_has_income_evidence(application, member):
        return 'satisfied'
    if occ:
        return 'need_proof'
    return 'need_status'


def check2_entries(application, role):
    """The ``other_family_members`` entries of ``role`` that the Check 2 chase reads (pick 4a), in
    list order. For a brother or sister, an entry on 'other' whose typed text says the sibling
    studies (``studying.says_studying``) is left out: we do not chase a student for a salary slip
    or treat them as an earner. Decided per sibling, never "first sibling only". Every other entry
    is kept, so a real job code is never treated as studying, and a guardian, or an 'other' entry
    with no helpful text, is read exactly as before. Read only by the Check 2 asks; the verdict,
    the submit gate and eligibility never call it. Never raises on a junk entry: a non-dict is
    skipped (as before) and a non-string occupation is never 'other', so the entry is kept."""
    from .studying import says_studying
    out = []
    for m in (getattr(application, 'other_family_members', None) or []):
        if not isinstance(m, dict) or m.get('role') != role:
            continue
        if (role in ('brother', 'sister') and _entry_code(m) == 'other'
                and says_studying(m.get('occupation_other'))):
            continue
        out.append(m)
    return out


def _entry_code(entry):
    """The occupation code of one ``other_family_members`` entry, read as ``_member_occupation``
    reads it ('' for a missing or empty value). A non-string value reads as '' (blank) instead of
    raising, so a junk entry can never crash a Check 2 sync (pick 4a, review round 1)."""
    occ = entry.get('occupation', '') or ''
    return occ.strip() if isinstance(occ, str) else ''


def check2_member_occupation(application, member):
    """The occupation code the Check 2 chase reads for ``member`` (pick 4a): for a father or
    mother, exactly ``_member_occupation``; for anyone else, the first entry left by
    ``check2_entries`` ('' when none is left). For a guardian that is the first entry, as before."""
    if member in ('father', 'mother'):
        return _member_occupation(application, member)
    left = check2_entries(application, member)
    return _entry_code(left[0]) if left else ''


def _studying_sibling_on_other(application, role, occs=None):
    """True when ``role`` is a brother or sister, EVERY listed entry of that role is either 'other'
    or a recorded non-earning code (``family.NON_EARNING``), at least one is 'other', AND the
    student has said at least one sibling studies (``siblings_in_school`` or ``siblings_in_tertiary``
    above 0; None reads as 0; a test double without the columns reads as 0).

    Request #864: the profession list has no 'student' code, so a studying sibling lands on 'other'
    and was chased for a salary slip. We do not chase a student for a payslip. Only the automatic
    'proof' gap is dropped; the reviewer can still ask by hand. Parents, guardians and siblings with
    a real job code are untouched. This rule does not read the typed 'other' text itself; pick 4a
    does that first (``check2_entries``) and passes the entries left as ``occs``, so this rule now
    covers the 'other' entries whose text says nothing helpful (empty, or unclear).

    This exception reads every entry it is given, not just the first (review D1): when any entry
    holds a real job code or is blank (not known to be non-earning), it returns False and so never
    removes an ask, whatever the list order. It only ever REMOVES an ask; it never raises one.
    Whether an ask is raised at all still comes from the FIRST entry left (``_status_for``). So
    ['', 'factory'] and ['unemployed', 'factory'] raise no ask (the working sibling is not asked),
    and ['', 'other'] raises none either. That first-entry limit is older than #864 and is not
    fixed here.

    Family list D1: on a version 2 row the two counts are "studying NOW" (school + college now); a
    sibling who only FINISHED (``siblings_finished_tertiary``) does not excuse. A version 1 row keeps
    today's reading. Still household-wide, not per sibling."""
    if role not in ('brother', 'sister'):
        return False
    from ..family import NON_EARNING, _roster_occupations
    if occs is None:
        occs = _roster_occupations(application, role)
    occs = occs or []
    if 'other' not in occs or not all(o == 'other' or o in NON_EARNING for o in occs):
        return False
    school = getattr(application, 'siblings_in_school', None) or 0
    tertiary = getattr(application, 'siblings_in_tertiary', None) or 0
    return school > 0 or tertiary > 0


def household_status_gaps(application):
    """P2 — income-completeness gaps across the WHOLE household, not just the parents: father,
    mother, AND each ``other_family_members`` earner (guardian/brother/sister). Generalises
    ``parent_income_gaps`` so a working guardian/sibling with no income document is chased for
    proof too (the sponsor counts the full household income). ``[{'member','need'}]``, empty when
    all satisfied. Other members only ever surface 'proof': a blank one is not asked its status.

    Pick 4a: a brother or sister on 'other' whose typed text says they study is set aside first
    (``check2_entries``), per sibling. When every entry of the role is set aside there is no gap;
    otherwise the role is decided on the entries left, exactly as before for those entries.
    Setting entries aside only ever removes a gap, never adds one: only 'other' entries go, and
    an 'other' first entry was either asked or covered by #864, which still holds on what is left.

    Request #864 exception: a brother or sister role gets no 'proof' gap when every entry left of
    that role is 'other' or non-earning (at least one 'other') and a sibling is counted as studying
    — see ``_studying_sibling_on_other``. The exception reads every entry left: one with a real job
    code or a blank one stops it, so it never removes that gap. But the gap itself is decided on
    the FIRST entry left only (an older limit, not fixed here): when that entry is blank or
    non-earning, no 'proof' gap is raised even if a later entry holds a real job code."""
    gaps = []
    for member in ('father', 'mother'):
        st = member_income_status(application, member)
        if st == 'need_proof':
            gaps.append({'member': member, 'need': 'proof'})
        elif st == 'need_status':
            gaps.append({'member': member, 'need': 'status'})
    seen = set()
    for m in (getattr(application, 'other_family_members', None) or []):
        if not isinstance(m, dict):
            continue
        role = m.get('role', '')
        if role in ('guardian', 'brother', 'sister') and role not in seen:
            seen.add(role)
            occs = [_entry_code(e) for e in check2_entries(application, role)]
            if not occs:                                         # pick 4a: every one studies
                continue
            if _studying_sibling_on_other(application, role, occs):   # request #864
                continue
            if _status_for(application, role, occs[0]) == 'need_proof':
                gaps.append({'member': role, 'need': 'proof'})
    return gaps
