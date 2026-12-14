"""Rendering a PDF upload's pages to PNG (pypdfium2, in a child process: `pdfium_run`) and the raster bounds.

Moved out of ``pdf_pages.py`` on 2026-12-08 (TD-958: that file passed the 600-line limit); ``pdf_pages`` re-exports
every name here, so every import through it is unchanged. A ``patch()`` must target THIS module: patching a private
helper or a raster constant on ``pdf_pages`` no longer changes a render (public names called through it are fine).

⚠ THE PIXEL BUDGET (2026-10-02). Page 1 used to be rendered at 200 DPI with no bound on the
page's size. One 2 MB scan-to-PDF salary slip carries a page box so large that the render asked
for more than 2 GiB, and the hourly stuck-read sweep killed the api instance three hours running
(Cloud Run "Memory limit of 2048 MiB exceeded"). A raster now never exceeds
``MAX_RASTER_SIDE_PX`` on its longer side (an A4 page still gets the full 200 DPI: 1654×2339),
and a page box past ``MAX_PAGE_SIDE_PT`` is refused outright rather than rendered.
"""
import logging
from typing import Optional

from . import pdf_render_check, pdfium_run, pdfium_worker
from .pdf_render_reason import refusal_code

#: The renders log under ``pdf_pages``' logger, as before the move (log filters and tests name it).
logger = logging.getLogger(f'{__package__}.pdf_pages')


RASTER_DPI = 200
#: Longest side of a rendered page, in pixels. 4,000 px square is 16 MP — 64 MB as RGBA, far
#: under the instance's 2 GiB — and A3 at 200 DPI (3308 px) still renders at full resolution.
MAX_RASTER_SIDE_PX = 4000
#: A page side past this (in PDF points; 20,000 pt is about 7 metres) is not a document page.
MAX_PAGE_SIDE_PT = 20000


def raster_scale(width_pt: float, height_pt: float) -> Optional[float]:
    """The render scale for a page of this size: 200 DPI, shrunk so the longer side stays within
    ``MAX_RASTER_SIDE_PX``. None for a page box that is empty or absurd — the caller refuses it."""
    return pdfium_worker.raster_scale(width_pt, height_pt, *_scale_args())


def _scale_args() -> list:
    """The raster bounds the pdfium child renders with (`pdfium_worker.raster_scale`)."""
    return [RASTER_DPI, MAX_RASTER_SIDE_PX, MAX_PAGE_SIDE_PT]


def _checked(data: bytes, pick, reason_out: Optional[list] = None) -> 'pdf_render_check.Route':
    """The route of the pages ``pick(count)`` names to pdfium (`pdf_render_check.render_route`; fix round 7, since
    round 8 a cheap pre-filter, the child's timeout is the safety line): the upload as it is, pdfium's own copy of a
    file refused only for being saved again (TD-952; the copy passed the whole gate), or refused (logged; its
    closed code, if any, put in ``reason_out``: `pdf_render_reason`)."""
    if reason_out is None:
        route = pdf_render_check.render_route(data, pick)
    else:
        route = pdf_render_check.render_route(data, pick, reason_out)
    if route.kind == pdf_render_check.REFUSED:
        logger.warning('PDF render refused: %s', route.reason)
        code = refusal_code(route.reason)
        if reason_out is not None and code:
            reason_out.append(code)
    elif route.kind == pdf_render_check.COPY:
        logger.warning('PDF rendered from pdfium copy (saved again, TD-952): %s', route.reason)
    return route


