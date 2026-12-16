"""The OCR and PDF seams: Cloud Vision text / word boxes, the Storage fetch, a PDF's free text
layer, and the reads built on them (moved verbatim from ``vision.py``, audit sprint A3.1)."""

import logging
import math
from typing import Optional

from django.conf import settings
from django.utils import timezone

from ..pdf_pages import MIN_TEXT_LAYER_CHARS as _MIN_PDF_TEXT, usable_text_layer as _usable_text_layer
from ..pdf_xref_rows import pdf_head
from .mykad import _compact, _extract_address, _extract_name, _extract_nric, _layout_read
from .gemini_read import _as_image_for_gemini
from .. import ocr_keep        # OCR S0b: the read's text is kept (private; see ocr_keep.py)
from .. import vision as _v   # seams resolve on the package: one patch target reaches every caller

logger = logging.getLogger(__package__)   # 'apps.scholarship.vision', one name as before the split

#: TD-1044 review 2: the key of an OCR answer (``ocr_document``, ``ocr_document_full``) that says where its text
#: came from: ``ocr_keep.PDF_TEXT_LAYER`` (a digital PDF's whole text layer) or ``ocr_keep.VISION_OCR`` (Vision
#: read a photo, or page 1 of a PDF). The slip IC reader cuts only a text layer to its first page.
TEXT_SOURCE = 'text_source'


# ── PDF document intake (document-intake hardening) ────────────────────────────
# Students upload scan-to-PDF (CamScanner) and native digital PDFs (EPF, payslip,
# offer letter). Google Vision's inline image OCR cannot decode PDF bytes ("Bad
# image data."), so we handle PDFs ourselves:
#   - DIGITAL PDF → read the embedded text layer (pypdf) — free, perfect fidelity.
#   - SCANNED PDF → rasterise page 1 (pypdfium2 + Pillow) → feed the image to Vision (#88 v2a: a salary
#     slip's pages 2 and 3 too, `_with_later_pages`: kept joined, served apart as ``pages_text``; ``text``
#     stays page 1's, so every other reader sees exactly what it saw before).
#   - S-visible (owner decision 2026-11-18): a PDF whose PAGE 1 text is INVISIBLE (a scanner app's
#     OCR overlay on a photo, render mode 3) has no layer here (`pdf_pages.pdf_text_layer` returns '')
#     and so takes the SCANNED route: what we see is what we can defend. A later hidden page is left
#     out of the layer; the drawn pages are kept.
# Both libs are OPTIONAL: if absent (or the PDF is corrupt/encrypted), a PDF
# degrades to "unreadable" — today's behaviour — rather than crashing.
_PDF_MAGIC = b'%PDF-'
# The page readers live in pdf_pages.py (page 1 within a pixel budget, 2026-10-02), and so does TD-411's
# _usable_text_layer: a layer that is only a scanner app's stamp ("CamScanner") is no layer → Vision.


def _is_pdf(content_type: str, data: bytes) -> bool:
    if (content_type or '').lower().split(';')[0].strip() == 'application/pdf':
        return True
    return bool(data) and pdf_head(data)   # TD-827: '%PDF-', or one byte-order mark and then '%PDF-'


def _vision_document_text(image_bytes: bytes) -> dict:
    """Google Vision DOCUMENT_TEXT_DETECTION on *image* bytes → ``{'text', 'error'}``.
    The single seam the OCR functions share (and tests patch). Graceful — returns
    an error dict, never raises. ``error`` is None on success."""
    try:
        from google.cloud import vision
    except ImportError:
        return {'text': '', 'error': 'AI module not installed'}
    api_key = getattr(settings, 'GOOGLE_CLOUD_VISION_API_KEY', '') or ''
    try:
        client = (vision.ImageAnnotatorClient(client_options={'api_key': api_key})
                  if api_key else vision.ImageAnnotatorClient())
        resp = client.document_text_detection(image=vision.Image(content=image_bytes))
        from .. import usage
        usage.record_usage(usage.VISION_OCR)   # billable Cloud Vision call — best-effort meter
        if resp.error and resp.error.message:
            return {'text': '', 'error': resp.error.message[:200]}
        # Request #67: the SAME response carries the word boxes. The MyKad read uses them to see
        # the blank line between the name and the address; every other caller reads 'text' only.
        return {'text': resp.full_text_annotation.text if resp.full_text_annotation else '',
                'words': _words_of(resp), 'error': None}
    except Exception as e:  # noqa: BLE001 — graceful: never propagate to a 500
        logger.warning('Vision OCR failed: %s', e)
        return {'text': '', 'error': str(e)[:200]}


