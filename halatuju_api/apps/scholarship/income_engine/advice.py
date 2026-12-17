"""What the student is asked for: the cluster advice line, the compulsory salary-member
blocks, and `income_requirements` — the list the wizard mirrors.

Moved here VERBATIM from `income_engine.py` at code health H16 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
from __future__ import annotations

from ..document_snapshot import latest_doc
from .identity_checks import _cluster_docs, _member_ic_doc, student_income_ic_check, student_income_proof_check
from .relationships import _MEMBER_ORDER, effective_working_members, relationship_doc_for
from .str_route import STR_COACH_STATES, student_str_check


def income_cluster_advice(application, member):
    """The SINGLE coach verdict for a household member's whole Income cluster — their IC
    (the anchor) + their income proofs (STR / salary slip / EPF) + their relationship doc —
    so Cikgu Gopal speaks ONCE per earner, at the foot of the cluster, not once per file.
    Income is a cluster (Father's IC + Father's payslip + …), unlike the single-document
    Identity / Academic / Pathway facts. The verdict is anchored on a POSITION (the cluster
    foot), so it speaks even before the IC arrives — it folds in the STR-currency and
    'add the IC' nudges that used to live on the STR / payslip rows.

    Precedence (most serious first):
      1. relationship — the IC does not link to the student (wrong person's card);
      2. readable     — the IC could not be read;
      3. STR currency — the STR is stale / rejected (STR route);
      4. coherence    — a payslip / EPF / STR is a DIFFERENT person from the IC;
         then a self-declaration held for no signer name or IC (TD-1457);
      5. missing IC   — proofs are uploaded but the earner's IC is not, so we can't confirm.
    Returns '' when the cluster is consistent (or empty)."""
    if not member:
        return ''
    route = (getattr(application, 'income_route', '') or '').strip()
    str_doc = latest_doc(application, 'str') if route == 'str' else None
    # Job-list split, review round 2 (F4): a slip too old to count for a recently unemployed member
    # (``freshness.slip_too_old_for_member``) is no proof here: it raises no IC nudge, no mismatch.
    from .freshness import slip_too_old_for_member
    proofs = [p for dt in ('salary_slip', 'epf') for p in _cluster_docs(application, member, dt)
              if not (dt == 'salary_slip' and slip_too_old_for_member(application, p, member=member))]
    has_proof = bool(proofs) or str_doc is not None

    ic = _member_ic_doc(application, member)
    if ic is None:
        # No IC yet. STR currency can still be judged from the STR alone; otherwise, if any
        # proof was uploaded, nudge to add the earner's IC so we can confirm the person.
        if str_doc is not None:
            sc = student_str_check(str_doc)
            if sc and sc['current_status'] in STR_COACH_STATES:
                return 'str_not_current'
        return 'income_ic_needed' if has_proof else ''

    # IC present — the full cluster, in precedence order.
    icc = student_income_ic_check(ic)
    if icc:
        if icc['name_status'] == 'mismatch':
            return _bc_not_own(application, member, ic) or 'income_relationship_mismatch'
        if getattr(ic, 'vision_run_at', None) and not icc['readable'] and not icc.get('deferred'):
            from ..help_verdict import ic_pdf_verdict    # lazy: help_verdict imports help_engine
            return ic_pdf_verdict(ic)            # (TD-390: never for a read our outage left half-done)
            # audit fix 1.1c: 'unreadable' unless the IC is a PDF we could not draw (locked, refused, busy)
    if str_doc is not None:
        sc = student_str_check(str_doc)
        if sc and sc['current_status'] in STR_COACH_STATES:
            return 'str_not_current'
    # Coherence — every proof (payslip / EPF, and the STR recipient) must be the SAME
    # person as the earner's IC.
    for p in proofs:
        pc = student_income_proof_check(p)
        if pc and 'mismatch' in (pc['name_status'], pc['nric_status']):
            return 'income_proof_person_mismatch'
    if str_doc is not None:
        sc = student_str_check(str_doc)
        if sc and 'mismatch' in (sc['name_status'], sc['nric_status']):
            return 'income_proof_person_mismatch'
    # TD-1457 (review r3, phase B): a self-declaration held because its signer printed no name and no IC says so,
    # not "blurry, upload again" (``resolution_doc_match.declaration_signer_missing``).
    from ..resolution_doc_match import declaration_signer_missing
    if any(declaration_signer_missing(p) for p in proofs):
        return 'declaration_signer_missing'
    # Salary route: the salary slip is this earner's compulsory income PROOF — the document that
    # actually shows the income. If the IC is in and matches but the salary slip is still
    # missing, nudge it as the logical NEXT step, BEFORE the relationship doc (uploading a birth
    # certificate before any proof of income is out of order). EPF doesn't substitute it (gate v2).
    # Job-list split, review round 1 (F1): a recently unemployed member's slip older than 12 months
    # reads as missing here too (``freshness.slip_too_old_for_member``), so the nudge still comes.
    if route == 'salary' and all(slip_too_old_for_member(application, d, member=member)
                                 for d in _cluster_docs(application, member, 'salary_slip')):
        return 'income_proof_needed'
    # IC present + coherent. The relationship-proof doc (mother → birth certificate, guardian
    # → letter) links the earner to the student — it's the LAST step (father/sibling need none:
    # the shared patronymic on the IC proves it).
    rel_doc = relationship_doc_for(member)
    if rel_doc:
        rel_obj = latest_doc(application, rel_doc)
        if rel_obj is None:
            return 'income_rel_doc_needed'             # not uploaded yet → nudge for it
        # Uploaded, but we still can't confirm the link. A name CLASH already returned
        # 'income_relationship_mismatch' above; a 'pending' here once the doc has been
        # PROCESSED means it was unreadable / the wrong document (e.g. an IC sent as a birth
        # cert). The relationship doc is a field-extraction doc (birth cert / letter), so its
        # "processed" stamp is vision_fields_run_at — NOT vision_run_at, which only the IC path
        # sets (a birth cert never has it). Accept either so the check survives doc-type quirks.
        rel_status = icc['name_status'] if icc else 'pending'
        rel_ran = (getattr(rel_obj, 'vision_fields_run_at', None)
                   or getattr(rel_obj, 'vision_run_at', None))
        # A read that has not JUDGED the document — none yet, or deferred by our outage
        # ('review_manually', 2026-10-24) — cannot have found it unreadable.
        from ..read_errors import read_deferred
        rel_ran = rel_ran and not read_deferred(getattr(rel_obj, 'vision_fields', None))
        # Code-health S4 #18: 'pending' can come from EITHER side of the comparison. Only
        # blame the relationship doc when the EARNER IC has actually been read — an IC whose
        # OCR is still pending (vision_run_at NULL, a known transient state the self-heal
        # cron clears) used to surface as 'income_rel_doc_unreadable', telling the student
        # to re-upload a perfectly fine birth certificate and blocking submission on it.
        ic_ran = bool(getattr(ic, 'vision_run_at', None)) and not (icc or {}).get('deferred')
        # Request #90 (decisions.md #78: only RED blocks; BLUE and AMBER go to the reviewer).
        # 'pending' is ALSO what a READ document gives when its link is blue / amber — a name
        # spelt differently beside an exact IC number, say. That is the reviewer's eye-check, not
        # a bad scan, so it must not ask for a clearer copy. Only a document that told us nothing
        # (`relationship_doc_unreadable`), or one that is not that kind of document at all (its
        # fields are blanked, so it reads as nothing — unchanged), still returns this code.
        # A PARTLY read document whose link is GREY — the rows that make the link read nothing,
        # though another row did (review F5) — is still unreadable for this purpose: grey is
        # not blue or amber. This only NARROWS the old condition: it can lift the code, never add it.
        if (rel_status == 'pending' and rel_ran and ic_ran
                and _rel_doc_reads_nothing(rel_obj, application, member, ic, icc)):
            return 'income_rel_doc_unreadable'
    return ''


def _bc_not_own(application, member, ic) -> str:
    """Request #87: 'bc_not_own' when this member's link is a 'mismatch' ONLY through the birth
    certificate, and that certificate is a parent's own (its child row names the father or
    mother on file, not the student: `student_bc_check`'s ``not_own``). Then the one fix is the
    student's OWN certificate, not the parent's MyKad. '' otherwise, so a real IC mismatch keeps
    'income_relationship_mismatch'. Only the coach code changes: the link stays 'mismatch' and
    no blocker reads this code (`blockers` acts on 'income_rel_doc_unreadable' alone)."""
    from .doc_checks import student_bc_check
    from .relationships import father_relationship, student_name_for_link
    if member == 'father':
        ic_name = (getattr(ic, 'vision_name', '') or '').strip()
        if father_relationship(student_name_for_link(application), ic_name) != 'unknown':
            return ''                              # the patronymic decided: the BC played no part
    elif member != 'mother':
        return ''                                  # siblings / guardian never read the BC
    bc = latest_doc(application, 'birth_certificate')
    chk = student_bc_check(bc) if bc is not None else None
    return 'bc_not_own' if chk and chk.get('not_own') else ''


def _rel_doc_reads_nothing(doc, application=None, member='', ic=None, icc=None) -> bool:
    """A relationship document with nothing usable on it: every read field blank, a wrong-type
    document (whose fields the decision blanks, `_usable_relationship_fields`), a link that
    reads GREY (review F5), or — review r2 — a PARTLY read document: a row of the decision's own
    link rows (`_decision_link_rows`) that is GREY and not waiting for its reference (a blank child
    row beside a green mother row makes an AMBER link, but the document still read nothing there).
    The caller has already required the earner's IC to be read (and not left half-read by our
    outage), so a GREY row here is the document's own blank row, never one still waiting for the IC."""
    from ..verdict_engine import _doc_wrong_type   # lazy: verdict_engine imports income_engine
    from .doc_checks import relationship_doc_unreadable, student_bc_check, student_guardianship_check
    from .match_bands import GREY
    if relationship_doc_unreadable(doc) or _doc_wrong_type(doc):
        return True
    check = student_bc_check(doc) or student_guardianship_check(doc)
    if bool(check) and check.get('link') == GREY:
        return True
    rows = _decision_link_rows(application, member, ic, icc) if application is not None else None
    return bool(rows) and any(r['band'] == GREY and not r.get('waiting')
                              for r in (rows['child'], rows['parent']))


