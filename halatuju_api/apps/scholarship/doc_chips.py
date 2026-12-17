"""The document chip standard, Sprint 0: ONE server-side home for each document's chips.

DISPLAY ONLY. Nothing here decides a verdict, a band, an award or eligibility, and no engine may
import this module (guarded by ``tests/test_doc_chips_import_fence.py``). It reads the document
SERIALIZER OUTPUT (the dict ``ApplicantDocumentSerializer`` builds), so it runs no DB query.

Sprint 0 reproduces TODAY's officer-drawer colours exactly. Each rule below is a line-for-line
port of the web functions that colour the chips today, and the shared parity fixture
(``tests/fixtures/doc_chip_parity.json``) is checked against both sides:

- ``halatuju-web/src/lib/cockpitDocFacts.ts``   ``documentFacts`` / ``documentPill``
- ``halatuju-web/src/lib/offerFacts.ts``        the offer letter
- ``halatuju-web/src/lib/higherResultsFacts.ts`` the higher results, and a higher result on the SPM slot
- ``halatuju-web/src/app/admin/scholarship/[id]/view/DocumentsDrawer.tsx``
  ``factClass`` (fact colour), ``yearChip`` / ``yearClass`` (the year chip)

Where a web rule looks odd it is copied as it is (the standard doc lists the odd ones), never
"fixed" here: Sprint 0 must change nothing a person sees.

A chip is a dict:
  key             the fact's i18n key suffix (``admin.scholarship.docsDrawer.fact.<key>``), or for a
                  year chip ``examYear`` / ``stpmExamYear`` / ``intakeYear``
  status          today's word: verified / partial / not / unknown
  state           green / amber / red / grey (today's web colour)
  student_action  'none' for every chip in Sprint 0 (allowed: none|reupload|fix_entry|add_doc|we_check)
  reason          the engine word the chip was coloured from
  kind            fact | year | plain (a value copied from the document, drawn as the value only)
  value           year and plain chips only: the year read / the value copied

Sprint 2 (utility bills, owner 2026-11-28) moved the water and electricity bills to the standard:
Type, Name, Address, Date, and the amount as a plain value. See ``_utility``.

Sprint 3 (income proof, owner 2026-11-28) moved the salary slip, EPF statement and income support
document: Type, Name, IC No, the slip's Date, and the copied figures as plain values. See ``_income_proof``.

Sprint 5 (academic) moved the results slip and the higher results (Phase A), and the semester result and
the school-leaving certificate (Phase B), to ``doc_chips_academic`` (one rule for both audiences); the
year chip stays here.

Chip S7 moved the offer letter to ``doc_chips_offer`` (one rule for both audiences); ``intakeYear`` stays here.

Chip Doc 7 moved the own IC and the earner's IC to ``doc_chips_identity`` (one rule for both audiences).
"""
import datetime
import re

STATES = {'verified': 'green', 'partial': 'amber', 'not': 'red', 'unknown': 'grey'}
STUDENT_ACTIONS = ('none', 'reupload', 'fix_entry', 'add_doc', 'we_check')
PILLS = ('verified', 'check', 'problem', 'unread')

_VERIFIED = frozenset({'match', 'found', 'ok', 'current'})
# 'close' (Sprint 3): a near-match name. Never served today (declaration_name.SHOW_CLOSE is off); drawn
# amber when it arrives, never dropped as unknown.
_PARTIAL = frozenset({'partial', 'uncertain', 'pending', 'stale', 'unconfirmed', 'check',
                      'check_near', 'check_name', 'check_one', 'check_both', 'close'})
_NOT = frozenset({'mismatch', 'unreadable', 'not_found', 'rejected'})