def _words_of(resp) -> list:
    """Per-word boxes from a Vision response: ``{text, cx, cy, h, angle, wlen, wh}``.
    ``text_annotations[0]`` is the whole text; ``[1:]`` are the words. ``angle`` is the
    baseline (vertex0→vertex1, degrees): 0 upright, ~±90 when the photo is sideways.
    ``wlen`` / ``wh`` are the word's length and height along its OWN baseline, so they
    stay right on a rotated photo (``h`` is the plain vertical extent, kept as it was)."""
    words = []
    for ann in resp.text_annotations[1:]:
        vs = ann.bounding_poly.vertices
        xs = [v.x for v in vs]
        ys = [v.y for v in vs]
        if not xs or not ys:
            continue
        angle = wlen = wh = None
        if len(vs) >= 2:
            angle = math.degrees(math.atan2(vs[1].y - vs[0].y, vs[1].x - vs[0].x))
            wlen = math.hypot(vs[1].x - vs[0].x, vs[1].y - vs[0].y)
        if len(vs) >= 3:
            wh = math.hypot(vs[2].x - vs[1].x, vs[2].y - vs[1].y)
        words.append({'text': ann.description,
                      'cx': sum(xs) / len(xs), 'cy': sum(ys) / len(ys),
                      'h': max(ys) - min(ys), 'angle': angle, 'wlen': wlen, 'wh': wh})
    return words


def _vision_words(data: bytes, content_type: str = '') -> dict:
    """Google Vision DOCUMENT_TEXT_DETECTION → per-WORD boxes (kept, not flattened) for
    positional table parsing — used by the results-slip deterministic reader to pair
    each subject with the grade on its own row. Returns ``{'words': [see _words_of], 'text',
    'error'}``; rasterises a PDF first. Graceful — never raises. (A separate seam from
    ``_vision_document_text`` so tests can patch it independently.)"""
    img, _mime = _as_image_for_gemini(data, content_type)
    if img is None:
        return {'words': [], 'text': '', 'error': 'no image'}
    try:
        from google.cloud import vision
    except ImportError:
        return {'words': [], 'text': '', 'error': 'AI module not installed'}
    api_key = getattr(settings, 'GOOGLE_CLOUD_VISION_API_KEY', '') or ''
    try:
        client = (vision.ImageAnnotatorClient(client_options={'api_key': api_key})
                  if api_key else vision.ImageAnnotatorClient())
        resp = client.document_text_detection(image=vision.Image(content=img))
        from .. import usage
        usage.record_usage(usage.VISION_OCR)   # billable Cloud Vision call — best-effort meter
        if resp.error and resp.error.message:
            return {'words': [], 'text': '', 'error': resp.error.message[:200]}
        # The SAME response carries the flattened text (full_text_annotation) — return it
        # too, so one billable call can serve both the positional parsers (words) and the
        # text consumers (name/address match, label parsers). See ocr_document_full.
        text = resp.full_text_annotation.text if resp.full_text_annotation else ''
        # The baseline angle lets the deterministic slip parser de-rotate a sideways photo
        # instead of falling back to Gemini (which transposes).
        return {'words': _words_of(resp), 'text': text, 'error': None}
    except Exception as e:  # noqa: BLE001 — graceful
        logger.warning('Vision word OCR failed: %s', e)
        return {'words': [], 'text': '', 'error': str(e)[:200]}


