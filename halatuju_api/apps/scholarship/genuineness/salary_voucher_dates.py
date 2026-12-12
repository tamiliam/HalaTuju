"""The wage word and its month on a payment voucher (`salary_voucher` holds the rule itself): the month after the wage
word on its line (1.5.0's reading), and the date before it or right below it (1.6.0). Part of the salary signature
model: any change here needs a `salary_doc.MODEL_VERSION` bump. Text only, no call of any kind."""
import re
import unicodedata
from bisect import bisect_left, bisect_right

from django.utils import timezone

from .results_doc import _norm_fold_upper_alnum

_VOUCHER_PAY = ['SALARY', 'GAJI', 'UPAH', 'WAGE', 'WAGES']
_MONTH_LINK = ['BULAN', 'FOR', 'OF', 'BAGI', 'UNTUK', 'MONTH', 'MONTH OF', 'FOR THE MONTH OF', 'FOR MONTH']
_MONTH_WORDS = ['JAN', 'JANUARY', 'JANUARI', 'FEB', 'FEBRUARY', 'FEBRUARI', 'MAR', 'MARCH', 'MAC', 'APR',
                'APRIL', 'MAY', 'MEI', 'JUN', 'JUNE', 'JUL', 'JULY', 'JULAI', 'AUG', 'AUGUST', 'OGOS', 'SEP',
                'SEPT', 'SEPTEMBER', 'OCT', 'OCTOBER', 'OKT', 'OKTOBER', 'NOV', 'NOVEMBER', 'DEC', 'DECEMBER',
                'DIS', 'DISEMBER']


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
_PAY_RE = re.compile(_PAY)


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
#:   * 1.6.0 (n88a): only when no wage word on the page has a readable month AFTER it is the date BEFORE a wage word read
#:     ("31 July 2026 SALARY"), or the date right below it (`_month_before`). So every month 1.5.0 read is read the same.
_MONTH_NUM = {'JAN': 1, 'FEB': 2, 'MAR': 3, 'MAC': 3, 'APR': 4, 'MAY': 5, 'MEI': 5, 'JUN': 6, 'JUL': 7, 'AUG': 8,
              'OGO': 8, 'SEP': 9, 'OCT': 10, 'OKT': 10, 'NOV': 11, 'DEC': 12, 'DIS': 12}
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
_JOIN_MAX = 40                # 1.6.0: longer than any range join with its day and ordinal, on the normalised line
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
#     contract's end, an account or a report (`_not_its_date`), and the table has no DATE column (`_date_column`).
# A day may also stand between the wage word and its month on ONE line ("Salary 31 July 2026": `_DAY_AFTER_RE`), and a full
# numeric date right after the wage word counts ("GAJI 31/07/2026": `_full_date_after`).
# To COUNT as a wage voucher is one question; which MONTH to serve is a stricter one (review round 2). A date-first month is
# served only when it is SURE, else none is, and the AI's period stays:
#   * the date has no day, or a day from `_MONTH_END_FROM` on: "5 August 2026 SALARY" is most likely the day July was paid;
#   * no label, and no DATE column in any heading above, says it is another date (`_doubtful_above`);
#   * no other month stands on its line or the 3 lines below (`_other_month_near`).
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
_MONTH_END_FROM = 16
_DATE_WORD_RE = re.compile(r'\b(?:DATE|DATED|TARIKH)\b')
_COLUMN_WORD_RE = re.compile(r'\b(?:PARTICULARS?|DESCRIPTIONS?|DETAILS?|BUTIR|BUTIRAN|PERKARA|KETERANGAN|AMOUNT|AMT|JUMLAH|AMAUN'
                             r'|BAYARAN|ITEMS?|ACCOUNT|DEBIT|CREDIT|BALANCE|RM|CHQ)\b')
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
_TITLE_ABOVE_RE = re.compile(r'\b(?:VOUCHER|BAUCAR|BAUCER)(?: (?:BAYARAN|PEMBAYARAN|TUNAI))?$')
#: What may follow the wage word. ``more``: after a link word or a month; it may not hold a `_NOT_WAGE` word before an RM.
_FOLLOW_RE = re.compile(r'(?: ' + _STAFF + r')*(?:$| RM(?:\d|\b)| \d+(?: \d{3})* \d{2}\b|(?: \d+)+$'
                        r'|(?P<more> (?:' + _LINKS + r'|' + _DAYS + r'{0,2}' + _NAME + r')\b.*))')
