"""The per-document identity reads: the identity a proof cluster is anchored to, the earner
IC check, the cluster a document belongs to, which member a document resolves to, and the
income-proof check.

Moved here VERBATIM from `income_engine.py` at code health H16 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
from __future__ import annotations

import logging
from types import SimpleNamespace

from ..document_snapshot import latest_doc, live_docs
from ..doc_parse_epf import epf_shown_balance, epf_shown_date
from ..read_errors import ic_second_opinion_deferred
from ..vision import nric_close, relationship_name_match as name_match
from .buckets import _name_bucket, _nric_bucket
from .relationships import (marker_out_of_place, member_relationship_status,
                            relationship_inputs_and_numbers, student_name_for_link)
from .salary_figures import _doc_fields


def proof_identity(doc):
    """``(kind, name, nric)`` of the person ONE income document names (the STR's recipient, else the
    payslip's or the EPF's own name and number)."""
    f, pre = _doc_fields(doc), 'recipient_' if doc.doc_type == 'str' else ''
    return doc.doc_type, (f.get(pre + 'name', '') or '').strip(), (f.get(pre + 'nric', '') or '').strip()


def _cluster_proof_identity(application, member):
    """The income proof's recipient identity ``(kind, name, nric)`` that the earner IC must
    match — the whole point of uploading the IC. STR route → the STR (recipient_name/nric);
    salary route → the member's salary slip, then EPF (name/nric). ('', '', '') when no
    income proof is present yet to compare against."""
    route = (getattr(application, 'income_route', '') or '').strip()
    if route == 'str':
        p = latest_doc(application, 'str')
        return proof_identity(p) if p else ('', '', '')
    for dt in ('salary_slip', 'epf'):
        p = _cluster_docs(application, member, dt).first()
        if p:
            return proof_identity(p)
    return '', '', ''


# ── IC-NUMBER chain: verify an earner from the BC's printed parent IC number ──────
# The Birth Certificate carries the PARENTS' IC NUMBERS, and every income proof (STR recipient /
# salary slip / EPF) carries the recipient's NRIC. The NUMBER is the strong cross-document join
# key — it doesn't transliterate the way a romanised name does — so when the BC's parent number
# matches the proof's number, the earner is confirmed as that parent EVEN IF the IC physically
# uploaded in their slot is the wrong card or absent (#9: father's IC in the mother slot, but the
# BC-mother / STR / EPF all carry the mother's 750721-04-5130). The chain only ever turns a would-be
# red into a verified green; it never asserts a mismatch.

def _bc_doc(application):
    return latest_doc(application, 'birth_certificate')


def _bc_anchorable(bc) -> bool:
    """A birth certificate may anchor the IC-number chain UNLESS Layer-1 genuineness has positively
    flagged it ('suspect' / 'not_birth_certificate') — a doc that failed Layer 1 can't vouch for a
    number. A BC with no genuineness signal yet is *indeterminate* and may still anchor: the chain
    only ever DEMOTES a red to a verified-green (never asserts a mismatch), so leaning on the strong
    number corroboration is safe and the reviewer stays the authority."""
    from ..genuineness.bands import canonical_status, stored_status
    raw = stored_status(getattr(bc, 'vision_fields', None))                 # TD-293
    return canonical_status(raw, 'birth_certificate') in ('genuine', '')


def _bc_parent_identity(application, member):
    """The (name, nric) the birth certificate carries for this PARENT — 'mother' → bc_mother_*,
    'father' → bc_father_* — but only when the BC genuinely ties to the student (its child = the
    student) and is anchorable (Layer-1). ('', '') otherwise. This is the EARNER IDENTITY the income
    proof is verified against when the physically-uploaded parent_ic is the wrong card or absent."""
    if member not in ('mother', 'father'):
        return '', ''
    bc = _bc_doc(application)
    if bc is None or not _bc_anchorable(bc):
        return '', ''
    f = _doc_fields(bc)
    bc_child = (f.get('bc_child_name', '') or '').strip()
    student = getattr(getattr(application, 'profile', None), 'name', '') or ''
    if not bc_child or not student or name_match(bc_child, student) == 'mismatch':
        return '', ''
    pre = 'bc_mother' if member == 'mother' else 'bc_father'
    return (f.get(pre + '_name', '') or '').strip(), (f.get(pre + '_nric', '') or '').strip()


def chain_verified_earner(application, member, proof=None) -> bool:
    """True when the IC-NUMBER chain confirms this earner independent of the physical parent_ic card:
    a Layer-1 birth certificate (child = student) carries this parent's IC NUMBER, and that number
    matches the income proof's recipient NRIC (STR recipient / salary slip / EPF). A one-digit number
    drift (OCR over the JPN guilloche) still chains WHEN the parent NAME corroborates. Mother/father
    only — a normal father chains via the patronymic, which needs no number. ``proof`` (a
    ``proof_identity``): chain against THAT document instead of the tapped route's."""
    bc_name, bc_nric = _bc_parent_identity(application, member)
    if not bc_nric:
        return False
    _, p_name, p_nric = proof or _cluster_proof_identity(application, member)
    if not p_nric:
        return False
    from ..vision import nric_match
    if nric_match(bc_nric, p_nric):
        return True
    # One-digit drift is acceptable ONLY when the parent NAME corroborates the near-miss number.
    return nric_close(bc_nric, p_nric) and _name_bucket(bc_name, p_name) == 'match'


