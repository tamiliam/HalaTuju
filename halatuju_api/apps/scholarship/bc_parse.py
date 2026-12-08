"""Deterministic, geometry-based birth-certificate reader.

Mirrors the results-slip approach (``academic_engine.parse_spm_slip``): read Google-Vision
WORD BOXES (not flattened text), re-linearise them by position into clean rows, **classify the
version** (bilingual vs monolingual), then read each field from the gap between its KNOWN adjacent
labels. Reading by position is what beats the flattened-OCR cross-wire (#10): the child's ``Nama``
and the father's ``Nama`` land far apart on the form, but in row order each value sits cleanly
between its own pair of label anchors.

A field whose section header isn't present — a cropped upload (#27) — comes back EMPTY, never
inferred. So a partial/forged doc yields blanks, which the genuineness gate + the re-upload nudge
then handle; the parser itself can't hallucinate a person who isn't on the page.

Returns ``{bc_child_name, bc_child_nric, bc_father_name, bc_father_nric, bc_mother_name,
bc_mother_nric, bc_number, _bc_version, _bc_reader_version}`` or ``None`` to defer to the Gemini-image fallback (not a
BC, or too little structure to read deterministically). PII-free unit tests build synthetic word
lists; real certs are validated locally.
"""
import re
from typing import Optional

# Bump when a change to this reader can change what it returns for the SAME word boxes, so a
# read can be traced to the rules that made it (stamped on every read as `_bc_reader_version`).
# 2026-12-08.1 — request #90: a certified-copy stamp inside the child band is cut out by position
#                (capitals-only anchors; a box cutting through a name gives no name).
BC_READER_VERSION = '2026-12-08.1'

# NRIC: 12 digits, JPN-spaced ("821001-14 - 6094", "670107-04-5077", "080514-14-0354").
_NRIC_RE = re.compile(r'(\d{6})\s*-?\s*(\d{2})\s*-?\s*(\d{4})')
# JPN register number ("No. Daftar"): 1-2 letters + 4-6 digits (BZ 46718, BS33797, CA 52457).
_REG_RE = re.compile(r'\b([A-Z]{1,2})\s?(\d{4,6})\b')

# All-caps tokens that are NEVER part of a person's name (chrome that can fall inside a band if a
# bracket over-runs). Name VALUES are all-caps and labels are Title-case, so within a tight bracket
# this set is mostly a safety net.
_STOP_CAPS = {
    'KERAJAAN', 'MALAYSIA', 'SIJIL', 'KELAHIRAN', 'GOVERNMENT', 'BIRTH', 'CERTIFICATE',
    'KANAK', 'KANAK-KANAK', 'BAPA', 'IBU', 'CHILD', 'FATHER', 'MOTHER', 'PEMAKLUM', 'INFORMANT',
    'WARGANEGARA', 'BUKAN', 'INDIA', 'MELAYU', 'CINA', 'HINDU', 'ISLAM', 'BUDDHA', 'KRISTIAN',
    'PEREMPUAN', 'LELAKI', 'TAHUN', 'MAKLUMAT', 'TIDAK', 'BERKENAAN', 'JPN', 'UPN',
    'HOSPITAL', 'KLINIK', 'PUSAT', 'KESIHATAN',  # place-of-birth words can edge a name band
}
_PATRONYMIC = {'A', 'L', 'P', 'S', 'O', 'D', 'BIN', 'BINTI', 'N.', 'A/L', 'A/P', 'S/O', 'D/O'}
# Letterhead words that may glue into ONE all-caps blob across a PDF page break
# (e.g. 'RANEGARAMALAYSIAJABATANPE') — reject any token CONTAINING one, not just an exact match.
_STOP_SUBSTR = ('MALAYSIA', 'KERAJAAN', 'JABATAN', 'PENDAFTARAN', 'KELAHIRAN', 'KEMATIAN',
                'REGISTRATION', 'GOVERNMENT', 'CERTIFICATE')


def _rows(words):
    """Group word boxes into visual rows (by cy proximity), each sorted left→right, rows top→bottom.
    Returns [{'cy', 'tokens': [str], 'text': str}]."""
    ws = sorted((w for w in words if (w.get('text') or '').strip()), key=lambda w: (w['cy'], w['cx']))
    rows, cur, last = [], [], None
    for w in ws:
        h = w.get('h') or 20
        if last is None or abs(w['cy'] - last) <= max(12, h * 0.6):
            cur.append(w)
        else:
            rows.append(cur)
            cur = [w]
        last = w['cy']
    if cur:
        rows.append(cur)
    return [_bc_row(r) for r in rows]


