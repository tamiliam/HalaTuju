"""The wage word and its month on a payment voucher (`salary_voucher` holds the rule itself): the date before the wage word
or right below it (1.6.0), and the choice between it and the month after the word (`salary_voucher_after`). Part of the
salary signature model: any change here needs a `salary_doc.MODEL_VERSION` bump. Text only, no call of any kind."""
import re
from bisect import bisect_left, bisect_right

from django.utils import timezone

from .results_doc import _norm_fold_upper_alnum
from .salary_voucher_after import (_MONTH_LINK, _MONTH_NUM, _MONTH_WORDS, _NAMED_YM_RE, _NUMERIC_YM_RE, _PAY_RE,
                                   _WAGE_LINE_STOP, _YEAR, _YEAR_LIKE_AMOUNT_RE, _alt, _described, _months_after,
                                   _sane_pay_month, _words_re, _ym)

#: 1.6.0 (`_own_month_unread`, `_month_before`): the wage's own month written without a year, or beside a label.
_OWN_MONTH_RE = re.compile(r'\b(?:' + _alt(_MONTH_WORDS) + r'|(?:BULAN|MONTH|MONTH OF) (?:1[0-2]|0?[1-9])'
                           r'|(?:LAST|PREVIOUS) MONTH|BULAN (?:LEPAS|LALU))\b')
_LINKS_TO_END_RE = re.compile(r'(?: (?:BULAN|FOR|OF|BAGI|UNTUK|MONTH|THE|STAFF|KAKITANGAN|PEKERJA))*$')
_MONTH_GOES_ON_RE = re.compile(r'(?:(?:BULAN|FOR|OF|BAGI|UNTUK|MONTH|THE) )+(?:\d{1,2} ){0,2}' + _alt(_MONTH_WORDS)
                               + r'\b|(?:BULAN|MONTH|MONTH OF) \d|(?:\d{1,2} ){0,2}' + _alt(_MONTH_WORDS) + r'\b(?! '
                               + _YEAR + r')')
_LABELLED_MONTH_RE = re.compile(r'\b(?:BULAN|MONTH|MONTH OF|PERIOD|TEMPOH) (?:(?P<name>' + _alt(_MONTH_WORDS)
                                + r')\b|(?P<num>1[0-2]|0?[1-9]) ' + _YEAR + r'\b)')


# ── 1.6.0 (request #88 n88a): the wage word and its date, in either order ───────────────────────────────
# TWO paths, side by side:
#   * the DATE-AFTER path is 1.5.0's, word for word: `_VOUCHER_DESC` over the page for the description, and a month
#     after the wage word on its own line for the pay month. Whatever 1.5.0 accepted is accepted, with the same month,
#     also beside a word such as ACCOUNT, SERVICE or REPORT ("salary Account Clerk for March 2026", and "salary report
#     March 2026" too). The lists below are NEVER read on it.
#   * the DATE-FIRST path is new and narrow. Case 484's voucher prints "31 July 2026 SALARY": no cue word, the date
#     first. It is tried only for what 1.5.0 refused (the description) or gave no month (the month).
# The date-first path, read on the page's own lines (`_voucher_lines`):
#   * the date is right before the wage word on its line (only `_WAGE_FILLER` between), or wrapped onto the line(s)
#     right above. A date WITH A DAY on the line above joins only a line that is the wage word alone, or the other half
#     of the same date ("31 July" / "2026 SALARY"). The date may also be the line right below a line that is the wage
#     word alone, when an amount (or nothing) follows it ("Wages" / "5 July 2026" / "Petrol" is an account and an item);
#   * the wage word ends its line, or is followed by an amount, a month, or a short staff / link word (`_FOLLOW_RE`). So a
#     voucher title (SALARY VOUCHER; BAUCAR GAJI never has the date right before GAJI), "salary payroll software" and
#     "gaji caruman" never match;
#   * the date is not labelled, on its line or the line above, as a document, payment or signing date, a reference, a
#     contract's end, an account or a report (`_not_its_date`).
# A date WITH A DAY right after the wage word, on ONE line, is on this path too, named ("Salary 31 July 2026") or numeric
# ("GAJI 31/07/2026"): `_date_after`. 1.5.0 refuses it unless a cue word stands before it ("Being payment of salary 31 July
# 2026"), and a page 1.5.0 accepted (`_described`) keeps 1.5.0's month. On every other page all the rules below hold.
# To COUNT as a wage voucher is one question; which MONTH to serve is a stricter one (review round 2). A date-first month is
# served only when it is SURE, else none is, and the AI's period stays:
#   * the date has no day, or a day from `_MONTH_END_FROM` on: "5 August 2026 SALARY" is most likely the day July was paid;
#   * nothing says it may be another date: no date word or verb of paying before it (`_label_doubt`), no DATE column in a
#     heading above (`_date_heading`, `_date_column`). Under a DATE column the row's date cell may also be a full numeric
#     date after a cheque number, or on the line above or below the wage word: it counts, and no month is served (round 3);
#   * no other month stands on its line, the 3 lines below or the dates right above (`_other_month_near`), and no pay
#     period written anywhere on the page has another month (`_period_months`).
# Pages are RANKED (`wage_line_month(ranking=True)`) without the first two, so vouchers of 5 Aug and 5 Sep keep their order.
_DAY = r'(?:0?[1-9]|[12]\d|3[01])(?: ?(?:HB|ST|ND|RD|TH|HARIBULAN))?'
_DAYS = r'(?:' + _DAY + r' (?:(?:HINGGA|SEHINGGA|SAMPAI|TO|UNTIL) )?)'
_NAME = _alt(_MONTH_WORDS)
_LINKS = r'(?:BULAN|FOR|OF|BAGI|UNTUK|MONTH|THE|TO|KEPADA)'
_STAFF = r'(?:STAFF|KAKITANGAN|PEKERJA|WORKERS?|EMPLOYEES?|BULANAN|MONTHLY|PAYMENT|BAYARAN|WAGES|SALARY|GAJI|UPAH)'
#: What may stand between the date and the wage word.
_WAGE_FILLER = r'(?:MONTHLY|STAFF|BULANAN|BAYARAN|PEMBAYARAN|PAYMENT OF|PAYMENT FOR)'
_FILLER_ONLY_RE = re.compile(r' (?:' + _WAGE_FILLER + r' ){0,2}')
_FILLER_END_RE = re.compile(r'(?:(?:^| )' + _WAGE_FILLER + r'){1,2}$')
#: A date on one line: a NAMED month and its year, with or without its day; or a numeric MM YYYY that starts the line or
#: follows BULAN / MONTH (OF) / FOR / BAGI / UNTUK, so a reference ("PV-07/2026", "SB/07/2026") is never one. A full
#: numeric date ("31/07/2026 GAJI", day first) stands in the same places, with its signs on the raw line (`_FULL_DATE_RE`),
#: also as the end of a range ("1/7/2026 - 31/7/2026 GAJI") or after a row number ("1 31/07/2026 GAJI").
_FULL_NUM = (r'(?:(?:\d{1,2} \d{1,2} ' + _YEAR + r'(?: (?:HINGGA|SEHINGGA|SAMPAI|TO|UNTIL))?|\d{1,2}) )?'
             r'(?P<nday>0?[1-9]|[12]\d|3[01]) ')
