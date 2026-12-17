"""TNB full bill, PHOTO layout (OCR-first S6, 2026-11-19): rules first, AI fallback.

The full TNB bill ("Bil Elektrik Anda") read from a PHOTO comes out of OCR column by column: the
labels "Tunggakan", "Caj Semasa", "Penggenapan", "Jumlah Bil" each on their own line, with "RM"
and the figure on the following lines, and no "ALAMAT POS" label. `doc_parse._parse_electricity`
format A reads only the PDF text layer (ALAMAT POS + "Caj Semasa (RM) <figure>"), so every photo
went to Gemini. This reader takes the photo layout, but ONLY when the page proves itself:

  * a TNB bill (TNB marker, the full-bill labels) and never Sabah / Sarawak (SESB / SEB stay AI);
  * the summary box reconciles TO THE SEN: Tunggakan + Caj Semasa + Penggenapan = Jumlah Bil,
    each figure inside its OWN label's zone (exactly one figure per zone);
  * the itemised "Caj Semasa" further down prints the SAME figure (so a swapped arrears / charge
    pair cannot pass);
  * the holder is a parentage-connector name line right after the invoice number, the address
    block below it ends on its postcode line or a peninsular state, with no stray number in it;
  * the Tarikh Bil is a clean "dd <month> 20yy" date that falls 0-31 days after the Tempoh Bil
    ends (review round 1: no period, no lock — `income_engine.utilities` dates a bill by it), and
    the Tempoh Bil itself starts before it ends and spans 20-62 days (review round 2);
  * the current charge is not negative, and no bill label sits inside the address block.
Anything else → None, and the bill goes to Gemini exactly as before.

A LANE SWITCH (``OCR_FIRST_TNB_PHOTO_ENABLED``, off by default): Gate 1 of the OCR-first roadmap
needs 20 held-out bills locked with zero wrong fields against a hand-checked truth set, and the
cached corpus has no truth set for bills. Until the owner turns it on, `doc_parse` never calls
this reader. A leaf: it imports only `doc_parse_text` at module level.

TD-1425 (batch 75) adds `check_ai_bill_sums`, the money check on an AI read of a TNB bill, with its
OWN switch (``BILL_SUM_CHECK_ENABLED``, read like the lane switch but ON by default: only a real
``False`` or the text '0' / 'false' / 'no' / 'off' turns it off, so a bad overwrite can be stopped
by a setting without a code change). The photo reader itself does not read that switch.
"""
from __future__ import annotations

import datetime
import logging
import numbers
import os
import re
from typing import Optional

from .doc_parse_text import _lines, has

#: The settings switch for this lane (env ``OCR_FIRST_TNB_PHOTO_ENABLED=1``).
PHOTO_SWITCH = 'OCR_FIRST_TNB_PHOTO_ENABLED'

_TNB_RE = (r'tenaga\s*nasional', r'\bTNB\b', r'careline', r'my\s*tnb', r'bil\s+elektrik')
_NOT_TNB_RE = (r'\bsabah\b', r'\bsarawak\b', r'\bSESB\b', r'\bSESCO\b', r'\bSEB\b')
_GRAMMAR = (r'tarikh\s+bil', r'tunggakan', r'caj\s+semasa', r'penggenapan', r'jumlah\s+bil')
_MONEY_RE = re.compile(r'^(?:RM\s*)?(-?[\d,]*\d\.\d{2})$', re.IGNORECASE)
_NAME_BEFORE_RE = re.compile(r'^(?::\s*)?(?:\d{9,}|RM\s*[\d,]+\.\d{2}|:)$', re.IGNORECASE)
_POSTCODE_RE = re.compile(r'^\d{5}\s+[A-Z]')
_STATES = ('JOHOR', 'KEDAH', 'KELANTAN', 'MELAKA', 'MALACCA', 'NEGERI SEMBILAN', 'N. SEMBILAN',
           'N.SEMBILAN', 'PAHANG', 'PERAK', 'PERLIS', 'PULAU PINANG', 'PENANG', 'SELANGOR', 'TERENGGANU',
           'WP KUALA LUMPUR', 'W.P. KUALA LUMPUR', 'KUALA LUMPUR', 'WILAYAH PERSEKUTUAN', 'PUTRAJAYA',
           'WP PUTRAJAYA', 'LABUAN')
