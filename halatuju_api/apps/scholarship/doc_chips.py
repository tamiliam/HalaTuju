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
    """The bill's Name chip, read from what ``utility_check`` serves (no new query): red when the
    holder is ``unrelated`` to the family, grey when the bill has no name, else green.
    Known gap (docs/document-chip-standard.md, "Known gaps"): green also covers the rare case where
    there was no reference name at all to compare against (a student profile with no name)."""
    if _word(_get(c, 'name_note')) == 'unrelated':
        return 'not', 'unrelated'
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


def pill_for(chips):
    """The pill: ignore year chips and grey chips; none left -> 'unread'; any red FACT chip ->
    'problem'; all green -> 'verified'; else 'check'."""
    counted = [c for c in chips if c['kind'] != 'year' and c['state'] != 'grey']
    if not counted:
        return 'unread'
    if any(c['state'] == 'red' and c['kind'] == 'fact' for c in counted):
        return 'problem'
    return 'verified' if all(c['state'] == 'green' for c in counted) else 'check'


# ── request #90 P2f1: the key document v1.2 income chips, SHADOW ONLY ───────────────────────
# Key document: halatuju_api/docs/card-points-system.html v1.2. Nothing live calls these (the band-shift
# report reads them through ``card_chips``; P2f2 wires them into the card points). A row is
# ``(key, status, reason, capped)`` with the OFFICER chip key, like the other v11 rows.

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
    without an upload date. "Today" is ``_slip_today`` so a test can fix it."""
    from .income_engine.utilities import _parse_billing_month
    today = _slip_today()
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
    ``vision_run_at`` that is empty with no error. A payload that serves none of these is not waiting
    (it says nothing about the read). A read error that is the document's is a FAILED read, not waiting."""
    from .read_errors import is_ai_service_error, read_deferred
    err = _trim(_get(doc, 'vision_error'))
    if err:
        return is_ai_service_error(err)
    vf = _get(doc, 'vision_fields')
    if isinstance(vf, dict) and read_deferred(vf):
        return True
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
    - A wrong type does NOT cap Name, IC No or Status (review r2 S-E, line 661: the points replace the STR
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


