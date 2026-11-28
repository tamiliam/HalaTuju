"""The document chip standard, Sprint 5 (Academic): the results slip, the higher results, the semester
result and the school-leaving certificate.

DISPLAY ONLY, like ``doc_chips`` (officer) and ``doc_chips_student`` (student): nothing here decides a
verdict, a band, an award or eligibility, no engine may import it (``tests/test_doc_chips_import_fence.py``)
and it reads the SERIALIZER OUTPUT only (``academic_check`` / ``higher_check`` / ``semester_check`` /
``school_leaving_check`` / ``authenticity``), so it runs no DB query. The engine words are read, never
worked out again:

- ``academic_engine.student_slip_check`` (and ``_slip_name_status``): the slip's Name / Subjects / Results;
- ``wrong_slip.slip_check``: a higher result on the SPM slot (``higher_kind``; Subjects / Results 'not_spm');
- ``higher_results.student_higher_check``: Name, ``kind_status``, ``cgpa_status``, ``grades_status``;
- ``academic_engine.semester_check``: ``name_status`` / ``nric_status`` and the CGPA (Phase B);
- ``academic_engine.student_school_leaving_check``: ``school_status`` / ``name_status`` / ``nric_status``
  and ``kelakuan_status`` (Phase B).

ONE rule for both audiences (``slip_rows`` / ``higher_rows`` / ``semester_rows`` / ``leaving_rows``); each
audience then builds its own chips: the officer's (``officer_chips``, the engine word as the reason, for the
reason line the web draws later) and the student's (``student_chips``, with the field-name label and what
the student does next). The year chip stays the officer's ``doc_chips.year_chip`` (unchanged, never in the
pill).

A row is (role, status, reason, capped). The role is the chip key on both screens, except IC No: officer
``ic_no``, student ``icNo`` (the keys the other families use).
"""
from .doc_chips import _check_obj, _chip, _genuineness_chip, _get, _trim, _truthy, _word

# The slip's Name / Subjects / Results, and the higher results' Name (the same engine word family).
# not_compared / not_spm / pending / anything unlisted: grey (not checked yet, or nothing to compare).
# Review r1: the slip's Subjects / Results 'pending' AFTER a read is amber (``_slip_status``).
_SLIP = {'match': 'verified', 'partial': 'partial', 'uncertain': 'partial', 'unreadable': 'partial',
         'mismatch': 'not'}
_KIND = {'match': 'verified', 'different': 'not', 'spm': 'not'}        # '' (cannot tell): grey
_CGPA = {'match': 'verified', 'mismatch': 'not', 'unreadable': 'partial'}
# 'pending' is only made AFTER a read (``student_higher_check``: an unrecognised / uncertain / unchecked
# STPM row), so it is amber (please check), never grey. not_compared: grey.
_GRADES = {'match': 'verified', 'mismatch': 'not', 'pending': 'partial'}

# A red Type (a not_* genuineness word) caps these red: every chip read off the wrong document (review r1:
# Kind too).
SLIP_CAPPED = ('name', 'subjects', 'results')
HIGHER_CAPPED = ('name', 'kind', 'cgpa', 'results')

SLIP_ROLES = ('type', 'name', 'subjects', 'results')
HIGHER_ROLES = ('type', 'name', 'kind', 'cgpa', 'results')


def _status(table, s):
    return table.get(_word(s), 'unknown')


def _genuineness(doc):
    gf = _genuineness_chip(doc)
    return gf, gf is not None and gf['status'] == 'not'


def _was_read(c):
    """The slip was read: ``slip_count`` (the subject rows the read found) is a number above 0. A
    non-number (a bool, a string, a list) never counts, nor does a missing one."""
    n = _get(c, 'slip_count')
    return isinstance(n, (int, float)) and not isinstance(n, bool) and n > 0


def _slip_status(c, key):
    """The slip's Name / Subjects / Results. The engine's 'pending' on Subjects / Results has two
    meanings (``academic_engine.student_slip_check``): no subject row read (``slip_count`` 0: the read
    has not run, grey) or, AFTER a read, a short read / an entered subject with no readable grade
    (``academic_compare.spm_slip_compare``: "check by eye", no tick), which is amber. Name 'pending' is
    always "not read yet": grey."""
    s = _get(c, key)
    if key != 'name' and _word(s) == 'pending' and _was_read(c):
        return 'partial'
    return _status(_SLIP, s)


def _cap(rows, gf, cap, capped_roles):
    return [(role, 'not', gf['reason'], True) if cap and role in capped_roles else (role, st, why, False)
            for role, st, why in rows]


