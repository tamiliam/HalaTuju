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
- ``academic_engine.semester_check``: ``name_status`` / ``nric_status`` and the CGPA (Phase B); on a
  semester-reader read also ``institution_status``, ``kind_status``, ``cgpa_status`` (``semester_status``);
- ``academic_engine.student_school_leaving_check``: ``school_status`` / ``name_status`` / ``nric_status``
  and ``kelakuan_status`` (Phase B).

ONE rule for both audiences (``slip_rows`` / ``higher_rows`` / ``semester_rows`` / ``leaving_rows``); each
audience then builds its own chips: the officer's (``officer_chips``, the engine word as the reason, for the
reason line the web draws later) and the student's (``student_chips``, with the field-name label and what
the student does next). The year chip stays the officer's ``doc_chips.year_chip`` (unchanged, never in the
pill).

A row is (field, status, reason, capped). The field is the chip key on both screens, except IC No: officer
``ic_no``, student ``icNo`` (the keys the other families use).

NOT READ (``read_check``): no check object, or a read our AI service deferred (review r2: the served
``vision_fields`` holds ``student_verdict`` 'review_manually' and no read fields, as
``read_errors.deferred_by_us``). Both screens then keep today's not-read path: no officer chips, and the
student's old path (``doc_chips_student.chips_for``), never an amber "upload again".

