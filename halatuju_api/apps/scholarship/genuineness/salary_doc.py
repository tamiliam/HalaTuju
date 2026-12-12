"""Salary-slip genuineness — the deterministic signature scorer.

Design + calibration: docs/scholarship/salary-signature-model.md (validated on 99 live slips,
2026-07-09). Unlike the single-issuer STR/EPF/results families in results_doc.py, a salary slip
has NO shared letterhead — thousands of employer/payroll formats. The fingerprint is therefore
**statutory payroll grammar**, not issuer identity:

  private  → the statutory-deduction scaffold (KWSP/EPF · PERKESO/SOCSO · EIS/SIP · PCB), ≥2 present
  govt     → the JANM/e-Penyata Gaji issuer + GRED (civil service; pension, NOT EPF)
  singapore→ CPF / Pte Ltd (converted SGD→MYR downstream)
  gig      → a platform brand (Grab/…); treated as declared-income evidence, not a formal payslip
  informal → wage labels but NO statutory scaffold → recognisably a payslip attempt, but weakly
             verifiable → SUSPECT (low ceiling by design; corroborate via the IC/EPF chain, never
             auto-reject — a genuinely poor family often has only an informal slip)
  not_salary → no payslip fields at all, or a MyKad in the slot (the #47 class) → reject

Returns the canonical soft vocabulary ('genuine' / 'suspect' / 'not_salary') shared with every
other genuineness type (see bands.canonical_status). SOFT throughout — the reviewer/officer is the
authority; nothing here hard-blocks on its own. Deterministic given the OCR text and today's date
(for the pay month only).

BUMP MODEL_VERSION on ANY change to the marker groups, weights, or the decision cascade (same
discipline as results_doc.MODEL_VERSION) — it is persisted on the document and gates re-scoring.
"""
import re
import unicodedata

from django.utils import timezone

from .declaration_doc import declaration_genuineness, is_declaration_text
from .results_doc import _any_token, _norm_fold_upper_alnum

# Version of the salary signature model. History:
#   1.0.0 (2026-07-09) — initial statutory-grammar cascade; six families.
#   1.1.0 (2026-07-14) — record `kwsp` separately in markers: the slip's own KWSP line drives
#                        whether an EPF statement is worth asking for (owner). Bands unchanged.
#   1.2.0 (2026-10-27) — #374 / income declarations (owner ruling): an income DECLARATION form is
#                        recognised first (`declaration_doc`, family 'declaration', `suspect`), and 'govt'
#                        needs a real government-payslip or PENSION-statement marker — 'KUMPULAN
#                        PERKHIDMATAN' / a bare 'PERKHIDMATAN AWAM' (a form's sector field) no longer make
#                        a civil-service slip; JPA / KWAP / "Penyata Bayaran"+"Pencen" keep pensions govt.
#   1.3.0 (2026-11-24) — #85: ≥2 statutory deductions are a private payslip even with NO wage label (the
#                        2026-07-09 rule); the MyKad reject still runs first. On that no-wage path (only) the
#                        deductions must be WHOLE words (`_STATUTORY_WORDS`: 'EIS' in LEISURE or a tax form's
#                        LHDN do not count); slips with a wage label are counted exactly as in 1.2.0. Stored
#                        not_salary rows re-score via `rescore_salary_statutory` (from stored OCR text), no read.
#                        Review round 2 (same unreleased version): letter edges, so a label glued to its
#                        amount counts (KWSP308.00), known suffixes (KWSPPEKERJA, SOCSOEE); 'MTD' is PCB.
#   1.4.0 (2026-12-08) — request #88 Part 2, Rule 1: a PAYMENT VOUCHER that pays a salary/wage and names the
#                        payee, a month and an amount is an INFORMAL payslip (suspect, never a formal family,
#                        never an EPF statement); see `voucher_markers`. Only the no-wage-label branch reads it,
#                        after the MyKad reject and the statutory rule, so no slip read today changes family
#                        except not_salary -> informal. Stored rows re-chip via `rechip_salary_vouchers`.
#                        Review round 2 (same unreleased version): a voucher-titled AID / claim / loan document is
#                        not_salary on every path (`_VOUCHER_AID`), and `voucher_title` is stored on every read.
#                        Review round 3 (same unreleased version): wage titles (BAUCAR / BAUCER GAJI, SALARY VOUCHER)
#                        skip the aid gate, so a loan / advance deduction line stays informal; BAUCAR / BAUCER
#                        PEMBAYARAN and a bare VOUCHER heading are voucher titles.
#                        Review round 3 follow-up (same unreleased version): the wage-title exception covers
#                        DEDUCTION words only (`_VOUCHER_DEDUCTION`), counts only a title in the HEADING
#                        (`voucher_wage_heading`) and returns the informal read directly: a true aid word is
#                        not_salary under any title, and no voucher-titled aid / deduction document reaches the
#                        govt / private branches.
#   1.5.0 (2026-12-12) — request #88 v2a (owner's choice): a scanned multi-page salary PDF is read on up to 3 pages,
#                        joined with `PAGE_BREAK` (kept text only). Page 1 decides exactly as 1.4.0 did on page 1 alone.
#                        Only when page 1 reads not_salary may a later page decide, and only when that page ON ITS OWN
#                        reads an informal payment voucher (`markers.voucher`); nothing on another page refuses, raises or
#                        lowers it. Several such pages: the latest wage-line month wins (`_decide_pages`). The served
#                        period is the month named IN the deciding page's wage line (`voucher_period`), never a date or
#                        a reference number, never the AI's pick. A single page reads exactly as in 1.4.0.
#                        v5a (same unreleased version): the month must make sense as a pay month (`_sane_pay_month`).
MODEL_VERSION = '1.5.0'

