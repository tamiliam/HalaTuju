"""OCR-12, new design (2026-11-24): every object number the PDF gate USES resolves to ONE object.

pypdf (the gate's reader) and pdfium (the renderer) find objects differently. pypdf follows the cross-reference
row and repairs a bad one by a regex search; pdfium, when the table looks wrong, rebuilds it by reading the whole
file word by word (skipping comments, strings and, by /Length, stream data), keeps the LAST copy of a number,
parses every object stream it finds, and follows a reference by number alone. A doctored file can hold two
objects under one number (a light page for pypdf, a heavy or different one for pdfium): round 4 hid the second
copy behind '3.' (pdfium reads 3) and a /Length the gate's walk read differently. The earlier design rebuilt the
table the way pdfium does and compared; any byte-level disagreement with pdfium's parser reopened the hole.

This design does not model pdfium's parser. It takes evidence that does not depend on /Length, strings or
comments, a SUPERSET of every place either reader could find an object:
1. Every ``N G obj`` header in the raw file (`_STRICT`), inside strings, streams and comments too, keyed by N
   alone (pdfium ignores the generation), and every member of every object stream the cross-reference names.
   Review round 3: words end at ANY reader's white space (pdfium's 0x80 and 0xff, pypdf's 0x0b); a header
   whose gaps or end only some reader reads as white space is a candidate no lookup may use (`_PLAIN`).
2. Any other ``obj`` word that a number word, a comment or odd white space could turn into a header for
   pdfium (`_odd_header`): '3.', '+3', '0003', a 256-byte number pdfium cuts short, '3 0 %x<EOL>obj'. One
   anywhere refuses the file: no one can say which number pdfium gives it.
3. An /ObjStm stream the cross-reference does not name (pdfium parses it; pypdf never looks) refuses the file.
4. Every cross-reference row in every section (`pdf_xref_rows`), the rows pypdf ignores or overrides too. Item 4
   batch 2: one table 'xref 1 N' written for 'xref 0 N' (object 0's free row first) has its rows filed one number
   down, only when every row in use sits on the one header of that number (`_shifted_rows`).
5. Every /Root and /Encrypt in the raw file names what pypdf's trailer names (`_trailer_key`, round 3).
6. R8: a '#' not followed by two hex digits in a name (pdfium decodes a '#' and ANY two bytes, a non-hex byte
   as 0: '/Encry#7Gt' is '/Encrypt' to pdfium only) refuses the file wherever any reader may read a watched name
   from it (raw bytes, `_names`), and in every name pypdf parses from the file or an object stream, as it
   parses it (`name_disagrees`, called by `pdf_layer_guards`: pypdf's lenient parser can drop a name after
   reading it, probe D1). Not in raw stream data otherwise: it is full of such bytes (866 of 870 genuine
   census files would be refused). TD-NEW-gate-genuine-refusals: a parsed name whose word is clean
   (`_CLEAN_WORD`) may hold a '#' decoded from the escape '#23' (a genuine offer letter's stamp name). TD-938: a
   parsed name whose word holds NUL, 0x80 or 0xff (white space to pdfium only) refuses, with or without a '#'.
Then each lookup pypdf makes, at open and after, is checked (`check`): its number has at most ONE candidate; a
row-based object sits exactly on that header (only white space or comments before it, as both read it), of
the same generation; a packed object is in exactly one stream, at the row's own index, and has no raw header;
pypdf finding nothing while a candidate exists (a generation pdfium ignores) is refused too; and every row any
section holds for that number agrees (`_rows_check`, review round 1). All work is charged to the reader's
lookup budget (`pdf_layer_guards`). Not checked: what pdfium does with the bytes of an object stream whose own
/Length it reads differently (stream extents in general), and filter decoding cost (TD-712).
"""
import bisect
import io
import re
import threading
from contextlib import contextmanager

from pypdf.generic import NullObject

from .pdf_xref_rows import Walk

