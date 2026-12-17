"""The later pages of a higher-results PDF (Matriculation / Asasi / Diploma, and an STPM that falls to AI).

`higher_results.extract` shows Gemini page 1 only. A transcript that runs over two pages prints its LAST
cumulative CGPA on a later page (a polytechnic's "HIMPUNAN PURATA NILAIAN MATA" per semester), so page 1 alone
gives no CGPA, or an older running one. After an AI read of page 1, this module makes ONE more call, for a PDF
of two pages or more only (the `semester_read` two-call pattern: same seam, page cap, detail and stamp), and
takes from it the CGPA and its label, NOTHING else: never the name, the kind or a row. The call shows page 1
again beside the later pages, so identity and semester order are compared within one answer.

A file of more than `MAX_PAGES` pages is shown as page 1 and its LAST pages, where the final figure is.

The LATEST printed cumulative wins, never the highest. A later page that prints no student is a continuation
of page 1 (a transcript's page 2 often prints no name).

THE SAFE RULE (review round 2). A figure of the second call is stored only when it is proved clean: `_doubts`
is the one list of conditions, and it names each one that fails. With any doubt the CGPA stays exactly what
page 1's read gave (its figure, or nothing) and the read is flagged, so this module is never worse than no
second call. The one exception: a figure an earlier run proved and stored for the same file is kept
(`keep_later_cgpa`). Everything fails soft. What was read is stamped beside `capture` (``STAMP_KEY``), without
a name, a number or a figure."""
import logging
import re
import time
from typing import NamedTuple

from .. import results_kind
from ..cgpa_labels import printed_label_kind
from ..read_errors import is_ai_service_error
from .. import vision as _v   # seams resolve on the package: one patch target reaches every caller
from .gemini_read import _WARNING_VOICE
from .higher_page_order import Term, contradicts, is_after, page_number, term
from .judge import _any_field_filled
from .names import name_match
from .schemas import _STR, _enum
from .semester_read import MAX_PAGES, MEDIA_RESOLUTION, cgpa_text

logger = logging.getLogger(__name__)

HIGHER_PAGES_VERSION = '1.3.0'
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

#: Words a later page adds to its title to say it goes on from the page before.
_GOES_ON = frozenset('SAMBUNGAN SAMB CONTINUED CONTINUATION CONT'.split())


def add_later_pages(ex, data, content_type, profile_ic=''):
    """``ex`` (page 1's AI read) with the latest cumulative CGPA its later pages print. The same object,
    untouched, for a photo, a one-page file and a failed read. Never raises. ``profile_ic`` = the student's
    VERIFIED IC or '' (`_own_pages`)."""
    from ..pdf_pages import pdf_page_count
    fields = ex.get('fields')
    if ex.get('error') or not isinstance(fields, dict) or not data or not _v._is_pdf(content_type, data):
        return ex
    in_file = pdf_page_count(data)
    if in_file == 1 or not _any_field_filled(fields) or fields.get('results_kind_detected') == 'spm':
        return ex
    if not in_file:         # page 1 was read, so the file opens: the count failed, and there may be more pages
        return _later_pages_result(ex, fields, _later_pages_stamp(0, doubts=['pages_not_counted']))
    try:
        return _add_later_pages(ex, fields, data, in_file, profile_ic)
    except Exception:
        logger.warning('higher_pages: later pages not read; page 1 stands', exc_info=True)
        return _later_pages_result(ex, fields, _later_pages_stamp(in_file, doubts=['failed']))


def _later_pages_stamp(in_file, **over) -> dict:
    return {'version': HIGHER_PAGES_VERSION, 'pages': 1, 'pages_in_file': in_file, 'cgpa_from': '', 'cgpa_by': '',
            'cgpa_may_not_be_latest': False, 'doubts': [], 'refused': [], 'calls': [], **over}