#: #88 v2a: what joins the pages of a multi-page scanned read (`vision.ocr`, the kept text), in page order. A form feed
#: on a line of its own; no single-page read and no text layer contains it. Only this model reads the pages; every other
#: reader of a kept text takes `first_page`.
PAGE_BREAK = '\n\f\n'


def first_page(text) -> str:
    """Page 1 of a read's text: the text itself unless it holds `PAGE_BREAK` (#88 v2a review round 1). Pure."""
    return (text or '').split(PAGE_BREAK, 1)[0]

# ── Marker groups (normalised substring probes; matched via _norm_fold_upper_alnum) ──────────
# Statutory scaffold — the private-payslip discriminator. Each GROUP counts once.
_STATUTORY = {
    'KWSP/EPF':      ['KWSP', 'KUMPULAN WANG SIMPANAN', 'EPF'],
    'PERKESO/SOCSO': ['PERKESO', 'SOCSO'],
    'EIS/SIP':       ['EIS', 'INSURANS PEKERJAAN'],   # bare 'SIP' too noisy (gossip/…); 'EIS' is safe
    'PCB/tax':       ['PCB', 'CUKAI BULANAN', 'LHDN'],
}
#: 1.3.0 (#85): the statutory groups as WHOLE words / phrases, read ONLY when no wage label was read —
#: there the deductions alone make the payslip, so a substring ('EIS' inside LEISURE / REISSUE, 'EPF' inside
#: a longer token) must not. 'LHDN' is left out here: it names the tax office, which every tax form and tax
#: letter prints (a BE form beside a KWSP relief line is not a payslip); the monthly deduction is PCB /
#: CUKAI BULANAN. The substring groups above still count for a slip WITH wage labels, unchanged.
#: Review round 2: 'MTD' (monthly tax deduction, the English label for PCB) counts here too — on this
#: no-wage path only; the substring groups above are left as in 1.2.0.
_STATUTORY_WORDS = {
    'KWSP/EPF':      ['KWSP', 'KUMPULAN WANG SIMPANAN', 'EPF'],
    'PERKESO/SOCSO': ['PERKESO', 'SOCSO'],
    'EIS/SIP':       ['EIS', 'INSURANS PEKERJAAN'],
    'PCB/tax':       ['PCB', 'CUKAI BULANAN', 'MTD'],
}
#: Review round 2: the word edge is a LETTER edge, so a label glued to its amount still counts (PDF text
#: layers print 'KWSP308.00', 'EIS5.10'); a letter on either side does not ('EIS' in LEISURE / REISSUE).
#: Deliberate exception: a single-word label may carry ONE of these employee / employer suffixes glued on
#: its right ('KWSPPEKERJA', 'SOCSOEE', 'EPFER') — payroll column heads, never English words. A letter
#: glued on the LEFT ('AKAUNKWSP') still does not count. Phrases keep a space between their words.
_WORD_SUFFIXES = ('PEKERJA', 'MAJIKAN', 'EMPLOYEE', 'EMPLOYER', 'EE', 'ER')


def _word_pattern(token):
    words = _norm_fold_upper_alnum(token).split()
    body = r'\s+'.join(re.escape(w) for w in words)
    if len(words) == 1:
        body += '(?:' + '|'.join(_WORD_SUFFIXES) + ')?'
    return f'(?<![A-Z]){body}(?![A-Z])'


