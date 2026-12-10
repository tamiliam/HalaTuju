"""Chip Doc 7 Identity: the student's own IC (``ic``) and an earner's IC (``parent_ic``), ONE rule for both audiences.

DISPLAY ONLY, like the other chip modules: nothing here decides a verdict, a band, an award or eligibility,
no engine may import it (``tests/test_doc_chips_import_fence.py``), and it reads the SERIALIZER OUTPUT only
(``vision_name_verdict`` / ``vision_nric_verdict`` on the own IC; ``income_ic_check`` and its ``display_*``
words from ``link_display.income_ic_display`` on the earner's IC), so it runs no DB query. It never reads
``guardian_ic_name_match`` and never copies a name or a number into a chip.

- Type (the genuineness chip) comes FIRST and is hidden when the card is genuine / likely genuine. Amber
  (suspect): we check. Red (not an IC): Name and IC No are capped red (read off the wrong document).
- Own IC, Name: match green; partial amber; mismatch red; unreadable AMBER (owner A: could not read is a
  person-must-look, never red); nothing served grey. IC No: the same table.
- Earner's IC, Name / IC No (owner B): the card against the household's income proof, from
  ``display_proof_name_status`` / ``display_proof_nric_status`` (the raw ``proof_*`` word when no display
  word is served): match green; mismatch red; no_ref and anything unlisted grey (nothing to compare).
  Not readable (``readable`` false), or no number read for IC No: AMBER ``not_readable``.
- Wrong card (owner D): the old "wrong card" chip is retired; Name and IC No are both AMBER, reason
  ``wrong_card`` (the earner is confirmed another way; a person looks).
- Relationship (officer only, unchanged): the patronymic link chip of a father / brother / sister's card,
  shown only when no Type chip shows and the card is not a wrong card.
- The chip text is the field name only; the reason is the engine word.

A row is ``(key, status, reason, capped)`` with the OFFICER key (``ic_no``); ``doc_chips`` and
``doc_chips_student`` turn rows into chips (the student key is ``icNo``).
"""
from .doc_chips import _coalesce, _genuineness_chip, _get, _trim, _truthy, _word, fact_status

OWN_KEYS = ('name', 'ic_no')
# The own IC verdict words (``vision_name_verdict`` / ``vision_nric_verdict``: match / partial / mismatch /
# unreadable / '') take the officer tone table (``fact_status``), with ONE change, owner A: 'unreadable' is
# amber here (the officer drawer had it red, the student screen grey).
# Review r1 nit 5: this amber is the LIVE rule (``ic_rows``). The key document v1.1 SHADOW path
# (``v11_ic_rows``, request #90) does not change this table: it takes these rows and turns an unreadable
# Name / IC No RED afterwards (not on a capped row). So 'partial' here and "red" in ``v11_ic_rows`` are
# both right: one is today's screen, the other the shadow card. P2b moves the live screen to v1.1.
_OWN_OVERRIDE = {'unreadable': 'partial'}
# The earner's card against the income proof (``link_display``): match / mismatch / no_ref.
_PROOF = {'match': 'verified', 'mismatch': 'not', 'no_ref': 'unknown'}
_PROOF_FIELDS = (('name', 'display_proof_name_status', 'proof_name_status'),
                 ('ic_no', 'display_proof_nric_status', 'proof_nric_status'))
_PATRONYMIC_MEMBER = frozenset({'father', 'brother', 'sister'})
NOT_READABLE_REASON = 'not_readable'
WRONG_CARD_REASON = 'wrong_card'


def _type(doc):
    """(gf, cap, rows): the genuineness chip, whether it caps the rest red, and the Type row (or none)."""
    gf = _genuineness_chip(doc)
    cap = gf is not None and gf['status'] == 'not'
    return gf, cap, ([] if gf is None else [('type', gf['status'], gf['reason'], False)])


def ic_rows(doc):
    """The student's own IC: Type (when not genuine / likely genuine), Name, IC No."""
    gf, cap, rows = _type(doc)
    for key, field in (('name', 'vision_name_verdict'), ('ic_no', 'vision_nric_verdict')):
        if cap:
            rows.append((key, 'not', gf['reason'], True))
        else:
            w = _word(_get(doc, field))
            rows.append((key, _OWN_OVERRIDE.get(w) or fact_status(w), w or '', False))
    return rows


def v11_ic_rows(doc):
    """SHADOW (request #90 P2a; nothing live calls it): the own IC under key document v1.1 (request #90),
    halatuju_api/docs/card-points-system.html. The same rows as ``ic_rows`` with ONE change: an unreadable
    Name or IC No is RED (an unreadable must-have value is red; a wholly unreadable IC is Name red 3 +
    IC No red 3 = 6, Can't verify). Owner A's amber stays on the live ``ic_rows`` until P2b."""
    return [(key, 'not' if key in OWN_KEYS and not capped and reason == 'unreadable' else status, reason, capped)
            for key, status, reason, capped in ic_rows(doc)]


def wrong_card(c):
    """The display flag first (``link_display``), the engine's own flag when none is served."""
    return _truthy(_coalesce(_get(c, 'display_wrong_card'), _get(c, 'wrong_card')))