#: Review round 3, finding 1: the byte classes. pdfium's table (fpdf_parser_utility.cpp) counts 0x80 and
#: 0xff as white space too; pypdf's searches and name reads count 0x0b (\s) too. A scan that FINDS (a header, an
#: 'obj' word, a name's end, the white space `_odd_header` skips) ends a word at ANY reader's white space
#: (`_ANY_WS`), so it finds a superset; a match that ACCEPTS (`_PLAIN`, `_LEAD`, `_REF`) takes only the white
#: space both readers share (`_WS`), so '3<80>0<80>obj', 'obj<80>' and '/Root<80>7 0 R' are found and refused.
_WS = rb'\x00\t\n\x0c\r '
_ANY_WS = _WS + rb'\x0b\x80\xff'
_DELIMS = rb'()<>\[\]{}/%'
_BARE = rb'[^' + _ANY_WS + _DELIMS + rb']'          # a regular byte to every reader (finding)
_STRICT_BARE = rb'[^' + _WS + _DELIMS + rb']'      # not white space or a delimiter to both readers (accepting)
_P_REGULAR = rb'[^' + _WS + rb'\x80\xff' + _DELIMS + rb']'   # a byte pdfium reads as part of a word
_OBJ_WORD = re.compile(rb'(?<!' + _BARE + rb')obj(?!' + _BARE + rb')')
_STRICT = re.compile(rb'(?<!' + _BARE + rb')(\d+)[' + _ANY_WS + rb']+(\d+)[' + _ANY_WS + rb']+obj'
                     rb'(?!' + _BARE + rb')')
#: A header both readers read the same way, from its number: pdfium's word starts at the number, the gaps are
#: shared white space, and 'obj' ends where both end it. A `_STRICT` header that is not `_PLAIN` is a candidate
#: no lookup may use (generation -1): it still makes a second copy of its number.
_PLAIN = re.compile(rb'(?<!' + _P_REGULAR + rb')\d+[' + _WS + rb']+\d+[' + _WS + rb']+obj'
                    rb'(?!' + _STRICT_BARE + rb')')
_CLEAN_NUM = re.compile(rb'0|[1-9]\d{0,8}')
_CLEAN_GEN = re.compile(rb'0|[1-9]\d{0,4}')
_LEAD = re.compile(rb'(?:[' + _WS + rb']|%[^\r\n]*)*')          # what pypdf skips before a header
#: Only the names the scan acts on (review round 3, finding 2: a Python step per name cost far more than it was
#: charged): any name with a '#' (it may decode to a watched one), and a watched name spelled plainly. R8: a '#'
#: name runs to `_WS` or a delimiter (`_STRICT_BARE`), so it holds pdfium's word (which goes on through 0x0b:
#: '/Encry#7<0b>t' is '/Encrypt' to pdfium, probe D1) and pypdf's (on through 0x80 and 0xff). `_WS` is white space
#: both readers share BETWEEN tokens only: inside a name pypdf reads on through NUL (pdfium cuts there), so this
#: scan's word stops short of pypdf's at a NUL; such a name is refused as it is parsed (TD-938, `name_disagrees`).
_NAME = re.compile(rb'/[^' + _WS + _DELIMS + rb'#]*#' + _STRICT_BARE + rb'*'
                   rb'|/(?:ObjStm|Root|Encrypt)(?!' + _BARE + rb')')
_WATCHED = frozenset((b'/ObjStm', b'/Root', b'/Encrypt'))
#: A '#' and two hex digits: the one escape every reader decodes alike. R8: pdfium decodes a '#' and ANY two more
#: bytes of its word, a byte that is not a hex digit counting as 0 ('#7G' is 'p': '/Encry#7Gt' is '/Encrypt' to
#: pdfium only); pypdf, through int(), also reads '#+4', '#-0' and a lone digit at a word's end as one byte under
#: 0x10. A '#' not followed by two hex digits (`_BAD_ESCAPE`) is read differently by some pair of readers.
_ESCAPE = re.compile(rb'#([0-9A-Fa-f]{2})')
_BAD_ESCAPE = re.compile(rb'#(?![0-9A-Fa-f]{2})')
_P_END = re.compile(rb'[\x80\xff]')     # in a '#' name: where pdfium's word ends (white space to pdfium only)
_PY_END = re.compile(rb'\x0b')          # where pypdf's word ends (white space to pypdf only)
#: One name pypdf parsed, judged by `name_disagrees` (`pdf_layer_guards`): about one counted read.
NAME_READ_WORK = 3_000
_REF = re.compile(rb'(\d{1,10})[' + _WS + rb']+(\d{1,5})[' + _WS + rb']+R(?!' + _STRICT_BARE + rb')')
_BREAK = re.compile(rb'[\r\n]')
_NUMBERISH = frozenset(b'0123456789+-.')
_WHITE = frozenset(b'\x00\t\n\x0b\x0c\r \x80\xff')
#: A number keeps at most this many candidates (memory bound): two already refuse a lookup. 17, the bound the
#: round-5 review suggested, also caps the work one number's evidence costs to record.
MAX_CANDIDATES = 17
_WORD_WORK = 3_000          # an 'obj' word found and judged: about one counted read's parsing (pdf_layer_guards)
_PAIR_WORK = 300            # one object-stream index pair parsed

