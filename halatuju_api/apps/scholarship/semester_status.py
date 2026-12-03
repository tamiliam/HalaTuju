"""Semester method Phase 2a: the statuses of a semester result read by the semester reader (study 3.3, 3.4).

Pure functions on a stored read: no database, no AI. ``academic_engine.semester_check`` calls
``semester_statuses`` once, with the check it built. A read with no ``semester_reader_version`` stamp (every
old read, and a read of the text only) comes back UNCHANGED, so it keeps today's words.

A new read gets, beside the engine's own words:

- ``name_status`` / ``nric_status``: when the engine said 'no_ref' AND the document's value is blank, the
  reader's state says why. 'not_legible' (printed, not read); 'not_on_page' (not printed); and, for the
  IC only, 'not_printed' when the reader said so AND the institution read is on
  ``semester_read.SEMESTER_NO_IC_ISSUERS``. A value read beside a blank profile stays 'no_ref'.
- ``institution`` (the value read) and ``institution_status``: 'shown' (text or a logo), 'not_legible',
  and Rule 1 for 'not_printed': 'untied' when the name or the IC is 'not_on_page' (cannot tell where it
  is from or whose it is), else 'not_shown' (an officer note only). '' when the reader gave no state.
- ``kind_status``: Rule 2, 'not_semester_result' when ``semester_read.wrong_document`` (another kind of
  document AND no CGPA read); 'match' for a semester result, a stage or year result or a transcript; ''
  otherwise (another kind WITH a CGPA read: a real result the reader may have mislabelled).
- ``cgpa_status``: 'read', 'not_legible' or 'not_printed' (the reader's state); '' when none was given.
  'check_latest' (amber, officer only) when the CGPA is a transcript's page-1 CGPA in a file of more
  than one page (``semester_read.cgpa_from_page_1_of_many``, review r4 Finding 1): page 1 is the first
  semester, so the officer checks the latest one. The student door serves it as 'read'.
- ``cgpa_term`` (officer only): the term the CGPA was printed for (``semester_cgpa_term``), '' when none.
"""
from .vision.schemas import SEMESTER_RIGHT_KINDS, SEMESTER_STATE_OF
from .vision.semester_read import (cgpa_from_page_1_of_many, cgpa_is_read, institution_prints_no_ic,
                                   wrong_document)

#: The stamp the semester reader stores at the top of ``vision_fields`` (``field_extraction._EX_KEPT``).
STAMP = 'semester_reader_version'

NOT_LEGIBLE = 'not_legible'
NOT_PRINTED = 'not_printed'
NOT_ON_PAGE = 'not_on_page'
CHECK_LATEST = 'check_latest'


def is_new_read(vision_fields) -> bool:
    """True when the stored read was made by the semester reader (it carries the reader's stamp)."""
    return isinstance(vision_fields, dict) and bool(vision_fields.get(STAMP))


def reader_state(fields: dict, key: str) -> str:
    """The reader's state for one value key ('name', 'nric', 'institution', 'cgpa'), '' when not stored."""
    state = fields.get(SEMESTER_STATE_OF[key]) if isinstance(fields, dict) else None
    return state if isinstance(state, str) else ''


def id_status(field: str, engine_status: str, value: str, fields: dict) -> str:
    """The name or IC status of a new read. Only a blank value under the engine's 'no_ref' moves."""
    if engine_status != 'no_ref' or value:
        return engine_status
    state = reader_state(fields, field)
    if state == NOT_LEGIBLE:
        return NOT_LEGIBLE
    if state == NOT_PRINTED:
        listed = field == 'nric' and institution_prints_no_ic(fields.get('institution') or '')
        return NOT_PRINTED if listed else NOT_ON_PAGE
    return engine_status


def institution_status(fields: dict, name_status: str, nric_status: str) -> str:
    """'shown' / 'not_legible' / Rule 1 ('not_shown' or 'untied') / ''."""
    state = reader_state(fields, 'institution')
    if state in ('text', 'logo_only'):
        return 'shown'
    if state == NOT_LEGIBLE:
        return NOT_LEGIBLE
    if state == NOT_PRINTED:
        return 'untied' if NOT_ON_PAGE in (name_status, nric_status) else 'not_shown'
    return ''


def kind_status(fields: dict) -> str:
    """Rule 2: 'not_semester_result' / 'match' / ''."""
    if wrong_document(fields):
        return 'not_semester_result'
    return 'match' if fields.get('semester_doc_kind') in SEMESTER_RIGHT_KINDS else ''


def cgpa_status(fields: dict, vision_fields=None) -> str:
    """'check_latest' for a transcript's page-1 CGPA in a file of more pages; 'read' when a CGPA was read;
    else the reader's 'not_legible' / 'not_printed'; else ''."""
    if cgpa_is_read(fields.get('cgpa')):
        return CHECK_LATEST if cgpa_from_page_1_of_many(vision_fields) else 'read'
    state = reader_state(fields, 'cgpa')
    return state if state in (NOT_LEGIBLE, NOT_PRINTED) else ''


def semester_statuses(vision_fields, fields, check: dict) -> dict:
    """``check`` (the engine's ``{name, nric, cgpa, name_status, nric_status}``) with the new read's
    statuses. An old read (no stamp) returns ``check`` itself, unchanged."""
    if not is_new_read(vision_fields):
        return check
    fields = fields if isinstance(fields, dict) else {}
    name_status = id_status('name', check['name_status'], check['name'], fields)
    nric_status = id_status('nric', check['nric_status'], check['nric'], fields)
    institution, term = fields.get('institution'), fields.get('semester_cgpa_term')
    return {**check, 'name_status': name_status, 'nric_status': nric_status,
            'institution': institution.strip() if isinstance(institution, str) else '',
            'institution_status': institution_status(fields, name_status, nric_status),
            'kind_status': kind_status(fields), 'cgpa_status': cgpa_status(fields, vision_fields),
            'cgpa_term': term.strip() if isinstance(term, str) and check.get('cgpa') else ''}