_DATE_RE = re.compile(r'\b(?:(?P<day>' + _DAY + r') )?(?P<name>' + _NAME + r') (?P<y1>' + _YEAR + r')\b'
                      r'|(?:^|\b(?:BULAN|MONTH|MONTH OF|FOR|BAGI|UNTUK) )(?:' + _FULL_NUM + r')?'
                      r'(?P<num>1[0-2]|0?[1-9]) (?P<y2>' + _YEAR + r')\b')
_FULL_AFTER_RE = re.compile(r' (?:(?:BULAN|MONTH|FOR|BAGI|UNTUK) )?' + _FULL_NUM + r'(?P<num>1[0-2]|0?[1-9]) (?P<y2>'
                            + _YEAR + r')\b')
#: The same over the wrapped lines (joined by a line feed). A numeric month and its year are never on two lines: "1" over
#: "2026 SALARY" is a row number.
_WRAPPED_DATE_RE = re.compile(r'(?:\b(?P<day>' + _DAY + r')[ \n])?\b(?P<name>' + _NAME + r')[ \n](?P<y1>' + _YEAR + r')$'
                              r'|(?:^|\n)(?P<num>1[0-2]|0?[1-9]) (?P<y2>' + _YEAR + r')$')
_DAY_RE = re.compile(_DAY)
#: One line that is only a date, or a part of one.
_DATE_PART_RE = re.compile(r'(?:' + _DAY + r')?(?:(?:^| )' + _NAME + r')?(?:(?:^| )' + _YEAR + r')?')
_DATE_LINE_RE = re.compile(r'(?:' + _DAY + r' )?(' + _NAME + r') (' + _YEAR + r')')
#: A one-digit month that starts a line needs its sign on the raw line: "1. 2026 SALARY" is a row number.
_SIGNED_MONTH_RE = re.compile(r'\W*\d\s*[/-]\s*' + _YEAR)
#: A full numeric date as it is written: the same sign twice, and no reference glued to it ("PV-31/07/2026").
_FULL_DATE_RE = re.compile(r'(?:(?<![\w/.-])|(?<=(?:19|20)\d\d-))(?P<d>\d{1,2})\s*(?P<s>[/.-])\s*(?P<m>\d{1,2})\s*(?P=s)\s*'
                           r'(?P<y>' + _YEAR + r')(?!\d)')
#: "31/07/26": its year is written in full before the page is read.
_SHORT_YEAR_RE = re.compile(r'(?<![\w/.-])((?:0?[1-9]|[12]\d|3[01])([/.-])(?:0?[1-9]|1[0-2])\2)(\d\d)(?![\w/-]|\.\d)')
#: The months of a line, for `_other_month_near`: named, with or without a year, and numeric MM/YYYY or MM/YY.
_ANY_NAMED_RE = re.compile(r'\b(?:(?P<d>' + _DAY + r') )?(?P<m>' + _NAME + r')\b(?: (?P<y>' + _YEAR + r')\b)?')
_ANY_NUMERIC_RE = re.compile(r'(?<![\w/.,-])(?P<m>1[0-2]|0?[1-9])(?:\s*[/.-]\s*(?P<y>' + _YEAR + r')(?!\d)'
                             r'|/(?P<yy>\d\d)(?![\w/.,-]))')
#: The short ways to write a period or a month, on the raw line: "1-31/7/2026", "1/7/26-31/7/26", "1/7-31/7"; "07-26".
_D, _M, _Y2 = r'(?:[12]\d|3[01]|0?[1-9])', r'(?:1[0-2]|0?[1-9])', r'(?:(?:19|20)\d\d|\d\d)'
_SHORT_RANGE_RE = re.compile(
    r'(?<![\w/.,-])' + _D + r'(?:\s?hb)?(?:(?P<s>[/.-])(?P<m1>' + _M + r')(?:(?P=s)(?P<y1>' + _Y2 + r'))?)?'
    r'\s?(?:[-\u2010-\u2014\u2212~]|\b(?:to|until|till|hingga|sehingga|sampai)\b)\s?'
    + _D + r'(?:\s?hb)?(?P<t>[/.-])(?P<m2>' + _M + r')(?:(?P=t)(?P<y2>' + _Y2 + r'))?(?![\w/-]|[.,]\d)', re.I)
