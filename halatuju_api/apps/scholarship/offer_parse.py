"""Deterministic parse of the STANDARDISED government offer letters (STPM / Matrikulasi /
Polytechnic) from OCR text — the 'Exact read' path for offers, replacing the Gemini image read
for these fixed-format issuers.

Background: an earlier text-based offer parser (doc_parse P5) was retired 2026-06-18 because the
offer's 2-D label/value layout doesn't survive flattened OCR. This retry is narrower + issuer-aware:
the IDENTITY (name/NRIC) and PATHWAY/INTAKE sit on same lines or in the title (easy), and the
info-block fields are read by ONE shared block reader (`_read_block`, S5): every label's value is
taken by its SHAPE, in letter order, whatever the layout (label block then value block, label and
value interleaved, label and value glued on one line). CONSERVATIVE: returns None (→ Gemini) unless
it locks a coherent read incl. the fields the verdict needs. University (ua_offer) offers vary and
stay on Gemini, except the UMS template (OCR-first S1, `offer_parse_university`). PISMP: OCR-19.

Output mirrors the Gemini offer schema fields read by pathway_engine.student_offer_check:
  candidate_name, candidate_nric, candidate_nric_source, programme, programme_code, institution,
  campus (always ''), stream, intake, reporting_date, reporting_date_label, offer_date, issuer.
Pure + deterministic; never raises. The IC guard and the merge over a prior read live in
`offer_exact` (S5) — the one entry point production and the eval call.
"""
from __future__ import annotations

import re

#: An IC is ASCII digits only (second review: a fullwidth or Arabic-Indic digit matched `\d` and locked
#: an IC). `_IC_END`: no further digit after the twelve, even one space / dash away ("080923-06-0355-1").
_IC = r'([0-9]{6}[- ]?[0-9]{2}[- ]?[0-9]{4})'
_IC_END = r'(?![ \t-]?\d)'
_NRIC_RE = re.compile(r'(?<!\d)(?<!\d[ \t-])' + _IC + _IC_END)
_MALAY_MONTH = (r'(?:JAN\w*|FEB\w*|MAC\w*|APR\w*|MEI|JUN\w*|JUL\w*|OGOS?|OKT\w*|NOV\w*|DIS\w*|'
                r'MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPT?\w*|OCTOBER|DECEMBER)')
_DMY_RE = re.compile(r'(\d{1,2}\s+' + _MALAY_MONTH + r'\s+20\d{2})', re.IGNORECASE)
_NUM_DATE_RE = re.compile(r'(?<!\d)(\d{1,2}[/-]\d{1,2}[/-]20\d{2})(?!\d)')
#: A day range ("8 HINGGA 9 JUN 2026", "13 MEI HINGGA 6 JUN 2026") — the reporting date is its FIRST
#: day (the answers' convention and `pathway_engine.parse_reporting_date`'s); 1.3.0 took the last.
#: ⚠ Every whitespace run in these patterns is BOUNDED ({0,3}) wherever two runs could meet: two
#: unbounded overlapping runs are polynomial backtracking on a long space run (review M1, 2026-11-03:
#: "SESI" + 2,000 spaces took 41 s). `tests/test_offer_parse_s5.py` times every family on such a run.
_RANGE_RE = re.compile(r'(\d{1,2})(?:\s{1,3}(' + _MALAY_MONTH + r'))?\s{0,3}(?:SE)?HINGGA\s{0,3}\d{1,2}\s{1,3}('
                       + _MALAY_MONTH + r')\s{1,3}(20\d{2})', re.IGNORECASE)
_NAME_MARKER = re.compile(r'\b(A\s*/\s*[LP]|BIN|BINTI)\b', re.IGNORECASE)
#: A person's name as these letters print it: letters, spaces and . ' @ / - only (no digit, no colon).
_NAME_SHAPE = re.compile(r"^[A-Za-z][A-Za-z .'’@/-]*[A-Za-z.]$")
#: Template words that can sit where a name is expected (a header line, a salutation) — never a name.
_NOT_NAME = re.compile(r'\b(MALAYSIA|PUTRAJAYA|KEMENTERIAN|PENDIDIKAN|BAHAGIAN|MATRIKULASI|POLITEKNIK|'
                       r'JABATAN|TARIKH|RUJUKAN|SAUDARA|SAUDARI|TUAN|PUAN|KAMI|NO|NAMA|KOLEJ|SEKOLAH|'
                       r'JALAN|TAMAN|KAMPUNG|LORONG|SURAT|TAWARAN|PROGRAM)\b', re.IGNORECASE)


def _decimal_digits(s: str) -> str:
    """Every ASCII digit 0-9 in `s`, in order. '' for a blank.

    ⚠ NOT `text.digits_only`, and not a candidate to become it. That one filters on
    `str.isdigit()`, which also admits superscripts and other digit-LIKE characters; this one keeps
    ASCII 0-9 only — not even `\\d`, which in Python also matches fullwidth and Arabic-Indic digits
    (S5 second review: such a digit locked an IC). The input here is raw OCR text on its way to becoming an
    NRIC, and the difference is not academic: a stray `³` in a scan would be KEPT by the other
    rule, could carry the string to twelve characters, and would be written onto an application
    as part of somebody's identity number. Dropping it is the only safe answer for this caller.

    Code health H7 merged the other two copies of `_digits` and deliberately left this one.
    """
    return re.sub(r'[^0-9]', '', s or '')


