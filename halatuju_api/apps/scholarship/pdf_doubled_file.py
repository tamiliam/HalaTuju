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
   end) at A's startxref, then 'trailer', then 'startxref', its number, '%%EOF' and at most one line end to the end
   of A. Row 0 is free (offset 0, generation 65535), every other row in use, inside A before the table. No /Prev,
   /XRefStm or /Encrypt in the trailer, and no /XRef, /ObjStm, /Linearized or /Encrypt anywhere in A, written
   plainly or with '#' escapes (`_one_table`);
3. B equals A byte for byte, except each in-use row's 10-digit offset is A's plus len(A) and the startxref number
   is A's plus len(A) in as many digits (`_moved_copy`). The fields are found by parsing A's table from its raw
   bytes, never by a search over the file;
4. A alone passes the whole gate: `pdf_render_check.render_refusal(A)` is None (`_passes_alone`).
5. Then the gate's reader (`gate_bytes`, `pdf_layer_guards.GateReader`) and pdfium (`pdfium_bytes`,
   `pdfium_run.ask`) are both handed A, the way a byte-order mark is cut (`pdf_xref_rows.cut_bom`); so is the
   rebuild model (`pdf_rebuild_text.save_op`). Every reader of an upload opens it through those two, so no path
   reads the whole file once the rule fired.

Why the readers agree: B is a pure copy of A moved by len(A), so a reader of either half reads the same objects,
and both the gate and the renderer are handed A only. A byte-order mark before a doubled file is not the shape
(the file must start with '%PDF-'), so the two hand-offs (this one first, then the mark's) always give the same
bytes. Content-addressed memo: the same bytes always get the same answer.
"""
import hashlib
import re
import threading
from collections import OrderedDict

from .pdf_xref_rows import bom_frame, cut_bom

_PDF = b'%PDF-'
_END = rb'(?:\r\n|\r|\n)'
_TABLE_HEAD = re.compile(rb'xref(' + _END + rb')0 ([1-9][0-9]{0,5})\1')
_ROW = re.compile(rb'([0-9]{10}) ([0-9]{5}) ([nf])(?: \r| \n|\r\n)')
_TAIL = re.compile(rb'startxref' + _END + rb'([0-9]{1,10})' + _END + rb'%%EOF' + _END + rb'?')
#: Words that would make A more than one plain table (anywhere in A) or the trailer more than a plain one.
_NOT_PLAIN = (b'/XRef', b'/ObjStm', b'/Linearized', b'/Encrypt')
_NOT_IN_TRAILER = (b'/Prev', b'/XRefStm', b'/Encrypt', b'#')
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
    A is one plain classic table and nothing else (module note); else None."""
    if any(a.count(w) != 1 for w in (b'startxref', b'trailer', b'%%EOF')) or a.count(b'xref') != 2:
        return None
    if any(w in a for w in _NOT_PLAIN) or _escaped_structure(a):
        return None
    at = a.find(b'startxref')
    tail = _TAIL.fullmatch(a, at)
    if not tail:
        return None
    start = int(tail.group(1))
    head = _TABLE_HEAD.match(a, start)
    if not head:
        return None
    count, p = int(head.group(2)), head.end()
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
    rest = p + 20 * count
    if not a.startswith(b'trailer', rest):
        return None
    trailer = a[rest:at]
    if any(w in trailer for w in _NOT_IN_TRAILER) or not trailer.rstrip(b'\x00\t\n\x0c\r ').endswith(b'>>'):
        return None
    return used, tail.start(1), tail.group(1)


def _escaped_structure(a: bytes) -> bool:
    """A name written with '#' escapes that decodes to one of the words condition 2 keeps out."""
    for m in _ESCAPED_NAME.finditer(a):
        name = _HEX.sub(lambda h: bytes([int(h.group(1), 16)]), m.group())
        if any(w in name for w in _NOT_PLAIN):
            return True
    return False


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
    """Condition 4: half A alone passes the whole gate, every page."""
    from .pdf_render_check import render_refusal
    return render_refusal(a, lambda n: range(n))[1] is None
