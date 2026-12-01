"""TD-REBUILD-HIDDEN (2026-12-02): on a REBUILT file, pdfium's own page letters must be pypdf's letters.

When pdfium cannot use a file's cross-reference table it REBUILDS it from the object headers it finds outside
strings and stream data. An object whose only header sits inside a top-level ``( ... )`` string, or inside an
unreferenced stream's data, with a classic row pointing straight at it, is then lost to pdfium (nothing drawn),
while pypdf follows the row and extracts its text. A second /Contents stream or a form run with ``Do`` hidden so
was trusted: the paint check (`pdfium_worker._paints`) asks only that pdfium place SOME text object on a page
whose pypdf text has letters, and the object rules (`pdf_object_identity`) count a header inside a string as a
header. Two routes into the rebuild: a tail of more than 4096 bytes after %%EOF (pdfium finds no startxref, live
on 2.9.0), and a UTF-8 byte-order mark the writer counted (TD-827, held). This check covers ANY rebuild, whatever
its cause: pdfium says itself whether it rebuilt (``FPDF_DocumentHasValidCrossReferenceTable``), and the gate's
own model of the long tail (`pdf_xref_rows.pdfium_startxref` None) counts too.

On a rebuilt file every judged page is compared: its letters and digits (NFKC, case-folded, every other
character and all white space dropped) counted per character in pdfium's text page and in pypdf's text. Any
difference, either way, hides the page (the AI read, as for every other hidden page): pdfium drawing letters
pypdf does not read is a different document as much as the reverse. So does a page pdfium cannot read, or past
`MAX_CHARS`. Refusal is always safe.

Rebuild only: on a file pdfium does not rebuild, both readers follow the same rows (`pdf_xref_rows`,
`pdf_object_identity`), and a per-character comparison there was REJECTED (`pdf_pdfium_check`'s note: pdfium's
text page drops overlapping duplicate characters, a fake bold, so 6 genuine documents lost their free layer).

The child half (`op_letters`) runs in `pdfium_worker` and imports only the standard library at the top.
"""
import unicodedata
from collections import Counter

#: The most characters pdfium's text pages may hold across the judged pages of one document (a dense genuine page
#: is about 5,000). Past it every page asked about gets no counts, so on a rebuilt file each is hidden.
MAX_CHARS = 200_000


def letters(text: str) -> dict:
    """{character: count} of the letters and digits of ``text`` (NFKC, case-folded); nothing else counts."""
    return dict(Counter(c for c in unicodedata.normalize('NFKC', text or '').casefold() if c.isalnum()))


def op_letters(raw, pdf, req) -> dict:
    """The child's ``letters`` op: {rebuilt: pdfium rebuilt the cross-reference table, pages: {index: letters or
    None}} for each page index in ``pages``; None for a page pdfium cannot read, a page count other than pypdf's
    (``count``), or past `MAX_CHARS`. pdfium's generated characters (its own spaces and line breaks) are skipped."""
    rebuilt = not raw.FPDF_DocumentHasValidCrossReferenceTable(pdf.raw)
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
        except Exception:      # a page pdfium cannot read: no counts (hidden when the file was rebuilt)
            continue
    return {'rebuilt': bool(rebuilt), 'pages': pages}


def hidden(answer, judged: dict, model_rebuilt: bool) -> set:
    """The page indices of ``judged`` ({index: pypdf's text}) whose letters pdfium does not read the same, on a
    rebuilt file (pdfium's own word, ``answer['rebuilt']``, or ``model_rebuilt``). No answer (the child failed):
    every page, rebuilt or not, since the caller hides them all anyway. Not rebuilt: none."""
    if not isinstance(answer, dict):
        return set(judged)
    if not (answer.get('rebuilt') or model_rebuilt):
        return set()
    pages = answer.get('pages') or {}
    return {i for i, t in judged.items() if pages.get(str(i)) != letters(t)}
