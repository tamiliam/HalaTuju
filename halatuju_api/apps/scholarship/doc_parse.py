"""Deterministic label-anchored field capture for standardised-issuer documents.

Malaysian fixed-format documents — MySTR/STR, TNB electricity, KWSP EPF, JPN birth
certificate, government offer letters — print their fields at FIXED LABELS. This module
reads those fields off the OCR text / PDF text-layer DETERMINISTICALLY, returning the SAME
field keys as ``vision._FIELD_SCHEMAS[doc_type]``, OR ``None`` when the text doesn't match
the expected layout — so ``vision.run_field_extraction_for_document`` falls back to Gemini.

Deterministic-first, Gemini-fallback: the auditable + free path for the standardised tail;
Gemini stays the fallback for the unstandardised one (university offers, odd utilities,
mis-slotted uploads). This mirrors the results-slip pattern (``_extract_slip_deterministic``).

Contract for every parser:
  * pure ``(text: str) -> dict | None``; NEVER raises (the dispatcher also guards).
  * be CONSERVATIVE — return ``None`` unless the text clearly IS this document and the key
    fields are present, so an unrecognised layout degrades to exactly today's Gemini read.
  * MUST be validated against REAL documents before its path is trusted in prod, not just
    the synthetic fixtures in tests (lessons.md S15 / L86 — that miss cost 3 deploys once).
"""
from __future__ import annotations

import re
from typing import Callable, Optional

# ── text + label helpers — moved to the leaf `doc_parse_text` (review F3) ───────
from .doc_parse_text import _NRIC_RE, _first_rm_figure, _lines, find_value, first_nric, has
from .doc_parse_tnb import (PDF_BAKI, PDF_CAJ, PHOTO_SWITCH, lane_on, parse_tnb_photo, pdf_address,
                            pdf_bill_date, pdf_skip_figures)
from .name_guard import pick_name
from .str_application_page import is_application_details
from .str_status_read import ambiguous_tidak_lulus, one_line_per_break, status_value


# Tolerate an intervening ``)``/space — Malaysian bills print the amount as a column under
# an ``(RM)`` header (TNB: "Jumlah Bil Anda (RM) 76.65") as well as inline ("RM700").
_RM_RE = re.compile(r'RM\s*\)?\s*([\d,]+(?:\.\d{2})?)', re.IGNORECASE)


def first_amount(text: str) -> str:
    """The first ``RM…`` amount in the text (digits + optional decimals), normalised to
    ``RM<n>``. '' if none."""
    m = _RM_RE.search(text or '')
    return f'RM{m.group(1).replace(",", "")}' if m else ''


# ── registry + dispatcher ─────────────────────────────────────────────────────

_PARSERS: dict = {}


def register(doc_type: str) -> Callable:
    """Register a deterministic parser for ``doc_type``. Parsers are added one per phase
    (STR → TNB elec → KWSP EPF → JPN BC → govt offer → water)."""
    def deco(fn):
        _PARSERS[doc_type] = fn
        return fn
    return deco


def parse_by_labels(doc_type: str, text: str) -> Optional[dict]:
    """Deterministic field capture for ``doc_type`` from ``text``; ``None`` → the caller
    uses Gemini. Never raises — any parser trouble degrades to the Gemini fallback."""
    fn = _PARSERS.get(doc_type)
    if fn is None or not (text or '').strip():
        return None
    try:
        result = fn(text)
    except Exception:
        return None
    # A parser must return the full field dict or None — never a partial/garbage value.
    return result if isinstance(result, dict) and result else None


def rules_parser_version(doc_type: str, text: str) -> str:
    """The ``parser_version`` stamp of a rules read (OCR-first S6): the reader, its LANE, its
    version — e.g. ``'electricity_parse tnb_a_photo 1.1.0'``. '' for a type with no lane stamp."""
    try:
        if doc_type == 'electricity_bill':
            lane = _electricity_with_lane(text)[1]
            return f'electricity_parse {lane} {ELECTRICITY_PARSER_VERSION}' if lane else ''
        if doc_type == 'epf':
            from .doc_parse_epf import EPF_PARSER_VERSION, epf_lane
            return f'epf_parse {epf_lane(text)} {EPF_PARSER_VERSION}'
    except Exception:
        return ''
    return ''


