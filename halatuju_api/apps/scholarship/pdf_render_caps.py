"""The caps and whitelists of the render pre-filter (`pdf_render_check`).

Moved out of ``pdf_render_check.py`` on 2026-12-08 (TD-958: that file passed the 600-line limit); it re-exports
every name here, so every import and ``patch()`` target through it is unchanged.
"""

# ── Caps: about 2x the corpus maximum. Each "corpus" figure is the real maximum over the 533 PDFs' pages 1-3 and
#    last (778 pages), measured 2026-11-19 on pypdf 5.9.0 and 6.21.4 alike.
#: One image, decoded (width x height x components x bits / 8). corpus: 107,298,900 (a phone photo).
MAX_IMAGE_BYTES = 215_000_000
#: Decoded image bytes summed over every image DRAW on one page. corpus: 107,298,900.
MAX_PAGE_IMAGE_BYTES = 215_000_000
#: The same in pixels, one image and summed over a page's draws (a 1-bit scan is small in bytes, not in
#: pixels). corpus: 35,766,300 (the same phone photo).
MAX_IMAGE_PX = 72_000_000
MAX_PAGE_IMAGE_PX = 72_000_000
#: Device pixels painted on one page (an A4 page at 200 DPI is 3.87 million). corpus: 66,684,674.
MAX_PAGE_PAINT_PX = 135_000_000
#: Content operations walked on one page, a form's on each call. corpus: 52,913.
MAX_PAGE_OPS = 110_000
#: Content tokens (operands + operators) read on one page. corpus: 257,493.
MAX_PAGE_TOKENS = 520_000
#: Type 3 glyph operations on one page: each glyph shown x the most operations in one glyph of its font.
#: corpus: 198,009.
MAX_PAGE_GLYPH_OPS = 400_000
#: Objects painted under a blend mode other than Normal on one page (corpus: 0; pdfium's cost grows with the
#: square: 16 full-page fills took 4.7 s, 32 took 20 s).
MAX_BLEND_PAINTS = 8
#: One tiling cell in device pixels (corpus: 3,866,977), and the tiles one page draws (corpus: 1; the cap
#: leaves room for a real background pattern, still well under a second of rendering).
MAX_CELL_PX = 8_000_000
MAX_TILES = 1_000
#: Image filters the corpus uses. Anything else (LZW, ...): refused. Since TD-692 JPEG2000 (`JPX`) is
#: allowed too, as an image's last filter only: genuine scanned letters use it (2 of the 870 fixture PDFs). Since
#: TD-697 JBIG2 is allowed as an image's ONLY filter, in the shape `pdf_jbig2` walks (1 genuine fixture letter has
#: a JBIG2 mask).
IMAGE_FILTERS = frozenset(('/DCTDecode', '/FlateDecode', '/CCITTFaxDecode', '/RunLengthDecode', '/ASCII85Decode'))
#: Shadings (shading type: function types) the corpus uses: axial, exponential or stitched exponential.
SHADINGS = frozenset(('2:2', '2:3[2,2,2]'))
#: A Type 3 font's glyph procedures (corpus: at most 68 in a font, 9,040 bytes and 189 operations in one,
#: a path only).
MAX_TYPE3_GLYPHS = 256
MAX_GLYPH_BYTES = 20_000
#: The round 6 load whitelist (pdf_pdfium_load.GLYPH_OPS) without q Q cm, so a glyph box is its path box.
_GLYPH_OPS = frozenset(b'd0 d1 m l c v y h re f* f n W* W'.split())
# ── Fix round 11 (2026-11-20): three shapes that kept pdfium busy for seconds were refused only by the child's
#    time limit, so the answer depended on the machine's speed (a faster build machine rendered one in time).
#    Each is now refused here, the same on every machine; the time limit stays the backstop. Caps far above the
#    corpus maxima. CORRECTED by TD-692: the round's "0 of 832 fixture PDFs (1,205 pages) refused" came from a
#    `page_cost(limits=False)` probe, which skips the whitelists. Through the real gate, `render_refusal(data,
#    lambda n: range(min(n, 30)))` over every fixture PDF (870 by then, `eval/render_check_corpus.py`), this
#    `pdf_render_check` as of round 11 refused 4: 1 empty file, 2 genuine letters with a JPEG2000 image ("an image filter
#    outside the whitelist") and 1 whose CFF font program is ASCIIHex-encoded (`pdf_pdfium_load`: "a stream
#    filter outside the whitelist"). None was refused by a round 11 cap. After TD-692: 1 (the empty file).
#: The largest a visible glyph is drawn: its font size times the text and graphics matrices' stretch, in points
#: (an A4 page is 842 pt tall). corpus: 60. A 3000 pt glyph shown 18,000 times kept pdfium busy for seconds.
MAX_FONT_PT = 1_500
#: Clipping paths in effect at once (nested, each limiting the next: pdfium intersects them for every later
#: paint; corpus: 6), and clipping paths set on one page in all (corpus: 374). 2,000 nested triangle clips took
#: seconds; 10,500 side by side, 2 s.
MAX_CLIP_DEPTH = 64
MAX_PAGE_CLIPS = 5_000
#: Annotations on one page (corpus: 5; 225 PDFs carry some). Their normal appearance streams are walked like a
#: form and charged to the page's caps (an appearance stream filling the page 40,000 times took seconds).
MAX_PAGE_ANNOTS = 500
_SHOWS = frozenset((b'Tj', b'TJ', b"'", b'"'))
_COMPONENTS = {'/DeviceGray': 1, '/CalGray': 1, '/Indexed': 1, '/Separation': 1, '/DeviceRGB': 3, '/CalRGB': 3,
               '/Lab': 3, '/DeviceCMYK': 4}
_PAINT = frozenset((b'f', b'F', b'f*', b'B', b'B*', b'b', b'b*', b'S', b's'))
_STROKE = frozenset((b'B', b'B*', b'b', b'b*', b'S', b's'))
_MAX_DEPTH = 8
_MAX_CONTENT_BYTES = 8_000_000