def _decision_link_rows(application, member, ic, icc):
    """Request #90 review r2: the two rows the relationship DECISION scored for this earner
    (`student_income_ic_check` → `member_relationship_status`, then the IC-number chain #9), the
    same rows the income card's reason line reads (`verdict_income_str._bc_eye_check`), so the gate
    and the verdict agree. None for a member whose link is not scored in rows, or when the rows
    would not give the decision's own 'pending' (never a second opinion)."""
    from .identity_checks import chain_link_rows
    from .match_bands import guardian_link_rows, link_status
    from .relationships import (marker_out_of_place, mother_link_rows, relationship_inputs_and_numbers,
                                student_name_for_link)
    if member not in ('mother', 'guardian') or ic is None or not icc:
        return None
    name = (getattr(ic, 'vision_name', '') or '').strip()
    nric = (getattr(ic, 'vision_nric', '') or '').strip()
    student_name = student_name_for_link(application)
    bc_child, bc_mother, _f, letter_name, letter_ward, nums = \
        relationship_inputs_and_numbers(application, member, name, nric)
    n = nums or {}
    if member == 'mother':
        rows = mother_link_rows(bc_child, bc_mother, student_name, name, nums)
    else:
        rows = guardian_link_rows(letter_name, n.get('guardian', ''), letter_ward,
                                  (student_name, n.get('student_name', '')), name, n.get('ic', ''))
    if (icc.get('chain_verified') and link_status(rows['link']) != 'match'
            and not marker_out_of_place(member, student_name, name)):
        rows = chain_link_rows(application)
    return rows if link_status(rows['link']) == 'pending' else None