def parent_ic_rows(doc, c, officer=False):
    """An earner's IC: Type, Name, IC No (vs the income proof); the officer also gets the Relationship chip."""
    gf, cap, rows = _type(doc)
    readable = _truthy(_get(c, 'readable'))
    wrong = wrong_card(c)
    no_number = 'nric' in c and not _trim(_get(c, 'nric'))     # served, but no number was read
    for key, display, raw in _PROOF_FIELDS:
        if cap:
            rows.append((key, 'not', gf['reason'], True))
        elif not readable or (key == 'ic_no' and no_number):
            rows.append((key, 'partial', NOT_READABLE_REASON, False))
        elif wrong:
            rows.append((key, 'partial', WRONG_CARD_REASON, False))
        else:
            w = _word(_coalesce(_get(c, display), _get(c, raw)))
            rows.append((key, _PROOF.get(w, 'unknown'), w or '', False))
    if officer and gf is None and not wrong and _word(_get(c, 'member')) in _PATRONYMIC_MEMBER:
        ns = _get(c, 'name_status')
        rows.append(('relationship', fact_status(ns), '' if ns is None else str(ns), False))
    return rows


def ic_student_action(key, state, reason, capped):
    """What the student does about an amber / red IC chip ('none' on green / grey / plain)."""
    if state not in ('amber', 'red'):
        return 'none'
    if key == 'type':
        return 'reupload' if state == 'red' else 'we_check'   # red: not an IC; amber: we look
    if capped or reason in ('unreadable', NOT_READABLE_REASON):
        return 'reupload'                                     # upload a clear copy of the right card
    if reason == WRONG_CARD_REASON:
        return 'we_check'                                     # the earner is confirmed another way
    return 'fix_entry' if state == 'red' else 'we_check'      # mismatch: check what you entered


# ── request #90 P2f1: the earner's IC under key document v1.2, SHADOW ONLY ──────────────────
# Nothing live calls it. Inside this module a v11 function never calls another v11 function by name (the
# shadow scan, ``tests/test_req90_shadow_no_live_change.py``, reads every ``v11_*`` name of this module).
NOT_PRINTED_REASON = 'not_printed'   # the income document prints no IC number: grey, Name then weight 2
NAME_LINK_REASON = 'match'       # the father / brother / sister name link holds
NO_NAME_LINK_REASON = 'mismatch'
_SIBLING = frozenset({'brother', 'sister'})


def _v12_proof_word(c, display, raw):
    """The tie word. v1.2 "show on both, score once" (line 523): a raw mismatch is a mismatch here even
    where today's display word softens it; otherwise the display word first, as today."""
    w = _word(_get(c, raw))
    return 'mismatch' if w == 'mismatch' else _word(_coalesce(_get(c, display), _get(c, raw)))


def _v12_link_row(c):
    """Relationship row of a father / brother / sister's card, from the patronymic name link
    (``name_status``). Father with no birth certificate: the link is his relationship proof, worth 2, so no
    link is RED ('mismatch'). Brother / sister: worth 0, no link is AMBER "please check", never red.
    Not worked out yet (unknown / pending / anything else): grey."""
    member = _word(_get(c, 'member'))
    ns = _word(_get(c, 'name_status'))
    if ns == 'match':
        return ('relationship', 'verified', NAME_LINK_REASON, False)
    if ns == 'mismatch':
        return ('relationship', 'partial' if member in _SIBLING else 'not', NO_NAME_LINK_REASON, False)
    return ('relationship', 'unknown', ns or '', False)


def v11_parent_ic_rows(doc, c, officer=False):
    """SHADOW (request #90 P2f1): an earner's IC under key document v1.2 (lines 412-581 the income chips,
    483-536 Relationship, 523 show on both / score once, 656-706 line 660 unreadable = red).

    - Type: the genuineness chip, as today; a red Type caps Name and IC No red.
    - Name and IC No against the STR or the income document (``proof_kind``). Before that document is
      uploaded (no ``proof_kind``): both GREY 'no_ref' (nothing to compare yet).
    - A must-have value that cannot be read is RED 'not_readable' (today amber): the card not readable,
      or no IC number read on it.
    - A mismatch is RED on both documents (the raw ``proof_*`` word, even where today's display word is not
      red); it is scored once, here.
    - The income document prints no IC number (``proof_nric_status`` 'no_ref' with a proof): IC No GREY
      'not_printed'. The card points then give Name weight 2 (a grey IC No row, as ``slip_ic_not_captured``).
    - Wrong card: AMBER 'wrong_card', as today.
    - Relationship (officer, as today: no Type chip, not a wrong card, a father / brother / sister): the name
      link (``_v12_link_row``). For a father with a birth certificate, the certificate's chip is the one the
      card uses (``doc_chips_relationship``), the better of the two papers."""
    gf, cap, rows = _type(doc)
    readable = _truthy(_get(c, 'readable'))
    wrong = wrong_card(c)
    no_number = 'nric' in c and not _trim(_get(c, 'nric'))
    proof = _word(_get(c, 'proof_kind'))
    for key, display, raw in _PROOF_FIELDS:
        if cap:
            rows.append((key, 'not', gf['reason'], True))
        elif not readable or (key == 'ic_no' and no_number):
            rows.append((key, 'not', NOT_READABLE_REASON, False))
        elif wrong:
            rows.append((key, 'partial', WRONG_CARD_REASON, False))
        elif not proof:
            rows.append((key, 'unknown', 'no_ref', False))
        else:
            w = _v12_proof_word(c, display, raw)
            if key == 'ic_no' and w == 'no_ref':
                rows.append((key, 'unknown', NOT_PRINTED_REASON, False))
            else:
                rows.append((key, _PROOF.get(w, 'unknown'), w or '', False))
    if officer and gf is None and not wrong and _word(_get(c, 'member')) in _PATRONYMIC_MEMBER:
        rows.append(_v12_link_row(c))
    return rows