def chain_link_status(application) -> str:
    """The relationship once the IC-NUMBER chain holds (`chain_verified_earner` is True): the chain
    stands in for the PARENT row only, never the CHILD row (request #78, review round 2). It checks
    the certificate's child by name alone, so the child row keeps its shared score (name + child IC
    vs the student, `match_bands.score_row`) and the link is `chained_link` of it: a green child row
    → 'match'; an amber one (an exact name + a far child number) → 'pending', never a confirm; a
    red one → 'mismatch' (the chain needs the child's name to pass, so it never newly reds). The
    case-page chip (`doc_checks.student_bc_check`) reads the same rule, so the two agree."""
    from .match_bands import link_status
    return link_status(chain_link_rows(application)['link'])


def chain_link_rows(application) -> dict:
    """The two rows `chain_link_status` decides on — the certificate's child row and the chain's
    green parent row — and their link (`match_bands.chained_rows`). Request #90 reads their
    colours for the reason line; ONE scoring, shared with the decision."""
    from .match_bands import chained_rows, score_row
    f = _doc_fields(_bc_doc(application))
    profile = getattr(application, 'profile', None)
    child = score_row((f.get('bc_child_name', '') or '').strip(), f.get('bc_child_nric', ''),
                      (student_name_for_link(application), getattr(profile, 'name', '') or ''),
                      getattr(profile, 'nric', '') or '')
    return chained_rows(child)