# ── P1: STR / MySTR (Sumbangan Tunai Rahmah) ──────────────────────────────────
# Surfaces (→ source_type), each grounded in REAL uploads (L86):
#   * 'letter'         — KEMENTERIAN KEWANGAN approval letter. Names BOTH STR + SARA;
#                        the "layak STR <year> dengan jumlah RM<x>" entitlement line is
#                        what makes it an STR proof (and gives the STR-specific amount,
#                        distinct from the combined STR+SARA total and the SARA figure).
#   * 'semakan_status' — MySTR portal "Semakan Status" page ("Status Permohonan Semasa",
#                        "Jumlah Bayaran Keseluruhan STR"). Mobile OCR lists labels then
#                        values in separate columns → name/NRIC read layout-independently.
#   * 'dashboard'      — MySTR app dashboard ("Papan Pemuka").
#   * 'unknown'        — recognised but NOT an STR proof: a SARA-only Perdana Menteri
#                        letter ("bantuan SARA", no STR entitlement), a SALINAN application
#                        record, or an application details page (TD-718). This GATES income_engine.
#                        _str_currency to 'unconfirmed' — deterministically retiring the
#                        AI inference that mis-passed app #63's SARA letter.

_STR_MARKERS = (r'sumbangan\s+tunai\s+rahmah', r'\bMySTR\b', r'jumlah bayaran keseluruhan str',
                r'status\s+permohonan', r'layak\s+str', r'\bSTR\b')
_SARA_MARKERS = (r'sumbangan\s+asas\s+rahmah', r'bantuan\s+sara', r'perdana\s+menteri', r'\bSARA\b')
# "Kekal Kelulusan Asal" (#945) approves; "Kelulusan" alone (Menunggu / Dalam Proses) does not. TD-718 R7:
# "Tidak (Di)Lulus(kan)" rejects, on ONE line only = space/TAB/NBSP (repair 3: see str_status_read).
_STR_APPROVED = (r'diluluskan', r'\blulus\b', r'\bberjaya\b', r'\bkekal\s+kelulusan\s+asal\b')
_STR_REJECTED = (r'\bditolak\b', r'tidak\s+layak', r'\bgagal\b', r'tidak[ \t\xa0]+lulus', r'tidak[ \t\xa0]+diluluskan')
# The STR status VALUE is a small closed vocabulary: (a) validates a label-anchored read, (b) scans the body.
_STR_STATUS_RE = re.compile('|'.join(_STR_APPROVED + _STR_REJECTED), re.IGNORECASE)
# TD-718 R2: less a bare "berjaya" ("Permohonan anda telah berjaya dihantar" = sent, not approved).
_STR_DECIDED_RE = re.compile('|'.join(t for t in _STR_APPROVED + _STR_REJECTED if 'berjaya' not in t), re.IGNORECASE)
# TD-718: a not-yet-approved status = the WHOLE label-anchored value (icon "i"/"(i)"/"ⓘ" skipped); a body
# "berjaya" never overrides it. #104 rescue: ONLY a whole line "Permohonan Diterima", no status token, no RM row.
_STR_PENDING_RE = re.compile(r'\s*(permohonan\s+diterima|dalam\s+proses(?:\s+rayuan)?)\s*\.?\s*', re.IGNORECASE)
_STR_RECEIVED_LINE = re.compile(r'^\s*permohonan\s+diterima\s*\.?\s*$', re.IGNORECASE | re.MULTILINE)
_INFO_ICON = r'(?:\(\s*i\s*\)|ⓘ|\bi\b)'
_ICON_LINE = re.compile(r'^[ \t]*' + _INFO_ICON + r'[ \t]*$', re.MULTILINE | re.IGNORECASE)

# A MyKad-style name line: all-caps with a patronymic/parentage connector. Layout-robust —
# survives the mobile "labels column then values column" OCR order that breaks label anchors.
_NAME_LINE = re.compile(r'^[A-Z][A-Z .@/]*\b(?:A\s*/\s*[LP]|BIN|BINTI|S\s*/\s*O|D\s*/\s*O)\b[A-Z .@/]*$')
_YEAR_RE = re.compile(r'\b(20(?:2[3-9]|3\d))\b')          # a plausible STR year (2023–2039)
_LAYAK_STR_RE = re.compile(r'layak\s+str.*?RM\s*([\d,]+(?:\.\d{2})?)', re.IGNORECASE | re.DOTALL)
_ALL_AMOUNTS_RE = re.compile(r'RM\s*\)?\s*([\d,]+(?:\.\d{2})?)', re.IGNORECASE)


def _patronymic_name(text: str) -> str:
    """First all-caps name line carrying a parentage connector (the recipient sits near the
    top, before any spouse/child names in the body). '' when there's no such line."""
    for ln in _lines(text):
        if 6 <= len(ln) <= 60 and _NAME_LINE.match(ln):
            return ln
    return ''