Review r4 (owner Q3 a): the genuineness score of a deferred read comes from the page text, not the AI read,
so a deferred read keeps ONLY its Type row (``type_rows``), when genuineness shows one, and no other chip.
The student then takes the academic chips (``serves_chips``); with no Type row, today's not-read path.
"""
from .doc_chips import _check_obj, _chip, _genuineness_chip, _get, _trim, _truthy, _word

# The slip's Name / Subjects / Results, and the higher results' Name (the same engine word family).
# not_compared / not_spm / pending / anything unlisted: grey (not checked yet, or nothing to compare).
# Review r1: the slip's Subjects / Results 'pending' AFTER a read is amber (``_slip_status``).
_SLIP = {'match': 'verified', 'partial': 'partial', 'uncertain': 'partial', 'unreadable': 'partial',
         'mismatch': 'not'}
# '': grey, except "cannot tell" after a read (``_kind_row``, review r2).
_KIND = {'match': 'verified', 'different': 'not', 'spm': 'not'}
_CGPA = {'match': 'verified', 'mismatch': 'not', 'unreadable': 'partial'}
# 'pending' is only made AFTER a read (``student_higher_check``: an unrecognised / uncertain / unchecked
# STPM row, or no result row read at all, ``_grades_row``), so it is amber, never grey. not_compared: grey.
_GRADES = {'match': 'verified', 'mismatch': 'not', 'pending': 'partial'}

# A red Type (a not_* genuineness word) caps these red: every chip read off the wrong document (review r1:
# Kind too).
SLIP_CAPPED = ('name', 'subjects', 'results')
HIGHER_CAPPED = ('name', 'kind', 'cgpa', 'results')

SLIP_ROLES = ('type', 'name', 'subjects', 'results')
HIGHER_ROLES = ('type', 'name', 'kind', 'cgpa', 'results')


def _status(table, s):
    return table.get(_word(s), 'unknown')


# Review r2: the genuineness word 'final_owed' (``higher_results.final_owed``: not the final result, the
# engine's Academic card is not clean) is an amber Type on these types only. ``doc_chips._genuineness_chip``
# is unchanged (grey) for every other type.
_FINAL_OWED_AMBER = ('results_slip', 'higher_results')


def _genuineness(doc):
    gf = _genuineness_chip(doc)
    if gf is not None and gf['key'] == 'finalOwed' and _get(doc, 'doc_type') in _FINAL_OWED_AMBER:
        gf = _chip('finalOwed', 'partial', 'final_owed')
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
    if _short_unchecked(c, key):
        return 'partial'
    return _status(_SLIP, s)


def _short_unchecked(c, key):
    """#807 (owner 1 Dec 2026, chip colour only): the tertiary route keeps Subjects 'match' on a short
    read (the verdict and the doc match read that word). The chip turns it amber, with the SPM route's
    'pending' reason, when the read was short AND a typed subject went unchecked (``subjects_short``)."""
    return (key == 'subjects' and _word(_get(c, key)) == 'match' and _get(c, 'subjects_short') is True
            and _was_read(c))


def _cap(rows, gf, cap, capped_roles):
    return [(field, 'not', gf['reason'], True) if cap and field in capped_roles else (field, st, why, False)
            for field, st, why in rows]


def slip_rows(doc, c):
    """The results slip: Type, Name, Subjects, Results. A higher result on the SPM slot (``higher_kind``)
    is ONE red Type chip (reason 'higher_kind', the genuineness chip is not shown beside it) and its Name;
    its 'not_spm' Subjects / Results are not chips (nothing was compared). A red Type caps the rest red."""
    gf, cap = _genuineness(doc)
    nm = _get(c, 'name')
    if _truthy(_get(c, 'higher_kind')):
        return [('type', 'not', 'higher_kind', False)] + _cap([('name', _status(_SLIP, nm), nm)], gf, cap,
                                                               SLIP_CAPPED)
    rows = [(k, _slip_status(c, k), 'pending' if _short_unchecked(c, k) else _get(c, k))
            for k in ('name', 'subjects', 'results')]
    return type_rows(doc) + _cap(rows, gf, cap, SLIP_CAPPED)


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


def _kind_row(c):
    """Kind: match green, different / spm red. The engine's '' has three meanings
    (``higher_results.student_higher_check``): no kind held (nothing to compare) is grey; an undeclared
    upload (``kind_detected`` set) is amber 'kind_undeclared' (TD-814); READ (``readable`` True), a kind
    held and NO kind detected is "cannot tell" (the Academic card needs 'match' to be clean): amber, reason
    'kind_unknown' (review r2). TD-815: NOT readable (``readable`` False) with a kind held is amber
    'unreadable' like the other chips on that upload (the student uploads a clearer copy), never grey;
    an unreadable undeclared upload is likewise amber 'unreadable'."""

    k = _get(c, 'kind_status')
    if _word(k) == '' and _get(c, 'readable') is False and _truthy(_get(c, 'kind_held')):
        return 'partial', 'unreadable'
    if (_word(k) == '' and _get(c, 'readable') is True and _truthy(_get(c, 'kind_held'))
            and not _truthy(_get(c, 'kind_detected'))):
        return 'partial', 'kind_unknown'
    if _kind_undeclared(c):
        return 'partial', 'kind_undeclared'
    return _status(_KIND, k), k


def _kind_undeclared(c):
    """TD-814 (owner 1 Dec, pick a): an undeclared upload is READ, a kind is held, a kind is detected and
    the engine's kind_status is '' (nothing compared: ``higher_results.student_higher_check``). It is
    amber 'kind_undeclared' (we_check) so the pill reads Check, as the Academic card is held at Unsure."""
    return (_word(_get(c, 'kind_status')) == '' and _get(c, 'readable') is True
            and _truthy(_get(c, 'kind_held')) and _truthy(_get(c, 'kind_detected')))


def _items(v):
    """A served list with at least one entry; a missing or non-list value counts as empty."""
    return isinstance(v, list) and len(v) > 0


def _grades_row(c):
    """Results: match green, mismatch red, not_compared grey, pending amber. 'pending' with NO
    unrecognised, uncertain or unchecked row means no result row was read at all (the engine gives
    'match' on any read results with none of those): amber, reason 'unreadable' (review r2, a clearer
    copy); with any of those rows the reason stays 'pending' (a person looks)."""
    g = _get(c, 'grades_status')
    if _word(g) == 'pending' and not any(_items(_get(c, k)) for k in ('unrecognised', 'uncertain', 'unchecked')):
        return 'partial', 'unreadable'
    return _status(_GRADES, g), g


def higher_rows(doc, c):
    """The higher results: Type, Name, Kind, CGPA, then Results only when ``grades_status`` is set.
    A red Type caps Name, Kind, CGPA and Results red (new in Sprint 5: there was no cap before)."""
    gf, cap = _genuineness(doc)
    nm = _get(c, 'name')
    rows = [('name', _status(_SLIP, nm), nm), ('kind', *_kind_row(c)), ('cgpa', *_cgpa_row(c))]
    if _truthy(_get(c, 'grades_status')):
        rows.append(('results', *_grades_row(c)))
    return type_rows(doc) + _cap(rows, gf, cap, HIGHER_CAPPED)


# ── key document v1.1 (request #90), SHADOW (P2a: nothing live calls these) ─────────────────
# halatuju_api/docs/card-points-system.html, "Grade and CGPA chips: colour by consequence". On top of
# ``slip_rows`` / ``higher_rows``:
# - Results / CGPA that cannot be read are RED (reason 'unreadable': a must-have value cannot be read).
# - A typed grade / CGPA that differs is AMBER, reason 'mismatch' (student action fix_entry), while the
#   document still meets the rule; RED, reason 'rule_not_met', when the caller says the document breaks
#   the gift's results rule (``rule_broken``). This module reads no rule (P2b brings the helper).
# - An IC No chip (field 'ic'). No slip or higher-results read stores an IC number today, so the caller
#   passes the word it has ('' = not read: grey, reason 'not_read'); a red Type caps it red like the rest.
#   On an SPM slip or an STPM result the IC number IS printed but our read does not keep it: the grey
#   chip's reason is then 'slip_ic_not_captured' (lead, 9 Dec), so the band-shift report can count it.
#   Never on a Matriculation / Asasi / Diploma result (an IC not printed there is 'not_printed' / 'not_read').
V11_MISMATCH = 'mismatch'
V11_RULE_NOT_MET = 'rule_not_met'
SLIP_IC_NOT_CAPTURED = 'slip_ic_not_captured'
_V11_VALUE_FIELDS = ('results', 'cgpa')
_V11_IC = {'match': 'verified', 'partial': 'partial', 'mismatch': 'not', 'unreadable': 'partial'}


def _v11_value(status, reason, rule_broken):
    """(status, reason) of a Results / CGPA row by colour of consequence."""
    if rule_broken:
        return 'not', V11_RULE_NOT_MET
    if reason == 'unreadable':
        return 'not', 'unreadable'
    if reason == V11_MISMATCH:
        return 'partial', V11_MISMATCH
    return status, reason


def _v11_ic_row(ic_status, cap_reason, not_read='not_read'):
    if cap_reason is not None:
        return ('ic', 'not', cap_reason, True)
    w = _word(ic_status) or ''
    if w == 'not_printed':
        return ('ic', 'unknown', 'not_printed', False)
    return ('ic', _V11_IC.get(w, 'unknown'), w or not_read, False)


def _v11(rows, ic_status, rule_broken, not_read='not_read'):
    cap = next((why for field, st, why, capped in rows if capped), None)
    if cap is None:
        cap = next((why for field, st, why, _c in rows if field == 'type' and st == 'not'), None)
    out = [(f, *_v11_value(st, why, rule_broken), False) if f in _V11_VALUE_FIELDS and not capped
           else (f, st, why, capped) for f, st, why, capped in rows]
    return out + [_v11_ic_row(ic_status, cap, not_read)]


def v11_slip_rows(doc, c, ic_status='', rule_broken=False):
    """The SPM slip's rows under key document v1.1 (see above). No IC word: 'slip_ic_not_captured'."""
    return _v11(slip_rows(doc, c), ic_status, rule_broken, SLIP_IC_NOT_CAPTURED)