_MONTHS = (r'jan(?:uari)?|feb(?:ruari)?|mac|apr(?:il)?|mei|jun|jul(?:ai)?|ogos|sep(?:tember)?'
           r'|okt(?:ober)?|nov(?:ember)?|dis(?:ember)?')
_BILL_DATE_RE = re.compile(r'^(0?[1-9]|[12]\d|3[01])\s+(' + _MONTHS + r')\s+(20[2-3]\d)$', re.IGNORECASE)
_PERIOD_RE = re.compile(r'(\d{2}\.\d{2}\.20\d{2})\s*-?\s*(\d{2}\.\d{2}\.20\d{2})')
#: Month number by the first three letters of the Malay name (``_MONTHS``).
_MONTH_NO = {m: k for k, m in enumerate(('jan', 'feb', 'mac', 'apr', 'mei', 'jun', 'jul', 'ogo',
                                          'sep', 'okt', 'nov', 'dis'), start=1)}
#: A bill label printed on its own line (review round 1): never part of an address.
_LABEL_LINE_RE = re.compile(r'^(?:no\.?\s*(?:akaun|invois|kontrak)|tarikh\b|tempoh\b|jumlah\b|tunggakan'
                            r'|caj\b|penggenapan|bil\s+elektrik|sila\b|tarif\b|amaun\b)', re.IGNORECASE)
#: Bill words that never sit in an address, ANYWHERE on the line (review round 2, L1: "Jenis
#: Premis Kediaman", "Kod Tarif A" were taken as address lines).
_LABEL_WORD_RE = re.compile(r'\b(?:premis|tarif|meter|kod|jenis|kediaman|akaun|invois)\b', re.IGNORECASE)


#: The lane stamped on the "not the full bill" read of a myTNB Express Payment screen (S6 item 5).
EXPRESS_LANE = 'tnb_express'
_FULL_BILL_RE = (r'bil\s+elektrik', r'caj\s+semasa', r'tunggakan', r'tempoh\s+bil', r'penggenapan')


def is_express_payment(text: str) -> bool:
    """S6 item 5 (owner 2026-12-02, decision A): the myTNB "Express Payment / Verify Your Account"
    screen, which is NOT a bill (one "Amount Due", no holder, arrears or period). True only with
    "Amount Due", an Express Payment or Verify Your Account heading, and no full-bill label."""
    t = text or ''
    return (has(t, r'amount\s+due') and has(t, r'express\s+payment', r'verify\s+your\s+account')
            and not has(t, *_FULL_BILL_RE))


def _switch_text_on(value) -> bool:
    return isinstance(value, str) and value.strip().lower() in ('1', 'true', 'yes')


def lane_on(name: str = PHOTO_SWITCH) -> bool:
    """Is the OCR-first lane ``name`` switched on? A Django setting of that name when one exists
    (tests override it), else the env var of that name. ON only for a real ``True`` or the text
    '1' / 'true' / 'yes' (review round 1: the text '0' / 'False' is OFF). Not added to
    settings/base.py: that file sits at its code-standards size ceiling. Review round 2 (L4): when
    Django settings are not configured (a hand-run script), the env var still decides."""
    value = _switch_value(name)
    return value is True or _switch_text_on('' if value is None else value)


def _switch_value(name: str):
    """The raw value of switch ``name``: the Django setting when one exists, else the env var, else None."""
    value = None
    try:
        from django.conf import settings
        if settings.configured:
            value = getattr(settings, name, None)
    except Exception:
        value = None
    return os.environ.get(name) if value is None else value


def _label_at(lines: list, pattern: str, start: int = 0) -> int:
    """Index of the first line at/after ``start`` that IS the label (the whole line), else -1."""
    rx = re.compile(r'^' + pattern + r'\.?$', re.IGNORECASE)
    return next((k for k in range(start, len(lines)) if rx.match(lines[k])), -1)