_STATUTORY_WORD_RE = {g: re.compile('|'.join(_word_pattern(t) for t in toks))
                      for g, toks in _STATUTORY_WORDS.items()}
# Wage-label grammar — "is this a payslip at all?". Each GROUP counts once.
_WAGE_LABELS = [
    ['SLIP GAJI', 'PENYATA GAJI', 'PAYSLIP', 'PAY SLIP', 'SALARY SLIP', 'PAY ADVICE'],
    ['GAJI POKOK', 'BASIC SALARY', 'BASIC PAY'],
    ['PENDAPATAN', 'EARNING', 'INCOME'],
    ['POTONGAN', 'DEDUCTION'],
    ['GAJI BERSIH', 'NET PAY', 'NET SALARY', 'PENDAPATAN BERSIH'],
    ['JUMLAH PENDAPATAN', 'GROSS', 'JUMLAH GAJI'],
    ['ELAUN', 'ALLOWANCE'],
]
# Family discriminators. The govt e-Penyata Gaji is issued by JANM for MANY departments, so the
# EMPLOYER name varies — the durable fingerprint is the TITLE + issuer: a genuine private slip says
# "Slip Gaji" / "Payslip", the civil-service one says "PENYATA GAJI" (10/10 in the corpus; 'Gred'
# turned out to be an unreliable OCR marker, only 1/99). Civil servants are on pension (KWAP), NOT
# EPF, so a govt slip legitimately has 0 statutory scaffold — it must be caught here (after the
# private branch) or it wrongly falls to 'informal'.
#: 1.2.0 (#374): ONLY markers a government payslip / pension statement prints and an income form does not:
#:   * the salary issuer (Jabatan Akauntan Negara / JANM, a whole word), the slip title (Penyata Gaji /
#:     e-Penyata) or a GRED CODE ("GRED N19", "Gred DG41");
#:   * a PENSION STATEMENT — its layout, never a single word (review round 2: a self-written statement can say
#:     "Jabatan Perkhidmatan Awam" in an occupation line, or "pencen KWAP"): a pension ISSUER word (the full
#:     department name JABATAN PERKHIDMATAN AWAM, the fund KWAP as a whole word, or PENCEN) TOGETHER WITH a
#:     STATEMENT marker (PENYATA BAYARAN, NO AKAUN PENCEN, jpa.gov.my). JPA's "Penyata Bayaran bagi Tahun …"
#:     for a Pencen Bulanan and PERKESO's "Penyata Bayaran Faedah" (Pencen Penakat) are computer-printed and
#:     never stamped, so they must stay a formal family, not informal (review of d0d5d079, eval a54).
#: 'KUMPULAN PERKHIDMATAN' / a bare 'PERKHIDMATAN AWAM' stay OUT: they are the SECTOR field of every income
#: form ("Kerajaan / Swasta / Tentera / Polis"), which is what made #374's declaration read civil-service.
_GOVT_FORMAT = ['PENYATA GAJI', 'E PENYATA', 'AKAUNTAN NEGARA']
_GOVT_WORD = re.compile(r'\b(JANM|GRED [A-Z]{1,3} ?\d{1,2})\b')
_PENSION_ISSUER = re.compile(r'\b(JABATAN PERKHIDMATAN AWAM|KWAP|PENCEN)\b')
_PENSION_STATEMENT = ('PENYATA BAYARAN', 'NO AKAUN PENCEN', 'JPA GOV MY')
_SINGAPORE = ['CPF', 'PTE LTD', 'PRIVATE LIMITED']
_GIG = ['GRAB', 'FOODPANDA', 'LALAMOVE', 'MAXIM', 'SHOPEEFOOD', 'PANDA']
# MyKad-distinctive markers that do NOT appear on a genuine payslip (NB: 'KAD PENGENALAN' is a
# legitimate NRIC label on many payslips, so it is NOT a reject marker — 'WARGANEGARA' is).
_MYKAD = ['WARGANEGARA', 'PENGARAH PENDAFTARAN', 'PENDAFTARAN NEGARA']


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
#     MM-YYYY); a full dd/mm/yyyy date is not a pay month;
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
_VOUCHER_PAY = ['SALARY', 'GAJI', 'UPAH', 'WAGE', 'WAGES']
_VOUCHER_PAYEE = ['PAY TO', 'PAID TO', 'PAYEE', 'BAYAR KEPADA', 'DIBAYAR KEPADA', 'BAYARAN KEPADA',
                  'RECEIVED BY', 'DITERIMA OLEH']
