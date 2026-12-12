"""The later pages of a higher-results PDF (Matriculation / Asasi / Diploma, and an STPM that falls to AI).

`higher_results.extract` shows Gemini page 1 only. A transcript that runs over two pages prints its LAST
cumulative CGPA on a later page (a polytechnic's "HIMPUNAN PURATA NILAIAN MATA" per semester), so page 1 alone
gives no CGPA, or an older running one. After an AI read of page 1, this module makes ONE more call, for a PDF
of two pages or more only (the `semester_read` two-call pattern: same seam, page cap, detail and stamp), and
takes from it the CGPA and its label, NOTHING else: never the name, the kind or a row. The call shows page 1
again beside the later pages, so identity and semester order are compared within one answer.

A file of more than `MAX_PAGES` pages is shown as page 1 and its LAST pages, where the final figure is.

The LATEST printed cumulative wins, never the highest. A later page that prints no student is a continuation
of page 1 (a transcript's page 2 often prints no name); one that prints another student, another college,
programme or kind of document is refused, and so are the nameless pages after it. A wrong CGPA is worse than an
empty one: a figure the pages do not settle never fills a CGPA page 1 did not give, and one that replaces page
1's is flagged. Everything fails soft: page 1's read stands. What was read is stamped beside `capture`
(``STAMP_KEY``), without a name, a number or a figure."""
import logging
import re
import time

from .. import results_kind
from ..cgpa_labels import CREDIT_LABEL, CUMULATIVE_LABEL, SEMESTER_LABEL, is_cumulative
from ..read_errors import is_ai_service_error
from .. import vision as _v   # seams resolve on the package: one patch target reaches every caller
from .gemini_read import _WARNING_VOICE
from .judge import _any_field_filled
from .names import canonical_name_tokens, name_match
from .schemas import _STR, _enum
from .semester_read import MAX_PAGES, MEDIA_RESOLUTION, cgpa_text

logger = logging.getLogger(__name__)

HIGHER_PAGES_VERSION = '1.1.0'
STAMP_KEY = 'higher_pages_read'
#: The call runs inside the upload request (120 s worker limit): one try per model, two tries at most. The
#: second goes to the next model of the cascade, after a short wait when the service itself failed.
TRY_TIMEOUTS_MS = (25000, 20000)
RETRY_WAIT_S = 1.0
_NOT_SHOWN = 'after_pages_not_shown'

_PAGE = {
    'page': _STR, 'page_kind': _enum(('results', 'other', 'blank')), 'title': _STR, 'institution': _STR,
    'programme': _STR, 'student_name': _STR, 'student_name_state': _enum(('read', 'not_legible', 'not_printed')),
    'nric': _STR, 'student_no': _STR, 'signatory_name': _STR, 'printed_page': _STR, 'cgpa': _STR,
    'cgpa_label': _STR, 'cgpa_state': _enum(('read', 'not_legible', 'not_printed')), 'semester': _STR, 'session': _STR,
}
SCHEMA = {
    'type': 'object',
    'properties': {'pages': {'type': 'array', 'items': {
        'type': 'object', 'properties': _PAGE, 'required': list(_PAGE)}}},
    'required': ['pages'],
}

PROMPT = (
    'These images are {which} of ONE uploaded file, in file order. The first page is a Malaysian '
    'pre-university, diploma or degree results document. Pages of another document, or of another person, may be '
    'mixed in. Answer "pages" with exactly one entry per image, in order. For every entry report ONLY what is '
    'printed on THAT page: never carry a value over from another page, never work one out. Leave a value empty '
    'when that page does not print it.\n'
    '"page" = the image number, 1 for the first. "page_kind" = "results" for a page of an academic transcript or '
    'results statement (also a continuation page that prints only the last totals), "blank" for an empty page, '
    '"other" for anything else (an offer letter, an SPM slip, an IC, a certificate without marks, a receipt).\n'
    '"title", "institution", "programme" = as printed on that page. "student_name" = the student the page is about, '
    'only if that page prints it; NEVER the officer, registrar or director who signs; '
    '"student_name_state" says if it was read, is there but not legible, or is not printed. "nric" and '
    '"student_no" = the student\'s IC number and matric / registration number. "signatory_name" = the name printed '
    'in the signature block. "printed_page" = the page number printed on the page ("2" for "Page 2 of 3").\n'
    '"cgpa" = the CUMULATIVE grade average on that page (CGPA / PNGK / HIMPUNAN PURATA NILAIAN MATA / HPNM) the student REACHED. If the '
    'page prints one for several semesters, give the one of the LATEST semester that has one, even if it is lower '
    'than an earlier one. NEVER a one-semester average (GPA / PNG / PNM / PURATA NILAIAN MATA without HIMPUNAN), '
    'never credit hours, and never a minimum, a pass mark, a requirement, a target or a predicted figure. "cgpa_label" = the exact label printed for it. "cgpa_state" says if it was read, is '
    'there but not legible, or is not printed. "semester" and "session" = the semester and the academic session '
    'that cgpa belongs to, as printed on that page.')

