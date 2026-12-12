"""The payment-voucher rule of the salary signature model (`salary_doc`, which holds MODEL_VERSION and its history): is a
page a voucher that pays a wage? Which month it pays is `salary_voucher_dates`. Both were split out of `salary_doc` in
1.6.0 (request #88 n88a) and are pinned by the same model, so any change here needs a `salary_doc.MODEL_VERSION` bump
too. Text only, no call of any kind."""
import re

from .results_doc import _norm_fold_upper_alnum
from .salary_voucher_dates import (_MONTH_LINK, _MONTH_YEAR, _PAY, _alt, _date_first, _day_after, _voucher_lines,
                                   _words_re)

# ── 1.4.0 (request #88 Part 2, Rule 1): the payment voucher, an INFORMAL payslip ────────────────────────
# A small employer often pays a wage against a voucher, not a payslip: "PAYMENT VOUCHER / BAUCAR BAYARAN,
# Pay to: <name>, Gaji bulan Mac 2026, RM1,200.00". It carries none of the wage labels above, so 1.3.0 called
# it not_salary. It is read as informal when ALL of these hold (whole words / phrases on the normalised text):
#   * a voucher TITLE (`_VOUCHER_TITLE`);
#   * a PAYEE label (`_VOUCHER_PAYEE`, or "received from ... the sum of"): it names the person paid. Review
#     round 1: a bare NAMA / NAME / PENERIMA is on almost every form, so it no longer counts;
#   * a WAGE PAID, in the payment DESCRIPTION (`_VOUCHER_DESC`): a salary/wage word right after a description
#     cue ("being payment of", "bayaran", "for", "untuk", "bagi" ...), or followed by its month ("Gaji bulan
#     Mac 2026", "Salary for March 2026"). A wage word elsewhere (an account name "Salaries & Wages", a staff
#     "No. Gaji") does not count;
#   * a MONTH-YEAR (`_VOUCHER_MONTH`: a month name with its year or after BULAN / MONTH OF, or MM/YYYY,
#     MM-YYYY); a full dd/mm/yyyy date is not a pay month, except (1.6.0) right before the wage word;
#   * an AMOUNT (`_VOUCHER_AMOUNT`: RM + digits, RINGGIT, or an amount label followed by digits);
#   * and NONE of the other payment documents' markers (`_VOUCHER_NOT`): an EPF statement, STR, a bank
#     transfer / receipt / statement, a utility bill, an invoice, an official receipt, an aid payment
#     (BANTUAN), a claim, an advance or a loan never becomes a payslip.
# ELAUN (allowance) is not a NOT marker: a wage voucher often lists an allowance beside the wage. But ELAUN is a
# wage LABEL, so a voucher printing it takes the wage-label path, not this rule: review round 2 reads a
# voucher-titled AID / claim / loan document as not_salary there too (`_VOUCHER_AID`), and `income_declaration`
# keeps any voucher-titled informal read (`markers.voucher_title`) under the approval rule.
# Review round 2: on this (no-wage) path the payment must be a MONTHLY wage: a bonus, arrears, overtime or
# commission paid on its own, an EPF withdrawal, zakat, a gift or a repair job never is (`_VOUCHER_NOT_WAGE`).
# The voucher is ALWAYS family 'informal' (suspect): never private/govt/singapore/gig, never an EPF statement,
# and its stored `markers.voucher` keeps a government letterhead from making it formal (`income_declaration`).
# The approval rule (letterhead + stamp, or signature + named approver) is `income_declaration`'s, unchanged.
_VOUCHER_TITLE = ['PAYMENT VOUCHER', 'PAY VOUCHER', 'SALARY VOUCHER', 'CASH VOUCHER', 'BAUCAR BAYARAN',
                  'BAUCER BAYARAN', 'BAUCAR GAJI', 'BAUCER GAJI', 'BAUCAR TUNAI', 'BAUCER TUNAI',
                  'BAUCAR PEMBAYARAN', 'BAUCER PEMBAYARAN']     # review round 3: PEMBAYARAN
#: Review round 3: a bare VOUCHER heading is a voucher title too, but not a reference label ("Voucher No",
#: "Voucher Date": a payslip footer can print one) and not a benefit voucher ("Meal Voucher", "Gift Voucher").
_BARE_VOUCHER = (r'(?<!\bMEAL )(?<!\bGIFT )(?<!\bFOOD )(?<!\bE )\bVOUCHER\b'
                 r'(?! (?:NO|NUMBER|NOMBOR|NUM|REF|REFERENCE|DATE|TARIKH|ID|CODE)\b)')