def _bc_row(ws):
    """One visual row from its word boxes (kept as 'words' so a band can later drop a stamp)."""
    ws = sorted(ws, key=lambda w: w['cx'])
    toks = [w['text'] for w in ws]
    return {'cy': sum(w['cy'] for w in ws) / len(ws), 'tokens': toks, 'text': ' '.join(toks),
            'words': ws}


# ── certified-copy stamp (request #90) ─────────────────────────────────────────
# A certified copy carries an officer's stamp ("DISAHKAN SALINAN YANG BENAR", then the officer's
# NAME, post and date). It is all-caps like a name VALUE, so where it lands inside the child band
# the bracket used to read the officer as the child. The guard is GEOMETRIC, not a name blocklist:
# the stamp's header words anchor a box (its own width, padded, and a few lines down), and every
# word inside that box is dropped from the child band — the officer's name included, whatever it
# is. No header word, no box: the read is exactly as before.
# Review F6: an anchor counts only when PRINTED IN CAPITALS, as a stamp is — the form's own
# mixed-case wording ("Salinan", "Disahkan bahawa ...", "Certified") is not a stamp. And a box
# that cuts THROUGH a run of name words (some inside, some outside) gives no child name at all
# (the read defers): a truncated name must never pass as a firm read.
# Known limits (review r2; a guard, not a guarantee):
# - an OCR misread of the anchor word (one not in _STAMP_ANCHORS) makes no box, so the officer's
#   name can still read as the child, as before #90;
# - an officer line further below the header than _STAMP_LINES_DOWN is outside the box;
# - an ALL-CAPS 'SALINAN' title elsewhere in the child band also makes a box, which can empty or
#   cut the name: the read then defers to Gemini (never a wrong name, but a Gemini call);
# - the Gemini fallback's prompt is unchanged, so a deferred read has no stamp guard of its own;
# - only the child band is guarded: a stamp over the father / mother band is read as before.
_STAMP_ANCHORS = {'DISAHKAN', 'DISALKAN', 'SALINAN', 'DIAKUI', 'CERTIFIED'}
_STAMP_WORDS = _STAMP_ANCHORS | {'YANG', 'BENAR', 'BEHAR', 'SEBENAR', 'SAH', 'TRUE', 'COPY'}
_STAMP_LINES_DOWN = 8        # header + signature + officer name + post + date, in text heights
_STAMP_PAD = 1.5             # sideways slack either side of the header, in text heights


def _word_span(w):
    """(left, right) x-extent of a word box; the baseline length when Vision gives it."""
    h = w.get('h') or 20
    width = w.get('wlen') or len(w.get('text') or '') * 0.55 * h
    return w['cx'] - width / 2, w['cx'] + width / 2


def _stamp_key(t):
    return re.sub(r'[^A-Z]', '', (t or '').upper())


def _is_stamp_anchor(t):
    """A stamp header word, printed in capitals (review F6: 'Salinan' / 'Disahkan' is form text)."""
    letters = re.sub(r'[^A-Za-z]', '', t or '')
    return bool(letters) and letters.isupper() and _stamp_key(t) in _STAMP_ANCHORS


def _stamp_zones(rows):
    """Boxes (x0, x1, y0, y1) covering each certified-copy stamp on the page."""
    zones = []
    for r in rows:
        ws = r['words']
        for i, w in enumerate(ws):
            if not _is_stamp_anchor(w['text']):
                continue
            lo = hi = i                                   # widen along the header line
            while lo > 0 and _stamp_key(ws[lo - 1]['text']) in _STAMP_WORDS:
                lo -= 1
            while hi + 1 < len(ws) and _stamp_key(ws[hi + 1]['text']) in _STAMP_WORDS:
                hi += 1
            seg = ws[lo:hi + 1]
            h = max((s.get('h') or 20) for s in seg)
            x0 = min(_word_span(s)[0] for s in seg) - _STAMP_PAD * h
            x1 = max(_word_span(s)[1] for s in seg) + _STAMP_PAD * h
            cy = sum(s['cy'] for s in seg) / len(seg)
            zones.append((x0, x1, cy - h, cy + _STAMP_LINES_DOWN * h))
    return zones


