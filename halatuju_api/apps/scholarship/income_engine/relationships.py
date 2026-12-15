"""Who the earner is to the student, from NAMES alone: the IC patronymic, the
birth-certificate and guardianship links, the working-member roster, and the relationship
verdict for one member. Nothing here reads a document.

Moved here VERBATIM from `income_engine.py` at code health H16 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
from __future__ import annotations

import re

from ..document_snapshot import latest_doc, tagged_members
from ..name_order import CONNECTOR_RE, first_connector, split_patronymic
from ..vision import _split_glued_markers, relationship_name_match as name_match


# ── Father's name from the student's IC patronymic ───────────────────────────
# A Malaysian full name carries the FATHER's given name after the relationship
# connector: "THENMOZHI A/P KUMARAN" → father "KUMARAN"; "AHMAD BIN ALI" → "ALI".
# TD-408: the ONE connector list (`name_order.CONNECTOR_RE`) — so a bare ANAK / AK (Iban, Bidayuh,
# Kadazan: "MARY ANAK JOHNNY" → "JOHNNY") and BT / BTE for BINTI derive the father too.
_PATRONYMIC_RE = CONNECTOR_RE
# The list before TD-408. A father name only THIS list misses (bare ANAK / AK, BT / BTE) is "newly
# derived": it may turn an 'unknown' into a 'match', never into a 'mismatch' (review, 2026-10-28) —
# a non-match keeps the old path (`_newly_derived`).
_PRE_TD408_RE = re.compile(
    r'\b(?:a\s*/\s*[lp]|s\s*/\s*o|d\s*/\s*o|bin|binti|anak\s+(?:lelaki|perempuan))\b',
    re.IGNORECASE,
)


def father_name_from_ic(student_name: str) -> str:
    """The father's name carried in the student's name (the part AFTER the
    patronymic connector). '' when there is no connector — e.g. a single given
    name or a Chinese-style name — so the caller knows it can't derive the father
    this way and must fall back to officer review rather than guess."""
    s = (student_name or '').strip()
    # TD-408: the first connector with a name before it — a leading AK (Awangku, a Sabah/Brunei
    # title: "AK MOHD SHAHRUL BIN AK OSMAN" → "AK OSMAN") is not the patronymic.
    m = first_connector(s)
    return s[m.end():].strip(' .,') if m else ''


def _newly_derived(student_name: str) -> bool:
    """TD-408: the father's name comes ONLY from a connector the pre-TD-408 list did not know."""
    return bool(father_name_from_ic(student_name)) and not _PRE_TD408_RE.search(student_name or '')


def student_name_for_link(application) -> str:
    """The student's name to use for the patronymic-based relationship checks.

    Students often TYPE their name without the connector ("THIVYADHAARSHINI THANGARAJAN")
    while their own IC prints it in full ("THIVYADHAARSHINI A/P THANGARAJAN") — and the
    typed form alone loses the deterministic father link, wrongly demoting a
    dispositive-STR household to Unsure (#88). So: prefer the typed profile name, but when
    it carries NO patronymic and the student's own VERIFIED IC read does, use the IC's name
    — it is the document form of the SAME identity (the Identity check anchors profile↔IC;
    we additionally require the two names not to mismatch), so deriving the father from it
    is grounded, never a guess. Falls back to the profile name in every other case."""
    profile_name = (getattr(getattr(application, 'profile', None), 'name', '') or '').strip()
    # TD-408: a newly derived patronymic does not change which name is chosen (the old choice stands).
    if father_name_from_ic(profile_name) and not _newly_derived(profile_name):
        return profile_name
    docs = getattr(application, 'documents', None)
    if docs is None:
        return profile_name
    ic = latest_doc(application, 'ic')
    ic_name = (getattr(ic, 'vision_name', '') or '').strip() if ic else ''
    if (ic_name and father_name_from_ic(ic_name) and not _newly_derived(ic_name)
            and profile_name and name_match(ic_name, profile_name) != 'mismatch'):
        return ic_name
    return profile_name


# ── Relationship checks (pure; statuses mirror the slip/offer checks) ─────────
# 'match' | 'mismatch' | 'unknown' (can't derive) | 'pending' (not yet read).