#: Key document v1.2, "Grade and CGPA chips: colour by consequence" (owner 9 Dec); lead ruling 5 narrowed
#: 10 Dec. The STPM CGPA we check the slip against could not be worked out (the engine needs Pengajian Am
#: + three graded subjects, ``higher_results._entered_cgpa``). The colour follows the cause:
#: - RED when the DOCUMENT's own grades cannot give it (its read rows hold fewer than Pengajian Am + three
#:   graded subjects): a value we need cannot be read off the document.
#: - AMBER when the document's grades do give it and only her own typed list is short (she left a subject
#:   out): something she can fix, like a typed grade that differs.
V11_CGPA_NOT_WORKED_OUT = 'cgpa_not_worked_out'


def _v11_stpm_cgpa_not_worked_out(c) -> bool:
    """A READ STPM result with a CGPA on the page, a declared STPM (not ``_kind_undeclared``) and no CGPA
    worked out to check it against: the engine's 'pending' with ``cgpa_entered`` None."""
    return (_word(_get(c, 'cgpa_status')) == 'pending' and _get(c, 'readable') is True
            and _word(_get(c, 'kind_held')) == 'stpm' and _get(c, 'cgpa_entered') is None
            and _get(c, 'cgpa_slip') is not None and not _kind_undeclared(c))


