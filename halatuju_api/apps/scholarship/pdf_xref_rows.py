"""OCR-12 review round 1 (2026-11-24): EVERY cross-reference row of the file, in every section, for
`pdf_object_identity`.

pypdf keeps one row per (generation, number), the newest, and only rows of type 'n'; pdfium keys rows by number
alone (the newest wins, in any generation) and takes any type but 'f' as in use. So a row pypdf overrides or
ignores can be the one pdfium follows (a newer row of type 'x', or of another generation, pointing at the '3' of
'13 0 obj'). This walk reads the chain the way both start it (`pdfium_startxref`, which must be pypdf's own
start too, then each /Prev and /XRefStm, newest first) and keeps every row it meets. A classic table is read
both as pypdf reads it (a row realigned at a CR or LF) and as pdfium does (20 bytes a row from the subsection
start), and both readings are kept. Review round 2: the walk reads the WHOLE chain or refuses the file. A start
pdfium cannot find, a link to where no section starts, a loop, a link that is not a whole number: pdfium then
rebuilds from bytes this walk has not read (or follows a chain pypdf does not), so the file is refused. /Prev 0
ends the chain and /XRefStm 0 is no link (both readers). Round 3: a start pdfium cannot find (a long tail) is a
rebuild from the object headers, which the one-header rule covers: the walk then reads pypdf's chain. Offsets
pdfium follows count from its header (bytes before '%PDF'). All work is charged.
"""
import io
import re

from pypdf.generic import ArrayObject, StreamObject, read_object

#: The most rows one file may hold across its sections (memory bound). The corpus max is a few thousand.
MAX_ROWS = 200_000
MAX_SECTIONS = 1_000
_ROW_WORK = 300                # one row parsed and kept (pdf_layer_guards._ROW_WORK)
_SECTION_WORK = 3_000          # one section found and its dictionary parsed (about one counted read)
_WS = b'\x00\t\n\x0c\r '
_LEAD = re.compile(rb'(?:[\x00\t\n\x0c\r ]|%[^\r\n]*)*')
#: pdfium's byte classes (fpdf_parser_utility.cpp): white space (0x80 and 0xff too), number bytes, delimiters.
_P_WHITE = frozenset(b'\x00\t\n\x0c\r \x80\xff')
_P_NUMERIC = frozenset(b'0123456789+-.')
_P_DELIM = frozenset(b'%()/<>[]{}')
_KEYWORD = b'startxref'
_TAIL_LIMIT = 4096             # pdfium searches back this far from the end for 'startxref'
_HEADER_SIZE = 9               # pdfium rebuilds when the start is below this
_HEADER_LIMIT = 1024           # pdfium takes the first '%PDF' at offsets 0 to this (probe)
_SUBSECTION = re.compile(rb'(\d{1,10})[\x00\t\x0c ]+(\d{1,10})')
_STREAM_HEAD = re.compile(rb'(\d{1,10})[\x00\t\n\x0c\r ]+(\d{1,5})[\x00\t\n\x0c\r ]+obj')
#: Item 4 batch 2, review round 2: the shifted-rows table read byte for byte (`Walk._plain_table`). 'xref', a line
#: end, '1 N' in plain digits, the same line end; then N rows of exactly 20 bytes (10 digits, a space, 5 digits, a
#: space, 'n' or 'f', a space, that line end); then 'trailer'. One line end throughout: CR (the genuine files) or
#: LF (the PDF standard's other one-byte end).
_PLAIN_HEAD = re.compile(rb'xref([\r\n])1 ([1-9][0-9]{0,9})\1')
_PLAIN_ROW = re.compile(rb'[0-9]{10} [0-9]{5} [nf] ')
#: TD-948: the one row grammar of EVERY classic table, on every route (`Walk._table`). 10 digits, a space, 5 digits,
#: a space, then the kind byte ('n' or 'f'), then one of the three standard two-byte ends. Read at pdfium's place
#: (20 bytes a row from the subsection start). In such a row pypdf reads the same 20 bytes (it starts on a digit, so
#: it does not realign, and the row ends in CR or LF, so it does not step back), splits bytes 0-15 at the one space
#: into the same two numbers pdfium's atoi reads (each stops at that space), and reads the same kind byte.
_ROW_BODY = re.compile(rb'[0-9]{10} [0-9]{5} ')
_ROW_ENDS = (b' \n', b' \r', b'\r\n')
#: The bytes allowed between the table's words: after 'xref' (one at least), after a subsection's count (one at
#: least) and after the last row (none or more). Both readers skip them alike; no comment, no other white space.
_TABLE_GAP = frozenset(b' \r\n')
ODD_ROW = 'a cross-reference row the gate and the renderer may read differently'
ODD_TABLE = 'a cross-reference table the gate and the renderer may read differently'
#: A row: (section rank, kind, a, b). Kind 'n' in use (a offset, b generation), 'f' free, 'p' packed (a stream,
#: b index, generation 0), '?' a type neither reader agrees on. Rank 0 is the newest section; a hybrid file's
#: /XRefStm ranks just newer than its own table (both readers let its rows win there).