def _in_zone(w, zones):
    return any(x0 <= w['cx'] <= x1 and y0 <= w['cy'] <= y1 for x0, x1, y0, y1 in zones)


def _band_without_stamp(rows, start_i, end_i, zones):
    """rows [start_i, end_i) with stamp words removed, the band's label row always kept first.

    The label row stays in place (even if emptied) so the span helpers' "start after the label"
    indexing holds; any other row left empty is dropped, so a stamp's date line no longer cuts the
    name scan short."""
    def strip(r):
        return [w for w in r['words'] if not _in_zone(w, zones)] if zones else r['words']

    first = strip(rows[start_i])
    band = [_bc_row(first) if first else {'cy': rows[start_i]['cy'], 'tokens': [], 'text': '', 'words': []}]
    for r in rows[start_i + 1:end_i]:
        kept = strip(r)
        if kept:
            band.append(_bc_row(kept))
    return band


_RUN_GAP = 1.5               # a wider gap than this (in text heights) starts a new run of words


def _word_runs(ws):
    """The row's words (left→right) split into runs: words closer than `_RUN_GAP` text heights."""
    runs, cur = [], []
    for w in ws:
        if cur:
            gap = _word_span(w)[0] - _word_span(cur[-1])[1]
            if gap > _RUN_GAP * max(w.get('h') or 20, cur[-1].get('h') or 20):
                runs.append(cur)
                cur = []
        cur.append(w)
    if cur:
        runs.append(cur)
    return runs


def _stamp_cuts_a_name(rows, start_i, end_i, zones):
    """True when a stamp box cuts THROUGH a run of name words in rows [start_i, end_i): some of
    the run's name words inside the box, some outside (review F6). The band's name would then be
    a fragment of a name, so the caller reads no name at all."""
    for r in rows[start_i:end_i]:
        for run in _word_runs(r['words']):
            names = [w for w in run if _is_name_tok(w['text'])]
            inside = [w for w in names if _in_zone(w, zones)]
            if inside and len(inside) < len(names):
                return True
    return False


def _norm_letters_upper(s):
    """Upper-case, LETTERS ONLY — every digit, space and separator deleted outright.

    Named for its exact rule by code health H7: this app had four `_norm`s and no two agreed.
    This is the aggressive one, and the deletion of digits is the point — a birth-certificate row
    is located by its label wording, and the OCR's stray column numbers must not break the match.
    It is therefore the one that must NEVER be merged with a normaliser that keeps digits.
    """
    return re.sub(r'[^A-Z]', '', (s or '').upper())


def _find(rows, *needles, start=0, end=None):
    """First row index in [start, end) whose normalised text contains any needle (also normalised)."""
    end = len(rows) if end is None else end
    needles = [_norm_letters_upper(n) for n in needles]
    for i in range(start, end):
        t = _norm_letters_upper(rows[i]['text'])
        if any(n in t for n in needles):
            return i
    return -1


def _is_name_tok(t):
    if t == '/':
        return True
    if not re.match(r'^[A-Z][A-Z.]*$', t):     # all-caps (values); Title-case labels are dropped
        return False
    if any(s in t for s in _STOP_SUBSTR):      # glued letterhead blob (a name never contains these)
        return False
    return t in _PATRONYMIC or t not in _STOP_CAPS


def _name_in_span(rows, start_i, end_i):
    """The personal name in rows (start_i, end_i): the all-caps tokens, patronymic joined.

    Stops at the first row containing a DIGIT — a name is always immediately followed by a field
    that carries digits (the child's date of birth, a parent's IC/age), so the digit row marks the
    end of the name. This is what bounds the name when the end LABEL is unreliable: OCR routinely
    interleaves the DOB value into the 'Tarikh dan Waktu Kelahiran' label (e.g. 'Tarikh 20 dan JUN
    2008 Waktu Kelahiran'), which would otherwise let the name run on into the date + place of birth."""
    toks = []
    for r in rows[start_i + 1:end_i]:
        if any(c.isdigit() for c in r['text']):
            break
        toks += [t for t in r['tokens'] if _is_name_tok(t)]
    name = ' '.join(toks)
    name = re.sub(r'\bA\s*/\s*([LP])\b', r'A/\1', name)        # A / L → A/L
    name = re.sub(r'\b([SD])\s*/\s*O\b', r'\1/O', name)        # S / O → S/O
    name = re.sub(r'\s*/\s*', '/', name) if '/' in name and 'A/' not in name and 'S/' not in name and 'D/' not in name else name
    return re.sub(r'\s+', ' ', name).strip(' /')


