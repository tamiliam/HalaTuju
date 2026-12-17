"""Request #90 P2f1: the income chips of the key document v1.2, SHADOW ONLY.

DISPLAY ONLY, like the other chip modules: nothing here decides a verdict, a band, an award or eligibility,
no engine may import it (``tests/test_doc_chips_import_fence.py``), and it reads the SERIALIZER OUTPUT only,
so it runs no DB query.

Key document: halatuju_api/docs/card-points-system.html v1.2. Nothing live calls these functions (the
band-shift report reads them through ``card_chips``; P2f2 wires them into the card points). A row is
``(key, status, reason, capped)`` with the OFFICER chip key, like the other v11 rows.

The rows: the salary slip / EPF statement (``v11_income_proof_rows``), the STR page (``v11_str_rows``), the
income support document (``v11_support_doc_rows``) and the household Within-limit row (``v11_within_limit``).
They were written at the end of ``doc_chips`` and moved here unchanged, so that file keeps its live size.
The clock is ``doc_chips._slip_today``, called through that module so one test patch fixes "today" for the
live Date chip and for this one.
"""
import re

from . import doc_chips as _base
from .doc_chips import (SLIP_FUTURE_MONTHS, _check_obj, _coalesce, _genuineness_chip, _get, _income_point,
                        _trim, _upload_month, _word, fact_status)

#: v1.2 Date (payslip / EPF statement, key document lines 74-130 and 412-581): green up to 3 months old,
#: amber 4 to 12, red after 12 (red costs 3: Probable, never a block on its own).
V11_DATE_GREEN_MONTHS = 3
V11_DATE_AMBER_MONTHS = 12
V11_TOO_OLD_REASON = 'stale'        # a Date more than 12 months old (red)
_V12_NOT_SERVED = 'not_compared'    # the fact the rule needs is not in the served check (grey)
_V12_NOT_PRINTED = 'not_printed'    # the document prints no IC number (grey; Name then takes weight 2)
_V12_UNREADABLE = 'unreadable'
_V12_WAITING = 'pending'            # principle 10 (lines 95, 675): still being read, no colour (grey)
_V12_UNAPPROVED = 'unapproved'      # line 460: a letter with no stamp or signature (today's "unapproved" block)
_V12_YEAR_ONLY = re.compile(r'(?<!\d)((?:19|20)\d{2})(?!\d)')


def _v12_year_only_status(value, today):
    """(status, reason) of a Date that prints only a year (no month the parser can read), or None when the
    text names no year. Review r1 S7: the latest month that year can mean is its December, so a year two or
    more before today's year is over 12 months old for certain: RED 'stale'. A year after today's year:
    AMBER 'future'. Otherwise AMBER 'unknown' (it may still be under 12 months old: a person looks)."""
    years = [int(y) for y in _V12_YEAR_ONLY.findall(value)] if isinstance(value, str) else []
    if not years:
        return None
    year = max(years)
    if today.year - year >= 2:
        return 'not', V11_TOO_OLD_REASON
    return ('partial', 'future') if year > today.year else ('partial', 'unknown')


def _v12_date_status(value, uploaded=None):
    """(status, reason) of a v1.2 Date chip from a served date text. Green 0-3 months, amber 4-12 ('older'),
    red 13 or more ('stale', the catalogued word for an old date). No date or one that cannot be parsed:
    AMBER 'unknown' (the key document lists the Date nowhere among the must-have values that turn red,
    line 660, so a person looks), except a year-only date (``_v12_year_only_status``, review r1 S7). A date
    more than ``SLIP_FUTURE_MONTHS`` after the upload month: amber 'future' (TD-806, kept). Review r1 S8: a
    FUTURE date is never green: one after this month (a negative age) is amber 'future' too, with or
    without an upload date. "Today" is ``doc_chips._slip_today`` so a test can fix it."""
    from .income_engine.utilities import _parse_billing_month
    today = _base._slip_today()
    ym = _parse_billing_month(value) if isinstance(value, str) else None
    if not ym:
        return _v12_year_only_status(value, today) or ('partial', 'unknown')
    up = _upload_month(uploaded)
    if up and (ym[0] - up[0]) * 12 + (ym[1] - up[1]) > SLIP_FUTURE_MONTHS:
        return 'partial', 'future'
    age = (today.year - ym[0]) * 12 + (today.month - ym[1])
    if age < 0:
        return 'partial', 'future'
    if age <= V11_DATE_GREEN_MONTHS:
        return 'verified', 'current'
    return ('partial', 'older') if age <= V11_DATE_AMBER_MONTHS else ('not', V11_TOO_OLD_REASON)