def slip_rows(doc, c):
    """The results slip: Type, Name, Subjects, Results. A higher result on the SPM slot (``higher_kind``)
    is ONE red Type chip (reason 'higher_kind', the genuineness chip is not shown beside it) and its Name;
    its 'not_spm' Subjects / Results are not chips (nothing was compared). A red Type caps the rest red."""
    gf, cap = _genuineness(doc)
    nm = _get(c, 'name')
    if _truthy(_get(c, 'higher_kind')):
        return [('type', 'not', 'higher_kind', False)] + _cap([('name', _status(_SLIP, nm), nm)], gf, cap,
                                                               SLIP_CAPPED)
    head = [] if gf is None else [('type', gf['status'], gf['reason'], False)]
    rows = [(k, _slip_status(c, k), _get(c, k)) for k in ('name', 'subjects', 'results')]
    return head + _cap(rows, gf, cap, SLIP_CAPPED)


def _cgpa_row(c):
    """CGPA: match green, mismatch red, unreadable amber. The engine's one word 'pending' covers three
    cases, told apart from what it serves beside it: not read (``readable`` None) and nothing entered
    (``cgpa_entered`` None) are grey; read, a figure on the page AND one entered but not known to be the
    cumulative one (the engine's unknown label) is amber, reason 'unknown_label'."""
    s = _get(c, 'cgpa_status')
    if (_word(s) == 'pending' and _get(c, 'readable') is not None and _get(c, 'cgpa_entered') is not None
            and _get(c, 'cgpa_slip') is not None):
        return 'partial', 'unknown_label'
    return _status(_CGPA, s), s


def higher_rows(doc, c):
    """The higher results: Type, Name, Kind, CGPA, then Results only when ``grades_status`` is set.
    A red Type caps Name, Kind, CGPA and Results red (new in Sprint 5: there was no cap before)."""
    gf, cap = _genuineness(doc)
    nm, kind = _get(c, 'name'), _get(c, 'kind_status')
    rows = [('name', _status(_SLIP, nm), nm), ('kind', _status(_KIND, kind), kind), ('cgpa', *_cgpa_row(c))]
    grades = _get(c, 'grades_status')
    if _truthy(grades):
        rows.append(('results', _status(_GRADES, grades), grades))
    head = [] if gf is None else [('type', gf['status'], gf['reason'], False)]
    return head + _cap(rows, gf, cap, HIGHER_CAPPED)


# ── Phase B: the semester result and the school-leaving certificate ─────────────────────────

# Name / School / IC No of both (the engine words of ``semester_check`` / ``student_school_leaving_check``).
# 'no_ref' is split by ``_id_row``; anything unlisted (a missing word) is grey.
_ID = {'match': 'verified', 'partial': 'partial', 'mismatch': 'not'}
_BEHAVIOUR = {'good': 'verified', 'concern': 'partial', 'bad': 'not'}   # owner rule 2026-07-15, unchanged

# Open owner question (Sprint 5, the brief's pick (a)): a red Type chip on the school-leaving certificate,
# shown ONLY on a wrong type (the serializer serves no other genuineness word for it, AUTH_WRONG_TYPE_ONLY),
# capping School, Name, IC No and Behaviour red (review r1: the rating was read off a document that is not
# a school-leaving certificate). With no cap Behaviour keeps the owner rule 2026-07-15 colours. False is
# option (b): no Type chip, no cap.
SCHOOL_LEAVING_TYPE_CHIP = True
LEAVING_CAPPED = ('school', 'name', 'ic', 'behaviour')


def _value_read(v):
    """A value was read off the document: a string with at least one letter or digit (any script). A
    blank, '-', '.' or other punctuation only is NOT read, and nor is a non-string."""
    return any(ch.isalnum() for ch in _trim(v))


def _id_row(role, c, status_key, value_key):
    """match green, partial amber, mismatch red. The engine's 'no_ref' means EITHER side was blank, so it
    is told apart by the value the document served beside it: a value read (``_value_read``: the
    reference is missing, nothing to compare) is grey, reason 'no_ref'; nothing read (blank, or only
    punctuation such as '-' or '.') is amber, reason 'unreadable' (couldn't read). Read off the served
    check only (``name`` / ``nric`` / ``school``), no engine change."""
    s = _get(c, status_key)
    if _word(s) == 'no_ref':
        return (role, 'unknown', s) if _value_read(_get(c, value_key)) else (role, 'partial', 'unreadable')
    return role, _status(_ID, s), s


def semester_rows(doc, c):
    """The semester result: Name, IC No (no Type chip: the semester result has no genuineness check).
    The CGPA is a plain value (``_plain_rows``), never coloured."""
    return [(*_id_row('name', c, 'name_status', 'name'), False),
            (*_id_row('ic', c, 'nric_status', 'nric'), False)]


