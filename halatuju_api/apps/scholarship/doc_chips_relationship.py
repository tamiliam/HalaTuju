"""Chip S6 Relationship: the birth certificate's and the guardianship letter's chips, ONE rule for both audiences.

DISPLAY ONLY, like the other chip modules: nothing here decides a verdict, a band, an award or eligibility,
no engine may import it (``tests/test_doc_chips_import_fence.py``), and it reads the SERIALIZER OUTPUT only
(``bc_check`` / ``guardianship_check``, the engine words of ``income_engine.doc_checks`` and
``match_bands.chip_status``; the Mother row reads ``display_mother_status`` first, as before), so it runs
no DB query.

- Birth certificate: Type (the genuineness chip, shown first), Child, Mother, Father. A wrong type
  (``not_*``) caps Child, Mother and Father red (read off the wrong document).
- Guardianship letter: Guardian, Ward. No Type chip (there is no guardianship scorer).
- Nothing read at all (``unreadable``): every name chip is AMBER, reason ``unreadable`` (the old single
  "Could not read" chip is retired). The cap still wins.
- The chip text is the field name only. Status words: match green; check / check_near / check_name /
  check_one / check_both amber; mismatch red; no_ref / not_read and anything unlisted grey.

A row is ``(key, status, reason, capped)``; ``doc_chips`` and ``doc_chips_student`` turn rows into chips.
"""
from .doc_chips import _genuineness_chip, _get, _trim, _truthy, _coalesce, fact_status

# Lead decision (a), owner yes/no at hand-back: a certificate that names no father shows Father GREY on
# both screens (nothing to compare), student_action 'none'. TO FLIP, change BOTH this file and the web fallback `halatuju-web/src/lib/relationshipChips.ts` (it hard-codes the grey `no_father` row), then regenerate the parity fixture. None hides the Father
# chip on both screens when no father is named (the student screen before S6); 'partial' makes it amber
# (a person must look; the student then reads "we will check this").
NO_FATHER_STATUS = 'unknown'
NO_FATHER_REASON = 'no_father'

BC_KEYS = ('child', 'mother', 'father')
GUARDIAN_KEYS = ('guardian', 'ward')


def _bc_words(c):
    """The certificate's own (status, reason) per name chip, before the unreadable rule and the cap."""
    ms = _coalesce(_get(c, 'display_mother_status'), _get(c, 'mother_status'))
    rows = {'child': (fact_status(_get(c, 'child_status')), _get(c, 'child_status')),
            'mother': (fact_status(ms), ms)}
    fs = _get(c, 'father_status')
    if _trim(_get(c, 'father_name')) or (_truthy(fs) and fs != 'no_ref'):   # a word read = a father to compare
        rows['father'] = (fact_status(fs), fs)
    elif NO_FATHER_STATUS is not None:
        rows['father'] = (NO_FATHER_STATUS, NO_FATHER_REASON)
    return rows


def _name_rows(words, keys, unreadable, cap, gf):
    out = []
    for k in keys:
        if k not in words:
            continue
        if cap:
            out.append((k, 'not', gf['reason'], True))
        elif unreadable:
            out.append((k, 'partial', 'unreadable', False))
        else:
            status, reason = words[k]
            out.append((k, status, '' if reason is None else str(reason), False))
    return out


def bc_rows(doc, c):
    """Type (when the genuineness check says anything but genuine / likely genuine), Child, Mother, Father."""
    gf = _genuineness_chip(doc)
    cap = gf is not None and gf['status'] == 'not'
    rows = [] if gf is None else [('type', gf['status'], gf['reason'], False)]
    unreadable = _truthy(_get(c, 'unreadable'))
    words = _bc_words(c)
    if unreadable and 'father' not in words:
        words['father'] = ('partial', 'unreadable')   # nothing read: the father is not known absent
    return rows + _name_rows(words, BC_KEYS, unreadable, cap, gf)


def guardianship_rows(doc, c):
    """Guardian, Ward. No Type chip and no cap: no genuineness scorer exists for the guardianship letter."""
    words = {k: (fact_status(_get(c, f'{k}_status')), _get(c, f'{k}_status')) for k in GUARDIAN_KEYS}
    return _name_rows(words, GUARDIAN_KEYS, _truthy(_get(c, 'unreadable')), False, None)


def rows_for(doc):
    """The rows of a read relationship document, or None when it is not one / its check is not an object."""
    dt = _get(doc, 'doc_type')
    field, fn = {'birth_certificate': ('bc_check', bc_rows),
                 'guardianship_letter': ('guardianship_check', guardianship_rows)}.get(dt, (None, None))
    c = _get(doc, field) if field else None
    return fn(doc, c) if isinstance(c, dict) else None


def student_action(key, state, reason, capped):
    """What the student does about an amber / red relationship chip ('none' on green / grey / plain)."""
    if state not in ('amber', 'red'):
        return 'none'
    if key == 'type':
        return 'reupload' if state == 'red' else 'we_check'   # red: the wrong document; amber: we look
    if capped or reason == 'unreadable':
        return 'reupload'                                     # upload a clear copy of the right document
    return 'fix_entry' if state == 'red' else 'we_check'      # mismatch: check what you entered
