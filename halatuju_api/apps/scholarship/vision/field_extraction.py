"""Field extraction for one document: the deterministic-first read, the verdict, the
genuineness fingerprint and the clobber guard (moved from ``vision.py``, audit sprint A3.1;
the one long read is now a helper per document family, same calls in the same order)."""

import logging
import re
from contextlib import contextmanager

from django.utils import timezone

from ..genuineness.bands import keep_stored_authenticity
from ..higher_results import extract as _higher_extract
from ..income_declaration import read_approval as _read_approval
from ..slip_ic import add_slip_ic
from ..read_errors import EMPTY_ANSWER, OCR_SERVICE_FAILED, is_ai_service_error, is_ocr_service_error, read_deferred
from .authenticity import add_read_authenticity
from .higher_pages import STAMP_KEY as _HIGHER_PAGES_KEY
from .higher_pages import add_later_pages, keep_later_cgpa
from .judge import _any_field_filled, doc_student_verdict
from .ocr import TEXT_SOURCE, _doc_usage_ctx
from .warning_topics import KEY as _WARNING_TOPICS_KEY
from .. import vision as _v   # seams resolve on the package: one patch target reaches every caller

logger = logging.getLogger(__package__)   # 'apps.scholarship.vision', one name as before the split


#: The SPM slip reader's version, stored as ``parser_version`` beside a deterministic read (and as
#: ``reader`` in the fallback's diag). 1.1.0 (OCR-first S4, 2026-11-18): the gate reads the DOCUMENT;
#: the profile's `results_held` is a hint only (1.0.0, unstamped: it vetoed every non-SPM profile).
#: 1.2.0 (S-visible, 2026-11-18): a PDF whose text is invisible has no layer, so the gate's page-1 text
#: is the Vision read of the visible page (`_page1_text`), never the hidden layer.
#: 1.3.0 (OCR-first S5, 2026-11-20): the AI fallback reads on 3.8 Flash only (`slip_read.py`) — a
#: closed grade enum, every answer checked, one 3.8 retry, a malformed answer a failed read; the
#: diag's ``ai_calls`` says 2 when the retry answered.
#: 1.4.0 (spm-slip-guard, 2026-12-01, doc 6921): the parser also hands a SHORT read to the AI read — a
#: subject total on a line split from its JUMLAH, a missing compulsory subject, an orphan subject or
#: grade line (`slip_guard.under_read`). No row is recovered; a read that stands is unchanged.
#: 1.5.0 (spm-slip-guard round 3): BM counts only as the first graded row; a split or noisy band
#: modifier, a quote-hung orphan grade, the larger of two printed totals all send the slip to the AI.
SLIP_READER_VERSION = 'spm_slip 1.5.0'

#: Results that are NOT SPM, by the title the page prints, beside the higher kinds `results_kind`
#: already recognises (STPM / Matriculation / Asasi / Diploma). Whole words only. A vocational
#: certificate (SVM / SPMV) is issued by the same Lembaga Peperiksaan, so the parser's own marker
#: would pass it: it is refused here by its title. So are the school-level slips the same board
#: issues (PT3 / PMR / UPSR: S4 fix round, their bands would map to SPM grades).
_NOT_SPM_TITLES = (
    ('spmv', r'SIJIL\s+PELAJARAN\s+MALAYSIA\s*\(?\s*VOKASIONAL\s*\)?|SIJIL\s+PELAJARAN\s+VOKASIONAL\s+MALAYSIA'
             r'|SPM\s*\(\s*V\s*\)|SPMV|SPVM'),
    ('svm', r'SIJIL\s+VOKASIONAL\s+MALAYSIA|SVM'),
    ('igcse', r'IGCSE'),
    ('o_level', r'GCE\s+O\s*-?\s*LEVEL|O\s*-\s*LEVEL|ORDINARY\s+LEVEL'),
    ('stam', r'SIJIL\s+TINGGI\s+AGAMA\s+MALAYSIA|STAM'),
    ('uec', r'UNIFIED\s+EXAMINATION\s+CERTIFICATE|UEC'),
    ('pt3', r'PENTAKSIRAN\s+TINGKATAN|PT3'),
    ('pmr', r'PENILAIAN\s+MENENGAH\s+RENDAH|PMR'),
    ('upsr', r'UJIAN\s+PENCAPAIAN\s+SEKOLAH\s+RENDAH|UPSR'),
)


#: The title zone of OCR TEXT with no word boxes: its first lines (Vision and a text layer both emit
#: the page's top block first), stopping at the first core SPM subject — every slip's table opens
#: with one. With boxes the zone is the rows above the first graded subject row (`_title_rows`).
_TITLE_LINES = 8
_CORE_SUBJECT = re.compile(r'\b(?:BAHASA\s+(?:MELAYU|MALAYSIA|INGGERIS)|SEJARAH|MATEMATIK)\b')