_DESC_CUES = ['BEING PAYMENT OF', 'BEING PAYMENT FOR', 'PAYMENT OF', 'PAYMENT FOR', 'BAYARAN', 'FOR', 'UNTUK',
              'BAGI', 'PERKARA', 'BUTIRAN', 'DESCRIPTION', 'PARTICULARS']
_MONTH_LINK = ['BULAN', 'FOR', 'OF', 'BAGI', 'UNTUK', 'MONTH', 'MONTH OF', 'FOR THE MONTH OF', 'FOR MONTH']
_MONTH_WORDS = ['JAN', 'JANUARY', 'JANUARI', 'FEB', 'FEBRUARY', 'FEBRUARI', 'MAR', 'MARCH', 'MAC', 'APR',
                'APRIL', 'MAY', 'MEI', 'JUN', 'JUNE', 'JUL', 'JULY', 'JULAI', 'AUG', 'AUGUST', 'OGOS', 'SEP',
                'SEPT', 'SEPTEMBER', 'OCT', 'OCTOBER', 'OKT', 'OKTOBER', 'NOV', 'NOVEMBER', 'DEC', 'DECEMBER',
                'DIS', 'DISEMBER']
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


def _alt(tokens):
    return '(?:' + '|'.join(re.escape(_norm_fold_upper_alnum(t)) for t in sorted(tokens, key=len, reverse=True)) + ')'


def _words_re(tokens):
    return re.compile(r'\b' + _alt(tokens) + r'\b')


_YEAR = r'(?:19|20)\d{2}'
#: A month-year: "MAC 2026", "BULAN MAC", "MONTH OF MARCH", or a numeric MM YYYY not preceded by a day number
#: (the normaliser turns 15/01/2026 into "15 01 2026"; the look-behind keeps that full date out).
_MONTH_YEAR = (r'(?:\b' + _alt(_MONTH_WORDS) + r' ' + _YEAR + r'\b|\b(?:BULAN|MONTH OF) ' + _alt(_MONTH_WORDS)
               + r'\b|(?<!\d )\b(?:0?[1-9]|1[0-2]) ' + _YEAR + r'\b)')
_PAY = r'(?<!\bNO )(?<!NOMBOR )\b' + _alt(_VOUCHER_PAY) + r'\b'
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


def voucher_markers(tn) -> bool:
    """True when the normalised text `tn` is a salary PAYMENT VOUCHER (1.4.0, the rule above). Pure."""
    return bool(_VOUCHER_TITLE_RE.search(tn) and _VOUCHER_PAYEE_RE.search(tn) and _VOUCHER_DESC.search(tn)
                and _VOUCHER_MONTH.search(tn) and _VOUCHER_AMOUNT.search(tn) and not _VOUCHER_NOT_RE.search(tn))


#: #88 v2a review round 1: the pay month is read only IN a wage line: on one line of the page, after a wage word
#: (`_PAY`), up to the first stop word (`_WAGE_LINE_STOP`). v3a: ONE rule, the month tied to the wage word.
#:   * The stop list is a date / reference word, a PAYMENT word (DIBAYAR / BAYAR / PAID / CREDITED, a payment date,
#:     "PAYMENT ON") or a CONTRACT word (KONTRAK / CONTRACT, an expiry), so "Gaji Mac 2026 dibayar April 2026" and
#:     "Gaji Mac 2026, kontrak hingga Disember 2027" are March. A payment word followed by FOR / BAGI / UNTUK names
#:     the wage itself ("Wages paid for March 2026") and does not stop. BAYARAN is not BAYAR ("Bayaran gaji").
#:   * Inside that span a month name with its own year counts (Malay, English, abbreviated); a numeric MM YYYY only
#:     right after the wage word (and its link word). A day number, an ordinal, "hb", a day range or an amount is not a
#:     month and never blocks one ("Gaji 1hb hingga 31hb Mac 2026", "Gaji RM1,200.00 April 2026").
#:   * v4a: two months in the span are a pay PERIOD only when a range word JOINS them on the RAW line (before the
#:     normaliser strips the signs): the raw text strictly between the end of the first month-year and the start of
#:     the last month is ONLY a join (`income_engine.utilities._RANGE_JOIN_RE`: - and its dashes, /, ~, to, until,
#:     till, hingga, sehingga, sampai, ke; or `_LIST_JOIN_RE`: dan, &), with at most one day number or ordinal
#:     after it, and that day only when the first month carries a day of its own ("21 Dec 2025 to 20 Feb 2026",
#:     "1hb Dis 2025 hingga 31hb Jan 2026"). So "Gaji Mac 2026 pada 5 April 2026", "Gaji Mac 2026 dimasukkan ke
#:     akaun pada 5 April 2026" and "Gaji Mac 2026 - 5 April 2026" (a month, then a full payment date) are March.
#:     Otherwise the FIRST month, the wage word's own. A joined period follows the house rule for a period written
#:     across months (TD-807, `income_engine.utilities._RANGE_MAX_SPAN`): the END month when it is at most that many
#:     months after the first ("Dis 2025 - Jan 2026" is January 2026), and the FIRST month when the span is wider or
#:     runs backwards (so a far contract end never becomes the pay month). A first month with no year of its own
#:     ("21 March - 20 April 2026") is not a month of the span, so the year-bearing end is read. Several wage words:
#:     the latest of their months.
#:   * No month with its 4-digit year in the span: no month, and the AI's period stays.
#:   * v5a: a month must make sense: not after the current month, nor more than 5 years before it
#:     (`_sane_pay_month`), and an amount is never its year (`_YEAR_LIKE_AMOUNT_RE`: "Gaji Mac 2000.00", "1950/-").
#:     A month that fails is dropped BEFORE any choice above, so a sane month on the line or page still counts.
#:     v5b: a page whose only month is TOO OLD ranks as the oldest page, not as undated; that month is never served.
_MONTH_NUM = {'JAN': 1, 'FEB': 2, 'MAR': 3, 'MAC': 3, 'APR': 4, 'MAY': 5, 'MEI': 5, 'JUN': 6, 'JUL': 7, 'AUG': 8,
              'OGO': 8, 'SEP': 9, 'OCT': 10, 'OKT': 10, 'NOV': 11, 'DEC': 12, 'DIS': 12}