def salary_member_blocks(members) -> list:
    """Per-member document plan for the salary route. For each working member, the
    documents that person contributes — compulsory IC (+ relationship doc for a
    mother/guardian), optional salary slip + EPF. Income-evidence docs (parent_ic /
    salary_slip / epf) are TAGGED to the member; the relationship doc (birth cert /
    guardianship letter) is a single household doc, untagged.

    Returns ``[{member, compulsory: [(doc_type, member_tag)],
                optional: [(doc_type, member_tag)], rel_doc}]`` in display order."""
    chosen = {m for m in (members or []) if m in _MEMBER_ORDER}
    blocks = []
    for m in _MEMBER_ORDER:
        if m not in chosen:
            continue
        # Compulsory: the member's IC → the relationship doc (mother/guardian only). Income
        # itself is shown ANY ONE way (owner 2026-07-25: payslip / EPF / declared+letter / STR —
        # see member_income_evidenced), so the salary slip is OPTIONAL, not a lonely red-* box a
        # cash/informal earner can never fill. Before submit the Income CARD judges the proof (income_gate).
        compulsory = [('parent_ic', m)]
        rel = relationship_doc_for(m)
        if rel:
            compulsory.append((rel, ''))            # birth cert / letter — single, untagged
        optional = [('salary_slip', m), ('epf', m)]
        blocks.append({'member': m, 'compulsory': compulsory,
                       'optional': optional, 'rel_doc': rel})
    return blocks