#: A page-1 note that only says the CGPA is absent: out of date once a later page gave it.
_CGPA_ABSENT = re.compile(
    r'^(?=[^,;]*\b(?:CGPA|PNGK|cumulative)\b)(?=[^,;]*\b(?:no|not|missing|absent|without|blank)\b)'
    r'(?![^,;]*\b(?:and|but)\b)[^,;]*$', re.I)
NOT_LATEST_NOTE = ('The later pages of this file do not settle which CGPA is the latest, so the CGPA shown may not '
                   'be the latest one.')
LEFT_EMPTY_NOTE = ('No CGPA was taken from the later pages of this file, because they could not be read with '
                   'certainty. Please look for the CGPA on those pages.')

_ROMAN = {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5, 'VI': 6, 'VII': 7, 'VIII': 8, 'IX': 9, 'X': 10}
_STUDY_YEAR = re.compile(r'\b(?:TAHUN|YEAR)\s*(\d(?!\d)|VI|IV|V|III|II|I)\b', re.I)
_NUMBER = re.compile(r'(?<!\d)(\d{1,2})(?!\d)|\b(VIII|VII|VI|IV|IX|III|II|I|V|X)\b')


def add_later_pages(ex, data, content_type):
    """``ex`` (page 1's AI read) with the latest cumulative CGPA its later pages print. The same object,
    untouched, for a photo, a one-page file, a file that cannot be opened and a failed read. Never raises."""
    try:
        return _add_later_pages(ex, data, content_type)
    except Exception:
        logger.warning('higher_pages: later pages not read; page 1 stands', exc_info=True)
        return ex


def _add_later_pages(ex, data, content_type):
    from ..pdf_pages import pdf_page_count
    fields = ex.get('fields')
    if ex.get('error') or not isinstance(fields, dict) or not data or not _v._is_pdf(content_type, data):
        return ex
    in_file = pdf_page_count(data)
    if in_file <= 1 or not _any_field_filled(fields) or fields.get('results_kind_detected') == 'spm':
        return ex
    pages = _shown_pages(in_file)
    pngs = _page_pngs(data, pages, in_file)
    unsure, pages = len(pngs) < len(pages), pages[:len(pngs)]
    stamp = {'version': HIGHER_PAGES_VERSION, 'pages': max(len(pngs), 1), 'pages_in_file': in_file,
             'cgpa_from': '', 'cgpa_may_not_be_latest': False, 'refused': [], 'calls': []}
    own = []
    if len(pngs) > 1:
        entries, stamp['calls'] = _ask(pngs, pages, in_file)
        own, stamp['refused'], muddled = _own_pages(fields, entries) if entries else ([], [], True)
        unsure = unsure or muddled or any(
            r['why'] == 'not_answered' or _cumulative(entries[r['page']])[0] or _unclear(entries[r['page']])
            for r in stamp['refused'])
    number, entry, stands, doubt = _latest_page(fields, own)
    unsure = (unsure or doubt or (number == 1 and in_file > MAX_PAGES)      # the hidden pages may hold a later one
              or any(_state(e, 'cgpa_state') == 'not_legible' or (n > 1 and _unclear(e)) for n, e in own))
    if unsure and not stands:
        entry = None                         # page 1 gave no cumulative figure: an unsure one never fills it
    out = dict(ex, fields=dict(fields), warnings=list(ex.get('warnings') or []))
    if entry is not None:
        if not _entry_text(fields, 'cgpa'):
            out['warnings'] = _without_notes(out['warnings'])
        out['fields']['cgpa'], out['fields']['cgpa_label'] = _cumulative(entry)
    if _entry_text(out['fields'], 'cgpa'):
        stamp['cgpa_from'] = f'page_{number if entry is not None else 1}'
        stamp['cgpa_may_not_be_latest'] = unsure
    if unsure:
        out['warnings'].append(NOT_LATEST_NOTE if stamp['cgpa_from'] else LEFT_EMPTY_NOTE)
    out[STAMP_KEY] = stamp
    return out