def _v11_document_gives_cgpa(doc) -> bool:
    """Do the document's OWN read STPM rows hold enough grades (Pengajian Am + three others) to work out
    a PNGK? The same matcher (``higher_results.stpm_rows``) and the same rule
    (``pngk_from_grades``) the typed side uses, so the two sides cannot disagree on "enough"."""
    from apps.courses import public as courses_public
    from .higher_results import stpm_rows
    fields = _get(_get(doc, 'vision_fields'), 'fields')
    if not isinstance(fields, dict):
        return False
    grades = {key: grade for _name, key, grade in stpm_rows(fields) if grade}
    return courses_public.pngk_from_grades(grades) is not None


def v11_higher_rows(doc, c, ic_status='', rule_broken=False, stpm=False):
    """The higher results' rows under key document v1.1 (see above). ``stpm``: an STPM result, whose IC
    number is printed but not kept by our read ('slip_ic_not_captured'); any other kind keeps 'not_read'.
    An STPM CGPA that could not be worked out is reason 'cgpa_not_worked_out': RED when the document's own
    grades cannot give it, AMBER when only her typed list is short (key document v1.2, see above)."""
    rows = _v11(higher_rows(doc, c), ic_status, rule_broken, SLIP_IC_NOT_CAPTURED if stpm else 'not_read')
    if not (stpm and _v11_stpm_cgpa_not_worked_out(c)):
        return rows
    colour = 'partial' if _v11_document_gives_cgpa(doc) else 'not'
    return [(f, colour, V11_CGPA_NOT_WORKED_OUT, False) if f == 'cgpa' and not capped and st == 'unknown'
            else (f, st, why, capped) for f, st, why, capped in rows]


def v11_student_action(field, state, reason, capped, deferred=False):
    """``student_action`` plus v1.1: an amber Results / CGPA that differs from what was typed asks the
    student to fix her entry; a red unreadable one asks for a clearer copy; a broken rule asks nothing
    she can upload (we_check: the note names the rule)."""
    if field in _V11_VALUE_FIELDS and not capped:
        if reason == V11_MISMATCH and state == 'amber':
            return 'fix_entry'
        if reason == 'unreadable' and state == 'red':
            return 'reupload'
        if reason == V11_RULE_NOT_MET:
            return 'we_check'
    return student_action(field, state, reason, capped, deferred=deferred)


# ── Phase B: the semester result and the school-leaving certificate ─────────────────────────

# Name / School / IC No of both (the engine words of ``semester_check`` / ``student_school_leaving_check``).
# 'no_ref' is split by ``_id_row``; anything unlisted (a missing word) is grey.
_ID = {'match': 'verified', 'partial': 'partial', 'mismatch': 'not'}
# Semester method Phase 2a (study 3.3): a semester-reader read says why a name / IC is blank. Old reads
# never serve these words, so they keep the 'no_ref' split below.
_ID_WHY = {'not_legible': ('partial', 'unreadable'), 'not_on_page': ('partial', 'not_on_page'),
           'not_printed': ('unknown', 'not_printed')}
# Rule 2 (study 3.4): a wrong document caps these red, "Not checked: wrong document."
SEMESTER_CAPPED = ('name', 'ic')
# Study 3.5: a wrong semester document asks the student ONCE, on its red Type row; the capped Name and IC No
# serve no action (``student_action``). Every other type keeps the ask on each capped row, as before.
SEMESTER_WRONG = 'not_semester_result'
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


