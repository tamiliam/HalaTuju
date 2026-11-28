"""OCR-15 part A: the SEPARATE documents whose IC number may corroborate a parent's card.

Moved out of ``identity_checks.py`` (which was near the 600-line cap) when 1.2.0 added the guards
below. The free read of a parent's card stands without the AI only when a separate, genuine
document of that same member, read separately, carries the exact same 12 digits
(``vision.parent_ic_checks.corroboration_failure``). This module only finds those documents; it
never decides. Nothing on the verdict path calls it.

1.2.0 (part A review): every upload key carries the doc type and a fresh random id, so the same
photo filed in the IC slot and in a slip / EPF / STR slot never shares a storage path, and the old
"different path" test could not fire. The guards that replace it, each of which can only DROP a
source (dropped sources mean the card goes to the AI):

1. GENUINE ONLY: the source's stored Layer-1 verdict (``vision_fields['authenticity']['status']``,
   through ``stored_status`` and ``canonical_status``) must be exactly ``'genuine'``. Flagged
   (``suspect``), the wrong type (``not_salary_slip`` / ``not_epf`` / ``not_str`` /
   ``not_birth_certificate``) and NO verdict yet (unscored, or ``unchecked``) are all dropped:
   absence never accepts. This is stricter than ``_bc_anchorable`` (which lets an unscored birth
   certificate anchor the IC-number chain) and applies to the birth certificate too.
2. NOT THE CARD'S OWN FILE: a source with the card's ``size`` and ``content_type``, or with an
   unknown size (0 on either: the client did not say, so it cannot tell), is treated as the same
   image and dropped. So is the card itself (same pk or storage path).
3. NOT THE CARD'S OWN TEXT: applied by the caller (``vision.ic._corroborating_sources``), because
   it needs the kept OCR text, which this package never reads. ``parent_ic_sources`` returns each
   source's id so the caller can drop it. 1.2.1 (final review): a salary slip or EPF source with
   NO kept text is dropped too, so the guard cannot be skipped (kept text exists only since S0b,
   and a write can be lost); a birth certificate or STR with none rests on guards 1 and 2.

Never raises: a fault returns [] (no corroboration, so the card goes to the AI)."""
from __future__ import annotations

import logging

from ..document_snapshot import latest_doc, live_docs
from .identity_checks import _bc_doc, _bc_parent_identity
from .salary_figures import _doc_fields


def _genuine(d) -> bool:
    """Guard 1: the document's stored Layer-1 verdict is exactly 'genuine' (no verdict = not)."""
    from ..genuineness.bands import canonical_status, stored_status
    return canonical_status(stored_status(getattr(d, 'vision_fields', None)),
                            getattr(d, 'doc_type', None)) == 'genuine'


def _same_file(card, d) -> bool:
    """Guard 2: ``d`` is (or may be) the card's own uploaded file. An unknown size cannot tell, so
    it reads as the same file."""
    if d.pk == getattr(card, 'pk', None):
        return True
    own_path = getattr(card, 'storage_path', '') or ''
    if own_path and (getattr(d, 'storage_path', '') or '') == own_path:
        return True
    size, own_size = getattr(d, 'size', 0) or 0, getattr(card, 'size', 0) or 0
    if size <= 0 or own_size <= 0:
        return True
    return size == own_size and ((getattr(d, 'content_type', '') or '')
                                 == (getattr(card, 'content_type', '') or ''))


def parent_ic_sources(doc) -> list:
    """``[{'id', 'type', 'nric'}]``: the separate documents of the card's own member that pass
    guards 1 and 2, each with the raw number it carries (the caller keeps only full 12 digits):

    * the student's birth certificate, for a father or mother only (``_bc_parent_identity``: its
      child is the student by name);
    * that member's own live salary slips and EPF statements, tagged with the member; on the STR
      route also an untagged one, but only when the member IS the named earner (the STR route
      stored the earner's documents untagged), never on a blank wizard or the salary route;
    * on the STR route, the STR's recipient number, for the named earner only (the STR is theirs).

    Never: the card itself or its own file, the roster or profile (typed by the applicant), or
    anything a reviewer typed (the readers write ``vision_fields['fields']``; nothing else does).
    The member is the card's tag, else the named earner (as ``parent_ic_reference`` reads it)."""
    try:
        app = doc.application
        route = (getattr(app, 'income_route', '') or '').strip()
        earner = (getattr(app, 'income_earner', '') or '').strip()
        member = (getattr(doc, 'household_member', '') or '').strip() or earner
        if not member:
            return []
        out = []

        def add(d, number):
            if d is not None and (number or '').strip() and not _same_file(doc, d) and _genuine(d):
                out.append({'id': d.pk, 'type': d.doc_type, 'nric': number})
        if member in ('father', 'mother'):
            add(_bc_doc(app), _bc_parent_identity(app, member)[1])
        named_earner = route == 'str' and bool(earner) and member == earner
        members = [member] + ([''] if named_earner else [])
        for proof in live_docs(app, doc_types=('salary_slip', 'epf'), members=members):
            add(proof, _doc_fields(proof).get('nric', '') or '')
        s = latest_doc(app, 'str') if named_earner else None
        if s is not None:
            add(s, _doc_fields(s).get('recipient_nric', '') or '')
        return out
    except Exception:   # no corroboration is never a pass: the card goes to the AI
        logging.getLogger('apps.scholarship.income_engine').warning('parent_ic_sources failed; none')
        return []


def parent_ic_corroboration(doc) -> list:
    """The numbers alone of ``parent_ic_sources`` (guards 1 and 2 applied; the caller applies the
    text guard), for ``parent_ic_checks.corroboration_failure``."""
    return [s['nric'] for s in parent_ic_sources(doc)]