def _title_lines(text) -> str:
    top = ' '.join([ln for ln in (text or '').upper().splitlines() if ln.strip()][:_TITLE_LINES])
    m = _CORE_SUBJECT.search(top)
    return top[:m.start()] if m else top


def _title_rows(rows) -> str:
    """The title zone of a page's grouped rows: every row above the first graded SPM subject row (the
    title prints above the table), or the first ``_TITLE_LINES`` rows when no subject row is read."""
    from ..academic_engine import _parse_grade_row
    first = next((i for i, row in enumerate(rows) if _parse_grade_row(row)), None)
    zone = rows[:first] if first is not None else rows[:_TITLE_LINES]
    return ' '.join(w['text'] for row in zone for w in row)


def slip_not_spm_kind(text, title=None) -> str:
    """The kind of NON-SPM results ``text`` (a page's words, in row order) names, or '' when it names
    none. First a page that is not a final result at all — a trial ("percubaan") examination, an
    offer or registration letter: `wrong_slip._NOT_A_RESULT`, the list both results cards already
    use ('trial' / 'not_a_result') — read in the TITLE ZONE only (``title``; default the first
    ``_TITLE_LINES`` lines of ``text``), as `wrong_slip` reads it in the exam title alone, so a
    footer, a portal menu or a scanner's "trial version" stamp never refuses a real slip (S4 review
    2). Except the Malay trial word PERCUBAAN, read on the WHOLE page: a trial slip stamped
    "percubaan" only below its grades must never lock with trial grades (S4 review 3). Then a higher kind (`results_kind.kinds_seen`: STPM, Matriculation, Asasi, Diploma, the
    vocabulary `wrong_slip.HIGHER_KINDS` routes); then the titles in ``_NOT_SPM_TITLES``, whole
    words (no letter or digit either side). These two still read the whole page: on the cached
    corpus no real SPM slip names one anywhere (0 of 82 locked slips, 0 of 12 SPM pages refused)."""
    from ..results_kind import kinds_seen
    from ..wrong_slip import _NOT_A_RESULT
    up = (text or '').upper()
    if re.search(r'(?<![A-Z0-9])PERCUBAAN(?![A-Z0-9])', up):
        return 'trial'
    m = _NOT_A_RESULT.search((title if title is not None else _title_lines(text)).upper())
    if m:
        return 'trial' if m.group(0) in ('PERCUBAAN', 'TRIAL') else 'not_a_result'
    higher = [k for k in kinds_seen(up) if k != 'spm']
    if higher:
        return higher[0]
    return next((kind for kind, p in _NOT_SPM_TITLES
                 if re.search(rf'(?<![A-Z0-9])(?:{p})(?![A-Z0-9])', up)), '')


def _page1_text(text, image, content_type) -> str:
    """Page 1 of ``text``, the scope of the word boxes (`_vision_words` reads page 1 only). A digital
    PDF's OCR text IS its whole text layer (`ocr_document_full`), so it is cut to page 1's layer —
    '' when page 1 has none (a scan in front of digital pages: the word boxes decide). Any other text
    (a photo, a scan) is Vision's page-1 read already (S4 review 2)."""
    from ..offer_exact import pdf_layers
    layer, page1 = pdf_layers(image, content_type)
    return page1 if layer.strip() and layer.strip() == (text or '').strip() else text


