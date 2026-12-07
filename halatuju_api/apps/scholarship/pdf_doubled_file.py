"""Item 4 batch 3 (2026-12-07): a file written twice is read as its first half.

One genuine offer letter is one whole PDF, A, written twice into one file: A + B, two halves of equal length. B is
A byte for byte except where its offsets count from the start of the file: each in-use row of its one
cross-reference table, and its startxref number, are A's plus len(A). Both readers read the B copies of the whole
file (pdfium trusts table B), but the gate saw two copies of every object and refused it ("a cross-reference row
that is not its one copy").

The rule (`first_half`; every condition must hold, else the file is judged whole, exactly as before):
1. the file is A + B, len(A) == len(B), both halves start with '%PDF-' (`_halves`);
2. A is one classic table and nothing else: 'startxref', 'trailer' and '%%EOF' once each, the table ('xref', one
   subsection '0 N', N rows of exactly 20 bytes: 10 digits, a space, 5 digits, a space, 'n' or 'f', a two-byte
   end) at A's startxref, then 'trailer', then 'startxref', its number (no leading zero: round 1), '%%EOF' and at
   most one line end to the end of A. Row 0 is free (offset 0, generation 65535), every other row in use, inside
   A before the table. No /Prev, /XRefStm or /Encrypt in the trailer, and no /XRef, /ObjStm, /Linearized or
   /Encrypt anywhere in A, written plainly or with '#' escapes (`_one_table`). Review round 1 (same day): (a) from
   'trailer' to 'startxref' is
   exactly 'trailer', white space, ONE flat dictionary and white space, nothing else (`_trailer_entries`: plain
   names, whole numbers, references, hex strings and flat arrays; no literal string, comment, '#' or inner
   dictionary). A stray '(' after the dictionary ran on into B when pdfium rebuilt the whole file. (b) The
   trailer's /Size is N, written plainly. (c) Every object header in A (`pdf_object_identity._STRICT`, the
   superset scan: in strings, streams and comments too) has a number from 1 to N-1, so every object of A has its
   row in use (all rows 1..N-1 are);
3. B equals A byte for byte, except each in-use row's 10-digit offset is A's plus len(A) and the startxref number
   is A's plus len(A) in as many digits (`_moved_copy`). The fields are found by parsing A's table from its raw
   bytes, never by a search over the file;
4. A alone passes the gate on the pages the gate's callers ever render (`_passes_alone`, `_alone_pages`): the
   first `ALONE_FIRST` and the last, as `pdf_render_check.render_refusal` judges them (the file-wide checks run
   on opening, whatever the pages). Review round 1: it read EVERY page of A (500 pages took 46 s in the web
   process). It is a belt, not the only check: once the rule fires the gate judges A with its own page pick, exactly
   as if A alone had been uploaded.
5. Then the gate's reader (`gate_bytes`, `pdf_layer_guards.GateReader`) and pdfium (`pdfium_bytes`,
   `pdfium_run.ask`) are both handed A, the way a byte-order mark is cut (`pdf_xref_rows.cut_bom`); so is the
   rebuild model (`pdf_rebuild_text.save_op`). Every reader of an upload opens it through those two, so no path
   reads the whole file once the rule fired.

Why the readers agree: B is a pure copy of A moved by len(A), so a reader of either half reads the same objects,
and both the gate and the renderer are handed A only. A byte-order mark before a doubled file is not the shape
(the file must start with '%PDF-'), so the two hand-offs (this one first, then the mark's) always give the same
bytes. Content-addressed memo (sha256 of the whole file): the same bytes always get the same answer.

What the rule costs (review round 2, same day). Its own checks run before any meter, so each is bounded by a cap
checked BEFORE the work it bounds; a file past a cap is not the shape and is judged whole, as before. Round 2
measured a file built to reach the loops (not a doubled file at all) at 2.7 s for 8 MB and 7.1 s for 20 MB in the
'#'-name loop (the gate on the same file: 0.8 s and 2.1 s), 1.5 s and 3.8 s in the trailer's token loop, and up to
327 MB of memory for one long '#' name. Order in `_one_table`, cheapest first: byte counts and finds over A; the
trailer region at most `MAX_TRAILER` bytes; the plain words; the tail and the table head (short matches); N at
most `MAX_ROWS` and the rows ending exactly at 'trailer'; the trailer's tokens (within `MAX_TRAILER`); the '#'
names (one C scan; at most `MAX_ESCAPED_NAMES` decoded, none longer than `MAX_NAME`); the N rows; the object
headers (one C scan; more than N-1 headers is refused at once). So before condition 4 the rule costs a fixed
number of linear scans of A plus Python steps bounded by the caps (at most about 4 KB of tokens, 256 short names,
100,000 rows and as many headers), and condition 3 copies A twice. Condition 4 then adds one ordinary, metered
gate pass on A (the first `ALONE_FIRST` pages and the last).
"""
import hashlib
import re
import threading
from collections import OrderedDict

