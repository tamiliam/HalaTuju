"""Do two pages of a transcript stand in the order their own print says? Used by `higher_pages` alone.

A page may print the year of study, the semester, the session and its page number. Text that is there but not
fully understood is UNREADABLE, never ignored: a misread "SEMESTER lV" must not pass as "nothing printed"."""
import re
from typing import NamedTuple, Optional

_ROMAN = {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5, 'VI': 6, 'VII': 7, 'VIII': 8, 'IX': 9, 'X': 10}
_WORDS = {w: str(n) for n, words in enumerate((
    'PERTAMA FIRST ONE SATU 1ST', 'KEDUA SECOND TWO DUA 2ND', 'KETIGA THIRD THREE TIGA 3RD',
    'KEEMPAT FOURTH FOUR EMPAT 4TH', 'KELIMA FIFTH FIVE LIMA 5TH', 'KEENAM SIXTH SIX ENAM 6TH',
    'KETUJUH SEVENTH SEVEN TUJUH 7TH', 'KELAPAN EIGHTH EIGHT LAPAN 8TH'), 1) for w in words.split()}
_MONTHS = {w: n for n, words in enumerate((
    'JAN JANUARI JANUARY', 'FEB FEBRUARI FEBRUARY', 'MAC MAR MARCH', 'APR APRIL', 'MEI MAY', 'JUN JUNE',
    'JUL JULAI JULY', 'OGO OGOS AUG AUGUST', 'SEP SEPT SEPTEMBER', 'OKT OKTOBER OCT OCTOBER', 'NOV NOVEMBER',
    'DIS DISEMBER DEC DECEMBER'), 1) for w in words.split()}
#: Words that carry no order of their own.
_PLAIN = frozenset('SEMESTER SEM PENGGAL TERM BIL NO SESI SESSION AKADEMIK ACADEMIC PENGAJIAN STUDY OF THE'.split())
_YEAR_WORDS = frozenset(('TAHUN', 'YEAR'))

_STUDY = re.compile(r'\b(?:TAHUN|YEAR)(?:\s+(?:PENGAJIAN|OF\s+STUDY))?[\s:.]*(\d|VI|IV|V|III|II|I)\b(?!\s*/\s*\d)')
_SESSION_YEARS = re.compile(r'\b((?:19|20)\d\d)\s*[/-]\s*((?:19|20)\d\d|\d\d)\b')
_YEAR = re.compile(r'\b(?:19|20)\d\d\b')
_N = r'(\d{1,3}|VIII|VII|VI|IV|IX|III|II|I|V|X)'
_PAGE = re.compile(rf'[\s\-(]*(?:(?:PAGE|PG|P|MUKA\s*SURAT|M/S|HALAMAN|HLM|NO)[\s.:]*)?{_N}'
                   rf'(?:\s*(?:OF|/|DARIPADA|DARI)\s*{_N})?[\s\-).]*')
#: A semester number may begin again in a new year of study only while it counts the semesters of ONE year.
_PER_YEAR = 3


class Term(NamedTuple):
    """Where a page says it stands; None for what it does not print. ``readable`` is False when it prints
    something that was not understood."""
    study: Optional[int] = None
    semester: Optional[int] = None
    year: Optional[int] = None
    month: Optional[int] = None
    half: Optional[int] = None       # the session's own number: "SESI 2 2030/2031"
    page: Optional[int] = None
    pages: Optional[int] = None      # the number of pages it says the document has: "1 of 3"
    readable: bool = True


def _number(text) -> int:
    return _ROMAN.get(text) or int(text)


def page_number(text):
    """``(number, of how many, readable)`` of a printed page number: "2", "Page 2 of 3", "2/3"; None for what is
    not printed."""
    text = text.upper().strip()
    if not text:
        return None, None, True
    m = _PAGE.fullmatch(text)
    if not m or not _number(m.group(1)) or (m.group(2) and _number(m.group(2)) < _number(m.group(1))):
        return None, None, False
    return _number(m.group(1)), _number(m.group(2)) if m.group(2) else None, True