#: Review round 3 (follow-up): a WAGE title names the payment itself, so a DEDUCTION word (`_VOUCHER_DEDUCTION`:
#: a salary voucher's own loan / advance / claim line) does not make it not_salary: it reads informal and keeps
#: the approval rule. It counts only in the HEADING (`voucher_wage_heading`). A true aid word still wins.
_VOUCHER_WAGE_TITLE = ['SALARY VOUCHER', 'BAUCAR GAJI', 'BAUCER GAJI']
#: The heading rule: a wage title counts only when it BEGINS one of the first `_HEADING_LINES` non-empty lines of
#: the raw OCR text, and no payee label (Bayar kepada / Pay to ...) has been read before it. A reference line
#: ("Kod: Baucar Gaji", "No. Baucar Gaji") or a title after the payee never counts.
_HEADING_LINES = 6
_VOUCHER_PAYEE = ['PAY TO', 'PAID TO', 'PAYEE', 'BAYAR KEPADA', 'DIBAYAR KEPADA', 'BAYARAN KEPADA',
                  'RECEIVED BY', 'DITERIMA OLEH']
_DESC_CUES = ['BEING PAYMENT OF', 'BEING PAYMENT FOR', 'PAYMENT OF', 'PAYMENT FOR', 'BAYARAN', 'FOR', 'UNTUK',
              'BAGI', 'PERKARA', 'BUTIRAN', 'DESCRIPTION', 'PARTICULARS']
_VOUCHER_NOT = ['PENYATA AHLI', 'MEMBER STATEMENT', 'MEMBER S STATEMENT', 'CARUMAN AHLI', 'I AKAUN',
                'SUMBANGAN TUNAI RAHMAH', 'BANTUAN KELUARGA MALAYSIA', 'DUITNOW', 'INTERBANK', 'IBG',
                'FUND TRANSFER', 'PEMINDAHAN DANA', 'TRANSFER SUCCESSFUL', 'TRANSAKSI BERJAYA', 'BANK STATEMENT',
                'PENYATA AKAUN', 'TENAGA NASIONAL', 'BIL ELEKTRIK', 'BIL AIR', 'ELECTRICITY BILL', 'WATER BILL',
                'KWH', 'INVOICE', 'INVOIS', 'OFFICIAL RECEIPT', 'RESIT RASMI',
                # review round 1: aid, claims, advances, loans, bank receipts and account statements
                'BANTUAN', 'CLAIM', 'CLAIMS', 'TUNTUTAN', 'ADVANCE', 'PENDAHULUAN', 'PINJAMAN', 'LOAN',
                'TRANSACTION SUCCESSFUL', 'INSTANT TRANSFER', 'JOMPAY', 'PAYMENT SUCCESSFUL',
                'STATEMENT OF ACCOUNT']
# Review round 2 (same unreleased 1.4.0). A voucher TITLE alone is recorded on every read (`voucher_title`).
#: AID / NOT-WAGES markers: a voucher-titled document carrying one of these (or a `_VOUCHER_NOT` marker), with
#: fewer than 2 statutory WORDS, is never a payslip, whatever its wage-label count (an ELAUN on a ministry's
#: "Bantuan Awal Persekolahan" voucher, a JKM "Elaun Penjaga OKU" voucher). Words that sit beside a real wage
#: (BONUS, OVERTIME, TUNGGAKAN, INSENTIF, KOMISEN, ELAUN ...) are NOT here, so a wage voucher with an overtime line
#: stays informal.
_VOUCHER_AID = ['BANTUAN', 'AID', 'GRANT', 'GERAN', 'SUBSIDY', 'SUBSIDI', 'BIASISWA', 'SCHOLARSHIP',
                'KEBAJIKAN MASYARAKAT', 'JKM', 'OKU', 'CLAIM', 'CLAIMS', 'TUNTUTAN', 'REIMBURSEMENT', 'REFUND',
                'PEMULANGAN', 'LOAN', 'PINJAMAN', 'ADVANCE', 'PENDAHULUAN', 'ZAKAT', 'DIVIDEN', 'DIVIDEND',
                'PENGELUARAN', 'SUMBANGAN', 'DERMA', 'DONATION']