def _norm_nric(raw: str) -> str:
    d = _decimal_digits(raw)
    return f'{d[:6]}-{d[6:8]}-{d[8:12]}' if len(d) == 12 else ''


def _first_ic_anywhere(lines) -> str:
    m = _NRIC_RE.search('\n'.join(lines))
    return _norm_nric(m.group(1)) if m else ''


def first_date(s: str) -> str:
    """The date at the START of a value, as printed and DATE ONLY: a range's first day, else a
    'D Month YYYY', else a numeric date. A time window after it ("(8.30 PAGI - 11.30 TENGAHARI)",
    "8.00 PETANG") is never part of it (owner ruling 2026-11-03). '' when the value holds none."""
    s = s or ''
    rm = _RANGE_RE.search(s)
    if rm:
        return f'{rm.group(1)} {(rm.group(2) or rm.group(3)).upper()} {rm.group(4)}'
    m = _DMY_RE.search(s) or _NUM_DATE_RE.search(s)
    return m.group(1).strip() if m else ''


#: The issue date: a "Tarikh" that is NOT "Tarikh dan Masa Daftar" / "Tarikh Daftar" / "Tarikh Lapor
#: Diri" / "Tarikh Kemasukan…" / "Tarikh Cetakan" — i.e. "Tarikh" followed straight by a date (with
#: or without a colon), glued after the reference number too. 1.3.0 matched "Tarikh dan Masa Daftar"
#: and so read the polytechnic REGISTRATION date as the offer date (16 of 20 locks).
_OFFER_DATE_RE = re.compile(r'(?<![A-Za-z])Tarikh[ \t]{0,3}:?[ \t]{0,3}(?=\d)(.{6,30})', re.IGNORECASE)
_OFFER_DATE_ALONE = re.compile(r'^\s*Tarikh[ \t]{0,3}:?\s*$', re.IGNORECASE)


def _offer_date(lines):
    for i, ln in enumerate(lines):
        m = _OFFER_DATE_RE.search(ln)
        if m and first_date(m.group(1)):
            return first_date(m.group(1))
        if _OFFER_DATE_ALONE.match(ln):                         # "Tarikh:" / its date on the next line
            nxt = next((x.strip() for x in lines[i + 1:i + 3] if x.strip()), '')
            if first_date(nxt) and len(nxt) <= 20:
                return first_date(nxt)
    return ''


def _detect(up: str):
    if 'TINGKATAN ENAM' in up and ('SEKTOR OPERASI SEKOLAH' in up or 'KEMASUKAN KE TINGKATAN ENAM' in up):
        return 'stpm'
    if 'PROGRAM MATRIKULASI' in up or 'BAHAGIAN MATRIKULASI' in up:
        return 'matriculation'
    if 'POLITEKNIK' in up and ('JABATAN PENDIDIKAN POLITEKNIK' in up or 'SURAT TAWARAN PENGAJIAN' in up):
        return 'polytechnic'
    return ''


#: The OFFER's own title, per family — a lock requirement since 2.0.0, so a portal page, a slip or a
#: printout that names the family but is not the offer never locks (it goes to the AI reader).
#: Review M2: the title must START a line and be printed in CAPITALS (a portal page says "Tahniah! Anda
#: layak menerima Tawaran Kemasukan Program Matrikulasi" mid-sentence), and a page carrying a portal's
#: own words (`_PORTAL_TELL`) never locks. Checked on the glue-split lines (a glued layer's title follows
#: "Saudara," on one line).
_TITLE = {
    'stpm': re.compile(r'^[ \t]{0,8}TAWARAN\s{1,3}KEMASUKAN\s{1,3}KE\s{1,3}TINGKATAN\s{1,3}ENAM', re.M),
    'matriculation': re.compile(r'^[ \t]{0,8}(?:TAWARAN\s{1,3}KEMASUKAN\s{1,3}PROGRAM|'
                                r'KEPUTUSAN\s{1,3}PERTUKARAN\s{1,3}PROGRAM)', re.M),
    'polytechnic': re.compile(r'^[ \t]{0,8}SURAT\s{1,3}TAWARAN\s{1,3}PENGAJIAN', re.M),
}
#: Second review: also "Tahniah," / "TAHNIAH." + "anda ditawarkan" / "layak", a spaced or underscored
#: "S E M A K A N" / "Semakan_Keputusan", and wider whitespace. A real polytechnic letter's "Tahniah dan
#: sukacita dimaklumkan" is no tell.
#: "Semakan" alone is NOT a tell — a real polytechnic letter says it in its body ("skrin semakan"); the
#: portal's own phrases are (measured on the corpus, 2026-11-03).
_PORTAL_TELL = re.compile(r'(?<![A-Z])S[\s_]{1,2}E[\s_]{1,2}M[\s_]{1,2}A[\s_]{1,2}K[\s_]{1,2}A[\s_]{1,2}N(?![A-Z])|'
                          r'\bSEMAKAN[\s_]{1,3}(?:KEPUTUSAN|TAWARAN|STATUS|PANGGILAN)\b|'
                          r'\b(?:TARIKH|PORTAL)[\s_]{1,3}SEMAKAN\b|^[ \t]{0,8}SEMAKAN[ \t]{0,8}$|'
                          r'\bLAYAK\s{1,5}MENERIMA\b|\bSILA[\s_]{1,5}CETAK\b|\bTAHNIAH\s{0,3}!|'
                          r'\bTAHNIAH\s{0,3}[,.]\s{0,5}(?:ANDA\s{1,5})?(?:DITAWARKAN|LAYAK)\b', re.I | re.M)