def _zone_figures(lines: list, lo: int, hi: int) -> list:
    """Every money figure in ``lines[lo:hi]`` (commas stripped), in order."""
    return [m.group(1).replace(',', '') for m in (_MONEY_RE.match(ln) for ln in lines[lo:hi]) if m]


def _zone_figure(lines: list, lo: int, hi: int) -> Optional[str]:
    """The ONE money figure in ``lines[lo:hi]``, or None for zero or several."""
    figs = _zone_figures(lines, lo, hi)
    return figs[0] if len(figs) == 1 else None


def _summary(lines: list) -> Optional[tuple]:
    """``(arrears, charge, end_index)`` from the summary box when it reconciles, else None."""
    t = _label_at(lines, r'tunggakan')
    c = _label_at(lines, r'caj\s+semasa', t + 1) if t >= 0 else -1
    p = _label_at(lines, r'penggenapan', c + 1) if c >= 0 else -1
    j = _label_at(lines, r'jumlah\s+bil', p + 1) if p >= 0 else -1
    if j < 0:
        return None
    nxt = next((k for k in range(j + 1, min(j + 5, len(lines))) if not _MONEY_RE.match(lines[k])
                and lines[k].upper() != 'RM'), min(j + 5, len(lines)))
    parts = [_zone_figure(lines, t + 1, c), _zone_figure(lines, c + 1, p),
             _zone_figure(lines, p + 1, j), _zone_figure(lines, j + 1, nxt)]
    if parts[3] is None and not _zone_figures(lines, j + 1, nxt):
        # S6 item 4 rule (b): the OCR put the total BEFORE its label, so the Penggenapan zone holds
        # exactly two figures (rounding, then total) and the Jumlah Bil zone holds none. The first
        # must be rounding-sized; the reconcile and the itemised check below still decide.
        pz = _zone_figures(lines, p + 1, j)
        if len(pz) == 2 and abs(float(pz[0])) <= 0.05:
            parts[2], parts[3] = pz
    if None in parts:
        return None
    arrears, charge, rounding, total = (float(x) for x in parts)
    if abs(rounding) > 0.05 or abs(arrears + charge + rounding - total) > 0.005:
        return None
    return parts[0], parts[1], nxt


def _itemised_charge_agrees(lines: list, start: int, charge: str) -> bool:
    """The itemised "Caj Semasa" below the summary prints the same figure."""
    k = _label_at(lines, r'caj\s+semasa', start)
    return k >= 0 and _zone_figure(lines, k + 1, min(k + 3, len(lines))) == charge


def _holder(lines: list) -> Optional[tuple]:
    """``(name, address)`` from the block between the invoice number and Jumlah Perlu Dibayar."""
    from .doc_parse import _NAME_LINE           # lazy: doc_parse imports this module
    inv = next((k for k, ln in enumerate(lines) if re.match(r'^no\.?\s*invois\b', ln, re.I)), -1)
    end = next((k for k, ln in enumerate(lines) if re.match(r'^jumlah\s+perlu\s+dibayar', ln, re.I)), -1)
    if inv < 0 or end <= inv:
        return None
    block = [ln for ln in lines[inv + 1:end] if ln]
    names = [k for k, ln in enumerate(block) if 6 <= len(ln) <= 60 and _NAME_LINE.match(ln)]
    if len(names) != 1 or names[0] == 0 or not _NAME_BEFORE_RE.match(block[names[0] - 1]):
        return None
    address = block[names[0] + 1:]
    if not 2 <= len(address) <= 6 or any(re.search(r'\d{8,}|^:', ln) or _LABEL_LINE_RE.match(ln)
                                         or _LABEL_WORD_RE.search(ln) for ln in address):
        return None
    post = [k for k, ln in enumerate(address) if _POSTCODE_RE.match(ln)]
    if len(post) != 1 or post[0] < len(address) - 2:
        return None
    if post[0] == len(address) - 2 and not address[-1].upper().startswith(_STATES):
        return None
    return block[names[0]], ', '.join(ln.rstrip(',') for ln in address)