# ── small helpers (JS semantics: `!c`, `a ?? b`, `(s || '').trim()`) ────────────────────────
# Where today's web would THROW on a junk value (``.trim()`` / ``.startsWith()`` on a non-string,
# ``.some()`` on a non-list, a check object that is a truthy non-object), this port gives a quiet
# answer instead: these helpers, ``_check_obj`` and the ``isinstance`` tests inside the rules
# below. So ``chips_for`` is meant never to raise on a junk value (the serializer still falls back if
# it does). Those cases cannot sit in the shared fixture (the jest half would throw), so they are
# pinned in ``test_doc_chips.py`` alone. The year chip is the one place this port is STRICTER than
# the web on junk: see ``year_chip``.

def _get(obj, key):
    return obj.get(key) if isinstance(obj, dict) else None


def _truthy(v):
    """JS truthiness: null, false, 0 and '' are falsy, but an EMPTY list or dict is truthy."""
    return True if isinstance(v, (list, dict)) else bool(v)


def _check_obj(doc, key):
    """A check object, or None. The web tests ``!c``, so an empty ``{}`` is still a check (its
    fields all read as missing); anything that is not a dict counts as no check."""
    c = _get(doc, key)
    return c if isinstance(c, dict) else None


def _coalesce(a, b):
    """JS ``a ?? b``: b only when a is null/undefined (an empty string still wins)."""
    return a if a is not None else b


def _trim(v):
    """JS ``(v || '').trim()``: only a string is trimmed; any other value reads as blank."""
    return v.strip() if isinstance(v, str) else ''


def _word(v):
    """A status word for a table lookup: a non-string never matches (JS ``===`` / ``switch``)."""
    return v if isinstance(v, str) else None


def _chip(key, status, reason, kind='fact', value=None):
    chip = {'key': key, 'status': status, 'state': STATES[status], 'student_action': 'none',
            'reason': '' if reason is None else str(reason), 'kind': kind}
    if kind in ('year', 'plain'):
        chip['value'] = value
    return chip


# ── the tone tables (cockpitDocFacts.ts) ────────────────────────────────────────────────────

def fact_status(s):
    """``factStatus``: the assorted check words onto one tone; anything unlisted is grey."""
    s = _word(s)
    if s in _VERIFIED:
        return 'verified'
    if s in _PARTIAL:
        return 'partial'
    if s in _NOT:
        return 'not'
    return 'unknown'


# Chip Sprint 4 (owner 2026-11-29): the STR's Status and Year chips, both from the engine's ONE ladder
# word (``str_route._str_currency``, read off the served ``current_status``, never worked out again).
# Status = was an approval read? Year = is it this year's? 'stale' / 'future' are another year's page
# and the engine says they do NOT imply an approval, so their Status is grey (not a claim either way).
_STR_STATUS = {'current': 'verified', 'unconfirmed': 'verified', 'rejected': 'not', 'wrong_type': 'not',
               'not_approved': 'not', 'unreadable': 'partial'}
_STR_YEAR = {'current': 'verified', 'unconfirmed': 'partial', 'stale': 'partial', 'future': 'partial',
             'unreadable': 'partial'}   # never red; not an approval (wrong_type / rejected ...) = grey


def _str_status_status(s):
    return _STR_STATUS.get(_word(s), 'unknown')


def _str_currency_status(s):
    return _STR_YEAR.get(_word(s), 'unknown')


def _str_rows(c, gf, cap):
    """The STR's chip rows, ONE rule for both audiences: [(role, status, reason)], role in name / ic /
    status / year. The IC No row only when a number was read. A wrong type (``not_str``) caps Name, IC
    No and Status red; the Year keeps its own colour."""
    ns = _coalesce(_get(c, 'display_name_status'), _get(c, 'name_status'))
    nr = _coalesce(_get(c, 'display_nric_status'), _get(c, 'nric_status'))
    cur = _get(c, 'current_status')
    rows = [('name', fact_status(ns), ns)]
    if _trim(_get(c, 'nric')):
        rows.append(('ic', fact_status(nr), nr))
    rows += [('status', _str_status_status(cur), cur), ('year', _str_currency_status(cur), cur)]
    return [(r, 'not', gf['reason']) if cap and r != 'year' else (r, st, why) for r, st, why in rows]