def _v12_type_row(gf):
    return [] if gf is None else [('type', gf['status'], gf['reason'], False)]


def v11_income_proof_rows(doc):
    """SHADOW (request #90 P2f1): the salary slip / EPF statement under key document v1.2 (lines 412-581,
    656-706). Type (the genuineness chip, when not genuine), Name, IC No, Date. A pension statement is
    served in the salary-slip slot as ``salary_slip`` (``family_earners._earner_kind`` 'pension'), so it
    takes these rows unchanged.

    - Name and IC No show but score 0 here: the tie is scored ONCE, on the earner's IC (line 523). The
      colours are today's (display word first), with ONE change (review r1 S6, as the earner's IC
      ``_v12_proof_word``): a raw 'mismatch' is red even where today's display word softens it (line 669:
      "A mismatch still shows red on both documents").
      Review r2 S-D: the raw 'mismatch' wins only when the display word is NOT 'match' (a clean-name
      rescue against the proof stays green) and the slip is not waiting.
    - IC No (review r2 S-F): a number read is compared as today (raw mismatch red under the S-D rule).
      No number: GREY 'not_printed' only when the slip WAS read and prints none (the earner's IC then
      gives Name weight 2); a failed read (verdict unreadable / wrong_doc, or a read error that is not our
      service failing) is AMBER with the catalogued word, as today (weight 0, not a must-have value, so
      principle 1, not line 660).
    - Waiting (review r2 S-D / S-F, principle 10, lines 95 and 675; ``_v12_waiting``): a read our side
      failed on, a deferred read, or one not run yet: Name, IC No and Date all GREY 'pending'.
    - Date (payslip: the pay period; EPF: the statement date, now aged too): ``_v12_date_status``.
    - A wrong type does NOT cap Name and IC No (review r1 S5). The key document is silent on it, so this
      follows the live ``_income_proof`` (request #88: the Type chip alone carries the problem; Name, IC No
      and Date keep their own colour). The red Type already costs 6 (Can't verify).
    The copied amount / contribution are values, not chips, and are left out. [] when no check is served."""
    dt = _get(doc, 'doc_type')
    gf = _genuineness_chip(doc)
    c = _check_obj(doc, 'income_proof_check')
    if c is None:
        return _v12_type_row(gf)
    rows = _v12_type_row(gf)
    if _v12_waiting(doc):
        return rows + [(k, 'unknown', _V12_WAITING, False) for k in ('name', 'ic_no', 'date')]
    rows.append(('name',) + _v12_raw_mismatch_first(c, 'display_name_status', 'name_status') + (False,))
    if _trim(_get(c, 'nric')):
        rows.append(('ic_no',) + _v12_raw_mismatch_first(c, 'display_nric_status', 'nric_status') + (False,))
    else:
        rows.append(('ic_no',) + _v12_slip_no_number(doc) + (False,))
    # TD-1457: a declaration form's signing date (point ``signedDate``) is read but NOT used here: the
    # document-age rule for every type waits for the owner, so the Date chip reads the pay period only.
    date = _income_point(c, 'period') if dt == 'salary_slip' else _income_point(c, 'statementDate')
    rows.append(('date', *_v12_date_status(date, _get(doc, 'uploaded_at')), False))
    return rows


def _v12_raw_mismatch_first(c, display, raw):
    """(status, reason) of a slip's Name / IC No (review r1 S6, r2 S-D): a raw 'mismatch' is red unless the
    display word is 'match' (the clean-name rescue against the proof, ``link_display``); otherwise today's
    colour from the display word first."""
    if _word(_get(c, raw)) == 'mismatch' and _word(_get(c, display)) != 'match':
        return 'not', 'mismatch'
    w = _coalesce(_get(c, display), _get(c, raw))
    return fact_status(w), _word(w) or ''