def student_income_ic_check(doc, proof=None):
    """For an income earner's IC (``parent_ic``): the OCR'd IC No / Name / Address, the
    RELATIONSHIP verdict (``name_status`` — does this earner link to the student's family,
    via patronymic / birth cert / letter), AND — the student-facing point — whether this IC
    MATCHES the cluster's income proof (the STR / salary slip it must belong to). The NRIC is
    the earner's, never matched to the student. Returns ``{nric, name, address, member,
    name_status, readable, proof_kind, proof_name_status, proof_nric_status}`` or None.

    ``name_status`` (relationship): 'match' | 'mismatch' | 'unknown' | 'pending'.
    ``proof_name_status`` / ``proof_nric_status`` (vs the income proof): 'match' | 'mismatch'
    | 'no_ref' (no proof uploaded yet, or the field wasn't read). ``proof_kind``: 'str' |
    'salary_slip' | 'epf' | '' — drives the "Matches the STR document" student label.

    ``proof`` (a ``proof_identity``): compare with THAT income document. None (every served payload):
    the tapped route's document. The Income card's points pass it (request #90 P2f2c): each route is
    scored on its own document, whatever route was tapped."""
    if getattr(doc, 'doc_type', '') != 'parent_ic':
        return None
    app = doc.application
    member = ((getattr(doc, 'household_member', '') or '').strip()
              or (getattr(app, 'income_earner', '') or '').strip())
    name = (getattr(doc, 'vision_name', '') or '').strip()
    nric = (getattr(doc, 'vision_nric', '') or '').strip()
    readable = bool(getattr(doc, 'vision_run_at', None)) and not getattr(doc, 'vision_error', '') and bool(name)

    name_status = 'pending'
    out_of_place = False      # OCR-15 part B: the marker sits in the wrong place on the card
    if not member or not name:
        name_status = 'unknown' if (readable and not member) else 'pending'
    else:
        # IC-aware (#88): a typed profile name without the A/P connector must not lose the
        # patronymic link when the student's own verified IC carries it.
        student_name = student_name_for_link(app)
        bc_child, bc_mother, bc_father, letter_name, letter_ward, nums = \
            relationship_inputs_and_numbers(app, member, name, nric)   # #78: name + IC number
        name_status = member_relationship_status(member, student_name, name,
                                                 bc_child, bc_mother, letter_name, bc_father,
                                                 letter_ward, nums)
        out_of_place = marker_out_of_place(member, student_name, name)

    # Cross-check against the cluster's income proof (STR / salary slip) — the reason the
    # earner IC is uploaded. Green when the IC's name + number match the proof's recipient.
    # TD-119 (A2.8b): on the STR route the STR is the DECLARED EARNER's document, so only the earner's
    # card is checked against it (architecture doc section 4: a non-earner parent's IC has no proof to
    # match, so it is not flagged) - the same rule ``parent_ic_reference`` keeps. Comparing a father's
    # card with the mother's STR raised a false name/number mismatch. G7 review: the skip applies ONLY
    # when the card is a different person on BOTH name and number; one field matching the STR and the
    # other differing ("one number, two names") stays the red mismatch it always was.
    earner = (getattr(app, 'income_earner', '') or '').strip()
    non_earner_on_str = (proof is None and (getattr(app, 'income_route', '') or '').strip() == 'str'
                         and bool(earner) and member != earner)
    proof_kind, p_name, p_nric = ((proof or _cluster_proof_identity(app, member)) if member
                                  else ('', '', ''))
    proof_name_status = _name_bucket(name, p_name)
    proof_nric_status = _nric_bucket(nric, p_nric)
    if non_earner_on_str and proof_name_status == proof_nric_status == 'mismatch':
        proof_kind, proof_name_status, proof_nric_status = '', 'no_ref', 'no_ref'

    # IC-NUMBER chain: the earner can also be confirmed by the BC's printed parent IC number
    # matching the income proof's number (#9) — which verifies e.g. the mother even when the card
    # uploaded in her slot is a DIFFERENT family member's. When the chain holds the relationship is
    # confirmed; a card whose own name/number then disagree with the proof is a soft WRONG-CARD note
    # (the earner is verified another way), never a red block (doc_match_verdict skips it).
    chain_verified = bool(member) and chain_verified_earner(app, member, proof)
    wrong_card = False
    if chain_verified:
        wrong_card = 'mismatch' in (name_status, proof_name_status, proof_nric_status)
        # A link that already matches stays (the callers' rule); OCR-15 part B: so does a marker
        # out of place ('pending'), or the chain could newly red it.
        if name_status != 'match' and not out_of_place:
            name_status = chain_link_status(app)     # the parent row only (#78 review round 2)
    # TD-390: the card needed the Gemini second opinion and our outage skipped it — a mismatch read
    # off half a read is not a finding. Pending until the hourly sweep re-reads it; never a match.
    deferred = ic_second_opinion_deferred(doc)
    if deferred:
        name_status = 'pending' if name_status in ('mismatch', 'unknown') else name_status
        proof_name_status, proof_nric_status = (
            'no_ref' if s == 'mismatch' else s for s in (proof_name_status, proof_nric_status))

    return {
        'nric': getattr(doc, 'vision_nric', '') or '',
        'name': getattr(doc, 'vision_name', '') or '',
        'address': getattr(doc, 'vision_address', '') or '',
        'member': member,
        'name_status': name_status,
        'readable': readable,
        'proof_kind': proof_kind,
        'proof_name_status': proof_name_status,
        'proof_nric_status': proof_nric_status,
        'chain_verified': chain_verified,
        'wrong_card': wrong_card,
        'deferred': deferred,
    }


