"""The INCOME fact's head (``verdict_engine._verdict_income``) and the bills' soft context
(``verdict_engine._utility_context``), moved out of ``verdict_engine``.

⚠ WHY THIS IS A MODULE (TD-1077, batch 65, 2026-12-17). ``verdict_engine.py`` kept growing and was
split by route: the STR route's two functions went to ``verdict_income_str`` in batch 63; the two
functions here are the rest of the income fact. A PURE MOVE: both bodies are byte for byte the
lines that were in ``verdict_engine``, under the same names, in the same order. No rule,
threshold, code or order changed.

``verdict_engine`` keeps a lazy seam under each name, so ``build_verdict``, every reader of
``verdict_engine._verdict_income`` / ``verdict_engine._utility_context`` and every by-value import
of ``_utility_context`` (``verdict_income_salary``, ``verdict_income_str``) still reach the code
here. ``verdict_engine`` imports this module lazily, so the edge is one-way at import time (the
``verdict_income_str`` pattern).

⚠ BY-VALUE NAMES. ``_verdict_income`` below calls ``_utility_context`` (this module's own) and
``_str_precedence_verdict`` / ``_latest_doc`` / ``_present_doc_types`` (imported here by value
from ``verdict_engine``). A test that counts or patches one of them for ``_verdict_income`` must
patch THIS module's name as well (``test_utility_context_once``).

The five ``# SOFT`` lines in ``_utility_context`` are read by ``tests/test_fact_bands.py``, which
reads the markers from every ``verdict*.py`` file (batch 65), so they still pin ``SOFT_EVIDENCE``.
"""
from __future__ import annotations

from .verdict_engine import (_fact, _item, _latest_doc, _present_doc_types,
                             _str_precedence_verdict)


def _utility_context(application):
    """Soft, officer-facing income context from the utility bills (never a gate): the
    combined water+electricity per-capita as a B40 proxy, + an arrears hardship signal.
    Imperfect — surfaced as evidence the coordinator weighs, not a verdict driver."""
    from .income_engine import (utility_per_capita, utility_hardship,
                                unemployment_corroborated_members, household_size_shortfall)
    # Every code emitted here is SOFT evidence — it must sit in officerCockpit.ts SOFT_EVIDENCE
    # (blue needs a green). The `# SOFT` markers are machine-pinned by the jest guard test
    # `soft-evidence-drift.test.ts`; tag any new soft code the same way.
    items = []
    pc = utility_per_capita(application)
    if pc and pc['signal'] == 'b40':
        items.append(_item('utility_percapita_b40', amount=int(round(pc['per_capita']))))  # SOFT
    elif pc and pc['signal'] == 'high':
        items.append(_item('utility_percapita_high', amount=int(round(pc['per_capita']))))  # SOFT
    if utility_hardship(application):
        items.append(_item('utility_hardship'))  # SOFT
    # Phase 2B (P7): an EPF (all-zeros / lapsed) corroborating a member's unemployment — soft
    # reviewer evidence for the "why little income" story. Household context, both routes; never a gate.
    corroborated = unemployment_corroborated_members(application)
    if corroborated:
        items.append(_item('unemployment_epf_corroborated', members=corroborated))  # SOFT
    # Phase 2C (P4): the people described outnumber the stated household size → the per-capita
    # denominator may be too small (income overstated). Soft reviewer flag to confirm; never a gate.
    hs = household_size_shortfall(application)
    if hs:
        items.append(_item('household_size_confirm', described=hs['described'], size=hs['size']))  # SOFT
    return items


