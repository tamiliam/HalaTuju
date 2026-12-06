"""TD-697 (2026-12-07): what a JBIG2 image costs pdfium to render, read from its segment headers.

`pdf_render_check` charges every image it meets before pdfium renders the page. A JBIG2 image (a scanner's 1-bit
page, or the 1-bit mask over a colour scan) is decoded by pdfium's own JBIG2 decoder (`CJBig2_Context`), whose
cost the PDF dictionary does not tell, and a byte cap alone does not bound it either (TD-697 recorded a 1 MB
stream of empty segments holding the child to its 20 s kill). So the stream is WALKED here, by its segment headers only (ITU-T T.88
section 7.2, the PDF "embedded" form: no file header, segments in sequence), and allowed only in the narrow shape
a plain bilevel scan uses; anything else is refused. Nothing is decoded here.

The shape (`jbig2_charge`): /JBIG2Decode is the image's ONLY filter; 1 bit a pixel (an /ImageMask, or one
component of 1 bit); every segment is one of `SEGMENT_TYPES` (page information first and once, immediate generic
regions inside the page, end of stripe, end of page, end of file); every segment's data length is known and fits
in the stream, with no byte left after the last segment; at most `MAX_SEGMENTS` segments and `MAX_REFERRED`
referred-to segments each (the short form only). Symbol dictionaries and text regions (types 0, 4, 6, 7),
halftones, refinements and intermediate regions are refused: their decode cost (each symbol's size, each
instance) is coded in the arithmetic data, so the headers cannot bound it. /JBIG2Globals (a dictionary
/DecodeParms, or a one-entry array holding one) may hold only end-of-file segments (`GLOBAL_SEGMENT_TYPES`): with
no symbol dictionary allowed, a page can use nothing else from them, and a page information segment in the
globals would make pdfium allocate a page of the size it claims. The globals stream may be stored as is or under
one FlateDecode with no predictor, inflated here only up to `MAX_GLOBALS_BYTES`.

How pdfium reads it (`core/fxcodec/jbig2/JBig2_Context.cpp`, read 2026-12-07): the page buffer is the size the PDF
dictionary gives (`GetFirstPage`: `buf_specified_`), filled once per page information segment; each generic region
is decoded at its OWN size (region info width x height; a short data stream only ends it sooner, so the size is
the bound) and then composed onto the page. So each image is charged (1) pixels: the LARGEST of the
dictionary's /Width x /Height, the page information's size and each region's, through the usual image caps; and
(2) its JBIG2 decode work (`_work`): the dictionary's pixels (the page fill) plus every region's pixels plus
`_SEGMENT_WORK` a segment, capped per page (`MAX_PAGE_JBIG2_WORK`) and over the pages one gate call checks
(`MAX_DOC_JBIG2_WORK`), like `pdf_jpx`.
"""
import zlib

from .pdf_jpx import _predicted
from .pdf_layer_guards import OverBudget, _get

JBIG2 = '/JBIG2Decode'
PAGE_INFO, END_OF_PAGE, END_OF_STRIPE, END_OF_FILE = 48, 49, 50, 51
#: Immediate generic region and immediate lossless generic region. Intermediate (36) is refused: pdfium keeps
#: its decoded image in memory for every such segment.
GENERIC_REGIONS = frozenset((38, 39))
SEGMENT_TYPES = frozenset((PAGE_INFO, END_OF_PAGE, END_OF_STRIPE, END_OF_FILE)) | GENERIC_REGIONS
GLOBAL_SEGMENT_TYPES = frozenset((END_OF_FILE,))
#: Segments in one stream (the image's, or its globals'). The genuine fixture letter has 2 (page information and
#: one generic region); a striped scan has 2 a stripe (a region and an end of stripe), so 256 allows a page in
#: 127 stripes. This is what refuses the flood of empty segments (a 1 MB stream holds about 95,000).
MAX_SEGMENTS = 256
#: Referred-to segments of one segment: the short form only (at most 4). The long form (a 29-bit count) is refused.
MAX_REFERRED = 4
#: The inflated (or stored) /JBIG2Globals stream: end-of-file segments only, 11 bytes each, so far more than enough.
MAX_GLOBALS_BYTES = 65_536
#: The data length a segment of each type must have, or the least it may have (a region: its region info, 17
#: bytes, and its flags, 1 byte, then 8 adaptive-template bytes for template 0 or 2 for the others, none for MMR).
_PAGE_INFO_LENGTH, _END_OF_STRIPE_LENGTH, _REGION_HEAD = 19, 4, 18
_UNKNOWN_LENGTH = 0xFFFFFFFF
#: JBIG2 decode work on one page, and summed over the pages one gate call checks (at most 3 in production). Measured
#: in the Linux child (WSL, 256 MiB, 200 DPI render, pdfium_run.ask without the gate, 2026-12-07), regions of
#: random arithmetic data long enough to decode to the last row (the slowest case; an MMR or a short region stops
#: sooner), times for one child a page / the 3-page stack: the fixture letter's mask, A4 300 DPI (work 17.4
#: million) 2.4 s with its JPX image; A4 300 DPI, templates 0-3, TPGDON 0.9-3.7 s; A4 600 DPI, 4960 x 7014 (69.6
#: million, the largest genuine page: the page cap sits just above it) 1.6-2.5 s; one page with 7 full A4 300 DPI
#: regions (69.7 million) 4.4 s; three 5000 x 7000 pages (210 million, three of the largest page: the document
#: cap sits just above it) 9.5 s / 6.1 s; past the caps, one 8480 x 8480 page (144 million) 4.5 s, two of them
#: (288 million) 9.7 s / 9.3 s, all inside the 256 MiB limit.
MAX_PAGE_JBIG2_WORK = 75_000_000
MAX_DOC_JBIG2_WORK = 215_000_000
#: Work charged per segment (its parse, and a region's decoder set-up: 65,536 contexts at template 0). Measured as
#: above: 254 small regions on one A4 300 DPI page rendered in 0.7 s; at `MAX_SEGMENTS` this charges 5.1 million.
_SEGMENT_WORK = 20_000


