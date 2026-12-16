"""What the STUDENT's copy of a document payload leaves out: the officer-only semester reads and the
model's free-text warnings. Moved unchanged out of `documents.py` (file-size limit, request #90 gate);
`documents.py` imports every name back, so `serializers.documents._student_view` and the rest still resolve.
Pure functions over dicts: the stored read is never edited."""

#: The semester result's institution read: the officer's row only (study 3.5), never served to the student.
#: So is the CGPA's term in the check (review r4, A2: the officer's row; the student gets no new value).
_OFFICER_ONLY_SEMESTER = ('institution', 'institution_status', 'cgpa_term')
#: The stored read's officer-only fields: the institution read and its state, and the CGPA's term (review r6).
_INSTITUTION_FIELDS = ('institution', 'semester_institution_state', 'semester_cgpa_term')
#: The reader stamp (``vision_fields['semester_reader_inputs']``) is the officer's only: page counts, where the
#: CGPA came from and the reader's calls. The student is served none of it (review r6).
_STAMP_KEY = 'semester_reader_inputs'


def _student_view(check):
    """The semester check as the STUDENT is served it: without the institution read, its status or the
    CGPA's term; the officer's 'check_latest' CGPA status is served as 'read' (no new ask of the student)."""
    if not isinstance(check, dict):
        return check
    out = {k: v for k, v in check.items() if k not in _OFFICER_ONLY_SEMESTER}
    if out.get('cgpa_status') == 'check_latest':
        out['cgpa_status'] = 'read'
    return out


def _without_institution(vf):
    """A copy of ``vision_fields`` without the institution read and its state, the CGPA's term, and the
    whole reader stamp (review r6). The stored read is untouched."""
    fields = vf.get('fields')
    if isinstance(fields, dict) and set(_INSTITUTION_FIELDS) & fields.keys():
        vf = {**vf, 'fields': {k: v for k, v in fields.items() if k not in _INSTITUTION_FIELDS}}
    if _STAMP_KEY in vf:
        vf = {k: v for k, v in vf.items() if k != _STAMP_KEY}
    return vf


def _without_warnings(vf):
    """TD-848: a copy of ``vision_fields`` without ``warnings``, the model's own free text about the document
    (it may quote a name, a number or odd wording). The student is served no free text; the officer keeps it.
    No student chip or check reads it. The stored read is untouched."""
    return {k: v for k, v in vf.items() if k != 'warnings'} if 'warnings' in vf else vf


#: TD-923: raw keys of the stored read that no student page reads (free text, errors, reader working data).
#: Chips are worked out BEFORE these go (the identity chips read ``error`` for rate limiting), so no chip moves.
_RAW_READ_KEYS = ('error', 'ic_second_opinion_error', 'approval_read_error', 'capture', 'ic_second_opinion',
                  '_slip_ocr_diag', 'offer_reader_inputs', 'semester_reader_inputs')


def _without_raw_read_keys(vf):
    """A copy of ``vision_fields`` without the raw read keys, the nested ``_slip_ocr_diag`` and the reason of
    ``authenticity``. The stored read is untouched."""
    out = {k: v for k, v in vf.items() if k not in _RAW_READ_KEYS}
    fields = out.get('fields')
    if isinstance(fields, dict) and '_slip_ocr_diag' in fields:
        out['fields'] = {k: v for k, v in fields.items() if k != '_slip_ocr_diag'}
    auth = out.get('authenticity')
    if isinstance(auth, dict) and 'reason' in auth:
        out['authenticity'] = {k: v for k, v in auth.items() if k != 'reason'}
    return out


def strip_raw_for_student(data, audience):
    """Last step of the student's payload (after the chips): drop the raw read keys. Officer copy untouched."""
    if audience == 'student' and isinstance(data.get('vision_fields'), dict):
        data['vision_fields'] = _without_raw_read_keys(data['vision_fields'])