def _id_row(field, c, status_key, value_key):
    """match green, partial amber, mismatch red. The engine's 'no_ref' means EITHER side was blank, so it
    is told apart by the value the document served beside it: a value read (``_value_read``: the
    reference is missing, nothing to compare) is grey, reason 'no_ref'; nothing read (blank, or only
    punctuation such as '-' or '.') is amber, reason 'unreadable' (couldn't read). Read off the served
    check only (``name`` / ``nric`` / ``school``), no engine change."""
    s = _get(c, status_key)
    if _word(s) in _ID_WHY:
        return (field, *_ID_WHY[s])
    if _word(s) == 'no_ref':
        return (field, 'unknown', s) if _value_read(_get(c, value_key)) else (field, 'partial', 'unreadable')
    return field, _status(_ID, s), s


def _behaviour_row(c):
    """Behaviour: good green, concern amber, bad red (owner rule 2026-07-15). The engine's 'unknown' with a
    rating READ (``_value_read``) is a rating no rule could classify: amber, reason 'unclassified' (review
    r2); 'unknown' on a blank rating (nothing read) and any unlisted word stay grey."""
    k = _get(c, 'kelakuan_status')
    if _word(k) == 'unknown' and _value_read(_get(c, 'kelakuan')):
        return 'behaviour', 'partial', 'unclassified'
    return 'behaviour', _status(_BEHAVIOUR, k), k


def semester_rows(doc, c):
    """The semester result: Name, IC No (no genuineness check). A read CGPA is a plain value
    (``_plain_rows``), never coloured. Semester method Phase 2a: a wrong document (``type_rows``, Rule 2)
    is a red Type and caps Name and IC No red (and serves no plain CGPA or institution); otherwise a semester-reader read adds its Institution and
    CGPA rows (``_semester_detail_rows``). An old read serves neither, so it shows as before."""
    rows = [_id_row('name', c, 'name_status', 'name'), _id_row('ic', c, 'nric_status', 'nric')]
    types = type_rows(doc)
    if types:
        return types + _cap(rows, {'reason': types[0][2]}, True, SEMESTER_CAPPED)
    return _cap(rows, None, False, ()) + _semester_detail_rows(c)


def _semester_detail_rows(c):
    """Study 3.4 / 3.5. Institution (officer only): Rule 1 'not_shown' / 'untied' amber, 'not_legible' grey
    (reason 'unreadable'). CGPA with no value: 'not_printed' grey (both screens), 'not_legible' grey (reason
    'unreadable', officer only: the CGPA stays optional). A CGPA that may not be the latest semester's
    ('check_latest', `semester_read.cgpa_may_not_be_latest`; review r4 to r6): read off page 1 of a file of
    more pages (every right kind), or off the later pages of a file longer than the pages the reader was
    shown. Amber, officer only (check the latest semester), beside the plain value; never green."""
    rows = []
    inst = _word(_get(c, 'institution_status'))
    if inst in ('not_shown', 'untied'):
        rows.append(('institution', 'partial', inst, False))
    elif inst == 'not_legible':
        rows.append(('institution', 'unknown', 'unreadable', False))
    cgpa = _word(_get(c, 'cgpa_status'))
    if cgpa in ('not_printed', 'not_legible') and not _trim(_get(c, 'cgpa')):
        rows.append(('cgpa', 'unknown', 'not_printed' if cgpa == 'not_printed' else 'unreadable', False))
    elif cgpa == 'check_latest' and _trim(_get(c, 'cgpa')):
        rows.append(('cgpa', 'partial', 'check_latest', False))
    return rows


def _officer_only(doc, field, reason):
    """Semester result rows the student never sees (study 3.5): the Institution, a CGPA printed but not
    read, and the officer's 'check the latest semester' CGPA (review r4: no new ask of the student). Other
    types keep every row (the higher results' amber CGPA 'unreadable' is the student's)."""
    if _get(doc, 'doc_type') != 'semester_result':
        return False
    return field == 'institution' or (field == 'cgpa' and reason in ('unreadable', 'check_latest'))