_DASH_MONTH_RE = re.compile(r'(?<![\w/.,-])(?P<m>' + _M + r')\s?-\s?(?P<y>\d\d)(?![\w/-]|[.,]\d)(?!\s?(?:hb\s?)?' + _NAME
                            + r')', re.I)
#: A line that holds only a month or a period (for the line above), and a labelled period (read on the raw line).
_MONTH_ONLY_RE = re.compile(r'(?:(?:' + _DAY + r'|' + _NAME + r'|' + _YEAR + r'|\d\d|BULAN|MONTH|PERIOD|TEMPOH|FOR|OF|THE|BAGI|UNTUK'
                            r'|TO|UNTIL|TILL|HINGGA|SEHINGGA|SAMPAI)(?: |$))+')
_PERIOD_RE = re.compile(r'\b(?:period|tempoh|bulan|month)\b(?:\W{1,3}(?:of|from|dari|gaji|salary|bayaran|pay|for|bagi|untuk)\b)*', re.I)
_MONTH_END_FROM = 16
_DATE_WORDS = r'(?:DATE|DATED|DTE|TARIKH|TKH|TRKH|TKHL)'
_DATE_WORD_RE = re.compile(r'\b' + _DATE_WORDS + r'\b')
_COLUMN_WORD_RE = re.compile(r'\b(?:PARTICULARS?|DESCRIPTIONS?|DETAILS?|BUTIR|BUTIRAN|PERKARA|KETERANGAN|AMOUNT|AMT|JUMLAH|AMAUN'
                             r'|BAYARAN|ITEMS?|ACCOUNT|DEBIT|CREDIT|BALANCE|RM|CHQ|PURPOSE|TUJUAN|REMARKS?|CATATAN|VALUE|NILAI'
                             r'|HARGA|PRICE|TOTAL)\b')
#: Words of the voucher's own form, not of its table, and a line that is only a reference label (`_date_column`).
_FORM_WORD_RE = re.compile(r'\b(?:PAY TO|PAID|PAYEE|KEPADA|NAME|NAMA|VOUCHER|BAUCAR|BAUCER|COMPANY|SDN|BHD|ENTERPRISE|ADDRESS|ALAMAT'
                           r'|RINGGIT|SIGNATURE|TANDATANGAN|RECEIVED|APPROVED|PREPARED|CHECKED|DITERIMA|DILULUSKAN|DISEDIAKAN'
                           r'|DISEMAK)\b')
_REF_LINE_RE = re.compile(r'(?:[A-Z]+ ){0,2}(?:NO|NOMBOR|NUMBER|REF|RUJUKAN|PV)')
#: "20/08/2026" as the cell before the wage word, with any cheque number or reference before it.
_DATE_CELL_RE = re.compile(r'(?:^| )(?P<nday>0?[1-9]|[12]\d|3[01]) (?P<num>1[0-2]|0?[1-9]) (?P<y2>' + _YEAR + r')$')
#: How far the date-first path reads on one line, on each side of the wage word (a bound on the work, M3).
_REACH = 120
#: Words that make it something other than a wage paid. Date-first path only.
_NOT_WAGE = ['REPORT', 'REPORTS', 'LAPORAN', 'PROCESSING', 'PEMPROSESAN', 'FEE', 'FEES', 'YURAN', 'SURVEY', 'TINJAUAN',
             'INCREMENT', 'KENAIKAN', 'DEDUCTION', 'DEDUCTIONS', 'POTONGAN', 'CERTIFICATE', 'SIJIL', 'SOFTWARE',
             'PERISIAN', 'SISTEM', 'VERIFICATION', 'LETTER', 'SURAT', 'CONSULTANCY', 'REVIEW', 'AUDIT', 'TAX', 'CUKAI',
             'CHARGE', 'CHARGES', 'CAJ', 'OVERPAYMENT', 'RECOVERY', 'CARUMAN', 'CONTRIBUTION', 'CONTRIBUTIONS',
             'PAYROLL', 'BOOKS', 'BUKU', 'VOUCHER', 'VOUCHERS', 'BAUCAR', 'BAUCER', 'STATEMENT', 'PENYATA',
             'INSURANCE', 'INSURANS', 'PRINTING', 'BORANG']
_ACCOUNT_LABEL = ['ACCOUNT', 'ACC', 'AKAUN', 'KOD', 'CODE', 'LEDGER', 'LEJAR']
_NOT_WAGE_RE = _words_re(_NOT_WAGE)
#: Such a word, an account label or a voucher title right before the wage word or its date ("Audit fee for July 2026 salary").
_NOT_WAGE_LEFT_RE = re.compile(r'\b' + _alt(_NOT_WAGE + _ACCOUNT_LABEL) + r'(?: (?:FOR|BAGI|UNTUK|OF|BULAN|NAME))*$')
#: The short names of the refused kinds and of the statutory payments, read only on the date's or wage word's OWN line: an
#: "EPF" or "Less EPF" beside or above a wage refuses nothing.
_SHORT_KIND_LEFT_RE = re.compile(
    r'(?:\b(?:ADV|ADVANCES|ADVANS|WANG MUKA|DUIT MUKA|PINJAM|DEPOSITS?|CENGKERAM|SAGUHATI|HUTANG|OT|COMM|REIMB)|(?<!\bLESS )(?<!\bTOLAK )(?<!\bAFTER )'
    r'(?<!\bSELEPAS )(?<!\bNET OF )\b(?:EPF|KWSP|SOCSO|PERKESO|EIS|SIP|PCB))'
    r'(?: (?:FOR|BAGI|UNTUK|OF|ON|THE|MONTH|BULAN|PAYMENT|BAYARAN|PAID|STAFF|PEKERJA))*$')