def _bill_date(lines: list, period: str) -> str:
    """The Tarikh Bil, only when it is a real date 0-31 days after the billing period ENDS
    (review round 1: a misread year or month would flip a bill current / stale). '' otherwise,
    and '' when there is no period to check it against."""
    k = _label_at(lines, r'tarikh\s+bil')
    nxt = next((ln for ln in lines[k + 1:k + 3] if ln), '') if k >= 0 else ''
    m = _BILL_DATE_RE.match(nxt)
    if not m or not period:
        return ''
    try:
        issued = datetime.date(int(m.group(3)), _MONTH_NO[m.group(2)[:3].lower()], int(m.group(1)))
        ends = datetime.datetime.strptime(period.split()[1], '%d.%m.%Y').date()
    except (ValueError, KeyError, IndexError):
        return ''
    return nxt if 0 <= (issued - ends).days <= 31 else ''


#: A TNB billing period runs about a month (review round 2: 20-62 days, start before end).
_PERIOD_DAYS = (20, 62)


def _billing_period(lines: list) -> str:
    """The Tempoh Bil as ``'<start> <end>'``, only when both are real dates, the start comes first
    and the span is `_PERIOD_DAYS` (review round 2, M3: `freshness._income_doc_recency` picks among
    duplicate bills by the START month, so a misread start must not lock). '' otherwise."""
    k = next((i for i, ln in enumerate(lines) if re.search(r'tempoh\s+bil', ln, re.I)), -1)
    for ln in lines[k:k + 5] if k >= 0 else []:
        m = _PERIOD_RE.search(ln)
        if m:
            try:
                start, end = (datetime.datetime.strptime(g, '%d.%m.%Y').date() for g in m.groups())
            except ValueError:
                return ''
            span = (end - start).days
            return f'{m.group(1)} {m.group(2)}' if _PERIOD_DAYS[0] <= span <= _PERIOD_DAYS[1] else ''
    return ''


# ── Format A (the PDF text layer) helpers, OCR roadmap S6 (OCR-18, 2026-12-02) ──────────────────
# `doc_parse._parse_electricity_ab` calls these; they live here because doc_parse.py is on the
# code-standards oversize list.

#: The format A money labels (the same patterns `doc_parse` passes to `find_value`).
PDF_CAJ = r'caj\s+semasa\s*\(?\s*rm\s*\)?'
PDF_BAKI = r'baki\s+terdahulu\s*\(?\s*rm\s*\)?'
#: A money label that may sit between a label and its figure (the skip-read below).
_PDF_ROUNDING = r'(?:pelarasan\s+)?penggenapan'
_PDF_MONEY_LABEL_RE = re.compile(r'^(?:caj\s+semasa|baki\s+terdahulu|' + _PDF_ROUNDING + r')\b[^\d]*$', re.IGNORECASE)
_PDF_JUMLAH_RE = re.compile(r'^jumlah\s+bil(?:\s+anda)?\s*\(?\s*rm\s*\)?$', re.IGNORECASE)
_DMY_RE = re.compile(r'^(\d{2})\.(\d{2})\.(20\d{2})$')


def _states_after_postcode(lines: list, k: int) -> bool:
    """The postcode line ``k`` names a state after its five digits, or the next line is a state."""
    nxt = lines[k + 1].upper() if k + 1 < len(lines) else ''
    return lines[k][5:].strip().upper().startswith(_STATES) or nxt.startswith(_STATES)