def _address_status(s):
    if s == 'found':
        return 'verified'
    if s == 'mismatch':
        return 'not'
    if s in ('unconfirmed', 'unreadable', 'not_found'):
        return 'partial'
    return 'unknown'


def _genuineness_chip(doc):
    """``genuinenessFact``: a not-genuine verdict as its own chip; None when genuine / no signal."""
    s = _get(_get(doc, 'authenticity'), 'status')
    if not _truthy(s) or s in ('genuine', 'likely_genuine'):
        return None
    if s == 'final_owed':
        return _chip('finalOwed', 'unknown', s)
    if isinstance(s, str) and s.startswith('not_'):   # a non-string word: the web throws; amber here
        return _chip('wrongType', 'not', s)
    return _chip('genuine', 'partial', s)


def _capped(cap, status, reason, gf):
    """A wrong-type genuineness chip (red) caps a content chip red; its reason is then the cap."""
    return ('not', gf['reason']) if cap else (status, reason)


def _fc(key, cap, gf, status, reason):
    st, why = _capped(cap, status, reason, gf)
    return _chip(key, st, why)


# ── per document type (documentFacts) ───────────────────────────────────────────────────────

def _ic_chips(doc):
    """Chip Doc 7: the own IC (Type, Name, IC No) and an earner's IC (Type, Name, IC No, Relationship); the
    rule lives in ``doc_chips_identity`` (one rule for both audiences). An earner's IC with no check: []."""
    from . import doc_chips_identity as I
    if _get(doc, 'doc_type') == 'ic':
        rows = I.ic_rows(doc)
    else:
        c = _check_obj(doc, 'income_ic_check')
        rows = [] if c is None else I.parent_ic_rows(doc, c, officer=True)
    return [_chip(k, st, why) for k, st, why, _ in rows]


def _offer_letter(doc):
    """Chip S7: Type (the genuineness chip, shown first), Name, IC No, Pathway, Reporting date; the rule
    lives in ``doc_chips_offer`` (one rule for both audiences). The year chip ``intakeYear`` stays here."""
    from . import doc_chips_offer
    rows = doc_chips_offer.rows_for(doc)
    return [] if rows is None else [_chip(k, st, why, kind=kind, value=value)
                                    for k, st, why, _, kind, value in rows]


_STR_OFFICER_KEY = {'name': 'recipient', 'ic': 'ic_no', 'status': 'status', 'year': 'current'}


def _str(doc, gf, cap):
    """Sprint 4: Type (the genuineness chip), Name, IC No, Status, Year (keys recipient / ic_no / status
    / current; the chip text is the field name only)."""
    tc = None if gf is None else dict(gf, key='type')
    c = _check_obj(doc, 'str_check')
    if c is None:
        return [tc] if tc else []
    return ([tc] if tc else []) + [_chip(_STR_OFFICER_KEY[r], st, why) for r, st, why in _str_rows(c, gf, cap)]


def _slip_today():
    """Today, for the slip Date chip. A function so a test can fix it (``mock.patch``)."""
    return datetime.date.today()


#: TD-806: a pay period more than this many months after the month the document was uploaded reads
#: amber, reason 'future' (a mistyped year can make an old slip look current). Display only.
SLIP_FUTURE_MONTHS = 1


def _upload_month(uploaded):
    """(year, month) of the served ``uploaded_at`` (ISO text, or a date), or None when missing or junk."""
    if isinstance(uploaded, datetime.date):
        return uploaded.year, uploaded.month
    m = re.match(r'(\d{4})-(\d{2})', uploaded) if isinstance(uploaded, str) else None
    return (int(m[1]), int(m[2])) if m and 1 <= int(m[2]) <= 12 else None