#: "50% ADV" on the next line, on the raw line: the per cent sign keeps "2 Deposit", the voucher's next item, out.
_PER_CENT_RE = re.compile(r'\W*\d{1,3}(?:\.\d+)?\s*%\s*')
_TITLE_ABOVE_RE = re.compile(r'\b(?:VOUCHER|BAUCAR|BAUCER)(?: (?:BAYARAN|PEMBAYARAN|TUNAI))?$')
#: What may follow the wage word. ``more``: after a link word or a month; it may not hold a `_NOT_WAGE` word before an RM.
_FOLLOW_RE = re.compile(r'(?: ' + _STAFF + r')*(?:$| RM(?:\d|\b)| \d+(?: \d{3})* \d{2}\b|(?: \d+)+$'
                        r'|(?P<more> (?:' + _LINKS + r'|' + _DAYS + r'{0,2}' + _NAME + r')\b.*))')
_NEXT_LINE_NOT_RE = re.compile(r'(?:REPORT|PROCESSING|FEES?|SURVEY|SOFTWARE|AUDIT|PAYROLL|OVERPAYMENT|RECOVERY|INCREMENT'
                               r'|VOUCHERS?(?! (?:NO|DATE)\b)|CARUMAN|ADV|DEPOSIT|LETTER|CERTIFICATE|REVIEW|SAGUHATI|TAX'
                               r'|CUKAI)\b')
_AMOUNT_LINE_RE = re.compile(r'RM(?:\d|\b)|\d|(?:TOTAL|JUMLAH|AMOUNT|AMAUN)\b')
#: The same short names right after the wage word, its link words and its date ("SALARY 31 JULY 2026 FOR EPF").
_SHORT_KIND_RIGHT_RE = re.compile(r'(?: (?:' + _LINKS + r'|' + _NAME + r'|' + _DAY + r'|' + _YEAR + r'))*'
                                  r' (?:ADV|ADVANCES|ADVANS|WANG MUKA|DUIT MUKA|PINJAM|DEPOSITS?|CENGKERAM|SAGUHATI|HUTANG|OT'
                                  r'|COMM|REIMB|EPF|KWSP|SOCSO|PERKESO|EIS|SIP|PCB)\b')
#: A named date with its day right after the wage word; of a range ("1 July 2026 - 31 July 2026", "1-31 July 2026") the end.
_DAY_AFTER_RE = re.compile(r' (?:' + _alt(_MONTH_LINK) + r' )?(?:' + _DAY + r' (?P<from>' + _NAME + r') (?:(?P<y0>' + _YEAR + r') )?'
                           r'(?:(?:HINGGA|SEHINGGA|SAMPAI|TO|UNTIL) )?)?' + _DAYS + r'?(?P<day>' + _DAY + r') (?P<name>'
                           + _NAME + r') (?P<y1>' + _YEAR + r')\b')
#: The date before the wage word is NOT its month when one of these labels it.
_EVENT = (r'PAYMENT|BAYARAN|PEMBAYARAN|VOUCHER|BAUCAR|BAUCER|ISSUED?|PAID|RECEIVED|TERIMA|DITERIMA|DOCUMENT|DOKUMEN|PRINTED'
          r'|CETAK|DICETAK|DUE|CHEQUE|CEK|TRANSFER|TRANSAKSI|TRANSACTION|KELUARAN|DIKELUARKAN|KREDIT|CREDIT|POSTING'
          r'|ENTRY|ENTRI|PV|SLIP')
_DATE_HEAD_RE = re.compile(r'\b(?:TARIKH|DATE|DATED|PAY ?DATE|PADA|ON)(?: (?:OF|' + _EVENT + r'))*$')
_NAMES_THE_MONTH_RE = re.compile(r'\b(?:FOR|BAGI|UNTUK|BULAN|MONTH|MONTH OF)$')
_EVENT_RE = re.compile(r'\b(?:RECEIVED|DITERIMA|TERIMA|PAID|DIBAYAR|BAYAR|CREDITED|DIKREDITKAN|ISSUED|DIKELUARKAN|APPROVED'
                       r'|DILULUSKAN|PREPARED|DISEDIAKAN|SIGNED|PRINTED|DICETAK|CHECKED|DISEMAK|VERIFIED|DISAHKAN|HIRED)'
                       r'(?! (?:TO|KEPADA|FROM|DARIPADA)\b)(?: [A-Z]+){0,3}$')
#: The same for the month only, and wider: any English or Malay word for what was done that day ("Banked in", "Posted",
#: "Dimasukkan pada"). Names and company words that end in ED are left out.
_DONE_RE = re.compile(
    r'\b(?:[A-Z]{2,}(?<!AM)(?<!HM)(?<!MM)(?<!SY)(?<!LIMIT)(?<!UNIT)ED|DI(?:MASUK|PINDAH|POS|KELUAR|DEPOSIT|REKOD|SAH|HANTAR|TUNAI'
    r'|PROSES|BANK|SERAH|JELAS|KREDIT|BAYAR|TERIMA)[A-Z]*)'
    r'(?: (?:IN|ON|BY|OUT|INTO|VIA|AT|DATE|PADA|OLEH|KE|DALAM|MELALUI)(?: [A-Z]+){0,3})?$')
#: A date word with no year after it, so its date may be the one that follows.
_OPEN_DATE_RE = re.compile(_DATE_WORD_RE.pattern + r'(?!.*\b' + _YEAR + r'\b)')
#: A date word with what it dates ("Date of payment", "Tarikh Baucar", "Date (DD/MM/YYYY)"): taken off a heading.
_DATE_LABEL_RE = re.compile(r'(?:\b(?:' + _EVENT + r') )?\b' + _DATE_WORDS + r'\b(?: (?:OF|' + _EVENT
                            + r'|DD MM YY(?:YY)?|HH BB TTTT)\b)*')