def pdf_address(lines: list) -> list:
    """Item 1: the address lines up to and including the postcode line, plus the next line only
    when it is a state. The PDF text layer runs the "Sila ... Tenaga" notice, a digits line and
    the "Jumlah Bil (RM)" label and figure on after the state line, before TARIKH BIL. The
    postcode line is the first one that carries a state (on it or on the next line), else the
    LAST one (review L1: a five-digit house number "12345 JALAN ..." is not the postcode). No
    postcode line → the lines as given (the old read)."""
    posts = [k for k, ln in enumerate(lines) if _POSTCODE_RE.match(ln)]
    if not posts:
        return lines
    post = next((k for k in posts if _states_after_postcode(lines, k)), posts[-1])
    end = post + 1
    if end < len(lines) and lines[end].upper().startswith(_STATES):
        end += 1
    return lines[:end]


def _pdf_read(lines: list, label: str) -> tuple:
    """``(kind, label_index, figure_index)`` for the FIRST line carrying ``label`` (as `find_value`
    finds it, ``lines`` without blanks): 'plain' (the value sits on the label line or the next
    line holds digits: `find_value`'s read), 'skip' (the next line is another money label with no
    digits and the line after it is a whole money figure), or '' (no label, or neither shape)."""
    rx = re.compile(label, re.IGNORECASE)
    for k, ln in enumerate(lines):
        m = rx.search(ln)
        if not m:
            continue
        if ln[m.end():].lstrip(' \t:=-').strip():
            return 'plain', k, k
        if k + 1 < len(lines) and re.search(r'\d', lines[k + 1]):
            return 'plain', k, k + 1
        if k + 2 < len(lines) and _PDF_MONEY_LABEL_RE.match(lines[k + 1]) and _MONEY_RE.match(lines[k + 2]):
            return 'skip', k, k + 2
        return '', k, -1
    return '', -1, -1


def _cents(value: str) -> Optional[int]:
    """'RM-12.34' / '1,234.5' → cents, or None."""
    m = re.fullmatch(r'(?:RM)?(-?)(\d+)(?:\.(\d{1,2}))?', (value or '').replace(',', '').strip(), re.IGNORECASE)
    if not m:
        return None
    cents = int(m.group(2)) * 100 + int((m.group(3) or '0').ljust(2, '0'))
    return -cents if m.group(1) else cents


def _pdf_total(lines: list) -> Optional[int]:
    """The "Jumlah Bil Anda (RM)" figure in cents: exactly one whole-line label, a whole money
    figure on the next line. None otherwise."""
    at = [k for k, ln in enumerate(lines) if _PDF_JUMLAH_RE.match(ln)]
    if len(at) != 1 or at[0] + 1 >= len(lines):
        return None
    m = _MONEY_RE.match(lines[at[0] + 1])
    return _cents(m.group(1)) if m else None


def pdf_skip_figures(lines: list, amount: str, unpaid: str) -> tuple:
    """Item 2: ``(amount, unpaid)`` with a BLANK one filled from a figure printed two lines below
    its label ("Caj Semasa (RM)", "Penggenapan Sen", <caj>, <rounding>), but ONLY when the read
    proves itself: the Caj and Baki reads use different lines, the skip-read figure is not itself
    rounding-sized, exactly one other figure (the rounding, |r| <= 0.05) sits in the same block
    beside a Penggenapan label, and Baki + Caj + rounding = the Jumlah Bil figure TO THE SEN.
    Anything else → the plain reads unchanged (a blank, never a wrong figure). The sum cannot tell
    a swapped pair apart, so a plain read is never replaced, a label whose own next line holds a
    figure is never skip-read, and EXACTLY ONE figure may come from the skip shape: the other must
    be a plain read with a value (review M1: two skip reads could be a swapped pair). A skip-read
    Caj must be a positive charge (review L3). ``lines`` may hold blanks."""
    nz = [ln for ln in lines if ln]
    reads = {'amount': (_pdf_read(nz, PDF_CAJ), amount), 'unpaid': (_pdf_read(nz, PDF_BAKI), unpaid)}
    figs = [r[2] for r, _ in reads.values()]
    if sorted(r[0] for r, _ in reads.values()) != ['plain', 'skip'] or min(figs) < 0 or figs[0] == figs[1]:
        return amount, unpaid
    got, cents = {}, {}
    for field, ((kind, _, at), plain) in reads.items():
        if kind == 'skip' and plain or kind == 'plain' and not plain:
            return amount, unpaid                       # never replace a plain read; never two blanks
        got[field] = 'RM' + _MONEY_RE.match(nz[at]).group(1).replace(',', '') if kind == 'skip' else plain
        cents[field] = _cents(got[field])
        if cents[field] is None or (kind == 'skip' and abs(cents[field]) <= 5):
            return amount, unpaid                       # unread, or a rounding-sized skip figure
        if kind == 'skip' and field == 'amount' and cents[field] <= 0:
            return amount, unpaid                       # a current charge is never negative
    lo, hi = min(r[1] for r, _ in reads.values()), min(max(figs) + 2, len(nz))
    others = [k for k in range(lo, hi) if k not in figs and _MONEY_RE.match(nz[k])]
    if len(others) != 1 or not any(re.match(r'^' + _PDF_ROUNDING + r'\b', nz[k], re.IGNORECASE) for k in range(lo, hi)):
        return amount, unpaid
    rounding, total = _cents(_MONEY_RE.match(nz[others[0]]).group(1)), _pdf_total(nz)
    if rounding is None or total is None or abs(rounding) > 5:
        return amount, unpaid
    if cents['amount'] + cents['unpaid'] + rounding != total:
        return amount, unpaid
    return got['amount'], got['unpaid']