#: Review round 3 follow-up (owner): the aid-gate words a salary voucher prints as its own DEDUCTION line. Only
#: these let a heading wage title read informal; every other aid-gate word (`_VOUCHER_AID` / `_VOUCHER_NOT` less
#: these) is a TRUE AID / not-wages word and reads not_salary under any title.
_VOUCHER_DEDUCTION = ['PINJAMAN', 'LOAN', 'ADVANCE', 'PENDAHULUAN', 'CLAIM', 'CLAIMS', 'TUNTUTAN']
#: NOT A MONTHLY WAGE, read on the NO-wage-label voucher path only (there the voucher rule must find a monthly
#: wage): a bonus, arrears, overtime or commission paid on its own, an EPF withdrawal, or a job for hire.
#: 'KONTRAK' / 'CONTRACT' are left out: contract staff are paid a monthly wage by voucher too.
_VOUCHER_NOT_WAGE = ['BONUS', 'TUNGGAKAN', 'ARREARS', 'LEBIH MASA', 'OVERTIME', 'INSENTIF', 'INCENTIVE',
                     'KOMISEN', 'COMMISSION', 'KUMPULAN WANG SIMPANAN PEKERJA', 'MEMBAIKI', 'BAIKI', 'REPAIR',
                     'REPAIRS', 'RENOVATION', 'UBAHSUAI', 'KONTRAKTOR', 'CONTRACTOR']


_VOUCHER_TITLE_RE = re.compile(_words_re(_VOUCHER_TITLE).pattern + '|' + _BARE_VOUCHER)
_VOUCHER_WAGE_HEADING_RE = re.compile(r'^' + _alt(_VOUCHER_WAGE_TITLE) + r'\b')     # matched on ONE normalised line
_VOUCHER_TRUE_AID_RE = _words_re(sorted(set(_VOUCHER_NOT + _VOUCHER_AID) - set(_VOUCHER_DEDUCTION)))  # wage path
_VOUCHER_DEDUCTION_RE = _words_re(_VOUCHER_DEDUCTION)                                          # wage path
_VOUCHER_NOT_RE = _words_re(sorted(set(_VOUCHER_NOT + _VOUCHER_AID + _VOUCHER_NOT_WAGE)))   # the no-wage path
_VOUCHER_PAYEE_RE = re.compile(_words_re(_VOUCHER_PAYEE).pattern
                               + r'|\bRECEIVED FROM(?: [A-Z0-9]+){1,10} THE SUM OF\b'
                               + r'|\bTERIMA DARIPADA(?: [A-Z0-9]+){1,10} (?:WANG )?SEBANYAK\b')
_VOUCHER_DESC = re.compile(r'\b' + _alt(_DESC_CUES) + r'(?: [A-Z]+){0,2} ' + _PAY
                           + r'|' + _PAY + r'(?: ' + _alt(_MONTH_LINK) + r')? ' + _MONTH_YEAR)
_VOUCHER_MONTH = re.compile(_MONTH_YEAR)
_VOUCHER_AMOUNT = re.compile(r'\bRM ?\d|\bRINGGIT\b|\b(?:AMOUNT|JUMLAH|AMAUN)\b(?: [A-Z]+){0,3} \d')


def _wage_described(text) -> bool:
    """Does the page describe the payment as a WAGE, and name a month? 1.5.0's two tests first, unchanged; then 1.6.0's
    two narrow additions, which hold a month of their own ("31/07/2026 GAJI" is no month for 1.5.0's test). Pure."""
    tn = _norm_fold_upper_alnum(text)
    if _VOUCHER_DESC.search(tn) and _VOUCHER_MONTH.search(tn):
        return True
    rows = _voucher_lines(text)
    return _day_after(rows) or any(True for _dates in _date_first(rows))


def voucher_markers(text) -> bool:
    """True when a page's text is a salary PAYMENT VOUCHER (1.4.0, the rule above; 1.6.0: `_wage_described`). Pure."""
    tn = _norm_fold_upper_alnum(text)
    return bool(_VOUCHER_TITLE_RE.search(tn) and _VOUCHER_PAYEE_RE.search(tn)
                and _VOUCHER_AMOUNT.search(tn) and not _VOUCHER_NOT_RE.search(tn) and _wage_described(text))


def voucher_wage_heading(ocr_text) -> bool:
    """True when a wage title (BAUCAR / BAUCER GAJI, SALARY VOUCHER) heads the RAW OCR text: it begins one of the
    first `_HEADING_LINES` non-empty lines, before any payee label (review round 3 follow-up). Pure."""
    lines = [ln for ln in (_norm_fold_upper_alnum(raw) for raw in (ocr_text or '').splitlines()) if ln]
    for ln in lines[:_HEADING_LINES]:
        if _VOUCHER_WAGE_HEADING_RE.match(ln):
            return True
        if _VOUCHER_PAYEE_RE.search(ln):
            return False
    return False