#: Zero-width characters a pasted or exported page can hide inside a word (stripped before any match).
_ZERO_WIDTH = re.compile('[\u200b\u200c\u200d\ufeff]')


def _name_ok(name: str) -> bool:
    """A strict name shape: letters and . ' @ / - only, at least 3 letters, no template word. One word
    of more than 10 letters is two words the OCR glued together ("ABUBAKARSIDEK"), not a name to lock."""
    name = (name or '').strip()
    return (bool(_NAME_SHAPE.match(name)) and sum(c.isalpha() for c in name) >= 3
            and not _NOT_NAME.search(name) and (' ' in name or len(name) <= 10))


# ── The shared block reader ──────────────────────────────────────────────────────────────────
# ⚠ THE LABEL→VALUE PAIRING USED TO BE POSITIONAL, SO IT COULD SHIP BY ONE AND NOTHING OBJECTED.
# #125 (polytechnic) and #142 (matriculation) were the same fault: a zip of the labels to the value
# lines BY INDEX put the institution in the programme slot, a date in the Jurusan slot. Each was
# patched in one family's helper, and the same bug came back through the other door. Decision
# 2026-09-10 deferred a shifted block to Gemini and said: "revisit if the deferral rate climbs:
# per-label recovery written ONCE, shared". This is that reader (S5): ONE function for all three
# families, and every label's value must have the label's SHAPE (a date is a date, an institution
# starts "KOLEJ MATRIKULASI"…). The exit guards in `parse_govt_offer` stay as they were.
def _label(pattern):
    """A label at the start of a line, optionally numbered ("2.4."), its value (if any) after it. A
    value on the label's own line counts only after a colon or a clause number (so a body sentence
    that happens to start with the label word is never read as a value)."""
    return re.compile(r'^\s*(?P<num>\d+(?:\.\d+)*\.?\s*)?(?:' + pattern
                      + r')(?![A-Za-z])(?P<colon>[ \t]{0,5}:)?(?P<tail>.*)$', re.IGNORECASE)


#: More label lines than any offer's info block prints (the longest has 8).
MAX_BLOCK_LABELS = 40
_CLAUSE_ONLY = re.compile(r'^\s*\(?\d+(?:\.\d+)*\)?\.?\s*$')


def _hit(pat, ln):
    """The label match on a LABEL line: the label alone, or the label + colon / clause number + value.
    "KOLEJ MATRIKULASI PAHANG" is a value that starts with a label word, not the "Kolej:" label."""
    m = pat.match(ln)
    return m if m and (not m.group('tail').strip() or m.group('colon') or m.group('num')) else None


def _tokens(lines, spec, fillers=()):
    """The info block as a stream: ('L', key) for a label, ('V', text) for a value line. Starts at the
    first label; ends 12 lines after the last one. A bare clause number or a filler label is dropped."""
    first = last = None
    for i, ln in enumerate(lines):
        if any(_hit(pat, ln) for _k, pat, _s in spec) or any(_hit(f, ln) for f in fillers):
            first = i if first is None else first
            last = i
    if first is None:
        return []
    out = []
    for ln in lines[first:last + 13]:
        hit = next(((k, m) for k, pat, _s in spec for m in [_hit(pat, ln)] if m), None)
        if hit:
            key, m = hit
            out.append(('L', key))
            tail = m.group('tail').strip(' :').strip()
            if tail:
                out.append(('V', tail))
        elif any(_hit(f, ln) for f in fillers) or _CLAUSE_ONLY.match(ln) or not ln.strip():
            continue
        else:
            out.append(('V', re.sub(r'^\s*:\s*', '', ln).strip()))
    return out


#: One word that is never the end of a wrapped name: an address word or a state.
_NOT_WRAP = re.compile(r'^(?:JALAN|LORONG|TAMAN|KAMPUNG|KG|KM|BATU|PETI|PERSIARAN|LEBUH|LEBUHRAYA|BANDAR|'
                       r'PULAU|PERAK|SELANGOR|JOHOR|KEDAH|KELANTAN|TERENGGANU|PAHANG|MELAKA|PERLIS|SABAH|'
                       r'SARAWAK|LABUAN|PUTRAJAYA|MALAYSIA|NEGERI|SEMBILAN|PINANG)$')


def _wrapped(line, later):
    """True when ``line`` is the wrapped end of the value above it (a long school / programme name
    printed on two lines): ONE capitalised word, no digit, no address word or state, and not the
    shape of a later label's value."""
    w = (line or '').strip()
    return (bool(re.fullmatch(r"[A-Z][A-Z'’.-]+", w)) and not _NOT_WRAP.match(w)
            and not any(s(w) for s in later))


_POSTCODE_LINE = re.compile(r'^\s*\d{5}\b')


def _town_above_postcode(vals, i):
    """TD-474 (A2.7a): the value line ``i`` sits straight above a postcode line, so it is the address's
    town ("QELANG" / "12345 QELANG"), not the wrapped end of the name above it."""
    return i + 1 < len(vals) and vals[i + 1][0] == vals[i][0] + 1 and bool(_POSTCODE_LINE.match(vals[i + 1][1]))