def extract_mykad(data: bytes, content_type: str = '', *, text_out: Optional[list] = None) -> dict:
    """
    OCR a MyKad and return ``{'nric', 'name', 'address', 'error'}``. Accepts an
    image OR a PDF (a scanned MyKad — never a text PDF, so it is rasterised to an
    image first). Never raises.

    ``text_out`` (OCR-15): a list the caller passes to receive the Vision text this read saw, so the
    IC read can keep it privately (``ocr_keep``) with no second call. The text is NEVER put in the
    returned dict (that dict reaches callers that answer the client).

    A PDF whose page cannot be drawn answers the closed reason code (``pdf_render_reason.CODES``) as its
    ``error`` (audit fix 1.1b); with no code, 'Bad image data.' as always. ``read_errors`` sorts the codes.
    """
    if not data:
        return {'nric': '', 'name': '', 'address': '', 'error': 'empty image'}
    if _v._is_pdf(content_type, data):
        why = []
        img = _v._pdf_first_page_png(data, why)
        if img is None:
            return {'nric': '', 'name': '', 'address': '', 'error': why[0] if why else 'Bad image data.'}
        data = img
    r = _v._vision_document_text(data)
    if r['error']:
        return {'nric': '', 'name': '', 'address': '', 'error': r['error']}
    text = r['text']
    if text_out is not None:
        text_out.append(text or '')
    nric = _extract_nric(text)
    name = _extract_name(text, nric)
    address = _extract_address(text)
    # Request #67: where the word boxes came back, read the card's layout — the name runs from
    # the IC number down to the blank line, the address follows it. This recovers a name's
    # second line (or first) that the line-order read drops into the address. The layout read
    # is only taken when it CONTAINS the line-order name, so it can add name parts, never swap
    # the name for another line.
    layout = _layout_read(r.get('words') or [], text, nric)
    if layout and _compact(name) in _compact(layout['name']):
        name = layout['name']
        address = _extract_address(text, skip=layout['name_lines']) or layout['address']
    return {
        'nric': nric,
        'name': name,
        'address': address,
        'error': None,
    }


def _fetch_image_bytes(storage_path: str) -> Optional[bytes]:
    """Download a document's raw bytes from Supabase Storage (image OR PDF).
    Returns None on failure."""
    if not storage_path:
        return None
    try:
        from urllib.request import urlopen
        from ..storage import create_signed_download_url
        url = create_signed_download_url(storage_path)
        if not url:
            return None
        with urlopen(url, timeout=10) as r:
            return r.read()
    except Exception as e:  # noqa: BLE001 — a failed image fetch is logged and the caller handles None
        logger.warning('IC image fetch failed for %s: %s', storage_path, e)
        return None


# ── Generic supporting-document soft checks (S: results slip / income / bills) ──
# Arbitrary documents aren't MyKad-structured, so instead of field extraction we
# do a *presence* check on the full OCR text: does an expected name (or address)
# appear anywhere? Tolerant + naturally soft — exactly right for a non-blocking
# nudge to the student + the interviewer.

def extract_text(data: bytes, content_type: str = '') -> dict:
    """Generic full-text OCR. Accepts an image OR a PDF: a DIGITAL PDF is read via
    its text layer (no Vision call — free); a SCANNED PDF is rasterised (page 1) →
    Vision. ``{'text': str, 'error': str|None}``. Never raises."""
    if not data:
        return {'text': '', 'error': 'empty image'}
    if _v._is_pdf(content_type, data):
        text = _usable_text_layer(_v._pdf_text_layer(data))
        if len(text) >= _MIN_PDF_TEXT:
            return {'text': text, 'error': None}   # digital PDF — no billable Vision call
        img = _v._pdf_first_page_png(data)
        if img is None:
            return {'text': '', 'error': 'Bad image data.'}
        data = img
    r = _v._vision_document_text(data)
    return {'text': r.get('text', ''), 'error': r.get('error')}   # text only: the boxes are the MyKad read's


def _doc_usage_ctx(doc, source='doc_extract'):
    """Billing attribution for a doc-driven Vision/Gemini pipeline: org + application come
    from the document's application; every billable seam called within is tagged ``source``."""
    from .. import usage
    return usage.usage_context(application=getattr(doc, 'application', None), source=source)