def _extract_slip_deterministic(doc, image, words=None, text=None):
    """``(result|None, diag)``. Positional OCR parse of an SPM results slip →
    ``{fields, warnings, error, parser_version}``, or None to fall back to Gemini (no image, a page
    that is not SPM results, or no parse). ``diag`` says WHY (incl. a sample of what Vision read), so
    a Gemini-fallback slip can be diagnosed later. Y/X geometry pairs each subject with the grade on
    its own row, which Gemini mis-transposes on a watermark. ``words`` (a prior read of the SAME
    blob) skips a second billable Vision call.

    The gate reads the DOCUMENT (OCR-first S4, owner-approved roadmap 2026-11-18): a page naming
    non-SPM results (`slip_not_spm_kind`) is refused as ``not_spm_exam``; every other page goes to
    the parser, whose own SPM markers decide. The profile's `results_held` is a HINT recorded in the
    diag, never a veto (it was, TD-324: 115 of 158 AI-read slips skipped the parser, mostly an STPM
    or diploma student's own SPM slip). The parser only READS: no profile grade is written.
    ``text`` (the page's OCR text the caller already holds) is checked FIRST when no ``words`` were
    passed, so a misfiled non-SPM page is refused without buying word boxes (S4 fix round) — page 1
    only, the word boxes' page (`_page1_text`)."""
    if image is None:
        return None, {'reason': 'no_image'}
    from apps.courses import public as courses_public
    held = courses_public.results_held(getattr(doc.application, 'profile', None)).lower()
    if words is None and text:
        text = _page1_text(text, image, doc.content_type)
    if words is None and text:
        kind = slip_not_spm_kind(text)
        if kind:
            return None, {'reason': 'not_spm_exam', 'exam_type': kind, 'by': 'document',
                          'source': 'ocr_text', 'profile_held': held, 'reader': SLIP_READER_VERSION}
    wd = {'words': words, 'error': None} if words is not None else _v._vision_words(image, doc.content_type)
    if wd.get('error'):
        return None, {'reason': 'vision_error', 'error': wd['error'], 'reader': SLIP_READER_VERSION}
    if not wd.get('words'):
        return None, {'reason': 'no_words', 'reader': SLIP_READER_VERSION}
    from ..academic_engine import _group_rows, parse_spm_slip
    rows = _group_rows(wd['words'])
    kind = slip_not_spm_kind(' '.join(w['text'] for row in rows for w in row), title=_title_rows(rows))
    if kind:
        return None, {'reason': 'not_spm_exam', 'exam_type': kind, 'by': 'document',
                      'profile_held': held, 'reader': SLIP_READER_VERSION}
    parsed = parse_spm_slip(wd['words'])
    if not parsed:
        # The deterministic parse couldn't lock onto the table (a format/orientation the
        # parser doesn't yet handle, or an unreadable photo) → Gemini reads it instead.
        # Keep the FULL word geometry (text + box + angle) on the fallback diag so this
        # slip can be frozen as a regression fixture and the parser extended — exactly how
        # the rotated-slip support was built. Only stored on failure, so no success bloat.
        capture = [{'text': w['text'], 'cx': round(w['cx'], 1), 'cy': round(w['cy'], 1),
                    'h': w['h'],
                    'angle': (round(w['angle'], 1) if w.get('angle') is not None else None)}
                   for w in wd['words']]
        return None, {'reason': 'parse_none', 'word_count': len(wd['words']), 'capture': capture,
                      'reader': SLIP_READER_VERSION}
    return ({'fields': parsed, 'warnings': [], 'error': '', 'parser_version': SLIP_READER_VERSION},
            {'reason': 'ok', 'profile_held': held})


def run_field_extraction_for_document(doc, *, names, postcode='', city='', street='', check_address=False, ocr=None) -> dict:
    """Billing-metered wrapper: every Vision/Gemini seam called during field extraction is
    attributed to the document's organisation + application (source=doc_extract)."""
    with _doc_usage_ctx(doc):
        return _run_field_extraction_impl(
            doc, names=names, postcode=postcode, city=city, street=street,
            check_address=check_address, ocr=ocr)


def _offer_context(doc, page1_text):
    """What the offer reader's IC guard needs (`offer_ic`): the student's own IC and page 1's text. For a
    photo or a scan ``page1_text`` IS page 1 (`_vision_words` rasterises page 1 only); for a digital PDF it
    is the whole text layer, but the reader then uses its OWN page-1 layer and falls back to this only when
    page 1 has none (S4 re-review L3: there it can only make the cross-check more lenient, never refill)."""
    profile = getattr(getattr(doc, 'application', None), 'profile', None)
    return {'profile_nric': getattr(profile, 'nric', '') or '', 'page1_ocr': page1_text or ''}


#: Keys of a read kept on the stored record beside its fields (S4: the offer reader's version + inputs;
#: TD-735: a transcript's display-only year, `exam_year_read`, which no score or empty-read check sees;
#: case 1048: the salary slip's display-only `warning_topics`, one code per warning).
_EX_KEPT = ('parser_version', 'stpm_rows_from_entry', 'stpm_rows_sign_from_point', 'approval_read_error',
            'approval_read_until', 'offer_reader_version', 'offer_reader_inputs', '_slip_ocr_diag',
            'exam_year_read', _WARNING_TOPICS_KEY,
            'semester_reader_version', 'semester_reader_inputs',   # semester method Phase 1: the stamp
            _HIGHER_PAGES_KEY,   # which pages of a higher-results PDF were read
            'ai_read_refused')   # audit 14 part 2.5: epf_contribution_fallback.REFUSED_KEY (no page shows it)


