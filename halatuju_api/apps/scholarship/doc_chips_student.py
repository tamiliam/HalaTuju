"""The document chip standard, Sprint 1: the STUDENT's chips, one server-side home.

DISPLAY ONLY, like ``doc_chips`` (the officer's chips): nothing here decides a verdict, a band, an
award or eligibility, no engine may import it (``tests/test_doc_chips_import_fence.py``), and it reads
the student SERIALIZER OUTPUT only, so it runs no DB query.

Sprint 1 reproduces TODAY's student states and badge words (a plain value, a grey chip with no words, is
not drawn by the student screen any more): each rule is a line-for-line port of the badges
the student checklists draw under an upload card, checked against the web by the shared parity
fixture (``tests/fixtures/doc_chip_parity.json`` ``student_cases``):

- ``halatuju-web/src/components/ScholarshipDocuments/checklists.tsx``  ICChecklist, IncomeIcChecklist,
  IncomeProofChecklist, UtilityChecklist, StrChecklist, BcChecklist, GuardianshipChecklist,
  AcademicChecklist (chip S5: draws the served academic chips), GenuinenessNote
- ``.../checklistsPathway.tsx``  OfferLetterChecklist (chip S7: now ``doc_chips_offer``, one rule), SupportingDocChip
- ``.../cards.tsx``  which checklist a document gets (the dispatch in ``chips_for``)

The student rules are NOT the officer rules (``doc_chips``); where they differ that is today's code,
copied as it is and listed in ``docs/document-chip-standard.md``. Not ported (drawn by lazy components
outside the two files): a higher result on the SPM slot and the higher results' own checklist; for
those only the genuineness note was served. Sprint 5 (academic) serves both, and the results slip, the
semester result and the school-leaving certificate (once read), from ``doc_chips_academic`` (the
officer's rules, one home).

A chip is the officer dict plus ``label``:
  key             the row it sits on (the last part of today's row-label i18n key), or ``assist`` /
                  ``match`` (the supporting-document chip) or ``genuineness`` (the amber note)
  status          verified / partial / not / unknown (the officer words, from the colour)
  state           green / amber / red / grey (today's student colour)
  student_action  'none' for every chip in Sprint 1, except the bills (Sprint 2), the salary slip /
                  EPF (Sprint 3), the STR (Sprint 4) and the results slip / higher results /
                  semester result / school-leaving certificate (Sprint 5, ``doc_chips_academic``), the
                  relationship documents (S6), the offer letter (S7, ``doc_chips_offer``) and the own / earner's IC
                  (Doc 7, ``doc_chips_identity``):
                  every amber or red chip there carries what the student does next (reupload /
                  fix_entry / add_doc / we_check)
  reason          the engine word the badge was drawn from
  kind            fact (a status badge) | plain (a grey "from the document" tag) | note (the amber
                  genuineness note)
  label           today's badge word, as its full i18n key (the student badge word is not
                  derivable from the colour, so it travels with the chip)
"""
from .doc_chips import (STATES, _address_status, _bill_date_status, _bill_name_status, _check_obj,
                        _coalesce, _genuineness_chip, _get, _trim, _truthy, _word, fact_status,
                        _income_ic_status, _income_point, _slip_date_status, _str_rows)

# SupportingDocChip palette tones -> status.
_SUPPORT_TONE = {'good': 'verified', 'warn': 'partial', 'info': 'unknown', 'name-missing': 'partial',
                 'address-missing': 'partial', 'unreadable': 'unknown'}
_D = 'scholarship.docs.'
_NOT_FINAL = frozenset({'matric_result_slip', 'poly_result_slip', 'poly_portal_page',
                        'matric_transcript_not_final', 'poly_transcript_not_final'})
_NOT_RESULTS = frozenset({'matric_offer_letter'})
_ACADEMIC = {'results_slip': 'academic_check', 'higher_results': 'higher_check',
             'semester_result': 'semester_check', 'school_leaving_cert': 'school_leaving_check'}