class Walk:
    def __init__(self, data: bytes, meter, rebuilt: bool = False):
        self.data, self.meter = data, meter
        self.rows = {}               # number -> [row]
        self.count = 0
        self.heads = set()           # header offsets of the cross-reference streams read
        self.base = 0                # pdfium's header position, added to the offsets of the chain it follows
        #: pdfium finds no start: it rebuilds, the walk reads pypdf's chain. TD-827 r2: set from the start where
        #: pypdf reads a byte-order-mark file in its own frame (`bom_frame`) and pdfium the cut, which it rebuilds.
        self.rebuilt = rebuilt
        self.sections = []           # per section read: the first number of each subsection (a table), or None
        self.tables = []             # where each table's 'xref' keyword starts
        self.skipped = False         # a classic row the gate's model of pypdf could not split (pypdf's recovery)
        self.shifted = False         # the rows were filed one number down (`shift_down`)
        self.newest = None           # TD-952 fix round 2: the newest section's trailer (its table's, or its stream's)
        self._bio = io.BytesIO(data)

    def _row(self, rank, num, kind, a, b):
        self.count += 1
        self.meter.charge(_ROW_WORK)
        if self.count > MAX_ROWS:
            self.meter._refuse('cross-reference rows past the cap')
        self.rows.setdefault(num, []).append((rank, kind, a + self.base if kind == 'n' else a, b))

    def run(self, pypdf_start) -> None:
        """Read every section from the start both readers take (``pypdf_start``: pypdf's own, `PdfReader._startxref`)
        to the end of the chain, or refuse (review round 2, finding 1: a walk that stopped early switched the row
        checks off while both readers still followed the chain). Round 3: where pdfium finds no start it rebuilds
        from the object headers and follows no row; pypdf's chain is then walked from pypdf's start, every check
        still applied (and `pdf_object_identity` holds every trailer's /Root to pypdf's). Bytes before the header:
        pdfium reads every offset from its header, pypdf from byte 0, so both must read the same startxref number
        and the walk adds the header position to pdfium's offsets (probe)."""
        self.meter.charge(_TAIL_LIMIT + _SECTION_WORK)
        base, value = (0, None) if self.rebuilt else pdfium_start(self.data)
        if base is None:
            self.meter._refuse('the renderer finds no file header')
        if value is None:                              # pdfium rebuilds; pypdf follows its own chain
            self.rebuilt, start = True, pypdf_start
        elif value != pypdf_start:
            self.meter._refuse('the gate and the renderer start the cross-reference in different places')
        else:
            self.base, start = base, value + base
        todo, seen, rank = [start], set(), 0
        while todo:
            pos = todo.pop(0)
            if pos in seen:                           # pdfium rebuilds on a loop; pypdf stops
                self.meter._refuse('a cross-reference chain that loops')
            seen.add(pos)
            if len(seen) > MAX_SECTIONS:
                self.meter._refuse('cross-reference sections past the cap')
            prev, xrefstm = self._section(pos, rank)
            if xrefstm is not None and xrefstm not in seen:
                seen.add(xrefstm)
                self._section(xrefstm, rank - 0.5)
            if prev is not None:
                todo.append(prev)
            rank += 1

    def _section(self, pos, rank):
        """Read one section's rows; return its (/Prev, /XRefStm), each None when it ends the chain or is no link.
        Refused: an offset where no section starts (neither the 'xref' keyword nor an object header: pdfium then
        rebuilds from the object headers, pypdf may search nearby), and a section that starts but that this walk
        cannot read (pdfium may read rows from it that the gate never saw)."""
        self.meter.charge(_SECTION_WORK)
        data = self.data
        if not 0 < pos < len(data):
            self.meter._refuse('a cross-reference link to where no section starts')
        q = self._skip(pos)
        if data.startswith(b'xref', q):
            read = self._table
            q += 4
        elif _STREAM_HEAD.match(data, q):
            read = self._stream
        elif data[q:q + 1] and data[q] not in b'0123456789+-.':
            self.meter._refuse('a cross-reference link to where no section starts')
        else:
            read = _unreadable                         # number-like: pdfium may read a header this walk cannot
        try:
            trailer = read(q, rank)
        except Exception as e:                       # an unreadable section is refused; OverBudget passes
            if type(e).__name__ == 'OverBudget':
                raise
            trailer = None
        if trailer is None:
            self.meter._refuse('a cross-reference section the gate cannot read')
        if rank == 0:
            self.newest = trailer
        return self._link(trailer, '/Prev'), self._link(trailer, '/XRefStm')

    def _link(self, trailer, key):
        """A /Prev or /XRefStm value: None when absent or 0 (pdfium: a value not above 0 is no link; pypdf: /Prev 0
        ends the chain, an /XRefStm at 0 is unreadable and skipped). Refused: a link that is not a whole number
        above 0 (pdfium reads a real number's whole part, pypdf cannot seek to it) or is negative (pypdf seeks
        before the file)."""
        if key not in trailer:
            return None
        v = _trailer_int(trailer.get(key))
        if v is None or v < 0:
            self.meter._refuse('a cross-reference link the gate cannot read')
        return v + self.base if v else None

    def one_off_shape(self) -> bool:
        """Item 4 batch 2 (shifted rows): is the chain ONE section, a table with ONE subsection 'xref 1 N', whose
        first row is free (offset 0, generation 65535: object 0's row, labelled 1) and every other row in use, in
        generation 0? A writer that meant 'xref 0 N' made it: each row is labelled one number above its object.
        `pdf_object_identity` shifts the rows (`shift_down`) only when every row in use also sits on the one header
        of the number below its label. Review round 1: generation 65535 is needed (with 0, pypdf reads object 1 as
        null and pdfium draws it); offset 0 and ONE section keep the rule narrow to the letter's shape (the files a
        looser rule would pass are read alike by both). Each is pinned in `tests/test_pdf_shifted_rows.py`.
        Review round 2: the table must also be PLAIN, read from its raw bytes (`_plain_table`), and no row may be one
        the gate's model of pypdf could not split (`skipped`). The gate's two row models are only models: a digit
        at byte 10 ('%010d0' then a tab) is offset G to them and 10*G to pdfium, which reads digits on (atoi64), so
        pdfium kept the table as written while the gate filed the rows one down. In a plain table both readers and
        both models read each row's offset and generation the same way."""
        if self.sections != [[1]] or self.skipped or not self._plain_table():
            return False
        head = self.rows.get(1, [])
        if not head or any(row[1:] != ('f', 0, 65535) for row in head):
            return False
        return all(kind == 'n' and b == 0 for num, rows in self.rows.items() if num != 1 for _, kind, _, b in rows)

    def _plain_table(self) -> bool:
        """Review round 2: is the ONE table, byte for byte, 'xref', '1 N' and N rows of exactly 20 bytes (`_PLAIN_HEAD`,
        `_PLAIN_ROW`: 10 digits, a space, 5 digits, a space, 'n' or 'f', a space, the line end), with 'trailer' right
        after the last row and one line end (CR or LF) throughout? Any other byte anywhere in it: not the shape."""
        if len(self.tables) != 1:
            return False
        data, at = self.data, self.tables[0]
        m = _PLAIN_HEAD.match(data, at)
        if not m:
            return False
        end, count, p = m.group(1), int(m.group(2)), m.end()
        self.meter.charge(p - at + 20 * count)
        for i in range(count):
            row = data[p + 20 * i:p + 20 * i + 20]
            if not (_PLAIN_ROW.fullmatch(row, 0, 19) and row[19:] == end):
                return False
        return data.startswith(b'trailer', p + 20 * count)

    def shift_down(self) -> None:
        """Each row filed under the number below its label. pypdf's own fix of a table not zero-indexed moves each
        row to the number whose header sits at its offset. pdfium checks its first row in use: in a plain table
        (`_plain_table`) it reads the same offset as the gate, finds the header of the number below there and
        rebuilds its table from the object headers. If pdfium ever keeps the table as written instead (its own
        valid-table word, `pdf_rebuild_text.op_letters` 'own'), `pdf_pdfium_check.judge_pages` hides every judged
        page (``shifted``, review round 2)."""
        self.rows = {num - 1: rows for num, rows in self.rows.items()}
        self.shifted = True

    def _skip(self, q):
        """Past white space and comments (both readers skip them between words)."""
        end = _LEAD.match(self.data, q).end()
        self.meter.charge(end - q)
        return end

    def _gap(self, start, end, needed):
        """TD-948: the bytes between two words of a table are spaces, CRs and LFs only (one at least where
        ``needed``), or the table is refused."""
        gap = self.data[start:end]
        if (needed and not gap) or any(c not in _TABLE_GAP for c in gap):
            self.meter._refuse(ODD_TABLE)

    def _grammar(self, row, num):
        """TD-948: one row, as pdfium reads it, in the row grammar (`_ROW_BODY`, `_ROW_ENDS`) or the file is refused.
        The hole it closes: '%010d' of G, the digit '0' at byte 10, then a tab. The gate's models read offset G (the
        first 10 bytes; pypdf's model skipped the row it could not split), pdfium reads digits on to 10*G (atoi64),
        and pypdf, unable to split it, found the object by its own header search: the readers drew different
        objects while the gate passed the file. Any row outside the grammar is refused, never skipped."""
        if not (_ROW_BODY.match(row) and row[18:20] in _ROW_ENDS):
            self.meter._refuse(ODD_ROW)
        if row[17:18] not in (b'n', b'f'):
            self.meter._refuse('object %d has a cross-reference row of an unknown type' % num)

    def _table(self, q, rank):
        data = self.data
        start_q = q
        firsts = []
        self.sections.append(firsts)
        self.tables.append(q - 4)                     # `_section` hands the bytes just past 'xref'
        needed = True                                 # at least one byte between 'xref' and the first word
        while True:
            gap_at, q = q, self._skip(q)
            self._gap(gap_at, q, needed)              # TD-948: after 'xref', and after the last row of a subsection
            needed = False
            if data.startswith(b'trailer', q):
                self.meter.charge(q - start_q)
                self._bio.seek(self._skip(q + 7))
                trailer = read_object(self._bio, _NO_LOOKUPS)
                self.meter.charge(self._bio.tell() - q)
                return trailer if isinstance(trailer, dict) else None
            m = _SUBSECTION.match(data, q)
            if not m:
                return None
            first, count = int(m.group(1)), int(m.group(2))
            firsts.append(first)
            q = self._skip(m.end())
            self._gap(m.end(), q, True)               # TD-948: between the count and the first row
            if q + 20 * count > len(data) + 20:
                return None
            for i in range(count):                    # pdfium: 20 bytes a row from the subsection start
                row = data[q + 20 * i:q + 20 * i + 20]
                self._grammar(row, first + i)         # TD-948: in the grammar, so pypdf's reading below agrees
                self._classic(rank, first + i, row, pdfium=True)
            p = q
            for i in range(count):                    # pypdf: realigned at a CR or LF, 19 bytes after a digit
                line = data[p:p + 20]
                while line[:1] in (b'\r', b'\n'):
                    p += 1
                    line = data[p:p + 20]
                if len(line) < 20:
                    return None
                self._classic(rank, first + i, line, pdfium=False)
                p += 19 if line[-1:] in b'0123456789t' else 20
            q = p

    def _classic(self, rank, num, line, pdfium):
        kind = line[17:18]
        if pdfium:
            off = re.match(rb'[ \t]*\+?(\d{1,19})', line[:10])
            gen = re.match(rb'[ \t]*\+?(\d{1,10})', line[11:16])
            a, b = (int(off.group(1)) if off else -1), (int(gen.group(1)) if gen else -1)
        else:
            parts = line[:16].split(b' ')
            if len(parts) != 2 or not all(p.isdigit() for p in parts):
                self.skipped = True                 # review round 2: on the shifted route, not the shape
                return                              # pypdf finds this one by its own header search
            a, b = int(parts[0]), int(parts[1])
        if kind == b'f':
            self._row(rank, num, 'f', a, b)
        else:
            self._row(rank, num, 'n' if kind == b'n' else '?', a, b)

    def _stream(self, q, rank):
        self.sections.append(None)
        m = _STREAM_HEAD.match(self.data, q)
        if not m:
            return None
        self.heads.add(q)
        self._bio.seek(self._skip(m.end()))
        xs = read_object(self._bio, _NO_LOOKUPS)             # an indirect /Length cannot be read here: not a section
        self.meter.charge(self._bio.tell() - q)
        if not isinstance(xs, StreamObject):
            return None
        w = xs.get('/W')
        size = _trailer_int(xs.get('/Size'))
        index = xs.get('/Index', ArrayObject([0, size if size is not None else 0]))
        if not (isinstance(w, list) and len(w) >= 3 and all(_trailer_int(x) is not None and 0 <= x <= 8 for x in w)):
            return None
        if not (isinstance(index, list) and len(index) % 2 == 0 and all(_trailer_int(x) is not None for x in index)):
            return None
        rows = xs.get_data()
        self.meter.charge(len(rows))
        width, p = sum(w), 0
        for j in range(0, len(index), 2):
            for num in range(index[j], index[j] + index[j + 1]):
                if width == 0 or p + width > len(rows):
                    return xs
                f = []
                for size_i in w[:3]:
                    f.append(int.from_bytes(rows[p:p + size_i], 'big') if size_i else None)
                    p += size_i
                p += width - sum(w[:3])
                t = 1 if f[0] is None else f[0]
                if t == 0:
                    self._row(rank, num, 'f', f[1] or 0, f[2] or 0)
                elif t == 1:
                    self._row(rank, num, 'n', f[1] or 0, f[2] or 0)
                elif t == 2:
                    self._row(rank, num, 'p', f[1] or 0, f[2] or 0)
                else:
                    self._row(rank, num, '?', f[1] or 0, f[2] or 0)
        return xs