def _add_later_pages(ex, fields, data, in_file, profile_ic=''):
    pages = _shown_pages(in_file)
    pngs = _page_pngs(data, pages, in_file)
    unsure, pages = len(pngs) < len(pages), pages[:len(pngs)]
    stamp = _later_pages_stamp(in_file, pages=max(len(pngs), 1))
    entries = {}
    if len(pngs) > 1:
        entries, stamp['calls'] = _ask(pngs, pages, in_file)
    read = _own_pages(fields, entries, profile_ic)
    stamp['refused'] = [{'page': p.number, 'why': p.why, 'field': p.field} for p in read if p.number > 1 and p.why]
    chosen = next((p for p in reversed(read) if p.clean and not p.why), None)
    first = _page_1_figure(fields)
    if chosen and chosen.number == 1 and first.clean and first.figure == chosen.figure:
        chosen = None                                   # page 1's own read already says it
    stamp['doubts'] = _doubts(first, chosen, read, all_shown=in_file <= MAX_PAGES, all_drawn=not unsure)
    return _later_pages_result(ex, fields, stamp, chosen)


def _later_pages_result(ex, fields, stamp, chosen=None) -> dict:
    """``ex`` with ``chosen``'s figure when the stamp holds no doubt; else with page 1's own, flagged if in doubt."""
    out = dict(ex, fields=dict(fields), warnings=list(ex.get('warnings') or []))
    doubts = stamp['doubts']
    if chosen and not doubts:
        if not _entry_text(fields, 'cgpa'):
            out['warnings'] = _without_notes(out['warnings'])
        out['fields']['cgpa'], out['fields']['cgpa_label'] = chosen.value, _entry_text(chosen.entry, 'cgpa_label')
        stamp.update(cgpa_from=f'page_{chosen.number}', cgpa_by='later_pages')
    elif _entry_text(fields, 'cgpa'):
        stamp.update(cgpa_from='page_1', cgpa_by='first_read', cgpa_may_not_be_latest=bool(doubts))
    if doubts:
        out['warnings'].append(NOT_LATEST_NOTE if stamp['cgpa_from'] else LEFT_EMPTY_NOTE)
    out[STAMP_KEY] = stamp
    return out


class _Page(NamedTuple):
    """One page of the second call's answer. ``why`` = why it is not a page of our document ('' = it is).
    ``clean`` = it prints one CGPA under a label that names the student's own cumulative average. ``silent`` = it
    prints no cumulative figure at all. Neither = a figure is there that cannot be used; ``figure`` is its number
    when that much is readable, else None. ``field`` = the NAME of the field that refused it (never its value)."""
    number: int
    entry: dict
    why: str
    value: str
    figure: object
    clean: bool
    silent: bool
    term: Term
    field: str = ''


def _page(number, entry, why='') -> _Page:
    if not isinstance(entry, dict):
        return _Page(number, {}, why or 'not_answered', '', None, False, False, Term())
    text, label, state = (_entry_text(entry, k) for k in ('cgpa', 'cgpa_label', 'cgpa_state'))
    kind, state = printed_label_kind(label), state.lower()
    value = cgpa_text(text) if re.search(r'[.,]', text.split('/')[0]) else ''    # "3" may be a cut-off 3.10
    figure = float(value) if value and state == 'read' else None
    if not text:
        silent = state == 'not_printed' and (not label or kind in ('semester', 'credits'))
    else:       # a credit total has two digits or more: "3.39" beside "JAM KREDIT" may be the CGPA
        silent = state == 'read' and (
            kind == 'semester' or (kind == 'credits' and bool(re.fullmatch(r'1?\d\d(?:[.,]\d\d?)?', text))))
    return _Page(number, entry, why, value, figure, figure is not None and kind == 'cumulative', silent,
                 term(*(_entry_text(entry, k) for k in ('semester', 'session', 'printed_page'))))


