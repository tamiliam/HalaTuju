"""
Check 2 — the ask catalogue: which codes exist, what each one chases, what governs it.

Split out of ``check2_queries.py`` (income Sprint 1, step 0; no behaviour change) to keep that
module under the 600-line cap. ``check2_queries`` re-exports every name here, so existing imports
and patches keep working. Pure data: no database, no logic.
"""
from . import higher_owed, recent_letter

# Completeness-gap code → clarify-query spec. The gap code IS the query code (the
# frontend resolves the question copy from ``scholarship.actionCentre.item.<code>``
# — the shared Action-Centre item namespace, NOT a `check2.query` namespace (which does
# not exist; corrected V5 #14).
CLARIFY_SPECS = {
    'course_unspecified':     {'fact': 'pathway'},
    'sibling_level_unknown':  {'fact': 'income'},
    'device_status_unknown':  {'fact': 'other'},
    'transport_cost_unknown': {'fact': 'other'},
    # #8 — utility-bill consistency (NOT completeness gaps; sourced from the income engine
    # in `sync_check2_queries`). One-line, non-sensitive, factual → a fair student query.
    # 'utility_holder_unknown' was removed (owner, request #1219, TD-1458): a bill in another
    # person's name is fine, so it is no longer asked; the officer keeps a quiet anomaly note.
    'utility_address_mismatch': {'fact': 'income'},
    # Full-household-income completeness (reviewer-query automation S1): a parent whose slot
    # is BLANK → ask their work/status (the "why one earner" question). Sourced from the income
    # engine (parent_income_gaps), not a completeness gap. The PROOF case (earning parent, no
    # payslip) is a DOC request handled separately below — uncapped (design decision #1).
    'father_status_unknown':    {'fact': 'income'},
    'mother_status_unknown':    {'fact': 'income'},
    # S2 — a sibling in tertiary → which institution + course (or where they work), how funded /
    # what they earn (household burden + the not-double-funded picture). Non-sensitive clarify.
    'sibling_tertiary_funding': {'fact': 'income'},
    # A sibling still in SCHOOL → which school + what standard/form (household texture; the #130 gap
    # was that only the tertiary sibling was ever asked about). One-line, non-sensitive clarify.
    'sibling_school_detail': {'fact': 'income'},
    # Informal / self-employed earner (fisherman, hawker, e-hailing…) with no payslip/EPF on file →
    # ASK FIRST before demanding a document: does he get a payslip / contribute to EPF, and roughly
    # what does he earn a month? (owner 2026-07-08, the #130 fisherman dead-end). One clarify covers
    # every such member; a formal salary-slip/EPF request is deliberately NOT raised for them.
    'informal_income_detail': {'fact': 'income'},
    # #117 (owner 2026-07-14) — a retired / unable-to-work parent may draw a PENSION or benefit that
    # is currently invisible to the means test (retired sits in NON_EARNING → never asked). ASK FIRST:
    # does he draw a pension / benefit, and roughly how much? One clarify covers all such members; the
    # proof (a *_pension_proof_missing doc request) follows only on an explicit "yes".
    'pension_amount_unknown': {'fact': 'income'},
    # #12 (owner 2026-08-18) — a READ results slip whose exam YEAR we could not anchor. The rest
    # of that request reads the paper; this is the one case the paper cannot settle, so we ask.
    # Rare by design: after the anchor fix every slip on the current cohort carries its year, so
    # this fires for nobody today and exists for the next intake's cropped scan.
    'spm_year_unknown': {'fact': 'academic'},
    # S3 — the offer letter carries no readable reporting/registration date → ask when (and
    # where) the student must report. One-line, non-sensitive, pathway-fact.
    'reporting_date_unknown': {'fact': 'pathway'},
    # Phase 2B (P7) — a roster member is 'unemployed' but no reason/since-when is captured →
    # ask why and since when (household-income texture). One clarify covers all such members.
    'unemployment_detail_unknown': {'fact': 'income'},
    # V4 — promoted human ask-themes (audit §E). One-line, non-sensitive, factual clarifies.
    'deceased_parent_detail':     {'fact': 'income'},   # a roster member is deceased
    'informal_work_detail':       {'fact': 'income'},   # a declared informal wage — own-account/employer + avg
    'household_roster_undercount':{'fact': 'income'},   # stated size > described (who else is at home?)
    'other_scholarships_followup':{'fact': 'income'},   # other scholarships listed — status/amount
    # High utility spend — POINT-BLANK, states the amount (owner 2026-07-08). Three variants, picked
    # in `high_utility_variant` (TD-306): vs the reported income / no figure on file / STR status.
    'high_utility_expense':       {'fact': 'income'},   # vs declared/slip income
    'high_utility_expense_noincome': {'fact': 'income'},   # TD-306 — no income to quote
    'high_utility_expense_str':   {'fact': 'income'},   # vs STR status
    # 'motivation_missing' is intentionally NOT here — reviewer texture (§7), not a one-line answer.
}