def _largest_amount(text: str) -> str:
    """The largest RM amount in the text → the STR keseluruhan total (≥ the amount paid so
    far) on a semakan-status page, where the label is split across OCR columns. '' if none."""
    vals = []
    for m in _ALL_AMOUNTS_RE.finditer(text or ''):
        try:
            vals.append(float(m.group(1).replace(',', '')))
        except ValueError:
            continue
    if not vals:
        return ''
    top = max(vals)
    return f'RM{int(top)}' if top.is_integer() else f'RM{top:.2f}'


def _str_surface(text: str) -> Optional[str]:
    """The STR surface → source_type; 'unknown' for a non-proof; None if not STR/SARA."""
    has_str = has(text, *_STR_MARKERS)
    if not has_str:
        return 'unknown' if has(text, *_SARA_MARKERS) else None
    if has(text, r'\bsalinan\b') or is_application_details(text):
        return 'unknown'    # a SALINAN copy / TD-718 an application details page — NOT proof of approval
    if has(text, r'kementerian\s+kewangan', r'nama\s+penerima', r'telah\s+diluluskan'):
        return 'letter'
    # DASHBOARD before SEMAKAN: its heading "Status Permohonan STR" (and Papan Pemuka) is not the Semakan's
    # "Status Permohonan SEMASA"; testing 'status permohonan' first would tag every dashboard semakan_status.
    if has(text, r'status\s+permohonan\s+str', r'papan\s+pemuka', r'\bdashboard\b'):
        return 'dashboard'
    if has(text, r'semakan\s+status', r'status\s+permohonan\s+semasa', r'status\s+pedalaman'):
        return 'semakan_status'
    return 'semakan_status'    # STR-marked portal screen we can't sub-classify


@register('str')
def _parse_str(text: str) -> Optional[dict]:
    source_type = _str_surface(text := one_line_per_break(text))   # repair 3 (B1): every break is '\n'
    if source_type is None:
        return None                          # not an STR/SARA doc → Gemini

    name, junk_only = pick_name(_patronymic_name(text), find_value(text, r'nama\s+penerima'), find_value(text, r'\bnama\b'))
    nric = first_nric(text)
    # A genuine STR surface must yield a name or an NRIC, and a name found must BE a name, not ':' or a label (TD-742,
    # owner 25 Nov 2026); else Gemini reads it (SARA-only 'unknown' is exempt: a deliberate "not a proof" verdict).
    if source_type != 'unknown' and (junk_only or not (name or nric)):
        return None

    # Read the status VALUE, not a label: accept the label-anchored read only when it IS one of the closed
    # vocabulary words. A labels-then-values OCR layout (mobile Semakan) makes find_value grab the NEXT
    # LABEL — "Fasa Bayaran" / "Status Pedalaman" — instead of the value (#104), and a dashboard's
    # "Status Permohonan STR" heading leaks "STR" → body scan. Repair 3: B2 status_value, B3 below.
    label = r'status\s+permohonan(?:\s+str|\s+semasa)?(?:\s*' + _INFO_ICON + ')?'
    status = status_value(_ICON_LINE.sub('', text or ''), label)
    if not _STR_STATUS_RE.search(status or ''):
        pending = _STR_PENDING_RE.fullmatch(status or '')
        m = (_STR_DECIDED_RE if pending else _STR_STATUS_RE).search(text or '')   # tokens keep priority
        rescued = not (m or pending or _ALL_AMOUNTS_RE.search(text or '')) and _STR_RECEIVED_LINE.search(text or '')
        status = (m.group(0) if m and not ambiguous_tidak_lulus(m.group(0), text)   # B3: else pending / unread
                  else ' '.join(pending.group(1).split()) if pending else 'Permohonan Diterima' if rescued else '')

    ym = _YEAR_RE.search(text or '')
    year = ym.group(1) if ym else ''

    if source_type == 'letter':
        lm = _LAYAK_STR_RE.search(text or '')
        amount = f'RM{lm.group(1).replace(",", "")}' if lm else ''
    elif source_type == 'semakan_status':
        amount = _largest_amount(text)
    else:
        amount = ''

    return {'recipient_name': name, 'recipient_nric': nric, 'status': status,
            'year': year, 'amount': amount, 'source_type': source_type}


# ── P2: TNB electricity bill ──────────────────────────────────────────────────
# Tenaga Nasional "Bil Elektrik Anda" — one national issuer (West Malaysia; Sabah=SESB /
# Sarawak=SEB differ → None → Gemini). Highly standardised, label then value on the next
# OCR line:
#   ALAMAT POS → <name> then the address block (until TARIKH BIL)
#   TEMPOH BIL → billing period · Caj Semasa (RM) → the month's charge · Baki Terdahulu
#   (RM) → arrears. amount = Caj Semasa (+ arrears = Jumlah Bil Anda) and unpaid_balance =
#   Baki Terdahulu — matches the convention the income_engine utility_check already reads.