def pdfium_start(data: bytes):
    """(pdfium's header position, the startxref number it reads), the number None where pdfium rebuilds; (None,
    None) where it finds no header. Round 3 probe (pypdfium2 4.30): the header is the first '%PDF' at offsets 0
    to 1024 (none further: pdfium cannot open the file), and every offset, the startxref number's too, counts
    from it; pypdf reads the same number from byte 0."""
    base = data.find(b'%PDF', 0, _HEADER_LIMIT + 4)
    if base < 0:
        return None, None
    return base, _startxref_value(data[base:] if base else data)


#: TD-827 (2026-12-01): the ONE prefix tolerated before the header: a UTF-8 byte-order mark directly before '%PDF-'.
BOM = b'\xef\xbb\xbf'
_HEADER_LINE = re.compile(rb'%PDF-[^\r\n]{0,64}')
_P_LEAD = re.compile(rb'(?:[\x00\t\n\x0c\r \x80\xff]|%[^\r\n]*)*')        # pdfium's ToNextWord
_P_OBJ_HEAD = re.compile(rb'[0-9+\-.]+[\x00\t\n\x0c\r \x80\xff]+[0-9+\-.]+[\x00\t\n\x0c\r \x80\xff]+obj')
_LINEARIZED = re.compile(rb'/Linearized')


