"""The semester-result gap, and the EPF corroboration of employment.

Moved here VERBATIM from `income_engine.py` at code health H16 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`. TD-218 (2026-10-02) then
moved one read in `semester_result_gap` onto `heading_for`, answer for answer; 2026-10-28 then
excused a holder of completed tertiary results from its legacy arm (an outcome change, see there).
"""
from __future__ import annotations

from .gaps import check2_member_occupation
from .identity_checks import _cluster_docs
from .informal import informal_payslip_claimed, member_is_informal
from apps.courses import public as courses_public
from .occupation import _NON_EARNING_OCC, _docs_or_none, _has_read_doc


# The post-SPM pathways that run MULTI-YEAR (owner 2026-07-08): a student who joined one of these
# in a PREVIOUS year is a continuing student and owes their latest semester result (CGPA).
# Matriculation and Asasi are 10-MONTH programmes — a past intake there means COMPLETED, not
# continuing, so no semester-result request applies.
_MULTI_YEAR_PATHWAYS = frozenset({'stpm', 'pismp', 'poly', 'university'})


def semester_result_gap(application):
    """A CONTINUING student with no current-semester result slip that READ on file → ask for the
    latest CGPA. Continuing means (owner 2026-07-08, post-SPM focus):
      * the chosen pathway is MULTI-YEAR (STPM / PISMP / Poly / UA diploma — `_MULTI_YEAR_PATHWAYS`)
        AND the offer's normalised ``reporting_date`` is a year OLDER than the cohort (the same
        past-intake signal the continuing-STPM award rule uses); Matric/Asasi (10-month) excluded —
        a past intake there = completed, a different conversation; or
      * the legacy arm: the student DECLARED STPM (``heading_for`` — in Form 6 by definition, and
        Form 6 runs in semesters; TD-218 keeps this on the declaration because the question is
        where she is studying, not which results she holds). Rarely fires: the programme
        currently processes post-SPM applicants.
        EXCEPT (2026-10-28) a student who HOLDS completed tertiary results
        (``results_route.held_kind`` — STPM, or Matriculation / Asasi / Diploma): since the third
        results route an STPM COMPLETER also declares STPM, and she has left Form Six, so there is
        no semester to report. It is the very test ``higher_owed`` uses to ask her for her STPM
        results, so no student is ever treated as "holds STPM" by one ask and "in Form Six" by
        the other (#254/#265: the semester ask surfaced the moment the owed-higher ask cleared).
    Clears when a ``semester_result`` field-extracts."""
    docs = _docs_or_none(application)
    if docs is None or _has_read_doc(application, 'semester_result'):
        return False
    prof = getattr(application, 'profile', None)
    if courses_public.heading_for(prof) == 'stpm':
        from ..results_route import held_kind
        if not held_kind(application):
            return True
    pathway = (getattr(application, 'chosen_pathway', '') or '').strip().lower()
    if pathway not in _MULTI_YEAR_PATHWAYS:
        return False
    # Shared with the award rule (pathway_engine.started_before_cohort) — this used to read
    # `reporting_date` directly, the same duplicated test, and so was silently wrong for the same
    # students: #123 (continuing STPM, NULL date) was never asked for his semester result.
    from ..pathway_engine import started_before_cohort
    return started_before_cohort(application)


def _doc_authenticity(doc):
    """The stored genuineness result for a document ({} when unscored)."""
    from ..genuineness.bands import stored_authenticity
    return stored_authenticity(getattr(doc, 'vision_fields', None))          # TD-293