@register('electricity_bill')
def _parse_electricity(text: str) -> Optional[dict]:
    return _electricity_with_lane(text)[0]


#: The electricity reader's version, stored as ``parser_version`` beside a rules read (OCR-first S6).
ELECTRICITY_PARSER_VERSION = '1.2.0'


def _electricity_with_lane(text: str) -> tuple:
    """``(fields | None, lane)``: format A (``tnb_a``), B (``tnb_b``), or, when its switch is on,
    the photo layout of the full bill (``tnb_a_photo``, `doc_parse_tnb`)."""
    fields = _parse_electricity_ab(text)
    if fields is not None:
        return fields, ('tnb_a' if _is_format_a(text) else 'tnb_b')
    if lane_on(PHOTO_SWITCH):
        photo = parse_tnb_photo(text)
        if photo is not None:
            return photo, 'tnb_a_photo'
    return None, ''


def _is_format_a(text: str) -> bool:
    return has(text, r'bil\s+elektrik') and has(text, r'tenaga\s+nasional', r'alamat\s+pos', r'no\.?\s*akaun')


def _parse_electricity_ab(text: str) -> Optional[dict]:
    # Format A — the full TNB "Bil Elektrik Anda" bill (name + itemised charges).
    if _is_format_a(text):
        lines = _lines(text)
        name, address_lines = '', []
        # The ALAMAT POS block: first line is the account holder, the rest the address, to TARIKH BIL.
        idx = next((k for k, ln in enumerate(lines) if re.search(r'alamat\s+pos', ln, re.IGNORECASE)), -1)
        if idx >= 0:
            end = next((k for k in range(idx + 1, len(lines))
                        if re.search(r'tarikh\s+bil', lines[k], re.IGNORECASE)), len(lines))
            block = [ln for ln in lines[idx + 1:end] if ln]
            if block:                        # S6 item 1: the address stops at its postcode / state line
                name, address_lines = block[0], pdf_address(block[1:])
        amount = _first_rm_figure(find_value(text, PDF_CAJ))
        if not (name or amount):             # didn't lock onto the bill → Gemini
            return None
        # S6 item 2: a figure two lines below its label, only when the summary reconciles to the sen.
        amount, unpaid = pdf_skip_figures(lines, amount, _first_rm_figure(find_value(text, PDF_BAKI)))
        period = find_value(text, r'tempoh\s+bil')
        return {'name': name, 'address': ', '.join(address_lines), 'amount': amount, 'unpaid_balance': unpaid,
                'billing_period': period, 'bill_date': pdf_bill_date(lines, period)}   # S6 item 3: Tarikh Bil

    # Format B — the myTNB "Express Payment / Verify Your Account" screenshot. Students often
    # submit this instead of the full bill; it has only the account number, address, and a
    # single "MY AMOUNT DUE" (the total owed — NOT itemised, so no holder name / arrears /
    # billing period). Capturing the amount + address deterministically beats Gemini's blank
    # read (which mis-cascaded into "electricity not provided" + a wall of "not found" notes).
    if has(text, r'express\s+payment') and has(text, r'amount\s+due'):
        amount = _first_rm_figure(find_value(text, r'amount\s+due'))
        if not amount:
            return None
        lines = _lines(text)
        acct = next((i for i, l in enumerate(lines) if re.fullmatch(r'\d{10,12}', l)), -1)
        end = next((i for i, l in enumerate(lines) if re.search(r'amount\s+due', l, re.IGNORECASE)), len(lines))
        address = ', '.join(l.rstrip(',') for l in lines[acct + 1:end] if l) if acct >= 0 else ''
        return {'name': '', 'address': address, 'amount': amount,
                'unpaid_balance': '', 'billing_period': ''}
    return None


# ── P3: KWSP EPF statement — moved to `doc_parse_epf` (TD-317) ─────────────────
# Imported here, where the section was: it registers the parser and keeps the old names.
from .doc_parse_epf import (_CARUMAN_RE, _caruman_amounts, _epf_address, _last_caruman,
                            _parse_epf)
register('epf')(_parse_epf)   # registered HERE: doc_parse_epf is a leaf


