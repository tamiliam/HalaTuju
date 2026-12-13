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
_V12_NOT_PRINTED = 'not_printed'   # the income document prints no IC number: grey, Name then weight 2
_V12_NOT_COMPARED = 'not_compared'  # route 3: the support letter is not compared with this card (grey)
_V12_UNREADABLE = 'unreadable'     # the income document is there, its value was not read (red, line 660)
_V12_WAITING = 'pending'           # principle 10 (lines 95, 675): still being read, no colour (grey)
_V12_NAME_LINK = 'match'           # the father / brother / sister name link holds
_V12_NO_NAME_LINK = 'mismatch'
_V12_CHECK_LINK = 'uncertain'      # the card was read, its name marker is out of place: "please check" (amber)
_V12_READ_WORDS = frozenset({'match', 'mismatch'})
_SIBLING = frozenset({'brother', 'sister'})


def _v12_proof_word(c, display, raw):
    """The tie word. v1.2 "show on both, score once" (line 523): a raw mismatch is a mismatch here even
    where today's display word softens it (partial / close / no_ref); otherwise the display word first, as
    today. Review r2 S-D: the raw word wins ONLY when the display word is not 'match' (``link_display``'s
    clean-name rescue against the proof stays green) and the card is not deferred (a deferred read stays
    Waiting: ``v11_parent_ic_rows`` shows it grey before it gets here)."""
    w = _word(_get(c, raw))
    shown = _word(_coalesce(_get(c, display), _get(c, raw)))
    if w == 'mismatch' and shown != 'match' and not _truthy(_get(c, 'deferred')):
        return 'mismatch'
    return shown


def _v12_link_row(doc, c):
    """Relationship row of a father / brother / sister's card, from the patronymic name link
    (``name_status``). Father with no birth certificate: the link is his relationship proof, worth 2, so no
    link is RED ('mismatch'). Brother / sister: worth 0, no link is AMBER "please check", never red.
    The card WAS read and carries the family name in the wrong place (``marker_out_of_place``, laid on the
    check by ``card_chips_income``): AMBER, never Waiting for ever (key document line 86, "there is a gap, or
    the system is not sure of its read"; lead ruling 2026-12-12). A card still being read, or one our read
    service failed on, stays Waiting. Not worked out yet (unknown / pending / anything else): grey."""
    member = _word(_get(c, 'member'))
    ns = _word(_get(c, 'name_status'))
    if ns == 'match':
        return ('relationship', 'verified', _V12_NAME_LINK, False)
    if ns == 'mismatch':
        return ('relationship', 'partial' if member in _SIBLING else 'not', _V12_NO_NAME_LINK, False)
    if ns == 'pending' and _truthy(_get(c, 'marker_out_of_place')) and not _v12_still_reading(doc, c):
        return ('relationship', 'partial', _V12_CHECK_LINK, False)
    return ('relationship', 'unknown', ns or '', False)


def _link_waits_for(bc):
    """True while the birth certificate that could still prove the father is being read (``_v12_waiting``: never
    read, or our service failed on it). It ends when the sweep gives up (``service_retry_open``, 72 hours). A
    certificate our hourly upload limit put off (``rate_limited``) holds nothing (lead ruling, 2026-12-13)."""
    from .doc_chips_income import _v12_waiting
    from .read_errors import RATE_LIMITED, service_retry_open
    vf = _get(bc, 'vision_fields')
    limited = RATE_LIMITED in (_trim(_get(bc, 'vision_error')), _trim(_get(vf, 'error')))
    return _v12_waiting(bc) and not limited and service_retry_open(vf)


def father_link_rows(doc, c, rows, bc=None):
    """A father's IC rows, his Relationship settled when nobody can judge his name link (the student's name
    carries no father's name). His name link is his proof, so after submit that is no link: RED, 6 points.
    Before submit (``link_unjudged``, laid on the check by ``card_chips_income``) it is GREY and costs 0: Check 1
    asks for the minimum papers, and "stranger can be caught by Check 2 or reviewer" (owner ruling W1,
    2026-12-13). A card still being read stays Waiting; a link the birth certificate proved stays green. While
    ``bc``, his birth certificate, is still being read, a red or unjudged link waits for it, before and after
    submit (key document line 95): the certificate may prove him. A green or amber link stands."""
    if _link_waits_for(bc):
        return [('relationship', 'unknown', _V12_WAITING, False)
                if r[0] == 'relationship' and r[1] in ('not', 'unknown') else r for r in rows]
    if not _truthy(_get(c, 'link_unjudged')):
        return [('relationship', 'not', _V12_NO_NAME_LINK, False)
                if r == ('relationship', 'unknown', 'unknown', False) else r for r in rows]
    word = _V12_WAITING if _v12_still_reading(doc, c) else 'unknown'
    return [('relationship', 'unknown', word, False) if r[0] == 'relationship' and r[1] != 'verified' else r
            for r in rows]


def _v12_still_reading(doc, c):
    """True while the card is still being read (review r1 S3, as P2a's ``card_chips.ic_entry``): the read is
    deferred for a second opinion (``deferred``), our read service failed on it
    (``read_errors.is_ic_service_error``, the Identity card's own rule), or the served ``vision_run_at`` is
    empty with no read error."""
    from .read_errors import is_ic_service_error
    err = _trim(_get(doc, 'vision_error'))
    if _truthy(_get(c, 'deferred')) or is_ic_service_error(err):
        return True
    return isinstance(doc, dict) and 'vision_run_at' in doc and not doc['vision_run_at'] and not err


