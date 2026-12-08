"""S-visible fix round 5 (2026-11-19): pdfium, the engine that PAINTS the page, judges each page pypdf read.

Four review rounds each found one more place where pypdf (which reads the text layer) and pdfium (which
paints the page image) parse one PDF differently, so pypdf extracted text pdfium never paints. The walk in
``pdf_pages`` mirrors pypdf and stays (defence in depth); this check closes the class by asking pdfium for its
OWN reading of every page whose pypdf text would be used. pdfium's page objects are walked (forms' contents
too, recursively), and the page is hidden (the Vision route) when:

a. any TEXT object has a render mode that does not paint (3, 7, or anything not 0-2 / 4-6);
b. any TEXT object, or a form object holding it, carries a marked-content mark named ``OC`` (pdfium's own
   view of optional content) — unless, exactly as the walk's ``oc_hides``, the mark is a plain /OCG (its
   parameters only Type, a name, and Name) and the document's configuration switches nothing off. One real
   genuine corpus document draws text in such a plain layer that is on, so "any OC mark" would push it off
   its free layer. An /OCMD, a /Usage, an unreadable mark: hidden;
c. pypdf extracted letters or digits from the page but pdfium finds NO text object on it at all;
d. pdfium cannot open the PDF, sees another page count, fails on the page, or the document's pages hold
   more than `MAX_OBJECTS` page objects between them;
OCR-20: e. pdfium lists an annotation that is not a /Link with no /AP (`pdfium_worker._plain_link`);
OCR-20 review round 1: f. pypdf's text of the page is blank but pdfium places a text object on it (the two read
   different /Contents). Every judged page is asked, a blank one too: before round 1 a blank page was skipped, so a
   page that pypdf read as blank with one plain /Link was never checked by pdfium at all.
TD-740: g. a text object reaches past the page box pdfium draws (CropBox cut to the MediaBox) by more than
   `pdfium_place.EDGE_PT`, or its centre lies off that box, judged in page space through every form's matrix (`pdfium_place.outside`): pypdf
   reads text wherever it is placed, pdfium draws only the page box.
TD-REBUILD-HIDDEN: h. pdfium REBUILT the file's cross-reference table (by its own word, or the gate's long-tail
   model): an object pypdf reads through a row may be one pdfium never finds (a header inside a string or stream
   data). The whole read moves to pdfium's own saved copy (`pdf_rebuild_text`), where each judged page's letters
   and digits in pdfium's text page must equal pypdf's text of the page.

Fix round 8: the pdfium part runs in `pdfium_worker` (a child process, killed at its time limit: `pdfium_run.TIMEOUT_S`
and, round 9, the document's `pdfium_run.DOC_BUDGET_S` left).

Per OBJECT, not per character: a text-page character count was tried first and REJECTED — pdfium's text
page drops overlapping duplicate characters (a repeated draw, fake bold), so 6 real genuine documents lost
their free layer. Known limit: pdfium's API does not show a form XObject's own /OC entry; the walk judges it.
"""
from . import pdf_rebuild_text
from .pdf_layer_guards import PLAIN_OCG_KEYS
from .pdf_pdfium_load import load_check

#: Page objects pdfium lists on the judged pages of ONE document, forms' contents included (each form call
#: is its own object tree). Corpus max (533 PDFs, measured 2026-11-19): 9,101 on one document (doc 1409:
#: 4,099). Past it every page still being judged is hidden.
MAX_OBJECTS = 20_000
#: The parameters of an OC mark for a provably shown /OCG (`pdf_layer_guards.PLAIN_OCG_KEYS`, unslashed).
_PLAIN_OCG_PARAMS = sorted(k[1:] for k in PLAIN_OCG_KEYS)


