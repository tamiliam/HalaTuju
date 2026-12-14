"""TD-952: the route of a PDF's pages to pdfium, the upload as it is or pdfium's own copy of a file refused
only for being saved again (`render_route`, used by `pdf_pages`).

Moved out of ``pdf_render_check.py`` on 2026-12-08 (TD-958: that file passed the 600-line limit); it re-exports
every name here, so every import through it is unchanged. `render_refusal` stays there and is looked up at
call time, so a ``patch()`` of ``pdf_render_check.render_refusal`` still reaches the route.
"""
import re
from collections import namedtuple
from typing import Optional

from .pdf_object_identity import RESAVED_WHY, recording
from .pdf_render_reason import NO_COPY


# ── TD-952 (owner decision 8 Dec 2026, option A): a file refused ONLY because it was saved again is rendered from
#    pdfium's own copy, never refused for that alone. The gate has two jobs. Job 1 (kept): refuse a file whose text
#    layer can differ from what is drawn, and every crash and cost guard. Job 2 (replaced): the refusals below,
#    which a genuine re-save, incremental update or joined file produces (an object rewritten by a later save, a
#    later trailer naming the new catalogue). For those the gate cannot prove pypdf and pdfium keep the same copy
#    of each object, so the TEXT is still never read (`pdf_pages._layer_read` refuses at the open, as before), but
#    the pages are drawn: pdfium saves the document as IT holds it (`FPDF_SaveAsCopy`, in the child, under its time,
#    memory and CPU limits and the upload's one budget), the WHOLE gate (`pdf_render_check`'s walk, `pdf_pdfium_load`, the
#    identity and row checks) runs again on that copy, and only a copy that passes is rendered. pdfium renders the
#    copy's objects, the very ones the walk charged, so a hostile page that only pdfium would draw is refused there
#    by the same caps. A closed list: any other refusal stays a refusal.
#    Fix round 1 (review: the AI and the officer could see different text). A Job 2 reason alone does not make a
#    file a genuine re-save: a forged file can give one too (two copies of a number where pdfium, rebuilding, keeps
#    the last; a header whose gaps only pdfium reads as white space; a decoy '%/Root' comment met before a forgery
#    refusal). So the upload's gate runs RECORDING the Job 2 reasons (`pdf_object_identity.recording`), not stopping
#    at the first, and the copy is taken only when no other reason fires anywhere AND the file has the shape of a
#    genuine incremental save (`pdf_object_identity.Identity.resave_shape`: pdfium does not rebuild, every header is
#    plain, each number written twice has its newest row on a plain copy that pypdf read too), AND pdfium says it
#    did not rebuild the file. Every other case keeps the old refusal.
#    Fix round 2 (review: a viewer in REPAIR mode, pdf.js, takes the last copy of a number and the first trailer's
#    /Root, not the newest row). `resave_shape` also needs that newest row's copy to be the number's LAST header in
#    the file, and no known pdf.js repair trigger anywhere (an object 0 row in use, a row of unknown type, a newest
#    trailer with no /Root). So every viewer follows the rows, and the copy they name is the one drawn.
#: The Job 2 refusals (``render_refusal``'s reason, whole). Anything else is Job 1 and stays refused.
RESAVED = tuple(re.compile('OverBudget: ' + p.pattern) for p in RESAVED_WHY)
AS_IS, COPY, REFUSED = 'as_is', 'copy', 'refused'


#: How a PDF's pages may be rendered: ``kind`` AS_IS (``source`` is the upload), COPY (``source`` is pdfium's copy,
#: ``account`` the upload whose pdfium budget pays) or REFUSED (``source`` None); ``count`` pypdf's page count of
#: ``source`` (0 when refused); ``reason`` the upload's own refusal (None when AS_IS).
Route = namedtuple('Route', 'kind count source account reason')


def resaved(reason) -> bool:
    """True for a Job 2 refusal (`RESAVED`): the file was saved again, nothing else is known against it."""
    return bool(reason) and any(p.fullmatch(reason) for p in RESAVED)