_NEXT_LINE_NOT_RE = re.compile(r'(?:REPORT|PROCESSING|FEES?|SURVEY|SOFTWARE|AUDIT|PAYROLL|OVERPAYMENT|RECOVERY|INCREMENT'
                               r'|VOUCHERS?(?! (?:NO|DATE)\b)|CARUMAN|ADV|DEPOSIT|LETTER|CERTIFICATE|REVIEW|SAGUHATI|TAX'
                               r'|CUKAI)\b')
_AMOUNT_LINE_RE = re.compile(r'RM(?:\d|\b)|\d|(?:TOTAL|JUMLAH|AMOUNT|AMAUN)\b')
_DAY_AFTER_RE = re.compile(r' (?:' + _alt(_MONTH_LINK) + r' )?' + _DAYS + r'{1,2}' + _NAME + r' ' + _YEAR + r'\b')
#: The date before the wage word is NOT its month when one of these labels it.
_EVENT = (r'PAYMENT|BAYARAN|PEMBAYARAN|VOUCHER|BAUCAR|BAUCER|ISSUED?|PAID|RECEIVED|TERIMA|DITERIMA|DOCUMENT|DOKUMEN|PRINTED'
          r'|CETAK|DICETAK|DUE|CHEQUE|CEK|TRANSFER|TRANSAKSI|TRANSACTION|KELUARAN|DIKELUARKAN|KREDIT|CREDIT|POSTING'
          r'|ENTRY|ENTRI|PV|SLIP')
_DATE_HEAD_RE = re.compile(r'\b(?:TARIKH|DATE|DATED|PAY ?DATE|PADA|ON)(?: (?:OF|' + _EVENT + r'))*$')
_NAMES_THE_MONTH_RE = re.compile(r'\b(?:FOR|BAGI|UNTUK|BULAN|MONTH|MONTH OF)$')
_EVENT_RE = re.compile(r'\b(?:RECEIVED|DITERIMA|TERIMA|PAID|DIBAYAR|BAYAR|CREDITED|DIKREDITKAN|ISSUED|DIKELUARKAN|APPROVED'
                       r'|DILULUSKAN|PREPARED|DISEDIAKAN|SIGNED|PRINTED|DICETAK|CHECKED|DISEMAK|VERIFIED|DISAHKAN|HIRED)'
                       r'(?! (?:TO|KEPADA|FROM|DARIPADA)\b)(?: [A-Z]+){0,3}$')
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


def _date_column(rows, i):
    """Do the heading lines right above line ``i`` hold a DATE column ("DATE | PARTICULARS | AMOUNT")? Pure."""
    for _raw, line in reversed(rows[max(0, i - 6):i]):
        if len(line) > _REACH or not _TABLE_HEAD_RE.fullmatch(line):
            return False
        if re.search(r'\b(?:DATE|TARIKH)\b', line):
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


def _doubtful_above(rows, i, has_day):
    """May the date that starts line ``i`` be another date than the wage's: a label or a DATE word right above it, or (a
    date with a day) a DATE column in a heading of the 12 lines above? For the month only, never to refuse. Pure."""
    above = _above(rows, i)
    if _not_its_date(above, has_day) or (_DATE_WORD_RE.search(above) and not re.search(r'20\d\d', above)):
        return True
    heads = ['' if re.search(r'\d', ln) or len(ln) > _REACH else ln for _raw, ln in rows[max(0, i - 12):i]]
    return has_day and any(_DATE_WORD_RE.search(ln) and _COLUMN_WORD_RE.search(' '.join(heads[max(0, k - 1):k + 2]))
                           for k, ln in enumerate(heads))


