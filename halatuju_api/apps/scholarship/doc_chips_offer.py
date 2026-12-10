"""Chip S7: the offer letter's chips, ONE rule for both audiences.

DISPLAY ONLY, like the other chip modules: nothing here decides a verdict, a band, an award or eligibility,
no engine may import it (``tests/test_doc_chips_import_fence.py``), and it reads the SERIALIZER OUTPUT only
(``pathway_check``, the engine words of ``pathway_engine.student_offer_check``, and ``authenticity``), so it
runs no DB query and imports no engine.

Chips, in order (the chip text is the field name only):

- Type: the genuineness chip (``doc_chips._genuineness_chip``). Hidden on genuine / likely genuine; amber on
  suspect; red on ``not_offer_letter`` (any ``not_*`` word). Shown first.
- Name: match green; partial / uncertain / unreadable amber; mismatch red; pending grey.
- IC No (officer ``ic_no``, student ``icNo``): match green; unreadable amber; mismatch red; pending (no IC on
  the profile to compare) amber on a read letter (owner s7a, 2 Dec), grey on an unread one;
  ``not_printed`` (an issuer that prints no IC by design) grey, NO reason, never green.
  Name and IC No are red ONLY on ``mismatch`` (``NAME_IC_RED``, a fixed copy of
  ``verdict_ladder._OFFER_CHIP_RED``; a test compares the two).
- Pathway (student label "Course"): match / ``pathway_set_by_offer`` green; mismatch amber (never red);
  anything else grey. A course switch folds into Pathway, amber, reason 'switched' (owner Q2, final).
- Reporting date: green only when ``reporting_official`` is True, else the plain date (owner Q3, final).
  The green chip carries the date as its value too (review r1 nit 4; the officer's fact chip keeps the
  standard shape, so only the student chip serves it). Blank on a read letter = amber, reason ``not_shown``.
  Under a red Type a Reporting date status chip goes grey like Pathway (owner Q1 (a)) and, on the student
  side, still keeps the date read as its value (review r2 nit 1); a plain date stays.

An unread letter (Name and IC both ``pending``, today's rule) shows Name, IC No, Pathway and Reporting date
grey (reason ``pending``), so its pill is Unread; a Type chip, when the genuineness check has spoken, still
shows. A check with NO name key and NO ic key (an empty ``{}``) is unread too, but shows no STATUS chips
(only a Type chip that has spoken); the student screen still shows the plain values copied off the letter;
its pill is Unread (review r1 nit 3, r2 nit 3).

OWNER DECISION s7a (review r1 finding 1): owner chose (a), 2 Dec. On a READ letter (Name not ``pending``) IC
``pending`` (no IC on the profile) is AMBER, reason ``pending``, student action we_check, so the pill reads
Check. Name ``pending`` alone keeps its grey (with IC green the pill still reads Verified).

A row is ``(key, status, reason, capped, kind, value)``: key is the OFFICER key; kind is ``fact`` or ``plain``
(a value copied from the letter, value set). ``doc_chips`` and ``doc_chips_student`` turn rows into chips.
"""
from .doc_chips import _genuineness_chip, _get, _trim, _truthy, _word

# The officer keys, in screen order.
OFFER_KEYS = ('type', 'name', 'ic_no', 'pathway', 'reportingDate')

# A fixed copy of ``verdict_ladder._OFFER_CHIP_RED`` (the words that count as a red offer identity chip on
# the ladder). Not imported (no engine import here); ``tests/test_doc_chips_offer.py`` compares the two.
NAME_IC_RED = frozenset({'mismatch'})

# Name / IC No words that are not red. Anything unlisted is grey. (Red comes ONLY from NAME_IC_RED.)
_NAME = {'match': 'verified', 'partial': 'partial', 'uncertain': 'partial', 'unreadable': 'partial',
         'pending': 'unknown'}
# Owner s7a (2 Dec): IC 'pending' on a READ letter (no IC on the profile) is amber. An unread letter (Name AND
# IC 'pending') never reaches this table (``is_unread``), so it stays all grey.
_IC = {'match': 'verified', 'unreadable': 'partial', 'pending': 'partial', 'not_printed': 'unknown'}


# ── owner question Q1 ──────────────────────────────────────────────────────────────────────────
# Owner Q1: owner answered (a), 1 Dec (FINAL): under a red Type (not an offer letter from a public institution),
# Name and IC No keep their own colours and Pathway goes grey (the course of a letter that is not a public
# offer is not compared). (b) would cap all three red: move 'pathway' to Q1_TYPE_RED_CAPS and add 'name',
# 'ic_no' there. Review r1 nit 2: a Reporting date status chip greys too (an amber 'not_shown' beside the
# Type chip's reupload asked the student for a date on a letter that is not a public offer); a plain date
# stays a plain value.
Q1_TYPE_RED_GREYS = frozenset({'pathway', 'reportingDate'})
Q1_TYPE_RED_CAPS = frozenset()