_PAY_RE = re.compile(_PAY)
_WAGE_LINE_STOP = re.compile(
    r'\b(?:TARIKH|DATE|DATED|NO|NOMBOR|REF|REFERENCE|RUJUKAN|PV|VOUCHER|BAUCAR|BAUCER'
    r'|(?:DIBAYAR|BAYAR|PAID|CREDITED|DIKREDITKAN)\b(?! (?:FOR|BAGI|UNTUK)\b)'
    r'|(?:PAYMENT|PEMBAYARAN) (?:DATE|ON|MADE|PADA|\d)|PAY ?DATE'
    r'|KONTRAK|CONTRACT|PERJANJIAN|AGREEMENT|TAMAT|EXPIRES?|EXPIRY|VALID|SAH (?:SE)?HINGGA|BERKUAT KUASA)\b')
_NAMED_YM_RE = re.compile(r'\b(' + _alt(_MONTH_WORDS) + r') (' + _YEAR + r')\b')
_NUMERIC_YM_RE = re.compile(r' (?:' + _alt(_MONTH_LINK) + r' )?(1[0-2]|0?[1-9]) (' + _YEAR + r')\b')
_MONTH_NAMES = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
                'November', 'December')


#: v5a: a number shaped like a year but written as an amount on the RAW line: with cents ("2000.00") or "/-" ("1950/-",
#: "1950 /-"). A day and month after the dot ("Mac 2026.05/04/2026") are a date, not cents. v5b: "00" is never a day, so
#: it is cents after a dot, comma or dash with any spaces ("2025 .00", "2025,00"), unless a clock time ("00:30").
_YEAR_LIKE_AMOUNT_RE = re.compile(
    r'(?<!\d)' + _YEAR + r'(?:\.\d{2}(?!\d|[./-]\d{1,2}\b)|\s*[.,-]\s*00(?![\d:])|(?=\s*/-))')
_PAY_MONTH_MAX_AGE = 60       # months: 5 years


def _sane_pay_month(ym, today, too_old=False):
    """v5a (owner, 12 Dec 2026): does ``(year, month)`` make sense as a pay month on ``today``? ``too_old``: is it past
    the 5 years instead? Pure."""
    age = (today.year - ym[0]) * 12 + today.month - ym[1]
    return age > _PAY_MONTH_MAX_AGE if too_old else 0 <= age <= _PAY_MONTH_MAX_AGE


def _ym(match):
    word, year = match.group(1), int(match.group(2))
    month = int(word) if word.isdigit() else _MONTH_NUM[word[:3]]
    return year, month


_LIST_JOIN_RE = re.compile(r'[\s,.]*(?:\bdan\b|&)\s*(?:\d{1,2}[\s.]*)?')   # v4a: the joins utilities reads apart
_DAY_TOKEN_RE = re.compile(r'(?:0?[1-9]|[12]\d|3[01])(?:HB|ST|ND|RD|TH)?')
_ORDINAL_RE = re.compile(r'(?<=\d)\s*(?:hb|st|nd|rd|th)\b')


