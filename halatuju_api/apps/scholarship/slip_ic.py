"""TD-1044: the student's IC number printed on an SPM results slip or an STPM results page.

`pick_slip_ic` reads the page's lines (the parser's grouped rows, or OCR text split into lines) and
picks the ONE IC number the page prints, or nothing:

- An IC-shaped number is 12 digits, written ``xxxxxx-xx-xxxx`` or as one run (no digit either side).
  The same 12 digits written twice (with and without dashes, or on two lines) count as one number.
- Its first six digits must be a real date (YYMMDD, born in the 1900s or the 2000s); a number that is
  not is no IC and is ignored.
- No number: no pick. Two or more different numbers: no pick either, even when one is labelled (the
  page may carry another person's IC; the reader never guesses which one is the student's).
- Exactly one number: picked. Its source is ``'label'`` when it sits on a line naming the IC
  ("PENGENALAN DIRI" or "KAD PENGENALAN", any case), or on the line straight after one whose label has
  no digit after it (the label's own line holds no number, so its value is printed under it); otherwise
  ``'only'``. A number on the line BEFORE a label is not its value (review 1.9 S2). The MyKad's own
  header "KAD PENGENALAN MALAYSIA" is no label (review 1.9 round 2): a card photographed beside the slip
  must not make a parent's IC under it a labelled one.

The pick is returned as ``xxxxxx-xx-xxxx``. This module never logs: an IC number is personal data.

`add_slip_ic` is the read's post-step (part A2): it keeps a deterministic parser's own IC, else stores the
pick, and stamps the read with this reader's version. It reads the SLIP PAGE only (review 1.9 S1,
`slip_page_text`): a digital PDF's OCR text is its whole text layer, so a parent's MyKad on page 2 must never
be picked. Where the text came from (text layer or Vision) is told by the read itself, never guessed again.
Part B's chip (`slip_ic_match`) trusts only stamped reads. Pinned in the ``results_doc`` model (`model_table`).
"""

import datetime
import re

#: Version of this reader, stamped on the reads it took part in (``vision_fields['slip_ic_reader']``).
SLIP_IC_READER_VERSION = 'slip_ic 1.0.0'

#: 12 digits as 6-2-4 with a dash (spaces allowed round it) between the groups, or one 12-digit run.
_IC_RE = re.compile(r'(?<!\d)(\d{6})(?:\s*[-–]\s*)?(\d{2})(?:\s*[-–]\s*)?(\d{4})(?!\d)')
#: The label naming the IC; never the MyKad's own header "KAD PENGENALAN MALAYSIA" (review 1.9 round 2).
_LABEL_RE = re.compile(r'PENGENALAN\s+DIRI|KAD\s+PENGENALAN(?!\W*MALAYSIA)', re.IGNORECASE)


def _real_birth_date(yymmdd):
    """True when ``yymmdd`` is a real date in the 1900s or the 2000s (29 Feb counts in a leap year of either)."""
    yy, mm, dd = int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:6])
    for century in (1900, 2000):
        try:
            datetime.date(century + yy, mm, dd)
            return True
        except ValueError:
            continue
    return False


def _ics_on(line):
    """The IC numbers on one line, as 12-digit strings (real birth dates only)."""
    out = []
    for m in _IC_RE.finditer(line):
        digits = ''.join(m.groups())
        if _real_birth_date(digits[:6]):
            out.append(digits)
    return out


def pick_slip_ic(lines):
    """``(nric, source)``: the one IC number ``lines`` print, as ``xxxxxx-xx-xxxx``, with its source
    (``'label'`` or ``'only'``); ``('', '')`` when the page prints none, or more than one."""
    rows = [str(ln or '') for ln in (lines or [])]
    seen = {}                                   # digits -> the line numbers it sits on
    for i, line in enumerate(rows):
        for digits in _ics_on(line):
            seen.setdefault(digits, []).append(i)
    if len(seen) != 1:
        return '', ''
    (digits, at), = seen.items()
    near = bool(set(at) & _label_lines(rows))
    return f'{digits[:6]}-{digits[6:8]}-{digits[8:]}', ('label' if near else 'only')


def _label_lines(rows):
    """The line numbers a label's value may sit on: the label's own line, and the line straight after it
    when the label has no digit after it on its own line (else its own line holds its value, perhaps
    misread, and the next line's number is something else, e.g. a serial). Never the line before."""
    out = set()
    for i, line in enumerate(rows):
        last = None
        for last in _LABEL_RE.finditer(line):
            pass
        if last is None:
            continue
        out.add(i)
        if not re.search(r'\d', line[last.end():]):
            out.add(i + 1)
    return out