def _v12_slip_no_number(doc):
    """(status, reason) of a slip's IC No when no number was read (review r2 S-F; waiting is handled
    before): a failed read is AMBER with its word; a read that prints no number is GREY 'not_printed'."""
    verdict = _get(_get(doc, 'vision_fields'), 'student_verdict') or ''
    if verdict in ('unreadable', 'wrong_doc'):
        return 'partial', verdict
    if _trim(_get(doc, 'vision_error')):
        return 'partial', _V12_UNREADABLE
    return 'unknown', _V12_NOT_PRINTED


def _v12_waiting(doc):
    """Principle 10 (lines 95, 675): True when the served read has not JUDGED the document yet, so its rows
    are Waiting (grey 'pending'), never red: a stored read error that is OUR service failing
    (``read_errors.is_ai_service_error``); a served read our AI deferred or that never ran
    (``read_errors.read_deferred``: verdict '' or 'review_manually' with no fields); or a served
    ``vision_run_at`` that is empty with no error, unless the row holds read fields (``read_errors``: "a row
    carrying read fields is judged"; a read from before the stamp existed is never read again, so it would
    wait for ever). A payload that serves none of these is not waiting
    (it says nothing about the read). A read error that is the document's is a FAILED read, not waiting."""
    from .read_errors import is_ai_service_error, read_deferred
    err = _trim(_get(doc, 'vision_error'))
    if err:
        return is_ai_service_error(err)
    vf = _get(doc, 'vision_fields')
    if isinstance(vf, dict):
        if read_deferred(vf):
            return True
        if vf.get('fields'):
            return False
    return isinstance(doc, dict) and 'vision_run_at' in doc and not doc['vision_run_at']


# v1.2 STR (lines 412-581): an old Year is RED; a Year not printed or not readable is AMBER; a Status that
# cannot be read is RED (line 660). Review r3: 'future' (a later year's page) is RED like an old year (line 563:
# "an STR that is ... not this year's, changes our decision (red)"; line 424 lists no amber for it).
#: Review r2 M-A (lead note): the ONE colour of an STR Status that did NOT read (no status read: the
#: engine's 'unreadable', or a blank raw status on a 'stale' / 'future' / other page). Line 660 says RED;
#: a ruling may make it amber ('partial') here, in this one place (pinned by
#: ``StrStatusReviewR2Tests.test_status_that_did_not_read_colour``).
_V12_STR_STATUS_UNREAD = 'not'
#: The engine's own approval words (``str_route._str_currency``) whose Status needs no raw status read.
_V12_STR_STATUS_WORDS = {'current': 'verified', 'unconfirmed': 'verified', 'rejected': 'not',
                         'wrong_type': 'not', 'not_approved': 'not'}
_V12_STR_YEAR = {'current': 'verified', 'stale': 'not', 'unconfirmed': 'partial', 'unreadable': 'partial',
                 'future': 'not'}
_V12_STR_DEFERRED = 'unknown'     # ``str_route._read_str_check`` when the read is deferred (Waiting)


def _v12_str_status(c, cur):
    """(status, reason) of the v1.2 STR Status (review r2 M-A; every current word handled):

    - 'unknown' (the read is deferred): GREY 'pending' (Waiting, principle 10).
    - 'unreadable' (no status read): ``_V12_STR_STATUS_UNREAD`` 'unreadable'.
    - current / unconfirmed: GREEN; rejected / wrong_type / not_approved: RED (the engine word).
    - stale / future / any other word: the engine judged only the YEAR, so the Status is scored from the
      served RAW status (``status``), normalised and judged with ``str_route``'s own words (a rejection
      word first, as ``_str_currency``): blank -> ``_V12_STR_STATUS_UNREAD`` 'unreadable'; an approval ->
      GREEN 'read' (the year is told by the Year chip only); anything else (a rejection, "dalam proses",
      "permohonan diterima", other text) -> RED 'not_approved' (line 548). Never grey."""
    if cur == _V12_STR_DEFERRED:
        return 'unknown', _V12_WAITING
    if cur == 'unreadable':
        return _V12_STR_STATUS_UNREAD, _V12_UNREADABLE
    if cur in _V12_STR_STATUS_WORDS:
        return _V12_STR_STATUS_WORDS[cur], cur
    from .income_engine.str_route import _STR_APPROVED_RE, _STR_REJECTED_WORDS
    raw = _get(c, 'status')
    text = ' '.join((raw if isinstance(raw, str) else '').lower().split())
    if not text:
        return _V12_STR_STATUS_UNREAD, _V12_UNREADABLE
    if any(w in text for w in _STR_REJECTED_WORDS) or not _STR_APPROVED_RE.search(text):
        return 'not', 'not_approved'
    return 'verified', 'read'