def bom_frame(data):
    """(the bytes pypdf reads, whether pdfium rebuilds its table): a leading byte-order mark taken out, so the
    file's header is at byte 0; anything else comes back as it is (False). Probe (pypdf 6.21.4, pypdfium2 4.30):
    with the mark, pdfium counts every offset from its header (byte 3) and pypdf from byte 0, so ONE of them
    always rebuilds its table. A mark put in front of a finished file: pdfium reads the chain, pypdf rebuilds. A
    mark the writer counted in its offsets (TD-827): pypdf reads the chain, pdfium rebuilds. pdfium is ALWAYS
    handed the three bytes cut (`cut_bom`, review r2): it reads those exactly as a viewer reads the stored file.
    pypdf (`pdf_layer_guards.GateReader`) reads the cut too where its startxref lands on a section start judged
    by pdfium's byte classes (or the file is linearized, review r1); else pypdf's frame: the header line moved to
    byte 0 with three spaces at its end, every later byte where the writer put it, if ITS startxref lands on a
    section start; else the cut. With pypdf's frame pdfium rebuilds (True): the walk then reads pypdf's chain as
    for any rebuild (`Walk.rebuilt`, round 3) and every pdfium check (paints, words, ink) judges what pdfium
    itself finds. Two marks, white space, or any other byte is not touched."""
    if not (isinstance(data, (bytes, bytearray)) and data[:8] == BOM + b'%PDF-'):
        return data, False
    data = bytes(data)
    cut = data[3:]
    if _starts_on_section(cut, pdfium=True) or _LINEARIZED.search(cut, 0, _HEADER_LIMIT):
        return cut, False                         # review r1: a linearized file keeps pdfium's frame
    end = _HEADER_LINE.match(data, 3).end()
    moved = data[3:end] + b'   ' + data[end:]
    return (moved, True) if _starts_on_section(moved) else (cut, False)