def keep_later_cgpa(doc, prior, result):
    """A re-read of the SAME file whose later pages could not be read keeps the CGPA a later page gave before
    (page 1's older figure, or nothing, is no better read). ``result`` is changed in place: the CGPA, its label,
    its note and the stamp, with the failed calls. A call that answered always stands."""
    old, fields = prior.get(STAMP_KEY), result.get('fields')
    if doc.doc_type != 'higher_results' or not isinstance(old, dict) or not isinstance(fields, dict):
        return
    stored, new = prior.get('fields') or {}, result.get(STAMP_KEY) or {}
    if (not re.fullmatch(r'page_(?!1$)\d+', str(old.get('cgpa_from') or '')) or not _entry_text(stored, 'cgpa')
            or result.get('error') or result.get('capture') != 'ai' or fields.get('results_kind_detected') == 'spm'):
        return
    calls = new.get('calls') or []
    if calls and not calls[-1].get('error') and new.get('pages', 0) >= old.get('pages', 0):
        return
    fields['cgpa'], fields['cgpa_label'] = stored['cgpa'], stored.get('cgpa_label') or ''
    result['warnings'] = _without_notes(result.get('warnings') or []) + (
        [NOT_LATEST_NOTE] if old.get('cgpa_may_not_be_latest') else [])
    result[STAMP_KEY] = {**old, 'calls': calls, 'kept_from_earlier_read': True}


def _without_notes(warnings) -> list:
    """``warnings`` without this module's own notes and without a note that the CGPA is absent."""
    return [w for w in warnings
            if w not in (NOT_LATEST_NOTE, LEFT_EMPTY_NOTE) and not _CGPA_ABSENT.match(str(w).strip())]


def _shown_pages(in_file) -> list:
    """The file pages the call shows: all of them, or page 1 and the last ones of a file over `MAX_PAGES`."""
    if in_file <= MAX_PAGES:
        return list(range(1, in_file + 1))
    return [1, *range(in_file - MAX_PAGES + 2, in_file + 1)]


def _page_pngs(data, pages, in_file) -> list:
    """The PNGs of the file ``pages``, in order, ending at the first page that fails."""
    from .. import pdf_pages
    if len(pages) == in_file:
        return pdf_pages.pdf_page_pngs(data, MAX_PAGES) or []
    picked = [p - 1 for p in pages]
    route = pdf_pages._checked(data, lambda n: picked)
    return pdf_pages._render(route.source, picked, route.count, route.account) if route.count == in_file else []


def _ask(pngs, pages, in_file):
    """``({file page: entry}, [a stamp entry per try])``; no entries when no try gave a usable answer."""
    from ..profile_engine import MODEL_CASCADE
    last = len(pages) - 1
    which = (f'the first {len(pages)} pages' if pages[-1] == len(pages)
             else f'page 1 and the last {last} pages' if pages[-1] == in_file else f'page 1 and {last} later pages')
    prompt, calls, entries = PROMPT.format(which=which) + _WARNING_VOICE, [], {}
    for model, limit in zip(MODEL_CASCADE, TRY_TIMEOUTS_MS):
        answer = _v._call_gemini_json(prompt, SCHEMA, images=[(p, 'image/png') for p in pngs], with_model=True,
                                      media_resolution=MEDIA_RESOLUTION, models=[model], timeout_ms=limit)
        entries, error = _entries(answer, pages)
        calls.append({'part': 'later_pages', 'model': _entry_text(answer, '_model'), 'error': error})
        if error not in ('service_error', 'document_error') or _never_called(answer):
            break
        if error == 'service_error' and len(calls) < len(TRY_TIMEOUTS_MS):
            time.sleep(RETRY_WAIT_S)
    return entries, calls


def _never_called(answer) -> bool:
    """No key or no client library: a second try cannot help."""
    return _entry_text(answer, '_error').startswith('AI ')


def _entry_text(entry, key) -> str:
    value = entry.get(key) if isinstance(entry, dict) else ''
    return ' '.join(str(value).split()) if isinstance(value, (str, int)) else ''


def _state(entry, key) -> str:
    return _entry_text(entry, key).lower()


