"""The DATE-AFTER path of the payment voucher (`salary_voucher` holds the rule itself): the month after the wage word on its
own line, 1.5.0's reading word for word. Split out of `salary_voucher_dates` (the date-first path) in 1.6.0 and part of the
salary signature model: any change here needs a `salary_doc.MODEL_VERSION` bump. Text only, no call of any kind."""
import re
import unicodedata
from bisect import bisect_left, bisect_right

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
#: 1.5.0's payment description (`salary_voucher`, the rule there).
_DESC_CUES = ['BEING PAYMENT OF', 'BEING PAYMENT FOR', 'PAYMENT OF', 'PAYMENT FOR', 'BAYARAN', 'FOR', 'UNTUK',
              'BAGI', 'PERKARA', 'BUTIRAN', 'DESCRIPTION', 'PARTICULARS']
_VOUCHER_DESC = re.compile(r'\b' + _alt(_DESC_CUES) + r'(?: [A-Z]+){0,2} ' + _PAY
                           + r'|' + _PAY + r'(?: ' + _alt(_MONTH_LINK) + r')? ' + _MONTH_YEAR)
_VOUCHER_MONTH = re.compile(_MONTH_YEAR)


def _described(tn) -> bool:
    """1.5.0's whole description test on a page's normalised text: a wage described, and a month somewhere. Only a page
    that passes it keeps 1.5.0's month reading (`_months_after`) when its month is served. Pure."""
    return bool(_VOUCHER_DESC.search(tn) and _VOUCHER_MONTH.search(tn))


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