def _q1_type_red_policy(key, status, reason, type_red_reason):
    """Owner Q1: what a red Type does to one chip. Returns (status, reason, capped)."""
    if type_red_reason is None:
        return status, reason, False
    if key in Q1_TYPE_RED_CAPS:
        return 'not', type_red_reason, True
    if key in Q1_TYPE_RED_GREYS:
        return 'unknown', type_red_reason, False
    return status, reason, False


# ── owner question Q2 ──────────────────────────────────────────────────────────────────────────
# Owner Q2: owner answered (a), 1 Dec (FINAL): a course switch (``switched_from``: this offer replaced an earlier
# offer for a different course) folds into the Pathway chip, amber, reason 'switched'; there is no separate
# Switched chip (the Checks panel shows from -> to, web Phase B). A pathway mismatch keeps its own reason (it
# is amber already). (b) = False would keep the Pathway colour and add a separate amber 'switched' chip.
Q2_SWITCHED_AS_PATHWAY = True


def _q2_switched_as_pathway(status, reason, switched):
    """Owner Q2: the Pathway (status, reason) and the extra Switched row (or None)."""
    if not switched:
        return (status, reason), None
    if not Q2_SWITCHED_AS_PATHWAY:
        return (status, reason), ('switched', 'partial', 'switched', False, 'fact', None)
    if status == 'partial':                        # a mismatch is amber already and keeps its reason
        return (status, reason), None
    return ('partial', 'switched'), None


# ── owner question Q3 ──────────────────────────────────────────────────────────────────────────
# Owner Q3: owner answered (a), 1 Dec (FINAL): on a read letter the Reporting date is green only when it is
# a validated official registration summons (``reporting_official`` exactly True), otherwise the date is a
# plain value (never green). (b) = False: always a plain value. Either way a blank date on a read letter is
# amber, reason 'not_shown' (never 'not_printed').
Q3_GREEN_WHEN_OFFICIAL = True


def _q3_reporting_date_state(c):
    """Owner Q3: the Reporting date row's (status, reason, kind, value) on a read letter."""
    date = _trim(_get(c, 'reporting_date'))
    if not date:
        return 'partial', 'not_shown', 'fact', None
    if Q3_GREEN_WHEN_OFFICIAL and _get(c, 'reporting_official') is True:
        return 'verified', 'official', 'fact', date            # review r1 nit 4: the date rides along
    return 'unknown', 'read', 'plain', date


# ── the rows ───────────────────────────────────────────────────────────────────────────────────

def _name_ic_state(word, table):
    """Name / IC No (status, reason): red only on a NAME_IC_RED word; anything unlisted grey."""
    w = _word(word)
    if w in NAME_IC_RED:
        return 'not', w
    return table.get(w, 'unknown'), (w or '')


def _pathway(c):
    """Pathway (status, reason) before Q1 / Q2: match or set by a genuine offer green; mismatch amber."""
    w = _word(_get(c, 'pathway'))
    if w == 'match':
        return 'verified', 'match'
    if _get(c, 'pathway_set_by_offer') is True:
        return 'verified', 'set_by_offer'
    if w == 'mismatch':
        return 'partial', 'mismatch'
    return 'unknown', (w or 'unknown')


def is_unread(c):
    """Today's rule for a letter not read yet: Name and IC both 'pending'."""
    return _word(_get(c, 'name')) == 'pending' and _word(_get(c, 'ic')) == 'pending'


def is_empty(c):
    """Review r1 nit 3: a check with no name key and no ic key (an empty ``{}``) has read nothing."""
    return 'name' not in c and 'ic' not in c


def _offer_row(key, status, reason, capped=False, kind='fact', value=None):
    return (key, status, '' if reason is None else str(reason), capped, kind, value)