def _range_joined(raw, line, at, first, last):
    """v4a: True when, on the RAW line, the text strictly between the first month-year (``first``, a match in the
    wage segment, which starts at ``at`` on the normalised ``line``) and the last month (``last``) is only a range
    join, with at most a day number or ordinal after it, and that day only when the first month carries a day of
    its own (the rule above). Each word of ``line`` is one alphanumeric run of the folded raw line, so a word's
    index finds its raw span. Pure."""
    from ..income_engine.utilities import _RANGE_JOIN_RE      # TD-807: the house rule's range words, one home
    folded = ''.join(c for c in unicodedata.normalize('NFKD', raw) if not unicodedata.combining(c)).upper()
    spans = [m.span() for m in re.finditer(r'[A-Z0-9]+', folded)]
    words = line.split(' ')
    head, year_word, tail = (line.count(' ', 0, at + p) for p in (first.start(1), first.end(2), last.start(1)))
    gap = _ORDINAL_RE.sub('', folded[spans[year_word][1]:spans[tail][0]].lower())
    if not (_RANGE_JOIN_RE.fullmatch(gap) or _LIST_JOIN_RE.fullmatch(gap)):
        return False
    return not re.search(r'\d', gap) or (head > 0 and bool(_DAY_TOKEN_RE.fullmatch(words[head - 1])))


def _period_month(months, joined):
    """The pay month of the months written in one wage span, in order (the rule above), or None. ``joined``: a range
    word joins the first and the last month on the raw line (`_range_joined`). Pure."""
    if len(months) < 2 or not joined:
        return months[0] if months else None
    from ..income_engine.utilities import _RANGE_MAX_SPAN     # TD-807: the house rule's cap, one home
    (y0, m0), (y1, m1) = months[0], months[-1]
    return months[-1] if 0 <= (y1 - y0) * 12 + (m1 - m0) <= _RANGE_MAX_SPAN else months[0]


def wage_line_month(page_text, today=None, too_old=False):
    """The pay month ``(year, month)`` a page's wage line names (the rule above), or None. ``today`` (default: the
    Malaysian date at the call) is the date the month must make sense on. ``too_old`` reads only months past the 5
    years: for ranking pages (`_decide_pages`), never to serve."""
    today, found = today or timezone.localdate(), []
    for raw in (page_text or '').splitlines():
        raw = _YEAR_LIKE_AMOUNT_RE.sub(lambda m: re.sub(r'\d', '0', m.group()), raw)     # v5a: never read as a year
        line = _norm_fold_upper_alnum(raw)
        for pay in _PAY_RE.finditer(line):
            seg = line[pay.end():]
            stop = _WAGE_LINE_STOP.search(seg)
            seg = seg[:stop.start()] if stop else seg
            numeric = _NUMERIC_YM_RE.match(seg)
            hits = ([numeric] if numeric else []) + list(_NAMED_YM_RE.finditer(seg))
            hits = [m for m in hits if _sane_pay_month(_ym(m), today, too_old)]
            joined = len(hits) > 1 and _range_joined(raw, line, pay.end(), hits[0], hits[-1])
            month = _period_month([_ym(m) for m in hits], joined)
            if month:
                found.append(month)
    return max(found, default=None)


def _page_read(text) -> dict:
    """1.4.0's read of ONE page: the declaration check, then the cascade over that page's markers. Pure."""
    if is_declaration_text(text):     # 1.2.0 (#374): a declaration form is never a payslip family
        return declaration_genuineness(MODEL_VERSION)
    return decide(score_family(text))


def _decide_pages(ocr_text, today=None):
    """``(result, deciding page index, pages)``. Page 1 decides as 1.4.0; only a not_salary page 1 lets a later page
    decide, and only one that reads, on its own, as an informal payment voucher. Several: the latest wage-line month (a
    tie keeps the earlier page). v3a: when any such page names no month, no page wins on its date: the EARLIEST such
    page decides, so an undated page is never silently ranked below an older one. v5b: a page whose only month is too
    old is dated, and older than any page with a sane month. ``today``: see `wage_line_month`."""
    pages = (ocr_text or '').split(PAGE_BREAK)
    first = _page_read(pages[0])
    if len(pages) == 1 or first.get('status') != 'not_salary':
        return first, 0, pages
    found = []
    for i, page in enumerate(pages[1:], 1):
        r = _page_read(page)
        if r.get('family') == 'informal' and (r.get('markers') or {}).get('voucher'):
            found.append((i, r, wage_line_month(page, today) or wage_line_month(page, today, too_old=True)))
    if not found:
        return first, 0, pages
    at, best, _ym_ = found[0] if any(ym is None for _i, _r, ym in found) else \
        max(found, key=lambda f: (f[2], -f[0]))
    best['markers']['page'] = at + 1
    return best, at, pages