def _page_1_figure(fields) -> _Page:
    """Page 1's own read (the first call, the one live stores), in the same shape."""
    text = _entry_text(fields, 'cgpa')
    return _page(1, {'cgpa': text, 'cgpa_label': _entry_text(fields, 'cgpa_label'),
                     'cgpa_state': 'read' if text else 'not_printed'})


def _doubts(first, chosen, read, *, all_shown, all_drawn) -> list:
    """Every condition the CGPA about to be stored does NOT meet, by name; [] = it is proved clean.
    ``first`` = page 1's own read; ``chosen`` = the last clean figure of the second call that would replace it
    (None = page 1's read stands); ``read`` = the second call's pages. The label, the value, the person, the
    programme and the institution of ``chosen`` are conditions of `_page` and `_why_not_ours`: a figure that
    fails one is never chosen, and is then a doubt here like any other figure that could not be used."""
    second = next((p for p in read if p.number == 1), None)
    if second is None or second.why:
        return ['page_1_not_settled']                   # no answer, or not the page 1 we know: nothing is proved
    out = []
    if any(p.why == 'not_answered' for p in read):
        out.append('page_not_answered')                 # the images may be numbered wrongly too
    figure, number = (chosen.figure, chosen.number) if chosen else (first.figure, 1)
    if not all_drawn:
        out.append('pages_not_drawn')
    if number == 1 and not all_shown:
        out.append('pages_not_shown')
    if any(not p.silent and not (p.clean and p.figure == figure) for p in read if p.number > number):
        out.append('later_figure_not_used')
    if number == 1:
        # the two reads of page 1 must give one figure, and the second must name it as cumulative
        if first.silent and second.silent:
            if _entry_text(first.entry, 'cgpa'):
                out.append('page_1_figure_not_clear')   # live stores one semester's average here
        elif second.figure is None or (not first.silent and first.figure != second.figure):
            out.append('page_1_read_two_ways')
        elif not second.clean:
            out.append('page_1_figure_not_clear')
        return out
    if first.figure == figure and not second.silent and second.figure != figure:
        out.append('page_1_read_two_ways')              # the answer may have swapped its pages
    own = [p for p in read if not p.why]
    if any(contradicts(a.term, b.term, False) for i, a in enumerate(own) for b in own[i + 1:]):
        out.append('order')                             # the file is not in order, so its last page proves nothing
    seen = False                                        # was this very figure printed on an earlier page?
    before = [p for p in read if p.number < number and (not p.why or not p.silent)]
    for page in before:
        figures = {p.figure for p in ((page, first) if page.number == 1 else (page,)) if not p.silent}
        if figures == {figure}:
            seen = True
            continue
        if contradicts(page.term, chosen.term, bool(figures)):
            out.append('order')
        if seen and figures and not is_after(page.term, chosen.term):
            out.append('figure_comes_back')             # an earlier page may be in the file twice
    return list(dict.fromkeys(out))


def keep_later_cgpa(doc, prior, result):
    """A re-read of the SAME file keeps the CGPA the second call proved and stored before, unless the new second
    call proves one itself, on that page or a later one. ``result`` is changed in place: the CGPA, its label, its
    note and the stamp, with the new calls. The kept figure is flagged when the new call did answer for its page
    and did not confirm it, or when the file now reads as another person's; a failed call (no answer, or none for
    that page) says nothing against it. Under newer rules an answer for that page always stands: a re-read is
    how a wrong figure is put right."""
    old, fields = prior.get(STAMP_KEY), result.get('fields')
    if doc.doc_type != 'higher_results' or not isinstance(old, dict) or not isinstance(fields, dict):
        return
    stored, new = prior.get('fields') or {}, result.get(STAMP_KEY) or {}
    source = _source_page(old)
    if (old.get('cgpa_by') != 'later_pages' or not source or not _entry_text(stored, 'cgpa') or result.get('error')
            or result.get('capture') != 'ai' or fields.get('results_kind_detected') == 'spm'):
        return
    if new and not new.get('doubts') and _source_page(new) >= source:
        return
    calls = new.get('calls') or []
    answered = bool(calls) and not calls[-1].get('error') and new.get('pages', 0) >= old.get('pages', 0) and not any(
        r.get('why') == 'not_answered' and r.get('page') == source for r in new.get('refused') or [])
    if answered and old.get('version') != HIGHER_PAGES_VERSION:
        return
    names = [_entry_text(f, 'candidate_name') for f in (stored, fields)]
    unsure = bool(old.get('cgpa_may_not_be_latest')) or answered or (any(names) and name_match(*names) != 'match')
    fields['cgpa'], fields['cgpa_label'] = stored['cgpa'], stored.get('cgpa_label') or ''
    result['warnings'] = _without_notes(result.get('warnings') or []) + ([NOT_LATEST_NOTE] if unsure else [])
    result[STAMP_KEY] = {**old, 'calls': calls, 'cgpa_may_not_be_latest': unsure, 'kept_from_earlier_read': True}