_SLIP_TYPES = ('results_slip', 'higher_results')   # today's slip checklists (a junk check: no chips)
# Sprint 5 (owner question still open): on a read results slip / higher results the Type chip carries the
# genuineness, so the amber note stays only for its special cases (sample copy, ask for the final, not a
# results paper). False brings back today's note on every non-genuine academic document.
ACADEMIC_NOTE_SPECIAL_ONLY = True


def _js(v):
    """JS ``String(v)`` inside a template literal, for the few i18n keys built from a value."""
    if v is None:
        return 'null'
    if isinstance(v, bool):
        return 'true' if v else 'false'
    return str(v)


def _tpl(obj, key):
    """``${obj.key}``: a missing key reads 'undefined', a null 'null'."""
    if not isinstance(obj, dict) or key not in obj:
        return 'undefined'
    return _js(obj[key])


def _chip(key, status, reason, label, kind='fact'):
    return {'key': key, 'status': status, 'state': STATES[status], 'student_action': 'none',
            'reason': '' if reason is None else str(reason), 'kind': kind, 'label': label}


def _plain(key, label, reason='', value=None):
    chip = _chip(key, 'unknown', reason, label, kind='plain')
    if value is not None:
        chip['value'] = value             # the trimmed value copied from the document (the screen draws it)
    return chip


def _note(label, reason):
    return _chip('genuineness', 'partial', reason, label, kind='note')


# ── the shared badge words ──────────────────────────────────────────────────────────────────

def genuineness_note_key(doc_seen, doc_type='', status=''):
    """``genuinenessNoteKey``."""
    if doc_seen == 'sample_document':
        return _D + 'genuineness.sampleDoc'
    if doc_type == 'offer_letter':
        fake = isinstance(status, str) and status.startswith('not_')
        return _D + ('genuineness.offerNotOffer' if fake else 'genuineness.offerSuspect')
    if _truthy(doc_seen) and _word(doc_seen) in _NOT_FINAL:
        return _D + 'genuineness.askFinal'
    if _truthy(doc_seen) and _word(doc_seen) in _NOT_RESULTS:
        return _D + 'genuineness.notResults'
    return _D + 'genuineness.note'


def _genuineness_note(doc):
    """``GenuinenessNote``: the amber note under every listed document that is not genuine."""
    auth = _get(doc, 'authenticity')
    s = _get(auth, 'status')
    if not _truthy(s) or s == 'genuine':
        return []
    return [_note(genuineness_note_key(_get(auth, 'doc_seen'), _get(doc, 'doc_type'), s), s)]


# ── per checklist ───────────────────────────────────────────────────────────────────────────

_IC = _D + 'icCheck.'
_IC_STUDENT_KEY = {'type': 'type', 'name': 'name', 'ic_no': 'icNo'}
_IC_ORDER = ('type', 'icNo', 'name')   # the student's rows: Type first, then today's order (IC No, Name)


def _identity_chips(rows):
    """Chip Doc 7: the officer's rules (``doc_chips_identity``) on the student screen, each chip the field name
    only (``icCheck.<key>``) with what the student does next on an amber / red one, in the student's order."""
    from . import doc_chips_identity as I
    chips = []
    for key, status, reason, capped in rows:
        skey = _IC_STUDENT_KEY[key]
        chip = _chip(skey, status, reason, _IC + skey)
        chip['student_action'] = I.ic_student_action(key, chip['state'], chip['reason'], capped)
        chips.append(chip)
    return sorted(chips, key=lambda c: _IC_ORDER.index(c['key']))


def _ic_checklist(doc):
    """``ICChecklist`` (the identity card that has been read): Type, IC No, Name, then the address read (a
    plain value). Its only amber note is a sample copy; the Type chip says "not genuine" (hidden when genuine
    or likely genuine, so a likely-genuine card has no note either, review r1 choice 2)."""
    if not _truthy(_get(doc, 'vision_run_at')):
        return []
    from . import doc_chips_identity as I
    chips = _identity_chips(I.ic_rows(doc))
    if _truthy(_get(doc, 'vision_address')):
        chips.append(_plain('address', _IC + 'address'))
    return chips + _sample_note(doc)


