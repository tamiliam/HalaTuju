"""The document chip standard, Sprint 5 (Academic): the results slip and the higher results.

DISPLAY ONLY, like ``doc_chips`` (officer) and ``doc_chips_student`` (student): nothing here decides a
verdict, a band, an award or eligibility, no engine may import it (``tests/test_doc_chips_import_fence.py``)
and it reads the SERIALIZER OUTPUT only (``academic_check`` / ``higher_check`` / ``authenticity``), so it
runs no DB query. The engine words are read, never worked out again:

- ``academic_engine.student_slip_check`` (and ``_slip_name_status``): the slip's Name / Subjects / Results;
- ``wrong_slip.slip_check``: a higher result on the SPM slot (``higher_kind``; Subjects / Results 'not_spm');
- ``higher_results.student_higher_check``: Name, ``kind_status``, ``cgpa_status``, ``grades_status``.

ONE rule for both audiences (``slip_rows`` / ``higher_rows``); each audience then builds its own chips:
the officer's (``officer_chips``, the engine word as the reason, for the reason line
the web draws later) and the student's (``student_chips``, with the field-name label and what the student
does next). The year chip stays the officer's ``doc_chips.year_chip`` (unchanged, never in the pill).

A row is (role, status, reason, capped). The role is the chip key on both screens.
"""
from .doc_chips import _check_obj, _chip, _genuineness_chip, _get, _truthy, _word

# The slip's Name / Subjects / Results, and the higher results' Name (the same engine word family).
# not_compared / not_spm / pending / anything unlisted: grey (not checked yet, or nothing to compare).
_SLIP = {'match': 'verified', 'partial': 'partial', 'uncertain': 'partial', 'unreadable': 'partial',
         'mismatch': 'not'}
_KIND = {'match': 'verified', 'different': 'not', 'spm': 'not'}        # '' (cannot tell): grey
_CGPA = {'match': 'verified', 'mismatch': 'not', 'unreadable': 'partial'}
_GRADES = {'match': 'verified', 'mismatch': 'not'}                       # not_compared / pending: grey

# A red Type (a not_* genuineness word) caps these red. Kind is left out on purpose (the brief's list);
# add 'kind' here to cap it too.
SLIP_CAPPED = ('name', 'subjects', 'results')
HIGHER_CAPPED = ('name', 'cgpa', 'results')

SLIP_ROLES = ('type', 'name', 'subjects', 'results')
HIGHER_ROLES = ('type', 'name', 'kind', 'cgpa', 'results')


def _status(table, s):
    return table.get(_word(s), 'unknown')


def _genuineness(doc):
    gf = _genuineness_chip(doc)
    return gf, gf is not None and gf['status'] == 'not'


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
    rows = [(k, _status(_SLIP, _get(c, k)), _get(c, k)) for k in ('name', 'subjects', 'results')]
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
    A red Type caps Name, CGPA and Results red (new in Sprint 5: there was no cap before)."""
    gf, cap = _genuineness(doc)
    nm, kind = _get(c, 'name'), _get(c, 'kind_status')
    rows = [('name', _status(_SLIP, nm), nm), ('kind', _status(_KIND, kind), kind), ('cgpa', *_cgpa_row(c))]
    grades = _get(c, 'grades_status')
    if _truthy(grades):
        rows.append(('results', _status(_GRADES, grades), grades))
    head = [] if gf is None else [('type', gf['status'], gf['reason'], False)]
    return head + _cap(rows, gf, cap, HIGHER_CAPPED)


_SOURCES = {'results_slip': ('academic_check', slip_rows), 'higher_results': ('higher_check', higher_rows)}


def _rows(doc):
    """(check, rows) for an academic document, or (None, []) when its check has not run."""
    field, fn = _SOURCES[_get(doc, 'doc_type')]
    c = _check_obj(doc, field)
    return (None, []) if c is None else (c, fn(doc, c))


# ── the officer (``doc_chips.fact_chips`` calls these) ──────────────────────────────────────

def officer_chips(doc):
    """The officer's chips; the reason is the engine word (or the cap / 'higher_kind' / 'unknown_label')."""
    return [_chip(role, st, why) for role, st, why, _capped in _rows(doc)[1]]


# ── the student (``doc_chips_student.chips_for`` calls this) ────────────────────────────────

_L = 'scholarship.docs.slipCheck.'


def student_action(role, state, reason, capped):
    """Sprint 5 (owner brief 2026-11-29): what the student does about an amber / red academic chip."""
    if state not in ('amber', 'red'):
        return 'none'
    if role == 'type' or capped:
        return 'reupload'                      # upload the right, whole results document
    if role == 'kind':
        return 'fix_entry' if reason == 'different' else 'reupload'   # spm: upload the higher results
    if state == 'red':
        return 'fix_entry'                     # check what you entered against the document
    if role == 'cgpa' or reason == 'unreadable':
        return 'reupload'                      # a clearer copy
    return 'we_check'                          # a near match / please check: we look by hand


def student_chips(doc):
    """The student's chips: the same rows, the field name as the label, the action on amber / red. Then
    the exam as a plain tag (a real SPM slip only; dropped under the cap, read off the wrong document)."""
    c, rows = _rows(doc)
    chips = []
    for role, st, why, capped in rows:
        chip = dict(_chip(role, st, why), label=_L + role)
        chip['student_action'] = student_action(role, chip['state'], chip['reason'], capped)
        chips.append(chip)
    slip = _get(doc, 'doc_type') == 'results_slip'
    plain_ok = slip and not _truthy(_get(c, 'higher_kind')) and not any(r[3] for r in rows)
    if plain_ok and (_truthy(_get(c, 'exam_year')) or _truthy(_get(c, 'exam'))):
        chips.append({'key': 'exam', 'status': 'unknown', 'state': 'grey', 'student_action': 'none',
                      'reason': '', 'kind': 'plain', 'label': _L + 'fromSlip'})
    return chips