def _other_month_near(rows, i, months):
    """Does line ``i`` or one of the 3 lines below name a month that is not in ``months`` (the page's own wage dates), and
    that no label gives to another date ("Approved by 5/8/2026")? A very long line is not looked through: yes. Pure."""
    if len(rows[i][1]) > 2 * _REACH:
        return True
    for at in range(i, min(len(rows), i + 4)):
        raw, line = ' '.join(rows[at][0].split())[:2 * _REACH], rows[at][1][:2 * _REACH]
        hits = [(line[:m.start()].strip(), bool(m['d']), m['y'], _MONTH_NUM[m['m'][:3]]) for m in _ANY_NAMED_RE.finditer(line)]
        hits += [(_norm_fold_upper_alnum(raw[:m.start()]), True, m['y'], int(m['m'])) for m in _FULL_DATE_RE.finditer(raw)]
        hits += [(_norm_fold_upper_alnum(raw[:m.start()]), False, m['y'] or '20' + m['yy'], int(m['m']))
                 for m in _ANY_NUMERIC_RE.finditer(raw)]
        for left, has_day, year, month in hits:
            if not any(month == mm and (not year or int(year) == yy) for yy, mm in months) \
                    and not _not_its_date(left or (_above(rows, at) if at > i else ''), has_day):
                return True
    return False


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
        if unsigned or _not_its_date(left, bool(day)):
            return None
        if not left and i and (_date_column(rows, i) or _DATE_HEAD_RE.search(_above(rows, i))):
            return None                                                 # "Tarikh" / "5 Ogos 2026 Gaji"
        return _date_ym(m), _at_month_end(day) and (bool(left) or not _doubtful_above(rows, i, bool(day)))
    if start > _REACH:
        return None
    head = _FILLER_END_RE.sub('', line[:start].strip())                 # "2026", "", or "STAFF" taken off
    if not _DATE_PART_RE.fullmatch(head):
        return None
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
    if day and not head and not _PAY_RE.fullmatch(line):
        return None                                                     # "5 August 2026" / "Staff salary": a date cell
    if top and (_date_column(rows, top) or _not_its_date(_above(rows, top), bool(day))):
        return None                                                     # "Tarikh Baucar" / "5 Ogos 2026" / "Gaji"
    return _date_ym(m), _at_month_end(day) and not _doubtful_above(rows, top, bool(day))


def _date_below(rows, i):
    """``((year, month), sure)`` of the date-only line right below line ``i``, when line ``i`` is the wage word alone and an
    amount (or nothing) follows the date; or None. Pure."""
    m = _DATE_LINE_RE.fullmatch(rows[i + 1][1]) if i + 1 < len(rows) and _PAY_RE.fullmatch(rows[i][1]) else None
    if not m or _date_column(rows, i) or (i + 2 < len(rows) and not _AMOUNT_LINE_RE.match(rows[i + 2][1])):
        return None
    if _NOT_WAGE_LEFT_RE.search(_above(rows, i)) or _TITLE_ABOVE_RE.search(_above(rows, i)):
        return None
    day = re.match(r'\d*', m.group()).group()
    return _ym(m), _at_month_end(day) and not _doubtful_above(rows, i, bool(day))


def _full_date_after(rows, i, pay, written):
    """``((year, month), sure)`` of the full numeric date right after the wage word ("GAJI 31/07/2026", "Salary 1/7/2026 -
    31/7/2026": the end), or None. ``written``: see `_date_before`. Pure."""
    line = rows[i][1]
    m = _FULL_AFTER_RE.match(line, pay.end()) if written else None
    if not m or (m['nday'], m['num'], m['y2']) not in written or _date_column(rows, i) or not _follow_ok(rows, i, m.end()):
        return None
    left = _left_of(line, pay.start())
    if _NOT_WAGE_LEFT_RE.search(left) or (not left and _TITLE_ABOVE_RE.search(_above(rows, i))):
        return None
    return _date_ym(m), _at_month_end(m['nday']) and not _doubtful_above(rows, i, True)


