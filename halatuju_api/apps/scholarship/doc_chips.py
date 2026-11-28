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
"""
import datetime

STATES = {'verified': 'green', 'partial': 'amber', 'not': 'red', 'unknown': 'grey'}
STUDENT_ACTIONS = ('none', 'reupload', 'fix_entry', 'add_doc', 'we_check')
PILLS = ('verified', 'check', 'problem', 'unread')

_VERIFIED = frozenset({'match', 'found', 'ok', 'current'})
# 'close' (Sprint 3): a near-match name. Never served today (declaration_name.SHOW_CLOSE is off); drawn
# amber when it arrives, never dropped as unknown.
_PARTIAL = frozenset({'partial', 'uncertain', 'pending', 'stale', 'unconfirmed', 'check',
                      'check_near', 'check_name', 'check_one', 'check_both', 'close'})
_NOT = frozenset({'mismatch', 'unreadable', 'not_found', 'rejected'})
_PATRONYMIC_MEMBER = frozenset({'father', 'brother', 'sister'})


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

def _ic_chips(doc, gf, cap):
    nm, icn = _get(doc, 'vision_name_verdict'), _get(doc, 'vision_nric_verdict')
    chips = [_fc('name', cap, gf, fact_status(nm), nm), _fc('ic_no', cap, gf, fact_status(icn), icn)]
    return chips + ([gf] if gf else [])


def _parent_ic(doc, gf, cap):
    c = _check_obj(doc, 'income_ic_check')
    if c is None:
        return []
    readable = _truthy(_get(c, 'readable'))
    read = 'verified' if readable else 'not'
    why = 'readable' if readable else 'not_readable'
    chips = [_fc('name', cap, gf, read, why), _fc('ic_no', cap, gf, read, why)]
    if gf:
        chips.append(gf)
    elif _truthy(_coalesce(_get(c, 'display_wrong_card'), _get(c, 'wrong_card'))):
        chips.append(_chip('wrong_card', 'partial', 'wrong_card'))
    elif _word(_get(c, 'member')) in _PATRONYMIC_MEMBER:
        ns = _get(c, 'name_status')
        chips.append(_chip('relationship', fact_status(ns), ns))
    return chips


def _higher_results(c, gf):
    """``higherResultsFacts``: no genuineness cap here (today's code); the Genuine chip is appended."""
    if c is None:
        return []
    kind = _get(c, 'kind_status')
    chips = [
        _chip('name', fact_status(_get(c, 'name')), _get(c, 'name')),
        _chip('type', 'verified' if kind == 'match' else ('not' if _truthy(kind) else 'unknown'), kind),
        _chip('cgpa', fact_status(_get(c, 'cgpa_status')), _get(c, 'cgpa_status')),
    ]
    grades = _get(c, 'grades_status')
    if _truthy(grades):
        chips.append(_chip('results', fact_status(grades), grades))
    if gf:
        chips.append(gf)
    return chips


def _results_slip(doc, gf, cap):
    c = _check_obj(doc, 'academic_check')
    if c is None:
        return []
    if _truthy(_get(c, 'higher_kind')):          # S4 (#43): a higher result on the SPM slot
        nm = _get(c, 'name')
        chips = [_fc('name', cap, gf, fact_status(nm), nm), _chip('type', 'not', 'higher_kind')]
    else:
        chips = [_fc(k, cap, gf, fact_status(_get(c, k)), _get(c, k))
                 for k in ('name', 'subjects', 'results')]
    return chips + ([gf] if gf else [])


def _offer_letter(doc):
    """``offerFacts``: the owner's offer chip table. No Genuine chip; 'Official' carries it."""
    c = _check_obj(doc, 'pathway_check')
    if c is None:
        return []
    auth = _get(_get(doc, 'authenticity'), 'status')
    fake = isinstance(auth, str) and auth.startswith('not_')

    def identity(s):
        return 'partial' if s == 'unreadable' else fact_status(s)

    name, ic = _get(c, 'name'), _get(c, 'ic')
    chips = [_chip('name', identity(name), name), _chip('ic_no', identity(ic), ic)]
    pathway = _get(c, 'pathway')
    if _truthy(pathway):
        green = not fake and (pathway == 'match' or _truthy(_get(c, 'pathway_set_by_offer')))
        chips.append(_chip('pathway', 'verified' if green else 'partial', pathway))
    if _truthy(auth):
        chips.append(_chip('official', 'verified' if auth == 'genuine' else ('not' if fake else 'partial'), auth))
    if not (name == 'pending' and ic == 'pending'):
        dated = bool(_trim(_get(c, 'reporting_date')))
        chips.append(_chip('reportingDate', 'verified' if dated else 'partial', 'read' if dated else 'not_printed'))
    if _truthy(_get(c, 'switched_from')):
        chips.append(_chip('switched', 'partial', 'switched_from'))
    return chips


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


def _slip_date_status(period):
    """Sprint 3 (owner 2026-11-28, "follow the engine; the chip invents no limit"): the salary slip's
    Date chip from its served pay period. Green within the engine's own limit
    (``income_engine.freshness._INCOME_DOC_CURRENT_MONTHS``, read here, never copied), amber older
    (NEVER red: the engine has no second line), amber when no date is shown or it cannot be read. The
    age is worked out the way ``freshness._salary_period_age_months`` does (same parser, same sum), so
    a future-dated slip is current, as it is to ``stale_income_proof``. Display only: no engine reads it."""
    from .income_engine.freshness import _INCOME_DOC_CURRENT_MONTHS
    from .income_engine.utilities import _parse_billing_month
    ym = _parse_billing_month(period) if isinstance(period, str) else None
    if not ym:
        return 'partial', 'unknown'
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
    wrong type caps Name and IC No red and drops the plain values (read off the wrong document); the
    Date keeps its own colour, because the owner rule is that a Date is never red. The EPF date is not
    aged: the engine never checks it (Known gaps)."""
    dt = _get(doc, 'doc_type')
    tc = None if gf is None else dict(gf, key='type')
    c = _check_obj(doc, 'income_proof_check')
    if c is None:
        return [tc] if tc else []
    ns = _coalesce(_get(c, 'display_name_status'), _get(c, 'name_status'))
    chips = ([tc] if tc else []) + [_fc('name', cap, gf, fact_status(ns), ns)]
    ic = _income_ic_status(doc, c, cap)
    if ic is not None:
        chips.append(_fc('ic_no', cap, gf, *ic))
    if dt == 'salary_slip':
        chips.append(_chip('date', *_slip_date_status(_income_point(c, 'period'))))   # never red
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


def _birth_certificate(doc, gf, cap):
    c = _check_obj(doc, 'bc_check')
    if c is None:
        return []
    if _truthy(_get(c, 'unreadable')):
        return [_chip('unreadable', 'partial', 'unreadable')] + ([gf] if gf else [])
    ms = _coalesce(_get(c, 'display_mother_status'), _get(c, 'mother_status'))
    chips = [
        _fc('child', cap, gf, fact_status(_get(c, 'child_status')), _get(c, 'child_status')),
        _fc('mother', cap, gf, fact_status(ms), ms),
        _fc('father', cap, gf, fact_status(_get(c, 'father_status')), _get(c, 'father_status')),
    ]
    return chips + ([gf] if gf else [])


def _guardianship(doc):
    c = _check_obj(doc, 'guardianship_check')
    if c is None:
        return []
    if _truthy(_get(c, 'unreadable')):
        return [_chip('unreadable', 'partial', 'unreadable')]
    return [_chip(k, fact_status(_get(c, f'{k}_status')), _get(c, f'{k}_status')) for k in ('guardian', 'ward')]


def _semester(doc):
    """Owner 2026-07-05: Name + IC No green on match OR partial, red on anything else (incl.
    not_found); CGPA green when read, grey otherwise."""
    c = _check_obj(doc, 'semester_check')
    if c is None:
        return []

    def id_match(s):
        return 'verified' if s in ('match', 'partial') else 'not'

    cgpa = bool(_trim(_get(c, 'cgpa')))
    return [
        _chip('name', id_match(_get(c, 'name_status')), _get(c, 'name_status')),
        _chip('ic_no', id_match(_get(c, 'nric_status')), _get(c, 'nric_status')),
        _chip('cgpa', 'verified' if cgpa else 'unknown', 'read' if cgpa else 'not_read'),
    ]


def _school_leaving(doc):
    c = _check_obj(doc, 'school_leaving_check')
    if c is None:
        return []
    k = _get(c, 'kelakuan_status')
    behaviour = {'good': 'verified', 'concern': 'partial', 'bad': 'not'}.get(_word(k), 'unknown')
    return [_chip(key, fact_status(_get(c, f)), _get(c, f))
            for key, f in (('school', 'school_status'), ('name', 'name_status'), ('ic_no', 'nric_status'))
            ] + [_chip('behaviour', behaviour, k)]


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


def fact_chips(doc):
    """``documentFacts``: the fact chips one document provides ([] = its check has not run)."""
    dt = _get(doc, 'doc_type')
    gf = _genuineness_chip(doc)
    cap = gf is not None and gf['status'] == 'not'
    if dt == 'ic':
        return _ic_chips(doc, gf, cap)
    if dt == 'parent_ic':
        return _parent_ic(doc, gf, cap)
    if dt == 'results_slip':
        return _results_slip(doc, gf, cap)
    if dt == 'higher_results':
        return _higher_results(_check_obj(doc, 'higher_check'), gf)
    if dt == 'offer_letter':
        return _offer_letter(doc)
    if dt == 'str':
        return _str(doc, gf, cap)
    if dt in ('salary_slip', 'epf'):
        return _income_proof(doc, gf, cap)
    if dt == 'birth_certificate':
        return _birth_certificate(doc, gf, cap)
    if dt == 'guardianship_letter':
        return _guardianship(doc)
    if dt == 'semester_result':
        return _semester(doc)
    if dt == 'school_leaving_cert':
        return _school_leaving(doc)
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