def _slip_date_status(period, uploaded=None):
    """Sprint 3 (owner 2026-11-28, "follow the engine; the chip invents no limit"): the salary slip's
    Date chip from its served pay period. Green within the engine's own limit
    (``income_engine.freshness._INCOME_DOC_CURRENT_MONTHS``, read here, never copied), amber older
    (NEVER red: the engine has no second line), amber when no date is shown or it cannot be read. The
    age is worked out the way ``freshness._salary_period_age_months`` does (same parser, same sum).
    TD-806: a period more than ``SLIP_FUTURE_MONTHS`` after the upload month (``uploaded``, the served
    ``uploaded_at``) is amber, reason 'future'; with no upload stamp it is judged by age alone, as
    before. The engine (``stale_income_proof``) still counts it current. Display only: no engine reads it."""
    from .income_engine.freshness import _INCOME_DOC_CURRENT_MONTHS
    from .income_engine.utilities import _parse_billing_month
    ym = _parse_billing_month(period) if isinstance(period, str) else None
    if not ym:
        return 'partial', 'unknown'
    up = _upload_month(uploaded)
    if up and (ym[0] - up[0]) * 12 + (ym[1] - up[1]) > SLIP_FUTURE_MONTHS:
        return 'partial', 'future'
    today = _slip_today()
    age = (today.year - ym[0]) * 12 + (today.month - ym[1])
    return ('verified', 'current') if age <= _INCOME_DOC_CURRENT_MONTHS else ('partial', 'older')


def _income_point(c, *keys):
    """The first served point value (trimmed) under any of *keys*, or ''."""
    points = _get(c, 'points')
    for k in keys:
        for p in points if isinstance(points, list) else []:
            v = _trim(_get(p, 'value'))
            if _get(p, 'key') == k and v:
                return v
    return ''


# The plain copied value each income type shows after its chips (Sprint 3): (chip key, point keys).
INCOME_VALUE = {'salary_slip': ('amount', ('amount', 'gross_income', 'net_income')),
                'epf': ('contribution', ('avgContribution',))}


def _income_ic_status(doc, c, cap):
    """The IC No chip's (status, reason), or None for no chip. A number read is compared (mismatch red,
    near amber, nothing to compare grey); a slip that read nothing (unreadable / wrong_doc) is AMBER
    (couldn't read); an `incomplete` slip with no number has no IC chip (today's rule, TD-220)."""
    nr = _coalesce(_get(c, 'display_nric_status'), _get(c, 'nric_status'))
    verdict = _get(_get(doc, 'vision_fields'), 'student_verdict') or ''
    if _trim(_get(c, 'nric')):
        return fact_status(nr), nr
    if not cap and verdict in ('unreadable', 'wrong_doc'):
        return 'partial', verdict
    return None


def _income_proof(doc, gf, cap):
    """Sprint 3 (owner 2026-11-28): Type (the genuineness chip), Name, IC No, then the salary slip's
    Date; then the amount (slip) / contribution (EPF) and the EPF statement date as plain values. A
    wrong type drops the plain values (read off the wrong document); Name, IC No and Date keep their
    own colour (request #88: the Type chip alone carries the problem; the Date is never red). The EPF
    date is not aged: the engine never checks it (Known gaps). Display only."""
    dt = _get(doc, 'doc_type')
    tc = None if gf is None else dict(gf, key='type')
    c = _check_obj(doc, 'income_proof_check')
    if c is None:
        return [tc] if tc else []
    ns = _coalesce(_get(c, 'display_name_status'), _get(c, 'name_status'))
    chips = ([tc] if tc else []) + [_chip('name', fact_status(ns), ns)]
    ic = _income_ic_status(doc, c, cap)
    if ic is not None:
        chips.append(_chip('ic_no', *ic))
    if dt == 'salary_slip':
        chips.append(_chip('date', *_slip_date_status(_income_point(c, 'period'),
                                                      _get(doc, 'uploaded_at'))))   # never red
    if cap:
        return chips
    key, points = INCOME_VALUE[dt]
    # `figure_refused` is served on the OFFICER payload only (sgd_conversion.py): an amber chip there.
    if _truthy(_get(doc, 'figure_refused')):
        chips.append(_chip(key, 'partial', 'figure_refused'))
    elif _income_point(c, *points):
        chips.append(_chip(key, 'unknown', 'read', kind='plain', value=_income_point(c, *points)))
    stated = _income_point(c, 'statementDate') if dt == 'epf' else ''
    if stated:
        chips.append(_chip('statementDate', 'unknown', 'read', kind='plain', value=stated))
    return chips