def v11_str_rows(doc):
    """SHADOW (request #90 P2f1): the STR under key document v1.2 (lines 412-581, 656-706). Keys as the
    officer drawer: type, recipient (Name), ic_no, status, current (Year).

    - Status: ``_v12_str_status`` (review r2 M-A): approved green, not approved red (line 548), not read
      ``_V12_STR_STATUS_UNREAD`` (red, line 660), deferred grey 'pending'. A 'stale' / 'future' page is
      judged from its raw status, never grey.
    - Year: current green; stale (an earlier year) and future (a later year, review r3, line 563) RED;
      unconfirmed (approved, no date printed) and unreadable AMBER; deferred ('unknown') GREY 'pending';
      not an approval (rejected / wrong_type / not_approved) grey as today.
    - Name and IC No show (score 0: the tie is scored once, on the earner's IC, line 523), today's colours.
      No IC number printed: IC No GREY 'not_printed' (today the row is left out).
    - A wrong type does NOT cap Name, IC No or Status (review r2 S-E, "What changes from today": the points replace the STR
      genuineness cap). The red Type row costs its own points; every other row keeps its own colour. The
      live ``_str_rows`` cap is unchanged."""
    gf = _genuineness_chip(doc)
    c = _check_obj(doc, 'str_check')
    rows = _v12_type_row(gf)
    if c is None:
        return rows
    ns = _coalesce(_get(c, 'display_name_status'), _get(c, 'name_status'))
    nr = _coalesce(_get(c, 'display_nric_status'), _get(c, 'nric_status'))
    cur = _word(_get(c, 'current_status')) or ''
    rows += [('recipient', fact_status(ns), _word(ns) or '', False),
             ('ic_no', fact_status(nr), _word(nr) or '', False) if _trim(_get(c, 'nric'))
             else ('ic_no', 'unknown', _V12_NOT_PRINTED, False),
             ('status',) + _v12_str_status(c, cur) + (False,)]
    if cur == _V12_STR_DEFERRED:
        rows.append(('current', 'unknown', _V12_WAITING, False))
    else:
        rows.append(('current', _V12_STR_YEAR.get(cur, 'unknown'), cur, False))
    return rows


def v11_support_doc_rows(doc):
    """SHADOW (request #90 P2f1): the income support document under key document v1.2 (lines 412-581, 660).
    Type, Name, IC No replace today's single Evidence chip; the amount is a value, not a chip.

    - Still being read (review r1 S3, principle 10, lines 95 and 675): no ``vision_fields.student_verdict``
      yet and no ``vision_error``, or a served ``vision_run_at`` that is empty, or (review r2 S-C) a read our
      AI deferred (verdict 'review_manually', no fields) or our service failed on: Type, Name and IC No all
      GREY 'pending' (Waiting), never red.
    - Read but not usable (``read_status`` not 'read': a verdict other than 'ok', or a read error): Type,
      Name and IC No all RED 'unreadable' (line 660 lists the support document among the must-have values
      that turn red).
    - Type (review r1 S1, line 460): a red genuineness chip first; then a LETTER the served approval read
      (``vision_fields.fields``: ``issuer_header``, ``approver_name`` / ``approver_title``,
      ``has_signature`` / ``has_stamp`` / ``has_stamp_or_signature``) finds without its stamp or signature
      is RED 'unapproved' (2 x 3 = 6, Can't verify: the line-550 example); then an amber genuineness chip;
      then a letter that carries them, or a bank statement whose header names a known bank (no stamp
      needed, lines 458-460, owner ruling 4A), GREEN 'ok'. GREY 'not_compared' only when no approval read
      is served at all (a read from before the approval fields: not judged yet).
    - Name: no name read is RED 'unreadable'; a name read is GREY 'not_compared' (no name status against the
      earner is served). Scores 0 either way (the tie is scored once, on the earner's IC, line 523).
    - IC No: the read number from the served ``vision_fields['fields']['nric']`` (review r1 M3: the nested
      read, as ``income_engine.doc_checks``); none: GREY 'not_printed'; one read: GREY 'not_compared' (no IC
      No status is served). Scores 0."""
    c = _check_obj(doc, 'support_doc_check')
    if c is None:
        return []
    gf = _genuineness_chip(doc)
    vf = _get(doc, 'vision_fields')
    f = _get(vf, 'fields')
    f = f if isinstance(f, dict) else {}
    if _v12_still_reading(doc, vf):
        return [(k, 'unknown', _V12_WAITING, False) for k in ('type', 'name', 'ic_no')]
    if _get(c, 'read_status') != 'read':
        return [(k, 'not', _V12_UNREADABLE, False) for k in ('type', 'name', 'ic_no')]
    rows = [_v12_support_type_row(c, f, gf)]
    rows.append(('name', 'unknown', _V12_NOT_SERVED, False) if _trim(_get(c, 'name'))
                else ('name', 'not', _V12_UNREADABLE, False))
    nric = _trim(_get(f, 'nric'))
    rows.append(('ic_no', 'unknown', _V12_NOT_SERVED if nric else _V12_NOT_PRINTED, False))
    return rows