def _source_page(stamp) -> int:
    m = re.fullmatch(r'page_(\d+)', str(stamp.get('cgpa_from') or ''))
    return int(m.group(1)) if m else 0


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
        if error != 'service_error' or _never_called(answer):
            break                            # a document the model refuses is refused again: no second paid try
        if len(calls) < len(TRY_TIMEOUTS_MS):
            time.sleep(RETRY_WAIT_S)
    return entries, calls


def _never_called(answer) -> bool:
    """No key or no client library: a second try cannot help."""
    return _entry_text(answer, '_error').startswith('AI ')


def _entry_text(entry, key) -> str:
    """The text of one answer, in one line. A value of another type is its own text, never "nothing printed"."""
    value = entry.get(key) if isinstance(entry, dict) else None
    return '' if value is None else ' '.join(str(value).split())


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


def _own_pages(fields, entries, profile_ic='') -> list:
    """The `_Page` of every page the call answered for, page 1 first. The stored name decides whose document it
    is; the second call's own reading of page 1 counts only when there is none. TD-1456: ``profile_ic`` (the
    student's VERIFIED IC, or '') stands in for page 1's IC ONLY when page 1 prints none: a later page that prints
    it goes on from page 1, one that prints another IC is another student's. It vouches for the IC alone: a name
    that differs still refuses, and so does a student number, institution, programme or title page 1 lacks."""
    if not entries:
        return []
    first = entries.get(1)
    stored, printed = _entry_text(fields, 'candidate_name'), _entry_text(first, 'student_name')
    student = stored or printed
    known = {**(first or {}), 'stored_institution': fields.get('institution'), 'stored_title': fields.get('exam')}
    if _id_text({'nric': profile_ic}, 'nric') and not _id_text(first, 'nric'):
        known['profile_nric'] = profile_ic
    kind = str(fields.get('results_kind_detected') or '') or _kind(known)
    away, away_field = '', ''                           # why a nameless page cannot simply go on from the last
    if printed and not _same_person(printed, student):
        away, away_field = 'another_student', 'student_name'
    elif first is None or _state(first, 'page_kind') != 'results':
        away, away_field = 'page_1_not_settled', 'page_kind'
    out, before = [_page(1, first, away)], 1
    for number in sorted(n for n in entries if n > 1):
        entry = entries[number]
        if number > before + 1 and not away:
            away, away_field = _NOT_SHOWN, ''
        before = number
        page = _page(number, entry)
        if entry is not None and _state(entry, 'page_kind') == 'blank' and page.silent:
            continue
        why, field = _why_not_ours(entry, known, student, kind)
        if not why:
            why = _page_number_does_not_fit(number, entry, known)
            field = 'printed_page' if why else ''
        if not why and away and not _entry_text(entry, 'student_name') and not (
                away == _NOT_SHOWN and _linked(number, entry, known)):
            why, field = away, away_field
        away, away_field = why, field
        out.append(page._replace(why=why, field=field))
    return out


