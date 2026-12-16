"""The birth-certificate, guardianship and income-support document checks.

Moved here VERBATIM from `income_engine.py` at code health H16 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
from __future__ import annotations

from ..read_errors import ic_second_opinion_deferred
from ..stored_figure import figure_text, stored_text
from .buckets import _name_bucket
from .identity_checks import _member_ic_doc, chain_verified_earner
from .match_bands import (GREEN, GREY, RED, chained_link, chip_status, guardian_link_rows,
                          mother_link, score_row)
from .relationships import _newly_derived, father_name_from_ic, student_name_for_link
from .salary_figures import _doc_fields


_REL_DOC_READ_FIELDS = {
    'birth_certificate': ('bc_child_name', 'bc_child_nric', 'bc_mother_name',
                          'bc_mother_nric', 'bc_father_name', 'bc_father_nric'),
    'guardianship_letter': ('guardian_name', 'guardian_nric', 'ward_name'),
}


def relationship_doc_unreadable(doc) -> bool:
    """True when a relationship document is ON FILE but yielded NOTHING to check.

    ⚠ UNREADABLE IS NOT CLEAN. Every row of such a document buckets to ``no_ref``, which reads
    as "nothing disagrees" — so a certificate we could not read scored exactly like one that
    checked out, and nobody was asked for a better copy (BrightPath #23, owner: *"today
    'we could not read it' scores the same as 'it checked out'"*).

    The rule is DOCUMENT-level, never row-level: a blank father row on a certificate that
    names no father is a real absence, not a failed read. Only when EVERY field we know how
    to read is blank did the document tell us nothing. A wrong-type document is a separate,
    already-handled state (``verdict_engine._doc_wrong_type``) — it is a different message to
    the student ("that is not a birth certificate") from "we could not read yours".

    ⚠ NOT READ YET IS NOT UNREADABLE EITHER (TD-391, 2026-10-24). A document whose read never ran,
    or that OUR outage deferred (``review_manually``), has not been judged: it is False here, so it
    raises no "send a clearer copy" request and the hourly sweep reads it when the service is back.
    """
    from ..read_errors import read_deferred
    fields = _REL_DOC_READ_FIELDS.get(getattr(doc, 'doc_type', ''))
    if doc is None or not fields or read_deferred(getattr(doc, 'vision_fields', None)):
        return False
    f = _doc_fields(doc)
    return not any(stored_text(f.get(k)) for k in fields)   # TD-1285: a number is not read


def _bc_looks_like(app, rows, f, mic) -> str:
    """Request #87: whose OWN birth certificate this looks like, when it is not the student's.

    Conservative on purpose: only when the CHILD row is RED against the student AND that same
    child row is GREEN against a parent's IC on file (name + number as the bands score them) do we
    say 'father' / 'mother'. Anything less, or both at once, is '' (no claim). A fact for the coach
    only: it changes no row, no link and no verdict."""
    child_name = stored_text(f.get('bc_child_name'))
    if rows['child'].get('band') != RED or not child_name:
        return ''
    # Review r2: a parent's own certificate names THEIR parents, never that parent. A certificate that
    # names a parent on file AS a parent (a misread child row, a sibling's) is no claim: telling the
    # student to upload the certificate they already uploaded is a dead end.
    pics = {'father': _member_ic_doc(app, 'father'), 'mother': mic}
    fic = pics['father']
    if fic is not None and _name_bucket(stored_text(f.get('bc_father_name')),
                                        getattr(fic, 'vision_name', '') or '') == 'match':
        return ''
    if rows['parent'].get('band') == GREEN:
        return ''
    # Review r1: a parent's own certificate is usually decades old and prints no MyKad number, or an
    # old-format one; only a full 12-digit number may speak, anything else is no number (name decides).
    number = stored_text(f.get('bc_child_nric'))   # TD-1285: a number is not read (its leading 0 is gone)
    number = number if len(''.join(ch for ch in number if ch.isdigit())) == 12 else ''
    hits = []
    for parent in ('father', 'mother'):
        pic = pics[parent]
        if pic is None or ic_second_opinion_deferred(pic):    # TD-390: a half-read card proves nothing
            continue
        row = score_row(child_name, number, (getattr(pic, 'vision_name', '') or '',),
                        getattr(pic, 'vision_nric', '') or '')
        if row['band'] == GREEN:
            hits.append(parent)
    return hits[0] if len(hits) == 1 else ''


def student_bc_check(doc):
    """Birth certificate: it links the student to their MOTHER (the income earner). Three
    rows: CHILD = the student (name + NRIC); MOTHER = the mother's IC (name + NRIC);
    FATHER = the student's patronymic. Returns the read fields + per-row status, or None."""
    if getattr(doc, 'doc_type', '') != 'birth_certificate':
        return None
    app = doc.application
    f = _doc_fields(doc)
    student = getattr(getattr(app, 'profile', None), 'name', '') or ''
    student_nric = getattr(getattr(app, 'profile', None), 'nric', '') or ''
    # TD-1285: a name or IC number stored as anything but text is not SHOWN (never str(): a lost leading 0).
    # The numbers are SCORED raw, exactly as the decision scores them (`link_numbers`; TD-1285 round 2).
    child_name, mother_name, mother_nric = (stored_text(f.get(k)) for k in ('bc_child_name', 'bc_mother_name',
                                                                            'bc_mother_nric'))
    mic = _member_ic_doc(app, 'mother')
    # Request #78: ONE scoring for the chips and the decision (`match_bands`), never two. The
    # link name first, the typed name second, exactly as the decision passes them (review round 2).
    rows = mother_link(child_name, f.get('bc_child_nric', ''), mother_name, f.get('bc_mother_nric', ''),
                       (student_name_for_link(app), student), student_nric,
                       getattr(mic, 'vision_name', '') if mic else '',
                       getattr(mic, 'vision_nric', '') if mic else '')
    child_status, mother_status = chip_status(rows['child']), chip_status(rows['parent'])
    link = rows['link']
    # IC-NUMBER chain (#9): the mother's IC NUMBER appears on the income proof → she is the
    # confirmed earner, regardless of a wrong card uploaded in her slot. The BC mother row is
    # exactly what the chain is built on, so it is verified (never red on the wrong card). The
    # chain stands in for the MOTHER row only, never the child row (review round 2): the link is
    # the child row with a green parent row, as the decision reads it (`chain_link_status`).
    if mother_status != 'match' and chain_verified_earner(app, 'mother'):
        mother_status, link = 'match', chained_link(rows['child'])
    if mic is not None and ic_second_opinion_deferred(mic):
        if mother_status == 'mismatch':
            mother_status = 'no_ref'     # TD-390: a card our outage left half-read proves no clash
        link = GREY if link == RED else link
    looks_like = _bc_looks_like(app, rows, f, mic)
    father_name = stored_text(f.get('bc_father_name'))
    father_status = _name_bucket(father_name, father_name_from_ic(student))
    if father_status != 'match' and _newly_derived(student):
        father_status = 'no_ref'         # TD-408: a father name only ANAK / AK / BT gives never newly reds
    return {
        'child_name': child_name, 'child_status': child_status,
        'mother_name': mother_name, 'mother_nric': mother_nric, 'mother_status': mother_status,
        'link': link,                    # #78: the child + mother link (green/amber/red/grey)
        'father_name': father_name, 'father_status': father_status,
        'bc_number': stored_text(f.get('bc_number')),   # TD-1285: a certificate number, not a figure
        # Request #87: a parent's OWN certificate in the student's slot (the child row names the
        # father or mother on file, not the student). Facts for the coach; nothing else reads them.
        'not_own': bool(looks_like), 'looks_like': looks_like,
        # Nothing read at all → the officer must see ONE amber, not three greys that look like
        # an absent optional document (#23). The three row statuses stay as they are; the
        # surface decides what to draw.
        'unreadable': relationship_doc_unreadable(doc),
    }


def student_guardianship_check(doc):
    """Guardianship order / authorisation letter: ties the legal guardian to the student
    (the ward). GUARDIAN = the guardian's IC (name + NRIC); WARD = the student. Returns
    the read fields + per-row status, or None for a non-guardianship doc."""
    if getattr(doc, 'doc_type', '') != 'guardianship_letter':
        return None
    app = doc.application
    f = _doc_fields(doc)
    student = getattr(getattr(app, 'profile', None), 'name', '') or ''
    g_name, g_nric, ward_name = (stored_text(f.get(k)) for k in ('guardian_name', 'guardian_nric', 'ward_name'))
    gic = _member_ic_doc(app, 'guardian')
    rows = guardian_link_rows(g_name, g_nric, ward_name, (student_name_for_link(app), student),
                              getattr(gic, 'vision_name', '') if gic else '',
                              getattr(gic, 'vision_nric', '') if gic else '')
    guardian_status, link = chip_status(rows['parent']), rows['link']
    if gic is not None and ic_second_opinion_deferred(gic):
        if guardian_status == 'mismatch':
            guardian_status = 'no_ref'   # TD-390: as for the mother row above
        link = GREY if link == RED else link
    return {
        'guardian_name': g_name, 'guardian_nric': g_nric, 'guardian_status': guardian_status,
        'ward_name': ward_name, 'ward_status': chip_status(rows['child']),
        'link': link,                    # #78: the ward + guardian link
        'doc_kind': stored_text(f.get('doc_kind')),
        'unreadable': relationship_doc_unreadable(doc),   # nothing read ≠ nothing wrong (#23)
    }


def student_income_support_check(doc):
    """V1: a declared-income supporting document (employer/wage letter, bank statement, or
    community/penghulu letter). Returns the read fields + whether it READ as a real support
    document (``read_status``), or None for another doc type. It NAMES THE EARNER, not the
    student, so there is no student name-match — the READ itself is the officer's signal
    (#2: a blank image must not pass as evidence for a declared informal income)."""
    if getattr(doc, 'doc_type', '') != 'income_support_doc':
        return None
    f = _doc_fields(doc)
    sv = (getattr(doc, 'vision_fields', None) or {}).get('student_verdict', '')
    return {
        'name': stored_text(f.get('name')),               # TD-1285: a word, never a number
        'amount': figure_text(f.get('amount')),          # TD-1083: a stored number too
        'issuer': stored_text(f.get('issuer')),
        'kind': stored_text(f.get('kind')),
        'read_status': 'read' if sv == 'ok' else 'unread',
    }