# ── P4: JPN birth certificate (Sijil Kelahiran) ───────────────────────────────
# JPN forms (LM15 / LM05) — scanned, so the parser reads VISION OCR of a sectioned table.
# The section markers (KANAK-KANAK / BAPA / IBU) land UNRELIABLY in the OCR stream, but two
# anchors hold across forms + states:
#   * the CHILD's IC sits under "No. Daftar" / PKSN — NOT "No. Kad Pengenalan";
#   * the two "No. Kad Pengenalan" NRICs are the FATHER then the MOTHER (reading order),
#     each paired with the nearest preceding name.
# Unlocks the #55 mononym father-link (read father name+IC off the BAPA section). CONSERVATIVE
# — None (→ Gemini, which reads BCs well) unless BOTH parents resolve with an NRIC.

# Tolerant NRIC — JPN OCR spaces the groups ("770909 - 04 - 5229", "820507 02-6239").
_BC_NRIC_RE = re.compile(r'(\d{6})[\s-]{0,3}(\d{2})[\s-]{0,3}(\d{4})')


def _bc_nric(s: str) -> str:
    m = _BC_NRIC_RE.search(s or '')
    return f'{m.group(1)}-{m.group(2)}-{m.group(3)}' if m else ''


def _bc_name(line: str) -> str:
    """A name off a BC line: 'Nama[Penuh] <NAME>' → NAME, or a bare patronymic name line.
    '' for label/section/place lines."""
    m = re.match(r'^nama(?:\s+penuh)?\s+(.+)$', line, re.IGNORECASE)
    cand = (m.group(1) if m else line).strip()
    return cand if _NAME_LINE.match(cand) else ''


# Form labels/sections that an all-caps child-name scan must skip (the English "Name" /
# "Full Name" labels, the section headers, "Maklumat…" placeholders).
_BC_STOP = {'name', 'full name', 'nama', 'nama penuh', 'kanak-kanak', 'bapa', 'ibu',
            'child', 'father', 'mother', 'kanak-kanak / child', 'bapa/father', 'ibu/mother'}
# Institutional / letterhead tokens an all-caps scan must never mistake for a person's
# name — a real Malaysian name contains none of these. Fixes the BC header "KERAJAAN
# MALAYSIA" / "JABATAN PENDAFTARAN NEGARA" leaking in as the child (app #10).
_BC_INSTITUTIONAL = ('KERAJAAN', 'JABATAN', 'PENDAFTARAN', 'NEGARA', 'MALAYSIA',
                     'SIJIL', 'KELAHIRAN', 'REGISTRATION', 'REGISTRAR', 'GOVERNMENT',
                     'BIRTH', 'CERTIFICATE', 'PERAKUAN')


def _is_bc_person(s: str) -> bool:
    """An all-caps personal name (mononym OK), not a form label/section/letterhead."""
    s = (s or '').strip()
    if not (3 <= len(s) <= 50) or any(c.isdigit() for c in s):
        return False
    if s.lower() in _BC_STOP or not re.match(r'^[A-Z][A-Z .@/]*$', s):
        return False
    if any(w in s.upper() for w in _BC_INSTITUTIONAL):
        return False
    return sum(c.isalpha() for c in s) >= 3


def _bc_child(lines: list) -> str:
    """Child name: anchor on the first Nama/Nama Penuh, then the first following all-caps
    person line (skipping the English 'Name'/'Full Name' labels). Accepts a mononym."""
    for i, ln in enumerate(lines):
        if not re.match(r'^nama(\s+penuh)?\b', ln.strip(), re.IGNORECASE):
            continue
        m = re.match(r'^nama(?:\s+penuh)?\s+(.+)$', ln.strip(), re.IGNORECASE)
        if m and _is_bc_person(m.group(1)):
            return m.group(1).strip()
        nxt = next((x.strip() for x in lines[i + 1:i + 5] if _is_bc_person(x)), '')
        if nxt:
            return nxt
    return ''


def _bc_child_dob(lines: list) -> str:
    """The child's date of birth off a 'Tarikh Lahir' / 'Date of Birth' line, as printed."""
    for i, ln in enumerate(lines):
        if not re.search(r'tarikh\s+lahir|date\s+of\s+birth', ln, re.IGNORECASE):
            continue
        for cand in [ln] + [x for x in lines[i + 1:i + 3]]:
            m = re.search(r'(\d{1,2}\s*[/\-. ]\s*[A-Za-z]+\s*[/\-. ]\s*\d{4}'
                          r'|\d{1,2}\s*[/\-.]\s*\d{1,2}\s*[/\-.]\s*\d{4}'
                          r'|\d{4}\s*[/\-.]\s*\d{1,2}\s*[/\-.]\s*\d{1,2})', cand or '')
            if m:
                return m.group(1).strip()
    return ''