def _verdict_income(application):
    """Income Check-1 (item 3): the guided wizard says which documents the family
    needs (income_engine.income_requirements); this assembles whether they're present,
    whether the EARNER is the student's family (father=patronymic, mother=Birth
    Certificate, guardian=letter), and places the verdict:

      - STR route, all compulsory present + relationship OK → 'verified' (gold standard).
      - salary route assembled → 'recommend' (a human still places the B40 amount call).
      - a compulsory DOC missing → 'gap'; a relationship/check that FAILS → 'review'.
      - **never blocks** a genuinely poor family: an informal/no-EPF earner whose income
        can't be document-proven gets 'recommend' + `income_unverified_needs_interview`,
        which the officer confirms via the interview (lifestyle, household, burden).

    Wizard not walked yet → 'review' (`income_earner_undeclared`), unless a present,
    name-matched STR already settles it on its own.

    The SALARY route delegates to ``_verdict_income_salary`` (multi-earner); the declared STR
    route's four steps live in ``verdict_income_str`` (audit sprint A3.4, a pure move)."""
    from .income_engine import student_name_for_link, salary_income_satisfied
    # Lazy: `verdict_income_salary` and `verdict_income_str` import this module's `_fact` /
    # `_item` primitives, so the edge has to be one-way at import time (the `income_engine` pattern).
    from .verdict_income_salary import verdict_income_salary
    from .verdict_income_str import str_route_income_fact
    evidence = list(utility := _utility_context(application))  # TD-287
    present = _present_doc_types(application)
    # IC-aware (#88): prefer the student's verified IC read when the typed name lacks the
    # patronymic connector, so the father link doesn't silently die on a typing habit.
    student_name = student_name_for_link(application)
    earner = (getattr(application, 'income_earner', '') or '').strip()
    route = (getattr(application, 'income_route', '') or '').strip()

    # STR PRECEDENCE (owner 2026-07-07): a genuine, approved, non-breached STR whose recipient
    # matches ANY parent/guardian settles B40 before the income route is even considered — the
    # salary route is explored ONLY when no such STR exists. Route- and tag-agnostic, so a
    # misfiled route/earner (e.g. #45 on the salary route with the STR tagged 'mother') no longer
    # drops a genuine-STR household to salary.
    settled = _str_precedence_verdict(application, utility)
    if settled is not None:
        return settled

    str_doc = _latest_doc(application, 'str')

    # Salary (non-STR) route → multi-earner path.
    if route == 'salary':
        return verdict_income_salary(application, student_name, present, utility=utility)

    # Wizard not walked → no income information at all yet. Like a missing IC / slip /
    # offer, "nothing provided" is a hard red (can't verify), not a soft amber — the
    # student must complete the income wizard (and its docs) before we can check anything.
    if not earner or not route:
        return _fact('income', 'gap', evidence, [_item('income_earner_undeclared')])

    # ── Declared STR route, NO STR letter at all → judge what they SUPPLIED (2026-08-01) ──
    # str-proof-spec.md §6 rule 2 has always said the STR fails and the salary route is evaluated
    # when the STR is "rejected / wrong_type / ABSENT". Only the first two were implemented: an
    # absent STR filed `income_proof_missing` as a hard gap and returned RED below, before the §6
    # fall-through could run. So a family that ticked "STR" and then documented an earner properly
    # was judged on WHAT THEY DECLARED instead of WHAT THEY SUPPLIED — while `income_established`,
    # the SUBMISSION gate, read the same household as satisfied and let them through. That
    # disagreement is the whole defect (#106: father's IC + payslip, submitted fine, then red).
    #
    # GATED on a complete cluster, deliberately, and on the SAME predicate the submission gate
    # uses — one derivation, not a second copy of "is there salary evidence?" (a divergent second
    # copy is how the two surfaces came to disagree in the first place). The gate is also what
    # holds §8's 🔴 row: with no STR *and* no salary evidence there is "no usable income evidence
    # at all", which stays RED and keeps asking for the STR.
    if str_doc is None and salary_income_satisfied(application):
        return verdict_income_salary(application, student_name, present, True, utility)

    # ── The declared STR route: earner IC, relationship, the STR document, then the verdict ──
    # Moved whole to `verdict_income_str` (audit sprint A3.4) — four named steps, same lines, same
    # order; this function was 210 lines on the long-function ledger.
    return str_route_income_fact(application, earner, str_doc, student_name, present, evidence,
                                 utility)
