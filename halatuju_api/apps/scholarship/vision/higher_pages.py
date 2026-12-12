"""The later pages of a higher-results PDF (Matriculation / Asasi / Diploma, and an STPM that falls to AI).

`higher_results.extract` shows Gemini page 1 only. A transcript that runs over two pages prints its LAST
cumulative CGPA on a later page (a polytechnic's "HIMPUNAN PURATA NILAIAN MATA" per semester), so page 1 alone
gives no CGPA, or an older running one. After an AI read of page 1, this module makes ONE more call, for a PDF
of two pages or more only (the `semester_read` two-call pattern: same seam, page cap, detail and stamp), and
takes from it the CGPA and its label, NOTHING else: never the name, the kind or a row. The call shows page 1
again beside the later pages, so identity and semester order are compared within one answer.

The LATEST printed cumulative wins, never the highest. A later page that prints no student is a continuation
of page 1 (a transcript's page 2 often prints no name); one that prints another student, another kind of
document or another enrolment is refused, and so are the nameless pages after it. Everything fails soft: page
1's read stands. What was read is stamped beside `capture` (``STAMP_KEY``), without a name, a number or a figure."""
import logging
import re

from .. import results_kind
from .. import vision as _v   # seams resolve on the package: one patch target reaches every caller
from .gemini_read import _WARNING_VOICE, semester_ask
from .judge import _any_field_filled
from .names import canonical_name_tokens, name_match
from .schemas import _STR, _enum
from .semester_read import MAX_PAGES, MEDIA_RESOLUTION, cgpa_text

logger = logging.getLogger(__name__)

HIGHER_PAGES_VERSION = '1.0.0'
STAMP_KEY = 'higher_pages_read'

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
    'These are the first {n} pages of ONE uploaded file, in file order. The first page is a Malaysian '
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
    '"cgpa" = the CUMULATIVE grade average on that page (CGPA / PNGK / HIMPUNAN PURATA NILAIAN MATA / HPNM). If the '
    'page prints one for several semesters, give the one of the LATEST semester that has one, even if it is lower '
    'than an earlier one. NEVER a one-semester average (GPA / PNG / PNM / PURATA NILAIAN MATA without HIMPUNAN), '
    'and never credit hours. "cgpa_label" = the exact label printed for it. "cgpa_state" says if it was read, is '
    'there but not legible, or is not printed. "semester" and "session" = the semester and the academic session '
    'that cgpa belongs to, as printed on that page.')

#: A label that says the figure is cumulative, and one that says it counts credits. A later page's figure is
#: used only under the first and never under the second.
_CUMULATIVE = re.compile(
    r'\b(?:PNGK|CGPA|CPA|HPNM|KUMULATIF|CUMULATIVE|HIMPUNAN|KESELURUHAN|OVERALL|TERKUMPUL)\b', re.I)
_CREDITS = re.compile(r'\b(?:KREDIT|CREDITS?|JAM|HOURS?|JUMLAH\s+MATA)\b', re.I)
#: A page-1 note that only says the CGPA is absent: out of date once a later page gave it.
_CGPA_ABSENT = re.compile(
    r'^(?=[^,;]*\b(?:CGPA|PNGK|cumulative)\b)(?=[^,;]*\b(?:no|not|missing|absent|without|blank)\b)'
    r'(?![^,;]*\b(?:and|but)\b)[^,;]*$', re.I)
NOT_LATEST_NOTE = 'This file has pages that could not be used, so the CGPA shown may not be the latest one.'

_ROMAN = {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5, 'VI': 6, 'VII': 7, 'VIII': 8, 'IX': 9, 'X': 10}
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
    from ..pdf_pages import pdf_page_count, pdf_page_pngs
    fields = ex.get('fields')
    if ex.get('error') or not isinstance(fields, dict) or not data or not _v._is_pdf(content_type, data):
        return ex
    in_file = pdf_page_count(data)
    if in_file <= 1 or not _any_field_filled(fields) or fields.get('results_kind_detected') == 'spm':
        return ex
    pngs = pdf_page_pngs(data, MAX_PAGES) or []
    stamp = {'version': HIGHER_PAGES_VERSION, 'pages': max(len(pngs), 1), 'pages_in_file': in_file,
             'cgpa_from': 'page_1' if _entry_text(fields, 'cgpa') else '', 'cgpa_may_not_be_latest': False,
             'refused': [], 'calls': []}
    unsure = in_file > len(pngs)
    own = []
    if len(pngs) > 1:
        answer = semester_ask(PROMPT.format(n=len(pngs)) + _WARNING_VOICE, SCHEMA,
                              [(p, 'image/png') for p in pngs], media_resolution=MEDIA_RESOLUTION)
        entries, error = _entries(answer, len(pngs))
        stamp['calls'] = [{'part': 'later_pages', 'model': str((answer or {}).get('_model') or ''), 'error': error}]
        own, stamp['refused'] = _own_pages(fields, entries) if not error else ([], [])
        unsure = unsure or bool(error) or any(
            r['why'] == 'not_answered' or _cumulative(entries[r['page']])[0] for r in stamp['refused'])
    number, entry, doubt = _latest_page(fields, own)
    out = dict(ex, fields=dict(fields))
    if entry is not None:
        had = bool(_entry_text(fields, 'cgpa'))
        out['fields']['cgpa'], out['fields']['cgpa_label'] = _cumulative(entry)
        stamp['cgpa_from'] = f'page_{number}'
        if not had:
            out['warnings'] = [w for w in ex.get('warnings') or [] if not _CGPA_ABSENT.match(str(w).strip())]
    unsure = unsure or doubt or any(_state(e, 'cgpa_state') == 'not_legible' for _, e in own)
    if unsure and _entry_text(out['fields'], 'cgpa'):
        stamp['cgpa_may_not_be_latest'] = True
        out['warnings'] = list(out.get('warnings') or []) + [NOT_LATEST_NOTE]
    out[STAMP_KEY] = stamp
    return out