from .pdf_object_identity import _STRICT as _HEADER
from .pdf_xref_rows import bom_frame, cut_bom

_PDF = b'%PDF-'
_END = rb'(?:\r\n|\r|\n)'
_TABLE_HEAD = re.compile(rb'xref(' + _END + rb')0 ([1-9][0-9]{0,5})\1')
_ROW = re.compile(rb'([0-9]{10}) ([0-9]{5}) ([nf])(?: \r| \n|\r\n)')
_TAIL = re.compile(rb'startxref' + _END + rb'([1-9][0-9]{0,9})' + _END + rb'%%EOF' + _END + rb'?')   # no leading 0
#: Words that would make A more than one plain table (anywhere in A) or the trailer more than a plain one.
_NOT_PLAIN = (b'/XRef', b'/ObjStm', b'/Linearized', b'/Encrypt')
_NOT_IN_TRAILER = (b'/Prev', b'/XRefStm', b'/Encrypt')
#: Condition 2a: the trailer region, and one token inside its dictionary. A name is letters and digits only (no '#'),
#: a number or 'R' may not run on into a letter or digit ('0R' is one word to a reader), a hex string has hex digits
#: only. Anything else in the dictionary (a '(', '%', '<<', '>>', '{') matches no token, so the trailer is refused.
_WS = rb'[\x00\t\n\x0c\r ]'
_TRAILER = re.compile(rb'trailer' + _WS + rb'+<<(.*?)>>' + _WS + rb'*', re.S)
_TOKEN = re.compile(rb'(' + _WS + rb'+)|/[A-Za-z][A-Za-z0-9]*|[0-9]+(?![A-Za-z0-9])|R(?![A-Za-z0-9])|[\[\]]'
                    rb'|<[0-9A-Fa-f]*>')
#: Condition 4's pages: the first ALONE_FIRST and the last. The gate's callers render at most the first 4 pages
#: (`vision.semester_read.MAX_PAGES`; the offer reader 3, the Vision route 1) or the first two and the last
#: (`pdf_pages.pdf_pages_png`).
ALONE_FIRST = 4
#: Review round 2: the caps on the rule's own work (module note), each checked before the work it bounds.
#: The trailer region, 'trailer' to 'startxref' (the genuine file's is 55 bytes; a plain trailer with an /ID is
#: well under 1 KB).
MAX_TRAILER = 4_096
#: N, the table's rows (the genuine file has 23); read from the head's digits before any row is read.
MAX_ROWS = 100_000
#: The '#' names decoded. Not a cap on '#' bytes: compressed stream data holds about one '#' in 256 bytes (the
#: genuine file's first half has 785 in 282 KB) but far fewer '#' names (53 there). A file with more is refused.
MAX_ESCAPED_NAMES = 256
#: A '#' name longer than this, as written, is refused before it is decoded: the PDF implementation limit on a
#: name (127 bytes; the genuine file's longest '#' name is 107).
MAX_NAME = 127
_ESCAPED_NAME = re.compile(rb'/[^\x00\t\n\x0c\r ()<>\[\]{}/%]*#[^\x00\t\n\x0c\r ()<>\[\]{}/%]*')
_HEX = re.compile(rb'#([0-9A-Fa-f]{2})')
_MEMO_SIZE = 16
_MEMO: 'OrderedDict[bytes, int]' = OrderedDict()
_LOCK = threading.Lock()