def pdf_bill_date(lines: list, period: str) -> str:
    """Item 3: the format A Tarikh Bil. The line after a whole-line "TARIKH BIL" must be exactly
    ``dd.mm.20yy``, a real date, 0-31 days after the Tempoh Bil END (the photo lane's `_bill_date`
    rule). '' otherwise, and '' with no readable period, or a period that does not run forward
    `_PERIOD_DAYS` (review M2: the photo lane's `_billing_period` rule; a backwards or multi-year
    period proves nothing). `income_engine.utilities._bill_as_of` dates a bill by this FIRST, so
    a misread must stay blank. ``lines`` may hold blanks."""
    nz = [ln for ln in lines if ln]
    k = _label_at(nz, r'tarikh\s+bil\s*:?')
    nxt = nz[k + 1] if 0 <= k < len(nz) - 1 else ''
    m, p = _DMY_RE.match(nxt), _PERIOD_RE.search(period or '')
    if not m or not p:
        return ''
    try:
        issued = datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        starts, ends = (datetime.datetime.strptime(g, '%d.%m.%Y').date() for g in p.groups())
    except ValueError:
        return ''
    if not _PERIOD_DAYS[0] <= (ends - starts).days <= _PERIOD_DAYS[1]:
        return ''
    return nxt if 0 <= (issued - ends).days <= 31 else ''


def _proven_money(text: str) -> Optional[tuple]:
    """``(lines, summary)`` when the bill passes the photo reader's MONEY proof (the TNB gate, a
    summary box that reconciles to the sen, a charge that is not negative, the itemised Caj Semasa
    agreeing), else None. Shared by `parse_tnb_photo` and the AI-read check `check_ai_bill_sums`."""
    if not has(text, *_TNB_RE) or has(text, *_NOT_TNB_RE) or not all(has(text, p) for p in _GRAMMAR):
        return None
    lines = [ln for ln in _lines(text) if ln]
    summary = _summary(lines)
    if summary is None or summary[1].startswith('-'):    # review round 1: never a negative charge
        return None
    if not _itemised_charge_agrees(lines, summary[2], summary[1]):
        return None
    return lines, summary


def parse_tnb_photo(text: str) -> Optional[dict]:
    """The photo-layout TNB full bill (the module docstring's rules), or None → Gemini."""
    proven = _proven_money(text)
    if proven is None:
        return None
    lines, summary = proven
    period = _billing_period(lines)
    holder, bill_date = _holder(lines), _bill_date(lines, period)
    if holder is None or not bill_date:
        return None
    return {'name': holder[0], 'address': holder[1], 'amount': f'RM{summary[1]}',
            'unpaid_balance': f'RM{summary[0]}', 'billing_period': period, 'bill_date': bill_date}