# ── TD-952 (owner decision 8 Dec 2026, option A; fix round 1): the reasons below are the ones a genuine re-save,
#    incremental update or joined file gives (Job 2). `pdf_render_check.render_route` runs the upload's gate
#    RECORDING them (`recording`): each is noted, ends only the step that met it (that lookup's checks, or that one
#    trailer name), and the gate goes on, so a forgery refusal later in the file (Job 1: an object stream the table
#    does not name, behind a decoy '%/Root 99 0 R' comment) is still met and refuses the file. Outside a recording
#    (every other caller, `render_refusal` itself) each still refuses at once, as before.
#: The Job 2 reasons, whole (without the 'OverBudget: ' that `render_refusal` puts before them).
RESAVED_WHY = tuple(re.compile(p) for p in (
    r'object \d+ has a cross-reference row that is not its one copy',
    r'object \d+ has more than one copy',
    r'object \d+ is in use in more than one generation',
    r'object \d+ is free in a newer cross-reference row',
    r'a trailer names another document root',
))
_NUMBER_OF = re.compile(r'object (\d+) ')
_SAVES = threading.local()


class Saves:
    """What one recording gate met (`recording`): ``reasons`` the Job 2 reasons in the order met, ``numbers`` the
    object numbers they were met for, ``identity`` the last `Identity` built under it (the upload's)."""

    def __init__(self):
        self.reasons, self.numbers, self.identity = [], set(), None


class _Saved(Exception):
    """A recorded Job 2 reason: ends the step that met it (caught in `Identity.check` and the trailer-name loop)."""


@contextmanager
def recording():
    """Within it, every `Identity` built records the Job 2 reasons (`RESAVED_WHY`) instead of refusing; yields the
    `Saves`. One thread's gate only."""
    outer = getattr(_SAVES, 'into', None)
    saves = _SAVES.into = Saves()
    try:
        yield saves
    finally:
        _SAVES.into = outer