def gate_bytes(data):
    """(the bytes pypdf reads, whether pdfium rebuilds): `first_half` first, then the byte-order mark's frame."""
    return bom_frame(frame(data))


def pdfium_bytes(data):
    """The bytes pdfium reads: `first_half` first, then one byte-order mark cut."""
    return cut_bom(frame(data))


def frame(data):
    """A when ``data`` is a file written twice that the rule reads (`first_half`); else ``data`` as it is."""
    half = first_half(data)
    return data if half is None else half


def first_half(data):
    """A (bytes) when all four conditions hold (module note); else None."""
    if not _maybe(data):
        return None
    key = hashlib.sha256(data).digest()
    with _LOCK:
        hit = _MEMO.get(key)
        if hit is not None:
            _MEMO.move_to_end(key)
    if hit is None:
        hit = _judge(bytes(data))                       # outside the lock: two threads may both judge, same answer
        with _LOCK:
            _MEMO[key] = hit
            while len(_MEMO) > _MEMO_SIZE:
                _MEMO.popitem(last=False)
    return bytes(data[:hit]) if hit else None


def memo_clear() -> None:
    with _LOCK:
        _MEMO.clear()


def _maybe(data) -> bool:
    """The cheap part of condition 1, so a normal upload pays nothing more."""
    if not isinstance(data, (bytes, bytearray)) or len(data) % 2 or len(data) < 2 * len(_PDF):
        return False
    half = len(data) // 2
    return data[:5] == _PDF and data[half:half + 5] == _PDF


def _judge(data: bytes) -> int:
    """len(A) when the rule reads the file as A, else 0. Never raises: anything unexpected is 0 (judged whole)."""
    try:
        halves = _halves(data)
        if halves is None:
            return 0
        a, b = halves
        table = _one_table(a)
        if table is None or not _moved_copy(a, b, table):
            return 0
        return len(a) if _passes_alone(a) else 0
    except Exception:       # the file is then judged whole, as before
        return 0


def _halves(data: bytes):
    """Condition 1: (A, B), two halves of equal length, each starting with '%PDF-'; else None."""
    if not _maybe(data):
        return None
    half = len(data) // 2
    return data[:half], data[half:]


def _one_table(a: bytes):
    """Condition 2: (the in-use rows' offset positions and values, the startxref number's position and digits) when
    A is one plain classic table and nothing else (module note); else None. Review round 2: cheapest checks first,
    and every loop after a cap that bounds it (module note, 'What the rule costs')."""
    if any(a.count(w) != 1 for w in (b'startxref', b'trailer', b'%%EOF')) or a.count(b'xref') != 2:
        return None
    at, tr = a.find(b'startxref'), a.find(b'trailer')
    if not tr < at or at - tr > MAX_TRAILER:
        return None
    if any(w in a for w in _NOT_PLAIN):
        return None
    tail = _TAIL.fullmatch(a, at)
    if not tail:
        return None
    start = int(tail.group(1))
    head = _TABLE_HEAD.match(a, start)
    if not head:
        return None
    count, p = int(head.group(2)), head.end()
    if count > MAX_ROWS or p + 20 * count != tr:        # the N rows run from the head exactly up to 'trailer'
        return None
    trailer = a[tr:at]
    if any(w in trailer for w in _NOT_IN_TRAILER):
        return None
    entries = _trailer_entries(trailer)
    if entries is None or entries.get(b'/Size') != (b'%d' % count,) or _escaped_structure(a):
        return None
    used = _table_rows(a, p, count, start)
    if used is None or not _headers_in_table(a, count):
        return None
    return used, tail.start(1), tail.group(1)


def _table_rows(a: bytes, p: int, count: int, start: int):
    """The N rows from ``p`` (N at most `MAX_ROWS`, checked before): [(an in-use row's offset position, its offset)]
    when row 0 is exactly the free row and every other row is in use inside A before the table; else None."""
    used = []
    for i in range(count):
        row = _ROW.fullmatch(a, p + 20 * i, p + 20 * i + 20)
        if not row:
            return None
        off, gen, kind = int(row.group(1)), int(row.group(2)), row.group(3)
        if i == 0:
            if (off, gen, kind) != (0, 65535, b'f'):
                return None
        elif kind != b'n' or not 0 < off < start:
            return None
        else:
            used.append((p + 20 * i, off))
    return used