def ocr_document(doc) -> dict:
    """Fetch + OCR a document once. Returns {text, error}. Pass the result to
    run_vision_match_for_document / run_field_extraction_for_document as ``ocr=``
    so the same upload OCRs only once."""
    with _doc_usage_ctx(doc):
        image = _v._fetch_image_bytes(doc.storage_path)
        if image is None:
            return {'text': '', 'error': 'could not fetch image', TEXT_SOURCE: ''}
        out, source = _text_and_source(doc, image)
    ocr_keep.keep(doc, out.get('pages_text') or out.get('text'), source=source,
                  reader='ocr_document')   # OCR S0b: never fails the read
    return {**out, TEXT_SOURCE: source}   # TD-1044 review 2: where the text came from (slip_ic.slip_page_text)


def _text_and_source(doc, image: bytes):
    """``extract_text``'s answer for this document, and where it came from. A PDF's text layer is read ONCE,
    here, as in ``ocr_document_full``: a usable layer is the answer (no Vision call, exactly what
    ``extract_text`` returns for it); otherwise page 1 is rasterised and ``extract_text`` reads that image,
    which is the call ``extract_text`` would have made itself. Same answers as calling it on the PDF."""
    if _v._is_pdf(doc.content_type, image):
        layer = _usable_text_layer(_v._pdf_text_layer(image))
        if len(layer) >= _MIN_PDF_TEXT:
            return {'text': layer, 'error': None}, ocr_keep.PDF_TEXT_LAYER   # digital PDF — no billable call
        img = _v._pdf_first_page_png(image)
        if img is None:
            return {'text': '', 'error': 'Bad image data.'}, ocr_keep.VISION_OCR
        out = _v.extract_text(img, 'image/png')
        if not out.get('error'):      # #88 v2a: a scanned salary slip's later pages (none for any other type)
            out = {**out, **_with_later_pages(doc, image, out.get('text'),
                                              lambda png: _v.extract_text(png, 'image/png'))}
        return out, ocr_keep.VISION_OCR
    return _v.extract_text(image, doc.content_type), ocr_keep.VISION_OCR


#: #88 v2a (owner's choice): the pages a scanned salary slip PDF is read on, one Cloud Vision call a page (as the
#: offer reader's `MAX_PAGES`). Page 1 is read as before; at most this many minus one calls are added.
SALARY_MAX_PAGES = 3


def _with_later_pages(doc, image: bytes, page1_text, read) -> dict:
    """The later pages of a scanned salary slip PDF: ``{pages_text, pages_read, pages_failed, pages_at}``, or ``{}`` (any
    other type, a page 1 that read nothing, a one-page file, or (v3a) a page 1 that decides alone: no further call. A
    later page may decide only when page 1 reads not_salary or, since 1.6.0, is itself a payment voucher:
    `salary_doc.later_pages_count`). ``pages_text`` is page 1's text joined
    (`salary_doc.PAGE_BREAK`, page order) with pages 2 to `SALARY_MAX_PAGES`, each read by ``read(png)`` (one Vision
    call). A later page that fails to render, errs or reads nothing is left out and counted in ``pages_failed`` (a
    failed render ends the pages there: `pdf_page_pngs`). ``pages_at`` (v3a) is the PDF page number of each text
    read, so the approval rule shows the page that decided. Small ints and the text only; ``text`` is not touched."""
    if getattr(doc, 'doc_type', None) != 'salary_slip' or not (page1_text or '').strip():
        return {}
    from .. import pdf_pages
    from ..genuineness.salary_doc import PAGE_BREAK, later_pages_count
    if not later_pages_count(page1_text):
        return {}
    count = pdf_pages.pdf_page_count(image)
    if count <= 1:
        return {}
    texts, at = [page1_text], [1]
    for n, png in enumerate(pdf_pages.pdf_page_pngs(image, SALARY_MAX_PAGES)[1:], 2):
        r = read(png) or {}
        if not r.get('error') and (r.get('text') or '').strip():
            texts.append(r['text'])
            at.append(n)
    return {'pages_text': PAGE_BREAK.join(texts), 'pages_read': len(texts),
            'pages_failed': min(count, SALARY_MAX_PAGES) - len(texts), 'pages_at': at}