class Identity:
    """The evidence for one file, built once (`build`), and the check of each lookup (`check`)."""

    def __init__(self, reader):
        self.reader = reader
        self.data = None
        self.headers = {}          # number -> {byte offset of a clean header: generation}, MAX_CANDIDATES at most
        self.owners = []           # (offset, number) of EVERY clean header, in file order (round 1, finding 4)
        self.breaks = None         # offsets of every CR and LF, found once at the first odd 'obj' word
        self.packed = None         # number -> [(stream, index)], built at the first check after open
        self.walk = None           # every cross-reference row (`pdf_xref_rows`), read at the first check
        self.checked = set()
        self.rows_checked = set()
        self.odd = False           # TD-952: a `_STRICT` header that is not `_PLAIN` (a generation -1 candidate)
        self.saves = getattr(_SAVES, 'into', None)
        if self.saves is not None:
            self.saves.identity = self

    def _refuse(self, why: str):
        if self.saves is not None and any(p.fullmatch(why) for p in RESAVED_WHY):
            self.saves.reasons.append(why)
            m = _NUMBER_OF.match(why)
            if m:
                self.saves.numbers.add(int(m.group(1)))
            raise _Saved(why)
        self.reader._counted._refuse(why)

    def build(self) -> None:
        """The raw scan: one copy of the file (charged as one read), every 'obj' word judged."""
        meter = self.reader._counted
        data = self.data = meter.getvalue()
        meter.charge(len(data) + _WORD_WORK)
        ends = {}
        for m in _STRICT.finditer(data):
            meter.charge(_WORD_WORK)
            num, gen = m.group(1), m.group(2)
            if not (_CLEAN_NUM.fullmatch(num) and _CLEAN_GEN.fullmatch(gen)):
                self._refuse('an object number the gate and the renderer may read differently')
            ends[m.end()] = None
            self.owners.append((m.start(), int(num)))
            seen = self.headers.setdefault(int(num), {})
            plain = _PLAIN.match(data, m.start())
            plain = bool(plain) and plain.end() == m.end()
            self.odd = self.odd or not plain            # TD-952: every header, past MAX_CANDIDATES too
            if len(seen) < MAX_CANDIDATES:
                seen[m.start()] = int(gen) if plain else -1
        for m in _OBJ_WORD.finditer(data):
            if m.end() not in ends:
                meter.charge(_WORD_WORK)
                if self.breaks is None:                  # finding 5: each line start is found once, by bisect
                    meter.charge(len(data))
                    self.breaks = [b.start() for b in _BREAK.finditer(data)]
                if _odd_header(data, m.start(), self.breaks, meter):
                    self._refuse('an object header the gate cannot read')

    def _names(self):
        """(offset, end, name) of every /ObjStm, /Root and /Encrypt name in the raw file, #-escaped spellings too.
        Review round 3, finding 2: each name the scan stops at is charged about one judged word (`_WORD_WORK`), its
        bytes too; one whose shortest decoding is longer than any watched name is not decoded."""
        data, meter = self.data, self.reader._counted
        meter.charge(len(data))
        for m in _NAME.finditer(data):
            word, at = m.group(), m.start()
            meter.charge(_WORD_WORK + len(word))
            if b'#' not in word:
                yield at, m.end(), word
                continue
            # R8: each reader's word (pdfium's ends at 0x80 or 0xff, pypdf's at 0x0b) decoded its own way. A watched
            # name any reader may read from a word holding a '#' not followed by two hex digits refuses the file.
            bad = _BAD_ESCAPE.search(word) is not None
            found = {}
            for cut, decode in ((_P_END, _pdfium_name), (_PY_END, _gate_name)):
                end = cut.search(word)
                part = word if end is None else word[:end.start()]
                if len(part) - 2 * part.count(b'#') > 8:          # '/Encrypt', the longest watched name
                    continue
                meter.charge(2 * _WORD_WORK * part.count(b'#'))   # measured: ~4,000-5,000 units an escape
                name = decode(part)
                if name in _WATCHED:
                    if bad:
                        self._refuse('a name the renderer may read as %s' % name.decode())
                    found.setdefault(name, at + len(part))
            for name, end in found.items():
                yield at, end, name

    def _trailer_key(self, end: int, key: bytes) -> None:
        """Round 3: pdfium, rebuilding, merges EVERY trailer and /XRef stream dictionary it meets, the last in the
        file winning (probe: a later trailer's /Root is the one it draws), which need not be the one pypdf's chain
        ends at. So every /Root and /Encrypt in the raw file (strings and streams too) must name what pypdf's
        trailer names (the same number and generation), and neither may appear where pypdf's trailer has none."""
        meter, trailer = self.reader._counted, self.reader.trailer
        want = trailer.raw_get(key.decode()) if key.decode() in trailer else None
        q = _LEAD.match(self.data, end).end()
        meter.charge(q - end + _WORD_WORK)          # review round 3, finding 2: was _PAIR_WORK, ~60x under its time
        m = _REF.match(self.data, q)
        if not (m and hasattr(want, 'idnum') and (int(m.group(1)), int(m.group(2))) == (want.idnum, want.generation)):
            self._refuse('a trailer names another document root' if key == b'/Root'
                         else 'a trailer names an encryption the gate did not read')

    def _build_packed(self) -> None:
        reader, meter = self.reader, self.reader._counted
        self.packed = {}
        self.walk = Walk(self.data, meter, getattr(reader, 'pdfium_rebuilds', False))   # TD-827 r2
        self.walk.run(reader._startxref)           # the whole chain, from the start both readers take, or refused
        self._shifted_rows()
        streams = {stm for stm, _ in reader.xref_objStm.values()}
        starts = [at for at, _ in self.owners]
        for at, end, name in self._names():
            if name != b'/ObjStm':
                try:
                    self._trailer_key(end, name)
                except _Saved:                     # TD-952: recorded; the names after it are still judged
                    pass
                continue
            meter.charge(_WORD_WORK)               # finding 4: the owning header by bisect, not a scan of all
            k = bisect.bisect_right(starts, at) - 1
            if k < 0 or self.owners[k][1] not in streams:
                self._refuse('an object stream the cross-reference does not name')
        for stm in sorted(streams):
            obj = reader.get_object(stm)
            n, first = obj.get('/N'), obj.get('/First')
            if not isinstance(n, int) or not isinstance(first, int) or n < 0 or first < 0:
                self._refuse('an object stream index the gate cannot read')
            words = obj.get_data()[:first].split()
            meter.charge(_PAIR_WORK * (len(words) + 1))
            if len(words) != 2 * n or not all(w.isdigit() for w in words):
                self._refuse('an object stream index the gate cannot read')
            for i in range(n):
                self.packed.setdefault(int(words[2 * i]), []).append((stm, i))

    def _shifted_rows(self) -> None:
        """Item 4 batch 2: a table written 'xref 1 N' where 'xref 0 N' was meant (`Walk.one_off_shape`: one section,
        one subsection, object 0's free row first, every other row in use in generation 0, and since review round 2
        the table PLAIN byte for byte, `Walk._plain_table`). Probe (pypdf 6.21.4, pypdfium2 4.30): pypdf sees the
        table is not zero-indexed and moves each row whose offset holds the header of the number below its label down
        to that number. pdfium checks its first row in use; in a plain table it reads the gate's offset, so where that
        row sits on the header below, it finds another number's header there and rebuilds its table from the object
        headers (the last copy of each number). Review round 2: a row that is not plain (a digit at byte 10) is read
        at another offset by pdfium, which then kept the table as written; such a table is not the shape. If pdfium
        ever keeps a shifted table, `pdf_pdfium_check.judge_pages` hides every judged page (`Walk.shifted`). So
        when EVERY row in use sits on the ONE header of the number below its label (`_on_header`, which also needs
        that number to have one copy only), the rows are filed under that number (`Walk.shift_down`) and every other
        check runs as before. Both readers then read each object from that one header ONLY where pdfium's rebuild
        finds the header, i.e. outside strings and stream data. Review round 1: the raw scan counts a header inside
        a string or a stream's data too, so such a file passes `render_refusal` while pypdf reads that object and
        pdfium (rebuilt) never finds it and draws nothing of it; the text read is then kept safe by the copy read
        (`pdf_rebuild_text`, TD-REBUILD-HIDDEN: pdfium's own word that it rebuilt sends the whole read to its saved
        copy), pinned in `tests/test_pdf_shifted_rows.HiddenHeaderTests`. Any other row (a row on its own number's
        header, two numbers away, on a second copy, on no header) leaves the rows as written."""
        walk = self.walk
        if not walk.one_off_shape():
            return
        used = [(num, a, b) for num, rows in walk.rows.items() if num != 1 for _, _, a, b in rows]
        self.reader._counted.charge(_PAIR_WORK * (len(used) + 1))
        if all(self._on_header(num - 1, a, b) for num, a, b in used):
            walk.shift_down()

    def _on_header(self, num: int, row: int, gen: int) -> bool:
        """Does a row (offset ``row``, generation ``gen``) sit on ``num``'s ONE clean header (only white space or
        comments before it, which both readers skip)? Review round 1: the one-copy test is a backstop where
        `check` runs (it refuses a number with two copies, 'more than one copy', whenever pypdf looks it up), but
        it is what stops `_shifted_rows` filing a row onto one of two copies; killed by a direct test
        (`tests/test_pdf_shifted_rows.ShapeUnitTests`)."""
        raw = self.headers.get(num, {})
        if len(raw) != 1:
            return False
        (at, raw_gen), = raw.items()
        return raw_gen == gen and 0 <= row <= at and _LEAD.match(self.data, row).end() == at

    def _rows_check(self, num: int, missing: bool) -> None:
        """Round 1, finding 1: EVERY row for ``num`` in every section and generation, the rows pdfium follows
        and pypdf ignores or overrides included (pdfium keys rows by number, newest wins, any type but 'f' in
        use). Refused: a row type other than n/f (0/1/2 in a stream); rows in use in two generations; a row in
        use not on the one header (or, packed, not the one place the object streams hold it); a free row as new
        as every row in use; an object pypdf read (from a row or packed) for a number the chain has no row in
        use for, a cross-reference stream's own header excepted (review round 2: the walk always reads the whole
        chain now; pdfium, following it, finds nothing there)."""
        rows = self.walk.rows.get(num, [])
        self.reader._counted.charge(_PAIR_WORK * (len(rows) + 1))
        if any(kind == '?' for _, kind, _, _ in rows):
            self._refuse('object %d has a cross-reference row of an unknown type' % num)
        used = [r for r in rows if r[1] in 'np']
        if len({b if kind == 'n' else 0 for _, kind, _, b in used}) > 1:
            self._refuse('object %d is in use in more than one generation' % num)
        for _, kind, a, b in used:
            ok = (self._on_header(num, a, b) if kind == 'n'
                  else not self.headers.get(num) and self.packed.get(num) == [(a, b)])
            if not ok:
                self._refuse('object %d has a cross-reference row that is not its one copy' % num)
        frees = [rank for rank, kind, _, _ in rows if kind == 'f']
        if used and frees and min(frees) <= min(r[0] for r in used):
            self._refuse('object %d is free in a newer cross-reference row' % num)
        if not used and not missing:
            raw = self.headers.get(num, {})
            if not (len(raw) == 1 and next(iter(raw)) in self.walk.heads):
                self._refuse('object %d has no cross-reference row' % num)

    def check(self, num: int, gen: int, found) -> None:
        """Refuse (OverBudget, via the reader's meter) unless pypdf's answer for (num, gen) is the ONE object
        any reader could find under ``num``."""
        if (num, gen) in self.checked:
            return
        self.checked.add((num, gen))
        try:
            self._check(num, gen, found)
        except _Saved:       # TD-952: recorded; this lookup's other checks are `resave_shape`'s and the copy's
            pass

    def resave_shape(self, numbers) -> str:
        """TD-952 fix round 1: why a file whose gate met only Job 2 reasons (``numbers``: the object numbers they were
        met for) is NOT the shape of a genuine re-save, or None when it is. A genuine incremental save appends; both
        readers follow the same table chain and take each number's NEWEST row. So, all of: (a) pdfium finds the start
        of that chain (no rebuild, where the last copy of a number would win; `Walk.rebuilt`, a byte-order mark's
        frame, rows the gate's model of pypdf could not split, shifted rows); (b) every object header is the plain
        'N G obj' both readers read alike (no generation -1 candidate: `odd`); (c) for each number written more than
        once, and each number a Job 2 reason was met for, the newest row is ONE row in use that sits on a plain header
        of that number and generation, and every lookup pypdf made of that number asked that generation and read
        that very header. Fix round 2: (d) no viewer reads the file in repair mode (`_repair_trigger`), and (e) that
        header is the LAST header of the number in the file (`owners`, every header, not `headers`, which stops at
        MAX_CANDIDATES): a viewer that repairs takes the last copy, so a newest row naming an earlier copy would let
        the AI and the officer see different objects. Fix round 3: (f) no number in the chain has a newer row with a
        lower generation than an older row of it (`_lower_generation`). Charged to the reader's lookup budget."""
        walk, reader = self.walk, self.reader
        if walk is None or self.packed is None:
            return 'no cross-reference walk'
        if walk.rebuilt or walk.skipped or walk.shifted or getattr(reader, 'pdfium_rebuilds', False):
            return 'the renderer rebuilds its table'
        if self.odd:
            return 'an object header not in the plain form'
        why = self._repair_trigger() or self._lower_generation()
        if why is not None:
            return why
        twice = {n for n in set(self.headers) | set(self.packed)
                 if len(self.headers.get(n, {})) + len(self.packed.get(n, [])) > 1}
        asked = {}
        for n, g in self.checked:
            asked.setdefault(n, set()).add(g)
        todo = sorted(twice | set(numbers))
        reader._counted.charge(_PAIR_WORK * (len(todo) + len(self.checked) + 1) + len(self.owners))
        last = {}                            # fix round 2: number -> its LAST header in the file (every header)
        for at, n in self.owners:
            last[n] = at
        for num in todo:
            at = self._newest_plain(num, asked.get(num, ()))
            if at is None:
                return 'object %d is not one plain copy in its newest row' % num
            if last.get(num) != at:
                return 'object %d has a later copy than its newest row names' % num
        return None

    def _repair_trigger(self):
        """TD-952 fix round 2: why a viewer would read this file in REPAIR mode, or None. pdf.js (Firefox) repairs a
        file by reading every object header in file order, the last copy of a number winning, and takes the FIRST
        trailer's /Root; pdfium and pypdf follow the newest row. Then a re-save whose rows name another copy, or
        another catalogue, than the repair finds is drawn differently by the two. The known pdf.js repair triggers,
        anywhere in the chain: (a) a row of object 0 that is not free (pdf.js: 'unexpected first object'); (b) a row
        of a type no reader knows ('?': a cross-reference stream's type 3 or more), whatever its number, not only one
        pypdf looked up; (c) a newest trailer with no /Root (pypdf takes an older one; pdf.js finds none and
        repairs). Charged to the reader's lookup budget."""
        walk = self.walk
        self.reader._counted.charge(_PAIR_WORK + walk.count)
        if any(kind != 'f' for _, kind, _, _ in walk.rows.get(0, [])):
            return 'object 0 is not free in a cross-reference row'
        if any(kind == '?' for rows in walk.rows.values() for _, kind, _, _ in rows):
            return 'a cross-reference row of an unknown type'
        newest = walk.newest
        if newest is None or '/Root' not in newest:
            return 'the newest trailer names no document root'
        return None

    def _lower_generation(self):
        """TD-952 fix round 3: why some number in the chain (any, not only one written twice or met by a Job 2 reason)
        is read two ways, or None: its newest row is in use in generation g (packed: 0) and an OLDER in-use or free
        row of it has a higher one (an older packed row's last field is an index: never counted). pdfium keeps the
        higher generation, or reads the newer object as null; pypdf and pdf.js read the newer row. Charged too."""
        walk = self.walk
        self.reader._counted.charge(_PAIR_WORK + walk.count)
        for num, rows in sorted(walk.rows.items()):
            top = min(r[0] for r in rows)
            gens = [b if kind == 'n' else 0 for rank, kind, _, b in rows if rank == top and kind in 'np']
            if gens and any(rank > top and kind in 'nf' and b > min(gens) for rank, kind, _, b in rows):
                return 'object %d has a newer row with a lower generation' % num
        return None

    def _newest_plain(self, num: int, gens):
        """The offset of the one plain header ``num``'s newest row sits on, when pypdf read that header too; else
        None."""
        rows = self.walk.rows.get(num, [])
        if not rows:
            return None
        top = min(r[0] for r in rows)
        newest = sorted({r for r in rows if r[0] == top})      # the walk may list one row once per reader
        if len(newest) != 1 or newest[0][1] != 'n':
            return None
        _, _, row, gen = newest[0]
        at = self._plain_at(num, row, gen)
        if at is None:
            return None
        for g in gens:                       # pypdf keys rows by generation; pdfium by number alone
            pypdf_row = self.reader.xref.get(g, {}).get(num)
            if g != gen or (g == 0 and num in self.reader.xref_objStm) or pypdf_row is None:
                return None
            if self._plain_at(num, pypdf_row, g) != at:
                return None
        return at

    def _plain_at(self, num: int, row: int, gen: int):
        """The offset of the plain header of ``num`` in generation ``gen`` that a row at ``row`` sits on, or None."""
        if not isinstance(row, int) or gen is None or gen < 0:
            return None
        for at, g in self.headers.get(num, {}).items():
            if g == gen and 0 <= row <= at and _LEAD.match(self.data, row).end() == at:
                return at
        return None

    def _check(self, num: int, gen: int, found) -> None:
        reader = self.reader
        if self.packed is None:
            self._build_packed()
        missing = found is None or isinstance(found, NullObject)
        if num not in self.rows_checked:
            self.rows_checked.add(num)
            self._rows_check(num, missing)
        raw = self.headers.get(num, {})
        packed = self.packed.get(num, [])
        if len(raw) + len(packed) > 1:
            self._refuse('object %d has more than one copy' % num)
        if gen == 0 and num in reader.xref_objStm:       # a miss is fine only when no copy exists anywhere
            # finding 2: the stream AND the row's index. pypdf finds the member by number (it ignores the index);
            # pdfium follows the chain's row. A (stream, index) that is no row of the chain is pypdf's REBUILT
            # table's (a byte offset there): the chain's rows, each the one place (`_rows_check`, at least one, in
            # use), are then what pdfium follows, so the index compared is the one place's (review round 2).
            stm, idx = reader.xref_objStm[num]
            if packed and ('p', stm, idx) not in {(k, a, b) for _, k, a, b in self.walk.rows.get(num, [])}:
                idx = packed[0][1]
            if raw or (packed and packed != [(stm, idx)]) or (not packed) != missing:
                self._refuse('object %d is not where the cross-reference packs it' % num)   # finding 2: index too
            return
        row = reader.xref.get(gen, {}).get(num)
        if missing:
            if raw or packed:
                self._refuse('object %d exists but the gate did not read it' % num)
            return
        if packed or row is None or not self._on_header(num, row, gen):
            self._refuse('object %d was read from bytes that are not its header' % num)