def _read_order(text):
    """``(year of study, number, calendar year, month)`` of one printed text, or None when not understood."""
    text = re.sub(r'[A-Z0-9]+', lambda m: _WORDS.get(m.group(0), m.group(0)), ' '.join(text.upper().split()))
    if not text.isascii():
        return None
    study = _STUDY.search(text)
    text = text[:study.start()] + ' ' + text[study.end():] if study else text
    years = set()
    for m in _SESSION_YEARS.finditer(text):
        if int(m.group(2)) % 100 != (int(m.group(1)) + 1) % 100:
            return None
        years.add(int(m.group(1)))
    text = _SESSION_YEARS.sub(' ', text)
    years |= {int(y) for y in _YEAR.findall(text)}
    numbers, months, words = [], set(), set()
    for word in re.findall(r'[A-Z0-9]+', _YEAR.sub(' ', text)):
        if word in _ROMAN or re.fullmatch(r'\d{1,2}', word):
            numbers.append(_number(word))
        elif word in _MONTHS:
            months.add(_MONTHS[word])
        else:
            words.add(word)
    unknown = words - _PLAIN - _YEAR_WORDS
    loose_year = words & _YEAR_WORDS and not years and not words & {'AKADEMIK', 'ACADEMIC'}
    if unknown or loose_year or len(years) > 1 or len(numbers) > 1 or not all(1 <= n <= 12 for n in numbers):
        return None
    out = (_number(study.group(1)) if study else None, numbers[0] if numbers else None,
           years.pop() if years else None, min(months) if months else None)
    return out if any(v is not None for v in out) else None


def term(semester, session, printed_page) -> Term:
    """The `Term` of a page from the three texts it prints."""
    page, pages, readable = page_number(printed_page)
    reads = [_read_order(t) if t else (None,) * 4 for t in (semester, session)]
    if None in reads:
        return Term(page=page, pages=pages, readable=False)
    (study_a, number, year_a, month_a), (study_b, half, year_b, month_b) = reads
    pairs = ((study_a, study_b), (year_a, year_b), (month_a, month_b))
    if any(a and b and a != b for a, b in pairs):
        return Term(page=page, pages=pages, readable=False)     # the page disagrees with itself
    study, year, month = (a or b for a, b in pairs)
    return Term(study, number or half, year, month, half, page, pages, readable)


def _steps(a: Term, b: Term) -> dict:
    """For each thing both pages print: +1 when it goes forward from ``a`` to ``b``, 0 when it stays, -1 back."""
    def step(x, y):
        return None if x is None or y is None else (y > x) - (y < x)
    same_year = a.year is not None and a.year == b.year
    out = {'study': step(a.study, b.study), 'year': step(a.year, b.year), 'semester': step(a.semester, b.semester),
           'month': step(a.month, b.month) if same_year else None,
           'half': step(a.half, b.half) if same_year else None, 'page': step(a.page, b.page)}
    new_year = out['study'] == 1 or (out['study'] is None and out['year'] == 1)
    if out['semester'] == -1 and new_year and max(a.semester, b.semester) <= _PER_YEAR:
        out['semester'] = None                          # "SEMESTER 2 TAHUN 1", then "SEMESTER 1 TAHUN 2"
    return {k: v for k, v in out.items() if v is not None}


def contradicts(a: Term, b: Term, same_place_is_wrong: bool) -> bool:
    """True when something printed says ``b`` (the later page in the file) is not after ``a``.
    ``same_place_is_wrong``: the two print different figures, so one semester or one page number cannot hold both."""
    steps = _steps(a, b)
    if -1 in steps.values() or (a.pages and b.pages and a.pages != b.pages):
        return True
    if not same_place_is_wrong:
        return False
    if not a.readable or not b.readable or steps.get('page') == 0:
        return True
    onward = any(steps.get(k) == 1 for k in ('study', 'year', 'semester', 'month', 'half'))
    return not onward and any(steps.get(k) == 0 for k in ('semester', 'month', 'half'))


def is_after(a: Term, b: Term) -> bool:
    """True when something printed says ``b`` comes after ``a``, and nothing says otherwise."""
    return 1 in _steps(a, b).values() and not contradicts(a, b, True)