def _read_results_slip(doc, ocr, _o, image_fn, pre_words):
    """``(ex, image)``. The results slip is read DETERMINISTICALLY by positional OCR first (the
    standardised SPM table parses by geometry, immune to row-transposition); only if that can't lock
    onto the table does it fall back to the IMAGE with Gemini."""
    image = image_fn()
    from ..spm_cert_parse import parse_spm_cert, ensure_exam_year
    # OCR text for the CERTIFICATE parse (the slip parse below reads word boxes). Prefer the text
    # from the single ocr_document_full read on the upload path; else fetch it once.
    _text, _source = _o.get('text'), _o.get(TEXT_SOURCE)
    if _text is None:
        _r = ocr if ocr is not None else _v.ocr_document(doc)
        _text, _source = (_r or {}).get('text', '') or '', (_r or {}).get(TEXT_SOURCE)
    # CERTIFICATE first — self-identifying ('layak dianugerahi'), so it runs for ANY student
    # (an STPM student's SPM cert included), NOT gated on the profile exam_type. The cert's
    # rows are read from the word boxes (a digital PDF: its text layer's boxes) by spm_cert_parse.
    cert = parse_spm_cert(_text, pre_words, image)
    if cert is not None:
        ex = {'fields': cert, 'warnings': [], 'error': '', 'capture': 'deterministic'}
    else:
        ex, diag = _v._extract_slip_deterministic(doc, image, words=pre_words, text=_text)  # OCR-first; None → Gemini
        if ex is None:
            if image is not None:
                ex = _v.extract_document_fields('', doc.doc_type, image=image, content_type=doc.content_type)
            else:
                ex = _v.extract_document_fields(_text, doc.doc_type)
            ex['capture'] = 'ai'
            calls = ex.pop('slip_calls', None)   # S5: 2 = the 3.8 retry answered
            ex = _empty_answer_failed(ex)      # OCR-11: judged BEFORE the OCR year backfill below
            # Record WHY we fell back (+ what Vision read) so the slip can be diagnosed. A failed read
            # keeps no fields (`_build_read_result`), so it keeps the diagnostic beside them (`_EX_KEPT`).
            if ex.get('error'):
                ex['_slip_ocr_diag'] = diag
            elif isinstance(ex.get('fields'), dict):
                ex['fields']['_slip_ocr_diag'] = ({**diag, 'ai_calls': calls}
                                                  if calls and isinstance(diag, dict) else diag)
                # Backfill the exam YEAR from the OCR text — Gemini's `exam` field drops a
                # certificate's foot-of-page year, silently killing the exam-year chip.
                ex['fields']['exam'] = ensure_exam_year(ex['fields'].get('exam', ''), _text)
        else:
            ex['capture'] = 'deterministic'
    ex['_page_text'] = _text    # TD-1044: the IC post-step reads it (`slip_ic.add_slip_ic`); never stored
    ex['_page_source'] = _source or ''   # and where it came from (text layer or Vision); never stored
    return ex, image


def _empty_answer_failed(ex):
    """OCR-11 (owner 2026-11-21): an AI answer with every real field blank (a white or blank page; the
    bookkeeping keys `judge.BOOKKEEPING_FIELDS` do not count, and a list or dict counts only if something
    inside it is filled) is a FAILED read, stored "cannot read" ('unreadable'): never a stored 'ok' that
    says nothing, never 'wrong_doc' for a page we did not see. It is NOT retried automatically (it is not
    a service error); the student is asked to upload again, as for any 'unreadable' read."""
    if not ex.get('error') and isinstance(ex.get('fields'), dict) and not _any_field_filled(ex['fields']):
        return {**ex, 'fields': {}, 'warnings': [], 'error': EMPTY_ANSWER}
    return ex


def _read_higher_results(doc, ocr, image_fn):
    """Higher results (`higher_results.extract`). OCR-11: an all-empty AI answer is a failed read (the
    routing detection `results_kind_*` is not a field). Its own definition so the model register can pin it.
    An AI read saw page 1 only: a PDF's later pages give the latest cumulative CGPA (`higher_pages`). TD-1456:
    the profile IC goes with them only once it is VERIFIED (locked to her MyKad); until then she may still type it."""
    shown = []
    ex = _higher_extract(doc, ocr, lambda: shown.append(image_fn()) or shown[-1], _v.extract_document_fields)
    if shown and ex.get('capture') == 'ai':
        profile = getattr(getattr(doc, 'application', None), 'profile', None)
        ic = str(getattr(profile, 'nric', '') or '') if getattr(profile, 'nric_verified', False) is True else ''
        ex = add_later_pages(ex, shown[-1], doc.content_type, profile_ic=ic)
    return _empty_answer_failed(ex) if ex.get('capture') == 'ai' else ex