def slip_epf_evidence(application, member):
    """Does this member's PAYSLIP show a KWSP/EPF deduction? → 'yes' | 'no' | 'unknown'.

    The slip answers the question we were guessing at (owner, 2026-07-14). A KWSP line means the
    earner contributes, so an EPF statement exists and is worth asking for. A slip we have READ that
    shows no KWSP line means he doesn't contribute — asking for the statement would be another dead
    end, the very thing the ask-first rule exists to prevent.

    'unknown' when no slip has been scored (a legacy doc, or a read that failed): we cannot tell, so
    the caller keeps today's behaviour rather than silently dropping a legitimate ask. Only a
    POSITIVE read of a slip with no KWSP line suppresses.

    A slip too old to count for a recently unemployed member (``freshness.slip_too_old_for_member``)
    counts for nothing here either (job-list split, review round 2, S2).
    """
    from .freshness import slip_too_old_for_member
    seen = False
    for doc in _cluster_docs(application, member, 'salary_slip'):
        if slip_too_old_for_member(application, doc, member=member):
            continue
        markers = ((_doc_authenticity(doc) or {}).get('markers') or {})
        if 'kwsp' not in markers:
            continue                      # unscored, or scored before the marker existed
        seen = True
        if markers.get('kwsp'):
            return 'yes'                  # any slip showing KWSP settles it
    return 'no' if seen else 'unknown'


def employed_epf_members(application):
    """Members with a salary slip but no EPF on file → the per-member OPTIONAL request for the EPF
    as standard corroboration (mirrors ``unemployment_epf_members``). Per-member so the request is
    TAGGED to that person (an EPF belongs to a specific member; a memberless request lands
    blank-tagged). Soft; never a gate.

    The ask is driven by the PAYSLIP first (owner, 2026-07-14) — the document knows, the job title
    only guesses:

      slip shows a KWSP line   → ASK. He contributes; the statement exists.
      slip read, no KWSP line  → DON'T. He doesn't contribute; the request would dead-end.
      slip not scored (legacy) → fall back to the occupation heuristic: skip an informal earner
                                 unless the student has told us he does have a payslip/EPF.

    The occupation gate is the FALLBACK now, not the rule. As the rule it meant #126's father — a
    'driver' — would never be asked for his EPF even once his payslip arrived: the same suppression
    that trapped him, biting one step later.
    """
    docs = _docs_or_none(application)
    if docs is None:
        return []
    out = []
    claimed = informal_payslip_claimed(application)
    # #117 side-finding: this loop was ('father', 'mother') only, so the per-member codes
    # guardian_epf_missing / brother_epf_missing / sister_epf_missing (already in _MEMBER_EPF_CODE)
    # were UNREACHABLE — a working sibling/guardian with a payslip but no EPF was never asked. Widen
    # to every role on the roster, one member per role (the first entry left once a studying sibling
    # is set aside, via check2_member_occupation), as gaps.household_status_gaps reads it.
    members = ['father', 'mother']
    seen = set()
    for m in (getattr(application, 'other_family_members', None) or []):
        if isinstance(m, dict):
            role = m.get('role', '')
            if role in ('guardian', 'brother', 'sister') and role not in seen:
                seen.add(role)
                members.append(role)
    from .freshness import slip_too_old_for_member
    from ..family import BENEFIT_OCC
    from ..family_earners import reads_before_job_split
    old_case = reads_before_job_split(application)       # as on live: an old case, or the dry run's before
    for member in members:
        occ = check2_member_occupation(application, member)   # pick 4a: studying sibling aside
        if not occ or occ in _NON_EARNING_OCC:
            continue
        if occ in BENEFIT_OCC and not old_case:
            continue      # job-list split (R1): plain retired / unable earns nothing on a new case
        # Review round 2 (S2): a slip too old to count for a recently unemployed member is no slip.
        has_slip = any(not slip_too_old_for_member(application, d, member=member)
                       for d in docs.filter(doc_type='salary_slip', household_member__in=[member, ''],
                                            superseded_at__isnull=True))
        has_epf = docs.filter(doc_type='epf', household_member__in=[member, ''],
                              superseded_at__isnull=True).exists()
        if not has_slip or has_epf:
            continue
        evidence = slip_epf_evidence(application, member)
        if evidence == 'no':
            continue                      # the slip says he doesn't contribute — don't dead-end him
        if evidence == 'unknown' and member_is_informal(application, member) and not claimed:
            continue                      # can't read the slip → the old ask-first caution stands
        out.append(member)
    return out


def employed_epf_gap(application):
    """True when any employed parent has a salary slip but no EPF (boolean form of
    ``employed_epf_members``)."""
    return bool(employed_epf_members(application))