# Full-household-income PROOF requests (kind='doc') — an earning parent with no income
# document on file. Doc requests sit OUTSIDE MAX_CLARIFY (design decision #1, 2026-06-29):
# uploading a payslip is not a "question", so it never suppresses the clarify queue.
# code → {member, doc_type}. The gap clears when ANY income evidence for that parent appears.
DOC_SPECS = {
    'father_income_proof_missing': {'member': 'father', 'doc_type': 'salary_slip'},
    'mother_income_proof_missing': {'member': 'mother', 'doc_type': 'salary_slip'},
    # Phase 2C (P2) — the same PROOF request generalised to a working non-parent roster earner
    # (guardian / elder brother / elder sister): the sponsor counts the FULL household income.
    'guardian_income_proof_missing': {'member': 'guardian', 'doc_type': 'salary_slip'},
    'brother_income_proof_missing': {'member': 'brother', 'doc_type': 'salary_slip'},
    'sister_income_proof_missing': {'member': 'sister', 'doc_type': 'salary_slip'},
    # #117 — a retired/unable PARENT who (the student confirmed) draws a pension → ask for the statement. It
    # reuses the salary_slip slot (no new doc type/migration; its prompt accepts "a … pension statement", vision.py);
    # separate codes so the copy says *pension statement*. Clears when any income evidence for that parent appears.
    'father_pension_proof_missing': {'member': 'father', 'doc_type': 'salary_slip'},
    'mother_pension_proof_missing': {'member': 'mother', 'doc_type': 'salary_slip'},
    # S2 — every salary slip on file is older than ~3 months → ask for a current one.
    'income_doc_stale': {'doc_type': 'salary_slip'},
    recent_letter.CODE: {'doc_type': 'offer_letter', 'fact': 'pathway'},   # H3b: an old confirmation letter → a recent one
    # Phase 2A (P5b/D1) — a working member declared an informal wage, but the household has no
    # valid STR and no supporting doc yet → ask for ONE flexible proof (an income_support_doc:
    # employer/wage letter, bank statements, or a community/penghulu letter). Household-level,
    # uncapped — clears when declared_income_gaps() empties (a support doc arrives, or a valid STR).
    'declared_income_evidence_missing': {'doc_type': 'income_support_doc'},
    'str_needs_recipient_ic': {'doc_type': 'str'},   # TD-409: a near-miss STR name → its IC-number page
    # Per-member EPF request (soft, OPTIONAL) — an employed member with a payslip but no EPF. (No longer raised for an
    # 'unemployed' member: income S1, 28 Nov 2026.) TAGGED to that person: a memberless
    # request landed the upload BLANK-tagged (the #63 leak). Clears when that member's EPF arrives.
    'father_epf_missing':   {'member': 'father', 'doc_type': 'epf', 'optional': True},
    'mother_epf_missing':   {'member': 'mother', 'doc_type': 'epf', 'optional': True},
    'guardian_epf_missing': {'member': 'guardian', 'doc_type': 'epf', 'optional': True},
    'brother_epf_missing':  {'member': 'brother', 'doc_type': 'epf', 'optional': True},
    'sister_epf_missing':   {'member': 'sister', 'doc_type': 'epf', 'optional': True},
    # DEPRECATED (2026-07-04) memberless EPF asks (per-member above): kept ONLY so an open one auto-resolves.
    'unemployment_epf_missing': {'doc_type': 'epf'},
    'epf_statement_missing':    {'doc_type': 'epf'},
    # V4 — promoted ask-themes (audit §E): soft doc-requests (uncapped), gap in income_engine, auto-resolved.
    'school_leaving_cert_missing': {'doc_type': 'school_leaving_cert', 'fact': 'academic', 'optional': True},  # SPM-track, no slip
    'semester_result_missing':     {'doc_type': 'semester_result', 'fact': 'academic'},      # continuing student
    **higher_owed.ASK_SPECS,  # #388 owed over a pre-S3 snapshot; 2026-11-07 declare + upload (higher_owed)
    # Per-bill utility re-upload (owner 2026-07-08): each bill that is missing / stale / undated /
    # unreadable → its own request. Clears when a clean, current bill of that type supersedes it.
    'water_bill_recheck':       {'doc_type': 'water_bill', 'optional': True},
    'electricity_bill_recheck': {'doc_type': 'electricity_bill', 'optional': True},
    # DEPRECATED (2026-07-08) either-or 'neither bill' ask (per-bill above): kept ONLY so an open one auto-resolves.
    'utility_bill_missing':         {'doc_type': 'water_bill'},
}
_MEMBER_EPF_CODE = {
    'father': 'father_epf_missing', 'mother': 'mother_epf_missing',
    'guardian': 'guardian_epf_missing', 'brother': 'brother_epf_missing', 'sister': 'sister_epf_missing',
}
_MEMBER_PROOF_CODE = {
    'father': 'father_income_proof_missing', 'mother': 'mother_income_proof_missing',
    'guardian': 'guardian_income_proof_missing', 'brother': 'brother_income_proof_missing',
    'sister': 'sister_income_proof_missing',
}
# #117 — the pension-statement request per parent (only father/mother can be retired/unable here).
_MEMBER_PENSION_CODE = {
    'father': 'father_pension_proof_missing', 'mother': 'mother_pension_proof_missing',
}
# TD-285, owner's F1 ruling (2026-09-29): the STR cannot be judged without this roster member's IC
# → ask for it: `_missing` (not on file) or `_unreadable` (on file, needed field unread — F-C).
_STR_IC_CODE = {(m, k): f'{m}_ic_for_str_{k}' for m in _MEMBER_PROOF_CODE for k in ('missing', 'unreadable')}
DOC_SPECS.update({c: {'member': m, 'doc_type': 'parent_ic'} for (m, _k), c in _STR_IC_CODE.items()})
# Income Sprint 2 (owner-approved tier table, 2 Dec 2026, docs/plans/income/income_s2_tier_table.md
# section A): every Check 2 document ask is Important (firm tone, shown first) or Useful (light tone,
# muted and folded; left out of the student's progress bar). The tier changes tone, order and fold,
# and (owner's cool-off ruling, 15 Dec 2026) a Useful ask never holds a case for a reviewer
# (services/queries_sla.py); never a verdict, a stage or a score. A new DOC_SPECS code is
# Important until the owner says otherwise; test_ask_tiers pins every approved row and fails on a
# code the approved table does not name, so a new ask cannot ship untiered. See ask_tiers.py.
IMPORTANT, USEFUL = 'important', 'useful'
_USEFUL_DOC_CODES = frozenset({
    'income_doc_stale',
    *_MEMBER_EPF_CODE.values(), 'unemployment_epf_missing', 'epf_statement_missing',
    'school_leaving_cert_missing',
    'water_bill_recheck', 'electricity_bill_recheck', 'utility_bill_missing',
})
DOC_TIERS = {code: (USEFUL if code in _USEFUL_DOC_CODES else IMPORTANT) for code in DOC_SPECS}
# Only a PARENT slot can be blank (→ a status clarify); other-members always carry an occupation.
_PARENT_STATUS_CODE = {'father': 'father_status_unknown', 'mother': 'mother_status_unknown'}