def _nric_in_span(rows, start_i, end_i):
    for r in rows[start_i:end_i]:
        m = _NRIC_RE.search(r['text'])
        if m:
            return f'{m.group(1)}-{m.group(2)}-{m.group(3)}'
    return ''


_MONTH_TOK = {
    'JAN': 1, 'JANUARI': 1, 'JANUARY': 1, 'FEB': 2, 'FEBRUARI': 2, 'FEBRUARY': 2,
    'MAC': 3, 'MAR': 3, 'MARCH': 3, 'APR': 4, 'APRIL': 4, 'MEI': 5, 'MAY': 5,
    'JUN': 6, 'JUNE': 6, 'JUL': 7, 'JULAI': 7, 'JULY': 7, 'OGO': 8, 'OGOS': 8,
    'AUG': 8, 'AUGUST': 8, 'SEP': 9, 'SEPT': 9, 'SEPTEMBER': 9, 'OKT': 10, 'OCT': 10,
    'OKTOBER': 10, 'OCTOBER': 10, 'NOV': 11, 'NOVEMBER': 11, 'DIS': 12, 'DEC': 12,
    'DISEMBER': 12, 'DECEMBER': 12,
}


def _dob_in_span(rows, start_i, end_i) -> str:
    """The child's printed date of birth within a row band, as ``DD MON YYYY`` (or a numeric
    date if that is how it is printed). '' when it cannot be read.

    ⚠ Token-wise, NOT a single regex: the OCR interleaves the value into its own label
    ('Tarikh 20 dan JUN 2008 Waktu Kelahiran'), so the day, month and year are not adjacent.
    Anchor on the MONTH WORD and take the nearest bare 1-2 digit day before it and the
    nearest 4-digit year after it.
    """
    toks = []
    for r in rows[start_i:end_i]:
        toks.extend((r.get('text') or '').replace('/', ' ').replace('-', ' ').split())
    for i, t in enumerate(toks):
        mon = _MONTH_TOK.get(t.upper().strip('.,'))
        if not mon:
            continue
        day = next((x for x in reversed(toks[max(0, i - 4):i])
                    if x.isdigit() and 1 <= len(x) <= 2 and 1 <= int(x) <= 31), '')
        yr = next((x for x in toks[i + 1:i + 5]
                   if x.isdigit() and len(x) == 4 and 1900 <= int(x) <= 2099), '')
        if day and yr:
            return f'{int(day):02d} {t.upper().strip(".,")} {yr}'
    band = ' '.join((r.get('text') or '') for r in rows[start_i:end_i])
    m = re.search(r'\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})\b', band)
    return m.group(0) if m else ''


