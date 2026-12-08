"""TD-REBUILD-HIDDEN (2026-12-02): a file pdfium REBUILDS is read from pdfium's own clean copy (option B).

When pdfium cannot use a file's cross-reference table it REBUILDS it from the object headers it finds outside
strings and stream data. An object whose only header sits inside a top-level ``( ... )`` string, or inside an
unreferenced stream's data, with a classic row pointing straight at it, is then lost to pdfium, while pypdf follows
the row and reads it: a second /Contents stream or a form run with ``Do`` (extra text), a font whose /Differences
remaps the glyphs (review round 1, attack A: '3.85 A' read as '5.83 C', the same letters), or a stream holding only
``cm`` that moves the next stream's text a row down (attack B, the same letters in the same order). Two routes into
the rebuild: a tail of more than 4096 bytes after %%EOF (pdfium finds no startxref, live on 2.9.0), and a UTF-8
byte-order mark the writer counted (TD-827, held). Any rebuild counts, whatever its cause: pdfium says itself
whether it rebuilt (``FPDF_DocumentHasValidCrossReferenceTable``), and the gate's own model of the long tail
(`pdf_xref_rows.pdfium_startxref` None) counts too.

On a rebuilt file the pdfium child SAVES the document as pdfium holds it (``FPDF_SaveAsCopy``: every object it
found, under a fresh cross-reference table) and the whole S-visible read (`pdf_pages._layer_read`: the walk, pypdf's
text, pdfium's paint check) runs on that copy instead, so pypdf and pdfium read the same objects again (attack B and
the extra streams are gone: the copy has no hidden object). On the copy each judged page's letters and digits (NFKC,
case-folded, everything else dropped) in pdfium's text page must equal pypdf's text of the page, per character,
else the page is hidden (attack A: on the copy pypdf finds no font where pdfium falls back to a stock one). A page
the original read hid stays hidden. The copy's child is charged to the upload's own pdfium budget.

Fail-safe: no copy (the save failed, or past `max_copy`), a copy pdfium itself rebuilds again or of another page
count, a page pdfium cannot read, or past `MAX_CHARS`: the pages are hidden (the Vision / AI read). Every rules lane
reads its page-1 layout, page tree and page-1 ink from the copy too (`copy_source`); no copy there: no lock.
Files nobody says were rebuilt pay one flag read in the child they already run (no text page, no save).

Rebuild only: on a file pdfium does not rebuild both readers follow the same rows (`pdf_xref_rows`,
`pdf_object_identity`), and a per-character comparison there was REJECTED (`pdf_pdfium_check`'s note: pdfium's text
page drops overlapping duplicate characters, a fake bold, so 6 genuine documents lost their free layer).

The child half (`op_letters`) runs in `pdfium_worker` and imports only the standard library at the top.
"""
import io
import unicodedata
from collections import Counter

#: The most characters pdfium's text pages may hold across the judged pages of one document (a dense genuine page
#: is about 5,000). Past it every page asked about gets no counts, so each is hidden.
MAX_CHARS = 200_000


def max_copy(size: int) -> int:
    """The largest copy taken back from the child for an upload of ``size`` bytes (corpus: 40 rebuilt files, every
    copy at most the upload's size; pdfium unpacks object streams, so twice plus 1 MiB of room)."""
    return 2 * int(size) + (1 << 20)


def letters(text: str) -> dict:
    """{character: count} of the letters and digits of ``text`` (NFKC, case-folded); nothing else counts."""
    return dict(Counter(c for c in unicodedata.normalize('NFKC', text or '').casefold() if c.isalnum()))