def offer_rows(doc, c):
    """Type (when shown), Name, IC No, Pathway (and, with Q2 (b), Switched), Reporting date."""
    gf = _genuineness_chip(doc)
    red = gf['reason'] if gf is not None and gf['status'] == 'not' else None
    rows = [] if gf is None else [_offer_row('type', gf['status'], gf['reason'])]
    if is_empty(c):
        return rows                                 # nothing read: no chips (a Type that has spoken stays)
    if is_unread(c):
        return rows + [_offer_row(k, 'unknown', 'pending') for k in OFFER_KEYS[1:]]
    name = _name_ic_state(_get(c, 'name'), _NAME)
    ic = _name_ic_state(_get(c, 'ic'), _IC)
    if ic[1] == 'not_printed':
        ic = (ic[0], '')                            # grey, no reason line (OCR-13)
    path, switched_row = _q2_switched_as_pathway(*_pathway(c), _truthy(_get(c, 'switched_from')))
    for key, (status, reason) in (('name', name), ('ic_no', ic), ('pathway', path)):
        rows.append(_offer_row(key, *_q1_type_red_policy(key, status, reason, red)))
    if switched_row is not None:
        rows.append(switched_row)
    status, reason, kind, value = _q3_reporting_date_state(c)
    capped = False
    if kind == 'fact':                              # Q1: a status chip greys under a red Type; a plain date stays
        status, reason, capped = _q1_type_red_policy('reportingDate', status, reason, red)
    return rows + [_offer_row('reportingDate', status, reason, capped, kind=kind, value=value)]


def rows_for(doc):
    """The rows of an offer letter, or None when it is not one / its check is not an object."""
    if _get(doc, 'doc_type') != 'offer_letter':
        return None
    c = _get(doc, 'pathway_check')
    return offer_rows(doc, c) if isinstance(c, dict) else None


# ── key document v1.1 (request #90), SHADOW (P2a: nothing live calls it) ───────────────────────
# halatuju_api/docs/card-points-system.html. Three changes on top of ``offer_rows``, nothing else:
# - Name unreadable is RED (an unreadable must-have value is red).
# - Course (``pathway``) is RED, reason 'rule_not_met', when the letter's course breaks a rule (private,
#   overseas, funded); the caller says so (``course_breaks_rule``), this module reads no rule. Under a red
#   Type Course stays grey (owner Q1: the course of a letter that is not an offer is not compared).
# - Reporting date costs 0: a blank one is GREY, reason 'not_shown' ("we ask for it"), never amber.
V11_RULE_NOT_MET = 'rule_not_met'

#: The values a letter's read copies off the page (``pathway_engine.student_offer_check``). When none of them
#: was read, besides an unreadable Name and IC No, the read found nothing on the letter.
_V11_READ_VALUES = ('candidate_name', 'candidate_nric', 'programme', 'institution', 'stream', 'bidang',
                    'issuer', 'offer_date', 'intake', 'reporting_date', 'address')


def v11_wholly_unreadable(doc, c) -> bool:
    """Key document v1.1 line 90 (review r1 finding 2): a letter that cannot be read AT ALL counts as MISSING
    (every chip red, Can't verify). True when the stored read says so (student verdict 'unreadable'), or when
    Name AND IC No are both 'unreadable' and nothing else was read off the letter.

    Built on the SAME word today's gate reads for ``offer_letter_unreadable`` (``services/blockers.py``,
    ``document_unreadable_blockers``: ``student_offer_check(offer)['name'] == 'unreadable'``, which is this
    check's ``name``), narrowed: every letter this returns True for, today's gate also holds. A letter where
    only the Name cannot be read is NOT wholly unreadable: it keeps ruling Q2 (Name red, IC No amber / grey)."""
    vf = _get(doc, 'vision_fields')
    if _word(_get(vf, 'student_verdict')) == 'unreadable':
        return True
    if not isinstance(c, dict):
        return False
    if _word(_get(c, 'name')) != 'unreadable' or _word(_get(c, 'ic')) != 'unreadable':
        return False
    return not any(_trim(_get(c, k)) for k in _V11_READ_VALUES)


#: Lead ruling 4 (#90 P2b2, 10 Dec): an offer whose issuer we could not check (stored genuineness status
#: NOT CHECKED, a fixed copy of ``genuineness.bands.NOT_CHECKED``: this module imports no engine; corpus
#: gaps C1) shows an AMBER Type, reason 'issuer_not_checked'. Key document principle 1: amber is "the
#: system is not sure of its read". The serializer serves no authenticity for it, so Type was hidden.
V11_NOT_CHECKED_STATUS = 'unchecked'
V11_ISSUER_NOT_CHECKED = 'issuer_not_checked'
#: Lead rulings 2 and 3 (#90 P2b2, 10 Dec): the student must still confirm the course (an undeclared
#: pathway, ambiguous or resolvable): Course AMBER, reason 'to_confirm'. Key document Pathway table,
#: Course row: amber is an unsure read that still meets our rules; it turns green once she confirms.
V11_COURSE_TO_CONFIRM = 'to_confirm'


#: Key document v1.2 line 370: a switched Course she confirmed with "Use the course on my letter" (green).
V11_COURSE_CONFIRMED = 'confirmed'