def deciding_page(ocr_text, today=None):
    """The text of the LATER page that decided a multi-page read (a voucher page), or None when page 1 decided."""
    _r, at, pages = _decide_pages(ocr_text, today)
    return pages[at] if at else None


def voucher_period(ocr_text, today=None) -> str:
    """#88 v2a: the pay period to serve for a salary slip read as a PAYMENT VOUCHER ("March 2026"): the month named in
    the deciding page's wage line (`wage_line_month`); '' for any other read, or when that line names no month with
    its year that makes sense on ``today`` (then the AI's period stays). Deterministic."""
    r, at, pages = _decide_pages(ocr_text, today)
    ym = wage_line_month(pages[at], today) if (r.get('markers') or {}).get('voucher') else None
    return f'{_MONTH_NAMES[ym[1] - 1]} {ym[0]}' if ym else ''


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


def _any_word(group, tn):
    """True when a label of statutory `group` (a `_STATUTORY_WORDS` key) appears in the normalised text
    `tn` as a whole word / phrase: letter edges, digits may touch it, known suffixes allowed (above)."""
    return bool(_STATUTORY_WORD_RE[group].search(tn))


def _count_groups(groups, tn):
    return sum(1 for g in groups for _ in [0] if _any_token(g, tn))


def score_family(ocr_text: str) -> dict:
    """The raw marker tallies for OCR text (transparent, for tests + calibration):
    ``{statutory, statutory_words, kwsp, wage, govt, singapore, gig, mykad, voucher, voucher_title,
    voucher_aid, voucher_deduction, voucher_wage_title}``. Pure.

    ``statutory_words`` (1.3.0, #85) counts the statutory groups as whole words, without LHDN; only the
    no-wage branch of `decide` reads it. It is not stored in the result's markers.

    ``kwsp`` is recorded SEPARATELY from the statutory count (owner, 2026-07-14): the payslip
    itself tells us whether an EPF statement can even exist. A slip with a KWSP deduction line means
    the earner contributes — ask for the statement. A slip we have READ that shows no KWSP line
    means he doesn't — asking would be another dead end. The count alone couldn't distinguish a
    KWSP line from a SOCSO one.
    """
    tn = _norm_fold_upper_alnum(ocr_text)
    return {
        'statutory': sum(1 for g in _STATUTORY.values() if _any_token(g, tn)),
        'statutory_words': sum(1 for g in _STATUTORY_WORDS if _any_word(g, tn)),
        'kwsp': _any_token(_STATUTORY['KWSP/EPF'], tn),
        'wage': sum(1 for g in _WAGE_LABELS if _any_token(g, tn)),
        'govt': (_any_token(_GOVT_FORMAT, tn) or bool(_GOVT_WORD.search(tn))
                 or (bool(_PENSION_ISSUER.search(tn)) and _any_token(_PENSION_STATEMENT, tn))),
        'singapore': _any_token(_SINGAPORE, tn),
        'gig': _any_token(_GIG, tn),
        'mykad': _any_token(_MYKAD, tn),
        'voucher': voucher_markers(tn),
        'voucher_title': bool(_VOUCHER_TITLE_RE.search(tn)),        # review round 2: stored on every read
        'voucher_aid': bool(_VOUCHER_TRUE_AID_RE.search(tn)),           # round 3 follow-up: TRUE aid words only
        'voucher_deduction': bool(_VOUCHER_DEDUCTION_RE.search(tn)),    # round 3 follow-up: loan / advance / claim
        'voucher_wage_title': voucher_wage_heading(ocr_text),           # round 3 follow-up: the HEADING only
    }


def salary_genuineness(ocr_text: str, today=None) -> dict:
    """Soft genuineness signal for a salary slip → ``{status, family, probability, reason,
    model_version}``. ``status`` ∈ {'genuine', 'suspect', 'not_salary'} (the canonical cap
    vocabulary); ``family`` names the recognised kind for the verdict/officer layer
    (private/govt/singapore/gig/informal/not_salary). Deterministic; never raises.
    1.5.0: a multi-page read (`PAGE_BREAK`) is decided page by page (`_decide_pages`); one page reads as 1.4.0.
    ``today`` (`wage_line_month`) can only change WHICH of several later voucher pages decides, never the status."""
    return _decide_pages(ocr_text, today)[0]