class _Unread(ValueError):
    """The JBIG2 data is outside the allowed shape (the caller refuses the image)."""


def jbig2_charge(img, before, px, bits, one_bit):
    """(pixels, bits per pixel, decode work) to charge a JBIG2 image whose dictionary says ``px`` and ``bits``;
    ``before``: the filters before /JBIG2Decode; ``one_bit``: the image is 1 bit a pixel (an /ImageMask, or one
    component of 1 bit). Raises `_Unread` (a ValueError) naming why when the image is outside the allowed shape."""
    if before:
        raise _Unread('a JBIG2 image with another filter')
    if not one_bit:
        raise _Unread('a JBIG2 image that is not 1 bit a pixel')
    largest, work = walk(img._data, SEGMENT_TYPES)
    globals_ = _globals(img)
    if globals_ is not None:
        g_largest, g_work = walk(globals_, GLOBAL_SEGMENT_TYPES)
        largest, work = max(largest, g_largest), work + g_work
    return max(px, largest), max(bits, 1), px + work


def charge_document(doc: dict, work: int, limits: bool) -> None:
    """Add one JBIG2 image's decode work to the total of the gate call (``doc``, shared by the pages it checks)."""
    doc['jbig2_work'] = doc.get('jbig2_work', 0) + work
    if limits and doc['jbig2_work'] > MAX_DOC_JBIG2_WORK:
        raise OverBudget('past the render JBIG2 document cap')


def _globals(img):
    """The /JBIG2Globals stream's bytes as pdfium decodes them, or None when there is none. Found in a dictionary
    /DecodeParms or a one-entry array holding one dictionary; stored as is or under one FlateDecode with no
    predictor, at most `MAX_GLOBALS_BYTES`. Any other shape raises `_Unread`."""
    from pypdf.generic import StreamObject
    parms = _get(img, '/DecodeParms')
    if isinstance(parms, list):
        if len(parms) != 1:
            raise _Unread('a JBIG2 image whose /DecodeParms array is not one entry')
        parms = parms[0].get_object() if hasattr(parms[0], 'get_object') else parms[0]
    if parms is None:
        return None
    if not isinstance(parms, dict):
        raise _Unread('a JBIG2 image whose /DecodeParms is not a dictionary')
    if '/JBIG2Globals' not in parms:
        return None
    stream = _get(parms, '/JBIG2Globals')
    if not isinstance(stream, StreamObject):
        raise _Unread('JBIG2 globals that are not a stream')
    filters = _get(stream, '/Filter')
    filters = [str(f) for f in filters] if isinstance(filters, list) else [] if filters is None else [str(filters)]
    if not filters:
        data = stream._data
    elif filters == ['/FlateDecode'] and not _predicted(stream):
        try:
            data = zlib.decompressobj().decompress(stream._data, MAX_GLOBALS_BYTES + 1)
        except zlib.error:
            raise _Unread('JBIG2 globals that do not inflate') from None
    else:
        raise _Unread('JBIG2 globals with a filter other than one plain FlateDecode')
    if len(data) > MAX_GLOBALS_BYTES:
        raise OverBudget('JBIG2 globals past the render cap')
    return data