def leaving_rows(doc, c):
    """The school-leaving certificate: Type (only red, only on a wrong type, behind
    ``SCHOOL_LEAVING_TYPE_CHIP``), School, Name, IC No, Behaviour. A red Type caps all four."""
    gf, cap = _genuineness(doc)
    cap = cap and SCHOOL_LEAVING_TYPE_CHIP
    k = _get(c, 'kelakuan_status')
    rows = [_id_row('school', c, 'school_status', 'school'), _id_row('name', c, 'name_status', 'name'),
            _id_row('ic', c, 'nric_status', 'nric'), ('behaviour', _status(_BEHAVIOUR, k), k)]
    head = [('type', 'not', gf['reason'], False)] if cap else []
    return head + _cap(rows, gf, cap, LEAVING_CAPPED)


def _plain_rows(doc, c):
    """(role, value) of the values copied from the document: the semester result's CGPA, when not blank."""
    cgpa = _trim(_get(c, 'cgpa'))
    return [('cgpa', cgpa)] if _get(doc, 'doc_type') == 'semester_result' and cgpa else []


_SOURCES = {'results_slip': ('academic_check', slip_rows), 'higher_results': ('higher_check', higher_rows),
            'semester_result': ('semester_check', semester_rows),
            'school_leaving_cert': ('school_leaving_check', leaving_rows)}
_OFFICER_KEY = {'ic': 'ic_no'}
_STUDENT_KEY = {'ic': 'icNo'}


def _doc_rows(doc):
    """(check, rows) for an academic document, or (None, []) when its check has not run."""
    field, fn = _SOURCES[_get(doc, 'doc_type')]
    c = _check_obj(doc, field)
    return (None, []) if c is None else (c, fn(doc, c))


# ── the officer (``doc_chips.fact_chips`` calls these) ──────────────────────────────────────

def officer_chips(doc):
    """The officer's chips; the reason is the engine word (or the cap / 'higher_kind' / 'unknown_label' /
    'unreadable'), then the plain values."""
    c, rows = _doc_rows(doc)
    chips = [_chip(_OFFICER_KEY.get(role, role), st, why) for role, st, why, _capped in rows]
    return chips + [_chip(role, 'unknown', 'read', kind='plain', value=v) for role, v in _plain_rows(doc, c)]


# ── the student (``doc_chips_student.chips_for`` calls this) ────────────────────────────────

_L = 'scholarship.docs.slipCheck.'
# The label family of each type: ``scholarship.docs.<family>Check.<key>`` (Phase C owes the keys).
_LABELS = {'results_slip': _L, 'higher_results': _L, 'semester_result': 'scholarship.docs.semesterCheck.',
           'school_leaving_cert': 'scholarship.docs.schoolLeavingCheck.'}


def student_action(role, state, reason, capped):
    """Sprint 5 (owner brief 2026-11-29): what the student does about an amber / red academic chip."""
    if state not in ('amber', 'red'):
        return 'none'
    if role == 'type' or capped:
        return 'reupload'                      # upload the right, whole document
    if reason in ('unknown_label', 'pending'):
        return 'we_check'                      # read, but a person must look (not a clearer copy)
    if role == 'behaviour':
        return 'we_check'                      # the school's rating: the student cannot change it
    if role == 'kind':
        return 'fix_entry' if reason == 'different' else 'reupload'   # spm: upload the higher results
    if state == 'red':
        return 'fix_entry'                     # check what you entered against the document
    if role in ('cgpa', 'ic') or reason == 'unreadable':
        return 'reupload'                      # a clearer copy
    return 'we_check'                          # a near match / please check: we look by hand


def student_chips(doc):
    """The student's chips: the same rows, the field name as the label, the action on amber / red, then the
    plain values. Then the exam as a plain tag (a real SPM slip only; dropped under the cap, read off the
    wrong document)."""
    c, rows = _doc_rows(doc)
    label = _LABELS[_get(doc, 'doc_type')]
    chips = []
    for role, st, why, capped in rows:
        key = _STUDENT_KEY.get(role, role)
        chip = dict(_chip(key, st, why), label=label + key)
        chip['student_action'] = student_action(role, chip['state'], chip['reason'], capped)
        chips.append(chip)
    chips += [dict(_chip(role, 'unknown', '', kind='plain', value=v), label=label + role)   # reason '' (web)
              for role, v in _plain_rows(doc, c)]
    slip = _get(doc, 'doc_type') == 'results_slip'
    plain_ok = slip and not _truthy(_get(c, 'higher_kind')) and not any(r[3] for r in rows)
    if plain_ok and (_truthy(_get(c, 'exam_year')) or _truthy(_get(c, 'exam'))):
        chips.append({'key': 'exam', 'status': 'unknown', 'state': 'grey', 'student_action': 'none',
                      'reason': '', 'kind': 'plain', 'label': _L + 'fromSlip'})
    return chips