def _v12_unread_proof_row(c, key):
    """The row when the income document IS there (``proof_kind``) but the raw ``proof_*`` word is 'no_ref'
    (that field was not read off it). Review r1 M2: Name RED 'unreadable' (a must-have value that cannot be
    read, line 660). IC No GREY 'not_printed' only when the document WAS read (its name was compared) and
    simply prints no number; else RED 'unreadable' too. On a chain-verified earner the engine itself turns a
    mismatch into 'no_ref' (``identity_checks``), so there the row stays GREY 'no_ref' (nothing to tell). An
    income document still being read (``proof_waiting``, set by ``card_chips_income``) gives this card no
    colour either: GREY 'pending' (principle 10, line 95)."""
    if _truthy(_get(c, 'chain_verified')):
        return (key, 'unknown', 'no_ref', False)
    if _truthy(_get(c, 'proof_waiting')):
        return (key, 'unknown', _V12_WAITING, False)
    if key == 'ic_no' and _word(_get(c, 'proof_name_status')) in _V12_READ_WORDS:
        return (key, 'unknown', _V12_NOT_PRINTED, False)
    return (key, 'not', _V12_UNREADABLE, False)


def v11_parent_ic_rows(doc, c, officer=False, informal=False):
    """SHADOW (request #90 P2f1): an earner's IC under key document v1.2 (lines 412-581 the income chips,
    483-536 Relationship, 523 show on both / score once, 656-706 line 660 unreadable = red).

    - Type: the genuineness chip, as today; a red Type caps Name and IC No red.
    - Still being read (``deferred``, or an empty served ``vision_run_at``): Name and IC No GREY 'pending'
      (Waiting, principle 10), never red (review r1 S3).
    - A must-have value that cannot be read is RED 'not_readable' (today amber): the card read and not
      readable, or no IC number read on it.
    - Name and IC No against the STR or the payslip / EPF (``proof_kind``). No income document to compare
      with yet (no ``proof_kind``): both GREY 'no_ref' (line 523: "Before the STR is uploaded, the parent
      IC's Name and IC No stay grey"). Review r1 M1: on route 3 (an informal earner, proved by a support
      letter) ``proof_kind`` is ALWAYS empty, because the engine never compares the card with the support
      letter; no served fact on this payload tells route 3 apart (``income_route`` is only 'str' / 'salary',
      per household). So the CALLER says so (``informal=True``, from the earner's documents) and both rows
      are GREY 'not_compared' (not compared yet), not 'no_ref'. Needs a served field (P2f2): the support
      letter as a ``proof_kind`` with its own ``proof_*`` words.
    - The income document there but the field not read off it (raw ``proof_*`` 'no_ref'):
      ``_v12_unread_proof_row`` (review r1 M2: Name red; IC No grey 'not_printed' only when it was read).
    - A mismatch is RED on both documents (the raw ``proof_*`` word, even where today's display word is not
      red); it is scored once, here.
    - Wrong card: AMBER 'wrong_card', as today.
    - Relationship (officer, as today: no Type chip, not a wrong card, a father / brother / sister): the name
      link (``_v12_link_row``). A father's card with an AMBER Type (``suspect``) whose name was read is judged
      too: the Type costs its own weight, and the link is never counted as a missing document on top (W1). When
      our own read of it failed or has not run, the link waits; a card read with no name on it stays red. For
      a father with a birth certificate, the certificate's chip is the one the card uses
      (``doc_chips_relationship``), the better of the two papers."""
    gf, cap, rows = _type(doc)
    readable = _truthy(_get(c, 'readable'))
    wrong = wrong_card(c)
    no_number = 'nric' in c and not _trim(_get(c, 'nric'))
    proof = _word(_get(c, 'proof_kind'))
    waiting = _v12_still_reading(doc, c)
    for key, display, raw in _PROOF_FIELDS:
        if cap:
            rows.append((key, 'not', gf['reason'], True))
        elif waiting:
            rows.append((key, 'unknown', _V12_WAITING, False))
        elif not readable or (key == 'ic_no' and no_number):
            rows.append((key, 'not', NOT_READABLE_REASON, False))
        elif wrong:
            rows.append((key, 'partial', WRONG_CARD_REASON, False))
        elif not proof:
            rows.append((key, 'unknown', _V12_NOT_COMPARED if informal else 'no_ref', False))
        elif _word(_get(c, raw)) == 'no_ref':
            rows.append(_v12_unread_proof_row(c, key))
        else:
            w = _v12_proof_word(c, display, raw)
            rows.append((key, _PROOF.get(w, 'unknown'), w or '', False))
    member = _word(_get(c, 'member'))
    doubtful_father = (member == 'father' and gf is not None and gf['status'] == 'partial'
                       and (_trim(_get(c, 'name')) or waiting))
    if officer and (gf is None or doubtful_father) and not wrong and member in _PATRONYMIC_MEMBER:
        rows.append(_v12_link_row(doc, c))
    return rows
