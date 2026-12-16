"""What the STUDENT's copy of a document payload leaves out: the officer-only semester reads, the model's
free-text warnings (TD-848), the raw read keys (TD-923), a semester result's three text values (TD-906) and any ``vision_error`` that is not one of our own
short codes (TD-1355). `documents.py` imports the names it uses from here. Pure functions over dicts: the
stored read is never edited, and the officer copy keeps everything."""
from ..pdf_render_reason import CODES as _PDF_CODES
from ..read_errors import (DOCUMENT_FAILED, EMPTY_ANSWER, RATE_LIMITED, SERVICE_ERROR_PREFIXES,
                           UNPARSEABLE_RESPONSE)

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


#: TD-923: raw keys of the stored read that no student page reads (free text, errors, reader working data, the
#: full OCR text, reader stamps and retry clocks). Chips are worked out BEFORE these go (the identity chips
#: read ``error`` for rate limiting), so no chip moves.
_RAW_READ_KEYS = frozenset({
    'error', 'ic_second_opinion_error', 'approval_read_error', 'capture', 'ic_second_opinion', '_slip_ocr_diag',
    'offer_reader_inputs', 'semester_reader_inputs', 'text', 'offer_reader_version', 'sample_check_version',
    'slip_ic_reader', 'ic_second_reading', 'exam_year_read', 'service_retry_until', 'parser_version',
    'semester_reader_version', 'approval_read_until'})
_RAW_FIELD_KEYS = frozenset({'_slip_ocr_diag', 'candidate_nric_source'})


def _without_raw_read_keys(vf):
    """``vision_fields`` without the raw read keys, the raw keys inside ``fields`` and the reason of
    ``authenticity``. The same dict comes back when none is present; the stored read is never edited."""
    out = vf
    if _RAW_READ_KEYS & vf.keys():
        out = {k: v for k, v in vf.items() if k not in _RAW_READ_KEYS}
    fields = out.get('fields')
    if isinstance(fields, dict) and _RAW_FIELD_KEYS & fields.keys():
        out = {**out, 'fields': {k: v for k, v in fields.items() if k not in _RAW_FIELD_KEYS}}
    auth = out.get('authenticity')
    if isinstance(auth, dict) and 'reason' in auth:
        out = {**out, 'authenticity': {k: v for k, v in auth.items() if k != 'reason'}}
    return out


#: TD-1355: the ONE list of ``vision_error`` values the student is served as stored. Each is a short code our own
#: code writes: the PDF reasons (the only ones a student page reads, ``icPdfCodeOf`` in the web's
#: ``lib/actionCentre.ts``), the ``read_errors`` codes, and the fixed words of the OCR, IC and sweep writers
#: (``vision/ocr.py``, ``vision/ic.py``, ``vision/match.py``, ``services/reprocess_sweep.py``).
STUDENT_VISION_ERRORS = frozenset({
    *_PDF_CODES, *SERVICE_ERROR_PREFIXES, RATE_LIMITED, UNPARSEABLE_RESPONSE, EMPTY_ANSWER, DOCUMENT_FAILED,
    'empty image', 'Bad image data.', 'could not fetch image', 'no image', 'no text read',
    'reprocess_attempted', 'reprocess_failed'})
#: What the student is served for any other non-empty ``vision_error`` (Vision's own message, an exception's
#: text): a page that asks "is there an error" still sees one, and no student page reads this code.
GENERIC_VISION_ERROR = 'read_error'


def student_vision_error(value):
    """The ``vision_error`` the student is served: '' / None as stored, a known code as stored, else
    ``GENERIC_VISION_ERROR``."""
    if not value or value in STUDENT_VISION_ERRORS:
        return value
    return GENERIC_VISION_ERROR


#: TD-906: a semester result's read values no student page reads: the semester and programme as printed and the
#: label the CGPA sits under (the model's own copy of the slip's words; the label can name the CGPA's term). The
#: student's semester is the one they type on the bursary page, never this read. The officer keeps all three.
_SEMESTER_TEXT_FIELDS = frozenset({'semester', 'programme', 'semester_cgpa_label'})


def _without_semester_text(vf):
    """``vision_fields`` without the three semester read values inside ``fields``. The same dict comes back
    when none is present; the stored read is never edited."""
    fields = vf.get('fields')
    if isinstance(fields, dict) and _SEMESTER_TEXT_FIELDS & fields.keys():
        return {**vf, 'fields': {k: v for k, v in fields.items() if k not in _SEMESTER_TEXT_FIELDS}}
    return vf


def strip_raw_for_student(data, audience):
    """Last step of the student's payload (after the chips): drop the raw read keys, the semester result's
    three text values (TD-906), blank the top-level ``authenticity.reason`` and serve ``vision_error`` only as
    a known code (TD-1355). The officer copy is untouched."""
    if audience != 'student':
        return
    if isinstance(data.get('vision_fields'), dict):
        data['vision_fields'] = _without_raw_read_keys(data['vision_fields'])
        if data.get('doc_type') == 'semester_result':
            data['vision_fields'] = _without_semester_text(data['vision_fields'])
    auth = data.get('authenticity')
    if isinstance(auth, dict) and auth.get('reason'):
        data['authenticity'] = {**auth, 'reason': ''}
    if 'vision_error' in data:
        data['vision_error'] = student_vision_error(data['vision_error'])