def leaving_rows(doc, c):
    """The school-leaving certificate: Type (only red, only on a wrong type, behind
    ``SCHOOL_LEAVING_TYPE_CHIP``), School, Name, IC No, Behaviour. A red Type caps all four."""
    gf, cap = _genuineness(doc)
    cap = cap and SCHOOL_LEAVING_TYPE_CHIP
    rows = [_id_row('school', c, 'school_status', 'school'), _id_row('name', c, 'name_status', 'name'),
            _id_row('ic', c, 'nric_status', 'nric'), _behaviour_row(c)]
    return type_rows(doc) + _cap(rows, gf, cap, LEAVING_CAPPED)


def _plain_rows(doc, c):
    """(field, value) of the values copied from the document: the semester result's CGPA, when not blank,
    and (semester method Phase 2a, officer only) the institution read, when served and not blank.
    None (a deferred read, review r4): no values. A wrong document (a red Type row, ``type_rows``, review
    r3): no values on either screen, so nothing read off it is shown as if it were a result."""
    if c is None or _get(doc, 'doc_type') != 'semester_result' or type_rows(doc):
        return []
    values = (('cgpa', _trim(_get(c, 'cgpa'))), ('institution', _trim(_get(c, 'institution'))))
    return [(field, v) for field, v in values if v]


_SOURCES = {'results_slip': ('academic_check', slip_rows), 'higher_results': ('higher_check', higher_rows),
            'semester_result': ('semester_check', semester_rows),
            'school_leaving_cert': ('school_leaving_check', leaving_rows)}
_OFFICER_KEY = {'ic': 'ic_no'}
_STUDENT_KEY = {'ic': 'icNo'}


def _deferred(doc):
    """A read our AI service deferred: ``vision_fields.student_verdict`` 'review_manually' and no read
    fields (missing, null, or an empty object or list), as ``read_errors.deferred_by_us``. The engines
    still serve a check for it (all 'no_ref' / 'pending', blank values), but nothing was read."""
    vf = _get(doc, 'vision_fields')
    return _get(vf, 'student_verdict') == 'review_manually' and not _get(vf, 'fields')


def read_check(doc):
    """The served check of an academic document, or None when it is NOT READ: no check object, or a
    deferred read (``_deferred``, review r2). None keeps today's not-read path on both screens."""
    c = _check_obj(doc, _SOURCES[_get(doc, 'doc_type')][0])
    return None if c is None or _deferred(doc) else c


def type_rows(doc):
    """Review r4 (owner Q3 a): the Type row alone, by the same rule as the full rows. Results slip and
    higher results: any genuineness chip (red not_*, amber suspect, amber final_owed); school-leaving
    certificate: red on a wrong type only, behind ``SCHOOL_LEAVING_TYPE_CHIP``; semester result: red
    'not_semester_result' on Rule 2 only (``semester_check.kind_status``, semester method Phase 2a)."""
    dt = _get(doc, 'doc_type')
    if dt == 'semester_result':
        kind = _get(_check_obj(doc, 'semester_check'), 'kind_status')
        return [('type', 'not', kind, False)] if _word(kind) == 'not_semester_result' else []
    gf, cap = _genuineness(doc)
    if dt == 'school_leaving_cert':
        return [('type', 'not', gf['reason'], False)] if cap and SCHOOL_LEAVING_TYPE_CHIP else []
    if dt in ('results_slip', 'higher_results') and gf is not None:
        return [('type', gf['status'], gf['reason'], False)]
    return []


def _deferred_rows(doc):
    """The rows of a deferred read with a check object (review r4): the Type row only, nothing capped."""
    if _check_obj(doc, _SOURCES[_get(doc, 'doc_type')][0]) is None or not _deferred(doc):
        return []
    return type_rows(doc)


def serves_chips(doc):
    """The student takes the academic chips: the document is read, or it is a deferred read that keeps a
    Type row (review r4). Otherwise today's not-read path (``doc_chips_student.chips_for``)."""
    return read_check(doc) is not None or bool(_deferred_rows(doc))


def _doc_rows(doc):
    """(check, rows) for an academic document; (None, the Type row only) on a deferred read (review r4);
    (None, []) when it is not read at all (``read_check``)."""
    c = read_check(doc)
    return (None, _deferred_rows(doc)) if c is None else (c, _SOURCES[_get(doc, 'doc_type')][1](doc, c))