def father_relationship(student_name: str, earner_ic_name: str, member: str = 'father') -> str:
    """Does the earner IC belong to the student's father? The father's given name
    from the student IC must appear in the earner's full IC name. A subset match
    (the given name inside the earner's fuller name) COUNTS — only disjoint tokens
    are a real mismatch.

    TD-408: a father name derived only from a bare ANAK / AK or BT / BTE answers 'match' or, as
    before TD-408, 'unknown' (so `father_link` falls back to the birth certificate exactly as it
    did) — never a new 'mismatch' or 'pending'.

    OCR-15 part B: a 'match' whose marker sits in the WRONG place on the card
    (`marker_out_of_place`, for ``member``: 'father', 'brother' or 'sister') answers 'pending'."""
    father = father_name_from_ic(student_name)
    if not father:
        return 'unknown'                       # no patronymic → officer reviews
    if not (earner_ic_name or '').strip():
        return 'unknown' if _newly_derived(student_name) else 'pending'   # earner IC not read yet
    if name_match(father, earner_ic_name) != 'mismatch':
        return 'pending' if marker_out_of_place(member, student_name, earner_ic_name) else 'match'
    return 'unknown' if _newly_derived(student_name) else 'mismatch'


# ── OCR-15 part B: WHERE the marker sits on the card (owner, option A, 29 Nov 2026) ─────────────
# "Name in the IC always sits in the same place": on a MyKad the holder's own name comes BEFORE the
# joiner and the holder's father's name AFTER it. So the student's marker (their father's name) must
# be the father's OWN name on his card, and the father's name on a brother's or sister's card. Part B
# only turns a 'match' into 'pending' (a reviewer looks; no student ticket, no reason shown), never
# anything else. Known cost the owner accepted: a convert child ("BINTI ABDULLAH", father "JOHN BIN
# ABDULLAH") goes to pending.
#: The joiners a place can be read from (the owner's list). Any other first connector on the card
#: (ANAK, AK, BT, BTE), or none, and the place cannot be worked out: today's answer stands.
_PLACE_JOINER_RE = re.compile(r'(?:a\s*/\s*[lp]|s\s*/\s*o|d\s*/\s*o|bin|binti)', re.IGNORECASE)


def card_name_parts(card_name: str):
    """``(own name, father's name)`` on a card split at its FIRST joiner — the split
    `name_order.split_patronymic` makes — or None when the place cannot be worked out: no joiner,
    a first joiner outside ``_PLACE_JOINER_RE``, or a side with no name word (an unreadable name)."""
    m = first_connector(_split_glued_markers(card_name or ''))
    if not m or not _PLACE_JOINER_RE.fullmatch(m.group(0)):
        return None
    return split_patronymic(card_name)


def marker_out_of_place(member: str, student_name: str, earner_ic_name: str) -> bool:
    """True ONLY when today's check says 'match' (the marker is somewhere on the card) AND the place
    can be worked out AND the marker is not in ``member``'s place: the card's own name for a father,
    the card's father's name for a brother or sister. False in every other case, so the caller's
    answer stands: another member, no marker, a marker only a TD-408 connector gives (that promise:
    never a new 'pending'), a blank card, today's no-match, or a card whose place cannot be read."""
    if member not in _PATRONYMIC_MEMBERS or _newly_derived(student_name):
        return False
    father = father_name_from_ic(student_name)
    if not father or not (earner_ic_name or '').strip() or name_match(father, earner_ic_name) == 'mismatch':
        return False
    parts = card_name_parts(earner_ic_name)
    if parts is None:
        return False
    own, fathers = parts
    return name_match(father, own if member == 'father' else fathers) == 'mismatch'


def _bc_link(bc_child_name: str, bc_parent_name: str,
             student_name: str, earner_ic_name: str, nums=None) -> str:
    """Birth-Certificate linkage for the FATHER (`father_via_bc`): the BC's child must be the
    student AND its named father must be the earner IC. Either side disjoint → mismatch; both
    agree → match; not enough read yet → pending.

    The CHILD side is the shared row score (`match_bands.score_row`, request #78, owner 23 Nov
    2026): child name + child IC number vs the student, exactly as on the mother path and the
    case-page chip — GREEN holds, RED is disjoint, anything between makes no claim; with no number
    the name decides, as before. The FATHER side stays the name alone, outside the bands on
    purpose (BrightPath #23). ``nums`` is `link_numbers`; without it the child is the name alone."""
    from .match_bands import GREEN, RED, score_row
    if not (bc_child_name or '').strip() and not (bc_parent_name or '').strip():
        return 'pending'                       # BC not uploaded / not read
    n = nums or {}
    child = score_row(bc_child_name, n.get('child', ''),
                      (student_name, n.get('student_name', '')), n.get('student', ''))
    child_ok = {GREEN: True, RED: False}.get(child['band'])
    parent_ok = (name_match(bc_parent_name, earner_ic_name) != 'mismatch'
                 if bc_parent_name and earner_ic_name else None)
    if child_ok is False or parent_ok is False:
        return 'mismatch'
    if child_ok and parent_ok:
        return 'match'
    return 'pending'


