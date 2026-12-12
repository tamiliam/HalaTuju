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
from .doc_chips_income import _v12_waiting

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


# ── request #90 P2f1: Relationship under key document v1.2, SHADOW ONLY ─────────────────────
# Key document lines 483-536: ONE derived chip per earner. Each side is scored like Identity: Name 1 + IC
# No 1, or Name 2 when no IC number is printed; amber costs the weight, red 3 times. The worse side sets
# the chip: 0-1 green, 2-3 green with a note, 4-5 amber, 6+ red. Nothing live calls these. The band
# numbers are the key document's own (this module may not import ``card_points``: a live chip module).
_V12_COST = {'verified': 0, 'unknown': 0, 'partial': 1, 'not': 3}
#: A side word (``match_bands.chip_status`` / the check's own word) as (Name colour, IC No colour).
#: check = name exact or close + number far: the worse reading (close) is taken. check_one = a number
#: with no name, or a typed-only name: the worse reading is taken (Name red, IC No amber). Both are
#: ambiguous words: per-value levels are a served field we do not have (see the P2f1 report).
#: The pairs are two STATUSES (named below), not a (status, reason) chip tuple.
_G = 'verified'
_A = 'partial'
_R = 'not'
_V12_SIDE = {'match': (_G, _G), 'check_near': (_A, _A), 'close': (_A, _A), 'partial': (_A, _A),
             'check_name': (_R, _G), 'check': (_A, _R), 'check_both': (_R, _A), 'check_one': (_R, _A),
             'mismatch': (_R, _R), 'unreadable': (_R, _R), 'not_read': (_R, _R)}
#: The chip per band: (status, reason).
_V12_BANDS = ((1, 'verified', 'match'), (3, 'verified', 'close'), (5, 'partial', 'uncertain'))
_V12_RED = ('not', 'cannot_verify')
#: Relationship reason words, best first (the better paper wins).
V11_REL_RANK = ('match', 'close', 'uncertain', 'mismatch', 'no_ref', 'cannot_verify', 'unreadable',
                'no_father', 'not_found')
_LABEL = {'child': ('Child', "the student's IC"), 'mother': ('Mother', "the mother's IC"),
          'father': ('Father', "the father's IC"), 'guardian': ('Guardian', "the guardian's IC"),
          'ward': ('Child', "the student's IC")}
_VERB = {'verified': ('matches', 'matches exactly'), 'partial': ('is close to', 'is close'),
         'not': ('differs from', 'differs')}


def _v12_side_points(word, ic_printed=True):
    """PURE: (points, values) of ONE side from its word, or (None, []) when there is nothing to compare yet
    (no_ref / pending / unknown / blank). ``values`` = [(value, colour)], value 'name' / 'ic_no'."""
    pair = _V12_SIDE.get(word if isinstance(word, str) else '')
    if pair is None:
        return None, []
    if not ic_printed:
        return 2 * _V12_COST[pair[0]], [('name', pair[0])]
    return _V12_COST[pair[0]] + _V12_COST[pair[1]], [('name', pair[0]), ('ic_no', pair[1])]


def _v12_band(points):
    """PURE: (status, reason) of the chip for the worse side's points (key document line 527 table)."""
    for top, status, reason in _V12_BANDS:
        if points <= top:
            return status, reason
    return _V12_RED


def _v12_note(side, values):
    """The plain-words note of a weak side, e.g. "Child name differs from the student's IC; IC No matches
    exactly." (the key document's own example)."""
    label, against = _LABEL[side]
    parts = []
    for value, colour in values:
        if colour == 'unknown':
            continue
        verb = _VERB[colour]
        parts.append(f'{label} name {verb[0]} {against}' if value == 'name' else f'IC No {verb[1]}')
    return '; '.join(parts) + '.' if parts else ''