def _bc_child_nric(text: str, parent_nrics: set) -> str:
    """The child's 12-digit IC, printed unlabelled beside the barcode on a modern certificate.

    ⚠ Kept ONLY when the certificate's own printed date of birth confirms the leading YYMMDD
    (``vision.nric_dob_agrees``). The register number sits in the same corner and the child
    row is what ties the certificate to THIS student, so a misread would read as a confident
    wrong-person mismatch — strictly worse than the blank this field used to hold.
    """
    from .vision import nric_dob_agrees        # local: vision imports doc_parse lazily
    dob = _bc_child_dob(_lines(text))
    if not dob:
        return ''
    for m in _BC_NRIC_RE.finditer(text or ''):
        cand = f'{m.group(1)}-{m.group(2)}-{m.group(3)}'
        if cand in parent_nrics:
            continue
        if nric_dob_agrees(cand, dob):
            return cand
    return ''


@register('birth_certificate')
def _parse_bc(text: str) -> Optional[dict]:
    if not has(text, r'sijil\s+kelahiran', r'birth\s+certificate'):
        return None                          # not a BC (e.g. a mis-slotted IC) → Gemini
    if not has(text, r'kad\s+pengenalan'):
        return None
    lines = _lines(text)
    child = _bc_child(lines)    # mononym-tolerant, skips the 'Name'/'Full Name' labels + letterhead
    if not child:              # couldn't isolate a real child name → defer to Gemini (don't
        return None            # confidently return a header/blank, the app #10 failure)
    # parents: each "No. Kad Pengenalan" NRIC + the nearest preceding name (≠ child).
    parents = []
    for i, ln in enumerate(lines):
        if not re.search(r'kad\s+pengenalan', ln, re.IGNORECASE):
            continue
        nric = next((_bc_nric(lines[j]) for j in range(i, min(i + 3, len(lines))) if _bc_nric(lines[j])), '')
        if not nric:
            continue
        nm = next((_bc_name(lines[k]) for k in range(i - 1, max(-1, i - 9), -1)
                   if _bc_name(lines[k]) and _bc_name(lines[k]) != child), '')
        parents.append((nm, nric))
    if len(parents) < 2:                     # couldn't isolate both parents → Gemini
        return None
    (fn, fr), (mn, mr) = parents[0], parents[1]
    reg = re.search(r'\b([A-Z]{2}\s?\d{4,6})\b', text or '')   # JPN register no (CA17451, BV 46144)
    return {'bc_child_name': child or '', 'bc_child_nric': _bc_child_nric(text, {fr, mr}),
            'bc_child_dob': _bc_child_dob(lines),
            'bc_father_name': fn, 'bc_father_nric': fr,
            'bc_mother_name': mn, 'bc_mother_nric': mr,
            'bc_number': reg.group(1) if reg else ''}


# ── P5: offer letter ── retired 2026-06-18. The offer's 2-D label/value layout doesn't
# survive flattened OCR (labels and values land in separate blocks), so offer letters are
# read by image-Gemini in vision.run_field_extraction_for_document, not a label parser.


# ── P6: water bill (SOFT signal, per-company) ─────────────────────────────────
# Malaysian water bills (Air Selangor, SAMB, SAJ, PBAPP, …) differ by company but share the
# regulated Malay labels: "Bil Semasa" (the month's charge), "Baki Terdahulu" / "Tunggakan"
# (arrears), "No. Akaun", under a "BIL AIR" header. Conservative — None → Gemini for an
# unrecognised layout. A SOFT signal (never gates), so name is best-effort (some companies
# mask it, e.g. Air Selangor "L*****G"). amount=Bil Semasa, unpaid=arrears — matches the
# convention income_engine.utility_check reads.


def _labelled_rm(text: str, label: str) -> str:
    """The first ``RM <amount>`` on the same line as ``label`` (the value may sit after an
    inline "(Bayar Sebelum dd/mm/yyyy)" clause). '' if not found."""
    m = re.search(label + r'.*?RM\s*([\d,]+(?:\.\d{2})?)', text or '', re.IGNORECASE)
    return f'RM{m.group(1).replace(",", "")}' if m else ''


def _water_bill_date(text: str) -> str:
    """The bill's ISSUE date (dd/mm/yyyy) from the "Tarikh" header — used to date the bill so the
    officer's recency chip works. Deliberately NOT the DUE date ("Bayar Sebelum" / a "Tarikh Akhir"
    label) nor the last payment ("Bayaran Terakhir"). Air Selangor's info box flattens in OCR to
    "Tarikh" then, a line or two below, the date (the label/value pairs interleave), so we take the
    first date within a short window after "Tarikh". '' when not cleanly present → the bill stays
    dateless (recency 'unknown'), same as before, never a WRONG month. Calibrated on the real Air
    Selangor OCR corpus (5/6 dated, 0 confused with the ~1-month-later due date)."""
    m = re.search(r'tarikh(?!\s+akhir)[^0-9]{0,40}(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4})',
                  text or '', re.IGNORECASE | re.DOTALL)
    return m.group(1) if m else ''