def mother_relationship(bc_child_name: str, bc_mother_name: str,
                        student_name: str, earner_ic_name: str, nums=None) -> str:
    """The Birth Certificate ties the earner (mother) to the student: its CHILD row (name + IC
    number vs the student) and its MOTHER row (name + IC number vs the mother's own IC), scored by
    the one row score in `match_bands` (request #78) — the same scoring the case-page chips read.
    GREEN → 'match'; RED → 'mismatch'; anything else → 'pending' (the officer looks). ``nums``
    (`link_numbers`) carries the IC numbers and the student's typed name; without a number a row
    is judged on its name alone, exactly as before #78 (owner ruling 23 Nov 2026)."""
    from .match_bands import link_status
    return link_status(mother_link_rows(bc_child_name, bc_mother_name, student_name,
                                        earner_ic_name, nums)['link'])


def mother_link_rows(bc_child_name: str, bc_mother_name: str,
                     student_name: str, earner_ic_name: str, nums=None) -> dict:
    """The child + mother rows `mother_relationship` decides on, and their link
    (`match_bands.mother_link`). Request #90 reads their colours for the reason line; ONE scoring,
    shared with the decision."""
    from .match_bands import mother_link
    n = nums or {}
    return mother_link(bc_child_name, n.get('child', ''), bc_mother_name, n.get('mother', ''),
                       (student_name, n.get('student_name', '')), n.get('student', ''),
                       earner_ic_name, n.get('ic', ''))


def father_via_bc(bc_child_name: str, bc_father_name: str,
                  student_name: str, earner_ic_name: str, nums=None) -> str:
    """Mononym fallback for the FATHER link: when the student's name carries no patronymic,
    father_relationship can't read the father off it (#55, HARINI) — so the Birth Certificate
    ties the earner (father) to the student instead: its child must be the student AND its
    FATHER must be the earner's IC. The child row is the shared row score (#78); the father row
    stays the name alone. Either side disjoint → mismatch; both agree → match; else pending."""
    return _bc_link(bc_child_name, bc_father_name, student_name, earner_ic_name, nums)


def father_link(student_name: str, earner_ic_name: str,
                bc_child_name: str = '', bc_father_name: str = '', nums=None) -> str:
    """The father→student link: the shared patronymic, OR — when the student is a mononym so
    the patronymic can't apply — the Birth Certificate's child+father (#55). The patronymic
    result wins; only its 'unknown' (no patronymic) defers to the BC, and only if one was
    uploaded. So a normal applicant is unaffected; a mononym applicant who adds their BC gets
    a deterministic father verdict instead of a permanent 'officer reviews'."""
    r = father_relationship(student_name, earner_ic_name)
    if r == 'unknown' and (bc_child_name or bc_father_name):
        return father_via_bc(bc_child_name, bc_father_name, student_name, earner_ic_name, nums)
    return r


def guardian_relationship(letter_name: str, earner_ic_name: str,
                          ward_name: str = '', student_name: str = '', nums=None) -> str:
    """The guardianship letter ties the earner (guardian) to the student: its WARD row (the name
    vs the student — a letter reads no ward number) and its GUARDIAN row (name + IC number vs the
    guardian's own IC), scored by `match_bands` exactly as the chips are (request #78; review F1:
    the letter must be about THIS student). 'match' | 'mismatch' | 'pending'."""
    from .match_bands import guardian_link_rows, link_status
    n = nums or {}
    rows = guardian_link_rows(letter_name, n.get('guardian', ''), ward_name,
                              (student_name, n.get('student_name', '')),
                              earner_ic_name, n.get('ic', ''))
    return link_status(rows['link'])


def letter_names(g) -> tuple:
    """``(guardian, ward)`` read off a guardianship letter; ``('', '')`` for None.

    ⚠ THE ONE READING (TD-089 + review F1). The extraction stores ``fields.guardian_name`` and
    ``fields.ward_name``; ``vision_name`` (set only by the IC path) is read for rows written
    before that. Every relationship reader — the cockpit's IC check, the verdict's STR precedence
    and STR route, and the salary route — takes the letter through here: three of the four read
    ``vision_name`` alone until 2026-10-01, so no letter ever confirmed a guardian."""
    vf = (getattr(g, 'vision_fields', None) if g is not None else None) or {}
    f = vf.get('fields', {}) if isinstance(vf, dict) else {}
    f = f if isinstance(f, dict) else {}
    guardian = (f.get('guardian_name', '') or (getattr(g, 'vision_name', '') if g is not None
                                               else '') or '').strip()
    return guardian, (f.get('ward_name', '') or '').strip()