def _follow_ok(rows, i, end):
    """Does what follows the wage word, which ends at ``end`` of line ``i``, leave it a wage paid? Pure."""
    line = rows[i][1]
    m = _FOLLOW_RE.match(line, end, min(len(line), end + _REACH))
    if not m or (m['more'] and _NOT_WAGE_RE.search(m['more'].split(' RM', 1)[0])):
        return False
    return not (end == len(line) and i + 1 < len(rows) and _NEXT_LINE_NOT_RE.match(rows[i + 1][1]))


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
            after = _full_date_after(rows, i, pay, written)
            below = _date_below(rows, i)
            if after or ((before or below) and _follow_ok(rows, i, pay.end())):
                yield i, before, after or below


def _day_after(rows):
    """A wage word and its month on one line with the day between them ("Salary 31 July 2026"), which 1.5.0 refused when no
    cue word stands before it. Pure."""
    for i, (_raw, line) in enumerate(rows):
        for pay in _PAY_RE.finditer(line):
            m = _DAY_AFTER_RE.match(line, pay.end())
            if m and not _date_column(rows, i) and not _NOT_WAGE_LEFT_RE.search(_left_of(line, pay.start())) \
                    and not _NOT_WAGE_RE.search(line[m.end():m.end() + _REACH].split(' RM', 1)[0]):
                return True
    return False


def _range_joined(raw, line, first, last, spans):
    """v4a: True when, on the RAW line, the text strictly between the first month-year (``first``, a match on the
    normalised ``line``) and the last month (``last``) is only a range join, with at most a day number or ordinal after
    it, and that day only when the first month carries a day of its own (the rule above). Each word of ``line`` is one
    alphanumeric run of the folded raw line, so a word's index finds its raw span; ``spans`` keeps them for the line's
    other wage words. 1.6.0: a gap longer than any join is not looked up. Pure."""
    if last.start(1) - first.end(2) > _JOIN_MAX:
        return False
    from ..income_engine.utilities import _RANGE_JOIN_RE      # TD-807: the house rule's range words, one home
    if not spans:
        folded = ''.join(c for c in unicodedata.normalize('NFKD', raw) if not unicodedata.combining(c)).upper()
        spans.extend((folded, [m.span() for m in re.finditer(r'[A-Z0-9]+', folded)],
                      [m.start() for m in re.finditer(r'\S+', line)]))
    folded, runs, words = spans
    head, year_word, tail = (bisect_right(words, p) - 1 for p in (first.start(1), first.start(2), last.start(1)))
    gap = _ORDINAL_RE.sub('', folded[runs[year_word][1]:runs[tail][0]].lower())
    if not (_RANGE_JOIN_RE.fullmatch(gap) or _LIST_JOIN_RE.fullmatch(gap)):
        return False
    return not re.search(r'\d', gap) or (head > 0 and bool(
        _DAY_TOKEN_RE.fullmatch(line, words[head - 1], words[head] - 1)))


def _period_month(months, joined):
    """The pay month of the months written in one wage span, in order (the rule above), or None. ``joined``: a range
    word joins the first and the last month on the raw line (`_range_joined`). Pure."""
    if len(months) < 2 or not joined:
        return months[0] if months else None
    from ..income_engine.utilities import _RANGE_MAX_SPAN     # TD-807: the house rule's cap, one home
    (y0, m0), (y1, m1) = months[0], months[-1]
    return months[-1] if 0 <= (y1 - y0) * 12 + (m1 - m0) <= _RANGE_MAX_SPAN else months[0]