def _water_address(text: str) -> str:
    """Best-effort supply/correspondence address: the line carrying a 5-digit postcode + the line
    above it (the water bill prints the holder's address as a short block near the account number).
    Postcode-anchored rather than label-anchored (the electricity parser's ``ALAMAT POS`` label is
    NOT printed the same way across the ~13 water companies), so it is OCR-shape-agnostic. '' if
    none. Soft — the address matcher + officer eyeball decide; never a gate.
    NOTE (2026-07-14): calibrate the exact block on the real Air Selangor OCR corpus via
    ``eval/capture_ocr.py`` (ids 1248/928/938/850/1469/1007 + #117's 2035/2039/2042) before trusting
    the fast path widely — see docs/plans/2026-07-14-check2-117-gaps.md, Fix 1."""
    lines = [ln for ln in _lines(text) if ln]
    for i, ln in enumerate(lines):
        if re.search(r'\b\d{5}\b', ln):
            prev = lines[i - 1] if i > 0 else ''
            return ' '.join(p for p in (prev, ln) if p).strip()
    return ''


@register('water_bill')
def _parse_water(text: str) -> Optional[dict]:
    if not has(text, r'bil\s+air') or not has(
            text, r'baki\s+terdahulu', r'bil\s+semasa', r'jumlah\s+perlu\s+dibayar', r'tunggakan'):
        return None                          # not a recognised Malaysian water bill → Gemini
    amount = _labelled_rm(text, r'bil\s+semasa')
    unpaid = _labelled_rm(text, r'baki\s+terdahulu') or _labelled_rm(text, r'tunggakan')
    if not amount:                           # the soft signal's point — bail to Gemini if unsure
        return None
    # THE load-bearing #117 fix: never return a dict with a blank address. A hardcoded blank made
    # income_engine._bill_needs_upload re-ask forever (a clean Air Selangor PDF that locks onto this
    # deterministic parser could never satisfy the "address readable" check → the #36/#66 loop, and
    # #117 only escaped by PHOTOGRAPHING the PDF so it routed to Gemini). If the address can't be
    # read here, bail to Gemini (the module's None → Gemini convention) — Gemini reads these fine.
    address = _water_address(text)
    if not address:
        return None
    return {'name': _patronymic_name(text), 'address': address, 'amount': amount,
            'unpaid_balance': unpaid, 'billing_period': '',
            'bill_date': _water_bill_date(text)}


# ── P7: School-leaving certificate (Sijil Berhenti Sekolah) ───────────────────
# A school-issued numbered leaver form with FIXED field labels (Nama Murid / No. Kad Pengenalan /
# Kelakuan / Tarikh Berhenti / Sebab Berhenti) + a Kurikulum/Sukan/Badan Khas section (co-curricular
# 'Jawatan' roles) + Catatan (remarks). Deterministic when the STANDARD numbered form is recognised
# ('Exact'); a free-form testimonial letter (no numbered grammar) → None → Gemini ('AI'). The
# genuineness scorer (genuineness/school_leaving_doc.py) is a SEPARATE text read — this only extracts
# the fields. Owner 2026-07-15.
_SCHOOL_HEADER_RE = re.compile(
    r'\b(SEKOLAH\s+MENENGAH|SEKOLAH\s+KEBANGSAAN|SMK|MAKTAB|KOLEJ\s+TINGKATAN|SEKOLAH\s+SERI)\b',
    re.IGNORECASE)


def _leaver_school(text: str) -> str:
    """The ISSUING school (the letterhead near the top) — NOT the 'sekolah terdahulu' (previous
    school) line further down. '' if not found in the header band → the parser bails to Gemini."""
    for ln in _lines(text)[:8]:
        if _SCHOOL_HEADER_RE.search(ln) and not has(ln, r'terdahulu', r'alamat'):
            return ln.strip()
    return find_value(text, r'nama\s+sekolah')