def support_letter_proof(doc, chk):
    """Request #90 P2f2b, live since Sprint 3 (``card_chips_income``: the Income band and the officer's
    chips; no gate calls it). Route 3: an informal earner is proved by a support letter, which
    ``_cluster_proof_identity`` never reads, so the card's ``proof_*`` stay 'no_ref'. This compares
    the earner's card (``chk``, the served ``income_ic_check``) with that member's latest live
    ``income_support_doc``, in the shape ``student_income_ic_check`` / ``income_ic_display`` serve:
    raw ``proof_*`` buckets, then display words ('match' on a raw or clean-name match, else
    'no_ref'); a deferred read never shows a mismatch (TD-390). None when there is no member, no
    letter, or the letter has not read as a real support document (its own chips say so; the card
    stays grey 'not compared')."""
    member = (chk or {}).get('member') or ''
    if getattr(doc, 'doc_type', '') != 'parent_ic' or not member:
        return None
    letter = _cluster_docs(doc.application, member, 'income_support_doc').first()
    vf = getattr(letter, 'vision_fields', None) if letter is not None else None
    if not isinstance(vf, dict) or vf.get('student_verdict') != 'ok':
        return None
    from ..name_guard import clean_person_name
    f = _doc_fields(letter)
    name, nric = (chk.get('name') or '').strip(), (chk.get('nric') or '').strip()
    p_name, p_nric = (f.get('name', '') or '').strip(), (f.get('nric', '') or '').strip()
    raw = [_name_bucket(name, p_name), _nric_bucket(nric, p_nric)]
    if chk.get('deferred'):
        raw = ['no_ref' if s == 'mismatch' else s for s in raw]
    shown = ['match' if s == 'match' else 'no_ref' for s in raw]
    clean, p_clean = clean_person_name(name), clean_person_name(p_name)
    if shown[0] != 'match' and clean and p_clean and _name_bucket(clean, p_clean) == 'match':
        shown[0] = 'match'
    return {'proof_kind': 'income_support_doc',
            'proof_name_status': raw[0], 'proof_nric_status': raw[1],
            'display_proof_name_status': shown[0], 'display_proof_nric_status': shown[1]}


def parent_ic_reference(doc):
    """Request #59 (2026-11-05): what a PARENT's card (``parent_ic``) is compared with when the AI
    second opinion re-reads it (``vision._merge_ic_reads``) — that parent's OWN reference, never the
    student's. A father's name is not his child's, so measuring the second reading against the
    student's profile threw every correct reading of a parent's card away.

    ``names``: the name(s) the student entered for that member in the family roster, then the name
    on that member's own income proof (salary slip / EPF; on the STR route the STR, but only for the
    declared earner — it is the earner's document). ``nric`` is ALWAYS '' (request #59 hardening,
    2026-11-06): only the NAME is arbitrated. The card's NUMBER is never steered toward the proof it
    is then checked against (``proof_nric_status`` stays an independent check), nor toward the
    student; the second opinion's number only fills a number the cheap read did not find.
    The member is the card's tag, else the declared earner (as ``student_income_ic_check`` reads it).
    The merge applies to these names exactly the bar it applies to the student's own card."""
    try:
        app = doc.application
        earner = (getattr(app, 'income_earner', '') or '').strip()
        member = (getattr(doc, 'household_member', '') or '').strip() or earner
        names = [n for m, n in _roster_candidates(app) if member and m == member]
        p_name = ''
        if member and ((getattr(app, 'income_route', '') or '').strip() != 'str' or member == earner):
            _, p_name, _ = _cluster_proof_identity(app, member)
        return SimpleNamespace(nric='', names=[n for n in names + [p_name] if n])
    except Exception:   # the lookup runs AFTER a paid read: a failure keeps the cheap reading (empty ref)
        logging.getLogger('apps.scholarship.income_engine').warning('parent_ic_reference failed; empty reference')
        return SimpleNamespace(nric='', names=[])