def _read_offer_letter(doc, ocr, _o, image_fn):
    """``(ex, image)``. STANDARDISED government offers (STPM / Matrikulasi / Polytechnic) read
    DETERMINISTICALLY from the OCR text — `offer_exact` (S5): the parser, the IC guard, the merge over
    the prior read; None unless it locks. Every other letter goes to the Gemini IMAGE read —
    `offer_reader` (S4). A UNIVERSITY rules read (OCR-first S1: UMS) stands only when its lane is
    switched on and the catalogue pins one course (`offer_exact.rules_lane_verdict`); else the AI reads it,
    and its read records the lane and why (``offer_reader_inputs['rules_fallback']``, review round 1) —
    also when the UMS rules read itself refused ('read_<reason>', review round 2)."""
    from ..offer_exact import exact_offer_read, rules_lane_verdict
    image = image_fn()
    _r = ocr if (ocr is not None) else _v.ocr_document(doc)
    _otext = (_o.get('text') if _o.get('text') is not None else (_r or {}).get('text', '')) or ''
    _ctx = _offer_context(doc, _otext)
    refused = {}
    _profile = getattr(getattr(doc, 'application', None), 'profile', None)   # UMS C2: the 'partial' net
    ex = exact_offer_read(_otext, prior=getattr(doc, 'vision_fields', None), image=image,
                          content_type=doc.content_type, why=refused,
                          profile_name=getattr(_profile, 'name', '') or '', **_ctx)
    why = rules_lane_verdict(ex) if ex is not None else ''
    fallback = {'lane': ex.get('rules_lane'), 'reason': why} if why else (refused if ex is None and refused else None)
    if fallback:
        ex = None
    if ex is None:
        ex = (_v.extract_document_fields('', doc.doc_type, image=image, content_type=doc.content_type, **_ctx)
              if image is not None else _v.extract_document_fields(_otext, doc.doc_type, **_ctx))
        ex['capture'] = 'ai'
        if fallback:
            ex['offer_reader_inputs'] = {**(ex.get('offer_reader_inputs') or {}), 'rules_fallback': fallback}
    return ex, image


def _read_birth_certificate(doc, ocr, image_fn, pre_words):
    """Geometry-first, like the results slip. The BC's KANAK-KANAK / BAPA / IBU blocks place the
    child's "Nama" far from the parents'; flattened OCR cross-wires them (#10 read the father's
    name as the child). `parse_bc` re-linearises the Vision WORD BOXES by position, classifies
    the version (bilingual / mono), and reads each field from its label brackets — and returns
    None for a cropped/odd doc (so it can't invent a missing section, #27). On None → the gated
    Gemini-image fallback; OCR-text only if the image can't be fetched."""
    from ..bc_parse import BC_READER_VERSION, parse_bc
    image = image_fn()
    if pre_words is not None:
        wd = {'words': pre_words, 'error': None}
    else:
        wd = _v._vision_words(image, doc.content_type) if image is not None else {'words': [], 'error': 'no image'}
    parsed = parse_bc(wd.get('words') or []) if not wd.get('error') else None
    if parsed is not None:
        ex = {'fields': parsed, 'warnings': [], 'error': '', 'capture': 'deterministic'}
    elif image is not None:
        ex = _v.extract_document_fields('', doc.doc_type, image=image, content_type=doc.content_type)
        ex['capture'] = 'ai'
    else:
        r = ocr if ocr is not None else _v.ocr_document(doc)
        ex = _v.extract_document_fields(r.get('text', ''), doc.doc_type)
        ex['capture'] = 'ai'
    # Request #90 review F7: the fallback read carries the deterministic reader's version too — it is
    # that reader's deferral which sent the document here. Only on a read with a real field filled
    # (review r2): the stamp is not in `judge.BOOKKEEPING_FIELDS`, so on a blank answer it would make
    # `_any_field_filled` true and turn the stored 'wrong_doc' into 'ok'. A blank read stays unstamped.
    if parsed is None and isinstance(ex.get('fields'), dict) and _any_field_filled(ex['fields']):
        ex['fields']['_bc_reader_version'] = BC_READER_VERSION
    return ex