def _sample_note(doc):
    """The sample-copy note (any status but genuine), the one note a read IC keeps."""
    auth = _get(doc, 'authenticity')
    s = _get(auth, 'status')
    if _truthy(s) and s != 'genuine' and _get(auth, 'doc_seen') == 'sample_document':
        return [_note(_D + 'genuineness.sampleDoc', s)]
    return []


def _income_ic_checklist(doc, c):
    """``IncomeIcChecklist``: the earner's card against the household's income proof (Type, IC No, Name),
    then the address read (a plain value)."""
    if not _truthy(_get(doc, 'vision_run_at')):
        return []
    from . import doc_chips_identity as I
    chips = _identity_chips(I.parent_ic_rows(doc, c))
    if _truthy(_get(c, 'address')):
        chips.append(_plain('address', _IC + 'address'))
    return chips


_INCOME_TYPES = ('salary_slip', 'epf')
_I = _D + 'incomeProofCheck.'
# Sprint 3 (owner 2026-11-28): what the student does about each amber / red income-proof chip.
_INCOME_ACTION = {
    ('name', 'red'): 'fix_entry',          # check the document and the IC are the same person's
    ('icNo', 'red'): 'fix_entry',
    ('icNo', 'amber'): 'reupload',         # the number could not be read
}


def _income_action(key, state, reason, capped):
    if state not in ('amber', 'red'):
        return 'none'
    if key == 'type' or capped:
        return 'reupload'                  # upload the right, whole document
    if key == 'date':                      # TD-806: a future period: we check it
        return {'unknown': 'reupload', 'future': 'we_check'}.get(reason, 'add_doc')   # else a recent slip
    return _INCOME_ACTION.get((key, state), 'we_check')


def _income_chip(key, status, reason, capped=False):
    chip = _chip(key, status, reason, _I + key)
    chip['student_action'] = _income_action(key, chip['state'], chip['reason'], capped)
    return chip


def _income_proof_checklist(doc, c):
    """Sprint 3: the officer's rules (``doc_chips._income_proof``) on the student screen. Type, Name, IC
    No, the slip's Date (each the field name only), then every other point the document read as a plain
    value. A wrong type caps Name and IC No red and drops the values; the Date is never red. The officer-only
    ``figure_refused`` is never on this payload, so the amount is always a plain value here."""
    gf = _genuineness_chip(doc)
    cap = gf is not None and gf['status'] == 'not'
    chips = [] if gf is None else [_income_chip('type', gf['status'], gf['reason'])]
    ns = _coalesce(_get(c, 'display_name_status'), _get(c, 'name_status'))
    rows = [('name', (fact_status(ns), ns))]
    ic = _income_ic_status(doc, c, cap)
    if ic is not None:
        rows.append(('icNo', ic))
    slip = _get(doc, 'doc_type') == 'salary_slip'
    if slip:
        rows.append(('date', _slip_date_status(_income_point(c, 'period'), _get(doc, 'uploaded_at'))))
    for key, (status, reason) in rows:
        if cap and key != 'date':
            status, reason = 'not', gf['reason']
        chips.append(_income_chip(key, status, reason, capped=cap))
    if cap:
        return chips
    points = _get(c, 'points')
    for p in points if isinstance(points, list) else []:     # the web: a non-list throws
        key = _tpl(p, 'key')
        if not (slip and key == 'period'):                   # the slip's period is its Date chip
            chips.append(_plain(key, _I + key, value=_trim(_get(p, 'value'))))
    return chips


_BILL_TYPES = ('water_bill', 'electricity_bill')
_U = _D + 'utilityCheck.'
# Sprint 2 (owner 2026-11-28): what the student does about each amber / red bill chip.
_BILL_ACTION = {
    ('name', 'red'): 'fix_entry',          # tell us who this person is in your family list
    ('address', 'red'): 'fix_entry',       # correct your address, or upload a bill for your home
    ('address', 'amber'): 'we_check',
    ('date', 'red'): 'add_doc',            # add your latest bill
}