def _odd_header(data: bytes, at: int, breaks, meter) -> bool:
    """Could pdfium read the 'obj' word at ``at`` as an object header? True when, skipping white space and
    comments back from it, a number-like byte comes first. Any '%' on a line may start a comment (or sit in a
    string), so EVERY one is tried (round 1, finding 3): the line's end, and the bytes before each '%'. Each line
    is searched once (its start by bisect in ``breaks``, finding 5); past 64 candidates, True."""
    todo, lines, steps = [at], set(), 0
    while todo:
        p = todo.pop()
        steps += 1
        if steps > 64:
            return True
        q = p
        while q > 0 and data[q - 1] in _WHITE:
            q -= 1
        meter.charge(p - q + 1)
        if q == 0:
            continue
        if data[q - 1] in _NUMBERISH:
            return True
        k = bisect.bisect_left(breaks, q - 1) - 1
        line = breaks[k] + 1 if k >= 0 else 0
        if line in lines:          # first reached at its furthest point: every '%' before q is already queued
            continue
        lines.add(line)
        end, pct = q, data.find(b'%', line, q)
        while pct >= 0:
            todo.append(pct)
            if len(todo) > 64:
                end = pct
                break
            pct = data.find(b'%', pct + 1, q)
        meter.charge(end - line + 1)
    return False