def _months_after(rows, today, too_old):
    """The month after each wage word on its own line: 1.5.0's reading, unchanged. The stop words and the months of a
    line are found ONCE and looked up per wage word, so the work grows with the line's length, not its square. Pure."""
    found = []
    for raw, line in rows:
        pays = list(_PAY_RE.finditer(line))
        if not pays:
            continue
        stops = [m.start() for m in _WAGE_LINE_STOP.finditer(line)] + [len(line)]
        named = [m for m in _NAMED_YM_RE.finditer(line) if _sane_pay_month(_ym(m), today, too_old)]
        starts, spans = [m.start() for m in named], []
        for pay in pays:
            stop = stops[bisect_left(stops, pay.end())]
            lo, hi = bisect_left(starts, pay.end()), bisect_left(starts, stop)
            numeric = _NUMERIC_YM_RE.match(line, pay.end(), stop)
            hits = [numeric] if numeric and _sane_pay_month(_ym(numeric), today, too_old) else []
            hits += [named[lo], named[hi - 1]][:hi - lo] if hi > lo else []       # only the first and the last count
            joined = len(hits) > 1 and _range_joined(raw, line, hits[0], hits[-1], spans)
            month = _period_month([_ym(m) for m in hits], joined)
            if month:
                found.append(month)
    return found


def _own_month_unread(rows):
    """Is a wage word of the page followed by its own month, one `_months_after` could not read (no year, a year that
    makes no sense, or written alone on the next line)? Then no date may stand in for it: "5 Ogos 2026 Gaji bulan Julai".
    Pure."""
    for i, (_raw, line) in enumerate(rows):
        pays = list(_PAY_RE.finditer(line))
        if not pays:
            continue
        stops = [m.start() for m in _WAGE_LINE_STOP.finditer(line)] + [len(line)]
        months = [m.start() for m in _OWN_MONTH_RE.finditer(line)] + [len(line) + 1]
        for pay in pays:
            if months[bisect_left(months, pay.end())] < stops[bisect_left(stops, pay.end())] \
                    or _NUMERIC_YM_RE.match(line, pay.end()):
                return True
        if i + 1 < len(rows) and _LINKS_TO_END_RE.match(line, pays[-1].end()):
            below = _DATE_LINE_RE.fullmatch(rows[i + 1][1])              # "5 August 2026 SALARY" / "JULY 2026"
            if _MONTH_GOES_ON_RE.match(rows[i + 1][1]) or (
                    below and below.start(1) == 0 and not _PAY_RE.fullmatch(line)):
                return True
    return False


def _month_before(rows, today, too_old, ranking):
    """1.6.0: the month of the date before (or right after or below) a wage word, for a page where no wage word has a month
    after it; or None. Nothing is returned when the page names the wage's month in another way: a month after a wage word
    without its year, two different dates round one wage word, a labelled month ("Bulan: Julai") that differs, or another
    month near it (`_other_month_near`); nor, unless ``ranking``, when the month is not sure (the rule above). Pure."""
    found = list(_date_first(rows))
    if not found or any(a and b and a[0] != b[0] for _i, a, b in found) or _own_month_unread(rows):
        return None
    months = {(a or b)[0] for _i, a, b in found}
    best = max((ym for ym in months if _sane_pay_month(ym, today, too_old)), default=None)
    labelled = {int(m['num']) if m['num'] else _MONTH_NUM[m['name'][:3]]
                for m in _LABELLED_MONTH_RE.finditer(' '.join(ln for _raw, ln in rows))}
    if not best or (labelled and best[1] not in labelled):
        return None
    sure = any((ranking or (a or b)[1]) and not _other_month_near(rows, i, months)
               for i, a, b in found if (a or b)[0] == best)
    return best if sure else None


def wage_line_month(page_text, today=None, too_old=False, ranking=False):
    """The pay month ``(year, month)`` a page's wage line names (the rule above), or None. ``today`` (default: the
    Malaysian date at the call) is the date the month must make sense on. ``too_old`` reads only months past the 5
    years, and ``ranking`` also a date-first month that is not sure: both for ranking pages (`_decide_pages`), never to
    serve."""
    today, rows = today or timezone.localdate(), _voucher_lines(page_text)
    found = _months_after(rows, today, too_old)
    return max(found) if found else _month_before(rows, today, too_old, ranking)