def _read_block(lines, spec, fillers=(), wraps=(), max_skip=8):
    """{key: value} by SHAPE, in letter order: for each label (as the letter orders them), the next
    value line after it that has the label's shape. A line with the shape of a LATER label means this
    label has no value (it stays ''); a line with no label's shape is skipped (an address line under
    an institution), at most `max_skip` of them. A key in ``wraps`` takes the next line too when
    that line is its wrapped end (`_wrapped`). A real block holds a handful of labels: past
    `MAX_BLOCK_LABELS` label lines it is not an offer's block and reads as nothing (second review: the
    scan was quadratic on "Program" x 8,000). Each label is tried once, and the scan only moves forward."""
    toks = _tokens(lines, spec, fillers)
    shape = {k: s for k, _p, s in spec}
    order = [(i, k) for i, (t, k) in enumerate(toks) if t == 'L']
    if len(order) > MAX_BLOCK_LABELS:
        return {}
    vals = [(i, v) for i, (t, v) in enumerate(toks) if t == 'V']
    out, cur, tried = {}, 0, set()
    for n, (pos, key) in enumerate(order):
        if key in tried:                        # a label printed twice is read once
            continue
        tried.add(key)
        later = [shape[k] for _p, k in order[n + 1:] if k != key]
        j = cur
        while j < len(vals) and vals[j][0] < pos:
            j += 1
        for j in range(j, min(len(vals), j + max_skip + 1)):
            v = vals[j][1]
            if shape[key](v):
                cur = j + 1
                if key in wraps and cur < len(vals) and vals[cur][0] == vals[j][0] + 1 \
                        and _wrapped(vals[cur][1], later) and not _town_above_postcode(vals, cur):
                    v, cur = f'{v} {vals[cur][1].strip()}', cur + 1
                out[key] = v
                break
            if any(s(v) for s in later):        # the next label's value: this label has none
                break
    return out


def _date_shape(v):
    return bool(re.match(r'\s{0,3}\d{1,2}(?:\s{0,3}[/-]|\s{1,3}' + _MALAY_MONTH + r'|\s{0,3}(?:SE)?HINGGA)',
                         v or '', re.I)
                and first_date(v))


def _words_shape(*words):
    allowed = {w.upper() for w in words}
    return lambda v: bool(v) and len(v.split()) <= 3 and all(w.upper() in allowed for w in v.split())


_STREAM_SHAPE = _words_shape('SAINS', 'SOSIAL', 'PERAKAUNAN', 'KEJURUTERAAN', 'KOMPUTER', 'TEKNIKAL',
                             'SASTERA', 'HAYAT', 'FIZIKAL')


def _starts(pattern):
    rx = re.compile(r'^\s*(?:' + pattern + r')\b', re.IGNORECASE)
    return lambda v: bool(rx.match(v or ''))


def _has(pattern):
    rx = re.compile(pattern, re.IGNORECASE)
    return lambda v: bool(rx.search(v or ''))


def _split_glued(text: str, labels) -> str:
    """A glued text layer (the whole letter on one line, labels run into values) → one label per line:
    a line break goes in front of every known label that sits mid-line (class B, #117)."""
    for pat in labels:
        text = re.sub(r'(?<=\S)[ \t]{0,8}(?=' + pat + r')', '\n', text)
    return text


# The verdict-critical fields a lock REQUIRES (so switching off Gemini can't drop them). 2.0.0: the
# institution too, and STPM / matriculation need their stream (the scorer's programme for them, and
# the pathway check's track axis).
_REQUIRED = ('candidate_name', 'candidate_nric', 'programme', 'intake', 'institution')
_REQUIRED_STREAM = ('stpm', 'matriculation')