def _trailer_entries(trailer: bytes):
    """Condition 2a: {key: its value's tokens} when ``trailer`` is exactly 'trailer', white space, ONE flat
    dictionary and white space; else None. A value is a whole number, a reference 'k g R', a name, a hex string or a
    flat array of those tokens; a key given twice is refused. Its caller keeps ``trailer`` within `MAX_TRAILER`
    bytes, and each token is looked at a fixed number of times (round 2: an array no longer searches the rest)."""
    whole = _TRAILER.fullmatch(trailer)
    if not whole:
        return None
    inner, tokens, i = whole.group(1), [], 0
    while i < len(inner):
        m = _TOKEN.match(inner, i)
        if not m:
            return None
        if m.group(1) is None:
            tokens.append(m.group())
        i = m.end()
    entries, i = {}, 0
    while i < len(tokens):
        key, i = tokens[i], i + 1
        if not key.startswith(b'/') or key in entries or i == len(tokens):
            return None
        if tokens[i] == b'[':
            end = i + 1
            while end < len(tokens) and tokens[end] not in (b'[', b']'):
                end += 1
            if end == len(tokens) or tokens[end] == b'[':      # unclosed, or nested
                return None
            width = end + 1 - i
        elif tokens[i + 2:i + 3] == [b'R'] and tokens[i].isdigit() and tokens[i + 1].isdigit():
            width = 3
        elif tokens[i] in (b']', b'R'):
            return None
        else:
            width = 1
        entries[key], i = tuple(tokens[i:i + width]), i + width
    return entries


def _headers_in_table(a: bytes, count: int) -> bool:
    """Condition 2c: every object header in A (`_HEADER`, found anywhere: in strings, streams and comments too) has a
    number from 1 to N-1, so each has its row in use. Round 2: at most N-1 headers (more means two headers of one
    number), so the loop stops by its N-th header."""
    for k, m in enumerate(_HEADER.finditer(a), 1):
        num = m.group(1)
        if k >= count or len(num) > 7 or not 0 < int(num) < count:
            return False
    return True


def _escaped_structure(a: bytes) -> bool:
    """A name written with '#' escapes that decodes to one of the words condition 2 keeps out. Round 2: more than
    `MAX_ESCAPED_NAMES` such names, or one longer than `MAX_NAME` as written, also counts (refused before it is
    decoded), so at most `MAX_ESCAPED_NAMES` short names are ever decoded."""
    if b'#' not in a:
        return False
    for k, m in enumerate(_ESCAPED_NAME.finditer(a)):
        if k >= MAX_ESCAPED_NAMES or m.end() - m.start() > MAX_NAME:
            return True
        name = _decode(m.group())
        if any(w in name for w in _NOT_PLAIN):
            return True
    return False


def _decode(name: bytes) -> bytes:
    """A name with each '#' and two hex digits (either case) turned into its byte."""
    return _HEX.sub(lambda h: bytes([int(h.group(1), 16)]), name)


def _moved_copy(a: bytes, b: bytes, table) -> bool:
    """Condition 3: B is A with each in-use row's offset and the startxref number moved by len(A), every other byte
    equal (the free row too)."""
    used, at, digits = table
    shift, want = len(a), bytearray(a)
    for pos, off in used:
        field = b'%010d' % (off + shift)
        if len(field) != 10:
            return False
        want[pos:pos + 10] = field
    moved = b'%d' % (int(digits) + shift)
    if len(moved) != len(digits):
        return False
    want[at:at + len(digits)] = moved
    return bytes(want) == b


def _passes_alone(a: bytes) -> bool:
    """Condition 4: half A alone passes the gate on `_alone_pages` (module note: a bounded belt)."""
    from .pdf_render_check import render_refusal
    return render_refusal(a, _alone_pages)[1] is None


def _alone_pages(n: int) -> list:
    """The pages condition 4 judges: the first `ALONE_FIRST` and the last, at most ALONE_FIRST + 1 of any file."""
    return sorted(set(range(min(n, ALONE_FIRST))) | ({n - 1} if n > 0 else set()))