_REFERENCE_RE = re.compile(r'\b(?:NO|NOMBOR|REF|REFERENCE|RUJUKAN|PV|VOUCHER|BAUCAR|BAUCER|CHEQUE|CEK|DUE|FROM|MULAI|SEJAK'
                           r'|SINCE|EFFECTIVE|COMMENCING|AS AT)$')
#: One line that is only table headings; with a DATE heading, the date of the first row is the document's, not the wage's.
_TABLE_HEAD_RE = re.compile(r'(?:(?:DATE|TARIKH|NO|BIL|ITEM|PARTICULARS?|DESCRIPTIONS?|DETAILS?|BUTIR|BUTIRAN|PERKARA'
                            r'|KETERANGAN|AMOUNT|AMT|JUMLAH|AMAUN|TOTAL|RM|REF|REFERENCE|RUJUKAN|CHEQUE|CEK|ACC|TYPE)(?: |$))+')
_PAYMENT_DAY_RE = re.compile(r'\b(?:PAYMENT|BAYARAN|PEMBAYARAN)$')          # only before a date with a day: a payment date
_CONTRACT_RE = re.compile(
    r'\b(?:KONTRAK|CONTRACT|PERJANJIAN|AGREEMENT|TAMAT|EXPIRES?|EXPIRY|VALID|SAH)'
    r'(?:$|(?: [A-Z]+){0,2}(?: (?:' + _DAY + r' )?' + _NAME + r' ' + _YEAR + r')?(?: (?:HINGGA|SEHINGGA|SAMPAI|UNTIL|TILL'
    r'|TO))$|(?: [A-Z]+){0,2} (?:' + _DAY + r' )?' + _NAME + r' ' + _YEAR + r'$)|\b(?:ENDS?|ENDED|ENDING|BERAKHIR|LUPUT)$')


def _voucher_lines(text):
    """``[(raw line, normalised line)]`` of a page, blank lines left out; an amount shaped like a year is zeroed first
    (v5a, `_YEAR_LIKE_AMOUNT_RE`), and a full numeric date gets its whole year (`_SHORT_YEAR_RE`). Pure."""
    raws = (_SHORT_YEAR_RE.sub(r'\g<1>20\3', _YEAR_LIKE_AMOUNT_RE.sub(lambda m: re.sub(r'\d', '0', m.group()), r))
            for r in (text or '').splitlines())
    return [(raw, ln) for raw, ln in ((r, _norm_fold_upper_alnum(r)) for r in raws) if ln]


def _left_of(line, at):
    """The whole words of ``line`` right before ``at``, at most `_REACH` characters of them. Pure."""
    left = line[max(0, at - _REACH):at]
    return (left.partition(' ')[2] if at > _REACH else left).strip()


def _not_its_date(left, has_day):
    """Does the text before a date (its own line, or the line above) label it as something else's date? Pure."""
    if _DATE_HEAD_RE.search(left) or _REFERENCE_RE.search(left) or _CONTRACT_RE.search(left) \
            or _NOT_WAGE_LEFT_RE.search(left) or (has_day and _PAYMENT_DAY_RE.search(left)):
        return True
    return bool(_EVENT_RE.search(left)) and not _NAMES_THE_MONTH_RE.search(left)


def _not_wage_left(left):
    """Is what is paid, named right before the wage word or its date, something else ("Audit fee for", "Adv for")? Pure."""
    return bool(_NOT_WAGE_LEFT_RE.search(left) or (_SHORT_KIND_LEFT_RE.search(left) and not _PAY_RE.search(left)))


def _date_heading(rows, i):
    """Do the heading lines right above line ``i`` hold a DATE column ("DATE | PARTICULARS | AMOUNT")? For the month only,
    never to refuse. Pure."""
    for _raw, line in reversed(rows[max(0, i - 6):i]):
        if len(line) > _REACH or not _TABLE_HEAD_RE.fullmatch(line):
            return False
        if re.search(r'\b(?:DATE|TARIKH)\b', line):
            return True
    return False


def _heads(rows, i):
    """The 12 lines above line ``i``; one with a digit, or too long for a heading, is ''. Pure."""
    return ['' if re.search(r'\d', ln) or len(ln) > _REACH else ln for _raw, ln in rows[max(0, i - 12):i]]


def _date_column(rows, i):
    """Is line ``i`` a row of a table with a DATE column? A date word is a column's when a column word is beside it, on its
    line or the next, or when two more cells are, whatever they are called; a word of the voucher's form ("Pay to"), a
    colon, or a date word alone with its own date makes it a label. Pure."""
    heads = _heads(rows, i)
    for k, line in enumerate(heads):
        if not _DATE_WORD_RE.search(line):
            continue
        rest = _DATE_LABEL_RE.sub(' ', line).strip()
        run = heads[k + 1:heads.index('', k + 1) if '' in heads[k + 1:] else None]
        if any(_COLUMN_WORD_RE.search(cell) for cell in [rest] + heads[max(0, k - 1):k] + run[:1]):
            return True
        cells = rest.split() if ' ' in rest else [c for c in heads[max(0, k - 1):k] + run if c and not _REF_LINE_RE.fullmatch(c)
                                                  and not _FORM_WORD_RE.search(c)]
        if len(cells) > 1 and not rows[max(0, i - 12) + k][0].rstrip().endswith(':') \
                and not _FORM_WORD_RE.search(' / '.join([rest] + run)):
            return True
    return False