def decide(m: dict) -> dict:
    """The decision cascade over the marker tallies of `score_family` (pure). Split out (#85) for the
    re-score command. NB the stored markers do NOT carry `statutory_words`, so stored markers alone can
    not reproduce the no-wage branch of a fresh read — the command re-scores from stored OCR text."""
    stat, wage = m['statutory'], m['wage']

    def out(status, family, prob, reason):
        return {'status': status, 'family': family, 'probability': round(prob, 3),
                'reason': reason[:300], 'model_version': MODEL_VERSION,
                'markers': {'statutory': stat, 'wage': wage, 'kwsp': m['kwsp'],
                            'voucher_title': bool(m.get('voucher_title'))}}

    # Reject first: a MyKad in the slot (the #47 class) — it wins even over statutory words (a MyKad
    # photo beside a KWSP card is still an identity card, and the org was told it is still refused).
    if m['mykad'] and wage == 0:
        return out('not_salary', 'not_salary', 0.05, 'MyKad markers, no payslip fields — not a salary slip')

    # 1.4.0 review round 2: a voucher-titled AID / claim / loan / other payment document is never a payslip,
    # whatever its wage labels (an ELAUN on an aid voucher), unless it carries the statutory scaffold.
    # Review round 3 follow-up (owner): a TRUE aid / not-wages word is not_salary under ANY title, wage titles
    # included. DEDUCTION words alone (loan / advance / claim) under a wage title in the HEADING read informal,
    # returned HERE, so the document never reaches the govt / private / statutory branches below (a JANM or
    # GRED line in its text must not make it formal proof); `voucher_title` keeps the approval rule.
    if m.get('voucher_title') and m.get('statutory_words', 0) < 2:
        if m.get('voucher_aid'):
            return out('not_salary', 'not_salary', 0.10,
                       'payment voucher for aid, a claim, a loan or another non-wage payment — not a salary slip')
        if m.get('voucher_deduction'):
            if m.get('voucher_wage_title'):
                return out('suspect', 'informal', 0.45,
                           'salary voucher (wage title in the heading) with a loan / advance / claim deduction '
                           'line — informal slip, verify via the IC/EPF chain + amount')
            return out('not_salary', 'not_salary', 0.10,
                       'payment voucher for aid, a claim, a loan or another non-wage payment — not a salary slip')

    # 1.3.0 (#85): with NO wage label read, ≥2 statutory deductions — as WHOLE words — ARE the private
    # payslip (the 2026-07-09 rule); otherwise nothing reads like a payslip. A slip with wage labels
    # takes the branches below exactly as in 1.2.0 (substring statutory count).
    if wage == 0:
        words = m['statutory_words']
        if words >= 2:
            return out('genuine', 'private', min(0.95, 0.60 + 0.10 * words),
                       f'{words} statutory deductions (KWSP/SOCSO/EIS/PCB, whole words) and no wage label '
                       '— private payslip')
        if m.get('voucher'):     # 1.4.0 (#88 Part 2): a salary payment voucher — informal, never formal
            r = out('suspect', 'informal', 0.45,
                    'payment voucher naming the payee, a month and a wage paid, no payslip grammar — informal '
                    'slip, verify via the IC/EPF chain + amount')
            r['markers']['voucher'] = True
            return r
        return out('not_salary', 'not_salary', 0.10,
                   'no recognisable payslip fields (wage/deduction labels absent)')

    # Genuine families, in discriminator-strength order.
    if stat >= 2:
        return out('genuine', 'private', min(0.95, 0.60 + 0.10 * stat + 0.03 * wage),
                   f'{stat} statutory markers (KWSP/SOCSO/EIS/PCB) + {wage} wage labels — private payslip')
    if m['govt']:
        return out('genuine', 'govt', min(0.90, 0.70 + 0.03 * wage),
                   'JANM/civil-service e-Penyata Gaji (issuer + GRED)')
    if m['singapore']:
        return out('genuine', 'singapore', min(0.90, 0.68 + 0.03 * wage),
                   'Singapore payslip (CPF / Pte Ltd) — convert SGD→MYR')
    if m['gig']:
        return out('genuine', 'gig', 0.70,
                   'gig-platform earnings statement — treat as declared income')

    # Wage labels present but no statutory scaffold / issuer → informal. Low ceiling, never rejected.
    return out('suspect', 'informal', 0.50,
               f'{wage} wage labels but no statutory scaffold — informal slip, verify via the '
               'IC/EPF chain + amount')