# Parser version — bump on ANY change to the deterministic capture (doc-recognition versioning
# rule) so re-runs are traceable. 1.1.0: poly slot-guard for the #125 block-misalignment.
# 1.2.0: reject a clause-number stream/institution/programme (#47) → defer to Gemini.
# 1.3.0 (2026-09-10) — the matriculation Jurusan is emitted as `stream` (its home per the Gemini
# schema) as well as inside `programme`, and a shifted label→value pairing now defers to Gemini
# instead of shipping a date as a jurusan.
# 2.0.0 (S5, 2026-11-03) — the output shape changes: one shared block reader by shape (classes A-E);
# `candidate_nric_source`, `programme_code` (the polytechnic code leaves `programme`), `campus` '';
# the intake keeps its words ("SEMESTER 1 TAHUN 2026", "SESI 2026/2027", "SESI I : 2026/2027"); a
# range's FIRST day; the offer date never the registration date; dates carry no time; the offer
# title is required; identity from page 1 (`page1_text`).
# 2.0.1 (A2.7a, 2026-11-09) — TD-474: a one-word line straight above a postcode line is the town, never
# the wrapped end of the institution name.
# 2.1.0 (OCR-first S1, 2026-11-19) — a fourth family, the UMS university offer
# (`offer_parse_university`), read from page 1's LAYOUT text on a digital PDF; its lock carries
# ``rules_lane`` 'ua:UMS'. The three government families read exactly as before.
# 2.2.0 (OCR-first S1c, 2026-11-19) — the UMS read refuses more (TD-699): a reporting range wrapped
# across lines, more withdrawal words (spaced letters too), any programme label line, an '@' or
# "NAME, KG ..." line under the name, and text longer than a page 1. Government families unchanged.
# 2.3.0 (OCR-9, was S-visible 2, 2026-11-21) — a text-layer rules lock needs real ink under every owner-phrase
# word and value on rendered page 1 (`pdf_ink`, `offer_exact`); no lock on ANY rules lane (university or
# government family) when the page-1 text (a university lane's drawn layout; a government letter's text layer)
# or the parsed programme / stream says ASASI (`_rules_exit`). Built on 2.2.0 after OCR-8 shipped it.
# 2.3.1 (TD-702, 2026-11-23) — the PDF gate (pdf_pages._open_pdf -> pdf_layer_guards.GateReader) refuses a crafted
# PDF past 4 whole-file pypdf reads; genuine letters read as before, only the three named crafted shapes change.
# 2.3.2 (TD-710, 2026-11-23) — the PDF gate's GateReader also caps pypdf's lookup work (bytes read, read calls,
# cross-reference rows walked, object-stream entries parsed), also while it opens the file, and
# parses an object stream once; genuine letters read as before, only crafted files past the cap change (and a
# genuine file with about 3,500-6,000 packed objects or more, by shape, which no fixture comes near).
# 2.3.3 (TD-710 gap 2, 2026-11-24) — the two open-time scans pypdf read through its own uncounted copies (a
# cross-reference stream's entries; the object-stream indexes a rebuilt table scans) are charged to the same
# budget; only filter decoding stays uncounted. Gap 3: pypdf's log records are off. Genuine letters as before.
# 2.3.4 (OCR-12 new design, 2026-11-24) — every object number the PDF gate looks up must resolve to ONE object
# (pdf_object_identity): a second copy anywhere in the raw bytes or an object stream, a header pdfium may read
# differently, or an object stream no entry names refuses the file. 5 genuine incremental-update fixtures are now
# refused by the layer gate (owner: strict) and go to the Vision route; every other letter reads as before.
# 2.3.6 (TD-740, 2026-11-25) — pdfium hides a page whose text object reaches past the page box it draws (CropBox
# cut to the MediaBox, judged through every form's matrix): pypdf reads off-page text, pdfium never draws it.
# 2.4.0 (OCR-13 phase 2, 2026-11-26) — the UiTM rules lane: `family_of` reads 'uitm', `diagnose_uitm` locks a
# digital UiTM degree letter from its page-1 layout (`offer_parse_uitm`, `offer_parse_lanes`); every other family reads as before.
# Phase 3 (same day, same unreleased version): 'uum', `diagnose_uum` (`offer_parse_uum`), a lock with no IC.
# Phase 4 (same day, same unreleased version): 'um', `diagnose_um` (`offer_parse_um`), the IC guard as usual.
# Phase 5 (same day, same unreleased version): 'upsi', `diagnose_upsi` (`offer_parse_upsi`), a lock with no IC.
# 2.5.0 (OCR-14 phase 1, 2026-11-26) — owner words for ten more lanes (UTeM measured: no Asasi excuse), and
# UNIMAS / UTHM in `offer_exact.ISSUER_PRINTS_NO_IC`. No reader dispatches to them yet: every letter reads as before.
# Phase 2 (same day, same unreleased version): 'unimas', `diagnose_unimas` (`offer_parse_unimas`), a lock with no IC.
# Phase 3 (same day, same unreleased version): 'uthm', `diagnose_uthm` (`offer_parse_uthm`), a lock with no IC.
# Phase 4 (same day, same unreleased version): 'ukm', `diagnose_ukm` (`offer_parse_ukm`), the IC guard as usual.
# Phases 5, 6 and 8 (same day, same unreleased version): 'utem', 'usm', 'unisza' (`diagnose_<family>` in
# `offer_parse_<family>`), each unlabelled IC corroborate-only (source 'other').
# Phase 7 (same day, same unreleased version): 'umk', `diagnose_umk` (`offer_parse_umk`), the IC guard as usual.
# 2.6.0 (OCR-14b-1): 'umpsa', `diagnose_umpsa` (`offer_parse_umpsa`), the IC guard as usual; the UniSZA withdrawal
# note excused (owner, 27 Nov). 2.7.0 (OCR-14b-2/3; 2.6.0 was live): 'unimap', `diagnose_unimap`
# (`offer_parse_unimap`), its unlabelled IC corroborate-only (source 'other').
# 2.8.0 (OCR-19): 'pismp', `diagnose_pismp` (`offer_parse_pismp`), the IPG teacher-training offer, the IC guard as usual.
# 2.9.0 (UMS C2): a one-column name-like line under a UMS name is the first address line, not a wrapped
# tail; a UMS lock whose name only partly matches the profile name is refused (`offer_exact.name_cut_verdict`).
# 2.10.0 (OCR-19 owed): PISMP subjects closed to the catalogue; half-phrase, DAN campus refuse.
# 2.10.1 (TD-REBUILD-HIDDEN): a file pdfium rebuilds is read from pdfium's own copy (`pdf_rebuild_text`).
PARSER_VERSION = '2.10.2'  # TD-841 (1): the PISMP campus locks only as ONE campus of the closed IPG list
# (`ipg_campuses`, read by the caller).
# A bare ringgit amount ("RM499.00") — the matriculation letter's "Yuran Pendaftaran" value, and a
# tell that the positional block pairing has shifted if it turns up in a text slot.
_MONEY_RE = re.compile(r'^RM\s*[\d,]+(?:\.\d{2})?$', re.IGNORECASE)
_SPACES = re.compile(r'[^\S\n]')