def _render(data: bytes, pages: list, n: int, account=None, reason_out: Optional[list] = None) -> list:
    """The PNGs of ``pages``, in order, each page rendered by its OWN pdfium child (2026-11-21), ending at the first
    page that fails or whose box is out of bounds (logged); [] when page 1 of ``pages`` fails.

    One page per child: a child's address space is capped (`pdfium_run.MEMORY_LIMIT_BYTES`, Linux), and an A4 400 dpi
    colour JPEG2000 page alone takes the child to about 270 MiB resident, so a 3-page letter rendered in ONE child died
    (exit -5 after 9-11 s) and gave no page at all. Each call is charged to the document's ONE time budget
    (`pdfium_run.DOC_BUDGET_S`), so N pages never get N x `pdfium_run.TIMEOUT_S`. The first call also asks the page
    count (`pdf_page_count` then spawns nothing), and page 1's call is the same question `pdf_first_page_png` asks,
    so the two readers share one child through `pdfium_run`'s memo. ``account``: the upload, when ``data`` is
    pdfium's copy of it (TD-952): the copy's children are charged to the upload's one budget. ``reason_out``: as
    `pdfium_run.ask`'s ``failed``."""
    out, pay = [], ({} if account is None else {'account': account})
    if reason_out is not None:
        pay['failed'] = reason_out
    for k, i in enumerate(pages):
        ops = [{'op': 'render', 'pages': [i], 'count': n, 'scale': _scale_args()}]
        answer = pdfium_run.ask(data, ops + [{'op': 'count'}] if k == 0 else ops, **pay)
        if answer is None or not answer[0]['pngs']:
            if answer is not None:
                logger.warning('PDF rasterise stopped on page %d: %s', i + 1, answer[0]['stop'])
            return out
        out.append(answer[0]['pngs'][0])
    return out


def pdf_first_page_png(data: bytes, reason_out: Optional[list] = None) -> Optional[bytes]:
    """Rasterise page 1 of a PDF to PNG bytes (~200 DPI, within the pixel budget above). None on
    failure / an absurd page box / a page `pdf_render_check` refuses / a pdfium child that fails or runs
    past its time limit (the caller's "cannot read" path). Page 1 only — bounds the Vision cost to 1 unit per doc.
    ``reason_out``: an empty list of the caller's own that receives at most one closed code saying why the answer is
    None (`pdf_render_reason.CODES`); still empty when no code fits."""
    route = _checked(data, lambda n: [0], reason_out)
    if route.count <= 0:
        return None
    pngs = _render(route.source, [0], route.count, route.account, reason_out)
    return pngs[0] if pngs else None


def pdf_page_pngs(data: bytes, max_pages: int) -> list:
    """The first ``max_pages`` pages of a PDF, each its OWN PNG (within the pixel budget) — the offer
    reader shows Gemini one image per page, so no page is shrunk to share one raster (offer exact-read
    S4, 2026-11-01). Each page is rendered by its own pdfium child (`_render`), so a page that fails never
    loses the pages before it. A page that fails ends the list there: the offer reader labels the k-th PNG
    page k (``later_prompt``) and pairs it with that page's text, so a later page never moves up into a
    failed page's place. [] when page 1 fails, on any failure before the render, or for a refused page."""
    route = _checked(data, lambda n: range(min(n, max(0, max_pages))))
    pages = list(range(min(route.count, max(0, max_pages))))
    return _render(route.source, pages, route.count, route.account) if pages else []


def pdf_page_count(data: bytes) -> int:
    """The number of pages in a PDF (pdfium's count); 0 when it cannot be opened or its child fails."""
    answer = pdfium_run.ask(data, [{'op': 'count'}])
    return answer[0]['count'] if answer else 0


#: The pages `pdf_pages_png` stacks: the first two and the LAST — a declaration form's approval box
#: ("Tandatangan dan Cap Rasmi") is often on its final page (#374 review round 3).
MAX_STACKED_PAGES = 3


def pdf_pages_png(data: bytes) -> Optional[bytes]:
    """ONE PNG of a PDF's pages stacked top to bottom — all of them up to `MAX_STACKED_PAGES`, else the
    first two and the last — so a single multimodal read sees the page that carries the approval. None on
    failure / an absurd page box / a pdfium child that fails or runs past its time limit (the caller then
    treats the read as not made)."""
    pick = (lambda n: list(range(n)) if n <= MAX_STACKED_PAGES else [0, 1, n - 1])
    route = _checked(data, pick)
    n = route.count
    if n <= 0:
        return None
    answer = pdfium_run.ask(route.source, [{'op': 'stack', 'pages': pick(n), 'count': n, 'scale': _scale_args()}],
                            **({} if route.account is None else {'account': route.account}))
    if answer and answer[0].get('stop'):
        logger.warning('PDF stacked rasterise stopped: %s', answer[0]['stop'])   # `pdfium_worker.blank_render`
    return answer[0]['png'] if answer else None