def letter_nric(g) -> str:
    """The guardian's IC number read off a guardianship letter ('' for None or unread)."""
    vf = (getattr(g, 'vision_fields', None) if g is not None else None) or {}
    f = vf.get('fields', {}) if isinstance(vf, dict) else {}
    return ((f.get('guardian_nric', '') if isinstance(f, dict) else '') or '').strip()


def link_numbers(application, bc_fields=None, letter=None, ic_nric='') -> dict:
    """The IC numbers (and the student's typed name) a mother / guardian link is scored on
    (request #78). ``bc_fields`` / ``letter`` are the caller's USABLE reading — a wrong-type
    document's numbers must not score a row any more than its names may (#27)."""
    profile = getattr(application, 'profile', None)
    bcf = bc_fields if isinstance(bc_fields, dict) else {}
    return {'student': getattr(profile, 'nric', '') or '',
            'student_name': getattr(profile, 'name', '') or '',
            'child': bcf.get('bc_child_nric', '') or '', 'mother': bcf.get('bc_mother_nric', '') or '',
            'guardian': letter_nric(letter), 'ic': ic_nric or ''}


def guardian_link(g, earner_ic_name: str, student_name: str, nums=None) -> str:
    """``guardian_relationship`` read straight off the letter document ``g`` (None → pending)."""
    guardian, ward = letter_names(g)
    return guardian_relationship(guardian, earner_ic_name, ward, student_name, nums)


_RELATIONSHIP_DOC = {'mother': 'birth_certificate', 'guardian': 'guardianship_letter'}


def relationship_doc_for(earner: str) -> str:
    """The extra document a given earner needs to prove the relationship
    ('birth_certificate' / 'guardianship_letter'), or '' for a father/sibling (derived
    from the shared student-IC patronymic — siblings carry the same father's name)."""
    return _RELATIONSHIP_DOC.get(earner or '', '')


# ── Salary route: multiple working household members ──────────────────────────
# Each ticked member gets their own IC + salary slip + EPF (tagged on the document
# via household_member). The relationship to the student:
#   - father / brother / sister → the SAME father's name from the student's IC
#     patronymic (siblings carry it too) → father_relationship, no extra doc.
#   - mother  → birth certificate.
#   - guardian→ guardianship letter.
_MEMBER_ORDER = ('father', 'mother', 'guardian', 'brother', 'sister')
# father/brother/sister all verify the same way (patronymic); only mother/guardian need a doc.
_PATRONYMIC_MEMBERS = {'father', 'brother', 'sister'}


def working_members(application) -> list:
    """The ticked salary-route members, de-duped and in display order. Tolerant of a
    blank/None/garbage JSON value (returns []).

    Family list P2: on an undecided salary-route case with a structured roster the list is worked
    out from the roster (``family_earners.evidence_roles``) and the stored ticks are not read. A
    stamped row off the salary route reads nobody (``family_earners.frozen_off_salary``)."""
    from ..family_earners import derives, evidence_roles, frozen_off_salary
    if derives(application):
        return evidence_roles(application)
    raw = getattr(application, 'income_working_members', None) or []
    if frozen_off_salary(application) or not isinstance(raw, (list, tuple)):
        return []
    chosen = {m for m in raw if m in _MEMBER_ORDER}
    return [m for m in _MEMBER_ORDER if m in chosen]