def _identity_of(identity, glue, text):
    name, nric, source = identity([ln.rstrip() for ln in _split_glued(text, glue).splitlines()])
    return (name if name and _name_ok(re.sub(r'\s+', ' ', name)) else ''), nric, source


def _disagree(a, b) -> bool:
    """Two identity reads of one letter that name another person: a different IC, or a different name."""
    (n1, i1), (n2, i2) = a, b
    return bool((i1 and i2 and _decimal_digits(i1) != _decimal_digits(i2))
                or (n1 and n2 and _name_letters(n1) != _name_letters(n2)))


def _name_letters(name: str) -> str:
    return re.sub(r'[^A-Z]', '', (name or '').upper())


def house_date(raw: str) -> str:
    """The reporting date in the house shape the AI path stores ("8 Jun 2031", English month abbreviations;
    `vision._normalise_reporting_date`) — review M4: `pathway_engine.parse_reporting_date` needs a month
    NAME, so a numeric "08/06/2031" stored as printed read as no date at all."""
    if not raw:
        return ''
    from .vision import _normalise_reporting_date
    return _normalise_reporting_date(raw)


def parse_govt_offer(text: str, page1_text: str = None, page1_layout: str = ''):
    """STPM/Matrikulasi/Polytechnic offer OCR text → the offer field dict, or None to defer to
    Gemini. Conservative: None unless the issuer and the offer title are recognised AND every
    required field is read. ``page1_text`` (a digital PDF's page-1 text layer) is where the
    identity is read (owner rule 2026-11-01: only the offer page counts); default ``text``."""
    return diagnose(text, page1_text, page1_layout)['locked']


def _diagnose_ums(out: dict, text: str, page1_text: str, page1_layout: str, page_texts=None) -> dict:
    """The UMS branch of `diagnose` (OCR-first S1). A digital PDF is read ONLY from its page-1 layout
    text — its plain layer glues the name into the address — so a text layer without one never locks
    (guard ``no_layout``). Every refusal is a guard; the letter then goes to the AI as before.
    S1c review round 1 (MED-A): a layout read needs its plain page-1 layer too (guard ``no_plain_layer``),
    and the layout's name must stand as its own words there (`name_in_plain`; guard ``name_not_plain``).
    S1c review round 2: the status and withdrawal checks also read the FULL letter text, every page
    (`letter_refusal`), so a page-2 cancellation or status letter refuses too.
    S1c owner words (20 Nov), in this order: a digital PDF needs its drawn page texts (``page_texts``,
    `pdf_pages.pdf_page_texts`; guards ``no_page_texts`` / ``too_many_pages`` / ``hidden_page``, round 3 MED 4
    and review round 1); the DRAWN text (render-mode visible: colour, size, covering and off-page placement are
    not checked yet) of PAGE 1 — its layout, or a scan's own text — must show ALL the owner's phrases
    (`offer_owner_words`; on a text-layer PDF, not the letterhead-picture ones; guard ``owner_words_missing``,
    the phrase NUMBERS in ``out['owner_words_missing']``), looked for only when `read_ums` has not refused;
    then each anchored value must sit right after its owner phrase on page 1 (`anchor_refusal`, review round 3
    part B: guards ``anchor_once`` / ``anchor_name`` / ``anchor_ic`` / ``anchor_code``); then the checks above;
    a letter, digit or mark outside Latin, or one NFKC changes, in a digital letter's text refuses
    (``foreign_letters``, owner words review rounds 2-3; never on a scan); last, a later page showing a second
    offer refuses (``second_offer``, MED 3)."""
    from .offer_owner_words import missing
    from .offer_parse_university import LANE, MAX_LETTER_CHARS, NAME_TAIL, name_in_plain, read_ums
    from .offer_ums_refusal import (anchor_refusal, foreign_letters, later_pages_refusal, letter_refusal,
                                    page_texts_refusal)
    if out['portal']:
        return out
    if page1_text.strip() and not page1_layout.strip():
        out['guard'] = 'no_layout'
        return out
    if page1_layout.strip() and not page1_text.strip():
        out['guard'] = 'no_plain_layer'
        return out
    digital = bool(page1_layout.strip())
    pages = [_SPACES.sub(' ', _ZERO_WIDTH.sub('', t or '')) for t in (page_texts or ())]
    fields, reason = read_ums(page1_layout if digital else text)
    out['name_tail'] = (fields or {}).pop(NAME_TAIL, '')   # C2 r1: off the fields, for `offer_exact` only
    out['fields'], out['titled'] = fields, fields is not None
    shown = page1_layout if digital else text    # page 1 only: no phrase across a page break (review round 1)
    early = page_texts_refusal(pages) if digital else ''
    if not early and len(shown) > MAX_LETTER_CHARS:
        early = 'too_long'
    if not early and not reason:                 # read_ums refused: no owner-words walk (review round 1, LOW 5)
        out['owner_words_missing'] = missing(LANE, shown, text_pdf=digital)
        early = 'owner_words_missing' if out['owner_words_missing'] else ''
    reason = early or reason
    if not reason:
        reason = anchor_refusal(shown, fields, digital)   # each value right after its owner phrase (round 3 B)
    if not reason and digital:
        reason = letter_refusal(text)            # every page: a status letter or a withdrawal (review round 2)
    if not reason and digital and foreign_letters(text, page1_text, page1_layout, *pages):
        reason = 'foreign_letters'               # a Cyrillic / Greek letter in a text layer (owner words round 2)
    if not reason and digital and not name_in_plain(fields['candidate_name'], page1_text, page1_layout):
        reason = 'name_not_plain'
    if not reason and digital:
        reason = later_pages_refusal(pages[1:], fields['candidate_nric'], fields['reporting_date'], fields['intake'],
                                     fields['programme_code'], fields['programme'])
    if reason.startswith('empty:'):
        out['empty_required'] = reason[len('empty:'):].split(',')
    elif reason:
        out['guard'] = reason
    else:
        out['locked'] = {**fields, '_family': 'ums', 'rules_lane': LANE, '_offer_parser_version': PARSER_VERSION}
    return out