def _v12_still_reading(doc, vf):
    """True when the document is still being read: ``_v12_waiting`` (review r2 S-C: this now covers a read
    our AI deferred, verdict 'review_manually', and a read our service failed on), or no verdict yet and no
    read error (``student_verdict`` is written when the read lands, ``vision_error`` when it fails)."""
    if _v12_waiting(doc):
        return True
    return not _trim(_get(vf, 'student_verdict')) and not _trim(_get(doc, 'vision_error'))


_V12_APPROVAL_KEYS = ('issuer_header', 'approver_name', 'approver_title', 'has_stamp_or_signature',
                      'has_signature', 'has_stamp')
_V12_STAMP_MARKS = ('stamp', 'chop', 'cop', 'both')                       # as income_declaration.STAMP_MARKS
_V12_SIGNATURE_MARKS = ('signature', 'yes', 'ya', 'true', 'both')         # as income_declaration.SIGNATURE_MARKS


def _v12_letter_approved(c, f):
    """True / False / None (not judged): the support letter's stamp-and-signature from the SERVED approval
    read only, PURE (no DB). A bank statement whose header names a known bank needs none (owner ruling 4A,
    ``income_declaration._bank_statement``). Otherwise the live ``income_declaration.approval_missing``
    reading for a document that needs a signature (#53): a known signer's hand signature (``has_signature``
    'yes', or the older one-word mark) with a name or title, and a header (the letterhead, or a stamp with
    a named signer). It does not apply the live "read before #53 on a case past award" or retry-window
    exceptions: they need the case and the clock (P2f2 gap)."""
    from .income_declaration import _bank_statement
    kind = _coalesce(_get(c, 'kind'), _get(f, 'kind'))
    if any(_bank_statement(kind, '', issuer) for issuer in (_get(c, 'issuer'), _get(f, 'issuer'),
                                                            _get(f, 'issuer_header'))):
        return True
    if not any(k in f for k in _V12_APPROVAL_KEYS):
        return None

    def filled(key):
        return bool(_trim(_get(f, key)))

    mark = str(_get(f, 'has_stamp_or_signature') or '').strip().lower()
    stamped = (str(_get(f, 'has_stamp') or '').strip().lower() == 'yes' if 'has_stamp' in f
               else mark in _V12_STAMP_MARKS)
    signed = (str(_get(f, 'has_signature') or '').strip().lower() == 'yes' if 'has_signature' in f
              else mark in _V12_SIGNATURE_MARKS)
    named = filled('approver_name') or filled('approver_title')
    return (filled('issuer_header') or (stamped and named)) and signed and named


def _v12_support_type_row(c, f, gf):
    """The support document's Type row (see ``v11_support_doc_rows``): a red genuineness chip, then a
    letter without its stamp or signature (red), then an amber genuineness chip, then green / grey."""
    approved = _v12_letter_approved(c, f)
    if gf is not None and gf['status'] == 'not':
        return ('type', 'not', gf['reason'], False)
    if approved is False:
        return ('type', 'not', _V12_UNAPPROVED, False)
    if gf is not None:
        return ('type', gf['status'], gf['reason'], False)
    if approved:
        return ('type', 'verified', 'ok', False)
    return ('type', 'unknown', _V12_NOT_SERVED, False)