# OCR-15 part A: ``parent_ic_corroboration`` / ``parent_ic_sources`` moved to
# ``parent_ic_sources.py`` at 1.2.0 (this file was near the 600-line cap).


def _cluster_docs(application, member, doc_type):
    """The documents of *doc_type* in *member*'s income cluster, latest first.

    Slot model (TD-115): income docs are tagged by household member. The SALARY route has
    always tagged each doc; the STR route historically stored the single earner's docs
    UNTAGGED (blank). This reads **tolerantly** during the migration to per-person tagging:
    on the STR route a blank-member doc still counts as the (single) earner's, so the check
    works whether or not the backfill has run; once tightened it reads the member tag only.
    The salary route reads the member tag (a blank there is ambiguous, never attributed)."""
    # Phase 2 (version history): every branch filters `superseded_at__isnull=True` so a
    # replaced income doc can never re-enter the cluster verdict.
    route = (getattr(application, 'income_route', '') or '').strip()
    if route == 'salary':
        return live_docs(application, doc_type, member=member)
    else:
        # STR route (single earner) or blank wizard: the earner's docs — tagged OR legacy-blank.
        # Code-health S4 #15: when the wizard HAS named the earner, the legacy-blank fallback
        # belongs to that earner only — reading a blank doc as "whichever member is asked
        # about" let one untagged slip satisfy the income-evidence check for BOTH parents,
        # suppressing the other parent's proof-missing query. A blank wizard (legacy app,
        # no earner recorded) keeps the fully tolerant reading.
        earner = (getattr(application, 'income_earner', '') or '').strip()
        if earner and member != earner:
            allowed = [member]
        else:
            allowed = [member, '']
        return live_docs(application, doc_type, members=allowed)


def _member_ic_doc(application, member):
    """That earner's IC (parent_ic) — salary route: tagged with the member; STR route:
    the single untagged earner IC. None if not uploaded."""
    if not member:
        return None
    return _cluster_docs(application, member, 'parent_ic').first()


# ── Blank-tag resolution (officer Documents box) ─────────────────────────────
# Income docs SHOULD carry a household_member tag, but some arrive blank — an Action-Centre /
# officer-requested upload lands without one (e.g. #63's father IC came in untagged). Rather than
# strand them in an "unassigned" pile, resolve the person from the NAME printed on the document
# against the family roster. Display-facing (the cockpit box + the correcting tag-guard place them
# under the right person). STR is included so a salary-route STR (the recipient may differ from the
# declared income_earner — #45) files under its actual RECIPIENT, matching the verdict's own
# recipient match (household_str_status) rather than falling back to income_earner.
_RESOLVABLE_INCOME_DOCS = ('parent_ic', 'salary_slip', 'epf', 'str')


def _doc_person_name(doc):
    """The person a (parent_ic / salary_slip / epf / str) document is about: the IC's OCR'd name, the
    payslip/EPF's extracted holder name, or the STR's recipient. '' when nothing read."""
    dt = getattr(doc, 'doc_type', '')
    if dt == 'parent_ic':
        return (getattr(doc, 'vision_name', '') or '').strip()
    if dt == 'str':
        return (_doc_fields(doc).get('recipient_name', '') or '').strip()
    return (_doc_fields(doc).get('name', '') or '').strip()