# ── TD-1425 (batch 75): the money check on an AI read of a TNB bill ───────────────────────────────
# A photo bill the reader above hands on (a holder, period or date it cannot prove, or its switch
# off) goes to the AI, which once stored the ARREARS (Tunggakan) as the current charge. When the
# bill text passes the reader's own MONEY proof, the AI's two money figures must agree with it.

#: The version of the check, stamped (``BILL_SUM_CHECK_KEY``) on an AI read it corrects.
BILL_SUM_CHECK_VERSION = '1.0.0'
BILL_SUM_CHECK_KEY = 'bill_sum_check'
#: The check's off switch (review L2): ON unless set to a real False, the number 0, or '0' / 'false'
#: / 'no' / 'off'.
BILL_SUM_SWITCH = 'BILL_SUM_CHECK_ENABLED'
_AI_MONEY_RE = re.compile(r'(-)?\s*(?:RM)?\s*(-)?\s*(\d[\d,]*)(?:\.(\d{1,2}))?', re.IGNORECASE)


def ai_money_cents(value) -> Optional[int]:
    """A money figure as the AI writes it ('RM48.21', 'RM 48.21', '48.21', 'RM -0.01',
    '-RM0.01', '1,234.5') → signed cents. None for a blank, or anything else (a word, two
    figures): such a value cannot be shown to agree."""
    m = _AI_MONEY_RE.fullmatch(str(value or '').strip())
    if not m or (m.group(1) and m.group(2)):
        return None
    cents = int(m.group(3).replace(',', '')) * 100 + int((m.group(4) or '0').ljust(2, '0'))
    return -cents if (m.group(1) or m.group(2)) else cents


def _no_figure(value) -> bool:
    return not str(value or '').strip()


_SWITCH_OFF, _SWITCH_ON = ('0', 'false', 'no', 'off'), ('', '1', 'true', 'yes', 'on')
_SWITCH_WARNED: set = set()


def bill_sum_check_on() -> bool:
    """Is the AI-read money check switched on (`BILL_SUM_SWITCH`)? ON when the switch is unset or
    blank; a real bool or any number is read as ``bool(value)`` (0 off, any other number on; review
    round 3); an unknown word stays ON and is logged once (review round 2, L-b)."""
    value = _switch_value(BILL_SUM_SWITCH)
    if isinstance(value, numbers.Number):
        return bool(value)
    word = str(value or '').strip().lower()
    if word not in _SWITCH_OFF + _SWITCH_ON and word not in _SWITCH_WARNED:
        _SWITCH_WARNED.add(word)
        logging.getLogger(__name__).warning('%s has an unknown value; the bill check stays on', BILL_SUM_SWITCH)
    return word not in _SWITCH_OFF


#: Review rounds 2 and 3 (M1): the words that mark a bill, counted ANYWHERE in the whole text (any
#: case, inside any line): (pattern, fewest, most). A count outside its range → not one bill.
_ONE_BILL_MARKS = tuple((re.compile(p, re.IGNORECASE), low, high) for p, low, high in (
    (r'tempoh\s*bil', 1, None), (r'tunggakan', 1, 1), (r'jumlah\s*bil', 1, 1), (r'penggenapan', 1, 1),
    (r'caj\s*semasa', 2, 2), (r'tarikh\s*bil', 0, 1), (r'no.?\s*invois', 0, 1)))


def _one_bill(text: str) -> bool:
    """The text holds exactly ONE bill, by the counts in `_ONE_BILL_MARKS` over the whole text:
    "Tempoh Bil" at least once; "Tunggakan", "Jumlah Bil" and "Penggenapan" exactly once each;
    "Caj Semasa" exactly twice (the box and the itemised line); "Tarikh Bil" and "No. Invois" at most
    once each. The first "Tempoh Bil" must also come before the "Tunggakan" (the proven box). Two
    bills in one text could prove the OTHER bill's figures, so a text that fails any count is left
    alone (the AI read stands, no stamp)."""
    found = [[m.start() for m in mark.finditer(text)] for mark, _low, _high in _ONE_BILL_MARKS]
    counts_ok = all(len(at) >= low and (high is None or len(at) <= high)
                    for at, (_mark, low, high) in zip(found, _ONE_BILL_MARKS))
    return counts_ok and found[0][0] < found[1][0]