def _bill_action(key, state, reason, capped):
    if state not in ('amber', 'red'):
        return 'none'
    if key == 'type' or capped:
        return 'reupload'                  # upload the full bill
    if key == 'date':
        return 'reupload' if reason == 'unknown' else 'add_doc'
    return _BILL_ACTION.get((key, state), 'we_check')


def _bill_chip(key, status, reason, capped=False):
    chip = _chip(key, status, reason, _U + key)
    chip['student_action'] = _bill_action(key, chip['state'], chip['reason'], capped)
    return chip


def _utility_bill(doc, c):
    """Sprint 2: the bill's chips, the officer's rules (``doc_chips._utility``) on the student screen:
    Type, Name, Address, Date, then the amount as a plain value. A wrong type caps the rest red."""
    gf = _genuineness_chip(doc)
    cap = gf is not None and gf['status'] == 'not'
    chips = [] if gf is None else [_bill_chip('type', gf['status'], gf['reason'])]
    addr = _get(c, 'address_status')
    for key, (status, reason) in (('name', _bill_name_status(c)),
                                  ('address', (_address_status(addr), addr)),
                                  ('date', _bill_date_status(c))):
        if cap:
            status, reason = 'not', gf['reason']
        chips.append(_bill_chip(key, status, reason, capped=cap))
    bill = _trim(_get(c, 'monthly_bill'))
    if bill and not cap:
        chips.append(_plain('monthlyBill', _D + 'incomeProofCheck.fromDoc', value=bill))
    return chips


_S = _D + 'strCheck.'
_STR_STUDENT_KEY = {'name': 'recipient', 'ic': 'icNo', 'status': 'status', 'year': 'year'}


def _str_action(key, state, reason, capped):
    """Sprint 4 (owner 2026-11-29): what the student does about an amber / red STR chip."""
    if state not in ('amber', 'red'):
        return 'none'
    if key == 'type' or (capped and key != 'year'):
        return 'reupload'                  # upload your MySTR status page
    if key == 'status':
        return 'add_doc' if state == 'red' else 'reupload'   # red: show the salary route instead
    if key == 'year':
        return 'reupload' if reason == 'unreadable' else 'add_doc'   # this year's (dated) approval page
    return 'fix_entry' if state == 'red' else 'we_check'


def _str_chip(key, status, reason, capped=False):
    chip = _chip(key, status, reason, _S + key)
    chip['student_action'] = _str_action(key, chip['state'], chip['reason'], capped)
    return chip


def _str_checklist(doc, c):
    """Sprint 4: the officer's rules (``doc_chips._str_rows``) on the student screen: Type, Name, IC No
    (only when a number was read), Status, Year, each the field name only."""
    gf = _genuineness_chip(doc)
    cap = gf is not None and gf['status'] == 'not'
    chips = [] if gf is None else [_str_chip('type', gf['status'], gf['reason'])]
    return chips + [_str_chip(_STR_STUDENT_KEY[r], st, why, capped=cap) for r, st, why in _str_rows(c, gf, cap)]


def _relationship_checklist(doc):
    """Chip S6: the officer's rules (``doc_chips_relationship``) on the student screen, each chip the field
    name only (``relCheck.<key>``) with what the student does next on an amber / red one. The Father chip
    shows on both screens (grey when the certificate names no father); nothing read = each name chip amber."""
    from . import doc_chips_relationship as R
    out = []
    for key, status, reason, capped in R.rows_for(doc) or []:
        chip = _chip(key, status, reason, _D + 'relCheck.' + key)
        chip['student_action'] = R.student_action(key, chip['state'], chip['reason'], capped)
        out.append(chip)
    return out


_O = _D + 'offerCheck.'
# Chip S7: the student key and label per officer row key (the Pathway chip reads "Course" to the student).
_OFFER_STUDENT = {'type': ('type', 'type'), 'name': ('name', 'name'), 'ic_no': ('icNo', 'icNo'),
                  'pathway': ('pathway', 'course'), 'reportingDate': ('reportingDate', 'reportingDate'),
                  'switched': ('switched', 'switched')}