def _entries(answer, pages):
    """``({file page: entry}, error)`` of an answer that numbers its images 1, 2, … Two entries for one image,
    or none at all, is no answer. The error is a short code, never the provider's own words."""
    if not isinstance(answer, dict):
        return {}, 'no_answer'
    if answer.get('_error'):
        return {}, 'service_error' if is_ai_service_error(str(answer['_error'])) else 'document_error'
    out = {}
    for entry in answer.get('pages') if isinstance(answer.get('pages'), list) else []:
        number = _entry_text(entry, 'page')
        if not number.isdecimal() or not 1 <= int(number) <= len(pages) or int(number) in out:
            return {}, 'bad_answer'
        out[int(number)] = entry
    if not out:
        return {}, 'bad_answer'
    return {p: out.get(n) for n, p in enumerate(pages, 1)}, ''


def _cumulative(entry):
    """``(cgpa, label)`` of one page, or ``('', '')``: a CGPA's shape under a label that names the
    student's own cumulative average (`cgpa_labels`)."""
    label = _entry_text(entry, 'cgpa_label')
    value = cgpa_text(_entry_text(entry, 'cgpa'))
    if not value or _state(entry, 'cgpa_state') != 'read' or not is_cumulative(label):
        return '', ''
    return value, label


def _unclear(entry) -> bool:
    """The page shows a CGPA-shaped figure that was not used and that its label does not clearly make a
    semester average: it may be the figure we want, or stand in the place of it."""
    label = _entry_text(entry, 'cgpa_label')
    return bool(cgpa_text(_entry_text(entry, 'cgpa'))) and not _cumulative(entry)[0] and (
        CUMULATIVE_LABEL.search(label) or not SEMESTER_LABEL.search(label)) and not CREDIT_LABEL.search(label)


def _same_person(a, b) -> bool:
    return name_match(a, b) in ('match', 'partial')


def _own_pages(fields, entries):
    """``([(page, entry)], [{page, why}], muddled)``: page 1, then each later page that belongs to its document.
    The stored name decides whose it is; the second call's own reading of page 1 counts only when there is none.
    Muddled = that reading is missing or names somebody else, so page 1's numbers prove nothing."""
    first = entries.get(1) or {}
    own, refused = [(1, first)], []
    stored, printed = _entry_text(fields, 'candidate_name'), _student(first)
    wrong_first = bool(stored and printed) and not _same_person(stored, printed)
    known = {} if wrong_first else {**first, 'institution': _entry_text(first, 'institution')
                                    or _entry_text(fields, 'institution')}
    kind = str(fields.get('results_kind_detected') or '') or _kind(known)
    away = 'another_student' if wrong_first else ''     # why a nameless page cannot simply go on from the last
    before = 1
    for number in sorted(n for n in entries if n > 1):
        entry = entries[number]
        if number > before + 1:
            away = away or _NOT_SHOWN
        before = number
        if entry is not None and _state(entry, 'page_kind') == 'blank':
            continue
        why = _why_not_ours(entry, known, stored or printed, kind)
        if not why and away and not _student(entry) and not (away == _NOT_SHOWN and _linked(number, entry, known)):
            why = away
        away = why
        if why:
            refused.append({'page': number, 'why': why})
        else:
            own.append((number, entry))
    return own, refused, wrong_first or entries.get(1) is None


def _linked(number, entry, first) -> bool:
    """A nameless page after pages that were not shown goes on from page 1: it prints page 1's IC or student
    number, or the page number it must have if the file is one document."""
    if any(_id_key(entry, k) and _id_key(entry, k) == _id_key(first, k) for k in ('nric', 'student_no')):
        return True
    printed, start = _number(_entry_text(entry, 'printed_page')), _number(_entry_text(first, 'printed_page')) or 1
    return bool(printed) and printed - start == number - 1


def _why_not_ours(entry, first, student, kind) -> str:
    """Why ``entry`` is not a page of the document ``first`` opens, ``student``'s, or ''."""
    if entry is None:
        return 'not_answered'
    if _state(entry, 'page_kind') != 'results':
        return 'another_document'
    other = _kind(entry)
    if other == 'spm' or (other and kind and other != kind):
        return 'another_document'
    ids = {k: (_id_key(entry, k), _id_key(first, k)) for k in ('nric', 'student_no')}
    if any(a and b and a != b for a, b in ids.values()):
        return 'another_student'
    if _state(entry, 'student_name_state') == 'not_legible':
        return 'name_not_legible'
    name = _student(entry)
    if name and not any(a and a == b for a, b in ids.values()) and not (student and _same_person(name, student)):
        return 'another_student'
    if not name and _number(_entry_text(entry, 'printed_page')) == 1:
        return 'another_document'           # a continuation never starts a document of its own
    if ids['student_no'][0] and ids['student_no'][0] == ids['student_no'][1]:
        return ''
    return 'another_document' if any(_differs(entry, first, k) for k in ('institution', 'programme')) else ''