def _rules_exit(out: dict, shown: str) -> dict:
    """EVERY rules lane's last step — the university lanes (UMS now; S2 / S3 pass through it too) AND the three
    government families (STPM, matriculation, polytechnic): a lock whose page-1 text ``shown`` (a university
    letter: a digital PDF's DRAWN page-1 layout, render-mode visible, a scan its own text; a government letter: a
    digital PDF's page-1 TEXT LAYER, not checked for visibility, a scan its own text) or whose parsed programme or
    stream says ASASI (whole, glued, spaced or OCR-misread)
    (`offer_owner_words.ai_only`) does not lock — guard ``asasi_ai_read`` — and the AI reads the letter (owner,
    20 Nov: "For now, let AI handle Asasi"). A letter already refused keeps its own guard.
    OCR-13: a UNIVERSITY lock (it carries ``rules_lane``) is judged per lane: its one excused letterhead line
    blanked first (`ai_only_on_lane`; UiTM's "Asasi & Diploma" office line only), and an English "Foundation in"
    programme counts as Asasi (`programme_ai_only`, the programme field only). The government families as before."""
    from .offer_owner_words import ai_only, ai_only_on_lane, programme_ai_only
    lock = out['locked']
    if not lock:
        return out
    lane = lock.get('rules_lane') or ''
    guard = ((ai_only_on_lane(lane, shown) if lane else ai_only(shown))
             or (programme_ai_only if lane else ai_only)(lock.get('programme') or '')
             or ai_only(lock.get('stream') or ''))
    if guard:
        out['locked'], out['guard'] = None, guard
    return out


def family_of(text: str) -> str:
    """The family `diagnose` reads ``text`` as: a government family ('stpm', 'matriculation', 'polytechnic'),
    else 'ums' for the UMS offer title, else 'uitm' for a UiTM offer, else 'uum' for a UUM admissions letter, else
    'um' for a UM admissions letter, else 'upsi' for a UPSI one (OCR-13), else 'unimas' for a UNIMAS one,
    else 'uthm' for a UTHM one, else 'ukm' for a UKM one, else 'utem' for a UTeM one, else 'usm' for a USM one, else 'umk' for a UMK one, else 'unisza' for a UniSZA one (OCR-14), else 'umpsa' for a UMPSA one (OCR-14b), else 'unimap' for a UniMAP one (OCR-14b-2), else 'pismp' for an IPG PISMP one (OCR-19), else ''. ONE helper for `diagnose` and `offer_exact._ums_family` (S1c), so the lane switch and the
    parser never disagree on which letter is a UMS letter."""
    from .offer_parse_uitm import is_uitm
    from .offer_parse_um import is_um
    from .offer_parse_unimas import is_unimas
    from .offer_parse_ukm import is_ukm
    from .offer_parse_umk import is_umk
    from .offer_parse_umpsa import is_umpsa
    from .offer_parse_pismp import is_pismp
    from .offer_parse_unimap import is_unimap
    from .offer_parse_unisza import is_unisza
    from .offer_parse_university import is_ums
    from .offer_parse_upsi import is_upsi
    from .offer_parse_uthm import is_uthm
    from .offer_parse_usm import is_usm
    from .offer_parse_utem import is_utem
    from .offer_parse_uum import is_uum
    up = _SPACES.sub(' ', _ZERO_WIDTH.sub('', text or '')).upper()
    return _detect(up) or ('ums' if is_ums(up) else 'uitm' if is_uitm(up) else 'uum' if is_uum(up)
                           else 'um' if is_um(up) else 'upsi' if is_upsi(up) else 'unimas' if is_unimas(up)
                           else 'uthm' if is_uthm(up) else 'ukm' if is_ukm(up) else 'utem' if is_utem(up)
                           else 'usm' if is_usm(up) else 'umk' if is_umk(up)
                           else 'unisza' if is_unisza(up) else 'umpsa' if is_umpsa(up)
                           else 'unimap' if is_unimap(up) else 'pismp' if is_pismp(up) else '')