def _read_labelled_doc(doc, ocr, image_fn):
    """Every other type: the OCR text, read by its labels first, else by Gemini on the text."""
    from ..doc_parse import not_the_bill_read, parse_by_labels, rules_parser_version   # deterministic-first
    r = ocr if ocr is not None else _v.ocr_document(doc)
    if r['error'] or not (r['text'] or '').strip():   # Vision OCR down → OUR outage (TD-392a), not the file
        return {'fields': {}, 'warnings': [], 'error': (f"{OCR_SERVICE_FAILED}: {r['error']}"
                if is_ocr_service_error(r['error']) else r['error'] or 'no text read')}
    # Deterministic label capture first (never raises); None → Gemini. TD-319: so does an EPF table read 'unknown'.
    from ..epf_contribution_fallback import deterministic_or_epf_fallback
    parsed = parse_by_labels(doc.doc_type, r['text'])
    not_bill = None if parsed is not None else not_the_bill_read(doc.doc_type, r['text'])
    if not_bill is not None:          # S6 item 5: an Express Payment screen, not a bill: no Gemini read
        ex = not_bill
    elif parsed is not None:
        ex = deterministic_or_epf_fallback(doc.doc_type, parsed, r['text'], _v.extract_document_fields)
        version = rules_parser_version(doc.doc_type, r['text'])   # OCR-first S6: the rules lane
        if version and ex.get('capture') == 'deterministic':   # never on a Gemini-filled 'mixed' read
            ex['parser_version'] = version
    else:
        ex = _v.extract_document_fields(r['text'], doc.doc_type)
        ex['capture'] = 'ai'
    # TD-718: an STR application details page is not a proof, whichever reader (rules / Gemini) read it.
    from ..str_application_page import guard_str_source
    ex = guard_str_source(doc.doc_type, ex, r['text'])
    page = {'page': r['approval_page']} if r.get('approval_page') else {}   # #88 v3a: a later page decided
    return _read_approval(doc, ex, r['text'], image_fn, **page)   # #374: informal income docs — one image call


def _read_semester_result(doc, ocr, image_fn):
    """Semester method Phase 1: the semester reader (`semester_read.read_semester`, through
    `extract_document_fields`) on the uploaded file. An all-empty answer is a failed read, as for any AI
    read (`_empty_answer_failed`), unless the page was read as another kind of document: that keeps its
    kind, so the verdict can say "wrong document". With no file to show, the text read stands as before
    (the old shape: no `semester_*` keys, no `student_no`, no stamp). The student number is dropped there
    too (review r4, Finding 3): the old shape never had it, and a text read holding only that number is no
    read of the result (it must not count as a filled field)."""
    image = image_fn()
    if image is None:
        ex = _read_labelled_doc(doc, ocr, image_fn)
        if isinstance(ex.get('fields'), dict):
            ex['fields'] = {k: v for k, v in ex['fields'].items()
                            if not k.startswith('semester_') and k != 'student_no'}
        return ex
    return _semester_file_read(doc, image)


def _semester_file_read(doc, image):
    """The semester reader on the file, and whether its answer is kept or emptied (pinned by the
    ``semester_reader`` model; the text read above is not that model's read)."""
    from .semester_read import keeps_wrong_kind
    ex = _v.extract_document_fields('', doc.doc_type, image=image, content_type=doc.content_type)
    ex['capture'] = 'ai'
    return ex if keeps_wrong_kind(ex) else _empty_answer_failed(ex)


def _build_read_result(doc, ex, *, names, postcode, city, street, check_address):
    """The stored record of a read: its fields and the student-facing verdict, or the error."""
    if ex['error']:   # OUR AI outage is a deferred read ('review_manually'), never the student's 'unreadable'
        svc = is_ai_service_error(ex['error'])
        kept = {k: ex[k] for k in ex if k in _EX_KEPT and k != _WARNING_TOPICS_KEY}   # no warnings, no topics
        return {'fields': {}, 'warnings': [], 'student_verdict': 'review_manually' if svc else 'unreadable', **kept,
                'capture': ex.get('capture', 'ai'), 'error': ex['error'], 'service_error': svc}
    verdict = doc_student_verdict(doc.doc_type, ex['fields'], names=names,
                                  postcode=postcode, city=city, street=street,
                                  check_address=check_address)
    return {'fields': ex['fields'], 'warnings': ex['warnings'], **{k: ex[k] for k in ex if k in _EX_KEPT},
            'student_verdict': verdict, 'capture': ex.get('capture', 'ai'), 'error': ''}


def _store_field_read(doc, result):
    """Save ``result`` on the document — unless the clobber guard keeps the stored read.

    Clobber guard (code-health S2 #5): the blob on a row is immutable, so a FAILED run (fetch/OCR/model
    error → empty fields) where the row already holds a successful extraction is OUR failure — a Storage
    outage or a checkout without Storage access. Overwriting good fields with an empty error read is the
    incident mode that destroyed vision_fields before (memory: halatuju_never_reextract_locally).
    Keep the stored read; report the failure to the caller without persisting it.
    2026-10-24: nor does OUR outage overwrite a real stored verdict (a true 'unreadable' included)."""
    prior = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
    real_verdict = not read_deferred(prior) and not is_ai_service_error(prior.get('error'))
    if result['error'] and (prior.get('fields') or (prior.get('text') or '').strip()
                            or (result['service_error'] and real_verdict)):
        logger.warning('run_field_extraction: kept stored extraction for doc %s (re-run failed: %s)',
                       doc.id, result['error'])
        return {**result, 'stale_kept': True}
    keep_stored_authenticity(doc, prior, result)          # TD-407: never a score replaced by silence
    keep_later_cgpa(doc, prior, result)                   # nor a later page's CGPA by a failed later-pages call
    doc.vision_fields = result
    doc.vision_fields_run_at = timezone.now()
    doc.save(update_fields=['vision_fields', 'vision_fields_run_at'])
    return result