# ── the officer (``doc_chips.fact_chips`` calls these) ──────────────────────────────────────

def officer_chips(doc):
    """The officer's chips; the reason is the engine word (or the cap / 'higher_kind' / 'unknown_label' /
    'unreadable' / 'kind_unknown' / 'kind_undeclared' / 'final_owed' / 'unclassified'), then the plain values."""
    c, rows = _doc_rows(doc)
    chips = [_chip(_OFFICER_KEY.get(field, field), st, why) for field, st, why, _capped in rows]
    return chips + [_chip(field, 'unknown', 'read', kind='plain', value=v) for field, v in _plain_rows(doc, c)]


# ── the student (``doc_chips_student.chips_for`` calls this) ────────────────────────────────

_L = 'scholarship.docs.slipCheck.'
# The label family of each type: ``scholarship.docs.<family>Check.<key>`` (Phase C owes the keys).
_LABELS = {'results_slip': _L, 'higher_results': _L, 'semester_result': 'scholarship.docs.semesterCheck.',
           'school_leaving_cert': 'scholarship.docs.schoolLeavingCheck.'}


def student_action(field, state, reason, capped, deferred=False):
    """Sprint 5 (owner brief 2026-11-29): what the student does about an amber / red academic chip.
    ``deferred`` (review r4, owner Q3 a): the Type row of a deferred read; amber (not final_owed) is
    we_check, never "upload again" (nothing was read yet), red stays reupload."""
    if state not in ('amber', 'red'):
        return 'none'
    if field == 'type' and reason == 'final_owed':
        return 'add_doc'                       # review r2: upload the final transcript or slip
    if deferred and field == 'type' and state == 'amber':
        return 'we_check'                      # review r4: a suspect page on a read we put off
    if capped and reason == SEMESTER_WRONG:
        return 'none'                          # the red Type row above carries the one ask (study 3.5)
    if field == 'type' or capped:
        return 'reupload'                      # upload the right, whole document
    if reason in ('unknown_label', 'pending', 'kind_unknown', 'kind_undeclared', 'unclassified'):
        return 'we_check'                      # read, but a person must look (not a clearer copy)
    if field == 'behaviour':
        return 'we_check'                      # the school's rating: the student cannot change it
    if field == 'kind':
        return 'fix_entry' if reason == 'different' else 'reupload'   # spm: upload the higher results
    if state == 'red':
        return 'fix_entry'                     # check what you entered against the document
    if field in ('cgpa', 'ic') or reason in ('unreadable', 'not_on_page'):
        return 'reupload'                      # a clearer copy, or the whole slip (not_on_page)
    return 'we_check'                          # a near match / please check: we look by hand


def student_chips(doc):
    """The student's chips: the same rows, the field name as the label, the action on amber / red, then the
    plain values. Then the exam as a plain tag (a real SPM slip only; dropped under the cap, read off the
    wrong document)."""
    c, rows = _doc_rows(doc)
    label = _LABELS[_get(doc, 'doc_type')]
    chips = []
    for field, st, why, capped in rows:
        if _officer_only(doc, field, why):
            continue
        key = _STUDENT_KEY.get(field, field)
        chip = dict(_chip(key, st, why), label=label + key)
        chip['student_action'] = student_action(field, chip['state'], chip['reason'], capped, deferred=c is None)
        chips.append(chip)
    chips += [dict(_chip(field, 'unknown', '', kind='plain', value=v), label=label + field)   # reason '' (web)
              for field, v in _plain_rows(doc, c) if field != 'institution']
    slip = _get(doc, 'doc_type') == 'results_slip'
    plain_ok = c is not None and slip and not _truthy(_get(c, 'higher_kind')) and not any(r[3] for r in rows)
    if plain_ok and (_truthy(_get(c, 'exam_year')) or _truthy(_get(c, 'exam'))):
        chips.append({'key': 'exam', 'status': 'unknown', 'state': 'grey', 'student_action': 'none',
                      'reason': '', 'kind': 'plain', 'label': _L + 'fromSlip'})
    return chips