def _unescape(m):
    """One '#xx' escape of a name (a '#' and two hex digits), decoded: the one escape every reader decodes alike.
    Any other '#' is left as it is here, as pypdf leaves most of them; pdfium decodes a '#' and ANY two bytes
    (`_pdfium_name`), so a name holding one is judged by `Identity._names` and `name_disagrees`."""
    return bytes.fromhex(m.group(1).decode())


#: TD-NEW-gate-genuine-refusals: a name word both readers cut and decode alike. Every byte printable ASCII (0x21 to
#: 0x7e: no byte one reader reads as white space and the other as part of the word, so both words are the same
#: bytes), no delimiter, and every '#' followed by two hex digits (each reader decodes '#hh' as the byte hh, in one
#: pass: pypdf's ``NameObject.unnumber``, pdfium's PDF_NameDecode, `_pdfium_name`).
_CLEAN_WORD = re.compile(rb'/(?:[' + re.escape(bytes(c for c in range(0x21, 0x7f) if c not in b'()<>[]{}/%#'))
                         + rb']|#[0-9A-Fa-f]{2})*')
#: TD-938: the bytes that end a name word for pdfium but not for pypdf, MEASURED (pypdf 6.21.4, pypdfium2 4.30.0,
#: every byte 0x00-0xff inside a name and right after one): NUL, 0x80 and 0xff. pypdf keeps them in its word;
#: pdfium cuts there, so '/Contents<80> 7 0 R' is one junk key to pypdf and a second /Contents to pdfium. The one
#: byte only pypdf cuts at, 0x0b, is never inside pypdf's word: it is the byte after (`name_disagrees`). Every
#: other byte is cut by both (white space, delimiters) or by neither.
_PDFIUM_ONLY_WS = re.compile(rb'[\x00\x80\xff]')