def _v12_paper(sides):
    """PURE: one paper's relationship from its sides [(side, word, ic_printed)]. Returns
    ``{'row': ('relationship', status, reason, False), 'points': int or None, 'note': str}``. The worse side
    sets the chip. A side with nothing to compare yet (grey / unknown / pending) never lets the chip go
    green (review r1: the chip is only as strong as its weaker tie, line 527): when another side already
    costs 4 or more (amber / red) that side's chip shows; otherwise the chip is grey 'no_ref' (points None).
    No side to compare at all: grey 'no_ref'. The note (a green 'close' chip only) names the weak side's
    values in plain words."""
    scored, open_side = [], False
    for side, word, ic_printed in sides:
        pts, values = _v12_side_points(word, ic_printed)
        if pts is None:
            open_side = True
        else:
            scored.append((pts, side, values))
    grey = {'row': ('relationship', 'unknown', 'no_ref', False), 'points': None, 'note': ''}
    if not scored:
        return grey
    pts, side, values = max(scored, key=lambda s: s[0])
    status, reason = _v12_band(pts)
    if open_side and status == 'verified':
        return grey
    note = _v12_note(side, values) if reason == 'close' else ''
    return {'row': ('relationship', status, reason, False), 'points': pts, 'note': note}


_V12_BC_READ_FIELDS = ('child_name', 'mother_name', 'mother_nric', 'father_name', 'bc_number')
_V12_BC_WAITING = 'pending'        # principle 10 (lines 95, 675): not read yet, no colour (grey)


def _v12_bc_relationship(c, earner, doc=None):
    """The birth certificate's Relationship for one earner ('mother' or 'father'), key document lines
    483-536. Side 1: Child (name and IC No vs the student's IC). Side 2: the Mother (name and IC No vs the
    mother's IC; Name weight 2 when the certificate prints no mother's IC number), or the Father (name and
    IC No vs the father's IC): ``father_ic_status``, which the Income card's adapter lays on
    (``card_chips_income._with_parent_side``). Without it the served ``father_status`` stands, NAME ONLY (weight
    2): that word compares him with the father's name inside the STUDENT's name, not with his IC. A certificate
    that cannot be read: red 'unreadable'. A father the certificate does not name: red 'no_father' (this
    paper does not prove him). Not a dict: None.

    Review r2 S-A: a certificate whose read is deferred or has not run (``doc_chips_income._v12_waiting`` on the
    served ``doc``), or one whose served read fields (``_V12_BC_READ_FIELDS``) are ALL served and ALL blank
    (read nothing at all; ``unreadable`` is False for that, TD-391), is GREY 'pending' with no points
    (Waiting, principle 10), BEFORE the no-father test: an unread certificate never says "no father"."""
    if not isinstance(c, dict):
        return None
    if _truthy(_get(c, 'unreadable')):
        return {'row': ('relationship', 'not', 'unreadable', False), 'points': 6, 'note': ''}
    if (doc is not None and _v12_waiting(doc)) or (
            all(k in c for k in _V12_BC_READ_FIELDS) and not any(_trim(_get(c, k)) for k in _V12_BC_READ_FIELDS)):
        return {'row': ('relationship', 'unknown', _V12_BC_WAITING, False), 'points': None, 'note': ''}
    sides = [('child', _get(c, 'child_status'), True)]
    if earner == 'mother':
        sides.append(('mother', _coalesce(_get(c, 'display_mother_status'), _get(c, 'mother_status')),
                      bool(_trim(_get(c, 'mother_nric')))))
    elif earner == 'father':
        fs = _get(c, 'father_status')
        if not _trim(_get(c, 'father_name')) and not (_truthy(fs) and fs != 'no_ref'):
            return {'row': ('relationship', 'not', NO_FATHER_REASON, False), 'points': 6, 'note': ''}
        on_ic = _get(c, 'father_ic_status')
        sides.append(('father', fs, False) if on_ic is None else
                     ('father', on_ic, bool(_trim(_get(c, 'father_nric')))))
    return _v12_paper(sides)


def _v12_guardianship_relationship(c):
    """The guardianship letter's Relationship, key document lines 483-536. Side 1: the Ward (name vs the
    student's IC; NAME ONLY, weight 2: no ward IC No is served). Side 2: the Guardian (name and IC No vs
    the guardian's IC; Name weight 2 when the letter prints no guardian IC number). A letter that cannot be
    read: red 'unreadable'. Not a dict: None."""
    if not isinstance(c, dict):
        return None
    if _truthy(_get(c, 'unreadable')):
        return {'row': ('relationship', 'not', 'unreadable', False), 'points': 6, 'note': ''}
    return _v12_paper([('ward', _get(c, 'ward_status'), False),
                      ('guardian', _get(c, 'guardian_status'), bool(_trim(_get(c, 'guardian_nric'))))])