def _date_ym(m):
    name = m.groupdict().get('name')
    return (int(m['y1']), _MONTH_NUM[name[:3]]) if name else (int(m['y2']), int(m['num']))


def _above(rows, i):
    return _left_of(rows[i - 1][1], len(rows[i - 1][1])) if i else ''


def _at_month_end(day):
    """Is a date with this day text ('' or None: no day) the month's own, not the day it was paid? Pure."""
    return not day or int(re.match(r'\d+', day).group()) >= _MONTH_END_FROM


def _label_doubt(text):
    """May this text right before a date be its label: a date word with no date of its own, or what was done that day? Pure."""
    return bool(_OPEN_DATE_RE.search(text) or _DONE_RE.search(text))


def _doubtful_column(rows, i):
    """Is there a DATE column in a heading of the 12 lines above, in the widest reading? For a date with a day. Pure."""
    heads = _heads(rows, i)
    return any(_DATE_WORD_RE.search(ln) and _COLUMN_WORD_RE.search(' '.join(heads[max(0, k - 1):k + 2]))
               for k, ln in enumerate(heads)) or _date_column(rows, i)


def _doubtful_above(rows, i, has_day):
    """May the date that starts line ``i`` be another date than the wage's: a label or a date word right above it, or a DATE
    column? For the month only, never to refuse. Pure."""
    above = _above(rows, i)
    return _not_its_date(above, has_day) or _label_doubt(above) or _date_heading(rows, i) \
        or (has_day and _doubtful_column(rows, i))


def _months_written(raw, line):
    """The months a line names, however short: ``[(text before, has a day, year or None, month, part of a range)]``, ``raw``
    with single spaces. Pure."""
    hits = [(line[:m.start()].strip(), bool(m['d']), m['y'], _MONTH_NUM[m['m'][:3]], bool(re.search(r'\d(?: TO| HINGGA)? $',
             line[:m.start()]) and m['d'])) for m in _ANY_NAMED_RE.finditer(line)]
    found = [(m, True, m['y'], m['m'], False) for m in _FULL_DATE_RE.finditer(raw)]
    found += [(m, False, m['y'] or m['yy'], m['m'], False) for m in _ANY_NUMERIC_RE.finditer(raw)]
    for m in _SHORT_RANGE_RE.finditer(raw):
        if m['y2'] or (m['m1'] and m['s'] == m['t'] == '/'):                # "1-31/7" may be anything
            found += [(m, True, year or m['y2'], month, True) for month, year in ((m['m1'], m['y1']), (m['m2'], m['y2'])) if month]
    return hits + [(_norm_fold_upper_alnum(raw[:m.start()]), day, '20' + y if y and len(y) == 2 else y, int(month), ranged)
                   for m, day, y, month, ranged in found]


def _other_month_near(rows, i, months):
    """Does line ``i``, one of the 3 lines below, or a line of only a month or a period right above, name a month that is not
    in ``months`` (the page's own wage dates), and that no label gives to another date ("Approved by 5/8/2026")? A very
    long line is not looked through: yes. Pure."""
    def other(at, above):
        raw, line = ' '.join(rows[at][0].split())[:2 * _REACH], rows[at][1][:2 * _REACH]
        hits = _months_written(raw, line)
        if above and len(hits) == 1 and hits[0][1] and not hits[0][4]:
            return False                                                    # "05/08/2026" alone: a date cell, not a month
        hits += [(_norm_fold_upper_alnum(raw[:m.start()]), False, '20' + m['y'], int(m['m']), False)
                 for m in _DASH_MONTH_RE.finditer(raw) if any(abs(2000 + int(m['y']) - yy) < 2 for yy, _mm in months)]
        return any(not any(month == mm and (not year or int(year) == yy) for yy, mm in months)
                   and not _not_its_date(left or (_above(rows, at) if at != i else ''), has_day)
                   for left, has_day, year, month, _ranged in hits)
    if len(rows[i][1]) > 2 * _REACH or any(other(at, False) for at in range(i, min(len(rows), i + 4))):
        return True
    for at in range(i - 1, max(-1, i - 4), -1):
        if len(rows[at][1]) > _REACH or not _MONTH_ONLY_RE.fullmatch(rows[at][1]):
            return False
        if other(at, True):
            return True
    return False


def _period_months(rows):
    """The months of the pay periods the page labels with their days ("Period: 01/07/2026 - 31/07/2026", "Tempoh 1-31 Julai
    2026"), at most `_RANGE_MAX_SPAN` months long, so a contract's term is not one. Pure."""
    from ..income_engine.utilities import _RANGE_MAX_SPAN     # TD-807: the house rule's cap, one home
    found = set()
    for raw, _line in rows:
        for m in _PERIOD_RE.finditer(raw):
            tail = ' '.join(raw[m.end():m.end() + 60].split()).lstrip(' :.-(')
            hits = [h for h in _months_written(tail, _norm_fold_upper_alnum(tail)) if h[1] and h[2]
                    and not re.search(r'[A-Z]{4}', re.sub(_NAME + '|HINGGA|SAMPAI|UNTIL', '', h[0]))]
            spans = sorted(int(h[2]) * 12 + h[3] for h in hits)
            if spans and (len(hits) > 1 or hits[0][4]) and spans[-1] - spans[0] <= _RANGE_MAX_SPAN:
                found |= {h[3] for h in hits}
    return found


def _row_number(m, raw):
    """"1. 2026 SALARY": a one-digit number that starts the line, with no / or - before the year. Pure."""
    return bool(m['num']) and len(m['num']) == 1 and m.group().strip()[0].isdigit() and not _SIGNED_MONTH_RE.match(raw)