def name_disagrees(name: str, after: bytes, raw: bytes = None) -> bool:
    """R8: may pdfium read the name pypdf just parsed (``name``, decoded; ``after``, the byte after its word)
    differently? True when a '#' or a character under 0x10 is left in it (a '#' not followed by two hex digits:
    pypdf keeps most as they are, and reads '#+4', '#-0' and a lone '#4' as a byte under 0x10, while pdfium
    decodes a '#' and ANY two bytes of its word), or when 0x0b follows it (pypdf's word ends there; pdfium's
    goes on, '#' escapes and all: '/X#3<0b>' is '/X0' to pdfium, probe D1). Strict: a valid '#0A' is refused.

    TD-NEW-gate-genuine-refusals: a '#' left in the decoded name is allowed when ``raw`` (the word pypdf read, as
    bytes) is a `_CLEAN_WORD`. A '#' can then come only from the escape '#23', which both readers decode to '#'
    (a genuine offer letter's stamp annotation is named '/#23...'). Without ``raw``, or with any other word (a
    bad escape, a lone or trailing '#', 0x80, 0xff, NUL or another control byte in it), the '#' still refuses.

    TD-938: a raw word holding a byte pdfium alone reads as white space (`_PDFIUM_ONLY_WS`) refuses, '#' or no
    '#': pdfium's word, and so its key, ends there and pypdf's goes on."""
    if raw is not None and _PDFIUM_ONLY_WS.search(raw):
        return True
    if '#' in name and not (raw is not None and _CLEAN_WORD.fullmatch(raw)):
        return True
    return min(name, default='/') < '\x10' or after == b'\x0b'