#: The doc types an offline read (`read_fields_offline`) is proven for: their whole read (the labelled
#: reader, `read_approval`, the genuineness scorer) runs on the text alone, or reaches a seam the offline
#: guard refuses. EPF only (TD-EPF-1 Path B): another type needs its own review before it is added.
OFFLINE_DOC_TYPES = frozenset({'epf'})


class PaidCallRefused(Exception):
    """An offline read (`read_fields_offline`) reached a network or paid call (a Storage fetch, a Vision
    or a Gemini call). The call was NOT made; the read is refused as a whole and nothing is stored.
    The message names the seam only, never document text."""


class _OfflineGuard:
    """The seams of an offline read: each one refuses, and notes that it was reached, so a refusal a
    caller swallows (`deterministic_or_epf_fallback` catches every exception) still refuses the read."""

    def __init__(self):
        self.reached = []

    def refuse(self, seam):
        self.reached.append(seam)
        raise PaidCallRefused(seam)

    def extract(self, *_args, **_kwargs):
        self.refuse('gemini')

    @contextmanager
    def gemini_refused(self):
        """While the read runs, the package seam `vision.extract_document_fields` (the one every reader in
        this module calls) is this guard's refusal, then put back. The readers are NOT handed the refusal
        as an argument: `_read_labelled_doc` is pinned by the ``semester_reader`` model (the text path
        `_read_semester_result` falls back to), so its source stays as it is. Process-wide while it runs:
        for a management command (one thread), never a request."""
        saved = _v.extract_document_fields
        _v.extract_document_fields = self.extract
        try:
            yield
        finally:
            _v.extract_document_fields = saved


def _compute_field_read(doc, *, names, postcode='', city='', street='', check_address=False, ocr=None,
                        offline=None) -> dict:
    """The read itself (dispatch by type, the verdict, the genuineness step), NOT stored. ``offline``
    (an `_OfflineGuard`) refuses the Storage fetch; None = the normal read. The Gemini text read is
    refused by the caller around this call (`_OfflineGuard.gemini_refused`)."""
    # A full-pipeline ocr dict (ocr_document_full) may carry the fetched bytes + the word
    # boxes from its single Vision call — reuse them instead of re-downloading / re-billing.
    _o = ocr if isinstance(ocr, dict) else {}
    read_ocr = _salary_deciding_page(doc, ocr)     # #88 v2a: the voucher page that decided, else ``ocr`` itself

    def _image():
        if offline is not None:
            offline.refuse('storage')
        return _o['image'] if _o.get('image') is not None else _v._fetch_image_bytes(doc.storage_path)

    pre_words = _o.get('words')                 # None = not computed (compute if needed)
    image = None                                # the slip and the offer hand theirs on to the genuineness read
    if doc.doc_type == 'results_slip':
        ex, image = _read_results_slip(doc, ocr, _o, _image, pre_words)
    elif doc.doc_type == 'offer_letter':
        ex, image = _read_offer_letter(doc, ocr, _o, _image)
    elif doc.doc_type == 'higher_results':
        ex = _read_higher_results(doc, ocr, _image)
    elif doc.doc_type == 'birth_certificate':
        ex = _read_birth_certificate(doc, ocr, _image, pre_words)
    elif doc.doc_type == 'semester_result':
        ex = _read_semester_result(doc, ocr, _image)
    else:
        ex = _read_labelled_doc(doc, read_ocr, _image)

    result = _build_read_result(doc, ex, names=names, postcode=postcode, city=city, street=street,
                                check_address=check_address)
    if doc.doc_type == 'salary_slip':
        _serve_voucher_period(result, _o)
    add_read_authenticity(doc, result, ocr=ocr, image=image, image_fn=_image)
    add_slip_ic(doc.doc_type, result, ex.get('_page_text', _o.get('text')),   # TD-1044: the slip's IC + stamp,
                image if image is not None else _o.get('image'), doc.content_type,   # its slip page only
                text_source=ex.get('_page_source', _o.get(TEXT_SOURCE)) or '')
    return result