def ocr_document_full(doc) -> dict:
    """Fetch + OCR a document ONCE for the whole upload/re-run pipeline: at most one
    download and one billable Vision call serve every consumer. Returns
    ``{'text', 'words', 'image', 'error'}``:

    - ``text`` — flattened OCR text (name/address match, label parsers, genuineness).
    - ``words`` — per-word boxes for the positional slip/BC parsers, or **None when not
      computed** (digital-PDF text-layer path, or a pre-OCR failure) — a consumer that
      needs words then makes its own read, exactly as before.
    - ``image`` — the fetched bytes, so downstream never re-downloads the blob.

    A DIGITAL PDF keeps the free text-layer path (no Vision call at all — the historic
    behaviour of ``ocr_document``); one Vision ``document_text_detection`` response
    otherwise carries both the text and the word boxes (previously two identical
    billable calls per slip/BC upload — code-health S2 #22).

    #88 v2a: a SCANNED salary slip PDF of more than one page is also read on pages 2 and 3 (`_with_later_pages`, at
    most 2 more Vision calls). ``text`` and ``words`` stay page 1's (every reader sees what it saw before); the
    pages joined in order are kept (`ocr_keep`) and served as ``pages_text``, with ``pages_read`` / ``pages_failed``,
    for the salary model only (`salary_doc`)."""
    with _doc_usage_ctx(doc):
        image = _v._fetch_image_bytes(doc.storage_path)
        if image is None:
            return {'text': '', 'words': None, 'image': None, 'error': 'could not fetch image',
                    TEXT_SOURCE: ''}   # TD-1207: as TD-1169 on ocr_document
        if _v._is_pdf(doc.content_type, image):
            text = _usable_text_layer(_v._pdf_text_layer(image))
            if len(text) >= _MIN_PDF_TEXT:
                # S-visible: this may be a PARTIAL layer (the drawn pages only). A later page whose text is
                # invisible is left out on purpose and never stored: we keep only what the page shows.
                ocr_keep.keep(doc, text, source=ocr_keep.PDF_TEXT_LAYER, reader='ocr_document_full')
                return {'text': text, 'words': None, 'image': image, 'error': None,
                        TEXT_SOURCE: ocr_keep.PDF_TEXT_LAYER}
        r = _v._vision_words(image, doc.content_type)
        text = r.get('text') or ''
        pages = {}
        if not r.get('error') and _v._is_pdf(doc.content_type, image):
            # #88 v2a: a scanned salary slip's later pages, served apart; ``text`` and ``words`` stay page 1's.
            pages = _with_later_pages(doc, image, text, lambda png: _v._vision_words(png, 'image/png'))
        ocr_keep.keep(doc, pages.get('pages_text') or text, source=ocr_keep.VISION_OCR, reader='ocr_document_full')
        return {'text': text, 'words': r.get('words'), 'image': image, 'error': r.get('error'), **pages,
                TEXT_SOURCE: ocr_keep.VISION_OCR}


def read_text_document(doc, *, ocr=None) -> dict:
    """OCR a FREE-TEXT document (e.g. the statement_of_intent / letter of intent) and store
    its plain text in ``vision_fields['text']`` for downstream analysis (Check 2 reads it for
    motivation + clues the structured form doesn't capture). Soft — never blocks an upload.

    Clobber guard (code-health S2 #5): the blob on a row is immutable, so a run that reads
    NOTHING where a previous run read text is OUR failure (Storage/OCR outage) — keep the
    stored text instead of wiping it."""
    from django.utils import timezone
    ocr = ocr if ocr is not None else _v.ocr_document(doc)
    new_text = (ocr.get('text') or '').strip()
    prior = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
    if not new_text and (prior.get('text') or '').strip():
        logger.warning('read_text_document: kept stored text for doc %s (re-run read nothing: %s)',
                       doc.id, ocr.get('error') or 'empty read')
        return prior
    doc.vision_fields = {'text': new_text,
                         'student_verdict': 'read', 'error': ocr.get('error', '') or ''}
    doc.vision_fields_run_at = timezone.now()
    doc.save(update_fields=['vision_fields', 'vision_fields_run_at'])
    return doc.vision_fields