# ── The requirement engine ───────────────────────────────────────────────────

def income_requirements(application) -> dict:
    """Given the wizard answers on *application*, the documents the family needs.

    Returns ``{route, members, compulsory, optional}``:
      - ``route``      — '' | 'str' | 'salary'.
      - ``members``    — salary route only: the per-member blocks from
                         ``salary_member_blocks`` (empty for the STR route).
      - ``compulsory`` — flat doc-type list (STR route: earner IC + relationship + STR;
                         salary route: empty — everything is per-member).
      - ``optional``   — household-level credibility docs (utility bills).

    The STR route keeps the original single-earner shape; the salary route is driven
    by ``income_working_members`` (multi-select). Optional docs never block. Blank
    answers (wizard not walked) → just the earner IC compulsory; the verdict flags it."""
    route = (getattr(application, 'income_route', '') or '').strip()

    if route == 'salary':
        members = salary_member_blocks(effective_working_members(application))
        return {'route': 'salary', 'members': members,
                'compulsory': [], 'optional': ['water_bill', 'electricity_bill']}

    # STR route (single earner) + the blank fallback.
    earner = (getattr(application, 'income_earner', '') or '').strip()
    compulsory = ['parent_ic']                 # the earner's IC — always
    rel_doc = relationship_doc_for(earner)
    if rel_doc:
        compulsory.append(rel_doc)             # mother→BC, guardian→letter; father→none
    optional: list[str] = []
    if route == 'str':
        compulsory.append('str')
        optional += ['water_bill', 'electricity_bill', 'salary_slip', 'epf']
    # route blank → wizard not started; only the earner IC stands. Verdict flags it.

    # De-dup while preserving order; a doc is never both compulsory and optional.
    seen = set(compulsory)
    optional = [d for d in optional if not (d in seen or seen.add(d))]
    return {'route': route, 'members': [], 'compulsory': compulsory, 'optional': optional}