# ── Layer 0 (2026-08-30): a Check-2 ask is governed by the catalogue item it chases ──
#
# Sprint 3a moved the document GATES onto the catalogue and deferred this file on purpose: it is
# income-driven but also carries academic and family follow-ups, so gating it wholesale on the
# `income_proof` switch would have silenced asks that have nothing to do with income. The right
# grain is PER CODE: each ask names the catalogue item (document or question) whose absence makes
# the ask meaningless for this programme — a payslip request when the programme runs no means
# test, a water-bill re-upload when it collects no bills. `_gap_sets` filters both sets through
# this map at the end, ONCE, so `sync_check2_queries` never raises a governed ask the programme
# does not make, and auto-resolves an open one (an item no longer in the set is closed by the
# existing housekeeping — no new branch).
#
# Reads through `requirements.asks_for`, which for a submitted application is the FROZEN copy —
# so a configuration change after Submit changes nothing here either.
#
# `None` = deliberately UNGOVERNED: the ask follows a per-STUDENT rule the catalogue does not
# express (a continuing student's semester result; the pathway/offer facts, which are core; the
# apply-form scholarships question, which is not catalogued). The completeness test insists every
# code is classified one way or the other, so a new ask cannot slip in unclassified.
_INCOME = (('document', 'income_proof'),)
_BILLS = (('document', 'water_bill'), ('document', 'electricity_bill'))   # either bill asked
_FAMILY = (('question', 'family_roster'),)
_FUNDING = (('question', 'funding'),)
GOVERNED_BY = {
    # clarifies
    'course_unspecified': None,                  # pathway — core, per-student
    'sibling_level_unknown': _FAMILY,
    'device_status_unknown': _FUNDING,
    'transport_cost_unknown': _FUNDING,
    'utility_address_mismatch': _BILLS,
    'father_status_unknown': _FAMILY,
    'mother_status_unknown': _FAMILY,
    'sibling_tertiary_funding': _FAMILY,
    'sibling_school_detail': _FAMILY,
    'informal_income_detail': _INCOME,
    'pension_amount_unknown': _INCOME,
    'spm_year_unknown': None,                    # results slip — core, per-student
    'reporting_date_unknown': None,              # offer letter — core, per-student
    'unemployment_detail_unknown': _FAMILY,
    'deceased_parent_detail': _FAMILY,
    'informal_work_detail': _INCOME,
    'household_roster_undercount': _FAMILY,
    'other_scholarships_followup': None,         # apply-form question, not catalogued
    'high_utility_expense': _BILLS,
    'high_utility_expense_noincome': _BILLS,
    'high_utility_expense_str': _BILLS,
    # doc requests
    'father_income_proof_missing': _INCOME,
    'mother_income_proof_missing': _INCOME,
    'guardian_income_proof_missing': _INCOME,
    'brother_income_proof_missing': _INCOME,
    'sister_income_proof_missing': _INCOME,
    'father_pension_proof_missing': _INCOME,
    'mother_pension_proof_missing': _INCOME,
    'income_doc_stale': _INCOME,
    recent_letter.CODE: None,                    # confirmation letter — core, per-student
    'declared_income_evidence_missing': _INCOME,
    'father_epf_missing': _INCOME,
    'mother_epf_missing': _INCOME,
    'guardian_epf_missing': _INCOME,
    'brother_epf_missing': _INCOME,
    'sister_epf_missing': _INCOME,
    'unemployment_epf_missing': _INCOME,         # deprecated code, still auto-resolves
    'epf_statement_missing': _INCOME,            # deprecated code, still auto-resolves
    'school_leaving_cert_missing': (('document', 'school_leaving_cert'),),
    'semester_result_missing': None,             # continuing-student rule, not a catalogue card
    **higher_owed.GOVERNED,                      # the core results item (higher_owed)
    'water_bill_recheck': (('document', 'water_bill'),),
    'electricity_bill_recheck': (('document', 'electricity_bill'),),
    'utility_bill_missing': _BILLS,              # deprecated code, still auto-resolves
    **{c: _INCOME for c in _STR_IC_CODE.values()},   # TD-285 F1 — whose STR? ask the IC
    'str_needs_recipient_ic': _INCOME,                 # TD-409 — the STR page with the IC number
}