def _linked(number, entry, first) -> bool:
    """A nameless page after pages that were not shown goes on from page 1: it prints page 1's IC or student
    number, or the page number it must have if the file is one document."""
    if any(_id_text(entry, k) and _id_text(entry, k) == _id_text(first, k) for k in ('nric', 'student_no')):
        return True
    printed, start = (page_number(_entry_text(e, 'printed_page'))[0] for e in (entry, first))
    return bool(printed) and printed - (start or 1) == number - 1


def _page_number_does_not_fit(number, entry, first) -> str:
    """A nameless page is a continuation only while its printed number fits: never a first page, and never
    further on than its place in the file (then the pages between are somewhere else, and so may its student be)."""
    printed, start = (page_number(_entry_text(e, 'printed_page'))[0] for e in (entry, first))
    if _entry_text(entry, 'student_name') or not printed:
        return ''
    if printed == 1:
        return 'another_document'
    return 'nothing_to_compare' if printed - (start or 1) > number - 1 else ''


def _why_not_ours(entry, first, student, kind) -> tuple:
    """``(why, field)``: why ``entry`` is not proved to be a page of ``student``'s document, the one ``first``
    opens, and the NAME of the field that shows it; ``('', '')`` when it is. Every name, number, title,
    institution and programme the page prints must be the one page 1 prints. A matching number never excuses
    another name, and the officer's name read as the student's is another name."""
    if entry is None:
        return 'not_answered', ''
    if _state(entry, 'page_kind') != 'results':
        return 'another_document', 'page_kind'
    other = _kind(entry)
    if other == 'spm' or (other and kind and other != kind):
        return 'another_document', 'kind'
    ids = [(k, _id_text(entry, k), _id_text(first, k) or _id_text(first, f'profile_{k}'))
           for k in ('nric', 'student_no')]
    differs = next((k for k, a, b in ids if a and b and a != b), '')
    if differs:
        return 'another_student', differs
    name = _entry_text(entry, 'student_name')
    if _state(entry, 'student_name_state') != ('read' if name else 'not_printed') and not (
            name and _state(entry, 'student_name_state') == 'not_printed'):
        return 'name_not_legible', 'student_name'
    if not student:
        return ('another_student' if name else 'nothing_to_compare'), 'student_name'
    if name and not _same_person(name, student):
        return 'another_student', 'student_name'
    unmatched = next((k for k, a, b in ids if a and not b), '')
    if unmatched and not any(a and a == _id_text(first, k) for k, a, _b in ids):    # page 1's own, never the profile's
        return 'nothing_to_compare', unmatched
    for key, stored in (('institution', 'stored_institution'), ('programme', ''), ('title', 'stored_title')):
        printed, known = _id_text(entry, key), [k for k in (_id_text(first, key), _id_text(first, stored)) if k]
        if printed and not known:
            return 'nothing_to_compare', key
        if printed and printed not in known and not (key == 'title' and _shorter_title(entry, first)):
            return 'another_document', key
    return '', ''


def _shorter_title(entry, first) -> bool:
    """A continuation may repeat page 1's title in fewer words, or with "SAMBUNGAN"; it never adds to it."""
    words = set(re.findall(r'\w+', _entry_text(entry, 'title').upper())) - _GOES_ON
    return any(words <= set(re.findall(r'\w+', _entry_text(first, k).upper())) for k in ('title', 'stored_title'))


def _same_person(a, b) -> bool:
    """The whole name, not a part of it: a father's name alone fits every child of his."""
    return name_match(a, b) == 'match'


def _kind(entry) -> str:
    return results_kind.detect(' '.join(_entry_text(entry, k) for k in ('title', 'programme', 'institution')))


def _id_text(entry, key) -> str:
    return re.sub(r'[\W_]', '', _entry_text(entry, key).upper())