#: v1.2 Within limit (officer only): the reason words of the ONE household chip.
V11_WITHIN_LIMIT_REASONS = ('ok', 'uncertain', 'unreadable', 'over_limit', _V12_NOT_SERVED)
_V12_ITEM_STATES = ('read', 'unsure', 'unreadable')
# A money figure as the income checks serve it (text, e.g. 'RM1,000' / '800.50'): an optional RM, whole
# ringgit with or without thousands commas, optional sen. Anything else is not a figure we can add up.
_V12_MONEY = re.compile(r'\s*(?:RM)?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?\s*', re.IGNORECASE)


def _amount(v):
    """A served amount as a finite, non-negative float, or None (review r1 S2: a bool, NaN, infinity, a
    negative figure or junk text is not an amount). Text is read only in the served money format
    (``_V12_MONEY``: 'RM800', 'RM1,000.50'), since the support document serves its amount as text."""
    import math
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, str):
        m = _V12_MONEY.fullmatch(v)
        if not m:
            return None
        v = m[1].replace(',', '') + ('.' + m[2] if m[2] else '')
    try:
        out = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return out if math.isfinite(out) and out >= 0 else None


def v11_within_limit(items, limit):
    """SHADOW (request #90 P2f1), PURE: the household Within limit chip, officer only, key document v1.2
    (line 477). ``items`` = one dict per amount the household sum needs: ``amount`` (the figure read: a
    number, or text in the served money format), ``state`` ('read' / 'unsure' / 'unreadable') and, for an
    unsure read, ``worst`` (the highest reading). ``limit`` = the income limit.

    On the limit (review r1 S2): the key document names two outcomes only, "the sum keeps the household
    UNDER the limit" (green) and "OVER the limit: Rule not met". A sum exactly ON the limit is not over it,
    so it is not Rule not met; it takes green, as the live engine (``criteria`` / ``shortlisting``: ``<=``).

    Returns ``{'row': ('withinLimit', status, reason, False), 'over_limit': bool}``. Never a false green:
    - no limit, or one that is not a finite non-negative figure: grey 'not_compared'.
    - no amount at all (empty ``items``): grey 'not_compared' (nothing to add up yet), never green.
    - over the limit on the amounts read: red 'over_limit', ``over_limit`` True. Over the limit is "Rule not
      met"; this helper only raises the flag and decides no band.
    - an amount the sum needs cannot be read: red 'unreadable'. That includes an item whose ``state`` is
      missing or unknown, and an amount that is NaN, infinite, negative or text outside the money format.
    - a read is unsure but even the worst reading stays under: amber 'uncertain'.
    - a read is unsure and the worst reading goes over (the key document does not say): red 'uncertain'
      (we cannot show it is under).
    - every amount read and the sum on or under: green 'ok'."""
    def row(status, reason, over=False):
        return {'row': ('withinLimit', status, reason, False), 'over_limit': over}
    limit = _amount(limit)
    items = [i for i in (items or ()) if isinstance(i, dict)]
    if limit is None or not items:
        return row('unknown', _V12_NOT_SERVED)
    read = [_amount(i.get('amount')) for i in items if i.get('state') in ('read', 'unsure')]
    if sum(a for a in read if a is not None) > limit:
        return row('not', 'over_limit', True)
    if any(i.get('state') not in _V12_ITEM_STATES or i.get('state') == 'unreadable'
           or _amount(i.get('amount')) is None for i in items):
        return row('not', _V12_UNREADABLE)
    if any(i.get('state') == 'unsure' for i in items):
        worst = sum(max(_amount(i.get('amount')), _coalesce(_amount(i.get('worst')), 0.0)) for i in items)
        return row('partial', 'uncertain') if worst <= limit else row('not', 'uncertain')
    return row('verified', 'ok')


def genuine_type_rows(payload, rows) -> list:
    """The green Type chip (key document: Type is considered and shown on every income document). The row
    functions leave it out when the document is genuine, because it costs 0. Added only when the served
    genuineness verdict says so; no verdict at all adds nothing. Moved here from ``card_chips_income`` (its
    600-line limit, TD-1174), unchanged."""
    from .genuineness.bands import stored_status
    status = stored_status(payload)
    if status not in ('genuine', 'likely_genuine') or any(r[0] == 'type' for r in rows):
        return []
    return [('type', 'verified', status, False)]