def _v12_name_rows(words, keys, unreadable, cap, gf):
    """As ``_name_rows`` with ONE v1.2 change (line 660): a paper that cannot be read is RED, not amber."""
    return [(k, 'not', st_why, cap_) if (st == 'partial' and st_why == 'unreadable' and not cap_) else
            (k, st, st_why, cap_) for k, st, st_why, cap_ in _name_rows(words, keys, unreadable, cap, gf)]


def v11_bc_rows(doc, c, earner=None):
    """SHADOW (request #90 P2f1): the birth certificate under key document v1.2 (lines 483-536, 660). Today's
    rows (Type, Child, Mother, Father) with an unreadable certificate RED; then, when ``earner`` is 'mother'
    or 'father', that earner's ONE Relationship row (``_v12_bc_relationship``). The Child, Mother and Father
    rows show; the Relationship row is the one with weight (2)."""
    gf = _genuineness_chip(doc)
    cap = gf is not None and gf['status'] == 'not'
    rows = [] if gf is None else [('type', gf['status'], gf['reason'], False)]
    unreadable = _truthy(_get(c, 'unreadable'))
    words = _bc_words(c)
    if unreadable and 'father' not in words:
        words['father'] = ('partial', 'unreadable')
    rows += _v12_name_rows(words, BC_KEYS, unreadable, cap, gf)
    rel = _v12_bc_relationship(c, earner, doc) if earner in ('mother', 'father') else None
    if rel is not None:
        rows.append(('relationship', 'not', gf['reason'], True) if cap else rel['row'])
    return rows


def v11_guardianship_rows(doc, c):
    """SHADOW (request #90 P2f1): the guardianship letter under key document v1.2 (lines 483-536, 660). A NEW
    Type row first: the genuineness chip when one is served; else a letter that cannot be read is RED
    'unreadable'; else GREY 'not_compared' (no guardianship genuineness scorer exists: needs a served field).
    Then Guardian and Ward (an unreadable letter RED), then the Relationship row
    (``_v12_guardianship_relationship``). A red Type caps Guardian, Ward and Relationship red."""
    gf = _genuineness_chip(doc)
    cap = gf is not None and gf['status'] == 'not'
    unreadable = _truthy(_get(c, 'unreadable'))
    if gf is not None:
        rows = [('type', gf['status'], gf['reason'], False)]
    else:
        rows = [('type', 'not', 'unreadable', False) if unreadable else ('type', 'unknown', 'not_compared', False)]
    words = {k: (fact_status(_get(c, f'{k}_status')), _get(c, f'{k}_status')) for k in GUARDIAN_KEYS}
    rows += _v12_name_rows(words, GUARDIAN_KEYS, unreadable, cap, gf)
    rows.append(('relationship', 'not', gf['reason'], True) if cap else _v12_guardianship_relationship(c)['row'])
    return rows


def v11_best_relationship(row_lists):
    """SHADOW, PURE (key document line 533, "if two papers give proof, the chip uses the better one"): the
    best Relationship row among several documents' rows (each a list of rows, e.g. ``v11_bc_rows`` with the
    earner, ``v11_guardianship_rows``, the earner's IC rows with its name link). Better = earlier in
    ``V11_REL_RANK`` (an unlisted reason ranks after them). No paper with a Relationship row: red 'not_found'
    (no paper at all = red). Tie-breaks: an uncapped row beats a capped one (a capped row is read off the
    wrong document) even when the uncapped row is red; then the reason rank; then the cheaper colour
    (green, amber, grey, red: the same reason, e.g. 'mismatch', is amber on a sibling, red on a father)."""
    found = [r for rows in (row_lists or ()) for r in (rows or ()) if r and r[0] == 'relationship']
    if not found:
        return ('relationship', 'not', 'not_found', False)
    order = {w: i for i, w in enumerate(V11_REL_RANK)}
    colour = {'verified': 0, 'partial': 1, 'unknown': 2, 'not': 3}
    return min(found, key=lambda r: (bool(r[3]), order.get(r[2], len(order)), colour.get(r[1], 4)))