def _offer_checklist(doc, c):
    """Chip S7: the officer's rules (``doc_chips_offer``) on the student screen: Type, Name, IC No, Course,
    Reporting date (each the field name only, ``offerCheck.<label>``), with what the student does next on
    an amber / red one; then the values copied off the letter (programme, institution, issuer, date,
    address) as plain values, with no "from your letter" tag."""
    from . import doc_chips_offer as O
    chips = []
    for key, status, reason, capped, kind, value in O.offer_rows(doc, c):
        skey, label = _OFFER_STUDENT[key]
        if kind == 'plain':
            chips.append(_plain(skey, _O + label, value=value))
            continue
        chip = _chip(skey, status, reason, _O + label)
        chip['student_action'] = O.offer_student_action(key, chip['state'], chip['reason'], capped)
        if value is not None:
            chip['value'] = value             # review r1 nit 4: the Reporting date read, on a status chip too
        chips.append(chip)
    return chips + [_plain(key, _O + key, value=v) for key, v in O.student_values(c)]


def _offer_note(doc, chips):
    """Chip S7: the offer notes (offerSuspect / offerNotOffer) give way to a Type chip that really shows;
    the sample-copy note stays, and with no Type chip shown (likely genuine) today's note is kept."""
    note = _genuineness_note(doc)
    offer_notes = (_D + 'genuineness.offerSuspect', _D + 'genuineness.offerNotOffer')
    if any(c['key'] == 'type' for c in chips) and note and note[0]['label'] in offer_notes:
        return []
    return note


def _supporting_checklist(doc):
    """``SupportingDocChip``: the one soft chip every other listed document earns."""
    av = _get(_get(doc, 'vision_fields'), 'student_verdict')
    if _truthy(av):
        tone = 'good' if av == 'ok' else ('info' if av in ('unreadable', 'review_manually') else 'warn')
        return [_chip('assist', _SUPPORT_TONE[tone], av, _D + 'assist.' + _js(av))]
    nm = _get(doc, 'vision_name_match')
    if not _truthy(nm):
        return []
    am = _get(doc, 'vision_address_match')
    if nm == 'unreadable' or am == 'unreadable':
        variant = 'unreadable'
    elif nm == 'not_found':
        variant = 'name-missing'
    elif am == 'not_found':
        variant = 'address-missing'
    else:
        variant = 'good'
    return [_chip('match', _SUPPORT_TONE[variant], nm, _D + 'match.' + variant)]


def _listed(doc):
    """The per-document branch of ``cards.tsx`` for a listed (not the read identity card) document."""
    dt = _get(doc, 'doc_type')
    if dt in _SLIP_TYPES and _truthy(_get(doc, _ACADEMIC[dt])):
        return []                                     # a check that is not an object (a dict is served first)
    pairs = (
        (('offer_letter',), 'pathway_check', lambda c: _offer_checklist(doc, c)),
        (('birth_certificate',), 'bc_check', lambda c: _relationship_checklist(doc)),
        (('guardianship_letter',), 'guardianship_check', lambda c: _relationship_checklist(doc)),
    )
    if dt in _BILL_TYPES and _truthy(_get(doc, 'utility_check')):
        c = _check_obj(doc, 'utility_check')
        return _utility_bill(doc, c) if c is not None else []
    if dt in _INCOME_TYPES and _truthy(_get(doc, 'income_proof_check')):
        c = _check_obj(doc, 'income_proof_check')
        return _income_proof_checklist(doc, c) if c is not None else []
    if dt == 'str' and _truthy(_get(doc, 'str_check')):
        c = _check_obj(doc, 'str_check')
        return _str_checklist(doc, c) if c is not None else []
    if dt == 'parent_ic' and _truthy(_get(doc, 'income_ic_check')):
        c = _check_obj(doc, 'income_ic_check')
        return _income_ic_checklist(doc, c) if c is not None else []
    for types, field, fn in pairs:
        if dt in types and _truthy(_get(doc, field)):
            c = _check_obj(doc, field)
            return fn(c) if c is not None else []
    return _supporting_checklist(doc)