def parse_bc(words) -> Optional[dict]:
    rows = _rows(words)
    if not rows:
        return None
    full = _norm_letters_upper(' '.join(r['text'] for r in rows))
    if 'SIJILKELAHIRAN' not in full and 'BIRTHCERTIFICATE' not in full:
        return None                                            # not a BC → Gemini/genuineness

    # ── classify version ──────────────────────────────────────────────────────
    bilingual = any(_norm_letters_upper(n) in full for n in ('CHILD', 'FATHER', 'MOTHER', 'FULL NAME', 'BIRTH CERTIFICATE'))
    version = 'bilingual' if bilingual else 'mono'

    # ── section headers (Malay tokens — present in BOTH versions) ──────────────
    ci = _find(rows, 'KANAK-KANAK', 'KANAK KANAK')
    fi = _find(rows, 'BAPA', start=max(ci, 0))
    mi = _find(rows, 'IBU', start=max(fi, 0))
    # Informant block — the exclusion bound. The header is 'PEMAKLUM' on some certs, 'PEMBERITAHU' on
    # others; both must bound the mother band so the informant (often a parent) never bleeds in.
    pi = _find(rows, 'PEMAKLUM', 'PEMBERITAHU', start=max(mi, 0))
    end = pi if pi != -1 else len(rows)

    # ── child IC: the 12-digit NRIC ABOVE the KANAK-KANAK header (top-right), NOT the
    #    letter-prefixed No. Daftar; born-date encoded, equals the student's own NRIC ──
    child_nric = _nric_in_span(rows, 0, ci) if ci != -1 else ''

    # ── child name: between KANAK-KANAK and "Tarikh dan Waktu Kelahiran" (fallback: BAPA) ──
    #    A certified-copy stamp inside the band is cut out first (see _stamp_zones): its officer's
    #    name must never read as the child, nor its date as the date of birth. If nothing is left,
    #    the name stays blank and the read defers (None) — never a guess.
    child_name = ''
    child_dob = ''
    if ci != -1:
        f_end = fi if fi != -1 else len(rows)
        ti = _find(rows, 'Tarikh dan Waktu', 'Tarikh dan Waktu Kelahiran', start=ci + 1,
                   end=f_end)
        zones = _stamp_zones(rows)
        name_band = _band_without_stamp(rows, ci, ti if ti != -1 else f_end, zones)
        child_name = ('' if _stamp_cuts_a_name(rows, ci, ti if ti != -1 else f_end, zones)
                      else _name_in_span(name_band, 0, len(name_band)))
        dob_band = _band_without_stamp(rows, ti if ti != -1 else ci, f_end, zones)
        child_dob = _dob_in_span(dob_band, 0, len(dob_band))

    # ── the child IC must not CONTRADICT the printed date of birth ─────────────
    # ⚠ The child row is what ties this certificate to THIS student, so a wrong number reads
    # as a confident wrong-person mismatch and would BLOCK them — worse than a blank. The
    # position bracket above is the primary constraint (digits-only, above KANAK-KANAK, so
    # never the letter-prefixed register number); this drops a number the certificate's own
    # date of birth REFUTES. An unreadable date leaves the positional read standing —
    # deliberately, since dropping it would discard reads that are correct today.
    if child_nric and child_dob:
        from .vision import nric_dob_agrees
        if not nric_dob_agrees(child_nric, child_dob):
            child_nric = ''

    # ── father: between BAPA and IBU; name up to "No. Kad Pengenalan"; IC = first NRIC after it
    #    within the band (the value can be on the label row OR the next — so search to the band end,
    #    not a fragile "Umur" bound which sits on the LABEL row while the value is on the next). ──
    father_name = father_nric = ''
    if fi != -1:
        f_end = mi if mi != -1 else end
        # Anchor on the distinctive 'PENGENALAN' token, not 'Kad Pengenalan': the bilingual label
        # interleaves with its English co-label ("No. Identity Kad Card No. Pengenalan"), so the
        # two Malay words aren't contiguous — but 'PENGENALAN' survives and isn't ambiguous.
        f_kp = _find(rows, 'PENGENALAN', start=fi + 1, end=f_end)
        father_name = _name_in_span(rows, fi, f_kp if f_kp != -1 else f_end)
        father_nric = _nric_in_span(rows, f_kp if f_kp != -1 else fi, f_end)

    # ── mother: between IBU and PEMAKLUM (never the informant); same field layout ──
    mother_name = mother_nric = ''
    if mi != -1:
        m_kp = _find(rows, 'PENGENALAN', start=mi + 1, end=end)
        mother_name = _name_in_span(rows, mi, m_kp if m_kp != -1 else end)
        mother_nric = _nric_in_span(rows, m_kp if m_kp != -1 else mi, end)

    # ── register number (No. Daftar) — letter-prefixed (BZ 46718 / BS33797), so distinct from the
    #    all-digit child IC and from any NRIC. It appears once; the first such token is it. ──
    bc_number = ''
    m = _REG_RE.search(' '.join(r['text'] for r in rows))
    if m:
        bc_number = f'{m.group(1)} {m.group(2)}'

    # Deterministic confidence: a real, complete BC resolves the child + both parents. If we can't
    # (cropped / odd layout), return None so the gated Gemini fallback + genuineness take over —
    # rather than emit a partial that looks authoritative.
    if not child_name or not (father_name and father_nric) or not (mother_name and mother_nric):
        return None

    return {'bc_child_name': child_name, 'bc_child_nric': child_nric,
            'bc_child_dob': child_dob,
            'bc_father_name': father_name, 'bc_father_nric': father_nric,
            'bc_mother_name': mother_name, 'bc_mother_nric': mother_nric,
            'bc_number': bc_number, '_bc_version': version,
            '_bc_reader_version': BC_READER_VERSION}