def _same_period(ai_period, lines: list) -> bool:
    """Review M1 and round 3: the AI read is of the proven bill: its billing period is NOT blank and
    names the same two dates as the bill's own Tempoh Bil (`_billing_period`). A blank AI period, or
    any other period → not shown to be the same bill, so the read is left alone."""
    if _no_figure(ai_period):
        return False
    got, want = _PERIOD_RE.search(str(ai_period)), _PERIOD_RE.search(_billing_period(lines))
    return bool(got and want) and got.groups() == want.groups()


def check_ai_bill_sums(text: str, out: dict) -> dict:
    """``out`` (an AI read: fields / warnings / error) checked against the bill's proven summary.
    No proof (any step of `_proven_money` fails, no total included) or a read that agrees → ``out``
    unchanged. The amount is the printed arrears and the unpaid balance is blank, the charge or the
    arrears (a swap) → amount = Caj Semasa, unpaid_balance = Tunggakan, as `parse_tnb_photo` writes
    them. Any other disagreement → each disagreeing figure set to the proven one; it is NOT blanked,
    because a blank amount re-asks the student for the bill (`bill_followups` 'amount_unreadable')
    when the bill itself proves the figure. Outside a swap a blank is never filled, except a blank
    amount beside a read unpaid balance (review L3 / round 2 L-c: else the student is asked again).
    A changed read gets a plain note and the stamp. The check acts ONLY on a text that holds exactly
    one bill (`_one_bill`, review rounds 2 and 3) and an AI read whose billing period is not blank and
    is the proven bill's (`_same_period`); anything else is left as it is. Off by `BILL_SUM_SWITCH`."""
    fields = out.get('fields') if isinstance(out, dict) else None
    if not isinstance(fields, dict) or out.get('error') or not bill_sum_check_on():
        return out
    proven = _proven_money(text)
    if proven is None or not _one_bill(text) or not _same_period(fields.get('billing_period'), proven[0]):
        return out
    arrears, charge = proven[1][0], proven[1][1]
    want = {'amount': ai_money_cents(charge), 'unpaid_balance': ai_money_cents(arrears)}
    got = {k: fields.get(k) for k in want}
    wrong = [k for k in want if not _no_figure(got[k]) and ai_money_cents(got[k]) != want[k]]
    fill = ['amount'] if _no_figure(got['amount']) and not _no_figure(got['unpaid_balance']) else []
    if not wrong and not fill:
        return out
    shown = f'current charge RM{charge}, arrears RM{arrears}'
    proof, rest = {'amount': f'RM{charge}', 'unpaid_balance': f'RM{arrears}'}, got['unpaid_balance']
    if (ai_money_cents(got['amount']) == want['unpaid_balance'] != want['amount']
            and (_no_figure(rest) or ai_money_cents(rest) in (want['amount'], want['unpaid_balance']))):
        new, action = proof, 'swapped'
        note = (f'The arrears had been read as the current charge. The bill\'s own summary adds up '
                f'({shown}), so those figures are used.')
    elif wrong:
        new, action = {k: proof[k] for k in wrong + fill}, 'corrected'
        note = (f'This read did not match the bill\'s own summary, which adds up ({shown}), so the '
                'summary\'s figures are used.')
    else:
        new, action = {'amount': proof['amount']}, 'filled'
        note = f'The current charge had not been read. The bill\'s own summary adds up ({shown}), so it is used.'
    stamp = {'version': BILL_SUM_CHECK_VERSION, 'action': action, 'changed': sorted(new)}
    return {**out, 'fields': {**fields, **new}, 'warnings': list(out.get('warnings') or []) + [note],
            BILL_SUM_CHECK_KEY: stamp}