# ── the public face ─────────────────────────────────────────────────────────────────────────

def _type_note(doc, chips):
    """The genuineness note beside a Type chip: the plain note gives way to a Type chip that really shows;
    a special note (a sample copy) stays, and with no Type chip shown (likely genuine) today's note is kept."""
    note = _genuineness_note(doc)
    if any(c['key'] == 'type' for c in chips) and note and note[0]['label'] == _D + 'genuineness.note':
        return []
    return note


def _academic_note(doc, chips):
    """Sprint 5: the genuineness note beside the academic Type chip, only for its special cases. With no
    Type chip shown (the semester result has one only on a wrong document; a likely-genuine slip or higher result has none;
    the school-leaving certificate only on a wrong type, and not at all with
    ``doc_chips_academic.SCHOOL_LEAVING_TYPE_CHIP`` off) today's note is kept, as before Sprint 5."""
    note = _genuineness_note(doc)
    shown = any(c['key'] == 'type' for c in chips)        # review r1: a Type chip that really appears
    if ACADEMIC_NOTE_SPECIAL_ONLY and shown and note and note[0]['label'] == _D + 'genuineness.note':
        return []
    return note


def chips_for(payload):
    """Every badge the student sees under one document today, in screen order."""
    if not isinstance(payload, dict):
        return []
    if _get(payload, 'doc_type') == 'ic' and _truthy(_get(payload, 'vision_run_at')):
        return _ic_checklist(payload)
    if _get(payload, 'doc_type') in _BILL_TYPES and _check_obj(payload, 'utility_check') is not None:
        return _listed(payload)                      # Sprint 2: the Type chip replaces the note
    if _get(payload, 'doc_type') in _INCOME_TYPES and _check_obj(payload, 'income_proof_check') is not None:
        return _listed(payload)                      # Sprint 3: the same for the slip and the EPF
    if _get(payload, 'doc_type') == 'str' and _check_obj(payload, 'str_check') is not None:
        return _listed(payload)                      # Sprint 4: the same for the STR
    if _get(payload, 'doc_type') == 'birth_certificate' and _check_obj(payload, 'bc_check') is not None:
        chips = _listed(payload)                     # S6: the Type chip replaces the plain note (special notes stay)
        return chips + _type_note(payload, chips)
    if _get(payload, 'doc_type') == 'parent_ic' and _check_obj(payload, 'income_ic_check') is not None:
        chips = _listed(payload)                     # Doc 7: a read card keeps the sample note only (r1 choice 2);
        if _truthy(_get(payload, 'vision_run_at')):   # one not read yet keeps today's note
            return chips + _sample_note(payload)
        return chips + _type_note(payload, chips)
    if _get(payload, 'doc_type') == 'offer_letter' and _check_obj(payload, 'pathway_check') is not None:
        chips = _listed(payload)                     # S7: the Type chip replaces the offer notes (sample stays)
        return chips + _offer_note(payload, chips)
    if _get(payload, 'doc_type') in _ACADEMIC:
        from . import doc_chips_academic            # Sprint 5: the four academic types, once read
        if doc_chips_academic.serves_chips(payload):     # r2: a deferred read is not read; r4: but keeps its Type
            chips = doc_chips_academic.student_chips(payload)
            return chips + _academic_note(payload, chips)
    return _listed(payload) + _genuineness_note(payload)


def pill_for(chips):
    """The student has no pill today, so nothing draws this. It is the officer's rule on the student's
    status badges (plain tags and notes left out): none left -> 'unread'; any red -> 'problem'; all
    green -> 'verified'; else 'check'. Unlike ``doc_chips.pill_for`` (which skips only year chips),
    this counts fact chips only."""
    counted = [c for c in chips if c['kind'] == 'fact' and c['state'] != 'grey']
    if not counted:
        return 'unread'
    if any(c['state'] == 'red' for c in counted):
        return 'problem'
    return 'verified' if all(c['state'] == 'green' for c in counted) else 'check'