def diagnose(text: str, page1_text: str = None, page1_layout: str = '', page_texts=None, blank_page2=False,
             ipg_campuses=()) -> dict:
    """The parser's whole walk, for `parse_govt_offer` and the eval (`offer_replay`): ``{family,
    titled, portal, fields (the read before the exit checks, or None), empty_required, guard, locked}``
    — ``locked`` is the lock (the field dict) or None.

    ``page1_text`` is a digital PDF's page-1 text layer, given ONLY when ``text`` is that PDF's own text
    layer (`offer_exact` decides — review H1). The identity is read from it, AND from ``text``: when the
    two disagree (another IC, another name) the letter does not lock (guard ``identity_disagree``).
    ``page1_layout`` is that page's LAYOUT text (`pdf_rules_pages.pdf_page1_layout`) — read by the UMS family
    only (`_diagnose_ums`), with ``page_texts`` (`pdf_pages.pdf_page_texts`: each page's drawn text, render-mode visible).
    ``blank_page2`` (`offer_exact.blank_page2_excused`) reaches the UniMAP branch only (OCR-14b-3); ``ipg_campuses``
    (`offer_exact.ipg_campus_names`, the closed IPG list; TD-841) the PISMP branch only: none given, no campus locks."""
    text = _SPACES.sub(' ', _ZERO_WIDTH.sub('', text or ''))   # no-break spaces as spaces; no zero-width
    page1_text = _SPACES.sub(' ', _ZERO_WIDTH.sub('', page1_text or ''))
    up = text.upper()
    fam = family_of(text)
    out = {'family': fam, 'titled': False, 'portal': bool(_PORTAL_TELL.search(text)), 'fields': None,
           'empty_required': [], 'guard': None, 'locked': None}
    if fam == 'ums':                             # a university lane: S2 / S3 add theirs here, through the same exit
        layout = _SPACES.sub(' ', _ZERO_WIDTH.sub('', page1_layout or ''))
        return _rules_exit(_diagnose_ums(out, text, page1_text, layout, page_texts),
                           layout if layout.strip() else text)
    if fam in ('uitm', 'uum', 'um', 'upsi', 'unimas', 'uthm', 'ukm', 'utem', 'usm', 'umk', 'unisza', 'umpsa', 'unimap', 'pismp'):  # OCR-13/14/19: their branches live in `offer_parse_lanes`
        from . import offer_parse_lanes as lanes
        layout = _SPACES.sub(' ', _ZERO_WIDTH.sub('', page1_layout or ''))
        branch = getattr(lanes, f'diagnose_{fam}')
        extra = (bool(blank_page2),) if fam == 'unimap' else ()      # OCR-14b-3: the one lane with the excuse
        extra = (tuple(ipg_campuses or ()),) if fam == 'pismp' else extra   # TD-841: the closed campus list
        return _rules_exit(branch(out, text, page1_text, layout, page_texts, *extra), layout if layout.strip() else text)
    if not fam:
        return out
    return _rules_exit(_diagnose_govt(out, fam, text, page1_text, up), page1_text if page1_text.strip() else text)


def _diagnose_govt(out: dict, fam: str, text: str, page1_text: str, up: str) -> dict:
    """The government-family branch of `diagnose` (STPM, matriculation, polytechnic); `diagnose` passes its
    result through `_rules_exit`, as every university lane's."""
    from .offer_parse_families import _FAMILY
    reader, identity, glue = _FAMILY[fam]
    split = _split_glued(text, glue)
    out['titled'] = bool(_TITLE[fam].search(split))
    if not out['titled'] or out['portal']:
        return out
    lines = [ln.rstrip() for ln in split.splitlines()]
    name, nric, source = _identity_of(identity, glue, page1_text if page1_text.strip() else text)
    fields = out['fields'] = {
        'candidate_name': name, 'candidate_nric': nric, 'candidate_nric_source': source if nric else 'none',
        'programme_code': '', 'campus': '', 'stream': '', **reader(lines, up), 'offer_date': _offer_date(lines)}
    fields['reporting_date'] = house_date(fields.get('reporting_date', ''))
    if page1_text.strip() and _disagree((name, nric), _identity_of(identity, glue, text)[:2]):
        out['guard'] = 'identity_disagree'
    required = _REQUIRED + (('stream',) if fam in _REQUIRED_STREAM else ())
    out['empty_required'] = [k for k in required if not (fields.get(k) or '').strip()]
    # A bare numbered-clause header leaked as a field value means the label-anchored layout read
    # went wrong (#47: the STPM section labels '2.4.'/'2.5.' latched as stream/institution). Don't
    # trust a corrupt deterministic read — defer the whole offer to Gemini (which reads the body
    # correctly). A bare N.N. token is NEVER a valid stream / institution / programme.
    from .card_display import looks_like_clause_number, looks_like_date
    slots = ('stream', 'institution', 'programme')
    from .offer_ums_refusal import not_official_said
    if out['guard']:
        pass
    elif not_official_said(text) or not_official_said(page1_text):
        out['guard'] = 'not_an_offer'           # OCR-14 (owner 26 Nov): "bukan surat tawaran rasmi" never locks
    elif any(looks_like_clause_number(fields.get(k, '')) for k in slots):
        out['guard'] = 'clause_number'
    # ⚠⚠ THE #125 / #142 FAULT HAPPENED TWICE BECAUSE THE FIRST FIX WAS SCOPED TO ONE PARSER. A DATE
    # or a RINGGIT AMOUNT is never a stream, an institution or a programme; seeing one means the
    # block read went wrong, and a partly-wrong deterministic read is worth less than no
    # deterministic read: defer the whole offer to Gemini. THIS guard is at the single exit point and
    # covers ALL THREE families; do not move it back into a per-family helper (lesson #125 / #142).
    elif any(looks_like_date(fields.get(k, '')) or _MONEY_RE.match((fields.get(k, '') or '').strip())
             for k in slots):
        out['guard'] = 'date_or_money'
    if not out['empty_required'] and not out['guard']:
        out['locked'] = {**fields, '_family': fam, '_offer_parser_version': PARSER_VERSION}
    return out