def pdfium_copy(data: bytes, failed: Optional[list] = None) -> tuple:
    """(pdfium's own copy of ``data``, whether pdfium REBUILT the upload): the copy by `pdf_rebuild_text.op_letters`
    with ``save`` (``FPDF_SaveAsCopy``, a full save under one fresh cross-reference table), b'' when none came (the
    child failed, the save failed, past `pdf_rebuild_text.max_copy`); the flag pdfium's own word (``own``:
    ``FPDF_DocumentHasValidCrossReferenceTable`` false), True when no answer came. Asked on the bytes pdfium is
    handed (`pdf_doubled_file.frame`). ``failed``: as `pdfium_run.ask`'s."""
    from . import pdfium_run
    from .pdf_doubled_file import frame
    from .pdf_rebuild_text import copy_of, max_copy
    got = pdfium_run.ask(data, [{'op': 'letters', 'rebuilt': True, 'save': True,
                                 'max_copy': max_copy(len(frame(data)))}],
                         **({} if failed is None else {'failed': failed}))
    if not got or not isinstance(got[0], dict):
        return b'', True
    return copy_of(got[0]) or b'', bool(got[0].get('own'))


def _recorded_gate(data: bytes, pick) -> tuple:
    """(count, a reason other than Job 2, the first Job 2 reason, why the file is not a genuine re-save): the upload's
    gate run RECORDING the Job 2 reasons (`pdf_object_identity.recording`). Never raises."""
    from .pdf_doubled_file import frame
    from .pdf_render_check import render_refusal
    from .pdf_xref_rows import pdfium_startxref
    with recording() as saves:
        n, why = render_refusal(data, pick)
    if why is not None or not saves.reasons:
        return n, why, None, None
    first = f'OverBudget: {saves.reasons[0]}'[:200]
    try:
        shape = saves.identity.resave_shape(saves.numbers) if saves.identity is not None else 'no identity check'
    except Exception as e:      # past the lookup budget: not shown to be a re-save
        shape = f'{type(e).__name__}: {e}'
    if shape is None and pdfium_startxref(frame(data)) is None:
        shape = 'the renderer rebuilds its table'
    return n, None, first, shape


def render_route(data: bytes, pick, failed: Optional[list] = None) -> Route:
    """The route of ``data``'s pages ``pick(count)`` to pdfium (TD-952). AS_IS when `render_refusal` passes them.
    COPY when the upload's gate, recording the Job 2 reasons (`resaved`), met at least one and nothing else, the file
    has the shape of a genuine re-save (`pdf_object_identity.Identity.resave_shape`, fix round 1), pdfium says it did
    not rebuild it, and pdfium's copy passes `render_refusal` for ``pick`` of ITS count. Else REFUSED (the upload's
    first reason, and why it was not copied). Never raises. ``failed``: a list of the caller's own that receives
    `PDF_RENDER_BUSY` when the copy was not made through our fault (`pdfium_run.ask`)."""
    from .pdf_render_check import render_refusal
    n, why, first, shape = _recorded_gate(data, pick)
    if why is not None:
        return Route(REFUSED, 0, None, None, why)
    if first is None:
        return Route(AS_IS, n, data, None, None)
    if shape is not None:
        return Route(REFUSED, 0, None, None, f'{first} (not a plain re-save: {shape})'[:200])
    copy, rebuilt = pdfium_copy(data) if failed is None else pdfium_copy(data, failed)
    if not copy:
        return Route(REFUSED, 0, None, None, f'{first} {NO_COPY}'[:200])
    if rebuilt:
        return Route(REFUSED, 0, None, None, f'{first} (not a plain re-save: the renderer rebuilt it)'[:200])
    m, copy_why = render_refusal(copy, pick)
    if copy_why is not None:
        return Route(REFUSED, 0, None, None, f'{first} (pdfium copy: {copy_why})'[:200])
    return Route(COPY, m, copy, data, first)