def _student(entry) -> str:
    """The student a page prints, or ''. A name counts whatever its state says. The officer's name in the
    signature block is not the student."""
    name, officer = _entry_text(entry, 'student_name'), _entry_text(entry, 'signatory_name')
    if name and officer and canonical_name_tokens(name) == canonical_name_tokens(officer):
        return ''
    return name


def _kind(entry) -> str:
    return results_kind.detect(' '.join(_entry_text(entry, k) for k in ('title', 'programme', 'institution')))


def _id_key(entry, key) -> str:
    return re.sub(r'[^A-Z0-9]', '', _entry_text(entry, key).upper())


def _differs(entry, first, key) -> bool:
    a, b = (set(re.findall(r'[A-Z0-9]+', _entry_text(e, key).upper())) for e in (entry, first))
    return bool(a and b) and not (a <= b or b <= a)


def _number(text) -> int:
    """The first small whole number in ``text`` (digits, or a Roman numeral I to X), else 0."""
    m = _NUMBER.search(re.sub(r'\b(?:19|20)\d\d\b(?:\s*/\s*\d{2,4})?', ' ', text.upper()))
    if not m:
        return 0
    return int(m.group(1)) if m.group(1) else _ROMAN[m.group(2)]


def _term(entry):
    """``(year, semester number, year of study)`` of the page's cumulative figure; 0 for what it does not print."""
    semester, session = _entry_text(entry, 'semester'), _entry_text(entry, 'session')
    year = re.search(r'\b(?:19|20)\d\d\b', f'{session} {semester}')
    study = _STUDY_YEAR.search(f'{semester} {session}')
    return int(year.group(0)) if year else 0, _number(semester), _number(study.group(1)) if study else 0


def _latest_page(fields, own):
    """``(page, entry, stands, doubt)`` of the latest cumulative figure. ``stands`` = page 1's read gave a
    cumulative figure; ``entry`` None = no page replaces that read. Page 1's own figure replaces it only where
    it gave none, or gave one under a label that is not cumulative."""
    label, first = _entry_text(fields, 'cgpa_label'), cgpa_text(_entry_text(fields, 'cgpa'))
    stands = bool(first) and (not label or is_cumulative(label))
    best, doubt, term, seen = None, False, (0, 0, 0), []
    for number, entry in own:
        printed = _term(entry)
        term = printed if any(printed) or _student(entry) else term    # a nameless page goes on from the last
        figure = float((first if number == 1 and stands else _cumulative(entry)[0]) or 0)
        if not figure:
            continue
        new = (number, entry, term, _number(_entry_text(entry, 'printed_page')), figure)
        # an earlier page's figure again, after a different one: that page may be in the file twice
        again = best is not None and figure != best[4] and any(
            f == figure and not any(a and b and a != b for a, b in zip(t, printed)) for f, t in seen)
        seen.append((figure, printed))
        if best is None:
            best = new
            continue
        keep, unsure = _earlier_is_newer(best, new)
        doubt = doubt or unsure or (again and not keep)
        best = best if keep else new
    if best is None or (best[0] == 1 and stands):
        second = _cumulative(own[0][1])[0] if own else ''
        return 1, None, stands, doubt or bool(stands and second and float(second) != float(first))
    return best[0], best[1], stands, doubt


def _earlier_is_newer(a, b):
    """``(keep a, doubt)`` for two pages in file order. File order holds unless the pages say otherwise: both
    print a year (year, then semester, decides); or only semester numbers, or only page numbers, run
    backwards. Semester numbers that run backwards are always a doubt: they begin again each year of study,
    and while the page numbers run on they do not even change the order."""
    (year_a, sem_a, study_a), (year_b, sem_b, study_b) = a[2], b[2]
    page_a, page_b = a[3], b[3]
    if year_a and year_b and (year_a != year_b or (sem_a and sem_b and sem_a != sem_b)):
        return (year_a, sem_a) > (year_b, sem_b), False
    back = bool(study_a and study_b and study_a > study_b)       # the year of study runs backwards
    if sem_a and sem_b and sem_a != sem_b:
        onward = bool(page_a and page_b and page_a < page_b)
        return (sem_a > sem_b and not onward), sem_a > sem_b or back
    return bool(page_a and page_b and page_a > page_b), back