def _relationship(doc):
    """Chip S6: the birth certificate (Type, Child, Mother, Father) and the guardianship letter (Guardian,
    Ward); the rule lives in ``doc_chips_relationship`` (one rule for both audiences)."""
    from . import doc_chips_relationship
    rows = doc_chips_relationship.rows_for(doc)
    return [] if rows is None else [_chip(k, st, why) for k, st, why, _ in rows]


def _support_doc(doc):
    c = _check_obj(doc, 'support_doc_check')
    if c is None:
        return []
    rs = _get(c, 'read_status')
    # Sprint 3: a document that could not be read is AMBER (a person must look), not red; the amount is
    # a plain copied value, never green.
    chips = [_chip('evidence', 'verified' if rs == 'read' else 'partial', rs)]
    amount = _trim(_get(c, 'amount'))
    if amount:
        chips.append(_chip('amount', 'unknown', 'read', kind='plain', value=amount))
    return chips


# Sprint 2: ONE Date chip. current green, ageing amber, stale red; anything else (unknown: no date
# on the bill) is AMBER, because "date not shown" means a person must look.
_BILL_DATE = {'current': 'verified', 'ageing': 'partial', 'stale': 'not'}


def _bill_name_status(c):
    """The bill's Name chip, read from what ``utility_check`` serves (no new query): grey and neutral
    when the holder is ``unrelated`` to the family ("In another person's name"), grey when the bill
    has no name, else green. Owner ruling (request #1219, TD-1458, 17 Dec 2026): a bill in another
    person's name is fine, so it is never red and never makes the document a Problem (the pill
    skips grey chips). A wrong document type still caps it red (``_fc``).
    Known gap (docs/document-chip-standard.md, "Known gaps"): green also covers the rare case where
    there was no reference name at all to compare against (a student profile with no name)."""
    if _word(_get(c, 'name_note')) == 'unrelated':
        return 'unknown', 'unrelated'
    if _trim(_get(c, 'name')):
        return 'verified', 'family'
    return 'unknown', 'no_name'


def _bill_date_status(c):
    cur = _word(_get(c, 'current_status'))
    word = cur if cur in _BILL_DATE else 'unknown'
    return _BILL_DATE.get(word, 'partial'), word


def _utility(doc, gf, cap):
    """Sprint 2 (owner 2026-11-28): Type (the genuineness chip), Name, Address, Date, then the amount
    as a plain value. Reasonable and Outstanding are no longer chips (the opened document shows them as
    values). A wrong type caps Name, Address and Date red and drops the amount (read off the wrong
    document)."""
    tc = None if gf is None else dict(gf, key='type')
    c = _check_obj(doc, 'utility_check')
    if c is None:
        return [tc] if tc else []
    addr = _get(c, 'address_status')
    chips = ([tc] if tc else []) + [
        _fc('name', cap, gf, *_bill_name_status(c)),
        _fc('address', cap, gf, _address_status(addr), addr),
        _fc('date', cap, gf, *_bill_date_status(c)),
    ]
    amount = _trim(_get(c, 'monthly_bill'))
    if amount and not cap:
        chips.append(_chip('amount', 'unknown', 'read', kind='plain', value=amount))
    return chips


# Sprint 5: the results slip, higher results (Phase A), semester result and school-leaving cert (Phase B).
_ACADEMIC_TYPES = ('results_slip', 'higher_results', 'semester_result', 'school_leaving_cert')