# --- The read's post-step (part A2) -------------------------------------------------------------

#: The document types this reader looks at.
DOC_TYPES = frozenset({'results_slip', 'higher_results'})

#: Where the stored read keeps the stamp and the pick's source (beside ``fields``, never in them).
STAMP_KEY = 'slip_ic_reader'
SOURCE_KEY = 'slip_ic_source'

#: Verdicts of a read that found nothing usable: no pick, no stamp.
_NOT_READ = frozenset({'wrong_doc', 'unreadable', 'review_manually'})


#: The two words `vision.ocr.TEXT_SOURCE` says a read's text came from (the OCR keeper's own words, spelled
#: here because only listed modules may name it; `test_slip_ic_store` ties the two).
TEXT_LAYER = 'pdf_text_layer'
VISION_READ = 'vision_ocr'


def slip_page_text(text, data, content_type='', text_source=''):
    """The slip page's part of ``text`` (the read's OCR text of the upload ``data``), or None when the page's
    bounds cannot be known. ``text_source`` is where the read says ``text`` came from (`vision.ocr.TEXT_SOURCE`):

    - A photo is one page: ``text`` itself.
    - A PDF read by Vision (`VISION_READ`: page 1 was rasterised) is page 1 already: ``text``.
    - A PDF's text layer (`TEXT_LAYER`) is the WHOLE layer (`vision.ocr_document_full`):
      page 1's layer only ('' when page 1 has none). The layer is read again to make the cut; when that
      second read fails (the PDF worker's time budget spent, the file marked spent, a damaged file) or does
      not give back the same text, the cut cannot be made: None. A failed second read never passes for "no
      text layer" (review 1.9 round 2: the whole layer, page 2 included, was read then).
    - A PDF whose text source is not known: None.

    None, so no pick, also when the text or the bytes are not at hand."""
    if text is None or data is None:
        return None
    try:
        from .vision import _is_pdf
        if not _is_pdf(content_type, data):
            return text
        if text_source == VISION_READ:
            return text
        if text_source != TEXT_LAYER:
            return None
        from .offer_exact import pdf_layers
        layer, page1 = pdf_layers(data, content_type)
    except Exception:                      # a damaged file is no pick, never a failed read
        return None
    return page1 if layer.strip() and layer.strip() == str(text).strip() else None


def add_slip_ic(doc_type, result, text=None, data=None, content_type='', text_source=''):
    """Part A2, IN PLACE on a read's ``result`` (after its verdict). The IC a DETERMINISTIC parser read
    (``result['capture'] == 'deterministic'``: the SPM certificate and slip, STPM, Matriculation and
    polytechnic readers) is kept, source ``'parser'``. Otherwise the page is read with `pick_slip_ic`: the
    parser's grouped rows (``fields['_debug_rows']``, page 1's word boxes) when kept, else the slip page of
    ``text`` (the read's OCR text of ``data``, an upload of ``content_type``, from ``text_source``:
    `slip_page_text`). A pick goes to ``fields['nric']``; its source (``'label'`` / ``'only'``, ``''`` for no
    pick) to ``result[SOURCE_KEY]``; the reader's version to ``result[STAMP_KEY]``. Nothing is done for another
    document type, an error read, a read whose verdict is in ``_NOT_READ``, or a read with no rows and no slip
    page text to look at (it was not read for an IC; this includes a page whose bounds cannot be known). An AI
    read's own IC is never trusted as a parser's (review 1.9 round 2): the page is read instead, and when it
    gives no pick the read is left unstamped, so its chip stays as before part A. Only a read with a field
    already filled gets here, so the pick never changes the verdict."""
    if doc_type not in DOC_TYPES or result.get('error') or result.get('student_verdict') in _NOT_READ:
        return
    fields = result.get('fields')
    if not isinstance(fields, dict):
        return
    own = str(fields.get('nric') or '').strip()
    if own and result.get('capture') == 'deterministic':
        source = 'parser'
    else:
        rows = fields.get('_debug_rows')
        lines = ([str(r) for r in rows] if isinstance(rows, list) and rows
                 else str(slip_page_text(text, data, content_type, text_source) or '').splitlines())
        if not any(ln.strip() for ln in lines):
            return
        nric, source = pick_slip_ic(lines)
        if nric:
            fields['nric'] = nric
        elif own:                          # an AI read's own number and no pick of ours: left unstamped
            return
    result[SOURCE_KEY] = source
    result[STAMP_KEY] = SLIP_IC_READER_VERSION