def effective_working_members(application, any_route: bool = False) -> list:
    """The salary-route working members, with a fallback for the prefill-not-saved gap.

    ``any_route=True`` lifts the salary-route restriction and reconstructs the earners on EITHER
    route — needed because income is satisfied by STR **or** salary (owner 2026-07-22), so a
    student who declared the STR route can still have fully documented an earner while never
    touching the salary checkboxes. OPT-IN on purpose: the default keeps the historical
    salary-route-only behaviour, so a caller that does not ask for the wider reading cannot have
    its answer moved. The PROFILE generator still takes the default. The VERDICT no longer always
    does: `_verdict_income` passes ``any_route=True`` on the one path where a household has no STR
    letter at all but a complete salary cluster (2026-08-01, str-proof-spec.md §6 rule 2) — such a
    student never ticked a salary checkbox, so the default reading would find no members and
    report "no earner declared" about a household that documented one.

    ``working_members`` reads ONLY the persisted ``income_working_members`` list. The income
    wizard pre-ticks earners from the family roster and tags uploaded income docs to them, but
    only PERSISTS the list when the student toggles a checkbox — so a student who accepts the
    correct prefill and just uploads can leave ``income_working_members`` empty while their docs
    are already tagged (e.g. mother's IC + salary slip + EPF). The salary route requires at least
    one earner at submit, so an EMPTY list here is always that unsaved-prefill case, never a
    deliberate choice — making it safe to reconstruct from the authoritative signals, in order:
      1. the income docs the student actually uploaded + tagged (``household_member``), then
      2. the family roster's earning members.
    A non-empty explicit list always wins (a real selection is never overridden); off the salary
    route, or with no signal to fall back to, returns []. No side effects; tolerant of a test
    double without ``.documents`` / roster columns."""
    explicit = working_members(application)
    if explicit:
        return explicit
    from ..family_earners import no_paper_fallback
    if no_paper_fallback(application):   # family list P2: a worked-out or stamped list, even when
        return []                        # empty; no fall-back to tagged papers (archived stay out)
    if not any_route and (getattr(application, 'income_route', '') or '').strip() != 'salary':
        return []
    # (1) Members the uploaded income docs are tagged to — what the student actually did.
    found: set = set()
    docs = getattr(application, 'documents', None)
    if docs is not None:
        try:
            tagged = tagged_members(application, ('parent_ic', 'salary_slip', 'epf'))
            found.update(m for m in tagged if m in _MEMBER_ORDER)
        except (AttributeError, TypeError):
            pass
    # (2) Else the declared earners from the family roster.
    if not found:
        try:
            from ..family import earning_members
            found.update(m for m in earning_members(application) if m in _MEMBER_ORDER)
        except (AttributeError, TypeError):
            pass
    return [m for m in _MEMBER_ORDER if m in found]


def member_relationship_status(member: str, student_name: str, member_ic_name: str,
                               bc_child_name: str = '', bc_mother_name: str = '',
                               letter_name: str = '', bc_father_name: str = '',
                               letter_ward_name: str = '', nums=None) -> str:
    """The relationship verdict for one working member — routes to the right check.
    father → patronymic, with a Birth-Certificate fallback for a mononym student (#55);
    brother/sister → father_relationship (shared patronymic only); mother → birth cert;
    guardian → guardianship letter. 'match' | 'mismatch' | 'unknown' | 'pending'. ``nums``
    (`link_numbers`) feeds the mother / guardian row scores and the certificate's child row on
    the father fallback (request #78)."""
    if member == 'father':
        return father_link(student_name, member_ic_name, bc_child_name, bc_father_name, nums)
    if member in _PATRONYMIC_MEMBERS:            # brother / sister — patronymic only
        return father_relationship(student_name, member_ic_name, member)
    if member == 'mother':
        return mother_relationship(bc_child_name, bc_mother_name, student_name, member_ic_name, nums)
    if member == 'guardian':
        return guardian_relationship(letter_name, member_ic_name, letter_ward_name, student_name,
                                     nums)
    return 'unknown'


def relationship_inputs_and_numbers(application, member, member_ic_name, ic_nric=''):
    """Pull the relationship-proof inputs for one member from the application's documents
    (birth cert for a mother — also the FATHER fields for the #55 mononym father fallback;
    guardianship letter for a guardian — its guardian AND its ward, review F1), plus the
    `link_numbers` its mother / guardian rows are scored on (request #78), off the SAME documents
    read once: ``(bc_child, bc_mother, bc_father, letter_name, letter_ward, nums)``."""
    bc_child = bc_mother = bc_father = letter_name = letter_ward = ''
    f, letter = {}, None
    if member in ('mother', 'father', 'brother', 'sister'):
        # TD-1053: a paper that is not a birth certificate (or that told us nothing) names nobody. The
        # verdict's own reading blanks its names AND numbers; suspect and unscored ones still count.
        from ..verdict_engine import _usable_relationship_fields   # lazy: verdict_engine imports us
        _bc, f, _unusable = _usable_relationship_fields(application, 'birth_certificate')
        bc_child = f.get('bc_child_name', '')
        bc_mother = f.get('bc_mother_name', '')
        bc_father = f.get('bc_father_name', '')
    elif member == 'guardian':
        # TD-089 / review F1: the letter's guardian AND ward, through the one reading.
        letter = latest_doc(application, 'guardianship_letter')
        letter_name, letter_ward = letter_names(letter)
    nums = link_numbers(application, f, letter, ic_nric)
    return bc_child, bc_mother, bc_father, letter_name, letter_ward, nums