def word_read(stream, start: int, at: int) -> tuple:
    """(the byte after it, the raw word) of the name pypdf read from ``stream`` (a BytesIO) between ``start`` and
    ``at``, for `name_disagrees`. The stream is left at ``at``; the caller charged the bytes."""
    io.BytesIO.seek(stream, start)
    raw = io.BytesIO.read(stream, at - start + 1)
    io.BytesIO.seek(stream, at)
    return raw[at - start:], raw[:at - start]


def _gate_name(word: bytes) -> bytes:
    """A name word as pypdf decodes it, but for the '#' escapes `_BAD_ESCAPE` finds (refused wherever they matter)."""
    return _ESCAPE.sub(_unescape, word)


def _hex(c: int) -> int:
    """pdfium's FXSYS_HexCharToInt: a hex digit's value, 0 for any other byte."""
    return int(chr(c), 16) if chr(c) in '0123456789abcdefABCDEF' else 0


def _pdfium_name(word: bytes) -> bytes:
    """A name word ('/' first) as pdfium's PDF_NameDecode reads it (R8, probes B and D): a '#' with two more bytes
    in the word takes them, each byte that is not a hex digit as 0; a '#' with fewer is kept as it is."""
    out, i, n = bytearray(), 0, len(word)
    while i < n:
        if word[i] == 0x23 and i + 2 < n:
            out.append(_hex(word[i + 1]) * 16 + _hex(word[i + 2]))
            i += 3
        else:
            out.append(word[i])
            i += 1
    return bytes(out)