def _roster_candidates(application):
    """(member, name) pairs from the structured family roster — father, mother, and any named
    other-family members (siblings / guardian) — for resolving a blank-tagged doc to a person."""
    out = []
    fn = (getattr(application, 'father_name', '') or '').strip()
    mn = (getattr(application, 'mother_name', '') or '').strip()
    if fn:
        out.append(('father', fn))
    if mn:
        out.append(('mother', mn))
    for om in (getattr(application, 'other_family_members', None) or []):
        if isinstance(om, dict) and (om.get('name') or '').strip():
            rel = (om.get('relationship') or om.get('role') or '').strip().lower()
            member = rel if rel in ('brother', 'sister', 'guardian') else 'guardian'
            out.append((member, om['name'].strip()))
    return out


def _name_match_levels(application, doc):
    """{member: 'match'|'partial'} for every DISTINCT roster member whose name tolerant-matches the
    NAME read off this income doc, in roster order (a member matched twice keeps its best level).
    {} when the doc has no readable name / isn't a resolvable income doc / matches nobody. Ignores
    the doc's own tag — this is purely 'who does the NAME on the paper point to'."""
    if getattr(doc, 'doc_type', '') not in _RESOLVABLE_INCOME_DOCS:
        return {}
    name = _doc_person_name(doc)
    if not name:
        return {}
    from ..vision import relationship_name_match
    out = {}
    for member, cand in _roster_candidates(application):
        level = relationship_name_match(name, cand)
        if level in ('match', 'partial') and out.get(member) != 'match':
            out[member] = level
    return out


def _name_matched_members(application, doc):
    """The DISTINCT roster members the name on this doc points to, full OR partial, in roster
    order — what may FILL a blank tag (see `_name_match_levels`)."""
    return list(_name_match_levels(application, doc))


def resolved_member_for(application, doc):
    """The household member an income document belongs to — its own tag if set, else resolved by
    matching the NAME on the doc against the family roster (tolerant of Tamil/Indian romanisation).
    '' when it can't be resolved (a blank doc with no readable name / no roster match) — the cockpit
    then shows it in the SALARY 'unassigned' catch-all. Display helper; does not change the tag."""
    tag = (getattr(doc, 'household_member', '') or '').strip()
    if tag:
        return tag
    matched = _name_matched_members(application, doc)
    return matched[0] if matched else ''


def name_contradicts_tag(application, doc):
    """The member this income doc UNAMBIGUOUSLY belongs to when that CONTRADICTS its current tag —
    else ''. Fires only when: the doc is tagged, the name read off it is readable, and it matches
    EXACTLY ONE roster member who is NOT the current tag. Deliberately strict: overriding an existing
    tag (unlike filling a blank) demands zero ambiguity, so a name that matches nobody (e.g. a roster
    with NRICs instead of names) or two members never triggers a correction — the tag stands.

    This is the airtight backstop for the #80/#112 class: a father's payslip that a pre-consent
    STR-route force-tag stamped onto the mother. The upload guard uses it to self-correct at source.

    ⚠ TD-315 (2026-09-30, tightened by its review 2026-10-01): OVERRIDING AN EXPLICIT TAG NEEDS
    THE NUMBER, OR A NAME THAT CANNOT BE A RELATIVE'S. (a) A document with a readable NRIC is
    re-filed only when that NRIC equals exactly ONE member's IC on file — the roster stores no
    NRICs, so the members' numbers come from their `parent_ic` documents. (b) Only a document with
    NO readable NRIC falls back to the name: a FULL match with exactly one member whose GIVEN name
    (the first token, before A/L, A/P, BIN …) is that member's given name too. A 'partial' never
    overrides: the patronymic of a child's name IS the father's given name
    (`'ARUN A/L RAJU'` ~ bare `'Raju'`), and word sets ignore order, so a son named after his
    grandfather (`'ARUN A/L RAJU'` vs `'Raju A/L Arun'`) is a full match with the wrong given
    name. A 'partial' may still FILL A BLANK tag (`resolved_member_for`)."""
    tag = (getattr(doc, 'household_member', '') or '').strip()
    if not tag:
        return ''
    doc_nric = _doc_person_nric(doc)
    if doc_nric:
        owners = _members_holding_nric(application, doc, doc_nric)
        return owners[0] if len(owners) == 1 and owners[0] != tag else ''
    levels = _name_match_levels(application, doc)
    if len(levels) == 1:
        member, level = next(iter(levels.items()))
        if (level == 'match' and member != tag
                and _given_names_agree(_doc_person_name(doc), _roster_name(application, member))):
            return member
    return ''