def _date_before(rows, i, start, dates, ends, written):
    """``((year, month), sure)`` of the date right before the wage word at ``start`` of line ``i``, or None (the rule above).
    ``dates``: the line's `_DATE_RE` matches, ``ends`` where each ends, ``written`` its full numeric dates. Pure."""
    raw, line = rows[i]
    at = bisect_right(ends, start) - 1
    if at >= 0 and start - ends[at] <= _REACH and _FILLER_ONLY_RE.fullmatch(line, ends[at], start):
        m = dates[at]
        left = _left_of(line, m.start())
        unsigned = (m['nday'], m['num'], m['y2']) not in written if m['nday'] else _row_number(m, raw)  # "1 07/2026 SALARY"
        day = m['day'] or m['nday']
        if unsigned or _not_its_date(left, bool(day)) or _not_wage_left(left):
            return None
        if not left and i and _DATE_HEAD_RE.search(_above(rows, i)) and not _date_column(rows, i):
            return None                                                 # "Tarikh" / "5 Ogos 2026 Gaji"
        doubt = _label_doubt(left) or (bool(day) and _doubtful_column(rows, i)) if left else \
            _doubtful_above(rows, i, bool(day))
        return _date_ym(m), _at_month_end(day) and not doubt
    if start > _REACH:
        return None
    head = _FILLER_END_RE.sub('', line[:start].strip())                 # "2026", "", or "STAFF" taken off
    cell = _date_cell(rows, i if head else i - 1, head)
    if cell or not _DATE_PART_RE.fullmatch(head):
        return cell
    joined, top, m = head, i, None
    while not m and top and i - top < 2 and len(rows[top - 1][1]) <= _REACH and _DATE_PART_RE.fullmatch(rows[top - 1][1]):
        top -= 1
        joined = f'{rows[top][1]}\n{joined}'.strip()
        m = _WRAPPED_DATE_RE.search(joined)
    if not m or _row_number(m, rows[top][0]):
        return None
    day = m['day']
    if m['name'] and not day and top and _DAY_RE.fullmatch(rows[top - 1][1]):
        top, day = top - 1, rows[top - 1][1]                            # "31" / "Julai 2026" / "GAJI"
    if day and not head and not _PAY_RE.fullmatch(line) and not _date_column(rows, top):
        return None                                                     # "5 August 2026" / "Staff salary": a date cell
    if top and _not_its_date(_above(rows, top), bool(day)) \
            and not (_DATE_WORD_RE.search(_above(rows, top)) and _date_column(rows, top)):
        return None                                                     # "Tarikh Baucar" / "5 Ogos 2026" / "Gaji"
    return _date_ym(m), _at_month_end(day) and not _doubtful_above(rows, top, bool(day))


def _date_cell(rows, i, text=''):
    """``((year, month), False)`` of the full numeric date that ends ``text`` (line ``i`` up to the wage word, or '': all of line
    ``i``) when it is the DATE cell of a table row ("000123 | 31/07/2026 | SALARY"), or None. Never a sure month. Pure."""
    text = text or (rows[i][1] if i >= 0 else '')
    m = _DATE_CELL_RE.search(text) if len(text) <= _REACH else None
    if not m or (m['nday'], m['num'], m['y2']) not in {(d['d'], d['m'], d['y']) for d in _FULL_DATE_RE.finditer(rows[i][0])}:
        return None
    left = text[:m.start()].strip()
    return None if _not_its_date(left, True) or _not_wage_left(left) or not _date_column(rows, i) else (_date_ym(m), False)


def _date_below(rows, i):
    """``((year, month), sure)`` of the date-only line right below line ``i``, when line ``i`` is the wage word alone and an
    amount (or nothing) follows the date; or None. Pure."""
    if i + 1 >= len(rows) or not _PAY_RE.fullmatch(rows[i][1]) \
            or (i + 2 < len(rows) and not _AMOUNT_LINE_RE.match(rows[i + 2][1])):
        return None
    m = _DATE_LINE_RE.fullmatch(rows[i + 1][1])
    if not m:
        return _date_cell(rows, i + 1) if _DATE_CELL_RE.match(rows[i + 1][1]) else None
    if _NOT_WAGE_LEFT_RE.search(_above(rows, i)) or _TITLE_ABOVE_RE.search(_above(rows, i)):
        return None
    day = re.match(r'\d*', m.group()).group()
    return _ym(m), _at_month_end(day) and not _doubtful_above(rows, i, bool(day))


def _date_after(rows, i, pay, written):
    """``((year, month), sure)`` of the date with a day right after the wage word ("GAJI 31/07/2026", "Salary 31 July 2026",
    "Salary 1/7/2026 - 31/7/2026": the end); None when there is none; False when there is one and what stands round it says
    that it is no wage paid, which refuses this wage word. ``written``: see `_date_before`. Pure."""
    line = rows[i][1]
    m = _FULL_AFTER_RE.match(line, pay.end()) if written else None
    if not m or (m['nday'], m['num'], m['y2']) not in written:
        m = _DAY_AFTER_RE.match(line, pay.end())
    if not m:
        return None
    left = _left_of(line, pay.start())
    if not _follow_ok(rows, i, m.end()) or _not_wage_left(left) or (not left and _TITLE_ABOVE_RE.search(_above(rows, i))):
        return False
    return _date_ym(m), _at_month_end(m.groupdict().get('day') or m.groupdict().get('nday')) \
        and not _doubtful_above(rows, i, True)