def op_letters(raw, pdf, req, blobs) -> dict:
    """The child's ``letters`` op. {rebuilt: pdfium's own word or ``req['rebuilt']`` (the parent's model),
    own: pdfium's own word}. Not rebuilt: nothing else (no text page, no save). ``save``: pdfium's copy of the
    document as a blob, ``copy`` its index (None past ``max_copy`` or when the save fails). Else ``pages``: {index:
    letters or None} for each index in ``pages``; None for a page pdfium cannot read, a page count other than
    pypdf's (``count``), or past `MAX_CHARS`. pdfium's generated characters (its own spaces and breaks) are skipped."""
    own = not raw.FPDF_DocumentHasValidCrossReferenceTable(pdf.raw)
    out = {'rebuilt': bool(own or req.get('rebuilt')), 'own': bool(own)}
    if not out['rebuilt']:
        return out
    if req.get('save'):
        out['copy'] = None
        try:
            buf = io.BytesIO()
            pdf.save(buf)
            copy = buf.getvalue()
        except MemoryError:
            raise
        except Exception:      # no copy: every judged page of the upload is hidden
            return out
        if 0 < len(copy) <= int(req['max_copy']):
            blobs.append(copy)
            out['copy'] = len(blobs) - 1
        return out
    pages, left = {}, MAX_CHARS
    for i in req['pages']:
        pages[str(i)] = None
        if len(pdf) != req['count'] or left < 0:
            continue
        try:
            page = pdf[int(i)]
            try:
                tp = page.get_textpage()
                n = tp.count_chars()
                left -= max(n, 0)
                if n < 0 or left < 0:
                    continue
                text = ''.join(chr(raw.FPDFText_GetUnicode(tp.raw, k) or 32) for k in range(n)
                               if raw.FPDFText_IsGenerated(tp.raw, k) != 1)
                pages[str(i)] = letters(text)
            finally:
                page.close()
        except MemoryError:
            raise
        except Exception:      # a page pdfium cannot read: no counts (hidden)
            continue
    out['pages'] = pages
    return out


def save_op(data: bytes) -> dict:
    """The ``letters`` op asked with an upload's paint check: pdfium's copy when pdfium or the long-tail model says
    the file was rebuilt. The same dict for the same bytes, so a later ask (`copy_source`) is the child memo's.
    Item 4 batch 3: modelled on the bytes pdfium is handed (a file written twice: its first half, `pdf_doubled_file`)."""
    from .pdf_doubled_file import frame
    from .pdf_xref_rows import pdfium_startxref
    data = frame(data)
    return {'op': 'letters', 'rebuilt': pdfium_startxref(data) is None, 'save': True, 'max_copy': max_copy(len(data))}


def compare_op(pages, count: int) -> dict:
    """The ``letters`` op asked with the COPY's paint check: pdfium's letters of each judged page, always."""
    return {'op': 'letters', 'rebuilt': True, 'pages': sorted(pages), 'count': count}


def copy_of(answer):
    """From the save op's answer: None when the file was not rebuilt; else pdfium's copy (b'' when none came)."""
    if not isinstance(answer, dict):
        return b''
    if not answer.get('rebuilt'):
        return None
    copy = answer.get('copy')
    return copy if isinstance(copy, bytes) else b''


def hidden(answer, judged: dict) -> set:
    """The page indices of ``judged`` ({index: pypdf's text of the COPY}) whose letters pdfium does not read the
    same on the copy (``answer``: the compare op's). No answer, or a copy pdfium rebuilt again: every page."""
    if not isinstance(answer, dict) or answer.get('own') or not isinstance(answer.get('pages'), dict):
        return set(judged)
    pages = answer['pages']
    return {i for i, t in judged.items() if pages.get(str(i)) != letters(t)}


def copy_source(data: bytes):
    """The bytes an upload's visible text was read from: ``data``, or pdfium's copy when the file was rebuilt; None
    when that cannot be told (the child failed) or no copy came. For a reader that asks pypdf or pdfium again outside
    the S-visible read, for every rules lane: the page-1 layout (`pdf_rules_pages.pdf_page1_layout`), the page-tree
    check (`pdf_rules_pages.pdf_rules_page_texts`) and the page-1 ink (`offer_exact._not_inked`). Normally the child
    memo's answer, so nothing is spawned."""
    from . import pdfium_run
    got = pdfium_run.ask(data, [save_op(data)])
    copy = copy_of(got[0]) if got else b''
    return data if copy is None else (copy or None)