def judge_pages(data: bytes, page_count: int, judged: dict, oc_may_be_off: bool, reader=None, copy_of=None) -> tuple:
    """(hidden, copy). ``hidden``: the page indices in ``judged`` ({page index: pypdf's text of it}) that pdfium
    says do not paint all their text (a-d above; e, fix round 6: a page outside `pdf_pdfium_load`'s whitelist).
    ``reader`` (fix round 6): pypdf's reader of ``data``; EVERY judged page must first pass
    `pdf_pdfium_load.load_check` (its resources whitelisted and charged) or it is hidden and pdfium never loads it —
    fix round 8: a page whose pypdf text is blank too, since a later reader (the SPM word boxes) may still load it.
    Every page that passes is then given to pdfium (OCR-20 r1: a blank one too, rule f). ALL of those are hidden
    when pdfium cannot open the PDF, sees another page count, or its child process fails or runs past its time
    limit, or the document has spent its pdfium budget (`pdfium_run`) — never the hidden text.
    ``oc_may_be_off``: the document's optional-content configuration may switch a layer off
    (`pdf_layer_guards._doc_may_switch_off`). pdfium runs in ONE child process for the whole document.
    ``copy``: None, or (h, TD-REBUILD-HIDDEN) when pdfium or the long-tail model says the file was rebuilt, pdfium's
    own copy of it (b'' when none came back), which the caller reads instead (`pdf_rebuild_text`); a caller that
    cannot must hide every judged page then. The one production caller is the S-visible read
    (`pdf_pages._layer_read`). ``copy_of``: the upload ``data`` is pdfium's copy of; its letters are then compared
    per page and its child charged to the upload's budget. Item 4 batch 2, review round 2: when ``reader`` filed the
    rows one number down (`_shifted`) and pdfium says it kept the table as written, every judged page is hidden."""
    from . import pdfium_run
    hidden, state = set(), {}
    for i in list(judged) if reader is not None else ():
        try:
            load_check(reader.pages[i], reader, state)
        except Exception:  # outside the whitelist or past the load budget: hidden, never loaded
            hidden.add(i)
    # OCR-20 r1: EVERY judged page goes to pdfium, a blank one too (pypdf and pdfium may read different /Contents
    # or /Annots); a page whose pypdf text is blank is hidden when pdfium places any text object on it (rule f).
    wanted = {i: (any(c.isalnum() for c in t or ''), not (t or '').strip()) for i, t in judged.items()
              if i not in hidden}
    if not wanted:
        return hidden, None
    # h (TD-REBUILD-HIDDEN): first, so pdfium saves the document as it opened it
    letters = (pdf_rebuild_text.save_op(data) if copy_of is None else pdf_rebuild_text.compare_op(wanted, page_count))
    answer = pdfium_run.ask(data, [letters, {'op': 'paints', 'pages': [[i, *a] for i, a in sorted(wanted.items())],
                                             'count': page_count, 'oc_off': bool(oc_may_be_off),
                                             'max_objects': MAX_OBJECTS, 'plain': _PLAIN_OCG_PARAMS}],
                            **({} if copy_of is None else {'account': copy_of}))
    if answer is None:                      # the child failed or was killed: undecidable is hidden
        return hidden | set(wanted), None
    hidden |= set(answer[1]['hidden']) & set(wanted)
    if copy_of is None and _shifted(reader) and not (isinstance(answer[0], dict) and answer[0].get('own')):
        # item 4 batch 2, review round 2: the gate filed the rows one number down because pdfium rebuilds such a
        # table, but pdfium says it kept the table as written: the two read other objects, so nothing is trusted
        return hidden | set(wanted), None
    if copy_of is not None:                 # the copy: pdfium's letters must be pypdf's, page by page
        return hidden | (pdf_rebuild_text.hidden(answer[0], {i: judged[i] for i in wanted}) & set(wanted)), None
    return hidden, pdf_rebuild_text.copy_of(answer[0])


def _shifted(reader) -> bool:
    """Did the gate's reader file the cross-reference rows one number down (`pdf_xref_rows.Walk.shifted`)?"""
    walk = getattr(getattr(reader, '_identity', None), 'walk', None)
    return bool(getattr(walk, 'shifted', False))