def fact_chips(doc):
    """``documentFacts``: the fact chips one document provides ([] = its check has not run)."""
    dt = _get(doc, 'doc_type')
    gf = _genuineness_chip(doc)
    cap = gf is not None and gf['status'] == 'not'
    if dt in ('ic', 'parent_ic'):                    # chip Doc 7: the identity rules
        return _ic_chips(doc)
    if dt in _ACADEMIC_TYPES:                        # Sprint 5: the academic rules live in their own module
        from . import doc_chips_academic
        return doc_chips_academic.officer_chips(doc)
    if dt == 'offer_letter':
        return _offer_letter(doc)
    if dt == 'str':
        return _str(doc, gf, cap)
    if dt in ('salary_slip', 'epf'):
        return _income_proof(doc, gf, cap)
    if dt in ('birth_certificate', 'guardianship_letter'):   # chip S6: the relationship rules
        return _relationship(doc)
    if dt == 'income_support_doc':
        return _support_doc(doc)
    if dt in ('water_bill', 'electricity_bill'):
        return _utility(doc, gf, cap)
    return [gf] if gf else []


# ── the year chip (DocumentsDrawer.tsx yearChip / yearClass) ────────────────────────────────

_YEAR_SOURCES = (
    ('results_slip', 'academic_check', 'exam_year', 'examYear'),
    ('higher_results', 'higher_check', 'exam_year', 'stpmExamYear'),
    ('offer_letter', 'pathway_check', 'intake_year', 'intakeYear'),
)
_YEAR_STATUS = {'current': 'verified', 'off': 'partial'}


def year_chip(doc):
    """The year beside the facts: green current, amber off, grey anything else. Never in the pill."""
    dt = _get(doc, 'doc_type')
    for doc_type, check, field, key in _YEAR_SOURCES:
        if dt != doc_type:
            continue
        c = _get(doc, check)
        year = _get(c, field)
        # N5: a year is a str or an int, nothing else (a bool is an int in Python: refused). The web
        # would draw a junk value as text ("true", "[object Object]"); the serializer only ever
        # serves a str or an int here, so the shared fixture (and today's screen) is the same.
        if isinstance(year, bool) or not isinstance(year, (str, int)) or not _truthy(year):
            return None
        word = _get(c, f'{field}_status')
        word = word if _truthy(word) else ''
        return _chip(key, _YEAR_STATUS.get(_word(word), 'unknown'), word, kind='year', value=str(year))
    return None


# ── the public face ─────────────────────────────────────────────────────────────────────────

def chips_for(payload):
    """Every chip of one serialized document: its fact chips, then its year chip (if any)."""
    chips = fact_chips(payload)
    yc = year_chip(payload)
    return chips + [yc] if yc else chips


#: The results documents whose panel chips take the Academic card's colours (``in_card_colours``).
CARD_COLOURED_DOC_TYPES = ('results_slip', 'higher_results')


def in_card_colours(chips, card_rows):
    """Request #90: the officer's results-document chips in the colours the Academic card scored.
    ``card_rows`` are the rows the card's own adapter serves for the SAME document (``{'key', 'status'}``,
    'ic' = our 'ic_no'): the ONE source, no colour rule is repeated here. Only the colour moves. The reason
    stays our word (the web has a line for it), and no chip is added: the card's IC No row has none here.
    With no rows (not read yet, or the adapter failed) the chips are returned as they are."""
    status = {'ic_no' if r['key'] == 'ic' else r['key']: r['status'] for r in card_rows or ()}
    return [dict(c, status=status[c['key']], state=STATES[status[c['key']]])
            if c['kind'] == 'fact' and c['key'] in status else c for c in chips]


def pill_for(chips):
    """The pill: ignore year chips and grey chips; none left -> 'unread'; any red FACT chip ->
    'problem'; all green -> 'verified'; else 'check'."""
    counted = [c for c in chips if c['kind'] != 'year' and c['state'] != 'grey']
    if not counted:
        return 'unread'
    if any(c['state'] == 'red' and c['kind'] == 'fact' for c in counted):
        return 'problem'
    return 'verified' if all(c['state'] == 'green' for c in counted) else 'check'