def _switch_confirmed(c) -> bool:
    """Key document v1.2 line 370 (owner 9 Dec, newer than owner Q2 of 1 Dec): when the student taps "Use
    the course on my letter", Course turns green. The serializer sets ``switched_from.confirmed`` only when
    that tap came at or after the live offer arrived; an older confirm keeps the amber 'switched'. A
    mismatch keeps its own reason (never 'switched'), and a red Type greys Course first (owner Q1)."""
    return _get(_get(c, 'switched_from'), 'confirmed') is True


def _issuer_not_checked(doc) -> bool:
    auth = _get(_get(doc, 'vision_fields'), 'authenticity')
    return _word(_get(auth, 'status')) == V11_NOT_CHECKED_STATUS


def v11_offer_rows(doc, c, course_breaks_rule=False, course_to_confirm=False):
    """The offer letter's rows under key document v1.1 (see above). ``course_to_confirm``: the caller
    says the student must still confirm the course (this module reads no verdict); a grey Course turns
    amber (never under a red Type: that Course is not compared)."""
    rows = offer_rows(doc, c)
    type_red = any(r[0] == 'type' and r[1] == 'not' for r in rows)
    out = []
    if not any(r[0] == 'type' for r in rows) and not is_empty(c) and _issuer_not_checked(doc):
        out.append(_offer_row('type', 'partial', V11_ISSUER_NOT_CHECKED))
    for key, status, reason, capped, kind, value in rows:
        if key == 'name' and reason == 'unreadable' and not capped:
            status = 'not'
        elif key == 'pathway' and course_breaks_rule and status != 'unknown':
            status, reason = 'not', V11_RULE_NOT_MET
        elif key == 'pathway' and reason == 'switched' and _switch_confirmed(c):
            # Key document v1.2 line 370: her tap makes Course green (the letter's own reason when it has one).
            status, reason = _pathway(c)
            if status != 'verified':
                status, reason = 'verified', V11_COURSE_CONFIRMED
        # Key document v1.2 line 370: Course is green ONLY when it matches what the student declared; an
        # undeclared / still-to-confirm course (the verdict's ask) is amber even when the read matched.
        elif key == 'pathway' and course_to_confirm and status in ('unknown', 'verified') and not type_red:
            status, reason = 'partial', V11_COURSE_TO_CONFIRM
        elif key == 'reportingDate' and reason == 'not_shown':
            status = 'unknown'
        out.append((key, status, reason, capped, kind, value))
    return out


def v11_offer_student_action(key, state, reason, capped):
    """``offer_student_action`` plus v1.1: a Course that breaks a rule asks for nothing the student can
    fix by a re-upload (we_check: the note names the rule); a red unreadable Name asks for a clearer copy."""
    if key == 'pathway' and reason == V11_RULE_NOT_MET:
        return 'we_check'
    if key == 'type' and reason == V11_ISSUER_NOT_CHECKED:
        return 'we_check'                                   # our check of the issuer, not hers to fix
    if key == 'pathway' and reason == V11_COURSE_TO_CONFIRM:
        return 'fix_entry'                                  # she confirms the course on her profile
    if key == 'name' and state == 'red' and reason == 'unreadable':
        return 'reupload'
    return offer_student_action(key, state, reason, capped)


# The student's copied values (plain, the value only): (chip key, pathway_check field(s)).
STUDENT_VALUES = (('programme', ('programme',)), ('institution', ('institution',)), ('issuer', ('issuer',)),
                  ('date', ('offer_date', 'intake')), ('address', ('address',)))


def student_values(c):
    """[(key, value)] of the values copied off the letter the student sees (trimmed, blank skipped). The
    date is the offer date, else the intake."""
    out = []
    for key, fields in STUDENT_VALUES:
        value = next((_trim(_get(c, f)) for f in fields if _trim(_get(c, f))), '')
        if value:
            out.append((key, value))
    return out


def offer_student_action(key, state, reason, capped):
    """What the student does about an amber / red offer chip ('none' on green / grey / plain)."""
    if state not in ('amber', 'red'):
        return 'none'
    if key == 'type':
        return 'reupload' if state == 'red' else 'add_doc'   # red: not a public offer; amber: add proof
    if capped:
        return 'reupload'
    if key == 'name':
        if state == 'red':
            return 'fix_entry'
        return 'reupload' if reason == 'unreadable' else 'we_check'
    if key == 'ic_no':                                      # amber: unreadable, or no IC on the profile (s7a)
        return 'fix_entry' if state == 'red' else 'we_check'
    return 'we_check'                                       # Pathway mismatch / switched, Reporting date