# Conduct ratings printed on a Sijil Berhenti Sekolah (the closed vocabulary). Validating the
# kelakuan read against this set is the parser's confidence gate: real forms vary enough (multi-column
# OCR, labels on their own line) that a naive label read often grabs the NEXT field — so a value that
# isn't a conduct word means the deterministic read is unreliable → bail to Gemini (which reads these
# cleanly). Calibrated on 18 live certs (2026-07-15).
_KELAKUAN_WORDS = ('TERPUJI', 'BAIK', 'CEMERLANG', 'SEDERHANA', 'MEMUASKAN', 'KURANG MEMUASKAN')
# Section-header / boilerplate tokens that the 'Jawatan' anchor picks up on a real form ("Jawatan
# Khas", "jika ada", "Tambahan", "Kurikulum") — dropped from the leadership notes.
_ACT_JUNK = re.compile(
    r'^(khas|tambahan|tahun|kurikulum|sukan|badan|uniform|disandang|kepimpinan|jawatan|jika\s+ada)\b',
    re.IGNORECASE)


def _clean_kelakuan(raw: str) -> str:
    """A conduct value validated against the closed vocabulary → the cleaned value (original casing,
    keeping a '(EMAS)'-style suffix), or '' when the read isn't a recognised conduct word (the
    parser's confidence gate). Strips a stray leading ':' / digits a next-line OCR read leaves on."""
    s = re.sub(r'^[^A-Za-z]+', '', (raw or '').strip())
    up = s.upper()
    return s[:40].strip() if any(up.startswith(w) for w in _KELAKUAN_WORDS) else ''


def _clean_activities(raw: str) -> str:
    """Filter the raw 'Jawatan' capture to real leadership roles: drop a leading section sub-label
    (Kepimpinan / Jawatan / Khas …), boilerplate tokens, and anything too short to be a role."""
    out: list = []
    for part in (raw or '').split(';'):
        p = re.sub(r'^\s*(kepimpinan|jawatan|khas|tambahan)\b\s*[:.\-]?\s*', '', part.strip(),
                   flags=re.IGNORECASE).strip(' :.-')
        if len(p) < 6 or _ACT_JUNK.match(p):
            continue
        if p.lower() not in (r.lower() for r in out):
            out.append(p)
    return '; '.join(out)[:500]


def _leaver_activities(text: str) -> str:
    """Co-curricular / leadership roles (the Kurikulum/Sukan/Badan Khas 'Jawatan' lines) + the
    Catatan remark, filtered + joined with '; '. '' if none. Free-text — the leadership note the
    officer reads; captured deterministically so it shows on the Exact path too (owner 2026-07-15)."""
    roles: list = []
    lines = _lines(text)
    for i, ln in enumerate(lines):
        m = re.search(r'jawatan', ln, re.IGNORECASE)
        if not m:
            continue
        v = ln[m.end():].lstrip(' \t:=-.').strip()
        if not v:
            v = next((nxt for nxt in lines[i + 1:] if nxt), '')
        if v:
            roles.append(v)
    catatan = find_value(text, r'\bcatatan\b')
    if catatan:
        roles.append(catatan)
    return _clean_activities('; '.join(roles))


@register('school_leaving_cert')
def _parse_school_leaving(text: str) -> Optional[dict]:
    # STRICT deterministic read — fire ('Exact') ONLY on a clean, validated standard form; defer
    # everything else to Gemini (which reads the varied real layouts cleanly). Validated on 18 live
    # certs (2026-07-15): a naive read grabbed the wrong kelakuan / a truncated school on ~1/3, so the
    # gates below (a recognised conduct word + a full ≥3-word school name) keep the Exact path clean.
    # After hardening + re-extraction: 2 read Exact (both clean), 16 defer to Gemini (all clean) — 0
    # dirty reads. The Exact path is rare-but-trustworthy; Gemini carries the varied tail.
    if not has(text, r'berhenti\s+sekolah', r'tarikh\s+berhenti', r'sebab\s+berhenti', r'sijil\s+berhenti'):
        return None
    name = find_value(text, r'nama\s+murid') or find_value(text, r'nama\s+pelajar')
    name = re.sub(r'^[^A-Za-z]+', '', name or '').strip()   # strip a stray leading ':' / index (#66)
    school = _leaver_school(text)
    kelakuan = _clean_kelakuan(find_value(text, r'\bkelakuan\b'))
    # The name must read as a real name (≥4 letters) — a multi-column layout can hand the label read a
    # bare ':' (the #66 misread, which then reads as a Name mismatch against the student). A full
    # school name is ≥3 words (a 1-2-word fragment "SMK Bukit" is a truncated read); kelakuan must be a
    # recognised conduct word. ANY gate miss → defer to Gemini (which reads the varied layouts cleanly).
    if len(re.sub(r'[^A-Za-z]', '', name)) < 4 or len(school.split()) < 3 or not kelakuan:
        return None
    nric = first_nric(find_value(text, r'kad\s+pengenalan')) or first_nric(text)
    return {'name': name, 'nric': nric, 'school': school,
            'kelakuan': kelakuan, 'activities': _leaver_activities(text)}