def _entry_text(entry, key) -> str:
    value = entry.get(key) if isinstance(entry, dict) else ''
    return ' '.join(str(value).split()) if isinstance(value, (str, int)) else ''


def _state(entry, key) -> str:
    return _entry_text(entry, key).lower()


def _entries(answer, shown):
    """``({image number: entry}, error)``. Two entries for one page, or none at all, is no answer."""
    if not isinstance(answer, dict):
        return {}, 'no_answer'
    if answer.get('error'):
        return {}, str(answer['error'])
    out = {}
    for entry in answer.get('pages') if isinstance(answer.get('pages'), list) else []:
        number = _entry_text(entry, 'page')
        if not number.isdecimal() or not 1 <= int(number) <= shown or int(number) in out:
            return {}, 'bad_answer'
        out[int(number)] = entry
    if not out:
        return {}, 'bad_answer'
    return {n: out.get(n) for n in range(1, shown + 1)}, ''


def _cumulative(entry):
    """``(cgpa, label)`` of one page, or ``('', '')``: a CGPA's shape under a cumulative label."""
    label = _entry_text(entry, 'cgpa_label')
    value = cgpa_text(_entry_text(entry, 'cgpa'))
    if not value or _state(entry, 'cgpa_state') != 'read' or not _CUMULATIVE.search(label) or _CREDITS.search(label):
        return '', ''
    return value, label


def _own_pages(fields, entries):
    """``([(number, entry)], [{page, why}])``: page 1, then each later page that belongs to its document."""
    first = entries.get(1) or {}
    own, refused = [(1, first)], []
    names = [n for n in (_entry_text(fields, 'candidate_name'), _student(first)) if n]
    kind = str(fields.get('results_kind_detected') or '') or _kind(first)
    away = ''                               # why the last page was refused: a nameless page follows it
    for number in sorted(n for n in entries if n > 1):
        entry = entries[number]
        if entry is not None and _state(entry, 'page_kind') == 'blank':
            continue
        why = _why_not_ours(entry, first, names, kind)
        if not why and away and not _student(entry):
            why = away
        away = why
        if why:
            refused.append({'page': number, 'why': why})
        else:
            own.append((number, entry))
    return own, refused


def _why_not_ours(entry, first, names, kind) -> str:
    """Why ``entry`` is not a page of the document ``first`` opens, or ''."""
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
    if not name:                            # a continuation, unless it starts a document of its own
        return 'another_document' if _number(_entry_text(entry, 'printed_page')) == 1 else ''
    same_id = any(a and a == b for a, b in ids.values())
    if not same_id and not any(name_match(name, n) in ('match', 'partial') for n in names):
        return 'another_student'
    if ids['student_no'][0] and ids['student_no'][0] == ids['student_no'][1]:
        return ''
    return 'another_document' if any(_differs(entry, first, k) for k in ('institution', 'programme')) else ''


def _student(entry) -> str:
    """The student a page prints, or ''. The officer's name in the signature block is not the student."""
    name, officer = _entry_text(entry, 'student_name'), _entry_text(entry, 'signatory_name')
    if _state(entry, 'student_name_state') == 'not_printed':
        return ''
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
    """``(year, semester number)`` of the page's cumulative figure; 0 for what it does not print."""
    semester, session = _entry_text(entry, 'semester'), _entry_text(entry, 'session')
    year = re.search(r'\b(?:19|20)\d\d\b', f'{session} {semester}')
    return int(year.group(0)) if year else 0, _number(semester)


def _latest_page(fields, own):
    """``(page, entry, doubt)`` of the latest cumulative figure. ``entry`` None = page 1's read stands.
    Page 1's own figure replaces that read only where it gave none, or gave one under a label that is
    not cumulative."""
    label = _entry_text(fields, 'cgpa_label')
    stands = bool(cgpa_text(_entry_text(fields, 'cgpa'))) and (not label or bool(_CUMULATIVE.search(label)))
    best, doubt, term = None, False, (0, 0)
    for number, entry in own:
        printed = _term(entry)
        term = printed if any(printed) or _student(entry) else term    # a nameless page goes on from the last
        if not _cumulative(entry)[0] and not (number == 1 and stands):
            continue
        new = (number, entry, term, _number(_entry_text(entry, 'printed_page')))
        if best is None:
            best = new
            continue
        keep, unsure = _earlier_is_newer(best, new)
        doubt = doubt or unsure
        best = best if keep else new
    if best is None or (best[0] == 1 and stands):
        return 1, None, doubt
    return best[0], best[1], doubt


def _earlier_is_newer(a, b):
    """``(keep a, doubt)`` for two pages in file order. File order holds unless the pages say otherwise: both
    print a year (year, then semester, decides); or only semester numbers, or only page numbers, run
    backwards. Semester numbers that run backwards while the page numbers run on are a doubt, not an order."""
    (year_a, sem_a), (year_b, sem_b) = a[2], b[2]
    page_a, page_b = a[3], b[3]
    if year_a and year_b and (year_a != year_b or (sem_a and sem_b and sem_a != sem_b)):
        return (year_a, sem_a) > (year_b, sem_b), False
    if sem_a and sem_b and sem_a != sem_b:
        onward = bool(page_a and page_b and page_a < page_b)
        return (sem_a > sem_b and not onward), (sem_a > sem_b and onward)
    return bool(page_a and page_b and page_a > page_b), False