def _doc_person_nric(doc):
    """The NRIC printed on the document (IC → `vision_nric`; payslip/EPF → `nric`; STR →
    `recipient_nric`), canonicalised to its 12 digits, or '' when none reads in full."""
    from ..vision import _canonical_nric
    dt = getattr(doc, 'doc_type', '')
    if dt == 'parent_ic':
        raw = getattr(doc, 'vision_nric', '') or ''
    else:
        raw = _doc_fields(doc).get('recipient_nric' if dt == 'str' else 'nric', '') or ''
    digits = _canonical_nric(raw)
    return digits if len(digits) == 12 else ''


def _members_holding_nric(application, doc, nric):
    """The DISTINCT members whose live `parent_ic` on file carries *nric* — never *doc* itself."""
    from ..vision import _canonical_nric
    out = []
    for ic in live_docs(application, 'parent_ic'):
        member = (ic.household_member or '').strip()
        if (ic.pk != getattr(doc, 'pk', None) and member and member not in out
                and _canonical_nric(ic.vision_nric or '') == nric):
            out.append(member)
    return out


def _roster_name(application, member):
    return next((n for m, n in _roster_candidates(application) if m == member), '')


def _given_names_agree(a, b):
    """The FIRST name token of each (parentage markers and honorifics stripped, text after an '@'
    alias dropped) is the same name under romanisation folding."""
    from ..vision import _canonical_name_seq, _tokens_close
    sa = _canonical_name_seq((a or '').split('@')[0])
    sb = _canonical_name_seq((b or '').split('@')[0])
    return bool(sa) and bool(sb) and _tokens_close(sa[0], sb[0])


def implied_single_member(application):
    """The household member an UNTAGGED income document can only belong to — the STR route's
    declared ``income_earner``. '' on the salary route (several members may each hold documents,
    so an untagged one is genuinely ambiguous) or when no earner has been declared.

    ⚠ ONE DEFINITION, TWO CALLERS, AND THEY MUST NOT DIVERGE. The readers have always assumed it
    (``_proof_member`` below, and TD-115's "blank-as-earner" leniency). Since BrightPath #20 the
    upload tag guard WRITES with it as well, because a document the readers treat as the earner's
    while the SLOT SWEEP treats it as nobody's is exactly the duplicate that outlives its own
    replacement: application 73's blurry payslip was uploaded untagged, landed in the empty blank
    slot, won it by default (an empty slot has nothing to lose to), and sat beside the good copy
    in the live documents for a fortnight.

    Guessing here cannot bury good evidence: a re-tagged doc goes through STAGE → JUDGE → PROMOTE
    like any other, and an unreadable one is not `usable`, so it can only ever land in Replaced.
    """
    if (getattr(application, 'income_route', '') or '').strip() != 'str':
        return ''
    return (getattr(application, 'income_earner', '') or '').strip()


def _proof_member(doc):
    """The earner a salary slip / EPF belongs to: its own household_member tag (salary
    route), or the application's single income_earner (STR route). '' if no income
    context (e.g. the wizard hasn't been walked) — the caller then skips the check."""
    member = (getattr(doc, 'household_member', '') or '').strip()
    if member:
        return member
    return implied_single_member(doc.application)