def _range_starts(line):
    """The first month of each two-month period right after a wage word of ``line`` ("Salary 26 June - 25 July 2026"), at most
    `_RANGE_MAX_SPAN` months long: part of the read date, not another month. Pure."""
    from ..income_engine.utilities import _RANGE_MAX_SPAN     # TD-807: the house rule's cap, one home
    found = set()
    for m in (_DAY_AFTER_RE.match(line, pay.end()) for pay in _PAY_RE.finditer(line)):
        if m and m['from']:
            (year, month), first = _date_ym(m), _MONTH_NUM[m['from'][:3]]
            start = int(m['y0'] or year - (first > month))
            if 0 <= (year - start) * 12 + month - first <= _RANGE_MAX_SPAN:
                found.add((start, first))
    return found


def _follow_ok(rows, i, end):
    """Does what follows the wage word, which ends at ``end`` of line ``i``, leave it a wage paid? Pure."""
    line = rows[i][1]
    m = _FOLLOW_RE.match(line, end, min(len(line), end + _REACH))
    if not m or (m['more'] and (_NOT_WAGE_RE.search(m['more'].split(' RM', 1)[0]) or _SHORT_KIND_RIGHT_RE.match(m['more']))):
        return False
    if end < len(line) or i + 1 >= len(rows):
        return True
    per_cent = _PER_CENT_RE.match(rows[i + 1][0])
    return not _NEXT_LINE_NOT_RE.match(_norm_fold_upper_alnum(rows[i + 1][0][per_cent.end():]) if per_cent else rows[i + 1][1])


def _date_first(rows):
    """Yields ``(line, date before, date after or below)`` for each wage word of a page that has one of them on the date-first
    path (the rule above), each date ``((year, month), sure)`` or None. Pure."""
    for i, (raw, line) in enumerate(rows):
        dates = None
        for pay in _PAY_RE.finditer(line):
            if dates is None:
                dates = list(_DATE_RE.finditer(line))
                ends = [m.end() for m in dates]
                written = {(m['d'], m['m'], m['y']) for m in _FULL_DATE_RE.finditer(raw)}
            before = _date_before(rows, i, pay.start(), dates, ends, written)
            after = _date_after(rows, i, pay, written)
            below = _date_below(rows, i)
            if after or (after is None and (before or below) and _follow_ok(rows, i, pay.end())):
                yield i, before, after or below


def _own_month_unread(rows, read):
    """Is a wage word of the page followed by its own month, and that month is not in ``read`` (the months of the dates the
    date-first path found): it has no year, another month, or stands alone on the next line? Then no date may stand in for
    it: "5 Ogos 2026 Gaji bulan Julai". Pure."""
    for i, (_raw, line) in enumerate(rows):
        pays = list(_PAY_RE.finditer(line))
        if not pays:
            continue
        stops = [m.start() for m in _WAGE_LINE_STOP.finditer(line)] + [len(line)]
        months = [m.start() for m in _OWN_MONTH_RE.finditer(line)] + [len(line) + 1]
        for pay in pays:
            dated = _DAY_AFTER_RE.match(line, pay.end())                 # its own date: a month past it is the question
            if dated and _date_ym(dated) not in read:
                return True
            end = dated.end() if dated else pay.end()
            own, stop = months[bisect_left(months, end)], stops[bisect_left(stops, end)]
            named = _NAMED_YM_RE.match(line, own) if own < stop else None
            if (own < stop and not (named and _ym(named) in read)) or _NUMERIC_YM_RE.match(line, pay.end()):
                return True
        if i + 1 < len(rows) and _LINKS_TO_END_RE.match(line, pays[-1].end()):
            below = _DATE_LINE_RE.fullmatch(rows[i + 1][1])              # "5 August 2026 SALARY" / "JULY 2026"
            if _MONTH_GOES_ON_RE.match(rows[i + 1][1]) or (
                    below and below.start(1) == 0 and not _PAY_RE.fullmatch(line)):
                return True
    return False


def _month_before(rows, today, too_old, ranking):
    """1.6.0: the month of the date before (or right after or below) a wage word, for a page 1.5.0's reading gives no month;
    or None. Nothing is returned when the page names the wage's month in another way: a month after a wage word without
    its year or of another month, two different dates round one wage word, a labelled month ("Bulan: Julai") that differs,
    or another month near it (`_other_month_near`); nor, unless ``ranking``, when the month is not sure (the rule above).
    Pure."""
    found = list(_date_first(rows))
    if not found or any(a and b and a[0] != b[0] for _i, a, b in found):
        return None
    months = {(a or b)[0] for _i, a, b in found}
    if _own_month_unread(rows, months):
        return None
    best = max((ym for ym in months if _sane_pay_month(ym, today, too_old)), default=None)
    labelled = {int(m['num']) if m['num'] else _MONTH_NUM[m['name'][:3]]
                for m in _LABELLED_MONTH_RE.finditer(' '.join(ln for _raw, ln in rows))} | _period_months(rows)
    if not best or (labelled and best[1] not in labelled):
        return None
    starts = {i: _range_starts(rows[i][1]) for i in {i for i, _a, _b in found}}
    sure = any((ranking or (a or b)[1]) and not _other_month_near(rows, i, months | starts[i])
               for i, a, b in found if (a or b)[0] == best)
    return best if sure else None


def wage_line_month(page_text, today=None, too_old=False, ranking=False):
    """The pay month ``(year, month)`` a page's wage line names (the rule above), or None. ``today`` (default: the
    Malaysian date at the call) is the date the month must make sense on. ``too_old`` reads only months past the 5
    years, and ``ranking`` also a date-first month that is not sure: both for ranking pages (`_decide_pages`), never to
    serve."""
    today, rows = today or timezone.localdate(), _voucher_lines(page_text)
    found = _months_after(rows, today, too_old)
    if found and (_described(_norm_fold_upper_alnum(page_text)) or not any(True for _dates in _date_first(rows))):
        return max(found)
    return _month_before(rows, today, too_old, ranking)      # a page only the date-first path accepts: its rules decide