def without_bom(data):
    """The bytes pypdf reads (`bom_frame`)."""
    return bom_frame(data)[0]


def cut_bom(data):
    """The bytes pdfium reads (`pdfium_run.ask`): one byte-order mark directly before '%PDF-' cut, nothing moved."""
    return bytes(data[3:]) if pdf_head(data) and data[:3] == BOM else data


def pdf_head(data) -> bool:
    """The bytes open with '%PDF-', or with exactly one byte-order mark and then '%PDF-' (TD-827)."""
    return isinstance(data, (bytes, bytearray)) and (data[:5] == b'%PDF-' or data[:8] == BOM + b'%PDF-')


def _starts_on_section(data: bytes, pdfium: bool = False) -> bool:
    """The startxref number (header at byte 0) lands on 'xref' or an object header, past white space and comments.
    ``pdfium``: judge with pdfium's own byte classes (0x80 and 0xff are white space too), as pdf_object_identity
    learnt in round 3 - TD-827 review r1: pdfium's frame must not be called 'no section' by the narrower rules."""
    value = _startxref_value(data)
    if value is None:
        return False
    if pdfium:
        q = _P_LEAD.match(data, value).end()
        return data.startswith(b'xref', q) or bool(_P_OBJ_HEAD.match(data, q))
    q = _LEAD.match(data, value).end()
    return data.startswith(b'xref', q) or bool(_STREAM_HEAD.match(data, q))