def student_income_proof_check(doc):
    """For a salary slip / EPF: the earner facts read off the document (name · NRIC ·
    amount · period) cross-checked against THAT earner's IC — NOT the student. So a
    father's payslip is verified against the father's IC, and the coach never tells the
    student to edit their own name. Works for both routes (salary = the member-tagged
    IC; STR = the single untagged earner IC). Returns
    ``{name, nric, amount, period, member, name_status, nric_status, ic_present}`` or
    None when it is not a salary_slip/epf with an income context.

    name_status / nric_status: 'match' | 'mismatch' | 'no_ref' (that earner's IC not
    uploaded yet, or the field wasn't read) — a soft, never-blocking signal."""
    dt = getattr(doc, 'doc_type', '')
    if dt not in ('salary_slip', 'epf'):
        return None
    member = _proof_member(doc)
    if not member:
        return None

    f = _doc_fields(doc)
    name = (f.get('name', '') or '').strip()
    nric = (f.get('nric', '') or '').strip()
    # Data points shown on the card. Salary → gross + period. EPF → the MONTHLY
    # contribution (the income figure) + the total accumulated + the year (so the big
    # lifetime balance is never mistaken for monthly income).
    if dt == 'salary_slip':
        raw_points = [('amount', f.get('gross_income') or f.get('net_income')),
                      ('period', f.get('period')), ('signedDate', f.get('signed_date'))]   # TD-1457: served, read by no rule
    else:                                          # epf
        # The contribution income figure is the AVERAGE over the months shown (steadier than
        # one row; RM0.00 when the statement shows no contributions — a 'no active salary'
        # signal). The lifetime balance + statement date + member address are context.
        avg = (f.get('avg_monthly_contribution') or f.get('monthly_contribution') or '').strip()
        raw_points = [('avgContribution', avg),
                      ('monthsAveraged', f.get('months_counted')),
                      ('totalAccumulated', epf_shown_balance(f.get('latest_balance'))),   # TD-EPF-DISPLAY: old reads
                      ('statementDate', epf_shown_date(f.get('statement_date')) or f.get('year')
                       or f.get('last_contribution')),
                      ('address', f.get('address'))]
    points = [{'key': k, 'value': (v or '').strip()} for k, v in raw_points if (v or '').strip()]

    ic = _member_ic_doc(doc.application, member)
    ic_name = (getattr(ic, 'vision_name', '') or '').strip() if ic else ''
    ic_nric = (getattr(ic, 'vision_nric', '') or '').strip() if ic else ''

    name_status = _name_bucket(name, ic_name)
    nric_status = _nric_bucket(nric, ic_nric)
    if ic is not None and ic_second_opinion_deferred(ic):   # TD-390: half a read proves no mismatch
        name_status, nric_status = ('no_ref' if s == 'mismatch' else s for s in (name_status, nric_status))
    # IC-NUMBER chain (#9): the earner is confirmed by the BC↔proof IC-number match, so this
    # slip/EPF belongs to the verified earner — it is NOT red against a wrong card in the slot
    # (father's IC in the mother slot, but the EPF is the mother's). The number already settled
    # identity, so trust it over an exact name/number re-compare (which a one-digit OCR drift fails).
    if chain_verified_earner(doc.application, member):
        name_status = nric_status = 'match'

    from ..income_declaration import approval_missing
    return {
        'name': name, 'nric': nric, 'points': points,
        'member': member, 'name_status': name_status, 'nric_status': nric_status,
        'ic_present': ic is not None,
        # #374 / ruling 2A: what an INFORMAL payslip or declaration form in this slot still lacks to count
        # (header / approver) — the student's coach speaks on it; [] for a formal payslip, an EPF, an
        # approved one, or one not checked yet (that is ours to finish, never the family's to fix).
        'approval_missing': list(approval_missing(doc)),
    }