def walk(data: bytes, allowed: frozenset) -> tuple:
    """(the largest pixels any segment claims, decode work of the segments) of the JBIG2 data ``data``, read by
    its segment headers only (T.88 7.2.2-7.2.7, as pdfium's `ParseSegmentHeader` reads them). Raises `_Unread`
    for anything outside the allowed shape; stops at `MAX_SEGMENTS`, so its time is bounded whatever ``data``
    holds. ``allowed``: `SEGMENT_TYPES` for an image's stream, `GLOBAL_SEGMENT_TYPES` for its globals."""
    at, n, largest, work, page, ended = 0, 0, 0, 0, None, False
    while at < len(data):
        n += 1
        if n > MAX_SEGMENTS:
            raise _Unread('a JBIG2 image with too many segments')
        kind, body, length = _header(data, at)
        if kind not in allowed:
            raise _Unread(f'a JBIG2 segment type outside the whitelist ({kind})')
        if ended and kind != END_OF_FILE:
            raise _Unread('a JBIG2 segment after the end of the page')
        if length == _UNKNOWN_LENGTH or body + length > len(data):
            raise _Unread('a JBIG2 segment whose length does not fit the stream')
        seg = data[body:body + length]
        work += _SEGMENT_WORK
        if kind == PAGE_INFO:
            if page is not None or length != _PAGE_INFO_LENGTH:
                raise _Unread('a JBIG2 page information segment the check cannot follow')
            page = _u32(seg, 0), _u32(seg, 4)
            if not (0 < page[0] < _UNKNOWN_LENGTH and 0 < page[1] < _UNKNOWN_LENGTH):
                raise _Unread('a JBIG2 page of no size or of unknown height')
            largest = max(largest, page[0] * page[1])
        elif kind in GENERIC_REGIONS:
            px = _region(seg, page)
            largest, work = max(largest, px), work + px
        elif kind == END_OF_STRIPE:
            if page is None or length != _END_OF_STRIPE_LENGTH:
                raise _Unread('a JBIG2 end of stripe the check cannot follow')
        elif length != 0:                               # end of page, end of file: no data
            raise _Unread('a JBIG2 end segment with data')
        else:
            ended = True                                # pdfium stops reading at either
        at = body + length
    return largest, work


def _header(data: bytes, at: int) -> tuple:
    """(segment type, offset of its data, data length) of the segment header at ``at`` (T.88 7.2): segment number
    (4 bytes); flags (1: the type in the low 6 bits, bit 6 a 4-byte page association); the referred-to count in the
    top 3 bits of the next byte (short form, at most 4; 7 is the long form, refused; 5 and 6 are invalid), then
    that many referred-to segment numbers, each 1 byte when this segment's number is at most 256, 2 at most 65536,
    else 4, each below this segment's number; the page association (1 or 4 bytes); the data length (4)."""
    if at + 6 > len(data):
        raise _Unread('a JBIG2 segment header cut off')
    number, flags, count = _u32(data, at), data[at + 4], data[at + 5] >> 5
    if count > MAX_REFERRED:
        raise _Unread('a JBIG2 segment referring to too many segments')
    width = 4 if number > 65536 else 2 if number > 256 else 1
    o = at + 6
    if o + count * width + (4 if flags & 0x40 else 1) + 4 > len(data):
        raise _Unread('a JBIG2 segment header cut off')
    for _ in range(count):
        if int.from_bytes(data[o:o + width], 'big') >= number:
            raise _Unread('a JBIG2 segment referring to a later one')
        o += width
    o += 4 if flags & 0x40 else 1
    return flags & 0x3F, o + 4, _u32(data, o)


def _region(seg: bytes, page) -> int:
    """The pixels of one immediate generic region (T.88 7.4.1 region info, 7.4.6.2 flags): width x height, which
    pdfium decodes whatever its data. The region must lie inside the page information's page."""
    if page is None:
        raise _Unread('a JBIG2 region before the page information')
    if len(seg) < _REGION_HEAD:
        raise _Unread('a JBIG2 region the check cannot follow')
    w, h, x, y = (_u32(seg, o) for o in (0, 4, 8, 12))
    flags = seg[17]
    need = _REGION_HEAD + (0 if flags & 1 else 8 if not flags & 6 else 2)
    if len(seg) < need:
        raise _Unread('a JBIG2 region the check cannot follow')
    if not (0 < w and 0 < h and x + w <= page[0] and y + h <= page[1]):
        raise _Unread('a JBIG2 region outside its page')
    return w * h


def _u32(data: bytes, at: int) -> int:
    return int.from_bytes(data[at:at + 4], 'big')