def pdfium_startxref(data: bytes):
    """The byte offset where pdfium starts the cross-reference, or None where it rebuilds (`pdfium_start`)."""
    base, value = pdfium_start(data)
    return None if value is None else base + value


def _startxref_value(data: bytes):
    """The startxref number pdfium reads (CPDF_Parser::ParseStartXRef) from the bytes after its header, or None
    where it finds none and rebuilds the table. Review round 2, finding 1, checked against pypdfium2 4.30 by probe
    (OCR-12 docs): pdfium searches BACK from 9 bytes before the end, at most 4096 bytes, for 'startxref' as a
    whole word (no number or regular byte just before it; just after it only while it starts within the first
    4087 bytes), then reads the word after it, past white space and comments: every byte a number byte (digits,
    + - .), its first 256 read as C's atoi64 (a sign, then digits). A start at or past the end, or below 9, is
    none."""
    size, top = len(data), len(data) - len(_KEYWORD)
    pos, k = top, len(_KEYWORD) - 1
    while True:                                   # BackwardsSearchToWord, byte for byte
        if pos <= top - _TAIL_LIMIT or pos < 0:
            return None
        byte = data[pos]
        if byte == _KEYWORD[k]:
            k -= 1
            if k >= 0:
                pos -= 1
                continue
            if _whole_word(data, pos):
                break
        k = len(_KEYWORD) - 2 if byte == _KEYWORD[-1] else len(_KEYWORD) - 1
        pos -= 1
        if pos < 0:
            return None
    q = pos
    while q < size and data[q] not in _P_DELIM and data[q] not in _P_WHITE:
        q += 1                                    # the keyword word itself (it may run on: 'startxrefs')
    while q < size:                               # ToNextWord: white space, then comments to a line end
        if data[q] in _P_WHITE:
            q += 1
        elif data[q] == 0x25:
            while q < size and data[q] not in b'\r\n':
                q += 1
        else:
            break
    if q >= size or data[q] in _P_DELIM:
        return None
    end = q
    while end < size and data[end] not in _P_DELIM and data[end] not in _P_WHITE:
        end += 1
    word = data[q:end]
    if not all(c in _P_NUMERIC for c in word):
        return None
    m = re.match(rb'([+-]?)(\d*)', word[:256])
    value = int(m.group(2) or b'0') * (-1 if m.group(1) == b'-' else 1)
    return value if _HEADER_SIZE <= value < size else None


def _whole_word(data, start):
    """pdfium's IsWholeWord for 'startxref' (limit 4096): the byte after is checked only while the word ends
    within the first 4096 bytes (pdfium compares a file offset with the limit)."""
    end = start + len(_KEYWORD)
    if end <= _TAIL_LIMIT and end < len(data) and data[end] not in _P_WHITE and data[end] not in _P_DELIM:
        return False
    return not (start > 0 and data[start - 1] not in _P_WHITE and data[start - 1] not in _P_DELIM)


def _unreadable(q, rank):
    return None


def _trailer_int(v):
    return int(v) if isinstance(v, int) and not isinstance(v, bool) else None


class _Unreadable(Exception):
    pass


class _NoLookups:
    """The 'reader' pypdf's parser is handed here: a reference is kept as written, a /Length that is one ends the
    read (the section is then unreadable). The walk never looks an object up (no lookup to check, no recursion)."""
    strict = False

    def get_object(self, ref):
        raise _Unreadable('an indirect value in a cross-reference section')


_NO_LOOKUPS = _NoLookups()