def _salary_deciding_page(doc, ocr):
    """#88 v2a review round 1: a salary slip read on several pages (``ocr['pages_text']``) whose decision came from a
    LATER voucher page (`salary_doc.deciding_page`) is read on THAT page's text (labels, the one Gemini call, the
    approval rule), so the amount and the served month come from one page. Otherwise ``ocr`` as handed in (page 1).
    v3a: ``approval_page`` is that page's PDF page number (``ocr['pages_at']``: a page that failed to read is not in
    ``pages_text``), so the approval image is that page alone."""
    pages_text = ocr.get('pages_text') if isinstance(ocr, dict) and doc.doc_type == 'salary_slip' else None
    if not pages_text:
        return ocr
    from ..genuineness.salary_doc import deciding_page, salary_genuineness
    page = deciding_page(pages_text)
    if page is None:
        return ocr
    at = salary_genuineness(pages_text)['markers']['page']          # 1-based, among the pages read
    pages_at = ocr.get('pages_at') if isinstance(ocr.get('pages_at'), list) else []
    return {**ocr, 'text': page, 'approval_page': pages_at[at - 1] if len(pages_at) >= at else at}


#: The verdicts of a read that found nothing usable: no deterministic period is served on them.
_NO_PERIOD_VERDICTS = frozenset({'wrong_doc', 'unreadable', 'review_manually'})


def _serve_voucher_period(result, ocr):
    """#88 v2a: the pages counts of a multi-page read (``pages_read`` / ``pages_failed``, small ints, no text), and on a
    salary slip read as a PAYMENT VOUCHER the served pay period: the month the deciding page's wage line names
    (`salary_doc.voucher_period`), never the AI's pick. Left as read when the read failed, was blank or the wrong
    document, the text is not to hand, or the wage line names no month with its year."""
    from ..genuineness.salary_doc import voucher_period
    for key in ('pages_read', 'pages_failed'):
        if isinstance(ocr.get(key), int):
            result[key] = ocr[key]
    fields, text = result.get('fields'), ocr.get('pages_text') or ocr.get('text')
    if not text or not isinstance(fields, dict) or result.get('error') \
            or result.get('student_verdict') in _NO_PERIOD_VERDICTS:
        return
    period = voucher_period(text)
    if period:
        fields['period'] = period


def _run_field_extraction_impl(doc, *, names, postcode='', city='', street='', check_address=False, ocr=None) -> dict:
    """Extract fields + a deterministic student-facing verdict, store on the doc. Never blocks,
    never raises. Pass ``ocr`` to reuse a prior OCR pass.

    The **results slip** is read DETERMINISTICALLY by positional OCR first (the standardised SPM
    table parses by geometry, immune to row-transposition); only if that can't lock onto the table
    does it fall back to the IMAGE with Gemini. Higher results: `higher_results.extract`."""
    result = _compute_field_read(doc, names=names, postcode=postcode, city=city, street=street,
                                 check_address=check_address, ocr=ocr)
    return _store_field_read(doc, result)


def read_fields_offline(doc, *, text, names, postcode='', city='', street='', check_address=False) -> dict:
    """TD-EPF-1 Path B: the SAME read `run_field_extraction_for_document` runs (`_compute_field_read`: the
    labelled reader, `deterministic_or_epf_fallback`, the parser stamp, `read_approval`, the verdict, the
    genuineness step) on ``text`` already held (the kept OCR text), handed in as the read's ``ocr``. Every
    network or paid seam is refused (`_OfflineGuard`): no Storage fetch, no Vision, no Gemini. Raises
    `PaidCallRefused` when the read reached one (e.g. an EPF contribution table read 'unknown', which a
    normal read sends to Gemini). NOTHING is stored: the caller writes through `store_field_read`.
    Only `OFFLINE_DOC_TYPES` (ValueError otherwise)."""
    if doc.doc_type not in OFFLINE_DOC_TYPES:
        raise ValueError(f'read_fields_offline: not proven for doc type {doc.doc_type!r}')
    guard = _OfflineGuard()
    with guard.gemini_refused():
        result = _compute_field_read(doc, names=names, postcode=postcode, city=city, street=street,
                                     check_address=check_address, ocr={'text': text or '', 'error': ''},
                                     offline=guard)
    if guard.reached:                            # refused inside a caller that swallows errors
        raise PaidCallRefused(guard.reached[0])
    return result


def store_field_read(doc, result):
    """Store a read made by `read_fields_offline` exactly as a normal read is stored (`_store_field_read`:
    the clobber guard, TD-407's kept genuineness score, ``vision_fields_run_at``)."""
    return _store_field_read(doc, result)
